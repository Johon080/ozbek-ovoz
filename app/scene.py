"""Fon tovushlari (ASMR, tabiat) va qisqa ovoz effektlari: hammasi shu yerda, formulalar bilan yasaladi.

Tashqi fayl, xizmat yoki kredit ishlatilmaydi, shuning uchun litsenziya ham kerak emas. Fon audio davomida aylanib
turadi (boshi oxiriga silliq ulanadi), effekt esa matndagi [effekt: qo'ng'iroq] belgisi turgan joyda chalinadi.
Ikkalasi ham ovozdan alohida trek: balandligi alohida boshqariladi va alohida yuklab olinadi.
"""
from __future__ import annotations

import re
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np

RATE = 48000
LOOP = 40                                   # fon bo'lagi, soniya
VERSION = 1                                 # yasash usuli o'zgarsa oshiriladi: eski kesh ishlatilmaydi

AMBIENCE = {
    "yomgir": ("Yomg\u02bbir", "derazaga urilayotgan mayin yomg\u02bbir"),
    "dengiz": ("Dengiz", "sekin to\u02bblqinlar"),
    "shamol": ("Shamol", "past, yumshoq shamol"),
    "olov": ("Gulxan", "chirsillab yonayotgan o\u02bbtin"),
    "tun": ("Tungi bog\u02bb", "chirildoqlar"),
    "sokin": ("Yumshoq shovqin", "ASMR va uyqu uchun bir tekis past shovqin"),
}
EFFECTS = {
    "qongiroq": ("Qo\u02bbng\u02bbiroq", "qo\u02bbng\u02bbiroq"),
    "vjux": ("Vjux", "vjux"),
    "pop": ("Pop", "pop"),
    "chertish": ("Chertish", "chertish"),
    "qarsak": ("Qarsaklar", "qarsaklar"),
    "taqillash": ("Eshik taqillashi", "eshik taqillashi"),
    "soat": ("Soat chiqillashi", "soat"),
    "zarba": ("Kuchli zarba", "zarba"),
    "galaba": ("G\u02bbalaba", "g\u02bbalaba"),
}


def _fold(text: str) -> str:
    return re.sub(r"[\u02bb\u02bc'\u2019\u2018`\s]", "", text.strip().lower())


EFFECT_NAMES = {_fold(w): k for k, (_, w) in EFFECTS.items()} | {k: k for k in EFFECTS} | {
    "qongiroqcha": "qongiroq", "qarsaklar": "qarsak", "eshik": "taqillash", "tasma": "vjux", "gulduros": "zarba"}


# ====================================================================== yordamchilar
def _noise(rng: np.random.Generator, seconds: float, shape, stereo: bool = True) -> np.ndarray:
    """Spektri shape(chastota) bo'lgan shovqin. FFT orqali: boshi oxiriga o'z-o'zidan silliq ulanadi."""
    n = int(RATE * seconds)
    f = np.fft.rfftfreq(n, 1 / RATE)
    gain = shape(np.maximum(f, 1.0)) * (f > 18)
    out = []
    for _ in range(2 if stereo else 1):
        spec = (rng.normal(size=len(f)) + 1j * rng.normal(size=len(f))) * gain
        x = np.fft.irfft(spec, n)
        out.append(x / (np.sqrt((x ** 2).mean()) + 1e-12))
    return np.stack(out, 1).astype(np.float32)


def _swell(rng: np.random.Generator, n: int, periods: float, depth: float, bumps: int = 5) -> np.ndarray:
    """0..1 atrofida sekin o'zgaradigan balandlik; davri LOOP ga karrali, shuning uchun ulanish joyi bilinmaydi."""
    t = np.arange(n) / n
    x = sum(np.sin(2 * np.pi * (round(periods * k) * t + rng.random())) / k for k in range(1, bumps + 1))
    x = (x - x.min()) / (x.max() - x.min() + 1e-9)
    return (1 - depth + depth * x).astype(np.float32)[:, None]


