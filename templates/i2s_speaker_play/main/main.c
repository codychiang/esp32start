/*
 * I2S 喇叭播放 (MAX98357A)
 * 依序播放: 扫频 (200 → 4000 Hz)、一段小旋律、提示音; 按 BOOT 键调整音量.
 */
#include <math.h>
#include <stdio.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "esp_log.h"
#include "cf_audio.h"
#include "sdkconfig.h"

static const char *TAG = "speaker";
#define RATE CONFIG_CF_SAMPLE_RATE
#define BOOT_GPIO 0

static void tone(float freq, int ms, float amp)
{
    static int16_t buf[256];
    static float phase = 0;
    int total = RATE * ms / 1000;
    int fade = RATE / 200;  // 5 ms 淡入淡出, 避免爆音
    for (int done = 0; done < total;) {
        int k = total - done > 256 ? 256 : total - done;
        for (int i = 0; i < k; i++) {
            int idx = done + i;
            float env = 1.0f;
            if (idx < fade) env = (float)idx / fade;
            else if (idx > total - fade) env = (float)(total - idx) / fade;
            buf[i] = freq > 0 ? (int16_t)(sinf(phase) * 32767 * amp * env) : 0;
            phase += 2 * (float)M_PI * freq / RATE;
            if (phase > 2 * (float)M_PI) phase -= 2 * (float)M_PI;
        }
        cf_spk_write(buf, k);
        done += k;
    }
}

static void sweep(void)
{
    ESP_LOGI(TAG, "扫频 200 → 4000 Hz");
    for (float f = 200; f < 4000; f *= 1.05f) tone(f, 30, 0.5f);
}

static void melody(void)
{
    /* 小星星 */
    static const float notes[] = {523, 523, 784, 784, 880, 880, 784, 0, 698, 698, 659, 659, 587, 587, 523};
    static const int lens[] = {300, 300, 300, 300, 300, 300, 500, 100, 300, 300, 300, 300, 300, 300, 600};
    ESP_LOGI(TAG, "播放旋律");
    for (size_t i = 0; i < sizeof(notes) / sizeof(notes[0]); i++) {
        tone(notes[i], lens[i], 0.45f);
        tone(0, 40, 0);
    }
}

void app_main(void)
{
    ESP_ERROR_CHECK(cf_spk_init(RATE));
    gpio_set_direction(BOOT_GPIO, GPIO_MODE_INPUT);
    gpio_set_pull_mode(BOOT_GPIO, GPIO_PULLUP_ONLY);
    int volume = 60;
    cf_spk_set_volume(volume);
    ESP_LOGI(TAG, "音量 %d%%，按 BOOT 键每次 +20%%", volume);
    while (1) {
        sweep();
        tone(0, 500, 0);
        melody();
        tone(0, 1000, 0);
        if (gpio_get_level(BOOT_GPIO) == 0) {
            volume = volume >= 100 ? 20 : volume + 20;
            cf_spk_set_volume(volume);
            ESP_LOGI(TAG, "音量 %d%%", volume);
        }
    }
}
