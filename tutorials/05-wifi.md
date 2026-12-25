# Wi-Fi 连线

> 所有云端 AI 都要上网。学会 Station 模式、事件处理、自动重连。

[[template:wifi_station]]

## 设定 Wi-Fi 帐密

建立项目后按 **menuconfig** → `ChipForge Wi-Fi`，填入 SSID 与密码，按 `S` 储存、`Q` 离开。

!!! warning "只支持 2.4 GHz"
    ESP32 / S3 只支持 2.4 GHz Wi-Fi。路由器若把 2.4 / 5 GHz 合并成同一个名称通常没问题；若只开 5 GHz 会出现「找不到这个 SSID」。

## 事件驱动

ESP-IDF 的 Wi-Fi 是**事件驱动**：你不会「等待连线完成」，而是注册事件处理函数：

```c
static void on_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) {
        esp_wifi_connect();                       // 开始连线
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        esp_wifi_connect();                       // 断线 → 重连
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        printf("CHIPFORGE_IP=" IPSTR "\n", ...);  // 取得 IP
    }
}
```

`cf_wifi.c` 把这些包装成一个简单函数：

```c
cf_wifi_connect(CONFIG_CF_WIFI_SSID, CONFIG_CF_WIFI_PASSWORD, 20000);
```

## CHIPFORGE_IP

板子取得 IP 时会印出 `CHIPFORGE_IP=192.168.1.50`。ChipForge 监视器看到这行会**自动记住板子的 IP**，之后的 OTA 无线更新直接使用。

## 常见断线原因

| 原因代码 | 意思 | 解法 |
|---|---|---|
| 201 `NO_AP_FOUND` | 找不到 SSID | 确认 2.4 GHz、名称大小写 |
| 15 / 204 | 四次握手逾时 | 多半是密码错误 |
| 202 `AUTH_FAIL` | 认证失败 | 密码错误 |

## 进阶：OTA 无线更新

学会 Wi-Fi 之后，可以试试 **OTA 无线更新骨架** 模板：第一次用 USB 烧录，之后改程序只要在「项目 → 无线更新」按「推送」。

[[template:ota_ready]]
