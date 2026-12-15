"""Nutqni matnga aylantirish (o'zbekcha): ElevenLabs Scribe yoki Gemini."""
from __future__ import annotations

import base64

import aiohttp

from ..config import settings
from ..normalize import cyr_to_lat
from ..tts.base import http


class STTError(RuntimeError):
    pass


class STTEngine:
    name = "base"
    label = "Base"
    needs_key = ""

    def available(self) -> bool:
        return True

    async def transcribe(self, wav: bytes) -> str:
        raise NotImplementedError


class ElevenLabsSTT(STTEngine):
    name = "elevenlabs"
    label = "ElevenLabs Scribe"
    needs_key = "ELEVENLABS_API_KEY"

    def available(self) -> bool:
        return bool(settings.ELEVENLABS_API_KEY)

    async def transcribe(self, wav: bytes) -> str:
        form = aiohttp.FormData()
        form.add_field("model_id", settings.ELEVENLABS_STT_MODEL)
        form.add_field("language_code", "uz")
        form.add_field("tag_audio_events", "false")
        form.add_field("file", wav, filename="audio.wav", content_type="audio/wav")
        sess = await http()
        async with sess.post("https://api.elevenlabs.io/v1/speech-to-text", data=form,
                             headers={"xi-api-key": settings.ELEVENLABS_API_KEY}) as r:
            payload = await r.json(content_type=None)
            if r.status >= 400:
                raise STTError(f"ElevenLabs STT xatosi ({r.status}): {str(payload)[:200]}")
        return cyr_to_lat((payload.get("text") or "").strip())


STT_PROMPT = (
    "Transcribe the speech in this phone-call audio exactly as spoken. The speaker uses Uzbek and may mix "
    "in Russian words. Write Uzbek in Latin script with oʻ and gʻ. Output only the transcript text. "
    "If there is no intelligible speech, output nothing."
)


class GeminiSTT(STTEngine):
    name = "gemini"
    label = "Gemini (audio tushunish)"
    needs_key = "GEMINI_API_KEY"

    def available(self) -> bool:
        return bool(settings.GEMINI_API_KEY)

    async def transcribe(self, wav: bytes) -> str:
        body = {
            "contents": [{"role": "user", "parts": [
                {"inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(wav).decode()}},
                {"text": STT_PROMPT},
            ]}],
            "generationConfig": {"temperature": 0},
        }
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_STT_MODEL}:generateContent"
        from ..tts.gemini import gemini_post
        status, payload = await gemini_post(url, body)
        if status >= 400:
            raise STTError(f"Gemini STT xatosi ({status}): {str(payload)[:200]}")
        try:
            parts = payload["candidates"][0]["content"].get("parts", [])
        except (KeyError, IndexError):
            return ""
        return cyr_to_lat(" ".join(p.get("text", "") for p in parts).strip())


STT_ENGINES: dict[str, STTEngine] = {"elevenlabs": ElevenLabsSTT(), "gemini": GeminiSTT()}


def get_stt(name: str | None = None) -> STTEngine:
    name = name or settings.CALL_STT_ENGINE
    if name and name != "auto":
        eng = STT_ENGINES.get(name)
        if eng is None:
            raise STTError(f"Noma'lum STT: {name}")
        return eng
    for eng in STT_ENGINES.values():   # auto: kaliti borini tanlaymiz
        if eng.available():
            return eng
    raise STTError("Nutqni tanish uchun ELEVENLABS_API_KEY yoki GEMINI_API_KEY kerak")


def stt_available() -> bool:
    try:
        return get_stt().available()
    except STTError:
        return False
