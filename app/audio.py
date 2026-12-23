"""Audio yordamchilari: ffmpeg orqali dekodlash/kodlash, mu-law, VAD, musiqa aralashtirish."""
from __future__ import annotations

import asyncio
import io
import os
import re
import subprocess
import tempfile
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO

import numpy as np

from .config import settings
from .scene import AMBIENCE, ambience_file, effect_seconds, effects_track

FFMPEG = os.environ.get("FFMPEG_BIN", "ffmpeg")
QUIET = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}       # Windows'da qora oyna chiqmasin

# ElevenLabs/Edge kabi dvigatellar uchun "taqlid" effektlari (faqat haqiqiy emotsiyasi yo'q dvigatelda)
FX_FILTERS = {
    "whisper": "highpass=f=350,lowpass=f=7500,volume=0.55",
    "shout": "acompressor=threshold=0.08:ratio=5:attack=5:release=60,volume=1.5,alimiter=limit=0.95",
}


class AudioError(RuntimeError):
    pass


BIG = 4 << 20            # bundan katta audio ffmpeg'ga fayl orqali beriladi


def to_float(pcm: np.ndarray) -> np.ndarray:
    return pcm.astype(np.float32) / 32768


def to_int16(x: np.ndarray) -> np.ndarray:
    return (np.clip(x, -1, 32767 / 32768) * 32768).round().astype(np.int16)


def _raw(x: np.ndarray) -> memoryview | bytes:
    """Massivning o'zi, nusxasiz (bo'sh massivni memoryview qabul qilmaydi)."""
    return memoryview(np.ascontiguousarray(x)).cast("B") if len(x) else b""


def _spool(pieces: list) -> IO[bytes] | None:
    """Vaqtinchalik fayl. Katta audio quvurga yozilsa, xotirada uning ikkinchi nusxasi paydo bo'ladi, faylda esa yo'q."""
    file = None
    try:
        file = tempfile.TemporaryFile()
        for piece in pieces:
            file.write(piece)
        file.flush()
        return file
    except OSError:                                    # diskda joy yo'q: quvur orqali beriladi
        if file:
            file.close()
        return None


async def _ffmpeg(args: list[str], data=None, timeout: float = 120, level: str = "error") -> tuple[bytes, str]:
    """ffmpeg'ni ishga tushirib, natija va hisobotini (stderr) qaytaradi. data - baytlar, bo'laklar ro'yxati yoki fayl."""
    own = file = None
    if hasattr(data, "fileno"):
        file, data = data, None
    elif data is not None:
        pieces = data if isinstance(data, list) else [data]
        if sum(len(p) for p in pieces) > BIG:
            own = file = await asyncio.to_thread(_spool, pieces)
        data = None if file else b"".join(pieces)
    try:
        if file:
            file.seek(0)
        proc = await asyncio.create_subprocess_exec(
            FFMPEG, "-hide_banner", "-nostats", "-loglevel", level, *args,
            stdin=file or (asyncio.subprocess.DEVNULL if data is None else asyncio.subprocess.PIPE),
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, **QUIET)
        try:
            out, err = await asyncio.wait_for(proc.communicate(data), timeout=timeout)
        except asyncio.TimeoutError:
            proc.kill()
            raise AudioError("ffmpeg vaqti tugadi")
        except asyncio.CancelledError:                 # ish to'xtatildi: jarayon ortda qolib ketmasin
            proc.kill()
            raise
    finally:
        if own:
            own.close()
    report = err.decode(errors="ignore")
    if proc.returncode != 0:
        raise AudioError("ffmpeg xatosi: " + report[-400:])
    return out, report


async def _run_ffmpeg(args: list[str], data=None, timeout: float = 120) -> bytes:
    return (await _ffmpeg(args, data, timeout))[0]


# Mehmon yuborgan fayl faqat haqiqiy audio/video bo'lishi mumkin: pleylist (HLS, concat) orqali serverdagi boshqa
# fayllarni yoki tashqi manzillarni o'qitib bo'lmaydi.
_SAFE = ["-format_whitelist", "mp3,wav,mov,mp4,m4a,3gp,3g2,mj2,ogg,flac,aac,matroska,webm,aiff,asf,amr,caf,w64"]


