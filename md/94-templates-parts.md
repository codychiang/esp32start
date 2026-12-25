<!-- 本档由 tools/gen_md.py 自动产生，请勿手动修改 -->

# 项目模板与元件库

## 项目模板 (templates/)

每个模板是完整的 ESP-IDF 项目，加上 `template.json` (说明) 与可选的 `wiring.svg` (接线图)。
建立项目时整个资料夹被复制，`project()` 名称会改成项目名称。

### `ai_voice_client` — AI 语音助手客户端

云端 AI 语音装置的完整骨架：I2S 录音、WebSocket 双向串流、播放缓冲。搭配 ChipForge 附带的 tools\voice_server.py (默认为回音测试，可接上任何语音辨识 / 大型语言模型 / 语音合成服务)。伺服器位址与 Wi-Fi 在 menuconfig → ChipForge AI Voice 设定。

- 分类 / 难度：ai / 进阶
- 芯片：esp32s3, esp32, esp32c3, esp32c6
- 硬件：INMP441 麦克风、MAX98357A + 喇叭、2.4 GHz Wi-Fi、电脑执行 voice_server.py
- 对应课程：09-ai-voice-cloud
- 档案：`templates/ai_voice_client/CMakeLists.txt`, `templates/ai_voice_client/main/CMakeLists.txt`, `templates/ai_voice_client/main/Kconfig.projbuild`, `templates/ai_voice_client/main/cf_audio.c`, `templates/ai_voice_client/main/cf_audio.h`, `templates/ai_voice_client/main/cf_wifi.c`, `templates/ai_voice_client/main/cf_wifi.h`, `templates/ai_voice_client/main/idf_component.yml`, `templates/ai_voice_client/main/main.c`, `templates/ai_voice_client/sdkconfig.defaults`, `templates/ai_voice_client/template.json`

### `audio_dump` — 音频串流 (音频调试工具用)

调试 AI 语音最重要的工具：在电脑上「听到」板子收到的声音。资料以 CFAU 封包透过串口送出 (文字日志可同时存在)。使用 UART 时鲍率为 921600 (监视器请选 921600)；ESP32-S3 接内置 USB 口并把主控台设为 USB-Serial-JTAG 时则不受鲍率限制。

- 分类 / 难度：audio / 入门
- 芯片：esp32s3, esp32, esp32c3, esp32c6, esp32s2
- 硬件：INMP441 I2S 麦克风模组
- 对应课程：06-i2s-microphone
- 档案：`templates/audio_dump/CMakeLists.txt`, `templates/audio_dump/main/CMakeLists.txt`, `templates/audio_dump/main/Kconfig.projbuild`, `templates/audio_dump/main/cf_audio.c`, `templates/audio_dump/main/cf_audio.h`, `templates/audio_dump/main/main.c`, `templates/audio_dump/sdkconfig.defaults`, `templates/audio_dump/template.json`, `templates/audio_dump/wiring.svg`

### `blink` — LED 闪烁 + 按键

学习 GPIO 输出、输入与中断。支持一般 LED 与 ESP32-S3-DevKitC 板载的 WS2812 RGB 彩灯 (透过 led_strip 组件)。按 BOOT 键 (GPIO0) 会触发中断，切换闪烁速度与颜色。脚位可在 menuconfig → ChipForge Blink 设定。

- 分类 / 难度：basic / 入门
- 芯片：esp32s3, esp32, esp32c3, esp32c6, esp32s2, esp32h2
- 硬件：开发板 (板载 LED 或 WS2812)、可选：外接 LED + 220Ω 电阻
- 对应课程：04-gpio-blink
- 档案：`templates/blink/CMakeLists.txt`, `templates/blink/main/CMakeLists.txt`, `templates/blink/main/Kconfig.projbuild`, `templates/blink/main/idf_component.yml`, `templates/blink/main/main.c`, `templates/blink/template.json`

### `board_probe` — 板子体检 (陌生板子探索)

