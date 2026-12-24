"""Lokal modelning nozik joylari (app/tts/breath.py) va "quloq" (app/tts/ear.py): modellarning o'zi kerak emas."""
import asyncio
import threading
from types import SimpleNamespace

import numpy as np
import pytest

from app import listen
from app.config import settings
from app.normalize import normalize
from app.tts import ALL_ENGINES, breath, ear, make_plan, reading_changes
from app.tts import gapiring as g
from app.tts.base import RATE, Unit

ENGINE = ALL_ENGINES["gapiring"]


def tone(*parts, seed=1):
    """Sun'iy nutq: musbat son - shuncha soniya bo'g'inlar, manfiy - jimlik."""
    rng, out = np.random.default_rng(seed), []
    for seconds in parts:
        n = int(abs(seconds) * RATE)
        if seconds < 0:
            out.append(np.zeros(n, np.float32))
            continue
        t = np.arange(n) / RATE
        f = np.interp(t, np.arange(0, seconds + 0.2, 0.12), rng.uniform(130, 260, len(np.arange(0, seconds + 0.2, 0.12))))
        phase = 2 * np.pi * np.cumsum(f) / RATE
        color = np.interp(t, np.arange(0, seconds + 0.2, 0.12), rng.uniform(0, 1, len(np.arange(0, seconds + 0.2, 0.12))))
        soft = np.minimum(1, np.minimum(np.arange(n), np.arange(n)[::-1]) / (0.03 * RATE))              # keskin boshlanib uzilmaydi
        out.append((soft * (0.2 * np.sin(phase) + 0.2 * color * np.sin(5 * phase) + 0.2 * (1 - color) * np.sin(11 * phase))).astype(np.float32))
    return np.concatenate(out)


# ====================================================================== urg'u, qisqartma, bo'laklash
@pytest.mark.parametrize("text, said", [
    ("Bu juda MUHIM masala.", "Bu juda, muhim masala."),
    ("SHOSHILING! Aksiya FAQAT bugun.", "Shoshiling! Aksiya, faqat bugun."),
    ("Bugun HECH KIM kelmadi.", "Bugun, hech kim kelmadi."),                 # yonma-yon ikki so'z - bitta urg'u
    ("Uni TEZ-TEZ yuvib turing.", "Uni, tez-tez yuvib turing."),
    ("Yangi uzum va OLMA keldi.", "Yangi uzum va olma keldi."),              # "va, olma" deyilmaydi
    ("Narxi yigirma BESH ming.", "Narxi yigirma besh ming."),                # son o'rtasida to'xtalmaydi
    ("Keling, OSH yeymiz.", "Keling, osh yeymiz."),
    ("Hamma TINCH, KONTRAKT tayyor.", "Hamma, tinch, kontrakt tayyor."),
    ("BMT, DTM va AQSHNING QR-kodi, USB-C.", "BMT, DTM va AQSHNING QR-kodi, USB-C."),      # qisqartma harflab o'qiladi
])
def test_capitals_become_an_emphasis(text, said):
    assert breath.stress(text) == said


def test_words_the_model_breaks_are_written_differently():
    assert breath.respell("Sizga sihat-salomatlik tilaymiz") == "Sizga sixat salomatlik tilaymiz"
    assert breath.respell("INN raqami, VIP xona") == "i en en raqami, vip xona" and breath.respell("innovatsiya") == "innovatsiya"


def test_unclear_acronyms_are_said_in_full_and_shown():
    """"QQS" harflab tushunarsiz chiqadi: to'liq aytiladi, "Qanday o'qiladi"da ko'rinadi, foydalanuvchi o'zgartira oladi."""
    voices = asyncio.run(ENGINE.voices())
    read = lambda text, **k: " ".join(u.text for u in make_plan(text, voices, "f1", dialect=ENGINE.dialect, **k).units)
    assert "qo\u02bbshilgan qiymat solig\u02bbi" in read("Narxi QQS bilan.") and "yakka tartibdagi tadbirkor" in read("\u042f\u0422\u0422 \u043e\u0447\u0438\u0448")
    assert read("Bu qqs emas, xk ham emas.") == "Bu qqs emas, xk ham emas."                              # faqat bosh harfda
    assert "ku-ku-es" in read("Narxi QQS bilan.", lexicon={"QQS": "ku-ku-es"})                             # o'zi yozgani ustun
    assert any("qiymat solig\u02bbi" in c["to"] for c in reading_changes("Narxi QQS bilan.", dialect=ENGINE.dialect))
    google = make_plan("Narxi QQS bilan.", [], "Kore").units[0].text
    assert "qiymat" not in google and not reading_changes("Narxi QQS bilan.")                              # Google uni o'zi o'qiydi


