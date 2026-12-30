// Logic bay của UAV: máy trạng thái, quỹ đạo cần bám và quy tắc an toàn.
// Quyết định dựa trên vị trí đo được (nav.h). Kết quả là `target`, để control.h lái động cơ bám theo.
// File này không gọi phần cứng nên có thể biên dịch và kiểm thử trên máy tính.
#pragma once
#include <stdint.h>
#include "control.h"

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
const float OBSTACLE_CM = 350;       // thấy vật gần hơn mức này thì né ngay
const float KEEP_CM = 200;           // không tiến lại gần vật cản hơn mức này
const float CLEAR_CM = 380;          // xa hơn mức này thì coi là thoáng
const float LINK_TIMEOUT_S = 10;     // mất kết nối bao lâu thì quay về
const float AVOID_TIMEOUT_S = 10;    // tránh lâu hơn mức này thì hạ cánh tại chỗ
const float MISSION_RADIUS_M = 2000; // điểm lộ trình xa nhất
const float FENCE_M = 2100;          // bay xa hơn mức này thì tự quay về
const float MOVE_TIMEOUT_S = 1;      // không có lệnh lái mới thì đứng yên
const float CRUISE_MS = 2.5;         // m/s khi bay theo lộ trình: nhanh hơn thì né không kịp trong 4 m HC-SR04 nhìn thấy
const float MANUAL_MS = 3;           // m/s khi lái tay
const float CLIMB_MS = 2;            // m/s lên, xuống
const float TOUCH_MS = 0.7;          // m/s khi hạ cánh ở dưới 3 m
const float ACCEL = 1.5;             // m/s² khi tăng tốc
const float BRAKE = 3;               // m/s² khi dừng lại, nằm trong giới hạn nghiêng 25 độ
const float SIGHT_BRAKE = 1;         // m/s² dùng để tính tốc độ còn kịp dừng trước vật cản
const float GPS_TIMEOUT_S = 2;       // mất GPS lâu hơn mức này thì hạ cánh tại chỗ
const float ARRIVE_M = 1.5;          // coi là đã tới điểm
const float DEFAULT_ALT = 15;        // m
const float MIN_ALT = 3, MAX_ALT = 50;
const float LOW_M = 0.5;             // lái tay mà thấp hơn mức này thì coi là đang ở sát đất (đo lệch tối đa 0,25 m)
const float LOW_TIMEOUT_S = 3;       // ở sát đất lâu hơn mức này mà không bay lên thì hạ cánh hẳn
const int32_t LATE_MS = 10000;       // lệnh tới muộn hơn mức này thì bỏ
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
  // Đo từ GPS, MPU6050, la bàn và áp suất, xem nav.h
  bool gps = false;
  int sats = 0;
  float x = 0, y = 0, alt = 0, vx = 0, vy = 0, vz = 0;  // m, m/s
  float heading = 0;       // độ
  bool still = true;       // nằm yên, không rơi và không quay
};

struct Event { const char* kind; const char* level; const char* message; LatLon pos; uint32_t id; };

// `at` là giờ gửi lệnh tính theo đồng hồ của UAV. Giờ ở tương lai nghĩa là lệnh gửi từ trước khi UAV khởi động lại.
inline bool tooLate(uint32_t at, uint32_t now) {
  int32_t late = (int32_t)(now - at);
  return late > LATE_MS || late < -LATE_MS;
}

class Flight {
 public:
  State state = IDLE;
  float x = 0, y = 0;      // vị trí đo được, mét so với điểm xuất phát: x hướng đông, y hướng bắc
  float alt = 0, heading = 0, speed = 0;
  bool onGround = true;
  Target target;           // điều bộ điều khiển phải bám theo
  int wp = 0, wpCount = 0;
  Inputs in;
  uint32_t eventId = 0;    // id của cảnh báo mới nhất. sketch.ino cho bắt đầu ở một số ngẫu nhiên

  explicit Flight(LatLon home) : home_(home) {}

  bool airborne() const { return state != IDLE && state != EMERGENCY; }

  LatLon pos() const {
    return {home_.lat + y / M_PER_DEG, home_.lon + x / (M_PER_DEG * cosHome())};
  }

  // Nhận lộ trình mới. Trả về nullptr nếu chấp nhận, ngược lại là lý do từ chối.
  const char* setMission(const LatLon* pts, int n, float altitude) {
    if (state != IDLE) return "Chỉ nhận lộ trình khi UAV đang chờ";
    if (n < 1 || n > MAX_WP) return "Lộ trình phải có từ 1 đến 16 điểm";
    float px[MAX_WP], py[MAX_WP];              // bị từ chối thì lộ trình đang giữ phải còn nguyên
    for (int i = 0; i < n; i++) {
      px[i] = (pts[i].lon - home_.lon) * M_PER_DEG * cosHome();
      py[i] = (pts[i].lat - home_.lat) * M_PER_DEG;
      if (hypot(px[i], py[i]) > MISSION_RADIUS_M) return "Có điểm cách nơi xuất phát hơn 2 km";
    }
    memcpy(wpX_, px, n * sizeof(float));
    memcpy(wpY_, py, n * sizeof(float));
    wpCount = n;
    wp = 0;
    targetAlt_ = clampf(altitude, MIN_ALT, MAX_ALT);
    return nullptr;
  }