def _drop(x: np.ndarray, at: int, sound: np.ndarray, pan: float) -> None:
    """Qisqa tovushni fonga qo'shadi; oxiridan oshgani boshiga o'tadi (aylanma)."""
    idx = (at + np.arange(len(sound))) % len(x)
    x[idx, 0] += sound * np.sqrt(1 - pan)
    x[idx, 1] += sound * np.sqrt(pan)


def _burst(rng: np.random.Generator, ms: float, decay: float, low: float, high: float) -> np.ndarray:
    """Juda qisqa shovqin: tomchi, chirsillash, qarsak."""
    n = max(16, int(RATE * ms / 1000))
    x = rng.normal(size=n)
    f = np.fft.rfftfreq(n, 1 / RATE)
    spec = np.fft.rfft(x) / (1 + (low / np.maximum(f, 1)) ** 4) / (1 + (f / high) ** 4)
    x = np.fft.irfft(spec, n) * np.exp(-np.arange(n) / (RATE * decay / 1000))
    x[:24] *= np.linspace(0, 1, 24)
    return (x / (np.abs(x).max() + 1e-9)).astype(np.float32)


def _ring(freqs, seconds: float, decays, gains) -> np.ndarray:
    """Jaranglagan narsa: har bir ton o'z tezligida so'nadi."""
    t = np.arange(int(RATE * seconds)) / RATE
    x = sum(g * np.sin(2 * np.pi * f * t) * np.exp(-t / d) for f, d, g in zip(freqs, decays, gains))
    x[:96] *= np.linspace(0, 1, 96)
    return x.astype(np.float32)


def _finish(x: np.ndarray, peak: float = 0.7) -> np.ndarray:
    return (x * (peak / (np.abs(x).max() + 1e-9))).astype(np.float32)


# ====================================================================== fon
def ambience(name: str, seconds: int = LOOP) -> np.ndarray:
    """float32 stereo, 48 kHz. Bir xil nom - har doim bir xil tovush."""
    rng = np.random.default_rng([VERSION, list(AMBIENCE).index(name)])
    n = RATE * seconds
    if name == "yomgir":
        x = 0.5 * _noise(rng, seconds, lambda f: f ** -0.25 / (1 + (400 / f) ** 2) / (1 + (f / 9000) ** 2))
        x *= _swell(rng, n, 2, 0.25)
        for at in rng.integers(0, n, seconds * 34):              # yaqindagi tomchilar
            size = rng.random()
            _drop(x, at, _burst(rng, 14, 1.5 + 3 * size, 900 + 1800 * rng.random(), 7000) * (0.25 + 1.6 * size ** 4), rng.random())
    elif name == "dengiz":
        hiss = _noise(rng, seconds, lambda f: f ** -0.4 / (1 + (250 / f) ** 2) / (1 + (f / 5000) ** 2))
        deep = _noise(rng, seconds, lambda f: f ** -1.1 / (1 + (f / 400) ** 2))
        t = np.arange(n) / n * round(seconds / 9)                # to'lqin har ~9 soniyada
        wave_ = ((t + 0.12 * np.sin(2 * np.pi * t / round(seconds / 9))) % 1)[:, None]
        rise = np.where(wave_ < 0.35, (wave_ / 0.35) ** 2, np.exp(-(wave_ - 0.35) * 4.2)).astype(np.float32)
        x = hiss * (0.06 + 0.8 * rise) + deep * (0.25 + 0.35 * rise)
    elif name == "shamol":
        x = np.zeros((n, 2), np.float32)
        for low, high, periods in ((90, 260, 2), (220, 620, 3), (500, 1300, 5)):
            band = _noise(rng, seconds, lambda f, a=low, b=high: 1 / (1 + (a / f) ** 4) / (1 + (f / b) ** 4))
            x += band * _swell(rng, n, periods, 0.9) ** 2 * (260 / high) ** 0.5
    elif name == "olov":
        x = 0.42 * _noise(rng, seconds, lambda f: f ** -0.7 / (1 + (170 / f) ** 4) / (1 + (f / 1100) ** 2)) * _swell(rng, n, 7, 0.35)
        for at in rng.integers(0, n, seconds * 9):               # chirsillashlar
            size = rng.random()
            _drop(x, at, _burst(rng, 10 + 25 * size, 1 + 5 * size, 700, 8500) * (0.3 + 3.2 * size ** 5), 0.25 + 0.5 * rng.random())
    elif name == "tun":
        x = 0.05 * _noise(rng, seconds, lambda f: f ** -0.8 / (1 + (f / 1500) ** 2))
        for tone, every, pulses, pan, gain in ((4300, 0.62, 3, 0.25, 0.5), (4750, 0.81, 4, 0.75, 0.32), (3900, 1.23, 6, 0.5, 0.2)):
            pulse = np.sin(2 * np.pi * tone * np.arange(int(RATE * 0.021)) / RATE) * np.hanning(int(RATE * 0.021))
            chirp = np.concatenate([np.concatenate([pulse, np.zeros(int(RATE * 0.017))]) for _ in range(pulses)]).astype(np.float32)
            count = round(seconds / every)
            for k in range(count):
                if rng.random() > 0.12:
                    _drop(x, int((k + 0.06 * rng.random()) * n / count), chirp * gain * (0.7 + 0.5 * rng.random()), pan)
    else:
        x = _noise(rng, seconds, lambda f: f ** -0.75 / (1 + (140 / f) ** 4) / (1 + (f / 4500) ** 2)) * _swell(rng, n, 1, 0.08)
    return _finish(x, 0.6)


