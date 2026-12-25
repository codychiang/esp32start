<!-- 本档由 tools/gen_md.py 自动产生，请勿手动修改 -->

# 事件一览 (Python → JavaScript)

Python 呼叫 `bus.emit(类型, 资料)` (`app/events.py`)，事件每 40 ms 批次送到网页，
前端用 `on(类型, fn)` 监听 (`ui/js/bus.js`)。

| 事件 | 送出 (Python) | 监听 (JS) |
|---|---|---|
| `ai.delta` | app/core/ai.py | ui/js/pages/ai.js |
| `ai.done` | app/core/ai.py | ui/js/pages/ai.js<br>ui/js/sound.js |
| `ai.error` | app/core/ai.py | ui/js/pages/ai.js<br>ui/js/sound.js |
| `app.crash` | app/main.py | ui/js/app.js |
| `audio.frame` | app/core/audio.py | ui/js/pages/audio.js |
| `build.diag` | app/core/project.py | ui/js/pages/ai.js<br>ui/js/pages/projects.js<br>ui/js/tasks.js |
| `coredump.captured` | app/core/serial_monitor.py | ui/js/pages/monitor.js |
| `coredump.capturing` | app/core/coredump.py | ui/js/pages/monitor.js<br>ui/js/sound.js |
| `coredump.report` | app/core/coredump.py | ui/js/pages/monitor.js |
| `health.alert` | app/core/health.py | ui/js/app.js |
| `health.event` | app/core/health.py | ui/js/pages/health.js<br>ui/js/pages/runtime.js |
| `health.snapshot` | app/core/health.py | ui/js/app.js |
| `health.stats` | app/core/health.py | ui/js/pages/health.js |
| `health.trigger` | app/core/health.py | ui/js/app.js |
| `jtag.breakpoints` | app/core/jtag_debug.py | ui/js/pages/debug.js |
| `jtag.locals` | app/core/jtag_debug.py | ui/js/pages/debug.js |
| `jtag.log` | app/core/jtag_debug.py | ui/js/pages/debug.js |
| `jtag.source` | app/core/jtag_debug.py | ui/js/pages/debug.js |
| `jtag.stack` | app/core/jtag_debug.py | ui/js/pages/debug.js |
| `jtag.state` | app/core/jtag_debug.py | ui/js/pages/debug.js |
| `jtag.watchpoints` | app/core/jtag_debug.py | ui/js/pages/debug.js |
| `live.status` | app/core/livewatch.py | ui/js/pages/runtime.js |
| `live.values` | app/core/livewatch.py | ui/js/pages/runtime.js |
| `live.written` | app/core/livewatch.py | ui/js/pages/runtime.js |
| `monitor.autostart` | app/core/project.py | ui/js/pages/monitor.js |
| `monitor.crash` | app/core/serial_monitor.py | ui/js/pages/monitor.js<br>ui/js/sound.js |
| `monitor.data` | app/core/serial_monitor.py | ui/js/pages/monitor.js |
| `monitor.elf` | app/core/serial_monitor.py | ui/js/pages/monitor.js |
| `monitor.gdbstub` | app/core/serial_monitor.py | ui/js/pages/monitor.js |
| `monitor.hint` | app/core/serial_monitor.py | ui/js/pages/monitor.js<br>ui/js/sound.js |
| `monitor.status` | app/core/serial_monitor.py | ui/js/pages/monitor.js<br>ui/js/sound.js |
| `mqtt.log` | app/core/nettools.py | ui/js/pages/net.js |
| `mqtt.msg` | app/core/nettools.py | ui/js/pages/net.js |
| `mqtt.status` | app/core/nettools.py | ui/js/pages/net.js |
| `net.rx` | app/core/nettools.py | ui/js/pages/net.js |
| `net.state` | app/core/nettools.py | ui/js/pages/net.js |
| `ota.device` | app/core/serial_monitor.py | ui/js/pages/projects.js |
| `prod.port` | app/core/release.py | ui/js/pages/production.js |
| `task.end` | app/core/runner.py | ui/js/app.js<br>ui/js/pages/ai.js<br>ui/js/pages/home.js<br>ui/js/sound.js<br>ui/js/tasks.js |
| `task.hint` | app/core/runner.py | ui/js/sound.js<br>ui/js/tasks.js |
| `task.log` | app/core/runner.py | ui/js/tasks.js |
| `task.progress` | app/core/runner.py | ui/js/tasks.js |
| `task.start` | app/core/runner.py | ui/js/app.js<br>ui/js/pages/ai.js<br>ui/js/pages/projects.js<br>ui/js/tasks.js |
| `telemetry` | app/core/serial_monitor.py | ui/js/pages/runtime.js |
| `toolbox.chip` | app/core/toolbox.py | ui/js/pages/toolbox.js |
