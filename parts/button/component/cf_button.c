#include "cf_button.h"
#include <stdlib.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "sdkconfig.h"

typedef struct { int gpio; cf_button_cb_t cb; } ctx_t;

static void task(void *arg)
{
    ctx_t *c = arg;
    int stable = 1, last = 1, held_ms = 0, same_ms = 0;
    bool long_sent = false;
    while (1) {
        int v = gpio_get_level(c->gpio);
        same_ms = (v == last) ? same_ms + 10 : 0;
        last = v;
        if (same_ms >= 30 && v != stable) {  /* 去弹跳: 30 ms 稳定才算 */
            stable = v;
            if (stable == 0) { held_ms = 0; long_sent = false; }
            else if (!long_sent) c->cb(CF_BUTTON_SHORT);
        }
        if (stable == 0) {
            held_ms += 10;
            if (!long_sent && held_ms >= CONFIG_CF_BUTTON_LONG_MS) { long_sent = true; c->cb(CF_BUTTON_LONG); }
        }
        vTaskDelay(pdMS_TO_TICKS(10));
    }
}

esp_err_t cf_button_start(int gpio, cf_button_cb_t cb)
{
    gpio_config_t io = {.pin_bit_mask = 1ULL << gpio, .mode = GPIO_MODE_INPUT, .pull_up_en = GPIO_PULLUP_ENABLE};
    ESP_ERROR_CHECK(gpio_config(&io));
    ctx_t *c = malloc(sizeof(ctx_t));
    if (!c) return ESP_ERR_NO_MEM;
    c->gpio = gpio; c->cb = cb;
    return xTaskCreate(task, "cf_button", 3072, c, 5, NULL) == pdPASS ? ESP_OK : ESP_FAIL;
}
