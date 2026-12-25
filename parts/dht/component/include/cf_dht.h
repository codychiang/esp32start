#pragma once
#include "esp_err.h"
/* 回传 ESP_ERR_TIMEOUT (没接好) 或 ESP_ERR_INVALID_CRC (资料错误) */
esp_err_t cf_dht_read(int gpio, float *temp_c, float *humidity);