  const char* command(const char* type) {
    if (!strcmp(type, "ESTOP")) { emergency("Người vận hành dừng khẩn cấp"); return nullptr; }
    if (!strcmp(type, "RESET")) {
      if (state != EMERGENCY) return "UAV không ở trạng thái khẩn cấp";
      if (!onGround) return "UAV chưa chạm đất";
      if (in.estop || in.tilt > TILT_LIMIT) return "Nguyên nhân khẩn cấp vẫn còn";
      state = IDLE;
      return nullptr;
    }
    if (state == EMERGENCY) return "UAV đang ở trạng thái khẩn cấp";
    if (!strcmp(type, "TAKEOFF")) {
      if (state != IDLE) return "UAV đang bay";
      if (in.battery <= BATT_TAKEOFF) return "Pin không đủ để cất cánh";
      if (in.tilt > TILT_LIMIT) return "UAV đang nghiêng quá mức";
      if (!in.gps) return "Chưa có tín hiệu GPS";
      wp = 0;
      linkLost_ = gpsLost_ = lowFor_ = 0;
      onGround = false;
      target = Target();
      target.motorsOn = true;
      target.x = in.x;
      target.y = in.y;
      target.yaw = in.heading * DEG;
      state = TAKEOFF;
      return nullptr;
    }
    if (state == IDLE) return "UAV chưa cất cánh";
    if (!strcmp(type, "LAND")) { state = LAND; return nullptr; }
    if (!strcmp(type, "RTL")) {
      if (state == LAND && in.battery < BATT_LAND) return "Pin quá thấp, phải hạ cánh tại chỗ";
      if (!in.gps) return NO_GPS;
      state = RTL;
      return nullptr;
    }
    if (in.battery < BATT_RTL) return "Pin yếu, UAV đang tự quay về";
    if (outside()) return "Ra ngoài phạm vi bay, UAV đang tự quay về";
    if (!in.gps) return NO_GPS;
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
    if (!in.gps) return NO_GPS;
    state = MANUAL;
    mvF_ = clampf(forward, -1, 1);
    mvR_ = clampf(right, -1, 1);
    mvU_ = clampf(up, -1, 1);
    mvY_ = clampf(yaw, -1, 1);
    moveAge_ = 0;
    return nullptr;
  }

  // Gọi 10 lần mỗi giây, dt tính bằng giây
  void update(const Inputs& inputs, float dt) {
    in = inputs;
    x = in.x;
    y = in.y;
    heading = in.heading;
    alt = onGround ? 0 : fmaxf(in.alt, 0);
    speed = onGround ? 0 : hypotf(in.vx, in.vy);
    safety(dt);
    target.vz = 0;
    float vx = 0, vy = 0;                      // vận tốc ngang mong muốn, mặc định là đứng yên
    switch (state) {
      case IDLE: break;
      case TAKEOFF:
        climb(targetAlt_, CLIMB_MS, dt);
        if (alt >= targetAlt_ - 0.3f) {
          clearMove();
          state = wp < wpCount ? PATROL : MANUAL;
        }
        break;
      case PATROL:
        climb(targetAlt_, CLIMB_MS, dt);
        if (blocked()) break;
        if (goTo(wpX_[wp], wpY_[wp], vx, vy, dt) && ++wp >= wpCount) {
          push("MISSION_DONE", "info", "Đã bay hết lộ trình, UAV quay về");
          state = RTL;
        }
        break;
      case AVOID: avoid(vx, vy, dt); break;
      case MANUAL: manual(vx, vy, dt); break;
      case RTL:
        if (hypotf(x, y) > ARRIVE_M) {
          if (target.z < MIN_ALT) climb(MIN_ALT, CLIMB_MS, dt);
          if (alt < MIN_ALT - 0.5f) break;     // lên đủ độ cao bay rồi mới đi ngang
          if (blocked()) break;
        }
        if (goTo(0, 0, vx, vy, dt)) {
          target.x = target.y = 0;             // hạ đúng điểm xuất phát
          state = LAND;
        }
        break;
      case LAND: land(dt); break;
      case EMERGENCY: break;
    }
    if (state == IDLE || state == EMERGENCY) {
      target = Target();                       // tắt động cơ
      if (!onGround) {
        stillFor_ = in.still ? stillFor_ + dt : 0;    // động cơ đã tắt mà không rơi nữa là đã nằm trên đất
        if (stillFor_ > 0.8f) touchDown();
      }
      return;
    }
    steer(vx, vy, dt);
  }

