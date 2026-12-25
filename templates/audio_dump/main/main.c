/*
 * audio_dump — 把麦克风 PCM 串流到电脑, 配合 ChipForge「音频调试」页面
 *
 * 封包 (little endian): 'CFAU' | uint16 seq | uint16 nbytes | int16 PCM × n
 * 开机时印出 CFAU_RATE=<取样率>.
 *
 * 资料量 16 kHz × 2 bytes = 32 KB/s:
 *   - 主控台是 USB-Serial-JTAG (S3/C3/C6 的 USB 口): 速度足够, 不受鲍率影响
 *   - 主控台是 UART0: 本模板把鲍率设为 921600, ChipForge 监视器也要选 921600
 */
#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_log.h"
#include "cf_audio.h"
#include "sdkconfig.h"

#if CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG
#include "driver/usb_serial_jtag.h"
#include "driver/usb_serial_jtag_vfs.h"
#else
#include "driver/uart.h"
#include "driver/uart_vfs.h"
#endif

#define FRAME_SAMPLES 320 /* 20 ms @ 16 kHz */

static void link_init(void)
{
#if CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG
    usb_serial_jtag_driver_config_t cfg = USB_SERIAL_JTAG_DRIVER_CONFIG_DEFAULT();
    cfg.tx_buffer_size = 16384;
    ESP_ERROR_CHECK(usb_serial_jtag_driver_install(&cfg));
    usb_serial_jtag_vfs_use_driver();
#else
    ESP_ERROR_CHECK(uart_driver_install(CONFIG_ESP_CONSOLE_UART_NUM, 1024, 16384, 0, NULL, 0));
    uart_vfs_dev_use_driver(CONFIG_ESP_CONSOLE_UART_NUM);
#endif
}

static void link_write(const void *data, size_t len)
{
#if CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG
    usb_serial_jtag_write_bytes(data, len, pdMS_TO_TICKS(50));
#else
    uart_write_bytes(CONFIG_ESP_CONSOLE_UART_NUM, data, len);
#endif
}

void app_main(void)
{
    link_init();
    ESP_ERROR_CHECK(cf_mic_init(CONFIG_CF_SAMPLE_RATE));
    printf("\nCFAU_RATE=%d\n", CONFIG_CF_SAMPLE_RATE);
    printf("audio_dump: 开始串流，请在 ChipForge「音频调试」页面观看\n");
    esp_log_level_set("*", ESP_LOG_WARN);  // 减少文字输出, 让频宽留给音频

    static uint8_t pkt[8 + FRAME_SAMPLES * 2];
    int16_t *pcm = (int16_t *)(pkt + 8);
    uint16_t seq = 0;
    memcpy(pkt, "CFAU", 4);
    while (1) {
        size_t n = cf_mic_read(pcm, FRAME_SAMPLES);
        uint16_t nbytes = (uint16_t)(n * 2);
        memcpy(pkt + 4, &seq, 2);
        memcpy(pkt + 6, &nbytes, 2);
        link_write(pkt, 8 + nbytes);
        seq++;
        if ((seq % 250) == 0) {  // 每 5 秒印一次音量 (文字与音频可混在一起, ChipForge 会自动分开)
            printf("[audio_dump] seq=%u level=%.1f dBFS\n", seq, cf_dbfs(pcm, n));
        }
    }
}
