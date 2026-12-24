"""Tayyor ovozni eshitib tekshirish: so'zlar joyidami, takror, shovqin, xirillash, uzilish yo'qmi.

Ikki qism: 1) aniq o'lchovlar (numpy), 2) Google'ning nutqni tanish modeli - audio qayta matnga aylantiriladi va
so'zma-so'z solishtiriladi. Usul 2026-12-21 da ataylab buzilgan audiolarda (shovqin, xirillash, uzilish, takror,
kesilgan gap, bir xil ohang) va 160 ta haqiqiy odam yozuvida sinalgan. Ovozning "tabiiyligi" va "aksenti"
bu yo'l bilan baholanmaydi: sinovda bunday savollar ishonchsiz chiqqan, ularni odam qulog'i baholaydi.
"""
from __future__ import annotations

import asyncio
import base64
import difflib
import logging
import re
import time
from dataclasses import dataclass, field

import numpy as np

from .audio import encode_wav
from .cutter import activity, bare, weight
from .normalize import cyr_to_lat, normalize
from .talaffuz import aytilishi

log = logging.getLogger("ozbek-ovoz.listen")
MODELS = ("gemini-transcribe-1", "gemini-3.5-transcribe")
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


@dataclass
class Word:
    text: str
    start: float                 # soniya; so'z oxiri ishonchsiz keladi, shuning uchun olinmaydi


@dataclass
class Report:
    faults: list[str] = field(default_factory=list)       # jiddiy nuqson: qayta o'qitiladi
    notes: list[str] = field(default_factory=list)        # mayda gap
    missing: list[str] = field(default_factory=list)
    extra: list[str] = field(default_factory=list)
    match: float | None = None                            # so'zlar mosligi 0..1 (eshitib bo'lmasa None)
    measures: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.faults

    @property
    def score(self) -> float:
        """Kichik - yaxshi: bir necha urinishdan eng yaxshisini tanlash uchun."""
        return 10 * len(self.faults) + len(self.notes) + 20 * (1 - (self.match if self.match is not None else 0.97))


# ====================================================================== o'lchovlar
def _frames(x: np.ndarray, n: int, hop: int) -> np.ndarray:
    if len(x) < n:
        return np.zeros((0, n), np.float32)
    return np.lib.stride_tricks.sliding_window_view(x, n)[::hop]


def pitch(x: np.ndarray, rate: int, low: int = 60, high: int = 600) -> np.ndarray:
    """Asosiy ton (Hz) har 10 ms da; jarangsiz joyda 0."""
    n, hop = int(rate * 0.046), int(rate * 0.01)
    out = []
    ref = np.percentile(np.abs(x), 99) + 1e-9
    win = np.hanning(n).astype(np.float32)
    nfft = 2 ** int(np.ceil(np.log2(2 * n)))
    wac = np.fft.irfft(np.abs(np.fft.rfft(win, nfft)) ** 2, nfft)[:n]
    wac = np.maximum(wac / wac[0], 0.15)
    a, b = int(rate / high), min(n - 2, int(rate / low))
    bias = 0.04 * np.log2(np.arange(a, b) / a)
    everything = _frames(x, n, hop)
    for i in range(0, len(everything), 200):                      # uzun audioda xotira to'lmasin
        fr = everything[i:i + 200].astype(np.float32)
        rms = np.sqrt((fr ** 2).mean(1))
        fr = (fr - fr.mean(1, keepdims=True)) * win
        ac = np.fft.irfft(np.abs(np.fft.rfft(fr, nfft)) ** 2, nfft)[:, :n]
        ac = ac / (ac[:, :1] + 1e-12) / wac
        seg = ac[:, a:b]
        k = (seg - bias).argmax(1)
        strong = seg[np.arange(len(seg)), k]
        out.append(np.where((strong > 0.5) & (rms > ref * 0.03), rate / (a + k), 0.0))
    f = np.concatenate(out) if out else np.zeros(0)
    v = np.flatnonzero(f)
    if len(v) > 5:                                                # yakka sakrashlar (oktava xatosi)
        pad = np.pad(f[v], 5, "edge")
        med = np.median(np.lib.stride_tricks.sliding_window_view(pad, 11), axis=1)
        f[v[np.abs(12 * np.log2(f[v] / med)) > 7]] = 0
    return f


