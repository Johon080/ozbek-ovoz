"""Ikki xil talaffuz: diktorcha (yozilganidek) va toshkentcha (jonli suhbatdagidek), matndan tayyor audiogacha."""
import asyncio
import hashlib
import json
import time

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app import listen
from app.config import settings
from app.library import library
from app.normalize import normalize
from app.talaffuz import aytilishi, farqlar
from app.tts import ALL_ENGINES, gemini, make_plan
from app.tts import ear
from app.tts.plan import reading_changes
from conftest import FakeStudio
from test_studio_api import TEXT, make, start, wait

ENGINE = ALL_ENGINES["gapiring"]
TAYYOR = "\u02bb"


def say(text, own=()):
    return aytilishi(normalize(text, True, None), "toshkent", own).replace(TAYYOR, "'")


@pytest.mark.parametrize("written, spoken", [
    ("Men ham keldim, menga ayting.", "Manam keldim, manga ayting."),
    ("Do'stlar, bolalarni bog'chalarga olib keldilar.", "Do'stlar, bolalarni bog'chalarga opkeldilar."),
    ("Bizning do'konimizning narxlari arzon.", "Bizni do'konimizni narxlari arzon."),
    ("Kerak emas, yaxshi emas.", "Keremas, yaxshimas."),
    ("Sotib olyapsizmi? Olib ketdim, olib borasiz.", "Sotvolvosizmi? Opketdim, oborasiz."),
    ("U ishlayapti, men yozyapman, ular gaplashmoqda.", "U ishlavotti, man yozvomman, ular gaplashvotti."),
    ("Kelayotgan mijozlar, qilayotganingiz.", "Kelvotgan mijozlar, qilvotganingiz."),
    ("Kelsangiz, narsangiz, ismingiz, uyingizga.", "Kelsangiz, narsangiz, ismingiz, uyingizga."),
    ("Xohlaysizmi? Bilmaydi.", "Xohlaysizmi? Bilmaydi."),
    ("Katta chegirma, eng kattasi, kattalarga.", "Kotta chegirma, eng kottasi, kottalarga."),
    ("Shunday qilib, qanday narx?", "Shunaqa qilib, qanaqa narx?"),
    ("Aytgan edim, qilmoqchi edim.", "Aytgandim, qilmoqchidim."),
    ("Yozib yuboring, tashlab yubordi.", "Yozib yuboring, tashlab yubordi."),
    ("O'zingiz ham, ular ham.", "O'zingizam, ularam."),
    ("Uning uyi, ularning ishi.", "Uni uyi, ularni ishi."),
    ("Kampir yig'lar edi, chol ishlar edi, ular do'stlar edi.", "Kampir yig'lardi, chol ishlardi, ular do'stlardi."),
    ("Olib kelganlar edi, kattalar emas.", "Opkelganlardi, kottalarmas."),
    ("Uyni tozalayotgan, devorni o'lchayotgan, sovuqdan titrayotgan edi.", "Uyni tozalavotgan, devorni o'lchavotgan, sovuqdan titravotgandi."),
    ("Tuzalayotgan, bo'layotgan, yuksaltayotgan, tortayotgan.", "Tuzalvotgan, bo'lvotgan, yuksaltvotgan, tortvotgan."),
    ("Kelayapti, qilayapman, chidayapti, o'ynayapti.", "Kelvotti, qilvomman, chidavotti, o'ynavotti."),      # ko'pchilik shunday yozadi
    ("Shifokor bo'lib ishlaydi, ega bo'lib oldi.", "Shifokor bo'lib ishlaydi, ega bo'lib oldi."),
    ("Senlar ham kelinglar, chapga bursangiz.", "Sanlaram kelinglar, chapga bursangiz."),
    ("Men-ku bilaman, sen-chi?", "Man-ku bilaman, san-chi?"),
    ("Mahallangiz, reklamangiz, narsangiz.", "Mahallangiz, reklamangiz, narsangiz."),
    ("Kvartirangiz, opachangiz, buyurtmalaringiz.", "Kvartirangiz, opachangiz, buyurtmalaringiz."),
    ("Domlalar, villalar, katta-katta binolar.", "Domlalar, villalar, kotta-kotta binolar."),
    ("Qidirayotgan, to'xtayotgan, silayotgan, ko'mayotgan.", "Qidirvotgan, to'xtavotgan, silavotgan, ko'mvotgan."),
    ("Yozib turmoqda edi, kelmoqda ekan.", "Yozib turvotgandi, kelvotgan ekan."),
    ("Men ham sen ham boramiz.", "Manam sanam boramiz."),                                      # juft "ham" - faqat "ham u, ham bu"da
    ("Arzon ham emas, kerak ham emas.", "Arzonammas, kere ham emas."),
    ("Narxi ham, sifati ham yaxshi.", "Narxiyam, sifatiyam yaxshi."),
    ("Jahon chempioni bo'lib qaytdi, qo'shni bo'lib qoldik, xursand bo'lib berdi.",
     "Jahon chempioni bo'lib qaytdi, qo'shni bo'lib qoldik, xursand bo'lib berdi."),
    ("Sovg'a olib kelingan, uyga olib chiqib qo'ying, olib borgim keldi.", "Sovg'a opkelingan, uyga opchiqib qo'ying, oborgim keldi."),
    ("Olib qo'y dedi. Olib bor uyga.", "Opqo'y dedi. Obor uyga."),
    ("O'qib yuboring, haydab yubordi, so'rab yuboraman.", "O'qib yuboring, haydab yubordi, so'rab yuboraman."),
    ("Film qiziq emas, u yosh emas.", "Film qiziqmas, u yoshmas."),
    ("U ham keldi, MEN ham.", "Uyam keldi, MANAM."),
])
def test_everyday_speech(written, spoken):
    assert say(written) == spoken
    assert say(spoken) == spoken                                   # eshitilgan matn ham shu qoidadan o'tadi: ikkinchi marta buzilmasin


