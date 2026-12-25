# I2S 麦克风录音 (INMP441)

> AI 语音的第一步：把声音正确地收进来。用 ChipForge 的音频调试工具「看见」声音。

[[template:i2s_mic_record]]

## 接线

| INMP441 | ESP32-S3 | 说明 |
|---|---|---|
| VDD | 3V3 | **不要接 5V** |
| GND | GND | |
| L/R | GND | 接 GND = 左声道 |
| SCK | GPIO5 | 位元时脉 (BCLK) |
| WS | GPIO4 | 左右声道时脉 (LRCLK) |
| SD | GPIO6 | 资料 |

脚位都可以在 menuconfig → ChipForge Audio 修改 (避开 GPIO0、45、46 这些开机脚位)。

## I2S 是什么

I2S 是专门传数位音频的介面，三条线：**BCLK** (每个 bit 一个脉冲)、**WS** (切换左右声道)、**DATA**。ESP-IDF v5 的新 API：

```c
i2s_chan_config_t chan = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
i2s_new_channel(&chan, NULL, &rx);

i2s_std_config_t std = {
    .clk_cfg  = I2S_STD_CLK_DEFAULT_CONFIG(16000),
    .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO),
    .gpio_cfg = { .bclk = 5, .ws = 4, .din = 6, ... },
};
i2s_channel_init_std_mode(rx, &std);
i2s_channel_enable(rx);
```

## 24-bit 转 16-bit

INMP441 输出 24-bit 资料，**靠左对齐**放在 32-bit 里。语音辨识只需要 16-bit，所以右移：

```c
int32_t v = raw[i] >> (16 - GAIN_SHIFT);   // GAIN_SHIFT 每 +1 ≈ +6 dB
```

## 用 ChipForge 看见声音 👀

光看数字很难判断麦克风好不好。改用 **audio_dump** 模板：

[[template:audio_dump]]

1. 建立 audio_dump 项目，编译烧录。
2. 打开左侧 **音频调试**，按「开始接收」。
3. 对著麦克风说话，就会看到即时**波形、音量表、频谱**，还能**录成 WAV** 在电脑上播放。

!!! tip "音量参考值"
    - 安静环境：约 -60 ~ -50 dBFS
    - 正常说话 (30 cm)：约 -30 ~ -15 dBFS
    - 出现「削波」警告：把 `CF_MIC_GAIN_SHIFT` 调小

## 排错

| 现象 | 可能原因 |
|---|---|
| 一直 -90 dBFS | SD 接错脚、L/R 浮接、VDD 没接 |
| 有声音但很小 | GAIN_SHIFT 调大 |
| 嗡嗡声、频谱 50/60 Hz 有尖峰 | 电源杂讯，用短线、加 100µF 电容 |
| 声音断断续续 | 掉包：UART 鲍率要 921600，或改用 USB-Serial-JTAG 口 |
