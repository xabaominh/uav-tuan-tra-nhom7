// Chip Wokwi "thân UAV": đo xung PWM của 4 động cơ, tính lực và chuyển động của máy bay 4 cánh,
// rồi trả số đo qua I2C đúng thanh ghi của MPU6050 (0x68), HMC5883L (0x1E) và BMP180 (0x77).
// Firmware chỉ thấy số đo có nhiễu, không thấy vị trí thật.
// Chân SIM gửi vị trí thật cho chip GPS để nó tạo câu NMEA; chân này không nối vào ESP32.
//
// Trục: x đông, y bắc, z lên. roll > 0 nghiêng phải, pitch > 0 ngửa mũi, yaw thuận chiều kim đồng hồ từ hướng bắc.
#include "wokwi-api.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>

#define G 9.81f
#define RAD 0.01745329f
#define STEP_US 5000

// ---------- Mô hình vật lý (mo_phong/than_uav.py là bản Python của phần này) ----------

static const float MASS = 1.2f;             // kg
static const float T_MAX = 5.886f;          // N mỗi động cơ, tổng lực đẩy gấp đôi trọng lượng
static const float ARM = 0.16f;             // m, khoảng cách động cơ tới trục roll và pitch
static const float IXX = 0.015f, IZZ = 0.03f;
static const float YAW_TORQUE = 0.016f;     // mômen phản lực trên mỗi N lực đẩy
static const float DRAG = 0.25f;            // lực cản / khối lượng, 1/s
static const float MOTOR_TAU = 0.03f;       // s, độ trễ của động cơ
static const float MOTOR_GAIN[4] = {1.0f, 0.97f, 1.02f, 0.99f};    // động cơ thật không đều nhau

typedef struct {
  float x, y, z, vx, vy, vz;
  float roll, pitch, yaw, p, q, r;          // rad, rad/s
  float m[4];                               // mức ga thực tế 0..1
  float gustX, gustY, tr, tp;               // gió giật và mômen nhiễu
  float fF, fR, fU;                         // lực riêng theo trục thân, là thứ gia tốc kế đo được
} body_t;

static uint32_t seed = 2463534242u;
static float uniform(void) {
  seed ^= seed << 13; seed ^= seed >> 17; seed ^= seed << 5;
  return (float)(seed >> 8) / 16777216.0f;
}
static float noise(float sd) {              // gần chuẩn: tổng 12 số đều
  float s = -6;
  for (int i = 0; i < 12; i++) s += uniform();
  return s * sd;
}
static float limit(float v, float lo, float hi) { return v < lo ? lo : v > hi ? hi : v; }

