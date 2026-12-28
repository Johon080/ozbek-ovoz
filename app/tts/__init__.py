"""Ovoz dvigatellari ro'yxati va ssenariyni (ohangli, dialogli) tayyor audioga aylantirish."""
from __future__ import annotations

import asyncio
import contextlib
import logging
import secrets
from collections import OrderedDict
from dataclasses import dataclass, field, replace

import numpy as np

from ..audio import MUSIC_TAIL, Scene, effects_end, master, resample
from ..config import settings
from ..emotions import parse_script
from ..listen import LOST, shown
from ..normalize import normalize
from . import saida
from .aisha import AishaEngine
from .base import RATE, AudioChunk, Clip, SynthOptions, TTSEngine, TTSError, Unit, Voice, close_http, half
from .breath import together
from .edge import EdgeEngine
from .elevenlabs import ElevenLabsEngine
from .gapiring import GapiringEngine
from .gemini import GeminiEngine
from .plan import Plan, find_dialog, make_plan, reading_changes
from .render import Track, assemble, make_srt

log = logging.getLogger("ozbek-ovoz.tts")

ALL_ENGINES: dict[str, TTSEngine] = {
    "gapiring": GapiringEngine(),
    "gemini": GeminiEngine(),
    "edge": EdgeEngine(),
    "elevenlabs": ElevenLabsEngine(),
    "aisha": AishaEngine(),
}
# ENABLED_ENGINES=gemini bo'lsa, saytda faqat Google ovozlari ko'rinadi
_enabled = [n.strip() for n in settings.ENABLED_ENGINES.split(",") if n.strip() in ALL_ENGINES]
ENGINES: dict[str, TTSEngine] = {n: ALL_ENGINES[n] for n in _enabled} or dict(ALL_ENGINES)
# Birinchi navbatda shu kompyuterdagi bepul ovoz; u o'rnatilmagan bo'lsa - ro'yxatdagi birinchi ishlaydigani
DEFAULT_ENGINE = next((n for n in ("gapiring", "edge") if n in ENGINES and ENGINES[n].available()),
                      next((n for n in ENGINES if n != "gapiring"), next(iter(ENGINES))))
if settings.CALL_TTS_ENGINE not in ENGINES:            # agent o'chirib qo'yilgan xizmat ovozida qolib ketmasin
    settings.CALL_TTS_ENGINE, settings.CALL_TTS_VOICE = DEFAULT_ENGINE, ""

__all__ = ["ENGINES", "ALL_ENGINES", "DEFAULT_ENGINE", "get_engine", "home", "render", "render_script", "speak_pcm", "TTSError",
           "Voice", "AudioChunk", "SynthOptions", "Clip", "Unit", "Plan", "Render", "close_http", "make_srt", "make_plan",
           "find_dialog", "reading_changes", "Stock", "make_stock", "reuse"]


def get_engine(name: str) -> TTSEngine:
    eng = ENGINES.get(name)
    if eng is None:
        raise TTSError(f"Noma\u02bclum dvigatel: {name}. Mavjudlari: {', '.join(ENGINES)}", "text")
    return eng


def home(*voices: str | None) -> str:
    """Tizimi yozilmagan so'rov qaysi dvigatelga: ovoz kimniki bo'lsa, o'shaniki; ovoz ham aytilmagan bo'lsa - standarti.

    Boshqa dasturlar ko'pincha faqat "voice": "Kore" deb yuboradi. Ularga jimgina boshqa odamning ovozi chiqmasin."""
    return next((n for v in voices if v for n, e in ENGINES.items() if e.owns(v)), DEFAULT_ENGINE)


LONG = 240                                           # soniya: kam xotirali serverda shundan uzun audio yakka yig'iladi, model xotirada turmaydi
_one = asyncio.Lock()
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


