"""Oʻzbek matnini ovozlashtirishdan oldin tayyorlash.

Ovoz dvigateli matnni soʻzma-soʻz oʻqiydi, shuning uchun har bir raqam, belgi va
qisqartma odam aytadigan soʻzga aylanadi.

Tartib:
1. tozalash (koʻrinmas belgilar, boʻshliq va chiziqcha turlari), yangi alifbo (ö ğ ş ç);
2. ruscha gaplar ajratiladi, qolgan kirill -> lotin, oʻ / gʻ / tutuq belgisi;
3. matn chapdan oʻngga BIR marta oʻqiladi: har joyda uzun va aniq qoida avval, qisqa va
   umumiy qoida keyin sinaladi. Yozilgan soʻzlar qayta tekshirilmaydi, shuning uchun bir
   qoida boshqasining natijasini buzmaydi. Qoida orqadagi soʻzlarni ("soat", "Tel:") koʻradi,
   oldinga esa faqat shu bandning (yangi qatorgacha) ichida qaraydi.

Barcha naqshlarda takrorlar chegaralangan: 20 000 belgi istalgan matnda yarim soniyadan tez oʻqiladi.
"""
from __future__ import annotations

import re
import unicodedata
from bisect import bisect_left, bisect_right
from collections.abc import Iterator
from functools import lru_cache
from itertools import groupby

# ---------------------------------------------------------------- kirill -> lotin
CYR = {
    "Ё": "Yo", "Ю": "Yu", "Я": "Ya", "Ш": "Sh", "Ч": "Ch", "Ў": "Oʻ", "Ғ": "Gʻ", "Ц": "Ts",
    "ё": "yo", "ю": "yu", "я": "ya", "ш": "sh", "ч": "ch", "ў": "oʻ", "ғ": "gʻ", "ц": "ts",
    "А": "A", "Б": "B", "В": "V", "Г": "G", "Д": "D", "Ж": "J", "З": "Z", "И": "I", "Й": "Y",
    "К": "K", "Л": "L", "М": "M", "Н": "N", "О": "O", "П": "P", "Р": "R", "С": "S", "Т": "T",
    "У": "U", "Ф": "F", "Х": "X", "Қ": "Q", "Ҳ": "H", "Э": "E", "Ы": "I",
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "ж": "j", "з": "z", "и": "i", "й": "y",
    "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t",
    "у": "u", "ф": "f", "х": "x", "қ": "q", "ҳ": "h", "э": "e", "ы": "i",
    "ъ": "ʼ", "ь": "", "Ъ": "ʼ", "Ь": "", "щ": "shch", "Щ": "Shch",
}
# qoʻshni tillarning kirill harflari: oʻzbekcha matnda kirill harf qolmasligi uchun
_CYR_BOSHQA = {
    "і": "i", "ї": "yi", "є": "ye", "ґ": "g", "ә": "a", "ң": "ng", "ө": "o", "ү": "u", "ұ": "u",
    "һ": "h", "җ": "j", "ҷ": "j", "ӣ": "i", "ӯ": "oʻ", "ј": "y", "љ": "l", "њ": "n", "ћ": "ch",
    "ђ": "j", "џ": "j", "ѓ": "g", "ќ": "k", "ѕ": "z",
}
_KIRILL = re.compile(r"[Ѐ-ԯ]")
_UNLI_CYR = frozenset("аеёиоуўэюяыәөүұіїє")


def _cyr_harf(ch: str, prev: str, nxt: str) -> str:
    """Bitta kirill harfning lotincha yozilishi; qoʻshni harflarga qaraydi."""
    low, p, n = ch.lower(), prev.lower(), nxt.lower()
    if low == "е":
        # soʻz boshida, unlidan va ъ/ь dan keyin "ye"
        out = "ye" if not prev.isalpha() or p in _UNLI_CYR or p in "ъь" else "e"
    elif low == "ц":
        if n == "ц":  # pitsa: ikkita ц bitta "ts"
            return ""
        # faqat ikki unli orasida "ts"; boshida, undoshdan keyin va oxirida "s"
        out = "ts" if p == "ц" or (p in _UNLI_CYR and n in _UNLI_CYR) else "s"
    elif low == "ъ":
        if not prev.isalpha() or p == "ў" or (p not in _UNLI_CYR and n and n in "еёюя"):
            return ""  # moʻjiza, obyekt
        return "ʼ"
    elif low == "ь":
        out = "y" if n == "о" else ""  # pavilyon
    elif low == "ҳ" and p == "с":
        out = "ʼh"  # Isʼhoq: "sh" boʻlib oʻqilmasin
    else:
        out = CYR.get(low) or _CYR_BOSHQA.get(low)
        if out is None:  # belgili harf: asosiga qaraymiz (ѐ -> е)
            out = CYR.get(unicodedata.normalize("NFD", low)[0], "")
    if ch == low or not out:
        return out
    # hammasi bosh harf boʻlgan soʻzda CH, SH, YA; aks holda Ch, Sh, Ya
    return out.upper() if len(out) == 1 or nxt.isupper() or prev.isupper() else out[0].upper() + out[1:]


def cyr_to_lat(text: str) -> str:
    if not _KIRILL.search(text):
        return text
    out = []
    last = len(text) - 1
    for i, ch in enumerate(text):
        if not "Ѐ" <= ch <= "ԯ":
            out.append(ch)
            continue
        prev = text[i - 1] if i else " "
        nxt = text[i + 1] if i < last else " "
        if ch in "еЕ" and nxt == "-" and not prev.isalpha():
            out.append("e" if ch == "е" else "E")  # e-imzo, e-pochta
        else:
            out.append(_cyr_harf(ch, prev, nxt))
    return "".join(out)


# ---------------------------------------------------------------- belgilarni tozalash
@lru_cache(maxsize=4096)
def _belgi(ch: str) -> str:
    """Bitta belgining toza koʻrinishi (oddiy harf va belgilar oʻzicha qoladi)."""
    if ch in "\n\t":
        return ch
    if ch in "\r\x85\u2028\u2029":
        return "\n"
    if ch.isspace():
        return " "
    kod, tur = ord(ch), unicodedata.category(ch)
    if tur in ("Cc", "Cf", "Co", "Cs", "Cn") or 0xFE00 <= kod <= 0xFE0F or 0xE0100 <= kod <= 0xE01EF:
        return ""  # koʻrinmas, xususiy, yarim surrogat va belgilanmagan kodlar
    if ch in "\u2010\u2011\u2212":
        return "-"
    if ch in "²³½№":
        return ch
    if 0x2080 <= kod <= 0x2089:  # CO₂
        return str(kod - 0x2080)
    if ch in "¹↉" or 0x2070 <= kod <= 0x207F:
        return ""  # izoh raqamlari
    if tur == "Nd":
        return str(unicodedata.decimal(ch))
    if tur == "No" and unicodedata.decomposition(ch).startswith("<fraction>"):
        return ch
    if tur == "No" and kod > 0xFF:
        qiymat = unicodedata.numeric(ch, -1.0)  # ① ❷ ⑳ roʻyxat belgilari: 1️⃣ bilan bir xil
        return f"{int(qiymat)}\u20e3" if 0 <= qiymat <= 100 and qiymat == int(qiymat) else ""
    if (0x1D400 <= kod <= 0x1D7FF or 0xFF01 <= kod <= 0xFF5E or 0x2160 <= kod <= 0x217F
            or 0xFB00 <= kod <= 0xFB06 or ch in "℃℉"):
        return unicodedata.normalize("NFKC", ch)  # 𝗦𝗮𝗹𝗼𝗺, ｓａｌｏｍ, Ⅷ
    return ch


# 8:00–da, 123–45–67, COVID–19, Wi–Fi: yopishib yozilgan "–" oddiy chiziqcha bilan bir xil
_CHIZIQ_TURI = re.compile(r"(?<=\d)[–—](?=\w|[\"«“„]|,\s?\d)|(?<=[^\W\d_])(?:–(?=\w)|—(?=\d))")
_IKKI_APOSTROF = re.compile(r"(?<=\d)(?:''|’’)(?!')")                      # 55'' ekran
_NUQTA_KARRA = re.compile(r"(?<=\d)(?<!\d\.\d) ?[·⋅] ?(?=\d+(?:[.,]\d+)? ?=)")  # 6 · 7 = 42
_KOP_BOSHLIQ = re.compile(r"(?<=\d) {3,}(?=\d)|( {2,})")


def _tozala(text: str) -> str:
    text = text.replace("\r\n", "\n")
    if not (text.isascii() and text.isprintable()):
        text = unicodedata.normalize("NFC", text)
        jadval = {ord(ch): _belgi(ch) for ch in set(text) if not (ch.isascii() and ch.isprintable())}
        text = _CHIZIQ_TURI.sub("-", text.translate(jadval))
    if "''" in text or "’’" in text or "·" in text or "⋅" in text:
        text = _IKKI_APOSTROF.sub("″", _NUQTA_KARRA.sub("×", text))
    if "  " in text:  # ortiqcha boʻshliq; sonlar orasida uchta va undan koʻpi - jadval ustuni
        text = _KOP_BOSHLIQ.sub(lambda m: " " if m[1] else "  ", text)
    return text


# ---------------------------------------------------------------- 2026-yilgi yangi alifbo (ö ğ ş ç)
_YANGI = {"ö": "oʻ", "ğ": "gʻ", "ş": "sh", "ç": "ch", "ō": "oʻ", "ḡ": "gʻ"}
_YANGI_BOR = re.compile(r"[öğşçōḡÖĞŞÇŌḠ]")
_YANGI_SOZ = re.compile(r"[^\W\d_]*[öğşçōḡÖĞŞÇŌḠ][^\W\d_]*")
_CHET_HARF = re.compile(r"[ıİüÜäÄəƏßñÑâÂîÎéÉ]")  # turk, ozarbayjon, nemis ismlari
_ESKI_BOR = re.compile(r"[OoGg][`'‘’ʻʼ´][a-z]|(?<=[a-z])[sc]h|\b[SsCc]h[aeiou]")
_YANGI_NOMLAR = ("özb", "toşk", "farğ", "çirç", "şah", "qöq", "çilon", "şayx", "çeg", "böl", "şirk", "şosh")


def _yangi_alifbo(text: str) -> str:
    if not _YANGI_BOR.search(text):
        return text
    eski = bool(_ESKI_BOR.search(text))

    def almashtir(m: re.Match) -> str:
        soz = m[0]
        if _CHET_HARF.search(soz):
            return soz
        # eski alifbodagi matn ichida bosh harfli soʻz: chet el ismi (Erdoğan, Köln)
        if eski and soz[0].isupper() and not soz.isupper() and not soz.lower().startswith(_YANGI_NOMLAR):
            return soz
        out = []
        for i, ch in enumerate(soz):
            yangi = _YANGI.get(ch.lower())
            if yangi is None:
                out.append(ch)
            elif ch.islower():
                out.append(yangi)
            elif soz[i + 1:i + 2].isupper() or (i and soz[i - 1].isupper()):
                out.append(yangi.upper())
            else:
                out.append(yangi[0].upper() + yangi[1:])
        return "".join(out)

    return _YANGI_SOZ.sub(almashtir, text)


# ---------------------------------------------------------------- apostroflar: oʻ, gʻ, tutuq belgisi
_AP = "`'‘’ʻʼ´′‛ʽʹˈˋˊ"
_AP_BELGI = re.compile(f"[{_AP}]")
_AP_QOSHALOQ = re.compile(f"(?<=[^\\W{_AP}])([{_AP}])[{_AP}](?=[^\\W{_AP}])")
_HARFLAR = re.compile(r"[^\W_]{1,40}")
_KELISHIK = re.compile(r"(?:ning|ni|ga|gacha|da|dagi|dan|lar(?:ning|ni|ga|gacha|da|dagi|dan|i)?|lik)$")
_G_OXIRI = re.compile(r"(?:^|[^\W\d_])(?:n|blo|vlo|goo?)[gG]$", re.IGNORECASE)


def _brend(ozak: str, dum: str) -> bool:
    """Apostrof brend nomi bilan qoʻshimcha orasidami (Samsung'ning)? Unda u oʻqilmaydi."""
    if ozak.isdecimal() and dum.isalpha():
        return True  # 5'inchi, 10'ta
    if not _KELISHIK.match(dum):
        return False
    if not ozak.isalpha():
        return True  # 2026'da, S26'ni
    oxiri = ozak[-1].lower()
    if oxiri == "g":  # bogʻni, togʻda emas; Samsung, Boeing, LG
        return bool(_G_OXIRI.search(ozak)) or ozak[-2:].isupper()
    if oxiri == "o":  # toʻda, boʻlar emas; Volvo, Oppo
        return len(ozak) >= 4 and sum(c in "aeiouAEIOU" for c in ozak) >= 2
    return len(ozak) >= 4  # vaʼda, shaʼni emas; iPhone, Navoiy


def fix_apostrophes(text: str) -> str:
    """Har xil apostroflar -> oʻ, gʻ yoki tutuq belgisi. Qoʻshtirnoq oʻrnidagi '...' tegilmaydi."""
    if not _AP_BELGI.search(text):
        return text
    text = _AP_QOSHALOQ.sub(r"\1", text)
    out: list[str] = []
    joy = 0
    ochiq = -1  # yopilmagan '...' tirnogʻining oʻrni
    for m in _AP_BELGI.finditer(text):
        i = m.start()
        oldin, keyin = text[i - 1:i], text[i + 1:i + 2]
        chapda = oldin.isalnum() and oldin not in _AP
        ongda = keyin.isalnum() and keyin not in _AP
        yangi = m[0]
        if chapda and ongda:
            dum = _HARFLAR.match(text, i + 1)[0].rstrip(_AP)
            if not dum[0].isdecimal():
                dum = dum.rstrip("0123456789")
            ozak = re.search(r"[^\W_]*$", text[max(0, i - 40):i])[0]
            if (yangi != "ʻ" or oldin not in "oOgG") and _brend(ozak, dum):
                yangi = ""
            elif dum in ("s", "S") and len(ozak) >= 4 and yangi != "ʻ":
                yangi = "ʼ"  # Domino's
            else:
                yangi = "ʻ" if oldin in "oOgG" else "ʼ"
        elif chapda:
            if ochiq >= 0 and "\n" in text[ochiq:i]:
                ochiq = -1
            # soʻz oxiri: bogʻ (harf) yoki 'Volvo' (yopuvchi tirnoq)
            if oldin in "gG" and (ochiq < 0 or keyin in _AP and keyin):
                yangi = "ʻ"
            elif oldin in "oO" and ochiq < 0 and not text[max(0, i - 2):i - 1].isalpha():
                yangi = "ʻ"  # «oʻ» harfining oʻzi
            else:
                ochiq = -1
        elif ongda:
            ochiq = i
        out.append(text[joy:i])
        out.append(yangi)
        joy = i + 1
    out.append(text[joy:])
    return "".join(out)


# ---------------------------------------------------------------- sonlar soʻz bilan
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


def _raqamma_raqam(raqamlar: str) -> str:
    return " ".join(num_to_words(int(c)) for c in raqamlar)


def _guruh(raqamlar: str) -> str:
    """Telefon yoki karta guruhi: 45 -> qirq besh, 05 -> nol besh, 0000 -> nol nol nol nol."""
    if raqamlar.startswith("0"):
        return _raqamma_raqam(raqamlar)
    if len(raqamlar) == 4:
        return _guruh(raqamlar[:2]) + " " + _guruh(raqamlar[2:])
    return num_to_words(int(raqamlar))


def _juftlab(raqamlar: str) -> str:
    """Juda uzun raqam (karta, hisob raqami): ikkitadan, har toʻrttadan keyin pauza."""
    if len(raqamlar) % 2:
        bosh, raqamlar = num_to_words(int(raqamlar[0])) + " ", raqamlar[1:]
    else:
        bosh = ""
    juft = [_guruh(raqamlar[i:i + 2]) for i in range(0, len(raqamlar), 2)]
    return bosh + ", ".join(" ".join(juft[i:i + 2]) for i in range(0, len(juft), 2))


def _butun_soz(raqamlar: str) -> str:
    """Butun son: 0452 kabi nol bilan boshlansa raqamma-raqam, 13 va undan uzuni juftlab."""
    if len(raqamlar) > 1 and raqamlar[0] == "0":
        return _raqamma_raqam(raqamlar) if len(raqamlar) < 13 else _juftlab(raqamlar)
    return num_to_words(int(raqamlar)) if len(raqamlar) < 13 else _juftlab(raqamlar)


def _decimal(int_part: str, frac: str) -> str:
    denom = {1: "oʻndan", 2: "yuzdan", 3: "mingdan"}.get(len(frac))
    whole = _butun_soz(int_part.lstrip("0") or "0")
    if denom is None:  # juda uzun kasr: raqamma-raqam
        return whole + " butun " + _raqamma_raqam(frac)
    return f"{whole} butun {denom} {num_to_words(int(frac))}"


def _son_soz(butun: str, kasr: str = "", yarim: bool = False) -> str:
    """Son soʻz bilan; yarim=True boʻlsa x,5 -> "x yarim" (kg, soat, ming ... oldida)."""
    kasr = kasr.rstrip("0")
    if not kasr:
        return _butun_soz(butun)
    if kasr == "5" and not butun.strip("0"):
        return "yarim"
    if kasr == "5" and yarim:
        return _butun_soz(butun.lstrip("0")) + " yarim"
    return _decimal(butun, kasr)


# Son bilan qoʻshilib yoziladigan qoʻshimchalar: 5ta, 5 ta, 5-ta -> beshta
_TA = r"ta(?:si(?:ning|ni|gacha|ga|dan|da)?|ning|ni|gacha|ga|dagi|dan|da|cha|lik|gina)?"
_KEL = r"gacha|ga|dagi(?:lar)?|dan|da|ning|ni"
_LAR = r"lar(?:ning|ni|gacha|ga|dagi|dan|da|i)?"
_QOSH = rf"(?:{_TA}|{_KEL}|lik(?:ka|ni|ning|dan|da|lar)?|{_LAR})"
_QOSH_YOPISH = rf"(?:{_QOSH}|lab|cha|mi)"
_CHEK = r"(?![^\W_])"  # soʻz shu yerda tugasin
_QOSHIMCHA = re.compile(rf"(?: ?-\s?|\s)?({_QOSH}){_CHEK}|-?({_QOSH_YOPISH}){_CHEK}", re.IGNORECASE)
_KELISHIKLAR = re.compile(rf"(?: ?-\s?|\s)?({_KEL}|lik|li|{_LAR}){_CHEK}", re.IGNORECASE)


def _ula(soz: str, qosh: str) -> str:
    """Qoʻshimchani soʻzga ulash: bir+ta -> bitta, qirq+ga -> qirqqa, ellik+gacha -> ellikkacha."""
    if not qosh:
        return soz
    qosh = qosh.lower()
    if qosh.startswith("ta") and (soz == "bir" or soz.endswith((" bir", "-bir"))):
        return soz[:-1] + "t" + qosh
    if qosh.startswith("ga") and soz[-1:] in ("q", "k"):
        return soz + soz[-1] + qosh[1:]
    return soz + qosh


def _qoshimcha(t: str, i: int) -> tuple[int, str]:
    """i dan boshlab turgan qoʻshimcha: (tugash joyi, qoʻshimcha) yoki (i, "")."""
    m = _QOSHIMCHA.match(t, i)
    return (m.end(), (m[1] or m[2]).lower()) if m else (i, "")


def _kelishik(t: str, i: int) -> tuple[int, str]:
    m = _KELISHIKLAR.match(t, i)
    return (m.end(), m[1].lower()) if m else (i, "")


def _oldida(t: str, i: int, naqsh: re.Pattern, uzunlik: int = 30) -> bool:
    """i dan oldingi matn naqsh bilan tugaydimi (naqsh oxirida $ bor)."""
    return bool(naqsh.search(t[max(0, i - uzunlik):i]))


# ================================================================ qoidalar
# Har qoida (matn, joy) oladi va mos kelsa (tugash joyi, soʻzlar, tur) qaytaradi, boʻlmasa None.
# ---------------------------------------------------------------- sana
_OYLAR = {"sentyabr": "sentabr", "oktyabr": "oktabr", **{m: m for m in MONTHS[1:]}}
_OY = "(" + "|".join(_OYLAR) + ")"
_OY_QOSH = rf"((?:i|ning|ni|gi|(?:i|in)?(?:gacha|ga|dagi|dan|da)|i(?:ning|ni))?){_CHEK}"
_ORA = r" ?[-–—]\s?"  # 5-10, 5 – 10
_KUN = r"(0?[1-9]|[12]\d|3[01])"
_OY_SON = r"(0?[1-9]|1[0-2])"
_ISO_SANA = re.compile(rf"([12]\d{{3}})([-./])(0?[1-9]|1[0-2])\2{_KUN}(?!\d|[-./]\d)(?:T(?=\d\d:))?")
_SANA = re.compile(rf"(?:(\d{{1,2}}){_ORA})?{_KUN}([./]){_OY_SON}\3([12]\d{{3}}|\d{{2}})(?!\d|[./]\d)")
_SANA_ORALIQ = re.compile(rf"{_KUN}([./]){_OY_SON}(?:\2([12]\d{{3}}|\d{{2}}))?{_ORA}{_KUN}\2{_OY_SON}\2([12]\d{{3}}|\d{{2}})(?!\d|[./]\d)")
_SANA_AQSH = re.compile(r"(0?[1-9]|1[0-2])/(1[3-9]|2\d|3[01])/((?:19|20)\d\d)(?!\d|/\d)")  # 12/31/2026
_SANA_CHIZIQ = re.compile(rf"{_KUN}-(0[1-9]|1[0-2])-((?:19|20)\d\d)(?!\d|[-./]\d)")  # 20-12-2026
_SANA_YIL = re.compile(rf"\s?-?\s?(?:yil(?:i)?|y\b\.?)({_KEL})?{_CHEK}", re.IGNORECASE)
_KUN_OY = re.compile(rf"{_KUN}\.{_OY_SON}(?!\d|[.,:/]\d)")
_KUN_OY_BELGI = re.compile(r"\s?-?(?:kuni|sana)|(?<=\.\d\d),?\s+soat\s+\d", re.IGNORECASE)
_SANA_OLDIN = re.compile(r"\b(?:sana|sanasi|sanada|muddat|muddati)\s*:?\s*$", re.IGNORECASE)
_KUN_OY_JUFT = re.compile(
    rf"{_KUN}\.(0[1-9]|1[0-2])\s?-?dan\s+{_KUN}\.(0[1-9]|1[0-2])\s?-?gacha{_CHEK}", re.IGNORECASE)