@pytest.mark.parametrize("same", [
    "Hamma chunki juda agar boshqa masalan sizga sizni.", "Ham arzon, ham sifatli.", "Dollar kursi, dengiz bo'yi.",
    "Foydalaning, o'rganing, tinglang.", "Bo'lar gap bo'ldi.", "Talab yubordi, sabab bo'ldi.", "Qanday desam ekan.", "Ko'paydi, kuchaydi.",
    "Kelgandayman, bilgandaysiz.", "Ishlamayapti.",
    "O'n ikki oyga bo'lib to'lang, foizsiz!", "Bo'lib to'lash mumkin.", "Olmani ikkiga bo'lib yedi, teng bo'lib oldi.",      # "bo'p" - faqat "bo'lmoq"dan
    "Pari Sen-Jermen yutdi.", "O'rgimchak-men, Old Spice For Men.",                                                     # nom va brend
    "Polar, Angular, Stellar, Caterpillar, Velar.", "Salar kanali.", "Spinning, Manning, Browning.",
    "Pulni Habib yubordi, Najib yuborgan.", "Raqib yubordi.",
    "Qiz jilmaydi, bola iljaydi, talab zo'raydi, yuzi kichraydi.", "Bo'lsaydi, qilsaydi.",
    "Kiringiz, o'tiringiz, xavotir olmangiz, yashangiz, qarangiz, tinglangiz.", "Chekining, cho'mining, isining, silkining.",
    "Bola uxlar ekan, qiz o'ylar ekan.", "Kitob olib kelajak haqida o'yladi.", "Axlatni olib chiqindi qutisiga tashladi.",
    # notanish yoki boshqa ma'nodagi so'z: qisqartirilsa ma'nosi o'zgaradi
    "Tomoqda og'riq, barmoqda uzuk, tarmoqda uzilish, muzqaymoqda, qamoqda edi.", "Qozon qaynoqda.",
    "Logining va parol, o'yining zo'r, matning tayyor, jiyaning keldi, qo'shning uyda, taqining, artining!", "Molekular, perpendikular, Interstellar, kardiovaskular.", "Yulduz charaqlar, bola emaklar, suv toshar, ko'prik buzilar.",
    "Changiz, Mehrangiz va Zarrangiz.", "Kattaxo'jayev, Kattabog', Katta Qo'rg'on.", "Sen Pol, Parijdagi Sen daryosi.",
    "Nivea Men, for men.", "Pul to'lang, kitob o'qingiz, yuk tashingiz.", "Baho qulaydi, daraxt quladi.",
    "Bu tush emas, hali kech emas, qornim och emas.", "Dam olib ketdi, nafas olib chiqdi, qasos olib keldi.",
    "Nonni bo'lib bering, gapimni bo'lib qo'ydi, foizsiz bo'lib beriladi.", "Bo'lib beramiz!",
    "Gulni olib Borijonga berdi, sotib Olmazordan ketdi, sotib olmaxonday yashadi.", "Olib bor kuchi bilan ketdi, olib kir mashinasiga soldi.",
    "Olib chiqish eshigi, olib kelishuv bo'yicha.", "Ismi Olmas edi, tog'am Habib yubordi, Tolib yubordi.", "Sizga atab yubordi.", "Pulni adashib yuboribdi, qaytib yubormang.",
    "Boshlar-boshlamas, ishlar-ishlamas.", "Telefon arzon, ham sifatli.", "Telefonim ham arzon, ham sifatli.",
])
def test_words_that_stay_as_written(same):
    assert say(same) == same