适合拿到没有原理图的板子 (例如改造的 DAPLink)。开机印出芯片、Flash、PSRAM、MAC；每 0.2 秒检查所有可读 GPIO 的电平变化 (按下按键时会印出是哪一脚)；并依序让候选 GPIO 输出高低电平各 1 秒，观察哪颗 LED 在闪，序列埠会同时印出目前是哪一脚。

- 分类 / 难度：basic / 入门
- 芯片：esp32s3, esp32, esp32c3, esp32c6, esp32s2
- 硬件：任一 ESP32 开发板 (含没有原理图的板子)
- 对应课程：04-gpio-blink
- 档案：`templates/board_probe/CMakeLists.txt`, `templates/board_probe/main/CMakeLists.txt`, `templates/board_probe/main/main.c`, `templates/board_probe/template.json`

### `esp_sr_wakeword` — ESP-SR 离线唤醒词

在 ESP32-S3 本地执行语音前端 (AFE：降噪、VAD) 与 WakeNet 唤醒词模型，延迟低且不需网路。是做智能音箱、语音助手的入口。第一次编译会从组件仓库下载 esp-sr (约 100 MB)。唤醒词可在 menuconfig → ESP Speech Recognition 更换。

- 分类 / 难度：ai / 进阶
- 芯片：esp32s3
- 硬件：ESP32-S3 N16R8 (16MB Flash + 8MB PSRAM)、INMP441 麦克风、可选：MAX98357A + 喇叭
- 对应课程：08-esp-sr-wakeword
- 档案：`templates/esp_sr_wakeword/CMakeLists.txt`, `templates/esp_sr_wakeword/main/CMakeLists.txt`, `templates/esp_sr_wakeword/main/Kconfig.projbuild`, `templates/esp_sr_wakeword/main/cf_audio.c`, `templates/esp_sr_wakeword/main/cf_audio.h`, `templates/esp_sr_wakeword/main/idf_component.yml`, `templates/esp_sr_wakeword/main/main.c`, `templates/esp_sr_wakeword/partitions.csv`, `templates/esp_sr_wakeword/sdkconfig.defaults`, `templates/esp_sr_wakeword/template.json`

### `hello` — Hello ChipForge

最简单的起手式。开机后印出芯片资讯、Flash 与 PSRAM 容量、可用堆积内存，并每秒印出执行时间。适合拿来确认板子、驱动与烧录流程都正常。

- 分类 / 难度：basic / 入门
- 芯片：esp32s3, esp32, esp32c3, esp32c6, esp32s2, esp32h2, esp32p4, esp32c5, esp32c2
- 硬件：任一 ESP32 开发板
- 对应课程：03-hello-world
- 档案：`templates/hello/CMakeLists.txt`, `templates/hello/main/CMakeLists.txt`, `templates/hello/main/main.c`, `templates/hello/template.json`

### `i2s_mic_record` — I2S 麦克风录音

AI 语音的第一步：把声音收进来。使用 I2S 标准模式读取 INMP441 (24-bit)，转成 16-bit、16 kHz 单声道，每 100 ms 计算 RMS 音量。可在 menuconfig → ChipForge Audio 修改脚位与数位增益。

- 分类 / 难度：audio / 入门
- 芯片：esp32s3, esp32, esp32c3, esp32c6, esp32s2
- 硬件：INMP441 I2S 麦克风模组、杜邦线 × 6
- 对应课程：06-i2s-microphone
- 档案：`templates/i2s_mic_record/CMakeLists.txt`, `templates/i2s_mic_record/main/CMakeLists.txt`, `templates/i2s_mic_record/main/Kconfig.projbuild`, `templates/i2s_mic_record/main/cf_audio.c`, `templates/i2s_mic_record/main/cf_audio.h`, `templates/i2s_mic_record/main/main.c`, `templates/i2s_mic_record/template.json`, `templates/i2s_mic_record/wiring.svg`

### `i2s_speaker_play` — I2S 喇叭播放

AI 语音的另一半：把声音放出来。以 I2S 输出 16 kHz 16-bit 单声道 PCM 到 MAX98357A，含淡入淡出避免爆音，按 BOOT 键调整音量。脚位可在 menuconfig → ChipForge Audio 修改。

