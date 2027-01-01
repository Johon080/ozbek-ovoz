"""Ovoz studiyasi dvigateli: reja, bo'lish, eshitib tekshirish, qayta o'qitish, yig'ish (soxta Google bilan)."""
import asyncio
import re
import time
from dataclasses import replace

import numpy as np
import pytest

from app import audio, cutter, listen
from app.audio import AudioError, clean_music, decode_to_pcm, encode_flac, encode_wav, loudness, master, to_int16
from app.names import gender, role
from app.tts import gemini, make_plan, reading_changes, render
from app.tts.base import RATE, Clip, TTSError, Unit, Voice, chunk_text, sentences
from app.tts.render import assemble, caption_pieces
from conftest import FakeStudio

run = asyncio.run
VOICES = run(gemini.GeminiEngine().voices())


def plan(text, voice="Kore", **k):
    return make_plan(text, VOICES, voice, **k)


# ====================================================================== matn -> reja
def test_names():
    assert [gender(n) for n in ("Ali", "Malika", "Dilnozaxon", "Azizbek", "Karimova", "Сардор", "Gulbahor", "Do\u02bbst")] == \
        ["erkak", "ayol", "ayol", "erkak", "ayol", "erkak", "ayol", None]
    assert {gender(n) for n in ("Hasanboy", "Muzaffarxon", "Hamza", "Akbar", "Azamat", "Bahodir", "2-erkak",
                                 "Malik", "G\u02bbulom", "Jalol", "Sodiq", "Tursun", "Behruz")} == {"erkak"}
    assert {gender(n) for n in ("Saodat", "Ra\u02bcno", "Muhabbat", "Asal", "Shirin", "Adolat", "1-ayol")} == {"ayol"}
    assert (role("Bobo"), role("Buvi"), role("Kichkina bola"), role("Ali")) == ("@bobo", "@buvi", "@bola", None)


def test_dialog_is_found_and_cast_by_name():
    p = plan("Ali: Salom!\nMalika: Voy, salom!\nAli: Qalaysan?")
    assert p.dialog and [(r.name, r.guessed) for r in p.roles] == [("Ali", True), ("Malika", True)]
    sex = {v.id: v.gender for v in VOICES}
    assert [sex[r.voice] for r in p.roles] == ["erkak", "ayol"]
    assert [u.text for u in p.units] == ["Salom!", "Voy, salom!", "Qalaysan?"]
    p = plan("Bobo: Ertak aytaymi?\nBola: Ha, bobojon!", "Kore")
    assert [r.voice for r in p.roles] == ["Algieba", "@bola"]                          # yasama keksa ovoz o'rniga yetuk tabiiy ovoz
    # faqat bitta ismga ovoz tanlansa ham, ikkinchi ism o'qilmaydi va o'z ovozini oladi
    p = plan("Ali: Salom!\nMalika: Voy, salom!", speakers={"Ali": "Orus"})
    assert [(r.voice == "Orus", r.guessed) for r in p.roles] == [(True, False), (False, True)]
    assert all("Malika" not in u.text for u in p.units)


@pytest.mark.parametrize("text", [
    "Aksiya: hamma narsa arzon\nManzil: Chilonzor tumani\nTelefon: 90 123 45 67", "Diqqat: yangi taklif!",
    "Vaqt: soat 10:00 da\nJoy: Amir Temur xiyoboni", "Oddiy matn.\nIkkinchi qator.",
    # roʻyxat, menyu, eʼlon: sarlavhalar oʻqilmay qolmasin
    "Cobalt sotiladi\nYili: 2023\nProbeg: 45 000 km\nRangi: oq", "Bugungi menyu:\nOsh: 25 000 so'm\nManti: 30 000 so'm",
    "Filiallarimiz:\nToshkent: 71 200-00-00\nSamarqand: 66 233-00-00", "Toshkent: quyoshli.\nSamarqand: yomg'irli.",
    "Tarkibi: suv, shakar, limon.\nSaqlash: salqin joyda saqlang.", "Ustunlik: arzon.\nKamchilik: sekin.",
    "Birinchi qadam: hisobingizga kiring.\nIkkinchi qadam: kartani ulang.", "Birinchidan: arzon!\nIkkinchidan: sifatli!",
    "Savol: Yetkazib berish bormi?\nJavob: Ha, bepul!", "Yetkazib berish: bepul!\nTo'lov: naqd yoki karta!", "Ona:\nSut\nNon",
    "Mahsulotimizning afzalliklari: juda arzon!\nXaridorlarimizning fikrlari: zo'r ekan!",
    "MAHSULOTIMIZNING AFZALLIKLARI: juda arzon!\nXARIDORLARIMIZNING FIKRLARI: zo'r ekan!",
    "Bir kuni qiz o'rmonga boribdi.\nBo'ri undan so'radi: \"Qayerga?\"\nQizaloq javob berdi: \"Buvimnikiga.\"\nBo'ri ketibdi."])
def test_ordinary_text_is_not_a_dialog(text):
    p = plan(text)
    assert not p.dialog and len({u.voice for u in p.units}) == 1
    assert sum(u.text.count(":") for u in p.units) >= text.count(": ")          # hech bir sarlavha tushib qolmadi


@pytest.mark.parametrize("text", [
    "**Ali:** Salom!\n\n**Malika:** Voy, salom!", "Ali:Salom!\nMalika:Voy, salom!", "Ali (kulib): Salom!\nMalika: Voy, salom!",
    "- Ali: Salom!\n- Malika: Voy, salom!", "Ali [xursand]: Salom!\nMalika: Voy, salom!", "ALI:\nSalom!\n\nMALIKA:\nVoy, salom!",
    "1-erkak: Salom!\n2-ayol: Voy, salom!", "\U0001F468 Ota: Salom!\n\U0001F469 Ona: Voy, salom!", "Akbar: Salom\nNodira: Voy, salom",
    "Abdurahmonbek Abdullajonovich: Salom!\nMuhabbatxon Abdurahmonovna: Voy, salom!"])
def test_dialogs_in_every_spelling(text):
    p = plan(text)
    sex = {v.id: v.gender for v in VOICES}
    assert p.dialog and [sex[r.voice] for r in p.roles] == ["erkak", "ayol"]
    assert [u.text.rstrip("!") for u in p.units] == ["Salom", "Voy, salom"]


