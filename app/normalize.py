"""O'zbek matnini ovozlashtirishdan oldin tayyorlash.

- kirill -> lotin
- o' / g' / tutuq belgisi -> oʻ / gʻ / ʼ
- raqamlar, foizlar, sanalar, vaqt, telefon raqamlari, pul -> so'z bilan
"""
from __future__ import annotations

import re

CYR = {
    "Ё": "Yo", "Ю": "Yu", "Я": "Ya", "Ш": "Sh", "Ч": "Ch", "Ў": "Oʻ", "Ғ": "Gʻ", "Ц": "Ts",
    "ё": "yo", "ю": "yu", "я": "ya", "ш": "sh", "ч": "ch", "ў": "oʻ", "ғ": "gʻ", "ц": "ts",
    "А": "A", "Б": "B", "В": "V", "Г": "G", "Д": "D", "Ж": "J", "З": "Z", "И": "I", "Й": "Y",
    "К": "K", "Л": "L", "М": "M", "Н": "N", "О": "O", "П": "P", "Р": "R", "С": "S", "Т": "T",
    "У": "U", "Ф": "F", "Х": "X", "Қ": "Q", "Ҳ": "H", "Э": "E", "Ы": "I",
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "ж": "j", "з": "z", "и": "i", "й": "y",
    "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t",
    "у": "u", "ф": "f", "х": "x", "қ": "q", "ҳ": "h", "э": "e", "ы": "i",
    "ъ": "ʼ", "ь": "", "Ъ": "ʼ", "Ь": "",
}
_VOWELS_CYR = "АаЕеЁёИиОоУуЎўЭэЮюЯяЪъЬь"


def cyr_to_lat(text: str) -> str:
    out = []
    for i, ch in enumerate(text):
        if ch in "Ее":
            prev = text[i - 1] if i else " "
            at_start = not prev.isalpha() or prev in _VOWELS_CYR
            if at_start:
                out.append("Ye" if ch == "Е" else "ye")
            else:
                out.append("E" if ch == "Е" else "e")
        else:
            out.append(CYR.get(ch, ch))
    return "".join(out)


ONES = ["", "bir", "ikki", "uch", "toʻrt", "besh", "olti", "yetti", "sakkiz", "toʻqqiz"]
TENS = ["", "oʻn", "yigirma", "oʻttiz", "qirq", "ellik", "oltmish", "yetmish", "sakson", "toʻqson"]
SCALES = [(10**12, "trillion"), (10**9, "milliard"), (10**6, "million"), (1000, "ming")]
MONTHS = ["", "yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust",
          "sentabr", "oktabr", "noyabr", "dekabr"]


def num_to_words(n: int) -> str:
    if n == 0:
        return "nol"
    if n < 0:
        return "minus " + num_to_words(-n)
    parts: list[str] = []
    for val, name in SCALES:
        if n >= val:
            q, n = divmod(n, val)
            parts.append(("" if (q == 1 and val == 1000) else num_to_words(q) + " ") + name)
    if n >= 100:
        q, n = divmod(n, 100)
        parts.append(("" if q == 1 else ONES[q] + " ") + "yuz")
    if n >= 10:
        q, n = divmod(n, 10)
        parts.append(TENS[q])
    if n:
        parts.append(ONES[n])
    return " ".join(p.strip() for p in parts if p).strip()


def ordinal(words: str) -> str:
    last = words.split()[-1]
    return words + ("nchi" if last[-1] in "aeiou" else "inchi")


def _decimal(int_part: str, frac: str) -> str:
    denom = {1: "oʻndan", 2: "yuzdan", 3: "mingdan"}.get(len(frac))
    whole = num_to_words(int(int_part))
    if denom is None:  # juda uzun kasr: raqamma-raqam
        return whole + " butun " + " ".join(num_to_words(int(d)) for d in frac)
    return f"{whole} butun {denom} {num_to_words(int(frac))}"


def _phone(digits: str) -> str:
    if len(digits) == 12 and digits.startswith("998"):
        groups = [digits[:3], digits[3:5], digits[5:8], digits[8:10], digits[10:]]
    elif len(digits) == 9:
        groups = [digits[:2], digits[2:5], digits[5:7], digits[7:]]
    else:
        groups = [digits[i:i + 2] for i in range(0, len(digits), 2)]
    words = []
    for g in groups:
        # boshida nol bo'lsa (masalan "05") har birini alohida o'qiymiz
        words.append(" ".join(num_to_words(int(c)) for c in g) if g.startswith("0") else num_to_words(int(g)))
    return ", ".join(words)


