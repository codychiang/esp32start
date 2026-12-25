<!-- 本档由 tools/gen_md.py 自动产生，请勿手动修改 -->

# 档案清单

版本控制中的档案共 276 个 (不含 .venv、esp-idf、.espressif、data、projects 等执行期资料夹)。

## (根目录)

| 档案 | 行数 | 说明 |
|---|---|---|
| `.gitattributes` | 15 |  |
| `.gitignore` | 28 |  |
| `CHANGELOG.md` | 123 | 更新纪录 |
| `README.md` | 46 | ChipForge — ESP32 开发工作台 |
| `ROADMAP.md` | 50 | ChipForge 产品路线图 |
| `THIRD_PARTY_LICENSES.txt` | 55 |  |
| `bootstrap.ps1` | 64 |  |
| `build_release.ps1` | 102 |  |
| `esp32.code-workspace` | 10 |  |
| `pyproject.toml` | 18 |  |
| `requirements.in` | 13 | ChipForge 运行所需套件 (由 bootstrap.ps1 锁定到 requirements.lock) |
| `requirements.lock` | 141 |  |
| `start.bat` | 18 | echo off |

## app

| 档案 | 行数 | 说明 |
|---|---|---|
| `app/__init__.py` | 5 | ChipForge — ESP32 开发工作台. |
| `app/__main__.py` | 5 |  |
| `app/api.py` | 982 | JavaScript 可调用的 API (window.pywebview.api.*). 只做参数检查与转发, 逻辑在 core/. |
| `app/cli.py` | 95 | 命令列介面 (VS Code tasks.json 与脚本使用). |
| `app/config.py` | 114 | config.json 读写 (执行绪安全, 原子写入). |
| `app/core/__init__.py` | 0 |  |
| `app/core/ai.py` | 318 | AI 助手 (Claude): 解释编译错误 / 崩溃 / 警告, 以及针对目前项目的问答. |
| `app/core/audio.py` | 174 | 音频调试: 解析板子送上来的 PCM 封包 (audio_dump 模板), 计算音量并录成 WAV. |
| `app/core/backtrace.py` | 117 | 崩溃回溯解码: 从串口输出中找出 PC 位址, 用 addr2line 对应到 函数 + 文件:行号. |
| `app/core/convert.py` | 174 | 板子改造精灵: 把 ESP32-S3 做的 DAPLink / 其他成品板改成可自己写程序的开发板. |
| `app/core/coredump.py` | 119 | Core dump: 从串口截取 (UART 模式) 或从 Flash 读出, 用 esp-coredump 解析成人看得懂的报告. |
| `app/core/device.py` | 347 | 设备检视器: 直接从开发板读取分区表、Flash、内存、NVS、eFuse、暂存器. |
| `app/core/diagnostics.py` | 210 | 环境诊断: 每项检查回传 ok / warn / error, 附说明与修复动作. |
| `app/core/docs.py` | 219 | 教学课程与使用说明书: Markdown → HTML (程序内显示), 并可导出为静态网站. |
| `app/core/download.py` | 138 | 可续传、带进度与 SHA256 验证的下载器, 以及带进度的 zip 解压缩. |
| `app/core/drivers.py` | 132 | USB 驱动检查与安装. |
| `app/core/error_kb.json` | 170 |  |
| `app/core/error_kb.py` | 41 | 错误知识库: 把常见错误讯息对应到中文原因与解法. |
| `app/core/fileshell.py` | 168 | 档案管理 (电脑端): 透过串口与韧体的 cf_fileshell 元件沟通 (CFFS 协定). |
| `app/core/health.py` | 281 | 健康监看: 从串口输出抓事件 (重开机原因、当机、看门狗、掉电、Wi-Fi、错误 log)、 |
| `app/core/ide.py` | 281 | ESP-IDF 开发环境入口: 终端 (PowerShell)、桌面捷径、VS Code ESP-IDF 扩充套件整合. |
| `app/core/idf_env.py` | 215 | ESP-IDF 环境: 版本目录、环境变量 (idf_tools.py export)、执行 idf.py 的指令. |
| `app/core/installer.py` | 366 | 安装精灵: 一步一步安装 ESP-IDF. 每步状态存进 config.wizard.steps, 可断点续装. |
| `app/core/jtag_debug.py` | 545 | JTAG/GDB 除错: 启动 OpenOCD, 用 GDB/MI 控制 (断点、继续、单步、调用栈、变数). |
| `app/core/livewatch.py` | 316 | 即时变数: 不暂停程序，透过串口读取全域 / 静态变数. |
| `app/core/nettools.py` | 450 | 网络测试工具: 内建 MQTT 测试服务器、TCP/UDP 收发、HTTP 请求测试. 只用标准函式库. |
| `app/core/ota.py` | 84 | 无线 OTA: 把项目的 app .bin 用 HTTP POST 推送到板子 (ota_ready 模板内建 /ota 端点). |
| `app/core/partitions.py` | 272 | 分区表编辑器 + 档案系统映像 (SPIFFS). |
| `app/core/parts.py` | 113 | 元件库: 把常用元件的驱动组件一键加入项目. |
| `app/core/pins.py` | 233 | 引脚规划器: 芯片引脚资料 + 读取项目设定中的 GPIO, 检查冲突. |
| `app/core/ports.py` | 157 | 串口列举、USB 晶片辨识、驱动问题侦测、可能占用串口的进程. |
| `app/core/project.py` | 570 | 项目管理: 列表、新建 (模板 / IDF 示例)、编译、烧录、清除、menuconfig、VS Code. |
| `app/core/release.py` | 246 | 固件发布 (合并 bin + 说明) 与 量产烧录站 (多串口并行烧录 + 纪录). |
| `app/core/runner.py` | 318 | 长时间作业 (Task) 管理: 子进程即时串流、进度、取消、日志落盘、操作历史. |
| `app/core/sdkconfig_opts.py` | 191 | 常用设置表单: 读写项目 sdkconfig.defaults 的常用选项. |
| `app/core/selfupdate.py` | 104 | ChipForge 工具自我更新. |
| `app/core/serial_monitor.py` | 350 | 串口监视器: 读写、DTR/RTS 重置、自动重连、崩溃回溯解码、错误提示、音频封包分流. |
| `app/core/snapshots.py` | 193 | 项目存档点: 不需要 Git 的简单版本管理. |
| `app/core/stack.py` | 335 | 任务堆栈分析. |
| `app/core/toolbox.py` | 107 | 芯片工具箱 (esptool): 晶片资讯、擦除、备份/还原 Flash、烧录现成 .bin. |
| `app/core/updater.py` | 118 | 一键更新开发环境: 检查新版、安装新版本到独立目录 (旧版保留可回退)、切换、移除. |
| `app/devserver.py` | 130 | 开发用: 用一般浏览器打开 ChipForge 介面 (不需 pywebview). |
| `app/events.py` | 68 | Python → JavaScript 事件推送. |
| `app/license.py` | 15 | 授权介面 (保留位置). |
| `app/main.py` | 152 | ChipForge 进入点: 建立 pywebview 视窗. |
| `app/paths.py` | 95 | 所有路径集中在这里. 工具与 ESP-IDF 都装在 ROOT 底下, 整个资料夹可携带. |

