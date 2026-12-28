"""Gapiring modelining nozik joylari va ularni aylanib o'tish. Hammasi haqiqiy modelda o'lchangan (2026-12-22).

Juda uzun gapda model so'z yo'qotadi: u nafas olsa bo'ladigan joyidan bo'linadi, son o'rtasidan emas.
Qisqa gapdan keyin ("Ha.", "Kafolat ikki yil.") o'zidan so'z qo'shib ketadi, 12-30 harfli gaplarning 12 foizida ham:
gap aytib bo'lingan joy topiladi va o'qish shu yerda to'xtatiladi. Ba'zan so'z o'rniga "mmm" deb g'o'ng'irlaydi: qayta o'qiladi.
BOSH HARFLI so'zni buzib o'qiydi (48 o'qishdan 32 tasida): so'z kichik harfda beriladi, oldiga vergul qo'yiladi.
Vergul ohangni o'rtacha 3 yarim tonga ko'taradi, ya'ni urg'u haqiqatan eshitiladi, xato esa ko'paymaydi.
"""
from __future__ import annotations

import math
import re
from functools import lru_cache

import numpy as np

from ..cutter import activity, cut, weight
from ..listen import LARGE, NUMBERS, counting
from .base import RATE, Unit

PIECE = {"narrator": (280, 340)}                      # bir nafasda: (gaplar shu uzunlikkacha birlashadi, bitta gap shundan uzun bo'lsa bo'linadi)
USUAL = (150, 240)
STRETCH = 170                                         # tinish belgisiz joy bundan uzun bo'lmaydi, belgi
BRIEF = 60                                            # harf: shundan qisqa gapda model o'z vaqtida to'xtamasligi mumkin
HUM = 0.45                                            # soniya: tovush shuncha vaqt o'zgarmasa, bu so'z emas
STEP = 0.08                                           # model bir qadamda shuncha ovoz yaratadi, soniya
AROUND = ("Bugun havo yaxshi.", "Ertaga ko'rishamiz.")          # qisqa matn shu ikki gap orasida o'qiladi (Speaker.among)

_SENTENCE = re.compile(r"(?<=[.!?\u2026])[\"\u201d\u00bb)]*\s+")
_CLAUSE = re.compile(r"(?<=[,;:])\s+|\s+[\u2014\u2013-]\s+")
_NUMERIC = re.compile(rf"(?:{'|'.join(NUMBERS)})(?:i?nchi|ta|tadan|dan|lab|lik)?")
_OPENS = {"va", "hamda", "lekin", "ammo", "biroq", "chunki", "yoki", "balki", "agar", "shuningdek", "negaki", "ya'ni", "garchi"}
_INNER = re.compile(r"[,;:.!?\u2026](?=[\"\u201d\u00bb)]*\s+\S)|\s[\u2014\u2013-]\s")
_BULLET = re.compile(r"^[-\u2013\u2014\u2022\u25cf\u25aa*]\s+")
_ITEM = re.compile(r"[-\u2013\u2014\u2022\u25cf\u25aa*]\s|\d{1,3}\s?\)|\d{1,3}\.\s*[^\W\d_]|\d{1,3}\s?-\s?\w+\s?:|[^\W\d_][.)]\s")      # "- ...", "2) ...", "2. ...", "2-qadam: ...", "b) ..."
_VALUE = re.compile(r"[+$\u20ac\u2116]?\s?\d")                                              # "50% gacha", "+998 90 ...", "$5"
_STOPPED = re.compile(r"[.!?\u2026,;:\]\u2014\u2013-][\"\u201d\u00bb)]*$")
_SHUT = re.compile(r"[bdgkpqt]['\u02bb\u02bc\u2018\u2019`]?(?:(?:ch|[bdgkpqt])[aeiou]['\u02bb\u02bc\u2018\u2019`]?)?\W*$", re.I)
_CLOSES = re.compile(r"(?:esa|uchun|bilan|deb|keyin|so'ng|sababli|tufayli|bo'yicha|haqida|.{2,}(?:ib|gach|kach|qach|ganda|kanda|qanda|guncha|sa|gani|ligi))")


