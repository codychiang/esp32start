#include "cf_telemetry.h"
#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_heap_caps.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "sdkconfig.h"

#define MAX_TASKS 40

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
        printf("}\n");
        vTaskDelay(pdMS_TO_TICKS(s_period));
    }
}

esp_err_t cf_telemetry_start(uint32_t period_ms)
{
    s_period = period_ms < 200 ? 200 : period_ms;
    return xTaskCreate(task, "cf_telemetry", 4096, NULL, 1, NULL) == pdPASS ? ESP_OK : ESP_FAIL;
}
