// Phần API chip của Wokwi mà hai chip của nhóm dùng, do tests/sim.cpp cài đặt khi kiểm thử trên máy tính.
#pragma once
#include <stdbool.h>
#include <stdint.h>
#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif
#ifdef __cplusplus
extern "C" {
#endif
enum { INPUT = 0, OUTPUT = 1, INPUT_PULLUP = 2, INPUT_PULLDOWN = 3 };
enum { RISING = 1, FALLING = 2, BOTH = 3 };
typedef int32_t pin_t;
#define NO_PIN ((pin_t)-1)
typedef uint32_t i2c_dev_t, uart_dev_t, wokwi_timer_t;
typedef struct { void *user_data; uint32_t edge; void (*pin_change)(void *, pin_t, uint32_t); } pin_watch_config_t;
typedef struct {
  void *user_data; uint32_t address; pin_t scl, sda;
  bool (*connect)(void *, uint32_t, bool);
  uint8_t (*read)(void *);
  bool (*write)(void *, uint8_t);
  void (*disconnect)(void *);
} i2c_config_t;
typedef struct {
  void *user_data; pin_t rx, tx; uint32_t baud_rate;
  void (*rx_data)(void *, uint8_t);
  void (*write_done)(void *);
} uart_config_t;
typedef struct { void *user_data; void (*callback)(void *); } timer_config_t;
pin_t pin_init(const char *name, uint32_t mode);
bool pin_watch(pin_t pin, const pin_watch_config_t *config);
uint32_t attr_init(const char *name, uint32_t value);
uint32_t attr_init_float(const char *name, float value);
uint32_t attr_read(uint32_t id);
float attr_read_float(uint32_t id);
i2c_dev_t i2c_init(const i2c_config_t *config);
uart_dev_t uart_init(const uart_config_t *config);
bool uart_write(uart_dev_t uart, uint8_t *buffer, uint32_t count);
wokwi_timer_t timer_init(const timer_config_t *config);
void timer_start(wokwi_timer_t timer, uint32_t micros, bool repeat);
uint64_t get_sim_nanos(void);
#ifdef __cplusplus
}
#endif