def measure(x: np.ndarray, rate: int) -> dict:
    """x: float32 (-1..1). Shovqin, xirillash, uzilish, eng uzun jimlik, ton va uning o'zgaruvchanligi."""
    if len(x) < rate * 0.1 or float(np.abs(x).max()) < 1e-3:
        return {"dur": round(len(x) / rate, 2), "empty": True}
    n = int(rate * 0.02)
    db = 20 * np.log10(np.sqrt((_frames(x, n, n) ** 2).mean(1)) + 1e-6)
    loud = float(np.percentile(db, 90))
    act = db > loud - 32
    idx = np.flatnonzero(act)
    inside = act[idx[0]:idx[-1] + 1] if len(idx) else act
    edge = np.flatnonzero(np.diff(np.concatenate([[1], inside.astype(np.int8), [1]])))
    gaps = (edge[1::2] - edge[::2]) * 0.02
    quiet = db[db < loud - 28]
    if len(quiet) > 4:
        noise = float(np.percentile(quiet, 30) - loud)
    else:                                                         # jim joyi yo'q: uzun audioda bu fon shovqini
        noise = float(np.percentile(db, 3) - loud) if len(x) > 3 * rate else -60.0
    w = _frames(x, int(rate * 0.03), int(rate * 0.03))
    peak = np.abs(w).max(1, keepdims=True)
    on = peak[:, 0] > np.abs(x).max() * 0.35
    flat = float((np.abs(w[on]) > 0.985 * peak[on]).mean() * 100) if on.any() else 0.0
    m = int(rate * 0.003)                                         # so'z ichida 3 ms da to'liq jimlikka tushish
    e = 20 * np.log10(np.sqrt((_frames(x, m, m) ** 2).mean(1)) + 1e-6)
    cuts = int(((e[:-2] > loud - 14) & (e[2:] < loud - 55)).sum() + ((e[2:] > loud - 14) & (e[:-2] < loud - 55)).sum())
    out = {"dur": round(len(x) / rate, 2), "speech": round(len(inside) * 0.02, 2), "loud": round(loud, 1),
           "peak": round(float(np.abs(x).max()), 3), "clip": int((np.abs(x) >= 0.999).sum()), "noise": round(noise, 1),
           "flat": round(flat, 2), "cuts": cuts, "maxgap": round(float(gaps.max()), 2) if len(gaps) else 0.0}
    f = pitch(x, rate)
    v = f[f > 0]
    if len(v) > 25:
        st = 12 * np.log2(v / np.median(v))
        out |= {"f0": round(float(np.median(v))), "range": round(float(np.percentile(st, 95) - np.percentile(st, 5)), 1),
                "voiced": round(len(v) / max(1, int(act.sum()) * 2), 2)}
    return out