static void body_step(body_t *b, const float cmd[4], float wind, float windDir, float hold, float dt) {
  float t[4], sum = 0;
  for (int i = 0; i < 4; i++) {
    b->m[i] += (cmd[i] - b->m[i]) * dt / MOTOR_TAU;
    t[i] = T_MAX * MOTOR_GAIN[i] * b->m[i] * b->m[i];
    sum += t[i];
  }
  // Gió giật dao động quanh gió trung bình, tỉ lệ với sức gió
  float k = dt / 1.5f, s = sqrtf(2 * k);
  b->gustX += -b->gustX * k + noise(0.2f * wind) * s;
  b->gustY += -b->gustY * k + noise(0.2f * wind) * s;
  b->tr += -b->tr * k + noise(0.3f + 0.1f * wind) * s;
  b->tp += -b->tp * k + noise(0.3f + 0.1f * wind) * s;

  float sr = sinf(b->roll), cr = cosf(b->roll), sp = sinf(b->pitch), cp = cosf(b->pitch);
  float sy = sinf(b->yaw), cy = cosf(b->yaw);
  float fx = sy * cp, fy = cy * cp, fz = sp;                       // trục mũi
  float ux0 = -sp * sy, uy0 = -sp * cy, uz0 = cp;
  float rx = cr * cy - sr * ux0, ry = -cr * sy - sr * uy0, rz = -sr * uz0;   // trục phải
  float ux = cr * ux0 + sr * cy, uy = cr * uy0 - sr * sy, uz = cr * uz0;     // trục lên

  float a = sum / MASS;
  float ax = a * ux - DRAG * (b->vx - wind * sinf(windDir) - b->gustX);
  float ay = a * uy - DRAG * (b->vy - wind * cosf(windDir) - b->gustY);
  float az = a * uz - DRAG * b->vz - G;
  if (b->z <= 0 && b->vz <= 0 && az <= 0) {        // đứng trên mặt đất
    ax = ay = az = 0;
    b->z = b->vx = b->vy = b->vz = 0;
    b->p = b->q = b->r = 0;
    if (hold <= 0) { b->roll *= 1 - 10 * dt; b->pitch *= 1 - 10 * dt; }
  } else {
    b->p += ((t[0] + t[2] - t[1] - t[3]) * ARM / IXX + b->tr - 0.5f * b->p) * dt;
    b->q += ((t[0] + t[1] - t[2] - t[3]) * ARM / IXX + b->tp - 0.5f * b->q) * dt;
    b->r += ((t[1] + t[2] - t[0] - t[3]) * YAW_TORQUE / IZZ - 0.5f * b->r) * dt;
  }
  if (hold > 0) {                                  // có tay giữ: nghiêng dần tới góc đã chỉnh
    b->p = limit((hold - b->roll) * 20, -5, 5);
    b->q = -b->pitch * 5;
    b->r = 0;
  }
  b->fF = ax * fx + ay * fy + (az + G) * fz;
  b->fR = ax * rx + ay * ry + (az + G) * rz;
  b->fU = ax * ux + ay * uy + (az + G) * uz;

  b->vx += ax * dt; b->vy += ay * dt; b->vz += az * dt;
  b->x += b->vx * dt; b->y += b->vy * dt; b->z += b->vz * dt;
  if (b->z < 0) b->z = b->vz = 0;
  sr = sinf(b->roll); cr = cosf(b->roll);
  float cpSafe = fmaxf(cosf(b->pitch), 0.1f), tn = sinf(b->pitch) / cpSafe;
  float w = b->q * sr + b->r * cr;
  b->roll = remainderf(b->roll + (b->p + tn * w) * dt, 2 * (float)M_PI);
  b->pitch = limit(b->pitch + (b->q * cr - b->r * sr) * dt, -1.5f, 1.5f);
  b->yaw = remainderf(b->yaw + w / cpSafe * dt, 2 * (float)M_PI);
}

// ---------- Cảm biến ----------

static const float GYRO_BIAS[3] = {1.2f, -0.8f, 0.5f};             // độ/s, firmware phải tự hiệu chuẩn

typedef struct {
  uint8_t reg[256], ptr;
} sensor_t;

typedef struct chip {
  body_t body;
  pin_t motor[4];
  uint64_t riseAt[4], seenAt[4];
  float cmd[4];
  uint32_t wind, windDir, hold;
  uart_dev_t sim;
  char line[96];
  int ticks;
  sensor_t mpu, mag, bmp, *bus;                                    // bus: cảm biến đang được gọi trên I2C
  bool first;
} chip_t;

static void put16(uint8_t *reg, int at, float v) {
  int16_t i = (int16_t)limit(roundf(v), -32768, 32767);
  reg[at] = (uint8_t)((uint16_t)i >> 8);
  reg[at + 1] = (uint8_t)i;
}

// MPU6050 gắn trục X về mũi, Y sang trái, Z lên trên
static void sample_mpu(chip_t *c, uint8_t *reg) {
  body_t *b = &c->body;
  float a = 16384.0f / (1 << ((reg[0x1C] >> 3) & 3)) / G;
  float g = 131.0f / (1 << ((reg[0x1B] >> 3) & 3));
  put16(reg, 0x3B, (b->fF + noise(0.05f)) * a);
  put16(reg, 0x3D, (-b->fR + noise(0.05f)) * a);
  put16(reg, 0x3F, (b->fU + noise(0.05f)) * a);
  put16(reg, 0x41, (25 - 36.53f) * 340);
  put16(reg, 0x43, (b->p / RAD + GYRO_BIAS[0] + noise(0.1f)) * g);
  put16(reg, 0x45, (-b->q / RAD + GYRO_BIAS[1] + noise(0.1f)) * g);
  put16(reg, 0x47, (-b->r / RAD + GYRO_BIAS[2] + noise(0.1f)) * g);
}

