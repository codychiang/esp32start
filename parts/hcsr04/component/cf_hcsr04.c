#include "cf_hcsr04.h"
#include "driver/gpio.h"
#include "esp_rom_sys.h"
#include "esp_timer.h"

static int s_trig, s_echo;

esp_err_t cf_hcsr04_init(int trig, int echo)
{
    s_trig = trig; s_echo = echo;
    gpio_set_direction(trig, GPIO_MODE_OUTPUT);
    gpio_set_level(trig, 0);
    return gpio_set_direction(echo, GPIO_MODE_INPUT);
}

float cf_hcsr04_read_cm(void)
{
    gpio_set_level(s_trig, 1);
    esp_rom_delay_us(10);
    gpio_set_level(s_trig, 0);
    int64_t t0 = esp_timer_get_time();
    while (!gpio_get_level(s_echo)) if (esp_timer_get_time() - t0 > 30000) return -1;
    int64_t start = esp_timer_get_time();
    while (gpio_get_level(s_echo)) if (esp_timer_get_time() - start > 30000) return -1;
    return (esp_timer_get_time() - start) / 58.0f;
}