def reuse(units: list[Unit], stock: Stock, redo: set[str], alone: bool = False) -> list[Clip | None]:
    """Oldingi audiodan o'zgarmagan gaplarni oladi: faqat yangi yoki "Qayta" bosilgan gap o'qitiladi.

    alone - dvigatel gaplarni o'zi guruhlab o'qiydi (lokal model): pauza bilan bo'lingan gapning ikkinchi yarmi o'z joyida qoladi."""
    left = list(stock)
    out: list[Clip | None] = [None] * len(units)
    i = 0
    while i < len(units):
        for n, (keys, clips) in enumerate(left):
            span = units[i:i + len(keys)]
            if tuple(u.key for u in span) != keys or redo & set(keys) or any(u.pause is not None for u in span[:-1]):
                continue
            if alone and not all(map(together, span, span[1:])):       # ikkinchisiga tezlik yoki pauza qo'yilgan: bitta ovozda bo'lmaydi
                continue
            out[i:i + len(keys)] = clips
            left.pop(n)
            i += len(keys)
            break
        else:
            i += 1
    # pauza bilan bo'lingan gap butunligicha o'qitiladi: yolg'iz qolgan ikki so'z begona ohangda chiqadi
    tied = [n for n in range(len(units) - 1)
            if (not alone and half(units[n], units[n + 1])) or (out[n + 1] and out[n + 1].joined)]
    for n in tied + tied[::-1]:
        if out[n] is None or out[n + 1] is None:
            out[n] = out[n + 1] = None
    return out


def keep_as_was(units: list[Unit], lines: list[dict]) -> None:
    """Saqlangan audioning gaplari o'sha paytdagi kaliti va uslubini oladi (lines - uning meta["lines"] i).

    Kalit uslub va modeldan hisoblanadi: odatdagi uslub yoki model keyin almashgan bo'lsa ham eski audioning tayyor gaplari
    topiladi. Matn yoki ovoz boshqa bo'lsa, hech narsa o'zgarmaydi."""
    if len(lines) == len(units) and all(u.source == x["text"] and u.voice == x["voice"] for u, x in zip(units, lines)):
        for u, x in zip(units, lines):
            u.key, u.emotion = x["key"], x.get("emotion")


FIT = (0.85, 1.25)           # berilgan soniyaga sig'dirishda tezlikning tabiiy eshitiladigan chegarasi


