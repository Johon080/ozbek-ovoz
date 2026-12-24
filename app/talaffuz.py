"""Talaffuz: matn yozilganidek emas, aytiladigandek o'qiladi.

Yozuv bitta, aytilishi ikki xil:
  "diktor"   - adabiy: so'zlar yozilganicha qoladi, yangilik o'qiydigan professional diktor kabi;
  "toshkent" - Toshkentdagi jonli suhbat: "men ham" - "manam", "do'stlar" - "do'stla", "kerak emas" - "keremas".

"toshkent" qoidalari taxmin emas. Toshkentdagi jonli suhbatlar yozuvida (240 parcha, ikki soat) har bir so'z
yozilganidek aytilganmi yoki qisqarib, harfma-harf sanab chiqilgan. Bu yerda faqat ko'pchilik hollarda qisqarib
aytiladiganlari bor (qavsda nechtadan nechtasi):
  men - man (49/50), meni - mani (29/29), menga - manga (13/13), sen - san (8/8), -lar - -la (119/138),
  -larni, -larga - -lani, -laga (40/62), X ham - Xyam, Xam (40/41), X emas - Xmas (17/21), kerak - kere (38/57),
  -ngiz - -iz (40/40), -sangiz - -sez, -sayiz (12/12), -ning - -ni (25/25), -yapti - -votti (15/15),
  -ayotgan - -votgan (9/12), -aydi - -iydi (11/11), -maydi - -miydi (22/23), olib kel - opkel (15/15),
  bo'lib - bo'p (8/11), katta - kotta (10/10), bo'lar edi - bo'lardi (3/4).
Yozilganicha aytiladiganlari ham o'sha yerda ko'ringan va tegilmaydi: bir, hamma, chunki, juda, agar, bo'ladi, deb,
boshqa, masalan, sizga, sizni, -ib, -adigan.

Son, pul, sana, telefon va foydalanuvchi lug'atidagi so'zga hech qachon tegilmaydi.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

DIKTOR, TOSHKENT = "diktor", "toshkent"
TURLAR = (DIKTOR, TOSHKENT)

_HARF = r"[^\W\d_]"
_APS = "\u02bb\u02bc\u2018\u2019`\u00b4'"
_SOZ = re.compile(rf"{_HARF}(?:{_HARF}|[{_APS}](?={_HARF})|(?<=[oOgG])[{_APS}])*")
_AP = str.maketrans({c: "'" for c in _APS})

# Sonlar va o'lchovlar: narx va sana boshqacha eshitilib qolmasin
_SON = frozenset("""nol bir ikki uch to'rt besh olti yetti sakkiz to'qqiz o'n yigirma o'ttiz qirq ellik oltmish yetmish
sakson to'qson yuz ming million milliard trillion yarim butun foiz so'm so'mlik tiyin dollar yevro rubl tenge funt
birinchi ikkinchi uchinchi to'rtinchi beshinchi oltinchi yettinchi sakkizinchi to'qqizinchi o'ninchi yigirmanchi
o'ttizinchi qirqinchi ellikinchi yuzinchi minginchi plyus minus nuqta soat""".split())
_BOGLOVCHI = frozenset("va lekin ammo biroq yoki agar chunki ham esa hamda".split())

_OLMOSH = {"men": "man", "meni": "mani", "mening": "mani", "menga": "manga", "menda": "manda", "mendan": "mandan",
           "menimcha": "manimcha", "menmi": "manmi", "menman": "manman", "meniki": "maniki",
           "sen": "san", "seni": "sani", "sening": "sani", "senga": "sanga", "senda": "sanda", "sendan": "sandan",
           "senmi": "sanmi", "seningcha": "saningcha", "seniki": "saniki",
           "uning": "uni", "ularning": "ulani",
           "kerak": "kere", "kerakmi": "keremi", "kerakku": "kereku", "bo'lib": "bo'p"}
_BUNDAY = {"bund": "bunaqa", "shund": "shunaqa", "qand": "qanaqa", "und": "unaqa", "o'shand": "o'shanaqa"}

# "qanday qilib", "qanday ishlaydi" ham ko'pincha "qanaqa" (132/187), lekin "qanday desam" (18/22), "qanday tanishgansiz" (14/14) shunday qoladi
_QANDAY_FEL = re.compile(r"desa|aytsa|tanish")

