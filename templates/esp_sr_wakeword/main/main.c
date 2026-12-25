/*
 * ESP-SR 离线唤醒词 (WakeNet)
 *
 *  INMP441 → I2S 16 kHz → AFE (降噪 / VAD) → WakeNet → 侦测到唤醒词
 *  侦测到时印出 "WAKEWORD" 并用喇叭发出提示音 (若有接 MAX98357A).
 *
 * 唤醒词模型在 menuconfig → ESP Speech Recognition → Load Multiple Wake Words 选择,
 * 默认为「Hi,乐鑫」. 模型存放在 Flash 的 model 分区 (idf.py flash 会一起烧录).
 * 需要 ESP32-S3 + PSRAM (N16R8 建议).
 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_log.h"
#include "esp_heap_caps.h"
#include "esp_afe_sr_iface.h"
#include "esp_afe_sr_models.h"
#include "esp_afe_config.h"
#include "model_path.h"
#include "cf_audio.h"
#include "sdkconfig.h"

static const char *TAG = "wakeword";
static esp_afe_sr_iface_t *s_afe;
static esp_afe_sr_data_t *s_afe_data;
static volatile int s_detect_count;

static void beep(void)
{
#if CONFIG_CF_SR_BEEP
    static int16_t buf[1600];
    for (int i = 0; i < 1600; i++) buf[i] = (int16_t)(sinf(2 * (float)M_PI * 1200 * i / 16000) * 9000 * (1 - i / 1600.0f));
    cf_spk_write(buf, 1600);
#endif
}

static void feed_task(void *arg)
{
    int chunk = s_afe->get_feed_chunksize(s_afe_data);
    int nch = s_afe->get_feed_channel_num(s_afe_data);
    int16_t *buf = heap_caps_malloc(chunk * nch * sizeof(int16_t), MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    assert(buf);
    ESP_LOGI(TAG, "feed: chunk=%d channels=%d", chunk, nch);
    while (1) {
        cf_mic_read(buf, chunk * nch);  /* 单麦克风: nch = 1 */
        s_afe->feed(s_afe_data, buf);
    }
}

static void detect_task(void *arg)
{
    while (1) {
        afe_fetch_result_t *res = s_afe->fetch(s_afe_data);
        if (!res || res->ret_value == ESP_FAIL) continue;
        if (res->wakeup_state == WAKENET_DETECTED) {
            s_detect_count++;
            printf("\n\033[1;33m★ WAKEWORD 侦测到唤醒词！(第 %d 次, index=%d)\033[0m\n", s_detect_count, res->wake_word_index);
            beep();
        }
    }
}

void app_main(void)
{
    ESP_ERROR_CHECK(cf_mic_init(16000));
#if CONFIG_CF_SR_BEEP
    ESP_ERROR_CHECK(cf_spk_init(16000));
#endif
    srmodel_list_t *models = esp_srmodel_init("model");
    if (!models || models->num == 0) {
        ESP_LOGE(TAG, "找不到语音模型！请确认分区表有 model 分区，并用「编译并烧录」完整烧录一次。");
        return;
    }
    for (int i = 0; i < models->num; i++) ESP_LOGI(TAG, "模型 %d: %s", i, models->model_name[i]);

    /* "M" = 1 个麦克风, 没有回采 (reference) 通道 */
    afe_config_t *cfg = afe_config_init("M", models, AFE_TYPE_SR, AFE_MODE_LOW_COST);
    s_afe = esp_afe_handle_from_config(cfg);
    s_afe_data = s_afe->create_from_config(cfg);
    afe_config_free(cfg);

    ESP_LOGI(TAG, "就绪！对著麦克风说唤醒词 (默认「Hi，乐鑫」)。剩余 PSRAM %u KB",
             (unsigned)(heap_caps_get_free_size(MALLOC_CAP_SPIRAM) / 1024));
    xTaskCreatePinnedToCore(feed_task, "feed", 8 * 1024, NULL, 5, NULL, 0);
    xTaskCreatePinnedToCore(detect_task, "detect", 8 * 1024, NULL, 5, NULL, 1);
}
