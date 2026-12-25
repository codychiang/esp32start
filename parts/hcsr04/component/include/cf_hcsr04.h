#pragma once
#include "esp_err.h"
esp_err_t cf_hcsr04_init(int trig, int echo);
float cf_hcsr04_read_cm(void);
