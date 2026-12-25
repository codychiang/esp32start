"""网络测试工具: 内建 MQTT 测试服务器、TCP/UDP 收发、HTTP 请求测试. 只用标准函式库.

MQTT 服务器支援 3.1 / 3.1.1 (ESP-IDF esp-mqtt 默认)：CONNECT / PUBLISH (QoS 0/1/2) / SUBSCRIBE /
UNSUBSCRIBE / PING / DISCONNECT、保留讯息、遗嘱讯息；转发给订阅者一律用 QoS 0。
"""

from __future__ import annotations

import socket
import socketserver
import struct
import threading
import time
import urllib.error
import urllib.request

import psutil

from ..events import bus


def local_ips() -> list[dict]:
    out = []
    for name, addrs in psutil.net_if_addrs().items():
        for a in addrs:
            if a.family == socket.AF_INET and not a.address.startswith(("127.", "169.254.")):
                out.append({"iface": name, "ip": a.address})
    return out


def _payload_view(b: bytes) -> dict:
    try:
        text = b.decode("utf-8")
        printable = all(c.isprintable() or c in "\r\n\t" for c in text)
    except UnicodeDecodeError:
        text, printable = "", False
    return {"text": text if printable else None, "hex": b[:512].hex(" "), "size": len(b)}


# ================================================================ MQTT
def topic_match(flt: str, topic: str) -> bool:
    f, t = flt.split("/"), topic.split("/")
    for i, part in enumerate(f):
        if part == "#":
            return not (i == 0 and topic.startswith("$"))
        if i >= len(t):
            return False
        if part == "+":
            if i == 0 and t[0].startswith("$"):
                return False
            continue
        if part != t[i]:
            return False
    return len(f) == len(t)


def _enc_str(s: str) -> bytes:
    b = s.encode("utf-8")
    return struct.pack(">H", len(b)) + b


def _enc_len(n: int) -> bytes:
    out = bytearray()
    while True:
        d, n = n % 128, n // 128
        out.append(d | (0x80 if n else 0))
        if not n:
            return bytes(out)


def _packet(ptype: int, flags: int, body: bytes) -> bytes:
    return bytes([(ptype << 4) | flags]) + _enc_len(len(body)) + body


