#pragma once
#include <stdint.h>
#include "esp_err.h"
esp_err_t cf_ws2812_init(int gpio, int count);
void cf_ws2812_set(int index, uint8_t r, uint8_t g, uint8_t b);
void cf_ws2812_fill(uint8_t r, uint8_t g, uint8_t b);
void cf_ws2812_show(void);
void cf_ws2812_clear(void);
void cf_ws2812_rainbow(int step_ms);
