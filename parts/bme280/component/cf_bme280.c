#include "cf_bme280.h"
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/i2c_master.h"
#include "esp_check.h"
#include "esp_log.h"

static const char *TAG = "cf_bme280";
static i2c_master_dev_handle_t s_dev;
static bool s_has_hum;
static struct { uint16_t T1; int16_t T2, T3; uint16_t P1; int16_t P2, P3, P4, P5, P6, P7, P8, P9;
                uint8_t H1, H3; int16_t H2, H4, H5; int8_t H6; } c;

static esp_err_t rd(uint8_t reg, uint8_t *buf, size_t n) { return i2c_master_transmit_receive(s_dev, &reg, 1, buf, n, 100); }
static esp_err_t wr(uint8_t reg, uint8_t v) { uint8_t b[2] = {reg, v}; return i2c_master_transmit(s_dev, b, 2, 100); }

esp_err_t cf_bme280_init(int sda, int scl)
{
    i2c_master_bus_config_t bcfg = {.i2c_port = -1, .sda_io_num = sda, .scl_io_num = scl, .clk_source = I2C_CLK_SRC_DEFAULT,
                                    .glitch_ignore_cnt = 7, .flags.enable_internal_pullup = true};
    i2c_master_bus_handle_t bus;
    ESP_RETURN_ON_FALSE(i2c_new_master_bus(&bcfg, &bus) == ESP_OK, ESP_FAIL, TAG, "I2C 初始化失败");
    uint8_t addr = 0;
    if (i2c_master_probe(bus, 0x76, 50) == ESP_OK) addr = 0x76;
    else if (i2c_master_probe(bus, 0x77, 50) == ESP_OK) addr = 0x77;
    if (!addr) { ESP_LOGE(TAG, "找不到 BME280 (0x76/0x77)，请检查 SDA/SCL 接线"); return ESP_ERR_NOT_FOUND; }
    i2c_device_config_t dcfg = {.dev_addr_length = I2C_ADDR_BIT_LEN_7, .device_address = addr, .scl_speed_hz = 100000};
    ESP_ERROR_CHECK(i2c_master_bus_add_device(bus, &dcfg, &s_dev));
    uint8_t id = 0;
    rd(0xD0, &id, 1);
    s_has_hum = id == 0x60;
    ESP_LOGI(TAG, "位址 0x%02X，晶片 ID 0x%02X (%s)", addr, id, s_has_hum ? "BME280" : "BMP280");
    wr(0xE0, 0xB6);  /* soft reset */
    vTaskDelay(pdMS_TO_TICKS(10));
    uint8_t b[26];
    rd(0x88, b, 26);
    c.T1 = b[0] | b[1] << 8; c.T2 = b[2] | b[3] << 8; c.T3 = b[4] | b[5] << 8;
    c.P1 = b[6] | b[7] << 8; c.P2 = b[8] | b[9] << 8; c.P3 = b[10] | b[11] << 8; c.P4 = b[12] | b[13] << 8;
    c.P5 = b[14] | b[15] << 8; c.P6 = b[16] | b[17] << 8; c.P7 = b[18] | b[19] << 8; c.P8 = b[20] | b[21] << 8;
    c.P9 = b[22] | b[23] << 8; c.H1 = b[25];
    if (s_has_hum) {
        uint8_t h[7];
        rd(0xE1, h, 7);
        c.H2 = h[0] | h[1] << 8; c.H3 = h[2];
        c.H4 = (int16_t)(h[3] << 4 | (h[4] & 0x0F)); c.H5 = (int16_t)(h[5] << 4 | h[4] >> 4); c.H6 = (int8_t)h[6];
        wr(0xF2, 0x01);  /* humidity oversampling x1 */
    }
    wr(0xF4, 0x27);  /* temp x1, pressure x1, normal mode */
    wr(0xF5, 0xA0);  /* standby 1000 ms */
    return ESP_OK;
}

bool cf_bme280_has_humidity(void) { return s_has_hum; }

esp_err_t cf_bme280_read(cf_bme280_data_t *o)
{
    uint8_t b[8];
    esp_err_t err = rd(0xF7, b, 8);
    if (err != ESP_OK) return err;
    int32_t adc_P = (b[0] << 12) | (b[1] << 4) | (b[2] >> 4);
    int32_t adc_T = (b[3] << 12) | (b[4] << 4) | (b[5] >> 4);
    int32_t adc_H = (b[6] << 8) | b[7];
    /* Bosch 资料手册的补偿公式 (浮点版) */
    double v1 = (adc_T / 16384.0 - c.T1 / 1024.0) * c.T2;
    double v2 = (adc_T / 131072.0 - c.T1 / 8192.0) * (adc_T / 131072.0 - c.T1 / 8192.0) * c.T3;
    double t_fine = v1 + v2;
    o->temp_c = (float)(t_fine / 5120.0);
    v1 = t_fine / 2.0 - 64000.0;
    v2 = v1 * v1 * c.P6 / 32768.0 + v1 * c.P5 * 2.0;
    v2 = v2 / 4.0 + c.P4 * 65536.0;
    v1 = (c.P3 * v1 * v1 / 524288.0 + c.P2 * v1) / 524288.0;
    v1 = (1.0 + v1 / 32768.0) * c.P1;
    double p = 0;
    if (v1 != 0) {
        p = 1048576.0 - adc_P;
        p = (p - v2 / 4096.0) * 6250.0 / v1;
        v1 = c.P9 * p * p / 2147483648.0;
        v2 = p * c.P8 / 32768.0;
        p = p + (v1 + v2 + c.P7) / 16.0;
    }
    o->pressure_hpa = (float)(p / 100.0);
    o->humidity = 0;
    if (s_has_hum) {
        double h = t_fine - 76800.0;
        h = (adc_H - (c.H4 * 64.0 + c.H5 / 16384.0 * h)) *
            (c.H2 / 65536.0 * (1.0 + c.H6 / 67108864.0 * h * (1.0 + c.H3 / 67108864.0 * h)));
        h = h * (1.0 - c.H1 * h / 524288.0);
        o->humidity = (float)(h > 100 ? 100 : h < 0 ? 0 : h);
    }
    return ESP_OK;
}
