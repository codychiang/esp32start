"""ChipForge 核心逻辑单元测试 (不需要 ESP-IDF 或开发板)."""

from __future__ import annotations

import struct

import pytest

from app.core import audio, backtrace, docs, error_kb, idf_env, project, sdkconfig_opts, toolbox
from app.core.runner import split_stream


# ---------------------------------------------------------------- runner
def test_split_stream_lines_and_progress():
    buf = bytearray(b"line1\r\nprog 10%\rprog 20%\rline2\npartial")
    out = list(split_stream(buf))
    assert out == [(b"line1", False), (b"prog 10%", True), (b"prog 20%", True), (b"line2", False)]
    assert bytes(buf) == b"partial"


def test_split_stream_waits_for_crlf():
    buf = bytearray(b"abc\r")
    assert list(split_stream(buf)) == []
    buf.extend(b"\nnext\n")
    assert list(split_stream(buf)) == [(b"abc", False), (b"next", False)]


# ---------------------------------------------------------------- error kb
@pytest.mark.parametrize(
    "line,expect",
    [
        ("A fatal error occurred: Failed to connect to ESP32: No serial data received.", "no-serial-data"),
        ("Brownout detector was triggered", "brownout"),
        ("E (1234) task_wdt: Task watchdog got triggered.", "task-wdt"),
        ("main.c:(.text+0x10): undefined reference to `esp_wifi_init'", "undefined-reference"),
        ("main.c:3:10: fatal error: driver/i2s_std.h: No such file or directory", "no-such-header"),
        ("Guru Meditation Error: Core  0 panic'ed (LoadProhibited). Exception was unhandled.", "load-prohibited"),
        ("\x1b[0;31mE (452) quad_psram: PSRAM ID read error: 0x00ffffff\x1b[0m", "psram-not-found"),
    ],
)
def test_error_kb_matches(line, expect):
    hit = error_kb.match(line)
    assert hit and hit["id"] == expect
    assert hit["fix"]


def test_error_kb_no_false_positive():
    assert error_kb.match("I (312) cpu_start: Starting scheduler on PRO CPU.") is None


# ---------------------------------------------------------------- backtrace
def test_crash_collector_xtensa():
    c = backtrace.CrashCollector()
    assert c.feed("Guru Meditation Error: Core  0 panic'ed (StoreProhibited). Exception was unhandled.") is None
    assert c.feed("PC      : 0x42008a1b  PS      : 0x00060230") is None
    res = c.feed("Backtrace: 0x42008a1b:0x3fc9c2d0 0x4200d3f2:0x3fc9c2f0 0x4037a0e5:0x3fc9c310")
    assert res is not None
    title, addrs = res
    assert "StoreProhibited" in title
    assert addrs == ["0x42008a1b", "0x4200d3f2", "0x4037a0e5"]


def test_crash_collector_riscv_and_abort():
    c = backtrace.CrashCollector()
    c.feed("abort() was called at PC 0x42005d7c on core 0")
    c.feed("MEPC    : 0x4200a1b2  RA      : 0x4200c3d4  SP      : 0x3fc8f0a0")
    res = c.feed("ELF file SHA256: 1234abcd")
    assert res and res[1] == ["0x42005d7c", "0x4200a1b2", "0x4200c3d4"]


def test_parse_addr2line():
    text = (
        "0x42005d7c: app_main at D:/x/projects/hello/main/main.c:17\n"
        "0x4200d3f2: process at D:/x/projects/hello/main/util.h:5\n"
        " (inlined by) main_task at D:/x/esp-idf/v5.5.7/components/freertos/app_startup.c:208\n"
        "0x4200ffff: ?? ??:0\n"
    )
    fr = backtrace.parse_addr2line(text)
    assert fr[0]["func"] == "app_main" and fr[0]["line"] == 17 and fr[0]["user"] is True
    assert fr[2]["inlined"] and fr[2]["user"] is False
    assert fr[3]["func"] == "(未知)" and fr[3]["file"] is None


# ---------------------------------------------------------------- project
def test_parse_compile_line():
    d = project.parse_compile_line("D:/p/main/main.c:12:5: error: 'x' undeclared (first use in this function)")
    assert d == {"file": "D:/p/main/main.c", "line": 12, "col": 5, "severity": "error", "message": "'x' undeclared (first use in this function)"}
    w = project.parse_compile_line("main.c:3:1: warning: unused variable 'y' [-Wunused-variable]")
    assert w["severity"] == "warning"
    assert project.parse_compile_line("main.c:3:1: note: declared here") is None
    assert project.parse_compile_line("[12/300] Building C object") is None


