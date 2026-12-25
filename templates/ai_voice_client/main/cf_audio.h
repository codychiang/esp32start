/*
 * cf_audio — ChipForge 模板共用的 I2S 麦克风 / 喇叭驱动
 *   麦克风: INMP441 (I2S, 24-bit 放在 32-bit slot, L/R 接 GND = 左声道)
 *   喇叭:   MAX98357A (I2S, 16-bit)
 * 脚位在 menuconfig → ChipForge Audio 设定.
 */
#pragma once
#include <stddef.h>
#include <stdint.h>
#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

esp_err_t cf_mic_init(uint32_t sample_rate);
/* 读取 n 个 16-bit 单声道取样, 回传实际读到的数量 */
size_t cf_mic_read(int16_t *out, size_t n);

esp_err_t cf_spk_init(uint32_t sample_rate);
/* 写入 n 个 16-bit 单声道取样 (阻塞直到写入 DMA) */
size_t cf_spk_write(const int16_t *in, size_t n);
void cf_spk_set_volume(int percent);

/* 计算 RMS dBFS (-90 ~ 0) */
float cf_dbfs(const int16_t *s, size_t n);

#ifdef __cplusplus
}
#endif
