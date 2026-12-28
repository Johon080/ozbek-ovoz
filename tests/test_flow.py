"""Ravonlik: bir xil ovoz va uslubdagi gaplar bir nafasda o'qiladi, keyin ajratiladi; juda qisqa matn yordamchi gaplar orasida o'qiladi."""
import asyncio
import threading
import time
from dataclasses import replace

import numpy as np
import pytest

from app.config import settings
from app.tts import ALL_ENGINES, breath, make_plan, render
from app.tts import gapiring as g
from app.tts.base import RATE, Clip, Unit
from app.tts.render import assemble

from test_breath import tone

ENGINE = ALL_ENGINES["gapiring"]


def units(*texts, **same):
    return [Unit([], t, t, same.get("voice", "f1"), same.get("style", "assistant-warm"), line=n, key=f"k{n}") for n, t in enumerate(texts)]


# ====================================================================== qaysi gaplar birga o'qiladi
def test_sentences_are_read_together_until_something_changes():
    u = units("Samad.", "Muzdek.", "Mayin.", "Mazali.")
    assert breath.runs(u) == [[0, 1, 2, 3]]
    for change in ({"voice": "m1"}, {"emotion": "assistant-calm"}, {"pace": "sekin"}, {"gain": 3.0}, {"rate": 1.2}, {"speaker": "Ali"}):
        u = units("Samad.", "Muzdek.", "Mayin.", "Mazali.")
        for one in u[2:]:
            for name, value in change.items():
                setattr(one, name, value)
        assert breath.runs(u) == [[0, 1], [2, 3]], change
    for stop in ({"pause": 700}, {"soft": True}, {"effects": [(0, "qo'ng'iroq")]}):                 # aniq pauza, abzats yoki effektdan keyin yangi nafas
        u = units("Samad.", "Muzdek.", "Mayin.", "Mazali.")
        for name, value in stop.items():
            setattr(u[1], name, value)
        assert breath.runs(u) == [[0, 1], [2, 3]], stop
    assert breath.runs(units("Bir.", "Ikki.", voice="saida")) == [[0], [1]]                         # Saida gaplarni alohida o'qiydi
    assert breath.runs([]) == []


def test_long_text_is_shared_into_even_breaths():
    text = "Bugun havo juda yaxshi bo\u02bbladi, hamma ko\u02bbchaga chiqadi."                         # 53 belgi
    runs = breath.runs(units(*[text] * 7))
    assert [i for run in runs for i in run] == list(range(7))
    sizes = [sum(len(text) + 1 for _ in run) - 1 for run in runs]
    assert max(sizes) <= breath.USUAL[0] and max(map(len, runs)) - min(map(len, runs)) <= 1          # oxirgi gap yolg'iz qolmaydi
    assert len(breath.runs(units(*[text] * 7, style="narrator-book"))) < len(runs)                   # hikoyachi uzunroq nafas oladi
    long = "Bugun " + "juda yaxshi " * 20 + "kun."
    assert breath.runs(units("Salom!", long, "Xayr!")) == [[0], [1], [2]]                            # chegaradan uzun gap o'z holicha
    a, b = "Birinchi qatorning birinchi gapi shunday, u ancha uzun.", "Shu qatorning ikkinchi gapi."
    u = units(a, b, a, b)
    for n, one in enumerate(u):
        one.line = n // 2
    assert breath.runs(u) == [[0, 1], [2, 3]]                                                        # guruh qator oxirida tugaydi


@pytest.mark.parametrize("texts, said", [
    (["Samad.", "Muzdek."], "Samad. Muzdek."),
    (["Yangi yil aksiyasi", "Hamma narsa arzon."], "Yangi yil aksiyasi. Hamma narsa arzon."),         # sarlavha keyingi gapga yopishmaydi
    (["Olma, uzum", "va anor."], "Olma, uzum, va anor."),
    (["Kecha biz hammamiz birga bozorga borib keldik", "va juda charchadik."],
     "Kecha biz hammamiz birga bozorga borib keldik va juda charchadik."),                           # uzun qator o'rtasida ko'chirilgan gap
    (["U dedi: \u00abKeling!\u00bb", "Biz keldik."], "U dedi: \u00abKeling!\u00bb Biz keldik."),
    (["Narxi:", "besh ming."], "Narxi: besh ming."),
    (["Bitta."], "Bitta."),
    (["Yangi kolleksiya keldi", "\u00absalom\u00bb deb nomlangan"], "Yangi kolleksiya keldi, \u00absalom\u00bb deb nomlangan"),
])
def test_joined_text_keeps_the_stops(texts, said):
    assert breath.flow(units(*texts)) == said


