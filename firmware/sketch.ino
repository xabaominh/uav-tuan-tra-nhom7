// UAV tuần tra thông minh - firmware ESP32 (mô phỏng trên Wokwi)
//
// Lõi 0: tác vụ bay, đúng 50 lần mỗi giây. Đọc GPS, MPU6050, la bàn, áp suất, giữ thăng bằng, xuất PWM.
// Lõi 1: tác vụ ngoại vi (HC-SR04, pin, PIR, màn hình, còi) và loop() lo mạng.
// Nhờ vậy khi mạng hoặc màn hình bị chậm, UAV vẫn giữ được thăng bằng và quy tắc an toàn vẫn chạy.
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <Wire.h>
#include <PubSubClient.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <esp_timer.h>
#include "config.h"
#include "protocol.h"

const int PIN_MOTOR[4] = {25, 26, 27, 13};
const int PIN_TRIG = 32, PIN_ECHO = 33, PIN_PIR = 19, PIN_BATT = 34;
const int PIN_BUZZER = 23, PIN_LED_RED = 16, PIN_LED_GREEN = 17, PIN_ESTOP = 4, PIN_GPS_RX = 18;
const uint32_t CONTROL_MS = 20, PERIPHERAL_MS = 100, TELEMETRY_MS = 1000, OLED_MS = 500, RETRY_MS = 3000;
const int PWM_HZ = 50, PWM_BITS = 14;
const uint32_t HEARTBEAT_MS = 5000;   // máy chủ gửi nhịp mỗi 2 giây, im lâu hơn mức này thì coi là mất kết nối
const uint32_t EVENT_RETRY_MS = 5000; // máy chủ vẫn gửi nhịp mà chưa báo nhận cảnh báo thì gửi lại

#if MQTT_TLS
WiFiClientSecure net;
#else
WiFiClient net;
#endif
PubSubClient mqtt(net);
Adafruit_SSD1306 oled(128, 64, &Wire, -1, 400000, 400000);
Sensors<TwoWire> sensors(Wire);
bool hasOled;

Uav uav({HOME_LAT, HOME_LON});
Flight& flight = uav.flight;
Inputs slow;                     // số đo của tác vụ ngoại vi
SemaphoreHandle_t lock;          // bảo vệ `uav` và `slow`
volatile bool mqttUp = false;    // còn nối với broker
volatile uint32_t lastBeat = 0;  // 0: chưa nghe thấy máy chủ lần nào
uint32_t eventSentAt = 0;        // lần gửi cảnh báo gần nhất

// Nối được broker và máy chủ còn sống. Mỗi tác vụ tự tính khi cần, vì loop() có thể kẹt nhiều giây lúc mạng chết
bool linkUp() {
  uint32_t beat = lastBeat;
  return mqttUp && (!beat || millis() - beat < HEARTBEAT_MS);
}
volatile bool buzzing = false;

struct Guard {
  Guard() { xSemaphoreTake(lock, portMAX_DELAY); }
  ~Guard() { xSemaphoreGive(lock); }
};

String topic(const char* tail) { return String("uav/") + UAV_ID + "/" + tail; }

// ---------- Cảm biến và cơ cấu chấp hành ----------

// Tạo xung 1 kHz cho còi bằng timer, tránh tranh chấp kênh PWM với servo
void buzzerTick(void*) {
  static bool level = false;
  level = buzzing && !level;
  digitalWrite(PIN_BUZZER, level);
}

float readDistance() {
  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);
  unsigned long us = pulseIn(PIN_ECHO, HIGH, 30000);
  return us ? us / 58.0f : 400;
}

// Xung điều khiển ESC: 1000 µs là dừng, 2000 µs là hết ga
void motorBegin(int i) {
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcAttach(PIN_MOTOR[i], PWM_HZ, PWM_BITS);
#else
  ledcSetup(i, PWM_HZ, PWM_BITS);
  ledcAttachPin(PIN_MOTOR[i], i);
#endif
}

