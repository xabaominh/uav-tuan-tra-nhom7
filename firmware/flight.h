// Logic bay của UAV: máy trạng thái, mô hình chuyển động và quy tắc an toàn.
// File này không gọi phần cứng nên có thể biên dịch và kiểm thử trên máy tính.
#pragma once
#include <math.h>
#include <stdint.h>
#include <string.h>

enum State { IDLE, TAKEOFF, PATROL, AVOID, MANUAL, RTL, LAND, EMERGENCY };

inline const char* stateName(State s) {
  static const char* names[] = {"IDLE", "TAKEOFF", "PATROL", "AVOID",
                                "MANUAL", "RTL", "LAND", "EMERGENCY"};
  return names[s];
}

// Ngưỡng an toàn và tham số bay
const float BATT_TAKEOFF = 30;       // % pin tối thiểu để cất cánh
const float BATT_RTL = 20;           // % pin tự quay về
const float BATT_LAND = 10;          // % pin hạ cánh tại chỗ
const float TILT_LIMIT = 60;         // độ
const float OBSTACLE_CM = 50;        // gần hơn mức này thì tránh
const float CLEAR_CM = 80;           // xa hơn mức này thì coi là thoáng
const float LINK_TIMEOUT_S = 10;     // mất kết nối bao lâu thì quay về
const float AVOID_TIMEOUT_S = 10;    // tránh lâu hơn mức này thì hạ cánh tại chỗ
const float MISSION_RADIUS_M = 2000; // điểm lộ trình xa nhất
const float FENCE_M = 2100;          // bay xa hơn mức này thì tự quay về
const float MOVE_TIMEOUT_S = 1;      // không có lệnh lái mới thì đứng yên
const float CRUISE_MS = 5;           // m/s khi bay theo lộ trình
const float MANUAL_MS = 4;           // m/s khi lái tay
const float CLIMB_MS = 2;            // m/s lên, xuống
const float ARRIVE_M = 1.5;          // coi là đã tới điểm
const float DEFAULT_ALT = 15;        // m
const float MIN_ALT = 3, MAX_ALT = 50;
const int MAX_WP = 16;
const int MAX_EVENTS = 8;

struct LatLon { double lat, lon; };

struct Inputs {
  float battery = 100;     // %
  float distance = 400;    // cm
  float pitch = 0, roll = 0, tilt = 0;  // độ
  bool motion = false;     // PIR
  bool estop = false;      // nút dừng khẩn cấp
  bool link = true;        // đang nối với broker
};

struct Event { const char* kind; const char* level; const char* message; LatLon pos; };

class Flight {
 public:
  State state = IDLE;
  double x = 0, y = 0;     // mét so với điểm xuất phát: x hướng đông, y hướng bắc
  float alt = 0, heading = 0, speed = 0;
  int wp = 0, wpCount = 0;
  Inputs in;

  explicit Flight(LatLon home) : home_(home) {}

  bool airborne() const { return state != IDLE && state != EMERGENCY; }

  LatLon pos() const {
    return {home_.lat + y / M_PER_DEG, home_.lon + x / (M_PER_DEG * cosHome())};
  }

  // Nhận lộ trình mới. Trả về nullptr nếu chấp nhận, ngược lại là lý do từ chối.
  const char* setMission(const LatLon* pts, int n, float altitude) {
    if (state != IDLE) return "Chỉ nhận lộ trình khi UAV đang chờ";
    if (n < 1 || n > MAX_WP) return "Lộ trình phải có từ 1 đến 16 điểm";
    for (int i = 0; i < n; i++) {
      wpX_[i] = (pts[i].lon - home_.lon) * M_PER_DEG * cosHome();
      wpY_[i] = (pts[i].lat - home_.lat) * M_PER_DEG;
      if (hypot(wpX_[i], wpY_[i]) > MISSION_RADIUS_M) return "Có điểm cách nơi xuất phát hơn 2 km";
    }
    wpCount = n;
    wp = 0;
    targetAlt_ = clampf(altitude, MIN_ALT, MAX_ALT);
    return nullptr;
  }

