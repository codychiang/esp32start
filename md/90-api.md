<!-- 本档由 tools/gen_md.py 自动产生，请勿手动修改 -->

# JavaScript API 一览 (`window.pywebview.api.*`)

前端用 `api.<名称>(...)` 呼叫 (见 `ui/js/api.js`)。除了少数例外，每个方法都包在 `@safe` 里：
发生例外时回传 `{ok: false, error: "讯息"}`，不会让 JS 的 promise 被 reject。

共 187 个方法。


## App

| 方法 | 参数 | 说明 |
|---|---|---|
| `app_info` | — | → `license.status`, `config.get` |
| `get_config` | — |  |
| `set_config` | `key: str`, `value` | → `config.set`, `idf_env.invalidate` |
| `dashboard` | — | → `idf_env.active_version`, `ports.list_serial`, `config.get` |
| `open_url` | `url: str` | → `webbrowser.open`, `re.match` |
| `open_path` | `path: str` | → `p.exists` |
| `reveal` | `path: str` | → `p.exists`, `subprocess.Popen` |
| `open_file` | `file: str`, `line: int = 1` | → `project.open_file_at` |
| `pick_file` | `kind: str = 'bin'` |  |
| `changelog` | — | → `f.exists`, `markdown.markdown`, `f.read_text` |
| `licenses` | — | → `f.exists`, `f.read_text` |

## Tasks

| 方法 | 参数 | 说明 |
|---|---|---|
| `tasks_running` | — | → `tasks.running` |
| `task_cancel` | `task_id: str` | → `tasks.cancel` |
| `task_log` | `log_file: str` | → `paths.LOG_DIR.resolve`, `p.read_text` |
| `history` | — |  |

## Wizard

| 方法 | 参数 | 说明 |
|---|---|---|
| `wizard_state` | — | → `installer.state` |
| `wizard_checks` | — | → `installer.system_checks` |
| `wizard_versions` | — | → `installer.list_versions` |
| `wizard_save` | `version: str`, `targets: list`, `mirror: str`, `method: str = 'zip'` | → `installer.save_selection`, `installer.state` |
| `wizard_run` | `step: str` | → `installer.start_step` |
| `wizard_mark` | `step: str`, `status` | → `installer.mark` |
| `wizard_reset` | — | → `installer.reset` |
| `wizard_drivers` | — | → `installer.driver_status` |
| `wizard_summary` | — | → `installer.summary` |
| `enable_longpaths` | — | → `installer.enable_long_paths` |

## Boards / ports

| 方法 | 参数 | 说明 |
|---|---|---|
| `ports_list` | — | → `ports.list_serial` |
| `boards` | — | → `config.get` |
| `board_save` | `board: dict` | → `config.update_board`, `board.get`, `uuid.uuid4` |
| `board_select` | `board_id: str` | → `config.set`, `config.active_board` |
| `board_set_port` | `port: str` | → `config.active_board`, `config.update_board` |
| `board_delete` | `board_id: str` | → `config.set`, `config.save`, `config.get` |

## Projects

| 方法 | 参数 | 说明 |
|---|---|---|
| `projects_list` | — | → `project.list_projects`, `config.get` |
| `project_info` | `name: str` | → `project.project_info` |
| `project_select` | `name: str` | → `project.project_dir`, `config.set` |
| `project_create` | `name: str`, `source: str`, `target: str | None = None` | → `project.create_project` |
| `project_import` | — | → `project.import_project` |
| `project_import_path` | `folder: str` | → `project.import_project` |
| `project_duplicate` | `name: str` | → `project.duplicate_project` |
| `project_export` | `name: str` | → `project.export_project` |
| `project_delete` | `name: str` | → `project.delete_project` |
| `project_action` | `name: str`, `action: str`, `port: str | None = None`, `target: str | None = None` | → `project.start_action` |
| `project_size` | `name: str` | → `project.size_report` |
| `project_terminal` | `name: str | None = None` | → `project.open_terminal` |
| `project_menuconfig` | `name: str` | → `project.open_menuconfig` |
| `project_vscode` | `name: str` | → `project.generate_vscode`, `project.open_in_vscode` |
| `project_folder` | `name: str` | → `project.project_dir` |
| `templates` | — | → `project.list_templates` |
| `idf_examples` | — | → `project.list_idf_examples` |
| `sdk_read` | `name: str` | → `sdkconfig_opts.read` |
| `sdk_write` | `name: str`, `choices: dict`, `bools: dict` | → `sdkconfig_opts.write` |