# -lar ko'plik emas: "bo'lar", "qilar" (bo'l+ar) va "dollar"
_LAR_EMAS = frozenset("""dol kol bo' qi ke o qo bi so yo' to' so' ku cha u'n yu tu ti si oku singu skaly polya""".split())
_FEL = frozenset("""ayt sot yoz och top ko'r ber qil ol kes ek chiq tik chiz qur yop ich yech yig' quv sur sez bos tut ur
ot os o'yn o'ch o'tkaz chaqir yubor keltir ishlat to'xtat boshlat qo'sh ajrat kirit chiqar tayyorla yarat o'lcha uz""".split())
_NG_EMAS = re.compile(r".*(?:dengiz|chingiz|tengiz)")
# "-sa" bilan tugaydigan otlar: "narsangiz" - "narsayiz", shart fe'li "borsangiz" - "borsez" emas
_SA_OT = re.compile(r"(?:.*nar|.*kas|his|qis|but|pye|tras|mas|pres|bur|a|mu|xos|yel)s")
_NING_EMAS = frozenset("""burning bo'yning o'rning qorning egning qo'yning trening treyning training learning morning evening
lightning planning opening mining skrining klining tuning tyuning avtotuning larning""".split())
# unli bilan tugaydigan otlar: "foydalaning", "o'rganing" kabi buyruqlar bilan adashmaslik uchun ro'yxat
_NING_OT = frozenset("""u bu shu o'sha hamma nima ona ota aka uka opa xola amma tog'a buva buvi bobo momo dada oyi bola oila
masala mahalla havola formula dala maqola dunyo mashina narsa hafta katta reklama loyiha soha xona ko'cha bino karta mavzu orzu
sana oyna guruh do'xtir programma dastur muzika musiqa firma sahifa ma'lumotnoma korxona bog'cha maktabgacha dorixona
oshxona kutubxona idora vazifa tajriba g'oya hikoya voqea qo'shni qarindosh kishi boshqa doktor direktor""".split())
_IN_EMAS = frozenset("""xot yaq d keyi sev ko'r kiy yuv ur yashir tort sig' top yop ek o't olt quy qiy og'r tir ovut
sil bukil chidam iltimos t j z b h m""".split())
# "ko'paydi" (ko'pay+di) - "ishlaydi" (ishla+ydi) emas
_AY_EMAS = frozenset("""ko'p kuch tor oz qor pas uz sarg' keng ulg' sus eng mung' kich kam jim xir qand shund bund und
o'shand qal sal tal nim boy yarq do'pp susq""".split())
# "a" bilan tugaydigan o'zaklar: "ishla-yotgan", "qil-ayotgan" emas ("-la" oldidan undosh kelsa, o'zakniki)
_A_OZAK = re.compile(r"""(?:.*(?:[^aeiou']|g')la|to'la|ela|tila|so'ra|qara|yasha|yasa|yara|yama|yayra|yasna|o'yna|sana|qiyna|
    hayda|to'xta|to'sha|o'xsha|oqsa|sina|ata|alda|asra|qayna|qayra|chayna|charcha|tarqa|tara|tuga|tuna|unda|usha|bo'ya|suya|
    sura|sudra|sayra|qista|ista|quvna|qo'zg'a|o'ra|mo'ra|de|ye|.*[iu])""", re.X)
_OLIB = {"kel": "opkel", "ket": "opket", "bor": "obor", "chiq": "opchiq", "qo'y": "opqo'y", "qol": "opqol", "kir": "opkir",
         "tush": "optush"}
_IB_OT = frozenset("tarkib tartib nasib sohib g'olib kotib xatib g'oyib talib murakkib".split())


def _qayta(w: str) -> str:
    """Solishtirish uchun oddiy ' - matnda oʻ, gʻ va tutuq belgisi."""
    return re.sub(r"(?<=[og])'", "\u02bb", w).replace("'", "\u02bc")


def _kabi(asl: str, yangi: str) -> str:
    """Bosh harflar asl so'zdagidek."""
    yangi = _qayta(yangi)
    if len(asl) > 1 and asl.isupper():
        return yangi.upper()
    return yangi[:1].upper() + yangi[1:] if asl[:1].isupper() else yangi


def _lar(w: str) -> str | None:
    m = re.fullmatch(r"([a-z']+?)lar(ni|ga|da|dan|ning|mi|chi|)", w)
    if not m:
        return None
    asos, qosh = m[1], m[2]
    if asos in _LAR_EMAS or asos.endswith("moqda") or asos.endswith("i") and asos[:-1] in _FEL:
        return None
    if len(asos) < 2 and asos != "u":
        return None
    return asos + "la" + ("ni" if qosh == "ning" else qosh)


def _ngiz(w: str) -> str | None:
    m = re.fullmatch(r"([a-z']+?)([aiu])ngiz(ni|ga|da|dan|ning|mi|chi|ku|cha|dek|day|lar|)", w)
    if not m or _NG_EMAS.match(w):
        return None
    asos, unli, qosh = m[1], m[2], {"ning": "ni", "lar": "la"}.get(m[3], m[3])
    if unli == "i":
        return asos + "iz" + qosh if len(asos) > 1 else None
    if unli == "u":
        return asos + "uyiz" + qosh
    return (asos + "ez" if asos.endswith("s") and len(asos) > 2 and not _SA_OT.fullmatch(asos) else asos + "ayiz") + qosh


