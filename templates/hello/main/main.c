/*
 * Hello ChipForge — 印出芯片资讯, 确认开发板正常
 */
#include <stdio.h>
#include <inttypes.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_chip_info.h"
#include "esp_flash.h"
#include "esp_system.h"
#include "esp_heap_caps.h"
#include "esp_app_desc.h"
#include "sdkconfig.h"
#if CONFIG_SPIRAM
#include "esp_psram.h"
#endif

static const char *model_name(esp_chip_model_t m)
{
    switch (m) {
    case CHIP_ESP32:   return "ESP32";
    case CHIP_ESP32S2: return "ESP32-S2";
    case CHIP_ESP32S3: return "ESP32-S3";
    case CHIP_ESP32C3: return "ESP32-C3";
    case CHIP_ESP32C2: return "ESP32-C2";
    case CHIP_ESP32C6: return "ESP32-C6";
    case CHIP_ESP32H2: return "ESP32-H2";
    default:           return CONFIG_IDF_TARGET;
    }
}

void app_main(void)
{
    esp_chip_info_t chip;
    esp_chip_info(&chip);
    uint32_t flash_size = 0;
    esp_flash_get_size(NULL, &flash_size);

    printf("\n");
    printf("  ╔══════════════════════════════════╗\n");
    printf("  ║        Hello, ChipForge! 🔥      ║\n");
    printf("  ╚══════════════════════════════════╝\n\n");
    printf("  芯片     : %s rev v%d.%d, %d 核心\n", model_name(chip.model), chip.revision / 100, chip.revision % 100, chip.cores);
    printf("  功能     : %s%s%s%s\n",
           (chip.features & CHIP_FEATURE_WIFI_BGN) ? "Wi-Fi " : "",
           (chip.features & CHIP_FEATURE_BT) ? "BT " : "",
           (chip.features & CHIP_FEATURE_BLE) ? "BLE " : "",
           (chip.features & CHIP_FEATURE_IEEE802154) ? "802.15.4 " : "");
    printf("  Flash    : %" PRIu32 " MB %s\n", flash_size / (1024 * 1024),
           (chip.features & CHIP_FEATURE_EMB_FLASH) ? "(内嵌)" : "(外接)");
#if CONFIG_SPIRAM
    printf("  PSRAM    : %u KB\n", (unsigned)(esp_psram_get_size() / 1024));
#else
    printf("  PSRAM    : 未启用 (可在 ChipForge 常用设置开启)\n");
#endif
    printf("  可用内存 : %" PRIu32 " bytes (内部 %u bytes)\n", esp_get_free_heap_size(),
           (unsigned)heap_caps_get_free_size(MALLOC_CAP_INTERNAL));
    printf("  固件版本 : %s · ESP-IDF %s\n\n", esp_app_get_description()->version, esp_get_idf_version());

    for (int i = 0;; i++) {
        printf("运行中 %d 秒 · 剩余内存 %" PRIu32 "\n", i, esp_get_free_heap_size());
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}