def test_normalize_size_json2():
    raw = {
        "libmain.a": {"size": 1200, "memory_types": {"Flash Code": {"size": 1000}, "DRAM": {"size": 200}}},
        "libc.a": {"size": 5000, "memory_types": {"Flash Code": {"size": 4800}, "IRAM": {"size": 200}}},
    }
    r = project.normalize_size(raw)
    assert [c["name"] for c in r["components"]] == ["c", "main"]
    assert r["components"][0]["flash"] == 4800 and r["components"][0]["ram"] == 200
    assert r["total"] == 6200


def test_project_name_validation():
    with pytest.raises(ValueError):
        project.project_dir("../evil")
    with pytest.raises(ValueError):
        project.project_dir("中文")
    assert project.project_dir("ok_name-1").name == "ok_name-1"


# ---------------------------------------------------------------- idf env
def test_parse_export():
    text = "IDF_PYTHON_ENV_PATH=D:\\x\\py_env\nPATH=D:\\a;D:\\b;%PATH%\n# comment\nBAD LINE\n"
    env = idf_env.parse_export(text, "C:\\Windows")
    assert env["IDF_PYTHON_ENV_PATH"] == "D:\\x\\py_env"
    assert env["PATH"] == "D:\\a;D:\\b;C:\\Windows"


def test_version_key_and_toolchain():
    assert idf_env.version_key("v5.5.7") > idf_env.version_key("v5.5")
    assert sorted(["v5.4.5", "v6.1.1", "v5.5.7"], key=idf_env.version_key)[-1] == "v6.1.1"
    assert idf_env.toolchain_prefix("esp32s3") == "xtensa-esp32s3-elf"
    assert idf_env.toolchain_prefix("esp32c6") == "riscv32-esp-elf"


# ---------------------------------------------------------------- audio
def _pkt(seq: int, samples: list[int]) -> bytes:
    pcm = struct.pack(f"<{len(samples)}h", *samples)
    return b"CFAU" + struct.pack("<HH", seq, len(pcm)) + pcm


def test_audio_split_separates_text_and_frames(monkeypatch):
    a = audio.AudioStream()
    got = []
    monkeypatch.setattr(a, "_on_frame", lambda seq, pcm: got.append((seq, pcm)))
    data = b"hello\nCFAU_RATE=16000\n" + _pkt(1, [1, -1, 2]) + b"log line\n" + _pkt(2, [3])
    buf = bytearray(data[:30])
    text = a.split(buf)
    buf.extend(data[30:])
    text += a.split(buf)
    assert b"hello" in text and b"log line" in text and b"CFAU_RATE" in text
    assert [s for s, _ in got] == [1, 2]
    assert a.rate == 16000
    assert bytes(buf) == b""


def test_audio_split_keeps_partial_magic():
    a = audio.AudioStream()
    buf = bytearray(b"abcCF")
    assert a.split(buf) == b"abc"
    assert bytes(buf) == b"CF"


# ---------------------------------------------------------------- toolbox
def test_parse_chip_info():
    lines = [
        "Chip type:          ESP32-S3 (QFN56) (revision v0.2)",
        "Features:           Wi-Fi, BT 5 (LE), Dual Core + LP Core, 240MHz, Embedded PSRAM 8MB (AP_3v3)",
        "Crystal frequency:  40MHz",
        "MAC:                dc:da:0c:11:22:33",
        "Manufacturer: c8",
        "Device: 4018",
        "Detected flash size: 16MB",
    ]
    info = toolbox.parse_chip_info(lines)
    assert info["chip"].startswith("ESP32-S3")
    assert info["psram"] == "8MB"
    assert info["flash_size"] == "16MB"
    assert info["mac"] == "dc:da:0c:11:22:33"


