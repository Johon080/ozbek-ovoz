import pytest

from app.emotions import parse_script, strip_tags, tag_key
from app.normalize import cyr_to_lat, fix_apostrophes, normalize, num_to_words, ordinal


# ---------------------------------------------------------------- raqamlar va matn
def test_num_to_words():
    assert num_to_words(0) == "nol"
    assert num_to_words(21) == "yigirma bir"
    assert num_to_words(100) == "yuz"
    assert num_to_words(1500) == "ming besh yuz"
    assert num_to_words(2026) == "ikki ming yigirma olti"
    assert num_to_words(125000) == "yuz yigirma besh ming"
    assert num_to_words(1_000_000) == "bir million"
    assert num_to_words(-7) == "minus yetti"


def test_ordinal():
    assert ordinal("besh") == "beshinchi"
    assert ordinal("olti") == "oltinchi"
    assert ordinal("yigirma") == "yigirmanchi"
    assert ordinal("ikki ming yigirma olti") == "ikki ming yigirma oltinchi"


def test_cyrillic_and_apostrophes():
    assert cyr_to_lat("Салом дунё") == "Salom dunyo"
    assert cyr_to_lat("Ўзбекистон") == "Oʻzbekiston"
    assert cyr_to_lat("ер") == "yer"
    assert fix_apostrophes("o'zbek g'alaba ma'no") == "oʻzbek gʻalaba maʼno"


def test_normalize_dates_times_money():
    assert normalize("5-dekabr") == "beshinchi dekabr"
    assert normalize("2026-12-20") == "ikki ming yigirma oltinchi yil yigirmanchi dekabr"
    assert normalize("20.12.2026") == "ikki ming yigirma oltinchi yil yigirmanchi dekabr"
    assert normalize("soat 14:30 da") == "soat oʻn toʻrt oʻttizda"  # qoʻshimcha songa qoʻshiladi
    assert normalize("soat 9:05") == "soat toʻqqiz nol besh"
    assert normalize("Narxi 125 000 so'm") == "Narxi yuz yigirma besh ming soʻm"
    assert normalize("1.500.000 so'm") == "bir million besh yuz ming soʻm"
    assert normalize("15% chegirma") == "oʻn besh foiz chegirma"
    assert normalize("3,5 kg") == "uch yarim kilogramm"
    assert normalize("$20") == "yigirma dollar"


def test_amounts_are_not_phone_numbers():
    assert normalize("Qarz: 125 000 000 so'm") == "Qarz: yuz yigirma besh million soʻm"
    assert normalize("12500000 so'm") == "oʻn ikki million besh yuz ming soʻm"


def test_phone_numbers():
    out = normalize("Tel: +998 90 123 45 67")
    assert out.startswith("Telefon: plyus toʻqqiz yuz toʻqson sakkiz, toʻqson, yuz yigirma uch, qirq besh, oltmish yetti")
    assert normalize("90 005 12 34").startswith("toʻqson, nol nol besh")


def test_read_numbers_off():
    assert normalize("2026-yil", read_numbers=False) == "2026-yil"


# ---------------------------------------------------------------- emotsiya teglari
def test_parse_emotions_events_reset():
    s = parse_script("[pichirlab] Salom [kulgi] qalaysiz? [/] Yaxshi")
    kinds = [(x.kind, x.text, x.emotion) for x in s.segments]
    assert kinds == [("text", "Salom", "pichirlab"), ("event", "kulgi", "pichirlab"),
                     ("text", "qalaysiz?", "pichirlab"), ("text", "Yaxshi", None)]


def test_aliases_and_case():
    assert tag_key("Shivirlab") == "pichirlab"
    assert tag_key("BAQIRIB") == "baqirib"
    assert tag_key("qo'rqib") == "qorqib"
    assert tag_key("oddiy") == "/"
    s = parse_script("[Baqirib] Diqqat!")
    assert s.segments[0].emotion == "baqirib"


