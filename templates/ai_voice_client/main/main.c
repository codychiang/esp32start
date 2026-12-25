/*
 * AI 语音助手客户端 (骨架)
 *
 *   按住 BOOT 键说话 → 麦克风 PCM 透过 WebSocket 串流到伺服器
 *   放开 → 伺服器做 语音辨识 → 大型语言模型 → 语音合成, 把 PCM 传回来播放
 *
 * 通讯协定 (与 tools/voice_server.py 对应):
 *   装置 → 伺服器  文字 {"type":"start","rate":16000}   开始一段语音
 *                  二进位 PCM16 mono                     音频 (每 20 ms 一包)
 *                  文字 {"type":"stop"}                  结束
 *   伺服器 → 装置  文字 {"type":"text","role":"user|assistant","text":"…"}
 *                  二进位 PCM16 mono 16 kHz              要播放的语音
 *                  文字 {"type":"tts_end"}               播放结束
 *
 * 伺服器位址在 menuconfig → ChipForge AI Voice 设定, 例如 ws://192.168.1.10:8765/voice
 */
#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/stream_buffer.h"
#include "driver/gpio.h"
#include "esp_log.h"
#include "esp_websocket_client.h"
#include "cf_audio.h"
#include "cf_wifi.h"
#include "sdkconfig.h"

static const char *TAG = "ai_voice";
#define RATE 16000
#define FRAME 320 /* 20 ms */

static esp_websocket_client_handle_t s_ws;
static StreamBufferHandle_t s_play;
static volatile bool s_talking;

static void ws_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    esp_websocket_event_data_t *e = data;
    switch (id) {
    case WEBSOCKET_EVENT_CONNECTED:
        ESP_LOGI(TAG, "已连上伺服器 %s", CONFIG_CF_AI_SERVER_URL);
        break;
    case WEBSOCKET_EVENT_DISCONNECTED:
        ESP_LOGW(TAG, "与伺服器断线，自动重连中…");
        break;
    case WEBSOCKET_EVENT_DATA:
        if (e->op_code == 0x2 || (e->op_code == 0x0 && e->data_len > 0 && !s_talking)) {
            xStreamBufferSend(s_play, e->data_ptr, e->data_len, pdMS_TO_TICKS(200));
        } else if (e->op_code == 0x1) {
            printf("\033[36m[伺服器]\033[0m %.*s\n", e->data_len, (const char *)e->data_ptr);
        }
        break;
    default:
        break;
    }
}

static void play_task(void *arg)
{
    static int16_t buf[FRAME];
    while (1) {
        size_t n = xStreamBufferReceive(s_play, buf, sizeof(buf), portMAX_DELAY);
        if (n >= 2) cf_spk_write(buf, n / 2);
    }
}

static void talk_task(void *arg)
{
    static int16_t pcm[FRAME];
    gpio_config_t io = {.pin_bit_mask = 1ULL << CONFIG_CF_AI_PTT_GPIO, .mode = GPIO_MODE_INPUT, .pull_up_en = 1};
    gpio_config(&io);
    while (1) {
        bool pressed = gpio_get_level(CONFIG_CF_AI_PTT_GPIO) == 0;
        if (pressed && !s_talking) {
            if (!esp_websocket_client_is_connected(s_ws)) {
                ESP_LOGW(TAG, "尚未连上伺服器");
                vTaskDelay(pdMS_TO_TICKS(500));
                continue;
            }
            s_talking = true;
            xStreamBufferReset(s_play);
            const char *start = "{\"type\":\"start\",\"rate\":16000}";
            esp_websocket_client_send_text(s_ws, start, strlen(start), portMAX_DELAY);
            ESP_LOGI(TAG, "🎤 录音中… (放开按键送出)");
        }
        if (s_talking) {
            size_t n = cf_mic_read(pcm, FRAME);
            esp_websocket_client_send_bin(s_ws, (const char *)pcm, n * 2, pdMS_TO_TICKS(200));
            if (!pressed) {
                s_talking = false;
                const char *stop = "{\"type\":\"stop\"}";
                esp_websocket_client_send_text(s_ws, stop, strlen(stop), portMAX_DELAY);
                ESP_LOGI(TAG, "已送出，等待回覆…");
            }
        } else {
            cf_mic_read(pcm, FRAME);  // 持续读取, 避免 DMA 溢位
        }
    }
}

void app_main(void)
{
    ESP_ERROR_CHECK(cf_mic_init(RATE));
    ESP_ERROR_CHECK(cf_spk_init(RATE));
    s_play = xStreamBufferCreate(48 * 1024, 2);
    assert(s_play);

    if (cf_wifi_connect(CONFIG_CF_WIFI_SSID, CONFIG_CF_WIFI_PASSWORD, 30000) != ESP_OK) {
        ESP_LOGE(TAG, "Wi-Fi 未连线，请在 menuconfig 设定 SSID 与密码");
    }
    esp_websocket_client_config_t cfg = {
        .uri = CONFIG_CF_AI_SERVER_URL,
        .buffer_size = 4096,
        .reconnect_timeout_ms = 3000,
        .network_timeout_ms = 10000,
    };
    s_ws = esp_websocket_client_init(&cfg);
    esp_websocket_register_events(s_ws, WEBSOCKET_EVENT_ANY, ws_event, NULL);
    esp_websocket_client_start(s_ws);

    xTaskCreate(play_task, "play", 4096, NULL, 6, NULL);
    xTaskCreate(talk_task, "talk", 6144, NULL, 5, NULL);
    ESP_LOGI(TAG, "就绪：按住 GPIO%d (BOOT) 说话", CONFIG_CF_AI_PTT_GPIO);
}
