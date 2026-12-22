"""Matn oʻqilishining oltin namunalari va umumiy tekshiruvlar (app/normalize.py).

Namunalar tests/data/oqish_namunalari.json faylida: {"input", "expected", "tur", "manba"}. "manba":
asosiy - tahlildagi 90 ta holat, qoshimcha - ularning izohidagi boshqa misollar, togri_edi - avval ham toʻgʻri
oʻqilgan va buzilmasligi kerak boʻlganlar, izohlar - qoidalar izohidagi misollar, tanlov - tahlilda aniq
javob boʻlmagan, shu yerda tanlangan oʻqilishlar (ona tilida soʻzlashuvchi koʻrib chiqsa yaxshi), tekshiruv -
2026-yil dekabrdagi mustaqil tekshiruvda topilgan xatolar.
"""
import json
import random
import re
import time
from pathlib import Path

import pytest

from app.normalize import changes, cyr_to_lat, normalize

NAMUNALAR = json.loads((Path(__file__).parent / "data" / "oqish_namunalari.json").read_text(encoding="utf-8"))
KIRILL = re.compile(r"[Ѐ-ԯ]")
# "yuzbir", "bestayigirma" kabi yopishib qolgan son soʻzlari
SONLAR = ("nol|bir|ikki|uch|toʻrt|besh|olti|yetti|sakkiz|toʻqqiz|oʻn|yigirma|oʻttiz|qirq|ellik|oltmish|yetmish|sakson|toʻqson"
          "|yuz|ming|million|milliard|trillion")
YOPISHGAN = re.compile(rf"(?<![^\W\d_])(?:{SONLAR})(?:{SONLAR})(?![^\W\d_])")


def _id(namuna):
    return namuna["input"][:40].encode("unicode_escape").decode()


# ---------------------------------------------------------------- namunalar
@pytest.mark.parametrize("namuna", NAMUNALAR, ids=_id)
def test_namuna(namuna):
    assert normalize(namuna["input"]) == namuna["expected"]


def test_namunalar_toliq():
    manbalar = [n["manba"] for n in NAMUNALAR]
    assert manbalar.count("asosiy") == 90
    assert manbalar.count("qoshimcha") >= 74
    assert manbalar.count("togri_edi") >= 50
    assert len({n["input"] for n in NAMUNALAR}) == len(NAMUNALAR)


@pytest.mark.parametrize("namuna", NAMUNALAR, ids=_id)
def test_umumiy_qoidalar(namuna):
    chiqdi = normalize(namuna["input"])
    assert not any(c.isdigit() for c in chiqdi), "raqam qolib ketgan"
    assert not KIRILL.search(chiqdi), "kirill harf qolib ketgan"
    assert not YOPISHGAN.search(chiqdi), "son soʻzlari yopishib qolgan"
    assert normalize(chiqdi) == chiqdi, "ikkinchi marta oʻtganda oʻzgardi"
    assert "  " not in chiqdi and chiqdi == chiqdi.strip()


@pytest.mark.parametrize("namuna", NAMUNALAR, ids=_id)
def test_lotinga_ogirilgan_matn_ham_shunday(namuna):
    """app/tts matnni avval cyr_to_lat dan oʻtkazsa ham, oʻtkazmasa ham natija bir xil."""
    assert normalize(cyr_to_lat(namuna["input"])) == namuna["expected"]


@pytest.mark.parametrize("almashtirish", [
    lambda s: s.replace(" ", "\u00a0"), lambda s: s.replace(" ", "  "), lambda s: s.replace("-", "\u2011"),
    lambda s: re.sub(r"([a-z])([a-z])", "\\1\u00ad\\2", s), lambda s: "\ufeff" + s + " \n",
], ids=["uzilmas_boshliq", "qosh_boshliq", "uzilmas_chiziqcha", "yumshoq_chiziqcha", "bom"])
def test_korinishi_bir_xil_yozuvlar(almashtirish):
    """Koʻzga bir xil koʻrinadigan matn (saytdan yoki Word dan koʻchirilgan) bir xil oʻqiladi."""
    for namuna in NAMUNALAR:
        assert normalize(almashtirish(namuna["input"])) == namuna["expected"]


