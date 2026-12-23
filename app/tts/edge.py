"""Bepul dvigatel: Microsoft Edge "Read Aloud" o'zbekcha neyron ovozlari (Madina, Sardor).

Haqiqiy emotsiya yo'q - emotsiyalar tezlik/ohang/balandlik va oddiy effektlar bilan taqlid qilinadi.
"""
from __future__ import annotations

import io

import aiohttp

from ..emotions import EMOTIONS, EVENTS, Segment
from .base import AudioChunk, SynthOptions, TTSEngine, TTSError, Voice

VOICES = {
    "madina": ("uz-UZ-MadinaNeural", "Madina", "ayol"),
    "sardor": ("uz-UZ-SardorNeural", "Sardor", "erkak"),
}


def _pct(v: int) -> str:
    return f"{'+' if v >= 0 else ''}{int(v)}%"


def _hz(v: int) -> str:
    return f"{'+' if v >= 0 else ''}{int(v)}Hz"


class EdgeEngine(TTSEngine):
    name = "edge"
    label = "Bepul (Edge: Madina, Sardor)"
    emotion_support = "imitation"
    description = "Kalit kerak emas. Ravon o'zbekcha, lekin emotsiyalar faqat taqlid (tezlik/ohang)."

    def owns(self, voice: str) -> bool:
        return voice in VOICES

    async def voices(self) -> list[Voice]:
        return [Voice(k, v[1], v[2]) for k, v in VOICES.items()]

    async def synth_segment(self, seg: Segment, voice: str, opts: SynthOptions) -> AudioChunk | None:
        import edge_tts

        text, emotion, fx = seg.text, seg.emotion, None
        if seg.kind == "event":
            text = EVENTS.get(seg.text, {}).get("edge_text", "")
            emotion = emotion or "xursand"
        elif seg.kind == "raw":
            return None
        if not text.strip():
            return None
        rate, pitch, vol = 0, 0, 0
        if emotion in EMOTIONS:
            rate, pitch, vol = EMOTIONS[emotion]["edge"]
            fx = EMOTIONS[emotion].get("fx")
        if seg.kind == "event":
            rate, pitch = rate + 20, pitch + 15
        rate += int(round((opts.speed - 1.0) * 100))
        rate, pitch, vol = max(-50, min(rate, 100)), max(-40, min(pitch, 40)), max(-90, min(vol, 100))
        voice_id = VOICES.get(voice, VOICES["madina"])[0]
        comm = edge_tts.Communicate(text, voice_id, rate=_pct(rate), pitch=_hz(pitch), volume=_pct(vol))
        buf = io.BytesIO()
        try:
            async for chunk in comm.stream():
                if chunk["type"] == "audio":
                    buf.write(chunk["data"])
        except aiohttp.ClientConnectorError as e:
            raise TTSError("Edge ovoz serveriga ulanib bo'lmadi (speech.platform.bing.com). "
                           "Internet ulanishini yoki tarmoq cheklovlarini tekshiring.") from e
        except Exception as e:  # boshqa tarmoq xatolari
            raise TTSError(f"Edge ovoz serveri xatosi: {e}") from e
        if not buf.getvalue():
            raise TTSError("Edge bo'sh audio qaytardi")
        return AudioChunk(buf.getvalue(), "mp3", fx)
