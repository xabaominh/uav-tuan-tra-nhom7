// Chip Wokwi giả lập module GPS NEO-6M: nhận vị trí thật từ thân UAV qua chân SIM,
// thêm sai số rồi gửi câu NMEA GGA và RMC 5 lần mỗi giây, 38400 baud, giống module thật.
#include "wokwi-api.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define HOME_LAT 21.063900          // trùng với firmware/config.h
#define HOME_LON 105.787900
#define M_PER_DEG 111320.0
#define PERIOD_US 200000
#define FIX_AFTER 10                // số chu kỳ chờ bắt vệ tinh sau khi bật hoặc có sóng lại

typedef struct {
  uart_dev_t uart;
  uint32_t lost;
  char in[96], out[256];
  int inLen, n, waited;
  float x, y, z, vx, vy;            // vị trí thật
  float ex, ey, ez;                 // sai số trôi chậm
} chip_t;

static uint32_t seed = 88172645u;
static float noise(float sd) {
  float s = -6;
  for (int i = 0; i < 12; i++) {
    seed ^= seed << 13; seed ^= seed >> 17; seed ^= seed << 5;
    s += (float)(seed >> 8) / 16777216.0f;
  }
  return s * sd;
}

static int sentence(char *out, const char *body) {
  uint8_t sum = 0;
  for (const char *p = body; *p; p++) sum ^= (uint8_t)*p;
  return sprintf(out, "$%s*%02X\r\n", body, sum);
}

static void to_nmea(char *out, double deg, int width) {     // ddmm.mmmmm
  long units = lround(deg * 60 * 100000);
  sprintf(out, "%0*ld%02ld.%05ld", width, units / 6000000, units / 100000 % 60, units % 100000);
}

static void on_byte(void *user, uint8_t byte) {
  chip_t *c = user;
  if (byte != '\n') {
    if (c->inLen < (int)sizeof c->in - 1) c->in[c->inLen++] = (char)byte;
    return;
  }
  c->in[c->inLen] = 0;
  c->inLen = 0;
  float v[5];
  char *p = c->in;
  for (int i = 0; i < 5; i++) {
    char *end;
    v[i] = strtol(p, &end, 10) / 100.0f;
    if (end == p) return;
    p = end;
  }
  c->x = v[0]; c->y = v[1]; c->z = v[2]; c->vx = v[3]; c->vy = v[4];
}

static void on_period(void *user) {
  chip_t *c = user;
  c->n++;
  c->waited = attr_read(c->lost) ? 0 : c->waited + 1;
  int sec = c->n / 5;
  char when[24], body[120];
  sprintf(when, "%02d%02d%02d.%02d", 9 + sec / 3600, sec / 60 % 60, sec % 60, c->n % 5 * 20);
  if (c->waited <= FIX_AFTER) {
    sprintf(body, "GPGGA,%s,,,,,0,00,99.9,,M,,M,,", when);
    int len = sentence(c->out, body);
    sprintf(body, "GPRMC,%s,V,,,,,,,301226,,,N", when);
    len += sentence(c->out + len, body);
    uart_write(c->uart, (uint8_t *)c->out, len);
    return;
  }
  // Sai số ngang khoảng 0,7 m, trôi trong khoảng 30 giây, cộng nhiễu nhỏ ở mỗi lần đo
  const float k = 0.2f / 30, s = sqrtf(2 * k);
  c->ex += -c->ex * k + noise(0.5f) * s;
  c->ey += -c->ey * k + noise(0.5f) * s;
  c->ez += -c->ez * k + noise(1.5f) * s;
  double x = c->x + c->ex + noise(0.05f), y = c->y + c->ey + noise(0.05f);
  char lat[20], lon[20];
  to_nmea(lat, HOME_LAT + y / M_PER_DEG, 2);
  to_nmea(lon, HOME_LON + x / (M_PER_DEG * cos(HOME_LAT * M_PI / 180)), 3);
  float vx = c->vx + noise(0.05f), vy = c->vy + noise(0.05f);
  float knots = hypotf(vx, vy) * 1.94384f;
  float course = fmodf(atan2f(vx, vy) * 57.29578f + 360, 360);

  sprintf(body, "GPGGA,%s,%s,N,%s,E,1,09,0.9,%.1f,M,-28.0,M,,", when, lat, lon, (double)(c->z + 8 + c->ez));
  int len = sentence(c->out, body);
  sprintf(body, "GPRMC,%s,A,%s,N,%s,E,%.2f,%.1f,301226,,,A", when, lat, lon, (double)knots, (double)course);
  len += sentence(c->out + len, body);
  uart_write(c->uart, (uint8_t *)c->out, len);
}

void chip_init(void) {
  chip_t *c = calloc(1, sizeof(chip_t));
  c->lost = attr_init("matSong", 0);
  const uart_config_t sim = {.user_data = c, .rx = pin_init("SIM", INPUT), .tx = NO_PIN,
                             .baud_rate = 115200, .rx_data = on_byte};
  uart_init(&sim);
  const uart_config_t out = {.tx = pin_init("TX", INPUT_PULLUP), .rx = NO_PIN, .baud_rate = 38400};
  c->uart = uart_init(&out);
  const timer_config_t timer = {.user_data = c, .callback = on_period};
  timer_start(timer_init(&timer), PERIOD_US, true);
}