// Từ trường ở Hà Nội: khoảng 0,39 Gauss về hướng bắc và 0,25 Gauss cắm xuống đất
static void sample_mag(chip_t *c, uint8_t *reg) {
  body_t *b = &c->body;
  float sr = sinf(b->roll), cr = cosf(b->roll), sp = sinf(b->pitch), cp = cosf(b->pitch);
  float n = 0.39f, d = -0.25f, hF = n * cosf(b->yaw), hR = -n * sinf(b->yaw);
  float f = hF * cp + d * sp, u0 = -hF * sp + d * cp;
  float r = hR * cr - u0 * sr, u = u0 * cr + hR * sr;
  put16(reg, 0x03, (f + noise(0.004f)) * 1090);
  put16(reg, 0x05, (u + noise(0.004f)) * 1090);                    // thứ tự thanh ghi là X, Z, Y
  put16(reg, 0x07, (-r + noise(0.004f)) * 1090);
}

// Hệ số hiệu chuẩn lấy từ ví dụ trong tài liệu BMP180
enum { AC1 = 408, AC2 = -72, AC3 = -14383, AC4 = 32741, AC5 = 32757, AC6 = 23153,
       B1 = 6190, B2 = 4, MB = -32768, MC = -8711, MD = 2868, UT = 27898 };

static int32_t bmp_pressure(int32_t up, int oss) {
  int32_t x1 = (UT - AC6) * AC5 >> 15, x2 = (MC * 2048) / (x1 + MD), b6 = x1 + x2 - 4000;
  int32_t b3 = (((AC1 * 4 + ((B2 * (b6 * b6 >> 12) >> 11) + (AC2 * b6 >> 11))) << oss) + 2) / 4;
  uint32_t b4 = (uint32_t)AC4 * (uint32_t)((((AC3 * b6 >> 13) + (B1 * (b6 * b6 >> 12) >> 16) + 2) >> 2) + 32768) >> 15;
  uint32_t b7 = ((uint32_t)up - b3) * (50000u >> oss);
  int32_t p = b7 < 0x80000000u ? (b7 * 2) / b4 : (b7 / b4) * 2;
  x1 = ((p >> 8) * (p >> 8) * 3038) >> 16;
  x2 = (-7357 * p) >> 16;
  return p + ((x1 + x2 + 3791) >> 4);
}

static void bmp_start(chip_t *c, uint8_t ctrl) {
  uint8_t *reg = c->bmp.reg;
  if (ctrl == 0x2E) { put16(reg, 0xF6, UT); return; }
  int oss = ctrl >> 6;
  float p = 101325.0f * powf(1 - c->body.z / 44330.0f, 5.255f) + noise(3);
  int32_t lo = 0, hi = 65535 << oss;                               // tìm số đo thô cho ra áp suất này
  while (lo < hi) {
    int32_t mid = (lo + hi) / 2;
    if (bmp_pressure(mid, oss) < p) lo = mid + 1; else hi = mid;
  }
  uint32_t raw = (uint32_t)lo << (8 - oss);
  reg[0xF6] = raw >> 16; reg[0xF7] = raw >> 8; reg[0xF8] = raw;
}

// Wokwi chỉ cho mỗi chip một thiết bị trên cùng cặp chân I2C, nên nhận mọi địa chỉ rồi tự chọn cảm biến
static bool on_connect(void *user, uint32_t address, bool read) {
  chip_t *c = user;
  c->bus = address == 0x68 ? &c->mpu : address == 0x1E ? &c->mag : address == 0x77 ? &c->bmp : NULL;
  if (!c->bus) return false;
  c->first = true;
  return true;
}
static uint8_t on_read(void *user) {
  chip_t *c = user;
  return c->bus ? c->bus->reg[c->bus->ptr++] : 0xFF;
}
static bool on_write(void *user, uint8_t data) {
  chip_t *c = user;
  if (!c->bus) return false;
  if (c->first) {                                                  // byte đầu là số thanh ghi: chốt số đo mới
    c->first = false;
    c->bus->ptr = data;
    if (c->bus == &c->mpu) sample_mpu(c, c->mpu.reg);
    if (c->bus == &c->mag) sample_mag(c, c->mag.reg);
    return true;
  }
  uint8_t at = c->bus->ptr++;
  c->bus->reg[at] = data;
  if (c->bus == &c->bmp && at == 0xF4) bmp_start(c, data);
  return true;
}