def test_numbers_money_and_dates_are_never_touched():
    numbers = [*range(0, 130), *range(200, 2000, 97), 5000, 25_000, 527_000, 1_000_000, 2_350_400, 5_000_000_000]
    for n in numbers:
        for text in (f"Narxi {n} so'm.", f"{n}%", f"{n}-uy", f"{n} dollar"):
            plain = normalize(text, True, None)
            assert aytilishi(plain, "toshkent") == plain, text
    for text in ("26-dekabr soat 14:30 da", "+998 90 123 45 67", "12.05.2027", "1/2 qism", "XXI asr"):
        plain = normalize(text, True, None)
        assert aytilishi(plain, "toshkent") == plain, text


def test_announcer_reads_as_written():
    text = "Men ham do'stlar bilan kelyapman, kerak emas."
    assert aytilishi(text, "diktor") == aytilishi(text, None) == aytilishi(text, "boshqa") == text
    assert farqlar(text, "diktor") == farqlar(text, None) == []


def test_own_dictionary_wins():
    assert say("Men ham keldim, do'stlar.", ["men ham"]) == "Men ham keldim, do'stlar."
    rows = reading_changes("Men ham keldim, menga ayting!", True, {"Men ham": "Men ham"}, None, "toshkent")
    assert [(r["from"].replace(TAYYOR, "'"), r["to"].replace(TAYYOR, "'")) for r in rows] == [("menga", "manga")]
    voices = asyncio.run(ENGINE.voices())
    plan = make_plan("Men ham keldim.", voices, "f1", lexicon={"men ham": "men ham"}, dialect=ENGINE.dialect, talaffuz="toshkent")
    assert plan.units[0].text.lower() == "men ham keldim."


def test_capitals_and_line_breaks_stay():
    assert say("DO'STLAR!\nMen Ham boraman") == "DO'STLAR!\nManam boraman"
    assert say("KERAK EMAS") == "KEREMAS"
    for text in ("AQSH ham keldi.", "9-B emas, 9-A."):                                         # harflab o'qiladi: keyingi so'z qo'shilmaydi
        assert aytilishi(text, "toshkent") == text
    assert aytilishi("BU AQSH HAM EMAS", "toshkent") != "BU AQSH HAM EMAS"                     # hammasi bosh harfda - bu oddiy baland yozuv


def test_unknown_words_are_left_alone():
    """O'zagi ro'yxatda bo'lmagan so'z yozilganicha qoladi: adabiy o'qilishi har doim to'g'ri."""
    for word in ("blorayotgan", "prostaydi", "Shrekning uyi"):
        assert aytilishi(word, "toshkent") == word.replace("ning", "ni"), word


