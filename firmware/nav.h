// Định vị: đọc câu NMEA của GPS và ghép GPS, MPU6050, la bàn, áp suất thành vị trí, vận tốc, góc nghiêng.
// Trục: x đông, y bắc, z lên (mét so với điểm xuất phát). roll > 0 nghiêng phải, pitch > 0 ngửa mũi.
#pragma once
#include <math.h>
#include <stdlib.h>
#include <string.h>

const float GRAVITY = 9.81f;
const double M_PER_DEG = 111320.0;
const float DEG = 0.01745329f;

inline float clampf(float v, float lo, float hi) { return v < lo ? lo : v > hi ? hi : v; }
inline float wrapPi(float a) { return remainderf(a, 2 * (float)M_PI); }

struct GpsFix {
  bool valid = false;
  double lat = 0, lon = 0;
  float speed = 0, course = 0;    // m/s, độ
  int sats = 0;
};

// Nhận từng ký tự từ UART. feed() trả về true khi vừa đọc xong một câu RMC đúng mã kiểm tra.
class NmeaParser {
 public:
  GpsFix fix;

  bool feed(char c) {
    if (c == '$') { len_ = 0; return false; }
    if (c != '\n') {
      if (len_ < (int)sizeof line_ - 1) line_[len_++] = c;
      return false;
    }
    line_[len_] = 0;
    len_ = 0;
    char* star = strchr(line_, '*');
    if (!star) return false;
    unsigned char sum = 0;
    for (char* p = line_; p < star; p++) sum ^= (unsigned char)*p;
    if (sum != strtol(star + 1, nullptr, 16)) return false;    // câu bị lỗi đường truyền thì bỏ
    *star = 0;

    char* f[16];
    int n = 0;
    for (char* p = line_; p && n < 16; n++) {
      f[n] = p;
      p = strchr(p, ',');
      if (p) *p++ = 0;
    }
    if (n > 7 && !strcmp(f[0] + 2, "GGA")) { fix.sats = atoi(f[7]); return false; }
    if (n < 9 || strcmp(f[0] + 2, "RMC")) return false;
    fix.valid = f[2][0] == 'A';
    if (fix.valid) {
      fix.lat = degrees(f[3], f[4][0] == 'S');
      fix.lon = degrees(f[5], f[6][0] == 'W');
      fix.speed = atof(f[7]) / 1.94384f;
      fix.course = atof(f[8]);
    }
    return true;
  }

 private:
  char line_[100];
  int len_ = 0;

  static double degrees(const char* s, bool negative) {        // dddmm.mmmmm sang độ
    double v = atof(s);
    int d = (int)(v / 100);
    v = d + (v - d * 100) / 60;
    return negative ? -v : v;
  }
};

class Nav {
 public:
  float x = 0, y = 0, z = 0, vx = 0, vy = 0, vz = 0;
  float roll = 0, pitch = 0, yaw = 0;       // rad
  float p = 0, q = 0, r = 0;                // tốc độ quay: nghiêng phải, ngửa mũi, xoay phải (rad/s)
  bool gpsOk = false;
  bool grounded = true;                     // đang đậu: tự hiệu chuẩn con quay và mốc độ cao
  bool still = true;                        // nằm yên: gia tốc đúng bằng 1 g và không quay
  float baroAlt = 0;

  Nav(double homeLat, double homeLon) : lat0_(homeLat), lon0_(homeLon), cos_(cos(homeLat * M_PI / 180)) {}

  float tilt() const { return acosf(clampf(cosf(roll) * cosf(pitch), -1, 1)); }

