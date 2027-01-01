"""Tayyor gaplardan bitta audio: pauzalar, balandlik, subtitr vaqtlari."""
from __future__ import annotations

import re
import zlib
from dataclasses import dataclass, field

import numpy as np

from .. import listen
from ..audio import to_float
from ..cutter import activity, silences, weight
from ..manners import MANNERS
from ..normalize import normalize
from . import breath, clear
from .base import RATE, Clip, Unit

CAPTION = 44                 # subtitr bo'lagi: telefon ekranida ikki qatorga sig'adi
# Gaplar orasidagi eng uzun tabiiy pauza (soniya); aytilmaganida 0.6
GAP = {"reklama": 0.4, "hayajon": 0.4, "tez": 0.3, "baqirib": 0.45, "jahl": 0.45, "xursand": 0.5, "hikoya": 0.8,
       "sokin": 0.9, "gamgin": 0.85, "charchab": 0.9, "sekin": 0.8, "pichirlab": 0.75, "yiglab": 0.85, "jiddiy": 0.65}
# Ohangga qarab gap boshqalaridan necha dB past/baland bo'lishi mumkin: pichirlash eshitilsin, baqirish quloqni yormasin
LEVEL = {"pichirlab": (-9, -3), "baqirib": (0, 5), "sokin": (-6, 0), "gamgin": (-5, 0), "charchab": (-5, 0),
         "yiglab": (-4, 1), "reklama": (-1, 2.5), "hayajon": (-1, 3), "jahl": (-2, 3.5)}


def rest(style: str | None) -> float:
    """Shu ohangdagi gapdan keyingi eng uzun tabiiy pauza, soniya."""
    return MANNERS[style].gap if style in MANNERS else GAP.get(style or "", 0.6)


def breather(style: str | None) -> float:
    """Sekin uslublarda (diktant, ertak, taskin) lokal model gapdan keyin atigi 0,4 soniya kutadi: eng kam pauza, soniya."""
    return rest(style) if style in MANNERS and rest(style) > 0.6 else 0.0


# Ravon nutq pauzalari, soniya. 58 daqiqa diktor yozuvida gaplar orasi odatda 0,24-0,4: ovozlar esa har gapdan keyin 0,5-0,7
# to'xtardi, "Kunning | asosiy" kabi ibora ichida ham 0,2 gacha. Qisqa gapdan keyin kamroq, uzunidan keyin (nafas olinadi) ko'proq.
BRISK = (0.15, 0.27)                                   # gapdan keyin: juda qisqa gap, 4 soniyalik va undan uzun gap
LINE, TURN = 0.04, 0.3                                 # yangi qatorga qo'shiladi; dialogda navbat almashsa
COMMA, INNER = 0.2, 0.12                               # gap ichida: tinish belgisida va belgisiz joyda ("ikki", "o'ttiz"dagi undosh ham 0,12 gacha jim)
DIGITS = 0.32                                          # telefon raqami, summa: guruhlar orasi yozib olishga yetsin
_FREE = re.compile(r"[<\[]|\.{3}|\u2026")              # kulgi, nafas yoki uch nuqta: bu yerda jimlik ataylab


# Odam har gapdan keyin bir xil to'xtamaydi (252 parcha YouTube yangiliklari va Toshkent podkasti, 2027-01-01). Bo'g'inlarni kuchaytirish va
# "xona foni" qo'shish ham sinaldi: ovozni xiralashtirdi (MOS 3,40 -> 3,32), odamga yaqinlashtirmadi - olinmadi
UNEVEN = (0.8, 1.5)


def vary(text: str) -> float:
    """Shu gapdan keyingi pauza odatdagidan necha barobar: gapga bog'liq, qayta yig'ilganda o'zgarmaydi."""
    return UNEVEN[0] + (UNEVEN[1] - UNEVEN[0]) * (zlib.crc32(text.encode()) % 1000) / 999


def roomy(unit: Unit) -> bool:
    """Shoshilmaydigan o'qish: ertak, taskin, diktant, "o'ylanib"."""
    return rest(unit.emotion) > 0.65 or unit.pace == "sekin" or _halting(unit)


def _halting(unit: Unit) -> bool:
    """Bo'lib-bo'lib gapirish uslubning o'zi: diktant va "o'ylanib"."""
    return (unit.emotion or "").endswith(("-dictation", "-hesitant"))