def planned(text, style="assistant-warm"):
    return make_plan(text, asyncio.run(ENGINE.voices()), "f1", salt="gapiring", dialect=ENGINE.dialect, style=style, model="tez").units


@pytest.mark.parametrize("text, said", [
    ("1. Telefon ekranining yorug\u02bbligini pasaytiring\n2. Keraksiz dasturlarni butunlay yopib qo\u02bbying\n3. Tayyor",
     "bir. Telefon ekranining yorug\u02bbligini pasaytiring. ikki. Keraksiz dasturlarni butunlay yopib qo\u02bbying. uch. Tayyor"),
    ("1) Kitobni oching\n2) Sahifani toping", "bir) Kitobni oching. ikki) Sahifani toping"),
    ("a) kitobni oching\nb) sahifani toping", "a) kitobni oching. b) sahifani toping"),
    ("Bizda bor\n- yangi telefon\n- quvvatlagich\n\u2022 quloqchin", "Bizda bor. yangi telefon. quvvatlagich. quloqchin"),
    ("1-qadam: Ilovani oching\n2-qadam: Kodni kiriting", "birinchi qadam: Ilovani oching. ikkinchi qadam: Kodni kiriting"),
    ("15-yanvar kuni majlis\n20-yanvar kuni imtihon", "o\u02bbn beshinchi yanvar kuni majlis. yigirmanchi yanvar kuni imtihon"),
    ("Yozgi kolleksiya keldi\n50% gacha chegirma", "Yozgi kolleksiya keldi, ellik foizgacha chegirma"),
    ("Bizda yangi non va\nshirinliklar bor", "Bizda yangi non va shirinliklar bor"),
    ("Bu yangi telefon\nhaqida qisqacha", "Bu yangi telefon haqida qisqacha"),
    ("Narxi atigi 50 000\nso\u02bbm", "Narxi atigi ellik ming so\u02bbm"),
    ("Uchrashuv endi shu\n26-dekabr kuni", "Uchrashuv endi shu yigirma oltinchi dekabr kuni"),
])
def test_a_line_that_starts_with_a_number_or_a_bullet_is_a_new_item(text, said):
    """"2." modelga "ikki." bo'lib boradi, kichik harfdan boshlanadi: oldingi qatorning davomi deb o'qilmasin."""
    assert breath.flow(planned(text)) == said


WRAPPED = "Bugun biz sizga yangi telefon haqida, uning\nkamerasi va batareyasi haqida gapirib beramiz.\nUni ko\u02bbrib chiqamiz."


def test_a_sentence_wrapped_over_two_lines_has_no_border(local):
    u = planned(WRAPPED)
    assert breath.runs(u) == [[0, 1, 2]] and [len(part) for part in breath.solid(u)] == [2, 1]
    clips = g._slice(tone(-0.1, 1.3, -0.15, 3.3, -0.45, 1.2, -0.5), u, "tez:0")                       # vergulda ham to'xtaladi, qator oxirida emas
    assert [c.joined for c in clips] == [False, True, False] and clips[0].speech == pytest.approx(4.79, abs=0.06)
    assert " ".join(text for _, text in clips[0].marks) == f"{u[0].source} {u[1].source}"             # subtitrda ikkala qator ham bor
    alone = g._slice(tone(-0.1, 1.3, -0.15, 3.3, -0.5), u[:2], "tez:0")
    assert [c.joined for c in alone] == [False, True]


