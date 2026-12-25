#include "cf_servo.h"
#include "driver/ledc.h"
#include "sdkconfig.h"

#define RES_BITS 14
#define PERIOD_US 20000

esp_err_t cf_servo_init(int gpio)
{
    ledc_timer_config_t t = {.speed_mode = LEDC_LOW_SPEED_MODE, .duty_resolution = LEDC_TIMER_14_BIT,
                             .timer_num = LEDC_TIMER_1, .freq_hz = 50, .clk_cfg = LEDC_AUTO_CLK};
    ESP_ERROR_CHECK(ledc_timer_config(&t));
    ledc_channel_config_t c = {.gpio_num = gpio, .speed_mode = LEDC_LOW_SPEED_MODE, .channel = LEDC_CHANNEL_1,
                               .timer_sel = LEDC_TIMER_1, .duty = 0, .hpoint = 0};
    return ledc_channel_config(&c);
}

esp_err_t cf_servo_set_angle(float deg)
{
    if (deg < 0) deg = 0;
    if (deg > 180) deg = 180;
    float us = CONFIG_CF_SERVO_MIN_US + (CONFIG_CF_SERVO_MAX_US - CONFIG_CF_SERVO_MIN_US) * deg / 180.0f;
    uint32_t duty = (uint32_t)(us / PERIOD_US * ((1 << RES_BITS) - 1));
    ESP_ERROR_CHECK(ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_1, duty));
    return ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_1);
}
