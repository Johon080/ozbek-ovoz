"""Ovoz dvigatellari ro'yxati va ssenariyni (ohangli, dialogli) tayyor audioga aylantirish."""
from __future__ import annotations

import asyncio
from collections import OrderedDict
from dataclasses import dataclass, field, replace

import numpy as np

from ..audio import MUSIC_TAIL, master, resample
from ..config import settings
from ..emotions import parse_script
from ..listen import LOST
from ..normalize import normalize
from .aisha import AishaEngine
from .base import RATE, AudioChunk, Clip, SynthOptions, TTSEngine, TTSError, Unit, Voice, close_http, half
from .edge import EdgeEngine
from .elevenlabs import ElevenLabsEngine
from .gemini import GeminiEngine
from .plan import Plan, find_dialog, make_plan, reading_changes
from .render import Track, assemble, make_srt

ALL_ENGINES: dict[str, TTSEngine] = {
    "gemini": GeminiEngine(),
    "edge": EdgeEngine(),
    "elevenlabs": ElevenLabsEngine(),
    "aisha": AishaEngine(),
}
# ENABLED_ENGINES=gemini bo'lsa, saytda faqat Google ovozlari ko'rinadi
_enabled = [n.strip() for n in settings.ENABLED_ENGINES.split(",") if n.strip() in ALL_ENGINES]
ENGINES: dict[str, TTSEngine] = {n: ALL_ENGINES[n] for n in _enabled} or dict(ALL_ENGINES)
DEFAULT_ENGINE = next(iter(ENGINES)) if "edge" not in ENGINES else "edge"
if settings.CALL_TTS_ENGINE not in ENGINES:            # agent o'chirib qo'yilgan xizmat ovozida qolib ketmasin
    settings.CALL_TTS_ENGINE, settings.CALL_TTS_VOICE = DEFAULT_ENGINE, ""

__all__ = ["ENGINES", "ALL_ENGINES", "DEFAULT_ENGINE", "get_engine", "render", "render_script", "speak_pcm", "TTSError",
           "Voice", "AudioChunk", "SynthOptions", "Clip", "Unit", "Plan", "Render", "close_http", "make_srt", "make_plan",
           "find_dialog", "reading_changes", "Stock", "make_stock", "reuse"]


def get_engine(name: str) -> TTSEngine:
    eng = ENGINES.get(name)
    if eng is None:
        raise TTSError(f"Noma\u02bclum dvigatel: {name}. Mavjudlari: {', '.join(ENGINES)}", "text")
    return eng


Stock = list[tuple[tuple[str, ...], list[Clip]]]     # oldingi audiodagi gaplar: (kalitlar, ovozi)


@dataclass
class Render:
    audio: bytes                                 # mp3
    duration: float
    plan: Plan
    clips: list[Clip]
    track: Track
    spans: list[tuple[float, float]]             # har bir bo'lak vaqti (tezlik hisobga olingan)
    captions: list[tuple[float, float, str]]
    speed: float = 1.0
    fresh: int = 0                               # nechta gap yangidan o'qildi
    notes: list[dict] = field(default_factory=list)

    @property
    def srt(self) -> str:
        return make_srt(self.captions, 84)

    @property
    def text(self) -> str:
        return "\n".join(u.source for u in self.plan.units if u.source)

    def stock(self) -> Stock:
        return make_stock(self.plan.units, self.clips)


def make_stock(units: list[Unit], clips: list[Clip | None]) -> Stock:
    """Tayyor gaplar ro'yxati. Bir-biriga qo'shilib ketgan gaplar bitta yozuvda."""
    out: Stock = []
    for u, c in zip(units, clips):
        if c is None:
            continue
        if c.joined and out:
            out[-1] = (out[-1][0] + (u.key,), out[-1][1] + [c])
        else:
            out.append(((u.key,), [c]))
    return out