_KUN_OY_ORA = re.compile(rf"{_KUN}\.(0[1-9]|1[0-2]){_ORA}{_KUN}\.(0[1-9]|1[0-2])(?!\d|[.,:/]\d)")
_VAQT_BELGI = re.compile(rf"\s?-?(?:dan|gacha|ga(?=\s+qadar)|dagi|da){_CHEK}", re.IGNORECASE)
_AKSIYA = re.compile(r"(\d{1,2})\.\1(?=\s+(?:aksiya|chegirma|savdo|sotuv|kunlik))", re.IGNORECASE)
_SOAT_OLDIN = re.compile(  # "3 soat" - davomiylik, soat vaqti emas
    r"(?<![\d/·*\-])(?<![/·*\-] )(?<!(?<![\d.,:/\-])\d )(?<!(?<![\d.,:/\-])\d\d )\bsoat(?:i|lari|lar)?\s*:?\s*$", re.IGNORECASE)
_SOAT_SOZI = re.compile(r"\bsoat\w*\s*:?\s*\Z", re.IGNORECASE)


def _yil4(yil: str) -> int:
    return int(yil) if len(yil) == 4 else int(yil) + (2000 if int(yil) <= 50 else 1900)


def _kun_soz(kun: str | int, oy: str | int) -> str:
    return f"{ordinal(num_to_words(int(kun)))} {MONTHS[int(oy)]}"


def _date_words(y: int, m: int, d: int) -> str | None:
    if not (1 <= m <= 12 and 1 <= d <= 31):
        return None
    return f"{ordinal(num_to_words(y))} yil {_kun_soz(d, m)}"


def _sana_dumi(t: str, i: int) -> tuple[int, str]:
    """Sanadan keyingi ortiqcha "yil" va qoʻshimcha: "01.12.2026 yildan" -> "dan"."""
    m = _SANA_YIL.match(t, i)
    if m and not (m[0].rstrip().endswith("y") and m.end() == i + 1):
        return (m.end(), m[1]) if m[1] else _kelishik(t, m.end())
    return _kelishik(t, i)


def _q_sana(t: str, i: int):
    if i and (t[i - 1].isdecimal() or t[i - 1] in ".,/" and t[i - 2:i - 1].isdecimal()):
        return None
    m = _ISO_SANA.match(t, i)
    if m:
        joy, qosh = _sana_dumi(t, m.end())
        return joy, _ula(_date_words(int(m[1]), int(m[3]), int(m[4])), qosh), "sana"
    m = _SANA_AQSH.match(t, i)
    c = None if m else _SANA_CHIZIQ.match(t, i)
    if m or c:
        joy, qosh = _sana_dumi(t, (m or c).end())
        return joy, _ula(_date_words(int(m[3]), int(m[1]), int(m[2])) if m else
                         _date_words(int(c[3]), int(c[2]), int(c[1])), qosh), "sana"
    m = _SANA_ORALIQ.match(t, i)
    if m and len(m[7]) == len(m[4] or m[7]) and (len(m[7]) == 4 or len(m[1]) == len(m[5]) == 2):
        boshi = _date_words(_yil4(m[4]), int(m[3]), int(m[1])) if m[4] else _kun_soz(m[1], m[3])
        joy, qosh = _sana_dumi(t, m.end())
        return joy, f"{boshi}dan {_date_words(_yil4(m[7]), int(m[6]), int(m[5]))}gacha", "sana"
    m = _SANA.match(t, i)
    if m and (len(m[5]) == 4 or len(m[2]) == len(m[4]) == 2):
        soz = _date_words(_yil4(m[5]), int(m[4]), int(m[2]))
        if m[1]:  # 15-20.12.2026
            yil, _, kun = soz.partition(" yil ")
            soz = f"{yil} yil {ordinal(num_to_words(int(m[1])))}-{kun}"
        joy, qosh = _sana_dumi(t, m.end())
        return joy, _ula(soz, qosh), "sana"
    # yilsiz kun.oy faqat ishora boʻlsa sana: "25.12 kuni", "25.12 dan 05.01 gacha"
    m = _KUN_OY_JUFT.match(t, i)
    if m and not _oldida(t, i, _SOAT_OLDIN):
        return m.end(), f"{_kun_soz(m[1], m[2])}dan {_kun_soz(m[3], m[4])}gacha", "sana"
    m = _KUN_OY_ORA.match(t, i)
    if (m and not _oldida(t, i, _SOAT_OLDIN) and not _oldida(t, i, _ISH_VAQTI) and not _birlik(t, m.end(), True)
            and not _PUL_KEYIN.match(t, m.end())):  # 20.12-31.12
        joy, qosh = _kelishik(t, m.end())
        return joy, f"{_kun_soz(m[1], m[2])}dan {_kun_soz(m[3], m[4])}gacha", "sana"
    m = _AKSIYA.match(t, i)
    if m:
        son = num_to_words(int(m[1]))
        return m.end(), f"{son}-{son}", "sana"
    m = _KUN_OY.match(t, i)
    if m and (_KUN_OY_BELGI.match(t, m.end()) or _oldida(t, i, _SANA_OLDIN) or len(m[2]) == 2 and (
            (int(m[1]) > 23 or int(m[2]) % 5) if _VAQT_BELGI.match(t, m.end()) else m[1][0] == "0")
            and not _oldida(t, i, _SOAT_OLDIN)):  # 01.12, 25.12 gacha (soatda daqiqa odatda 5 ga karrali)
        joy, qosh = _kelishik(t, m.end())
        return joy, _ula(_kun_soz(m[1], m[2]), qosh), "sana"
    return None


_MAYDA = (r"(?:boʻlak|dona|parcha|shox|tosh|kartoshka|piyoz|pomidor|sabzi|baliq|narsa|pul|savdo|detal|qism|guruh|harf|xarajat"
          r"|tugma|barg|gul|mol\b|shar|element|rasm|yozuv|muammo|tanga|kubik|toʻgʻral)")  # "3 mayda boʻlak": oy emas
_KUN_OY_NOMI = re.compile(rf"(\d{{1,2}})(?:{_ORA}(\d{{1,2}}))?\s?-?\s?(?!(?<=\d )mayda\s+{_MAYDA}){_OY}{_OY_QOSH}", re.IGNORECASE)
_OY_QISQA = {"yan": 1, "fev": 2, "mar": 3, "apr": 4, "iyn": 6, "iyl": 7, "avg": 8, "sent": 9, "sen": 9, "okt": 10,
             "noy": 11, "dek": 12}
_KUN_OY_QISQA = re.compile(r"(\d{1,2})\s?-?\s?(?:(yan|fev|mar|apr|iyn|iyl|avg|sent?|okt|noy|dek)\."
                           r"|(yan|fev|apr|avg|okt|noy|dek)(?![^\W_]|[ʻʼ]))", re.IGNORECASE)
_YIL_EMAS = r"(?! ?-?(?:AQSH|USD|UZS|EUR|RUB|GB|TB|MB|MCHJ|AJ))"
_YIL_YALANGOCH = (rf"((?:19|20)\d\d)(?:\s?-?({_KEL}){_CHEK}|(?= *(?:$|\n|[.,;:!?)»”\"](?!\d)|[-–—] )"
                  rf"| (?:va|yoki|hamda|kuni|soat|sana|holat|boʻyicha|uchun|oraligʻ)|{_YIL_EMAS} [A-Z\"«“(]))")
_OYDAN_YIL = re.compile(rf",?\s{_YIL_YALANGOCH}")
_OYLI_YIL = re.compile(_YIL_YALANGOCH)
_OY_OLDIN = re.compile(r"\b(?:" + "|".join(_OYLAR) + r"),? \Z", re.IGNORECASE)
_YILDAN_OY = re.compile(rf"((?:19|20)\d\d),? (?={_OY}(?!cha)|\d{{1,2}} ?-? ?{_OY}{_CHEK})", re.IGNORECASE)
_YIL = re.compile(
    rf"([12]\d{{3}})(?: ?[-–—/]\s?([12]\d{{3}}|\d\d))?(?: ?-\s?|\s)?(yil(?!li)[a-zʻʼ]*|yy?\.)", re.IGNORECASE)
_YIL_KEL = re.compile(rf"\s?-?({_KEL}){_CHEK}")
_YIL_Y = re.compile(r"(\d{3,4}) ?-\s?(yy?\.)", re.IGNORECASE)
_YIL_MUDDAT = re.compile(r"\s+(?:oldin|avval|ilgari|muqaddam|burun|davomida|ichida|mobaynida)", re.IGNORECASE)
_YIL_UMR = re.compile(r"\s+(?:yasha|umr|tarix|qamoq|kafolat|oʻt(?:gan|ib|di|adi|sa)|yashi|muddat|boʻldi)", re.IGNORECASE)
_YIL_YOLGIZ = re.compile(r"((?:19|20)\d\d)\s?-?\s?y(?![^\W_]|[ʻʼ'.])", re.IGNORECASE)
_OQUV_YILI = re.compile(r"([12]\d{3}) ?[-–—/]\s?([12]\d{3}|\d\d)(?: ?-\s?|\s)?(?=oʻquv|mavsum|moliya)", re.IGNORECASE)


def _nuqta_kerak(t: str, i: int) -> str:
    """Qisqartmadan keyingi nuqta gapni ham tugatsa, u saqlanadi."""
    return "." if re.match(r"\s+[A-ZЎҚҒҲА-Я«\"“]", t[i:i + 8]) else ""


def _q_yil_oy(t: str, i: int):
    m = _KUN_OY_NOMI.match(t, i)
    if m and 1 <= int(m[1]) <= 31 and (not m[2] or 1 <= int(m[2]) <= 31):
        kun = ordinal(num_to_words(int(m[1])))
        if m[2]:
            kun += "-" + ordinal(num_to_words(int(m[2])))
        oy = _OYLAR[m[3].lower()] if m[3].lower() not in MONTHS else m[3]
        joy, soz = m.end(), f"{kun} {oy}{m[4]}"
        y = _OYDAN_YIL.match(t, joy) if not m[4] else None
        if y:  # "5 may 2026"
            joy, soz = y.end(), _ula(f"{soz} {ordinal(num_to_words(int(y[1])))} yil", y[2] or "")
        return joy, soz, "sana"
    m = _KUN_OY_QISQA.match(t, i)
    if m and 1 <= int(m[1]) <= 31:
        soz, y = _kun_soz(m[1], _OY_QISQA[(m[2] or m[3]).lower()]), _OYDAN_YIL.match(t, m.end())
        if y:  # 3 mar. 2026
            return y.end(), _ula(f"{soz} {ordinal(num_to_words(int(y[1])))} yil", y[2] or ""), "sana"
        return m.end(), soz + (_nuqta_kerak(t, m.end()) if m[2] else ""), "sana"
    if not t[i + 1:i + 3].isdecimal():
        return None  # yil kamida uch xonali
    m = _OYLI_YIL.match(t, i) if _oldida(t, i, _OY_OLDIN, 12) else None
    if m:  # yanvar 2026
        return m.end(), _ula(f"{ordinal(num_to_words(int(m[1])))} yil", m[2] or ""), "sana"
    m = _YILDAN_OY.match(t, i)
    if m:  # 2026 yanvar, 2026 5-may
        return m.end(), f"{ordinal(num_to_words(int(m[1])))} yil ", "sana"
    m = _OQUV_YILI.match(t, i)
    if m:
        return m.end(), f"{ordinal(num_to_words(int(m[1])))}-{ordinal(num_to_words(int(m[2])))} ", "sana"
    m = _YIL_YOLGIZ.match(t, i)
    if m:  # Damas 2024 y
        return m.end(), f"{ordinal(num_to_words(int(m[1])))} yil", "sana"
    m = _YIL.match(t, i) or _YIL_Y.match(t, i)
    if not m:
        return None
    soz, ikkinchi = m[m.lastindex], m[2] if m.lastindex == 3 else None
    if soz.lower() == "yil" and not ikkinchi and t[m.start(m.lastindex) - 1] != "-" and (_YIL_MUDDAT.match(t, m.end()) or (
            m[1] == "2000" or not 1800 <= int(m[1]) <= 2100) and _YIL_UMR.match(t, m.end())):
        return None  # "2000 yil oldin", "1000 yil yashagan" - miqdor
    joy = m.end()
    if soz.endswith("."):
        soz = "yillar" if soz.lower() == "yy." or ikkinchi else "yil"
        k = _YIL_KEL.match(t, joy)
        if k:
            joy, soz = k.end(), soz + k[1]
        else:
            soz += _nuqta_kerak(t, joy)
    yillar = ordinal(num_to_words(int(m[1])))
    if ikkinchi:
        yillar += "-" + ordinal(num_to_words(int(ikkinchi)))
    return joy, f"{yillar} {soz}", "sana"


# ---------------------------------------------------------------- vaqt
_S = r"([01]?\d|2[0-3])"
_VAQT = re.compile(rf"(?:{_S}:([0-5]\d)|(24):(00))(?::([0-5]\d))?(?![\d:])")
_VAQT_ORA = re.compile(rf"{_S}(?:[:.]([0-5]\d))?{_ORA}(?:{_S}|(24))[:.]([0-5]\d)(?!\d|[.,:]\d)")
_VAQT_NUQTA = re.compile(rf"{_S}\.([0-5]\d)(?!\d|[.,:]\d)")
_VAQT_DAN = re.compile(rf"\s+(?:soat\s+)?(?:{_S}|(24))[:.\-]([0-5]\d)\s?-?gacha{_CHEK}", re.IGNORECASE)
_VAQT_CHIZIQ = re.compile(rf"{_S}-([0-5]\d)(?!\d|[.,:\-]\d)")  # "soat 18-30 da"
_ISH_VAQTI = re.compile(r"\b(?:soat\w*|vaqti?|tartibi|grafigi?)\s*:?\s*(?:\w+\s*[-–]\s*\w+\s*:?\s*)?$", re.IGNORECASE)
_BOSHLANISHI = re.compile(r"\b(?:boshlan\w*|ochil\w*|yopil\w*|tuga\w*|kirish|seans\w*|vaqti?)\s*:\s*$", re.IGNORECASE)
_HISOB_OLDIN = re.compile(r"\b(?:hisob\w*|natija\w*|masshtab\w*) *[:\-–—]? *\Z", re.IGNORECASE)
_HISOB_KEYIN = re.compile(r" +(?:hisob|yutdi|yutqaz|magʻlub|gʻalaba)", re.IGNORECASE)


def _time_words(h: int, mi: int) -> str:
    if mi == 0:
        return num_to_words(h) if h else "nol nol"
    return f"{num_to_words(h)} {num_to_words(mi) if mi >= 10 else 'nol ' + num_to_words(mi)}"


def _q_vaqt(t: str, i: int):
    if i > 1 and t[i - 1] in ":.," and t[i - 2].isdecimal():
        return None
    soat_bor = _oldida(t, i, _SOAT_OLDIN)
    m = _VAQT_ORA.match(t, i)
    if m:
        ikki_nuqta = ":" in m[0]
        s1, m1, s2, m2 = int(m[1]), int(m[2] or 0), int(m[3] or m[4]), int(m[5])
        joy, qosh = _kelishik(t, m.end())
        chorak = m1 % 15 == 0 and m2 % 15 == 0
        birlikli = t[m.end():m.end() + 1] == " " and _YARIM.match(t, m.end()) or _PUL_KEYIN.match(t, m.end())
        if m[2] and (ikki_nuqta or chorak and (soat_bor or qosh or _oldida(t, i, _ISH_VAQTI) or (
                m1 % 30 == m2 % 30 == 0 and s1 < s2 and (m[1][0] == "0" or s2 > 9)
                and not birlikli and not _birlik(t, m.end(), True)))):  # 09.00 - 18.00
            if qosh in ("", "gacha", "dan"):  # ish vaqti: "...dan ...gacha"
                return joy, f"{'' if soat_bor else 'soat '}{_time_words(s1, m1)}dan {_time_words(s2, m2)}gacha", "vaqt"
            return joy, _ula(f"{_time_words(s1, m1)}-{_time_words(s2, m2)}", qosh), "vaqt"
        if not m[2] and (soat_bor or ikki_nuqta and qosh):  # "soat 9-10:30 da"
            return joy, _ula(f"{num_to_words(s1)}-{_time_words(s2, m2)}", qosh), "vaqt"
    m = _VAQT.match(t, i)
    if m:
        if not m[5] and (_oldida(t, i, _HISOB_OLDIN) or _HISOB_KEYIN.match(t, m.end())):
            return None  # oʻyin hisobi
        h, mi, son = int(m[1] or m[3]), int(m[2] or m[4]), m[5]
    else:
        m = _VAQT_NUQTA.match(t, i)
        if not m:
            m = _VAQT_CHIZIQ.match(t, i)
            if not m or not (m[2] in ("00", "30") and _VAQT_DAN.match(t, _kelishik(t, m.end())[0])
                             or soat_bor and (m[2] == "00" or int(m[2]) > 24 or int(m[2]) < int(m[1]))):
                return None  # "soat 9-10 larda" - oraliq
        h, mi, son = int(m[1]), int(m[2]), None
        juft = _VAQT_DAN.match(t, _kelishik(t, m.end())[0])
        if not (soat_bor or juft or _VAQT_BELGI.match(t, m.end()) or _oldida(t, i, _BOSHLANISHI)):
            return None  # nuqtali vaqt faqat "soat" dan keyin yoki -da, -dan, -gacha oldida
    soz = _time_words(h, mi)
    if son:
        soz = f"{num_to_words(h)} {num_to_words(mi)} {num_to_words(int(son))}"
    joy, qosh = _kelishik(t, m.end())
    if qosh == "dan":
        j = _VAQT_DAN.match(t, joy)
        if j:  # "8:30dan 17:30gacha"
            return j.end(), f"{soz}dan {_time_words(int(j[1] or j[2]), int(j[3]))}gacha", "vaqt"
    if qosh and not son and not _oldida(t, i, _SOAT_SOZI):
        soz = "soat " + soz
    return joy, _ula(soz, qosh), "vaqt"


# ---------------------------------------------------------------- telefon, karta, kod
# Oʻzbekiston operator va shahar kodlari (rasmiy toʻliq roʻyxat topilmagan, kerak boʻlsa toʻldiring)
_KODLAR = {"20", "33", "50", "55", "77", "87", "88", "90", "91", "93", "94", "95", "97", "98", "99",
           *map(str, range(61, 80))}
_TEL_OLDIN = re.compile(
    r"(?:\btel(?:efon)?[a-zʻʼ]{0,8}|\braqam(?:i|imiz|lar|lari|ingiz)?|\baloqa(?: uchun)?|\bmurojaat(?: uchun)?"
    r"|\bqoʻngʻiroq(?: uchun)?|whats?app|telegram|[☎📞📱☏])[\s:.\-–—]*$", re.IGNORECASE)
_TEL = re.compile(
    r"\(?(?:(\+?998)\)?[ \-.]?)?\(?(\d\d)\)?[ \-.]?(\d{3})[ \-.]?(\d\d)[ \-.]?(\d\d)(?!\d|-\d)")
_TEL_0 = re.compile(r"\(?0(\d\d)\)?[ \-]?(\d{3})[ \-]?(\d\d)[ \-]?(\d\d)(?!\d|-\d)")  # 071 200 00 00
_TEL_7A = re.compile(r"(\d{3})(\d\d)(\d\d)(?!\d|[ .,]\d{3})")  # "Tel: 2345678"
_TEL_YONIDA = re.compile(r"(?:998[\d ()\-.]{9,14}|\d\d[ \-]\d{3}[ \-]?\d\d[ \-]?\d\d"
                         r"|(?<!\d)\d{7})\s*(?:[,;/]|yoki|va)\s*$")
_TEL_7 = re.compile(r"(\d{3})([ \-])(\d\d)\2(\d\d)(?!\d|[ \-]\d\d(?!\d))")
_TEL_8 = re.compile(r"(?:(\+7|8)[ \-]?\(?(\d{3})\)?[ \-]?(\d{3})[ \-]?(\d\d)[ \-]?(\d\d)"
                    r"|(\+1)[ \-]?\(?(\d{3})\)?[ \-]?(\d{3})[ \-]?(\d\d)(\d\d))(?!\d|-\d)")
_TEL_CHET = re.compile(r"\+(\d{1,3})((?:[ \-]?\(?\d{2,4}\)?){2,6})(?!\d)")
_PUL_KEYIN = re.compile(r" ?(?:soʻm|som\b|sum\b|uzs\b|usd\b|eur\b|rub|dollar|yevro|tenge|tiyin|ming\b|mln|mlrd|[$€£₽₸%])",
                        re.IGNORECASE)


def _bitta_telefon(t: str, i: int, ishora: bool, guruh=_guruh, plyus: str = "plyus ") -> tuple[int, str] | None:
    """i dan boshlangan bitta telefon raqami; ishora - oldida "tel" soʻzi yoki boshqa raqam bor."""
    m = _TEL.match(t, i)
    if m and not _PUL_KEYIN.match(t, m.end()) and m[0].count("(") == m[0].count(")"):
        ajratgich = sum(not c.isdecimal() for c in m[0].strip("+"))
        if m[1] and (m[1][0] == "+" or m[2] in _KODLAR or ishora) or not m[1] and m[2] in _KODLAR and (
                ishora or ajratgich != 1 or not m[0][-7:].strip("0123456789")):  # 90 1234567
            bosh = plyus if "+" in m[0] else ""
            return m.end(), bosh + ", ".join(guruh(g.strip("+")) for g in m.groups() if g)
    m = _TEL_0.match(t, i)
    if m and m[1] in _KODLAR and (ishora or not m[0].isdecimal()) and m[0].count("(") == m[0].count(")"):
        nol = guruh("0")
        return m.end(), f"{nol} " + ", ".join(guruh(g) for g in m.groups())
    m = _TEL_7A.match(t, i)
    if m and ishora:
        return m.end(), ", ".join(guruh(g) for g in m.groups())
    m = _TEL_8.match(t, i)
    if m and (t[i] == "+" or re.search(r"[ \-]", m[0])) and not _PUL_KEYIN.match(t, m.end()):
        guruhlar = [g for g in m.groups() if g]
        return m.end(), (plyus if t[i] == "+" else "") + ", ".join(guruh(g.strip("+")) for g in guruhlar)
    m = _TEL_7.match(t, i)
    if m and (m[2] == "-" or ishora) and not _PUL_KEYIN.match(t, m.end()):
        return m.end(), ", ".join(guruh(g) for g in (m[1], m[3], m[4]))
    m = _TEL_CHET.match(t, i)
    if m and 9 <= sum(c.isdecimal() for c in m[0]) <= 15:
        qismlar = re.findall(r"\d+", m[2])
        if len(qismlar) == 1 or not re.search(r"[ \-(]", m[2]):
            qismlar = re.findall(r"\d{1,3}", "".join(qismlar))
        yopiq = m[0].endswith(")") and m[0].count(")") > m[0].count("(")  # "(+82 10 1234 5678)"
        return m.end() - yopiq, plyus + ", ".join(guruh(g) for g in [m[1], *qismlar])
    return None


