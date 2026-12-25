#include "cf_ws2812.h"
#include <stdlib.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "led_strip.h"
#include "sdkconfig.h"

static led_strip_handle_t s_strip;
static int s_count;

static uint8_t dim(uint8_t v) { return (uint16_t)v * CONFIG_CF_WS2812_BRIGHTNESS / 255; }

esp_err_t cf_ws2812_init(int gpio, int count)
{
    s_count = count;
    led_strip_config_t cfg = {.strip_gpio_num = gpio, .max_leds = count};
    led_strip_rmt_config_t rmt = {.resolution_hz = 10 * 1000 * 1000};
    ESP_ERROR_CHECK(led_strip_new_rmt_device(&cfg, &rmt, &s_strip));
    return led_strip_clear(s_strip);
}

void cf_ws2812_set(int i, uint8_t r, uint8_t g, uint8_t b) { if (i >= 0 && i < s_count) led_strip_set_pixel(s_strip, i, dim(r), dim(g), dim(b)); }
void cf_ws2812_show(void) { led_strip_refresh(s_strip); }
void cf_ws2812_clear(void) { led_strip_clear(s_strip); }

void cf_ws2812_fill(uint8_t r, uint8_t g, uint8_t b)
{
    for (int i = 0; i < s_count; i++) cf_ws2812_set(i, r, g, b);
    cf_ws2812_show();
}

void cf_ws2812_rainbow(int step_ms)
{
    static uint16_t hue;
    for (int i = 0; i < s_count; i++) {
        uint16_t h = (hue + i * 360 / (s_count ? s_count : 1)) % 360;
        uint8_t x = (uint8_t)(255 * (60 - abs((int)(h % 120) - 60)) / 60);
        uint8_t r = h < 120 ? 255 - x : h < 240 ? 0 : x;
        uint8_t g = h < 120 ? x : h < 240 ? 255 - x : 0;
        uint8_t b = h < 120 ? 0 : h < 240 ? x : 255 - x;
        cf_ws2812_set(i, r, g, b);
    }
    cf_ws2812_show();
    hue = (hue + 3) % 360;
    vTaskDelay(pdMS_TO_TICKS(step_ms));
}