def _ning(w: str) -> str | None:
    if not w.endswith("ning") or w in _NING_EMAS or len(w) < 6:
        return None
    asos = w[:-4]
    if asos[-1] not in "aeiou'" or asos.endswith("g'"):
        return asos + "ni"
    if asos in _NING_OT or asos.endswith(("iya", "si")):
        return asos + "ni"
    if asos.endswith("i") and len(asos) > 3 and asos[:-1] not in _IN_EMAS and not re.search(r"l$", asos[:-1]):
        return asos + "ni"
    return None


def _yapti(w: str) -> str | None:
    m = re.fullmatch(r"([a-z']+?)(yap|moqda)(ti|man|siz|san|miz|tilar|lar|sizlar|)(mi|ku|)", w)
    if not m:
        return None
    asos, fel, shaxs, qosh = m.groups()
    if (fel == "yap") != (shaxs not in ("", "lar")) and not (fel == "moqda" and shaxs in ("man", "siz", "san", "miz", "sizlar")):
        return None
    if asos.endswith("ma") and len(asos) > 3:                 # "ishlamayapti": inkor shu holicha aytiladi
        return asos + "yap" + {"": "ti", "lar": "tila", "tilar": "tila", "sizlar": "sizla"}.get(shaxs, shaxs) + qosh
    yangi = {"ti": "tti", "": "tti", "man": "mman", "siz": "siz", "san": "ssan", "miz": "miz", "tilar": "tila",
             "lar": "tila", "sizlar": "sizla"}[shaxs]
    return asos + "vo" + yangi + qosh


def _ayotgan(w: str) -> str | None:
    m = re.fullmatch(r"([a-z']+?)yotgan([a-z]*)", w)
    if not m or m[1].endswith("ma") and len(m[1]) > 3:
        return None
    asos = m[1]
    if not _A_OZAK.fullmatch(asos):
        if not asos.endswith("a") or len(asos) < 3:
            return None
        asos = asos[:-1]
    return asos + "vot" + (_ngiz("gan" + m[2]) or "gan" + _qoldiq(m[2]))


def _qoldiq(q: str) -> str:
    """Sifatdoshdan keyingi qo'shimcha: "-larni" - "-lani", "-ning" - "-ni"."""
    m = re.fullmatch(r"(|ing)lar(ni|ga|da|dan|ning|)", q)
    return m[1] + "la" + ("ni" if m[2] == "ning" else m[2]) if m else "ni" if q == "ning" else q


def _aydi(w: str) -> str | None:
    m = re.fullmatch(r"([a-z']{2,})ay(di|man|miz|siz|san|dilar|sizlar)(mi|ku|)", w)
    if not m or m[1] in _AY_EMAS or m[1].endswith("d") and m[1] not in ("hayd", "chid", "ald"):     # "kelgandayman"
        return None
    return m[1] + "iy" + m[2].replace("lar", "la") + m[3]


def _bitta(w: str) -> str | None:
    """Bitta so'zning aytilishi. None - yozilganidek."""
    if w in _SON:
        return None
    if w in _OLMOSH:
        return _OLMOSH[w]
    m = re.fullmatch(r"(bund|shund|qand|und|o'shand)ay(mi|lar|larni|larga|)", w)
    if m:
        return _BUNDAY[m[1]] + m[2].replace("lar", "la")
    yangi = _yapti(w) or _ayotgan(w) or _lar(w) or _ngiz(w) or _aydi(w) or _ning(w)
    return "kotta" + (yangi or w)[5:] if w.startswith("katta") and not w.startswith("kattaq") else yangi


