from __future__ import annotations

import asyncio
import contextlib
import re
from dataclasses import dataclass, field, replace

import aiohttp
import numpy as np

from ..audio import FX_FILTERS, decode_to_pcm, read_wav, resample, to_float, to_int16, trim_silence, voice_fx
from ..config import settings
from ..emotions import EMOTIONS, Dialect, Segment
from ..tone import quaver, shape

RATE = 24000      # dvigatellar natijasi shu chastotada yig'iladi, tayyor fayl 48 kHz
EMPTY = np.zeros(0, np.int16)


class TTSError(RuntimeError):
    """Foydalanuvchiga ko'rsatsa bo'ladigan xato. code - sayt nima taklif qilishini biladi."""

    def __init__(self, message: str, code: str = "engine", until: float | None = None):
        super().__init__(message)
        self.code = code          # text | limit_day | limit_minute | busy | network | refused | no_key | model | voice | engine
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
    group: str = ""             # ro'yxatdagi guruh: Yoshlar, Otaxon va onaxonlar ...
    tags: list[str] = field(default_factory=list)     # nimaga mos: reklama, hikoya, bola ...
    real: bool = True           # False - boshqa ovozga effekt berilgan: ro'yxatda "effekt" deb yoziladi
    base: str = ""              # effekt qaysi ovozdan: asl yozuv saqlanadi, effekt oxirida beriladi
    pitch: float = 0.0          # effekt: ton va tembr, yarim tonlarda
    timbre: float = 0.0
    pace: float = 1.0           # effekt: sur'at, 0.9 - o'ndan bir sekinroq
    quaver: float = 0.0         # effekt: keksa ovoz titrog'i, 0..1
    habit: str = ""             # uslub tanlanmasa, shu ovoz shu uslubda o'qiydi
    license: str = ""           # ovoz egasi va litsenziyasi
    age: str = ""               # faqat ma'lum bo'lsa: ogil | qiz | osmir | yosh | katta | bobo | buvi
    plain: bool = False         # bitta uslubda o'qiydi: ohang va tovush belgilari bu ovozda ishlamaydi
    here: bool = True           # False - modeli hali yuklab olinmagan: dialogda o'zi tanlanmaydi
    model: str = ""             # model nomi, tizimning asosiy modelidan boshqa bo'lsa
    own_limit: bool = False     # faqat bitta kalit bilan o'qiydi: kunlik limiti kichik, telefon agentiga yetmaydi

    hidden: bool = False        # sahifadagi ro'yxatda ko'rsatilmaydi, lekin ishlayveradi (eski loyihalar, API)
    section: str = ""           # "diktor" - sahifada alohida "Diktorlar" bo'limida turadi

    @property
    def gone(self) -> bool:
        """Diktor bor edi, lekin hozir topilmayapti (missing): matnda taniladi, taklif qilinmaydi."""
        return self.own_limit and not self.here

    def as_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "gender": self.gender, "note": self.note, "cloned": self.cloned,
                "tone": self.tone, "group": self.group, "tags": self.tags, "real": self.real, "base": self.base,
                "license": self.license, "age": self.age, "plain": self.plain, "here": self.here, "model": self.model,
                "habit": self.habit, "own_limit": self.own_limit, "hidden": self.hidden, "section": self.section}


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
    pace: str | None = None         # "tez" | "sekin" (sur'atni o'zi boshqaradigan dvigatel uchun)
    rate: float = 1.0               # [tezlik 1.2]: tayyor ovozga oxirida beriladi, asl yozuv o'zgarmaydi
    gain: float = 0.0               # [balandlik +3]: yig'ishda boshqa gaplarga nisbatan necha dB baland
    take: int = 0                   # 0 - odatdagi o'qish, boshqasi - "boshqacha o'qib ber"
    model: str = ""                 # qaysi model bilan: tez | toliq | yengil (tanlash mumkin bo'lgan dvigatelda)
    effects: list[tuple[int, str]] = field(default_factory=list)      # gap tugagach necha ms o'tib qaysi effekt chalinadi
    talaffuz: str | None = None     # "diktor" | "toshkent" (app/talaffuz.py): text shunga moslab yozilgan


