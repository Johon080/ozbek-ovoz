from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field

import aiohttp
import numpy as np

from ..audio import FX_FILTERS, decode_to_pcm, read_wav, trim_silence, voice_fx
from ..emotions import Segment

RATE = 24000      # dvigatellar natijasi shu chastotada yig'iladi, tayyor fayl 48 kHz


class TTSError(RuntimeError):
    """Foydalanuvchiga ko'rsatsa bo'ladigan xato. code - sayt nima taklif qilishini biladi."""

    def __init__(self, message: str, code: str = "engine", until: float | None = None):
        super().__init__(message)
        self.code = code          # text | limit_day | limit_minute | busy | network | refused | no_key | engine
        self.until = until        # limit qachon ochiladi (unix vaqt)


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
    tags: list[str] = field(default_factory=list)     # nimaga mos: reklama, hikoya, bola ...

    def as_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "gender": self.gender, "note": self.note, "cloned": self.cloned,
                "tone": self.tone, "group": self.group, "tags": self.tags}


@dataclass
class SynthOptions:
    speed: float = 1.0          # 0.5 .. 2.0
    extra: dict = field(default_factory=dict)


@dataclass
class Unit:
    """Bir nafasda o'qiladigan bo'lak: bitta ovoz, bitta ohang, odatda bitta gap."""
    segments: list[Segment]
    text: str                       # ovozga yuboriladigan matn (sonlar so'z bilan, <laugh> kabi belgilar bilan)
    source: str                     # foydalanuvchi yozgani (subtitr uchun)
    voice: str
    emotion: str | None = None
    speaker: str | None = None
    line: int = 0
    pause: int | None = None        # shu bo'lakdan keyin so'ralgan aniq pauza, ms
    soft: bool = False              # keyin bo'sh qator: abzats
    key: str = ""                   # ovoz + ohang + matn: o'zgarmagan bo'lak qayta o'qitilmaydi


@dataclass
class Clip:
    """Bitta bo'lakning tayyor ovozi. speech dan keyingi qism - tabiiy pauza (nafas)."""
    pcm: np.ndarray                 # float32, RATE
    speech: float = 0.0             # gap tugagan joy, soniya
    marks: list[tuple[float, str]] = field(default_factory=list)     # subtitr bo'laklari: (soniya, matn)
    faults: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    score: float = 0.0              # kichik - yaxshi
    joined: bool = False            # ovozi oldingi bo'lak ichida (chegarasi topilmagan)
    model: str = ""

    @property
    def tail(self) -> float:
        return max(0.0, len(self.pcm) / RATE - self.speech)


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

    async def speak(self, units: list[Unit], on_done=None, check: bool = True) -> list[Clip]:
        """Bo'laklarni ovozga aylantiradi. on_done(raqamlar, ovozlari) - har bir tayyor bo'lakdan keyin chaqiriladi."""
        from .render import captions
        gate = asyncio.Semaphore(3)

        async def one(n: int, unit: Unit) -> Clip:
            async with gate:
                pcm = await self.decode(await self.synth_line(unit.segments, unit.voice, SynthOptions()))
            size = len(pcm) / RATE
            clip = Clip(pcm, size, captions([unit], [(0.0, size)], 0.0, size, None))
            if on_done:
                on_done([n], [clip])
            return clip

        return await _all([one(n, u) for n, u in enumerate(units)])

    async def decode(self, chunks: list[AudioChunk], rate: int = RATE) -> np.ndarray:
        """Dvigatel qaytargan bo'laklar -> bitta float32 audio (chetidagi jimlik kesilgan)."""
        out: list[np.ndarray] = []
        for c in chunks:
            filt = FX_FILTERS.get(c.fx) if (c.fx and self.emotion_support == "imitation") else None
            ready = read_wav(c.data, rate) if c.fmt == "wav" and not filt else None
            pcm = ready if ready is not None else await decode_to_pcm(c.data, rate, c.fmt, filt)
            pcm = await voice_fx(trim_silence(pcm, rate), rate, c.pitch, c.tremor)
            if out:
                out.append(np.zeros(int(rate * 0.06), np.int16))
            out.append(pcm)
        return np.concatenate(out).astype(np.float32) / 32768 if out else np.zeros(0, np.float32)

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

    def info(self) -> dict:
        return {"name": self.name, "label": self.label, "available": self.available(),
                "emotion_support": self.emotion_support, "cloning": self.cloning,
                "needs_key": self.needs_key, "description": self.description}


