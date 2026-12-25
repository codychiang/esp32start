#include "cf_audio.h"

#include <math.h>
#include <stdlib.h>
#include "freertos/FreeRTOS.h"
#include "driver/i2s_std.h"
#include "esp_check.h"
#include "esp_log.h"
#include "sdkconfig.h"

static const char *TAG = "cf_audio";
static i2s_chan_handle_t s_rx, s_tx;
static int32_t *s_raw;
static size_t s_raw_cap;
static int s_volume = 70;

esp_err_t cf_mic_init(uint32_t sample_rate)
{
    i2s_chan_config_t chan = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
    chan.dma_frame_num = 240;
    ESP_RETURN_ON_ERROR(i2s_new_channel(&chan, NULL, &s_rx), TAG, "new rx channel");
    i2s_std_config_t std = {
        .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(sample_rate),
        .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO),
        .gpio_cfg = {
            .mclk = I2S_GPIO_UNUSED,
            .bclk = CONFIG_CF_MIC_SCK_GPIO,
            .ws = CONFIG_CF_MIC_WS_GPIO,
            .dout = I2S_GPIO_UNUSED,
            .din = CONFIG_CF_MIC_SD_GPIO,
        },
    };
#if CONFIG_CF_MIC_RIGHT_CHANNEL
    std.slot_cfg.slot_mask = I2S_STD_SLOT_RIGHT;
#else
    std.slot_cfg.slot_mask = I2S_STD_SLOT_LEFT;
#endif
    ESP_RETURN_ON_ERROR(i2s_channel_init_std_mode(s_rx, &std), TAG, "init rx");
    ESP_RETURN_ON_ERROR(i2s_channel_enable(s_rx), TAG, "enable rx");
    ESP_LOGI(TAG, "麦克风 SCK=%d WS=%d SD=%d @ %lu Hz", CONFIG_CF_MIC_SCK_GPIO, CONFIG_CF_MIC_WS_GPIO,
             CONFIG_CF_MIC_SD_GPIO, (unsigned long)sample_rate);
    return ESP_OK;
}

size_t cf_mic_read(int16_t *out, size_t n)
{
    if (n > s_raw_cap) {
        free(s_raw);
        s_raw = malloc(n * sizeof(int32_t));
        s_raw_cap = s_raw ? n : 0;
        if (!s_raw) return 0;
    }
    size_t bytes = 0;
    if (i2s_channel_read(s_rx, s_raw, n * sizeof(int32_t), &bytes, portMAX_DELAY) != ESP_OK) return 0;
    size_t got = bytes / sizeof(int32_t);
    for (size_t i = 0; i < got; i++) {
        /* INMP441: 24-bit 有号数靠左放在 32-bit. 右移 (16 - 增益) 位转成 16-bit */
        int32_t v = s_raw[i] >> (16 - CONFIG_CF_MIC_GAIN_SHIFT);
        if (v > 32767) v = 32767;
        if (v < -32768) v = -32768;
        out[i] = (int16_t)v;
    }
    return got;
}

esp_err_t cf_spk_init(uint32_t sample_rate)
{
    i2s_chan_config_t chan = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_1, I2S_ROLE_MASTER);
    chan.auto_clear = true;  // 没资料时输出静音, 避免杂音
    ESP_RETURN_ON_ERROR(i2s_new_channel(&chan, &s_tx, NULL), TAG, "new tx channel");
    i2s_std_config_t std = {
        .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(sample_rate),
        .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO),
        .gpio_cfg = {
            .mclk = I2S_GPIO_UNUSED,
            .bclk = CONFIG_CF_SPK_BCLK_GPIO,
            .ws = CONFIG_CF_SPK_LRC_GPIO,
            .dout = CONFIG_CF_SPK_DIN_GPIO,
            .din = I2S_GPIO_UNUSED,
        },
    };
    ESP_RETURN_ON_ERROR(i2s_channel_init_std_mode(s_tx, &std), TAG, "init tx");
    ESP_RETURN_ON_ERROR(i2s_channel_enable(s_tx), TAG, "enable tx");
    ESP_LOGI(TAG, "喇叭 BCLK=%d LRC=%d DIN=%d @ %lu Hz", CONFIG_CF_SPK_BCLK_GPIO, CONFIG_CF_SPK_LRC_GPIO,
             CONFIG_CF_SPK_DIN_GPIO, (unsigned long)sample_rate);
    return ESP_OK;
}

void cf_spk_set_volume(int percent)
{
    s_volume = percent < 0 ? 0 : percent > 100 ? 100 : percent;
}

size_t cf_spk_write(const int16_t *in, size_t n)
{
    int16_t buf[256];
    size_t done = 0;
    while (done < n) {
        size_t k = n - done > 256 ? 256 : n - done;
        for (size_t i = 0; i < k; i++) buf[i] = (int16_t)((int32_t)in[done + i] * s_volume / 100);
        size_t bytes = 0;
        if (i2s_channel_write(s_tx, buf, k * sizeof(int16_t), &bytes, portMAX_DELAY) != ESP_OK) break;
        done += bytes / sizeof(int16_t);
    }
    return done;
}

float cf_dbfs(const int16_t *s, size_t n)
{
    if (!n) return -90.0f;
    double acc = 0;
    for (size_t i = 0; i < n; i++) acc += (double)s[i] * s[i];
    double rms = sqrt(acc / n);
    if (rms < 1) return -90.0f;
    return (float)(20.0 * log10(rms / 32768.0));
}