def test_a_wrapped_sentence_is_not_broken_between_breaths():
    first = "Kecha biz hammamiz birga shahar markazidagi eng katta bozorga borib"                      # 67 harf
    u = units("Salom, aziz do\u02bbstlar, bugun sizlarga bir voqeani aytib beraman.", first, "keldik va u yerdan juda ko\u02bbp narsa sotib oldik, keyin esa", "uyga qaytdik.")
    assert breath.runs(u) == [[0], [1, 2, 3]]                                                         # 150 dan sal uzun, lekin bitta gap
    news = planned("Yangi o\u02bbquv yilida maktablarda bir qator\no\u02bbzgarishlar bo\u02bbladi. Xususan, boshlang\u02bbich\nsinflarda darslar soati 45 daqiqadan 40\n"
                   "daqiqaga qisqartiriladi, ota-onalar esa\nfarzandlarining baholarini telefon orqali\nkuzatib borishlari mumkin bo\u02bbladi.")
    assert len(breath.runs(news)) == 1 and [p.split()[0] for p in breath.pieces(breath.flow(news))] == ["Yangi", "Xususan,"]         # gap oxiridan bo'linadi
    poem = units(*["bu qator tinish belgisiz yozilgan va u ellik harfdan oshadi"] * 12)
    assert max(map(len, breath.runs(poem))) == 7 and sum(map(len, breath.runs(poem))) == 12            # cheksiz uzun "gap" baribir bo'linadi


# ====================================================================== bitta ovozni gaplarga ajratish
def test_one_breath_is_cut_back_into_sentences():
    u = units("Bugun havo juda yaxshi.", "Ertaga yomg\u02bbir yog\u02bbadi.", "Soyabon oling.")
    x = tone(-0.1, 1.6, -0.45, 1.7, -0.25, 1.0, -0.5)
    clips = g._slice(x, u, "tez:0")
    assert len(clips) == 3 and not any(c.joined for c in clips)
    assert sum(len(c.pcm) for c in clips) == pytest.approx(len(x) - 0.06 * RATE, abs=0.02 * RATE)      # boshidagi jimlikdan boshqa hech narsa yo'qolmaydi
    assert [c.speech for c in clips] == pytest.approx([1.64, 1.74, 1.04], abs=0.06)
    assert [c.tail for c in clips[:2]] == pytest.approx([0.41, 0.21], abs=0.05)                       # pauzalar modelniki
    assert len({c.breath for c in clips}) == 1 and clips[0].breath
    assert [p for c in clips for _, p in c.marks] == [one.source for one in u]                       # subtitr matni joyida


def test_unclear_border_leaves_the_sentences_joined():
    u = units("Bugun havo juda yaxshi.", "Ertaga yomg\u02bbir yog\u02bbadi.")
    clips = g._slice(tone(-0.1, 3.3, -0.5), u, "tez:0")                                               # orasida jimlik yo'q
    assert not clips[0].joined and clips[1].joined and not len(clips[1].pcm)
    assert clips[0].speech == pytest.approx(3.34, abs=0.05) and len(clips[0].marks) == 2
    loud = g._slice(3 * tone(-0.1, 1.6, -0.45, 1.7, -0.4), u, "tez:0")
    assert max(int(np.abs(c.pcm.astype(int)).max()) for c in loud) <= 0.991 * 32767                   # baland ovoz kesilib qolmaydi


def test_a_border_that_leaves_a_line_almost_silent_is_not_trusted():
    u = units("Yangi mavsum", "yangi narxlar")
    near = g._slice(tone(-0.1, 0.12, -0.2, 1.25, -0.5), u, "tez:0")                                   # birinchi qatorga faqat nafas ovozi tushgan
    assert [c.joined for c in near] == [False, True] and near[0].speech == pytest.approx(1.61, abs=0.06)
    assert [c.joined for c in g._slice(tone(-0.1, 0.65, -0.2, 0.7, -0.5), u, "tez:0")] == [False, False]