def test_long_sentence_is_given_in_breaths():
    words = ("Bugun ertalab bozorga borib " + "yangi uzilgan olma va anor olib keldim lekin non olishni unutibman " * 6).strip()
    many = f"Hisobda {normalize('4 567 890')} so\u02bbm bor, " + words + ". Rahmat."
    for text in (words, many):
        got = breath.pieces(text)
        assert len(got) > 1 and max(map(len, got)) <= breath.USUAL[1]
        assert "".join(listen.letters(p) for p in got) == listen.letters(text)                             # bitta ham so'z yo'qolmaydi
    assert not any(p.split()[-1].strip(",") in ("million", "yuz", "ming") for p in breath.pieces(many)[:-1])          # son bo'linmaydi
    assert breath.pieces("Salom. Yaxshimisiz?") == ["Salom. Yaxshimisiz?"] and breath.pieces(" ") == []
    tale = "Bir bor ekan, bir yo\u02bbq ekan. " * 9
    assert len(breath.pieces(tale, "narrator")) < len(breath.pieces(tale))                                 # hikoyada nafas uzunroq


def test_pieces_are_joined_with_a_short_breath():
    a, b = tone(-0.1, 1.0, -0.6), tone(-0.3, 0.8, -0.5, seed=2)
    x = breath.join([a, b], ["Birinchi yarmi,", "ikkinchi yarmi."])
    assert 2.4 < len(x) / RATE < 2.75                                                                      # orada 0,12 + chetlari
    assert len(breath.join([a, b], ["Bitta gap.", "Yana gap."])) - len(x) == int(0.4 * RATE) - int(0.12 * RATE)
    assert breath.join([a], ["bir"]) is a and len(breath.join([], [])) == 0


# ====================================================================== gap qayerda tugadi
def test_model_ending_signs_are_overheard():
    seen, inner = [], SimpleNamespace(_main=lambda sequence, *rest: (seen.append(rest), -6.5, "holat"))
    signs = breath.watch(SimpleNamespace(_tts=inner))
    assert inner._main(np.zeros((1, 0, 32)), "matn")[2] == "holat" and signs == []                          # tayyorgarlik qadam emas
    inner._main(np.zeros((1, 1, 32)), "a")
    assert signs == [-6.5] and len(seen) == 2 and breath.watch(SimpleNamespace()) == []                    # paket ichi boshqacha bo'lsa ham ishlayveradi


def signs(seconds, *peaks, low=-14.0):
    """Modelning "tugadi" qiymatlari: hamma joyda past, peaks - (soniya, qiymat)."""
    out = [low] * int(seconds / breath.STEP + 1)
    for at, value in peaks:
        out[int(at / breath.STEP) + 1] = value
    return out