- 分类 / 难度：audio / 入门
- 芯片：esp32s3, esp32, esp32c3, esp32c6, esp32s2
- 硬件：MAX98357A I2S 功放模组、4Ω/8Ω 3W 小喇叭
- 对应课程：07-i2s-speaker
- 档案：`templates/i2s_speaker_play/CMakeLists.txt`, `templates/i2s_speaker_play/main/CMakeLists.txt`, `templates/i2s_speaker_play/main/Kconfig.projbuild`, `templates/i2s_speaker_play/main/cf_audio.c`, `templates/i2s_speaker_play/main/cf_audio.h`, `templates/i2s_speaker_play/main/main.c`, `templates/i2s_speaker_play/template.json`, `templates/i2s_speaker_play/wiring.svg`

### `ota_ready` — OTA 无线更新骨架

第一次用 USB 烧录后，之后改程序只要按「推送」就能无线更新。使用两个 OTA 分区，新版本开机若无法连上 Wi-Fi 会自动退回旧版本 (rollback)。在 app_logic() 写你自己的功能，Wi-Fi 帐密在 menuconfig → ChipForge Wi-Fi。

- 分类 / 难度：ota / 中级
- 芯片：esp32s3, esp32, esp32c3, esp32c6, esp32s2, esp32c5
- 硬件：Flash ≥ 4 MB 的开发板、2.4 GHz Wi-Fi
- 对应课程：05-wifi
- 档案：`templates/ota_ready/CMakeLists.txt`, `templates/ota_ready/main/CMakeLists.txt`, `templates/ota_ready/main/Kconfig.projbuild`, `templates/ota_ready/main/cf_wifi.c`, `templates/ota_ready/main/cf_wifi.h`, `templates/ota_ready/main/main.c`, `templates/ota_ready/sdkconfig.defaults`, `templates/ota_ready/template.json`

### `wifi_station` — Wi-Fi 连线 + HTTP

所有云端 AI 功能的基础。包含自动重连、断线原因说明 (密码错误 / 找不到 SSID)，连线后印出 CHIPFORGE_IP 让 ChipForge 自动记录板子 IP。Wi-Fi 名称与密码在 menuconfig → ChipForge Wi-Fi 设定。

- 分类 / 难度：network / 入门
- 芯片：esp32s3, esp32, esp32c3, esp32c6, esp32s2, esp32c5
- 硬件：任一有 Wi-Fi 的 ESP32 开发板、2.4 GHz Wi-Fi
- 对应课程：05-wifi
- 档案：`templates/wifi_station/CMakeLists.txt`, `templates/wifi_station/main/CMakeLists.txt`, `templates/wifi_station/main/Kconfig.projbuild`, `templates/wifi_station/main/cf_wifi.c`, `templates/wifi_station/main/cf_wifi.h`, `templates/wifi_station/main/main.c`, `templates/wifi_station/template.json`

## 元件库 (parts/)

每个元件 = `part.json` (说明与安装资讯) + `component/` (ESP-IDF 组件，加入项目时复制到 `components/cf_<名称>`)。

### `analog` — 旋钮 / 类比感测器 (ADC)

读取电位器、光敏电阻、土壤湿度等类比讯号，自动校正成 mV。

- 分类 / 介面：输入 / ADC
- 硬件：电位器：两端接 3V3 与 GND，中间脚接 ADC1 脚位 (Wi-Fi 开启时不要用 ADC2)
- 依赖组件：esp_adc
- 写入 sdkconfig.defaults：—
- 档案：`parts/analog/component/CMakeLists.txt`, `parts/analog/component/Kconfig`, `parts/analog/component/cf_analog.c`, `parts/analog/component/include/cf_analog.h`

```c
#include "cf_analog.h"

cf_analog_init(CONFIG_CF_ANALOG_GPIO);
int mv = cf_analog_read_mv();   // 0 ~ 约 3100 mV
printf("pot=%d\n", mv);         // 打开监视器的「绘图」就能看到曲线
```

### `bme280` — 温湿度气压 BME280

Bosch BME280 (或 BMP280) 温度、湿度、气压，含官方补偿公式，自动侦测位址 0x76/0x77。

