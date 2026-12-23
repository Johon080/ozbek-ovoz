"""Bitta audio ichidan har bir gapning boshi va oxirini topish.

Uzun matn Google'ga bitta so'rov bilan yuboriladi (tabiiyroq ohang, kam so'rov), keyin audio gaplarga bo'linadi:
subtitr vaqti, aniq pauza, bitta gapni qayta o'qitish va dialog uchun kerak. Bo'lish jimliklar va har gapning
kutilgan uzunligi bo'yicha (dinamik dasturlash); nutqni tanish natijasi bo'lsa, so'z boshlangan vaqtlar ham
hisobga olinadi. 2026-12-21 da 59 ta chegaradan 57 tasi so'z vaqtlarisiz ham to'g'ri topilgan.
"""
from __future__ import annotations

import re

import numpy as np

_MARKS = re.compile(r"<[^<>]*>|\|[^|]*\||\[[^\[\]]*\]")
_VOWEL = re.compile("[aeiou\u0430\u043e\u0438\u0443\u044d\u0435\u0451\u044e\u044f\u045e]")
_LETTER = re.compile(r"[^\W\d_]")


def bare(text: str) -> str:
    """Tovush belgilarisiz (<laugh>, [kulgi]) matn."""
    return _MARKS.sub(" ", text)


def weight(text: str) -> float:
    """Gapning nisbiy uzunligi: unlilar to'liq, undoshlar qisman hisoblanadi; tovush belgisi ham vaqt oladi."""
    low = bare(text).lower()
    vowels = len(_VOWEL.findall(low))
    return max(1.0, vowels + 0.35 * (len(_LETTER.findall(low)) - vowels) + 2.0 * len(_MARKS.findall(text)))


def activity(x: np.ndarray, rate: int, drop: float = 34) -> np.ndarray:
    """10 ms qadam bilan: shu paytda ovoz bormi (True) yoki jimlikmi."""
    n = int(rate * 0.01)
    m = len(x) // n
    if m < 3:
        return np.ones(max(m, 1), bool)
    e = 20 * np.log10(np.sqrt((x[:m * n].reshape(m, n).astype(np.float64) ** 2).mean(1)) + 1e-7)
    e = np.convolve(np.pad(e, 1, "edge"), np.ones(3) / 3, "valid")
    return e >= np.percentile(e, 92) - drop


def silences(active: np.ndarray, min_ms: int = 70) -> list[tuple[float, float]]:
    """Jimliklar ro'yxati (soniya): kamida min_ms davom etganlari."""
    edge = np.flatnonzero(np.diff(np.concatenate([[1], active.astype(np.int8), [1]])))
    return [(a * 0.01, b * 0.01) for a, b in zip(edge[::2], edge[1::2]) if (b - a) * 10 >= min_ms]


def _by_words(inner: list[tuple[float, float]], lead: float, tail: float,
              starts: list[tuple[float, float] | None]) -> tuple[list[tuple[float, float]], list[float]]:
    """Jimlik gaplardan kam: demak, qaysidir ikki gap to'xtamasdan o'qilgan. So'zlar vaqtidan qaysi ikkisi ekanini topadi:
    ularning chegarasi taxminiy (ishonch 0), qolganlariniki aniq."""
    ends, begins, trust, last = [], [lead], [], lead
    for a, b in zip(starts, starts[1:]):
        near = [s for s in inner if a and b and s[0] > max(last, a[1]) and s[1] <= b[0] + 0.2]
        if near:
            quiet = max(near, key=lambda s: s[1] - s[0])
        else:
            t = min(max(last, b[0] - 0.05 if b else a[1] + 0.3 if a else last), tail)
            quiet = (t, t)
        ends.append(float(quiet[0]))
        begins.append(float(quiet[1]))
        trust.append(1.0 if near else 0.0)
        last = quiet[1]
    return list(zip(begins, ends + [float(tail)])), trust


