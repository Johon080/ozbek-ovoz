"""Audio yordamchilari: ffmpeg orqali dekodlash/kodlash, mu-law, VAD, musiqa aralashtirish."""
from __future__ import annotations

import asyncio
import io
import os
import tempfile
import wave
from dataclasses import dataclass

import numpy as np

FFMPEG = os.environ.get("FFMPEG_BIN", "ffmpeg")

# ElevenLabs/Edge kabi dvigatellar uchun "taqlid" effektlari (faqat haqiqiy emotsiyasi yo'q dvigatelda)
FX_FILTERS = {
    "whisper": "highpass=f=350,lowpass=f=7500,volume=0.55",
    "shout": "acompressor=threshold=0.08:ratio=5:attack=5:release=60,volume=1.5,alimiter=limit=0.95",
}


class AudioError(RuntimeError):
    pass


async def _run_ffmpeg(args: list[str], data: bytes | None = None, timeout: float = 120) -> bytes:
    proc = await asyncio.create_subprocess_exec(
        FFMPEG, "-hide_banner", "-loglevel", "error", *args,
        stdin=asyncio.subprocess.PIPE if data is not None else asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    try:
        out, err = await asyncio.wait_for(proc.communicate(data), timeout=timeout)
    except asyncio.TimeoutError:
        proc.kill()
        raise AudioError("ffmpeg vaqti tugadi")
    if proc.returncode != 0:
        raise AudioError("ffmpeg xatosi: " + err.decode(errors="ignore")[-400:])
    return out


async def decode_to_pcm(data: bytes, rate: int, fmt: str | None = None, filters: str | None = None) -> np.ndarray:
    """Istalgan audio (mp3/wav/ogg/webm yoki xom PCM) -> int16 mono numpy massiv."""
    args: list[str] = []
    if fmt and fmt.startswith("pcm_s16le_"):
        src_rate = int(fmt.rsplit("_", 1)[1])
        args += ["-f", "s16le", "-ar", str(src_rate), "-ac", "1"]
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


async def mix_music(voice: np.ndarray, rate: int, music: bytes, music_volume: float = 0.25,
                    duck: bool = True) -> np.ndarray:
    """Fon musiqasini qo'shadi; ovoz paytida musiqa avtomatik pasayadi (ducking)."""
    with tempfile.TemporaryDirectory() as tmp:
        vpath, mpath = os.path.join(tmp, "v.wav"), os.path.join(tmp, "m.bin")
        with open(vpath, "wb") as f:
            f.write(encode_wav(voice, rate))
        with open(mpath, "wb") as f:
            f.write(music)
        dur = len(voice) / rate + 1.0
        music_chain = (f"[1:a]aformat=sample_fmts=fltp:sample_rates={rate}:channel_layouts=mono,"
                       f"aloop=loop=-1:size=2e9,atrim=0:{dur:.2f},volume={music_volume:.3f},"
                       f"afade=t=in:st=0:d=0.8,afade=t=out:st={max(0.0, dur - 1.5):.2f}:d=1.5[m]")
        if duck:
            graph = (music_chain + ";[0:a]asplit=2[v1][v2];"
                     "[m][v1]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=350[md];"
                     "[v2][md]amix=inputs=2:duration=longest:normalize=0[out]")
        else:
            graph = music_chain + ";[0:a][m]amix=inputs=2:duration=longest:normalize=0[out]"
        out = await _run_ffmpeg(["-i", vpath, "-i", mpath, "-filter_complex", graph, "-map", "[out]",
                                 "-f", "s16le", "-ac", "1", "-ar", str(rate), "pipe:1"])
    return np.frombuffer(out, dtype=np.int16).copy()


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