def test_reading_time_stays_linear():
    for text in ("A. B. Karimov, " * 1400, "T. " * 7000, "Salom.\n" + "...\n" * 5000, "Ha " + "**" * 10000, "Ali: ha\n" * 2500,
                 "Salom.\n" + "\u2014\n" * 9000, "Abdurahmonbek Abdulla " * 900, "Salom.\n" + "[kulgi]\n" * 2400, "[kulgi]\n" * 2400 + "Salom."):
        start = time.process_time()
        plan(text[:20000])
        assert time.process_time() - start < 2, text[:12]


def test_plan_units_pauses_and_sounds():
    p = plan("[pauza 1s] [reklama] Diqqat! Do'konimizda katta yangi yil chegirmasi boshlandi! Hamma narxlar 99 000 so'mdan. "
             "[pauza 1.5s] Shoshiling!\n\n[kulgi]\nSizni kutamiz.")
    assert p.lead == 1000
    assert [u.text for u in p.units] == ["Diqqat! Do\u02bbkonimizda katta yangi yil chegirmasi boshlandi!",
                                         "Hamma narxlar to\u02bbqson to\u02bbqqiz ming so\u02bbmdan.", "Shoshiling!",
                                         "<laugh> Sizni kutamiz."]
    assert [u.pause for u in p.units] == [None, 1500, None, None]
    assert [u.soft for u in p.units] == [False, False, True, False]
    assert [u.emotion for u in p.units] == ["reklama"] * 3 + [None]
    assert p.units[1].source == "Hamma narxlar 99 000 so'mdan."          # subtitrda raqam raqamligicha qoladi


def test_plan_style_for_whole_text_and_line_tags():
    p = plan("Birinchi gap.\n[pichirlab] Ikkinchi gap.", style="mehribon")
    assert [u.emotion for u in p.units] == ["mehribon", "pichirlab"]


def test_plan_reports_unknown_tags_and_calms_caps():
    p = plan("[pichrlab] YANGI YIL AKSIYASI BOSHLANDI! Bu JUDA muhim.")
    assert p.unknown[0]["suggest"] == "pichirlab"
    assert "pichrlab" not in p.units[0].text
    assert p.units[0].text.startswith("Yangi yil aksiyasi boshlandi!")
    assert "JUDA" in " ".join(u.text for u in p.units)
    with pytest.raises(TTSError) as e:
        plan("[kulgi] [pauza 1s] ...")
    assert e.value.code == "text"


def test_sentences_and_chunks():
    assert sentences("A. Navoiy ko\u02bbchasi. Uy 12. Kel! Qachon? Ertaga va h.k. bo\u02bbladi.") == \
        ["A. Navoiy ko\u02bbchasi.", "Uy 12.", "Kel!", "Qachon?", "Ertaga va h.k. bo\u02bbladi."]
    text = "so\u02bbz " * 300
    parts = chunk_text(text.strip(), 100)
    assert all(len(p) <= 100 for p in parts) and " ".join(parts).split() == text.split()


def test_caption_pieces_are_short_and_keep_numbers():
    text = "Barcha poyabzallarga 1 250 000 so'mgacha chegirma, faqat shu hafta oxirigacha amal qiladi va yana bir gap"
    parts = caption_pieces(text)
    assert " ".join(parts) == text and all(len(p) <= 44 for p in parts)
    assert any("1 250 000" in p for p in parts)


def test_reading_changes():
    got = reading_changes("Narxi 50% arzon. [kulgi] 50% dedim. Tel: 90 123 45 67")
    assert {"from": "50%", "to": "ellik foiz"} in got and len([c for c in got if c["from"] == "50%"]) == 1


def test_fast_and_slow_tones_are_guaranteed(studio):
    """Model "tez" yoki "sekin"ni bajarmasa ham gap va'da qilingan tezlikda chiqadi; subtitr vaqti birga siljiydi."""
    line = "Ro'yxatdan o'ting va sovg'angizni bugunoq do'konimizdan olib keting."
    r = run(render(f"{line}\n[tez] {line}\n[sekin] {line}\n{line}", "gemini", "Kore"))
    plain, fast, slow, last = (c.speech for c in r.clips)
    norm = 0.118 * cutter.weight(r.plan.units[0].text)
    assert plain == pytest.approx(last, rel=0.05)
    assert fast <= 0.76 * norm or fast == pytest.approx(plain / 1.4, rel=0.03)
    assert slow >= 1.28 * norm or slow == pytest.approx(plain / 0.75, rel=0.03)
    assert fast < 0.85 * plain and slow > 1.1 * plain
    for clip in r.clips:
        assert all(0 <= t <= clip.speech for t, _ in clip.marks) and len(clip.pcm) / RATE >= clip.speech