def test_whole_breath_is_read_once_and_a_faulty_one_sentence_by_sentence(local, monkeypatch):
    u = units("Bugun havo juda iliq, hamma bola bog\u02bbda, biz ham.", "Erta esa qor yog\u02bbar, bir oz sovuq, kiyim oling.")
    clips = ENGINE._read(u, True, threading.Event())
    assert [c["text"] for c in local.calls] == [breath.flow(u)] and not any(c.faults for c in clips)
    assert clips[0].breath == clips[1].breath != ""

    faults = lambda n: lambda x, *a, **k: type("R", (), {"faults": ["shovqin"] * n(len(x) / RATE), "score": 10.0 * n(len(x) / RATE)})()  # noqa: E731
    local.calls.clear()
    monkeypatch.setattr(g.listen, "check", faults(lambda s: 2 if s > 5 else 0))                      # birga o'qilgani nuqsonli, alohidasi toza
    clips = ENGINE._read(u, True, threading.Event())
    assert len(local.calls) == 4 and [c["text"] for c in local.calls[2:]] == [one.text for one in u]
    assert not any(c.faults or c.breath for c in clips) and len(clips) == 2
    local.calls.clear()
    monkeypatch.setattr(g.listen, "check", faults(lambda s: 1))                                      # alohida o'qish ham yordam bermadi
    clips = ENGINE._read(u, True, threading.Event())
    assert clips[0].breath and [c.faults for c in clips] == [["shovqin"], ["shovqin"]]
    with pytest.raises(g.Stopped):
        stop = threading.Event()
        stop.set()
        ENGINE._read(u, True, stop)
    local.calls.clear()
    wrapped = planned(WRAPPED)[:2]                                                                   # bitta gap ikki qatorda: yarmi alohida o'qilmaydi, ogohlantirish yo'qolmaydi
    clips = ENGINE._read(wrapped, True, threading.Event())
    assert {c["text"] for c in local.calls} == {breath.flow(wrapped)} and [c.faults for c in clips] == [["shovqin"], []] and clips[1].joined


def test_any_line_of_a_breath_can_be_read_differently(local):
    u = planned(WRAPPED)[:2]
    for n in range(2):
        one = [replace(x, take=777 if i == n else 0) for i, x in enumerate(u)]
        local.calls.clear()
        ENGINE._read(one, True, threading.Event())
        assert [c["seed"] for c in local.calls] == [777]                                             # ilgari ikkinchi qatorda "Qayta" xuddi o'sha ovozni berardi


def test_joined_lines_are_read_again_when_only_one_of_them_changes(local):
    async def go():
        head, tail = WRAPPED.splitlines()[:2]
        first = await render(f"{head}\n{tail}", "gapiring", "f1")
        assert [c.joined for c in first.clips] == [False, True]
        for changed, fresh in ((f"{head}\n{tail}", 0), (f"{head}\n[tezlik 1.3]{tail}", 2), (f"{head}\n[balandlik +4]{tail}", 2), (f"{head}\n\n{tail}", 2)):
            again = await render(changed, "gapiring", "f1", stock=first.stock())
            assert again.fresh == fresh, changed
    asyncio.run(go())


def test_start_counts_the_joined_lines_that_will_be_read_again(local, tmp_path, monkeypatch):
    """Kunlik hisob va aytiladigan vaqt ham o'sha qoidada: bitta qatorga tezlik qo'yilsa, unga ulangan qator ham qayta o'qiladi."""
    from fastapi.testclient import TestClient

    import app.main as main
    from app import studio
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    spent, real = [], studio.spend
    monkeypatch.setattr(studio, "spend", lambda engine, address, chars: (spent.append(chars), real(engine, address, chars)))
    head, tail = WRAPPED.splitlines()[:2]
    with TestClient(main.app) as c:
        def make(text, **k):
            job = c.post("/api/jobs", json={"text": text, "engine": "gapiring", **k}).json()
            for _ in range(400):
                state = c.get(f"/api/jobs/{job['id']}").json()
                if state["state"] in ("done", "error"):
                    return state
                time.sleep(0.05)
        first = make(f"{head}\n{tail}")
        again = make(f"{head}\n[tezlik 1.3]{tail}", base=first["id"])
        assert first["state"] == again["state"] == "done" and again["result"]["fresh"] == 2
    assert spent == [len(head) + len(tail)] * 2


# ====================================================================== juda qisqa matn
def test_short_text_is_cut_out_of_the_helper_sentences():
    text, head, tail = "Tez. Arzon. Sifatli.", (-0.1, 1.1, -0.4), (-0.45, 0.85, -0.5)
    assert breath.around(text) == "Bugun havo yaxshi. Tez. Arzon. Sifatli. Ertaga ko'rishamiz."
    x = tone(*head, 0.35, -0.3, 0.5, -0.3, 0.6, *tail)
    y = breath.middle(x, text)
    assert len(y) / RATE == pytest.approx(0.04 + 0.35 + 0.3 + 0.5 + 0.3 + 0.6 + 0.41, abs=0.05)        # matn va undan keyingi tabiiy pauza
    assert breath.middle(tone(*head, 0.35, -0.3, 0.5, -0.45, 1.5, -0.5), text) is None                # oxirgi so'z yordamchi gapga yopishgan
    assert breath.middle(tone(*head, 0.35, -0.3, 0.5, -0.3, 0.6, -0.45, 1.6, -0.5), text) is None     # oxirida ortiqcha so'z
    assert breath.middle(tone(-0.1, 3.0, -0.5), text) is None                                         # to'xtamay o'qilgan
    assert breath.middle(np.zeros(0, np.float32), text) is None


