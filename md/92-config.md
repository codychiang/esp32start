<!-- 本档由 tools/gen_md.py 自动产生，请勿手动修改 -->

# 设定档 data/config.json

`app/config.py` 的 `Config` 负责读写：执行绪安全、写入时先写暂存档再改名 (原子写入)，
读取时与 DEFAULTS 深度合并。键用点号表示层级，例如 `config.get("monitor.baud")`。

## 默认值 (DEFAULTS)

```json
{
  "language": "zh-CN",
  "theme": "dark",
  "mirror": "global",
  "idf": {
    "active": null,
    "installed": {},
    "env_cache": {}
  },
  "wizard": {
    "version": "v5.5.7",
    "targets": [
      "esp32s3"
    ],
    "steps": {}
  },
  "boards": [
    {
      "id": "default",
      "name": "我的 ESP32-S3",
      "target": "esp32s3",
      "port": "",
      "baud": 115200,
      "jtag": "builtin"
    }
  ],
  "active_board": "default",
  "active_project": null,
  "monitor": {
    "baud": 115200,
    "auto_open_after_flash": true,
    "decode_backtrace": true
  },
  "ota": {
    "host": ""
  },
  "update": {
    "manifest_url": ""
  },
  "window": {
    "width": 1320,
    "height": 860,
    "x": null,
    "y": null,
    "maximized": false
  },
  "onboarded": false,
  "last_seen_version": null
}
```

## 程序码中用到的键

| 键 | 使用的档案 |
|---|---|
| `active_board` | app/api.py, app/core/convert.py |
| `active_project` | app/api.py, app/core/ai.py, app/core/diagnostics.py, app/core/jtag_debug.py, app/core/livewatch.py, app/core/project.py, app/core/serial_monitor.py, app/main.py |
| `ai.key_enc` | app/core/ai.py |
| `boards` | app/api.py, app/core/convert.py |
| `flash_baud` | app/core/device.py, app/core/project.py |
| `idf.active` | app/core/idf_env.py, app/core/installer.py, app/core/updater.py |
| `idf.env_cache` | app/core/idf_env.py |
| `idf.installed` | app/core/diagnostics.py, app/core/installer.py, app/core/updater.py |
| `language` | app/core/ai.py |
| `last_seen_version` | app/api.py |
| `livewatch.{name}` | app/core/livewatch.py |
| `mirror` | app/cli.py, app/core/idf_env.py, app/core/installer.py, app/core/updater.py |
| `monitor.auto_open_after_flash` | app/core/project.py |
| `monitor.baud` | app/core/serial_monitor.py |
| `monitor.decode_backtrace` | app/core/serial_monitor.py |
| `monitor.triggers` | app/api.py, app/core/health.py |
| `onboarded` | app/api.py |
| `ota.host` | app/core/ota.py, app/core/serial_monitor.py |
| `snapshots.auto_before_build` | app/core/snapshots.py |
| `update.manifest_url` | app/core/selfupdate.py |
| `window` | app/main.py |
| `wizard.method` | app/cli.py, app/core/installer.py, app/core/updater.py |
| `wizard.steps` | app/api.py, app/core/installer.py |
| `wizard.targets` | app/core/diagnostics.py, app/core/installer.py, app/core/updater.py |
| `wizard.version` | app/core/installer.py |
