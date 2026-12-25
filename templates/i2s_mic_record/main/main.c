/*
 * I2S 麦克风录音 (INMP441)
 * 每 100 ms 计算一次音量 (dBFS) 并在终端画出音量条; 说话时会跳动.
 * 想看波形 / 频谱 / 录成 WAV, 请改用 audio_dump 模板配合 ChipForge「音频调试」.
 */
#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_log.h"
#include "cf_audio.h"
#include "sdkconfig.h"

#define FRAME_MS 100
#define FRAME_SAMPLES (CONFIG_CF_SAMPLE_RATE * FRAME_MS / 1000)

static const char *TAG = "mic";

void app_main(void)
{
    ESP_ERROR_CHECK(cf_mic_init(CONFIG_CF_SAMPLE_RATE));
    static int16_t buf[FRAME_SAMPLES];
    float noise_floor = 0, peak_db = -90;
    int frames = 0;

    ESP_LOGI(TAG, "开始录音，对著麦克风说话看看音量条 ▼");
    while (1) {
        size_t n = cf_mic_read(buf, FRAME_SAMPLES);
        float db = cf_dbfs(buf, n);
        if (frames < 20) noise_floor += db / 20;  // 前 2 秒当作环境底噪
        if (db > peak_db) peak_db = db;
        frames++;

        int bars = (int)((db + 70) / 70 * 40);
        if (bars < 0) bars = 0;
        if (bars > 40) bars = 40;
        char bar[41];
        memset(bar, '#', bars);
        memset(bar + bars, '.', 40 - bars);
        bar[40] = 0;
        const char *color = db > -10 ? "\033[31m" : db > -30 ? "\033[33m" : "\033[32m";
        printf("%s[%s]\033[0m %6.1f dBFS", color, bar, db);
        if (frames == 20) printf("   ← 环境底噪约 %.1f dBFS", noise_floor);
        if (db > -3) printf("   ⚠ 削波! 降低 CF_MIC_GAIN_SHIFT");
        if (frames > 20 && db < -85) printf("   ⚠ 几乎没有讯号，检查接线");
        printf("\n");
    }
}
