#pragma once
#include "esp_err.h"
/* 挂载 SPIFFS (若尚未挂载) 并启动背景任务, 处理 ChipForge 档案管理的指令 (CFFS 协定).
 * 注意: 会安装主控台 (UART0 或 USB-Serial-JTAG) 驱动来读取输入, 与 esp_console REPL 不可同时使用. */
esp_err_t cf_fileshell_start(void);