_TEL_UZUN = re.compile(r"[+(]{0,2}\d(?:[ ()\-.]{0,3}\d){6}")  # kamida yetti raqam


def _q_telefon(t: str, i: int):
    if not _TEL_UZUN.match(t, i) or i and (t[i - 1].isalnum() or t[i - 1] in "+.,-/" and t[i - 2:i - 1].isdecimal()):
        return None
    if _oldida(t, i, _UZUN_KOD_OLDIN, 40) and not _oldida(t, i, _TEL_OLDIN):
        return None
    r = _bitta_telefon(t, i, _oldida(t, i, _TEL_OLDIN) or _oldida(t, i, _TEL_YONIDA))
    if not r:
        return None
    joy, soz = r
    while joy < len(t) and t[joy] == " ":  # ketma-ket yozilgan raqamlar
        r = _bitta_telefon(t, joy + 1, True) if t[joy + 1:joy + 2].isdecimal() or t[joy + 1:joy + 2] in ("+", "(") else None
        if not r:
            break
        joy, soz = r[0], f"{soz}; {r[1]}"
    joy, qosh = _kelishik(t, joy)
    return joy, _ula(soz, qosh), "telefon"


_KARTA = re.compile(r"\d{4}([ \-]?)\d{4}\1\d{4}\1\d{4}(?!\d|[ \-]\d)")
_KARTA_YOPIQ = re.compile(r"(\d{4}) ?(?:[*•xX]{4} ?){2}(\d{4})(?!\d)")
_KOD_OLDIN = re.compile(
    r"\b(?:(?:promo|sms|pin|qr|shtrix|bar)?-?kod|parol|pin)(?:i|im|imiz|ing|ingiz|lar|lari)?(?:ni)?(?:\s+raqami?)?(?:\s*[:\-–—]\s*| *)\Z",
    re.IGNORECASE)
_KOD_YAQIN = re.compile(r"\b(?:\w*kod(?!eks)|parol)[a-zʻʼ]{0,9}[^\n\d:.]{1,40}:\s*\Z", re.IGNORECASE)  # "Kodni hech kimga bermang: 4821"
_KOD_EMAS = (r"(?!\d|[.,:/]\d|(?: \d{3}){0,3} ?(?:soʻm|som\b|sum\b|uzs|usd|dollar|yevro|rubl|ming|mln|mlrd|ta\b|dona|kg\b|foiz"
             r"|gers|hz\b|gts\b|k\b|marta|karra|kishi|nafar|odam|daqiqa|soniya|soat|kun\b|metr|[$€₽%]))")
_KOD = re.compile(rf"\d{{3,4}}(?: \d{{3,4}}){{1,2}}{_KOD_EMAS}|\d{{3,8}}{_KOD_EMAS}", re.IGNORECASE)  # 1234; 123 456
_NOLLI = re.compile(r"0\d+(?![.,:/]?\d)(?!\s?-\s?[^\W\d_])")
_UZUN_KOD_OLDIN = re.compile(
    r"(?:\b(?:STIR|INN|JSHSHIR|JShShIR|PINFL|ID|x/r|h/r|hisob\s*raqam\w*|pasport\w*|litsenziya\w*|guvohnoma\w*|shartnoma\w*"
    r"|buyurtma\w*(?:\s+raqami?)?)\s*[:#№\-–—]*|№)\s*$|(?<![^\W_])[A-Z]{2} *\Z")
_UZUN_KOD = re.compile(r"\d{7,20}(?![\d%]|[.,]\d)|\d{3} \d{3} \d{3}(?! ?\d)")
_QISQA_RAQAM = re.compile(
    r"(\d\d)(\d\d)(?:(?=(\s+(?:qisqa |telefon )?raqam(?:i|iga|ini|ida)?\b| ?-?ga\s+(?:qoʻngʻiroq|telefon|sms|xabar)))"
    r"|(?!\d|[ .,:/\-]\d| ?-? ?[^\W_]))", re.IGNORECASE)


def _uzun_kod(raqamlar: str) -> str:
    """STIR 301 234 567, pasport AA 1234567: odam guruhlab oʻqiydi."""
    kesim = {7: (3, 2, 2), 9: (3, 3, 3)}.get(len(raqamlar))
    if not kesim:
        return _juftlab(raqamlar)
    out, joy = [], 0
    for k in kesim:
        out.append(_guruh(raqamlar[joy:joy + k]))
        joy += k
    return ", ".join(out)


def _q_kod(t: str, i: int):
    if not t[i + 1:i + 2].isdecimal():
        return None
    m = _UZUN_KOD.match(t, i)
    if m and _oldida(t, i, _UZUN_KOD_OLDIN, 40) and not _PUL_KEYIN.match(t, m.end()):
        joy, qosh = _kelishik(t, m.end())
        return joy, _ula(_uzun_kod(m[0].replace(" ", "")), qosh), "kod"
    m = _KARTA.match(t, i)
    if m and not _PUL_KEYIN.match(t, m.end()):
        return m.end(), _juftlab(re.sub(r"\D", "", m[0])), "kod"
    m = _KARTA_YOPIQ.match(t, i)
    if m:
        return m.end(), f"{_guruh(m[1])}, {_guruh(m[2])}", "kod"
    m = _KOD.match(t, i)
    if m and (_oldida(t, i, _KOD_OLDIN) or _oldida(t, i, _KOD_YAQIN, 70)):
        joy, qosh = _kelishik(t, m.end())
        return joy, _ula(", ".join(_raqamma_raqam(q) for q in m[0].split()), qosh), "kod"
    m = _QISQA_RAQAM.match(t, i)
    if m and m[1][0] != "0" and (m[3] or _oldida(t, i, _TEL_OLDIN) and (
            m[1] not in ("19", "20") or t[max(0, i - 3):i].rstrip().endswith(":"))):
        joy, qosh = _kelishik(t, m.end())
        soz = num_to_words(int(m[0])) if m[2] == "00" else f"{_guruh(m[1])} {_guruh(m[2])}"
        return joy, _ula(soz, qosh), "kod"  # qisqa raqam: 1055
    m = _NOLLI.match(t, i)
    if m:
        return _birlikli(t, m.end(), _butun_soz(m[0]), "kod")
    return None


# ---------------------------------------------------------------- nuqtali, qiya chiziqli, koʻpaytirish, hisob
_NUQTALI = re.compile(r"\d+(?:\.\d+){2,}")
_VERGULLI = re.compile(r"\d+(?:,\d+){2,}")
_QIYA = re.compile(r"\d+(?:/\d+)+")
_FINAL = re.compile(r"1/(\d{1,3})\s?-?\s?(?=final)", re.IGNORECASE)
_TANLOV = re.compile(r" ?-?(?:oy|ta\b|kun|hafta|yil|soat)", re.IGNORECASE)
_NISBAT = re.compile(r"\s+(?:nisbat|ekran|format|displey|masshtab|proporsiya)", re.IGNORECASE)  # 16:9 ekran
_XOTIRA_PLYUS = re.compile(r"(\d{1,2})\s?\+\s?(?=\d{2,4}\s?(?:gb|tb)" + _CHEK + ")", re.IGNORECASE)  # 8+256 GB
_QAVAT = re.compile(rf"\s?-?\s?(?:qavat|etaj)(?:i?({_KEL}))?(?![^\W_])", re.IGNORECASE)
_FINALLAR = {"2": "yarim", "4": "chorak", "8": "nimchorak"}
_ARALASH = re.compile(r"(\d{1,3}) (\d)/(\d{1,2})(?![\d/])")
_KASR_BELGI = re.compile(r"(\d{1,9})? ?([¼½¾⅐-⅞])")
_KARRA = re.compile(r"\d+(?:[.,]\d+)?(?: ?[xX×*] ?\d+(?:[.,]\d+)?)+(?![\d])(?! ?[xX×*] ?\d)")
_KARRA_PUL = re.compile(  # 12 x 250 000 soʻm: ikkinchi sonni umumiy qoida oʻqiydi
    r"([1-9]\d{0,2}(?: \d{3}){1,4}|\d{1,9})\s?[xX×*]\s?(?=(?:\d{1,3}(?:[ .,]\d{3}){1,4}|\d{1,15}(?:[.,]\d{1,9})?)"
    r"\s?(?:ming|mln|mlrd|million|soʻm|som|sum|uzs|dollar|usd|[$€₽]))"
    r"|([1-9]\d{0,2}(?: \d{3}){1,4})\s?[xX×*]\s?(?=\d)"
    r"|(\d{1,9}) [xX×*] (?=[1-9]\d{0,2}(?: \d{3}){1,4}(?!\d))"
    r"|(\d{1,9})[xX×*](?=[1-9]\d{0,2}(?: \d{3}){1,4}\s?(?:=|ta\b|dona|nafar|kishi))", re.IGNORECASE)
_KARRA_BIRLIK = re.compile(r"\s?(sm|mm|dm|km|m|cm)" + _CHEK, re.IGNORECASE)
_KARRA_SOZ = re.compile(r"\s?(?:metr|santimetr|millimetr|kilometr|dyuym)", re.IGNORECASE)
_HISOB = re.compile(r"(\d{1,4})(?:\s?:|\s:\s)(\d{1,4})(?!\d|:\d)")  # "92: 10 500" - hisob emas
_TENG_SON = re.compile(r"\s?=\s?(?=[\d?])")
_AMAL_TENG = re.compile(r"(?: ?[-–+*/×:÷] ?\d{1,9}(?:[.,]\d{1,9})?){0,6}\s?=\s?(?=[\d?x])")
_TAQQOS = re.compile(r"(\d{1,9}) ?([<>])\s?(\d{1,9})(?![\d.,]{0,3}\d)")
_DARAJAGA = re.compile(r"(\d{1,6})\^(-?\d{1,3})(?!\d)")
_XOTIRA = re.compile(r"\s?(?:gb|tb|gigabayt)" + _CHEK, re.IGNORECASE)


def _oddiy_kasr(surat: int, maxraj: int) -> str:
    if (surat, maxraj) == (1, 2):
        return "yarim"
    return f"{num_to_words(maxraj)}dan {num_to_words(surat)}"


def _kasrmi(surat: str, maxraj: str) -> bool:
    return 0 < int(surat) < int(maxraj) and int(maxraj) in (2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 16, 20, 100, 1000)


def _birlikli(t: str, joy: int, soz: str, tur: str):
    """Sondan keyingi oʻlchov birligi yoki qoʻshimchani ham qoʻshib qaytaradi."""
    b = _birlik(t, joy, True)
    if b:
        return b[0], f"{soz} {b[1]}", tur
    joy, qosh = _qoshimcha(t, joy)
    return joy, _ula(soz, qosh), tur


def _q_qiya(t: str, i: int):
    m = _FINAL.match(t, i)
    if m and int(m[1]) > 1:
        return m.end(), f"{_FINALLAR.get(m[1]) or _oddiy_kasr(1, int(m[1]))} ", "kasr"
    m = _ARALASH.match(t, i)
    if m and _kasrmi(m[2], m[3]):
        kasr = _oddiy_kasr(int(m[2]), int(m[3]))
        return _birlikli(t, m.end(), f"{_butun_soz(m[1])}{'' if kasr == 'yarim' else ' butun'} {kasr}", "kasr")
    m = _KASR_BELGI.match(t, i)
    if m:
        surat, _, maxraj = unicodedata.normalize("NFKC", m[2]).partition("\u2044")
        kasr = _oddiy_kasr(int(surat), int(maxraj or 10))
        if m[1]:
            kasr = f"{_butun_soz(m[1])}{'' if kasr == 'yarim' else ' butun'} {kasr}"
        return _birlikli(t, m.end(), kasr, "kasr")
    m = _XOTIRA_PLYUS.match(t, i)
    if m:
        return m.end(), _butun_soz(m[1]) + ", ", "miqdor"
    m = _QIYA.match(t, i)
    if not m:
        return None
    qismlar, joy = m[0].split("/"), m.end()
    if m[0] in ("24/7", "7/24"):
        joy, qosh = _qoshimcha(t, joy)
        return joy, _ula("kecha-yu kunduz", qosh), "vaqt"
    sozlar = [_butun_soz(q) for q in qismlar]
    if _XOTIRA.match(t, joy):  # 8/256 GB
        return _birlikli(t, joy, ", ".join(sozlar), "miqdor")
    if len(qismlar) == 2 and _kasrmi(*qismlar) and not re.match(r"\s?-?(?:oy|qavat|etaj)", t[joy:joy + 8].lower()):
        kasr = _oddiy_kasr(int(qismlar[0]), int(qismlar[1]))
        if m[0] == "1/4" and _birlik(t, joy, True):
            kasr = "chorak"
        return _birlikli(t, joy, kasr, "kasr")
    if _TANLOV.match(t, joy):  # 3/6/12 oyga
        return joy, ", ".join(sozlar[:-1]) + " yoki " + sozlar[-1], "miqdor"
    if len(qismlar) == 2 and 0 < int(qismlar[0]) <= int(qismlar[1]) <= 99:
        m = _QAVAT.match(t, joy)
        if m:  # eʼlonlarda 3/5-qavat: besh qavatli uyning uchinchi qavati
            return m.end(), f"{sozlar[1]} qavatli uyning {ordinal(sozlar[0])} qavati{m[1] or ''}", "miqdor"
    if len(qismlar) == 2:
        if int(qismlar[0]) + int(qismlar[1]) == 100 or _NISBAT.match(t, joy):  # 50/50, 70/30
            return joy, f"{_ula(sozlar[0], 'ga')} {sozlar[1]}", "miqdor"
        if qismlar[0] == qismlar[1] and qismlar[0] in ("5", "10", "100"):  # 10/10 ball
            return joy, f"{sozlar[1]}dan {sozlar[0]}", "kasr"
    r = _tezligi(t, joy, ", ".join(sozlar))  # 100/50 Mbit/s
    if r:
        return r
    b = _birlik(t, joy)
    if b:
        return b[0], f"{', '.join(sozlar)} {b[1]}", "miqdor"
    c = _CHIZIQ_SOZ.match(t, joy)
    if c and not _QOSHIMCHA.match(t, joy):  # 12/3-uy, 5/9-qavatli
        if not _OLCHOVLI.match((c[1] or "").lower()):
            sozlar[-1] = ordinal(sozlar[-1])
        return joy + 1, ", ".join(sozlar) + " ", "miqdor"
    joy, qosh = _qoshimcha(t, joy)
    return joy, _ula(", ".join(sozlar), qosh), "miqdor"


_ROYXAT_TARTIB = re.compile(
    r"(\d{1,4}(?:\s?,\s?\d{1,4}){0,8}(?:\s?,\s?|\s+(?:va|yoki|hamda)\s+)\d{1,4})\s?-(?=([^\W\d_]{2,20}lar)[a-zʻʼ]*"
    rf"|(?:sinf|kurs|bob|modda|band|bosqich|guruh|qism|dars|mavzu|asr|qavat|bet|sahifa|oʻrin|jild|chorak|kvartal|mavze|yil"
    rf"|{'|'.join(_OYLAR)})(?:i?n?(?:{_KEL})|i)?{_CHEK})", re.IGNORECASE)
_ROYXAT_XONA = re.compile(r"(\d{1,2}),(\d{1,2})\s?-?\s?(?=(?:xona|qavat|oʻrin|kishi)(?:li|lik))", re.IGNORECASE)  # 1,2 xonali
_ROYXAT_BOLAK = re.compile(r"(\d+)")
_BANDLI = re.compile(
    r"([1-9]\d{0,2}(?:\.[1-9]\d{0,2}){1,5})(?:\s?-\s?(?=(?:kichik\s+)?(?:band|modda|bob|boʻlim|punkt|ilova|jadval|rasm|paragraf|mavzu"
    r"|mashq|shakl|misol|topshiriq|savol|variant))|(\.)(?= +(?-i:[A-Z\"«“])))", re.IGNORECASE)


def _osuvchi(royxat: str) -> bool:
    """ "1, 2 va 3" - birlikdagi ot oldida ham tartib sonlar roʻyxati; "90, 10-may" - emas."""
    sonlar = [int(q) for q in _ROYXAT_BOLAK.findall(royxat)]
    qadam = 10 if re.fullmatch(r"[\d\s,]+", royxat) else 100
    return all(0 < b - a <= qadam for a, b in zip(sonlar, sonlar[1:]))


def _q_royxat(t: str, i: int):
    """Vergulli yoki nuqtali tartib raqamlar: "5,6-sinflar", "2.5-band" (kasr emas)."""
    if i and (t[i - 1].isalnum() or t[i - 1] in ".,-/" and t[i - 2:i - 1].isdecimal()):
        return None
    m = _ROYXAT_TARTIB.match(t, i)
    if m and (not _OLCHOVLI.match(m[2].lower()) if m[2] else _osuvchi(m[1])):
        soz = _ROYXAT_BOLAK.sub(lambda q: ordinal(_butun_soz(q[1])), m[1])
        return m.end(), re.sub(r"\s?,\s?", ", ", soz) + " ", "tartib"
    m = _ROYXAT_XONA.match(t, i)
    if m:
        return m.end(), f"{_butun_soz(m[1])}, {_butun_soz(m[2])} ", "miqdor"
    m = _BANDLI.match(t, i)
    if m and (not m[2] or _QATOR_BOSHI.search(t[max(0, i - 12):i]) and (i <= 12 or "\n" in t[i - 12:i])):
        soz = " nuqta ".join(_butun_soz(q) for q in m[1].split("."))
        return (m.end(), soz + ".", "miqdor") if m[2] else (m.end(), ordinal(soz) + " ", "tartib")
    return None


def _q_nuqtali(t: str, i: int):
    m = _NUQTALI.match(t, i)
    if m and not re.fullmatch(r"[1-9]\d{0,2}(?:\.\d{3}){1,4}", m[0]):  # versiya, IP manzil
        return m.end(), " nuqta ".join(_butun_soz(q) for q in m[0].split(".")), "miqdor"
    m = _VERGULLI.match(t, i)
    if m and not re.fullmatch(r"[1-9]\d{0,2}(?:,\d{3}){1,4}", m[0]):  # vergul bilan zich yozilgan roʻyxat
        return m.end(), ", ".join(_butun_soz(q) for q in m[0].split(",")), "miqdor"
    return None


_HARORAT = re.compile(  # -5...-10°C, +20..+25°, -2...+3 daraja
    r"([+\-–]?)\s?(\d{1,3})(?:[.,](\d))? ?(?:° ?[CcS]? ?)?(?:\.{2,3}|…|[-–—])\s?([+\-–]?)(\d{1,3})(?:[.,](\d))?"
    rf"\s?-?\s?(?:°\s?(?:[CcS](?=(?:{_KEL}|lik|li)?(?![^\W_])))?|daraja)(?:\s?-?({_KEL}|lik|li)(?![^\W_])|(?=\s|[^\w]|$))", re.IGNORECASE)


def _q_harorat(t: str, i: int):
    m = _HARORAT.match(t, i)
    if not m or i and (t[i - 1].isalnum() or t[i - 1] in ".,-"):
        return None
    a, b = _son_soz(m[2], m[3] or "", True), _son_soz(m[5], m[6] or "", True)
    manfiy_a, manfiy_b = m[1] in ("-", "–"), m[4] in ("-", "–")
    if not manfiy_a and manfiy_b or manfiy_a and m[4] == "+":  # noldan oʻtadi
        ishora = "" if manfiy_a or a == "nol" else "plyus "
        soz = f"{'minus ' if manfiy_a else ishora}{_ula(a, 'dan')} {'minus' if manfiy_b else 'plyus'} {b} darajagacha"
        return m.end(), soz, "birlik"
    return m.end(), _ula(f"{'minus ' if manfiy_a else ''}{a}-{b} daraja", (m[7] or "").lower()), "birlik"


_SRT = re.compile(  # subtitr vaqti: "12\n00:00:05,000 --> 00:00:08,000"
    r"(?:\d{1,6}[ \t]*\n)?(?:\d\d:)?\d\d:\d\d[.,]\d{3}[ \t]*-->[ \t]*(?:\d\d:)?\d\d:\d\d[.,]\d{3}[^\n]*\n?")


def _q_srt(t: str, i: int):
    m = _SRT.match(t, i) if not i or t[i - 1] == "\n" else None
    return (m.end(), "", "belgi") if m else None


def _q_karra(t: str, i: int):
    m = _KARRA_PUL.match(t, i)
    if m:
        return m.end(), num_to_words(int(re.sub(r"\D", "", m[m.lastindex])[:15])) + " karra ", "daraja"
    m = _KARRA.match(t, i)
    if not m:
        return None
    sonlar = [re.split(r"[.,]", q) for q in re.split(r"\s?[xX×*]\s?", m[0])]
    sozlar = [_son_soz(q[0], q[1] if len(q) > 1 else "") for q in sonlar]
    b = _KARRA_BIRLIK.match(t, m.end())
    teng = _TENG_SON.match(t, m.end())
    kichik = len(sozlar) == 2 and all(len(q) == 1 and int(q[0]) <= 10 for q in sonlar)
    if teng or kichik and not b and not _KARRA_SOZ.match(t, m.end()):  # 2x2, 7x8=56
        soz = " karra ".join(sozlar)
        if teng:
            return teng.end(), soz + (" — " if t[teng.end()] != "?" else ""), "miqdor"
        return m.end(), soz, "miqdor"
    soz = " ".join([_ula(s, "ga") for s in sozlar[:-1]] + sozlar[-1:])  # oʻlcham: 3x4 metr
    return _birlikli(t, m.end(), soz, "miqdor")