## installer

| 档案 | 行数 | 说明 |
|---|---|---|
| `installer/chipforge.iss` | 141 |  |

## manual

| 档案 | 行数 | 说明 |
|---|---|---|
| `manual/01-quick-start.md` | 48 | 快速开始 |
| `manual/02-interface.md` | 48 | 介面导览 |
| `manual/03-wizard.md` | 36 | 安装精灵 |
| `manual/04-projects.md` | 70 | 项目、编译与烧录 |
| `manual/05-monitor.md` | 47 | 串口监视器与崩溃解码 |
| `manual/06-audio.md` | 37 | 音频调试工具 |
| `manual/07-jtag.md` | 71 | JTAG 断点除错 |
| `manual/08-ota.md` | 32 | OTA 无线更新 |
| `manual/09-toolbox.md` | 27 | 芯片工具箱 |
| `manual/10-diagnostics-update.md` | 36 | 环境诊断与更新环境 |
| `manual/11-settings.md` | 23 | 设定 |
| `manual/12-faq.md` | 47 | 常见问题 |
| `manual/13-limitations.md` | 56 | 已知限制与不足 |
| `manual/14-release.md` | 67 | 发行与更新 (进阶) |
| `manual/15-pro-features.md` | 100 | 进阶功能 |
| `manual/16-board-convert.md` | 44 | 板子改造精灵 (DAPLink → 开发板) |
| `manual/17-health.md` | 56 | 健康监看 |
| `manual/18-network.md` | 33 | 网络工具 |

## md

