// Chạy firmware thật (định vị, logic bay, điều khiển, trình đọc cảm biến) với hai chip Wokwi thật
// trên máy tính, không cần Wokwi. Mỗi dòng vào là JSON:
//   {"in":{...}} đổi cảm biến hoặc thời tiết | {"topic":"command","data":{...}} | {"tick":giây}
#include <cstdio>
#include <iostream>
#include <map>
#include <string>
#include <vector>
#include "wokwi/wokwi-api.h"

// ---------- Mạch điện: động cơ, I2C, UART và bộ định thời ----------

static uint64_t nowNs = 0;
static std::map<std::string, pin_t> pins;
static std::map<pin_t, pin_watch_config_t> watches;
static std::vector<std::pair<std::string, float>> attrs;
static std::map<uint32_t, i2c_config_t> devices;
static std::vector<uart_config_t> uarts;
static std::string gpsOut;
struct Timer { timer_config_t cfg; uint64_t every, next; };
static std::vector<Timer> timers;

extern "C" {
void than_uav_init(void);
void gps_init(void);
pin_t pin_init(const char* name, uint32_t) { return pins.try_emplace(name, pins.size()).first->second; }
bool pin_watch(pin_t p, const pin_watch_config_t* c) { watches[p] = *c; return true; }
uint32_t attr_init_float(const char* n, float v) { attrs.push_back({n, v}); return attrs.size() - 1; }
uint32_t attr_init(const char* n, uint32_t v) { return attr_init_float(n, v); }
float attr_read_float(uint32_t i) { return attrs[i].second; }
uint32_t attr_read(uint32_t i) { return (uint32_t)attrs[i].second; }
i2c_dev_t i2c_init(const i2c_config_t* c) { devices[c->address] = *c; return 0; }
uart_dev_t uart_init(const uart_config_t* c) { uarts.push_back(*c); return uarts.size() - 1; }
bool uart_write(uart_dev_t u, uint8_t* b, uint32_t n) {
  if (uarts[u].tx == pins["TX"]) { gpsOut.append((char*)b, n); return true; }
  for (auto& r : uarts)
    if (r.rx == uarts[u].tx && r.rx_data) for (uint32_t i = 0; i < n; i++) r.rx_data(r.user_data, b[i]);
  return true;
}
wokwi_timer_t timer_init(const timer_config_t* c) { timers.push_back({*c, 0, 0}); return timers.size() - 1; }
void timer_start(wokwi_timer_t t, uint32_t us, bool) { timers[t].every = us * 1000ull; timers[t].next = nowNs + us * 1000ull; }
uint64_t get_sim_nanos(void) { return nowNs; }
}

struct FakeWire {
  i2c_config_t* dev = nullptr;
  void open(uint8_t a, bool read) {
    auto it = devices.find(devices.count(a) ? a : 0);        // 0: chip nhận mọi địa chỉ
    dev = it == devices.end() ? nullptr : &it->second;
    if (dev && !dev->connect(dev->user_data, a, read)) dev = nullptr;
  }
  void beginTransmission(uint8_t a) { open(a, false); }
  void write(uint8_t v) { if (dev) dev->write(dev->user_data, v); }
  uint8_t endTransmission(bool = true) { return dev ? 0 : 2; }
  uint8_t requestFrom(uint8_t a, uint8_t n) { open(a, true); return dev ? n : 0; }
  uint8_t read() { return dev->read(dev->user_data); }
};

static void runUntil(uint64_t end) {
  for (;;) {
    Timer* first = nullptr;
    for (auto& t : timers) if (t.every && t.next <= end && (!first || t.next < first->next)) first = &t;
    if (!first) break;
    nowNs = first->next;
    first->next += first->every;
    first->cfg.callback(first->cfg.user_data);
  }
  nowNs = end;
}

static void motorPin(int i, uint32_t v) {
  pin_t p = pins["M" + std::to_string(i + 1)];
  watches[p].pin_change(watches[p].user_data, p, v);
}

static void setAttr(const std::string& n, float v) {
  for (auto& a : attrs) if (a.first == n) a.second = v;
}

#include "../firmware/protocol.h"