  // ESP32 gửi MQTT mà không biết bản tin có tới nơi không, nên giữ từng cảnh báo tới khi máy chủ báo đã nhận.
  bool nextEvent(Event& out) {             // cảnh báo tiếp theo chưa gửi
    if (evSent_ >= evCount_) return false;
    out = events_[evSent_++];
    return true;
  }

  void resendEvents() { evSent_ = 0; }

  void confirmEvent(uint32_t id) {
    for (int i = 0; i < evCount_; i++)
      if (events_[i].id == id) { dropEvent(i); return; }
  }

 private:
  static constexpr const char* NO_GPS = "Mất tín hiệu GPS, UAV chỉ hạ cánh tại chỗ được";
  LatLon home_;
  float wpX_[MAX_WP], wpY_[MAX_WP];
  float targetAlt_ = DEFAULT_ALT;
  float gpsLost_ = 0, stillFor_ = 0, linkLost_ = 0,
        clearFor_ = 0, avoidFor_ = 0, moveAge_ = 99, motionQuiet_ = 99, lowFor_ = 0;
  float mvF_ = 0, mvR_ = 0, mvU_ = 0, mvY_ = 0;
  float avoidHeading_ = 0;
  State resume_ = PATROL;
  Event events_[MAX_EVENTS];
  int evCount_ = 0, evSent_ = 0;           // đang giữ bao nhiêu, trong đó bao nhiêu cái đầu đã gửi

  double cosHome() const { return cos(home_.lat * M_PI / 180); }
  // Đang quay về thì phải vào hẳn trong 2 km mới nhận lái tay lại, tránh báo lặp ở mép
  bool outside() const { return hypotf(x, y) > (state == RTL ? MISSION_RADIUS_M : FENCE_M); }
  void clearMove() { mvF_ = mvR_ = mvU_ = mvY_ = 0; }

  void push(const char* type, const char* level, const char* msg) {
    if (evCount_ == MAX_EVENTS && evSent_) dropEvent(0);     // đầy thì bỏ cái cũ nhất đã gửi ít nhất một lần
    if (evCount_ < MAX_EVENTS) events_[evCount_++] = {type, level, msg, pos(), ++eventId};
  }

  void dropEvent(int i) {
    if (i < evSent_) evSent_--;
    for (evCount_--; i < evCount_; i++) events_[i] = events_[i + 1];
  }

  void emergency(const char* why, const char* kind = "EMERGENCY") {
    if (state == EMERGENCY) return;
    state = EMERGENCY;
    stillFor_ = 0;
    push(kind, "critical", why);
  }

  void touchDown() {
    onGround = true;
    alt = speed = stillFor_ = 0;
  }

  // Cho điểm cần bám chạy với vận tốc (vx, vy), tăng giảm từ từ vì máy bay thật không đổi vận tốc tức thì
  void steer(float vx, float vy, float dt) {
    target.holdXY = in.gps;
    float dx = vx - target.vx, dy = vy - target.vy, len = hypotf(dx, dy);
    float most = (state == AVOID || hypotf(vx, vy) < hypotf(target.vx, target.vy) ? BRAKE : ACCEL) * dt;
    if (len > most) { dx *= most / len; dy *= most / len; }
    target.vx += dx;
    target.vy += dy;
    target.ax = dx / dt;
    target.ay = dy / dt;
    target.x += target.vx * dt;
    target.y += target.vy * dt;
    // Gió mạnh giữ UAV lại hoặc vừa mất GPS thì điểm cần bám không được chạy quá xa
    float ex = target.x - x, ey = target.y - y, far = hypotf(ex, ey);
    if (!in.gps) { target.x = x; target.y = y; target.vx = target.vy = target.ax = target.ay = 0; }
    const float lead = in.distance < 400 ? 0.3f : 5;      // có vật cản thì không để điểm bám kéo UAV lao tới
    if (in.gps && far > lead) { target.x = x + ex * lead / far; target.y = y + ey * lead / far; }
  }

  void climb(float to, float ms, float dt) {
    float gap = to - target.z;
    target.vz = clampf(gap / dt, -ms, ms);
    target.z += target.vz * dt;
    target.z = clampf(target.z, in.alt - 2, in.alt + 2);
  }

  void land(float dt) {
    climb(in.alt - 2, in.alt > 3 ? CLIMB_MS : TOUCH_MS, dt);
    // Đã ra lệnh xuống thấp hơn hẳn mà máy bay không xuống nữa: chân đã chạm đất
    bool stuck = in.vz > -0.25f && in.alt - target.z > 1 && in.alt < 3;
    stillFor_ = stuck ? stillFor_ + dt : 0;
    if (stillFor_ > 0.7f) {
      touchDown();
      state = IDLE;
    }
  }

