"""ElevenLabs v3: o'zbek tilini qo'llaydi, audio-teglar ([whispers], [shouts], [laughs]...) va ovoz klonlash."""
from __future__ import annotations

import time

import aiohttp

from ..config import settings
from ..emotions import EMOTIONS, EVENTS, Segment
from .base import AudioChunk, SynthOptions, TTSEngine, TTSError, Voice, chunk_text, http

API = "https://api.elevenlabs.io/v1"
# Kalit bo'lsa ham akkaunt ovozlari olinmasa ishlatiladigan tayyor ovozlar
FALLBACK_VOICES = [
    Voice("EXAVITQu4vr4xnSDxMaL", "Sarah", "ayol", "tayyor ovoz"),
    Voice("21m00Tcm4TlvDq8ikWAM", "Rachel", "ayol", "tayyor ovoz"),
    Voice("pNInz6obpgDQGcFmaJgB", "Adam", "erkak", "tayyor ovoz"),
    Voice("ErXwobaYiN019PkySvjV", "Antoni", "erkak", "tayyor ovoz"),
]


class ElevenLabsEngine(TTSEngine):
    name = "elevenlabs"
    label = "ElevenLabs v3 (emotsiya + klon)"
    emotion_support = "full"
    cloning = True
    needs_key = "ELEVENLABS_API_KEY"
    description = "Eng ifodali: pichirlash, baqirish, kulgi. O'z ovozingizni klonlash mumkin."

    _cache: tuple[float, list[Voice]] | None = None

    def available(self) -> bool:
        return bool(settings.ELEVENLABS_API_KEY)

    def _headers(self) -> dict:
        return {"xi-api-key": settings.ELEVENLABS_API_KEY}

    async def voices(self) -> list[Voice]:
        if not self.available():
            return FALLBACK_VOICES
        if self._cache and time.time() - self._cache[0] < 300:
            return self._cache[1]
        try:
            sess = await http()
            async with sess.get(f"{API}/voices", headers=self._headers()) as r:
                data = await r.json(content_type=None)
            voices = []
            for v in data.get("voices", []):
                labels = v.get("labels") or {}
                gender = {"female": "ayol", "male": "erkak"}.get(labels.get("gender", ""), "")
                cloned = v.get("category") in ("cloned", "professional")
                voices.append(Voice(v["voice_id"], v.get("name", v["voice_id"]), gender,
                                    "klon" if cloned else v.get("category", ""), cloned))
            voices.sort(key=lambda x: (not x.cloned, x.name))
            ElevenLabsEngine._cache = (time.time(), voices or FALLBACK_VOICES)
        except (aiohttp.ClientError, KeyError, ValueError):
            return FALLBACK_VOICES
        return self._cache[1]

    async def synth_line(self, segments: list[Segment], voice: str, opts: SynthOptions) -> list[AudioChunk]:
        # Butun qatorni inline audio-teglar bilan bitta matnga aylantiramiz -> tabiiyroq intonatsiya
        pieces, current = [], None
        for seg in segments:
            if seg.kind == "event":
                pieces.append(EVENTS.get(seg.text, {}).get("el", ""))
                continue
            if seg.kind == "raw":                      # <laugh> -> [laugh]
                pieces.append(seg.text.replace("<", "[").replace(">", "]"))
                continue
            if seg.kind != "text":
                continue
            if seg.emotion != current:
                if seg.emotion in EMOTIONS:
                    pieces.append(EMOTIONS[seg.emotion]["el"])
                current = seg.emotion
            pieces.append(seg.text)
        text = " ".join(p for p in pieces if p).strip()
        if not text:
            return []
        return [await self._tts(part, voice, opts) for part in chunk_text(text, 2400)]

    async def _tts(self, text: str, voice: str, opts: SynthOptions) -> AudioChunk:
        if not self.available():
            raise TTSError("ELEVENLABS_API_KEY sozlanmagan")
        speed = max(0.7, min(1.2, opts.speed))
        body = {
            "text": text,
            "model_id": settings.ELEVENLABS_TTS_MODEL,
            "voice_settings": {"stability": settings.ELEVENLABS_STABILITY, "similarity_boost": 0.8,
                               "use_speaker_boost": True, "speed": speed},
        }
        sess = await http()
        url = f"{API}/text-to-speech/{voice}?output_format=mp3_44100_128"
        async with sess.post(url, json=body, headers=self._headers()) as r:
            if r.status >= 400:
                detail = (await r.text())[:300]
                raise TTSError(f"ElevenLabs xatosi ({r.status}): {detail}")
            return AudioChunk(await r.read(), "mp3")

    async def clone(self, name: str, files: list[tuple[str, bytes]], description: str = "") -> str:
        """Instant Voice Cloning. Faqat egasining roziligi bilan!"""
        if not self.available():
            raise TTSError("ELEVENLABS_API_KEY sozlanmagan")
        form = aiohttp.FormData()
        form.add_field("name", name)
        if description:
            form.add_field("description", description)
        form.add_field("remove_background_noise", "true")
        for fname, data in files:
            form.add_field("files", data, filename=fname)
        sess = await http()
        async with sess.post(f"{API}/voices/add", data=form, headers=self._headers()) as r:
            payload = await r.json(content_type=None)
            if r.status >= 400:
                raise TTSError(f"Klonlash xatosi ({r.status}): {str(payload)[:300]}")
        ElevenLabsEngine._cache = None
        return payload["voice_id"]
