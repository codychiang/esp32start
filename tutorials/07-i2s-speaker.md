# I2S 喇叭播放 (MAX98357A)

> 让装置开口说话。学会产生波形、避免爆音、调整音量。

[[template:i2s_speaker_play]]

## 接线

| MAX98357A | ESP32-S3 |
|---|---|
| VIN | 5V (音量较大) 或 3V3 |
| GND | GND |
| BCLK | GPIO15 |
| LRC | GPIO16 |
| DIN | GPIO7 |
| SD / GAIN | 不接 (默认增益 9 dB) |

喇叭接到功放的 `+` / `-` 端子。

## 播放 PCM

```c
i2s_chan_config_t chan = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_1, I2S_ROLE_MASTER);
chan.auto_clear = true;        // 没资料时自动输出静音, 避免「滋滋」声
i2s_new_channel(&chan, &tx, NULL);
...
i2s_channel_write(tx, pcm, bytes, &written, portMAX_DELAY);
```

麦克风用 `I2S_NUM_0`、喇叭用 `I2S_NUM_1`，两者可以同时运作 (全双工)。

## 产生正弦波

```c
for (int i = 0; i < n; i++) {
    buf[i] = sinf(phase) * 32767 * amp;
    phase += 2 * M_PI * freq / RATE;
}
```

!!! tip "淡入淡出避免爆音"
    声音突然开始或结束会产生「啪」一声。模板在每个音符前后各做 5 ms 的线性淡入淡出。

## 音量

数位音量就是把每个取样乘上比例：`out = in * volume / 100`。注意不要超过 32767，否则会削波失真。

## 供电注意

喇叭大声时电流可达数百 mA，可能造成 **Brownout (电压不足) 重启**。ChipForge 监视器侦测到会提示。解法：

- 功放 VIN 改接 5V，或独立供电
- 在 5V 与 GND 之间加 470µF 电解电容

## 练习

- 修改 `melody()` 播放你喜欢的歌。
- 结合上一课：把麦克风收到的声音直接送到喇叭 (注意回授啸叫！)。