# ====================================================================== effektlar
@lru_cache(maxsize=32)
def effect(name: str) -> np.ndarray:
    """float32 mono, 48 kHz."""
    rng = np.random.default_rng([VERSION, 100 + list(EFFECTS).index(name)])
    if name == "qongiroq":
        f = 1318.5
        x = _ring([f, f * 2.0, f * 2.76, f * 5.4], 1.8, [0.55, 0.35, 0.2, 0.08], [1, 0.45, 0.3, 0.12])
    elif name == "vjux":
        n = int(RATE * 0.55)
        t = np.arange(n) / n
        x = np.zeros(n)
        for k in range(24):                                      # yuqoriga ko'tarilib pastga tushadigan shovqin
            mid = 500 * 2 ** (3.4 * k / 23)
            band = _noise(rng, 0.55, lambda f, m=mid: np.exp(-(np.log2(f / m) * 3.2) ** 2), False)[:, 0]
            x += band * np.exp(-((t - 0.22 - 0.38 * k / 23) / 0.16) ** 2)
        x *= np.sin(np.pi * t) ** 0.7
    elif name == "pop":
        n = int(RATE * 0.12)
        t = np.arange(n) / RATE
        x = np.sin(2 * np.pi * np.cumsum(420 + 900 * np.exp(-t / 0.012)) / RATE) * np.exp(-t / 0.022)
        x[:48] *= np.linspace(0, 1, 48)
    elif name == "chertish":
        x = np.concatenate([_burst(rng, 9, 1.2, 1500, 9000), np.zeros(int(RATE * 0.045)), 0.6 * _burst(rng, 9, 1.0, 1100, 7000)])
    elif name == "qarsak":
        n = int(RATE * 2.6)
        x = np.zeros((n, 2), np.float32)
        t = np.sort(rng.beta(1.3, 1.7, 420)) * 2.35
        for at in t:
            level = min(1.0, at / 0.35) * min(1.0, (2.5 - at) / 1.1)
            _drop(x, int(at * RATE), _burst(rng, 22, 3.2 + 2 * rng.random(), 700 + 700 * rng.random(), 5200) * level * (0.35 + rng.random()), 0.5)
        x = x.sum(1)
        x[-RATE // 5:] *= np.linspace(1, 0, RATE // 5)
    elif name == "taqillash":
        # yog'och eshik: telefon karnayi 400 Hz dan pastini deyarli bermaydi, shuning uchun o'rta tonlari kuchli
        knock = _ring([190, 430, 760, 1240], 0.16, [0.03, 0.03, 0.022, 0.012], [0.45, 1, 0.8, 0.5]) + 0.5 * np.pad(_burst(rng, 12, 1.4, 500, 3500), (0, int(RATE * 0.16) - int(RATE * 0.012)))
        gap = np.zeros(int(RATE * 0.1), np.float32)
        x = np.concatenate([knock, gap, 0.9 * knock, gap, knock, gap])
    elif name == "soat":
        tick, tock = _burst(rng, 16, 1.6, 2200, 9500), 0.8 * _burst(rng, 18, 2.0, 1300, 7000)
        half = int(RATE * 0.5)
        x = np.concatenate([np.pad(s, (0, half - len(s))) for s in (tick, tock, tick, tock)])
    elif name == "zarba":
        t = np.arange(int(RATE * 1.3)) / RATE
        x = np.sin(2 * np.pi * np.cumsum(42 + 90 * np.exp(-t / 0.05)) / RATE) * np.exp(-t / 0.32)
        x *= 0.6
        x += 0.8 * np.sin(2 * np.pi * np.cumsum(330 + 420 * np.exp(-t / 0.03)) / RATE) * np.exp(-t / 0.16)       # telefon karnayi past tonni bermaydi
        boom = _burst(rng, 420, 110, 260, 3200)
        x[:len(boom)] += 1.5 * boom
    else:                                                        # g'alaba: yuqoriga chiqadigan to'rt nota
        notes, step = (523.25, 659.26, 783.99, 1046.5), int(RATE * 0.11)
        x = np.zeros(step * 3 + int(RATE * 1.1), np.float32)
        for k, f in enumerate(notes):
            tone = _ring([f, 2 * f, 3 * f], 1.1 if k == 3 else 0.4, [0.4, 0.22, 0.12] if k == 3 else [0.15, 0.1, 0.06], [1, 0.35, 0.15])
            x[k * step:k * step + len(tone)] += tone
    x = np.asarray(x, np.float32).copy()
    x[-min(len(x) // 4, RATE // 12):] *= np.linspace(1, 0, min(len(x) // 4, RATE // 12))
    return _finish(x, 0.8)


def effect_seconds(name: str) -> float:
    return len(effect(name)) / RATE


# ====================================================================== fayllar
def _save(path: Path, x: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with wave.open(str(tmp), "wb") as w:
        w.setnchannels(x.shape[1] if x.ndim == 2 else 1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    tmp.replace(path)


def ambience_file(name: str, folder: Path) -> Path:
    """Fon tovushi fayli (birinchi marta yasaladi, keyin tayyori olinadi)."""
    path = folder / f"{name}-{VERSION}.wav"
    if not path.is_file():
        _save(path, ambience(name))
    return path


def effects_track(items: list[tuple[float, str]], seconds: float, path: str, rate: int = 24000) -> None:
    """Hamma effektlar bitta mono trekda (s16le). items: (qaysi soniyada, nomi). Uzun audioda ham xotirani to'ldirmaydi."""
    size = max(1, int(seconds * rate))
    with open(path, "wb") as f:
        f.truncate(size * 2)
    track = np.memmap(path, "<i2", "r+", shape=(size,))
    for at, name in items:
        x, step = effect(name), RATE // rate
        x = x[:len(x) // step * step].reshape(-1, step).mean(1)
        a = max(0, int(at * rate))
        b = min(size, a + len(x))
        if b > a:
            track[a:b] = np.clip(track[a:b] + x[:b - a] * 26000, -32767, 32767).astype("<i2")
    track.flush()