class _Client:
    def __init__(self, broker: MiniBroker, sock: socket.socket, addr):
        self.broker, self.sock, self.addr = broker, sock, addr
        self.client_id = "?"
        self.subs: dict[str, int] = {}
        self.will: tuple[str, bytes, bool] | None = None
        self.connected_at = time.time()
        self.lock = threading.Lock()
        self.mid = 0

    def send(self, data: bytes) -> None:
        with self.lock:
            try:
                self.sock.sendall(data)
            except OSError:
                pass

    def deliver(self, topic: str, payload: bytes, retain: bool = False) -> None:
        self.send(_packet(3, 0x01 if retain else 0, _enc_str(topic) + payload))

    def _read_exact(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError
            buf += chunk
        return buf

    def read_packet(self) -> tuple[int, int, bytes]:
        h = self._read_exact(1)[0]
        mult, length = 1, 0
        for _ in range(4):
            d = self._read_exact(1)[0]
            length += (d & 0x7F) * mult
            if not d & 0x80:
                break
            mult *= 128
        if length > 4 * 1024 * 1024:
            raise ConnectionError("packet too large")
        return h >> 4, h & 0x0F, self._read_exact(length) if length else b""

    def serve(self) -> None:
        clean = False
        try:
            ptype, _f, body = self.read_packet()
            if ptype != 1:
                return
            self._on_connect(body)
            while True:
                ptype, flags, body = self.read_packet()
                if ptype == 3:
                    self._on_publish(flags, body)
                elif ptype == 6:  # PUBREL → PUBCOMP
                    self.send(_packet(7, 0, body[:2]))
                elif ptype == 8:
                    self._on_subscribe(body)
                elif ptype == 10:
                    self._on_unsubscribe(body)
                elif ptype == 12:
                    self.send(_packet(13, 0, b""))
                elif ptype == 14:
                    clean = True
                    return
        except (ConnectionError, OSError, struct.error, IndexError, UnicodeDecodeError):
            pass
        finally:
            self.broker._remove(self, clean)

    def _on_connect(self, b: bytes) -> None:
        n = struct.unpack(">H", b[:2])[0]
        proto = b[2 : 2 + n].decode()
        i = 2 + n
        level, cflags = b[i], b[i + 1]
        i += 4  # level, flags, keepalive
        cl = struct.unpack(">H", b[i : i + 2])[0]
        self.client_id = b[i + 2 : i + 2 + cl].decode() or f"anon-{self.addr[1]}"
        i += 2 + cl
        if cflags & 0x04:
            tl = struct.unpack(">H", b[i : i + 2])[0]
            wt = b[i + 2 : i + 2 + tl].decode()
            i += 2 + tl
            pl = struct.unpack(">H", b[i : i + 2])[0]
            wp = b[i + 2 : i + 2 + pl]
            i += 2 + pl
            self.will = (wt, wp, bool(cflags & 0x20))
        ok = proto in ("MQTT", "MQIsdp") and level in (3, 4)
        self.send(_packet(2, 0, bytes([0, 0 if ok else 1])))
        if not ok:
            raise ConnectionError("unsupported protocol")
        self.broker._added(self, level)

    def _on_publish(self, flags: int, b: bytes) -> None:
        qos, retain = (flags >> 1) & 3, bool(flags & 1)
        tl = struct.unpack(">H", b[:2])[0]
        topic = b[2 : 2 + tl].decode()
        i = 2 + tl
        if qos:
            pid = b[i : i + 2]
            i += 2
            self.send(_packet(4 if qos == 1 else 5, 0, pid))
        self.broker.publish(topic, b[i:], retain, qos=qos, source=self.client_id)

    def _on_subscribe(self, b: bytes) -> None:
        pid, i, granted, new = b[:2], 2, [], []
        while i < len(b):
            tl = struct.unpack(">H", b[i : i + 2])[0]
            flt = b[i + 2 : i + 2 + tl].decode()
            i += 2 + tl + 1
            self.subs[flt] = 0
            granted.append(0)
            new.append(flt)
        self.send(_packet(9, 0, pid + bytes(granted)))
        self.broker._subs_changed(self, new)

    def _on_unsubscribe(self, b: bytes) -> None:
        pid, i = b[:2], 2
        while i < len(b):
            tl = struct.unpack(">H", b[i : i + 2])[0]
            self.subs.pop(b[i + 2 : i + 2 + tl].decode(), None)
            i += 2 + tl
        self.send(_packet(11, 0, pid))
        self.broker._subs_changed(self, [])


class MiniBroker:
    def __init__(self):
        self.server: socketserver.ThreadingTCPServer | None = None
        self.clients: list[_Client] = []
        self.retained: dict[str, bytes] = {}
        self.port = 1883
        self.count = 0
        self._lock = threading.Lock()

    @property
    def running(self) -> bool:
        return self.server is not None

    def start(self, port: int = 1883) -> dict:
        if self.server:
            return {"ok": True, "port": self.port}
        broker = self

        class H(socketserver.BaseRequestHandler):
            def handle(self):
                self.request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                _Client(broker, self.request, self.client_address).serve()

        class S(socketserver.ThreadingTCPServer):
            daemon_threads = True
            allow_reuse_address = True

        try:
            self.server = S(("0.0.0.0", int(port)), H)
        except OSError as e:
            return {"ok": False, "error": f"无法监听连接埠 {port}：{e} (可能已被其他程序使用)"}
        self.port = int(port)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self._emit_clients()
        return {"ok": True, "port": self.port}

    def stop(self) -> None:
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
        for c in list(self.clients):
            try:
                c.sock.close()
            except OSError:
                pass
        self.clients = []
        self._emit_clients()

    def publish(self, topic: str, payload: bytes, retain: bool = False, qos: int = 0, source: str = "ChipForge") -> int:
        if retain:
            if payload:
                self.retained[topic] = payload
            else:
                self.retained.pop(topic, None)
        n = 0
        with self._lock:
            targets = list(self.clients)
        for c in targets:
            if any(topic_match(f, topic) for f in c.subs):
                c.deliver(topic, payload)
                n += 1
        self.count += 1
        bus.emit("mqtt.msg", {"t": time.time(), "topic": topic, "from": source, "qos": qos, "retain": retain, "to": n, **_payload_view(payload)})
        return n

    def _added(self, c: _Client, level: int) -> None:
        with self._lock:
            for old in [x for x in self.clients if x.client_id == c.client_id]:  # 同 ID 重连: 踢掉旧的
                self.clients.remove(old)
                try:
                    old.sock.close()
                except OSError:
                    pass
            self.clients.append(c)
        bus.emit("mqtt.log", {"t": time.time(), "text": f"{c.client_id} 已连线 ({c.addr[0]}, MQTT {'3.1.1' if level == 4 else '3.1'})"})
        self._emit_clients()

    def _remove(self, c: _Client, clean: bool) -> None:
        with self._lock:
            if c not in self.clients:
                return
            self.clients.remove(c)
        try:
            c.sock.close()
        except OSError:
            pass
        bus.emit("mqtt.log", {"t": time.time(), "text": f"{c.client_id} 离线{'' if clean else ' (未正常断线)'}"})
        if not clean and c.will:
            self.publish(c.will[0], c.will[1], c.will[2], source=f"{c.client_id} (遗嘱)")
        self._emit_clients()

    def _subs_changed(self, c: _Client, new: list[str]) -> None:
        for flt in new:
            for t, p in self.retained.items():
                if topic_match(flt, t):
                    c.deliver(t, p, retain=True)
        self._emit_clients()

    def status(self) -> dict:
        return {"running": self.running, "port": self.port, "count": self.count, "ips": local_ips(),
                "clients": [{"id": c.client_id, "addr": f"{c.addr[0]}:{c.addr[1]}", "since": c.connected_at, "subs": list(c.subs)} for c in self.clients],
                "retained": sorted(self.retained)}

    def _emit_clients(self) -> None:
        bus.emit("mqtt.status", self.status())


broker = MiniBroker()


# ================================================================ TCP / UDP
class SocketConsole:
    def __init__(self):
        self.mode: str | None = None
        self.sock: socket.socket | None = None
        self.server: socket.socket | None = None
        self.peers: list[socket.socket] = []
        self.udp_peer: tuple[str, int] | None = None
        self._stop = threading.Event()

    def _rx(self, data: bytes, src: str) -> None:
        bus.emit("net.rx", {"t": time.time(), "dir": "rx", "src": src, **_payload_view(data)})

    def _log(self, text: str) -> None:
        bus.emit("net.rx", {"t": time.time(), "dir": "sys", "src": "", "text": text, "hex": "", "size": 0})

    def open(self, mode: str, host: str, port: int, local_port: int | None = None) -> dict:
        self.close()
        self._stop.clear()
        self.mode = mode
        try:
            if mode == "tcp-client":
                s = socket.create_connection((host, int(port)), timeout=5)
                s.settimeout(None)
                self.sock = s
                self.peers = [s]
                threading.Thread(target=self._recv_loop, args=(s, f"{host}:{port}"), daemon=True).start()
                self._log(f"已连线 {host}:{port}")
            elif mode == "tcp-server":
                srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                srv.bind(("0.0.0.0", int(port)))
                srv.listen(5)
                self.server = srv
                threading.Thread(target=self._accept_loop, daemon=True).start()
                self._log(f"TCP 服务器监听 0.0.0.0:{port}，等待板子连线…")
            elif mode == "udp":
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                s.bind(("0.0.0.0", int(local_port or 0)))
                self.sock = s
                self.udp_peer = (host, int(port)) if host else None
                threading.Thread(target=self._udp_loop, daemon=True).start()
                self._log(f"UDP 已开启，本机连接埠 {s.getsockname()[1]}" + (f"，送往 {host}:{port}" if host else ""))
            else:
                return {"ok": False, "error": "未知模式"}
        except OSError as e:
            self.close()
            return {"ok": False, "error": str(e)}
        return {"ok": True}

    def _recv_loop(self, s: socket.socket, src: str) -> None:
        while not self._stop.is_set():
            try:
                data = s.recv(65536)
            except OSError:
                break
            if not data:
                break
            self._rx(data, src)
        if s in self.peers:
            self.peers.remove(s)
        if not self._stop.is_set():
            self._log(f"{src} 已断线")
            bus.emit("net.state", self.status())

    def _accept_loop(self) -> None:
        while not self._stop.is_set() and self.server:
            try:
                c, addr = self.server.accept()
            except OSError:
                break
            self.peers.append(c)
            self._log(f"{addr[0]}:{addr[1]} 已连入")
            bus.emit("net.state", self.status())
            threading.Thread(target=self._recv_loop, args=(c, f"{addr[0]}:{addr[1]}"), daemon=True).start()

    def _udp_loop(self) -> None:
        while not self._stop.is_set() and self.sock:
            try:
                data, addr = self.sock.recvfrom(65536)
            except OSError:
                break
            if not self.udp_peer:
                self.udp_peer = addr
            self._rx(data, f"{addr[0]}:{addr[1]}")

    def send(self, data: bytes) -> dict:
        try:
            if self.mode == "udp" and self.sock:
                if not self.udp_peer:
                    return {"ok": False, "error": "还不知道要送给谁：请填目标位址，或等板子先送来一个封包"}
                self.sock.sendto(data, self.udp_peer)
            elif self.peers:
                for p in list(self.peers):
                    p.sendall(data)
            else:
                return {"ok": False, "error": "没有连线"}
        except OSError as e:
            return {"ok": False, "error": str(e)}
        bus.emit("net.rx", {"t": time.time(), "dir": "tx", "src": "", **_payload_view(data)})
        return {"ok": True}

    def close(self) -> None:
        self._stop.set()
        for s in [self.sock, self.server, *self.peers]:
            if s:
                try:
                    s.close()
                except OSError:
                    pass
        self.sock = self.server = None
        self.peers = []
        self.udp_peer = None
        self.mode = None

    def status(self) -> dict:
        return {"mode": self.mode, "peers": len(self.peers), "open": self.mode is not None}


console = SocketConsole()


# ================================================================ HTTP
def http_request(method: str, url: str, headers: dict | None = None, body: str = "", timeout: float = 10) -> dict:
    if not url.startswith(("http://", "https://")):
        url = "http://" + url
    data = body.encode("utf-8") if body and method in ("POST", "PUT", "PATCH") else None
    req = urllib.request.Request(url, data=data, method=method, headers={"User-Agent": "ChipForge", **(headers or {})})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(512 * 1024)
            status, reason, hdrs = r.status, r.reason, dict(r.headers)
    except urllib.error.HTTPError as e:
        raw = e.read(512 * 1024)
        status, reason, hdrs = e.code, e.reason, dict(e.headers)
    except (urllib.error.URLError, OSError, ValueError) as e:
        return {"ok": False, "error": str(getattr(e, "reason", e)), "ms": round((time.time() - t0) * 1000)}
    return {"ok": True, "status": status, "reason": reason, "headers": hdrs, "ms": round((time.time() - t0) * 1000), **_payload_view(raw)}
