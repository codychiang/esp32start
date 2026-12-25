import socket
import struct
import time

from app.core import nettools
from app.core.nettools import MiniBroker, _enc_len, _enc_str, topic_match


def test_topic_match():
    assert topic_match("a/+/c", "a/b/c") and topic_match("a/#", "a/b/c") and topic_match("#", "x")
    assert not topic_match("a/+", "a/b/c") and not topic_match("#", "$SYS/x") and not topic_match("a/b", "a")


def _pkt(t, flags, body):
    return bytes([(t << 4) | flags]) + _enc_len(len(body)) + body


def _connect(port, cid, will=None):
    s = socket.create_connection(("127.0.0.1", port), timeout=3)
    flags = 0x02
    payload = _enc_str(cid)
    if will:
        flags |= 0x04
        payload += _enc_str(will[0]) + _enc_str(will[1])
    s.sendall(_pkt(1, 0, _enc_str("MQTT") + bytes([4, flags]) + struct.pack(">H", 60) + payload))
    assert s.recv(4) == b"\x20\x02\x00\x00"
    return s


def _read(s):
    h = s.recv(1)[0]
    n = s.recv(1)[0]
    body = b""
    while len(body) < n:
        body += s.recv(n - len(body))
    return h >> 4, body


def test_broker_roundtrip(monkeypatch):
    monkeypatch.setattr(nettools.bus, "emit", lambda *a, **k: None)
    b = MiniBroker()
    with socket.socket() as tmp:
        tmp.bind(("127.0.0.1", 0))
        port = tmp.getsockname()[1]
    assert b.start(port)["ok"]
    try:
        sub = _connect(port, "sub")
        pub = _connect(port, "pub", will=("dev/status", "offline"))
        # 保留讯息先发, 订阅后应立刻收到
        pub.sendall(_pkt(3, 0x01, _enc_str("dev/cfg") + b"v1"))
        time.sleep(0.2)
        sub.sendall(_pkt(8, 0x02, b"\x00\x01" + _enc_str("dev/#") + b"\x01"))
        assert _read(sub) == (9, b"\x00\x01\x00")
        t, body = _read(sub)
        assert t == 3 and body == _enc_str("dev/cfg") + b"v1"
        # QoS1 发布: 发布者收到 PUBACK, 订阅者收到 QoS0
        pub.sendall(_pkt(3, 0x02, _enc_str("dev/temp") + b"\x00\x07" + b"23.5"))
        assert _read(pub) == (4, b"\x00\x07")
        assert _read(sub) == (3, _enc_str("dev/temp") + b"23.5")
        # PING
        sub.sendall(b"\xc0\x00")
        assert _read(sub) == (13, b"")
        # 发布者异常断线 → 遗嘱
        pub.close()
        assert _read(sub) == (3, _enc_str("dev/status") + b"offline")
        assert len(b.status()["clients"]) == 1
        sub.close()
    finally:
        b.stop()