| 档案 | 行数 | 说明 |
|---|---|---|
| `md/00-product.md` | 72 | 00 产品定位与功能清单 |
| `md/01-architecture.md` | 104 | 01 程序架构 |
| `md/02-environment.md` | 40 | 02 自管 Python 环境与启动 |
| `md/90-api.md` | 346 | <!-- 本档由 tools/gen_md.py 自动产生，请勿手动修改 --> |
| `md/91-events.md` | 54 | <!-- 本档由 tools/gen_md.py 自动产生，请勿手动修改 --> |
| `md/92-config.md` | 90 | <!-- 本档由 tools/gen_md.py 自动产生，请勿手动修改 --> |
| `md/93-pages.md` | 43 | <!-- 本档由 tools/gen_md.py 自动产生，请勿手动修改 --> |
| `md/94-templates-parts.md` | 301 | <!-- 本档由 tools/gen_md.py 自动产生，请勿手动修改 --> |
| `md/95-files.md` | 341 | <!-- 本档由 tools/gen_md.py 自动产生，请勿手动修改 --> |
| `md/README.md` | 44 | ChipForge 项目纪录 (md/) |

## packaging

| 档案 | 行数 | 说明 |
|---|---|---|
| `packaging/chipforge.spec` | 71 | PyInstaller spec — ChipForge (onedir, 两个 exe 共用同一份 Python 与套件) |
| `packaging/cli_entry.py` | 19 | ChipForgeCLI.exe 进入点 (主控台程序). |
| `packaging/gui_entry.py` | 9 | ChipForge.exe 进入点 (视窗程序, 没有主控台). |

## parts

| 档案 | 行数 | 说明 |
|---|---|---|
| `parts/analog/component/CMakeLists.txt` | 1 |  |
| `parts/analog/component/Kconfig` | 7 |  |
| `parts/analog/component/cf_analog.c` | 45 | #include "cf_analog.h" |
| `parts/analog/component/include/cf_analog.h` | 5 | #pragma once |
| `parts/analog/part.json` | 12 | 旋钮 / 类比感测器 (ADC) |
| `parts/bme280/component/CMakeLists.txt` | 1 |  |
| `parts/bme280/component/Kconfig` | 8 |  |
| `parts/bme280/component/cf_bme280.c` | 92 | #include "cf_bme280.h" |
| `parts/bme280/component/include/cf_bme280.h` | 7 | #pragma once |
| `parts/bme280/part.json` | 12 | 温湿度气压 BME280 |
| `parts/button/component/CMakeLists.txt` | 1 |  |
| `parts/button/component/Kconfig` | 8 |  |
| `parts/button/component/cf_button.c` | 40 | #include "cf_button.h" |
| `parts/button/component/include/cf_button.h` | 6 | #pragma once |
| `parts/button/part.json` | 12 | 按键 (去弹跳 / 长按) |
| `parts/buzzer/component/CMakeLists.txt` | 1 |  |
| `parts/buzzer/component/Kconfig` | 5 |  |
| `parts/buzzer/component/cf_buzzer.c` | 38 | #include "cf_buzzer.h" |
| `parts/buzzer/component/include/cf_buzzer.h` | 7 | #pragma once |
| `parts/buzzer/part.json` | 12 | 无源蜂鸣器 |
| `parts/dht/component/CMakeLists.txt` | 1 |  |
| `parts/dht/component/Kconfig` | 8 |  |
| `parts/dht/component/cf_dht.c` | 56 | #include "cf_dht.h" |
| `parts/dht/component/include/cf_dht.h` | 4 | #pragma once |
| `parts/dht/part.json` | 12 | 温湿度 DHT22 / DHT11 |
| `parts/fileshell/component/CMakeLists.txt` | 2 |  |
| `parts/fileshell/component/Kconfig` | 11 |  |
| `parts/fileshell/component/cf_fileshell.c` | 222 |  |
| `parts/fileshell/component/include/cf_fileshell.h` | 5 | #pragma once |
| `parts/fileshell/part.json` | 10 | 档案管理服务 (SPIFFS) |
| `parts/hcsr04/component/CMakeLists.txt` | 1 |  |
| `parts/hcsr04/component/Kconfig` | 8 |  |
| `parts/hcsr04/component/cf_hcsr04.c` | 26 | #include "cf_hcsr04.h" |
| `parts/hcsr04/component/include/cf_hcsr04.h` | 4 | #pragma once |
| `parts/hcsr04/part.json` | 12 | 超音波测距 HC-SR04 |
| `parts/servo/component/CMakeLists.txt` | 1 |  |
| `parts/servo/component/Kconfig` | 11 |  |
| `parts/servo/component/cf_servo.c` | 26 | #include "cf_servo.h" |
| `parts/servo/component/include/cf_servo.h` | 4 | #pragma once |
| `parts/servo/part.json` | 12 | 舵机 SG90 / MG996R |
| `parts/telemetry/component/CMakeLists.txt` | 2 |  |
| `parts/telemetry/component/cf_telemetry.c` | 179 | #include "cf_telemetry.h" |
| `parts/telemetry/component/include/cf_telemetry.h` | 10 | #pragma once |
| `parts/telemetry/part.json` | 14 | 系统监控 (执行仪表板) |
| `parts/ws2812/component/CMakeLists.txt` | 1 |  |
| `parts/ws2812/component/Kconfig` | 12 |  |
| `parts/ws2812/component/cf_ws2812.c` | 46 | #include "cf_ws2812.h" |
| `parts/ws2812/component/idf_component.yml` | 2 |  |
| `parts/ws2812/component/include/cf_ws2812.h` | 9 | #pragma once |
| `parts/ws2812/part.json` | 13 | WS2812 RGB 灯条 |