@dataclass
class Clip:
    """Bitta bo'lakning tayyor ovozi. speech dan keyingi qism - tabiiy pauza (nafas)."""
    pcm: np.ndarray                 # int16, RATE
    speech: float = 0.0             # gap tugagan joy, soniya
    marks: list[tuple[float, str]] = field(default_factory=list)     # subtitr bo'laklari: (soniya, matn)
    faults: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    score: float = 0.0              # kichik - yaxshi
    joined: bool = False            # ovozi oldingi bo'lak ichida (chegarasi topilmagan)
    model: str = ""
    breath: str = ""                # bir nafasda o'qilgan gaplarda bir xil: orasidagi pauza va balandlik farqi modelniki, o'zgartirilmaydi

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
    local = False               # shu kompyuterda ishlaydi: matn tashqariga chiqmaydi, kunlik limit yo'q
    credit = ""                 # model muallifi va litsenziyasi: saytda ko'rsatiladi
    model_name = ""             # ovoz kartasida yoziladigan model nomi
    license_url = ""
    dialect: Dialect | None = None          # belgilarni o'zicha tushunsa (app/emotions.py)
    default_style: str | None = None        # ohang tanlanmaganda

    @property
    def max_chars(self) -> int:
        """Bitta audiodagi eng uzun matn."""
        return settings.MAX_TTS_CHARS

    def available(self) -> bool:
        return True

    def style(self, name: str | None) -> str | None:
        """Tanlangan ohang nomi -> shu dvigatel tushunadigan kalit. Bunday ohang bo'lmasa TTSError."""
        if not name or name in EMOTIONS:
            return name or None
        raise TTSError(f"\u00ab{name}\u00bb degan ohang yo\u02bbq.", "text")

    async def finish(self, units: list[Unit], clips: list[Clip], pitch: float = 0.0, timbre: float = 0.0) -> list[Clip]:
        """Yig'ishdan oldingi oxirgi ishlov: gap tezligi, ovoz effekti, umumiy ton va tembr. Asl yozuvlar o'zgarmaydi."""
        return await polish(units, clips, {v.id: v for v in await self.voices()}, pitch, timbre)

    def remarks(self, units: list[Unit]) -> list[dict]:
        """Tayyor audio yonida egasiga aytiladigan gaplar: {code, text}."""
        return []

    def seconds(self, unit: Unit, weight: float) -> float:
        """Bo'lak taxminan necha soniya chiqadi (weight - cutter.weight)."""
        return 0.118 * weight / unit.rate

    def ready(self, model: str | None, voice: str = "") -> None:
        """Hozir ovozlashtirsa bo'ladimi. Bo'lmasa TTSError: nima qilish kerakligi yoziladi."""
        if not self.available():
            raise TTSError("Ovozlashtirish hali sozlanmagan: sayt egasi kalit qo\u02bbshishi kerak.", "no_key")

    def lacking(self, voices: set[str], model: str | None) -> list[str]:
        """Shu ovozlar uchun yuklab olinishi kerak bo'lgan model fayllari."""
        return []

    def owns(self, voice: str) -> bool:
        """Bu ovoz shu dvigatelnikimi (tarmoqqa chiqmasdan bilinsa)."""
        return False

    async def voices(self) -> list[Voice]:
        return []

    def missing(self) -> list[Voice]:
        """Shu dvigatelniki, lekin hozir o'qiy olmaydigan ovozlar. Ro'yxatda ko'rinmaydi; matnda so'ralsa taniladi va
        o'rniga jimgina boshqa odam o'qimaydi: ready() xato beradi, tayyor audiosi esa ochilaveradi."""
        return []

    async def phone_voice(self, voice: str) -> str:
        """Telefonda shu ovoz o'rniga hozir kim gapiradi: odatda o'zi."""
        return voice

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
        """Dvigatel qaytargan bo'laklar -> bitta int16 audio (chetidagi jimlik kesilgan)."""
        out: list[np.ndarray] = []
        for c in chunks:
            filt = FX_FILTERS.get(c.fx) if (c.fx and self.emotion_support == "imitation") else None
            ready = read_wav(c.data, rate) if c.fmt == "wav" and not filt else None
            pcm = ready if ready is not None else await decode_to_pcm(c.data, rate, c.fmt, filt)
            pcm = await voice_fx(trim_silence(pcm, rate), rate, c.pitch, c.tremor)
            if out:
                out.append(np.zeros(int(rate * 0.06), np.int16))
            out.append(pcm)
        return np.concatenate(out) if out else EMPTY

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

    def quality(self, name: str | None) -> str:
        """Tanlangan model nomi (bir nechta modeli bor dvigatelda)."""
        return ""

    def tone_label(self, key: str) -> str:
        """Gap yonida ko'rinadigan ohang nomi."""
        return EMOTIONS.get(key, {}).get("label", "")

    def styles(self, sample=None) -> list[dict]:
        """Dvigatelning o'z uslublari (Gapiring). Bo'sh bo'lsa, umumiy ohanglar ishlatiladi."""
        return []

    def presets(self) -> list[dict]:
        """Bir bosishda tanlanadigan tayyor sozlamalar: Reklama, Ertak, Yangiliklar ..."""
        return []

    def sounds(self, sample=None) -> list[dict]:
        """Matn ichiga qo'yiladigan tovushlar: shu tizimda haqiqatan eshitiladiganlari."""
        return []

    async def warm(self) -> None:
        """Server yoqilganda bir marta: og'ir tayyorgarlik (modelni xotiraga olish)."""

    @contextlib.asynccontextmanager
    async def asleep(self):
        """Kam xotirali serverda uzun audio yig'ilayotganda: model xotirada turmaydi, blok tugaguncha qaytib ham yuklanmaydi."""
        yield

    async def close(self) -> None:
        """Server o'chayotganda."""

    def info(self) -> dict:
        return {"name": self.name, "label": self.label, "available": self.available(),
                "emotion_support": self.emotion_support, "cloning": self.cloning,
                "needs_key": self.needs_key, "description": self.description, "local": self.local, "credit": self.credit,
                "max_chars": self.max_chars, "model_name": self.model_name, "license_url": self.license_url}


