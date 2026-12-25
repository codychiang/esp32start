/*
 * ChipForge 档案管理服务 (CFFS)
 *   电脑 → 板子:  CFFS <id> <指令> [参数…]        参数以 %XX 编码空白与特殊字元
 *   板子 → 电脑:  CFFS <id> OK <json>  |  CFFS <id> ERR <讯息>
 *   指令: info | ls <目录> | stat <档案> | get <档案> <offset> <len> | put <档案> <offset> <base64> | rm <档案> | mv <旧> <新>
 */
#include "cf_fileshell.h"

#include <dirent.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_log.h"
#include "esp_system.h"
#include "esp_spiffs.h"
#include "mbedtls/base64.h"
#include "sdkconfig.h"
#if CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG
#include "driver/usb_serial_jtag.h"
#include "driver/usb_serial_jtag_vfs.h"
#else
#include "driver/uart.h"
#include "driver/uart_vfs.h"
#endif

#define LINE_MAX_LEN 4096
#define CHUNK_MAX 1536
static const char *TAG = "cf_fileshell";

static void urldecode(char *s)
{
    char *o = s;
    for (; *s; s++) {
        if (*s == '%' && s[1] && s[2]) {
            char h[3] = {s[1], s[2], 0};
            *o++ = (char)strtol(h, NULL, 16);
            s += 2;
        } else {
            *o++ = *s;
        }
    }
    *o = 0;
}

/* 把字串以 JSON 字串格式输出 (处理引号与控制字元) */
static void json_str(const char *s)
{
    putchar('"');
    for (; *s; s++) {
        unsigned char c = (unsigned char)*s;
        if (c == '"' || c == '\\') { putchar('\\'); putchar(c); }
        else if (c < 0x20) printf("\\u%04x", c);
        else putchar(c);
    }
    putchar('"');
}

static void err(const char *id, const char *msg) { printf("CFFS %s ERR %s\n", id, msg); }

static void full_path(char *out, size_t n, const char *p)
{
    if (p[0] == '/') snprintf(out, n, "%s", p);
    else snprintf(out, n, "%s/%s", CONFIG_CF_FS_BASE_PATH, p);
}

static void cmd_info(const char *id)
{
    size_t total = 0, used = 0;
    esp_err_t e = esp_spiffs_info(CONFIG_CF_FS_PARTITION, &total, &used);
    if (e != ESP_OK) return err(id, esp_err_to_name(e));
    printf("CFFS %s OK {\"fs\":\"spiffs\",\"base\":", id);
    json_str(CONFIG_CF_FS_BASE_PATH);
    printf(",\"total\":%u,\"used\":%u,\"heap\":%u}\n", (unsigned)total, (unsigned)used, (unsigned)esp_get_free_heap_size());
}

static void cmd_ls(const char *id, const char *dir)
{
    char path[300];
    full_path(path, sizeof(path), dir[0] ? dir : CONFIG_CF_FS_BASE_PATH);
    DIR *d = opendir(path);
    if (!d) return err(id, strerror(errno));
    printf("CFFS %s OK {\"entries\":[", id);
    struct dirent *ent;
    bool first = true;
    while ((ent = readdir(d)) != NULL) {
        char fp[600];
        snprintf(fp, sizeof(fp), "%s/%s", path, ent->d_name);
        struct stat st = {0};
        stat(fp, &st);
        printf("%s{\"name\":", first ? "" : ",");
        json_str(ent->d_name);
        printf(",\"size\":%ld,\"dir\":%s}", (long)st.st_size, ent->d_type == DT_DIR ? "true" : "false");
        first = false;
    }
    closedir(d);
    printf("]}\n");
}

static void cmd_stat(const char *id, const char *p)
{
    char path[300];
    full_path(path, sizeof(path), p);
    struct stat st;
    if (stat(path, &st) != 0) return err(id, strerror(errno));
    printf("CFFS %s OK {\"size\":%ld}\n", id, (long)st.st_size);
}

static void cmd_get(const char *id, const char *p, long off, long len)
{
    char path[300];
    full_path(path, sizeof(path), p);
    FILE *f = fopen(path, "rb");
    if (!f) return err(id, strerror(errno));
    fseek(f, 0, SEEK_END);
    long size = ftell(f);
    if (len > CHUNK_MAX) len = CHUNK_MAX;
    fseek(f, off, SEEK_SET);
    static unsigned char raw[CHUNK_MAX];
    static unsigned char b64[CHUNK_MAX * 4 / 3 + 8];
    size_t n = fread(raw, 1, len, f), olen = 0;
    fclose(f);
    mbedtls_base64_encode(b64, sizeof(b64), &olen, raw, n);
    b64[olen] = 0;
    printf("CFFS %s OK {\"size\":%ld,\"n\":%u,\"eof\":%s,\"data\":\"%s\"}\n", id, size, (unsigned)n,
           (off + (long)n >= size) ? "true" : "false", (char *)b64);
}

