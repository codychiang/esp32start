# OTA 无线更新

> 第一次用 USB，之后都用 Wi-Fi。

## 条件

- 板子程序内有 `/info` 与 `/ota` HTTP 端点 (使用 **OTA 无线更新骨架** 模板即可)。
- 分区表有两个 OTA 分区 (模板已设定，Flash ≥ 4 MB)。
- 板子与电脑在同一个局域网。

## 流程

1. 用 ota_ready 模板建立项目，在 menuconfig 设定 Wi-Fi，USB 烧录一次。
2. 打开监视器，看到 `CHIPFORGE_IP=…` 后，IP 会自动填入「项目 → 无线更新」。
3. 改程序 (记得修改 `CMakeLists.txt` 中的 `PROJECT_VER`)，按「先编译」。
4. 按「推送」：上传进度 → 板子写入另一个分区 → 重启 → ChipForge 读取新版本号确认成功。

## 自动回退 (Rollback)

模板启用了 `CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE`。新版本开机后：

- 30 秒内连上 Wi-Fi → 标记为有效。
- 连不上 → 主动标记无效并重启，bootloader 自动退回旧版本。

请保留这个机制，避免推送了坏掉的版本后板子再也连不上。

## 安全性

模板的 `/ota` 端点**没有认证**，仅适合在自己的局域网开发使用。正式产品请加入：

- 密码或 token 验证
- HTTPS 与固件签章 (Secure Boot v2)