## templates

| 档案 | 行数 | 说明 |
|---|---|---|
| `templates/ai_voice_client/CMakeLists.txt` | 4 |  |
| `templates/ai_voice_client/main/CMakeLists.txt` | 3 |  |
| `templates/ai_voice_client/main/Kconfig.projbuild` | 58 |  |
| `templates/ai_voice_client/main/cf_audio.c` | 116 | #include "cf_audio.h" |
| `templates/ai_voice_client/main/cf_audio.h` | 30 |  |
| `templates/ai_voice_client/main/cf_wifi.c` | 82 | #include "cf_wifi.h" |
| `templates/ai_voice_client/main/cf_wifi.h` | 18 | cf_wifi — 连上 Wi-Fi (Station), 自动重连, 并印出 CHIPFORGE_IP=… 让 ChipForge 自动侦测 |
| `templates/ai_voice_client/main/idf_component.yml` | 2 |  |
| `templates/ai_voice_client/main/main.c` | 125 |  |
| `templates/ai_voice_client/sdkconfig.defaults` | 3 |  |
| `templates/ai_voice_client/template.json` | 12 | AI 语音助手客户端 |
| `templates/audio_dump/CMakeLists.txt` | 4 |  |
| `templates/audio_dump/main/CMakeLists.txt` | 3 |  |
| `templates/audio_dump/main/Kconfig.projbuild` | 38 |  |
| `templates/audio_dump/main/cf_audio.c` | 116 | #include "cf_audio.h" |
| `templates/audio_dump/main/cf_audio.h` | 30 |  |
| `templates/audio_dump/main/main.c` | 74 |  |
| `templates/audio_dump/sdkconfig.defaults` | 3 |  |
| `templates/audio_dump/template.json` | 11 | 音频串流 (音频调试工具用) |
| `templates/audio_dump/wiring.svg` | 16 |  |
| `templates/blink/CMakeLists.txt` | 4 |  |
| `templates/blink/main/CMakeLists.txt` | 3 |  |
| `templates/blink/main/Kconfig.projbuild` | 30 |  |
| `templates/blink/main/idf_component.yml` | 2 |  |
| `templates/blink/main/main.c` | 125 |  |
| `templates/blink/template.json` | 11 | LED 闪烁 + 按键 |
| `templates/board_probe/CMakeLists.txt` | 4 |  |
| `templates/board_probe/main/CMakeLists.txt` | 3 |  |
| `templates/board_probe/main/main.c` | 132 |  |
| `templates/board_probe/template.json` | 11 | 板子体检 (陌生板子探索) |
| `templates/esp_sr_wakeword/CMakeLists.txt` | 4 |  |
| `templates/esp_sr_wakeword/main/CMakeLists.txt` | 3 |  |
| `templates/esp_sr_wakeword/main/Kconfig.projbuild` | 42 |  |
| `templates/esp_sr_wakeword/main/cf_audio.c` | 116 | #include "cf_audio.h" |
| `templates/esp_sr_wakeword/main/cf_audio.h` | 30 |  |
| `templates/esp_sr_wakeword/main/idf_component.yml` | 2 |  |
| `templates/esp_sr_wakeword/main/main.c` | 88 |  |
| `templates/esp_sr_wakeword/partitions.csv` | 5 |  |
| `templates/esp_sr_wakeword/sdkconfig.defaults` | 15 |  |
| `templates/esp_sr_wakeword/template.json` | 12 | ESP-SR 离线唤醒词 |
| `templates/hello/CMakeLists.txt` | 4 |  |
| `templates/hello/main/CMakeLists.txt` | 3 |  |
| `templates/hello/main/main.c` | 64 |  |
| `templates/hello/template.json` | 11 | Hello ChipForge |
| `templates/i2s_mic_record/CMakeLists.txt` | 4 |  |
| `templates/i2s_mic_record/main/CMakeLists.txt` | 3 |  |
| `templates/i2s_mic_record/main/Kconfig.projbuild` | 38 |  |
| `templates/i2s_mic_record/main/cf_audio.c` | 116 | #include "cf_audio.h" |
| `templates/i2s_mic_record/main/cf_audio.h` | 30 |  |
| `templates/i2s_mic_record/main/main.c` | 48 |  |
| `templates/i2s_mic_record/template.json` | 11 | I2S 麦克风录音 |
| `templates/i2s_mic_record/wiring.svg` | 16 |  |
| `templates/i2s_speaker_play/CMakeLists.txt` | 4 |  |
| `templates/i2s_speaker_play/main/CMakeLists.txt` | 3 |  |
| `templates/i2s_speaker_play/main/Kconfig.projbuild` | 38 |  |
| `templates/i2s_speaker_play/main/cf_audio.c` | 116 | #include "cf_audio.h" |
| `templates/i2s_speaker_play/main/cf_audio.h` | 30 |  |
| `templates/i2s_speaker_play/main/main.c` | 77 |  |
| `templates/i2s_speaker_play/template.json` | 11 | I2S 喇叭播放 |
| `templates/i2s_speaker_play/wiring.svg` | 16 |  |
| `templates/ota_ready/CMakeLists.txt` | 5 |  |
| `templates/ota_ready/main/CMakeLists.txt` | 3 |  |
| `templates/ota_ready/main/Kconfig.projbuild` | 13 |  |
| `templates/ota_ready/main/cf_wifi.c` | 82 | #include "cf_wifi.h" |
| `templates/ota_ready/main/cf_wifi.h` | 18 | cf_wifi — 连上 Wi-Fi (Station), 自动重连, 并印出 CHIPFORGE_IP=… 让 ChipForge 自动侦测 |
| `templates/ota_ready/main/main.c` | 123 |  |
| `templates/ota_ready/sdkconfig.defaults` | 5 |  |
| `templates/ota_ready/template.json` | 12 | OTA 无线更新骨架 |
| `templates/wifi_station/CMakeLists.txt` | 4 |  |
| `templates/wifi_station/main/CMakeLists.txt` | 3 |  |
| `templates/wifi_station/main/Kconfig.projbuild` | 13 |  |
| `templates/wifi_station/main/cf_wifi.c` | 82 | #include "cf_wifi.h" |
| `templates/wifi_station/main/cf_wifi.h` | 18 | cf_wifi — 连上 Wi-Fi (Station), 自动重连, 并印出 CHIPFORGE_IP=… 让 ChipForge 自动侦测 |
| `templates/wifi_station/main/main.c` | 49 |  |
| `templates/wifi_station/template.json` | 11 | Wi-Fi 连线 + HTTP |