def reuse(units: list[Unit], stock: Stock, redo: set[str]) -> list[Clip | None]:
    """Oldingi audiodan o'zgarmagan gaplarni oladi: faqat yangi yoki "Qayta" bosilgan gap o'qitiladi."""
    left = list(stock)
    out: list[Clip | None] = [None] * len(units)
    i = 0
    while i < len(units):
        for n, (keys, clips) in enumerate(left):
            span = units[i:i + len(keys)]
            if tuple(u.key for u in span) != keys or redo & set(keys) or any(u.pause is not None for u in span[:-1]):
                continue
            out[i:i + len(keys)] = clips
            left.pop(n)
            i += len(keys)
            break
        else:
            i += 1
    # pauza bilan bo'lingan gap butunligicha o'qitiladi: yolg'iz qolgan ikki so'z begona ohangda chiqadi
    tied = [n for n in range(len(units) - 1) if half(units[n], units[n + 1]) or (out[n + 1] and out[n + 1].joined)]
    for n in tied + tied[::-1]:
        if out[n] is None or out[n + 1] is None:
            out[n] = out[n + 1] = None
    return out


FIT = (0.85, 1.25)           # berilgan soniyaga sig'dirishda tezlikning tabiiy eshitiladigan chegarasi


async def render(text: str, engine_name: str = "gemini", voice: str | None = None, *, dialog: bool | None = None,
                 speakers: dict[str, str] | None = None, style: str | None = None, speed: float = 1.0,
                 pitch: float = 0.0, seconds: float | None = None, read_numbers: bool = True,
                 lexicon: dict[str, str] | None = None, music: bytes | None = None, music_volume: float = 0.25,
                 max_chars: int = 20000, stock: Stock | None = None, redo: set[str] | None = None,
                 on_progress=None, check: bool = True, keep: Stock | None = None, fresh_ok: bool = True,
                 wav: str | None = None) -> Render:
    """Matn -> tayyor audio. on_progress(tayyor belgilar, jami belgilar, bosqich).

    stock - oldingi audiodagi gaplar: o'zgarmagani qayta o'qitilmaydi. keep - ro'yxat: ish yarmida to'xtasa ham
    tayyor gaplar shu yerda qoladi. fresh_ok=False - faqat tayyor gaplardan yig'iladi, Google'ga so'rov ketmaydi.
    wav - yo'l: mp3 qaytarilmaydi, o'sha faylga WAV yoziladi.
    """
    engine = get_engine(engine_name)
    if not engine.available():
        raise TTSError(f"{engine.label} uchun {engine.needs_key} sozlanmagan", "no_key")
    if len(text or "") > max_chars:
        raise TTSError(f"Matn {max_chars:,} belgidan oshmasin.".replace(",", " "), "text")
    voices = await engine.voices()
    default = voice or await engine.default_voice()
    plan = make_plan(text, voices, default, dialog=dialog, speakers=speakers, style=style, read_numbers=read_numbers,
                     lexicon=lexicon, salt=engine_name)
    units = plan.units
    clips = reuse(units, stock or [], redo or set())
    need = [i for i, c in enumerate(clips) if c is None]
    total = sum(len(u.text) for u in units)
    ready = [total - sum(len(units[i].text) for i in need)]
    if need and not fresh_ok:
        raise TTSError("Bu audioning bo\u02bblaklari saqlanmagan. Qayta ovozlashtiring.", "gone")

    def done(ids: list[int], got: list[Clip]) -> None:
        ready[0] += sum(len(units[need[i]].text) for i in ids)
        for i, clip in zip(ids, got):
            clips[need[i]] = clip
        if keep is not None:
            keep[:] = make_stock(units, clips)
        if on_progress:
            on_progress(min(ready[0], total), total, "ovoz")

    if on_progress:
        on_progress(ready[0], total, "ovoz")
    if need:
        for i, clip in zip(need, await engine.speak(_context(units, need), done, check)):
            clips[i] = clip
    if on_progress:
        on_progress(total, total, "yigish")
    track = await asyncio.to_thread(assemble, units, clips, plan.lead)
    notes: list[dict] = []
    if seconds:
        extra = MUSIC_TAIL if music else 0.0                       # so'ralgan soniya - faylning o'zi, musiqa dumi bilan
        wanted = track.seconds / max(1.0, seconds - extra)
        speed = min(max(wanted, FIT[0]), FIT[1])
        real = track.seconds / speed + extra
        if abs(real - seconds) >= 0.5:
            notes.append({"code": "fit", "text": f"{_sec(seconds)} soniya so\u02bbralgan edi, {_sec(real)} soniya chiqdi. "
                          + ("Matnni qisqartiring." if wanted > speed else "Matn qo\u02bbshing yoki pauzalarni uzaytiring.")})
    speed = max(0.5, min(2.0, speed))
    audio, length = await master(track.pcm, RATE, speed=speed, pitch=pitch, music=music, music_volume=music_volume,
                                 wav=wav)
    notes += _notes(units, clips)
    return Render(audio, length, plan, clips, track, [(a / speed, b / speed) for a, b in track.spans],
                  [(a / speed, b / speed, t) for a, b, t in track.captions], speed, len(need), notes)


