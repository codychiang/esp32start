# 云端 AI 语音助手

> 按住说话 → 云端理解 → 语音回答。打造你自己的 AI 语音装置。

[[template:ai_voice_client]]

## 架构

ESP32 算力有限，跑不动大型语言模型。所以把「听懂」和「思考」交给电脑或云端：

```text
┌─────────── ESP32-S3 ───────────┐        ┌──────── 伺服器 (电脑/云端) ────────┐
│ 麦克风 → PCM 16kHz ─── WebSocket ──▶ 语音辨识 (STT) → 文字              │
│                                 │        │          ↓                           │
│ 喇叭 ◀── 播放缓冲 ◀── WebSocket ◀── 语音合成 (TTS) ← 大型语言模型 (LLM)  │
└─────────────────────────────────┘        └──────────────────────────────────────┘
```

## 步骤 1：启动语音伺服器

ChipForge 附带一个测试用伺服器 (默认是**回音测试**，不需要任何金钥)。在 ChipForge 资料夹开终端：

```bat
.venv\Scripts\python.exe tools\voice_server.py
```

会显示：

```text
ChipForge 语音伺服器已启动
  在 menuconfig 填入: ws://192.168.1.10:8765/voice
```

Windows 防火墙询问时选「允许私人网路」。

## 步骤 2：设定并烧录装置

1. 建立 **AI 语音助手客户端** 项目。
2. menuconfig → `ChipForge AI Voice`：填 Wi-Fi 与上面显示的伺服器位址。
3. F5 编译烧录。
4. **按住 BOOT 键说话**，放开后会听到自己的声音 (音调稍高) 被播回来 🎉

## 通讯协定

| 方向 | 类型 | 内容 |
|---|---|---|
| 装置 → 伺服器 | 文字 | `{"type":"start","rate":16000}` |
| 装置 → 伺服器 | 二进位 | PCM16 单声道，每包 20 ms |
| 装置 → 伺服器 | 文字 | `{"type":"stop"}` |
| 伺服器 → 装置 | 文字 | `{"type":"text","role":"assistant","text":"…"}` |
| 伺服器 → 装置 | 二进位 | 要播放的 PCM16 16 kHz |
| 伺服器 → 装置 | 文字 | `{"type":"tts_end"}` |

## 步骤 3：接上真正的 AI

打开 `tools\voice_server.py`，改写三个函数即可：

```python
def speech_to_text(pcm: bytes) -> str:
    """语音辨识: 16 kHz 16-bit PCM → 文字"""

def think(text: str) -> str:
    """大型语言模型: 使用者的话 → 助手的回覆"""

def text_to_speech(text: str, user_pcm: bytes) -> bytes:
    """语音合成: 文字 → 16 kHz 16-bit mono PCM"""
```

可以接你选择的任何云端 API 或本机模型 (例如本机 Whisper 做 STT)。每次对话的录音都会存在 `recordings\` 方便除错。

!!! warning "金钥安全"
    API 金钥放在伺服器端 (电脑) 就好，**不要写进 ESP32 固件**——固件可以被读出来。

## 进阶方向

- **结合唤醒词**：把上一课的 WakeNet 加进来，说唤醒词后自动开始录音，放开按键改成 VAD 侦测说完。
- **Opus 压缩**：PCM 每秒 32 KB，改用 Opus 编码可降到 2~4 KB/s，适合 4G 或不稳的网路。
- **串流回覆**：TTS 边产生边传送，降低等待时间。
- **打断**：播放中再按按键，送出新的 start 并清空播放缓冲。