// ---------- Nối với mạch ----------

static void on_motor(void *user, pin_t pin, uint32_t value) {
  chip_t *c = user;
  uint64_t now = get_sim_nanos();
  for (int i = 0; i < 4; i++) {
    if (c->motor[i] != pin) continue;
    if (value) { c->riseAt[i] = now; continue; }
    float us = (now - c->riseAt[i]) / 1000.0f;
    if (us < 2500) { c->cmd[i] = limit((us - 1000) / 1000, 0, 1); c->seenAt[i] = now; }
  }
}

static void on_step(void *user) {
  chip_t *c = user;
  uint64_t now = get_sim_nanos();
  for (int i = 0; i < 4; i++) if (now - c->seenAt[i] > 100000000ull) c->cmd[i] = 0;   // mất xung thì động cơ dừng
  body_t *b = &c->body;
  body_step(b, c->cmd, attr_read_float(c->wind), attr_read_float(c->windDir) * RAD,
            attr_read_float(c->hold) * RAD, STEP_US / 1e6f);
  if (++c->ticks % 20 == 0) {                                      // 10 lần mỗi giây
    int n = snprintf(c->line, sizeof c->line, "%d %d %d %d %d\n", (int)(b->x * 100), (int)(b->y * 100),
                     (int)(b->z * 100), (int)(b->vx * 100), (int)(b->vy * 100));
    uart_write(c->sim, (uint8_t *)c->line, n);
  }
  if (c->ticks % 400 == 0)
    printf("Than UAV: dong %.1f m, bac %.1f m, cao %.1f m, nghieng %.0f/%.0f do, ga %.0f %.0f %.0f %.0f %%\n",
           b->x, b->y, b->z, b->roll / RAD, b->pitch / RAD,
           b->m[0] * 100, b->m[1] * 100, b->m[2] * 100, b->m[3] * 100);
}

void chip_init(void) {
  chip_t *c = calloc(1, sizeof(chip_t));
  c->wind = attr_init_float("gio", 0);
  c->windDir = attr_init_float("huongGio", 90);
  c->hold = attr_init_float("nghieng", 0);

  const char *names[4] = {"M1", "M2", "M3", "M4"};
  const pin_watch_config_t watch = {.user_data = c, .edge = BOTH, .pin_change = on_motor};
  for (int i = 0; i < 4; i++) {
    c->motor[i] = pin_init(names[i], INPUT_PULLDOWN);
    pin_watch(c->motor[i], &watch);
  }

  const i2c_config_t i2c = {.user_data = c, .address = 0,
                            .scl = pin_init("SCL", INPUT_PULLUP), .sda = pin_init("SDA", INPUT_PULLUP),
                            .connect = on_connect, .read = on_read, .write = on_write};
  i2c_init(&i2c);
  c->mpu.reg[0x75] = 0x68;
  c->mag.reg[0x0A] = 'H'; c->mag.reg[0x0B] = '4'; c->mag.reg[0x0C] = '3';
  c->bmp.reg[0xD0] = 0x55;
  const int cal[11] = {AC1, AC2, AC3, AC4, AC5, AC6, B1, B2, MB, MC, MD};
  for (int i = 0; i < 11; i++) {
    c->bmp.reg[0xAA + 2 * i] = (uint8_t)(cal[i] >> 8);
    c->bmp.reg[0xAB + 2 * i] = (uint8_t)cal[i];
  }

  // Wokwi báo lỗi nếu bỏ trống rx (NO_PIN), nên trỏ tạm vào chân nguồn, không dùng tới
  const uart_config_t uart = {.tx = pin_init("SIM", INPUT_PULLUP), .rx = pin_init("VCC", INPUT), .baud_rate = 38400};
  c->sim = uart_init(&uart);
  const timer_config_t timer = {.user_data = c, .callback = on_step};
  timer_start(timer_init(&timer), STEP_US, true);
}