def test_helper_sentences_only_where_they_help(monkeypatch):
    asked = []

    def say(text, voice, style, pace, seed, stop, whole=False):
        asked.append((text, whole, seed))
        return tone(-0.1, 1.1, -0.4, 0.6, -0.45, 0.85, -0.5) if whole and good else tone(-0.1, 0.6, -0.5)
    monkeypatch.setattr(ENGINE, "_prepare", lambda unit: "f1")
    monkeypatch.setattr(ENGINE.store, "folder", lambda quality: None)
    monkeypatch.setattr(ENGINE.speaker, "say", say)
    monkeypatch.setattr(ENGINE.speaker, "quality", "tez")
    good, one, stop = True, units("Muzdek."), threading.Event()
    clip, = ENGINE._read(one, True, stop)
    assert asked == [(breath.around("Muzdek."), True, 0)] and clip.speech == pytest.approx(0.64, abs=0.06)
    asked.clear()
    good = False                                                                                     # joyi topilmadi: uch urinishdan keyin yolg'iz o'qiladi
    clip, = ENGINE._read(one, True, stop)
    assert [a[1] for a in asked] == [True, True, True, False] and clip.model == "tez:15838" and not clip.faults
    asked.clear()
    ENGINE._read(one, False, stop)                                                                   # telefon: kutdirmaydi
    ENGINE._read(units("Bugun havo juda yaxshi bo\u02bbladi, hamma ko\u02bbchaga chiqadi, quyosh porlaydi."), False, stop)
    monkeypatch.setattr(ENGINE.speaker, "quality", "yengil")
    ENGINE._read(one, True, stop)
    assert not any(a[1] for a in asked)


def test_waiting_time_counts_breaths_and_helper_sentences(monkeypatch):
    monkeypatch.setattr(ENGINE.speaker, "rate", {"tez": 1.0, "yengil": 1.0})
    monkeypatch.setattr(ENGINE.speaker, "quality", "tez")
    text = "Bugun havo juda yaxshi bo\u02bbladi, hamma ko\u02bbchaga chiqadi."
    together, short = units(text, text), units("Muzdek.")
    spoken = lambda u: sum(g.length(one.text, one.emotion) for one in u)  # noqa: E731
    assert ENGINE.estimate(together, "tez") == pytest.approx(spoken(together) + g.TAIL)
    assert ENGINE.estimate(short, "tez") > spoken(short) + 2 * g.TAIL + 1.5
    monkeypatch.setattr(ENGINE.speaker, "quality", "yengil")
    assert ENGINE.estimate(short, "yengil") == pytest.approx(spoken(short) + g.TAIL)


# ====================================================================== yig'ish
def test_a_breath_keeps_its_own_pauses_and_levels():
    def clip(level, speech, tail, name):
        return Clip(np.concatenate([(tone(speech) * level * 32767).astype(np.int16), np.zeros(int(tail * RATE), np.int16)]), speech, breath=name)
    u = units("Bir.", "Ikki.", "Uch.")
    for one in u:
        one.line = 0
    level = lambda track, n: float(np.sqrt((track.pcm[int(track.spans[n][0] * RATE):int(track.spans[n][1] * RATE)] ** 2).mean()))  # noqa: E731
    same = assemble(u, [clip(1, 1.0, 0.05, "a"), clip(0.4, 1.0, 0.7, "a"), clip(1, 1.0, 0.3, "a")])
    gaps = [b[0] - a[1] for a, b in zip(same.spans, same.spans[1:])]
    assert gaps == pytest.approx([0.05, 0.18], abs=0.02)                                             # qisqasi cho'zilmaydi, 0,7 soniyalik to'xtash esa ravon nutqdagidek
    assert level(same, 1) / level(same, 0) == pytest.approx(0.4, abs=0.08)                           # sekinroq aytilgani sekinroq qoladi
    apart = assemble(u, [clip(1, 1.0, 0.05, ""), clip(0.4, 1.0, 0.7, ""), clip(1, 1.0, 0.3, "")])
    assert apart.spans[1][0] - apart.spans[0][1] > 0.075 and level(apart, 1) / level(apart, 0) > 0.5