# ---------------------------------------------------------------- sdkconfig
def test_sdkconfig_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(project.paths, "PROJECTS_DIR", tmp_path)
    d = tmp_path / "demo"
    d.mkdir()
    (d / "CMakeLists.txt").write_text("project(demo)\n")
    (d / "sdkconfig").write_text('CONFIG_IDF_TARGET="esp32s3"\nCONFIG_ESPTOOLPY_FLASHSIZE_2MB=y\n# CONFIG_SPIRAM is not set\nCONFIG_OTHER=1\n')
    sdkconfig_opts.write("demo", {"flash_size": "16MB", "psram_mode": "Octal"}, {"psram": True})
    defaults = (d / "sdkconfig.defaults").read_text()
    assert "CONFIG_ESPTOOLPY_FLASHSIZE_16MB=y" in defaults
    assert "CONFIG_SPIRAM=y" in defaults and "CONFIG_SPIRAM_MODE_OCT=y" in defaults
    sdk = (d / "sdkconfig").read_text()
    assert "FLASHSIZE_2MB" not in sdk and "CONFIG_SPIRAM" not in sdk and "CONFIG_OTHER=1" in sdk
    r = sdkconfig_opts.read("demo")
    assert r["choices"]["flash_size"]["value"] == "16MB"
    assert r["bools"]["psram"]["value"] is True
    # 再写一次不应重复
    sdkconfig_opts.write("demo", {"flash_size": "8MB"}, {})
    defaults = (d / "sdkconfig.defaults").read_text()
    assert defaults.count("ChipForge 常用设置") == 1
    assert "FLASHSIZE_16MB" not in defaults and "CONFIG_ESPTOOLPY_FLASHSIZE_8MB=y" in defaults


# ---------------------------------------------------------------- docs
def test_docs_render_and_export(tmp_path):
    tut = docs.list_docs("tutorial")
    man = docs.list_docs("manual")
    assert len(tut) >= 10 and len(man) >= 10
    r = docs.render("tutorial", tut[2]["id"])
    assert "<h1" in r["html"] and r["prev"] == tut[1]["id"]
    assert 'data-action="create-from-template"' in r["html"]
    out = docs.export_site(tmp_path / "site")
    assert (tmp_path / "site" / "index.html").exists()
    assert out["pages"] == len(tut) + len(man)
    assert (tmp_path / "site" / "manual" / "print.html").exists()


def test_templates_are_valid():
    tpls = project.list_templates()
    assert len(tpls) >= 9
    lessons = {d["id"] for d in docs.list_docs("tutorial")}
    for t in tpls:
        assert t["title"] and t["description"] and t["category"]
        assert t.get("lesson") in lessons, f"{t['id']} 的 lesson 不存在"
        assert (project.paths.TEMPLATES_DIR / t["id"] / "CMakeLists.txt").exists()


# ---------------------------------------------------------------- 第一批新功能
def _mkproj(tmp_path, monkeypatch, name="demo", files=None):
    monkeypatch.setattr(project.paths, "PROJECTS_DIR", tmp_path / "projects")
    d = tmp_path / "projects" / name
    (d / "main").mkdir(parents=True)
    (d / "CMakeLists.txt").write_text("project(demo)\n")
    for rel, txt in (files or {}).items():
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_text(txt, "utf-8")
    return d


def test_snapshots_roundtrip(tmp_path, monkeypatch):
    from app.core import snapshots

    monkeypatch.setattr(snapshots.paths, "DATA_DIR", tmp_path / "data")
    d = _mkproj(tmp_path, monkeypatch, files={"main/main.c": "int a = 1;\n", "build/x.o": "obj"})
    s1 = snapshots.create("demo", "v1")
    assert s1["files"] == 2  # main.c + CMakeLists, 不含 build
    (d / "main" / "main.c").write_text("int a = 2;\n")
    (d / "main" / "extra.c").write_text("x")
    diff = snapshots.diff("demo", s1["id"])
    assert diff["modified"] == ["main/main.c"] and diff["added"] == ["main/extra.c"]
    assert "+int a = 2;" in snapshots.file_diff("demo", s1["id"], "main/main.c")["text"]
    assert snapshots.auto_before_build("demo") is not None
    assert snapshots.auto_before_build("demo") is None  # 没变更不重复存
    r = snapshots.restore("demo", s1["id"])
    assert r["backup"] and (d / "main" / "main.c").read_text() == "int a = 1;\n"
    assert not (d / "main" / "extra.c").exists() and (d / "build" / "x.o").exists()