void motorWrite(int i, int us) {
  uint32_t duty = (uint32_t)us * PWM_HZ * (1 << PWM_BITS) / 1000000;
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcWrite(PIN_MOTOR[i], duty);
#else
  ledcWrite(i, duty);
#endif
}

void drawOled(const Flight& f) {
  if (!hasOled) return;
  oled.clearDisplay();
  oled.setCursor(0, 0);
  oled.setTextSize(2);
  oled.println(stateName(f.state));
  oled.setTextSize(1);
  oled.printf("\nPin %.0f%%  Cao %.1fm\n", f.in.battery, f.alt);
  if (f.in.gps) oled.printf("GPS %d ve tinh\n", f.in.sats); else oled.println("GPS MAT");
  oled.printf("Nghieng %.0f/%.0f do\n", f.in.roll, f.in.pitch);
  oled.printf("Diem %d/%d  Mang %s", f.wp, f.wpCount, linkUp() ? "OK" : "MAT");
  oled.display();
}

// Mỗi 20 ms: đọc cảm biến, định vị, logic bay, giữ thăng bằng, xuất PWM
void flightTask(void*) {
  TickType_t wake = xTaskGetTickCount();
  uint32_t last = micros();
  for (;;) {
    vTaskDelayUntil(&wake, pdMS_TO_TICKS(CONTROL_MS));
    uint32_t now = micros();
    float dt = constrain((now - last) / 1e6f, 0.005f, 0.06f);
    last = now;
    SensorData data = sensors.poll(dt);
    int us[4];
    {
      Guard g;
      while (Serial2.available()) uav.gpsByte(Serial2.read());
      Inputs in = slow;
      in.estop = digitalRead(PIN_ESTOP) == LOW;
      in.link = linkUp();
      uav.step(data, in, dt);
      memcpy(us, uav.us, sizeof us);
    }
    for (int i = 0; i < 4; i++) motorWrite(i, us[i]);
  }
}

// Mỗi 100 ms: cảm biến không dùng để giữ thăng bằng, đèn, còi và màn hình
void peripheralTask(void*) {
  uint32_t lastOled = 0;
  for (;;) {
    float distance = readDistance();
    float battery = analogRead(PIN_BATT) * 100.0f / 4095;
    bool motion = digitalRead(PIN_PIR);
    Flight view({HOME_LAT, HOME_LON});
    {
      Guard g;
      slow.distance = distance;
      slow.battery = battery;
      slow.motion = motion;
      view = flight;
    }
    bool alarm = view.state == EMERGENCY || motion;
    buzzing = alarm;
    digitalWrite(PIN_LED_RED, alarm || view.state == AVOID);
    digitalWrite(PIN_LED_GREEN, linkUp());
    if (millis() - lastOled >= OLED_MS) { lastOled = millis(); drawOled(view); }
    delay(PERIPHERAL_MS);
  }
}

// ---------- Mạng ----------

void onMessage(char* name, byte* data, unsigned int len) {
  const char* tail = strrchr(name, '/') + 1;
  if (!strcmp(tail, "heartbeat")) {
    lastBeat = millis();
    Guard g;
    handleHeartbeat(flight, data, len);
    if (millis() - eventSentAt > EVENT_RETRY_MS) flight.resendEvents();
    return;
  }
  static char ack[256];
  size_t n;
  {
    Guard g;
    n = handleMessage(flight, tail, data, len, millis(), ack, sizeof ack);
  }
  if (n) mqtt.publish(topic("ack").c_str(), ack);
}