## Monitor

| 方法 | 参数 | 说明 |
|---|---|---|
| `monitor_open` | `port: str | None = None`, `baud: int | None = None` | → `monitor.open`, `config.active_board().get`, `config.active_board` |
| `monitor_close` | — | → `monitor.close` |
| `monitor_write` | `text: str`, `eol: str = '\r\n'` | → `monitor.write`, `{'crlf': '\r\n', 'lf': '\n', 'cr': '\r', 'none': ''}.get` |
| `monitor_reset` | `bootloader: bool = False` | → `monitor.reset` |
| `monitor_status` | — | → `monitor.status` |
| `monitor_logging` | `on: bool` | → `monitor.set_logging` |
| `audio_record` | `on: bool` | → `monitor.audio.stop_record`, `monitor.audio.start_record` |
| `audio_recordings` | — | → `audio.list_recordings` |
| `audio_read` | `name: str` | → `audio.read_wav_b64` |

## Diagnostics

| 方法 | 参数 | 说明 |
|---|---|---|
| `diag_run` | — | → `diagnostics.run_all` |
| `diag_fix` | `action: str` | → `diagnostics.fix` |
| `diag_kill` | `pids: list` | → `ports.kill_process` |
| `diag_report` | — | → `diagnostics.make_report_zip` |
| `error_kb` | — | → `error_kb.all_entries` |

## Update IDF

| 方法 | 参数 | 说明 |
|---|---|---|
| `update_check` | — | → `updater.check` |
| `update_install` | `version: str`, `activate: bool = True` | → `updater.install` |
| `update_switch` | `version: str` | → `updater.switch` |
| `update_remove` | `version: str` | → `updater.remove` |
| `update_packages` | — | → `updater.update_tool_packages` |
| `clean_downloads` | — | → `updater.clean_downloads` |

## Toolbox

| 方法 | 参数 | 说明 |
|---|---|---|
| `toolbox_chip` | `port: str` | → `toolbox.chip_info` |
| `toolbox_erase` | `port: str` | → `toolbox.erase` |
| `toolbox_backup` | `port: str`, `label: str = 'flash-backup'` | → `toolbox.backup` |

## 健康监看

| 方法 | 参数 | 说明 |
|---|---|---|
| `health_snapshot` | — | → `health.snapshot` |
| `health_reset` | — | → `health.reset` |
| `health_report` | — | → `health.report` |
| `health_lines` | `tag: str | None = None`, `level: str | None = None` | → `health.tag_lines` |
| `health_triggers` | — | → `config.get` |
| `health_triggers_save` | `triggers: list` | → `health.save_triggers` |

## 即时变数

| 方法 | 参数 | 说明 |
|---|---|---|
| `live_add` | `name: str`, `expr: str` | → `live.add` |
| `live_remove` | `var_id: str` | → `live.remove` |
| `live_list` | — | → `live.list` |
| `live_restore` | `name: str` | → `live.restore` |
| `live_write` | `var_id: str`, `text: str` | → `live.write` |
| `live_period` | `sec: float` | → `live.set_period` |

## 网络工具

| 方法 | 参数 | 说明 |
|---|---|---|
| `mqtt_start` | `port: int = 1883` | → `nettools.broker.start` |
| `mqtt_stop` | — | → `nettools.broker.stop` |
| `mqtt_status` | — | → `nettools.broker.status` |
| `mqtt_publish` | `topic: str`, `payload: str`, `retain: bool = False` | → `nettools.broker.publish`, `payload.encode` |
| `net_open` | `mode: str`, `host: str`, `port: int`, `local_port: int | None = None` | → `nettools.console.open` |
| `net_send` | `text: str`, `as_hex: bool = False`, `eol: str = ''` | → `nettools.console.send`, `bytes.fromhex`, `(text + {'lf': '\n', 'crlf': '\r\n', '': ''}.get(eol, '')).encode` |
| `net_close` | — | → `nettools.console.close`, `nettools.console.status` |
| `net_status` | — | → `nettools.console.status`, `nettools.local_ips` |
| `http_test` | `method: str`, `url: str`, `headers: dict | None = None`, `body: str = ''` | → `nettools.http_request` |

## USB 驱动

| 方法 | 参数 | 说明 |
|---|---|---|
| `drivers_status` | — | → `drivers.status` |
| `drivers_install` | `kinds: list` | → `drivers.install` |