def _qosh(a: str, b: str, a2: str) -> str | None:
    """Ikki so'z qo'shilib aytiladimi. a, b - yozilgani, a2 - birinchi so'zning aytilishi."""
    if a in _SON or a in _BOGLOVCHI:
        return None
    if b == "ham":
        return a2 + ("yam" if a2[-1] in "aeiou" or a2.endswith("'") and a2[-2:] == "o'" else "am") if a != "kerak" else None
    m = re.fullmatch(r"emas(mi|ku|man|siz|san|miz|)", b)
    if m:
        return "kere" + "mas" + m[1] if a == "kerak" else (a if a.endswith("lar") else a2) + "mas" + m[1]
    m = re.fullmatch(r"ed(i|im|ik|ing|ingiz|ilar|imi)", b)
    if m:
        oxir = "d" + {"ingiz": "iz", "ilar": "ila"}.get(m[1], m[1])
        if re.search(r"(?:gan|kan|qan|moqchi)$", a) or re.search(r"[^aeiou']?mas$", a) or a.endswith("ar") and _lar(a) is None:
            return a2 + oxir
        return a2 + "y" + oxir if a.endswith("sa") and len(a) > 3 else None
    if a == "olib":
        for ozak, yangi in _OLIB.items():
            if b.startswith(ozak):
                return yangi + (_bitta(b) or b)[len(ozak):]
        return None
    if a == "sotib" and re.match(r"ol(?!d$|t)", b):
        return "sotv" + (_bitta(b) or b)
    if b.startswith("yubor") and a not in _IB_OT:
        yangi = "vor" + (_bitta(b) or b)[5:]
        if a.endswith("ib") and len(a) > 3:
            return a[:-2] + yangi
        if a.endswith("lab") and len(a) > 5 and a != "talab":
            return a[:-1] + yangi
    return None


def _bolaklar(text: str, ozgarmas: frozenset[str]) -> list[tuple[int, int, str]]:
    """Boshqacha aytiladigan joylar: (boshi, oxiri, aytilishi)."""
    sozlar = [(m.start(), m.end(), m[0], m[0].lower().translate(_AP)) for m in _SOZ.finditer(text)]
    out: list[tuple[int, int, str]] = []
    i, n = 0, len(sozlar)

    def tegilmaydi(k: int) -> bool:
        asl, w = sozlar[k][2], sozlar[k][3]
        return w in ozgarmas or not re.fullmatch(r"[a-z']+", w) or not (asl.isupper() or asl[1:].islower() or len(asl) == 1)

    def yonma_yon(k: int) -> bool:
        return k + 1 < n and text[sozlar[k][1]:sozlar[k + 1][0]].isspace()

    while i < n:
        bosh, oxir, asl, w = sozlar[i]
        if tegilmaydi(i):
            i += 1
            continue
        yangi = _bitta(w)
        if yonma_yon(i) and not tegilmaydi(i + 1):
            b = sozlar[i + 1][3]
            if w == "qanday" and _QANDAY_FEL.match(b):
                i += 1
                continue
            juft = None if b == "ham" and _ham_ham(text, sozlar, i + 1) else _qosh(w, b, yangi or w)
            if juft:
                # "boshlagan edim ham" bo'lmaydi, lekin "olib kelgan edim" bor: uchinchi so'z ham qo'shilishi mumkin
                j = i + 1
                if yonma_yon(j) and not tegilmaydi(j + 1) and re.match(r"(?:ed|emas|ham$)", sozlar[j + 1][3]) and b not in ("ham",):
                    uch = _qosh(sozlar[j][3], sozlar[j + 1][3], juft)
                    if uch:
                        juft, j = uch, j + 1
                out.append((bosh, sozlar[j][1], _kabi(asl, juft)))
                i = j + 1
                continue
        if yangi and yangi != w:
            out.append((bosh, oxir, _kabi(asl, yangi)))
        i += 1
    return out


def _ham_ham(text: str, sozlar: list, k: int) -> bool:
    """"ham arzon ham sifatli": gap bo'lagi "ham" bilan boshlangan, ular juft - qo'shilmaydi."""
    j = k - 1
    while j >= 0 and text[sozlar[j][1]:sozlar[j + 1][0]].isspace():
        if sozlar[j][3] == "ham":
            return True
        j -= 1
    return False


def aytilishi(text: str, tur: str | None, ozgarmas: Iterable[str] = ()) -> str:
    """Tayyorlangan matnning aytilishi. tur - "toshkent"; boshqasida matn o'zgarmaydi. ozgarmas - tegilmaydigan so'zlar."""
    if tur != TOSHKENT or not text:
        return text
    out, oxir = [], 0
    for a, b, yangi in _bolaklar(text, sozlari(ozgarmas)):
        out += [text[oxir:a], yangi]
        oxir = b
    return "".join(out) + text[oxir:]


def farqlar(text: str, tur: str | None, ozgarmas: Iterable[str] = ()) -> list[dict]:
    """Ko'rsatish uchun: [{"from": "men ham", "to": "manam"}, ...]."""
    if tur != TOSHKENT or not text:
        return []
    return [{"from": re.sub(r"\s+", " ", text[a:b]), "to": yangi} for a, b, yangi in _bolaklar(text, sozlari(ozgarmas))]


def sozlari(matnlar: Iterable[str]) -> frozenset[str]:
    """Matnlardagi hamma so'z, solishtirish uchun."""
    return frozenset(m[0].lower().translate(_AP) for t in matnlar for m in _SOZ.finditer(t or ""))
