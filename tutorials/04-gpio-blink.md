# GPIO：LED 闪烁与按键

> 学会输出、输入、中断，以及「ISR 只做最少的事」这个嵌入式黄金法则。

[[template:blink]]

## GPIO 输出：点亮 LED

```c
gpio_reset_pin(GPIO_NUM_2);
gpio_set_direction(GPIO_NUM_2, GPIO_MODE_OUTPUT);
gpio_set_level(GPIO_NUM_2, 1);   // 高电位 = 亮
```

!!! note "ESP32-S3-DevKitC 的板载灯是彩灯"
    S3 DevKitC 上的不是普通 LED，而是 **WS2812 RGB 彩灯** (v1.0 在 GPIO48、v1.1 在 GPIO38)，需要用 `led_strip` 组件透过 RMT 外设控制。本课模板已经帮你处理好，在 menuconfig → ChipForge Blink 选 LED 类型即可。

## 使用组件管理器

模板的 `main/idf_component.yml`：

```yaml
dependencies:
  espressif/led_strip: "^3.0.0"
```

第一次编译时 ESP-IDF 会自动从 [组件仓库](https://components.espressif.com) 下载 `led_strip` 到 `managed_components\`。

## GPIO 输入 + 中断

BOOT 键接在 GPIO0，按下时电位变低 (下降沿)：

```c
gpio_config_t io = {
    .pin_bit_mask = 1ULL << 0,
    .mode = GPIO_MODE_INPUT,
    .pull_up_en = GPIO_PULLUP_ENABLE,
    .intr_type = GPIO_INTR_NEGEDGE,      // 下降沿触发
};
gpio_config(&io);
gpio_install_isr_service(0);
gpio_isr_handler_add(0, button_isr, NULL);
```

中断服务程序 (ISR) 要**越短越好**，只把事件丢进队列：

```c
static void IRAM_ATTR button_isr(void *arg)
{
    uint32_t pin = (uint32_t)arg;
    xQueueSendFromISR(s_btn_queue, &pin, NULL);
}
```

再由一般任务从队列取出处理 (印日志、切换模式)。

!!! danger "ISR 里不要做的事"
    不要 `printf`、不要 `vTaskDelay`、不要 malloc。否则可能触发 **Interrupt wdt timeout** 崩溃。

## 按键去弹跳

机械按键按下时会抖动产生多次中断。模板用「距离上次按下 < 200 ms 就忽略」的方式去弹跳。

## 练习

- 增加第 5 种颜色模式。
- 外接一颗 LED (串 220Ω 电阻) 到 GPIO10，在 menuconfig 改 LED 类型为「一般 LED」。
