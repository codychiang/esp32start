#include "cf_dht.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "esp_rom_sys.h"
#include "esp_timer.h"
#include "sdkconfig.h"

static portMUX_TYPE s_mux = portMUX_INITIALIZER_UNLOCKED;

static int wait_level(int gpio, int level, int timeout_us)
{
    int64_t t0 = esp_timer_get_time();
    while (gpio_get_level(gpio) != level) {
        if (esp_timer_get_time() - t0 > timeout_us) return -1;
    }
    return (int)(esp_timer_get_time() - t0);
}

esp_err_t cf_dht_read(int gpio, float *temp_c, float *humidity)
{
    uint8_t d[5] = {0};
    gpio_set_direction(gpio, GPIO_MODE_INPUT_OUTPUT_OD);
    gpio_set_pull_mode(gpio, GPIO_PULLUP_ONLY);
    gpio_set_level(gpio, 0);
#if CONFIG_CF_DHT_IS_DHT11
    vTaskDelay(pdMS_TO_TICKS(20));
#else
    esp_rom_delay_us(1500);
#endif
    esp_err_t err = ESP_OK;
    portENTER_CRITICAL(&s_mux);  /* 时序很严格, 读取期间暂停中断 */
    gpio_set_level(gpio, 1);
    if (wait_level(gpio, 0, 100) < 0 || wait_level(gpio, 1, 100) < 0 || wait_level(gpio, 0, 100) < 0) {
        err = ESP_ERR_TIMEOUT;
    } else {
        for (int i = 0; i < 40; i++) {
            if (wait_level(gpio, 1, 80) < 0) { err = ESP_ERR_TIMEOUT; break; }
            int high = wait_level(gpio, 0, 100);
            if (high < 0) { err = ESP_ERR_TIMEOUT; break; }
            d[i / 8] = (d[i / 8] << 1) | (high > 40);
        }
    }
    portEXIT_CRITICAL(&s_mux);
    if (err != ESP_OK) return err;
    if (((d[0] + d[1] + d[2] + d[3]) & 0xFF) != d[4]) return ESP_ERR_INVALID_CRC;
#if CONFIG_CF_DHT_IS_DHT11
    *humidity = d[0] + d[1] * 0.1f;
    *temp_c = d[2] + d[3] * 0.1f;
#else
    *humidity = ((d[0] << 8) | d[1]) * 0.1f;
    int16_t t = ((d[2] & 0x7F) << 8) | d[3];
    *temp_c = (d[2] & 0x80 ? -t : t) * 0.1f;
#endif
    return ESP_OK;
}
