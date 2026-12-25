#pragma once
#include "esp_err.h"
esp_err_t cf_analog_init(int gpio);
int cf_analog_read_raw(void);
int cf_analog_read_mv(void);  /* 已校正的电压 (mV), 平均 8 次 */
