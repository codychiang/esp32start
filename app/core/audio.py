"""音频调试: 解析板子送上来的 PCM 封包 (audio_dump 模板), 计算音量并录成 WAV.

封包格式 (little endian):
    'CFAU' | uint16 seq | uint16 nbytes | int16 PCM mono × (nbytes/2)
取样率由板子开机时印出的 'CFAU_RATE=16000' 告知, 默认 16000.
"""

from __future__ import annotations

import array
import base64
import math
import re
import struct
import threading
import time
import wave
from pathlib import Path

from .. import paths
from ..events import bus

MAGIC = b"CFAU"
HDR = struct.Struct("<4sHH")
RATE_RE = re.compile(rb"CFAU_RATE=(\d+)")
MAX_FRAME = 8192


class AudioStream:
    def __init__(self):
        self.enabled = False
        self.rate = 16000
        self._pending = array.array("h")
        self._last_emit = 0.0
        self._last_seq: int | None = None
        self.dropped = 0
        self.frames = 0
        self._rec: wave.Wave_write | None = None
        self._rec_path: Path | None = None
        self._rec_samples = 0
        self._lock = threading.Lock()

    # ---- 由 serial_monitor 调用 ----
    def split(self, buf: bytearray) -> bytes:
        """从 buf 取出所有完整音频封包, 回传剩下的文字资料 (保留不完整的封包在 buf)."""
        m = RATE_RE.search(buf)
        if m:
            self.rate = int(m.group(1))
        text = bytearray()
        while True:
            i = buf.find(MAGIC)
            if i < 0:
                # 保留可能是 MAGIC 开头的尾巴
                keep = 0
                for k in range(1, 4):
                    if buf.endswith(MAGIC[:k]):
                        keep = k
                text += buf[: len(buf) - keep]
                del buf[: len(buf) - keep]
                break
            text += buf[:i]
            del buf[:i]
            if len(buf) < HDR.size:
                break
            _magic, seq, n = HDR.unpack_from(buf)
            if n > MAX_FRAME or n % 2:
                text += buf[:4]  # 假的 MAGIC (例如文字 "CFAU_RATE="), 当作文字保留
                del buf[:4]
                continue
            if len(buf) < HDR.size + n:
                break
            pcm = bytes(buf[HDR.size : HDR.size + n])
            del buf[: HDR.size + n]
            self._on_frame(seq, pcm)
        return bytes(text)

    def _on_frame(self, seq: int, pcm: bytes) -> None:
        self.enabled = True
        self.frames += 1
        if self._last_seq is not None:
            gap = (seq - self._last_seq - 1) & 0xFFFF
            if 0 < gap < 1000:
                self.dropped += gap
        self._last_seq = seq
        samples = array.array("h")
        samples.frombytes(pcm)
        with self._lock:
            if self._rec:
                self._rec.writeframes(pcm)
                self._rec_samples += len(samples)
        self._pending.extend(samples)
        now = time.time()
        if now - self._last_emit >= 0.05:
            self._emit(now)

    def _emit(self, now: float) -> None:
        s = self._pending
        self._pending = array.array("h")
        self._last_emit = now
        if not s:
            return
        peak = max(abs(x) for x in s)
        rms = math.sqrt(sum(x * x for x in s) / len(s))
        db = 20 * math.log10(max(rms, 1) / 32768)
        # 最多送 2048 点给前端画波形 + FFT
        tail = s[-2048:]
        bus.emit(
            "audio.frame",
            {
                "rate": self.rate,
                "peak": peak,
                "rms": round(rms, 1),
                "db": round(db, 1),
                "clip": peak >= 32000,
                "pcm": base64.b64encode(tail.tobytes()).decode(),
                "dropped": self.dropped,
                "recording": self._rec is not None,
                "rec_seconds": round(self._rec_samples / self.rate, 1) if self._rec else 0,
            },
        )

    # ---- 录音 ----
    def start_record(self) -> str:
        with self._lock:
            if self._rec:
                return str(self._rec_path)
            d = paths.ROOT / "recordings"
            d.mkdir(exist_ok=True)
            self._rec_path = d / time.strftime("rec-%Y%m%d-%H%M%S.wav")
            w = wave.open(str(self._rec_path), "wb")
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(self.rate)
            self._rec = w
            self._rec_samples = 0
            return str(self._rec_path)

    def stop_record(self) -> dict | None:
        with self._lock:
            if not self._rec:
                return None
            self._rec.close()
            self._rec = None
            p = self._rec_path
            return {"path": str(p), "seconds": round(self._rec_samples / self.rate, 2)}

    def reset(self) -> None:
        self.stop_record()
        self._pending = array.array("h")
        self._last_seq = None
        self.dropped = 0
        self.frames = 0
        self.enabled = False


def list_recordings() -> list[dict]:
    d = paths.ROOT / "recordings"
    if not d.exists():
        return []
    out = []
    for f in sorted(d.glob("*.wav"), reverse=True):
        try:
            with wave.open(str(f)) as w:
                secs = w.getnframes() / w.getframerate()
        except (wave.Error, OSError):
            secs = 0
        out.append({"name": f.name, "path": str(f), "seconds": round(secs, 1), "size": f.stat().st_size})
    return out


def read_wav_b64(name: str) -> dict:
    f = (paths.ROOT / "recordings" / Path(name).name)
    data = f.read_bytes()
    return {"name": f.name, "b64": base64.b64encode(data).decode()}