# ====================================================================== so'rov tuzish
def test_one_request_keeps_lines_and_styles():
    p = plan("[xursand] Salom! Bugun ajoyib kun.\n[xursand] Keling!\nOddiy gap.")
    body = gemini.build_body(p.units, [0, 1, 2, 3][:len(p.units)])
    parts = body["contents"][0]["parts"]
    assert len(parts) == 2 and parts[0]["text"].count("\n") == 1 and "speechMetadata" not in parts[1]
    assert "joy" in parts[0]["speechMetadata"]["style"]
    assert body["generationConfig"]["speechConfig"] == {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Kore"}}}


def test_two_plain_voices_share_a_request_but_characters_do_not():
    p = plan("Ali: Salom!\nMalika: Salom!\nAli: Xayr!")
    assert gemini.make_runs(p.units) == [[0, 1, 2]]
    speech = gemini.build_body(p.units, [0, 1, 2])["generationConfig"]["speechConfig"]
    assert [c["speaker"] for c in speech["multiSpeakerVoiceConfig"]["speakerVoiceConfigs"]] == ["A", "B"]
    p = plan("Dev: Salom!\nMalika: Salom!\nDev: Xayr!")
    assert gemini.make_runs(p.units) == [[0, 2], [1]]


def test_long_text_is_split_at_paragraphs():
    para = "Bu yerda bitta oddiy gap turibdi va u davom etadi. " * 12
    p = plan("\n\n".join([para] * 5))
    runs = gemini.make_runs(p.units)
    assert sorted(i for r in runs for i in r) == list(range(len(p.units)))
    assert all(sum(len(p.units[i].text) for i in r) <= gemini.RUN_CHARS for r in runs)
    assert all(p.units[r[-1]].soft for r in runs[:-1])


# ====================================================================== to'liq yo'l
TEXT = "Assalomu alaykum, aziz mijozlar!\nBugun do'konda katta chegirma boshlandi. [pauza 1.2s] Narxlar 99 000 so'mdan.\nSizni kutamiz!"


def test_render_one_request_exact_pause_and_captions(studio):
    seen = []
    r = run(render(TEXT, "gemini", "Kore", on_progress=lambda *a: seen.append(a)))
    assert len(studio.bodies) == 1 and r.fresh == 4 and not r.notes
    assert r.spans[2][0] - r.spans[1][1] == pytest.approx(1.2, abs=0.08)      # so'ralgan pauza aniq chiqadi
    assert [c[2] for c in r.captions] == ["Assalomu alaykum, aziz mijozlar!", "Bugun do'konda katta chegirma boshlandi.",
                                          "Narxlar 99 000 so'mdan.", "Sizni kutamiz!"]
    assert all(a < b for a, b, _ in r.captions) and all(x[1] <= y[0] for x, y in zip(r.captions, r.captions[1:]))
    assert r.srt.count("-->") == 4 and "99 000" in r.srt
    assert seen[0][0] == 0 and seen[-1] == (seen[0][1], seen[0][1], "yigish")
    pcm = run(decode_to_pcm(r.audio, RATE))
    assert len(pcm) / RATE == pytest.approx(r.duration, abs=0.15)


def test_only_the_faulty_sentence_is_read_again(studio):
    studio.drop[0] = "katta"
    r = run(render(TEXT, "gemini", "Kore"))
    assert len(studio.bodies) == 2
    again = studio.bodies[1]["contents"][0]["parts"]
    assert [p["text"] for p in again] == ["Bugun do\u02bbkonda katta chegirma boshlandi."]
    assert not r.notes and not any(c.faults for c in r.clips)


def test_stubborn_fault_becomes_a_warning_not_a_failure(studio):
    studio.drop = {n: "katta" for n in range(9)}
    r = run(render(TEXT, "gemini", "Kore"))
    assert 2 <= len(studio.bodies) <= 3
    assert r.notes[0]["code"] == "check" and "katta" in r.notes[0]["text"] and r.duration > 3


def test_wrong_amount_is_read_again(studio):
    """Bitta son boshqacha aytilsa ham summa noto'g'ri: shu gap qayta o'qitiladi, tuzalmasa egasi ogohlantiriladi."""
    text = "Assalomu alaykum, aziz mijozlar!\nLoyiha qiymati 5 milliard so\u02bbm.\nSizni ertaga kutamiz!"
    studio.swap[0] = ("milliard", "million")
    r = run(render(text, "gemini", "Kore"))
    assert len(studio.bodies) == 2 and not r.notes
    assert [p["text"] for p in studio.bodies[1]["contents"][0]["parts"]] == ["Loyiha qiymati besh milliard so\u02bbm."]
    studio.swap = {n: ("milliard", "million") for n in range(2, 9)}
    r = run(render(text, "gemini", "Charon"))
    assert 4 <= len(studio.bodies) <= 5 and [c.faults for c in r.clips] == [[], [listen.NUMBER], []]
    assert "son yoki summa boshqacha eshitildi" in r.notes[0]["text"]


def test_unchanged_sentences_are_reused(studio):
    first = run(render(TEXT, "gemini", "Kore"))
    changed = TEXT.replace("Sizni kutamiz!", "Tezroq keling!")
    second = run(render(changed, "gemini", "Kore", stock=first.stock()))
    assert second.fresh == 1 and len(studio.bodies) == 2
    assert studio.bodies[1]["contents"][0]["parts"][0]["text"] == "Tezroq keling!"
    # tezlik, musiqa yoki pauza o'zgarsa, hech narsa qayta o'qilmaydi
    third = run(render(changed.replace("1.2s", "2s"), "gemini", "Kore", stock=second.stock(), speed=1.2))
    assert third.fresh == 0 and len(studio.bodies) == 2
    assert third.spans[2][0] - third.spans[1][1] == pytest.approx(2 / 1.2, abs=0.08)
    # "Qayta" bosilgan gapgina yangidan o'qiladi
    key = third.plan.units[0].key
    fourth = run(render(changed, "gemini", "Kore", stock=third.stock(), redo={key}))
    assert fourth.fresh == 1 and len(studio.bodies) == 3


def test_three_voices_are_put_back_in_order(studio):
    text = "Bobo: Birinchi gap mana shu.\nBola: Ikkinchisi esa bu.\nBobo: Uchinchi gapni eshiting.\nBuvi: Tamom, uxlang endi."
    r = run(render(text, "gemini", "Kore"))
    assert len(studio.bodies) == 3
    assert [u.voice for u in r.plan.units] == ["Algieba", "@bola", "Algieba", "Gacrux"]
    assert all(a[1] <= b[0] for a, b in zip(r.spans, r.spans[1:]))


def test_sentences_without_a_gap_stay_together(studio):
    studio.gap = 0.0
    r = run(render("Birinchi gap shu yerda turibdi va ancha uzun. Ikkinchi gap ham shu yerda, u ham qisqa emas albatta.",
                   "gemini", "Kore"))
    assert r.clips[1].joined and len(studio.bodies) == 1
    assert r.captions[0][2].startswith("Birinchi") and r.captions[-1][0] > r.captions[0][0]


def test_a_pause_inside_a_sentence_keeps_one_request(studio):
    """Gap o'rtasidagi pauza modelga ham aytiladi (ohang uzilmaydi), uzunligini esa yig'ish aniq beradi."""
    r = run(render("Unda soat 18:30 da [pauza 1s] choyga kel. [pauza 2s] Kutaman.", "gemini", "Kore"))
    said = "".join(p["text"] for p in studio.bodies[0]["contents"][0]["parts"])
    assert len(studio.bodies) == 1 and said.count("<long pause>") == 1
    assert said.index("<long pause>") < said.index("choyga")
    gaps = [b[0] - a[1] for a, b in zip(r.spans, r.spans[1:])]
    assert gaps == [pytest.approx(1.0, abs=0.12), pytest.approx(2.0, abs=0.12)]
    assert not any("pause" in t for *_, t in r.captions)
    # ikkinchi yarmi o'zgarsa, gap butunligicha qayta o'qiladi; mustaqil gap esa joyida qoladi
    again = run(render("Unda soat 18:30 da [pauza 1s] oshga kel. [pauza 2s] Kutaman.", "gemini", "Kore", stock=r.stock()))
    assert again.fresh == 2 and again.clips[2] is r.clips[2]
    longer = run(render("Unda soat 18:30 da [pauza 3s] choyga kel. [pauza 2s] Kutaman.", "gemini", "Kore", stock=r.stock()))
    assert longer.fresh == 0 and longer.duration == pytest.approx(r.duration + 2, abs=0.1)


def test_fit_to_seconds(studio):
    natural = run(render(TEXT, "gemini", "Kore"))
    want = round(natural.duration / 1.1, 1)
    fitted = run(render(TEXT, "gemini", "Kore", stock=natural.stock(), seconds=want))
    assert fitted.duration == pytest.approx(want, abs=0.1) and not fitted.notes
    short = run(render(TEXT, "gemini", "Kore", stock=natural.stock(), seconds=2))
    assert short.notes[0]["code"] == "fit" and short.speed == 1.25
    assert short.notes[0]["text"].startswith("2 soniya so\u02bbralgan edi")


def test_fit_counts_the_music_tail(studio):
    """So'ralgan soniya - faylning o'z uzunligi: musiqaning so'nadigan dumi ham shunga kiradi."""
    natural = run(render(TEXT, "gemini", "Kore"))
    t = np.arange(24000 * 4) / 24000
    music, _ = run(clean_music(encode_wav((np.sin(2 * np.pi * 220 * t) * 9000).astype(np.int16), 24000)))
    want = round(natural.duration + 1.0, 1)
    fitted = run(render(TEXT, "gemini", "Kore", stock=natural.stock(), seconds=want, music=music))
    assert fitted.duration == pytest.approx(want, abs=0.1) and not fitted.notes


def test_hearing_can_be_unavailable(studio, monkeypatch):
    async def deaf(*a, **k): return None
    monkeypatch.setattr(listen, "hear", deaf)
    r = run(render(TEXT, "gemini", "Kore"))
    assert len(studio.bodies) == 1 and r.duration > 3 and len(r.captions) == 4


# ====================================================================== mustaqil tekshiruv topgan nuqsonlar qaytmasin
SHORT = "Assalomu alaykum, aziz mijozlar!\nBugun do'konda katta chegirma boshlandi.\nSizni kutamiz."


def test_second_reading_replaces_the_first_completely(studio, monkeypatch):
    """Birinchi javob jimlik bo'lib chiqsa, ikkinchisidan hamma gap olinadi (oldin faqat birinchi gap olinardi)."""
    async def request(body, wait=90, fast=False):
        pcm, model = await studio.request(body)
        return (np.zeros(3 * RATE, np.int16) if len(studio.bodies) == 1 else pcm), model
    good = run(render(SHORT, "gemini", "Kore"))
    studio.bodies.clear()
    monkeypatch.setattr(gemini, "request_audio", request)
    r = run(render(SHORT, "gemini", "Kore"))
    assert len(studio.bodies) == 2 and not r.notes
    assert r.duration == pytest.approx(good.duration, abs=0.8) and len(r.captions) == 3


def test_skipped_sentence_does_not_cut_its_neighbour(studio):
    text = "Bugun do'konimizda katta chegirma boshlandi. Shoshiling!\nRahmat.\nSizni har kuni kutamiz, do'stlar."
    whole = run(render(text, "gemini", "Kore")).spans[0]
    studio.bodies.clear()
    studio.drop[0] = "Rahmat"
    r = run(render(text, "gemini", "Kore"))
    assert r.spans[0][1] - r.spans[0][0] == pytest.approx(whole[1] - whole[0], abs=0.1)
    assert len(studio.bodies) == 2 and not r.notes and [c[2] for c in r.captions][2] == "Rahmat."


LIST = ("Birinchi mahsulotimiz sut, narxi juda arzon.", "Ikkinchi mahsulotimiz qatiq, u ham yangi.", "Uchinchisi esa pishloq bo'ladi.",
        "To'rtinchi mahsulotimiz qaymoq, juda mazali.", "Beshinchisi tvorog, bolalar uchun foydali.", "Oltinchi mahsulot sariyog'.",
        "Yettinchisi ayron, yozda chanqoqni bosadi.", "Sakkizinchi mahsulot muzqaymoq.", "To'qqizinchisi yogurt, mevali va shirin.")


def test_one_unheard_pause_costs_few_requests(studio, monkeypatch):
    """Ikki gap orasida to'xtash eshitilmasa, faqat shu joy qayta so'raladi: kunlik limit bitta matnga ketib qolmasin."""
    async def request(body, wait=90, fast=False):
        pcm, model = await studio.request(body)
        if len(studio.bodies) == 1:                                # 5-pauza tovush bilan to'lgan: to'xtamay o'qilgandek
            quiet = np.abs(pcm.astype(int)) < 60
            edge = np.flatnonzero(np.diff(np.r_[0, quiet.astype(int), 0]))
            a, b = [(a, b) for a, b in zip(edge[::2], edge[1::2]) if b - a > 7000][4]
            heard, pcm = studio.heard[len(pcm)], pcm.copy()
            pcm[a - 480:b + 480] = np.resize(pcm[a - 4000:a - 1500], b - a + 960)
            studio.heard[len(pcm)] = heard
        return pcm, model
    monkeypatch.setattr(gemini, "request_audio", request)
    r = run(render(" [pauza 1s]\n".join(LIST), "gemini", "Kore"))
    assert len(studio.bodies) <= 4 and not r.notes
    assert all(b[0] - a[1] == pytest.approx(1, abs=0.12) for a, b in zip(r.spans, r.spans[1:]))


def test_half_of_the_text_is_not_presented_as_finished(studio, monkeypatch):
    """Tinglovchi ishlamay turgan paytda javobning yarmi kelsa ham bilinadi."""
    text = "\n".join(LIST)

    async def deaf(*a, **k): return None

    async def half(body, wait=90, fast=False):
        pcm, model = await studio.request(body)
        return pcm[:len(pcm) // 2], model
    monkeypatch.setattr(listen, "hear", deaf)
    assert not run(render(text, "gemini", "Kore")).notes
    monkeypatch.setattr(gemini, "request_audio", half)
    assert run(render(text, "gemini", "Kore")).notes


def test_captions_follow_the_words(studio, monkeypatch):
    """Birinchi gapdan keyin to'xtash yo'q, vergulda esa bor: subtitr baribir so'zlar aytilgan paytda chiqadi."""
    async def request(body, wait=90, fast=False):
        pcm, model = await studio.request(body)
        w = studio.heard[len(pcm)]
        a, c = int(w[4].start * RATE), int(w[15].start * RATE)
        out = np.r_[pcm[:a - int(.35 * RATE)], pcm[a:c], np.zeros(RATE // 5, np.int16), pcm[c:]]
        studio.words = [listen.Word(x.text, x.start - (.35 if i > 3 else 0) + (.2 if i > 14 else 0)) for i, x in enumerate(w)]
        studio.heard[len(out)] = studio.words
        return out, model
    monkeypatch.setattr(gemini, "request_audio", request)
    r = run(render("Bugun havo juda yaxshi.\nSizni albatta kutamiz.\nYetkazib berish butun shahar bo'ylab bepul.\n"
                   "Do'konimizda kiyimlar, poyabzallar va sovg'alar bor.", "gemini", "Kore"))
    w = [x.start for x in studio.words]
    first, third, fourth = r.spans[0][0], r.spans[2][0], r.spans[3][0]                             # gaplar orasidagi ortiqcha jimlik qisqargan
    assert [c[0] for c in r.captions] == pytest.approx([first, first + w[4] - w[0], third, fourth, fourth + w[15] - w[13]], abs=0.15)
    assert third < first + w[7] - w[0] and fourth < first + w[13] - w[0]


def test_long_sentence_is_not_split_inside_a_number():
    filler = "shu bozorda juda ko'p odam bor ekan ular hammasi yangi yil uchun sovg'a olmoqchi ekan men ham bordim va qaradim "
    for n in range(300, 360, 4):
        text = f"{(filler * 4)[:n].rsplit(' ', 1)[0]} 1 250 000 so'm deb aytdi {filler * 2}".strip()
        assert "bir million ikki yuz ellik ming so\u02bbm" in " ".join(u.text for u in plan(text).units), n


def test_finished_runs_survive_when_another_one_fails(studio, monkeypatch):
    """Uchta so'rov tayyor, to'rtinchisi limitga urildi: tayyorlari, hatto qayta o'qish kutilayotgani ham saqlanadi."""
    def part(name):
        return " ".join(f"Bu {name} qismdagi oddiy gap va u sizga yangi mahsulotimiz haqida {'batafsil' if i == 7 else 'qisqacha'} aytib beradi."
                        for i in range(15))
    studio.drop = {1: "batafsil", 2: "batafsil"}

    async def request(body, wait=90, fast=False):
        if "oxirgi" in str(body):
            await asyncio.sleep(1.5)
            raise TTSError("Bugungi limit tugadi.", "limit_day")
        if len(studio.bodies) >= 3:
            await asyncio.sleep(20)
        return await studio.request(body)
    monkeypatch.setattr(gemini, "request_audio", request)
    keep = []
    with pytest.raises(TTSError):
        run(render("\n\n".join(map(part, ("birinchi", "ikkinchi", "uchinchi", "oxirgi"))), "gemini", "Kore", keep=keep))
    assert sum(len(keys) for keys, _ in keep) == 45


@pytest.mark.parametrize("line, silence", [("Bola: ...", 0.9), ("Bola: \u2026", 0.9), ("Bola: \U0001F600", 0.3), ("Bola: -", 0.3)])
def test_dialog_line_without_words_costs_nothing(studio, line, silence):
    """So'zsiz navbat uchun Google'ga so'rov ketmaydi; uch nuqta esa jimlik bo'lib eshitiladi."""
    r = run(render(f"Bobo: Salom, qalaysan bolam?\n{line}\nBobo: Nega jimsan, ayt.", "gemini", "Kore"))
    assert len(studio.bodies) == 1 and [u.voice for u in r.plan.units] == ["Algieba"] * 2
    assert r.spans[1][0] - r.spans[0][1] == pytest.approx(silence, abs=0.15)


def test_checking_long_audio_needs_little_memory():
    import tracemalloc
    x = np.tile(_speech(10), 9)
    tracemalloc.start()
    listen.measure(x, RATE)
    peak = tracemalloc.get_traced_memory()[1] / 1024 / 1024
    tracemalloc.stop()
    assert peak < 90, f"{peak:.0f} MB"                             # oldin shuncha audioga 180 MB ketardi


def test_joining_long_audio_needs_little_memory():
    import tracemalloc
    piece = to_int16(_speech(5))
    size = len(piece) / RATE
    units = [Unit([], f"{n}-gap.", f"{n}-gap.", "Kore", pause=300) for n in range(100)]
    clips = [Clip(piece, size, [(0.0, u.source)]) for u in units]
    tracemalloc.start()
    track = assemble(units, clips)
    peak = tracemalloc.get_traced_memory()[1] / track.pcm.nbytes
    tracemalloc.stop()
    assert track.seconds == pytest.approx(100 * (size + 0.3), abs=0.5) and len(track.captions) == 100
    assert peak < 1.3, f"{peak:.1f} barobar"                       # oldin tayyor audioning ikki barobari ketardi


def test_big_audio_goes_through_a_file(monkeypatch, tmp_path):
    x = _speech(4)
    small = run(master(x, RATE, speed=1.2))
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    monkeypatch.setattr(audio, "BIG", 1000)
    assert run(master(x, RATE, speed=1.2)) == small                # natija bir xil
    assert np.array_equal(run(decode_to_pcm(run(encode_flac([to_int16(x)] * 2, RATE)), RATE)), np.tile(to_int16(x), 2))
    assert not list(tmp_path.iterdir())                            # vaqtinchalik fayl qolmaydi

    def full(*a, **k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(audio.tempfile, "TemporaryFile", full)     # diskda joy yo'q: quvur orqali beriladi
    assert run(master(x, RATE, speed=1.2)) == small


# ====================================================================== eshitish
def _speech(seconds=5.0):
    rng = np.random.default_rng(5)
    out = []
    while sum(map(len, out)) < seconds * RATE:
        t = np.arange(int(RATE * 0.22)) / RATE
        f = 140 + 90 * rng.random()
        out += [np.sin(2 * np.pi * f * t) * np.hanning(len(t)) * 0.4, rng.normal(0, 3e-4, int(RATE * 0.06))]
    return np.concatenate(out).astype(np.float32)


def test_one_short_word_unheard_is_only_a_remark():
    """Tanish modeli "ha", "bu" kabi so'zlarni o'zi ham ko'p eshitmaydi: shuning uchun gap qayta o'qitilmaydi."""
    assert not listen.serious(["ha"], "Ha, ishlar ko'p edi, lekin endi bo'shman")
    assert listen.serious(["ha"], "Ha!") and listen.serious(["choyga"], "Unda choyga kel")
    assert listen.serious(["u", "bu"], "U bilan bu yerda uchrashdik") and not listen.serious([], "Salom")


def test_measures_find_damage_and_pass_clean_audio():
    x = _speech()
    rng = np.random.default_rng(1)
    text = ["Bu yerda tekshiriladigan oddiy matn turibdi va u besh soniya davom etadi."]
    assert listen.check(x, RATE, text, None).faults == []
    assert "shovqin" in listen.check((x + rng.normal(0, 0.03, len(x))).astype(np.float32), RATE, text, None).faults
    assert "xirillash" in listen.check(np.clip(x * 6, -0.7, 0.7), RATE, text, None).faults
    holes = x.copy()
    for i in range(2000, len(holes) - 2000, 6000):
        holes[i:i + 500] = 0
    assert "uzilish" in listen.check(holes, RATE, text, None).faults
    assert listen.check(np.zeros(RATE, np.float32), RATE, text, None).faults == ["bo\u02bbsh audio"]
    assert "davomiylik matnga mos emas" in listen.check(np.tile(x, 2), RATE, ["Ha."], None).faults


def test_compare_ignores_spelling_but_not_lost_words():
    words = lambda t: [listen.Word(w, i * 0.4) for i, w in enumerate(t.split())]  # noqa: E731
    assert listen.compare("Diqqat, diqqat! O\u02bbttiz foiz chegirma", words("Dekat dekat 30 foiz chekirma"))[2] == 1
    assert listen.compare("Bu yerda besh kilo olma bor", words("Bu yerda olma bor"))[0] == ["besh", "kilo"]
    assert listen.compare("Salom dunyo", words("Salom salom salom dunyo"))[1] == ["salom", "salom"]


@pytest.mark.parametrize("text, heard, right", [
    ("Narxi besh yuz yigirma yetti ming so\u02bbm.", "Narxi 527 000 so'm.", True),
    ("Narxi besh yuz yigirma yetti ming so\u02bbm.", "Narxi 527 so'm.", False),
    ("Yigirma oltinchi dekabr kuni soat o\u02bbn to\u02bbrt o\u02bbttizda.", "26-dekabr kuni soat 14:30 da.", True),
    ("Yigirma oltinchi dekabr kuni soat o\u02bbn to\u02bbrt o\u02bbttizda.", "26-dekabr kuni soat 14:20 da.", False),
    ("Bir ming yetti yuz oltmish yettinchi yil.", "1767-yil", True),
    ("Uch yarim foiz.", "3,5 foiz", True),
    ("Uchta olma, ikkita nok.", "3 ta olma, 2 ta nok", True),
    ("Bir kuni uchib keldi, oltin uzuk topdi.", "bir kuni uchib keldi oltin uzuk topdi", True),
    ("Milliy dars besh yuz so\u02bbm.", "milliy dars 500 so'm", True),
])
def test_numbers_are_compared_word_for_word(text, heard, right):
    assert listen.miscounted(text, [listen.Word(w, i * 0.4) for i, w in enumerate(heard.split())]) != right


def test_cutter_on_silences():
    texts = ["Birinchi gap ancha uzun yozilgan bo\u02bblsin.", "Ikkinchisi.", "Uchinchi gap ham o\u02bbrtacha uzunlikda."]
    s = FakeStudio()
    pcm, _ = run(s.request({"contents": [{"parts": [{"text": "\n".join(texts)}]}]}))
    x = pcm / 32768
    spans, trust = cutter.cut(x, RATE, texts)
    words = s.heard[len(pcm)]
    assert [round(a, 1) for a, _ in spans] == [round(w.start, 1) for w in words if w.text in ("Birinchi", "Ikkinchisi.", "Uchinchi")]
    assert min(trust) > 0.5


# ====================================================================== yakuniy fayl
def test_master_loudness_speed_music():
    x = _speech(6)

    async def go():
        for level in (0.05, 1.0):
            mp3, length = await master(x * level, RATE)
            pcm = (await decode_to_pcm(mp3, 48000)).astype(np.float32) / 32768
            assert abs(await loudness(pcm, 48000) + 14) < 1.2 and np.abs(pcm).max() < 0.95
        fast, length = await master(x, RATE, speed=1.5)
        assert length == pytest.approx(len(x) / RATE / 1.5, abs=0.01)
        assert len(await decode_to_pcm(fast, 8000)) / 8000 == pytest.approx(length, abs=0.12)
        t = np.arange(RATE * 3) / RATE
        song = encode_wav((np.sin(2 * np.pi * 440 * t) * 20000).astype(np.int16), RATE)
        mixed, length = await master(x, RATE, music=song, music_volume=0.3)
        assert length == pytest.approx(len(x) / RATE + 1.5, abs=0.01)
        assert len(await decode_to_pcm(mixed, 8000)) / 8000 == pytest.approx(length, abs=0.15)
        low, _ = await master(x, RATE, pitch=-3)
        assert len(await decode_to_pcm(low, 8000)) / 8000 == pytest.approx(len(x) / RATE, abs=0.15)
        ready, seconds = await clean_music(song)
        assert ready[:2] in (b"ID", b"\xff\xfb") and seconds == pytest.approx(3, abs=0.1)
        for junk in (b"%PDF-1.7 bu musiqa emas" * 50, b"#EXTM3U\n#EXTINF:1,\nfile:///etc/passwd\n", b""):
            with pytest.raises(AudioError, match="musiqa emas"):
                await clean_music(junk)
        parts = [to_int16(x[:9000]), to_int16(x[:0]), to_int16(x[9000:])]
        assert np.array_equal(await decode_to_pcm(await encode_flac(parts, RATE), RATE), to_int16(x))       # yo'qotishsiz
    run(go())


# ====================================================================== kalitlar
class Google:
    def __init__(self, answer):
        self.answer, self.used = answer, []

    def post(self, url, json=None, headers=None, timeout=None):
        key = headers["x-goog-api-key"]
        self.used.append((re.search(r"models/([^:]+)", url)[1] if "models/" in url else url, key))
        status, payload = self.answer(*self.used[-1])

        class R:
            async def __aenter__(self): return self
            async def __aexit__(self, *a): return False
            async def json(self, content_type=None): return payload
        r = R()
        r.status = status
        return r


@pytest.fixture
def google(monkeypatch):
    def setup(answer, keys="k1,k2,k3"):
        g = Google(answer)

        async def http(): return g
        monkeypatch.setattr(gemini, "http", http)
        monkeypatch.setattr(gemini.settings, "GEMINI_API_KEY", keys)
        monkeypatch.setattr(gemini, "_key_index", {})
        monkeypatch.setattr(gemini, "_rest", {})
        return g
    return setup


DAY = {"error": {"message": "quota", "details": [{"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]},
                                                 {"retryDelay": "20s"}]}}
GOOD = {"candidates": [{"content": {"parts": [{"inlineData": {
    "mimeType": "audio/wav", "data": __import__("base64").b64encode(encode_wav(np.zeros(2400, np.int16), RATE)).decode()}}]}}]}


def test_refused_and_spent_keys_are_remembered(google):
    g = google(lambda model, key: {"k1": (403, {}), "k2": (429, DAY)}.get(key, (200, {"ok": 1})))
    for _ in range(3):
        assert run(gemini.gemini_post("x/models/m:go", {}))[0] == 200
    assert [k for _, k in g.used] == ["k1", "k2", "k3", "k3", "k3"]        # yaroqsiz kalitlar qayta so'ralmaydi
    assert gemini._rest[("m", "k2")] > time.time() and ("*", "k1") in gemini._rest


def test_refused_key_does_not_hide_a_short_wait(google, monkeypatch):
    """Bitta kalit rad etilgan, qolganlari bir daqiqalik limitda: xato emas, kutib davom etish kerak."""
    minute, naps = {"error": {"message": "quota", "details": [{"retryDelay": "20s"}]}}, []
    clock = {"now": 1_000_000.0}

    async def nap(sec):
        naps.append(sec)
        clock["now"] += sec
    monkeypatch.setattr(gemini.asyncio, "sleep", nap)
    monkeypatch.setattr(gemini.time, "time", lambda: clock["now"])
    monkeypatch.setattr(gemini.time, "monotonic", lambda: clock["now"])
    g = google(lambda model, key: (403, {}) if key == "k3" else (429, minute) if clock["now"] < 1_000_010 else (200, {"ok": 1}))
    assert run(gemini.gemini_post("x/models/m:go", {}, 60)) == (200, {"ok": 1})
    assert len(naps) == 1 and 20 < naps[0] < 22 and [k for _, k in g.used] == ["k1", "k2", "k3", "k1"]
    # hamma kalit rad etilsa - darhol va aniq javob; limit vaqti ham rad etilgan kalitga qaramaydi
    g = google(lambda model, key: (403, {"error": {"message": "no"}}))
    assert run(gemini.gemini_post("x/models/m:go", {}, 60))[0] == 403 and len(g.used) == 3
    assert run(gemini.gemini_post("x/models/m:go", {}, 60))[0] == 403 and len(g.used) == 3
    assert gemini.limited_until("m") == 0
    gemini._rest.clear()
    gemini._rest.update({("*", "k1"): clock["now"] + 6 * 3600, ("m", "k2"): clock["now"] + 9 * 3600, ("m", "k3"): clock["now"] + 8 * 3600})
    assert gemini.limited_until("m") == clock["now"] + 8 * 3600


def test_expired_key_does_not_blame_the_text(google):
    """Google muddati o'tgan kalitga 400 qaytaradi: matn aybdor emas, keyingi kalit ishlaydi."""
    old = {"error": {"message": "API key expired. Please renew the API key.", "status": "INVALID_ARGUMENT"}}
    g = google(lambda model, key: (400, old) if key == "k1" else (200, GOOD))
    for _ in range(2):
        run(gemini.request_audio({"contents": [{"parts": [{"text": "salom"}]}]}))
    assert [k for _, k in g.used] == ["k1", "k2", "k3"]          # keyingi so'rov navbatdagi kalitga: limitlar teng sarflanadi
    google(lambda model, key: (400, old))
    with pytest.raises(TTSError) as e:
        run(gemini.request_audio({"contents": [{"parts": [{"text": "salom"}]}]}))
    assert e.value.code == "no_key" and "atn" not in str(e.value)


def test_cut_answer_is_not_used(google):
    cut = {"candidates": [GOOD["candidates"][0] | {"finishReason": "MAX_TOKENS"}]}
    google(lambda model, key: (200, cut))
    with pytest.raises(TTSError) as e:
        run(gemini.request_audio({"contents": [{"parts": [{"text": "salom"}]}]}))
    assert "bo\u02bblaklarga" in str(e.value)


@pytest.mark.parametrize("answer", [None, [], "ok", {"candidates": ["x"]}, {"candidates": [{"content": {"parts": [None]}}]},
                                    {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/wav", "data": "A"}}]}}]}])
def test_broken_answer_is_a_clear_message(google, answer):
    google(lambda model, key: (200, answer))
    with pytest.raises(TTSError) as e:
        run(gemini.request_audio({"contents": [{"parts": [{"text": "salom"}]}]}))
    assert e.value.code == "busy" and "Google audio qaytarmadi" in str(e.value)


def test_last_minutes_before_the_limit_opens(google, monkeypatch):
    google(lambda model, key: (429, DAY))
    monkeypatch.setattr(gemini, "limit_reset", lambda: time.time() + 290)
    with pytest.raises(TTSError) as e:
        run(gemini.request_audio({"contents": [{"parts": [{"text": "salom"}]}]}))
    assert "5 daqiqadan keyin" in str(e.value)


def test_silent_google_does_not_hang_the_reader(google, monkeypatch):
    """Google javob bermay osilib qolsa: ikki urinishdan keyin zaxira model o'qiydi, foydalanuvchi daqiqalab kutmaydi."""
    main, naps = gemini.settings.GEMINI_TTS_MODEL, []

    async def nap(sec): naps.append(sec)
    monkeypatch.setattr(gemini.asyncio, "sleep", nap)

    def answer(model, key):
        if model == main:
            raise asyncio.TimeoutError
        return 200, GOOD
    g = google(answer)
    waits = []
    post = g.post
    monkeypatch.setattr(g, "post", lambda url, **k: waits.append(k["timeout"].total) or post(url, **k))
    _, used = run(gemini.request_audio({"contents": [{"parts": [{"text": "x" * 200}]}]}))
    assert used == gemini.settings.GEMINI_TTS_FALLBACK and [m for m, _ in g.used] == [main, main, used]
    assert waits == [34.0] * 3 and sum(naps) < 5
    g = google(lambda model, key: (_ for _ in ()).throw(asyncio.TimeoutError()))
    with pytest.raises(TTSError) as e:
        run(gemini.request_audio({"contents": [{"parts": [{"text": "salom"}]}]}))
    assert e.value.code == "busy" and "band" in str(e.value)


def test_daily_limit_switches_to_spare_model_and_explains(google, monkeypatch):
    main, spare = gemini.settings.GEMINI_TTS_MODEL, gemini.settings.GEMINI_TTS_FALLBACK
    g = google(lambda model, key: (429, DAY) if model == main else (200, GOOD))
    _, used = run(gemini.request_audio({}))
    assert used == spare and [m for m, _ in g.used] == [main] * 3 + [spare]
    run(gemini.request_audio({}))
    assert [m for m, _ in g.used][4:] == [spare]                            # tugagan model bekorga bezovta qilinmaydi
    google(lambda model, key: (429, DAY))
    with pytest.raises(TTSError) as e:
        run(gemini.request_audio({}))
    assert e.value.code == "limit_day" and re.search(r"soat 1[23]:0\d", str(e.value)) and e.value.until > time.time()


def test_refused_text_is_explained_without_technical_words(google):
    google(lambda model, key: (400, {"error": {"message": "INVALID_ARGUMENT blah"}}))
    with pytest.raises(TTSError) as e:
        run(gemini.request_audio({}))
    assert e.value.code == "refused" and "INVALID" not in str(e.value)
    google(lambda model, key: (200, {"candidates": [{"finishReason": "PROHIBITED_CONTENT"}]}))
    with pytest.raises(TTSError) as e:
        run(gemini.request_audio({}))
    assert e.value.code == "refused"


def test_voices_are_described():
    assert len([v for v in VOICES if not v.id.startswith("@")]) == 30 and len(VOICES) == 73
    assert {v.group for v in VOICES} == {*gemini.GROUPS, "Ayol diktorlar", "Erkak diktorlar"}
    assert all(v.note and v.tags for v in VOICES) and all(v.tone for v in VOICES if not v.id.startswith("@"))
    assert all(c[2] in gemini.PLAIN for c in gemini.CHARACTERS.values())
    assert isinstance(VOICES[0], Voice)


def test_the_page_lists_voices_in_order_and_hides_the_broken_one():
    shown = [v for v in VOICES if not v.hidden]
    assert gemini.HIDDEN <= {v.id for v in VOICES} | set(gemini.MADE) and not gemini.HIDDEN & gemini.ANNOUNCERS
    assert len(shown) >= 64 and all(gemini.GeminiEngine().owns(v) for v in gemini.HIDDEN)
    groups = [v.group for v in shown]
    first, second = [[v.group for v in shown if bool(v.section) == side] for side in (False, True)]
    seen = [x for x in gemini.GROUPS if x != gemini.OLD]                 # yasama keksalar ro'yxatda yo'q
    assert list(dict.fromkeys(first)) == seen and groups == first + second                       # guruhlar tartibda, diktorlar alohida
    assert list(dict.fromkeys(second)) == ["Ayol diktorlar", "Erkak diktorlar", *seen[2:]]
    for side in (first, second):
        assert side == sorted(side, key=list(dict.fromkeys(side)).index) and all(side.count(x) >= 2 for x in side)
    assert {"ogil", "qiz", "osmir", "yosh", "orta", "katta"} <= {v.age for v in shown} and not {"bobo", "buvi"} & {v.age for v in shown}
    assert {v.id for v in shown if v.section == "diktor" and not v.id.startswith("@")} == gemini.ANNOUNCERS
    for name, voice in (("Bobo", "@bobo"), ("Otaxon", "@otaxon"), ("Quyon", "@quyoncha"), ("Podshoh", "@podshoh"), ("Dev", "@dev")):
        assert role(name) == voice and voice in gemini.CHARACTERS
    # yashirilgani matnda aniq yozilsa ishlaydi, lekin taklif qilinmaydi
    listed = [replace(v, hidden=v.id == "Zephyr") for v in VOICES]
    assert make_plan("[ovoz: Zephyr] Salom!", listed, "Kore").units[0].voice == "Zephyr"
    assert make_plan("[ovoz: Zephir] Salom!", listed, "Kore").unknown[0]["suggest"] != "ovoz: Zephyr"


def test_characters_get_their_age_from_the_sound_not_from_an_instruction():
    """Bola: ton va tembr ko'tariladi. Keksa: titraydi, lekin davomiyligi va har safargi natijasi bir xil."""
    from app.tone import quaver
    x = (0.3 * np.sin(2 * np.pi * 200 * np.arange(2 * RATE) / RATE)).astype(np.float32)
    high = run(gemini._play(x, "@bola"))
    peak = lambda y: np.argmax(np.abs(np.fft.rfft(y))) * RATE / len(y)  # noqa: E731
    assert abs(peak(high) - 200 * 2 ** (5 / 12)) < 6 and abs(len(high) - len(x)) < 10
    sung = (0.3 * np.sin(2 * np.pi * 280 * np.arange(2 * RATE) / RATE)).astype(np.float32)
    assert abs(peak(run(gemini._play(sung, "@bola"))) - gemini.SHRILL) < 8                     # baland o'qilgani chiyillatilmaydi
    old = run(gemini._play(x, "@bobo"))
    assert len(old) == len(x) and np.array_equal(quaver(x, RATE, 1), quaver(x, RATE, 1)) and not np.array_equal(old, x)
    assert run(gemini._play(x, "Kore")) is x and quaver(x, RATE, 0) is x and len(quaver(x[:0], RATE, 1)) == 0
    assert np.abs(quaver(x, RATE, 1)).max() <= 0.301
