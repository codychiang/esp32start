#pragma once
#include <stdbool.h>
#include "esp_err.h"
typedef struct { float temp_c; float humidity; float pressure_hpa; } cf_bme280_data_t;
esp_err_t cf_bme280_init(int sda, int scl);
esp_err_t cf_bme280_read(cf_bme280_data_t *out);
bool cf_bme280_has_humidity(void); /* BMP280 没有湿度 */
