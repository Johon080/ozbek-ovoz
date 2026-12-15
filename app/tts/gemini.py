"""Google Gemini TTS (gemini-3.8-flash-tts): o'zbek tilini qo'llaydi, uslub/emotsiya ko'rsatmalari bilan.

Uslub `speechMetadata.style` orqali beriladi (matn so'zma-so'z o'qiladi). Agar model bu maydonni
qabul qilmasa, eski usul - uslub ko'rsatmasini matn oldiga qo'shish - avtomatik ishlatiladi.
"""
from __future__ import annotations

import asyncio
import base64
import re

import aiohttp

from ..config import settings
from ..emotions import EMOTIONS, EVENTS, Segment
from .base import AudioChunk, SynthOptions, TTSEngine, TTSError, Voice, chunk_text, http

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

# (ism, jins, tavsif)
VOICES = [
    ("Kore", "ayol", "qat'iy, aniq"), ("Zephyr", "ayol", "yorqin"), ("Leda", "ayol", "yosh"),
    ("Aoede", "ayol", "yengil"), ("Callirrhoe", "ayol", "xotirjam"), ("Autonoe", "ayol", "yorqin"),
    ("Despina", "ayol", "silliq"), ("Erinome", "ayol", "tiniq"), ("Laomedeia", "ayol", "quvnoq"),
    ("Achernar", "ayol", "yumshoq"), ("Gacrux", "ayol", "yetuk"), ("Pulcherrima", "ayol", "ishonchli"),
    ("Vindemiatrix", "ayol", "muloyim"), ("Sulafat", "ayol", "iliq"),
    ("Charon", "erkak", "axborot beruvchi"), ("Puck", "erkak", "quvnoq"), ("Fenrir", "erkak", "hayajonli"),
    ("Orus", "erkak", "qat'iy"), ("Enceladus", "erkak", "nafasli"), ("Iapetus", "erkak", "tiniq"),
    ("Umbriel", "erkak", "bosiq"), ("Algieba", "erkak", "silliq"), ("Algenib", "erkak", "xirildoq"),
    ("Rasalgethi", "erkak", "axborot beruvchi"), ("Alnilam", "erkak", "qat'iy"), ("Schedar", "erkak", "teng"),
    ("Achird", "erkak", "do'stona"), ("Zubenelgenubi", "erkak", "oddiy"), ("Sadachbia", "erkak", "jonli"),
    ("Sadaltager", "erkak", "bilimdon"),
]
_key_index = 0   # oxirgi ishlagan kalit


def gemini_keys() -> list[str]:
    """GEMINI_API_KEY bir nechta kalit bo'lishi mumkin: vergul yoki bo'sh joy bilan ajratiladi."""
    return [k for k in re.split(r"[,\s]+", settings.GEMINI_API_KEY or "") if k]


async def gemini_post(url: str, body: dict) -> tuple[int, object]:
    """So'rovni yuboradi. Kalit limiti tugasa (429) yoki rad etilsa (401/403), keyingi kalitga o'tadi."""
    global _key_index
    keys = gemini_keys()
    if not keys:
        raise TTSError("GEMINI_API_KEY sozlanmagan")
    sess = await http()
    status, payload = 0, {}
    for attempt in range(4):              # limit/vaqtinchalik xatoda kutib, qayta urinamiz
        for i in range(len(keys)):
            idx = (_key_index + i) % len(keys)
            headers = {"x-goog-api-key": keys[idx], "Content-Type": "application/json"}
            try:
                async with sess.post(url, json=body, headers=headers) as r:
                    status = r.status
                    payload = await r.json(content_type=None)
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as e:
                status, payload = 503, {"error": {"message": f"tarmoq xatosi: {e}"}}
            if status in (401, 403, 429, 500, 503) and i < len(keys) - 1:
                continue
            _key_index = idx
            break
        if status not in (429, 500, 503) or attempt == 3:
            break
        await asyncio.sleep(_retry_delay(payload, attempt))
    return status, payload


def _retry_delay(payload: object, attempt: int) -> float:
    """Google aytgan kutish vaqti (retryDelay), bo'lmasa 5, 10, 20 soniya."""
    m = re.search(r"retryDelay['\"]?:\s*['\"](\d+(?:\.\d+)?)s", str(payload))
    return min(float(m[1]) + 1, 40) if m else 5 * 2 ** attempt