def test_strange_text_is_quick():
    """Tugamaydigan so'z yoki bitta so'zning minglab takrori sahifani to'xtatib qo'ymaydi."""
    began = time.time()
    for text in ("ishlash" * 3000, "o'tir" * 4000 + "lar", "lantir" * 3000 + "ingiz", "ham " * 20000, "olib " * 20000, "u ham, ham " * 5000):
        aytilishi(text, "toshkent")
    assert time.time() - began < 10


def test_preview_shows_words_and_numbers_together():
    rows = {r["from"].replace(TAYYOR, "'"): r["to"].replace(TAYYOR, "'") for r in
            reading_changes("Men ham oldim, 25 000 so'm ekan. MFY binosida!", True, None, ENGINE.dialect, "toshkent")}
    assert rows["Men ham"] == "Manam" and rows["25 000 so'm"] == "yigirma besh ming so'm"
    assert rows["MFY"] == "mahalla fuqarolar yig'ini" and len(rows) == 3          # bitta yozuv - bitta qator, oxirgi aytilishi bilan


def test_plan_picks_the_manner_that_suits_the_pronunciation():
    voices = asyncio.run(ENGINE.voices())

    def unit(voice, talaffuz, style=None):
        return make_plan("Men ham keldim.", voices, voice, dialect=ENGINE.dialect, talaffuz=talaffuz, style=style).units[0]
    assert unit("f1", None).emotion == ENGINE.default_style and unit("f1", None).text == "Men ham keldim."
    assert unit("f1", "diktor").emotion == unit("m1", "diktor").emotion == "narrator-news" and unit("f1", "diktor").text == "Men ham keldim."
    assert unit("f1", "toshkent").emotion == "emotional-friendly" and unit("f1", "toshkent").text == "Manam keldim."
    assert unit("m1", "toshkent").emotion == unit("m1-yogon", "toshkent").emotion == "assistant-cheerful"      # effekt - o'sha ovozning o'zi
    assert unit("f1", "diktor", "narrator-tale").emotion == "narrator-tale"                                    # tanlangan uslub ustun
    saida = make_plan("Men ham keldim.", voices, "saida", dialect=ENGINE.dialect, talaffuz="diktor")
    assert saida.units[0].emotion is None and not saida.flat                                                   # hech kim uslub so'ramagan
    assert make_plan("Men ham.", voices, "saida", dialect=ENGINE.dialect, talaffuz="diktor", style="narrator-tale").flat == ["Saida"]


def test_nothing_changes_for_programs_that_do_not_send_it():
    """Tashqi dastur talaffuz yubormaydi: matn, uslub va kalitlar avvalgidek - eski audiolarning gaplari topiladi."""
    voices = asyncio.run(ALL_ENGINES["gemini"].voices())
    keys = lambda t=None: [u.key for u in make_plan(TEXT, voices, "Kore", salt="gemini", talaffuz=t).units]  # noqa: E731
    assert keys()[0] == hashlib.sha1("\x1f".join(["gemini", "Kore", "", "Assalomu alaykum, aziz mijozlar!"]).encode()).hexdigest()[:16]
    assert keys("diktor") == keys() and keys("toshkent")[0] == keys()[0] and keys("toshkent")[1] != keys()[1]      # "katta" - "kotta", birinchi gap bir xil aytiladi


def test_google_gets_the_words_but_no_acting_advice():
    """"Diktordek o'qi", "toshkentchasiga gapir" degan ko'rsatma sinovda faqat pauzani ko'paytirgan va so'zlarni noaniq qilgan."""
    voices = asyncio.run(ALL_ENGINES["gemini"].voices())
    for talaffuz, first in (("diktor", "Men ham"), ("toshkent", "Manam")):
        units = make_plan("Men ham keldim. Bugun chegirma bor, shoshiling!", voices, "Kore", salt="gemini", talaffuz=talaffuz).units
        part, = gemini.build_body(units, list(range(len(units))))["contents"][0]["parts"]
        assert part["text"].startswith(first) and "speechMetadata" not in part


