#include "cf_telemetry.h"
#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_heap_caps.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "esp_memory_utils.h"
#include "soc/soc.h"
#include "soc/gpio_reg.h"
#include "esp_wifi.h"
#include "sdkconfig.h"
#if CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG
#include "driver/usb_serial_jtag.h"
#include "driver/usb_serial_jtag_vfs.h"
#else
#include "driver/uart.h"
#include "driver/uart_vfs.h"
#endif

#define MAX_TASKS 40

/* 专案有用 Wi-Fi 才会连结到真的函式；没用 Wi-Fi 时为 NULL，不增加固件大小 */
#pragma weak esp_wifi_sta_get_ap_info
/* 档案管理元件 (cf_fileshell) 若存在，由它读取 stdin 并把 CFRD 指令转给我们 */
extern const int cf_fileshell_present __attribute__((weak));

static uint32_t s_period;

static void task(void *arg)
{
#if CONFIG_FREERTOS_USE_TRACE_FACILITY && CONFIG_FREERTOS_GENERATE_RUN_TIME_STATS
    static TaskStatus_t cur[MAX_TASKS];
    static struct { UBaseType_t num; configRUN_TIME_COUNTER_TYPE rt; } prev[MAX_TASKS];
    static int nprev;
    static configRUN_TIME_COUNTER_TYPE prev_total;
#endif
    while (1) {
        printf("CFTM {\"up\":%lld,\"heap\":%u,\"heap_min\":%u,\"heap_int\":%u,\"psram\":%u,\"largest\":%u",
               esp_timer_get_time() / 1000, (unsigned)esp_get_free_heap_size(), (unsigned)esp_get_minimum_free_heap_size(),
               (unsigned)heap_caps_get_free_size(MALLOC_CAP_INTERNAL), (unsigned)heap_caps_get_free_size(MALLOC_CAP_SPIRAM),
               (unsigned)heap_caps_get_largest_free_block(MALLOC_CAP_DEFAULT));
#if CONFIG_FREERTOS_USE_TRACE_FACILITY && CONFIG_FREERTOS_GENERATE_RUN_TIME_STATS
        configRUN_TIME_COUNTER_TYPE total = 0;
        int n = uxTaskGetSystemState(cur, MAX_TASKS, &total);
        configRUN_TIME_COUNTER_TYPE dt = total - prev_total;
        printf(",\"cores\":%d,\"tasks\":[", portNUM_PROCESSORS);
        for (int i = 0; i < n; i++) {
            configRUN_TIME_COUNTER_TYPE before = 0;
            for (int j = 0; j < nprev; j++) if (prev[j].num == cur[i].xTaskNumber) { before = prev[j].rt; break; }
            float cpu = dt ? (float)(cur[i].ulRunTimeCounter - before) * 100.0f / dt / portNUM_PROCESSORS : 0;
            printf("%s{\"n\":\"%s\",\"p\":%u,\"s\":%u,\"st\":%d,\"c\":%d,\"cpu\":%.1f}", i ? "," : "", cur[i].pcTaskName,
                   (unsigned)cur[i].uxCurrentPriority, (unsigned)cur[i].usStackHighWaterMark, (int)cur[i].eCurrentState,
#if CONFIG_FREERTOS_VTASKLIST_INCLUDE_COREID
                   (int)cur[i].xCoreID,
#else
                   -1,
#endif
                   cpu);
        }
        printf("]");
        nprev = n;
        for (int i = 0; i < n; i++) { prev[i].num = cur[i].xTaskNumber; prev[i].rt = cur[i].ulRunTimeCounter; }
        prev_total = total;
#endif
#ifdef GPIO_IN_REG
        /* GPIO 即时状态: 输入电平 / 输出值 / 输出致能 (各两个 32 位元暂存器) */
        uint32_t in1 = 0, out1 = 0, oe1 = 0;
#ifdef GPIO_IN1_REG
        in1 = REG_READ(GPIO_IN1_REG);
#endif
#ifdef GPIO_OUT1_REG
        out1 = REG_READ(GPIO_OUT1_REG);
#endif
#ifdef GPIO_ENABLE1_REG
        oe1 = REG_READ(GPIO_ENABLE1_REG);
#endif
        printf(",\"gpio\":{\"in\":[%lu,%lu],\"out\":[%lu,%lu],\"oe\":[%lu,%lu]}",
               (unsigned long)REG_READ(GPIO_IN_REG), (unsigned long)in1, (unsigned long)REG_READ(GPIO_OUT_REG), (unsigned long)out1,
               (unsigned long)REG_READ(GPIO_ENABLE_REG), (unsigned long)oe1);
#endif
        if (esp_wifi_sta_get_ap_info) {
            wifi_ap_record_t ap;
            if (esp_wifi_sta_get_ap_info(&ap) == ESP_OK) {
                printf(",\"wifi\":{\"rssi\":%d,\"ch\":%d,\"ssid\":\"%.32s\"}", ap.rssi, ap.primary, (const char *)ap.ssid);
            } else {
                printf(",\"wifi\":null");
            }
        }
        printf("}\n");
        vTaskDelay(pdMS_TO_TICKS(s_period));
    }
}

