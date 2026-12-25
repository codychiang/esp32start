#pragma once
#include "esp_err.h"
typedef enum { CF_BUTTON_SHORT, CF_BUTTON_LONG } cf_button_event_t;
typedef void (*cf_button_cb_t)(cf_button_event_t ev);
/* 启动背景任务监看按键 (按下为低电位). 可呼叫多次监看多个按键. */
esp_err_t cf_button_start(int gpio, cf_button_cb_t cb);