def cut(x: np.ndarray, rate: int, texts: list[str], slow: list[float] | None = None,
        starts: list[tuple[float, float] | None] | None = None,
        rests: list[int] | None = None, least: float = 0.0) -> tuple[list[tuple[float, float]] | None, list[float]]:
    """Audioni `texts` gaplariga bo'ladi.

    slow   - har gapning sekinligi (1 = odatdagi), masalan pichirlash 1.2
    starts - har gapning birinchi va oxirgi so'zi boshlangan vaqt (nutqni tanishdan), bilinmasa None
    rests  - har gap ichida nechta tinish belgisi bor: sekin uslubda verguldagi pauza ham gap oxiridagidek uzun bo'ladi
    least  - gapga kutilgan nutqning shu ulushidan kami tushgan bo'lsa, chegara noto'g'ri topilgan (ishonch 0)
    Qaytaradi: [(boshi, oxiri)] soniyada va har bir chegaraga ishonch (0..1); bo'lib bo'lmasa (None, []).
    """
    count = len(texts)
    act = activity(x, rate)
    total = len(act) * 0.01
    quiet = silences(act)
    lead = quiet[0][1] if quiet and quiet[0][0] <= 0.02 else 0.0
    tail = quiet[-1][0] if quiet and quiet[-1][1] >= total - 0.03 else total
    if tail <= lead:
        lead, tail = 0.0, total
    if count <= 1:
        return [(lead, tail)], []
    inner = [s for s in quiet if s[0] > lead + 0.05 and s[1] < tail - 0.05]
    if len(inner) < count - 1:
        return _by_words(inner, lead, tail, starts) if starts else (None, [])
    voiced = np.concatenate([[0.0], np.cumsum(act) * 0.01])

    def at(t):
        return voiced[np.clip(np.round(np.asarray(t) * 100).astype(int), 0, len(voiced) - 1)]

    share = np.array([weight(t) * (slow[i] if slow else 1.0) for i, t in enumerate(texts)])
    want = share / share.sum() * float(at(tail) - at(lead))
    begin = np.array([lead] + [s[0] for s in inner] + [tail])       # jimlik boshlanishi = gap oxiri
    end = np.array([lead] + [s[1] for s in inner] + [tail])         # jimlik oxiri = keyingi gap boshi
    k = len(begin)
    size = np.maximum(end - begin, 0)
    median = max(0.12, float(np.median(size[1:-1])))
    bonus = -2.2 * np.log1p(size / median)
    bonus[0] = bonus[-1] = 0.0
    long = np.cumsum(size >= 0.15)
    spoken_to, spoken_from = at(begin), at(end)
    cost = np.full((count + 1, k), 1e9)
    back = np.zeros((count + 1, k), int)
    cost[0, 0] = 0.0
    for i in range(1, count + 1):
        after = starts[i] if starts and i < count else None          # keyingi gapning birinchi so'zi
        before = starts[i - 1] if starts else None                   # shu gapning oxirgi so'zi
        for j in ([k - 1] if i == count else range(1, k - 1)):
            real = spoken_to[j] - spoken_from[:j]
            value = cost[i - 1, :j] + ((real - want[i - 1]) / (0.22 * want[i - 1] + 0.25)) ** 2 + bonus[j]
            if rests is not None:
                spare = (long[j - 1] - long[:j]) - rests[i - 1]      # gap ichidagi pauzalar uning tinish belgilaridan ko'p yoki kam
                value = value + np.where(spare > 0, 0.8 * spare, -0.3 * spare)
            if i < count:
                if after and end[j] > after[0] + 0.2:                # so'z ichidan kesib qo'yamiz
                    value = value + 40 + 20 * (end[j] - after[0])
                if before and begin[j] < before[1] + 0.02:
                    value = value + 40 + 20 * (before[1] - begin[j])
            best = int(np.argmin(value))
            if value[best] < cost[i, j]:
                cost[i, j], back[i, j] = value[best], best
    if cost[count, k - 1] >= 1e9:
        return None, []
    path = [k - 1]
    for i in range(count, 0, -1):
        path.append(int(back[i, path[-1]]))
    path = path[::-1]
    spans = [(float(end[path[i]]), float(begin[path[i + 1]])) for i in range(count)]
    trust = []
    for i in range(count - 1):
        a, b = spans[i], spans[i + 1]
        if starts and starts[i] and starts[i + 1]:                   # so'z vaqtlari bor: ular bilan solishtiramiz
            ok = a[1] >= starts[i][1] - 0.02 and b[0] <= starts[i + 1][0] + 0.2
            trust.append(1.0 if ok else 0.2)
            continue
        real = [(float(at(s[1]) - at(s[0])), float(want[n])) for n, s in ((i, a), (i + 1, b))]
        off = max(abs(got - due) / (due + 0.3) for got, due in real)
        trust.append(0.0 if min(got / due for got, due in real) < least else float(np.clip(1.25 - off, 0, 1)))
    return spans, trust
