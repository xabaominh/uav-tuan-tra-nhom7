// Bộ điều khiển bay, chạy 50 lần mỗi giây. Các vòng lồng nhau:
//   vị trí -> vận tốc (PI) -> góc nghiêng -> tốc độ quay (PID) -> 4 động cơ
// Vòng ngoài dùng GPS, vòng trong dùng MPU6050. Không có vòng trong thì UAV lật ngay khi rời đất.
#pragma once
#include "nav.h"

// Điều logic bay muốn: điểm cần bám, vận tốc tới điểm đó, hướng mũi
struct Target {
  bool motorsOn = false;
  bool holdXY = true;             // false khi mất GPS: chỉ giữ thăng bằng và độ cao
  float x = 0, y = 0, z = 0;
  float vx = 0, vy = 0, vz = 0;
  float ax = 0, ay = 0;           // gia tốc của điểm cần bám, để nghiêng đúng lúc thay vì đợi bị tụt lại
  float yaw = 0;                  // rad
};

const float MASS_KG = 1.2f, MOTOR_MAX_N = 5.886f, ARM_M = 0.16f;
const float INERTIA_XY = 0.015f, INERTIA_Z = 0.03f, YAW_NM_PER_N = 0.016f;
const float MAX_TILT = 25 * DEG;
const int MOTOR_STOP_US = 1000, MOTOR_IDLE_US = 1100;

class Pid {
 public:
  Pid(float kp, float ki, float kd, float iMax) : kp_(kp), ki_(ki), kd_(kd), iMax_(iMax) {}
  void reset() { i_ = 0; first_ = true; }
  float run(float want, float got, float dt) {
    float e = want - got;
    i_ = clampf(i_ + e * ki_ * dt, -iMax_, iMax_);
    if (first_) { last_ = got; d_ = 0; first_ = false; }
    d_ += ((got - last_) / dt - d_) * 0.5f;        // đạo hàm theo số đo, có lọc nhiễu
    last_ = got;
    return kp_ * e + i_ - kd_ * d_;
  }

 private:
  float kp_, ki_, kd_, iMax_, i_ = 0, last_ = 0, d_ = 0;
  bool first_ = true;
};

class Control {
 public:
  // Ghi độ rộng xung (µs) cho 4 động cơ: trước trái, trước phải, sau trái, sau phải
  void run(const Target& t, const Nav& n, float dt, int us[4]) {
    if (!t.motorsOn) {
      rollRate_.reset(); pitchRate_.reset(); yawRate_.reset();
      ix_ = iy_ = iz_ = 0;
      for (int i = 0; i < 4; i++) us[i] = MOTOR_STOP_US;
      return;
    }

    // Vị trí -> vận tốc -> gia tốc ngang cần có
    float ax = ix_, ay = iy_;
    if (t.holdXY) {
      float cx = 0.9f * (t.x - n.x), cy = 0.9f * (t.y - n.y);
      shorten(cx, cy, 2.5f);
      float ex = t.vx + cx - n.vx, ey = t.vy + cy - n.vy;
      ix_ += 0.5f * ex * dt; iy_ += 0.5f * ey * dt;        // bù gió
      shorten(ix_, iy_, 3.5f);
      ax = t.ax + 1.8f * ex + ix_; ay = t.ay + 1.8f * ey + iy_;
    }
    shorten(ax, ay, GRAVITY * tanf(MAX_TILT));

    // Gia tốc ngang -> góc nghiêng: muốn tiến thì chúc mũi, muốn sang phải thì nghiêng phải
    float s = sinf(n.yaw), c = cosf(n.yaw);
    float wantPitch = -atanf((ax * s + ay * c) / GRAVITY);
    float wantRoll = atanf((ax * c - ay * s) / GRAVITY);

    // Độ cao -> tổng lực đẩy
    float vz = clampf(t.vz + 1.2f * (t.z - n.z), -2.5f, 3);
    iz_ = clampf(iz_ + 1.5f * (vz - n.vz) * dt, -3, 3);
    float az = clampf(4 * (vz - n.vz) + iz_, -5, 5);
    float level = fmaxf(cosf(n.roll) * cosf(n.pitch), 0.5f);
    float each = MASS_KG * (GRAVITY + az) / level / 4;

    // Góc -> tốc độ quay -> gia tốc góc
    float aRoll = rollRate_.run(clampf(3.5f * wrapPi(wantRoll - n.roll), -3, 3), n.p, dt);
    float aPitch = pitchRate_.run(clampf(3.5f * (wantPitch - n.pitch), -3, 3), n.q, dt);
    float aYaw = yawRate_.run(clampf(2 * wrapPi(t.yaw - n.yaw), -1, 1), n.r, dt);

    // Chia lực cho từng động cơ. Ưu tiên giữ thăng bằng, rồi mới tới độ cao, cuối cùng là xoay hướng.
    float fr = clampf(aRoll * INERTIA_XY / (4 * ARM_M), -1, 1);
    float fp = clampf(aPitch * INERTIA_XY / (4 * ARM_M), -1, 1);
    float fy = clampf(aYaw * INERTIA_Z / (4 * YAW_NM_PER_N), -0.8f, 0.8f);
    float spread = fabsf(fr) + fabsf(fp) + fabsf(fy);
    each = clampf(each, spread, MOTOR_MAX_N - spread);
    const float f[4] = {each + fr + fp - fy, each - fr + fp + fy, each + fr - fp + fy, each - fr - fp - fy};
    for (int i = 0; i < 4; i++) {
      float duty = sqrtf(clampf(f[i] / MOTOR_MAX_N, 0, 1));     // lực đẩy tỉ lệ bình phương mức ga
      us[i] = (int)clampf(1000 + 1000 * duty, MOTOR_IDLE_US, 2000);
    }
  }

 private:
  Pid rollRate_{8, 6, 0.15f, 6}, pitchRate_{8, 6, 0.15f, 6}, yawRate_{3, 1.5f, 0, 2};
  float ix_ = 0, iy_ = 0, iz_ = 0;

  static void shorten(float& a, float& b, float longest) {
    float len = hypotf(a, b);
    if (len > longest) { a *= longest / len; b *= longest / len; }
  }
};
