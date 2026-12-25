# Hello World：编译、烧录、监视

> 建立第一个项目，按一个键完成编译 → 烧录 → 看到板子说话。

[[template:hello]]

## 1. 建立项目

1. 左侧点 **项目** → **新建**。
2. 选模板 **Hello ChipForge**，名称保持 `hello`，芯片选 `ESP32-S3`。
3. 按 **建立项目**。

## 2. 认识项目结构

```text
hello\
├─ CMakeLists.txt        ← 项目设定 (项目名称、版本)
├─ main\
│  ├─ CMakeLists.txt     ← 列出要编译的 .c 档与依赖的组件
│  └─ main.c             ← 程序进入点 app_main()
├─ sdkconfig             ← 编译后产生的完整设定 (menuconfig 修改的就是它)
└─ build\                ← 编译产物 (.bin、.elf)
```

ESP-IDF 程序的进入点是 `app_main()`，不是 `main()`。它在 FreeRTOS 的一个任务里执行。

```c
void app_main(void)
{
    printf("Hello, ChipForge!\n");
    for (int i = 0;; i++) {
        printf("运行中 %d 秒\n", i);
        vTaskDelay(pdMS_TO_TICKS(1000));   // 让出 CPU 1 秒
    }
}
```

!!! warning "一定要 vTaskDelay"
    无限循环里如果没有 `vTaskDelay`，任务会一直占著 CPU，几秒后触发**任务看门狗**重启。

## 3. 编译并烧录

1. 用 USB 线接上板子，在**顶部**选择串口 (例如 `COM5 · USB-JTAG`)。
2. 按 **F5** (或顶部「编译并烧录」)。

第一次编译约 1~2 分钟 (之后只编译改过的档案，几秒钟)。完成后 ChipForge 会**自动打开串口监视器**：

```text
  ╔══════════════════════════════════╗
  ║        Hello, ChipForge! 🔥      ║
  ╚══════════════════════════════════╝
  芯片     : ESP32-S3 rev v0.2, 2 核心
  Flash    : 16 MB (外接)
  PSRAM    : 未启用 (可在 ChipForge 常用设置开启)
```

## 4. 开启 PSRAM

板子是 N16R8 却显示「PSRAM 未启用」？

1. 项目 → **常用设置**：Flash 大小选 `16MB`、**启用 PSRAM** 打开、PSRAM 模式选 `Octal`。
2. 储存后按 F5 重新编译烧录，就会看到 `PSRAM : 8192 KB`。

## 5. 烧录失败怎么办？

ChipForge 会自动比对错误讯息并给出解法。最常见的是：

- **无法进入下载模式**：按住 **BOOT**，按一下 **RST**，放开 BOOT，再烧录。
- **串口被占用**：关闭 Arduino IDE 等其他串口程序。

## 练习

- 修改 `main.c` 印出你的名字，按 F5 看结果。
- 在「固件大小」分页看看哪个组件最大。
