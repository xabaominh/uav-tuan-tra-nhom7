// UAV tuần tra thông minh - firmware ESP32 (mô phỏng trên Wokwi)
//
// Tác vụ bay chạy riêng trên lõi 0: đọc cảm biến, cập nhật logic bay, điều khiển động cơ.
// loop() chạy trên lõi 1 và chỉ lo mạng. Nhờ vậy khi mạng treo, quy tắc an toàn vẫn chạy.
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <Wire.h>
#include <PubSubClient.h>
#include <ESP32Servo.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <Adafruit_BMP085.h>
#include <Adafruit_MPU6050.h>
#include <esp_timer.h>
#include "config.h"
#include "protocol.h"

const int PIN_MOTOR[4] = {25, 26, 27, 13};
const int PIN_TRIG = 32, PIN_ECHO = 33, PIN_PIR = 19, PIN_BATT = 34;
const int PIN_BUZZER = 23, PIN_LED_RED = 16, PIN_LED_GREEN = 17, PIN_ESTOP = 4;
const uint32_t FLIGHT_MS = 100, TELEMETRY_MS = 1000, OLED_MS = 500, RETRY_MS = 3000;
const uint32_t HEARTBEAT_MS = 5000;   // máy chủ gửi nhịp mỗi 2 giây, im lâu hơn mức này thì coi là mất kết nối

#if MQTT_TLS
WiFiClientSecure net;
#else
WiFiClient net;
#endif
PubSubClient mqtt(net);
Servo motor[4];
Adafruit_SSD1306 oled(128, 64, &Wire, -1);
Adafruit_BMP085 bmp;
Adafruit_MPU6050 mpu;
bool hasOled, hasBmp, hasMpu;

Flight flight({HOME_LAT, HOME_LON});
SemaphoreHandle_t lock;          // bảo vệ `flight` và `baroAlt`
float baroAlt = 0, groundPa = 101325;
volatile bool linkUp = false;    // nối được broker và máy chủ còn sống
uint32_t lastBeat = 0;           // 0: chưa nghe thấy máy chủ lần nào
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

Inputs readInputs() {
  Inputs in;
  in.battery = analogRead(PIN_BATT) * 100.0f / 4095;
  in.distance = readDistance();
  in.motion = digitalRead(PIN_PIR);
  in.estop = digitalRead(PIN_ESTOP) == LOW;
  in.link = linkUp;
  if (hasMpu) {
    sensors_event_t a, g, t;
    mpu.getEvent(&a, &g, &t);
    float ax = a.acceleration.x, ay = a.acceleration.y, az = a.acceleration.z;
    float len = sqrtf(ax * ax + ay * ay + az * az);
    in.pitch = atan2f(-ax, sqrtf(ay * ay + az * az)) * RAD_TO_DEG;
    in.roll = atan2f(ay, az) * RAD_TO_DEG;
    if (len > 0.1f) in.tilt = acosf(constrain(az / len, -1.0f, 1.0f)) * RAD_TO_DEG;
  }
  return in;
}

void drawOled(const Flight& f) {
  if (!hasOled) return;
  oled.clearDisplay();
  oled.setCursor(0, 0);
  oled.setTextSize(2);
  oled.println(stateName(f.state));
  oled.setTextSize(1);
  oled.printf("\nPin %.0f%%  Cao %.1fm\n", f.in.battery, f.alt);
  oled.printf("Vat can %.0fcm\n", f.in.distance);
  oled.printf("Diem %d/%d\n", f.wp, f.wpCount);
  oled.printf("Mang %s", linkUp ? "OK" : "MAT");
  oled.display();
}

void flightTask(void*) {
  TickType_t wake = xTaskGetTickCount();
  uint32_t last = millis(), lastOled = 0;
  for (;;) {
    Inputs in = readInputs();
    float baro = hasBmp ? bmp.readAltitude(groundPa) : 0;
    uint32_t now = millis();
    int power[4];
    State state;
    Flight view({HOME_LAT, HOME_LON});
    {
      Guard g;
      flight.update(in, (now - last) / 1000.0f);
      flight.motors(power);
      state = flight.state;
      baroAlt = baro;
      view = flight;
    }
    last = now;
    for (int i = 0; i < 4; i++) motor[i].write(power[i]);
    bool alarm = state == EMERGENCY || in.motion;
    buzzing = alarm;
    digitalWrite(PIN_LED_RED, alarm || state == AVOID);
    digitalWrite(PIN_LED_GREEN, linkUp);
    if (now - lastOled >= OLED_MS) { lastOled = now; drawOled(view); }
    vTaskDelayUntil(&wake, pdMS_TO_TICKS(FLIGHT_MS));
  }
}

// ---------- Mạng ----------

void onMessage(char* name, byte* data, unsigned int len) {
  const char* tail = strrchr(name, '/') + 1;
  if (!strcmp(tail, "heartbeat")) { lastBeat = millis(); return; }
  static char ack[256];
  size_t n;
  {
    Guard g;
    n = handleMessage(flight, tail, data, len, ack, sizeof ack);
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
}

void publishAll() {
  static uint32_t last = 0;
  static char buf[512];
  Event e;
  for (;;) {
    {
      Guard g;
      if (!flight.popEvent(e)) break;
    }
    writeEvent(e, buf, sizeof buf);
    mqtt.publish(topic("event").c_str(), buf);
  }
  if (millis() - last < TELEMETRY_MS) return;
  last = millis();
  {
    Guard g;
    writeTelemetry(flight, baroAlt, buf, sizeof buf);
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
    motor[i].setPeriodHertz(50);
    motor[i].attach(PIN_MOTOR[i], 500, 2400);
  }

  Wire.begin(21, 22);
  hasOled = oled.begin(SSD1306_SWITCHCAPVCC, 0x3C);
  hasBmp = bmp.begin();
  hasMpu = mpu.begin();
  if (hasOled) oled.setTextColor(SSD1306_WHITE);
  if (hasBmp) groundPa = bmp.readPressure();
  Serial.printf("OLED %d, BMP180 %d, MPU6050 %d\n", hasOled, hasBmp, hasMpu);

  const esp_timer_create_args_t args = {.callback = buzzerTick, .name = "buzzer"};
  esp_timer_handle_t timer;
  esp_timer_create(&args, &timer);
  esp_timer_start_periodic(timer, 500);

  WiFi.begin(WIFI_SSID, WIFI_PASS, 6);
#if MQTT_TLS
  net.setCACert(ROOT_CA);
#endif
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setKeepAlive(60);         // Wokwi chạy chậm hơn thời gian thật, 15 giây mặc định dễ bị ngắt
  mqtt.setBufferSize(2048);
  mqtt.setCallback(onMessage);

  xTaskCreatePinnedToCore(flightTask, "flight", 8192, nullptr, 2, nullptr, 0);
}

void loop() {
  if (!mqtt.connected()) connectMqtt();
  if (mqtt.connected()) {
    mqtt.loop();
    publishAll();
  }
  linkUp = mqtt.connected() && (!lastBeat || millis() - lastBeat < HEARTBEAT_MS);
  delay(20);
}