async def decode_to_pcm(data: bytes, rate: int, fmt: str | None = None, filters: str | None = None) -> np.ndarray:
    """Istalgan audio (mp3/wav/ogg/webm yoki xom PCM) -> int16 mono numpy massiv."""
    args: list[str] = []
    if fmt and fmt.startswith("pcm_s16le_"):
        src_rate = int(fmt.rsplit("_", 1)[1])
        args += ["-f", "s16le", "-ar", str(src_rate), "-ac", "1"]
    else:
        args += _SAFE
    args += ["-i", "pipe:0"]
    if filters:
        args += ["-af", filters]
    args += ["-f", "s16le", "-acodec", "pcm_s16le", "-ac", "1", "-ar", str(rate), "pipe:1"]
    out = await _run_ffmpeg(args, data)
    return np.frombuffer(out, dtype=np.int16).copy()


async def voice_fx(pcm: np.ndarray, rate: int, semitones: float = 0.0, tremor: bool = False) -> np.ndarray:
    """Ovoz tonini o'zgartiradi (yo'g'on <-> ingichka), davomiylik saqlanadi. tremor - keksa ovoz titrog'i."""
    filters = []
    semitones = max(-8.0, min(8.0, semitones))
    if abs(semitones) >= 0.05 and len(pcm):
        p = 2 ** (semitones / 12)
        filters += [f"asetrate={rate * p:.0f}", f"aresample={rate}", f"atempo={1 / p:.5f}"]
    if tremor:
        filters += ["vibrato=f=5.5:d=0.15", "tremolo=f=6:d=0.15"]
    if not filters or not len(pcm):
        return pcm
    return await decode_to_pcm(pcm.tobytes(), rate, f"pcm_s16le_{rate}", ",".join(filters))


async def encode_mp3(pcm: np.ndarray, rate: int, bitrate: str = "192k", loudnorm: bool = True) -> bytes:
    args = ["-f", "s16le", "-ar", str(rate), "-ac", "1", "-i", "pipe:0"]
    if loudnorm and len(pcm) > rate // 2:
        args += ["-af", "loudnorm=I=-16:TP=-1.5:LRA=11"]
    args += ["-ar", str(rate), "-b:a", bitrate, "-f", "mp3", "pipe:1"]
    return await _run_ffmpeg(args, pcm.astype(np.int16).tobytes())


def encode_wav(pcm: np.ndarray, rate: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.astype(np.int16).tobytes())
    return buf.getvalue()


def read_wav(data: bytes, rate: int) -> np.ndarray | None:
    """Oddiy WAV (16 bit, mono, kerakli chastota) - ffmpeg'siz, tez. Boshqacha bo'lsa None."""
    try:
        with wave.open(io.BytesIO(data)) as w:
            if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (1, 2, rate):
                return None
            return np.frombuffer(w.readframes(w.getnframes()), np.int16).copy()
    except (wave.Error, EOFError, ValueError):
        return None


def silence(ms: int, rate: int) -> np.ndarray:
    return np.zeros(int(rate * ms / 1000), dtype=np.int16)


def trim_silence(pcm: np.ndarray, rate: int, threshold: int = 300, keep_ms: int = 40) -> np.ndarray:
    """Boshidagi va oxiridagi ortiqcha jimlikni kesadi (bo'laklar orasidagi uzilishlarni kamaytiradi)."""
    if len(pcm) == 0:
        return pcm
    idx = np.flatnonzero(np.abs(pcm.astype(np.int32)) > threshold)
    if len(idx) == 0:
        return pcm[:0]
    keep = int(rate * keep_ms / 1000)
    return pcm[max(0, idx[0] - keep): min(len(pcm), idx[-1] + keep)]


# ---------------------------------------------------------------- yakuniy ishlov
LOUDNESS = -14.0        # LUFS: YouTube, Instagram, TikTok shu darajaga tenglaydi
MUSIC_TAIL = 1.5         # nutqdan keyin musiqa necha soniyada so'nadi
OUT_RATE = 48000        # video dasturlari uchun odatiy chastota


def _measured(report: str) -> float | None:
    """loudnorm hisobotidan umumiy balandlik (LUFS); jimlik bo'lsa None."""
    m = re.search(r'"input_i"\s*:\s*"(-?[\d.]+|-?inf)"', report)
    value = float(m[1]) if m else float("-inf")
    return value if value > -60 else None


