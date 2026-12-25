# 07 项目模板与元件库 (板子端程序)

完整清单 (每个模板 / 元件的说明、档案、用法) 见 [94-templates-parts.md](94-templates-parts.md)。这里写格式与写法规则。

## 项目模板 `templates/<id>/`

```
templates/<id>/
├─ template.json        说明 (必要)
├─ CMakeLists.txt       标准 IDF 项目，project(<id>) — 建立时会改成项目名称
├─ main/CMakeLists.txt  idf_component_register(... PRIV_REQUIRES ...)
├─ main/*.c, Kconfig.projbuild (可选：让使用者在 menuconfig 设脚位 / Wi-Fi)
├─ sdkconfig.defaults   (可选)
├─ partitions.csv       (可选)
└─ wiring.svg           (可选：接线图，建立项目时不复制)
```

`template.json`：

```json
{
  "title": "显示名称",
  "description": "一句话 (卡片上)",
  "long": "详细说明 (预览视窗)",
  "category": "basic | audio | network | ai | ...",
  "level": "入门 | 进阶",
  "order": 1,
  "targets": ["esp32s3", "esp32", "esp32c3", ...],
  "hardware": ["需要的硬件"],
  "lesson": "对应的教学课程 id (tutorials/ 档名去掉 .md)"
}
```

测试 `test_templates_are_valid` 会检查：必填栏位、`lesson` 必须存在。

现有模板：hello、blink、wifi_station、i2s_mic_record、i2s_speaker_play、audio_dump (CFAU 音频串流)、esp_sr_wakeword (ESP-SR 唤醒词)、ai_voice_client (WebSocket + Opus 云端语音骨架)、ota_ready (HTTP /info + /ota)、board_probe (板子体检：侦测按键脚位、轮流闪 GPIO 找 LED，不碰 Flash/PSRAM/USB/UART0 脚，strapping 脚只读)。
**全部模板都用 ESP-IDF v5.5.7 实际编译通过** (ESP32-S3)。

## 元件 `parts/<id>/`

```
parts/<id>/
├─ part.json
└─ component/            复制到项目的 components/cf_<id>/
   ├─ CMakeLists.txt     idf_component_register(SRCS ... INCLUDE_DIRS "include" PRIV_REQUIRES ...)
   ├─ Kconfig            (可选) menu "ChipForge: <名称>"，CONFIG_CF_<ID>_* 脚位等设定
   ├─ cf_<id>.c
   ├─ include/cf_<id>.h
   └─ idf_component.yml  (可选) 依赖 IDF 组件管理器的套件 (例如 led_strip)
```

`part.json`：

```json
{
  "title": "显示名称",
  "category": "输入 | 输出 | 感测器 | 工具 ...",
  "interface": "GPIO | I2C | ADC | RMT | 串口 ...",
  "order": 1,
  "desc": "说明",
  "hardware": "接线说明",
  "requires": ["esp_driver_gpio"],         // 加到 main 的 PRIV_REQUIRES
  "sdkconfig": ["CONFIG_X=y"],             // 加到 sdkconfig.defaults
  "usage": "#include ... 用法程序码"
}
```

命名规则：组件名 `cf_<id>`、函式与型别前缀 `cf_<id>_`、Kconfig 前缀 `CONFIG_CF_<ID>_`。

## 系统监控元件 `parts/telemetry` (最重要)

`cf_telemetry_start(period_ms)`：
- 背景任务每 period 印一行 `CFTM {...}` (栏位见 [05-protocols.md](05-protocols.md))。
- `sdkconfig` 开启 `CONFIG_FREERTOS_USE_TRACE_FACILITY` 与 `CONFIG_FREERTOS_GENERATE_RUN_TIME_STATS` (每任务 CPU)。
- GPIO：读 `soc/gpio_reg.h` 的 `GPIO_IN_REG / GPIO_OUT_REG / GPIO_ENABLE_REG` (与存在时的 `*1_REG`)，用 `#ifdef` 适配各芯片。
- Wi-Fi：`#pragma weak esp_wifi_sta_get_ap_info`，函式指标为 NULL 时不印 (没用 Wi-Fi 的项目不会被连结进 Wi-Fi 函式库；实测只有系统监控的项目 244 KB)。
- 处理 `CFRD` / `CFWR` (位址可读写检查)；`cf_fileshell_present` 不存在时自己安装 UART / USB-Serial-JTAG 驱动并开读取任务。
- PRIV_REQUIRES：esp_timer esp_hw_support esp_wifi esp_driver_uart esp_driver_usb_serial_jtag vfs。

## 档案管理服务 `parts/fileshell`

`cf_fileshell_start()`：挂载 `storage` 分区的 SPIFFS 到 `/data` (`CONFIG_CF_FS_*` 可改)、安装主控台驱动、读 stdin 处理 `CFFS` 指令，并把 `CFRD/CFWR` 转给 `cf_telemetry` (weak)。定义 `const int cf_fileshell_present = 1;`。需要分区表有 spiffs 分区 (分区表编辑器有「OTA 双分区 + 档案系统」预设)。注意要 `#include <unistd.h>` (unlink)。

## 写板子端程序的规则

- 与 ChipForge 沟通的输出一律**整行**、固定前缀、`fflush(stdout)`。
- 同一时间只能有一个任务读 stdin (见协定文件)。
- 不确定使用者会不会用的大型函式库 (Wi-Fi) 用 weak 参照，不要硬连结。
- 读写任意位址前一定检查 `esp_ptr_byte_accessible` / `esp_ptr_in_drom`。
- 新模板 / 元件加入后：在 ESP32-S3 实际编译一次 (`python -m app.cli build <项目>`)。