## tests

| 档案 | 行数 | 说明 |
|---|---|---|
| `tests/test_core.py` | 487 | ChipForge 核心逻辑单元测试 (不需要 ESP-IDF 或开发板). |
| `tests/test_health.py` | 72 |  |
| `tests/test_nettools.py` | 69 |  |

## tools

| 档案 | 行数 | 说明 |
|---|---|---|
| `tools/gen_md.py` | 224 | 产生 md/ 中「自动产生」的参考文件 (直接从程序码萃取，不会与程序码脱节). |
| `tools/make_icon.py` | 76 | 用 Edge (DevTools) 把 ui/assets/logo.svg 转成多尺寸 .ico (开发/发行用). |
| `tools/voice_server.py` | 135 | ChipForge 语音伺服器 (搭配 ai_voice_client 模板). |

## tutorials

| 档案 | 行数 | 说明 |
|---|---|---|
| `tutorials/01-esp32-s3-intro.md` | 62 | 认识 ESP32-S3 与开发板 |
| `tutorials/02-install-environment.md` | 57 | 用精灵安装开发环境 |
| `tutorials/03-hello-world.md` | 74 | Hello World：编译、烧录、监视 |
| `tutorials/04-gpio-blink.md` | 67 | GPIO：LED 闪烁与按键 |
| `tutorials/05-wifi.md` | 53 | Wi-Fi 连线 |
| `tutorials/06-i2s-microphone.md` | 67 | I2S 麦克风录音 (INMP441) |
| `tutorials/07-i2s-speaker.md` | 58 | I2S 喇叭播放 (MAX98357A) |
| `tutorials/08-esp-sr-wakeword.md` | 71 | ESP-SR 离线唤醒词 |
| `tutorials/09-ai-voice-cloud.md` | 79 | 云端 AI 语音助手 |
| `tutorials/10-debugging.md` | 76 | 除错实战：崩溃解码与 JTAG 断点 |