static void cmd_put(const char *id, const char *p, long off, const char *data)
{
    char path[300];
    full_path(path, sizeof(path), p);
    static unsigned char raw[LINE_MAX_LEN];
    size_t n = 0;
    if (mbedtls_base64_decode(raw, sizeof(raw), &n, (const unsigned char *)data, strlen(data)) != 0) return err(id, "base64 错误");
    FILE *f = fopen(path, off == 0 ? "wb" : "ab");
    if (!f) return err(id, strerror(errno));
    size_t w = fwrite(raw, 1, n, f);
    fclose(f);
    if (w != n) return err(id, "写入失败 (空间不足?)");
    printf("CFFS %s OK {\"written\":%u}\n", id, (unsigned)w);
}

static void handle(char *line)
{
    char *save = NULL;
    char *id = strtok_r(line, " ", &save), *cmd = strtok_r(NULL, " ", &save);
    if (!id || !cmd) return;
    char *a = strtok_r(NULL, " ", &save), *b = strtok_r(NULL, " ", &save), *c = strtok_r(NULL, " ", &save);
    if (a) urldecode(a);
    if (!strcmp(cmd, "info")) cmd_info(id);
    else if (!strcmp(cmd, "ls")) cmd_ls(id, a ? a : "");
    else if (!strcmp(cmd, "stat") && a) cmd_stat(id, a);
    else if (!strcmp(cmd, "get") && a && b && c) cmd_get(id, a, atol(b), atol(c));
    else if (!strcmp(cmd, "put") && a && b) cmd_put(id, a, atol(b), c ? c : "");
    else if (!strcmp(cmd, "rm") && a) {
        char path[300];
        full_path(path, sizeof(path), a);
        if (unlink(path) == 0) printf("CFFS %s OK {}\n", id); else err(id, strerror(errno));
    } else if (!strcmp(cmd, "mv") && a && b) {
        urldecode(b);
        char p1[300], p2[300];
        full_path(p1, sizeof(p1), a);
        full_path(p2, sizeof(p2), b);
        if (rename(p1, p2) == 0) printf("CFFS %s OK {}\n", id); else err(id, strerror(errno));
    } else {
        err(id, "未知指令");
    }
    fflush(stdout);
}

/* 让 cf_telemetry 知道 stdin 由档案管理元件负责读取 */
const int cf_fileshell_present = 1;
extern void cf_telemetry_handle_line(const char *args) __attribute__((weak));
extern void cf_telemetry_handle_write(const char *args) __attribute__((weak));

static void task(void *arg)
{
    static char line[LINE_MAX_LEN];
    size_t len = 0;
    while (1) {
        int ch = getchar();
        if (ch == EOF) { vTaskDelay(pdMS_TO_TICKS(10)); continue; }
        if (ch == '\r') continue;
        if (ch == '\n') {
            line[len] = 0;
            if (len > 5 && !strncmp(line, "CFFS ", 5)) handle(line + 5);
            else if (len > 5 && !strncmp(line, "CFRD ", 5) && cf_telemetry_handle_line) cf_telemetry_handle_line(line + 5);
            else if (len > 5 && !strncmp(line, "CFWR ", 5) && cf_telemetry_handle_write) cf_telemetry_handle_write(line + 5);
            len = 0;
        } else if (len < LINE_MAX_LEN - 1) {
            line[len++] = (char)ch;
        }
    }
}

esp_err_t cf_fileshell_start(void)
{
    esp_vfs_spiffs_conf_t conf = {
        .base_path = CONFIG_CF_FS_BASE_PATH, .partition_label = CONFIG_CF_FS_PARTITION,
        .max_files = 8, .format_if_mount_failed = CONFIG_CF_FS_FORMAT_IF_FAIL,
    };
    esp_err_t e = esp_vfs_spiffs_register(&conf);
    if (e != ESP_OK && e != ESP_ERR_INVALID_STATE) {  /* INVALID_STATE = 已经挂载 */
        ESP_LOGE(TAG, "挂载 %s 失败: %s (分区表需要名为 %s 的 spiffs 分区)", CONFIG_CF_FS_BASE_PATH, esp_err_to_name(e), CONFIG_CF_FS_PARTITION);
        return e;
    }
#if CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG
    usb_serial_jtag_driver_config_t cfg = USB_SERIAL_JTAG_DRIVER_CONFIG_DEFAULT();
    if (usb_serial_jtag_driver_install(&cfg) == ESP_OK) usb_serial_jtag_vfs_use_driver();
#else
    if (uart_driver_install(CONFIG_ESP_CONSOLE_UART_NUM, LINE_MAX_LEN, 0, 0, NULL, 0) == ESP_OK)
        uart_vfs_dev_use_driver(CONFIG_ESP_CONSOLE_UART_NUM);
#endif
    setvbuf(stdin, NULL, _IONBF, 0);
    ESP_LOGI(TAG, "档案管理服务已启动 (%s)", CONFIG_CF_FS_BASE_PATH);
    return xTaskCreate(task, "cf_fileshell", 6144, NULL, 3, NULL) == pdPASS ? ESP_OK : ESP_FAIL;
}