async def _all(jobs: list) -> list:
    """gather, lekin bittasi xato bersa yoki ish to'xtatilsa, qolganlari ham to'xtaydi (limit behuda ketmaydi)."""
    tasks = [asyncio.ensure_future(j) for j in jobs]
    try:
        return await asyncio.gather(*tasks)
    except BaseException:
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        raise


_session: aiohttp.ClientSession | None = None


async def http() -> aiohttp.ClientSession:
    """Umumiy HTTP sessiya (proksi muhit o'zgaruvchilarini hisobga oladi)."""
    global _session
    if _session is None or _session.closed:
        _session = aiohttp.ClientSession(trust_env=True, timeout=aiohttp.ClientTimeout(total=150, connect=15))
    return _session


async def close_http() -> None:
    global _session
    if _session is not None and not _session.closed:
        await _session.close()
    _session = None


# Nuqtadan keyin gap tugamaydigan qisqartmalar va ism bosh harflari: "A. Navoiy", "Toshkent sh. Chilonzor"
_NOT_END = re.compile(r"(?:^|[\s(])(?:[^\W\d_]|sh|sm|sht|kv|mkr|ko\W?ch|prof|dots|akad|st|mt|vil|tum|tel|dr|janob|yo|va b|va h\.k|mas|qar)\.$",
                      re.IGNORECASE)
_SENTENCE = re.compile(r"(?<=[.!?\u2026])[\"\u00bb\u201d)]*\s+(?=[\"\u00ab\u201c(\-\u2013\u2014]*[^\W_])")


_ENDED = re.compile(r"[.!?\u2026][\"\u00bb\u201d)]*(?:\s*<[^<>]*>)*$")


def half(unit: Unit, after: Unit) -> bool:
    """Pauza gapning o'rtasida turibdi: "Va g'olib [pauza 2s] Dilnoza!" - ikkalasi bitta gap."""
    return unit.pause is not None and unit.line == after.line and unit.voice == after.voice and not _ENDED.search(unit.text)


def sentences(text: str) -> list[str]:
    """Matnni gaplarga ajratadi (qisqartma va bosh harflardan keyin bo'lmaydi)."""
    out, at = [], 0
    for m in _SENTENCE.finditer(text):
        head = text[at:m.start()].rstrip()
        if head.endswith(".") and not head.endswith("..") and _NOT_END.search(head[-16:]):
            continue
        after = text[m.end():m.end() + 1]
        if after.isdigit() and re.search(r"\b(?:mln|mlrd|trln)\.$", head[-8:], re.I):   # "2 mln. 300 ming"
            continue
        if head.endswith(".") and after.islower():                   # "va h.k. ertaga": gap davom etmoqda
            continue
        piece = text[at:m.end()].strip()
        if piece:
            out.append(piece)
        at = m.end()
    rest = text[at:].strip()
    return out + [rest] if rest else out


def chunk_text(text: str, limit: int) -> list[str]:
    """Uzun matnni gap, bo'lmasa vergul, bo'lmasa so'z chegarasida bo'ladi: so'z o'rtasidan kesilmaydi."""
    if len(text) <= limit:
        return [text]
    parts, cur = [], ""
    for sent in sentences(text):
        bits = [sent]
        if len(sent) > limit:
            bits = []
            for piece in re.split(r"(?<=[,;:\u2014])\s+", sent):
                while len(piece) > limit:
                    at = max((m.start() for m in re.finditer(r"(?<=[^\d\u2116-]) (?![\d-])", piece[:limit + 1])),      # son ichidan emas
                             default=piece.rfind(" ", 1, limit + 1))
                    at = at if at > 0 else limit
                    bits.append(piece[:at].strip())
                    piece = piece[at:].strip()
                bits.append(piece)
        for bit in bits:
            if cur and len(cur) + len(bit) + 1 > limit:
                parts.append(cur)
                cur = ""
            cur = (cur + " " + bit).strip()
    return parts + [cur] if cur else parts