@pytest.mark.parametrize("text, parts, peaks, end", [
    ("Kafolat ikki yil.", (-0.1, 1.2, -0.4), [(1.4, -6.0)], 1.3),                      # tugadi, model davom etmoqchi
    ("Kafolat ikki yil.", (-0.1, 1.2, -0.25, 0.7, -0.4), [(1.4, -6.0)], 1.3),          # o'zidan so'z qo'shgan: shu joydan kesiladi
    ("Kafolat ikki yil.", (-0.1, 0.5, -0.2), [], None),                                # hali yarmi ham aytilmagan
    ("Mahsulot omborda mavjud, shoshiling!", (-0.1, 1.25, -0.45), [(1.5, -6.0)], None),         # vergulda jim turibdi: yana so'z bor
    ("Mahsulot omborda mavjud, shoshiling!", (-0.1, 1.25, -0.4, 0.55, -0.4), [(1.5, -6.0), (2.4, -6.0)], 2.3),
    ("U uyga ketib qolibdi.", (-0.1, 1.05, -0.15), [(1.25, -8.0)], None),              # "-ibdi" oldida og'iz yumuq: bu oxiri emas
    ("Umumiy summa ellik ikki ming to'rt yuz so'm.", (-0.1, 3.1, -0.25), [], None),              # "ming"dan keyin nafas: summa kesilmasin
    ("Umumiy summa ellik ikki ming to'rt yuz so'm.", (-0.1, 1.5, -0.45), [(1.7, -6.5)], None),
    ("Umumiy summa ellik ikki ming to'rt yuz so'm.", (-0.1, 3.8, -0.25), [(4.0, -6.0)], 3.9),
])
def test_end_of_a_short_sentence_is_found(text, parts, peaks, end):
    x = tone(*parts)
    got = breath.said(x, text, g.length(text, "assistant-neutral"), signs(len(x) / RATE, *peaks))
    assert got == end if end is None else abs(got - end) < 0.08


def drone(seconds):
    """"Mmmm": ohangi ham, bo'yog'i ham o'zgarmaydi."""
    t = np.arange(int(seconds * RATE)) / RATE
    return (sum(np.sin(2 * np.pi * 180 * k * t) / k ** 2 for k in range(1, 30)) * 0.2 + np.random.default_rng(3).normal(0, 1e-3, len(t))).astype(np.float32)


def test_humming_is_heard():
    assert breath.hum(tone(2.5)) < breath.HUM < breath.hum(np.concatenate([tone(1.0), drone(0.8), tone(0.5)]))
    assert breath.hum(np.zeros(100, np.float32)) == 0.0


def test_usual_length_follows_text_style_and_pace():
    base = g.length("Bugun havo juda yaxshi bo\u02bbladi.", "assistant-neutral")
    assert 1.3 < base < 2.4 and g.length("Bugun, havo juda yaxshi, bo\u02bbladi.", "assistant-neutral") > base + 0.5
    assert g.length("Bugun havo juda yaxshi bo\u02bbladi.", "narrator-tale") > 1.7 * base
    assert g.length("Bugun havo juda yaxshi bo\u02bbladi.", "assistant-neutral", "tez") < 0.85 * base
    assert g.length("BMT va DTM", "assistant-neutral") > g.length("bmt va dtm", "assistant-neutral") + 0.3              # har harfi bo'g'in


# ====================================================================== nuqsonli o'qish qayta o'qiladi
def read(text, takes, monkeypatch, heard=None, voice="f1"):
    """_read ni navbatdagi tayyor "o'qishlar" bilan ishlatadi. heard - quloq har safar nima eshitgani."""
    asked, notes = [], iter(heard or ())
    monkeypatch.setattr(ENGINE, "_prepare", lambda unit: "f1")
    for how in ("say", "among"):
        monkeypatch.setattr(ENGINE.speaker, how, lambda text, voice, style, pace, seed, stop: asked.append(seed) or takes[len(asked) - 1])
    monkeypatch.setattr(ENGINE.store, "folder", lambda quality: "papka" if quality == "quloq" and heard else None)
    monkeypatch.setattr(ENGINE.speaker, "hear", lambda folder, x, text, talaffuz: ear.judge(text, next(notes)))
    return ENGINE._read([Unit([], text, text, voice, "assistant-neutral")], True, threading.Event())[0], len(asked)


def test_too_long_too_short_and_humming_takes_are_read_again(monkeypatch):
    text = "Bugun havo juda yaxshi bo\u02bbladi."
    good, long, brief_ = tone(-0.1, 2.3, -0.5), tone(-0.1, 6.5, -0.5), tone(-0.1, 0.5, -0.5)
    hummed = np.concatenate([tone(-0.1, 1.3), drone(0.9), tone(-0.5)])
    for bad, fault in ((long, g.LENGTH), (brief_, g.LENGTH), (hummed, g.HUM)):
        clip, count = read(text, [bad, good], monkeypatch)
        assert count == 2 and not clip.faults
        clip, count = read(text, [bad] * 6, monkeypatch)
        assert count == 6 and fault in clip.faults                                                         # tuzalmasa foydalanuvchiga aytiladi
    clip, count = read("Voooooy, bunchalik chiroyli!", [hummed] * 6, monkeypatch)
    assert not {g.HUM, g.LENGTH} & set(clip.faults)                                                         # cho'ziq tovush matnning o'zida bor


