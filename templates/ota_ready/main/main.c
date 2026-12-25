/*
 * ota_ready — 可透过 ChipForge 无线更新的程序骨架
 *
 *   GET  /info  → {"project","version","partition","idf","ip","uptime_s","free_heap"}
 *   POST /ota   → 上传新的 app .bin, 写入另一个 OTA 分区后重启
 *
 * 新版本开机后若 30 秒内正常 (Wi-Fi 连上), 呼叫 esp_ota_mark_app_valid_cancel_rollback();
 * 否则重启时 bootloader 会自动退回旧版本.
 * 在 app_logic() 写你自己的程序.
 */
#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_app_desc.h"
#include "esp_http_server.h"
#include "esp_log.h"
#include "esp_ota_ops.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "cf_wifi.h"
#include "sdkconfig.h"

static const char *TAG = "ota_ready";

static esp_err_t info_get(httpd_req_t *req)
{
    const esp_app_desc_t *d = esp_app_get_description();
    const esp_partition_t *p = esp_ota_get_running_partition();
    char json[320];
    snprintf(json, sizeof(json),
             "{\"project\":\"%s\",\"version\":\"%s\",\"partition\":\"%s\",\"idf\":\"%s\",\"ip\":\"%s\",\"uptime_s\":%lld,\"free_heap\":%lu}",
             d->project_name, d->version, p ? p->label : "?", d->idf_ver, cf_wifi_ip(),
             esp_timer_get_time() / 1000000, (unsigned long)esp_get_free_heap_size());
    httpd_resp_set_type(req, "application/json");
    return httpd_resp_sendstr(req, json);
}

static void restart_task(void *arg)
{
    vTaskDelay(pdMS_TO_TICKS(800));
    esp_restart();
}

static esp_err_t ota_post(httpd_req_t *req)
{
    const esp_partition_t *next = esp_ota_get_next_update_partition(NULL);
    if (!next) return httpd_resp_send_err(req, HTTPD_500_INTERNAL_SERVER_ERROR, "no OTA partition (分区表需要两个 OTA 分区)");
    ESP_LOGI(TAG, "收到 OTA %d bytes → %s", req->content_len, next->label);
    esp_ota_handle_t h;
    esp_err_t err = esp_ota_begin(next, OTA_WITH_SEQUENTIAL_WRITES, &h);
    if (err != ESP_OK) return httpd_resp_send_err(req, HTTPD_500_INTERNAL_SERVER_ERROR, esp_err_to_name(err));

    static char buf[4096];
    int remaining = req->content_len, received = 0, last_pct = -10;
    while (remaining > 0) {
        int r = httpd_req_recv(req, buf, remaining < (int)sizeof(buf) ? remaining : (int)sizeof(buf));
        if (r == HTTPD_SOCK_ERR_TIMEOUT) continue;
        if (r <= 0) { esp_ota_abort(h); return ESP_FAIL; }
        if ((err = esp_ota_write(h, buf, r)) != ESP_OK) {
            esp_ota_abort(h);
            return httpd_resp_send_err(req, HTTPD_500_INTERNAL_SERVER_ERROR, esp_err_to_name(err));
        }
        remaining -= r; received += r;
        int pct = received * 100 / req->content_len;
        if (pct - last_pct >= 10) { ESP_LOGI(TAG, "OTA %d%%", pct); last_pct = pct; }
    }
    if ((err = esp_ota_end(h)) != ESP_OK) {
        return httpd_resp_send_err(req, HTTPD_500_INTERNAL_SERVER_ERROR, err == ESP_ERR_OTA_VALIDATE_FAILED ? "image invalid (固件验证失败)" : esp_err_to_name(err));
    }
    if ((err = esp_ota_set_boot_partition(next)) != ESP_OK) {
        return httpd_resp_send_err(req, HTTPD_500_INTERNAL_SERVER_ERROR, esp_err_to_name(err));
    }
    httpd_resp_sendstr(req, "OK, rebooting");
    ESP_LOGI(TAG, "OTA 完成，重启到 %s", next->label);
    xTaskCreate(restart_task, "restart", 2048, NULL, 5, NULL);
    return ESP_OK;
}

static void start_server(void)
{
    httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
    cfg.recv_wait_timeout = 15;
    httpd_handle_t srv;
    ESP_ERROR_CHECK(httpd_start(&srv, &cfg));
    httpd_uri_t info = {.uri = "/info", .method = HTTP_GET, .handler = info_get};
    httpd_uri_t ota = {.uri = "/ota", .method = HTTP_POST, .handler = ota_post};
    httpd_register_uri_handler(srv, &info);
    httpd_register_uri_handler(srv, &ota);
    ESP_LOGI(TAG, "OTA 服务已启动: http://%s/info", cf_wifi_ip());
}

static void app_logic(void)
{
    /* ===== 在这里写你的程序 ===== */
    static int n;
    ESP_LOGI(TAG, "版本 %s 执行中 (%d)", esp_app_get_description()->version, n++);
}

void app_main(void)
{
    const esp_partition_t *running = esp_ota_get_running_partition();
    esp_ota_img_states_t st;
    bool pending = esp_ota_get_state_partition(running, &st) == ESP_OK && st == ESP_OTA_IMG_PENDING_VERIFY;
    ESP_LOGI(TAG, "%s v%s 在分区 %s%s", esp_app_get_description()->project_name, esp_app_get_description()->version,
             running->label, pending ? " (新版本，验证中)" : "");
    printf("CHIPFORGE_FW=%s\n", esp_app_get_description()->version);

    if (cf_wifi_connect(CONFIG_CF_WIFI_SSID, CONFIG_CF_WIFI_PASSWORD, 30000) == ESP_OK) {
        if (pending) {
            esp_ota_mark_app_valid_cancel_rollback();
            ESP_LOGI(TAG, "✔ 新版本验证成功");
        }
        start_server();
    } else if (pending) {
        ESP_LOGE(TAG, "新版本无法连上 Wi-Fi，退回旧版本");
        esp_ota_mark_app_invalid_rollback_and_reboot();
    }
    while (1) {
        app_logic();
        vTaskDelay(pdMS_TO_TICKS(5000));
    }
}
