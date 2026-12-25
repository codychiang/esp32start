#pragma once
#include <stdint.h>
#include "esp_err.h"
/* 启动背景任务, 每 period_ms 在主控台印出一行 CFTM {...} (ChipForge 会解析并隐藏) */
esp_err_t cf_telemetry_start(uint32_t period_ms);