# ====================================================================== quloq
@pytest.mark.parametrize("text, heard, faults, doubt", [
    ("Mahsulot omborda mavjud, shoshiling!", "Mahsulot omborda mavjud, shoshiling.", [], False),
    ("Mahsulot omborda mavjud, shoshiling!", "Mahsulot omborda mavjud", [listen.LOST], True),
    ("Kafolat ikki yil.", "Kafolat ikki yil davomida beriladi.", [ear.EXTRA], True),
    ("Yigirma oltinchi dekabr kuni uchrashamiz.", "26-dekabr kuni uchrashamiz", [], False),                 # tinglovchi o'zicha yozadi
    ("Yigirma birinchi asr boshlandi.", "XXI asr boshlandi", [], False),
    ("Quyoncha o\u02bbrmonga yugurib ketibdi.", "quyoncha oʻrmonga yugurib ketibdi", [], False),
    ("Yangi iPhone keldi.", "Yangi ayfon keldi", [], False),
    ("Uchrashguncha, xayr.", "Uchrashguncha h", [listen.LOST], True),                                       # oxirgi qisqa so'z yeyilgan
    ("Omborda bor, ha.", "Omborda bor", [], True),                                                          # bir bo'g'in: yana bir marta o'qib ko'riladi
    ("Olma, anor va uzum oldim.", "Sariq qovun bilan tarvuz edi", None, True),
])
def test_what_was_heard_is_compared_with_the_text(text, heard, faults, doubt):
    got = ear.judge(text, heard)
    assert got.doubt == doubt and (got.faults if faults is None else got.faults == faults)


def test_heard_fault_is_read_again(monkeypatch):
    text, good = "Mahsulot omborda mavjud, shoshiling!", tone(-0.1, 1.9, -0.3, 0.7, -0.5)
    clip, count = read(text, [good] * 6, monkeypatch, ["Mahsulot omborda mavjud", text])
    assert count == 2 and not clip.faults and not clip.missing
    clip, count = read(text, [good] * 6, monkeypatch, ["Mahsulot omborda mavjud"] * 6)
    assert count == 6 and listen.LOST in clip.faults and "shoshiling" in clip.missing                       # qaysi so'z ekani ham aytiladi
    clip, count = read("Yangi Rixsiboyev do\u02bbkoni ochildi.", [tone(-0.1, 2.4, -0.5)] * 6, monkeypatch, ["Yangi Risiboev dokoni ochildi"] * 6)
    assert count == 2 and not clip.faults                                                                   # ikki marta bir xil eshitildi: tinglovchining imlosi


def test_best_of_the_heard_takes_is_kept(monkeypatch):
    text, takes = "Bugun havo juda yaxshi bo\u02bbladi.", [tone(-0.1, 2.3, -0.5, seed=n) for n in range(6)]
    clip, count = read(text, takes, monkeypatch, ["Bugun havo", "Bugun havo juda yaxshi", "havo", "Bugun", "yaxshi", "juda"])
    assert count == 6 and clip.model.endswith(":7919") and listen.shown(clip.missing, text) == ["bo\u02bbladi"]
    assert listen.shown(["b\u00f6ladi", "\u011fisht", "tamir"], "Ta\u02bcmir, bo\u02bbladi!") == ["bo\u02bbladi", "g\u02bbisht", "Ta\u02bcmir"]