async def render(text: str, engine_name: str = "gemini", voice: str | None = None, *, dialog: bool | None = None,
                 speakers: dict[str, str] | None = None, style: str | None = None, speed: float = 1.0,
                 pitch: float = 0.0, seconds: float | None = None, read_numbers: bool = True,
                 lexicon: dict[str, str] | None = None, music: bytes | None = None, music_volume: float = 0.25,
                 max_chars: int | None = None, stock: Stock | None = None, redo: set[str] | None = None,
                 on_progress=None, check: bool = True, keep: Stock | None = None, fresh_ok: bool = True,
                 wav: str | None = None, model: str | None = None, pace: str | None = None, timbre: float | None = None,
                 ambience: str | None = None, ambience_volume: float = 0.3, effects_volume: float = 0.6,
                 voice_volume: float = 0.0, only: str | None = None, lines: list[dict] | None = None,
                 talaffuz: str | None = None) -> Render:
    """Matn -> tayyor audio. on_progress(tayyor belgilar, jami belgilar, bosqich).

    stock - oldingi audiodagi gaplar: o'zgarmagani qayta o'qitilmaydi. keep - ro'yxat: ish yarmida to'xtasa ham
    tayyor gaplar shu yerda qoladi. fresh_ok=False - faqat tayyor gaplardan yig'iladi, Google'ga so'rov ketmaydi.
    wav - yo'l: mp3 qaytarilmaydi, o'sha faylga WAV yoziladi.

    pitch va timbre - ton va tembr alohida (yarim ton). timbre berilmasa, eski usul: tembr ton bilan birga suriladi.
    model, pace - model tanlash va sur'at (shuni biladigan dvigatelda). ambience - fon tovushi (app/scene.py).
    voice_volume - ovoz odatdagidan necha dB baland yoki past; musiqa va fon o'z joyida qoladi.
    only - bitta trek: "ovoz" (musiqa va fonsiz), "fon" (ovozsiz), "asl" (ishlov berilmagan ovoz).
    lines - saqlangan audioning gaplari: o'sha audio qayta yig'ilganda yoki bitta gapi qayta o'qilganda (keep_as_was).
    talaffuz - "diktor" yoki "toshkent" (app/talaffuz.py).
    """
    engine = get_engine(engine_name)
    limit = max_chars or engine.max_chars
    if len(text or "") > limit:
        raise TTSError(f"Matn {limit:,} belgidan oshmasin.".replace(",", " "), "text")
    voices = await engine.voices() + engine.missing()
    default = voice or await engine.default_voice()
    plan = make_plan(text, voices, default, dialog=dialog, speakers=speakers, style=engine.style(style) if style else None,
                     read_numbers=read_numbers or engine.local,      # lokal modellar raqamni o'zi o'qiy olmaydi
                     lexicon=lexicon, salt=engine_name, dialect=engine.dialect, pace=pace, model=model or "", talaffuz=talaffuz)
    units = plan.units
    keep_as_was(units, lines or [])
    clips = reuse(units, stock or [], redo or set(), engine.local)
    need = [i for i, c in enumerate(clips) if c is None]
    for name in {units[i].voice for i in need} if fresh_ok else ():      # tayyor gaplar uchun ovozning o'zi kerak emas
        engine.ready(model, name)
    before = {keys[0]: clips[0].model for keys, clips in stock or []}
    for i in need:
        if units[i].key in (redo or ()):                           # "Qayta" bosilgan: boshqacha o'qilsin
            units[i].take = _take(before.get(units[i].key, ""))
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
    notes: list[dict] = []
    async with _calm(settings.TIGHT and sum(len(c.pcm) for c in clips) > LONG * RATE):
        plain = only == "asl"
        if plain:
            music, ambience = None, None
        ready_clips = clips if plain else await engine.finish(units, clips, *((pitch, timbre) if timbre is not None else ()))
        track = await asyncio.to_thread(assemble, units, ready_clips, plan.lead, not plain)
        if timbre is not None or plain:
            pitch = 0.0
        if seconds:
            effects = sound_effects(plan, track)                       # so'ralgan soniya - faylning o'zi: musiqa va effekt dumi bilan
            extra = max(MUSIC_TAIL if music or ambience else 0.0, effects_end(effects) - track.seconds)
            wanted = track.seconds / max(1.0, seconds - extra)
            speed = min(max(wanted, FIT[0]), FIT[1])
            real = track.seconds / speed + extra
            if abs(real - seconds) >= 0.5:
                notes.append({"code": "fit", "text": f"{_sec(seconds)} soniya so\u02bbralgan edi, {_sec(real)} soniya chiqdi. "
                              + ("Matnni qisqartiring." if wanted > speed else "Matn qo\u02bbshing yoki pauzalarni uzaytiring.")})
        speed = 1.0 if plain else max(0.5, min(2.0, speed))
        effects = [] if plain else sound_effects(plan, track, speed)
        audio, length = await master(track.pcm, RATE, speed=speed, pitch=pitch, music=music, music_volume=music_volume, wav=wav,
                                     scene=Scene(ambience, ambience_volume, effects, effects_volume) if ambience or effects else None,
                                     only=None if plain else only, volume=0.0 if plain else voice_volume)
    notes += [*_notes(units, clips), *engine.remarks(units)]
    return Render(audio, length, plan, clips, track, [(a / speed, b / speed) for a, b in track.spans],
                  [(a / speed, b / speed, t) for a, b, t in track.captions], speed, len(need), notes)


@contextlib.asynccontextmanager
async def _calm(needed: bool):
    """Kam xotirali serverda uzun audio yakka yig'iladi va shu payt hech bir model xotirada turmaydi: birgalikda ular sig'masdi."""
    async with contextlib.AsyncExitStack() as stack:
        if needed:
            await stack.enter_async_context(_one)
            for e in ENGINES.values():
                await stack.enter_async_context(e.asleep())
        yield


