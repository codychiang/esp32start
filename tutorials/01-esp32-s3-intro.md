# 认识 ESP32-S3 与开发板

> 为什么做 AI 语音要选 ESP32-S3？模组型号怎么看？买哪块板子？

## ESP32 家族一览

| 芯片 | 核心 | Wi-Fi / 蓝牙 | 特色 | 适合 |
|---|---|---|---|---|
| ESP32 | 双核 Xtensa 240 MHz | Wi-Fi 4 + BT Classic + BLE | 最经典、资料最多 | 一般 IoT |
| **ESP32-S3** | 双核 Xtensa 240 MHz + **向量指令** | Wi-Fi 4 + BLE 5 | **AI 加速、支持 Octal PSRAM、内置 USB** | **AI 语音、影像** |
| ESP32-C3 | 单核 RISC-V 160 MHz | Wi-Fi 4 + BLE 5 | 便宜、省电 | 简单感测器 |
| ESP32-C6 | 单核 RISC-V 160 MHz | **Wi-Fi 6** + BLE 5 + Zigbee/Thread | Matter 智能家居 | 智能家居 |
| ESP32-P4 | 双核 RISC-V 400 MHz | 无 (需外接) | 高效能多媒体 | 屏幕、影像 |

!!! tip "结论"
    做「会听会说」的 AI 语音装置，**ESP32-S3** 是目前最佳选择：乐鑫的 ESP-SR (唤醒词、命令词、降噪) 对 S3 支持最完整，向量指令让神经网路跑得动。

## 看懂模组型号

模组上会印类似 `ESP32-S3-WROOM-1-N16R8` 的型号：

- **N16** → 16 MB Flash (存放程序与语音模型)
- **R8** → 8 MB PSRAM (外部内存，放音频缓冲与 AI 模型执行空间)
- R8 是 **Octal** PSRAM；R2 是 **Quad** PSRAM

| 型号 | Flash | PSRAM | AI 语音 |
|---|---|---|---|
| N8 | 8 MB | 无 | ❌ 不能跑 ESP-SR |
| N8R2 | 8 MB | 2 MB | ⚠️ 只够简单应用 |
| **N16R8** | 16 MB | 8 MB | ✅ **推荐** |

## 推荐的入门硬件

| 项目 | 建议 |
|---|---|
| 开发板 | ESP32-S3-DevKitC-1 **N16R8** (或其他 N16R8 的 S3 板) |
| 麦克风 | INMP441 I2S 数位麦克风模组 |
| 功放 | MAX98357A I2S 功放模组 |
| 喇叭 | 4Ω / 8Ω 3W 小喇叭 |
| 其他 | 面包板、杜邦线、**能传资料的** USB-C 线 |

## 开发板上的两个 USB 口

ESP32-S3-DevKitC-1 通常有两个 USB-C 口：

- **UART 口**：经过 USB 转串口芯片 (CP2102 / CH343)，Windows 会出现 COM 口。
- **USB 口**：直接接到 ESP32-S3 内置的 **USB-Serial-JTAG**，同样会出现 COM 口，而且**可以直接做 JTAG 断点除错**，不需要额外的除错器。

!!! note "ChipForge 会自动辨识"
    顶部的串口选单会显示每个 COM 口的芯片类型 (`CP210x`、`CH343`、`USB-JTAG`…)，不用猜哪个是哪个。

## 本课程路线

1. 安装开发环境 (ChipForge 安装精灵)
2. Hello World：编译、烧录、监视
3. GPIO：LED 与按键
4. Wi-Fi 连线
5. I2S 麦克风录音
6. I2S 喇叭播放
7. ESP-SR 离线唤醒词
8. 云端 AI 语音助手
9. 除错实战