async def polish(units: list[Unit], clips: list[Clip], voices: dict[str, Voice], pitch: float = 0.0, timbre: float = 0.0) -> list[Clip]:
    """Bo'lakning o'z tezligi ([tezlik 1.2]), ton va tembri. Qo'shilib ketgan gaplar birga o'zgaradi."""
    out = list(clips)
    for n, (unit, clip) in enumerate(zip(units, clips)):
        if clip.joined or not len(clip.pcm):
            continue
        fx = voices.get(unit.voice)
        up, size = pitch + (fx.pitch if fx else 0.0), timbre + (fx.timbre if fx else 0.0)
        pcm, speech, marks = clip.pcm, clip.speech, clip.marks
        if up or size:
            pcm = to_int16(await shape(to_float(pcm), RATE, up, size))
        if fx and fx.quaver:
            pcm = to_int16(await asyncio.to_thread(quaver, to_float(pcm), RATE, fx.quaver))
        rate = unit.rate * (fx.pace if fx else 1.0)
        if abs(rate - 1) > 0.01:
            pcm = await resample(pcm, RATE, RATE, rate)
            speech, marks = speech / rate, [(t / rate, text) for t, text in marks]
        if pcm is not clip.pcm:
            out[n] = replace(clip, pcm=pcm, speech=min(speech, len(pcm) / RATE), marks=marks)
    return out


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