def _q_hisob(t: str, i: int):
    m = _TAQQOS.match(t, i)
    if m:  # 5 > 3
        return m.end(), f"{_butun_soz(m[1])} {_ula(_butun_soz(m[3]), 'dan')} {'katta' if m[2] == '>' else 'kichik'}", "miqdor"
    m = _DARAJAGA.match(t, i)
    if m:  # 10^6
        a, b = _butun_soz(m[1]), int(m[2])
        soz = {2: " kvadrat", 3: " kub"}.get(b) or f"ning {ordinal(num_to_words(b))} darajasi"
        return m.end(), a + soz, "miqdor"
    m = _HISOB.match(t, i)
    if not m or i and t[i - 1] in ":.,":
        return None
    a, b = _butun_soz(m[1]), _butun_soz(m[2])
    if _TENG_SON.match(t, m.end()):  # 10 : 2 = 5
        return m.end(), f"{a} boʻlingan {b}", "miqdor"
    joy, qosh = _qoshimcha(t, m.end())
    if f"{a} {b}" == num_to_words(int(m[1]) + int(m[2])) or _NISBAT.match(t, joy):  # 10:1 - "oʻn bir" boʻlib eshitilmasin
        return joy, _ula(f"{_ula(a, 'ga')} {b}", qosh), "hisob"
    return joy, _ula(f"{a}-{b}", qosh), "hisob"


# ---------------------------------------------------------------- oʻlchov birliklari
_BIRLIKLAR = {
    "km": "kilometr", "sm": "santimetr", "cm": "santimetr", "mm": "millimetr", "dm": "detsimetr",
    "kg": "kilogramm", "gr": "gramm", "mg": "milligramm", "ml": "millilitr",
    "kb": "kilobayt", "mb": "megabayt", "gb": "gigabayt", "tb": "terabayt",
    "kbit": "kilobit", "mbit": "megabit", "gbit": "gigabit", "mp": "megapiksel",
    "kw": "kilovatt", "kvt": "kilovatt", "mvt": "megavatt", "vt": "vatt", "mah": "milliamper-soat",
    "hz": "gers", "gts": "gers", "khz": "kilogers", "kgts": "kilogers", "mhz": "megagers", "mgts": "megagers",
    "ghz": "gigagers", "ggts": "gigagers", "gs": "gers", "kgs": "kilogers", "mgs": "megagers", "ggs": "gigagers",
    "min": "daqiqa", "sek": "soniya", "kkal": "kilokaloriya", "mmol": "millimol", "mkg": "mikrogramm", "mkm": "mikrometr", "nm": "nanometr",
    "tab": "tabletka", "kaps": "kapsula",
    "kal": "kaloriya", "daq": "daqiqa", "kbps": "kilobit", "mbps": "megabit", "gbps": "gigabit", "fps": "kadr",
}
# bitta harfli birliklar: katta-kichik harf muhim (5G va 4K - birlik emas)
_BIRLIK_HARF = {"m": "metr", "g": "gramm", "l": "litr", "t": "tonna", "V": "volt", "W": "vatt", "L": "litr"}
_VOLTLAR = {"5", "9", "12", "24", "36", "48", "110", "127", "220", "230", "380"}
_BIRLIK_KV = {"m": "metr", "km": "kilometr", "sm": "santimetr", "cm": "santimetr", "mm": "millimetr", "dm": "detsimetr"}
_KV_1 = re.compile(r"\s?(km|sm|cm|mm|dm|m)\^?([2²3³])(?!\d)", re.IGNORECASE)
_KV_2 = re.compile(r"\s?(kv|kub)(?:\.\s?|\s)?(km|sm|mm|m)(?:etr)?(?:\.(?=\s+[a-z]))?(?![^\W_])", re.IGNORECASE)
_KV_3 = re.compile(r"\s?m\.?\s?(kv|kub)\b\.?", re.IGNORECASE)
_MAH = re.compile(r"\s?m[Aa]\s?[·*⋅•-]?\s?(?:h|soat|ch)(?![^\W_])")
_OT_KUCHI = re.compile(r"\s?o\.\s?k\.(?!\w)", re.IGNORECASE)
_SOAT_S = re.compile(r" ?s(?=\s?\d{1,2}\s?(?:daq|min))")  # 1s 30daq
_HARF_NUQTA = re.compile(r"\.[^\W\d_](?![^\W_])")
_SINFMI = re.compile(r"\s+sinf", re.IGNORECASE)
_NUQTA_KICHIK = re.compile(r"\.\s+[a-zʻʼ]")
_BIRLIK_NUQTA = re.compile(rf"\.(?=(?:{_KEL}|lik|li)(?![^\W_]))")  # 10 kg.dan
_KVT_SOAT = re.compile(r"\s?([km]?)(?:[Vv]t ?[·*/⋅•-]? ?(?:soat|s\b|ch\b)|wh\b)", re.IGNORECASE)
_BIRLIK = re.compile(r"(\s?)([A-Za-z]{1,4})(?=$|[^\w]|(?<=[A-Za-z]{2})\d|(?:gacha|ga|dagi|dan|da|ning|ni|lik|li)(?![^\W_]))")
_GRADUS = re.compile(rf" ?°(?: ?(?:[CcS](?=(?:(?:{_KEL}|lik|li))?(?![^\W_]))|(F)(?![^\W_])))?")  # kirillcha °С -> °S
_GEKTAR = re.compile(r"\s?ga\s+(?=yer(?!l)|maydon|paxta|bugʻdoy|dala|ekin|hudud|oʻrmon|bogʻ(?!l)|suv(?!n))", re.IGNORECASE)
_GEKTAR_KASR = re.compile(r"\s?ga(?=\s*(?:[.,;:!?)\n]|\Z))", re.IGNORECASE)


def _bosh_harfli(t: str, i: int) -> bool:
    """Shu atrofdagi matn BOSH HARFLARDA yozilganmi."""
    atrof = t[max(0, i - 40):i].rpartition("\n")[2] + t[i:i + 40].partition("\n")[0]
    return not any(c.islower() for c in atrof) and sum(c.isupper() for c in atrof) >= 3


def _birlik(t: str, i: int, kasrli: bool = False, son: str = "") -> tuple[int, str] | None:
    """Son ortidagi birlik: (tugash joyi, toʻliq nomi va qoʻshimchasi). kasrli - son kasr edi."""
    c = t[i:i + 2].lstrip()[:1]
    if not c.isalpha() and c != "°":
        return None
    m = _KVT_SOAT.match(t, i)
    if m:
        joy, nom = m.end(), {"k": "kilo", "m": "mega"}.get(m[1].lower(), "") + "vatt-soat"
    elif m := _KV_1.match(t, i):
        joy, nom = m.end(), f"{'kvadrat' if m[2] in '2²' else 'kub'} {_BIRLIK_KV[m[1].lower()]}"
    elif m := _KV_2.match(t, i):
        joy, nom = m.end(), f"{'kvadrat' if m[1].lower() == 'kv' else 'kub'} {_BIRLIK_KV[m[2].lower()]}"
    elif m := _KV_3.match(t, i):
        joy, nom = m.end(), f"{'kvadrat' if m[1].lower() == 'kv' else 'kub'} metr"
    elif m := _MAH.match(t, i):
        joy, nom = m.end(), "milliamper-soat"
    elif m := _OT_KUCHI.match(t, i):
        return m.end(), "ot kuchi" + _nuqta_kerak(t, m.end())
    elif m := _SOAT_S.match(t, i):
        return m.end(), "soat"
    elif m := _GRADUS.match(t, i):
        joy, nom = m.end(), "daraja Farengeyt" if m[1] else "daraja"
    elif (m := _GEKTAR.match(t, i)) or kasrli and (m := _GEKTAR_KASR.match(t, i)):
        return m.end(), "gektar" + (" " if m[0][-1] == " " else "")
    else:
        m = _BIRLIK.match(t, i)
        if not m:
            return None
        nom = _BIRLIKLAR.get(m[2].lower()) if len(m[2]) > 1 else _BIRLIK_HARF.get(m[2])
        if not nom and m[2] in ("M", "G", "T") and (m[1] or kasrli) and _bosh_harfli(t, i):  # 200 G SHAKAR
            nom = _BIRLIK_HARF[m[2].lower()]
        elif m[2] == "Nm":  # aylanish kuchi: 400 Nm
            nom = "nyuton-metr"
        elif m[2] == "v" and (kasrli or son in _VOLTLAR):  # 220v
            nom = "volt"
        elif m[2] == "s" and m[1] == " " and (kasrli or 0 < len(son) <= 3):  # 30 s
            nom = "soniya"
        if not nom or m[2] == "g" and not m[1] and son in ("2", "3", "4", "5"):  # 5g internet
            return None
        joy = m.end()
        if len(m[2]) == 1 and (m[1] == "\n" or _SINFMI.match(t, joy) or t[joy:joy + 1] == "." and (
                _HARF_NUQTA.match(t, joy) or _HAVOLA.match(t, joy - 1))):  # "7 V sinf", "5 t.f.n.", "500 t.me/nom"
            return None
        if _NUQTA_KICHIK.match(t, joy) or _BIRLIK_NUQTA.match(t, joy):  # "10 min. kuting"
            joy += 1
    joy, qosh = _kelishik(t, joy)
    return joy, _ula(nom, qosh)


# Tezlik va narx: "100 km/soat" -> "soatiga yuz kilometr", "5 000 soʻm/dona" -> "donasi besh ming soʻm"
_DAVR = {"soat": "soatiga", "h": "soatiga", "ch": "soatiga", "s": "soniyasiga", "c": "soniyasiga", "sek": "soniyasiga",
         "soniya": "soniyasiga", "min": "daqiqasiga", "daqiqa": "daqiqasiga", "kun": "kuniga", "sutka": "sutkasiga",
         "hafta": "haftasiga", "oy": "oyiga", "yil": "yiliga"}
_AYLANISH = {"ayl": "aylanish", "ob": "aylanish"}
_TEZLIK = re.compile(r"\s?([A-Za-zʻʼ]{1,14}|[²³]?)\s?/\s?(soat|sek|soniya|min|daqiqa|kun|sutka|hafta|oy|yil|ch|h|s|c)"
                     rf"(?:\s?-?({_KEL}))?{_CHEK}", re.IGNORECASE)
_HAR_BIRI = {"kg": "kilogrammi", "l": "litri", "m": "metri", "t": "tonnasi", "g": "grammi", "ga": "gektari",
             "ta": "donasi", "sht": "donasi", "kishi": "kishi boshiga", "odam": "odam boshiga",
             "m2": "kvadrat metri", "m²": "kvadrat metri", "kv.m": "kvadrat metri", "kvm": "kvadrat metri",
             "m3": "kub metri", "m³": "kub metri"}
_BIRI = re.compile(r"\s?/\s?(?:1\s?)?(kv\.?\s?m|m[23²³]|[A-Za-zʻʼ]{1,20})(?:\s?-?(" + _KEL + r"))?(?![^\W_]|/)", re.IGNORECASE)


def _tezligi(t: str, i: int, soz: str, tez: bool = False):
    """100 km/soat, 2 marta/kun: avval vaqt aytiladi. tez - son katta, "km/s" soniyasiga boʻla olmaydi."""
    m = _TEZLIK.match(t, i) if not _KVT_SOAT.match(t, i) else None
    if not m or not m[1]:
        return None
    kalit = m[1].lower()
    nom = _BIRLIKLAR.get(kalit) or _BIRLIK_HARF.get(kalit) or _AYLANISH.get(kalit) or m[1]
    davr = "soatiga" if tez and kalit == "km" and m[2] in "sS" else _DAVR[m[2].lower()]
    return m.end(), f"{davr} {_ula(f'{soz} {nom}', m[3] or '')}", "birlik"


_BIRLIGIGA = re.compile(r"\s?/\s?(?:(100\s?km)|(kg|l|ml|ga|m2|m²|m3|m³))(?![^\W_]|/)", re.IGNORECASE)


def _egalik(soz: str) -> str:
    return soz + ("si" if soz[-1] in "aeiou" else "i")


def _har_biri(nom: str) -> str:
    kalit = nom.lower().replace(" ", "")
    return _DAVR.get(kalit if len(kalit) > 1 else "") or _HAR_BIRI.get(kalit) or _egalik(_BIRLIKLAR.get(kalit, nom.lower()))


# ---------------------------------------------------------------- pul
_PULLAR = [  # (yozilishi, nomi, maydasi)
    (r"soʻm|som|sum|uzs", "soʻm", "tiyin"),
    (r"\$|usd|dollar|doll?\.", "dollar", "sent"),
    (r"€|eur|yevro|evro", "yevro", "sent"),
    (r"£|gbp", "funt sterling", "pens"),
    (r"₽|rub(?:l|\.(?!\s+[A-Z]))?", "rubl", "kopeyka"),
    (r"₸|kzt|tenge", "tenge", "tiyin"),
    (r"¥|cny", "yuan", "fen"),
    (r"₺", "lira", "qurush"),
    (r"₩", "von", "chon"),
    (r"₿|btc", "bitkoin", "satoshi"),
]
_PUL = re.compile(
    r"(?!\s[$€£₽₸¥₺₩₿]\d)\s?(?:" + "|".join(f"({p[0]})" for p in _PULLAR) + r"|([uy]\.?ye\.?(?![^\W_])|[uy]\.e\.?))"
    rf"(?:\s?-?\s?({_KEL}|lik|li|lar(?:{_KEL})?)(?![^\W_])|(?<=\W)|(?![^\W_]))", re.IGNORECASE)
_BELGI_PUL = {"$": 1, "€": 2, "£": 3, "₽": 4, "₸": 5, "¥": 6, "₺": 7, "₩": 8, "₿": 9}


def _pul(t: str, i: int) -> tuple[int, str, str, str] | None:
    """(tugash joyi, pul nomi, maydasi, qoʻshimcha)"""
    m = _PUL.match(t, i)
    if not m:
        return None
    tur = next(k for k in range(len(_PULLAR) + 1) if m[k + 1])
    nom, mayda = _PULLAR[tur][1:] if tur < len(_PULLAR) else ("shartli birlik", "")
    return m.end(), nom, mayda, m[m.lastindex] if m.lastindex > len(_PULLAR) + 1 else ""


# ---------------------------------------------------------------- miqdorlar
_SON = re.compile(
    r"([1-9]\d{0,2}(?: \d{3}){1,4}(?!\d| \d{3}(?!\d))"   # 1 250 000
    r"|[1-9]\d{0,2}(?:\.\d{3}){1,4}(?!\.?\d)"            # 1.250.000
    r"|[1-9]\d{0,2}(?:,\d{3}){2,4}(?!,?\d)"              # 1,250,000
    r"|[1-9]\d{0,2},\d{3}(?=\.\d\d?(?!\d))"              # 1,299.99
    r"|[1-9]\d{0,2}(?:['’ʼ]\d{3}){1,4}(?!['’ʼ]?\d)"      # 1'500'000
    r"|\d+)"
    r"(?:([.,])(\d{1,9})(?![.,]?\d))?")
_MODEL_XOTIRA = re.compile(r"(\d{1,3}) (?=(?:16|32|64|128|256|512)\s?(?:gb|tb)\b)", re.IGNORECASE)
_ORA_SON = re.compile(r"(?: ?[-–—]\s?|(?<=\d)(?:\.{2,3}|…|÷))(?=[$€£₽]?\d)")
_ORA_TA = re.compile(rf" ?-?ta ?[-–—]\s?(?=\d{{1,9}} ?-?ta(?![^\W_]))", re.IGNORECASE)  # 5 ta-10 ta
_TUGADI = re.compile(r"[,;:!?)\]}<>|~&#@_=]|\.(?!\.)|\s+\d|\s*\Z")  # sondan keyin uning davomi yoʻq
_ORA_EMAS = re.compile(r"[:/]\d|\.\d+\.\d")
_FOIZ = re.compile(r"(?!\s%\d)\s?([%‰])")
_DARAJALAR = {"mln": "million", "mlrd": "milliard", "trln": "trillion"}
_DARAJA_NOL = {"min": 10**3, "mln": 10**6, "mil": 10**6, "mlr": 10**9, "trl": 10**12, "tri": 10**12}
_DARAJA = re.compile(r"\s?(ming|mln|mlrd|trln|million|milliard|trillion)(?:(\.)(?=\s*(?:[a-zʻʼ\d$€]|-))|(?![^\W_])"
                     rf"|(?=(?:{_KEL})(?![^\W_])))", re.IGNORECASE)
_KM = re.compile(r"(?:([kK])|([mM]))(?![^\W_])")
_KM_SOZ = re.compile(  # 1 M obunachi, 100 K layk
    r" (?:([kK])|M)(?=\s+(?i:obunachi|koʻrish|layk|like|foydalanuvchi|odam|kishi|mijoz|tomosha|dollar|usd|soʻm|follower|view))")
_QOSHMA = re.compile(r" (\d{1,3}) (ming|mln|million)(?![^\W_])")  # $2 mln 300 ming
_PLYUS_SON = re.compile(r"\+ ?[\d+]")
_PLYUS_DAN = re.compile(r"\+\s?-?dan(?=\s+(?:ortiq|koʻp|ziyod|oshiq))", re.IGNORECASE)
_PLYUS_SOZ = re.compile(r"\+ +[^\W\d_]")
_YARIM = re.compile(
    r"\s?-?(?:ming|million|milliard|trillion|mln|mlrd|trln|soat|kun|oy|yil|hafta|sutka|asr|daqiqa|minut|kilo|kg|gramm"
    r"|litr|metr|santimetr|millimetr|kvadrat|kub|tonna|gektar|sotix|baravar|barobar|marta|karra|foiz|yosh|dollar|yevro"
    r"|rubl|stakan|qoshiq|chaqirim|dyuym)", re.IGNORECASE)
_DONALI = re.compile(
    r"\s?-?(?:ta(?![^\W_])|tadan|tacha|dona|kishi|nafar|odam|obunachi|koʻrish|layk|mijoz|mahsulot|foydalanuvchi|talaba"
    r"|oʻquvchi|xodim|aholi|buyurtma|yil|tomosh)", re.IGNORECASE)
_NCHI = re.compile(rf"(?:(?: ?-\s?|\s)?(?:i?nchi|chi)((?:si)?(?:{_KEL})?|si|lar(?:{_KEL})?|lari)|-(si(?:{_KEL})?))(?![^\W_])",
                   re.IGNORECASE)
_CHIZIQ_SOZ = re.compile(r"(?!(?:(?<=[A-Z]\d)|(?<=[A-Z]\d\d))-[A-Z]{1,3}\d)-(?=([^\W\d_]+)|[\"«“„”'‘(])")
_OLCHOV_OTI = (r"(?:litr|(?:kilo|santi|milli)?metr|foiz|kilo(?:gramm)?|gramm|tonna|gektar|sotix|soʻm|dollar|yevro|rubl|volt|vatt"
               r"|gigabayt|megapiksel|dyuym|barobar|baravar|karra|yosh|dona|nafar|ming|million|milliard|mln|mlrd)")
_OLCHOVLI = re.compile(  # 3-xonali, 35-yilligi, 5-litr: miqdor, tartib emas ("3-xonada", "15-daqiqada" - tartib)
    r"(?:xona|qavat|oʻrin|kishi|kun|hafta|oy|yil|soat|daqiqa|minut|soniya|sekund|eshik|qator|varaq|bet|ball|sutka|asr"
    rf"|daraja(?!li)|marta|yarim|chorak|{_OLCHOV_OTI})(?:lik|li)[a-zʻʼ]*$|yillig|{_OLCHOV_OTI}(?:l?ar)?(?:i)?(?:{_KEL})?$"
    r"|(?!(?:daraja|nav|toifa|son|raqam|razryad|nomer|kategoriya|klass)li"  # 2-darajali, 12-sonli: tartib son
    r"|\w*(?:filia|kana|magistra|protoko|modu|seria|materia|jurna|festiva|termina|porta|kvarta|gospita|yoʻ|fas|fina|tunne|ro)li)"
    rf"[^\W\d_]{{2,16}}li(?:lar)?(?:{_KEL})?$|tomonlama", re.IGNORECASE)  # 2-kamerali, 4-gʻildirakli
_TARTIBLI = re.compile(  # "1 - oʻrin", "5- sinf": boʻshliq bilan yozilgan tartib son
    r"(?: [-–—]\s?|[-–—]\s)(?=(?:oʻrin|qavat|sinf|kun|qism|dars|bosqich|bob|modda|mavzu|guruh|kurs|savol|mashq|topshiriq|variant|qadam"
    r"|jild|chorak|raund|mavsum|band|son\b|seriya|" + "|".join(_OYLAR) + r")(?!li|ta))", re.IGNORECASE)
_CHIZIQ_BIRLIK = re.compile(r"-(?:kg|km|sm|mm|gr|ml|gb|tb|mb|kvt|vt|kv\.?\s?m|mah|mp|gts|min|sek)(?![^\W\d_])", re.IGNORECASE)
_HARFLI_UY = re.compile(r"\s?-?\s?([A-Za-g])\s?-\s?(?=(?i:(?:uy|xonadon|sinf|guruh|bino|korpus|mavze|maktab|blok|kvartal)(?!li)))")
_TARTIB_YOPISH = re.compile(r"(?=(?:sinf|qavat|kurs|maktab|guruh|mavze|xonadon|bosqich|qism|dars|oʻrin)(?!li|ta|lik|cha))",
                            re.IGNORECASE)
_YOSH_BELGI = {"0", "3", "6", "7", "12", "14", "16", "18", "21"}
_CHEGIRMA = re.compile(r"chegirma|skidka|arzon|aksiya|\bsale\b|discount|\boff\b|bonus|keshb[ae]k|cashback|rasprodaja",
                       re.IGNORECASE)