def test_yonma_yon_qatorlar_aralashmaydi():
    """Roʻyxat va jadvalda qator oxiridagi son keyingi qator bilan qoʻshilib ketmaydi."""
    qatorlar = ["2026", "$50", "5", "-10%", "+998 90 123-45-67", "iPhone 17", "€20", "May oyi", "15:00", "Soat 9:00", "3/4", "100", "000", "№5",
                "- kun tartibi", "7,5", "XXI asr", "25%", "5 kg"]
    for a in qatorlar:
        for b in qatorlar:
            assert normalize(f"{a}\n{b}") == f"{normalize(a)}\n{normalize(b)}"


def test_cyr_to_lat_oddiy_ish_koradi():
    """Tanilgan nutq uchun: harflarni oʻgiradi, xolos; gap ruscha yoki yoʻqligini tekshirmaydi."""
    assert cyr_to_lat("Ассалому алайкум, Ўзбекистон! Ғалаба қозондик, ҳа") == "Assalomu alaykum, Oʻzbekiston! Gʻalaba qozondik, ha"
    assert cyr_to_lat("Привет, как дела?") == "Privet, kak dela?"
    assert cyr_to_lat("Salom 5 kg") == "Salom 5 kg"


# ---------------------------------------------------------------- gʻalati matnlar
GALATI = [
    "", " ", "\n\n\t ", ".", "...", "!!!", "-", "–", "—", "---", "%", "№", "$", "€", "@", "#", "&", "+", "=", "/", "//", "*", "°", "²",
    "½", "()", "[]", "«»", "\"", "'", "ʻ", "ʼ", "ъ", "ь", "\u200b", "\ufeff", "\u00a0", "\x00", "\x07a", "\ud800", "a\ud800b", "\udfff1",
    "5\ud83d", "👍", "👍🏽 5", "👨‍👩‍👧‍👦", "1️⃣2️⃣", "🇺🇿 1", "שלום 5", "مرحبا ٥", "\u202e123\u202c", "٣ ta", "१२", "５ kg", "①②", "Ⅳ asr", "²³¹",
    "x²+y²=z²", "1e10", "0x1F", "1/0", "0/0", "00:00:00", "99:99", "99.99.9999", "2026-99-99", "31.02.2026", "0" * 50, "9" * 400,
    "1," * 30, "1." * 30, "+" * 50, "1+1=2", "-5", "--5", "5--", "(((((", "5" + "'" * 40, "a" * 5000, "1a" * 50, "<b>5</b>", "\\d+",
    "{0}", "%s %d", "null", "None", "https://", "@@@", "###", "a@b", "a@b.c", "://", "1:2:3:4:5", "+998", "+998 ", "998" * 10,
]


@pytest.mark.parametrize("matn", GALATI, ids=ascii)
def test_galati_matnlar(matn):
    for raqamli in (True, False):
        chiqdi = normalize(matn, read_numbers=raqamli)
        assert isinstance(chiqdi, str)
        assert normalize(chiqdi, read_numbers=raqamli) == chiqdi
        if raqamli:
            assert not any(c.isdigit() for c in chiqdi)
        for farq in changes(matn, read_numbers=raqamli):
            assert farq["from"] and farq["to"]


def _tasodifiy_matnlar(soni):
    """Namunalarning boʻlaklari va belgilardan tuzilgan matnlar; urugʻ oʻzgarmas, natija takrorlanadi."""
    r = random.Random(2026)
    sozlar = [s for n in NAMUNALAR for s in n["input"].split()]
    belgilar = "0123456789 0123456789.,:-–+/%$€№#@'ʻ’\"«»()…*x=<>~&°²½\nabcOoGgqyTкгмёўғҳцъь👍\ufe0f\u00a0XIV"
    for _ in range(soni):
        if r.random() < 0.5:
            yield " ".join(r.choice(sozlar) for _ in range(r.randint(1, 7)))
        else:
            yield "".join(r.choice(belgilar) for _ in range(r.randint(1, 25)))