@pytest.mark.parametrize("text, heard, right", [
    ("Loyiha qiymati besh milliard so\u02bbm.", "Loyiha qiymati besh million so'm", False),
    ("Loyiha qiymati besh milliard so\u02bbm.", "Loyiha qiymati besh milliyard so'm", True),                       # bitta harfi boshqacha yozilgan
    ("Bir milliard ikki yuz million so\u02bbm ajratildi.", "bir milliard sakkiz yuz million so'm ajratildi", False),
    ("Bir milliard ikki yuz million so\u02bbm ajratildi.", "bir milliard ikki yuz million so'm ajratildi", True),
    ("Yetti yuz sakson to\u02bbqqiz ming so\u02bbm.", "yetti yuz sakson to'qqizing so'm", True),                       # tinglovchi qo'shib yozadi
    ("Uch milliard to\u02bbrt yuz ellik olti million.", "uch milliardto'rt yuz ellik olti million", True),
    ("Uch milliard to\u02bbrt yuz ellik olti million.", "uch milliard olti million", False),                          # bir qismi tushib qolgan
    ("Mahsulot yigirma besh yarim yetti foizga oshdi.", "mahsulot yigirma besh yarim yettioizga oshdi", True),
    ("Yigirma oltinchi dekabr kuni.", "yigirma olti-dekabr kuni", True),
    ("Yigirma oltinchi dekabr kuni.", "yigirma yetti-dekabr kuni", False),
    ("Bir kuni uchrashamiz, oltin uzuk sizga.", "bi kuni uchrashamiz oltin uzuk sizga", True),                        # bular son emas
    ("Sizga 527 000 so\u02bbm.", "Sizga besh yuz yigirma yetti ming so'm", True),
    # tinglovchining odatlari: ikkinchi model bilan tekshirilgan, sonlar to'g'ri aytilgan
    ("Narxi 49 700 so\u02bbm.", "Narxi qirq to'qqiz ming yetti so'm", True),
    ("Jami 88 000 so\u02bbm to\u02bblandi.", "Jami sakson skiz ming so'm to'landi.", True),
    ("Buyurtma raqami 4587.", "buyurtma raqami qir besh sakson yetti", True),
    ("Bizning uy 12-xonadon.", "Bizning uy o'n ikkin xonadon", True),
    ("Yigirma oltinchi dekabr.", "Yigirma ol-dekabr", False),                                                       # "ol" - olti ham, oltmish ham bo'ladi
    ("To\u02bblov muddati 31-yanvar.", "To'lov muddati o'ttiz-yanvar", True),
    ("Narxi 31 ming so\u02bbm.", "Narxi o'ttiz ming so'm", False),
    ("Biz 1-sentabrda boshlaymiz.", "Biz birinchisentyabrda boshlaymiz", True),
    ("Bu XXI asr texnologiyasi.", "Bu yigXI asr texnologiyasi", True),
    # shularga o'xshash, lekin haqiqiy xatolar
    ("Narxi 49 700 so\u02bbm.", "Narxi qirq to'qqiz yetti yuz so'm", False),                                          # "ming" yo'qolgan
    ("Narxi 49 700 so\u02bbm.", "Narxi qirq to'qqiz ming so'm", False),
    ("Qoldiq 70 million so\u02bbm.", "Qoldiq besh million so'm", False),
    ("Qarz 78 million so\u02bbm.", "Qarz yetmish sakkiz ming so'm", False),
    ("Jami 299 ming so\u02bbm.", "Jami ikki yuz to'qqiz to'qqiz ming so'm", False),
    ("Jami 86 ming so\u02bbm.", "Jami sakson olti ming so'm sakson olti ming so'm", False),
])
def test_amounts_must_match_word_for_word(text, heard, right):
    found = ear.judge(normalize(text), heard)
    assert (listen.NUMBER not in found.faults) == right and (not right or not found.faults)


def test_numbers_take_longer_to_read():
    usual, sums = "Bugun ob-havo ochiq bo\u02bbladi.", "Narxi qirq to\u02bbqqiz ming yetti yuz so\u02bbm."
    assert listen.counting(usual) == 0 == listen.counting("Kafolat ikki yil.") and 0.7 < listen.counting(sums) < 0.8
    per = lambda t: g.length(t, "assistant-neutral") / g.weight(t)  # noqa: E731
    assert 1.1 < per(sums) / per(usual) < 1.3