def test_pins_conflicts(tmp_path, monkeypatch):
    from app.core import pins

    kconfig = 'menu "x"\nconfig CF_MIC_WS_GPIO\n    int "ws"\n    default 4\nconfig CF_LED_GPIO\n    int "led"\n    default 48 if IDF_TARGET_ESP32S3\n    default 2\nendmenu\n'
    _mkproj(tmp_path, monkeypatch, files={"main/Kconfig.projbuild": kconfig,
            "sdkconfig": "CONFIG_SOC_GPIO_PORT=1\nCONFIG_SPIRAM=y\nCONFIG_SPIRAM_MODE_OCT=y\nCONFIG_CF_MIC_WS_GPIO=35\n"})
    r = pins.analyze("demo", "esp32s3")
    got = {a["key"]: a["gpio"] for a in r["assignments"]}
    assert got == {"CONFIG_CF_MIC_WS_GPIO": 35, "CONFIG_CF_LED_GPIO": 48}  # SOC_* 不算, LED 用依芯片的默认值
    assert any(i["level"] == "error" and i["gpio"] == 35 for i in r["issues"])
    esp32 = pins.analyze(None, "esp32")
    assert [p["gpio"] for p in esp32["pins"] if p["level"] == "reserved"] == [6, 7, 8, 9, 10, 11]


def test_ai_attachment_and_markdown():
    from app.core import ai

    t = ai.build_attachment("build", {"diags": [{"severity": "error", "file": "main.c", "line": 3, "message": "x undeclared"}], "log": ["a", "b"]})
    assert "main.c:3" in t and "x undeclared" in t
    assert "<pre" in ai.render_md("```c\nint x;\n```") or "codehilite" in ai.render_md("```c\nint x;\n```")
    assert ai._dpapi(ai._dpapi(b"secret", True), False) == b"secret"


# ---------------------------------------------------------------- 堆栈分析 / 分区表
CI_SAMPLE = '''graph: { title: "t.c"
node: { title: "t.c:leaf" label: "leaf\\nt.c:2:12\\n144 bytes (static)" }
node: { title: "t.c:rec" label: "rec\\nt.c:4:12\\n32 bytes (static)" }
edge: { sourcename: "t.c:rec" targetname: "t.c:rec" label: "t.c:4:36" }
node: { title: "mid" label: "mid\\nt.c:3:5\\n96 bytes (static)" }
edge: { sourcename: "mid" targetname: "t.c:leaf" label: "t.c:3:32" }
node: { title: "snprintf" label: "snprintf\\nstdio.h:272:5" shape : ellipse }
edge: { sourcename: "mid" targetname: "snprintf" label: "t.c:3:32" }
node: { title: "task_entry" label: "task_entry\\nt.c:6:6\\n32 bytes (static)" }
edge: { sourcename: "task_entry" targetname: "mid" label: "t.c:6:30" }
edge: { sourcename: "task_entry" targetname: "t.c:rec" label: "t.c:6:38" }
edge: { sourcename: "task_entry" targetname: "__indirect_call" label: "t.c:6:46" }
}'''


def test_stack_callgraph(tmp_path):
    from app.core import stack

    f = tmp_path / "t.c.ci"
    f.write_text(CI_SAMPLE)
    g = stack.CallGraph()
    g.load([f])
    w = g.worst("task_entry")
    # task_entry 32 + mid 96 + max(leaf 144, snprintf 估计 1500) = 1628
    assert w["bytes"] == 32 + 96 + stack.LIB_ESTIMATE["snprintf"]
    assert w["path"][0].startswith("task_entry") and "snprintf (估计)" in w["path"][-1]
    assert w["recursion"] == ["rec"] and w["indirect"] == ["task_entry"] and "snprintf" in w["unknown"]


def test_stack_scan_and_verdict(tmp_path, monkeypatch):
    from app.core import stack

    src = '#define STK (4 * 1024)\nvoid a(void*);\nvoid app_main(void){\n  xTaskCreatePinnedToCore(a, "worker", STK, NULL, 5, NULL, 1);\n  xTaskCreate(a, "big", 16384, NULL, 5, NULL);\n}\n'
    _mkproj(tmp_path, monkeypatch, files={"main/main.c": src, "sdkconfig": "CONFIG_ESP_MAIN_TASK_STACK_SIZE=4096\n"})
    tasks = stack.scan_tasks("demo")
    assert [(t["name"], t["stack"]) for t in tasks] == [("main", 4096), ("worker", 4096), ("big", 16384)]
    assert tasks[1]["line"] == 4
    t = {"stack": 2048, "need": 3000, "static": {"found": True}, "runtime_free": None, "runtime_used": None, "stack_expr": "2048"}
    assert stack._verdict(t)[0] == "danger" and t["recommend"] >= 3000
    t = {"stack": 16384, "need": 1200, "static": {"found": True}, "runtime_free": None, "runtime_used": None, "stack_expr": "16384"}
    assert stack._verdict(t)[0] == "big"