def test_pauses():
    s = parse_script("Bir [pauza 1.5s] ikki [pauza 300ms] uch [pauza 2] tort [tin]")
    pauses = [x.ms for x in s.segments if x.kind == "pause"]
    assert pauses == [1500, 300, 2000, 700]


@pytest.mark.parametrize("tag, ms", [("[pauza 1,5 soniya]", 1500), ("[pauza 30]", 30000), ("[pauza 15s]", 15000), ("[pauza 1 daqiqa]", 60000),
                                     ("[pauza: 2s]", 2000), ("[pauza2]", 2000), ("[pauza=0.5]", 500), ("[pauza 300]", 300),
                                     ("[\u043f\u0430\u0443\u0437\u0430 2 \u0441\u0435\u043a]", 2000), ("[pauza 5 daqiqa]", 60000)])
def test_pause_length_is_understood_as_written(tag, ms):
    s = parse_script(f"Bir {tag} ikki")
    assert [x.ms for x in s.segments if x.kind == "pause"] == [ms] and not s.unknown


def test_unclear_pause_is_reported():
    s = parse_script("Bir [pauza ozgina] ikki")
    assert [x.ms for x in s.segments if x.kind == "pause"] == [700]
    assert s.unknown == [{"tag": "[pauza ozgina]", "line": 0, "suggest": "pauza 1s"}]


def test_tags_work_in_cyrillic():
    """Kirillcha matnga teglar ham kirillcha yoziladi."""
    s = parse_script("[\u043f\u0438\u0447\u0438\u0440\u043b\u0430\u0431] \u0416\u0438\u043c! [\u043a\u0443\u043b\u0433\u0438] \u0412\u043e\u0439. [\u0428\u0438\u0432\u0438\u0440\u043b\u0430\u0431] \u041a\u0435\u043b.")
    assert [(x.kind, x.emotion or x.text) for x in s.segments if x.kind != "text" or x.emotion][0] == ("text", "pichirlab")
    assert "kulgi" in [x.text for x in s.segments if x.kind == "event"] and not s.unknown


def test_emotion_lasts_until_end_of_line():
    s = parse_script("[xursand] Birinchi qator\nIkkinchi qator")
    assert [x.emotion for x in s.segments if x.kind == "text"] == ["xursand", None]
    assert any(x.kind == "pause" for x in s.segments) is False  # bo'sh qator yo'q - pauza ham yo'q


def test_unknown_tag_is_reported_and_never_spoken():
    s = parse_script("Salom [pichrlab] dunyo [abrakadabra] <foo>\n[giggles] Voy <laugh>!")
    assert [u["tag"] for u in s.unknown] == ["[pichrlab]", "[abrakadabra]", "<foo>"]
    assert [u["suggest"] for u in s.unknown] == ["pichirlab", "", ""]
    assert " ".join(x.text for x in s.segments if x.kind == "text") == "Salom dunyo Voy !"
    assert [x.text for x in s.segments if x.kind in ("event", "raw")] == ["qiqirlash", "<laugh>"]


def test_dialog_mode():
    s = parse_script("Ali: Salom!\nVali: [xursand] Assalomu alaykum\n\nAli: Qalaysiz?", dialog=True)
    assert s.speakers == ["Ali", "Vali"]
    texts = [(x.speaker, x.text, x.emotion) for x in s.segments if x.kind == "text"]
    assert texts == [("Ali", "Salom!", None), ("Vali", "Assalomu alaykum", "xursand"), ("Ali", "Qalaysiz?", None)]
    assert any(x.kind == "pause" for x in s.segments)


def test_dialog_ignores_times_and_known_filter():
    s = parse_script("Soat 14:30 da keling", dialog=True)
    assert s.speakers == []
    s = parse_script("Narxi: 100 ming\nAli: ha", dialog=True, known_speakers={"Ali"})
    assert s.speakers == ["Ali"]


def test_strip_tags():
    assert strip_tags("[kulib] Salom [pauza 1s] dunyo") == "Salom dunyo"
