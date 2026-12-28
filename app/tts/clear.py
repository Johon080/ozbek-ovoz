"""Ovozni tiniqlashtirish: studiyada diktor ovoziga beriladigan yumshoq ishlov, har ovozga o'ziga keragicha.

Toza yozuvda "s", "sh", "ch", "t" tovushlari turadigan 4,5-10 kHz oralig'i butun ovozdan 11-16 dB past bo'ladi. F1, M1 va ba'zi Google
ovozlarida esa 23-30 dB past: gap bo'g'iq, og'zini yopib gapirgandek eshitiladi; erkak ovozlarida 160 Hz dan pasti ortiqcha
g'uvillaydi. Farqning yarmi, ko'pi bilan bir necha dB tuzatiladi: ovoz o'sha-o'sha qoladi. Tiniq ovoz va pichirlash o'zgarmaydi.
O'lchov: 2026-12-28.
"""
from __future__ import annotations

import numpy as np

from ..audio import to_float
from .base import RATE, Clip, Unit

SIZE = 1024
# (qayerdan, qayergacha Hz, toza yozuvdagi ulushi dB, eng ko'p qo'shiladigani, eng ko'p olinadigani)
BANDS = [(40, 160, -11.0, 0.0, 3.0), (1200, 2500, -16.0, 1.5, 0.0), (2500, 4500, -18.5, 3.0, 0.0), (4500, 7000, -14.0, 6.0, 0.0),
         (7000, 11000, -17.0, 5.0, 0.0)]
ENOUGH = 0.7                                           # dB: bundan kichik tuzatishga hojat yo'q
SAMPLE = 60                                            # ovozning shuncha soniyasi o'lchashga yetadi


def _spectrum(pieces: list[np.ndarray]) -> np.ndarray:
    """Gapirilayotgan paytdagi o'rtacha quvvat, chastotalar bo'yicha."""
    window, total = np.hanning(SIZE).astype(np.float32), np.zeros(SIZE // 2 + 1)
    for x in pieces:
        if len(x) < SIZE:
            continue
        frames = np.lib.stride_tricks.sliding_window_view(x, SIZE)[::SIZE // 2] * window
        power = (frames ** 2).sum(1)
        total += (np.abs(np.fft.rfft(frames[power > 1e-3 * np.percentile(power, 95)])) ** 2).sum(0)
    return total


def curve(pieces: list[np.ndarray]) -> np.ndarray | None:
    """Shu ovozga beriladigan kuchaytirish (rfft chastotalarida, marta). Hojat bo'lmasa None."""
    power = _spectrum(pieces)
    if power.sum() <= 0:
        return None
    hz = np.fft.rfftfreq(SIZE, 1 / RATE)
    points, gains = [0.0, 40.0], [0.0, 0.0]
    for low, high, usual, more, less in BANDS:
        share = 10 * np.log10(power[(hz >= low) & (hz < high)].sum() / power.sum() + 1e-9)
        points.append(float(np.sqrt(low * high)))
        gains.append(float(np.clip(0.5 * (usual - share), -less, more)))
    if max(map(abs, gains)) < ENOUGH:
        return None
    gains[0] = gains[1] = gains[2]
    points[3:3], gains[3:3] = [250.0, 700.0], [0.0, 0.0]                                   # ovozning o'zagi tegilmaydi
    points.append(RATE / 2)
    gains.append(gains[-1])
    return 10 ** (np.interp(np.log(hz + 20), np.log(np.array(points) + 20), gains) / 20)


def curves(units: list[Unit], clips: list[Clip]) -> dict[str, np.ndarray]:
    """Har ovozga o'z tuzatishi: dialogda biri bo'g'iq, ikkinchisi tiniq bo'lishi mumkin."""
    pieces: dict[str, list[np.ndarray]] = {}
    for unit, clip in zip(units, clips):
        mine = pieces.setdefault(unit.voice, [])
        if len(clip.pcm) and sum(map(len, mine)) < SAMPLE * RATE:
            mine.append(to_float(clip.pcm[:SAMPLE * RATE]))
    return {voice: c for voice, mine in pieces.items() if (c := curve(mine)) is not None}


def apply(x: np.ndarray, gains: np.ndarray) -> np.ndarray:
    """Kuchaytirishni beradi; uzunligi va gaplar vaqti o'zgarmaydi."""
    if not len(x):
        return x
    size = 1 << int(np.ceil(np.log2(len(x) + SIZE)))
    # chastotalar silliq o'tsin: tuzatish SIZE uzunlikdagi filtrga aylantiriladi, jaranglash qolmaydi
    taps = np.roll(np.fft.irfft(gains), SIZE // 2) * np.hanning(SIZE)
    y = np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(taps, size), size)[SIZE // 2:SIZE // 2 + len(x)]
    return y.astype(np.float32)