@pytest.mark.parametrize("text, given", [
    ("Loyiha qiymati besh milliard so\u02bbm.", "Loyiha qiymati besh miliard so\u02bbm."),
    ("Uch milliard to\u02bbrt yuz ellik olti million so\u02bbm.", "Uch miliard, to\u02bbrt yuz ellik olti million so\u02bbm."),
    ("Milliard yuz million.", "Miliard, yuz million."),
    ("Bir milliard, ikki yuz million.", "Bir miliard, ikki yuz million."),
    ("Ikki milliarddan uch milliardgacha.", "Ikki miliarddan uch miliardgacha."),
    ("U milliarder, mol-mulki o\u02bbn million.", "U milliarder, mol-mulki o\u02bbn million."),
])
def test_billion_is_written_so_that_the_model_says_it(text, given):
    """Model "milliard"ni ko'pincha "million" deydi. Foydalanuvchi esa o'z matnini odatdagidek ko'radi."""
    asked = []
    s = g.Speaker()
    s.tts = SimpleNamespace(stream=lambda part, *a, **k: iter([asked.append(part) or tone(-0.1, 4.0, -0.5)]))
    x = s.say(text, "f1", ENGINE.default_style, None, 1, threading.Event())
    assert asked == [given] and len(x)
    assert "miliard" not in " ".join(u.text for u in make_plan(text, asyncio.run(ENGINE.voices()), "f1", salt="gapiring", dialect=ENGINE.dialect).units)


def test_wrong_amount_is_never_accepted_quietly(monkeypatch):
    """Ikki marta bir xil eshitilsa ham summa kechirilmaydi, ko'proq urinadi, tuzalmasa egasi ogohlantiriladi."""
    text, take = "Loyihaning umumiy qiymati besh milliard uch yuz ellik million so\u02bbmni tashkil etadi.", tone(-0.1, 4.6, -0.5)
    wrong = text.replace("milliard", "million")
    clip, count = read(text, [take] * 6, monkeypatch, [wrong] * 4 + [text])
    assert count == 5 and not clip.faults
    clip, count = read(text, [take] * 6, monkeypatch, [wrong] * 6)
    assert count == 6 and clip.faults == [listen.NUMBER]


def test_site_works_without_the_ear(monkeypatch, tmp_path):
    """Fayli buzilgan yoki xotira yetmagan bo'lsa ham ovoz tayyor bo'ladi; kichik serverda quloq umuman taklif qilinmaydi."""
    s = g.Speaker()
    assert s.hear(tmp_path, tone(1.0), "salom") is None and s.deaf and s.hear(tmp_path, tone(1.0), "salom") is None
    s.forget()
    assert not s.deaf
    monkeypatch.setattr(settings, "GAPIRING_MODELS", ["yengil", "saida"])
    assert "quloq" not in g.offered()
    monkeypatch.setattr(settings, "GAPIRING_MODELS", ["yengil", "quloq"])
    assert g.offered() == ["yengil", "quloq"] and g.usual() == "yengil"


def test_ear_reads_the_signs_of_the_model(tmp_path):
    """Model o'rnida tayyor javob: takror va bo'sh belgilar tashlanadi, chetidagi jimlik boshqacha bo'lsa yana eshitiladi."""
    e = ear.Ear.__new__(ear.Ear)
    e.signs, asked = [" sa", "lom", " do\u02bbst", "<blk>"], []

    def run(names, feed):
        asked.append(feed["audio_signal"].shape)
        path = [3, 0, 0, 3, 1, 1, 3] + ([2, 2, 3] if len(asked) > 1 else [3, 3, 3])
        out = np.full((1, 40, 4), -9.0, np.float32)
        out[0, :, 3] = -5
        for n, sign in enumerate(path):
            out[0, n, sign] = 0
        return [out]
    e.model = SimpleNamespace(run=run)
    assert e.write(tone(1.0)) == "salom" and asked[0][1] == 80
    asked.clear()
    got = e.check(tone(1.0), "Salom, do\u02bbst!")
    assert len(asked) == 2 and got.text == "salom do\u02bbst" and not got.faults


def test_ear_spectrum_is_level_independent():
    x = tone(1.2)
    (a, n), (b, m) = ear.features(x), ear.features(x * 0.3)
    assert a.shape == b.shape == (80, n + 1) and n == m == 120 and np.abs(a[:, 5:n - 5] - b[:, 5:n - 5]).mean() < 0.1
    assert abs(float(a[:, :n].mean())) < 1e-3 and not a[:, n:].any()