BASE_STYLE = "native Uzbek speaker with a natural Tashkent accent, clear pronunciation"


class GeminiEngine(TTSEngine):
    name = "gemini"
    label = "Gemini TTS (emotsiyali)"
    emotion_support = "full"
    needs_key = "GEMINI_API_KEY"
    description = "O'zbekcha, haqiqiy emotsiyalar: pichirlash, baqirish, kulish, xursandlik... 30 ta ovoz."

    _style_mode = "metadata"   # metadata | prompt

    def available(self) -> bool:
        return bool(settings.GEMINI_API_KEY)

    async def voices(self) -> list[Voice]:
        return [Voice(n, n, g, d) for n, g, d in VOICES]

    async def default_voice(self) -> str:
        return "Kore"

    def _style(self, emotion: str | None, speed: float) -> str:
        parts = [BASE_STYLE]
        if emotion in EMOTIONS:
            parts.insert(0, EMOTIONS[emotion]["style"])
        if speed >= 1.15:
            parts.append("speaking fast")
        elif speed <= 0.85:
            parts.append("speaking slowly")
        return ", ".join(parts)

    async def synth_line(self, segments: list[Segment], voice: str, opts: SynthOptions) -> list[AudioChunk]:
        # Bir xil emotsiyali ketma-ket bo'laklarni bitta so'rovga birlashtiramiz; hodisalar inline teg bo'ladi.
        groups: list[tuple[str | None, str]] = []
        for seg in segments:
            if seg.kind == "text":
                piece = seg.text
            elif seg.kind == "event":
                piece = EVENTS.get(seg.text, {}).get("tag", "")
            elif seg.kind == "raw":
                piece = seg.text
            else:
                continue
            if not piece:
                continue
            if groups and groups[-1][0] == seg.emotion:
                groups[-1] = (seg.emotion, groups[-1][1] + " " + piece)
            else:
                groups.append((seg.emotion, piece))
        out = []
        for emotion, text in groups:
            if not re.search(r"\w", re.sub(r"\[[^\]]*\]", "", text)) and not text.strip():
                continue
            for part in chunk_text(text, 1500):
                out.append(await self._request(part, voice, self._style(emotion, opts.speed)))
        return out

    async def _request(self, text: str, voice: str, style: str) -> AudioChunk:
        if not self.available():
            raise TTSError("GEMINI_API_KEY sozlanmagan")
        voice = voice if any(voice == v[0] for v in VOICES) else "Kore"
        speech_config = {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}
        if self._style_mode == "metadata":
            parts = [{"text": text, "speechMetadata": {"style": style}}]
        else:
            parts = [{"text": f"Read the following Uzbek text aloud, {style}:\n{text}"}]
        body = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": speech_config},
        }
        url = API.format(model=settings.GEMINI_TTS_MODEL)
        status, payload = await gemini_post(url, body)
        if status == 400 and self._style_mode == "metadata" and "speech" in str(payload).lower():
            GeminiEngine._style_mode = "prompt"   # eski model: uslubni matnga o'tkazamiz
            return await self._request(text, voice, style)
        if status >= 400:
            msg = (payload.get("error") or {}).get("message", str(payload))[:300] if isinstance(payload, dict) else str(payload)[:300]
            raise TTSError(f"Gemini TTS xatosi ({status}): {msg}")
        try:
            parts = payload["candidates"][0]["content"]["parts"]
            part = next(p for p in parts if "inlineData" in p or "inline_data" in p)
            inline = part.get("inlineData") or part.get("inline_data")
        except (KeyError, IndexError, StopIteration) as e:
            raise TTSError("Gemini audio qaytarmadi (matnni qisqartirib ko'ring)") from e
        mime = inline.get("mimeType") or inline.get("mime_type") or "audio/L16;rate=24000"
        data = base64.b64decode(inline["data"])
        if "wav" in mime:
            return AudioChunk(data, "wav")
        m = re.search(r"rate=(\d+)", mime)
        return AudioChunk(data, f"pcm_s16le_{m[1] if m else 24000}")