- 分类 / 介面：感测器 / I2C
- 硬件：VCC 3V3、GND、SDA、SCL 接 GPIO (模组多半已有上拉电阻)
- 依赖组件：esp_driver_i2c
- 写入 sdkconfig.defaults：—
- 档案：`parts/bme280/component/CMakeLists.txt`, `parts/bme280/component/Kconfig`, `parts/bme280/component/cf_bme280.c`, `parts/bme280/component/include/cf_bme280.h`

```c
#include "cf_bme280.h"

ESP_ERROR_CHECK(cf_bme280_init(CONFIG_CF_BME280_SDA, CONFIG_CF_BME280_SCL));
cf_bme280_data_t v;
if (cf_bme280_read(&v) == ESP_OK) {
    printf("temp=%.2f hum=%.1f pres=%.1f\n", v.temp_c, v.humidity, v.pressure_hpa);
}
```

### `button` — 按键 (去弹跳 / 长按)

任何 GPIO 按键：自动去弹跳，区分短按、长按，用回呼函数处理。

- 分类 / 介面：输入 / GPIO
- 硬件：按键一端接 GPIO，另一端接 GND (使用内部上拉)
- 依赖组件：esp_driver_gpio
- 写入 sdkconfig.defaults：—
- 档案：`parts/button/component/CMakeLists.txt`, `parts/button/component/Kconfig`, `parts/button/component/cf_button.c`, `parts/button/component/include/cf_button.h`

```c
#include "cf_button.h"

static void on_btn(cf_button_event_t ev)
{
    printf(ev == CF_BUTTON_LONG ? "长按\n" : "短按\n");
}

// app_main 里:
cf_button_start(CONFIG_CF_BUTTON_GPIO, on_btn);
```

### `buzzer` — 无源蜂鸣器

播放指定频率的音、提示音与简单旋律。

- 分类 / 介面：输出 / PWM (LEDC)
- 硬件：无源蜂鸣器 + 接 GPIO (可串 100Ω)，- 接 GND；大声时用 NPN 电晶体驱动
- 依赖组件：esp_driver_ledc
- 写入 sdkconfig.defaults：—
- 档案：`parts/buzzer/component/CMakeLists.txt`, `parts/buzzer/component/Kconfig`, `parts/buzzer/component/cf_buzzer.c`, `parts/buzzer/component/include/cf_buzzer.h`

```c
#include "cf_buzzer.h"

cf_buzzer_init(CONFIG_CF_BUZZER_GPIO);
cf_buzzer_beep(2000, 100);      // 2 kHz 响 100 ms
cf_buzzer_play_startup();       // 开机音效
```

### `dht` — 温湿度 DHT22 / DHT11

读取 DHT22 (AM2302) 或 DHT11 的温度与湿度，含校验。

- 分类 / 介面：感测器 / 单线
- 硬件：DHT22：VCC 3V3、GND、DATA 接 GPIO (模组通常已有 10k 上拉)
- 依赖组件：esp_driver_gpio
- 写入 sdkconfig.defaults：—
- 档案：`parts/dht/component/CMakeLists.txt`, `parts/dht/component/Kconfig`, `parts/dht/component/cf_dht.c`, `parts/dht/component/include/cf_dht.h`

```c
#include "cf_dht.h"

float t, h;
if (cf_dht_read(CONFIG_CF_DHT_GPIO, &t, &h) == ESP_OK) {
    printf("temp=%.1f hum=%.1f\n", t, h);
}
// 两次读取间隔至少 2 秒
```

### `fileshell` — 档案管理服务 (SPIFFS)

挂载 storage 分区的 SPIFFS 档案系统，并让 ChipForge「档案管理」在程序执行中浏览、上传、下载、删除板子上的档案。

- 分类 / 介面：工具 / 串口
- 硬件：不需要额外硬件。分区表需有名为 storage 的 spiffs 分区 (项目 → 分区表 → 套用「OTA 双分区 + 档案系统」)
- 依赖组件：—
- 写入 sdkconfig.defaults：—
- 档案：`parts/fileshell/component/CMakeLists.txt`, `parts/fileshell/component/Kconfig`, `parts/fileshell/component/cf_fileshell.c`, `parts/fileshell/component/include/cf_fileshell.h`