## ui

| 档案 | 行数 | 说明 |
|---|---|---|
| `ui/assets/chipforge.ico` | — | (二进位) |
| `ui/assets/logo-256.png` | — | (二进位) |
| `ui/assets/logo.svg` | 14 |  |
| `ui/css/app.css` | 512 | ChipForge 介面样式 |
| `ui/css/tokens.css` | 79 | ChipForge 设计变量 — 所有颜色、间距、字体都从这里来 |
| `ui/index.html` | 86 |  |
| `ui/js/api.js` | 28 | 调用 Python (pywebview js_api). 用法: await api.projects_list() |
| `ui/js/app-shell.js` | 138 | 外壳功能: 主题、语言 (简→繁)、新手导览、新功能、命令面板、崩溃画面 |
| `ui/js/app.js` | 214 | ChipForge 前端进入点 |
| `ui/js/bus.js` | 21 | Python → JS 事件. Python 端调用 window.cf.dispatch([{type, data}, ...]) |
| `ui/js/hexview.js` | 122 | 十六进位检视器: 虚拟卷动 (只画看得到的列)、跳到位址、搜寻 (hex / 文字)、选取位元组看数值、汇出 |
| `ui/js/icons.js` | 81 | 内建 SVG 图示集 (线条风格, 24×24), 不依赖外部资源 |
| `ui/js/pages/ai.js` | 210 |  |
| `ui/js/pages/audio.js` | 161 |  |
| `ui/js/pages/convert.js` | 243 | 板子改造精灵：把 ESP32-S3 做的 DAPLink (或其他成品板) 改成可以自己写程序的开发板 |
| `ui/js/pages/debug.js` | 225 |  |
| `ui/js/pages/device.js` | 207 |  |
| `ui/js/pages/diagnostics.js` | 80 |  |
| `ui/js/pages/files.js` | 119 |  |
| `ui/js/pages/health.js` | 138 | 健康监看：事件时间轴、重开机循环、log 统计、触发条件、长时间测试报告 |
| `ui/js/pages/home.js` | 158 |  |
| `ui/js/pages/learn.js` | 69 |  |
| `ui/js/pages/monitor.js` | 315 |  |
| `ui/js/pages/net.js` | 205 | 网络工具：MQTT 测试服务器、TCP/UDP 收发、HTTP 请求测试 |
| `ui/js/pages/parts.js` | 66 |  |
| `ui/js/pages/pins.js` | 66 |  |
| `ui/js/pages/power.js` | 83 |  |
| `ui/js/pages/production.js` | 90 |  |
| `ui/js/pages/projects.js` | 491 |  |
| `ui/js/pages/runtime.js` | 223 |  |
| `ui/js/pages/settings.js` | 117 |  |
| `ui/js/pages/toolbox.js` | 81 |  |
| `ui/js/pages/update.js` | 68 |  |
| `ui/js/pages/wizard.js` | 239 |  |
| `ui/js/router.js` | 70 | 页面路由: 每个页面第一次进入时建立 DOM, 之后保留 (监视器、作业日志不会因切换页面消失) |
| `ui/js/s2t.json` | 1 |  |
| `ui/js/sound.js` | 197 | 音效引擎: 全部用 Web Audio 即时合成 (不需要音档, 没有版权问题), 加上选用的中文语音播报. |
| `ui/js/state.js` | 59 | 全局状态 (设定、开发板、串口、项目) + 简单订阅 |
| `ui/js/tasks.js` | 129 | 作业 (Task) 追踪: 日志串流、进度、提示卡片, 以及底部全局作业列 |
| `ui/js/ui.js` | 111 | 通用介面元件: DOM helper、toast、modal、confirm、格式化 |
| `ui/vendor/addon-fit.js` | 2 |  |
| `ui/vendor/xterm.LICENSE` | 21 |  |
| `ui/vendor/xterm.css` | 285 |  |
| `ui/vendor/xterm.js` | 6 |  |