def test_tasodifiy_matnlar():
    for matn in _tasodifiy_matnlar(3000):
        chiqdi = normalize(matn)
        assert not any(c.isdigit() for c in chiqdi), (matn, chiqdi)
        assert normalize(chiqdi) == chiqdi, (matn, chiqdi)
        changes(matn)


# ---------------------------------------------------------------- tezlik
ODDIY_MATN = ("Hurmatli mijozlar! 2026-yil 20-dekabr kuni soat 9:00 da do'konimizda 25% chegirma boshlanadi. Narxi 125 000 so'm, "
              "yetkazib berish 1-2 kun. Telefon: +998 90 123-45-67. Биз билан қолинг, рахмат! ")


@pytest.mark.parametrize("bolak", [
    "1234567890", "9", "0", " ", "\n", "1-", "1.", "1,", "1:", "1/", "1 ", "1x", "100 ", "1–", "a", "a-", "a.", "a'", "a@", "'", "\"", "$",
    "+", "%", "(", "XIV ", "ў", "Привет ", "👍", "https://a.uz/", "soat ", "12.", "-1", "250.", "555,", "0~", "998-",
    "kod 1 ", "1\n", ODDIY_MATN], ids=ascii)
def test_tezlik(bolak):
    matn = (bolak * (20_000 // len(bolak) + 1))[:20_000]
    vaqtlar = []
    for _ in range(3):  # faqat protsessor vaqti va eng yaxshi natija: band kompyuterda ham barqaror
        boshi = time.process_time()
        normalize(matn)
        vaqtlar.append(time.process_time() - boshi)
        if vaqtlar[-1] < 0.5:
            break
    assert min(vaqtlar) < 0.5


def test_tezlik_lugat_bilan():
    lugat = {f"brend{i} a'b": f"oʻqilishi {i}" for i in range(200)}
    boshi = time.process_time()
    normalize((ODDIY_MATN * 100)[:20_000], lexicon=lugat)
    changes((ODDIY_MATN * 100)[:20_000], lexicon=lugat)
    assert time.process_time() - boshi < 2


# ---------------------------------------------------------------- foydalanuvchi lugʻati
LUGAT = {"iPhone": "ayfon", "Coca-Cola": "koka-kola", "Wi-Fi": "vay-fay", "MChJ": "em che je", "GB": "gigabayt", "5G": "besh ji",
         "A+": "a plyus", "C++": "si plyus plyus", "Yandex": "yandeks", "Yandex Go": "yandeks gou", "24/7": "kun-u tun",
         "Oʻzbegim": "oʻzbegim", "TikTok": "tik-tok"}


@pytest.mark.parametrize("matn, kutilgan", [
    ("iPhone", "ayfon"), ("iPhone'ni", "ayfonni"), ("iPhoneni", "ayfonni"), ("iPhone-ning", "ayfonning"), ("IPHONE’ga", "ayfonga"),
    ("iphonelarda", "ayfonlarda"), ("iPhoneʻdan", "ayfondan"), ("iPhone'im", "ayfonim"), ("“iPhone”", "“ayfon”"),
    ("iPhone 17 Pro", "ayfon oʻn yetti Pro"), ("Coca-Cola'ning 1,5 l", "koka-kolaning bir yarim litr"), ("COCA-COLA!", "koka-kola!"),
    ("coca cola", "coca cola"), ("Wi-Fi bor", "vay-fay bor"), ("\"Baraka\" MChJ", "\"Baraka\" em che je"),
    ("8 GB", "sakkiz gigabayt"), ("8GB", "sakkiz gigabayt"), ("5G internet", "besh ji internet"), ("15G", "oʻn besh G"),
    ("A+ sinf", "a plyus sinf"), ("C++ kursi", "si plyus plyus kursi"), ("Yandex Go va Yandex", "yandeks gou va yandeks"),
    ("Yandex  Go'dan", "yandeks goudan"), ("24/7 ishlaymiz", "kun-u tun ishlaymiz"), ("O'zbegim", "oʻzbegim"), ("Ўзбегим", "oʻzbegim"),
    ("TikTok'ga", "tik-tokka"), ("iPhoneлар ва Yandex", "ayfonlar va yandeks"), ("miniPhone iPhoneX", "miniPhone iPhoneX"),
])
def test_lugat(matn, kutilgan):
    assert normalize(matn, lexicon=LUGAT) == kutilgan


def test_lugat_raqamlar_oqilmaganda_ham_ishlaydi():
    assert normalize("iPhone'ni 2 ta oldim", False, LUGAT) == "ayfonni 2 ta oldim"
    assert normalize("5 GB, so'm", read_numbers=False, lexicon=LUGAT) == "5 gigabayt, soʻm"


def test_lugat_qiymati_yakuniy():
    """Lugʻatdagi oʻqilishga keyingi qoidalar tegmaydi, hatto unda raqam yoki kirill boʻlsa ham."""
    assert normalize("BMW va 5 kg", lexicon={"BMW": "be-em-ve 7 №1 'x'"}) == "be-em-ve 7 №1 'x' va besh kilogramm"
    assert normalize("Samsung", lexicon={"Samsung": "Самсунг"}) == "Самсунг"
    assert normalize("a b", lexicon={"a": "b", "b": "c"}) == "b c"  # zanjir boʻlmaydi


def test_lugat_galati_yozuvlar():
    matn = "a (olma) [b] 5 ta"
    oddiy = "a (olma) [b] beshta"
    for lugat in ({}, None, {"": "x"}, {"   ": "x"}, {"\u200b": "x"}, {"a": None}, {"a" * 5000: "b"}, {"\ud800": "x"}):
        assert normalize(matn, lexicon=lugat) == oddiy
    # maxsus belgilar oddiy harfdek qaraladi, naqsh emas
    assert normalize("a.b a*b aab", lexicon={"a.b": "nuqta", "a*b": "yulduz"}) == "nuqta yulduz aab"
    assert normalize("(x) [y] {z} \\d", lexicon={"(x)": "iks", "[y]": "igrek", "{z}": "zet", "\\d": "de"}) == "iks igrek zet de"
    assert normalize("Foo|Bar foo", lexicon={"Foo|Bar": "fubar"}) == "fubar foo"
    assert "ikki yuz" in normalize("200 soz199", lexicon={f"soz{i}": f"soʻz {i}" for i in range(200)})
    assert normalize("soz199", lexicon={f"soz{i}": f"n{i}" for i in range(200)}) == "n199"


# ---------------------------------------------------------------- changes(): "qanday oʻqiladi" qatori
@pytest.mark.parametrize("matn, kutilgan", [
    ("", []), ("Salom dunyo!", []), ("O'zbekiston go'zal", []), ("Салом, дунё! Ўзбекистон", []), ("bir   ikki\n uch", []),
    ("5-may kuni kelamiz", [("5-may", "beshinchi may")]),
    ("Narxi 125 000 so'm.", [("125 000 so'm", "yuz yigirma besh ming soʻm")]),
    ("Нархи 125 000 сўм.", [("125 000 сўм", "yuz yigirma besh ming soʻm")]),
    ("2026-yil 20-dekabr kuni", [("2026-yil 20-dekabr", "ikki ming yigirma oltinchi yil yigirmanchi dekabr")]),
    ("(3,5 kg)", [("3,5 kg", "uch yarim kilogramm")]),
    ("25% chegirma, 2 kun", [("25%", "yigirma besh foiz"), ("2", "ikki")]),
    ("Yetkazish 1-2 kun ichida", [("1-2", "bir-ikki")]),
])
def test_changes(matn, kutilgan):
    assert [(f["from"], f["to"]) for f in changes(matn)] == kutilgan


def test_changes_lugat_va_raqamsiz():
    assert changes("iPhone'ni 2 ta oldim", lexicon=LUGAT) == [
        {"from": "iPhone'ni", "to": "ayfonni"}, {"from": "2 ta", "to": "ikkita"}]
    assert changes("iPhone'ni 2 ta oldim", False, LUGAT) == [{"from": "iPhone'ni", "to": "ayfonni"}]
    assert changes("2 ta olma", read_numbers=False) == []


@pytest.mark.parametrize("namuna", NAMUNALAR, ids=_id)
def test_changes_oqilishga_mos(namuna):
    """Roʻyxatdagi har bir oʻqilish yakuniy matnda bor va oʻz oʻrnida, tartib bilan keladi."""
    joy = 0
    for farq in changes(namuna["input"]):
        topildi = namuna["expected"].find(farq["to"], joy)
        assert topildi >= 0, farq
        joy = topildi + len(farq["to"])


# ---------------------------------------------------------------- ruscha gaplar
@pytest.mark.parametrize("matn, kutilgan", [
    ("Привет! Как дела?", "Привет! Как дела?"),
    ("Мы работаем с 9:00 до 18:00 без выходных.", "Мы работаем с девяти до восемнадцати без выходных."),
    ("Скидка 20% до 31 декабря!", "Скидка двадцать процентов до тридцать первого декабря!"),
    ("В наличии 5 кг муки и 1,5 л воды", "В наличии пять килограммов муки и полтора литра воды"),
    ("Он родился в 1990 году.", "Он родился в тысяча девятьсот девяностом году."),
    ("Ассалому алайкум! Сегодня скидка 10%.", "Assalomu alaykum! Сегодня скидка десять процентов."),
    ("Bugun 5 ta mehmon keldi. Добро пожаловать!", "Bugun beshta mehmon keldi. Добро пожаловать!"),
    ("Детская одежда от 50 000 сум", "Детская одежда от пятидесяти тысяч сум"),
    ("Мебель на заказ, рассрочка 12 месяцев", "Мебель на заказ, рассрочка двенадцать месяцев"),
    *((t, t) for t in ("Лучшие цены в городе", "Ремонт квартир", "Салон красоты", "Приглашаем на работу", "Свадебные платья",
                       "Ставьте лайки", "Гарантия качества", "Продажа автомобилей", "Шиномонтаж круглосуточно", "Детский сад")),
])
def test_ruscha_gaplar(matn, kutilgan):
    assert normalize(matn) == kutilgan
    assert normalize(kutilgan) == kutilgan


@pytest.mark.parametrize("matn, kutilgan", [
    ("Она меҳрибон. Она келди.", "Ona mehribon. Ona keldi."), ("Салом, дунё!", "Salom, dunyo!"),
    ("Мен магазинда 5 марта бўлдим", "Men magazinda besh marta boʻldim"), ("Рыбаков музыка мактаби", "Ribakov muzika maktabi"),
    ("Об хаво маълумоти", "Ob xavo maʼlumoti"), ("Маданий тадбир", "Madaniy tadbir"), ("Срочно сотилади", "Srochno sotiladi"),
    ("Тиш техники керак", "Tish texniki kerak"), ("Бу машина меники", "Bu mashina meniki"), ("Янги коллекция", "Yangi kolleksiya"),
    ("Концерт программаси", "Konsert programmasi"), ("Миллий таомлар, 25 000 сум", "Milliy taomlar, yigirma besh ming soʻm"),
    ("7 В синф", "yettinchi V sinf"), ("СКИДКА 50%", "SKIDKA ellik foiz"), ("Чой, кофе, сут", "Choy, kofe, sut"),
])
def test_ozbekcha_kirill_ruscha_deb_olinmaydi(matn, kutilgan):
    assert normalize(matn) == kutilgan


def test_raqamlar_oqilmasa():
    assert normalize("5 kg олма, so'm 25%", read_numbers=False) == "5 kg olma, soʻm 25%"
    assert normalize("Цена 5 кг", read_numbers=False) == "Цена 5 кг"