# ====================================================================== eshitish
async def hear(x: np.ndarray, rate: int, model: str = MODELS[0], timeout: float = 40) -> list[Word] | None:
    """Audioni so'zlarga aylantiradi. Xizmat javob bermasa None (ovoz tayyorlash to'xtab qolmaydi)."""
    from .tts.gemini import gemini_keys, gemini_post
    if not gemini_keys():
        return None
    wav = encode_wav((np.clip(x, -1, 1) * 32767).astype(np.int16), rate)
    body = {"contents": [{"role": "user", "parts": [
                {"inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(wav).decode()}}]}],
            "generationConfig": {"audioTranscriptionConfig": {
                "languageCodes": ["uz-UZ"], "mode": "VERBATIM", "wordTimestamp": True}}}
    try:
        status, payload = await asyncio.wait_for(gemini_post(URL.format(model=model), body, timeout, timeout), timeout)
    except Exception as e:                                         # tarmoq, vaqt tugashi, limit
        log.info("eshitib bo'lmadi (%s): %s", model, type(e).__name__)
        return None
    if status >= 400 or not isinstance(payload, dict):
        log.info("eshitib bo'lmadi (%s): %s", model, status)
        return None
    words = []
    for cand in payload.get("candidates") or []:
        for part in (cand.get("content") or {}).get("parts") or []:
            for w in (part.get("audioTranscription") or {}).get("words") or []:
                text = str(w.get("word") or "").strip()
                if text:
                    words.append(Word(text, float(str(w.get("startOffset") or "0").rstrip("s") or 0)))
    return words


_APO = re.compile("[ʻ\u02bc'\u2019\u2018`\u00b4]")


def letters(text: str) -> str:
    """Taqqoslash uchun: faqat harflar, oʻ va gʻ bitta belgi."""
    t = _APO.sub("'", cyr_to_lat(bare(text)).lower()).replace("o'", "\u00f6").replace("g'", "\u011f")
    return re.sub(r"[^a-z\u00f6\u011f]+", "", t)


_SOUND = str.maketrans({"q": "k", "x": "h", "\u011f": "g", "\u00f6": "o", "u": "o", "e": "i", "y": "i", "v": "b", "z": "s"})


def sound(word: str) -> str:
    """Tanish modeli adashtiradigan yaqin tovushlar bir xil bo'lsin: "diqqat" - "dekat", "chegirma" - "chekirma"."""
    return re.sub(r"(.)\1+", r"\1", word.translate(_SOUND))


def _words(text: str) -> list[str]:
    return [w for w in (letters(p) for p in re.split(r"[\s\-\u2013\u2014/]+", bare(text))) if w]


def shown(words: list[str], text: str) -> list[str]:
    """Taqqoslash ko'rinishidagi so'zlar foydalanuvchiga odatdagi yozuvda aytiladi: "b\u00f6ladi" -> "bo\u02bbladi"."""
    own = {letters(w): w.strip(" .,!?;:\u2026\"\u00ab\u00bb\u201c\u201d()") for w in re.split(r"[\s\-\u2013\u2014/]+", bare(text))}
    return [own.get(w) or w.replace("\u00f6", "o\u02bb").replace("\u011f", "g\u02bb") for w in words]


def distance(a: str, b: str) -> int:
    """Nechta harf farq qiladi (almashgan, tushgan, qo'shilgan)."""
    row, other, at = np.arange(len(b) + 1), np.array([ord(c) for c in b]), np.arange(len(b) + 1)
    for i, c in enumerate(a, 1):
        row = np.concatenate([[i], np.minimum(row[1:] + 1, row[:-1] + (other != ord(c)))])
        row = np.minimum.accumulate(row - at) + at                # qo'shilgan harf: chapdan bittalab
    return int(row[-1])


# ---------------------------------------------------------------------- sonlar: summa so'zma-so'z to'g'ri aytilishi shart
NUMBERS = ("nol", "bir", "ikki", "uch", "to'rt", "besh", "olti", "yetti", "sakkiz", "to'qqiz", "o'n", "yigirma", "o'ttiz", "qirq", "ellik",
           "oltmish", "yetmish", "sakson", "to'qson", "yuz", "ming", "million", "milliard", "trillion", "butun", "yarim")
_COUNT = sorted(map(letters, NUMBERS), key=len, reverse=True)
_TAIL = re.compile(r"(?:ta(?:si|dan|cha|lik|ga|ni)?|lab|lik|lar|ga|ka|ni|ning|dan|da|i(?:ga|ni|ning|dan|da)|ovi?|gacha|dagi|i?n(?:ch?)?|i?nchi\w*"
                   r"|(?:f?oiz|s\u00f6m|dollar)\w*)?")
LARGE = {"ming", "million", "milliard", "trillion"}
_SHORT = {"t\u00f6qq": "t\u00f6qqiz", "\u00f6tt": "\u00f6ttiz", "sakk": "sakkiz"}             # tez aytilganda oxiri yutiladi: "to'qq yuz", "o'tt sakkiz"


def _count(word: str) -> list[str]:
    """So'zdagi sonlar. Tinglovchi ularni ba'zan qo'shib yozadi: "to'qqizing" - to'qqiz ming, "elligolti" - ellik olti."""
    word = _SHORT.get(word) or re.sub(r"^ellig(?:i$)?", "ellik", word)
    for n in _COUNT:
        if word.startswith(n):
            rest = word[len(n):]
            if _TAIL.fullmatch(rest):
                return [n]
            if rest == "ing":
                return [n, "ming"]
            if more := _count(rest):
                return [n, *more]
    if len(word) >= 5:                                             # "milliyard", "oltmsh": bitta harfi boshqacha yozilgan
        return next(([n] for n in _COUNT if len(n) >= 5 and n[0] == word[0] and abs(len(n) - len(word)) < 2 and distance(n, word) < 2), [])
    return []


def counts(words: list[str]) -> list[str]:
    """So'zlardagi hamma sonlar, tartib bilan."""
    return [n for w in words for n in _count(w)]


def begins(part: str) -> list[str]:
    """Shu harflar bilan boshlanadigan son so'zlari: "ik" - ikki."""
    return [n for n in _COUNT if n.startswith(part)]


def numbers(words: list[str], own: set[str] | None = None) -> list[str]:
    """Matndagi sonlar ketma-ketligi. "Bir ming" bilan "ming", "ikki yarim" bilan "ikki butun o'ndan besh" bir xil, yolg'iz "bir" son emas.

    "Milliard"ni lokal tinglovchi turlicha yozadi: "milli dard", "milli ard", "milard", "millia" ("million" bunday yozilmaydi).
    own - eshitilganini tekshirishda matnning o'z so'zlari: "milliy dars" son emas."""
    out: list[str] = []
    run: list[str] = []
    rest = [*words, ""]
    while rest:
        n, w = _count(rest[0]), rest.pop(0)
        if not n and own is not None and w not in own and (m := re.fullmatch(r"mil+(?!ion)(\w{0,6})", w)):
            if re.search("[ard]", m[1]):
                n = ["milliard"]
            elif m[1][:1] == "i" and rest and len(rest[0]) <= 5 and re.search("[rd]", rest[0]) and rest[0] not in own and not _count(rest[0]):
                n = ["milliard"]
                rest.pop(0)
        if n:
            run += n
            continue
        if run != ["bir"]:
            run = " ".join(run).replace("butun \u00f6n besh", "yarim").replace("nol yarim", "yarim").split()
            out += [x for i, x in enumerate(run)
                    if not (x == "bir" and run[i + 1:i + 2] in (["ming"], ["yuz"]) and (not i or run[i - 1] in LARGE))]
        run = []
    return out


def counting(text: str) -> float:
    """Matn harflarining qancha qismi son so'zlarida: "narxi olti ming so'm" - 0,5. Bitta so'zli son ("ikki yil") hisobga olinmaydi - 0."""
    words = _words(text)
    sizes = [len(w) for w in words if _count(w)]
    return sum(sizes) / sum(map(len, words)) if len(sizes) > 1 else 0.0


def miscounted(text: str, heard: list[Word]) -> bool:
    """Sonlar matndagidan boshqacha eshitildimi."""
    want = _words(text)
    return numbers(want) != numbers(_words(_heard_text(heard)), set(want))


def _heard_text(words: list[Word]) -> str:
    """Tanish modeli sonlarni raqam bilan yozadi (40, 30%): ularni ham biz o'qigandek so'zga aylantiramiz."""
    return normalize(" ".join(w.text for w in words))


def compare(expected: str, words: list[Word], talaffuz: str | None = None) -> tuple[list[str], list[str], float]:
    """(eshitilmagan so'zlar, ortiqcha so'zlar, moslik). Yozilishi sal farq qilgan so'z xato hisoblanmaydi.

    talaffuz - matn aytilishicha yozilgan bo'lsa ("olvotti"): tanish modeli adabiy yozadi ("olyapti"), u ham shunga o'giriladi."""
    want, got = _words(expected), _words(aytilishi(_heard_text(words), talaffuz))
    missing, extra, wrong = [], [], 0
    for op, a, b, c, d in difflib.SequenceMatcher(None, want, got, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        left, right = sound("".join(want[a:b])), sound("".join(got[c:d]))
        if left and right:
            near = difflib.SequenceMatcher(None, left, right, autojunk=False)
            if near.ratio() >= 0.6:                                # "rostdanmi" - "rostanmi": tanish xatosi
                continue
            same = sum(m.size for m in near.get_matching_blocks())
            if same < 0.6 * len(left):
                missing += want[a:b]
            if same < 0.6 * len(right):
                extra += got[c:d]
        elif left:
            missing += want[a:b]
        else:
            extra += got[c:d]
    wrong = len(missing) + len(extra)
    return missing, extra, max(0.0, 1 - wrong / max(1, len(want)))


def locate(texts: list[str], words: list[Word], talaffuz: str | None = None) -> list[tuple[float, float] | None]:
    """Har bir gapning birinchi va oxirgi so'zi qachon boshlangan (harflar bo'yicha moslab)."""
    heard, own, i = "", [], 0
    groups: list[Word] = []                                        # "125" "000" -> bitta son
    while i < len(words):
        j, text = i + 1, words[i].text
        while j < len(words) and text[-1:].isdigit() and words[j].text[:1].isdigit():
            text += " " + words[j].text
            j += 1
        groups.append(Word(normalize(text) if re.search(r"\d", text) else text, words[i].start))
        i = j
    for n, w in enumerate(groups):
        one = letters(aytilishi(w.text, talaffuz))
        heard += one
        own += [n] * len(one)
    wanted = [letters(t) for t in texts]
    full = "".join(wanted)
    link: list[int | None] = [None] * len(full)
    for a, b, size in difflib.SequenceMatcher(None, full, heard, autojunk=False).get_matching_blocks():
        if size >= 3 or size == len(full):
            for k in range(size):
                link[a + k] = own[b + k]
    out: list[tuple[float, float] | None] = []
    at = 0
    for part in wanted:
        hit = [x for x in link[at:at + len(part)] if x is not None]
        at += len(part)
        out.append((groups[min(hit)].start, groups[max(hit)].start) if len(hit) >= max(2, 0.5 * len(part)) else None)
    for i in range(len(out) - 1):                                  # tartib buzilgan bo'lsa, ishonmaymiz
        if out[i] and out[i + 1] and out[i][1] > out[i + 1][0]:
            out[i] = out[i + 1] = None
    return out


def check(x: np.ndarray, rate: int, texts: list[str], words: list[Word] | None, *, quiet_style: bool = False,
          loud_style: bool = False, talaffuz: str | None = None) -> Report:
    """Bitta audioga xulosa. texts - unda aytilishi kerak bo'lgan gaplar (o'qiladigan ko'rinishda)."""
    m = measure(x, rate)
    r = Report(measures=m)
    if m.get("empty"):
        r.faults.append("boʻsh audio")
        return r
    dur = m["dur"]
    if m["noise"] > (-22 if quiet_style else -30):
        r.faults.append("shovqin")
    if m["clip"] > 40 or m["flat"] > (6.0 if loud_style else 3.0):
        r.faults.append("xirillash")
    if m["cuts"] > 6 + dur / 12:
        r.faults.append("uzilish")
    if m["maxgap"] > 3.5:
        r.faults.append("uzun jimlik")
    if m.get("range", 9) < 1.2 and dur > 4 and not quiet_style:
        r.faults.append("bir xil ohang")
    spoken = letters("".join(texts))
    if words is None:                                              # eshitib bo'lmadi: davomiylikdan taxmin qilamiz
        if spoken and not 0.065 * weight(" ".join(texts)) <= dur <= len(spoken) / 4 + 8:      # yarmi kesilgan bo'lsa ham
            r.faults.append("davomiylik matnga mos emas")
        return r
    r.missing, r.extra, r.match = compare(" ".join(texts), words, talaffuz)
    total = max(1, len(_words(" ".join(texts))))
    if len(r.missing) >= 3 or (len(r.missing) >= 2 and len(r.missing) / total > 0.08) \
            or (total <= 5 and serious(r.missing, " ".join(texts))):
        r.faults.append(LOST)
    elif r.missing:
        r.notes.append("soʻz tushib qolgan boʻlishi mumkin")
    if len(r.extra) >= 4 or (len(r.extra) >= 2 and len(r.extra) / total > 0.15):
        r.faults.append("ortiqcha yoki takror soʻz")
    elif r.extra:
        r.notes.append("ortiqcha soʻz boʻlishi mumkin")
    if miscounted(" ".join(texts), words):
        r.faults.append(NUMBER)
    if words and not any("<" in t for t in texts):                 # bitta so'zga juda uzun ovoz: g'o'ldirash yoki takror
        act = np.concatenate([[0.0], np.cumsum(activity(x, rate)) * 0.01])
        marks = [w.start for w in words] + [dur]
        busy = [act[min(len(act) - 1, int(b * 100))] - act[min(len(act) - 1, int(a * 100))] for a, b in zip(marks, marks[1:])]
        if max(busy) > 3.2:
            r.faults.append("gʻalati uzun tovush")
    return r


LOST = "soʻz tushib qolgan"
NUMBER = "son yoki summa boshqacha eshitildi"


def serious(missing: list[str], text: str) -> bool:
    """Tushib qolgan so'z rostdan jiddiymi. Bitta qisqa so'zni ("ha", "bu") tanish modelining o'zi ko'p eshitmay qoladi."""
    return len(missing) >= 2 or sum(map(len, missing)) >= 4 or (bool(missing) and len(_words(text)) <= len(missing))


WORD_FAULTS = {LOST, "ortiqcha yoki takror soʻz", NUMBER}


async def inspect(x: np.ndarray, rate: int, texts: list[str], *, quiet_style: bool = False, loud_style: bool = False,
                  timeout: float | None = None, talaffuz: str | None = None) -> tuple[Report, list[Word] | None]:
    """Audioni eshitib, xulosa va so'zlar vaqtini qaytaradi.

    Bitta model so'zni eshitmay qolishi mumkin (odam yozuvlarida 60 tadan 3 tasida shunday bo'lgan), shuning uchun
    so'zda xato chiqsa ikkinchi model ham eshitadi: ikkalasi ham topmagan so'z yo'q deb hisoblanadi.
    timeout - ikkala tinglashga jami vaqt: tinglovchi band bo'lsa, tayyor ovoz uni uzoq kutmaydi.
    """
    end = time.monotonic() + (timeout or min(40.0, 14 + 0.35 * len(x) / rate))
    words = await hear(x, rate, MODELS[0], end - time.monotonic())
    first = await asyncio.to_thread(check, x, rate, texts, words, quiet_style=quiet_style, loud_style=loud_style, talaffuz=talaffuz)
    if words is None or not WORD_FAULTS & set(first.faults):
        return first, words
    again = await hear(x, rate, MODELS[1], max(6.0, end - time.monotonic()))
    if again is None:
        return first, words
    second = await asyncio.to_thread(check, x, rate, texts, again, quiet_style=quiet_style, loud_style=loud_style, talaffuz=talaffuz)
    return (second, again) if second.score < first.score else (first, words)
