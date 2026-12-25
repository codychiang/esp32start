/* cf_wifi — 连上 Wi-Fi (Station), 自动重连, 并印出 CHIPFORGE_IP=… 让 ChipForge 自动侦测 */
#pragma once
#include <stdbool.h>
#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

/* 阻塞直到取得 IP 或逾时 (ms). 回传 ESP_OK 表示已连线 */
esp_err_t cf_wifi_connect(const char *ssid, const char *password, int timeout_ms);
bool cf_wifi_connected(void);
const char *cf_wifi_ip(void);
int cf_wifi_rssi(void);

#ifdef __cplusplus
}
#endif
