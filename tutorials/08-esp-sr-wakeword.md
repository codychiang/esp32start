# ESP-SR 离线唤醒词

> 不用网路，说「Hi，乐鑫」就能唤醒装置。认识语音前端 AFE 与 WakeNet。

[[template:esp_sr_wakeword]]

## ESP-SR 是什么

[ESP-SR](https://github.com/espressif/esp-sr) 是乐鑫的语音辨识框架，在 ESP32-S3 本地执行：

| 模块 | 功能 |
|---|---|
| **AFE** (Audio Front-End) | 降噪 (NS)、回声消除 (AEC)、波束成形 (BSS)、语音活动侦测 (VAD) |
| **WakeNet** | 唤醒词侦测，例如「Hi，乐鑫」「你好小智」 |
| **MultiNet** | 离线命令词，例如「打开电灯」「调高音量」(最多数百条) |

```text
麦克风 ──▶ AFE (降噪/VAD) ──▶ WakeNet ──▶ 唤醒！
                         └──▶ MultiNet ──▶ 「打开电灯」
```

## 硬件需求

- **ESP32-S3 + PSRAM** (建议 N16R8)
- 16 MB Flash：模型存在独立的 `model` 分区

模板的 `partitions.csv`：

```text
factory,  app,  factory, 0x10000, 4M,
model,    data, spiffs,  ,        6M,
```

## 程序流程

```c
srmodel_list_t *models = esp_srmodel_init("model");          // 从 model 分区载入
afe_config_t *cfg = afe_config_init("M", models, AFE_TYPE_SR, AFE_MODE_LOW_COST);
esp_afe_sr_iface_t *afe = esp_afe_handle_from_config(cfg);
esp_afe_sr_data_t *data = afe->create_from_config(cfg);
```

两个任务分别负责「喂资料」与「取结果」：

```c
// feed_task: 麦克风 → AFE
afe->feed(data, pcm);

// detect_task: AFE → 结果
afe_fetch_result_t *res = afe->fetch(data);
if (res->wakeup_state == WAKENET_DETECTED) { /* 唤醒！ */ }
```

`"M"` 表示 1 个麦克风通道。若有回采 (喇叭播放的声音接回 ADC 做回声消除) 则用 `"MR"`。

## 第一次编译

第一次编译会从组件仓库下载 esp-sr (约 100 MB)，请保持网路畅通。`idf.py flash` 会**同时烧录模型**到 model 分区。

## 更换唤醒词

menuconfig → `ESP Speech Recognition` → `Load Multiple Wake Words`，可选「Hi，ESP」「你好小智」「小爱同学」等内建模型。

!!! tip "提高唤醒率"
    - 用「音频调试」确认麦克风说话音量在 -30 ~ -20 dBFS
    - 麦克风远离喇叭与风扇
    - AFE 模式改 `AFE_MODE_HIGH_PERF` (较耗 CPU)

## 下一步：命令词

在 menuconfig 启用 MultiNet 中文模型，并用 `esp_mn_commands_add()` 加入自订命令，就能做到「唤醒 → 说命令 → 执行」的离线语音控制。