async def loudness(source, rate: int = 24000, filters: str = "") -> float | None:
    """Umumiy balandlik, LUFS. source - audio fayl yo'li, mono massiv yoki o'sha massivning float32 baytlari (ochiq fayl)."""
    chain = ",".join(f for f in (filters, "loudnorm=I=-14:TP=-1:LRA=11:print_format=json") if f)
    if isinstance(source, str):
        args, data = ["-t", "600", "-i", source], None
    else:
        args = ["-f", "f32le", "-ar", str(rate), "-ac", "1", "-i", "pipe:0"]
        data = _raw(source.astype(np.float32, copy=False)) if isinstance(source, np.ndarray) else source
    _, report = await _ffmpeg([*args, "-vn", "-af", chain, "-f", "null", "-"], data, 300, "info")
    return _measured(report)


def _voice_chain(rate: int, speed: float, pitch: float) -> str:
    chain = ["highpass=f=55"]
    pitch = max(-8.0, min(8.0, pitch))
    if abs(pitch) >= 0.05:
        p = 2 ** (pitch / 12)
        chain += [f"asetrate={rate * p:.0f}", f"aresample={rate}"]
        speed = speed / p                                         # asetrate tezlikni ham o'zgartiradi: qaytaramiz
    while speed > 2.0:
        chain.append("atempo=2.0")
        speed /= 2.0
    while speed < 0.5:
        chain.append("atempo=0.5")
        speed /= 0.5
    if abs(speed - 1) > 0.002:
        chain.append(f"atempo={speed:.5f}")
    return ",".join(chain)


# Cho'qqilar 4 barobar chastotada cheklanadi: mp3 dan keyin ham xirillamaydi (-1 dB)
_LIMIT = "aresample=192000,alimiter=limit=0.86:attack=4:release=80:level=disabled,aresample=" + str(OUT_RATE)


@dataclass
class Scene:
    """Ovozdan alohida treklar: fon tovushi (yomg'ir, gulxan ...) va qisqa effektlar (qaysi soniyada, nomi)."""
    ambience: str | None = None
    volume: float = 0.3
    effects: list[tuple[float, str]] = field(default_factory=list)
    effects_volume: float = 0.6


def effects_end(effects: list[tuple[float, str]]) -> float:
    """Oxirgi effekt qachon tinadi, soniya."""
    return max((at + effect_seconds(name) for at, name in effects), default=0.0)


def scene_folder() -> Path:
    """Fon tovushlari keshi (hammasi 46 MB). Istalgan payt qayta yasaladi: umumiy serverda doimiy diskni egallamaydi."""
    return settings.DATA_DIR / "sahna" if settings.PERSONAL else Path(tempfile.gettempdir()) / "ovoz-sahna"


async def master(voice: np.ndarray, rate: int, *, speed: float = 1.0, pitch: float = 0.0, music: bytes | None = None,
                 music_volume: float = 0.25, wav: str | None = None, scene: Scene | None = None,
                 only: str | None = None, volume: float = 0.0) -> tuple[bytes, float]:
    """Yakuniy fayl: aniq tezlik, video uchun balandlik (-14 LUFS), cho'qqilar cheklangan, ixtiyoriy fon musiqasi.

    Musiqa balandligi ovozga nisbatan o'lchanadi (0.25 - orqada, 1.0 - baland) va gapirilayotganda pasayadi.
    Qaytaradi: (mp3, davomiyligi soniyada). wav - yo'l: mp3 o'rniga o'sha faylga WAV yoziladi (xotirani to'ldirmaydi).
    only="ovoz" - musiqa va fonsiz, only="fon" - xuddi shu aralashmaning ovozsiz qismi (alohida trek).
    volume - ovoz shu balandlikdan necha dB yuqori yoki past.
    """
    if only == "ovoz":
        music = scene = None
    length = len(voice) / rate / speed
    data = _raw(voice.astype(np.float32, copy=False))
    if len(data) > BIG:                                           # uch marta o'qiladi: faylga bir marta yoziladi
        data = await asyncio.to_thread(_spool, [data]) or data
    try:
        return await _master(data, rate, length, _voice_chain(rate, speed, pitch), music, music_volume, wav, scene, only, volume)
    finally:
        if hasattr(data, "close"):
            data.close()