# Bosh harflarda yoziladigan, lekin urg'u bo'lmagan so'zlar: model ularni shu ko'rinishida o'qiydi
ACRONYMS = frozenset("""AQSH OAV OTM MDH DAN DTM STIR UZI EKG MSKT MRT NDS OIV OITS NATO UNESCO YUNESKO UNICEF COVID FIFA UEFA NASA OPEK EXPO
    SMS IT AI SMM HR CRM ID VIP IELTS TOEFL CEFR SAT PDF QR BYD USB GPS VPN PIN IP URL API GPT SIM LTE HDMI SSD RAM CPU TV HTML OTP LED OLED
    KIA ASUS OPPO VIVO ZARA IKEA HUMO CLICK PAYME UZCARD VISA OK PR SEO CEO KPI DJ USD EUR RUB UZS""".split())
# Harflab o'qilganda buziladi ("QQS" - "qirqiz"): to'liq aytiladi, foydalanuvchi buni "Qanday o'qiladi"da ko'radi
WHOLE = {"QQS": "qo\u02bbshilgan qiymat solig\u02bbi", "OAV": "ommaviy axborot vositalari", "OAVlar": "ommaviy axborot vositalari",
         "YATT": "yakka tartibdagi tadbirkor", "IIV": "Ichki ishlar vazirligi", "MFY": "mahalla fuqarolar yig\u02bbini",
         "DXM": "davlat xizmatlari markazi", "MIB": "Majburiy ijro byurosi", "SSV": "Sog\u02bbliqni saqlash vazirligi",
         "FVV": "Favqulodda vaziyatlar vazirligi", "XK": "xususiy korxona", "QK": "qo\u02bbshma korxona"}
# Telefon raqami oldidagi "+" aytilmaydi: F1 va M1 "plyus"ni qanday yozilmasin buzadi ("pulus", "pl yuz"), raqamni esa odamlar ham usiz aytadi.
# "Ming"siz ketma-ket besh va undan ortiq son so'zi bitta son bo'lolmaydi, demak bu telefon raqami
_DIGIT = "(?:%s)" % "|".join(sorted(set(NUMBERS) - set(LARGE), key=len, reverse=True)).replace("'", "['\u02bb\u02bc\u2018\u2019`]")
PHONE_PLUS = re.compile(rf"\bplyus\b,?\s+(?=(?:{_DIGIT}\b[\s,.\-]+){{4}}{_DIGIT}\b)", re.I)
# Aytilishi o'sha-o'sha, faqat modelga tushunarli yozuv
_SPELL = [(PHONE_PLUS, ""), (re.compile(r"\b(s)ihat[-\u2013 ]+(?=salomat)", re.I), r"\1ixat "), (re.compile(r"\bINN(?=[a-z]*\b)"), "i en en"), (re.compile(r"\bVIP(?=[a-z]*\b)"), "vip")]
_CAPS = re.compile(r"(?<![\w'\u02bb\u02bc\u2018\u2019`-])(?:[A-Z]['\u02bb\u02bc\u2018\u2019`]?){2,}(?:-(?:[A-Z]['\u02bb\u02bc\u2018\u2019`]?){2,})*(?![\w-])")
_SMALL = {"bu", "va", "ha", "ne", "na", "shu", "uy", "o'z", "o't", "oq", "oy", "ol", "ber", "et", "ey", "eh", "oh", "u"}
_FINAL = """rt lt nt st rs rk lk nk nd rd ld rq lq zm sm lm rm ft xt ks ns rf lf rx br dr kr tr mr zr sr hr vr ql kl hl sl qt hm rz rj nj nz bt qs
    kt pt yt rb lb sb zb yb yd yf yl yn yr fs fz sf nf jm sq zq vq vj nc rc lc""".split()          # "ch" bu yerda c, "sh" - s
_FIRST = "st sp sk pl pr kr tr gr br kl fl fr dr gl bl sm sn kv dv sv sl sx ps".split()
_LINKS = {"va", "hamda", "yoki", "ham", "lekin", "ammo", "biroq", "eng", "bu", "shu", "u", "o'sha"}       # bulardan keyin vergul qo'yilmaydi
_TAILS = set("""haqida bilan uchun kabi singari bo'yicha orqali tufayli sababli qadar keyin oldin esa ham edi ekan emas deb degan
    kerak mumkin lozim""".split())                     # bulardan oldin ham: gap shu so'zdan boshlanmaydi