_TENG_PUL = re.compile(r"\s?=\s?(?=[$€£₽]?\s?\d[\d ., ]{0,20}\s?(?:soʻm|som|sum|uzs|usd|dollar|yevro|rubl|ming|mln|[$€£₽]))",
                       re.IGNORECASE)


class _Son:
    """Matndagi bitta son: butun qismi, kasri va tugash joyi."""
    __slots__ = ("butun", "kasr", "ajratgich", "joy", "guruhli", "nuqtali")

    def __init__(self, m: re.Match):
        self.butun = re.sub(r"\D", "", m[1])
        self.guruhli = len(self.butun) != len(m[1])
        self.ajratgich, self.kasr, self.joy = m[2] or "", m[3] or "", m.end()
        self.nuqtali = self.guruhli and bool(re.fullmatch(r"\d{1,3}\.\d{3}", m[0]))          # 1.299

    def minglik(self) -> None:
        """125,000 - bitta vergulli guruh kasr emas, minglik."""
        if self.ajratgich and len(self.kasr) == 3 and self.butun[0] != "0" and len(self.butun) <= 3:
            self.butun, self.kasr, self.guruhli = self.butun + self.kasr, "", True

    def soz(self, yarim: bool = False, katta: bool = False) -> str:
        if (self.guruhli or katta) and len(self.butun) <= 15 and not self.kasr.strip("0"):
            return num_to_words(int(self.butun))
        return _son_soz(self.butun, self.kasr, yarim)

    def kopaytir(self, nollar: int) -> str:
        """1.2M -> bir million ikki yuz ming, 2.5k -> ikki yarim ming"""
        kasr = self.kasr.rstrip("0")
        if kasr == "5" or len(kasr) > nollar or len(self.butun) > 9:
            return _son_soz(self.butun, self.kasr, True) + (" ming" if nollar == 3 else " million")
        return num_to_words(int(self.butun + kasr.ljust(nollar, "0")))


def _q_miqdor(t: str, i: int, belgi: str = ""):
    joy, soz, tur = _miqdor(t, i, belgi)
    if tur != "belgi" and t[joy:joy + 1] == "+" and t[joy - 1] != " " and not _PLYUS_SON.match(t, joy):
        return joy + 1, _ula(soz, "dan") + " ortiq", tur  # 10k+ obunachi, 50%+
    return joy, soz, tur


def _alohida(t: str, i: int, a: _Son, b: _Son, pul_a: str, pul_b: bool, daraja_a) -> bool:
    """Boʻshliqli chiziqcha oraliqni emas, nom bilan narxni ajratib turibdimi: "iPhone 17 - 12 000 000 soʻm"."""
    if _AMAL_TENG.match(t, b.joy):
        return False  # 10 - 5 = 5
    if i and (t[i - 1].isalpha() or t[i - 1] in "-–" and t[i - 2:i - 1].isalpha()) or pul_b and not pul_a:
        return True  # S26 - 1200$, AI-92 - 10 500 soʻm, Model 3 - $40 000
    pul = _pul(t, b.joy) if pul_a else None
    if pul_a and (pul[1] != _PULLAR[_BELGI_PUL[pul_a]][1] if pul else _birlik(t, b.joy)):
        return True  # $1 - 12 500 soʻm, $20 - 5 kg
    qiymatlar = []
    daraja_b = _DARAJA.match(t, b.joy)
    for son, daraja in ((a, daraja_a or daraja_b), (b, daraja_b)):
        qiymat = float(f"{son.butun[:15]}.{son.kasr or 0}")
        qiymatlar.append(qiymat * _DARAJA_NOL[daraja[1].lower()[:3]] if daraja else qiymat)
    kichik, katta = qiymatlar
    return katta <= kichik or kichik > 0 and katta >= 40 * kichik and katta > 1000


def _miqdor(t: str, i: int, belgi: str = ""):
    """Oddiy va guruhli sonlar, oraliqlar hamda ulardan keyingi foiz, pul, birlik, qoʻshimcha yoki ot.

    belgi - sondan oldin turgan pul belgisi ($100).
    """
    m = _MODEL_XOTIRA.match(t, i)
    if m:  # iPhone 17 256 GB
        return m.end(), num_to_words(int(m[1])) + ", ", "miqdor"
    a, b, orada = _Son(_SON.match(t, i)), None, ""
    joy = a.joy
    if not belgi and _TUGADI.match(t, joy):
        return _dumsiz(t, joy, a, None)
    foiz = _FOIZ.match(t, joy)
    daraja_a = None if foiz else _DARAJA.match(t, joy)
    pul_a = t[joy:joy + 1] if belgi == "" and t[joy:joy + 1] in _BELGI_PUL else ""
    m = _ORA_SON.match(t, (foiz or daraja_a).end() if foiz or daraja_a else joy + len(pul_a)) or _ORA_TA.match(t, joy)
    if m and not (m[0] == "÷" and int(a.butun) >= int(_SON.match(t, m.end())[1].replace(" ", "").split(",")[0].split(".")[0])):
        bi = m.end() + (t[m.end()] in "$€£₽")
        m2 = _SON.match(t, bi)
        if m2 and not _ORA_EMAS.match(t, m2.end()) and not (
                (daraja_a or foiz or pul_a) and m[0] in (" -", " –", " —")) and not (  # "1 mln -5°C" - oraliq emas
                foiz and not _FOIZ.match(t, m2.end())) and not (
                m[0][:1] == " " and m[0][-1:] == " " and _alohida(t, i, a, _Son(m2), belgi or pul_a, bi > m.end(), daraja_a)):
            b = _Son(m2)
            orada, belgi, joy = "-", belgi or (t[bi - 1] if bi > m.end() else pul_a), b.joy
    oxirgi = b or a
    if b and _AMAL_TENG.match(t, joy):  # 10 - 5 = 5, 10 - 5 + 3 = 8
        return joy, f"{a.soz()} minus {b.soz()}", "miqdor"

    # foiz: 12,5%  5-10%  25% ga
    foiz = _FOIZ.match(t, joy)
    if foiz:
        soz = f"{a.soz(b is None or a.kasr == '5')}-{b.soz(True)}" if b else a.soz(True)
        joy, qosh = _kelishik(t, foiz.end())
        return joy, _ula(f"{soz} {'foiz' if foiz[1] == '%' else 'promille'}", qosh), "foiz"

    # ming / mln / k / M
    daraja, nomi, nollar = _DARAJA.match(t, joy), "", 0
    if daraja:
        nomi = _DARAJALAR.get(daraja[1].lower(), daraja[1])
        for s in (a, b):
            if s and s.nuqtali and nomi.lower() != "ming":            # 1.299 mln - 1299 mln emas
                s.butun, s.kasr, s.ajratgich, s.guruhli = s.butun[:-3], s.butun[-3:], ".", False
        joy = daraja.end()
    else:
        m = _KM_SOZ.match(t, joy)
        if m:
            nollar, joy = 3 if m[1] else 6, m.end()
        elif m := _KM.match(t, joy):
            keyin = _pul(t, m.end())
            if len(oxirgi.butun) > 4 and not (belgi or keyin):
                pass                                                    # i7-13700K: protsessor nomi
            elif m[1] and (m[1] == "k" or belgi or keyin or oxirgi.butun not in ("2", "4", "5", "8")) or m[2] == "M":
                nollar, joy = 3 if m[1] else 6, m.end()

    # pul: soʻz tartibi - miqdor, ming/million, pul nomi, qoʻshimcha
    pul = _pul(t, joy)
    if pul or belgi:
        for s in (a, b):
            if s and not nomi and not nollar:
                s.minglik()
        nom, mayda = _PULLAR[_BELGI_PUL[belgi]][1:] if belgi else pul[1:3]
        qosh = ""
        qoshma = ""
        if belgi and nomi and not pul:  # $2 mln 300 ming
            m = _QOSHMA.match(t, joy)
            if m:
                qoshma, joy = f" {num_to_words(int(m[1]))} {_DARAJALAR.get(m[2], m[2])}", m.end()
        if pul and (not belgi or pul[1] == nom):
            joy, qosh = pul[0], pul[3]
        elif belgi:
            joy, qosh = _kelishik(t, joy)
        if nollar:
            soz = f"{a.kopaytir(nollar)}-{b.kopaytir(nollar)}" if b else a.kopaytir(nollar)
        elif nomi:
            boshi = a.soz(True, True)
            if b and daraja_a:
                boshi += " " + _DARAJALAR.get(daraja_a[1].lower(), daraja_a[1])
            soz = (f"{boshi}-{b.soz(True, True)}" if b else boshi) + " " + nomi + qoshma
        else:
            tiyinli = None if b or len(a.kasr) != 2 or a.kasr == "00" else int(a.kasr)
            if tiyinli is not None and mayda:
                butun = num_to_words(int(a.butun[:15])) + f" {nom} " if a.butun.strip("0") else ""
                return joy, _ula(f"{butun}{num_to_words(tiyinli)} {mayda}", qosh), "pul"
            soz = f"{a.soz(True, True)}-{b.soz(True, True)}" if b else a.soz(True, True)
        soz = f"{soz} {nom}"
        m = _BIRI.match(t, joy) if not qosh else None  # 25 000 soʻm/kg
        if m:
            return m.end(), f"{_har_biri(m[1])} {_ula(soz, m[2] or '')}", "pul"
        soz = _ula(soz, qosh)
        m = _TENG_PUL.match(t, joy)
        if m:
            return m.end(), soz + " — ", "pul"
        return joy, soz + (_nuqta_kerak(t, joy) if t[joy - 1] == "." and not qosh else ""), "pul"  # "500 y.e. Yangi"

    m = _BIRI.match(t, joy) if nomi or nollar or a.guruhli else None                 # 25 000/kg, 5 mln/oy
    if m and re.sub(r"\s", "", m[1].lower()) in {*_HAR_BIRI, *_DAVR}:
        soz = (f"{a.kopaytir(nollar)}-{b.kopaytir(nollar)}" if b else a.kopaytir(nollar)) if nollar else (
            f"{a.soz(True, True)}-{b.soz(True, True)}" if b else a.soz(True, True)) + (f" {nomi}" if nomi else "")
        return m.end(), f"{_har_biri(m[1])} {_ula(soz, m[2] or '')}", "miqdor"
    if nollar:
        soz = f"{a.kopaytir(nollar)}-{b.kopaytir(nollar)}" if b else a.kopaytir(nollar)
        joy, qosh = _qoshimcha(t, joy)
        return joy, _ula(soz, qosh), "miqdor"
    if nomi:
        soz = a.soz(True, True)
        if b:
            soz += (" " + _DARAJALAR.get(daraja_a[1].lower(), daraja_a[1]) if daraja_a else "") + "-" + b.soz(True, True)
        joy, qosh = _qoshimcha(t, joy)
        return joy, _ula(f"{soz} {nomi}", qosh), "daraja"
    return _miqdor_dumi(t, joy, a, b)


def _miqdor_dumi(t: str, i: int, a: _Son, b: _Son | None):
    """Son (yoki oraliq) dan keyin foiz va pul boʻlmagan holat: birlik, qoʻshimcha, tartib son."""
    if _DUM_YOQ.match(t, i):  # tez yoʻl: sondan keyin yana son, tinish belgisi yoki matn oxiri
        return _dumsiz(t, i, a, b)
    for s in (a, b):
        if s and s.ajratgich == "," and s.kasr == "000":
            s.minglik()                                     # 5,000 mAh, 125,000 km
    oxirgi = b or a
    kasrli = bool(oxirgi.kasr.strip("0"))

    def juft(yarim: bool = False) -> str:
        return f"{a.soz(yarim)}-{b.soz(yarim)}" if b else a.soz(yarim)

    r = _tezligi(t, i, juft(True), int(oxirgi.butun[:9]) >= 20)
    if r:
        return r
    birlik = _birlik(t, i, kasrli, "" if b else a.butun)
    if birlik:
        joy, nom = birlik
        m = _TENG_PUL.match(t, joy)
        if m:  # 1 kg = 25 000 soʻm
            return m.end(), f"{juft(True)} {_egalik(nom)} ", "birlik"
        m = _BIRLIGIGA.match(t, joy)
        if m:  # 50 mg/kg, 8 l/100 km
            return m.end(), f"{'yuz kilometr' if m[1] else _har_biri(m[2])}ga {juft(True)} {nom}", "birlik"
        return joy, f"{juft(True)} {nom}", "birlik"

    m = _DYUYM.match(t, i)  # 55" televizor
    if m and 3 <= int(oxirgi.butun[:4]) <= 120 and (m[1] == "″" or not _ochiq_tirnoq(t, i)):
        return m.end(), _ula(juft(True) + " dyuym", (m[2] or "").lower()), "birlik"
    m = _YULDUZLI.match(t, i)  # 5* mehmonxona
    if m:
        return m.end(), juft() + " yulduzli ", "miqdor"
    m = _KARRALI.match(t, i)  # 10x zoom, 2x tezroq
    if m:
        return m.end(), juft(True) + (" baravar" if m[1] else " karra"), "miqdor"

    if t[i:i + 1] == "+" and not _PLYUS_SON.match(t, i):  # 18+, 100+ mahsulot
        if a.butun not in _YOSH_BELGI and (len(a.butun) > 2 or _PLYUS_SOZ.match(t, i)):
            m = _PLYUS_DAN.match(t, i)  # "1000+ dan ortiq": ikki marta aytilmaydi
            return (m.end(), _ula(juft(), "dan"), "miqdor") if m else (i + 1, _ula(juft(), "dan") + " ortiq", "belgi")
        return i + 1, juft() + " plyus", "belgi"

    if _CHIZIQ_BIRLIK.match(t, i):  # 5-kg, 10-km
        birlik = _birlik(t, i + 1, kasrli)
        if birlik:
            return birlik[0], f"{juft(True)} {birlik[1]}", "birlik"
    if not oxirgi.kasr:
        m = _NCHI.match(t, i)  # 2chi, 2-nchi
        if m:
            return m.end(), ordinal(juft()) + (m[1] or m[2] or ""), "tartib"
        if t.startswith("-b.", i) and not t[i + 3:i + 4].isalnum():
            return i + 3, ordinal(juft()) + " bet" + _nuqta_kerak(t, i + 3), "tartib"
        m = _CHIZIQ_SOZ.match(t, i)
        if m and not _QOSHIMCHA.match(t, i):
            if _ayirma(t, i):  # 5-x=2
                return _dumsiz(t, i, a, b)
            soz = (m[1] or "").lower()
            if soz and _OLCHOVLI.match(soz):
                return i + 1, juft(True) + " ", "miqdor"
            return i + 1, ordinal(juft()) + " ", "tartib"
        m = _OSMA.match(t, i)  # 3-, 7-, 8-sinf; 1- va 2-sinf
        if m:
            return m.end(), ordinal(juft()) + (", " if m[1] else f" {m[2]} "), "tartib"
        m = _HARFLI_UY.match(t, i)
        if m:  # 45a-uy
            return m.end(), f"{ordinal(juft())} {m[1]} ", "tartib"
        m = _TARTIBLI.match(t, i) or _TARTIB_YOPISH.match(t, i)  # 1 - oʻrin, 5sinf
        if not m and not b and 1 <= int(a.butun[:4]) <= 11:
            m = _SINF_HARF.match(t, i)
        if m:
            return m.end(), ordinal(juft()) + " ", "tartib"
    elif t[i:i + 1] == "-" and t[i + 1:i + 2].isalpha() and not _QOSHIMCHA.match(t, i):
        return i + 1, juft(True) + " ", "miqdor"  # 6,7-dyuymli

    joy, qosh = _qoshimcha(t, i)
    if qosh:
        if qosh[:2].lower() == "ta" and oxirgi.kasr == "000":
            oxirgi.minglik()
        return joy, _ula(juft(), qosh), "miqdor"
    return _dumsiz(t, i, a, b)


_MUDDAT = r"(?![a-zʻʼ]*\s+(?:oldin|avval|ilgari|muqaddam|burun|davomida|ichida|mobaynida|yasha|keyin|soʻng|oʻt(?:gan|ib|di|sa)))"
_ASR = re.compile(rf"\s(?=asr{_MUDDAT})", re.IGNORECASE)                 # 21 asr
_ON_YILLIK = re.compile(rf"\s(?=yillar{_MUDDAT})", re.IGNORECASE)        # 90 yillarda
_SONGGI = re.compile(r"\b(?:soʻnggi|oxirgi|keyingi|oʻtgan|yaqin|dastlabki|shu) \Z", re.IGNORECASE)


def _dumsiz(t: str, i: int, a: _Son, b: _Son | None):
    """Sondan keyin birlik ham, qoʻshimcha ham yoʻq."""
    if not a.kasr and not b:
        son, boshi = int(a.butun[:6]), i - len(a.butun)
        if (10 <= son <= 21 and _ASR.match(t, i) or 20 <= son <= 90 and son % 10 == 0 and _ON_YILLIK.match(t, i)) and not (
                _oldida(t, boshi, _SONGGI, 12)):
            return i + 1, ordinal(a.soz()) + " ", "tartib"
    yarim = bool(_YARIM.match(t, i))
    for s in (a, b):  # 10,000 kishi - minglik; 3,125 kg - kasr
        if s and s.ajratgich == "," and not yarim and (s.kasr == "000" or _DONALI.match(t, i)):
            s.minglik()
    return i, f"{a.soz(yarim)}-{b.soz(yarim)}" if b else a.soz(yarim), "miqdor"


_DUM_YOQ = re.compile(r"\s+\d|\s*$|[,.;:!?)]+(?:\s|$)")
_DYUYM = re.compile(rf"\s?([\"”″])(?:-?({_KEL}|lik|li)(?![^\W_])|(?![^\W_]))", re.IGNORECASE)
_YULDUZLI = re.compile(r"\s?[*★]\s*(?=mehmonxona|hotel|otel|xostel)", re.IGNORECASE)
_KARRALI = re.compile(
    r"\s?[xX×](?=\s+(?:(tez|koʻp|kam|arzon|qimmat|kuchli|yaxshi|katta|kichik|ortiq|sekin|unumli)|[^\W\d_]))", re.IGNORECASE)
_SINF_HARF = re.compile(r"\s?(?=[\"«“]?[A-Z][\"»”]?\s+(?i:sinf))")  # 5 "B" sinf, 10A sinf


def _ochiq_tirnoq(t: str, i: int) -> bool:
    """Shu qatorda i dan oldin yopilmagan qoʻshtirnoq bormi (boʻlsa, sondan keyingi belgi - yopuvchi tirnoq)."""
    qator = t[max(0, i - 200):i].rpartition("\n")[2]
    return qator.count('"') % 2 == 1 if t[i:i + 2].strip()[:1] == '"' else qator.count("“") + qator.count("„") > qator.count("”")


_OSMA = re.compile(r"-(?:(\s*,\s*)|\s+(va|yoki|hamda)\s+)(?=\d)")


# ---------------------------------------------------------------- roʻyxat belgisi, № va rim raqamlari
_KEYCAP = re.compile(r"\d{1,3}\u20e3\s*")
_QATOR_BOSHI = re.compile(r"(?:^|\n)[\s\u20e3\d]*$")


def _q_keycap(t: str, i: int):
    m = _KEYCAP.match(t, i)
    if not m:
        return None
    if _QATOR_BOSHI.search(t[max(0, i - 12):i]) and (i <= 12 or "\n" in t[i - 12:i]):
        return m.end(), "", "belgi"  # qator boshidagi 1️⃣ - roʻyxat belgisi, oʻqilmaydi
    return m.end(), num_to_words(int(re.match(r"\d+", m[0])[0])) + " ", "miqdor"


_RIM = re.compile(
    r"([XVI]{1,7}(?:(?: ?[-–—]\s?|\s?,\s?|\s+(?:va|yoki|hamda|bilan)\s+)[XVI]{1,7}){0,6})(?: ?-\s?|\s+)"
    r"(?=(?:asr|bob|bosqich|chora[kg]|kvartal|sinf|jild|kurs|qism|yarmi|fasl|ilova|modda|band|liga|seriya|syezd|spartakiada"
    r"|boʻlim|jahon\s+urushi|guruh|toifa|kategoriya|tur|raund|mavsum|davr|sessiya|chaqiriq|razryad|parda|yarim\s+yillik"
    r"|daraja|oʻrin|qavat|smena|xalqaro|respublika|umumjahon|festival|forum|kongress|qurultoy|konferensiya|chempionat"
    r"|(?:yozgi\s+|qishki\s+)?olimpi)(?!i?zm))", re.IGNORECASE)
_RIM_SINF = re.compile(r"([XVI]{1,4}) ?[-–] ?([\"«“]?[A-Z][\"»”]?)(?=[ -]\s?sinf)", re.IGNORECASE)  # IX-A sinf
_RIM_BOLAK = re.compile(r"( ?[-–—,]\s?|\s+(?:va|yoki|hamda|bilan)\s+)", re.IGNORECASE)
_RIM_SON = re.compile(r"X{0,3}(?:IX|IV|V?I{0,3})")
_RIM_YOLGIZ = re.compile(r"([XVI]{1,7})(?:\s?-?\s?(" + _KEL + r"))?(?![^\W_])")
_HUKMDOR = re.compile(
    r"\b(?:Pyotr|Pyotir|Petr|Nikolay|Aleksandr|Yekaterina|Ekaterina|Ivan|Pavel|Lyudovik|Karl|Genrix|Georg|Jorj"
    r"|Yelizaveta|Elizaveta|Filipp|Fridrix|Vilgelm|Napoleon|Frantsisk|Benedikt|Lev|Charlz|Murod|Mehmed|Mahmud|Boyazid"
    r"|Salim|Sulaymon|Ramzes|Doro|Xusrav|Shopur|Mitridat)\s+$", re.IGNORECASE)


# "7-V sinf", "A, B, V sinflar" - V harf, rim raqami emas
_SINF_RAQAMI = re.compile(r"(?:\d ?-? ?|nchi |(?:^|\W)[A-HJ-UWYZ],? )[\"«“]?\Z")


def _rim_son(rim: str) -> int:
    if not rim or not _RIM_SON.fullmatch(rim):
        return 0
    qiymat = {"I": 1, "V": 5, "X": 10}
    jami = 0
    for i, c in enumerate(rim):
        v = qiymat[c]
        jami += -v if i + 1 < len(rim) and qiymat[rim[i + 1]] > v else v
    return jami