def test_partition_layout():
    from app.core import partitions as P

    rows = P.preset("ota")["rows"]
    info = P.layout(rows, 4)
    offs = {p["name"]: p["offset"] for p in info["parts"]}
    assert offs["nvs"] == 0x9000 and offs["ota_0"] == 0x10000 and offs["ota_1"] == 0x1A0000 and offs["ota_0"] % 0x10000 == 0
    assert not [i for i in info["issues"] if i["level"] == "error"]
    bad = P.layout([["nvs", "data", "nvs", "", "24K"], ["factory", "app", "factory", "0x10001", "1M"]], 2)
    assert any("对齐" in i["msg"] for i in bad["issues"])
    assert P.parse_size("3M") == 3 * 1048576 and P.parse_size("0x6000") == 0x6000


# ---------------------------------------------------------------- 档案管理协定 / 设备检视器
class FakeDevice:
    """模拟韧体 cf_fileshell 的行为 (与 C 程序相同的指令与回应格式)."""

    def __init__(self):
        import base64 as b64
        import json as js
        import threading
        import urllib.parse as up

        self.b64, self.js, self.up = b64, js, up
        self.files: dict[str, bytes] = {"/data/hello.txt": b"Hello ChipForge!\n"}
        self.shell = None
        self.threading = threading

    def write_line(self, line: str) -> bool:
        self.threading.Thread(target=self._handle, args=(line,), daemon=True).start()
        return True

    def _reply(self, rid, ok, payload):
        self.shell.handle_line(f"{rid} {'OK' if ok else 'ERR'} {self.js.dumps(payload) if ok else payload}")

    def _handle(self, line):
        _, rid, cmd, *args = line.split(" ")
        args = [self.up.unquote(a) if i < 2 else a for i, a in enumerate(args)]
        full = lambda p: p if p.startswith("/") else "/data/" + p  # noqa: E731
        if cmd == "info":
            return self._reply(rid, True, {"fs": "spiffs", "total": 100000, "used": sum(map(len, self.files.values()))})
        if cmd == "ls":
            return self._reply(rid, True, {"entries": [{"name": k.split("/")[-1], "size": len(v), "dir": False} for k, v in self.files.items()]})
        if cmd == "get":
            p, off, n = full(args[0]), int(args[1]), min(int(args[2]), 1536)
            if p not in self.files:
                return self._reply(rid, False, "No such file or directory")
            d = self.files[p]
            chunk = d[off : off + n]
            return self._reply(rid, True, {"size": len(d), "n": len(chunk), "eof": off + len(chunk) >= len(d), "data": self.b64.b64encode(chunk).decode()})
        if cmd == "put":
            p, off = full(args[0]), int(args[1])
            raw = self.b64.b64decode(args[2] if len(args) > 2 else "")
            self.files[p] = (b"" if off == 0 else self.files.get(p, b"")) + raw
            return self._reply(rid, True, {"written": len(raw)})
        if cmd == "rm":
            self.files.pop(full(args[0]), None)
            return self._reply(rid, True, {})
        if cmd == "mv":
            self.files[full(args[1])] = self.files.pop(full(args[0]))
            return self._reply(rid, True, {})
        self._reply(rid, False, "未知指令")


def test_fileshell_protocol():
    from app.core.fileshell import FileShell, FileShellError

    dev = FakeDevice()
    sh = FileShell(dev.write_line)
    dev.shell = sh
    assert sh.info()["fs"] == "spiffs"
    assert [e["name"] for e in sh.ls("/data")] == ["hello.txt"]
    assert sh.read("/data/hello.txt") == b"Hello ChipForge!\n"
    blob = bytes(range(256)) * 20  # 5 KB, 需要分多段
    seen = []
    sh.write("/data/my file.bin", blob, progress=lambda n, s: seen.append(n))
    assert dev.files["/data/my file.bin"] == blob and seen[-1] == len(blob) and len(seen) == 5
    assert sh.read("/data/my file.bin") == blob
    sh.mv("/data/my file.bin", "/data/b.bin")
    sh.rm("/data/hello.txt")
    assert sorted(dev.files) == ["/data/b.bin"]
    with pytest.raises(FileShellError):
        sh.read("/data/nope.txt")


def test_monitor_routes_cffs_lines():
    from app.core.fileshell import shell
    from app.core.serial_monitor import SerialMonitor

    got = []
    orig = shell.handle_line
    shell.handle_line = got.append
    try:
        m = SerialMonitor()
        text = "".join(m._filter_telemetry(c) for c in ["log A\r\nCF", 'FS 7 OK {"a":1}\r', "\nlog B\r\n"])
    finally:
        shell.handle_line = orig
    assert got == ['7 OK {"a":1}'] and "CFFS" not in text and "log A" in text and "log B" in text