void connectMqtt() {
  static uint32_t lastTry = 0;
  if (lastTry && millis() - lastTry < RETRY_MS) return;
  lastTry = millis();
  if (WiFi.status() != WL_CONNECTED) return;
  String id = String("esp32-") + UAV_ID;
  String status = topic("status");
  // Broker tự gửi {"online":false} nếu UAV mất kết nối
  if (!mqtt.connect(id.c_str(), MQTT_USER, MQTT_PASS, status.c_str(), 1, true, "{\"online\":false}")) {
    Serial.printf("MQTT loi %d\n", mqtt.state());
    return;
  }
  mqtt.publish(status.c_str(), "{\"online\":true}", true);
  mqtt.subscribe(topic("command").c_str(), 1);
  mqtt.subscribe(topic("mission").c_str(), 1);
  mqtt.subscribe(topic("heartbeat").c_str());
  Serial.println("MQTT da ket noi");
  Guard g;
  flight.resendEvents();         // cảnh báo gửi vào kết nối cũ có thể đã mất, máy chủ tự bỏ bản trùng
}

void publishAll() {
  static uint32_t last = 0;
  static char buf[512];
  Event e;
  for (;;) {
    {
      Guard g;
      if (!flight.nextEvent(e)) break;
    }
    writeEvent(e, buf, sizeof buf);
    mqtt.publish(topic("event").c_str(), buf);
    eventSentAt = millis();
  }
  if (millis() - last < TELEMETRY_MS) return;
  last = millis();
  {
    Guard g;
    writeTelemetry(flight, uav.nav.baroAlt, millis(), buf, sizeof buf);
    LatLon p = flight.pos();
    Serial.printf("%-9s GPS %s %d ve tinh %.6f, %.6f | cao %.1f m | nghieng %.1f/%.1f do | ga %d %d %d %d us\n",
                  stateName(flight.state), flight.in.gps ? "OK " : "MAT", flight.in.sats, p.lat, p.lon, flight.alt,
                  flight.in.roll, flight.in.pitch, uav.us[0], uav.us[1], uav.us[2], uav.us[3]);
  }
  mqtt.publish(topic("telemetry").c_str(), buf);
}

void setup() {
  Serial.begin(115200);
  lock = xSemaphoreCreateMutex();
  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  pinMode(PIN_PIR, INPUT);
  pinMode(PIN_ESTOP, INPUT_PULLUP);
  pinMode(PIN_BUZZER, OUTPUT);
  pinMode(PIN_LED_RED, OUTPUT);
  pinMode(PIN_LED_GREEN, OUTPUT);
  for (int i = 0; i < 4; i++) {
    motorBegin(i);
    motorWrite(i, MOTOR_STOP_US);
  }
  Serial2.begin(38400, SERIAL_8N1, PIN_GPS_RX, -1);

  Wire.begin(21, 22, 400000);
  hasOled = oled.begin(SSD1306_SWITCHCAPVCC, 0x3C);
  sensors.begin();
  if (hasOled) oled.setTextColor(SSD1306_WHITE);
  Serial.printf("OLED %d, MPU6050 %d, HMC5883L %d, BMP180 %d\n", hasOled, sensors.mpu, sensors.mag, sensors.bmp);

  const esp_timer_create_args_t args = {.callback = buzzerTick, .name = "buzzer"};
  esp_timer_handle_t timer;
  esp_timer_create(&args, &timer);
  esp_timer_start_periodic(timer, 500);

  WiFi.begin(WIFI_SSID, WIFI_PASS, 6);
  flight.eventId = esp_random();   // để cảnh báo sau khi khởi động lại không trùng id với lần trước
#if MQTT_TLS
  net.setCACert(ROOT_CA);
#endif
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setKeepAlive(60);         // Wokwi chạy chậm hơn thời gian thật, 15 giây mặc định dễ bị ngắt
  mqtt.setBufferSize(2048);
  mqtt.setCallback(onMessage);

  xTaskCreatePinnedToCore(flightTask, "flight", 8192, nullptr, 5, nullptr, 0);
  xTaskCreatePinnedToCore(peripheralTask, "peripheral", 8192, nullptr, 1, nullptr, 1);
}

void loop() {
  mqttUp = mqtt.connected();       // báo mất trước khi nối lại, vì nối lại có thể kẹt nhiều giây
  if (!mqttUp) {
    connectMqtt();
    mqttUp = mqtt.connected();
  }
  if (mqttUp) {
    mqtt.loop();
    publishAll();
  }
  delay(20);
}