def _q_rim(t: str, i: int):
    if t[i] not in "XVI" or i and (t[i - 1].isalnum() or t[i - 1] == "_"):
        return None
    if t[i + 1:i + 2] not in ("X", "V", "I") and _oldida(t, i, _SINF_RAQAMI, 6):
        return None
    m = _RIM.match(t, i)
    if m:
        qismlar = _RIM_BOLAK.split(m[1])  # toq oʻrinlarda - raqamlar, juftlarida - "va", vergul, chiziqcha
        if all(q.isupper() and _rim_son(q) for q in qismlar[::2]):
            qismlar[::2] = [ordinal(num_to_words(_rim_son(q))) for q in qismlar[::2]]
            qismlar[1::2] = [{"-": "-", "–": "-", "—": "-", ",": ", "}.get(q.strip(), f" {q.strip()} ") for q in qismlar[1::2]]
            return m.end(), "".join(qismlar) + " ", "tartib"
    m = _RIM_SINF.match(t, i)
    if m and _rim_son(m[1]):
        return m.end(), f"{ordinal(num_to_words(_rim_son(m[1])))} {m[2]}", "tartib"
    m = _RIM_YOLGIZ.match(t, i)
    if m and _rim_son(m[1]) and _oldida(t, i, _HUKMDOR):  # Lyudovik XIV
        return m.end(), _ula(ordinal(num_to_words(_rim_son(m[1]))), m[2] or ""), "tartib"
    return None


# ---------------------------------------------------------------- havola, e-pochta, @nom, #teg
_EMAIL = re.compile(r"([A-Za-z0-9_.+\-]{1,64})@([A-Za-z0-9\-]{1,63}(?:\.[A-Za-z0-9\-]{1,63}){1,5})")
_DOMEN_OXIRI = ("uz|com|ru|org|net|io|ai|me|app|info|tv|kz|tj|dev|shop|store|online|site|edu|gov|biz|co|uk|de|tr|cn|us|eu"
                "|xyz|club|link|be|su|ly|gl|gg|cc|fm|kg|tm|by|ua|fr|news|media|academy|agency|studio|bank")
_HAVOLA = re.compile(
    rf"(?:(https?://)(?:[^\s/@]{{1,64}}@)?|(?=[A-Za-z0-9]))((?:[A-Za-z0-9\-]{{1,63}}\.){{1,5}}(?(1)[A-Za-z]{{2,24}}|(?:{_DOMEN_OXIRI})))"
    r"(?![A-Za-z0-9\-])(?::\d{2,5}(?=/))?(/[^\s<>«»“”\"]*)?")
_HAVOLA_BOSHQA = re.compile(r"https?://([^\s<>«»“”\"]*)")
_IJTIMOIY = {"t.me", "instagram.com", "facebook.com", "tiktok.com", "youtube.com"}
_NOM_QISMI = re.compile(r"\d+|[^\W\d_²³¼-¾⅐-⅞]+")
_NOM = re.compile(r"@([A-Za-z0-9_.]{1,64})")
_TEG = re.compile(r"#([^\W²³¼-¾⅐-⅞]{1,100})")
_TUYA = re.compile(r"(?<=[a-zʻʼ])(?=[A-Z])")  # YangiYil -> Yangi|Yil


def _nom_soz(nom: str) -> str:
    """Kanal, teg yoki domen nomi: uz_shop24 -> uz shop yigirma toʻrt."""
    return " ".join(_butun_soz(q) if q.isdecimal() else q for q in _NOM_QISMI.findall(nom))


def _domen_soz(domen: str) -> str:
    domen = re.sub(r"^www\.", "", domen, flags=re.IGNORECASE)
    return " nuqta ".join("-".join(_nom_soz(x) for x in q.split("-") if x) for q in domen.split(".") if q)


def _q_havola(t: str, i: int):
    if i and (t[i - 1].isalnum() or t[i - 1] in "_@"):
        return None
    m = _EMAIL.match(t, i)
    if m:
        nom = " nuqta ".join(_nom_soz(q) for q in m[1].split(".") if _nom_soz(q))
        return m.end(), f"{nom} et {_domen_soz(m[2].rstrip('-'))}", "havola"
    m = _HAVOLA.match(t, i)
    if not m:
        m = _HAVOLA_BOSHQA.match(t, i)
        return (m.end(), _nom_soz(m[1][:60]), "havola") if m else None
    soz, yol, joy = _domen_soz(m[2]), m[3] or "", m.end()
    if yol:  # yoʻl oʻqilmaydi, faqat ijtimoiy tarmoqdagi bitta nom oʻqiladi
        toza = yol.rstrip(".,;:!?)\"'")
        joy -= len(yol) - len(toza)
        n = re.fullmatch(r"/@?([A-Za-z0-9_.]{2,40})/?", toza)
        if n and re.sub(r"^www\.", "", m[2].lower()) in _IJTIMOIY:
            soz += " slesh " + _nom_soz(n[1])
    return joy, soz, "havola"


def _q_nom(t: str, i: int):
    """@kanal va #teg"""
    m = _NOM.match(t, i)
    if m and _nom_soz(m[1]) and not (i and t[i - 1].isalnum()):
        nom = m[1].rstrip(".")
        return i + 1 + len(nom), "et " + _nom_soz(nom), "havola"
    m = _TEG.match(t, i)
    if not m or not _nom_soz(m[1]):
        return None
    if m[1].isdecimal():
        return m.end(), "raqam " + _butun_soz(m[1]), "belgi"
    sozlar = " ".join(_TUYA.split(m[1])).replace("_", " ").split()
    sozlar = [s if k == 0 or s.isupper() else s[0].lower() + s[1:] for k, s in enumerate(sozlar)]
    return m.end(), _nom_soz(" ".join(sozlar)), "havola"


# ---------------------------------------------------------------- qisqartmalar
_NOMDAN_KEYIN = re.compile(r"(?:^|[^\w])[A-Z][^\W\d_]*(?:-[^\W\d_]+)? +\Z")
# BOSH HARFLARDA: "TOSHKENT SH., CHILONZOR T." - manzil, "KARIMOV SH." - ismning bosh harfi
_SHAHAR_BOSH = re.compile(
    r"\b(?:TOSHKENT|SAMARQAND|BUXORO|ANDIJON|NAMANGAN|FARGʻONA|QOʻQON|MARGʻILON|QARSHI|SHAHRISABZ|TERMIZ|DENOV|NAVOIY|ZARAFSHON"
    r"|URGANCH|XIVA|NUKUS|JIZZAX|GULISTON|YANGIYER|SHIRIN|CHIRCHIQ|ANGREN|OLMALIQ|OHANGARON|BEKOBOD|YANGIYOʻL|NURAFSHON|XONOBOD"
    r"|ASAKA|QUVASOY|KATTAQOʻRGʻON|KOGON|MOSKVA|OLMAOTA|DUSHANBE|BISHKEK)\s+$")
_TUMAN_BOSH = re.compile(r"(?:\bS[Hh]\.|\bVIL\.|\bSHAHRI|\bVILOYATI)\s*,\s*[A-Z][A-Zʻʼ]{3,}\s+$", re.IGNORECASE)
_VA_OLDIN = re.compile(r"\bva\s+$", re.IGNORECASE)
_TIRNOQ_OLDIN = re.compile(r"(?:[\"»”“'’]|(?:^|\W)[A-Z][^\W\d_]*) +\Z")
_JAMIYAT = {"mchj": "masʼuliyati cheklangan jamiyat", "aj": "aksiyadorlik jamiyat"}
_QISQA = [  # (yozilishi, oʻqilishi, oldidagi shart)
    (re.compile(r"h\.\s?k\.?(lar)?", re.IGNORECASE), "hokazo", None),
    (re.compile(r"sh\.\s?k\.?", re.IGNORECASE), "shu kabilar", None),
    (re.compile(r"sh\.\s?j\.?", re.IGNORECASE), "shu jumladan", None),
    (re.compile(r"b(?:oshq)?\.(?:lar)?", re.IGNORECASE), "boshqalar", _VA_OLDIN),
    (re.compile(r"sh(?:ah)?\."), "shahri", _NOMDAN_KEYIN),
    (re.compile(r"t(?:um)?\.(?![^\W\d_]\.)"), "tumani", _NOMDAN_KEYIN),
    (re.compile(r"S[Hh](?:AH)?\.(?=\s*(?:[,\d]|$))"), "shahri", _SHAHAR_BOSH),
    (re.compile(r"T(?:UM)?\.(?=\s*(?:[,\d]|$))"), "tumani", _TUMAN_BOSH),
    (re.compile(r"vil\.", re.IGNORECASE), "viloyati", None),
    (re.compile(r"koʻch\.", re.IGNORECASE), "koʻchasi", None),
    (re.compile(r"kv\.?(?=\s?\d)", re.IGNORECASE), "kvartira", None),
    (re.compile(r"prof\.", re.IGNORECASE), "professor", None),
    (re.compile(r"dot?s\.", re.IGNORECASE), "dotsent", None),  # доц.
    (re.compile(r"akad\.", re.IGNORECASE), "akademik", None),
    (re.compile(r"mob\.(?=\s*(?::|tel|[+(]?\d))", re.IGNORECASE), "mobil", None),
    (re.compile(r"mil\.\s?avv\.", re.IGNORECASE), "miloddan avvalgi", None),
    (re.compile(r"er\.\s?avv\.", re.IGNORECASE), "eramizdan avvalgi", None),
    (re.compile(r"mln(?![^\W\d])\.?", re.IGNORECASE), "million", None),
    (re.compile(r"mlrd(?![^\W\d])\.?", re.IGNORECASE), "milliard", None),
    (re.compile(r"trln(?![^\W\d])\.?", re.IGNORECASE), "trillion", None),
]
_QISQA_HARF = {c: [q for q in _QISQA if q[0].pattern[0].lower() == c] for c in "hsbtvkpdame"}  # tez topish uchun
_MANZIL = {"shahri", "tumani", "viloyati", "koʻchasi"}
_OTDAN_OLDIN = {"professor", "dotsent", "akademik", "kvartira", "miloddan avvalgi", "eramizdan avvalgi",
                "shu jumladan", "mobil"}
_OZR = re.compile(r"[Oo]ʻ[Zz]R(?=[^\w]|$|\d|" + _KEL + ")")
_MCHJ = re.compile(r"((?i:mchj)|AJ)(?:\s?-?\s?(" + _KEL + r"))?(?![^\W\d_])")
_TIRNOQ_KEYIN = re.compile(r"\s+[\"«“]")
_TEL_SOZ = re.compile(r"tel(?:\.(?=\s*:)|\.(?=\s*[+(]?\d)|(?=\s*:|\s+[+(]?\d{2}))", re.IGNORECASE)
_KG_SOZ = re.compile(r"(kg|km|sm|mm|ml|mg)(?:(?:\s?-?\s?|\.)(" + _KEL + r"|lik|li))?(?![^\W\d_])")
_SON_SOZ_OLDIN = re.compile(
    r"(?:\d\s?|\b(?:" + "|".join(ONES[1:] + TENS[1:]) + r"|nol|yuz|ming|million|milliard|mln\.?|mlrd\.?|yarim|necha|har)\s)\Z")


_KEYIN_SON = re.compile(r"\s{1,3}\d")
_KEYIN_BOSH = re.compile(r" {1,5}[A-Z0-9«\"“]")


def _bosh_harf(soz: str, namuna: str) -> str:
    return soz[0].upper() + soz[1:] if namuna[:1].isupper() else soz


def _q_qisqartma(t: str, i: int):
    if i and (t[i - 1].isalpha() or t[i - 1] in "_."):
        return None
    c = t[i].lower()
    if c == "o" and _OZR.match(t, i):
        joy, qosh = _kelishik(t, _OZR.match(t, i).end())
        return joy, _ula("Oʻzbekiston Respublikasi", qosh), "qisqartma"
    if c == "x" and t[i - 1:i] == " " and _KEYIN_SON.match(t, i + 1):
        return i + 1, ",", "belgi"  # 12 oy x 250 000 soʻm
    if c not in "hsbtvkpdame":
        return None
    m = _MCHJ.match(t, i)
    nomli = m and (_oldida(t, i, _TIRNOQ_OLDIN) or _TIRNOQ_KEYIN.match(t, m.end()))
    if m and (nomli or m[1] != "AJ"):  # "Baraka" MChJ, "Hamkorbank" AJ
        soz = _JAMIYAT[m[1].lower()] + ("i" if nomli or m[2] else "")
        return m.end(), _bosh_harf(_ula(soz, m[2] or ""), "" if i else "M"), "qisqartma"
    m = _TEL_SOZ.match(t, i)
    if m:
        return m.end(), _bosh_harf("telefon", t[i]), "qisqartma"
    m = _KG_SOZ.match(t, i)
    if m and _oldida(t, i, _SON_SOZ_OLDIN):
        return m.end(), _ula(_BIRLIKLAR[m[1]], m[2] or ""), "birlik"
    for naqsh, soz, shart in _QISQA_HARF[c]:
        m = naqsh.match(t, i)
        if not m or shart and not _oldida(t, i, shart):
            continue
        if m[0][-1].isalpha() and t[m.end():m.end() + 1].isalpha():
            continue  # "h.kim" - qisqartma emas
        joy, qosh = m.end(), ""
        if m.lastindex:
            qosh = m[1]
        else:
            joy, qosh = _kelishik(t, joy)
        soz = _ula(soz, qosh)
        if m[0][-1] == "." and not qosh:
            keyin = _KEYIN_BOSH.match(t, joy)
            if keyin:  # manzilda vergul, gap oxirida nuqta
                soz += "," if soz in _MANZIL else "" if soz in _OTDAN_OLDIN else "."
        return joy, _bosh_harf(soz, t[i]) if soz not in _MANZIL else soz, "qisqartma"
    return None


# Mahsulot nomidan keyingi versiya: "USB 3.0", "iOS 18.2" - kasr emas
_VERSIYA_OLDIN = re.compile(
    r"\b(?:GPT|ChatGPT|Gemini|Claude|iOS|iPadOS|macOS|Android|Windows|HyperOS|One UI|Python|USB|Bluetooth|HDMI|PCIe"
    r"|versiya|versiyasi|v)[ \-]?\Z", re.IGNORECASE)
_VERSIYA = re.compile(r"(\d{1,3})\.(\d{1,3})(?![\d.,]{0,3}\d)")
_HARF_CHIZIQ = re.compile(r"[^\W\d_]-\Z")


def _q_versiya(t: str, i: int):
    m = _VERSIYA.match(t, i)
    if m and (_oldida(t, i, _VERSIYA_OLDIN) or _oldida(t, i, _HARF_CHIZIQ, 3)):
        joy, qosh = _kelishik(t, m.end())
        return joy, _ula(f"{_butun_soz(m[1])} nuqta {_butun_soz(m[2])}", qosh), "miqdor"
    return None


# ---------------------------------------------------------------- belgilar
_KULGICH = re.compile(r"[:;]['’]?-?[()DP]+(?!\w)")
_MINUS_FOIZ = re.compile(r"[-–] ?\d+(?:[.,]\d+)?(?: ?[-–]\s?\d+(?:[.,]\d+)?)?\s?%")
_ISSIQ = re.compile(r"[+\-–—] ?\d{1,3}(?:[.,]\d)?(?: ?[-–…]\s?[+-]?\d{1,3})?\s?°")
_RAQAMLI_JOY = re.compile(
    r"№\s?(\d{1,6})(?:-(?=[^\W\d_])| ?-? ?(?=(?:maktab|uy\b|xona|bogʻcha|doʻkon|litsey|poliklinika|shifoxona|avtobus"
    r"|marshrut|qaror|farmon|filial|sinf|kabinet|bolalar|umumtaʼlim|korpus|terminal|boʻlim|auditoriya)))", re.IGNORECASE)
_FOIZ_OLDIN = re.compile(r"%(\d{1,3})(?:[.,](\d{1,3}))?(?![\d%]|[.,]\d)")
_USSD = re.compile(r"\*(\d{1,6}(?:\*\d{1,20}){0,5})#")
_MANFIY_SOZ = re.compile(  # "Balans -5000", "va -5 kg": minus, "Olma -5000" - ajratgich
    r"(?:\b(?:va|yoki|hamda|dan)|balans|qoldiq|qoldigʻi|hisob|saldo|foyda|zarar|farq|oʻzgarish|qarz|kurs)\w{0,8}\s*$", re.IGNORECASE)
_SOZDAN_KEYIN = re.compile(r"(?:[^\W\d_]|[)»”\"]) \Z")
_SONLI_BIRLIK = re.compile(r"\d ?[a-zʻ]{1,8}\Z")
_OZGARUVCHI = "[a-dknp-rx-z]"  # formuladagi harflar; m, l, g, s, h - birlik boʻlishi mumkin
_AYIRMA_CHAP = re.compile(rf"(?:(?<![^\W\d_]){_OZGARUVCHI}{{1,2}}[²³]?|\d[²³]?|\)[²³]?) ?\Z")
_AYIRMA_ONG = re.compile(
    rf" ?(?:\d{{1,9}}(?:[.,]\d{{1,4}})?(?:{_OZGARUVCHI}{{1,2}})?[²³]?|{_OZGARUVCHI}{{1,2}}[²³]?|[(√])(?![^\W\d_]|[%$€₽°])")
_TENG_CHAP = re.compile(rf"=(?:[ \d+\-–*/×:().,=²³√]|{_OZGARUVCHI}){{0,40}}\Z")
_TENG_ONG = re.compile(rf"(?:[ \d+\-–*/×:().,²³√]|{_OZGARUVCHI}){{0,40}}=")
_VA_YAQIN = re.compile(r"(?:^|\W)va ?\Z")
_IZOH = re.compile(r"(?:\[\d{1,3}\])+")
_STRELKA = frozenset("→⇒➡⟶⮕➜➔►▶")


def _gapda(t: str, i: int, j: int, naqsh: re.Pattern) -> bool:
    """Shu qatorda, yaqin atrofda naqsh bormi."""
    return bool(naqsh.search(t[max(0, i - 25):i].rpartition("\n")[2]) or naqsh.search(t[j:j + 25].partition("\n")[0]))


def _ayirma(t: str, i: int) -> bool:
    """i dagi chiziqcha formuladagi ayirish belgisimi: "x² - 5x + 6 = 0"."""
    chap = t[max(0, i - 42):i]
    return bool(_AYIRMA_CHAP.search(chap[-5:]) and _AYIRMA_ONG.match(t, i + 1) and (
        _TENG_CHAP.search(chap) or _TENG_ONG.match(t, i + 1)))


_YALANG_KV = re.compile(rf"(km|sm|mm|dm|m)(²|³|2(?=\s+(?:narx|uchun|ga\b|baho)))(?:\s?-?({_KEL})(?![^\W_]))?")


def _q_yalang_kv(t: str, i: int):
    """Oldida soni yoʻq birlik: "m² narxi 1 200 $"."""
    m = _YALANG_KV.match(t, i)
    if not m or m[1] not in _BIRLIK_KV or i and (t[i - 1].isalnum() or t[i - 1] in "/²³"):
        return None
    return m.end(), _ula(f"{'kub' if m[2] == '³' else 'kvadrat'} {_BIRLIK_KV[m[1]]}", m[3] or ""), "birlik"


