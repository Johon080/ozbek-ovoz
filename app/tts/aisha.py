"""Aisha AI (VoiceLab.uz platformasining rasmiy API'si): o'zbekcha Gulnoza ovozi, mood va klonlangan ovozlar.

API ochiq hujjatlardan yozilgan: POST /api/v1/tts/post/ (multipart: transcript, language, model,
mood, speed), sarlavha X-Api-Key. Javob shakli hujjatda to'liq ko'rsatilmagan, shuning uchun
bir nechta variantni (to'g'ridan-to'g'ri audio, audio_path/url, id + status) qo'llaymiz.
"""
from __future__ import annotations

import asyncio

import aiohttp

from ..config import settings
from ..emotions import EMOTIONS, Segment
from .base import AudioChunk, SynthOptions, TTSEngine, TTSError, Voice, chunk_text, http

AUDIO_KEYS = ("audio_path", "audio_url", "audio", "url", "file", "file_url", "result", "path")


def _find_audio_ref(obj) -> str | None:
    if isinstance(obj, str):
        return obj if obj.startswith(("http", "/")) and any(x in obj for x in (".mp3", ".wav", ".ogg", "/media/", "audio")) else None
    if isinstance(obj, dict):
        for k in AUDIO_KEYS:
            if k in obj:
                ref = _find_audio_ref(obj[k])
                if ref:
                    return ref
        for v in obj.values():
            ref = _find_audio_ref(v)
            if ref:
                return ref
    if isinstance(obj, list):
        for v in obj:
            ref = _find_audio_ref(v)
            if ref:
                return ref
    return None


class AishaEngine(TTSEngine):
    name = "aisha"
    label = "Aisha / VoiceLab (rasmiy API)"
    emotion_support = "partial"
    cloning = True
    needs_key = "AISHA_API_KEY"
    description = "VoiceLab.uz ovozlari rasmiy API orqali: Gulnoza + mood + klonlangan ovozlaringiz (voice_id)."

    def available(self) -> bool:
        return bool(settings.AISHA_API_KEY)

    async def voices(self) -> list[Voice]:
        return [Voice(settings.AISHA_MODEL, settings.AISHA_MODEL, "ayol", "o'rnatilgan ovoz (mood bilan)")]

    async def synth_line(self, segments: list[Segment], voice: str, opts: SynthOptions) -> list[AudioChunk]:
        groups: list[tuple[str | None, str]] = []
        for seg in segments:
            if seg.kind != "text":
                continue
            if groups and groups[-1][0] == seg.emotion:
                groups[-1] = (seg.emotion, groups[-1][1] + " " + seg.text)
            else:
                groups.append((seg.emotion, seg.text))
        out = []
        for emotion, text in groups:
            mood = EMOTIONS.get(emotion, {}).get("aisha", "Neutral")
            speed = opts.speed * EMOTIONS.get(emotion, {}).get("speed", 1.0)
            for part in chunk_text(text, 1000):
                out.append(await self._tts(part, voice, mood, speed))
        return out

    async def _tts(self, text: str, voice: str, mood: str, speed: float) -> AudioChunk:
        if not self.available():
            raise TTSError("AISHA_API_KEY sozlanmagan")
        form = aiohttp.FormData()
        form.add_field("transcript", text)
        form.add_field("language", "uz")
        if voice and voice != settings.AISHA_MODEL:
            form.add_field("voice_id", voice)          # klonlangan ovoz: mood yuborilmaydi
        else:
            form.add_field("model", settings.AISHA_MODEL)
            form.add_field("mood", mood)
        form.add_field("speed", f"{max(0.5, min(2.0, speed)):.2f}")
        headers = {"X-Api-Key": settings.AISHA_API_KEY}
        sess = await http()
        base = settings.AISHA_BASE_URL
        async with sess.post(f"{base}/api/v1/tts/post/", data=form, headers=headers) as r:
            ctype = r.headers.get("Content-Type", "")
            if r.status >= 400:
                raise TTSError(f"Aisha xatosi ({r.status}): {(await r.text())[:300]}")
            if ctype.startswith("audio/"):
                return AudioChunk(await r.read(), "mp3" if "mpeg" in ctype else ctype.split("/")[-1])
            payload = await r.json(content_type=None)
        ref = _find_audio_ref(payload)
        job_id = payload.get("id") if isinstance(payload, dict) else None
        for _ in range(60):  # asinxron natija: status bo'yicha kutamiz (maks. ~60 s)
            if ref:
                break
            if not job_id:
                raise TTSError(f"Aisha javobida audio topilmadi: {str(payload)[:200]}")
            await asyncio.sleep(1.0)
            async with sess.get(f"{base}/api/v1/tts/status/{job_id}/", headers=headers) as r:
                status = await r.json(content_type=None)
            if isinstance(status, dict) and str(status.get("status", "")).lower() in ("failed", "error"):
                raise TTSError(f"Aisha: generatsiya muvaffaqiyatsiz: {str(status)[:200]}")
            ref = _find_audio_ref(status)
        if not ref:
            raise TTSError("Aisha: audio tayyor bo'lmadi (vaqt tugadi)")
        url = ref if ref.startswith("http") else base + ref
        async with sess.get(url, headers=headers) as r:
            if r.status >= 400:
                raise TTSError(f"Aisha audio yuklab olinmadi ({r.status})")
            data = await r.read()
        fmt = "wav" if url.lower().endswith(".wav") else "mp3"
        return AudioChunk(data, fmt)
