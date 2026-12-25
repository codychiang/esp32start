#pragma once
#include <stdint.h>
#include "esp_err.h"
/* 启动背景任务, 每 period_ms 在主控台印出一行 CFTM {...} (ChipForge 会解析并隐藏)。
 * 同时接受 ChipForge 的「即时变数」读取指令 (CFRD)，不用暂停程序就能看全域变数。 */
esp_err_t cf_telemetry_start(uint32_t period_ms);

/* 内部使用: 处理一行 CFRD 指令 (档案管理元件会转交) */
void cf_telemetry_handle_line(const char *args);
void cf_telemetry_handle_write(const char *args);