def _q_belgi(t: str, i: int):
    c, oldin, keyin = t[i], t[i - 1:i] if i else "", t[i + 1:i + 2]
    keyingi = t[i + 1:i + 4].lstrip(" ")[:1]  # boʻshliqdan keyingi belgi
    if c == "(":
        if t.startswith("(24/7)", i) and t[:i].strip():
            return i + 6, ", kecha-yu kunduz", "vaqt"
        return _q_telefon(t, i) if keyin.isdecimal() or keyin == "+" else None
    if c == "[":
        m = _IZOH.match(t, i)  # Vikipediyadagi [1] - izoh raqami
        return (m.end(), "", "belgi") if m and oldin and not oldin.isspace() else None
    if c in _AP and oldin.isdecimal() and keyin.isdecimal():
        return i + 1, " ", "belgi"  # 5'10
    if c in ":;":
        m = _KULGICH.match(t, i)
        if m and not oldin.isdecimal() and "(" not in t[max(0, i - 60):i].rpartition(")")[2]:
            return m.end(), "", "belgi"
        return None
    if c == "+":
        r = _q_telefon(t, i) if keyin.isdecimal() else None
        if r:
            return r
        if keyingi.isdecimal() and not oldin.isdecimal() and _ISSIQ.match(t, i):
            return i + 1, "", "belgi"  # +25°C
        if oldin.isalnum() or oldin == "+" or keyingi.isalnum() or t.strip() == "+":
            return i + 1, " plyus ", "belgi"
        return i + 1, "", "belgi"
    if c in "-–—":
        if c == "-" and keyin == ">":
            return i + 2, " — ", "belgi"
        if oldin in ("%", "°") and keyin.isalpha():
            return i + 1, " ", "belgi"  # 50%-chegirma
        if c != "—" and _ayirma(t, i):
            return i + 1, " minus ", "belgi"
        if keyin == c:
            j = i + 2
            while t[j:j + 1] == c:
                j += 1
            return j, "", "belgi"  # ----- chiziq
        if not (keyin.isdecimal() or keyin in _BELGI_PUL and t[i + 2:i + 3].isdecimal()):
            return None
        if oldin.isalpha():
            if c != "-" or _SONLI_BIRLIK.search(t[max(0, i - 12):i]):
                return None  # 5 kg-10 kg
            return i + 1, " ", "belgi"  # COVID-19, AI-92
        if oldin.isdecimal() or oldin and not oldin.isspace() and oldin not in "([«\"“,;:.…=~≈":
            return None
        m = _MINUS_FOIZ.match(t, i)
        if m and _gapda(t, i, m.end(), _CHEGIRMA):
            return i + 1, "", "belgi"  # "-20% chegirma": minus oʻqilmaydi
        if oldin == " " and _SOZDAN_KEYIN.search(t[max(0, i - 2):i]) and not _oldida(t, i, _MANFIY_SOZ):
            _, soz, tur = _q_miqdor(t, i + 1) if keyin.isdecimal() else (0, "", "pul")
            if tur in ("pul", "daraja") or tur == "birlik" and "daraja" not in soz or _SON.match(t, i + 1)[0][1:4].count(" "):
                return i + 1, c + " ", "belgi"  # "Olma -15 000 soʻm": ajratgich, minus emas
        if c != "—" or _ISSIQ.match(t, i):
            return i + 1, "minus ", "belgi"
        return None
    if c in _BELGI_PUL:
        j = i + 1 + (keyin == " ")
        if t[j:j + 1].isdecimal():
            return _q_miqdor(t, j, c)
        joy, qosh = _kelishik(t, i + 1)
        return joy, " " + _ula(_PULLAR[_BELGI_PUL[c]][1], qosh) + " ", "pul"
    if c == "%":
        m = _FOIZ_OLDIN.match(t, i)
        if m and not oldin.isalnum():  # %50
            joy, qosh = _kelishik(t, m.end())
            return joy, _ula(f"{_son_soz(m[1], m[2] or '', True)} foiz", qosh), "foiz"
        joy, qosh = _kelishik(t, i + 1)
        return joy, " " + _ula("foiz", qosh), "foiz"
    if c == "№":
        m = _RAQAMLI_JOY.match(t, i)
        if m:
            return m.end(), ordinal(num_to_words(int(m[1]))) + " ", "tartib"
        return i + 1, "raqam ", "belgi"
    if c in "@#":
        r = _q_nom(t, i)
        return r or (i + 1, " et " if c == "@" and keyingi.isalnum() else "", "belgi")
    if c == "=":
        if keyin == ">":
            return i + 2, " — ", "belgi"
        ishorali = keyingi and keyingi in "-+" and t[i + 1:i + 5].lstrip(" ")[1:2].isdecimal()  # x = -5
        return i + 1, " teng " if (keyingi.isalnum() or ishorali) and oldin and oldin != "=" else "", "belgi"
    if c in "~≈∼":
        return i + 1, "taxminan " if keyingi.isdecimal() else "", "belgi"
    if c == "&":
        if oldin.isalpha() and keyin.isalpha():
            return None  # H&M
        return i + 1, " va " if keyingi.isalnum() else "", "belgi"
    if c == "/":
        if not (keyingi.isalnum() or keyingi in _BELGI_PUL and keyingi) or not oldin:
            return i + 1, "", "belgi"
        if _VA_YAQIN.search(t[max(0, i - 4):i]) or t[i + 1:i + 5].lower() == "yoki":
            return i + 1, " ", "belgi"
        return i + 1 + (keyin == " "), ", ", "belgi"
    if c == "|":
        return i + 1, ", " if keyingi.isalnum() and i else "", "belgi"
    if c in "²³":
        return i + 1, (" kvadrat" if c == "²" else " kub") if oldin.isalnum() or oldin == ")" else "", "belgi"
    if c == "*":
        m = _USSD.match(t, i)
        if m:  # *100#
            joy, qosh = _kelishik(t, m.end())
            soz = " yulduzcha ".join(_butun_soz(q) for q in m[1].split("*"))
            return joy, _ula(f"yulduzcha {soz} panjara", qosh), "kod"
        return i + 1, "", "belgi"
    if c == "÷":
        return i + 1, " boʻlingan " if keyingi.isdecimal() else "", "belgi"
    if c in "√∞":
        return i + 1, "ildiz ostida " if c == "√" else " cheksizlik ", "belgi"
    if c in "≥≤" and keyingi.isdecimal():
        return i + 1, "kamida " if c == "≥" else "koʻpi bilan ", "belgi"
    if c in "<>" and (keyin.isdecimal() or keyin == " " and keyingi.isdecimal() and t[:i].rpartition("\n")[2].strip()) and not (
            oldin.isalnum() or oldin and oldin in "<>-=/"):
        joy, soz, tur = _q_miqdor(t, i + 1 + (keyin == " "))  # >50%, <18, "narxi < 100 ming" (qator boshidagi "> " - iqtibos)
        if tur == "tartib":
            m = _SON.match(t, i + 1 + (keyin == " "))
            joy, soz = m.end(), _Son(m).soz()
        if t[joy:joy + 1] not in ("<", ">"):
            return joy, f"{_ula(soz, 'dan')} {'ortiq' if c == '>' else 'kam'}", "belgi"
    if c == "^" and keyin in ("2", "3") and oldin.isalpha() and not t[i + 2:i + 3].isalnum():
        return i + 2, " kvadrat" if keyin == "2" else " kub", "belgi"
    if c == "§":
        return i + 1, "paragraf ", "belgi"
    if c == "±":
        return i + 1, "plyus-minus ", "belgi"
    if c in _STRELKA:
        boshida = t[max(0, i - 4):i].rstrip(" ")[-1:] in ("", *"\n([«“\".,;:!?")
        return i + 1, " — " if keyingi.isalnum() and not boshida else "", "belgi"
    if c in "•·●▪◦‣⁃" and re.search(r"[^\W_][)»”\"]? $", t[max(0, i - 3):i]) and re.match(r" [^\W_]", t[i + 1:i + 3]):
        return i + 1, ", ", "belgi"                                      # Osh • Somsa • Manti
    if c in "_^`<>{}\\•·●▪◦‣⁃\u20e3":
        return i + 1, "", "belgi"
    if ord(c) > 0x7F and unicodedata.category(c) in ("So", "Sk", "Sm", "Sc"):
        return i + 1, "", "belgi"  # emoji va bezaklar
    return None


# ---------------------------------------------------------------- ruscha gaplar
# Aniq ruscha gap kirillda qoladi (dvigatel uni ruscha oʻqiydi), undagi raqamlar ruscha soʻz bilan yoziladi.
_RUS_BIR = "ноль один два три четыре пять шесть семь восемь девять десять одиннадцать двенадцать тринадцать " \
           "четырнадцать пятнадцать шестнадцать семнадцать восемнадцать девятнадцать".split()
_RUS_BIR_R = "нуля одного двух трёх четырёх пяти шести семи восьми девяти десяти одиннадцати двенадцати тринадцати " \
             "четырнадцати пятнадцати шестнадцати семнадцати восемнадцати девятнадцати".split()
_RUS_ON = "- - двадцать тридцать сорок пятьдесят шестьдесят семьдесят восемьдесят девяносто".split()
_RUS_ON_R = "- - двадцати тридцати сорока пятидесяти шестидесяти семидесяти восьмидесяти девяноста".split()
_RUS_YUZ = "- сто двести триста четыреста пятьсот шестьсот семьсот восемьсот девятьсот".split()
_RUS_YUZ_R = "- ста двухсот трёхсот четырёхсот пятисот шестисот семисот восьмисот девятисот".split()
_RUS_TARTIB = "- перв втор трет четвёрт пят шест седьм восьм девят десят одиннадцат двенадцат тринадцат " \
              "четырнадцат пятнадцат шестнадцат семнадцат восемнадцат девятнадцат".split()
_RUS_TARTIB_ON = "- - двадцат тридцат сороков пятидесят шестидесят семидесят восьмидесят девяност".split()
_RUS_OYLAR = "- января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split()

# Oʻzbekchada ham bor soʻzlar (она, от, из, без, тут, мой, марта, у, а) ataylab roʻyxatga kiritilmagan.
_RUS_KUCHLI = frozenset(
    "и в для что это как или но кто чем при есть был была было были будет будут если чтобы уже ещё еще его её ее их где"
    " когда можно нужно сейчас сегодня завтра вчера здесь этот эта который которая которые также очень более менее под"
    " через после перед около цена цены рублей рубля год года году лет месяц месяца месяцев день дня дней часов часа"
    " января февраля апреля июня июля августа сентября октября ноября декабря процентов процента штук человек"
    " добро пожаловать спасибо привет здравствуйте пожалуйста новый новая новое новые купить куплю продам заказать"
    " живёт живет живём работает работаем звоните наш наша наше наши ваш ваша ваше ваши все всё всем всех только"
    " мы вы они он не за к с со меня мне тебя тебе себя вас вам него неё ней них зовут ждём ждем квартир продажа утро ночь"
    " друзья одежда одежды обувь обуви цветы цветов цветами двери отдых подарок подарки подарков праздник праздника"
    " праздников праздники круглосуточно недорого срочно очень вкусно быстро дёшево дешево город города городе игрушки"
    " игрушек зубов детей дети людей домой дома стоит стоимость адресу ремонта сумок лучше".split())
_RUS_KUCHSIZ = frozenset(
    "я на по до те тот там так оно моя мои мая доставка скидка скидки скидку товары заказ заказа бесплатно время"
    " работа работы".split())
# oʻzbekcha soʻzda uchramaydigan oxirlar: "детская", "лучшие", "качества", "приглашаем", "ставьте", "красоты"
_RUS_OXIRI_ANIQ = re.compile(
    r"(?:ая|яя|ое|ее|ые|ие|ого|его|ому|ему|[ую]ю|ы[йхм]|ыми|ск(?:ий|их|им|ой)|цк(?:ий|их|ой)|ств[аоуе]|ством|ость|ений"
    r"|[её]шь|ишь|[иеёйь]те|тесь|л(?:ся|ась|ись|ось)|[аяуе]ют|[аяуе]ем|ции|ций|ы)$")
_RUS_OXIRI = re.compile(r"(?:ть|ник(?:ов|ам))$")
_RUS_SON = re.compile(r"\d-(?:й(?=\s+[а-яё])|х|я|е|го|му|ти|ый|ой|ий|ая|ое|ые|ого|ому|ую|(?:лет|комнатн|этажн|местн|дневн|часов)\w*)(?!\w)",
                      re.IGNORECASE)
_RUS_EMAS = re.compile(r"музык|выстав|крылов|цыган|рыцар|борщ")  # oʻzbekcha matnda ham uchraydi
# son soʻzlari: "25-летие" ruscha soʻzga aylangach ham gap ruscha ekani bilinib tursin
_RUS_SONLAR = frozenset(w for w in _RUS_BIR + _RUS_BIR_R + _RUS_ON + _RUS_ON_R + _RUS_YUZ + _RUS_YUZ_R if len(w) > 2
                        and w not in ("сто", "ста")) | {"одна", "одной", "две", "тысяча", "тысячи", "тысяч"}
_RUS_SONLI = re.compile(
    r"(?:" + "|".join(sorted((w for w in _RUS_TARTIB[1:] + _RUS_TARTIB_ON[2:]), key=len, reverse=True))
    + r")(?:ый|ой|ий|ая|ья|ое|ье|ого|ьего|ому|ьему|ом|ьем|ую|ью|ые|ьи|ых|ьих|ыми)$"
    r"|(?:одно|двух|тр[её]х|четыр[её]х|\w{1,20}ти|\w{0,20}ми|сорока|девяносто|сто)(?:комнатн|этажн|местн|дневн|часов|лет)")
_RUS_MANZIL = re.compile(r"(?<!\w)(?:ул|просп|пер)\.|(?<![\w\d])г\. ?[А-Я]")
_UZB_SOZ = frozenset(
    "ва билан учун бу шу бир эмас эди бор керак мумкин лекин аммо ёки сиз биз мен сен улар йил кун куни эса энг янги"
    " бепул нарх нархи чегирма салом рахмат икки уч беш олти етти саккиз минг юз сўм ойи иш вақт дона та бугун эртага"
    " кеча нима ким барча жуда яна бола болалар ота ака опа ука катта кичик яхши ёмон тез арзон олинг беринг келинг"
    " юборинг ёзинг китоб мактаб дарс пул савдо бозор дунё давлат нон сув уй сотилади ассалому алайкум".split())
_UZB_OXIRI = re.compile(
    r"(?:лар|лари|ларда|ларни|ларга|лардан|нинг|дан|гача|миз|сиз|нгиз|ади|яди|ган|диган|лик|даги|инг|япти|аман|айман|сида|сига"
    r"|сини)$")
_KIR_SOZ = re.compile(r"[Ѐ-ԯ]+")
_KEYIN_SOZ = re.compile(r"\s+[\w«\"“(]")
# gap chegarasi: "г." yoki "ул." kabi qisqartma nuqtasi gapni tugatmaydi
_GAP_OXIRI = re.compile(r"(?:(?<=[^\W\d_]{3})|(?<=[\d)»”\"%]))\.\s+|(?:[!?…]|\.{2,3})+\s+|\s*\n\s*")


def _rus_ball(gap: str) -> int:
    """Gap qanchalik ruscha: 2 va undan katta - aniq ruscha, manfiy - oʻzbekcha."""
    if re.search(r"[ўқғҳЎҚҒҲ]", gap):
        return -9
    ball = (2 if _RUS_SON.search(gap) else 0) + min(2, len(_RUS_MANZIL.findall(gap)))
    korilgan, bosh_harf = set(), gap == gap.upper()
    for m in _KIR_SOZ.finditer(gap):
        soz, boshi = m[0].lower(), m.start()
        if soz in korilgan or m[0] == "ИХ" and not bosh_harf:
            continue  # takror soʻz; "ИХ аср", "ИХ-А синф" - rim raqami
        if len(soz) == 1 and (not _KEYIN_SOZ.match(gap, m.end()) or boshi and (gap[boshi - 1].strip() or m[0] != soz)):
            continue  # "км/с", "а)", "30 с", "7 В синф" - soʻz emas
        korilgan.add(soz)
        ism = m[0][0].isupper() and m[0] != m[0].upper() and boshi and not gap[:boshi].isspace()   # gap ichidagi ism: "Достоевский"
        if soz in _RUS_KUCHLI or soz in _RUS_SONLAR or soz.endswith(("тся", "ться")) or _RUS_SONLI.match(soz) or (
                len(soz) > 4 and not ism and not _RUS_EMAS.match(soz) and _RUS_OXIRI_ANIQ.search(soz)):
            ball += 2
        elif soz in _UZB_SOZ:
            ball -= 2
        elif soz in _RUS_KUCHSIZ or not _RUS_EMAS.match(soz) and (
                "щ" in soz or "ы" in soz and (m[0] == soz or not m.start()) or len(soz) > 4 and _RUS_OXIRI.search(soz)):
            ball += 1
        elif len(soz) > 4 and _UZB_OXIRI.search(soz):
            ball -= 1
    return ball


def _gaplar(text: str) -> list[tuple[str, bool]]:
    """Matnni gaplarga boʻlib, har biri ruschami - belgilaydi."""
    gaplar, joy = [], 0
    for m in _GAP_OXIRI.finditer(text):
        gaplar.append(text[joy:m.end()])
        joy = m.end()
    if joy < len(text):
        gaplar.append(text[joy:])
    ballar = [_rus_ball(g) if _KIRILL.search(g) else None for g in gaplar]
    ruscha = [b is not None and b >= 2 for b in ballar]
    for i, g in enumerate(gaplar):  # ikkilanilgan gap ruscha qoʻshnisiga ergashadi: "Магазин открыт."
        if ballar[i] == 1:
            ruscha[i] = bool(i and ruscha[i - 1] or i + 1 < len(gaplar) and (ballar[i + 1] or 0) >= 2)
        elif ballar[i] is None and i and ruscha[i - 1]:  # "Звоните!" dan keyingi raqamlar
            ruscha[i] = not any(c.isalpha() for c in g)
    return list(zip(gaplar, ruscha))


def _rus_shakl(n: int, bir: str, ikki: str, besh: str, rod: bool = False) -> str:
    """1 процент, 2 процента, 5 процентов"""
    oxiri = n % 100 if n % 100 < 20 else n % 10
    if rod:
        return ikki if oxiri == 1 else besh
    return bir if oxiri == 1 else ikki if 2 <= oxiri <= 4 else besh