_THOUSANDS = re.compile(r"(?<![\d.,])\d{1,3}(?:[  .]\d{3})+(?![\d,]|\.\d)")
_PHONE = re.compile(r"(?<!\w)\+?\d[\d \-()]{7,}\d(?!\w)")
_ISO_DATE = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
_DOT_DATE = re.compile(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b")
_TIME = re.compile(r"\b([01]?\d|2[0-3]):([0-5]\d)\b")
_MONEY_AFTER = re.compile(r"\s*(soʻm|so'm|som\b|sum\b|сўм|сум|dollar|\$|yevro|€|mln|mlrd|ming\b)", re.IGNORECASE)


def _date_words(y: int, m: int, d: int) -> str | None:
    if not (1 <= m <= 12 and 1 <= d <= 31):
        return None
    return f"{ordinal(num_to_words(y))} yil {ordinal(num_to_words(d))} {MONTHS[m]}"


def _time_words(h: int, mi: int) -> str:
    if mi == 0:
        return num_to_words(h)
    mins = num_to_words(mi) if mi >= 10 else "nol " + num_to_words(mi)
    return f"{num_to_words(h)} {mins}"


def normalize_numbers(text: str) -> str:
    # sanalar va vaqt
    text = _ISO_DATE.sub(lambda m: _date_words(int(m[1]), int(m[2]), int(m[3])) or m[0], text)
    text = _DOT_DATE.sub(lambda m: _date_words(int(m[3]), int(m[2]), int(m[1])) or m[0], text)
    text = _TIME.sub(lambda m: _time_words(int(m[1]), int(m[2])), text)

    # telefon raqamlari (9+ raqam, ichida bo'sh joy/chiziqcha bo'lishi mumkin)
    def phone_sub(m: re.Match) -> str:
        digits = re.sub(r"\D", "", m[0])
        if len(digits) < 9 or len(digits) > 13:
            return m[0]
        # "125 000 000 so'm" kabi pul summalari telefon emas
        if re.fullmatch(r"\d{1,3}(?:[  .]\d{3})+", m[0].strip()):
            return m[0]
        if _MONEY_AFTER.match(m.string, m.end()):
            return m[0]
        prefix = "plyus " if m[0].startswith("+") else ""
        return prefix + _phone(digits)

    text = _PHONE.sub(phone_sub, text)

    # mingliklar ajratuvchisi: "125 000", "1.500.000"
    text = _THOUSANDS.sub(lambda m: re.sub(r"[  .]", "", m[0]), text)

    # pul belgilari
    text = re.sub(r"\$\s?(\d+(?:[.,]\d+)?)", r"\1 dollar", text)
    text = re.sub(r"(\d+(?:[.,]\d+)?)\s?\$", r"\1 dollar", text)
    text = re.sub(r"€\s?(\d+(?:[.,]\d+)?)", r"\1 yevro", text)

    # foiz, tartib son ("5-dekabr", "2026-yil", "3-uy")
    text = re.sub(r"(\d+)\s?%", lambda m: num_to_words(int(m[1])) + " foiz", text)
    text = re.sub(r"(\d+)-(?=[A-Za-zʻʼ'])", lambda m: ordinal(num_to_words(int(m[1]))) + " ", text)

    # kasr va oddiy sonlar
    text = re.sub(r"(\d+),(\d+)", lambda m: _decimal(m[1], m[2]), text)
    text = re.sub(r"(\d+)\.(\d+)", lambda m: _decimal(m[1], m[2]), text)
    text = re.sub(r"\d+", lambda m: num_to_words(int(m[0])), text)
    return text


def fix_apostrophes(text: str) -> str:
    text = re.sub(r"([OoGg])[`'‘’ʻʼ´]", r"\1ʻ", text)
    text = re.sub(r"(?<=\w)[`'’ʼ´](?=\w)", "ʼ", text)
    return text


def normalize(text: str, read_numbers: bool = True) -> str:
    text = cyr_to_lat(text)
    text = fix_apostrophes(text)
    if read_numbers:
        text = normalize_numbers(text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return text.strip()