async def _master(data, rate: int, length: float, chain: str, music: bytes | None, music_volume: float,
                  wav: str | None, scene: Scene | None = None, only: str | None = None, volume: float = 0.0) -> tuple[bytes, float]:
    level = await loudness(data, rate, chain)
    gain = min(30.0, LOUDNESS - level) if level is not None else 0.0
    if level is not None:                                         # cheklagich balandlikni sal tushiradi: qoplaymiz
        real = await loudness(data, rate, f"{chain},volume={gain:.2f}dB,{_LIMIT}")
        gain += min(3.0, max(0.0, LOUDNESS - real)) if real is not None else 0.0
    gain += volume
    source = ["-f", "f32le", "-ar", str(rate), "-ac", "1", "-i", "pipe:0"]
    sink = ["-c:a", "pcm_s16le", "-f", "wav", "-y", wav] if wav else ["-c:a", "libmp3lame", "-b:a", "192k", "-f", "mp3", "pipe:1"]
    slow = max(300.0, length)                                     # soatlik audio besh daqiqada tayyor bo'lmasligi mumkin
    if not music and not scene:
        if only == "fon":
            raise AudioError("Bu audioda musiqa ham, fon tovushi ham yo\u02bbq.")
        out = await _run_ffmpeg([*source, "-af", f"{chain},volume={gain:.2f}dB,{_LIMIT}", "-ar", str(OUT_RATE), "-ac", "1",
                                 *sink], data, timeout=slow)
        return out, length
    ambient = scene.ambience if scene and scene.ambience in AMBIENCE else None
    pad = max(MUSIC_TAIL if music or ambient else 0.0, effects_end(scene.effects) - length if scene else 0.0)      # matn oxiridagi effekt uzilmaydi
    total = length + pad
    loop = f"aformat=sample_fmts=fltp:sample_rates={OUT_RATE}:channel_layouts=stereo,aloop=loop=-1:size=2e9,atrim=0:{total:.3f},asetpts=N/SR/TB"
    with tempfile.TemporaryDirectory() as tmp:
        inputs, mix = list(source), ["[wide]"]
        graph = [f"[0:a]{chain},volume={gain:.2f}dB,aresample={OUT_RATE},apad=pad_dur={pad}" + (",asplit=2[v][key]" if music else "[v]"),
                 "[v]pan=stereo|c0=c0|c1=c0" + (",volume=0" if only == "fon" else "") + "[wide]"]
        if music:
            path = os.path.join(tmp, "musiqa")
            with open(path, "wb") as f:
                f.write(music)
            own = await loudness(path)
            bed = LOUDNESS - 28 + 22 * max(0.0, min(1.0, music_volume))      # LUFS: 0.25 -> ovozdan 22 dB past
            lift = min(24.0, bed - own) if own is not None else -20.0
            graph += [f"[{len(mix)}:a]{loop},volume={lift + 5:.2f}dB,afade=t=in:d=0.6,afade=t=out:st={max(0.0, total - 1.8):.3f}:d=1.8[m]",
                      "[m][key]sidechaincompress=threshold=0.02:ratio=2.2:attack=30:release=450:makeup=1[bed]"]
            inputs += ["-i", path]
            mix.append("[bed]")
        if ambient:                                               # fon gapirilayotganda pasaymaydi: doim bir tekis eshitiladi
            path = str(await asyncio.to_thread(ambience_file, ambient, scene_folder()))
            own = await loudness(path)
            lift = LOUDNESS - 32 + 24 * max(0.0, min(1.0, scene.volume)) - (own if own is not None else -20.0)
            graph.append(f"[{len(mix)}:a]{loop},volume={lift:.2f}dB,afade=t=in:d=0.8,afade=t=out:st={max(0.0, total - 1.6):.3f}:d=1.6[amb]")
            inputs += ["-i", path]
            mix.append("[amb]")
        if scene and scene.effects:
            path = os.path.join(tmp, "effekt")
            await asyncio.to_thread(effects_track, scene.effects, total, path, rate)
            graph.append(f"[{len(mix)}:a]volume={-26 + 26 * max(0.0, min(1.0, scene.effects_volume)):.2f}dB,aresample={OUT_RATE},"
                         "pan=stereo|c0=c0|c1=c0[fx]")
            inputs += ["-f", "s16le", "-ar", str(rate), "-ac", "1", "-i", path]
            mix.append("[fx]")
        graph.append(f"{''.join(mix)}amix=inputs={len(mix)}:duration=first:normalize=0,{_LIMIT}[out]")
        out = await _run_ffmpeg([*inputs, "-filter_complex", ";".join(graph), "-map", "[out]", "-ar", str(OUT_RATE),
                                 "-ac", "2", *sink], data, timeout=slow)
    return out, total