```c
#include "cf_fileshell.h"

// app_main 里加一行 (会自动挂载 /data):
cf_fileshell_start();

// 之后程序可以直接用 fopen("/data/xxx.txt", "r")
// 打开 ChipForge「档案管理」即可浏览与上传下载
```

### `hcsr04` — 超音波测距 HC-SR04

测量 2 ~ 400 cm 距离。

- 分类 / 介面：感测器 / GPIO
- 硬件：VCC 5V、GND、Trig 接 GPIO、Echo 经分压 (5V→3.3V) 接 GPIO；或使用 3.3V 版 HC-SR04P
- 依赖组件：esp_driver_gpio
- 写入 sdkconfig.defaults：—
- 档案：`parts/hcsr04/component/CMakeLists.txt`, `parts/hcsr04/component/Kconfig`, `parts/hcsr04/component/cf_hcsr04.c`, `parts/hcsr04/component/include/cf_hcsr04.h`

```c
#include "cf_hcsr04.h"

cf_hcsr04_init(CONFIG_CF_HCSR04_TRIG, CONFIG_CF_HCSR04_ECHO);
float cm = cf_hcsr04_read_cm();   // < 0 表示超出范围
printf("dist=%.1f\n", cm);
```

### `servo` — 舵机 SG90 / MG996R

用 LEDC 产生 50 Hz PWM 控制舵机角度 0~180°。

- 分类 / 介面：输出 / PWM (LEDC)
- 硬件：舵机：棕=GND、红=5V (外部供电较稳)、橘=讯号接 GPIO
- 依赖组件：esp_driver_ledc
- 写入 sdkconfig.defaults：—
- 档案：`parts/servo/component/CMakeLists.txt`, `parts/servo/component/Kconfig`, `parts/servo/component/cf_servo.c`, `parts/servo/component/include/cf_servo.h`

```c
#include "cf_servo.h"

cf_servo_init(CONFIG_CF_SERVO_GPIO);
cf_servo_set_angle(90);   // 转到 90 度
```

### `telemetry` — 系统监控 (执行仪表板)

每秒回报可用内存、PSRAM、每个任务的 CPU 使用率与堆栈剩余量，在 ChipForge「执行仪表板」即时显示。找内存泄漏与堆栈溢出的神器。

- 分类 / 介面：工具 / 串口
- 硬件：不需要额外硬件
- 依赖组件：—
- 写入 sdkconfig.defaults：`CONFIG_FREERTOS_USE_TRACE_FACILITY=y`, `CONFIG_FREERTOS_GENERATE_RUN_TIME_STATS=y`
- 档案：`parts/telemetry/component/CMakeLists.txt`, `parts/telemetry/component/cf_telemetry.c`, `parts/telemetry/component/include/cf_telemetry.h`

```c
#include "cf_telemetry.h"

// app_main 最前面加一行即可:
cf_telemetry_start(1000);   // 每 1000 ms 回报一次
// 然后打开 ChipForge「执行仪表板」
```

### `ws2812` — WS2812 RGB 灯条

控制 WS2812 / NeoPixel 灯条：设定颜色、亮度、彩虹效果。

- 分类 / 介面：输出 / RMT
- 硬件：灯条 DIN 接 GPIO、5V、GND；超过 10 颗请外接 5V 电源并共地
- 依赖组件：—
- 写入 sdkconfig.defaults：—
- 档案：`parts/ws2812/component/CMakeLists.txt`, `parts/ws2812/component/Kconfig`, `parts/ws2812/component/cf_ws2812.c`, `parts/ws2812/component/idf_component.yml`, `parts/ws2812/component/include/cf_ws2812.h`

```c
#include "cf_ws2812.h"

cf_ws2812_init(CONFIG_CF_WS2812_GPIO, CONFIG_CF_WS2812_COUNT);
cf_ws2812_fill(255, 80, 0);   // 全部橘色
cf_ws2812_rainbow(30);         // 彩虹动画 (每次呼叫前进一步)
```
