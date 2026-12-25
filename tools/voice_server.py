"""ChipForge 语音伺服器 (搭配 ai_voice_client 模板).

执行:
    .venv\\Scripts\\python.exe tools\\voice_server.py            (默认 0.0.0.0:8765)
    .venv\\Scripts\\python.exe tools\\voice_server.py --port 9000

默认是「回音测试」: 把你说的话原封不动 (稍微调高音调) 播回去, 不需要任何金钥,
用来确认麦克风 → 网路 → 喇叭整条链路都正常.

要变成真正的 AI 助手, 只要改写下面三个函数:
    speech_to_text(pcm)  → 文字       (语音辨识 STT)
    think(text)          → 回覆文字   (大型语言模型)
    text_to_speech(text) → pcm        (语音合成 TTS, 16 kHz 16-bit mono)
可以接任何你选择的云端服务或本机模型.

每次对话的录音都会存在 recordings\\voice-*.wav, 方便除错.
"""

from __future__ import annotations

import argparse
import array
import asyncio
import json
import socket
import time
import wave
from pathlib import Path

import websockets

RATE = 16000
ROOT = Path(__file__).resolve().parent.parent
REC_DIR = ROOT / "recordings"


# ============================================================ 在这里接上你的 AI 服务
def speech_to_text(pcm: bytes) -> str:
    """语音辨识. 回传辨识出的文字. 默认不辨识."""
    seconds = len(pcm) / 2 / RATE
    return f"(回音测试，收到 {seconds:.1f} 秒语音)"


def think(text: str) -> str:
    """大型语言模型. 输入使用者的话, 回传助手的回覆."""
    return "这是回音测试，我会把你刚才说的话播回去。"


def text_to_speech(text: str, user_pcm: bytes) -> bytes:
    """语音合成. 回传 16 kHz 16-bit mono PCM. 默认把使用者的声音调高音调播回去."""
    s = array.array("h")
    s.frombytes(user_pcm)
    out = array.array("h", (s[int(i * 1.25)] for i in range(int(len(s) / 1.25))))
    return out.tobytes()


# ============================================================ 伺服器
def save_wav(pcm: bytes) -> Path:
    REC_DIR.mkdir(exist_ok=True)
    f = REC_DIR / time.strftime("voice-%Y%m%d-%H%M%S.wav")
    with wave.open(str(f), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm)
    return f


async def handle(ws):
    peer = ws.remote_address[0] if ws.remote_address else "?"
    print(f"[+] 装置连线 {peer}")
    buf = bytearray()
    recording = False
    try:
        async for msg in ws:
            if isinstance(msg, bytes):
                if recording:
                    buf.extend(msg)
                continue
            try:
                cmd = json.loads(msg)
            except ValueError:
                continue
            if cmd.get("type") == "start":
                buf.clear()
                recording = True
            elif cmd.get("type") == "stop":
                recording = False
                pcm = bytes(buf)
                wav = save_wav(pcm)
                print(f"    收到 {len(pcm) / 2 / RATE:.1f}s 语音 → {wav.name}")
                t0 = time.time()
                user_text = await asyncio.to_thread(speech_to_text, pcm)
                await ws.send(json.dumps({"type": "text", "role": "user", "text": user_text}, ensure_ascii=False))
                reply = await asyncio.to_thread(think, user_text)
                await ws.send(json.dumps({"type": "text", "role": "assistant", "text": reply}, ensure_ascii=False))
                audio = await asyncio.to_thread(text_to_speech, reply, pcm)
                for i in range(0, len(audio), 4096):  # 分段传送, 让装置边收边播
                    await ws.send(audio[i : i + 4096])
                    await asyncio.sleep(4096 / 2 / RATE * 0.8)
                await ws.send(json.dumps({"type": "tts_end"}))
                print(f"    使用者: {user_text}\n    助手  : {reply}  ({time.time() - t0:.1f}s)")
    except websockets.ConnectionClosed:
        pass
    print(f"[-] 装置离线 {peer}")


def local_ips() -> list[str]:
    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    return sorted(ip for ip in ips if not ip.startswith("127."))


async def main() -> None:
    ap = argparse.ArgumentParser(description="ChipForge 语音伺服器")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    async with websockets.serve(handle, a.host, a.port, max_size=8 * 1024 * 1024):
        print("ChipForge 语音伺服器已启动")
        for ip in local_ips():
            print(f"  在 menuconfig 填入: ws://{ip}:{a.port}/voice")
        print("  (Windows 防火墙询问时请允许「私人网路」)  Ctrl+C 结束\n")
        await asyncio.Future()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
