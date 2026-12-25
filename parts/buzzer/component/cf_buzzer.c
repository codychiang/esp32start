#include "cf_buzzer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/ledc.h"

esp_err_t cf_buzzer_init(int gpio)
{
    ledc_timer_config_t t = {.speed_mode = LEDC_LOW_SPEED_MODE, .duty_resolution = LEDC_TIMER_10_BIT,
                             .timer_num = LEDC_TIMER_2, .freq_hz = 2000, .clk_cfg = LEDC_AUTO_CLK};
    ESP_ERROR_CHECK(ledc_timer_config(&t));
    ledc_channel_config_t c = {.gpio_num = gpio, .speed_mode = LEDC_LOW_SPEED_MODE, .channel = LEDC_CHANNEL_2,
                               .timer_sel = LEDC_TIMER_2, .duty = 0, .hpoint = 0};
    return ledc_channel_config(&c);
}

void cf_buzzer_tone(uint32_t hz)
{
    if (hz == 0) {
        ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_2, 0);
    } else {
        ledc_set_freq(LEDC_LOW_SPEED_MODE, LEDC_TIMER_2, hz);
        ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_2, 512); /* 50% */
    }
    ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_2);
}

void cf_buzzer_beep(uint32_t hz, uint32_t ms)
{
    cf_buzzer_tone(hz);
    vTaskDelay(pdMS_TO_TICKS(ms));
    cf_buzzer_tone(0);
}

void cf_buzzer_play_startup(void)
{
    static const uint16_t notes[] = {523, 659, 784, 1047};
    for (int i = 0; i < 4; i++) { cf_buzzer_beep(notes[i], 90); vTaskDelay(pdMS_TO_TICKS(20)); }
}
