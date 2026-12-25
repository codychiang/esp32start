from app.core.health import Health

SAMPLE = """ESP-ROM:esp32s3-20210327
rst:0x1 (POWERON),boot:0x8 (SPI_FAST_FLASH_BOOT)
\x1b[0;32mI (312) main_task: Calling app_main()\x1b[0m
I (400) wifi:connected with MyAP, aid = 1, channel 6
I (1200) esp_netif_handlers: sta ip: 192.168.1.50, mask: 255.255.255.0, gw: 192.168.1.1
\x1b[0;31mE (2000) sensor: read failed\x1b[0m
E (2001) sensor: read failed
W (2100) app: low memory
Guru Meditation Error: Core  0 panic'ed (LoadProhibited). Exception was unhandled.
rst:0xc (RTC_SW_CPU_RST),boot:0x8 (SPI_FAST_FLASH_BOOT)
rst:0xc (RTC_SW_CPU_RST),boot:0x8 (SPI_FAST_FLASH_BOOT)
rst:0xc (RTC_SW_CPU_RST),boot:0x8 (SPI_FAST_FLASH_BOOT)
rst:0xf (BROWN_OUT_RST),boot:0x8 (SPI_FAST_FLASH_BOOT)
E (10) task_wdt: Task watchdog got triggered. The following tasks did not reset the watchdog in time:
"""


def test_health_feed(monkeypatch, tmp_path):
    from app import paths
    from app.config import config

    monkeypatch.setattr(paths, "ROOT", tmp_path)
    monkeypatch.setattr(config, "get", lambda k, d=None: [{"name": "温度", "pattern": "low memory", "actions": ["toast"], "enabled": True}] if k == "monitor.triggers" else d)
    h = Health()
    for line in SAMPLE.splitlines():
        h.feed(line)
    st = h.stats()
    c = st["counts"]
    assert c["crash"] == 1 and c["bootloop"] == 1 and c["brownout"] == 1 and c["wdt"] == 1
    assert c["wifi_up"] == 1 and c["wifi_ip"] == 1 and c["trigger"] == 1
    assert st["levels"]["E"] == 3 and st["levels"]["W"] == 1
    assert st["tags"][0]["tag"] in ("sensor", "task_wdt") and any(t["tag"] == "sensor" and t["E"] == 2 for t in st["tags"])
    assert h.tag_lines("sensor") == ["E (2000) sensor: read failed", "E (2001) sensor: read failed"]
    ip = [e for e in h.events if e["kind"] == "wifi_ip"][0]
    assert ip["detail"] == "192.168.1.50"
    f = h.report()
    assert f.exists() and "有异常" in f.read_text("utf-8")


def test_livewatch_decode():
    import struct

    from app.core.livewatch import decode_value, parse_type

    t = parse_type("enum {A = 5, B, C = 10}", 4)
    assert decode_value(t, struct.pack("<i", 6))[0] == "B (6)"
    assert decode_value(parse_type("volatile float", 4), struct.pack("<f", 2.5)) == ("2.5", 2.5)
    assert decode_value(parse_type("char [8]", 8), b"hi\0zzzzz")[0] == '"hi"'
    assert decode_value(parse_type("_Bool [2]", 2), b"\x01\x00")[0] == "[true, false]"
    assert parse_type("struct {\n    int a;", 4)["kind"] == "raw"
    assert decode_value(parse_type("int *", 4), struct.pack("<I", 0x3FC80000))[0] == "0x3fc80000"


def test_livewatch_encode():
    import struct

    import pytest

    from app.core.livewatch import encode_value, parse_type

    assert encode_value(parse_type("int", 4), "-5") == struct.pack("<i", -5)
    assert encode_value(parse_type("unsigned char", 1), "0x1f") == b"\x1f"
    assert encode_value(parse_type("float", 4), "1.5") == struct.pack("<f", 1.5)
    assert encode_value(parse_type("_Bool", 1), "true") == b"\x01"
    assert encode_value(parse_type("enum {A = 5, B, C = 10}", 4), "C") == struct.pack("<i", 10)
    assert encode_value(parse_type("char [8]", 8), "hi") == b"hi\0"
    with pytest.raises(ValueError):
        encode_value(parse_type("unsigned char", 1), "300")
    with pytest.raises(ValueError):
        encode_value(parse_type("char [4]", 4), "toolong")