  // Gia tốc (m/s²) và tốc độ góc (rad/s) theo trục MPU6050: X về mũi, Y sang trái, Z lên trên
  void imu(float ax, float ay, float az, float gx, float gy, float gz, float dt) {
    gpsAge_ += dt;
    if (gpsAge_ > 1) gpsOk = false;
    if (grounded) {
      float k = fminf(dt / 0.5f, 1);
      // Đang bị xoay thì không phải lúc hiệu chuẩn; độ lệch của MPU6050 thường dưới 5 độ/s
      if (fabsf(gx) < 0.1f && fabsf(gy) < 0.1f && fabsf(gz) < 0.1f) {
        bias_[0] += (gx - bias_[0]) * k;
        bias_[1] += (gy - bias_[1]) * k;
        bias_[2] += (gz - bias_[2]) * k;
      }
    }
    p = gx - bias_[0];
    q = -(gy - bias_[1]);
    r = -(gz - bias_[2]);

    // Bộ lọc bù: con quay cho góc tức thời, gia tốc kế kéo về từ từ để không trôi
    float sr = sinf(roll), cr = cosf(roll), cp = fmaxf(cosf(pitch), 0.1f), w = q * sr + r * cr;
    roll = wrapPi(roll + (p + sinf(pitch) / cp * w) * dt);
    pitch = clampf(pitch + (q * cr - r * sr) * dt, -1.5f, 1.5f);
    yaw = wrapPi(yaw + w / cp * dt);
    float len = sqrtf(ax * ax + ay * ay + az * az);
    still = fabsf(len - GRAVITY) < 0.6f && fabsf(p) + fabsf(q) + fabsf(r) < 0.15f;
    if (fabsf(len - GRAVITY) < 0.2f * GRAVITY) {
      float k = dt / (grounded ? 0.3f : 10);
      roll = wrapPi(roll + wrapPi(atan2f(ay, az) - roll) * k);
      pitch += (atan2f(ax, hypotf(ay, az)) - pitch) * k;
    }
    if (grounded) { vx = vy = vz = z = azBias_ = 0; return; }

    // Đổi gia tốc sang trục mặt đất rồi tích phân, GPS và áp suất sửa sai số tích lũy
    sr = sinf(roll); cr = cosf(roll);
    float sp = sinf(pitch), c = cosf(pitch);
    float up0 = az * cr + ay * sr;                 // phần dọc theo trục lên sau khi bỏ góc roll
    float right = az * sr - ay * cr;
    float fwd = ax * c - up0 * sp;
    float awz = ax * sp + up0 * c - GRAVITY + azBias_;
    float awx = fwd * sinf(yaw) + right * cosf(yaw), awy = fwd * cosf(yaw) - right * sinf(yaw);
    vx += awx * dt; vy += awy * dt; vz += awz * dt;
    x += vx * dt; y += vy * dt; z += vz * dt;
  }

  // Từ trường theo trục MPU6050, đã bù nghiêng. Bỏ qua độ lệch từ (ở Hà Nội khoảng 1 đến 2 độ).
  void compass(float mx, float my, float mz) {
    float sr = sinf(roll), cr = cosf(roll), sp = sinf(pitch), cp = cosf(pitch);
    float hF = mx * cp - (my * sr + mz * cr) * sp, hR = mz * sr - my * cr;
    float err = wrapPi(atan2f(-hR, hF) - yaw);
    yaw = wrapPi(yaw + err * (grounded ? 0.5f : 0.05f));
  }

  void gps(const GpsFix& f) {
    if (!f.valid) { gpsOk = false; return; }
    double gx, gy;
    toMetres(f.lat, f.lon, gx, gy);
    if (!gpsOk) { x = gx; y = gy; }                // vừa có tín hiệu: nhận luôn vị trí mới
    gpsOk = true;
    gpsAge_ = 0;
    x += (gx - x) * 0.25f;
    y += (gy - y) * 0.25f;
    if (grounded) return;
    vx += (f.speed * sinf(f.course * DEG) - vx) * 0.35f;
    vy += (f.speed * cosf(f.course * DEG) - vy) * 0.35f;
  }

  void pressure(float pa, float dt) {
    float h = 44330 * (1 - powf(pa / 101325, 0.1903f));
    if (grounded) {
      ground_ += (h - ground_) * (baroSeen_ ? fminf(dt / 2, 1) : 1);
      baroSeen_ = true;
      baroAlt = h - ground_;
      return;
    }
    baroAlt = h - ground_;
    float e = baroAlt - z;
    z += 1.5f * e * dt;
    vz += 0.8f * e * dt;
    azBias_ += 0.1f * e * dt;
  }

  void toMetres(double lat, double lon, double& mx, double& my) const {
    mx = (lon - lon0_) * M_PER_DEG * cos_;
    my = (lat - lat0_) * M_PER_DEG;
  }

 private:
  double lat0_, lon0_, cos_;
  float bias_[3] = {0, 0, 0}, azBias_ = 0, ground_ = 0, gpsAge_ = 99;
  bool baroSeen_ = false;
};
