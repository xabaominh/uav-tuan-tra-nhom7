// Ghép định vị, logic bay và bộ điều khiển thành một chu kỳ 20 ms.
// sketch.ino và tests/sim.cpp dùng chung file này, nên kiểm thử chạy đúng mã sẽ nạp vào ESP32.
#pragma once
#include "flight.h"
#include "sensors.h"

const int FLIGHT_EVERY = 5;       // logic bay chạy 1 lần mỗi 5 chu kỳ

class Uav {
 public:
  Flight flight;
  Nav nav;
  NmeaParser gps;
  int us[4] = {MOTOR_STOP_US, MOTOR_STOP_US, MOTOR_STOP_US, MOTOR_STOP_US};

  explicit Uav(LatLon home) : flight(home), nav(home.lat, home.lon) {}

  void gpsByte(char c) {
    if (gps.feed(c)) nav.gps(gps.fix);
  }

  // `other` là các cảm biến không dùng để giữ thăng bằng: pin, vật cản, PIR, nút dừng, mạng
  void step(const SensorData& s, Inputs other, float dt) {
    nav.grounded = flight.onGround;
    if (s.hasImu) nav.imu(s.ax, s.ay, s.az, s.gx, s.gy, s.gz, dt);
    if (s.hasMag) nav.compass(s.mx, s.my, s.mz);
    if (s.hasBaro) nav.pressure(s.pa, s.baroDt);

    sinceFlight_ += dt;
    if (++n_ % FLIGHT_EVERY == 0) {
      other.gps = nav.gpsOk;
      other.still = nav.still;
      other.sats = gps.fix.sats;
      other.x = nav.x; other.y = nav.y; other.alt = nav.z;
      other.vx = nav.vx; other.vy = nav.vy; other.vz = nav.vz;
      other.heading = fmodf(nav.yaw / DEG + 360, 360);
      other.roll = nav.roll / DEG;
      other.pitch = nav.pitch / DEG;
      other.tilt = nav.tilt() / DEG;
      flight.update(other, sinceFlight_);
      sinceFlight_ = 0;
    }
    // Logic bay chạy thưa hơn, nên ở giữa hai lần thì điểm cần bám tự chạy tiếp theo vận tốc của nó
    Target t = flight.target;
    t.x += t.vx * sinceFlight_;
    t.y += t.vy * sinceFlight_;
    t.z += t.vz * sinceFlight_;
    control_.run(t, nav, dt, us);
  }

 private:
  Control control_;
  int n_ = 0;
  float sinceFlight_ = 0;
};
