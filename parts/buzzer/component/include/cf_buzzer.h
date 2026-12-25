#pragma once
#include <stdint.h>
#include "esp_err.h"
esp_err_t cf_buzzer_init(int gpio);
void cf_buzzer_tone(uint32_t hz);          /* 持续发声, hz=0 停止 */
void cf_buzzer_beep(uint32_t hz, uint32_t ms);
void cf_buzzer_play_startup(void);
