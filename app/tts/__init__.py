"""Ovoz dvigatellari reestri va ssenariyni (emotsiyali, dialogli) to'liq audioga aylantirish."""
from __future__ import annotations

import asyncio
import re
from collections import OrderedDict
from dataclasses import dataclass

import numpy as np

from ..audio import FX_FILTERS, decode_to_pcm, encode_mp3, mix_music, silence, trim_silence, voice_fx
from ..emotions import Segment, parse_script, strip_tags
from ..normalize import cyr_to_lat, normalize
from .aisha import AishaEngine
from ..config import settings
from .base import AudioChunk, SynthOptions, TTSEngine, TTSError, Voice, close_http
from .edge import EdgeEngine
from .elevenlabs import ElevenLabsEngine
from .gemini import GeminiEngine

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

__all__ = ["ENGINES", "ALL_ENGINES", "DEFAULT_ENGINE", "get_engine", "render_script", "speak_pcm", "TTSError", "Voice", "AudioChunk",
           "SynthOptions", "close_http", "make_srt"]


def get_engine(name: str) -> TTSEngine:
    eng = ENGINES.get(name)
    if eng is None:
        raise TTSError(f"Noma'lum dvigatel: {name}. Mavjudlari: {', '.join(ENGINES)}")
    return eng


@dataclass
class RenderResult:
    audio: bytes
    srt: str
    duration: float
    text: str