def between(unit: Unit, after: Unit, seconds: float) -> float:
    """Shu gapdan keyingi eng uzun pauza. seconds - gapning o'zi necha soniya davom etgan."""
    turn = after.speaker != unit.speaker or after.voice != unit.voice
    if roomy(unit) or roomy(after):
        return 0.55 if turn else (1.0 if _halting(unit) else 0.65) * max(rest(unit.emotion), rest(after.emotion))
    low, high = BRISK
    most = TURN if turn else low + (high - low) * min(1.0, seconds / 4) + (LINE if after.line != unit.line else 0.0)
    return most * min(1.0, rest(unit.emotion) / 0.5)                  # shoshilinch uslublarda yana ham qisqa


@dataclass
class Track:
    pcm: np.ndarray                                       # float32, RATE
    spans: list[tuple[float, float]] = field(default_factory=list)      # har bir bo'lak: (boshi, oxiri)
    captions: list[tuple[float, float, str]] = field(default_factory=list)

    @property
    def seconds(self) -> float:
        return len(self.pcm) / RATE


# ====================================================================== subtitr
def caption_pieces(text: str, size: int = CAPTION) -> list[str]:
    """Subtitr bo'laklari: avval tinish belgisida, bo'lmasa so'z chegarasida, teng uzunlikda. Son ichidan bo'linmaydi."""
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= size:
        return [text] if text else []
    out: list[str] = []
    for phrase in re.split(r"(?<=[.!?\u2026,;:])\s+(?!\d)|\s+(?=[\u2013\u2014]\s)", text):
        words = re.split(r"\s+(?!\d)|(?<!\d)\s+", phrase)
        count = -(-len(phrase) // size)
        goal = len(phrase) / count
        cur, done = "", 0
        for w in words:
            if cur and (len(cur) + len(w) + 1 > size or (done < count - 1 and len(cur) + len(w) / 2 > goal)):
                out.append(cur)
                cur, done = "", done + 1
            cur = f"{cur} {w}".strip()
        if cur:
            out.append(cur)
    merged: list[str] = []
    for piece in out:                                              # "Salom," kabi mayda bo'laklar qo'shib yuboriladi
        if merged and len(merged[-1]) + len(piece) + 1 <= size and (len(piece) < 18 or len(merged[-1]) < 18):
            merged[-1] += " " + piece
        else:
            merged.append(piece)
    return merged


def captions(units: list[Unit], spans: list[tuple[float, float]], origin: float, end: float, words) -> list[tuple[float, str]]:
    """Subtitr bo'laklari va boshlanish vaqti (origin dan boshlab). So'z vaqtlari bo'lsa aniq, bo'lmasa taxminan."""
    pieces, fixed = [], []
    for n, (u, span) in enumerate(zip(units, spans)):
        own = caption_pieces(u.source)
        pieces += own
        shared = n and spans[n] == spans[n - 1]                    # chegarasi topilmagan gap: vaqti noma'lum
        fixed += [None if k or shared else span[0] for k in range(len(own))]
    if not pieces:
        return []
    start = spans[0][0]
    spoken = [normalize(p) for p in pieces]
    if words:
        near = [w for w in words if start - 0.25 <= w.start <= end]
        found = listen.locate(spoken, near)
        times = [f if f is not None else (hit[0] - 0.05 if hit else None) for f, hit in zip(fixed, found)]
    else:
        times = list(fixed)
    times[0] = start
    load = np.concatenate([[0.0], np.cumsum([weight(s) for s in spoken])])
    known = [i for i, t in enumerate(times) if t is not None]
    marks = [times[i] for i in known] + [end]
    loads = [load[i] for i in known] + [load[-1]]
    times = [t if t is not None else float(np.interp(load[i], loads, marks)) for i, t in enumerate(times)]
    out, last = [], -1.0
    for t, p in zip(times, pieces):
        last = max(last + 0.05, min(max(t, start), end))
        out.append((float(max(0.0, last - origin)), p))
    return out


def _stamp(t: float) -> str:
    ms = int(round(max(0.0, t) * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def make_srt(items: list[tuple[float, float, str]], max_chars: int = 84) -> str:
    """(boshlanish, tugash, matn) ro'yxatidan SRT. Uzun matn bo'laklarga bo'linib, vaqti taqsimlanadi."""
    entries = []
    for start, end, text in items:
        pieces = caption_pieces(text, max_chars)
        total, at = sum(len(p) for p in pieces) or 1, start
        for p in pieces:
            stop = at + (end - start) * len(p) / total
            entries.append((at, stop, p))
            at = stop
    return "\n".join(f"{i}\n{_stamp(a)} --> {_stamp(b)}\n{txt}\n" for i, (a, b, txt) in enumerate(entries, 1))


# ====================================================================== yig'ish
def _level(x: np.ndarray) -> float:
    """Gapning eshitiladigan balandligi, dB."""
    n = int(RATE * 0.02)
    m = len(x) // n
    if m < 3:
        return -60.0
    db = 20 * np.log10(np.sqrt((x[:m * n].reshape(m, n) ** 2).mean(1)) + 1e-6)
    return float(np.percentile(db, 88))


def _fade(x: np.ndarray, head: float, tail: float) -> np.ndarray:
    x = x.copy()
    a, b = min(len(x) // 2, int(RATE * head)), min(len(x) // 2, int(RATE * tail))
    if a:
        x[:a] *= np.linspace(0, 1, a, dtype=np.float32)
    if b:
        x[-b:] *= np.linspace(1, 0, b, dtype=np.float32)
    return x


def _marked(found: list[tuple[float, float]], places: list[float], length: float) -> set[tuple[float, float]]:
    """Qaysi jimliklar matndagi tinish belgisiga to'g'ri keladi. places - belgilarning gapdagi o'rni (0..1), length - gap, soniya."""
    out: set[tuple[float, float]] = set()
    quiet = sum(b - a for a, b in found)
    for place in places:
        near = []
        for a, b in found:
            said = a - sum(d - c for c, d in found if d <= a)
            off = abs(said - place * (length - quiet))
            if (a, b) not in out and off < 0.25 + 0.1 * length:
                near.append((b - a - 0.4 * off, (a, b)))
        if near:
            out.add(max(near)[1])
    return out


def _tighten(x: np.ndarray, long: float, short: float, places: list[float]) -> tuple[np.ndarray, list[tuple[float, float]]]:
    """Gap ichidagi keragidan uzun jimlikni qisqartiradi: tinish belgisi turgan joyda long gacha, boshqa joyda short gacha.

    Qaytaradi: audio va (joyi, olingan vaqt) ro'yxati."""
    found = [q for q in silences(activity(x, RATE), 100) if q[0] > 0.1 and q[1] < len(x) / RATE - 0.1]
    marked = _marked(found, places, len(x) / RATE)
    cuts = []
    for a, b in found:
        limit = long if (a, b) in marked else short
        if b - a > limit + 0.02:
            cuts.append((float(a + limit / 2), float(b - a - limit)))
    if not cuts:
        return x, []
    out, at = [], 0
    for pos, size in cuts:
        out.append(_fade(x[at:int(pos * RATE)], 0.01 if at else 0, 0.01))
        at = int((pos + size) * RATE)
    out.append(_fade(x[at:], 0.01, 0))
    return np.concatenate(out), cuts


def _inside(units: list[Unit]) -> tuple[float, float, list[float]]:
    """Shu bo'lak ichida qancha jim turish mumkin: belgida, belgisiz joyda va belgilarning o'rni (_tighten uchun)."""
    text = " ".join(u.text for u in units)
    if any(map(_halting, units)) or any(u.soft for u in units) or _FREE.search(text):
        limit = rest(units[0].emotion) + 0.3
        return limit, limit, []
    places = [weight(text[:at]) / weight(text) for at in breath.stops_at(text)]
    if any(map(roomy, units)):
        return 0.5 * rest(units[0].emotion), 0.2, places
    return DIGITS if listen.counting(text) > 0.6 else COMMA, INNER, places


def _hush(tail: np.ndarray) -> np.ndarray:
    """Gapdan keyingi jimlik, navbatdagi nafasgacha: pauza qisqarganda nafas yarmidan uzilib, "tiq" etib qolmasin."""
    on = activity(np.concatenate([np.full(RATE // 2, 0.1, np.float32), tail]), RATE, 48)[50:]
    quiet = np.flatnonzero(~on)
    again = np.flatnonzero(on[quiet[0]:]) if len(quiet) else []
    return tail[:int((quiet[0] + again[0]) * 0.01 * RATE)] if len(again) else tail


def assemble(units: list[Unit], clips: list[Clip], lead: int = 0, polish: bool = False) -> Track:
    """Gaplarni ketma-ket ulaydi: aniq so'ralgan pauza millisekundigacha, qolganlari tabiiy, lekin cho'zilmagan.

    polish - bo'g'iq ovoz tiniqlashtiriladi (clear.py) va pauzalar har xil bo'ladi."""
    fix = clear.curves(units, clips) if polish else {}
    groups: list[list[int]] = []
    for i, c in enumerate(clips):
        if c.joined and groups:
            groups[-1].append(i)
        else:
            groups.append([i])
    takes: dict[str, list[int]] = {}
    for g in groups:                                               # bir nafasda o'qilganlar birga o'lchanadi: ular orasidagi farq tabiiy
        takes.setdefault(clips[g[0]].breath or str(g[0]), []).append(g[0])
    levels: dict[int, float] = {}
    for ids in takes.values():
        levels |= dict.fromkeys(ids, _level(np.concatenate([to_float(clips[i].pcm[:int(clips[i].speech * RATE)]) for i in ids])))
    solid = [v for v in levels.values() if v > -50]
    ref = float(np.median(solid)) if solid else -20.0
    at = int(RATE * (lead / 1000 + 0.05))
    # Joy bir yo'la, ortig'i bilan olinadi (yozilmagan joyi xotirani band qilmaydi): uzun matnda ikkita nusxa bo'lmaydi
    out = np.zeros(at + sum(len(clips[g[0]].pcm) + int(RATE * max(1.0, (units[g[-1]].pause or 0) / 1000)) + 2
                            for g in groups), np.float32)
    spans = [(0.0, 0.0)] * len(units)
    pos = at / RATE
    marks: list[tuple[float, str]] = []
    stops: list[tuple[float, float]] = []                          # (gap boshi, gap oxiri): subtitr shu yerda tugaydi
    for n, g in enumerate(groups):
        first, last, clip = units[g[0]], units[g[-1]], clips[g[0]]
        voice, split = to_float(clip.pcm), int(clip.speech * RATE)
        if first.voice in fix:
            voice = clear.apply(voice, fix[first.voice])
        body, cuts = _tighten(voice[:split], *_inside([units[i] for i in g]))
        low, high = LEVEL.get(first.emotion or "", (-2.5, 2.5))
        off = levels[g[0]] - ref
        gain = 10 ** (((min(max(off, low), high) - off if levels[g[0]] > -50 else 0.0) + first.gain) / 20)
        tail = voice[split:]
        natural = max(len(tail) / RATE, breather(last.emotion))
        ending = n == len(groups) - 1
        if last.pause is not None:
            gap = last.pause / 1000
        elif ending:
            gap = 0.3
        elif last.soft:
            gap = min(max(natural, 0.65), 1.0)
        else:
            after = units[groups[n + 1][0]]
            turn = after.speaker != last.speaker or after.voice != last.voice
            same = bool(clip.breath) and clips[groups[n + 1][0]].breath == clip.breath
            floor = 0.0 if same else 0.2 if turn or after.line != last.line else 0.08
            most = between(last, after, len(body) / RATE)
            if polish and not roomy(last) and not roomy(after):
                most *= vary(last.text)                       # odam har gapdan keyin bir xil to'xtamaydi
            gap = min(max(natural, floor), most)
            if natural > gap and not roomy(last):
                tail = _hush(tail)
        keep = min(len(tail) / RATE, gap)
        sound = _fade(np.concatenate([body, tail[:int(keep * RATE)]]) * gain, 0.006, 0.02)
        out[at:at + len(sound)] = sound
        size = max(len(sound), int(round((len(body) / RATE + gap) * RATE)))

        def moved(t: float, cuts=cuts) -> float:
            return t - sum(min(size, max(0.0, t - at)) for at, size in cuts)

        begin, finish = pos, pos + len(body) / RATE
        times = [pos + moved(t) for t, _ in clip.marks]
        marks += [(t, p) for t, (_, p) in zip(times, clip.marks)]
        stops.append((begin, finish))
        if len(g) == 1:
            spans[g[0]] = (begin, finish)
        else:                                                      # qo'shilib ketgan gaplar: vaqt uzunlikka qarab
            share = np.cumsum([0.0] + [weight(units[i].text) for i in g])
            edges = begin + (finish - begin) * share / share[-1]
            for k, i in enumerate(g):
                spans[i] = (float(edges[k]), float(edges[k + 1]))
        at += size
        pos += size / RATE
    return Track(out[:at], spans, _close(marks, stops))


def _close(marks: list[tuple[float, str]], stops: list[tuple[float, float]]) -> list[tuple[float, float, str]]:
    """Har bir subtitrning oxiri: keyingisi boshlanguncha yoki gap tugaguncha (o'qib ulgurish uchun biroz ko'proq)."""
    out = []
    for i, (t, text) in enumerate(marks):
        limit = marks[i + 1][0] - 0.03 if i + 1 < len(marks) else float("inf")
        stop = next((b for a, b in stops if a - 0.01 <= t <= b + 0.01), t + 1.0)
        nxt = i + 1 < len(marks) and marks[i + 1][0] <= stop + 0.01
        end = limit if nxt else min(max(stop + 0.15, t + 0.9), limit)
        out.append((t, max(end, t + 0.1), text))
    return out
