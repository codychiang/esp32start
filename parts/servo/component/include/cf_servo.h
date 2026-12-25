#pragma once
#include "esp_err.h"
esp_err_t cf_servo_init(int gpio);
esp_err_t cf_servo_set_angle(float degrees); /* 0 ~ 180 */