## 板子改造精灵

| 方法 | 参数 | 说明 |
|---|---|---|
| `convert_scan` | — | → `convert.scan` |
| `convert_setup` | `name: str`, `port: str`, `chip: dict`, `project_name: str = 'my_board'` | → `convert.setup_board` |
| `toolbox_write` | `port: str`, `file: str`, `offset: str = '0x0'`, `erase_all: bool = False` | → `toolbox.write_bin` |
| `toolbox_backups` | — | → `toolbox.list_backups` |

## JTAG

| 方法 | 参数 | 说明 |
|---|---|---|
| `jtag_status` | — | → `debugger.status` |
| `jtag_start` | `name: str`, `iface: str = 'builtin'`, `break_at_main: bool = True`, `safe: bool = False` | → `debugger.start` |
| `jtag_stop` | — | → `debugger.stop` |
| `jtag_control` | `action: str` | → `debugger.control` |
| `jtag_toggle_bp` | `file: str`, `line: int` | → `debugger.toggle_breakpoint` |
| `jtag_watch_add` | `expr: str`, `mode: str = 'write'` | → `debugger.watch_add` |
| `jtag_watch_delete` | `number: str` | → `debugger.watch_delete` |
| `jtag_eval` | `expr: str` | → `debugger.evaluate` |
| `jtag_select_frame` | `level: int` | → `debugger.select_frame` |
| `jtag_sources` | `name: str` |  |
| `jtag_read_source` | `file: str` |  |

## ESP-IDF 开发环境入口

| 方法 | 参数 | 说明 |
|---|---|---|
| `ide_status` | — | → `ide.vscode_status`, `ide.shortcut_status` |
| `ide_terminal` | `name: str | None = None` | → `ide.open_terminal`, `project.project_dir` |
| `ide_shortcuts` | `kinds: list` | → `ide.create_shortcuts` |
| `ide_install_extension` | — | → `ide.install_extension` |
| `ide_sync` | — | → `ide.sync` |

## 存档点

| 方法 | 参数 | 说明 |
|---|---|---|
| `snap_list` | `name: str` | → `snapshots.list_snapshots` |
| `snap_create` | `name: str`, `label: str = ''` | → `snapshots.create` |
| `snap_diff` | `name: str`, `sid: str` | → `snapshots.diff` |
| `snap_file_diff` | `name: str`, `sid: str`, `rel: str` | → `snapshots.file_diff` |
| `snap_restore` | `name: str`, `sid: str` | → `snapshots.restore` |
| `snap_delete` | `name: str`, `sid: str` | → `snapshots.delete` |
| `snap_rename` | `name: str`, `sid: str`, `label: str` | → `snapshots.rename` |

## 发布 / 量产

| 方法 | 参数 | 说明 |
|---|---|---|
| `release_make` | `name: str`, `notes: str = ''` | → `release.make_release` |
| `release_list` | `name: str` | → `release.list_releases` |
| `prod_start` | `ports: list`, `bin_path: str`, `erase: bool = False`, `baud: int = 921600` | → `release.production.start` |
| `prod_records` | — | → `release.production.records` |
| `prod_state` | — | → `release.production.state.values` |

## 引脚规划

| 方法 | 参数 | 说明 |
|---|---|---|
| `pins_analyze` | `name: str | None = None`, `target: str | None = None` | → `pins.analyze` |

## AI 助手

| 方法 | 参数 | 说明 |
|---|---|---|
| `ai_status` | — | → `ai.status` |
| `ai_set_key` | `key: str` | → `ai.set_key`, `ai.status` |
| `ai_clear_key` | — | → `ai.clear_key`, `ai.status` |
| `ai_send` | `cid: str | None`, `text: str`, `attach: dict | None = None` | → `ai.send` |
| `ai_cancel` | `cid: str` | → `ai.cancel` |
| `ai_list` | — | → `ai.list_conversations` |
| `ai_get` | `cid: str` | → `ai.get_conversation`, `ai.render_md` |
| `ai_delete` | `cid: str` | → `ai.delete_conversation` |

## 元件库

| 方法 | 参数 | 说明 |
|---|---|---|
| `parts_list` | — | → `parts.list_parts` |
| `parts_installed` | `name: str` | → `parts.installed` |
| `parts_add` | `name: str`, `part_id: str` | → `parts.add_part` |
| `parts_remove` | `name: str`, `part_id: str` | → `parts.remove_part` |