int main() {
  Uav uav({21.0639, 105.7879});
  than_uav_init();
  gps_init();
  FakeWire wire;
  Sensors<FakeWire> sensors(wire);
  sensors.begin();
  if (!sensors.mpu || !sensors.mag || !sensors.bmp) { std::cerr << "Không thấy cảm biến\n"; return 1; }

  Inputs in;
  float wall = 0;                          // y của một bức tường rộng 3 m chắn ngang đường bay, 0 là không có
  char buf[1024];
  double clock = 0;
  float nearest = 99;                      // lần gần tường nhất, mét
  std::string line;
  auto cycle = [&] {                       // 20 ms: phát xung động cơ, đọc cảm biến, tính lệnh mới
    uint64_t start = nowNs;
    int us[4];
    for (int i = 0; i < 4; i++) { us[i] = uav.us[i]; motorPin(i, 1); }
    for (int k = 0; k < 4; k++) {
      int m = -1;
      for (int i = 0; i < 4; i++) if (us[i] >= 0 && (m < 0 || us[i] < us[m])) m = i;
      runUntil(start + us[m] * 1000ull);
      motorPin(m, 0);
      us[m] = -1;
    }
    runUntil(start + 20000000ull);
    for (char c : gpsOut) uav.gpsByte(c);
    gpsOut.clear();
    const float* b = (const float*)watches[pins["M1"]].user_data;      // body_t nằm đầu chip_t
    if (wall) {
      float gap = wall - b[1];
      bool facing = gap > 0 && fabsf(b[0] + gap * tanf(b[8])) < 1.5f && cosf(b[8]) > 0.7f;
      in.distance = facing ? fminf(gap / cosf(b[8]) * 100, 400) : 400;
      if (fabsf(b[0]) < 1.5f) nearest = fminf(nearest, fabsf(gap));
    }
    uav.step(sensors.poll(0.02f), in, 0.02f);
  };

  while (std::getline(std::cin, line)) {
    JsonDocument d;
    if (deserializeJson(d, line)) continue;
    if (d["in"].is<JsonObject>()) {
      JsonObject i = d["in"];
      in.battery = i["battery"] | in.battery;
      in.distance = i["distance"] | in.distance;
      wall = i["wall"] | wall;
      in.motion = i["motion"] | in.motion;
      in.estop = i["estop"] | in.estop;
      in.link = i["link"] | in.link;
      if (i["tilt"].is<float>()) setAttr("nghieng", i["tilt"]);
      if (i["wind"].is<float>()) setAttr("gio", i["wind"]);
      if (i["windDir"].is<float>()) setAttr("huongGio", i["windDir"]);
      if (i["gps"].is<bool>()) setAttr("matSong", i["gps"].as<bool>() ? 0 : 1);
    } else if (d["topic"].is<const char*>()) {
      std::string data;
      serializeJson(d["data"], data);
      if (handleMessage(uav.flight, d["topic"], (const uint8_t*)data.data(), data.size(), nowNs / 1000000, buf, sizeof buf))
        std::cout << "ack " << buf << "\n";
    } else {
      float most = 0;
      for (clock += d["tick"] | 0.1; clock > 0.01; clock -= 0.02) {
        cycle();
        most = fmaxf(most, uav.nav.tilt() / DEG);
      }
      Event e;
      while (uav.flight.nextEvent(e)) {
        writeEvent(e, buf, sizeof buf);
        std::cout << "event " << buf << "\n";
        uav.flight.confirmEvent(e.id);
      }
      writeTelemetry(uav.flight, uav.nav.baroAlt, nowNs / 1000000, buf, sizeof buf);
      std::cout << "telemetry " << buf << "\n";
      // Vị trí thật trong mô phỏng, chỉ để kiểm thử so sánh
      const float* truth = (const float*)watches[pins["M1"]].user_data;    // body_t nằm đầu chip_t
      snprintf(buf, sizeof buf, "{\"x\":%f,\"y\":%f,\"z\":%f,\"vx\":%f,\"vy\":%f,\"vz\":%f,\"roll\":%f,\"pitch\":%f,"
               "\"ex\":%f,\"ey\":%f,\"ez\":%f,\"most\":%f,\"nearest\":%f}", truth[0], truth[1], truth[2], truth[3], truth[4],
               truth[5], truth[6], truth[7], uav.nav.x, uav.nav.y, uav.nav.z, most, nearest);
      std::cout << "truth " << buf << "\n";
    }
    std::cout << "." << std::endl;
  }
}
