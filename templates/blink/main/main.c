/*
 * LED 闪烁 + 按键中断
 *  - 一般 LED: gpio_set_level
 *  - WS2812:   led_strip 组件 (RMT)
 *  - BOOT 键:  下降沿中断 → 队列 → 任务切换模式
 */
#include <stdio.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/queue.h"
#include "driver/gpio.h"
#include "esp_log.h"
#include "sdkconfig.h"
#if CONFIG_CF_LED_WS2812
#include "led_strip.h"
#endif

static const char *TAG = "blink";
#if CONFIG_CF_LED_WS2812
#define LED_KIND "WS2812"
#else
#define LED_KIND "GPIO"
#endif
static QueueHandle_t s_btn_queue;

typedef struct { uint8_t r, g, b; uint32_t period_ms; const char *name; } mode_t_;
static const mode_t_ MODES[] = {
    {255, 80, 0, 500, "橘色 · 慢"},
    {0, 160, 255, 200, "蓝色 · 快"},
    {0, 255, 60, 1000, "绿色 · 呼吸"},
    {255, 0, 120, 80, "粉红 · 超快"},
};
#define MODE_COUNT (sizeof(MODES) / sizeof(MODES[0]))

#if CONFIG_CF_LED_WS2812
static led_strip_handle_t s_strip;
#endif

static void led_init(void)
{
#if CONFIG_CF_LED_WS2812
    led_strip_config_t strip_cfg = {
        .strip_gpio_num = CONFIG_CF_LED_GPIO_NUM,
        .max_leds = 1,
    };
    led_strip_rmt_config_t rmt_cfg = {
        .resolution_hz = 10 * 1000 * 1000,
    };
    ESP_ERROR_CHECK(led_strip_new_rmt_device(&strip_cfg, &rmt_cfg, &s_strip));
    led_strip_clear(s_strip);
#else
    gpio_reset_pin(CONFIG_CF_LED_GPIO_NUM);
    gpio_set_direction(CONFIG_CF_LED_GPIO_NUM, GPIO_MODE_OUTPUT);
#endif
}

static void led_set(bool on, const mode_t_ *m, uint8_t level)
{
#if CONFIG_CF_LED_WS2812
    if (on) {
        led_strip_set_pixel(s_strip, 0, m->r * level / 255 / 4, m->g * level / 255 / 4, m->b * level / 255 / 4);
        led_strip_refresh(s_strip);
    } else {
        led_strip_clear(s_strip);
    }
#else
    (void)m; (void)level;
    gpio_set_level(CONFIG_CF_LED_GPIO_NUM, on);
#endif
}

static void IRAM_ATTR button_isr(void *arg)
{
    uint32_t pin = (uint32_t)arg;
    xQueueSendFromISR(s_btn_queue, &pin, NULL);  // ISR 只做最少的事, 交给任务处理
}

static void button_init(void)
{
    gpio_config_t io = {
        .pin_bit_mask = 1ULL << CONFIG_CF_BUTTON_GPIO_NUM,
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE,
        .intr_type = GPIO_INTR_NEGEDGE,
    };
    gpio_config(&io);
    s_btn_queue = xQueueCreate(8, sizeof(uint32_t));
    gpio_install_isr_service(0);
    gpio_isr_handler_add(CONFIG_CF_BUTTON_GPIO_NUM, button_isr, (void *)CONFIG_CF_BUTTON_GPIO_NUM);
}

void app_main(void)
{
    led_init();
    button_init();
    ESP_LOGI(TAG, "LED GPIO%d (%s)，按 GPIO%d 切换模式", CONFIG_CF_LED_GPIO_NUM,
             LED_KIND, CONFIG_CF_BUTTON_GPIO_NUM);

    size_t mode = 0;
    TickType_t last_press = 0;
    bool on = false;
    uint32_t t = 0;
    while (1) {
        uint32_t pin;
        if (xQueueReceive(s_btn_queue, &pin, 0) == pdTRUE) {
            TickType_t now = xTaskGetTickCount();
            if (now - last_press > pdMS_TO_TICKS(200)) {  // 去弹跳
                mode = (mode + 1) % MODE_COUNT;
                ESP_LOGI(TAG, "切换到模式 %u：%s", (unsigned)mode, MODES[mode].name);
            }
            last_press = now;
        }
        const mode_t_ *m = &MODES[mode];
        if (mode == 2) {  // 呼吸灯
            uint8_t level = (t % 2000) < 1000 ? (t % 1000) * 255 / 1000 : 255 - (t % 1000) * 255 / 1000;
            led_set(true, m, level);
            vTaskDelay(pdMS_TO_TICKS(20));
            t += 20;
        } else {
            on = !on;
            led_set(on, m, 255);
            vTaskDelay(pdMS_TO_TICKS(m->period_ms));
        }
    }
}