## 任务堆栈分析

| 方法 | 参数 | 说明 |
|---|---|---|
| `stack_analyze` | `name: str` | → `stack.analyze` |
| `stack_enable` | `name: str`, `on: bool = True` | → `stack.enable` |

## 分区表 / 档案系统

| 方法 | 参数 | 说明 |
|---|---|---|
| `part_read` | `name: str` | → `partitions.read` |
| `part_preset` | `key: str` | → `partitions.preset` |
| `part_validate` | `name: str`, `rows: list`, `flash_mb: int` | → `partitions.validate` |
| `part_save` | `name: str`, `rows: list`, `flash_mb: int` | → `partitions.save` |
| `fs_enable` | `name: str` | → `partitions.enable_filesystem` |
| `fs_files` | `name: str` | → `partitions.list_data_files` |

## 执行仪表板 / Core dump

| 方法 | 参数 | 说明 |
|---|---|---|
| `telemetry_last` | — |  |
| `coredump_list` | — | → `coredump.list_dumps` |
| `coredump_analyze` | `name: str`, `file: str` | → `coredump.analyze` |
| `coredump_flash` | `name: str` | → `coredump.read_from_flash` |
| `coredump_report` | `path: str` | → `coredump.read_report` |

## 设备检视器

| 方法 | 参数 | 说明 |
|---|---|---|
| `dev_partitions` | — | → `device.read_partitions` |
| `dev_read_flash` | `addr: int`, `size: int` | → `device.read_flash` |
| `dev_dump_mem` | `addr: int`, `size: int` | → `device.dump_mem` |
| `dev_load_file` | `path: str`, `addr: int = 0` | → `device.load_file` |
| `dev_backup` | `part: dict` | → `device.backup_partition` |
| `dev_restore` | `part: dict`, `file: str` | → `device.restore_partition` |
| `dev_erase` | `part: dict` | → `device.erase_partition` |
| `dev_nvs` | `part: dict` | → `device.read_nvs` |
| `dev_nvs_file` | `file: str` | → `device.parse_nvs_local` |
| `dev_efuse` | — | → `device.read_efuse` |
| `dev_registers` | `extra: list | None = None` | → `device.read_registers` |
| `dev_register_map` | — | → `config.active_board().get`, `device.register_map`, `config.active_board` |
| `save_bytes` | `filename: str`, `b64: str` | → `d.mkdir`, `f.write_bytes`, `base64.b64decode` |

## 档案管理 (板子上的档案系统)

| 方法 | 参数 | 说明 |
|---|---|---|
| `fs_info` | — | → `fileshell.shell.info` |
| `fs_ls` | `path: str = '/data'` | → `fileshell.shell.ls` |
| `fs_download` | `remote: str` | → `fileshell.download` |
| `fs_upload` | `remote_dir: str`, `local: str | None = None` | → `fileshell.upload`, `r.get` |
| `fs_rm` | `path: str` | → `fileshell.shell.rm` |
| `fs_mv` | `a: str`, `b: str` | → `fileshell.shell.mv` |
| `fs_preview` | `path: str` | → `fileshell.preview` |
| `fs_write_b64` | `path: str`, `b64: str` | → `fileshell.shell.write`, `base64.b64decode` |
| `fs_write_text` | `path: str`, `text: str` | → `fileshell.shell.write`, `text.encode` |

## 杂项

| 方法 | 参数 | 说明 |
|---|---|---|
| `save_export` | `filename: str`, `text: str` | → `d.mkdir`, `f.write_text` |

## OTA

| 方法 | 参数 | 说明 |
|---|---|---|
| `ota_push` | `name: str`, `host: str` | → `ota.push` |
| `ota_info` | `host: str` | → `ota.device_info` |

## Docs

| 方法 | 参数 | 说明 |
|---|---|---|
| `docs_list` | `kind: str` | → `docs.list_docs` |
| `docs_render` | `kind: str`, `doc_id: str` | → `docs.render` |
| `docs_image` | `kind: str`, `name: str` | → `docs.image_data_url` |
| `docs_css` | — | → `docs.code_css` |
| `docs_export` | — | → `docs.export_site` |

## Self update

| 方法 | 参数 | 说明 |
|---|---|---|
| `selfupdate_check` | — | → `selfupdate.check` |
| `selfupdate_apply` | — | → `selfupdate.apply` |
| `quit` | — |  |