async def resample(voice: np.ndarray, rate: int, to: int, speed: float = 1.0) -> np.ndarray:
    """int16 mono -> int16 boshqa chastotada (telefon uchun 8 kHz) yoki boshqa tezlikda (ohang o'zgarmaydi)."""
    if not len(voice):
        return np.zeros(0, np.int16)
    out = await _run_ffmpeg(["-f", "s16le", "-ar", str(rate), "-ac", "1", "-i", "pipe:0", "-af", _voice_chain(rate, speed, 0),
                             "-ar", str(to), "-ac", "1", "-f", "s16le", "pipe:1"], _raw(voice))
    return np.frombuffer(out, np.int16).copy()


async def encode_flac(pieces: list[np.ndarray], rate: int) -> bytes:
    """int16 mono bo'laklar -> bitta FLAC (yo'qotishsiz, saqlash uchun)."""
    return await _run_ffmpeg(["-f", "s16le", "-ar", str(rate), "-ac", "1", "-i", "pipe:0", "-c:a", "flac",
                              "-compression_level", "5", "-f", "flac", "pipe:1"], [_raw(p) for p in pieces], timeout=120)


async def to_opus(path: str, out: str) -> None:
    """Telegram ovozli xabari uchun: OGG ichida Opus, mono, 48 kHz."""
    await _run_ffmpeg(["-i", path, "-vn", "-map_metadata", "-1", "-ac", "1", "-ar", str(OUT_RATE), "-c:a", "libopus", "-b:a", "48k",
                       "-application", "audio", "-f", "ogg", "-y", out], timeout=600)


async def mp3_to_wav(path: str, wav: str) -> None:
    await _run_ffmpeg(["-i", path, "-ar", str(OUT_RATE), "-c:a", "pcm_s16le", "-f", "wav", "-y", wav], timeout=300)


async def clean_music(data: bytes, limit: int = 600) -> tuple[bytes, float]:
    """Yuklangan fayl haqiqatan musiqami: tekshirib, bir xil ko'rinishga (mp3, 48 kHz) keltiradi. (fayl, soniya)."""
    with tempfile.TemporaryDirectory() as tmp:
        path, out = os.path.join(tmp, "fayl"), os.path.join(tmp, "musiqa.mp3")
        with open(path, "wb") as f:
            f.write(data)
        try:
            await _run_ffmpeg([*_SAFE, "-t", str(limit), "-i", path, "-map", "0:a:0", "-vn", "-map_metadata", "-1", "-ar", str(OUT_RATE),
                               "-ac", "2", "-c:a", "libmp3lame", "-b:a", "160k", "-f", "mp3", "-y", out], timeout=120)
            with open(out, "rb") as f:
                ready = f.read()
        except (AudioError, OSError):
            raise AudioError("Bu fayl musiqa emas yoki buzilgan. MP3, WAV yoki M4A tanlang.")
    seconds = len(ready) * 8 / 160000
    if seconds < 0.5:
        raise AudioError("Musiqa juda qisqa. Kamida yarim soniyalik fayl tanlang.")
    return ready, seconds


# ---------------------------------------------------------------- G.711 mu-law
_BIAS, _CLIP = 0x84, 32635


def _build_ulaw_decode_table() -> np.ndarray:
    table = np.zeros(256, dtype=np.int16)
    for i in range(256):
        u = ~i & 0xFF
        sign = u & 0x80
        exponent = (u >> 4) & 0x07
        mantissa = u & 0x0F
        sample = ((mantissa << 3) + _BIAS) << exponent
        sample -= _BIAS
        table[i] = -sample if sign else sample
    return table


_ULAW_DECODE = _build_ulaw_decode_table()


def ulaw_decode(data: bytes) -> np.ndarray:
    return _ULAW_DECODE[np.frombuffer(data, dtype=np.uint8)]


