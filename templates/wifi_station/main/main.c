/*
 * Wi-Fi 连线 + HTTP 取得网路时间
 * 1. 连上 Wi-Fi (menuconfig → ChipForge Wi-Fi 设定 SSID/密码)
 * 2. 用 esp_http_client 抓一个网页, 印出状态码与大小
 * 3. 每 5 秒印出讯号强度 (RSSI)
 */
#include <stdio.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_http_client.h"
#include "esp_log.h"
#include "cf_wifi.h"
#include "sdkconfig.h"

static const char *TAG = "wifi_demo";

static void http_demo(void)
{
    esp_http_client_config_t cfg = {
        .url = "http://example.com/",
        .timeout_ms = 8000,
    };
    esp_http_client_handle_t c = esp_http_client_init(&cfg);
    esp_err_t err = esp_http_client_perform(c);
    if (err == ESP_OK) {
        ESP_LOGI(TAG, "HTTP GET %s → 状态 %d，%lld bytes", cfg.url, esp_http_client_get_status_code(c),
                 esp_http_client_get_content_length(c));
    } else {
        ESP_LOGE(TAG, "HTTP 失败: %s", esp_err_to_name(err));
    }
    esp_http_client_cleanup(c);
}

void app_main(void)
{
    if (cf_wifi_connect(CONFIG_CF_WIFI_SSID, CONFIG_CF_WIFI_PASSWORD, 20000) != ESP_OK) {
        ESP_LOGE(TAG, "20 秒内没有连上 Wi-Fi，请到 menuconfig 检查 SSID / 密码。会持续在背景重试。");
    } else {
        http_demo();
    }
    while (1) {
        if (cf_wifi_connected()) {
            int rssi = cf_wifi_rssi();
            ESP_LOGI(TAG, "IP %s · 讯号 %d dBm (%s)", cf_wifi_ip(), rssi,
                     rssi > -55 ? "很好" : rssi > -70 ? "普通" : "偏弱");
        }
        vTaskDelay(pdMS_TO_TICKS(5000));
    }
}