def _sayable(word: str) -> bool:
    """So'z sifatida aytsa bo'ladimi. "MUHIM" - ha, "BMT", "INN", "XTV" - yo'q, ular harflab o'qiladi."""
    w = _word(word)
    if {w.upper(), re.sub(r"(?<=\w\w)(?:LAR)?(?:NING|NI|GACHA|GA|DAGI|DAN|DA)?$", "", w.upper())} & ACRONYMS or len(w) < 3 and w not in _SMALL:
        return False
    w = w.replace("sh", "s").replace("ch", "c").replace("ng", "n").replace("o'", "o").replace("g'", "g").replace("'", "")
    if len(w) == 2:
        return True
    m = re.fullmatch(r"([^aeiou]{0,2})(?:[aeiou]{1,2}[^aeiou]{1,3})*?[aeiou]{1,2}([^aeiou]{0,2})", w)
    return bool(m and not re.search(r"([aeiou])\1", w) and (len(m[1]) < 2 or m[1] in _FIRST) and (len(m[2]) < 2 or m[2] in _FINAL))


def respell(text: str) -> str:
    """"Sizga sihat-salomatlik": har ikki ovoz "sihat"ni tushirib qoldiradi, "sixat salomatlik" to'g'ri o'qiladi."""
    for old, new in _SPELL:
        text = old.sub(new, text)
    return text


# "Milliard"ni model har ikki o'qishning birida "million" deydi (144 o'qishdan 69 tasida). Shunday yozilsa va summa davomidan oldin
# vergul qo'yilsa, 144 dan 133 tasi to'g'ri chiqadi (o'nta yozilish sinalgan)
_BILLION = re.compile(r"\b(mil)liard(?!er)(\w*)(?=(\s+(?:%s))?\b)" % "|".join(NUMBERS).replace("'", "['\u02bb\u02bc\u2018\u2019`]"), re.I)


def sums(text: str) -> str:
    """Summa modelga shu ko'rinishda beriladi: "uch milliard to'rt yuz" -> "uch miliard, to'rt yuz"."""
    return _BILLION.sub(lambda m: f"{m[1]}iard{m[2]}{',' if m[3] and not m[2] else ''}", text)


def stress(text: str) -> str:
    """BOSH HARFLI so'z modelga urg'u bo'lib yetib boradi: "Bu juda MUHIM masala" -> "Bu juda, muhim masala"."""
    out, at = "", 0
    for m in _CAPS.finditer(text):
        if not all(map(_sayable, m[0].split("-"))):
            continue
        before = out + text[at:m.start()]
        last = _word(before.split()[-1]) if before.split() else ""
        joined = at and not text[at:m.start()].strip()             # "HECH KIM": ikkalasi bitta urg'u
        begin = not re.search(r"\w", before) or re.search(r"[.!?\u2026][\"\u00bb\u201d)]*\s*$", before)
        number = _NUMERIC.fullmatch(last) and _NUMERIC.fullmatch(_word(m[0]))          # "yigirma BESH ming" bitta son
        if not joined and not begin and not number and last not in _LINKS and re.search(r"[\w'\u02bb\u02bc\"\u00bb\u201d)]\s+$", before):
            before = before.rstrip() + ", "
        word = m[0].lower()
        out, at = before + (word[0].upper() + word[1:] if begin else word), m.end()
    return out + text[at:]


def _word(w: str) -> str:
    return re.sub("[\u02bb\u02bc\u2018\u2019`]", "'", w.lower()).strip(".,!?;:\"\u00ab\u00bb()")