def ulaw_encode(pcm: np.ndarray) -> bytes:
    x = pcm.astype(np.int32)
    sign = np.where(x < 0, 0x80, 0)
    x = np.minimum(np.abs(x), _CLIP) + _BIAS
    exponent = np.floor(np.log2(x)).astype(np.int32) - 7
    exponent = np.clip(exponent, 0, 7)
    mantissa = (x >> (exponent + 3)) & 0x0F
    u = ~(sign | (exponent << 4) | mantissa) & 0xFF
    return u.astype(np.uint8).tobytes()


# ---------------------------------------------------------------- VAD
@dataclass
class VADConfig:
    rate: int = 8000
    frame_ms: int = 20
    start_frames: int = 4          # 80 ms nutq -> gap boshlandi
    end_silence_ms: int = 700      # 0.7 s jimlik -> gap tugadi
    min_speech_ms: int = 250
    max_utterance_ms: int = 20000
    preroll_ms: int = 240
    margin_db: float = 11.0        # shovqin darajasidan qancha baland bo'lsa nutq
    min_db: float = -48.0


class VAD:
    """Energiyaga asoslangan, moslashuvchan shovqin darajali oddiy nutq detektori.

    feed() har bir freym uchun hodisalar ro'yxatini qaytaradi:
      ("start", None) - gap boshlandi
      ("end", pcm)    - gap tugadi (to'liq gap audio bilan)
    """

    def __init__(self, cfg: VADConfig | None = None):
        self.cfg = cfg or VADConfig()
        self.noise_db = -60.0
        self.in_speech = False
        self.speech_run = 0
        self.speech_frames = 0         # gap ichidagi haqiqiy nutq freymlari (preroll hisobga kirmaydi)
        self.silence_ms = 0
        self.buf: list[np.ndarray] = []
        self.pre: list[np.ndarray] = []
        self.extra_margin_db = 0.0     # bot gapirayotganda yuqoriroq chegara (aks-sado uchun)

    @staticmethod
    def level_db(frame: np.ndarray) -> float:
        if len(frame) == 0:
            return -100.0
        rms = float(np.sqrt(np.mean(frame.astype(np.float64) ** 2)))
        return 20 * np.log10(max(rms, 1.0) / 32768.0)

    def is_speech(self, db: float) -> bool:
        return db > max(self.noise_db + self.cfg.margin_db + self.extra_margin_db, self.cfg.min_db)

    def feed(self, frame: np.ndarray) -> list[tuple[str, np.ndarray | None]]:
        cfg, events = self.cfg, []
        db = self.level_db(frame)
        speech = self.is_speech(db)
        if not speech:  # shovqin darajasini sekin kuzatamiz
            alpha = 0.05 if db > self.noise_db else 0.3
            self.noise_db = (1 - alpha) * self.noise_db + alpha * db
        if not self.in_speech:
            self.pre.append(frame)
            max_pre = max(1, cfg.preroll_ms // cfg.frame_ms)
            if len(self.pre) > max_pre:
                self.pre.pop(0)
            self.speech_run = self.speech_run + 1 if speech else 0
            if self.speech_run >= cfg.start_frames:
                self.in_speech = True
                self.speech_frames = self.speech_run
                self.silence_ms = 0
                self.buf = list(self.pre)
                self.pre = []
                events.append(("start", None))
            return events
        self.buf.append(frame)
        self.silence_ms = 0 if speech else self.silence_ms + cfg.frame_ms
        if speech:
            self.speech_frames += 1
        total_ms = len(self.buf) * cfg.frame_ms
        if self.silence_ms >= cfg.end_silence_ms or total_ms >= cfg.max_utterance_ms:
            pcm = np.concatenate(self.buf) if self.buf else np.zeros(0, np.int16)
            speech_ms = self.speech_frames * cfg.frame_ms
            self.in_speech, self.speech_run, self.speech_frames, self.buf = False, 0, 0, []
            if speech_ms >= cfg.min_speech_ms:
                events.append(("end", pcm))
            else:
                events.append(("noise", None))
        return events

    def reset(self) -> None:
        self.in_speech, self.speech_run, self.speech_frames, self.silence_ms = False, 0, 0, 0
        self.buf, self.pre = [], []


def frames(pcm: np.ndarray, rate: int = 8000, frame_ms: int = 20):
    n = rate * frame_ms // 1000
    for i in range(0, len(pcm) - n + 1, n):
        yield pcm[i:i + n]
