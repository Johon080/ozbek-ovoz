from __future__ import annotations

from dataclasses import dataclass, field

import aiohttp

from ..emotions import Segment


class TTSError(RuntimeError):
    """Foydalanuvchiga ko'rsatsa bo'ladigan xato."""


@dataclass
class AudioChunk:
    data: bytes
    fmt: str = "mp3"            # mp3 | wav | pcm_s16le_24000 ...
    fx: str | None = None       # whisper/shout effekti (faqat taqlid qiluvchi dvigatellar)
    pitch: float = 0.0          # ton siljishi, yarim tonlarda (personajlar: bola +, yo'g'on -)
    tremor: bool = False        # keksa ovoz uchun yengil titroq


@dataclass
class Voice:
    id: str
    name: str
    gender: str = ""
    note: str = ""
    cloned: bool = False
    tone: str = ""              # yo'g'on | o'rta | ingichka (o'lchangan)
    group: str = ""             # ro'yxatdagi guruh: Ayol ovozlari, Erkak ovozlari, Personajlar

    def as_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "gender": self.gender, "note": self.note, "cloned": self.cloned,
                "tone": self.tone, "group": self.group}


@dataclass
class SynthOptions:
    speed: float = 1.0          # 0.5 .. 2.0
    extra: dict = field(default_factory=dict)


class TTSEngine:
    name = "base"
    label = "Base"
    emotion_support = "none"    # full | partial | imitation
    cloning = False
    needs_key = ""
    description = ""

    def available(self) -> bool:
        return True

    async def voices(self) -> list[Voice]:
        return []

    async def default_voice(self) -> str:
        vs = await self.voices()
        if not vs:
            raise TTSError(f"{self.label}: ovozlar topilmadi")
        return vs[0].id

    async def synth_line(self, segments: list[Segment], voice: str, opts: SynthOptions) -> list[AudioChunk]:
        """Bitta qator (bir xil so'zlovchi) bo'laklarini ovozlashtiradi. Pauzalar bu yerga kelmaydi."""
        out: list[AudioChunk] = []
        for seg in segments:
            chunk = await self.synth_segment(seg, voice, opts)
            if chunk is not None:
                out.append(chunk)
        return out

    async def synth_segment(self, seg: Segment, voice: str, opts: SynthOptions) -> AudioChunk | None:
        raise NotImplementedError

    async def synth_text(self, text: str, voice: str, emotion: str | None = None,
                         opts: SynthOptions | None = None) -> list[AudioChunk]:
        """Telefon/agent uchun: bitta jumlani ovozlashtirish."""
        return await self.synth_line([Segment("text", text, emotion)], voice, opts or SynthOptions())

    def info(self) -> dict:
        return {"name": self.name, "label": self.label, "available": self.available(),
                "emotion_support": self.emotion_support, "cloning": self.cloning,
                "needs_key": self.needs_key, "description": self.description}


_session: aiohttp.ClientSession | None = None


async def http() -> aiohttp.ClientSession:
    """Umumiy HTTP sessiya (proksi muhit o'zgaruvchilarini hisobga oladi)."""
    global _session
    if _session is None or _session.closed:
        _session = aiohttp.ClientSession(trust_env=True, timeout=aiohttp.ClientTimeout(total=120))
    return _session


async def close_http() -> None:
    global _session
    if _session is not None and not _session.closed:
        await _session.close()
    _session = None


def chunk_text(text: str, limit: int) -> list[str]:
    """Uzun matnni gap chegaralarida bo'ladi."""
    import re
    if len(text) <= limit:
        return [text]
    parts, cur = [], ""
    for sent in re.split(r"(?<=[.!?…])\s+", text):
        if len(cur) + len(sent) + 1 > limit and cur:
            parts.append(cur.strip())
            cur = ""
        while len(sent) > limit:
            parts.append(sent[:limit])
            sent = sent[limit:]
        cur += " " + sent
    if cur.strip():
        parts.append(cur.strip())
    return parts