def _sec(value: float) -> str:
    """14.24 -> "14,2", 30.0 -> "30"."""
    return f"{value:.1f}".removesuffix(".0").replace(".", ",")


def _context(units: list[Unit], need: list[int]) -> list[Unit]:
    """O'qitiladigan gaplar. Orada tayyor gap qolgan bo'lsa, ular ketma-ket emasligi pauza bilan bildiriladi."""
    out = []
    for n, i in enumerate(need):
        u = replace(units[i])
        if n + 1 < len(need) and need[n + 1] != i + 1 and u.pause is None:
            u.pause = 500
        out.append(u)
    return out


def _notes(units: list[Unit], clips: list[Clip]) -> list[dict]:
    """Foydalanuvchiga halol ogohlantirish: tekshiruvdan o'tmagan gaplar va zaxira model."""
    out = []
    for u, c in zip(units, clips):
        if c.faults:
            what = [f for f in dict.fromkeys(c.faults) if f != LOST or not c.missing]
            if LOST in c.faults and c.missing:
                what.insert(0, f"\u00ab{' '.join(c.missing[:4])}\u00bb aniq eshitilmadi")
            out.append({"code": "check", "key": u.key, "text": f"\u00ab{u.source[:40]}\u00bb qatorida {', '.join(what)}. "
                                                                "Eshitib ko\u02bbring, kerak bo\u02bblsa yonidagi aylana belgisini bosing."})
    if settings.GEMINI_TTS_FALLBACK and any(c.model == settings.GEMINI_TTS_FALLBACK for c in clips):
        out.append({"code": "fallback", "text": "Asosiy xizmatning bugungi limiti tugagani uchun zaxira xizmat ishlatildi: "
                                                "ovoz sal soddaroq bo\u02bblishi mumkin."})
    return out


async def render_script(text: str, engine_name: str, voice: str | None = None, *, dialog: bool = False,
                        speaker_voices: dict[str, str] | None = None, speed: float = 1.0, read_numbers: bool = True,
                        music: bytes | None = None, music_volume: float = 0.25, max_chars: int = 20000,
                        pitch: float = 0.0, style: str | None = None, check: bool = True) -> Render:
    """Tashqi API uchun qisqa yo'l: bitta chaqiruv - tayyor audio."""
    return await render(text, engine_name, voice, dialog=dialog, speakers=speaker_voices, speed=speed, style=style,
                        read_numbers=read_numbers, music=music, music_volume=music_volume, max_chars=max_chars,
                        pitch=pitch, check=check)


# ---------------------------------------------------------------- telefon uchun
_CACHE: OrderedDict[tuple, np.ndarray] = OrderedDict()


async def speak_pcm(text: str, engine_name: str, voice: str | None, rate: int = 8000, speed: float = 1.0) -> np.ndarray:
    """Bitta javob jumlasini telefon formatidagi PCM ga aylantiradi (ohang teglari ishlaydi)."""
    key = (engine_name, voice, text, rate, speed)
    if key in _CACHE:
        _CACHE.move_to_end(key)
        return _CACHE[key]
    engine = get_engine(engine_name)
    v = voice or await engine.default_voice()
    groups: list = []
    for seg in parse_script(text).segments:
        if seg.kind == "pause":
            groups.append(seg)
            continue
        if seg.kind == "text":
            seg.text = normalize(seg.text)
        if groups and isinstance(groups[-1], list):
            groups[-1].append(seg)
        else:
            groups.append([seg])
    out: list[np.ndarray] = []
    for g in groups:
        if isinstance(g, list):
            pcm = await engine.decode(await engine.synth_line(g, v, SynthOptions(speed=speed)))
            out.append(await resample(pcm, RATE, rate, speed if engine.name == "gemini" else 1.0))
        else:
            out.append(np.zeros(int(rate * g.ms / 1000), np.int16))
    pcm = np.concatenate(out) if out else np.zeros(0, np.int16)
    _CACHE[key] = pcm
    if len(_CACHE) > 300:
        _CACHE.popitem(last=False)
    return pcm