# ====================================================================== eshitib tekshirish
def heard(text):
    return [listen.Word(w, n * 0.4) for n, w in enumerate(text.split())]


def test_both_ways_of_saying_are_right():
    """Tinglovchi "manam"ni "men ham" deb yozishi ham, eshitganicha yozishi ham mumkin: ikkalasi ham xato emas."""
    spoken = "Manam bolalaga sovg\u02bba opketdim, keremas dema."
    for said in ("Men ham bolalarga sovg'a olib ketdim, kerak emas dema.", spoken, "Manam bolalarga sovg'a opketdim, kerak emas dema."):
        lost, extra, _ = listen.compare(spoken, heard(said), "toshkent")
        assert not lost and not extra, (said, lost, extra)
    lost, _, _ = listen.compare(spoken, heard("Manam bolalaga opketdim, keremas dema."), "toshkent")
    assert lost                                                                                               # tushib qolgan so'z baribir topiladi
    assert not ear.judge(spoken, "men ham bolalarga sovg'a olib ketdim kerak emas dema", "toshkent").faults


# ====================================================================== sayt
@pytest.fixture
def google(monkeypatch):
    s = FakeStudio()
    monkeypatch.setattr(gemini, "request_audio", s.request)
    monkeypatch.setattr(listen, "hear", s.hear)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "k1")
    return s


@pytest.fixture
def client(google, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    with TestClient(main.app) as c:
        yield c


def test_request_is_checked_saved_and_reread_the_same_way(client, google):
    assert start(client, talaffuz="xorazm").status_code == 422
    assert client.post("/api/check", json={"text": "Men ham keldim.", "engine": "gemini", "voice": "Kore", "talaffuz": "toshkent"}).json()["changes"] \
        == [{"from": "Men ham", "to": "Manam"}]
    res = make(client, talaffuz="toshkent", text="Men ham keldim, menga ayting!\nBugun do'konda katta chegirma boshlandi.\nSizni kutamiz!")
    assert res["request"]["talaffuz"] == "toshkent" and [x["text"] for x in res["lines"]][0] == "Men ham keldim, menga ayting!"      # subtitr - yozilganidek
    calls = len(google.bodies)
    again = wait(client, start(client, **{**res["request"], "base": res["id"], "redo": [res["lines"][0]["key"]]}).json()["id"])["result"]
    assert again["fresh"] == 1 and len(google.bodies) == calls + 1
    asked = "".join(p["text"] for p in google.bodies[-1]["contents"][0]["parts"])
    assert asked.startswith("Manam keldim")


def test_audio_made_before_the_choice_keeps_its_old_reading(client, google):
    """Yangilanishdan oldingi audioda "talaffuz" yozilmagan: bitta gapi qayta o'qilsa, qolgani o'zgarmaydi."""
    old = make(client)
    path = next(library.root.rglob("meta.json"))
    meta = json.loads(path.read_text(encoding="utf-8"))
    assert meta["request"].pop("talaffuz", 0) is None
    path.write_text(json.dumps(meta), encoding="utf-8")
    request = {k: v for k, v in old["request"].items() if k != "talaffuz"}
    new = wait(client, start(client, **{**request, "base": old["id"], "redo": [old["lines"][1]["key"]]}).json()["id"])["result"]
    assert new["fresh"] == 1 and [x["key"] for x in new["lines"]] == [x["key"] for x in old["lines"]]
    assert new["request"]["talaffuz"] is None


def test_page_learns_which_manner_works_by_default(client):
    got = client.get("/api/voices?engine=gapiring").json()
    assert got["speech"]["diktor"] == {"": "narrator-news"} and {t["key"] for t in got["styles"]} >= {"narrator-news", "emotional-friendly", "assistant-cheerful"}
    assert client.get("/api/voices?engine=gemini").json()["speech"] == {}