def test_device_partition_parser():
    import struct

    from app.core import device

    def ent(label, t, st, off, size):
        return b"\xaa\x50" + struct.pack("<BBII", t, st, off, size) + label.encode().ljust(16, b"\0") + struct.pack("<I", 0)

    blob = ent("nvs", 1, 2, 0x9000, 0x6000) + ent("ota_0", 0, 0x10, 0x10000, 0x180000) + ent("storage", 1, 0x82, 0x310000, 0xF0000) + b"\xeb\xeb" + b"\xff" * 30
    parts = device.parse_partition_table(blob)
    assert [(p["label"], p["subtype"]) for p in parts] == [("nvs", "nvs"), ("ota_0", "ota_0"), ("storage", "spiffs")]
    assert device.register_map("esp32s3")[0]["addr"] == 0x60004004
    assert all("1_REG" not in r["name"] for r in device.register_map("esp32c3"))


def test_jtag_openocd_args():
    from app.core.jtag_debug import iface_notes, openocd_args

    assert openocd_args("esp32s3", "builtin") == ["-f", "board/esp32s3-builtin.cfg"]
    a = openocd_args("esp32", "ch347")
    assert a[:4] == ["-c", "adapter driver ch347", "-c", "transport select jtag"] and "target/esp32.cfg" in a
    assert openocd_args("esp32", "bridge") == ["-f", "board/esp32-bridge.cfg"]
    safe = openocd_args("esp32s3", "builtin", safe=True)
    assert safe[:4] == ["-c", "set ESP_RTOS none", "-c", "set ESP_FLASH_SIZE 0"] and safe[-1].startswith("adapter speed")
    import pytest

    with pytest.raises(ValueError):
        openocd_args("esp32", "builtin")
    assert iface_notes("esp32s3", "builtin") == []
    assert any("eFuse" in n for n in iface_notes("esp32s3", "ch347"))
    assert any("GPIO13" in n for n in iface_notes("esp32", "ch347"))


def test_gdbstub_helpers():
    from app.core.jtag_debug import gdb_serial_port, is_stop_packet

    assert gdb_serial_port("COM5") == "COM5" and gdb_serial_port("COM12") == "\\\\.\\COM12"
    pk = b"T05"
    assert is_stop_packet(b"log...$T05#%02x more" % (sum(pk) & 0xFF))
    assert not is_stop_packet(b"$T05#00")
    assert not is_stop_packet(b"price $T is #12")


def test_convert_classify():
    from app.core import convert

    items = [
        {"Name": "USB JTAG/serial debug unit", "DeviceID": "USB\\VID_303A&PID_1001&MI_00\\x", "ConfigManagerErrorCode": 0},
        {"Name": "CMSIS-DAP v2", "DeviceID": "USB\\VID_1234&PID_5678\\y", "ConfigManagerErrorCode": 0},
        {"Name": "TinyUSB", "DeviceID": "USB\\VID_303A&PID_4002\\z", "ConfigManagerErrorCode": 0},
        {"Name": "Bluetooth", "DeviceID": "USB\\VID_8087&PID_0033\\b", "ConfigManagerErrorCode": 0},
    ]
    kinds = [d["kind"] for d in convert.classify(items)]
    assert kinds == ["esp_usb_jtag", "dap", "esp_app"]
    assert convert._flash_label("8MB") == "8MB" and convert._flash_label("?") is None


def test_driver_status(monkeypatch):
    from app.core import drivers

    items = [
        {"Name": "USB 序列裝置", "DeviceID": "USB\\VID_303A&PID_1001&MI_00\\a", "Service": "usbser", "ConfigManagerErrorCode": 0},
        {"Name": "USB JTAG/serial debug unit", "DeviceID": "USB\\VID_303A&PID_1001&MI_02\\b", "Service": "", "ConfigManagerErrorCode": 28},
        {"Name": "USB-SERIAL CH340", "DeviceID": "USB\\VID_1A86&PID_7523\\c", "Service": "", "ConfigManagerErrorCode": 28},
    ]
    monkeypatch.setattr(drivers, "_usb_items", lambda: items)
    st = {c["id"]: c for c in drivers.status()["checks"]}
    assert st["esp-serial"]["ok"] and not st["esp-jtag"]["ok"] and st["esp-jtag"]["fix"]["kind"] == "espressif"
    assert st["wch-7523"]["fix"]["type"] == "link"