def test_stopped_reading_ends_with_the_last_sound():
    x = tone(-0.1, 1.0, -0.3, 0.5)                                                                   # 1,1 da gap tugadi, 1,4 da ortiqcha so'z boshlandi
    y = breath.ending(x, 1.1)
    assert len(y) / RATE == pytest.approx(1.5, abs=0.02) and np.abs(y[int(1.36 * RATE):]).max() == 0
    assert np.array_equal(y[:int(1.1 * RATE)], x[:int(1.1 * RATE)])
    assert len(breath.ending(tone(-0.1, 1.0, -0.05), 1.1)) == pytest.approx(1.5 * RATE, abs=0.02 * RATE)


def test_saved_breath_is_reused_as_it_was(local, tmp_path, monkeypatch):
    from app.library import Library
    from app.tts import render
    text = "Bugun havo juda iliq, biz ham bog\u02bbda. Erta esa bir oz qor yog\u02bbar. Hamma iliq kiyim olsin."
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)

    async def go():
        first, lib, rid = await render(text, "gapiring", "f1"), Library(), "a" * 32
        lib.load()
        await lib.save({"id": rid, "created": time.time(), "owner": "x"}, first.stock(), first.audio)
        saved = await lib.stock(rid)
        assert len({c.breath for c in first.clips}) == 1 and first.clips[0].breath
        assert [c.breath for _, got in saved for c in got] == [c.breath for c in first.clips]
        local.calls.clear()
        again = await render(text, "gapiring", "f1", stock=saved)
        assert not local.calls and again.track.spans == first.track.spans
    asyncio.run(go())


# ====================================================================== katta model kichik diskda
def test_models_that_do_not_fit_live_on_the_temporary_disk(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "MODELS_DIR", tmp_path / "doimiy")
    monkeypatch.setattr(g.tempfile, "gettempdir", lambda: str(tmp_path / "vaqtincha"))
    monkeypatch.setattr(settings, "GAPIRING_MODELS", ["yengil", "saida"])
    store = g.Store()
    for q in ("yengil", "saida"):
        for name in g.FILES[q]:
            path = store.root(q) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"x")
    other = tmp_path / "doimiy" / "boshqa.txt"
    other.write_text("meniki", encoding="utf-8")
    store.tidy()
    assert all((store.root(q) / name).exists() for q in ("yengil", "saida") for name in g.FILES[q])   # taklif qilinayotganiga tegilmaydi
    old = {q: store.root(q) for q in ("yengil", "saida")}
    monkeypatch.setattr(settings, "GAPIRING_MODELS", ["tez", "saida"])
    monkeypatch.setattr(settings, "MODELS_TEMP", ["saida"])
    assert store.root("saida") == tmp_path / "vaqtincha" / "ovoz-modellar" / old["saida"].relative_to(tmp_path / "doimiy")
    assert store.root("tez").is_relative_to(tmp_path / "doimiy")
    store.tidy()
    assert not any((old[q] / name).exists() for q in old for name in g.FILES[q]) and other.exists()   # joy bo'shadi, begona faylga tegilmadi


@pytest.mark.parametrize("personal, listed, cleaned", [(False, ["tez", "saida"], 1), (False, [], 0), (True, ["tez"], 0)])
def test_old_models_leave_only_the_small_server(monkeypatch, personal, listed, cleaned):
    seen = []
    monkeypatch.setattr(settings, "PERSONAL", personal)
    monkeypatch.setattr(settings, "GAPIRING_MODELS", listed)
    monkeypatch.setattr(settings, "GAPIRING_AUTO_DOWNLOAD", False)
    monkeypatch.setattr(ENGINE, "_trouble", "")
    monkeypatch.setattr(ENGINE.store, "folder", lambda q: None)
    monkeypatch.setattr(ENGINE.store, "tidy", lambda: seen.append(1))
    asyncio.run(ENGINE.warm())
    assert len(seen) == cleaned
