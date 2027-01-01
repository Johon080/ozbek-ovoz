"""Ton va tembr: ovozni yozib bo'lingandan keyin o'zgartirish. Ritm (gapning davomiyligi, pauzalari) saqlanadi.

Ton (pitch) - ovoz balandroq yoki pastroq pardada. Tembr (formantalar) - tomoq "kattaligi": ingichka yoki yo'g'on.
Oddiy usul ikkalasini birga suradi va ovoz multfilmnikiday bo'lib qoladi; bu yerda ular alohida boshqariladi.
Tembr spektr qobig'ini surish bilan o'zgaradi (numpy), shuning uchun ffmpeg'ning qo'shimcha kutubxonasi kerak emas:
Apple Silicon uchun tayyor ffmpeg'da rubberband yo'q.
"""
from __future__ import annotations

import asyncio

import numpy as np

from .audio import AudioError, _raw, _run_ffmpeg

N, HOP = 1024, 256                    # 24 kHz da 43 ms oyna, 11 ms qadam
_WINDOW = np.sqrt(np.hanning(N + 1)[:N]).astype(np.float32)
_LIFTER = 56                          # qobiq silliqligi: 24000/56 = 430 Hz dan yirik o'zgarishlar tomoqniki
BLOCK = 2000                          # bir yo'la hisoblanadigan kadrlar: uzun audioda xotira to'lmaydi
LIMIT = 6.0                           # yarim ton


def _envelope(log: np.ndarray) -> np.ndarray:
    """Har bir kadrning silliq spektr qobig'i (log). Bir necha qadam: garmonikalar cho'qqisidan o'tadi, orasidan emas."""
    env = top = log
    for _ in range(6):
        cep = np.fft.irfft(top, N, axis=1)
        cep[:, _LIFTER:N - _LIFTER + 1] = 0
        env = np.fft.rfft(cep, N, axis=1).real
        top = np.maximum(log, env)
    return env


def shift_timbre(x: np.ndarray, semitones: float) -> np.ndarray:
    """float32 mono -> xuddi shu ton va ritm, tembri surilgan: musbat - ingichka, manfiy - yo'g'on."""
    if abs(semitones) < 0.05 or len(x) < N:
        return x
    k = 2 ** (semitones / 12)
    size = len(x)
    pad = np.concatenate([np.zeros(N, np.float32), x.astype(np.float32, copy=False), np.zeros(2 * N, np.float32)])
    count = (len(pad) - N) // HOP + 1
    out = np.zeros(len(pad), np.float32)
    bins = np.arange(N // 2 + 1, dtype=np.float32)
    source = np.minimum(bins / k, N // 2)                     # yangi qobiqning f nuqtasi eski qobiqning f/k nuqtasi
    low = source.astype(int)
    part = source - low
    high = np.minimum(low + 1, N // 2)
    for at in range(0, count, BLOCK):
        rows = range(at, min(at + BLOCK, count))
        frames = np.stack([pad[r * HOP:r * HOP + N] for r in rows]) * _WINDOW
        spec = np.fft.rfft(frames, axis=1)
        env = _envelope(np.log(np.abs(spec) + 1e-7))
        moved = env[:, low] * (1 - part) + env[:, high] * part
        spec *= np.exp(np.clip(moved - env, -2.5, 2.5))
        back = np.fft.irfft(spec, N, axis=1).astype(np.float32) * _WINDOW
        for n, r in enumerate(rows):
            out[r * HOP:r * HOP + N] += back[n]
    return out[N:N + size] / (N / HOP / 2)


async def shape(x: np.ndarray, rate: int, pitch: float = 0.0, timbre: float = 0.0) -> np.ndarray:
    """float32 mono: ton va tembr alohida, yarim tonlarda. Davomiyligi o'zgarmaydi."""
    pitch, timbre = (max(-LIMIT, min(LIMIT, v)) for v in (pitch, timbre))
    if not len(x) or (abs(pitch) < 0.05 and abs(timbre) < 0.05):
        return x
    size = len(x)
    if abs(pitch) >= 0.05:
        p = 2 ** (pitch / 12)
        chain = f"asetrate={rate * p:.0f},aresample={rate},atempo={rate / round(rate * p):.6f}"
        raw = await _run_ffmpeg(["-f", "f32le", "-ar", str(rate), "-ac", "1", "-i", "pipe:0", "-af", chain,
                                 "-f", "f32le", "-ar", str(rate), "-ac", "1", "pipe:1"], _raw(x.astype(np.float32, copy=False)),
                                timeout=300)
        x = np.frombuffer(raw, np.float32)
        if abs(len(x) - size) > 0.05 * size + rate // 5:
            raise AudioError("ton o'zgarganda davomiylik buzildi")
        x = np.pad(x, (0, max(0, size - len(x))))[:size]
    return await asyncio.to_thread(shift_timbre, x, timbre - pitch)          # asetrate tembrni ham pitch ga surgan edi


def quaver(x: np.ndarray, rate: int, depth: float) -> np.ndarray:
    """float32 mono: keksa ovozning yengil titrog'i (depth 1 - yetmish yoshlardagidek). Titrashning tezligi va kuchi o'zi o'zgarib turadi:
    bir tekis titroq (oldingi vibrato/tremolo) mashinaga o'xshab eshitilardi. Davomiyligi o'zgarmaydi, natija har safar bir xil."""
    if depth <= 0 or not len(x):
        return x
    size, t = len(x), np.arange(len(x)) / rate
    dice = np.random.default_rng(7)

    def drift(hz: float) -> np.ndarray:                       # -1..1 oralig'ida sekin o'zgaradigan son
        points = int(size / rate * hz) + 3
        return np.interp(t * hz, np.arange(points), dice.uniform(-1, 1, points))

    phase = 2 * np.pi * np.cumsum(5.1 + 0.9 * drift(1.5)) / rate
    power = 0.55 + 0.45 * drift(0.8)
    lag = depth * 0.029 / (2 * np.pi * 5.1) * rate            # ton ko'pi bilan yarim ton atrofida suriladi
    moved = np.interp(np.arange(size) + lag * power * np.sin(phase), np.arange(size), x)
    return (moved * (1 - 0.1 * depth * (0.5 + 0.5 * power * np.sin(phase + 0.8)))).astype(np.float32)
