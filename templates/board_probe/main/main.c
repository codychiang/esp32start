/*
 * 板子体检 (ChipForge 模板)
 *  - 印出芯片 / Flash / PSRAM / MAC
 *  - 侦测按键：所有「安全可读」的 GPIO 设为输入 + 上拉，电平改变时印出脚位
 *  - 找 LED：依序让候选 GPIO 输出 1 秒高、1 秒低，印出目前测试的脚位
 *
 * 注意：不会碰 Flash/PSRAM 脚、USB 脚 (GPIO19/20) 与 UART0 主控台脚。
 */
#include <stdio.h>
#include <inttypes.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "esp_chip_info.h"
#include "esp_flash.h"
#include "esp_mac.h"
#include "esp_psram.h"
#include "esp_system.h"
#include "sdkconfig.h"

#if CONFIG_IDF_TARGET_ESP32S3
/* S3：0 = BOOT；26~32 为 Flash，33~37 可能是 Octal PSRAM；19/20 为 USB；43/44 为 UART0 */
static const int CANDIDATES[] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 21, 38, 39, 40, 41, 42, 45, 46, 47, 48};
#elif CONFIG_IDF_TARGET_ESP32S2
static const int CANDIDATES[] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 21, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 45, 46};
#elif CONFIG_IDF_TARGET_ESP32C3
static const int CANDIDATES[] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10};
#elif CONFIG_IDF_TARGET_ESP32C6
static const int CANDIDATES[] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 15, 18, 19, 20, 21, 22, 23};
#else /* ESP32 */
static const int CANDIDATES[] = {0, 2, 4, 5, 12, 13, 14, 15, 16, 17, 18, 19, 21, 22, 23, 25, 26, 27, 32, 33};
#endif
#define N_CAND (sizeof(CANDIDATES) / sizeof(CANDIDATES[0]))

/* 找 LED 时不驱动 strapping 脚，避免影响下次开机 */
static bool is_strap(int pin)
{
#if CONFIG_IDF_TARGET_ESP32S3 || CONFIG_IDF_TARGET_ESP32S2
    return pin == 0 || pin == 3 || pin == 45 || pin == 46;
#elif CONFIG_IDF_TARGET_ESP32C3
    return pin == 2 || pin == 8 || pin == 9;
#elif CONFIG_IDF_TARGET_ESP32C6
    return pin == 8 || pin == 9 || pin == 15;
#else
    return pin == 0 || pin == 2 || pin == 5 || pin == 12 || pin == 15;
#endif
}

static void print_info(void)
{
    esp_chip_info_t ci;
    esp_chip_info(&ci);
    uint32_t flash = 0;
    esp_flash_get_size(NULL, &flash);
    uint8_t mac[6];
    esp_read_mac(mac, ESP_MAC_WIFI_STA);
    printf("\n===== 板子体检 =====\n");
    printf("芯片: %s rev %d.%d, %d 核心\n", CONFIG_IDF_TARGET, ci.revision / 100, ci.revision % 100, ci.cores);
    printf("Flash: %" PRIu32 " MB\n", flash / (1024 * 1024));
#if CONFIG_SPIRAM
    printf("PSRAM: %u KB\n", (unsigned)(esp_psram_get_size() / 1024));
#else
    printf("PSRAM: (未在设置中启用)\n");
#endif
    printf("MAC: %02X:%02X:%02X:%02X:%02X:%02X\n", mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
    printf("可用内存: %" PRIu32 " bytes\n", esp_get_free_heap_size());
    printf("--------------------\n");
    printf("按板子上的任何按键 → 会印出它接在哪一脚 (GPIO0 = BOOT 键)\n");
    printf("接下来依序闪烁候选 GPIO，看到 LED 亮时记下当下印出的脚位\n\n");
}

static int levels[64];
static volatile int s_testing = -1;

static void watch_inputs(void *arg)
{
    for (size_t i = 0; i < N_CAND; i++) {
        int p = CANDIDATES[i];
        levels[p] = gpio_get_level(p);
    }
    while (1) {
        for (size_t i = 0; i < N_CAND; i++) {
            int p = CANDIDATES[i];
            if (p == s_testing) {
                continue; /* 正在做 LED 输出测试的脚不当成按键 */
            }
            int lv = gpio_get_level(p);
            if (lv != levels[p]) {
                levels[p] = lv;
                printf(">>> GPIO%d 变成 %s%s\n", p, lv ? "高" : "低 (按下?)", p == 0 ? "  ← 这就是 BOOT 键" : "");
            }
        }
        vTaskDelay(pdMS_TO_TICKS(20));
    }
}

void app_main(void)
{
    print_info();
    for (size_t i = 0; i < N_CAND; i++) {
        int p = CANDIDATES[i];
        gpio_reset_pin(p);
        gpio_set_direction(p, GPIO_MODE_INPUT);
        gpio_set_pull_mode(p, GPIO_PULLUP_ONLY);
    }
    vTaskDelay(pdMS_TO_TICKS(50));
    xTaskCreate(watch_inputs, "watch", 3072, NULL, 5, NULL);

    while (1) {
        for (size_t i = 0; i < N_CAND; i++) {
            int p = CANDIDATES[i];
            if (is_strap(p)) {
                continue;
            }
            s_testing = p;
            printf("[LED 测试] GPIO%d 高电平\n", p);
            gpio_set_direction(p, GPIO_MODE_INPUT_OUTPUT);
            gpio_set_level(p, 1);
            vTaskDelay(pdMS_TO_TICKS(1000));
            printf("[LED 测试] GPIO%d 低电平\n", p);
            gpio_set_level(p, 0);
            vTaskDelay(pdMS_TO_TICKS(1000));
            gpio_set_direction(p, GPIO_MODE_INPUT);
            gpio_set_pull_mode(p, GPIO_PULLUP_ONLY);
            vTaskDelay(pdMS_TO_TICKS(30));
            levels[p] = gpio_get_level(p);
            s_testing = -1;
        }
        printf("\n[LED 测试] 一轮结束，2 秒后重新开始\n\n");
        vTaskDelay(pdMS_TO_TICKS(2000));
    }
}
