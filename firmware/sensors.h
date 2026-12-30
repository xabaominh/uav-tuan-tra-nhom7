// Đọc MPU6050, HMC5883L và BMP180 trực tiếp qua thanh ghi I2C. Không có lệnh chờ,
// vì vòng giữ thăng bằng phải chạy đều 20 ms.
#pragma once
#include <math.h>
#include <stdint.h>

struct SensorData {
  bool hasImu = false, hasMag = false, hasBaro = false;
  float ax = 0, ay = 0, az = 0;       // m/s²
  float gx = 0, gy = 0, gz = 0;       // rad/s
  float mx = 0, my = 0, mz = 0;       // Gauss
  float pa = 0, baroDt = 0;           // Pa, giây từ lần đo trước
};

template <class Bus>
class Sensors {
 public:
  bool mpu = false, mag = false, bmp = false;

  explicit Sensors(Bus& bus) : bus_(bus) {}

  void begin() {
    uint8_t b[22];
    mpu = read(MPU, 0x75, b, 1) && b[0] == 0x68;
    if (mpu) {
      write(MPU, 0x6B, 0x01);         // thức dậy, lấy xung nhịp từ con quay
      write(MPU, 0x1A, 0x03);         // lọc thông thấp 44 Hz
      write(MPU, 0x1B, 0x08);         // con quay ±500 độ/s
      write(MPU, 0x1C, 0x10);         // gia tốc ±8 g
    }
    mag = read(MAG, 0x0A, b, 3) && b[0] == 'H' && b[1] == '4' && b[2] == '3';
    if (mag) {
      write(MAG, 0x00, 0x78);         // trung bình 8 mẫu, 75 Hz
      write(MAG, 0x01, 0x20);         // ±1,3 Gauss
      write(MAG, 0x02, 0x00);         // đo liên tục
    }
    bmp = read(BMP, 0xD0, b, 1) && b[0] == 0x55 && read(BMP, 0xAA, b, 22);
    if (bmp) {
      for (int i = 0; i < 11; i++) cal_[i] = (int16_t)(b[2 * i] << 8 | b[2 * i + 1]);
      write(BMP, 0xF4, 0x2E);         // đo nhiệt độ trước
    }
  }

  // Gọi mỗi 20 ms
  SensorData poll(float dt) {
    SensorData s;
    uint8_t b[14];
    if (mpu && read(MPU, 0x3B, b, 14)) {
      const float a = 9.81f / 4096, g = 0.01745329f / 65.5f;
      s.hasImu = true;
      s.ax = word(b) * a; s.ay = word(b + 2) * a; s.az = word(b + 4) * a;
      s.gx = word(b + 8) * g; s.gy = word(b + 10) * g; s.gz = word(b + 12) * g;
    }
    n_++;
    if (mag && n_ % 5 == 0 && read(MAG, 0x03, b, 6)) {        // thứ tự X, Z, Y
      s.hasMag = true;
      s.mx = word(b) / 1090.0f; s.mz = word(b + 2) / 1090.0f; s.my = word(b + 4) / 1090.0f;
    }
    baroAge_ += dt;
    if (bmp && n_ % 2 == 0) baro(s);                           // mỗi phép đo cần 26 ms
    return s;
  }

 private:
  enum { MPU = 0x68, MAG = 0x1E, BMP = 0x77, OSS = 3 };
  Bus& bus_;
  int32_t cal_[11] = {0}, b5_ = 0;
  uint32_t n_ = 0, baroN_ = 0;
  float baroAge_ = 0;

  static int16_t word(const uint8_t* b) { return (int16_t)(b[0] << 8 | b[1]); }

  void write(uint8_t dev, uint8_t reg, uint8_t v) {
    bus_.beginTransmission(dev);
    bus_.write(reg);
    bus_.write(v);
    bus_.endTransmission();
  }
  bool read(uint8_t dev, uint8_t reg, uint8_t* out, uint8_t n) {
    bus_.beginTransmission(dev);
    bus_.write(reg);
    if (bus_.endTransmission(false)) return false;
    if (bus_.requestFrom(dev, n) != n) return false;
    for (int i = 0; i < n; i++) out[i] = bus_.read();
    return true;
  }

  // Lấy kết quả của phép đo trước rồi ra lệnh đo tiếp. Cứ 50 lần đo áp suất thì đo lại nhiệt độ.
  void baro(SensorData& s) {
    uint8_t b[3];
    bool wasTemp = baroN_ % 51 == 0;
    if (!read(BMP, 0xF6, b, 3)) return;
    baroN_++;
    write(BMP, 0xF4, baroN_ % 51 == 0 ? 0x2E : 0x34 | OSS << 6);
    if (wasTemp) {
      int32_t x1 = ((b[0] << 8 | b[1]) - (uint16_t)cal_[5]) * (uint16_t)cal_[4] >> 15;
      b5_ = x1 + cal_[9] * 2048 / (x1 + cal_[10]);
      return;
    }
    int32_t up = (int32_t)(b[0] << 16 | b[1] << 8 | b[2]) >> (8 - OSS);
    s.pa = pascal(up);
    s.baroDt = baroAge_;
    s.hasBaro = true;
    baroAge_ = 0;
  }

  // Công thức bù nhiệt độ trong tài liệu BMP180
  float pascal(int32_t up) const {
    int32_t b6 = b5_ - 4000;
    int32_t x3 = (cal_[7] * (b6 * b6 >> 12) >> 11) + (cal_[1] * b6 >> 11);
    int32_t b3 = (((cal_[0] * 4 + x3) << OSS) + 2) / 4;
    x3 = ((cal_[2] * b6 >> 13) + (cal_[6] * (b6 * b6 >> 12) >> 16) + 2) >> 2;
    uint32_t b4 = (uint32_t)(uint16_t)cal_[3] * (uint32_t)(x3 + 32768) >> 15;
    uint32_t b7 = ((uint32_t)up - b3) * (50000u >> OSS);
    int32_t p = b7 < 0x80000000u ? b7 * 2 / b4 : b7 / b4 * 2;
    int32_t x1 = (p >> 8) * (p >> 8) * 3038 >> 16;
    return p + ((x1 + (-7357 * p >> 16) + 3791) >> 4);
  }
};