def _fmt_ts(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def make_srt(items: list[tuple[float, float, str]], max_chars: int = 84) -> str:
    """(boshlanish, tugash, matn) ro'yxatidan SRT; uzun matnni gaplarga bo'lib vaqtni taqsimlaydi."""
    entries: list[tuple[float, float, str]] = []
    for start, end, text in items:
        text = text.strip()
        if not text:
            continue
        if len(text) <= max_chars:
            entries.append((start, end, text))
            continue
        pieces, cur = [], ""
        for word in re.split(r"(?<=[.!?…,;])\s+", text):
            if cur and len(cur) + len(word) + 1 > max_chars:
                pieces.append(cur)
                cur = word
            else:
                cur = (cur + " " + word).strip()
        if cur:
            pieces.append(cur)
        total = sum(len(p) for p in pieces) or 1
        t = start
        for p in pieces:
            d = (end - start) * len(p) / total
            entries.append((t, t + d, p))
            t += d
    return "\n".join(f"{i}\n{_fmt_ts(a)} --> {_fmt_ts(b)}\n{txt}\n" for i, (a, b, txt) in enumerate(entries, 1))


async def _decode_chunks(chunks: list[AudioChunk], rate: int, fx_allowed: bool, pitch: float = 0.0) -> np.ndarray:
    parts = []
    for c in chunks:
        filt = FX_FILTERS.get(c.fx) if (fx_allowed and c.fx) else None
        pcm = trim_silence(await decode_to_pcm(c.data, rate, c.fmt, filt), rate)
        parts.append(await voice_fx(pcm, rate, c.pitch + pitch, c.tremor))
    if not parts:
        return np.zeros(0, np.int16)
    gap = silence(60, rate)
    out = [parts[0]]
    for p in parts[1:]:
        out += [gap, p]
    return np.concatenate(out)


def _groups(segments: list[Segment]):
    """Pauza yoki qator/so'zlovchi almashganda bo'linadigan guruhlar."""
    cur: list[Segment] = []
    for seg in segments:
        if seg.kind == "pause":
            if cur:
                yield ("line", cur)
                cur = []
            yield ("pause", seg)
            continue
        if cur and (seg.line != cur[-1].line or seg.speaker != cur[-1].speaker):
            yield ("line", cur)
            cur = []
        cur.append(seg)
    if cur:
        yield ("line", cur)


async def _assign_voices(engine: TTSEngine, speakers: list[str], default_voice: str,
                         given: dict[str, str]) -> dict[str, str]:
    result = {k: v for k, v in given.items() if v}
    voices = await engine.voices()
    used = set(result.values())
    default_gender = next((v.gender for v in voices if v.id == default_voice), "")
    for i, spk in enumerate(speakers):
        if spk in result:
            continue
        if i == 0 and default_voice not in used:
            result[spk] = default_voice
        else:  # jinsi boshqacha, hali ishlatilmagan ovoz
            pick = next((v.id for v in voices if v.id not in used and v.gender and v.gender != default_gender), None)
            pick = pick or next((v.id for v in voices if v.id not in used), default_voice)
            result[spk] = pick
        used.add(result[spk])
    return result


async def render_script(text: str, engine_name: str, voice: str | None = None, *, dialog: bool = False,
                        speaker_voices: dict[str, str] | None = None, speed: float = 1.0,
                        read_numbers: bool = True, music: bytes | None = None, music_volume: float = 0.25,
                        rate: int = 44100, max_chars: int = 20000, pitch: float = 0.0) -> RenderResult:
    engine = get_engine(engine_name)
    if not engine.available():
        raise TTSError(f"{engine.label} uchun {engine.needs_key} sozlanmagan")
    text = cyr_to_lat(text or "")
    if len(text) > max_chars:
        raise TTSError(f"Matn {max_chars} belgidan oshmasin")
    script = parse_script(text, dialog, set((speaker_voices or {}).keys()))
    for seg in script.segments:
        if seg.kind == "text":
            seg.text = normalize(seg.text, read_numbers)
    if not any(s.kind == "text" and s.text for s in script.segments):
        raise TTSError("Matn bo'sh")
    default_voice = voice or await engine.default_voice()
    voice_map = await _assign_voices(engine, script.speakers, default_voice, speaker_voices or {})
    opts = SynthOptions(speed=max(0.5, min(2.0, speed)))
    fx_allowed = engine.emotion_support == "imitation"

    plan = list(_groups(script.segments))
    sem = asyncio.Semaphore(3)

    async def run_line(segs: list[Segment]) -> np.ndarray:
        v = voice_map.get(segs[0].speaker, default_voice) if segs[0].speaker else default_voice
        async with sem:
            chunks = await engine.synth_line(segs, v, opts)
        return await _decode_chunks(chunks, rate, fx_allowed, pitch)

    tasks = [asyncio.create_task(run_line(item)) if kind == "line" else None for kind, item in plan]
    try:
        await asyncio.gather(*[t for t in tasks if t is not None])
    except Exception:
        for t in tasks:
            if t is not None:
                t.cancel()
        raise

    timeline: list[np.ndarray] = []
    subs: list[tuple[float, float, str]] = []
    pos = 0
    prev_kind, prev_line = None, None
    for (kind, item), task in zip(plan, tasks):
        if kind == "pause":
            pcm = silence(item.ms, rate)
        else:
            pcm = task.result()
            if prev_kind == "line":  # qatorlar orasida tabiiy nafas
                gap = silence(120 if item[0].line == prev_line else 300, rate)
                timeline.append(gap)
                pos += len(gap)
            words = strip_tags(" ".join(s.text for s in item if s.kind == "text"))
            subs.append((pos / rate, (pos + len(pcm)) / rate, words))
            prev_line = item[-1].line
        timeline.append(pcm)
        pos += len(pcm)
        prev_kind = kind
    voice_pcm = np.concatenate(timeline) if timeline else np.zeros(0, np.int16)
    if music:
        voice_pcm = await mix_music(voice_pcm, rate, music, music_volume)
    mp3 = await encode_mp3(voice_pcm, rate)
    plain = "\n".join(s[2] for s in subs)
    return RenderResult(mp3, make_srt(subs), len(voice_pcm) / rate, plain)


# ---------------------------------------------------------------- telefon uchun
_CACHE: OrderedDict[tuple, np.ndarray] = OrderedDict()


async def speak_pcm(text: str, engine_name: str, voice: str | None, rate: int = 8000,
                    speed: float = 1.0) -> np.ndarray:
    """Bitta javob jumlasini telefon formatidagi PCM ga aylantiradi (emotsiya teglari ishlaydi)."""
    key = (engine_name, voice, text, rate, speed)
    if key in _CACHE:
        _CACHE.move_to_end(key)
        return _CACHE[key]
    engine = get_engine(engine_name)
    script = parse_script(cyr_to_lat(text))
    for seg in script.segments:
        if seg.kind == "text":
            seg.text = normalize(seg.text)
    v = voice or await engine.default_voice()
    opts = SynthOptions(speed=speed)
    out: list[np.ndarray] = []
    for kind, item in _groups(script.segments):
        if kind == "pause":
            out.append(silence(item.ms, rate))
        else:
            chunks = await engine.synth_line(item, v, opts)
            out.append(await _decode_chunks(chunks, rate, engine.emotion_support == "imitation"))
    pcm = np.concatenate(out) if out else np.zeros(0, np.int16)
    _CACHE[key] = pcm
    if len(_CACHE) > 300:
        _CACHE.popitem(last=False)
    return pcm