/* ---------------------------------------------------------------- 即时变数 (不暂停读取内存)
 * ChipForge 送: CFRD <id> <位址hex> <长度>
 * 回覆:         CFRD <id> OK <hex>   或   CFRD <id> ERR <原因>
 * 只允许读取 RAM / PSRAM / Flash 常数区，避免读到非法位址当机。 */
static bool readable(uintptr_t a, size_t n)
{
    const void *s = (const void *)a, *e = (const void *)(a + n - 1);
    return (esp_ptr_byte_accessible(s) && esp_ptr_byte_accessible(e)) || (esp_ptr_in_drom(s) && esp_ptr_in_drom(e));
}

void cf_telemetry_handle_line(const char *args)
{
    char id[16] = {0};
    unsigned long addr = 0;
    unsigned len = 0;
    if (sscanf(args, "%15s %lx %u", id, &addr, &len) != 3) return;
    if (len == 0 || len > 256) { printf("CFRD %s ERR 长度需为 1~256\n", id); fflush(stdout); return; }
    if (!readable(addr, len)) { printf("CFRD %s ERR 位址不可读 0x%08lx\n", id, addr); fflush(stdout); return; }
    char out[16 + 8 + 512 + 2];
    int k = snprintf(out, sizeof(out), "CFRD %s OK ", id);
    const uint8_t *p = (const uint8_t *)addr;
    for (unsigned i = 0; i < len; i++) k += snprintf(out + k, sizeof(out) - k, "%02x", p[i]);
    out[k++] = '\n';
    out[k] = 0;
    fputs(out, stdout);
    fflush(stdout);
}

/* 即时修改变数: CFWR <id> <位址hex> <资料hex>  (只允许 RAM / PSRAM，最多 64 bytes) */
void cf_telemetry_handle_write(const char *args)
{
    char id[16] = {0}, hex[130] = {0};
    unsigned long addr = 0;
    if (sscanf(args, "%15s %lx %129s", id, &addr, hex) != 3) return;
    size_t n = strlen(hex) / 2;
    if (n == 0 || n > 64 || strlen(hex) % 2) { printf("CFWR %s ERR 资料长度需为 1~64 bytes\n", id); fflush(stdout); return; }
    const void *s = (const void *)addr, *e = (const void *)(addr + n - 1);
    if (!esp_ptr_byte_accessible(s) || !esp_ptr_byte_accessible(e)) { printf("CFWR %s ERR 位址不可写 0x%08lx\n", id, addr); fflush(stdout); return; }
    uint8_t buf[64];
    for (size_t i = 0; i < n; i++) {
        unsigned v;
        if (sscanf(hex + 2 * i, "%2x", &v) != 1) { printf("CFWR %s ERR 资料格式错误\n", id); fflush(stdout); return; }
        buf[i] = (uint8_t)v;
    }
    memcpy((void *)addr, buf, n);
    printf("CFWR %s OK\n", id);
    fflush(stdout);
}

static void reader(void *arg)
{
    static char line[192];
    size_t len = 0;
    while (1) {
        int ch = getchar();
        if (ch == EOF) { vTaskDelay(pdMS_TO_TICKS(10)); continue; }
        if (ch == '\r') continue;
        if (ch == '\n') {
            line[len] = 0;
            if (len > 5 && !strncmp(line, "CFRD ", 5)) cf_telemetry_handle_line(line + 5);
            else if (len > 5 && !strncmp(line, "CFWR ", 5)) cf_telemetry_handle_write(line + 5);
            len = 0;
        } else if (len < sizeof(line) - 1) {
            line[len++] = (char)ch;
        }
    }
}

esp_err_t cf_telemetry_start(uint32_t period_ms)
{
    s_period = period_ms < 200 ? 200 : period_ms;
    if (xTaskCreate(task, "cf_telemetry", 4096, NULL, 1, NULL) != pdPASS) return ESP_FAIL;
    if (&cf_fileshell_present == NULL) {  /* 没有档案管理元件时自己读 stdin */
#if CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG
        usb_serial_jtag_driver_config_t cfg = USB_SERIAL_JTAG_DRIVER_CONFIG_DEFAULT();
        if (usb_serial_jtag_driver_install(&cfg) == ESP_OK) usb_serial_jtag_vfs_use_driver();
#else
        if (uart_driver_install(CONFIG_ESP_CONSOLE_UART_NUM, 256, 0, 0, NULL, 0) == ESP_OK) uart_vfs_dev_use_driver(CONFIG_ESP_CONSOLE_UART_NUM);
#endif
        setvbuf(stdin, NULL, _IONBF, 0);
        if (xTaskCreate(reader, "cf_tm_rd", 3072, NULL, 2, NULL) != pdPASS) return ESP_FAIL;
    }
    return ESP_OK;
}