def sound_effects(plan: Plan, track: Track, speed: float = 1.0) -> list[tuple[float, str]]:
    """[effekt: ...] belgilari qaysi soniyada chalinadi."""
    out = [(0.05 + ms / 1000, name) for ms, name in plan.intro]
    for unit, (_, end) in zip(plan.units, track.spans):
        out += [(end + ms / 1000, name) for ms, name in unit.effects]
    return [(at / speed, name) for at, name in out]


def _take(model: str) -> int:
    """Yangi urinish raqami. Saidada boshqacha o'qishlar soni sanoqli: ketma-ket ikki marta bir xili chiqmaydi."""
    seed = model.rpartition(":")[2]
    while True:
        take = secrets.randbelow(1 << 30) + 1
        if not seed.isdigit() or take % saida.VARIANTS != int(seed) % saida.VARIANTS:
            return take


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
                what.insert(0, f"\u00ab{' '.join(shown(c.missing[:4], u.text))}\u00bb aniq eshitilmadi")
            out.append({"code": "check", "key": u.key, "text": f"\u00ab{u.source[:40]}\u00bb qatorida {', '.join(what)}. "
                                                                "Eshitib ko\u02bbring, kerak bo\u02bblsa yonidagi aylana belgisini bosing."})
    if settings.GEMINI_TTS_FALLBACK and any(c.model == settings.GEMINI_TTS_FALLBACK for c in clips):
        out.append({"code": "fallback", "text": "Asosiy xizmatning bugungi limiti tugagani uchun zaxira xizmat ishlatildi: "
                                                "ovoz sal soddaroq bo\u02bblishi mumkin."})
    return out


async def render_script(text: str, engine_name: str, voice: str | None = None, *, dialog: bool = False,
                        speaker_voices: dict[str, str] | None = None, speed: float = 1.0, read_numbers: bool = True,
                        music: bytes | None = None, music_volume: float = 0.25, max_chars: int | None = None,
                        pitch: float = 0.0, style: str | None = None, check: bool = True) -> Render:
    """Tashqi API uchun qisqa yo'l: bitta chaqiruv - tayyor audio."""
    return await render(text, engine_name, voice, dialog=dialog, speakers=speaker_voices, speed=speed, style=style,
                        read_numbers=read_numbers, music=music, music_volume=music_volume, max_chars=max_chars,
                        pitch=pitch, check=check)


# ---------------------------------------------------------------- telefon uchun
_CACHE: OrderedDict[tuple, np.ndarray] = OrderedDict()


async def speak_pcm(text: str, engine_name: str, voice: str | None, rate: int = 8000, speed: float = 1.0) -> np.ndarray:
    """Bitta javob jumlasini telefon formatidagi PCM ga aylantiradi (ohang teglari ishlaydi)."""
    engine = get_engine(engine_name)
    want = voice or await engine.default_voice()
    who = await engine.phone_voice(want)
    try:
        return await _phone_line(engine, text, who, rate, speed)
    except TTSError as e:                                          # diktor aynan shu gapda to'xtagan bo'lishi mumkin
        other = await engine.phone_voice(want)
        if other == who:
            raise
        log.warning("telefon: %s o'rniga %s gapiradi: %s", who, other, e)
        return await _phone_line(engine, text, other, rate, speed)


async def _phone_line(engine: TTSEngine, text: str, v: str, rate: int, speed: float) -> np.ndarray:
    key = (engine.name, v, text, rate, speed)
    if key in _CACHE:
        _CACHE.move_to_end(key)
        return _CACHE[key]
    groups: list = []
    for seg in parse_script(text, dialect=engine.dialect).segments:
        if seg.kind == "effect":                                   # telefonda faqat ovoz
            continue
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
            out.append(await resample(pcm, RATE, rate, speed if engine.name in ("gemini", "gapiring") else 1.0))
        else:
            out.append(np.zeros(int(rate * g.ms / 1000), np.int16))
    pcm = np.concatenate(out) if out else np.zeros(0, np.int16)
    _CACHE[key] = pcm
    if len(_CACHE) > 300:
        _CACHE.popitem(last=False)
    return pcm