  // Quay mũi về phía điểm đến rồi mới bay, để HC-SR04 luôn nhìn về phía trước. Giảm tốc dần khi gần tới.
  bool goTo(float tx, float ty, float& vx, float& vy, float dt) {
    float dx = tx - x, dy = ty - y, d = hypotf(dx, dy);
    if (d < ARRIVE_M) return true;
    float want = atan2f(dx, dy);
    target.yaw = wrapPi(target.yaw + clampf(wrapPi(want - target.yaw), -dt, dt));
    if (fabsf(wrapPi(want - heading * DEG)) > 20 * DEG) return false;
    float v = fminf(fminf(CRUISE_MS, sqrtf(3 * d)), sightSpeed());
    vx = dx / d * v;
    vy = dy / d * v;
    return false;
  }

  // Tốc độ còn kịp dừng trong khoảng HC-SR04 đang thấy. Cảm biến chỉ nhìn được 4 m, trả về 400 là thoáng.
  float sightSpeed() const {
    if (in.distance >= 400) return MANUAL_MS;
    float room = in.distance / 100 - KEEP_CM / 100 - speed * 0.4f;     // trừ quãng đường trôi trước khi kịp hãm
    return sqrtf(2 * SIGHT_BRAKE * fmaxf(room, 0)) + 0.2f;
  }

  bool blocked() {
    if (in.distance >= OBSTACLE_CM) return false;
    resume_ = state;
    state = AVOID;
    clearFor_ = avoidFor_ = 0;
    avoidHeading_ = fmod(heading + 90, 360);
    target.x = x;                              // bỏ điểm đang bám ở phía trước, kẻo nó kéo UAV vào vật cản
    target.y = y;
    push("OBSTACLE", "warning", "Có vật cản phía trước, UAV đổi hướng");
    return true;
  }

  // Dạt ngang sang phải cho tới khi phía trước thoáng đủ 1 giây, đang quá gần vật thì vừa dạt vừa lùi.
  // Vật cản không hết thì hạ cánh, không dạt mãi.
  void avoid(float& vx, float& vy, float dt) {
    if (in.distance > CLEAR_CM) clearFor_ += dt; else clearFor_ = 0;
    if (clearFor_ >= 1) { state = resume_; return; }
    avoidFor_ += dt;
    if (avoidFor_ > AVOID_TIMEOUT_S) {
      push("AVOID_TIMEOUT", "critical", "Không tránh được vật cản sau 10 giây, UAV hạ cánh tại chỗ");
      state = LAND;
      return;
    }
    float h = avoidHeading_ * DEG, back = clampf((KEEP_CM - in.distance) / 100, 0, 1);
    vx = 2 * sinf(h) + back * cosf(h);
    vy = 2 * cosf(h) - back * sinf(h);
  }

  void manual(float& vx, float& vy, float dt) {
    moveAge_ += dt;
    if (moveAge_ > MOVE_TIMEOUT_S) clearMove();
    // Nhận lái tay lúc chưa rời đất hoặc vừa chạm đất mà không bay lên: hạ cánh hẳn, kẻo động cơ cứ quay
    lowFor_ = alt < LOW_M && mvU_ <= 0 ? lowFor_ + dt : 0;
    if (lowFor_ > LOW_TIMEOUT_S) {
      state = LAND;
      land(dt);
      return;
    }
    target.yaw = wrapPi(target.yaw + mvY_ * 60 * DEG * dt);
    float f = in.distance < KEEP_CM ? fminf(mvF_, 0) : mvF_;  // chặn tiến khi có vật cản
    f = fminf(f, sightSpeed() / MANUAL_MS);
    float len = hypotf(f, mvR_);
    if (len > 0.01f) {
      float dir = heading * DEG + atan2f(mvR_, f), v = fminf(len, 1) * MANUAL_MS;
      vx = v * sinf(dir);
      vy = v * cosf(dir);
    }
    // Đang thấp hơn 3 m (cất hoặc hạ cánh dở) thì giữ nguyên hoặc cho lên dần, không nhảy lên 3 m
    climb(clampf(target.z + mvU_ * CLIMB_MS * dt, fminf(target.z, MIN_ALT), MAX_ALT), CLIMB_MS, dt);
  }

  void safety(float dt) {
    if (in.estop) emergency("Nút dừng khẩn cấp trên UAV được nhấn");
    linkLost_ = in.link ? 0 : linkLost_ + dt;
    gpsLost_ = in.gps ? 0 : gpsLost_ + dt;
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
    if (gpsLost_ > GPS_TIMEOUT_S) {
      push("GPS_LOST", "critical", "Mất tín hiệu GPS, UAV hạ cánh tại chỗ");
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
