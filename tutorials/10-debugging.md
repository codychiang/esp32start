# 除错实战：崩溃解码与 JTAG 断点

> 看懂 Guru Meditation、用回溯找到出错行、用 JTAG 单步执行看变数。

## 制造一个崩溃

在任何项目的 `app_main` 加入：

```c
int *p = NULL;
*p = 42;      // 写入空指针
```

按 F5。监视器会出现：

```text
Guru Meditation Error: Core  0 panic'ed (StoreProhibited). Exception was unhandled.
...
EXCVADDR: 0x00000000
...
Backtrace: 0x42008a1b:0x3fc9c2d0 0x4200d3f2:0x3fc9c2f0 ...
```

## 自动回溯解码

ChipForge 监视器右侧会**自动**显示：

```text
StoreProhibited
  app_main        main/main.c:12        ← 你的程序 (橘色反白)
  main_task       esp-idf/components/freertos/app_startup.c:208
```

点一下就会用 VS Code 打开到那一行。

!!! tip "看懂异常类型"
    | 异常 | 意思 |
    |---|---|
    | `LoadProhibited` / `StoreProhibited` | 读 / 写了无效地址 (多半是空指针)。`EXCVADDR` 接近 0 = NULL |
    | `IllegalInstruction` | 跳到无效的程序位址 (函数指针错误、堆栈被破坏) |
    | `InstrFetchProhibited` | 同上 |
    | `Stack canary watchpoint` | **堆栈溢出**：任务的 stack size 太小 |
    | `abort() was called` | `ESP_ERROR_CHECK` 失败或 assert，看上一行的错误名称 |

## 固件与 ELF 不符

监视器右上若显示「**板上固件与当前项目不同**」，代表板子上跑的不是你目前选的项目——回溯解码会不准。重新烧录即可。

## JTAG 断点除错

ESP32-S3 内置 USB-JTAG，接 **USB 口** (不是 UART 口) 就能用。

1. 项目 → 常用设置 → 编译最佳化选 **Debug (-Og)**，重新烧录。
2. 打开 **JTAG 除错** 页，介面选「芯片内置 USB-JTAG」，按 **开始除错**。
3. 程序会停在 `app_main` 第一行。

| 按键 | 动作 |
|---|---|
| F8 | 继续执行 |
| F10 | 单步跳过 (不进入函数) |
| F11 | 单步进入 |
| Shift+F11 | 跳出目前函数 |

点源码左侧空白处设定**断点** (红点)。右侧可以看**调用堆栈**、**局部变数**，并输入运算式求值 (例如 `buf[0] * 2`)。

!!! warning "JTAG 驱动"
    第一次使用若 OpenOCD 报错 `LIBUSB_ERROR_NOT_FOUND`，代表 USB-JTAG 介面驱动没装。到「环境诊断」会显示有问题的装置与修复方式。

## 其他除错技巧

- **错误知识库**：「环境诊断 → 错误知识库」收录常见错误与解法，可以搜寻。
- **日志等级**：`esp_log_level_set("wifi", ESP_LOG_DEBUG)` 只打开某个模块的详细日志。
- **内存**：`heap_caps_print_heap_info(MALLOC_CAP_DEFAULT)` 看哪里吃内存。
- **任务列表**：menuconfig 启用 `FREERTOS_USE_TRACE_FACILITY` 后用 `vTaskList()` 看每个任务的堆栈剩余。

🎓 恭喜完成全部课程！