  const char* command(const char* type) {
    if (!strcmp(type, "ESTOP")) { emergency("Người vận hành dừng khẩn cấp"); return nullptr; }
    if (!strcmp(type, "RESET")) {
      if (state != EMERGENCY) return "UAV không ở trạng thái khẩn cấp";
      if (alt > 0) return "UAV chưa chạm đất";
      if (in.estop || in.tilt > TILT_LIMIT) return "Nguyên nhân khẩn cấp vẫn còn";
      state = IDLE;
      return nullptr;
    }
    if (state == EMERGENCY) return "UAV đang ở trạng thái khẩn cấp";
    if (!strcmp(type, "TAKEOFF")) {
      if (state != IDLE) return "UAV đang bay";
      if (in.battery <= BATT_TAKEOFF) return "Pin không đủ để cất cánh";
      if (in.tilt > TILT_LIMIT) return "UAV đang nghiêng quá mức";
      wp = 0;
      linkLost_ = 0;
      state = TAKEOFF;
      return nullptr;
    }
    if (state == IDLE) return "UAV chưa cất cánh";
    if (!strcmp(type, "LAND")) { state = LAND; return nullptr; }
    if (!strcmp(type, "RTL")) {
      if (state == LAND && in.battery < BATT_LAND) return "Pin quá thấp, phải hạ cánh tại chỗ";
      state = RTL;
      return nullptr;
    }
    if (in.battery < BATT_RTL) return "Pin yếu, UAV đang tự quay về";
    if (outside()) return "Ra ngoài phạm vi bay, UAV đang tự quay về";
    if (!strcmp(type, "START_PATROL")) {
      if (wp >= wpCount) return "Không còn điểm tuần tra";
      state = alt < targetAlt_ - 0.5f ? TAKEOFF : PATROL;
      return nullptr;
    }
    return "Lệnh không hợp lệ";
  }

  // Lệnh lái tay, mỗi trục từ -1 đến 1. UAV tự chuyển sang chế độ lái tay.
  const char* manualMove(float forward, float right, float up, float yaw) {
    if (state == EMERGENCY) return "UAV đang ở trạng thái khẩn cấp";
    if (state == IDLE) return "UAV chưa cất cánh";
    if (in.battery < BATT_RTL) return "Pin yếu, UAV đang tự quay về";
    if (outside()) return "Ra ngoài phạm vi bay, UAV đang tự quay về";
    state = MANUAL;
    mvF_ = clampf(forward, -1, 1);
    mvR_ = clampf(right, -1, 1);
    mvU_ = clampf(up, -1, 1);
    mvY_ = clampf(yaw, -1, 1);
    moveAge_ = 0;
    return nullptr;
  }

  // Gọi đều đặn, dt tính bằng giây
  void update(const Inputs& inputs, float dt) {
    in = inputs;
    safety(dt);
    speed = 0;
    switch (state) {
      case IDLE: break;
      case TAKEOFF:
        alt = approach(alt, targetAlt_, CLIMB_MS * dt);
        if (alt >= targetAlt_) {
          clearMove();
          state = wp < wpCount ? PATROL : MANUAL;
        }
        break;
      case PATROL:
        if (blocked()) break;
        if (goTo(wpX_[wp], wpY_[wp], dt) && ++wp >= wpCount) {
          push("MISSION_DONE", "info", "Đã bay hết lộ trình, UAV quay về");
          state = RTL;
        }
        break;
      case AVOID: avoid(dt); break;
      case MANUAL: manual(dt); break;
      case RTL:
        if (hypot(x, y) > ARRIVE_M && blocked()) break;
        if (goTo(0, 0, dt)) state = LAND;
        break;
      case LAND:
        alt = approach(alt, 0, CLIMB_MS * dt);
        if (alt <= 0) state = IDLE;
        break;
      case EMERGENCY:
        alt = approach(alt, 0, 10 * dt);
        break;
    }
  }

  bool popEvent(Event& out) {
    if (!evCount_) return false;
    out = events_[0];
    for (int i = 1; i < evCount_; i++) events_[i - 1] = events_[i];
    evCount_--;
    return true;
  }

  // Mức ga 0..180 cho 4 động cơ: trước trái, trước phải, sau trái, sau phải
  void motors(int out[4]) const {
    if (!airborne()) { out[0] = out[1] = out[2] = out[3] = 0; return; }
    float base = state == TAKEOFF ? 120 : state == LAND ? 70 : 90;
    float p = clampf(in.pitch, -30, 30), r = clampf(in.roll, -30, 30);
    out[0] = (int)(base + p + r);
    out[1] = (int)(base + p - r);
    out[2] = (int)(base - p + r);
    out[3] = (int)(base - p - r);
  }

 private:
  static constexpr double M_PER_DEG = 111320.0;
  LatLon home_;
  double wpX_[MAX_WP], wpY_[MAX_WP];
  float targetAlt_ = DEFAULT_ALT;
  float linkLost_ = 0, clearFor_ = 0, avoidFor_ = 0, moveAge_ = 99, motionQuiet_ = 99;
  float mvF_ = 0, mvR_ = 0, mvU_ = 0, mvY_ = 0;
  float avoidHeading_ = 0;
  State resume_ = PATROL;
  Event events_[MAX_EVENTS];
  int evCount_ = 0;

