<!-- 本档由 tools/gen_md.py 自动产生，请勿手动修改 -->

# 介面页面一览

每个页面是一个物件 `{id, title, icon, mount(box, params), show(params), hide()}`，
在 `ui/js/app.js` 用 `register()` 注册，`buildNav()` 决定左侧选单的分组与顺序。

## 左侧选单

- **(无标题)**：首页 (`home`)、安装精灵 (`wizard`)、项目 (`projects`)、元件库 (`parts`)、AI 助手 (`ai`)
- **监视与除错**：串口监视器 (`monitor`)、执行仪表板 (`runtime`)、健康监看 (`health`)、网络工具 (`net`)、设备检视器 (`device`)、档案管理 (`files`)、音频调试 (`audio`)、JTAG 除错 (`debug`)、引脚规划 (`pins`)、芯片工具箱 (`toolbox`)、板子改造精灵 (`convert`)、环境诊断 (`diagnostics`)
- **设计与出货**：功耗计算器 (`power`)、量产烧录站 (`production`)
- **环境**：更新环境 (`update`)
- **学习**：教学课程 (`learn`)、使用说明书 (`manual`)
- **(无标题)**：设定 (`settings`)

## 页面

| id | 标题 | 图示 | 档案 | 说明 |
|---|---|---|---|---|
| `ai` | AI 助手 | `sparkles` | `ui/js/pages/ai.js` |  |
| `audio` | 音频调试 | `wave` | `ui/js/pages/audio.js` |  |
| `convert` | 板子改造精灵 | `board` | `ui/js/pages/convert.js` | 板子改造精灵：把 ESP32-S3 做的 DAPLink (或其他成品板) 改成可以自己写程序的开发板 |
| `debug` | JTAG 除错 | `bug` | `ui/js/pages/debug.js` |  |
| `device` | 设备检视器 | `chip` | `ui/js/pages/device.js` |  |
| `diagnostics` | 环境诊断 | `stethoscope` | `ui/js/pages/diagnostics.js` |  |
| `files` | 档案管理 | `folder` | `ui/js/pages/files.js` |  |
| `health` | 健康监看 | `heart` | `ui/js/pages/health.js` | 健康监看：事件时间轴、重开机循环、log 统计、触发条件、长时间测试报告 |
| `home` | 首页 | `home` | `ui/js/pages/home.js` |  |
| `learn` | 教学课程 | `book` | `ui/js/pages/learn.js` | Markdown 文件页 (教学 / 说明书共用) |
| `manual` | 使用说明书 | `manual` | `ui/js/pages/learn.js` | Markdown 文件页 (教学 / 说明书共用) |
| `monitor` | 串口监视器 | `terminal` | `ui/js/pages/monitor.js` |  |
| `net` | 网络工具 | `globe` | `ui/js/pages/net.js` | 网络工具：MQTT 测试服务器、TCP/UDP 收发、HTTP 请求测试 |
| `parts` | 元件库 | `package` | `ui/js/pages/parts.js` |  |
| `pins` | 引脚规划 | `board` | `ui/js/pages/pins.js` |  |
| `power` | 功耗计算器 | `bolt` | `ui/js/pages/power.js` |  |
| `production` | 量产烧录站 | `layers` | `ui/js/pages/production.js` |  |
| `projects` | 项目 | `folder` | `ui/js/pages/projects.js` |  |
| `runtime` | 执行仪表板 | `gauge` | `ui/js/pages/runtime.js` |  |
| `settings` | 设定 | `settings` | `ui/js/pages/settings.js` |  |
| `toolbox` | 芯片工具箱 | `chip` | `ui/js/pages/toolbox.js` |  |
| `update` | 更新环境 | `download` | `ui/js/pages/update.js` |  |
| `wizard` | 安装精灵 | `wand` | `ui/js/pages/wizard.js` |  |