def _spread(text: str) -> list[str]:
    """Tinish belgisiz uzun joyni teng bo'laklarga ajratadi: bog'lovchi oldidan yoki ravishdosh keyinidan, son ichidan emas."""
    words = text.split()
    bare = [_word(w) for w in words]
    ends = np.cumsum([len(w) + 1 for w in words]) - 1
    out, begin = [], 0
    while ends[-1] - (ends[begin - 1] if begin else 0) > STRETCH:
        base = ends[begin - 1] if begin else 0
        left = ends[-1] - base
        goal = base + left / -(-left // STRETCH)
        spots = [i for i in range(begin, len(words) - 1) if ends[i] - base <= STRETCH + 15] or [begin]

        def price(i: int) -> float:
            if _NUMERIC.fullmatch(bare[i]):
                kind = 3.0                                # son yakunlanmagan yoki birligi ("so'm") hali aytilmagan
            else:
                kind = 0.0 if bare[i + 1] in _OPENS or _CLOSES.fullmatch(bare[i]) else 1.0
            return kind + 4 * abs(float(ends[i]) - goal) / STRETCH
        at = min(spots, key=price)
        out.append(" ".join(words[begin:at + 1]))
        begin = at + 1
    return [*out, " ".join(words[begin:])]


def pieces(text: str, role: str = "") -> list[str]:
    """Matn modelga shu bo'laklarda beriladi. Odatdagi gap bo'linmaydi."""
    limit, hard = PIECE.get(role, USUAL)
    text = text.strip()
    if len(text) <= limit:
        return [text] if text else []
    parts: list[str] = []
    for s in _SENTENCE.split(text):
        if len(s) <= hard:
            parts.append(s)
            continue
        cur = ""
        for clause in (c for one in _CLAUSE.split(s) for c in _spread(one.rstrip(",;:"))):
            if cur and len(cur) + 2 + len(clause) > limit:
                parts.append(cur)
                cur = clause
            else:
                cur = f"{cur}, {clause}" if cur else clause
        parts.append(cur)
    out: list[str] = []
    for p in parts:
        if out and len(out[-1]) + 1 + len(p) <= limit and re.search(r"[.!?\u2026]$", out[-1]):
            out[-1] += " " + p
        elif p:
            out.append(p)
    return out


def together(a: Unit, b: Unit) -> bool:
    """Ikki gap orasida hech narsa o'zgarmaydimi: ovoz, uslub va sur'at o'sha, aniq pauza, effekt yoki yangi abzats yo'q."""
    look = lambda u: (u.voice, u.speaker, u.emotion, u.pace, u.model, u.rate, u.gain)  # noqa: E731
    return look(a) == look(b) and a.pause is None and not a.soft and not a.effects


def runs(units: list[Unit]) -> list[list[int]]:
    """Qaysi gaplar birga, bir nafasda o'qiladi.

    Har gap alohida o'qilsa, ohang har safar noldan boshlanadi: nutq vokzaldagi e'londek uzuq-yuluq chiqadi. Shuning uchun
    bir xil ovoz va uslubdagi gaplar model bemalol ko'taradigan uzunlikkacha birlashadi (guruhlar uzunligi bir-biriga yaqin)."""
    out: list[list[int]] = []
    at = 0
    while at < len(units):
        end = at + 1
        while end < len(units) and units[at].voice != "saida" and together(units[end - 1], units[end]):
            end += 1
        limit = PIECE.get((units[at].emotion or "").split("-")[0], USUAL)[0]
        out += [[at + i for i in run] for run in _balance(units[at:end], limit)]
        at = end
    return out


def _balance(units: list[Unit], limit: int) -> list[list[int]]:
    """Gaplarni kam va teng guruhlarga bo'ladi; guruh iloji bo'lsa qator oxirida tugaydi.

    Bir necha qatorga ko'chirib yozilgan gap bo'linmaydi (uni pieces() verguldan bo'ladi). Umuman tinish belgisi yo'q uzun matn - bo'linadi."""
    best, back = [0.0] + [math.inf] * len(units), [0] * (len(units) + 1)
    goes = [_goes_on(a, b) for a, b in zip(units, units[1:])] + [False]
    for j in range(1, len(units) + 1):
        size, one = -1, True
        for i in range(j - 1, -1, -1):
            size += len(units[i].text) + 1
            one = one and (i == j - 1 or goes[i])
            if size > (3 * limit if one else limit) and i < j - 1:
                break
            line = j == len(units) or units[j].line != units[j - 1].line
            price = best[i] + 0.4 + (1 - min(size, limit) / limit) ** 2 + (1.0 if goes[j - 1] else 0 if line else 0.15)
            if price < best[j]:
                best[j], back[j] = price, i
    out, j = [], len(units)
    while j:
        out.append(list(range(back[j], j)))
        j = back[j]
    return out[::-1]


def _joint(a: Unit, b: Unit) -> str:
    """Birga o'qiladigan ikki gap orasiga qo'yiladigan belgi. Keyingi qator nimadan boshlanishi asl yozuvidan bilinadi: "2." modelga "ikki." bo'lib boradi.

    Tinish belgisiz tugagan qatordan keyin ham to'xtaladi: sarlavha va ro'yxat qatorlari bir-biriga yopishib ketmasin.
    Keyingisi kichik harfdan boshlansa yoki qator "va", "bu" bilan tugasa, gap davom etyapti."""
    after, last = b.source.lstrip("\"\u00ab\u201c("), _word(a.text.rpartition(" ")[2])
    if _STOPPED.search(a.text):
        return " "
    if _ITEM.match(b.source) or _VALUE.match(a.source) and _VALUE.match(after):
        return ". "
    goes = after[:1].islower()
    if last in _LINKS or goes and (len(a.text) >= 30 or a.source[-1:].isdigit() or _word(after.split()[0]) in _TAILS):
        return " "
    return ", " if goes or _VALUE.match(after) else ". "


def _goes_on(a: Unit, b: Unit) -> bool:
    """Bitta gap ikki qatorga ko'chirib yozilganmi: orasida to'xtalmaydi."""
    return _joint(a, b) == " " and not _STOPPED.search(a.text)


def flow(run: list[Unit]) -> str:
    """Birga o'qiladigan gaplardan bitta matn."""
    out = run[0].text
    for a, b in zip(run, run[1:]):
        out += _joint(a, b) + _BULLET.sub("", b.text)
    return out


def solid(run: list[Unit]) -> list[list[Unit]]:
    """Ikki qatorga ko'chirib yozilgan gap bitta bo'lakda: uning o'rtasi ovozda eshitilmaydi.

    Bunday joyda chegara izlansa, har safar boshqa joyi topiladi (16 o'qishdan 16 tasida)."""
    out = [[run[0]]]
    for a, b in zip(run, run[1:]):
        if _goes_on(a, b):
            out[-1].append(b)
        else:
            out.append([b])
    return out


def stops(text: str) -> int:
    """Gap ichida nechta joyda to'xtaladi: vergul, tire, birga yozilgan gaplar orasidagi nuqta."""
    return len(_INNER.findall(text))


def stops_at(text: str) -> list[int]:
    """Shu to'xtaladigan joylarning matndagi o'rni."""
    return [m.start() for m in _INNER.finditer(text)]


def brief(text: str) -> bool:
    """Qisqa gapmi (tovush belgisi bo'lsa, yo'q: kulgi ham alohida bo'lak bo'lib eshitiladi)."""
    return "[" not in text and len(re.findall(r"[^\W\d_]", text)) < BRIEF


def around(text: str) -> str:
    """Qisqa matn ikki yordamchi gap orasida (Speaker.among)."""
    return f"{AROUND[0]} {text}{'' if _STOPPED.search(text) else '.'} {AROUND[1]}"


def middle(x: np.ndarray, text: str) -> np.ndarray | None:
    """around(text) o'qilgan ovozdan matnning o'zini kesib oladi; joyi aniq topilmasa None.

    Oxirgi yordamchi gap boshidagisidan uzun bo'lmaydi (145 o'qishdan 144 tasida): uzunroq chiqsa, unga matnning oxirgi so'zi
    qo'shilib ketgan yoki model o'zidan so'z qo'shgan."""
    texts = [AROUND[0], *_SENTENCE.split(text), AROUND[1]]                         # har gap alohida: pauzalar soni ham mos kelsin
    spans, _ = cut(x, RATE, texts, rests=[stops(t) for t in texts])
    if not spans:
        return None
    (_, before), (start, _), (_, end), (after, _), voiced = spans[0], spans[1], spans[-2], spans[-1], activity(x, RATE)
    first, last = voiced[:round(before * 100)].sum(), voiced[round(after * 100):].sum()
    if not 0.45 * first <= last <= first:
        return None
    return x[int(max(before, start - 0.04) * RATE):int(max(end + 0.02, after - 0.04) * RATE)]


def join(parts: list[np.ndarray], texts: list[str]) -> np.ndarray:
    """Bo'lib o'qilgan gapni ulaydi: gap o'rtasida qisqa nafas, nuqtadan keyin odatdagi pauza."""
    if len(parts) < 2:
        return parts[0] if parts else np.zeros(0, np.float32)
    out: list[np.ndarray] = []
    for n, (x, text) in enumerate(zip(parts, texts)):
        on = np.flatnonzero(activity(x, RATE))
        a = max(0, int((on[0] * 0.01 - 0.04) * RATE)) if n and len(on) else 0
        b = min(len(x), int((on[-1] * 0.01 + 0.09) * RATE)) if n + 1 < len(parts) and len(on) else len(x)
        out.append(x[a:b])
        if n + 1 < len(parts):
            out.append(np.zeros(int(RATE * (0.4 if re.search(r"[.!?\u2026]$", text) else 0.12)), np.float32))
    return np.concatenate(out)


def watch(tts) -> list[float]:
    """Modelning har qadamdagi "gap tugadi" qiymati shu ro'yxatga yozib boriladi: paket uni tashqariga bermaydi."""
    values: list[float] = []
    inner = getattr(tts, "_tts", None)
    step = getattr(inner, "_main", None)
    if step is None:                                  # paketning ichi boshqacha: faqat jimlikka qaraladi
        return values

    def main(sequence, *rest):
        out = step(sequence, *rest)
        if sequence.shape[1]:                         # 0 - ovoz va matnni o'qib olish, qadam emas
            values.append(float(out[1]))
        return out
    inner._main = main
    return values


@lru_cache(64)
def _marks(text: str) -> tuple[tuple[float, ...], float]:
    """Gap ichidagi tinish belgilarining o'rni (matnning qancha qismi aytilgach, 0-1) va davomiylikning pauzasiz ulushi."""
    whole = weight(text) or 1.0
    spots = tuple(weight(text[:m.start()]) / whole for m in _INNER.finditer(text))
    voiced = 0.09 * whole + 0.17
    return spots, voiced / (voiced + 0.3 * len(spots))


def _past(share: float, pauses: list[float], text: str) -> float:
    """Shu jimlik gap oxirida degan taxmin "ichki tinish belgisida" degan taxmindan qancha ishonchli (0 - teng).

    Har taxmin sur'atni beradi: u odatdagidan qancha uzoq bo'lsa va oldingi pauzalar joyiga tushmasa, taxmin shuncha zaif."""
    spots, voiced = _marks(text)

    def price(at: float, before: tuple[float, ...]) -> float:
        pace = share / (at * voiced)
        return abs(math.log(pace)) / 0.25 + sum(min([abs(p / (pace * voiced) - m) / 0.1 for p in pauses] + [1.5]) for m in before)
    return min((price(m, spots[:n]) for n, m in enumerate(spots)), default=99.0) - price(1.0, spots)


def said(x: np.ndarray, text: str, seconds: float, signs: list[float], slow: bool = False) -> float | None:
    """Gap qayerda aytib bo'lingan (soniya); hali tugamagan bo'lsa None. seconds - odatda shuncha davom etadi, slow - pauzasi ko'p uslub.

    Gap tugagach 0,1-0,2 soniyada modelning "tugadi" qiymati ko'tariladi (o'rtacha -6,7, gap ichida -10,5), lekin paket
    -4 dan oshishini kutadi va ba'zan o'zidan so'z qo'shib ketadi. Shuning uchun jimlik, qiymat va davomiylik birga qaraladi."""
    on = np.flatnonzero(activity(x, RATE))
    if not len(on):
        return None
    total, inner, pauses, amounts = len(x) / RATE, bool(_marks(text)[0]), [], counting(text) > 0.25
    shut = bool(_SHUT.search(text))                   # oxiri "-ibdi", "-yapti", "kerak": og'iz yumilib, 0,17 soniyagacha jim turadi
    for i in [*np.flatnonzero(np.diff(on) * 0.01 > 0.1), len(on) - 1]:
        end = float(on[i] + 1) * 0.01
        quiet = (float(on[i + 1]) * 0.01 if i + 1 < len(on) else total) - end
        share, sign = (i + 1) * 0.01 / seconds, max(signs[math.ceil(end / STEP):int((end + 0.4) / STEP) + 1], default=-99.0)
        if quiet <= 0.1:
            continue
        # "Mahsulot bor, shoshiling": vergulda ham uzoq jim turiladi, qiymat ham ko'tariladi. U yerda o'qish kesilmasin
        comma = inner and (sign > -4 or _past(share, pauses, text) + min(3.0, max(-3.0, (sign + 8.5) / 1.5)) < 0.5)
        pauses.append(share)
        if comma:
            continue
        if amounts:                                   # "ellik ikki ming ... to'rt yuz so'm": "ming"dan keyin ham uzoq jim turadi, summa yarmida kesilmasin
            if quiet > 0.17 and (sign > -7.5 and share > 0.7 or share > 1.25 and quiet > 0.35):
                return end
            continue
        done = (sign > -7 and share > 0.55 or sign > -8.5 and share > 0.6 or share > 0.95 and quiet > 0.2 and sign > -10.3
                or share > (1.0 if slow else 0.8) and quiet > 0.35)      # model davom etmoqchi, lekin matn tugagan: gap ichida bunday pauza yo'q
        if done and quiet > 0.17 or not shut and quiet > 0.12 and share > 0.75 and sign > -8.5:
            return end
    return None


def ending(x: np.ndarray, end: float) -> np.ndarray:
    """Gap aytib bo'lingach o'qish to'xtatilganda: oxirgi tovushning so'nishi va xona jimligi qoladi, keyingi tovushgacha."""
    on = activity(x, RATE)
    more = np.flatnonzero(on[int(round((end + 0.05) * 100)):])
    stop = min(len(x), int((end + 0.05 + (more[0] * 0.01 - 0.03 if len(more) else 9.0)) * RATE))
    x, soft = x[:max(stop, int((end + 0.03) * RATE))].copy(), int(0.05 * RATE)
    x[-soft:] *= np.linspace(1, 0, soft, dtype=np.float32)[-len(x[-soft:]):]
    return np.concatenate([x, np.zeros(max(0, int((end + 0.4) * RATE) - len(x)), np.float32)])


def _bank(size: int = 512, bands: int = 24) -> np.ndarray:
    """Quloqqa mos chastota oraliqlari: 120 Hz dan 7 kHz gacha."""
    f = np.fft.rfftfreq(size, 1 / RATE)
    mel = np.linspace(2595 * math.log10(1 + 120 / 700), 2595 * math.log10(1 + 7000 / 700), bands + 2)
    e = 700 * (10 ** (mel / 2595) - 1)
    return np.stack([np.clip(np.minimum((f - a) / (b - a), (c - f) / (c - b)), 0, None) for a, b, c in zip(e, e[1:], e[2:])])


_BANK = _bank()


def hum(x: np.ndarray) -> float:
    """Tovush eng ko'pi necha soniya o'zgarmay turgan ("mmm"). Oddiy nutqda 0,36 dan oshmaydi, g'o'ng'irlashda 0,54-1,3."""
    n, far = (len(x) - 512) // 240, 8                 # 10 ms qadam, 80 ms naridagi bilan solishtiriladi
    if n <= 2 * far:
        return 0.0
    frames = np.lib.stride_tricks.sliding_window_view(np.asarray(x, np.float32), 512)[::240][:n] * np.hanning(512).astype(np.float32)
    level = 10 * np.log10(np.abs(np.fft.rfft(frames)) ** 2 @ _BANK.T + 1e-7)
    loud = level.max(1)
    on = loud > np.percentile(loud, 95) - 25
    same = (np.abs(level[far:] - level[:-far]).mean(1) < 3.0) & on[far:] & on[:-far]
    edge = np.flatnonzero(np.diff(np.concatenate([[0], same.astype(np.int8), [0]])))
    longest = int((edge[1::2] - edge[::2]).max()) if len(edge) else 0
    return (longest + far) * 0.01 if longest else 0.0