  double cosHome() const { return cos(home_.lat * M_PI / 180); }
  static float clampf(float v, float lo, float hi) { return v < lo ? lo : v > hi ? hi : v; }
  static float approach(float v, float target, float step) {
    return v < target ? fminf(v + step, target) : fmaxf(v - step, target);
  }
  // Đang quay về thì phải vào hẳn trong 2 km mới nhận lái tay lại, tránh báo lặp ở mép
  bool outside() const { return hypot(x, y) > (state == RTL ? MISSION_RADIUS_M : FENCE_M); }
  void clearMove() { mvF_ = mvR_ = mvU_ = mvY_ = 0; }

  void push(const char* type, const char* level, const char* msg) {
    if (evCount_ < MAX_EVENTS) events_[evCount_++] = {type, level, msg, pos()};
  }

  void emergency(const char* why, const char* kind = "EMERGENCY") {
    if (state == EMERGENCY) return;
    state = EMERGENCY;
    push(kind, "critical", why);
  }

  void step(float dirDeg, float ms, float dt) {
    x += sin(dirDeg * M_PI / 180) * ms * dt;
    y += cos(dirDeg * M_PI / 180) * ms * dt;
    speed = ms;
  }

  bool goTo(double tx, double ty, float dt) {
    double d = hypot(tx - x, ty - y);
    if (d < ARRIVE_M) return true;
    heading = fmod(atan2(tx - x, ty - y) * 180 / M_PI + 360, 360);
    step(heading, fminf(CRUISE_MS, d / dt), dt);
    return false;
  }

  bool blocked() {
    if (in.distance >= OBSTACLE_CM) return false;
    resume_ = state;
    state = AVOID;
    clearFor_ = avoidFor_ = 0;
    avoidHeading_ = fmod(heading + 90, 360);
    push("OBSTACLE", "warning", "Có vật cản phía trước, UAV đổi hướng");
    return true;
  }

  // Dạt ngang sang phải cho tới khi phía trước thoáng đủ 1 giây.
  // Vật cản không hết thì hạ cánh, không dạt mãi.
  void avoid(float dt) {
    if (in.distance > CLEAR_CM) clearFor_ += dt; else clearFor_ = 0;
    if (clearFor_ >= 1) { state = resume_; return; }
    avoidFor_ += dt;
    if (avoidFor_ > AVOID_TIMEOUT_S) {
      push("AVOID_TIMEOUT", "critical", "Không tránh được vật cản sau 10 giây, UAV hạ cánh tại chỗ");
      state = LAND;
      return;
    }
    step(avoidHeading_, 2, dt);
  }

  void manual(float dt) {
    moveAge_ += dt;
    if (moveAge_ > MOVE_TIMEOUT_S) clearMove();
    heading = fmod(heading + mvY_ * 60 * dt + 360, 360);
    float f = in.distance < OBSTACLE_CM ? fminf(mvF_, 0) : mvF_;  // chặn tiến khi có vật cản
    float len = hypotf(f, mvR_);
    if (len > 0.01f) {
      float dir = heading + atan2f(mvR_, f) * 180 / M_PI;
      step(dir, fminf(len, 1) * MANUAL_MS, dt);
    }
    // Đang thấp hơn 3 m (cất hoặc hạ cánh dở) thì giữ nguyên hoặc cho lên dần, không nhảy lên 3 m
    alt = clampf(alt + mvU_ * CLIMB_MS * dt, fminf(alt, MIN_ALT), MAX_ALT);
  }

  void safety(float dt) {
    if (in.estop) emergency("Nút dừng khẩn cấp trên UAV được nhấn");
    linkLost_ = in.link ? 0 : linkLost_ + dt;
    if (!airborne()) return;

    if (in.tilt > TILT_LIMIT) { emergency("UAV nghiêng quá 60 độ, có thể đã va chạm", "CRASH"); return; }

    motionQuiet_ += dt;
    if (in.motion) {
      if (motionQuiet_ > 5) push("INTRUDER", "critical", "Phát hiện người trong khu vực tuần tra");
      motionQuiet_ = 0;
    }

    if (state == LAND) return;
    if (in.battery < BATT_LAND) {
      push("LOW_BATTERY", "critical", "Pin dưới 10%, UAV hạ cánh tại chỗ");
      state = LAND;
      return;
    }
    bool returning = state == RTL || (state == AVOID && resume_ == RTL);
    if (returning) return;
    if (in.battery < BATT_RTL) {
      push("LOW_BATTERY", "warning", "Pin dưới 20%, UAV tự quay về");
      state = RTL;
    } else if (linkLost_ > LINK_TIMEOUT_S) {
      push("LINK_LOST", "warning", "Mất kết nối quá 10 giây, UAV tự quay về");
      state = RTL;
    } else if (outside()) {
      push("GEOFENCE", "warning", "Ra ngoài phạm vi bay 2 km, UAV tự quay về");
      state = RTL;
    }
  }
};