def _rus_son(n: int, rod: bool = False, ayol: bool = False) -> str:
    """Butun son ruscha; rod - qaratqich kelishigi (до пяти), ayol - ayol jinsi (одна, две)."""
    if n >= 10**15:
        return " ".join(_RUS_BIR[int(c)] for c in str(n))
    if n == 0:
        return "нуля" if rod else "ноль"
    qismlar = []
    for qiymat, shakl in ((10**12, ("триллион", "триллиона", "триллионов")), (10**9, ("миллиард", "миллиарда", "миллиардов")),
                          (10**6, ("миллион", "миллиона", "миллионов")), (1000, ("тысяча", "тысячи", "тысяч"))):
        if n >= qiymat:
            q, n = divmod(n, qiymat)
            if q > 1 or qiymat > 1000:
                qismlar.append(_rus_son(q, rod, qiymat == 1000))
            qismlar.append(_rus_shakl(q, *shakl, rod))
    if n >= 100:
        qismlar.append((_RUS_YUZ_R if rod else _RUS_YUZ)[n // 100])
        n %= 100
    if n >= 20:
        qismlar.append((_RUS_ON_R if rod else _RUS_ON)[n // 10])
        n %= 10
    if n:
        ayolcha = {1: "одной" if rod else "одна", 2: "двух" if rod else "две"}
        qismlar.append(ayolcha[n] if ayol and n < 3 else (_RUS_BIR_R if rod else _RUS_BIR)[n])
    return " ".join(qismlar)


def _rus_tartib(n: int, oxir: str) -> str:
    """Ruscha tartib son; oxir - й, го, м, му, я, е, ю, х, ми."""
    if not 0 < n < 10**6 or n % 1000 == 0 and n != 1000 and n != 2000:
        return _rus_son(n)
    qoldiq = n % 100 if n % 100 < 20 else n % 10
    boshi, ozak = n - qoldiq, ""
    if qoldiq:
        ozak = _RUS_TARTIB[qoldiq]
    elif n % 100:
        boshi, ozak = n - n % 100, _RUS_TARTIB_ON[n % 100 // 10]
    elif n % 1000:
        boshi, ozak = n - n % 1000, (_RUS_YUZ_R[n % 1000 // 100] if n % 1000 > 100 else "сот").removesuffix("а")
    else:
        boshi, ozak = 0, "тысячн" if n == 1000 else "двухтысячн"
    yumshoq = ozak == "трет"
    qosh = {"й": "ий" if yumshoq else "ой" if ozak in ("втор", "шест", "седьм", "восьм", "сороков") else "ый",
            "го": "ьего" if yumshoq else "ого", "м": "ьем" if yumshoq else "ом", "му": "ьему" if yumshoq else "ому",
            "я": "ья" if yumshoq else "ая", "е": "ье" if yumshoq else "ое", "ю": "ью" if yumshoq else "ую",
            "х": "ьих" if yumshoq else "ых", "ми": "ьими" if yumshoq else "ыми", "ые": "ьи" if yumshoq else "ые"}[oxir]
    return (_rus_son(boshi) + " " if boshi else "") + ozak + qosh


def _rus_guruh(raqamlar: str) -> str:
    if raqamlar.startswith("0"):
        return " ".join(_RUS_BIR[int(c)] for c in raqamlar)
    if len(raqamlar) == 4:
        return _rus_guruh(raqamlar[:2]) + " " + _rus_guruh(raqamlar[2:])
    return _rus_son(int(raqamlar))


_RUS_ROD = re.compile(r"(?:^|[^\w])(?:до|от|с|со|из|без|для|около|более|менее|свыше|после|больше|меньше|кроме|против)\s+$",
                      re.IGNORECASE)
_RUS_SANA = re.compile(rf"{_KUN}[./]{_OY_SON}[./]([12]\d{{3}}|\d{{2}})(?!\d|[./]\d)(?:\s?(?:года|г\.))?")
_RUS_KUN = re.compile(r"(\d{1,2})(?: ?[-–—]\s?(\d{1,2}))?\s+(?=(?:" + "|".join(_RUS_OYLAR[1:]) + r")(?!\w))", re.IGNORECASE)
_RUS_YIL = re.compile(r"([12]\d{3})\s?(годом|года|году|год|г\.)(?!\w)", re.IGNORECASE)
_RUS_YIL_SHAKL = {"год": "й", "года": "го", "году": "м", "годом": "м", "г.": "го"}
_RUS_OXIR = re.compile(r"(\d{1,6})-(го|му|ми|ти|[йяемюх]|ый|ой|ий|ая|ое|ые|ого|ому|ом|ую|ых)(?!\w)(?=\s*(\w*))", re.IGNORECASE)
_RUS_QAVAT = re.compile(r"(\d{1,2})/(\d{1,2})\s+этаж(?!\w)", re.IGNORECASE)
_RUS_QOSHMA = re.compile(
    r"(?:([1-9]\d{0,2})-)?([1-9]\d{0,2}|1000)-((?:комнатн|этажн|местн|дневн|часов|летн|лети|кратн|процентн|месячн|недельн|минутн|литров|метров|разов)"
    r"[а-яё]*)", re.IGNORECASE)
_RUS_OM = re.compile(r"(\d{1,3})\s+(?=(?:этаже|классе|курсе|месте|веке|доме|квартале)(?!\w))", re.IGNORECASE)
_RUS_VAQT = re.compile(r"([01]?\d|2[0-4]):([0-5]\d)(?![\d:])")
_RUS_BIRLIK = [  # (yozilishi, 1, 2, 5)
    (r"%", "процент", "процента", "процентов"), (r"\$|USD", "доллар", "доллара", "долларов"),
    (r"€|EUR", "евро", "евро", "евро"), (r"₽|руб\.", "рубль", "рубля", "рублей"),
    (r"тыс\.?", "тысяча", "тысячи", "тысяч"), (r"млн\.?", "миллион", "миллиона", "миллионов"),
    (r"млрд\.?", "миллиард", "миллиарда", "миллиардов"), (r"UZS", "сум", "сума", "сумов"),
    (r"м²|м2|кв\.\s?м\.?", "квадратный метр", "квадратных метра", "квадратных метров"),
    (r"кг", "килограмм", "килограмма", "килограммов"), (r"км", "километр", "километра", "километров"),
    (r"см", "сантиметр", "сантиметра", "сантиметров"), (r"мм", "миллиметр", "миллиметра", "миллиметров"),
    (r"мл", "миллилитр", "миллилитра", "миллилитров"), (r"г", "грамм", "грамма", "граммов"),
    (r"м", "метр", "метра", "метров"), (r"л", "литр", "литра", "литров"),
    (r"ГБ|GB", "гигабайт", "гигабайта", "гигабайт"), (r"мин\.?", "минута", "минуты", "минут"),
    (r"°\s?[CС]?", "градус", "градуса", "градусов"),
]
_RUS_BIRLIKLAR = re.compile(r"\s?(?:" + "|".join(f"({b[0]})(?![^\\W_])" for b in _RUS_BIRLIK) + ")")
_RUS_KASR = {1: ("десятая", "десятых"), 2: ("сотая", "сотых"), 3: ("тысячная", "тысячных")}
_RUS_BELGI = {"№": "номер ", "+": " плюс ", "=": " равно ", "&": " и ", "%": " процентов", "$": " долларов ",
              "€": " евро ", "₽": " рублей ", "§": "параграф ", "/": ", ", "@": " собака "}


def _rus_miqdor(a: _Son, rod: bool) -> str:
    kasr = a.kasr.rstrip("0")
    if len(a.butun) > 15 or len(a.butun) > 1 and a.butun[0] == "0" and not kasr:
        return " ".join(_RUS_BIR[int(c)] for c in a.butun)
    butun = int(a.butun)
    if not kasr:
        return _rus_son(butun, rod)
    if (butun, kasr) == (1, "5"):
        return "полутора" if rod else "полтора"
    boshi = f"{_rus_son(butun, rod, True)} {_rus_shakl(butun, 'целая', 'целых', 'целых')} "
    if len(kasr) > 3:
        return boshi + " ".join(_RUS_BIR[int(c)] for c in kasr)
    return boshi + f"{_rus_son(int(kasr), rod, True)} {_rus_shakl(int(kasr), *_RUS_KASR[len(kasr)], _RUS_KASR[len(kasr)][1])}"


def _q_rus(t: str, i: int):
    """Ruscha gap ichidagi raqam yoki belgi: soʻzlar ham ruscha boʻladi."""
    c = t[i]
    if c.isalpha() or c.isdecimal():
        r = _q_havola(t, i)
        if r:
            return r[0], r[1].replace(" nuqta ", " точка ").replace(" et ", " собака "), r[2]
    if c.isdecimal() and "0" <= c <= "9" or c in "+(" and t[i + 1:i + 2].isdecimal():
        r = _bitta_telefon(t, i, _oldida(t, i, _RUS_TEL), _rus_guruh, "плюс ") if not t[i - 1:i].isalnum() or not i else None
        if r:
            return (*r, "telefon")
    if not "0" <= c <= "9":
        if c in _RUS_BELGI:
            if c in "$€₽" and t[i + 1:i + 3].lstrip(" ")[:1].isdecimal():
                m = _SON.match(t, i + 1 + (t[i + 1] == " "))
                a = _Son(m)
                a.minglik()
                b = next(b for b in _RUS_BIRLIK if c in b[0])
                return a.joy, f"{_rus_miqdor(a, False)} {_rus_shakl(int(a.butun[:15]), *b[1:]) if not a.kasr else b[2]}", "pul"
            return i + 1, _RUS_BELGI[c], "belgi"
        if c == "-" and t[i + 1:i + 2].isdecimal() and not t[i - 1:i].isalnum():
            return i + 1, "минус ", "belgi"
        return _q_belgi(t, i) if c not in "(-–—" else None
    rod = _oldida(t, i, _RUS_ROD)
    m = _RUS_SANA.match(t, i)
    if m:
        kun, oy, yil = int(m[1]), int(m[2]), _yil4(m[3])
        return m.end(), f"{_rus_tartib(kun, 'го' if rod else 'е')} {_RUS_OYLAR[oy]} {_rus_tartib(yil, 'го')} года", "sana"
    m = _RUS_KUN.match(t, i)
    if m and 0 < int(m[1]) < 32:
        kun = _rus_tartib(int(m[1]), "го")
        return m.end(), (f"{kun}-{_rus_tartib(int(m[2]), 'го')}" if m[2] and int(m[2]) else kun) + " ", "sana"
    m = _RUS_YIL.match(t, i)
    if m:
        soz = "года" if m[2].lower() == "г." else m[2]
        return m.end(), f"{_rus_tartib(int(m[1]), _RUS_YIL_SHAKL[m[2].lower()])} {soz}", "sana"
    m = _RUS_OXIR.match(t, i)
    if m and int(m[1]):
        oxir, n = m[2].lower(), int(m[1])
        if oxir == "ти" or oxir == "х" and 2 <= n % 10 <= 4:  # 5-ти, 3-х (80-х - tartib)
            return m.end(), _rus_son(n, True), "miqdor"
        if oxir == "е" and m[3][-1:] in ("ы", "и"):  # 5-е классы
            oxir = "ые"
        oxir = {"ый": "й", "ой": "й", "ий": "й", "ая": "я", "ое": "е", "ого": "го", "ому": "му", "ом": "м", "ую": "ю",
                "ых": "х"}.get(oxir, oxir)
        return m.end(), _rus_tartib(n, oxir), "tartib"
    m = _RUS_QAVAT.match(t, i)
    if m and 0 < int(m[1]) <= int(m[2]):
        return m.end(), f"{_rus_tartib(int(m[1]), 'й')} этаж из {_rus_son(int(m[2]), True)}", "tartib"
    m = _RUS_VAQT.match(t, i)
    if m:
        daqiqa = ("" if rod else " ноль ноль") if m[2] == "00" else " " + _rus_guruh(m[2])  # с девяти до восемнадцати
        return m.end(), _rus_son(int(m[1]), rod) + daqiqa, "vaqt"
    m = _RUS_QOSHMA.match(t, i)
    if m:  # 2-комнатная
        maxsus = {"1": "одно", "90": "девяносто", "100": "сто", "1000": "тысяче"}
        soz = "-".join(maxsus.get(q) or _rus_son(int(q), True).replace(" ", "") for q in (m[1], m[2]) if q)
        return m.end(), soz + m[3], "tartib"
    m = _RUS_OM.match(t, i)
    if m and int(m[1]):  # на 5 этаже
        return m.end(), _rus_tartib(int(m[1]), "м") + " ", "tartib"
    if t.startswith("24/7", i):
        return i + 4, "двадцать четыре на семь", "vaqt"
    a = _Son(_SON.match(t, i))
    joy, soz, oxirgi = a.joy, _rus_miqdor(a, rod), a
    m = _ORA_SON.match(t, joy)
    if m and t[m.end()].isdecimal():
        oxirgi = _Son(_SON.match(t, m.end()))
        joy, soz = oxirgi.joy, f"{soz}-{_rus_miqdor(oxirgi, rod)}"
    m = _RUS_BIRLIKLAR.match(t, joy)
    if m:
        shakl = _RUS_BIRLIK[m.lastindex - 1][1:]
        soz += " " + (shakl[1] if oxirgi.kasr.strip("0") else _rus_shakl(int(oxirgi.butun[:15]), *shakl, rod))
        joy = m.end()
    return joy, soz, "miqdor"


_RUS_TEL = re.compile(r"(?:тел|телефон\w*|звоните|номер\w*|связи)[\s:.\-–]*$", re.IGNORECASE)


# ================================================================ bir martalik oʻqish
_NUQTA = re.compile(r"[^\W\d_²³¼-¾⅐-⅞]+|\d|[^\w\s]|[_²³¼-¾⅐-⅞]")
_RAQAM_QOIDALARI = (_q_keycap, _q_srt, _q_havola, _q_harorat, _q_sana, _q_yil_oy, _q_vaqt, _q_telefon, _q_kod, _q_royxat,
                    _q_nuqtali, _q_qiya, _q_karra, _q_hisob, _q_versiya, _q_miqdor)
_HARF_QOIDALARI = (_q_havola, _q_rim, _q_yalang_kv, _q_qisqartma)
_BELGI_QOIDALARI = (_q_qiya, _q_harorat, _q_belgi)
_RUS_QOIDALARI = (_q_rus,)
_KERAK = {  # qoida ishlashi uchun matnda albatta boʻlishi kerak belgilar: boʻlmasa qoida sinalmaydi
    _q_keycap: "\u20e3", _q_srt: "-->", _q_havola: r"@|://|\.[^\W\d_]", _q_harorat: r"°|(?i:daraja)", _q_sana: r"[./\-]",
    _q_vaqt: r"[:.\-]", _q_nuqtali: r"[.,]", _q_royxat: r"[.,\-]", _q_qiya: r"[/+¼-¾⅐-⅞]", _q_karra: r"[xX×*]", _q_hisob: r"[:<>^]",
    _q_versiya: r"\.", _q_rim: r"[XVI]", _q_yalang_kv: r"m[²³23]",
}
_KERAK = {qoida: re.compile(naqsh) for qoida, naqsh in _KERAK.items()}
_LUGAT_BOSHI = 0xF0000  # foydalanuvchi lugʻatidagi soʻz oʻrnida turadigan maxsus belgi


def _band_oxirlari(t: str) -> Iterator[int]:
    """Yangi band boshlanadigan qator oxirlari: undan narigi soʻz bu yerdagi sonning davomi emas.

    Keyingi qator kichik harfdan boshlansa yoki qator chiziqcha bilan tugasa, bu bitta gapning davomi.
    """
    for m in re.finditer(r"\n\s*", t):
        keyin = t[m.end():m.end() + 1]
        if m[0].count("\n") > 1 or not (keyin.islower() or keyin in "%‰" or t[m.start() - 1:m.start()] in ("-", "–")):
            yield m.start()
    while True:
        yield len(t)


def _oqish(t: str, lugat: list[str] | None = None,
           ruscha: list[tuple[int, int]] | None = None) -> list[tuple[int, int, str, str]]:
    """Matnni chapdan oʻngga bir marta oʻqib, almashadigan boʻlaklarni topadi: (boshi, oxiri, soʻzlar, tur).

    lugat - maxsus belgilar oʻrniga qoʻyiladigan soʻzlar, ruscha - ruscha gaplarning oʻrinlari.
    """
    bolaklar = []
    i = 0
    navbat = iter(ruscha or ())
    rus = next(navbat, None)
    bandlar, chegara, band = _band_oxirlari(t), 0, t
    raqam_q, harf_q, belgi_q = (
        [q for q in qoidalar if q not in _KERAK or _KERAK[q].search(t)]
        for qoidalar in (_RAQAM_QOIDALARI, _HARF_QOIDALARI, _BELGI_QOIDALARI))
    while m := _NUQTA.search(t, i):
        j, c = m.start(), m[0][0]
        if ord(c) >= _LUGAT_BOSHI:
            bolaklar.append((j, j + 1, lugat[ord(c) - _LUGAT_BOSHI] if lugat else "", "lugat"))
            i = j + 1
            continue
        while rus and j >= rus[1]:
            rus = next(navbat, None)
        if j >= chegara:
            chegara = next(b for b in bandlar if b > j)
            band = t[:chegara]
        if rus and j >= rus[0]:
            qoidalar = _RUS_QOIDALARI
        else:
            qoidalar = raqam_q if "0" <= c <= "9" else harf_q if c.isalpha() else belgi_q
        for qoida in qoidalar:
            r = qoida(t if qoida is _q_srt else band, j)
            if r:
                bolaklar.append((j, *r))
                i = r[0]
                break
        else:
            i = m.end()
    return bolaklar


def _soz_belgisi(c: str) -> bool:
    return c.isalnum() or bool(c) and ord(c) >= _LUGAT_BOSHI


def _yigish(t: str, bolaklar: list[tuple[int, int, str, str]], joy: int = 0, oxiri: int | None = None) -> str:
    """Boʻlaklarni matnga qoʻyish; son soʻzlari qoʻshni soʻzga yopishib qolmaydi."""
    out: list[str] = []
    songgi = ""  # yozilgan oxirgi belgi

    def yoz(s: str) -> None:
        nonlocal songgi
        if s:
            out.append(s)
            songgi = s[-1]

    for b, o, soz, _ in bolaklar:
        yoz(t[joy:b])
        joy = o
        if soz[:1] in (",", ";") or not soz and t[o:o + 1] in (",", ".", "!", "?", ";", ")"):
            while out and out[-1].endswith(" "):  # vergul oldidagi boʻshliq kerak emas
                out[-1] = out[-1].rstrip(" ")
                if not out[-1]:
                    out.pop()
            songgi = out[-1][-1] if out else ""
        if t[o:o + 1] and t[o] in ",.;:!?)»”":
            soz = soz.rstrip(" ")
        if songgi and songgi in "([«“„":
            soz = soz.lstrip(" ")
        if soz and songgi.isalnum() and _soz_belgisi(soz[0]):
            yoz(" ")
        yoz(soz)
        if songgi.isalnum() and _soz_belgisi(t[o:o + 1]):
            yoz(" ")
    yoz(t[joy:oxiri])
    return "".join(out)


def normalize_numbers(text: str) -> str:
    """Lotin matndagi raqam, belgi va qisqartmalarni soʻzga aylantiradi."""
    return _yigish(text, _oqish(text))


# ---------------------------------------------------------------- foydalanuvchi lugʻati
_LUGAT_CHEGARA = 200
# kelishik, egalik va boshqa qoʻshimchalar: iPhoneni, iPhone'ning, iPhone-larda
_LUGAT_QOSH = (r"(?:(?:lar|im|ing|i|si|m|ng|imiz|ingiz|miz|ngiz|lari|larim|laringiz|larimiz|ini|sini)"
               r"(?:ning|ni|gacha|ga|dagi|dan|da|cha|dek|day|mi)?"
               r"|ning|ni|gacha|ga|qa|ka|dagilar|dagi|dan|da|cha|dek|day|mi|dir|gina|siz|lik|li)")


def _kalit(s: str) -> str:
    """Solishtirish uchun: kirill -> lotin, apostroflar bir xil, bitta boʻshliq."""
    return " ".join(_AP_BELGI.sub("'", fix_apostrophes(cyr_to_lat(_tozala(s)))).casefold().split())


def _lugat_naqshi(lexicon: dict[str, str]) -> tuple[re.Pattern, dict[str, str]] | None:
    jadval: dict[str, str] = {}
    for k, v in list(lexicon.items())[:_LUGAT_CHEGARA]:
        kalit = _kalit(str(k))
        if kalit and v is not None:
            jadval.setdefault(kalit, str(v))
    if not jadval:
        return None
    ap = f"[{_AP}]"
    qismlar = []
    for kalit in sorted(jadval, key=len, reverse=True):  # eng uzuni yutadi
        q = "".join(ap if c == "'" else r"\s+" if c == " " else re.escape(c) for c in kalit)
        qismlar.append((r"(?<!\w)" if kalit[0].isalnum() else "") + f"(?:{q})")
    naqsh = re.compile(
        f"({'|'.join(qismlar)})(?:(?:{ap}|-)?({_LUGAT_QOSH})(?![^\\W_])|(?!\\w))", re.IGNORECASE)
    return naqsh, jadval


def _lugat_qoyish(t: str, naqsh: re.Pattern, jadval: dict[str, str]) -> tuple[str, list[str], list[tuple[int, int]]]:
    """Lugʻatdagi soʻzlar oʻrniga bittadan maxsus belgi qoʻyadi: (matn, oʻqilishlar, asl oʻrinlar)."""
    qiymatlar: list[str] = []
    orinlar: list[tuple[int, int]] = []
    out, joy = [], 0
    for m in naqsh.finditer(t):
        if len(qiymatlar) >= 0xFFF0:
            break
        qiymat = jadval.get(" ".join(_AP_BELGI.sub("'", m[1]).casefold().split()))
        if qiymat is None:
            continue
        out.append(t[joy:m.start()])
        out.append(chr(_LUGAT_BOSHI + len(qiymatlar)))
        qiymatlar.append(_ula(qiymat, m[2] or ""))
        orinlar.append(m.span())
        joy = m.end()
    out.append(t[joy:])
    return "".join(out), qiymatlar, orinlar


# ---------------------------------------------------------------- asosiy funksiyalar
_OY_ESKI = re.compile(r"\b(sent|okt)ya(?=br)", re.IGNORECASE)


def _lotin(text: str) -> str:
    """Oʻzbekcha matnning harflari: kirill -> lotin, apostroflar, oktyabr -> oktabr."""
    text = fix_apostrophes(cyr_to_lat(text))
    return _OY_ESKI.sub(lambda m: m[1] + ("A" if m[1].isupper() else "a"), text)


def _tayyorla(text: str) -> tuple[str, list[tuple[int, int]]]:
    """Harflar bosqichi: tozalash, yangi alifbo, kirill, apostroflar.

    Qaytadi: (matn, unda kirillda qolgan ruscha gaplarning oʻrinlari). Soʻzlar soni oʻzgarmaydi.
    """
    t = _yangi_alifbo(_tozala(text))
    gaplar = _gaplar(t) if _KIRILL.search(t) else []
    if not any(ruscha for _, ruscha in gaplar):
        return _lotin(t), []
    out, orinlar, joy = [], [], 0
    for ruscha, guruh in groupby(gaplar, key=lambda g: g[1]):
        qism = "".join(g[0] for g in guruh)
        if ruscha:
            orinlar.append((joy, joy + len(qism)))
        else:
            qism = _lotin(qism)
        out.append(qism)
        joy += len(qism)
    return "".join(out), orinlar


def _tahlil(text: str, read_numbers: bool,
            lexicon: dict[str, str] | None) -> tuple[str, list[tuple[int, int, str, str]]]:
    """Tayyorlangan matn va unda almashadigan boʻlaklar."""
    t, ruscha = _tayyorla(text or "")
    lugat = _lugat_naqshi(lexicon) if lexicon else None
    if not lugat:
        return t, _oqish(t, None, ruscha) if read_numbers else []
    belgili, qiymatlar, orinlar = _lugat_qoyish(t, *lugat)
    if not read_numbers:
        return t, [(b, o, q, "lugat") for (b, o), q in zip(orinlar, qiymatlar)]
    # lugʻat soʻzi oʻrnida bitta belgi turadi: oʻrinlarni asl matnga qaytaramiz
    joylar, siljish = [], []  # belgili matndagi joy -> shu joydan keyingi siljish
    jami = 0
    for b, o in orinlar:
        joylar.append(b - jami)
        jami += o - b - 1
        siljish.append(jami)

    def asl(j: int) -> int:  # belgili -> asl
        k = bisect_left(joylar, j)
        return j + (siljish[k - 1] if k else 0)

    def yangi(j: int) -> int:  # asl -> belgili
        k = bisect_left(orinlar, (j, -1))
        return j - (siljish[k - 1] if k else 0)

    ruscha = [(yangi(b), yangi(o)) for b, o in ruscha]
    return t, [(asl(b), asl(o), soz, tur) for b, o, soz, tur in _oqish(belgili, qiymatlar, ruscha)]


def _boshliqlar(text: str) -> str:
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" ?\n ?|(?<=[(\[«“„]) | (?=[)\]»”])", lambda m: "\n" if "\n" in m[0] else "", text)
    return text.strip()


def normalize(text: str, read_numbers: bool = True, lexicon: dict[str, str] | None = None) -> str:
    """Matnni ovoz dvigateli uchun tayyorlaydi: raqam, belgi va qisqartmalar soʻzga aylanadi.

    read_numbers=False boʻlsa faqat harflar va lugʻat ishlaydi, raqamlar oʻz holicha qoladi.
    lexicon - foydalanuvchining talaffuz roʻyxati ({"iPhone": "ayfon"}); undagi qiymatlar yakuniy.
    """
    natija = ""
    for _ in range(6):  # oddiy matn bir oʻtishda tayyor; belgilari chalkash matn barqaror boʻlguncha qaytariladi
        t, bolaklar = _tahlil(text, read_numbers, lexicon)
        natija = _boshliqlar(_yigish(t, bolaklar))
        if lexicon or not bolaklar and natija == text:
            break  # lugʻat qiymatlari yakuniy: ularga ikkinchi marta tegilmaydi
        text = natija
    return natija


def _mazmun(s: str) -> str:
    """Solishtirish uchun: faqat harf va raqamlar, lotincha, kichik harfda, apostrofsiz."""
    return "".join(c for c in cyr_to_lat(s).casefold() if c.isalnum() and c not in _AP)


def changes(text: str, read_numbers: bool = True, lexicon: dict[str, str] | None = None) -> list[dict]:
    """Oʻqilishi yozilishidan farq qiladigan joylar: [{"from": "5-may", "to": "beshinchi may"}, ...].

    Faqat apostrof turi, kirill-lotin, bosh harf yoki boʻshliq farqi boʻlsa, roʻyxatga kirmaydi.
    """
    t, bolaklar = _tahlil(text, read_numbers, lexicon)
    sozlar = [m.span() for m in re.finditer(r"\S+", t)]
    asl = (text or "").split()
    if len(asl) != len(sozlar):
        asl = [t[b:o] for b, o in sozlar]
    boshlar = [b for b, _ in sozlar]
    guruhlar: list[list] = []  # [birinchi soʻz, oxirgi soʻz, tur, boʻlaklar]
    for bolak in bolaklar:
        b, o, _, tur = bolak
        while o > b + 1 and t[o - 1].isspace():
            o -= 1
        k1, k2 = bisect_right(boshlar, b) - 1, bisect_right(boshlar, o - 1) - 1
        if guruhlar:
            g = guruhlar[-1]
            # bir soʻz ichidagi yoki bitta sana/songa tegishli yonma-yon boʻlaklar birga
            if k1 <= g[1] or k1 == g[1] + 1 and (tur, g[2]) in _BIRGA:
                g[1], g[2] = max(g[1], k2), tur
                g[3].append(bolak)
                continue
        guruhlar.append([k1, k2, tur, [bolak]])
    natija = []
    for k1, k2, _, qism in guruhlar:
        yozuv = " ".join(asl[k1:k2 + 1])
        oqilish = _boshliqlar(_yigish(t, qism, sozlar[k1][0], sozlar[k2][1])).replace("\n", " ")
        while yozuv and oqilish and yozuv[-1] == oqilish[-1] and yozuv[-1] in ",.;:!?)»”\"":
            yozuv, oqilish = yozuv[:-1], oqilish[:-1]
        while yozuv and oqilish and yozuv[0] == oqilish[0] and yozuv[0] in "(«“\"":
            yozuv, oqilish = yozuv[1:], oqilish[1:]
        oqilish = oqilish.strip(" ,;")
        if oqilish and _mazmun(yozuv) != _mazmun(oqilish):
            natija.append({"from": yozuv, "to": oqilish})
    return natija


_BIRGA = {("sana", "sana"), ("vaqt", "sana"), ("tartib", "tartib"), ("daraja", "daraja"), ("pul", "daraja"),
          ("miqdor", "daraja")}  # (keyingi, oldingi)
