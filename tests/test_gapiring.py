"""Gapiring (shu kompyuterdagi ovoz): uslublar, belgilar, o'qish, model fayllari, studiya yo'llari, loyihalar."""
import asyncio
import hashlib
import json
import os
import tempfile
import threading
import time
import wave
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest
from aiohttp import web
from fastapi.testclient import TestClient

import app.main as main
from app import audio, local_api, manners, studio
from app.config import settings
from app.emotions import EMOTIONS, EVENTS, Segment, fold, parse_script, tone_names
from app.listen import letters
from app.scene import AMBIENCE, EFFECTS
from app.tts import ALL_ENGINES, get_engine, make_plan, render
from app.tts import cores, ear, gapiring as g, saida
from app.tone import shape
from app.tts.gemini import CHARACTERS
from app.tts.base import RATE, SynthOptions, TTSError, close_http

ENGINE = ALL_ENGINES["gapiring"]


# ====================================================================== uslublar ro'yxati
def test_every_supported_combination_is_offered_and_nothing_else():
    want = {"operator": "neutral warm cheerful empathetic calm dictation persuasive brisk serious",
            "assistant": "neutral warm cheerful empathetic calm dictation soothing serious",
            "assistant_formal": "neutral warm cheerful empathetic calm dictation soothing serious",
            "narrator": "book article news tale",
            "emotional": "angry upset irritated worried tired sceptical confused hurried joking grateful curious friendly calm elderly"}
    pairs = {(m.role, m.manner) for m in manners.MANNERS.values()}
    assert pairs == {(r, m) for r, ms in want.items() for m in ms.split()} and len(pairs) == 43
    for key, m in manners.MANNERS.items():
        assert m.group in manners.GROUPS and m.sample and m.note and (m.near in EMOTIONS or m.near == "/"), key
        assert parse_script(f"[{m.write}] Salom.", dialect=ENGINE.dialect).segments[0].emotion == key       # yozilgan belgi aynan shu uslub
    writes = [fold(m.write) for m in manners.MANNERS.values()]
    assert len(writes) == len(set(writes))


def test_missing_tones_and_sounds_are_not_faked():
    assert set(manners.TONES) <= set(EMOTIONS) and set(manners.SOUNDS) <= {*EVENTS, *manners.SOUNDS}
    assert all(v is None or v in manners.MANNERS for v in manners.TONES.values())
    for name in ("pichirlab", "baqirib", "hayron", "yiglab"):
        assert manners.TONES[name] is None
        with pytest.raises(TTSError, match="uslubi yo"):
            ENGINE.style(name)
    assert {v for v in manners.SOUNDS.values() if v} == {"[laugh]", "[sigh]", "[breath]"}
    assert ENGINE.style("sokin") in manners.MANNERS and ENGINE.style(None) == ENGINE.default_style == "assistant-warm"
    assert ENGINE.style("operator samimiy") == "operator-warm" and ENGINE.style("tez") == ENGINE.default_style


def test_presets_point_to_real_styles_and_say_what_is_missing():
    voices = {v.id for v in g.VOICES}
    here = {p["key"]: p for p in ENGINE.presets()}
    for p in here.values():
        assert p["available"] == ("style" in p), p
        if p["available"]:
            assert p["style"] in manners.MANNERS and p.get("ambience", "yomgir") in AMBIENCE
            assert not p.get("voice") or f"f1-{p['voice']}" in voices and f"m1-{p['voice']}" in voices
        else:
            assert p["why"]
    assert {k for k, p in here.items() if not p["available"]} == {"hayron", "pichirlab", "baland"}
    assert "haqiqiy bola ovozi emas" in here["multfilm"]["why"]
    google = get_engine("gemini").presets()
    assert len(google) >= 20 and all(p["available"] and (not p["style"] or p["style"] in EMOTIONS) for p in google)


def test_effects_are_labelled_as_effects():
    voices = asyncio.run(ENGINE.voices())
    assert [v.id for v in voices[:3]] == ["f1", "m1", "saida"] and all(v.real and v.license for v in voices[:3])
    for v in voices[3:]:
        changed = bool(v.pitch or v.timbre or v.quaver)                    # faqat uslubi boshqasi (diktor, ertakchi) - o'sha ovozning o'zi
        assert v.real != changed and v.base in ("f1", "m1") and ("effekt" in v.note) == changed and v.license and v.tags
        assert v.gender in ("ayol", "erkak", "bola") and (not v.habit or v.habit in manners.MANNERS) and (changed or v.habit)


def test_every_section_has_its_own_people():
    """Uchala bo'limda ham bolalar, yoshlar va dublaj ovozlari bor, yasama keksalar yo'q; dialogda har tizim o'zinikini oladi."""
    google = asyncio.run(get_engine("gemini").voices())
    for mine in (asyncio.run(ENGINE.voices()), [v for v in google if not v.section], [v for v in google if v.section]):
        mine = [v for v in mine if not v.hidden]
        assert {"ogil", "qiz", "osmir", "yosh"} <= {v.age for v in mine} and not {"bobo", "buvi"} & {v.age for v in mine}
        for group in (g.YOUNG, g.KIDS, g.DUB):
            assert len({v.name for v in mine if v.group == group}) >= 2, group
    plan = _plan("Bobo: Kel, bolam.\nBuvi: Choy tayyor.\nDev: Kim u?", style=None)
    assert [(u.voice, u.emotion) for u in plan.units] == [("m1", "assistant-warm"), ("f1", "assistant-warm"), ("m1-dev", "assistant_formal-serious")]
    assert _plan("[ovoz: m1-bobo] [xursand] Zo'r!").units[0].emotion == "assistant-cheerful"          # tanlangan uslub ustun


def test_old_voice_trembles_and_slows_down():
    from app.tts.base import RATE, Clip, Unit, polish
    sound = (np.sin(2 * np.pi * 150 * np.arange(RATE) / RATE) * 9000).astype(np.int16)
    old = replace(g.M1, id="x", quaver=1.0, pace=0.8)
    (clip,) = asyncio.run(polish([Unit([], "a", "a", "x")], [Clip(sound, 1.0)], {"x": old}))
    assert abs(len(clip.pcm) / RATE - 1.25) < 0.06 and abs(clip.speech - 1.25) < 0.06
    google = asyncio.run(get_engine("gemini").voices())
    assert all(v.real != bool(c and (c.pitch or c.timbre or c.quaver)) for v in google for c in [CHARACTERS.get(v.id)])


# ====================================================================== matndagi belgilar
def _plan(text, **k):
    voices = asyncio.run(ENGINE.voices())
    k.setdefault("style", ENGINE.default_style)
    return make_plan(text, voices, "f1", dialect=ENGINE.dialect, salt="gapiring", **k)


def test_tags_choose_style_voice_speed_and_effects():
    p = _plan("Salom. [ertak] Bir bor ekan. [ovoz: m1] Bobo keldi. [tezlik 1.2] Tez aytdi. [oddiy] Tamom. [effekt: qo\u02bbng\u02bbiroq] Yana.")
    assert [(u.voice, u.emotion, u.rate) for u in p.units] == [
        ("f1", "assistant-warm", 1.0), ("f1", "narrator-tale", 1.0), ("m1", "narrator-tale", 1.0),
        ("m1", "narrator-tale", 1.2), ("m1", "assistant-warm", 1.2), ("m1", "assistant-warm", 1.2)]
    assert p.units[4].effects[0][1] == "qongiroq" and not p.unknown and not p.cannot
    p = _plan("[effekt: pop] Boshladik!\nIkkinchi qator.")
    assert p.intro and p.intro[0][1] == "pop" and p.units[0].voice == "f1"


def test_unsupported_tags_are_reported_not_read_aloud():
    p = _plan("[pichirlab] Bu sir. [yotal] Narxi arzon. [operator samimy] Salom. [effekt: qongirok] Tamom. [ovoz: kore] Xo\u02bbp.")
    assert p.cannot == ["pichirlab", "yotal"]
    assert [(u["tag"], u["suggest"]) for u in p.unknown] == [("[operator samimy]", "operator samimiy"),
                                                             ("[effekt: qongirok]", "effekt: qo\u02bbng\u02bbiroq"), ("[ovoz: kore]", "")]
    assert "[" not in " ".join(u.text for u in p.units)


def test_mostly_silent_sounds_are_sent_but_said():
    """Xo'rsinish va nafas modelda bor, lekin ko'pincha eshitilmaydi: yashirilmaydi, aytiladi."""
    p = _plan("[xo'rsinib] Mayli. [kulgi] Zo'r. [nafas] Xo'p.")
    assert p.weak == ["xorsinib", "nafas"] and not p.cannot and "[sigh]" in p.units[0].text
    assert [s["key"] for s in ENGINE.sounds()] == ["kulgi"]
    assert make_plan("[xo'rsinib] Mayli.", [], "Kore").weak == []


def test_tone_names_of_the_other_system_are_understood():
    """Matn bir tizimda yozilib, ikkinchisida ochilsa ham belgilar taniladi (yoki yo'qligi aytiladi)."""
    here, google = tone_names(ENGINE.dialect), tone_names()
    assert here["xursand"] == "yordamchi quvnoq" and here[fold("operator samimiy")] == "operator samimiy"
    assert here["pichirlab"] == here["hayron"] == "" and "tez" not in here
    assert google[fold("operator samimiy")] == "mehribon" and google["xursand"] == "xursand" and google["pichirlab"] == "pichirlab"
    assert all(v in EMOTIONS or v == "oddiy" for v in google.values())
    writes = {m.write for m in manners.MANNERS.values()}
    assert all(v in writes or v in ("", "oddiy") for v in here.values())


def test_pace_is_a_mark_not_a_style():
    p = _plan("[jahldor] Yetar! [tez] Ketdik. [sekin] Asta. [oddiy tezlik] Bo\u02bbldi.")
    assert p.units[0].emotion == "emotional-angry" and [u.pace for u in p.units][:3] == [None, "tez", "sekin"]
    assert {u.emotion for u in p.units} == {"emotional-angry"}
    assert g.native_pace("operator-warm", "tez") and not g.native_pace("emotional-angry", "tez")
    assert g.native_pace("narrator-news", "tez") and not g.native_pace("narrator-news", "sekin")
    assert g.native_pace("narrator-article", "sekin") and not g.native_pace("assistant-neutral-hesitant", "tez")


def test_english_names_of_breath_are_understood():
    for tag in ("[breath]", "[inhale]", "[exhales]"):
        p = _plan(f"{tag} Salom, do\u02bbstlar.")
        assert "[breath]" in p.units[0].text and not p.unknown, tag


def test_same_text_still_reads_on_google():
    s = parse_script("[ertak] Bir bor ekan. [operator samimiy] Salom. [effekt: pop] [yangiliklar] Bugun.")
    assert not s.unknown and [x.emotion for x in s.segments if x.kind == "text"][0] == "hikoya"
    assert [x.text for x in s.segments if x.kind == "effect"] == ["pop"]


def test_long_text_is_cut_into_sentences_the_model_can_hold():
    text = "Bu juda uzun gap bo\u02bblib, " + "unda ko\u02bbp so\u02bbzlar ketma-ket keladi, " * 14 + "nihoyat tugaydi. Qisqa gap."
    p = _plan(text)
    assert len(p.units) >= 3 and max(len(u.text) for u in p.units) <= 340                # yana uzunini paketning o'zi bo'ladi
    assert "".join(letters(u.text) for u in p.units) == letters(text)                    # bitta ham so'z tushib qolmaydi


# ====================================================================== Saida: yonidagi ikkinchi model
def test_uzbek_latin_becomes_cyrillic_the_way_it_is_said():
    said = {"O\u02bbg\u02bbil bolalar cho\u02bblda": "\u045e\u0493\u0438\u043b \u0431\u043e\u043b\u0430\u043b\u0430\u0440 \u0447\u045e\u043b\u0434\u0430",
            "Is\u02bchoq yo\u02bbl eshik yetti": "\u0438\u0441\u04b3\u043e\u049b \u0439\u045e\u043b \u044d\u0448\u0438\u043a \u0435\u0442\u0442\u0438",
            "obyekt premyera konstitutsiya ketsa": "\u043e\u0431\u044a\u0435\u043a\u0442 \u043f\u0440\u0435\u043c\u044c\u0435\u0440\u0430 \u043a\u043e\u043d\u0441\u0442\u0438\u0442\u0443\u0446\u0438\u044f \u043a\u0435\u0442\u0441\u0430",
            "san\u02bcat aeroport": "\u0441\u0430\u043d\u044a\u0430\u0442 \u0430\u044d\u0440\u043e\u043f\u043e\u0440\u0442"}
    assert {k: saida.cyrillic(k) for k in said} == said
    assert saida.respell("iPhoneni Clickda, SMS va BMT") == "ayfonni klikda, es-em-es va be-em-te"
    assert saida.respell("Itlar maxsus proza kliklab") == "Itlar maxsus proza kliklab"             # so'zning ichiga tegilmaydi


def test_saida_reads_plainly_and_says_so(local):
    p = _plan("[ovoz: saida] Salom. [xursand] Zo\u02bbr! [kulgi] Rahmat.")
    assert p.flat == ["Saida"] and [(u.voice, u.emotion) for u in p.units] == [("saida", None)] * 2 and "[" not in "".join(u.text for u in p.units)
    assert _plan("[ovoz: saida] Salom.").flat == [] and _plan("[xursand] Zo\u02bbr!").flat == []
    r = asyncio.run(_render("Salom. [ovoz: saida] [sekin] Marhamat.", pace="tez"))
    assert [(c["voice"], c["pace"], c["seed"]) for c in local.calls] == [("f1", "tez", 0), ("saida", "sekin", 0)] and r.fresh == 2


def test_saida_needs_its_own_model(local, monkeypatch):
    monkeypatch.setattr(settings, "PERSONAL", True)
    monkeypatch.setattr(ENGINE.store, "folder", lambda q: None if q == "saida" else "shu yerda")
    ENGINE.ready("tez", "f1")
    with pytest.raises(TTSError, match="Saida ovozi.*yuklab olinmagan"):
        ENGINE.ready("tez", "saida")
    with pytest.raises(TTSError, match="Saida ovozi.*yuklab olinmagan"):
        asyncio.run(_render("[ovoz: saida] Salom."))
    two = "Malika: Salom, qalaysan?\nLola: Yaxshi, rahmat!"
    assert [r.voice for r in _plan(two).roles] == ["f1", "f1-qiz18"]                          # modeli yo'q ovoz o'zi tanlanmaydi
    monkeypatch.setattr(ENGINE.store, "folder", lambda q: "shu yerda")
    assert [r.voice for r in _plan(two).roles] == ["f1", "f1-qiz18"]                          # ro'yxatdan olingan ovoz ham o'zi tanlanmaydi


# ====================================================================== o'qish
LONG = "Bugun havo juda yaxshi va quyoshli bo\u02bbladi, soyabon olib chiqish shart emas, bemalol sayr qiling."


async def _render(text, **k):
    return await render(text, "gapiring", k.pop("voice", None), **k)


def test_reading_uses_voice_style_and_pace(local):
    r = asyncio.run(_render("Salom. [ovoz: m1] [operator samimiy] Marhamat.", pace="tez"))
    assert [(c["voice"], c["style"], c["pace"]) for c in local.calls] == [("f1", "assistant-warm", "tez"), ("m1", "operator-warm", "tez")]
    assert r.fresh == 2 and 0.5 < r.duration < 10 and not r.notes and [c.model.split(":")[0] for c in r.clips] == ["tez", "tez"]


def test_effect_voice_reads_with_its_base_and_shifts_later(local, monkeypatch):
    asked = []

    async def spy(x, rate, pitch, timbre):
        asked.append((pitch, timbre))
        return await shape(x, rate, pitch, timbre)
    monkeypatch.setattr("app.tts.base.shape", spy)
    plain = asyncio.run(_render(LONG))
    deep = asyncio.run(_render(LONG, voice="f1-yogon"))
    mixed = asyncio.run(_render(LONG, voice="f1-yogon", pitch=1, timbre=0.5))
    assert {c["voice"] for c in local.calls} == {"f1"} and asked == [(-2.5, -1.2), (-1.5, -0.7)]
    assert abs(len(plain.track.pcm) - len(deep.track.pcm)) < 0.02 * RATE and not np.array_equal(plain.track.pcm, deep.track.pcm)
    assert np.array_equal(plain.clips[0].pcm, deep.clips[0].pcm) and np.array_equal(plain.clips[0].pcm, mixed.clips[0].pcm)   # asl yozuv


def test_pitch_and_timbre_move_separately():
    """Sun'iy unli tovush: 140 Hz ton, 800 va 2400 Hz atrofida tomoq rezonansi."""
    n = 2 * RATE
    t = np.arange(n) / RATE
    x = sum(np.sin(2 * np.pi * 140 * k * t + k * k) * sum(np.exp(-(((140 * k - f) / 400) ** 2)) for f in (800, 2400)) for k in range(1, 40))
    x = (0.3 * x / np.abs(x).max()).astype(np.float32)

    def look(y):
        p = np.abs(np.fft.rfft(y[RATE // 2:-RATE // 2] * np.hanning(RATE))) ** 2                 # 1 Hz li qadam
        ton = max(np.arange(100, 200, 0.5), key=lambda f: sum(p[int(round(f * k))] for k in range(1, 25)))
        return ton, float((p[:4000] * np.arange(4000)).sum() / p[:4000].sum())
    (ton, throat), (up, same), (keep, thin) = (look(asyncio.run(shape(x, RATE, a, b))) for a, b in ((0, 0), (3, 0), (0, 3)))
    assert abs(up / ton - 2 ** (3 / 12)) < 0.01 and abs(same / throat - 1) < 0.08
    assert keep == ton and thin / throat > 1.1
    assert len(asyncio.run(shape(x, RATE, -4, 2))) == n


def test_broken_reading_is_tried_again_and_redo_takes_another_seed(local):
    local.broken = 1
    r = asyncio.run(_render(LONG))
    assert [c["seed"] for c in local.calls] == [0, 7919] and not r.notes
    local.calls.clear()
    local.broken = 9
    r = asyncio.run(_render(LONG))
    assert len(local.calls) == 3 and r.notes[0]["code"] == "check" and "shovqin" in r.notes[0]["text"]
    local.calls.clear()
    local.broken = 0
    again = asyncio.run(_render(LONG, stock=r.stock(), redo={r.plan.units[0].key}))
    assert again.fresh == 1 and local.calls[0]["seed"] not in (0, 7919)
    local.calls.clear()
    assert asyncio.run(_render(LONG, stock=again.stock(), pitch=2, timbre=0)).fresh == 0 and not local.calls


def test_amount_on_the_phone_is_checked(local, monkeypatch, tmp_path):
    """Telefonda gap kutilmaydi, lekin qarz summasi noto'g'ri aytilmasin: sonli gap eshitib tekshiriladi, ko'pi bilan 3 marta o'qiladi."""
    heard = []
    monkeypatch.setattr(ENGINE.store, "folder", lambda quality: tmp_path)
    monkeypatch.setattr(ENGINE.speaker, "hear", lambda folder, x, text, talaffuz: heard.append(text) or ear.judge(text, text.replace("milliard", "million")))
    say = lambda text: asyncio.run(ENGINE.synth_line([Segment("text", text)], "f1", SynthOptions()))  # noqa: E731
    assert say("Assalomu alaykum, sizni bezovta qilyapmanmi?") and heard == []
    assert say("Qarzingiz ikki milliard so\u02bbm.") and len(heard) == 3
    heard.clear()
    assert say("Qarzingiz ikki million so\u02bbm.") and len(heard) == 1


def test_big_amount_comes_with_a_warning_until_the_ear_is_there(local, monkeypatch, tmp_path):
    """Katta summani model adashtirishi mumkin: gaplarni quloq eshitmagan bo'lsa, egasi o'zi eshitishi kerakligi aytiladi."""
    said = lambda text, **k: [n["code"] for n in asyncio.run(render(text, "gapiring", "f1", **k)).notes]  # noqa: E731
    assert said("Loyiha qiymati 5 milliard so\u02bbm.") == ["sum"] and said("Qoldiq 2 500 000 so\u02bbm.") == ["sum"]
    assert said("Narxi 527 000 so\u02bbm.") == [] and said("Bugun havo yaxshi.") == []
    monkeypatch.setattr(ENGINE.store, "folder", lambda quality: tmp_path)
    monkeypatch.setattr(ENGINE.speaker, "hear", lambda folder, x, text, talaffuz: ear.judge(text, text))
    assert said("Loyiha qiymati 5 milliard so\u02bbm.") == []


def test_speed_the_model_cannot_do_is_added_afterwards(local):
    text = "Bugun havo juda yaxshi va quyoshli bo\u02bbladi."
    usual = asyncio.run(_render(text, style="emotional-angry"))
    fast = asyncio.run(_render(text, style="emotional-angry", pace="tez"))
    assert usual.clips[0].speech / 1.25 < fast.track.seconds < usual.track.seconds / 1.05


def test_cancel_stops_the_model_in_the_middle(local):
    local.slow = 0.05

    async def go():
        task = asyncio.create_task(_render("Bu gap juda uzun davom etadi va o\u02bbrtasida to\u02bbxtatiladi albatta."))
        await asyncio.sleep(0.2)
        task.cancel()
        started = time.time()
        with pytest.raises(asyncio.CancelledError):
            await task
        await asyncio.sleep(0.15)
        return time.time() - started
    assert asyncio.run(go()) < 0.4 and "stopped" in local.calls[0]


def test_tracks_are_separate(local, tmp_path):
    out = {}
    for only in (None, "ovoz", "fon", "asl"):
        path = str(tmp_path / f"{only}.wav")
        asyncio.run(_render("Salom. [effekt: pop] Marhamat.", ambience="yomgir", only=only, wav=path))
        with wave.open(path) as w:
            out[only] = w.getnframes(), np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(float)
    loud = {k: 20 * np.log10(np.sqrt((x ** 2).mean()) + 1e-6) for k, (_, x) in out.items()}
    assert loud["fon"] < loud["ovoz"] - 6 and loud["fon"] > 10
    assert out["ovoz"][0] < out[None][0]                                               # fon ovozdan keyin so'nadi


def test_model_not_ready_is_explained(local, monkeypatch):
    monkeypatch.setattr(ENGINE.store, "folder", lambda q: None)
    with pytest.raises(TTSError, match="serverda hali tayyor emas"):                    # umumiy serverda mehmon uni yuklay olmaydi
        ENGINE.ready("tez")
    monkeypatch.setattr(settings, "PERSONAL", True)
    with pytest.raises(TTSError, match="yuklab olinmagan") as e:
        asyncio.run(_render("Salom."))
    assert e.value.code == "model"
    monkeypatch.setattr(ENGINE, "_trouble", "gapiring o\u02bbrnatilmagan")
    with pytest.raises(TTSError, match="hali sozlanmagan"):
        ENGINE.ready("tez")
    with pytest.raises(TTSError, match="degan model"):
        ENGINE.quality("zor")


def test_own_voice_needs_written_consent(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "MODELS_DIR", tmp_path)
    for name, card in (("buvi", {"name": "Buvijon", "gender": "ayol", "consent": "2026-12-20, yozma", "license": "shaxsiy", "age": "Buvi", "tone": "yo'g'on"}),
                       ("begona", {"name": "Begona", "gender": "erkak"})):
        (tmp_path / "ovozlar" / name / "voices").mkdir(parents=True)
        (tmp_path / "ovozlar" / name / "voices" / "v.npy").write_bytes(b"x")
        (tmp_path / "ovozlar" / name / "bundle.json").write_text("{}", encoding="utf-8")
        (tmp_path / "ovozlar" / name / "ovoz.json").write_text(json.dumps(card), encoding="utf-8")
    voices = {v.id: v for v in asyncio.run(ENGINE.voices())}
    assert "o-buvi" in voices and "Rozilik: 2026-12-20" in voices["o-buvi"].license and voices["o-buvi"].real
    assert not any("begona" in v for v in voices)
    assert voices["o-buvi"].age == "buvi" and voices["o-buvi"].tone == "yo\u02bbg\u02bbon" and voices["f1"].age == ""          # yoshi faqat egasi yozsa aytiladi


# ====================================================================== model fayllarini yuklash
@pytest.fixture
def hub(monkeypatch, tmp_path):
    """Kichkina model saqlanadigan sayt. cut - shuncha baytdan keyin ulanish uziladi (bir marta)."""
    data = {"large/a.bin": bytes(range(256)) * 9000, "large/voices/f1.npy": b"ovoz" * 500}
    files = {q: {n: (len(b), hashlib.sha256(b).hexdigest()) for n, b in data.items()} for q in g.FILES}
    files["yengil"] = {"edge/b.bin": (4, hashlib.sha256(b"edge").hexdigest())}
    monkeypatch.setattr(g, "FILES", files)
    monkeypatch.setattr(settings, "MODELS_DIR", tmp_path / "modellar")
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path / "hf"))

    class Hub:
        cut, status, seen, bad, slow = 0, 0, [], False, 0.0

        async def get(self, request):
            name = request.match_info["name"]
            self.seen.append((name, request.headers.get("Range", "")))
            if self.status:
                return web.Response(status=self.status)
            body = data.get(name, b"edge")
            start = int(request.headers["Range"][6:-1]) if "Range" in request.headers else 0
            r = web.StreamResponse(status=206 if start else 200, headers={"Content-Length": str(len(body) - start)})
            await r.prepare(request)
            if self.bad:
                body = b"\0" * len(body)
            if self.cut:
                await r.write(body[start:start + self.cut])
                self.cut = 0
                request.transport.close()
                return r
            for i in range(start, len(body), 200_000):
                await r.write(body[i:i + 200_000])
                await asyncio.sleep(self.slow)
            return r

        def run(self, work):
            async def go():
                app = web.Application()
                app.router.add_get("/{owner}/{repo}/resolve/{rev}/{name:.+}", self.get)
                runner = web.AppRunner(app)
                await runner.setup()
                site = web.TCPSite(runner, "127.0.0.1", 0)
                await site.start()
                monkeypatch.setattr(settings, "MODELS_URL", f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}")
                try:
                    return await work()
                finally:
                    await close_http()
                    await runner.cleanup()
            return asyncio.run(go())
    h = Hub()
    h.seen = []
    h.data, h.store = data, g.Store()
    return h


def test_model_is_downloaded_once_and_checked(hub):
    async def work():
        assert hub.store.status("tez")["state"] == "absent"
        hub.store.start("tez")
        hub.store.start("tez")
        assert hub.store.status("tez")["state"] == "loading"
        await hub.store.wait("tez")
        assert hub.store.status("tez") | {"state": "ready", "progress": 1.0, "error": ""} == hub.store.status("tez")
        hub.store.start("tez")
        assert not hub.store.tasks
    hub.run(work)
    assert [n for n, _ in hub.seen] == ["large/a.bin", "large/voices/f1.npy"]
    folder = hub.store.folder("tez")
    assert (folder / "large/a.bin").read_bytes() == hub.data["large/a.bin"] and not list(folder.rglob("*.part"))


def test_broken_connection_continues_where_it_stopped(hub, monkeypatch):
    hub.cut = 700_000

    async def work():
        hub.store.start("tez")
        await hub.store.wait("tez")
    hub.run(work)
    assert hub.store.status("tez")["state"] == "ready"
    name, again = hub.seen[1]
    assert name == "large/a.bin" and again.startswith("bytes=") and 0 < int(again[6:-1]) <= 700_000


def test_damaged_file_is_thrown_away(hub):
    hub.bad = True

    async def work():
        hub.store.start("yengil")
        await hub.store.wait("yengil")
    hub.run(work)
    s = hub.store.status("yengil")
    assert s["state"] == "error" and "buzilgan" in s["error"] and not list(settings.MODELS_DIR.rglob("*.bin*"))


def test_site_refusal_and_full_disk_are_explained(hub, monkeypatch):
    hub.status = 404

    async def work():
        hub.store.start("tez")
        await hub.store.wait("tez")
    hub.run(work)
    assert "javob bermadi (404)" in hub.store.status("tez")["error"]
    monkeypatch.setattr(g.shutil, "disk_usage", lambda p: type("D", (), {"free": 1000})())
    hub.run(work)
    assert "Diskda joy yetmaydi" in hub.store.status("tez")["error"]


def test_interrupted_download_needs_room_only_for_the_rest(hub, monkeypatch):
    """Yarmi kelgan fayl joyni allaqachon egallagan: server qayta yoqilganda uning o'rni ikkinchi marta so'ralmasin."""
    have, reserve = 700_000, 30 << 20
    part = hub.store.root("tez") / "large/a.bin.part"
    part.parent.mkdir(parents=True)
    part.write_bytes(hub.data["large/a.bin"][:have])
    rest = sum(map(len, hub.data.values())) - have + reserve

    async def work():
        hub.store.start("tez")
        await hub.store.wait("tez")
    for free, state in ((rest - 1, "error"), (rest, "ready")):
        monkeypatch.setattr(g.shutil, "disk_usage", lambda p, free=free: SimpleNamespace(free=free))
        hub.run(work)
        assert hub.store.status("tez")["state"] == state
    assert hub.seen[0] == ("large/a.bin", f"bytes={have}-")


def test_model_that_did_not_arrive_is_asked_for_again(hub, monkeypatch):
    """Sayt yoqilgan payt model sayti band bo'lsa (503), ovoz server qayta yoqilguncha o'chiq qolmaydi."""
    greeted, first = [], {}
    monkeypatch.setattr(g, "AGAIN", [0.002] * 200)
    monkeypatch.setattr(ENGINE, "_trouble", "")
    monkeypatch.setattr(ENGINE, "store", hub.store)
    monkeypatch.setattr(settings, "GAPIRING_AUTO_DOWNLOAD", True)
    monkeypatch.setattr(settings, "GAPIRING_MODELS", ["yengil", "saida"])

    async def greet(q):
        if not greeted:
            first.update(hub.store.errors)                                              # keyin qayta so'ralayotganda xato yozuvi vaqtincha o'chib turadi
        greeted.append((q, bool(hub.store.folder(q))))
    monkeypatch.setattr(ENGINE, "_greet", greet)
    hub.status = 503

    async def work():
        task = asyncio.create_task(ENGINE.warm())
        while len(greeted) < 3:                                                         # ikki marta behuda so'raldi
            await asyncio.sleep(0.01)
        assert "503" in first["yengil"] and "503" in first["saida"]
        hub.status = 0
        await asyncio.wait_for(task, 10)
    hub.run(work)
    assert hub.store.folder("yengil") and hub.store.folder("saida") and not hub.store.errors
    assert greeted[0] == ("yengil", False) and greeted[-1] == ("yengil", True)          # kelgan zahoti xotiraga olinadi


def test_model_that_does_not_open_does_not_stop_the_upkeep(local, monkeypatch):
    def broken(*a):
        raise RuntimeError("xotira yetmadi")
    monkeypatch.setattr(ENGINE.speaker, "load", broken)
    asyncio.run(asyncio.wait_for(ENGINE.warm(), 10))                                    # xato jurnalga yoziladi, bo'shatib turish davom etadi


def test_download_can_be_stopped_and_continued(hub):
    hub.slow = 0.05

    async def stop():
        hub.store.start("tez")
        await asyncio.sleep(0.22)
        assert 0 < hub.store.status("tez")["progress"] < 1
        hub.store.stop("tez")
        await hub.store.wait("tez")
        await asyncio.sleep(0)
        assert hub.store.status("tez")["state"] == "absent"

    async def go_on():
        hub.store.start("tez")
        await hub.store.wait("tez")
    hub.run(stop)
    hub.slow = 0.0
    hub.run(go_on)
    assert hub.store.status("tez")["state"] == "ready" and hub.seen[1][1].startswith("bytes=")


def test_removing_a_model_keeps_shared_files_and_foreign_cache(hub):
    async def work():
        for q in ("tez", "yengil"):
            hub.store.start(q)
            await hub.store.wait(q)
    hub.run(work)
    hub.store.remove("tez")                                                            # "toliq" xuddi shu fayllarni ishlatadi
    assert hub.store.folder("toliq") and hub.store.folder("yengil")
    hub.store.remove("yengil")
    assert not hub.store.folder("yengil")
    place = hub.store._places("yengil")[1]
    (place / "edge").mkdir(parents=True)
    (place / "edge" / "b.bin").write_bytes(b"edge")
    assert hub.store.folder("yengil") == place                                          # rasmiy paket yuklagan nusxa
    hub.store.remove("yengil")
    assert (place / "edge" / "b.bin").exists()


# ====================================================================== studiya
@pytest.fixture
def client(local, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    with TestClient(main.app) as c:
        yield c


def make(client, text="Salom. Bugun havo yaxshi.", **k):
    r = client.post("/api/jobs", json={"text": text, "engine": "gapiring", **k})
    assert r.status_code == 202, r.text
    end = time.time() + 20
    while time.time() < end:
        j = client.get(f"/api/jobs/{r.json()['id']}").json()
        if j["state"] in ("done", "error", "stopped"):
            assert j["state"] == "done", j
            return j["result"]
        time.sleep(0.03)
    raise AssertionError(j)


def test_local_voice_has_no_limits(client, local, monkeypatch):
    monkeypatch.setenv("RAILWAY_ENVIRONMENT", "sinov")
    monkeypatch.setattr(settings, "PERSONAL", True)
    client.base_url = "http://localhost"
    monkeypatch.setattr(studio.day_limiter, "limit", 10)
    text = "Bugun havo juda yaxshi. " * 1000
    assert len(text) > settings.MAX_TTS_CHARS
    c = client.post("/api/check", json={"text": text, "engine": "gapiring"}).json()
    assert not c["problem"] and c["units"] > 300 and c["limit"] is None and c["seconds"] > 300
    assert make(client)["engine"] == "gapiring" and make(client, "Yana bir gap aytamiz.\nVa yana bittasini.")["fresh"] == 2


def test_no_silent_switch_to_paid_service(client, local, monkeypatch):
    monkeypatch.setattr(ENGINE.store, "folder", lambda q: None)
    r = client.post("/api/jobs", json={"text": "Salom.", "engine": "gapiring"})
    assert r.status_code == 409 and r.json()["code"] == "model" and "hali tayyor emas" in r.json()["detail"]
    assert client.post("/api/check", json={"text": "Salom.", "engine": "gapiring"}).json()["problem"] == ""
    assert client.post("/api/jobs", json={"text": "Salom.", "engine": "gemini"}).status_code == 503


def test_result_has_ogg_and_separate_tracks(client):
    res = make(client, "Salom. [effekt: pop] Marhamat.", ambience="dengiz")
    assert res["tracks"] and res["ogg"].endswith(".ogg")
    r = client.get(res["ogg"])
    assert r.headers["content-type"] == "audio/ogg" and r.content[:4] == b"OggS" and b"OpusHead" in r.content[:200]
    for track in ("ovoz", "fon", "asl"):
        r = client.get(res["wav"] + f"?trek={track}")
        assert r.status_code == 200 and r.content[:4] == b"RIFF" and f"_{track}.wav" in r.headers["content-disposition"]
    assert client.get(res["wav"] + "?trek=boshqa").status_code == 400
    plain = make(client, "Oddiy gap.")
    assert not plain["tracks"] and client.get(plain["wav"] + "?trek=fon").status_code == 400


def test_older_audio_survives_a_new_default_style_and_model(client, local, monkeypatch):
    """Yangilanishda odatdagi uslub va model almashdi: eski audioning treklari ochiladi, bitta gapi qayta o'qilsa qolgani o'zgarmaydi."""
    text = "Birinchi gap shu yerda turadi.\nIkkinchi gap ham shu yerda.\n[ertak] Uchinchisi ertak bo\u02bbladi.\nTo\u02bbrtinchisi eng oxirgisi."
    with monkeypatch.context() as before:
        before.setattr(ENGINE, "dialect", replace(ENGINE.dialect, usual="assistant-neutral"))
        before.setattr(g, "DEFAULT_QUALITY", "yengil")
        old = make(client, text, ambience="dengiz")
    assert [x["emotion"] for x in old["lines"]] == ["assistant-neutral", "assistant-neutral", "narrator-tale", "assistant-neutral"]
    for url in (old["wav"], *(old["wav"] + f"?trek={t}" for t in ("ovoz", "fon", "asl"))):
        assert client.get(url).status_code == 200, url
    local.calls.clear()
    new = make(client, **{**old["request"], "base": old["id"], "redo": [old["lines"][1]["key"]]})
    assert new["fresh"] == 1 and [(c["text"], c["style"]) for c in local.calls] == [("Ikkinchi gap ham shu yerda.", "assistant-neutral")]
    assert [x["key"] for x in new["lines"]] == [x["key"] for x in old["lines"]] and [x["emotion"] for x in new["lines"]] == [x["emotion"] for x in old["lines"]]
    assert client.get(new["wav"] + "?trek=ovoz").status_code == 200
    local.calls.clear()
    other = make(client, **{**old["request"], "style": "narrator-news", "base": old["id"], "redo": [old["lines"][1]["key"]]})
    assert other["fresh"] == 4 and {c["style"] for c in local.calls} == {"narrator-news", "narrator-tale"}   # boshqa uslub so'raldi: eskisi qolmaydi
    local.calls.clear()
    whole = make(client, text, ambience="dengiz", base=new["id"])                       # "Ovozlashtirish": hammasi yangi uslub va modelda
    assert whole["fresh"] == 4 and {c["style"] for c in local.calls} == {"assistant-warm", "narrator-tale"}


def test_music_store_is_smaller_on_a_small_disk(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    monkeypatch.setattr(settings, "PERSONAL", False)
    (tmp_path / "music").mkdir()
    for n in range(5):
        f = tmp_path / "music" / f"{n}.mp3"
        f.write_bytes(b"\0" * 1024 * 1024)
        os.utime(f, (time.time() - 100 + n,) * 2)
    monkeypatch.setattr(settings, "RENDER_STORE_MB", 260)
    studio.sweep_music()
    assert len(list((tmp_path / "music").iterdir())) == 5
    monkeypatch.setattr(settings, "RENDER_STORE_MB", 9)
    studio.sweep_music()
    assert sorted(f.name for f in (tmp_path / "music").iterdir()) == ["2.mp3", "3.mp3", "4.mp3"]


def test_background_sounds_do_not_fill_the_disk_of_a_shared_server(local, tmp_path, monkeypatch):
    """Fon tovushlari (6 tasi 46 MB) qayta yasasa bo'ladigan kesh: umumiy serverda vaqtinchalik diskda turadi, eskisi o'chadi."""
    disk, temp = tmp_path / "disk", tmp_path / "vaqtincha"
    for d in (disk / "sahna", temp):
        d.mkdir(parents=True)
    (disk / "sahna" / "dengiz-1.wav").write_bytes(b"RIFF")
    monkeypatch.setattr(settings, "DATA_DIR", disk)
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    monkeypatch.setattr(settings, "PERSONAL", True)
    assert audio.scene_folder() == disk / "sahna"                                       # o'z kompyuterida loyihalar yonida
    monkeypatch.setattr(settings, "PERSONAL", False)
    with TestClient(main.app):
        assert not list((disk / "sahna").iterdir())
        out, _ = asyncio.run(audio.master(np.zeros(RATE, np.int16) + 300, RATE, scene=audio.Scene("dengiz", 0.3, [], 0.6)))
    assert out and [f.name for f in (temp / "ovoz-sahna").iterdir()] == ["dengiz-1.wav"] and not list((disk / "sahna").iterdir())


def test_long_audio_still_has_ogg(client, monkeypatch):
    res = make(client, "Salom. Marhamat.", ambience="dengiz")
    monkeypatch.setattr(settings, "WAV_MINUTES", 0)                                     # "uzun": har qanday audio chegaradan oshadi
    assert client.get(res["ogg"]).content[:4] == b"OggS"
    for url, word in ((res["wav"], "WAV"), (res["wav"] + "?trek=ovoz", "Alohida trek"), (res["ogg"] + "?trek=ovoz", "Alohida trek")):
        r = client.get(url)
        assert r.status_code == 400 and r.json()["detail"].startswith(word)


def test_voices_answer_describes_this_system(client):
    v = client.get("/api/voices?engine=gapiring").json()
    assert v["default"] == "f1" and v["engine"]["local"] and "Kyutai Pocket TTS" in v["engine"]["credit"] and "CC BY 4.0" in v["engine"]["credit"]
    assert len(v["styles"]) == 46 and len(v["presets"]) == len(manners.PRESETS)
    assert v["engine"]["source"].startswith("https://huggingface.co/islomov/")
    assert client.get("/api/voices?engine=gemini").json()["styles"] == []


def test_every_local_sample_can_be_heard(client):
    """43 uslub ikkala ovozda, 33 ovoz, kulgi, 8 misol, 6 fon va 9 effekt: tugmasi bor joyda tayyor audio ham bor."""
    v, status = client.get("/api/voices?engine=gapiring").json(), client.get("/api/status").json()
    styles = [url for s in v["styles"] for url in s["previews"].values()]
    voices, sounds = [x["preview"] for x in v["voices"]], [x["preview"] for x in v["sounds"]]
    scene = [x["preview"] for x in [*status["ambience"], *status["emotions"]["effects"]]]
    assert [len(x) for x in (styles, voices, sounds, v["examples"], scene)] == [92, 33, 1, 8, 15]
    for url in [*styles, *voices, *sounds, *v["examples"].values(), *scene, "/static/namuna/gapiring.mp3"]:
        assert url, "namunasi yo'q"
        r = client.get(url)
        assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg" and len(r.content) > 1000, url
    demo = client.get("/static/namuna/gapiring.json").json()
    assert demo["lines"] and demo["captions"] and len(demo["peaks"]) == 640 and demo["duration"] > 3


def test_trying_one_line_is_not_kept_but_reused(client, local):
    """Qatorni sinab eshitish: tarixda ko'rinmaydi, to'liq audioda esa o'sha o'qish qayta ishlatiladi."""
    first = make(client, "Birinchi gap.\nIkkinchi gap.")
    tried = make(client, "Uchinchi gap.", draft=True, base=first["id"])
    assert [i["id"] for i in client.get("/api/history").json()["items"]] == [first["id"]]
    local.calls.clear()
    full = make(client, "Birinchi gap.\nIkkinchi gap.\nUchinchi gap.", base=tried["id"])
    assert full["fresh"] <= 2 and "Uchinchi gap." not in [c.get("text") for c in local.calls]
    assert full["root"] == first["root"] and full["version"] == 2          # orada sinov bo'lsa ham, bir audioning varianti
    assert [i["version"] for i in client.get("/api/history").json()["items"]] == [2, 1]


def test_lines_say_their_style(client):
    res = make(client, "[operator samimiy] Assalomu alaykum. [xursand] Zo'r! [oddiy] Mayli.")
    assert [x["tone"] for x in res["lines"]] == ["Operator samimiy", "Yordamchi quvnoq", ""]
    c = client.post("/api/check", json={"text": "[nafas] Xo'p. [yo'tal] Mayli.", "engine": "gapiring"}).json()
    assert c["weak"] == ["nafas"] and c["cannot"] == ["yotal"]
    assert client.get("/api/status").json()["wav_minutes"] == settings.WAV_MINUTES


def test_models_can_be_managed(client, monkeypatch):
    calls = []
    monkeypatch.setattr(settings, "PERSONAL", True)                                     # umumiy saytda mehmonga yopiq: test_own.py
    client.base_url = "http://localhost"
    monkeypatch.setattr(ENGINE.store, "start", lambda q: calls.append(("start", q)))
    monkeypatch.setattr(ENGINE.store, "remove", lambda q: calls.append(("remove", q)))
    m = client.get("/api/models").json()
    assert [x["key"] for x in m["models"]] == ["tez", "toliq", "yengil", "saida", "quloq"] and m["default"] == "tez" and m["models"][0]["mb"] == 347
    assert [x["key"] for x in m["models"] if x["tool"]] == ["quloq"]                    # ovoz emas, tekshiruvchi: tanlanmaydi, faqat yuklanadi
    assert client.post("/api/models/yengil").status_code == 202 and client.post("/api/models/boshqa").status_code == 404
    assert client.delete("/api/models/toliq").status_code == 200
    assert calls == [("start", "yengil"), ("remove", "toliq")]

    def busy(_):
        raise PermissionError(13, "band")                                               # Windows'da ochiq fayl o'chmaydi
    monkeypatch.setattr(ENGINE.store, "remove", busy)
    r = client.delete("/api/models/toliq")
    assert r.status_code == 409 and "band" in r.json()["detail"]


def test_public_server_shares_the_local_voice_fairly(client, monkeypatch):
    """Umumiy serverda bitta mehmon protsessorni band qilib qo'ymasin; lokal ovoz Google limitidan yemaydi."""
    monkeypatch.setattr(studio.day_limiter, "limit", 40)
    ask = lambda text, **kw: client.post("/api/jobs", json={"text": text, "engine": "gapiring", **kw})
    assert ask("a" * (settings.MAX_TTS_CHARS + 1)).status_code == 400
    assert ask("Bu matn yigirma belgidan uzun.").status_code == 202
    r = ask("Yana bitta uzun matn yozildi.")
    assert r.status_code == 429 and "kunda" in r.json()["detail"]
    studio.day_limiter.check("testclient", 40)                                          # Google hisobi alohida


def test_small_server_offers_only_the_light_models(client, monkeypatch):
    monkeypatch.setattr(settings, "GAPIRING_MODELS", ["yengil", "saida"])
    m = client.get("/api/models").json()
    assert m["default"] == "yengil" and [x["key"] for x in m["models"]] == ["yengil", "saida"]
    assert [x["title"] for x in m["models"]] == ["Gapiring Edge V2", "Silero v5"]                   # kartada haqiqiy model nomi
    engine = next(e for e in client.get("/api/status").json()["engines"] if e["name"] == "gapiring")
    assert engine["default_model"] == "yengil" and ENGINE.quality(None) == "yengil"
    with pytest.raises(TTSError):
        ENGINE.quality("tez")
    assert client.delete("/api/models/tez").status_code in (403, 404)
    monkeypatch.setattr(settings, "GAPIRING_MODELS", ["yengil"])
    assert "saida" not in [v["id"] for v in client.get("/api/voices?engine=gapiring").json()["voices"]]
    for wrong in ([], ["yo'q"], ["saida"]):                                             # xato yozilsa sayt ovozsiz qolmaydi
        monkeypatch.setattr(settings, "GAPIRING_MODELS", wrong)
        assert g.usual() == "tez" and g.offered() == ["tez", "toliq", "yengil", "saida", "quloq"]


def test_listed_models_are_fetched_at_start(monkeypatch):
    """GAPIRING_MODELS yozilgan serverda hammasi o'zi yuklanadi, yozilmagan kompyuterda faqat odatdagisi."""
    import asyncio
    started = []
    monkeypatch.setattr(settings, "GAPIRING_AUTO_DOWNLOAD", True)
    monkeypatch.setattr(ENGINE, "_trouble", "")
    monkeypatch.setattr(ENGINE.store, "folder", lambda q: None)
    monkeypatch.setattr(ENGINE.store, "start", started.append)

    async def wait(q):
        return None
    monkeypatch.setattr(ENGINE.store, "wait", wait)
    asyncio.run(ENGINE.warm())
    monkeypatch.setattr(settings, "GAPIRING_MODELS", ["saida", "yengil"])
    asyncio.run(ENGINE.warm())
    assert started == ["tez", "yengil", "saida"]


def test_few_cores_use_one_thread(tmp_path, monkeypatch):
    """Konteynerda kompyuterning hamma yadrosi ko'rinadi, lekin berilgani kam: chegara faylidan o'qiladi."""
    monkeypatch.setattr(cores.os, "sched_getaffinity", lambda _: set(range(8)), raising=False)
    assert cores.cores(tmp_path) == 8
    for text, n in (("max 100000\n", 8), ("200000 100000\n", 2), ("bo'sh", 8)):
        (tmp_path / "cpu.max").write_text(text, encoding="utf-8")
        assert cores.cores(tmp_path) == n
    (tmp_path / "cpu.max").unlink()
    (tmp_path / "cpu").mkdir()
    (tmp_path / "cpu" / "cpu.cfs_period_us").write_text("100000\n", encoding="utf-8")
    for quota, n in (("-1\n", 8), ("50000\n", 0.5)):
        (tmp_path / "cpu" / "cpu.cfs_quota_us").write_text(quota, encoding="utf-8")
        assert cores.cores(tmp_path) == n

    class Options:
        def __init__(self):
            self.said = {}

        def add_session_config_entry(self, key, value):
            self.said[key] = value
    for n, count, spin in ((8, 2, False), (4, 2, False), (2, 1, True), (0.5, 1, True)):
        monkeypatch.setattr(cores, "cores", lambda n=n: n)
        o = Options()
        cores.tune(o)
        assert cores.threads() == count and o.enable_cpu_mem_arena is False
        assert ("session.intra_op.allow_spinning" in o.said) == spin
    monkeypatch.setattr(settings, "GAPIRING_THREADS", 3)
    assert cores.threads() == 3


def test_long_audio_is_mixed_without_the_model_in_memory(local, monkeypatch):
    """Kichik serverda uzun audio bilan model birga sig'maydi: yig'ilayotganda model bo'shaydi va boshqa ishning gapi uni qaytarib yuklamaydi."""
    import app.tts as tts
    freed, real = [], tts.master
    monkeypatch.setattr(ENGINE.speaker, "forget", lambda: freed.append(1))

    async def go(tight, long):
        monkeypatch.setattr(settings, "TIGHT", tight)
        monkeypatch.setattr(tts, "LONG", long)
        freed.clear()
        other, seen = [], []

        async def master(*a, **k):
            other.append(asyncio.create_task(ENGINE._turn(lambda stop: "o'qildi")))
            await asyncio.sleep(0.2)
            seen.append((len(freed), other[0].done()))
            return await real(*a, **k)
        monkeypatch.setattr(tts, "master", master)
        assert (await _render("Salom. Yaxshimisiz?")).audio
        assert await asyncio.wait_for(other[0], 5) == "o'qildi"                         # yig'ish tugadi: navbat yana yuradi
        return seen
    assert asyncio.run(go(False, 0.1)) == [(0, True)]
    assert asyncio.run(go(True, 240)) == [(0, True)]                                    # qisqa audio: model qayta yuklanib o'tirmaydi
    assert asyncio.run(go(True, 0.1)) == [(1, False)]


def test_stopped_mixing_wakes_the_model(local):
    async def go():
        with pytest.raises(RuntimeError):
            async with ENGINE.asleep():
                raise RuntimeError("yig'ilmadi")
        assert await asyncio.wait_for(ENGINE._turn(lambda stop: 7), 5) == 7
        busy = threading.Event()
        ENGINE.speaker.pool.submit(busy.wait, 5)                                        # model hali oldingi gapni o'qiyapti

        async def sleep():
            async with ENGINE.asleep():
                raise AssertionError("navbat kelmasdan kirdi")
        task = asyncio.create_task(sleep())
        await asyncio.sleep(0.05)
        task.cancel()
        busy.set()
        await asyncio.wait([task])
        assert task.cancelled() and await asyncio.wait_for(ENGINE._turn(lambda stop: 8), 5) == 8
    asyncio.run(go())


def test_idle_model_leaves_the_memory(monkeypatch):
    s = g.Speaker()
    s.tts, s.key, s.quality = object(), ("x", "int8"), "yengil"
    s.rest(60)
    assert s.tts is not None
    s.used -= 61
    s.rest(60)
    assert s.tts is None and s.key is None


def test_public_site_keeps_no_projects(client):
    """Parolsiz umumiy saytda loyiha mehmonning brauzerida turadi: begona odam serverning diskini ham, xotirasini ham to'ldira olmaydi."""
    for call in (client.get("/api/projects"), client.post("/api/projects", json={"name": "x", "data": {"text": "a"}}),
                 client.get("/api/projects/" + "a" * 32), client.delete("/api/projects/" + "a" * 32)):
        assert call.status_code == 404
    assert not (settings.DATA_DIR / "loyiha").exists()


def test_projects_are_saved_and_private(client, monkeypatch):
    monkeypatch.setattr(settings, "API_KEY", "kalit")
    client.headers["X-API-Key"] = "kalit"
    data = {"text": "Salom. [ertak] Bir bor ekan.", "engine": "gapiring", "voice": "m1", "favourite": ["f1"]}
    saved = client.post("/api/projects", json={"name": " Yangi yil ", "data": data}).json()
    assert saved["name"] == "Yangi yil" and saved["chars"] == len(data["text"])
    again = client.post("/api/projects", json={"id": saved["id"], "name": "Yangi yil 2", "data": data | {"voice": "f1"}}).json()
    assert again["id"] == saved["id"] and [p["name"] for p in client.get("/api/projects").json()["items"]] == ["Yangi yil 2"]
    assert client.get(f"/api/projects/{saved['id']}").json()["data"]["voice"] == "f1"
    assert client.post("/api/projects", json={"name": "x", "data": {"text": "a" * local_api.PROJECT_SIZE}}).status_code == 413
    odd = client.post("/api/projects", content=b'{"name": "x", "data": {"text": "yarim belgi \\ud800"}}', headers={"content-type": "application/json"})
    assert odd.status_code == 200 and client.delete(f"/api/projects/{odd.json()['id']}").status_code == 200
    assert client.post("/api/projects", json={"id": "../../etc", "name": "x"}).status_code == 400
    client.cookies.clear()
    assert client.get("/api/projects").json()["items"] == [] and client.get(f"/api/projects/{saved['id']}").status_code == 404
    assert client.delete(f"/api/projects/{saved['id']}").status_code == 404


def test_personal_computer_shows_one_library_everywhere(client, monkeypatch):
    monkeypatch.setattr(settings, "PERSONAL", True)
    client.base_url = "http://localhost"
    client.post("/api/projects", json={"name": "Umumiy", "data": {}})
    res = make(client)
    client.cookies.clear()                                                              # telefon: boshqa brauzer
    assert [p["name"] for p in client.get("/api/projects").json()["items"]] == ["Umumiy"]
    assert [i["id"] for i in client.get("/api/history").json()["items"]] == [res["id"]]
    project = client.get("/api/projects").json()["items"][0]
    assert client.delete(f"/api/projects/{project['id']}").json() == {"ok": True}


def test_own_computer_queues_new_jobs(client, local, monkeypatch):
    """Shaxsiy kompyuterda «kutib turing» yo'q: yangi matnlar navbatga turadi va hammasi tayyor bo'ladi."""
    local.slow = 0.02
    texts = [f"Bu {w} matn, uni navbat bilan o'qiydi." for w in ("birinchi", "ikkinchi", "uchinchi", "to'rtinchi", "beshinchi", "oltinchi")]
    start = lambda: [client.post("/api/jobs", json={"text": t, "engine": "gapiring"}) for t in texts]
    assert {r.status_code for r in start()} == {202, 429}                                    # umumiy saytda bittaga ikkitadan
    while any(j.active for j in studio.jobs.values()):
        time.sleep(0.05)
    monkeypatch.setattr(settings, "PERSONAL", True)
    client.base_url = "http://localhost"
    made = start()
    assert {r.status_code for r in made} == {202} and any(r.json()["ahead"] for r in made)
    end, ids = time.time() + 30, [r.json()["id"] for r in made]
    while time.time() < end and any(client.get(f"/api/jobs/{i}").json()["state"] != "done" for i in ids):
        time.sleep(0.1)
    assert [client.get(f"/api/jobs/{i}").json()["state"] for i in ids] == ["done"] * 6


def test_short_rest_paths(client):
    h = client.get("/api/v1/health").json()
    assert h["ok"] and h["engines"]["gapiring"]["local"] and set(h["engines"]["gapiring"]["models"]) == {"tez", "toliq", "yengil", "saida", "quloq"}
    assert client.get("/api/v1/voices?engine=gapiring").json()["default"] == "f1"
    assert client.get("/api/v1/presets?engine=gapiring").json()["presets"][0]["key"] == "reklama"
    r = client.post("/api/v1/synthesis", json={"text": "Salom dunyo.", "engine": "gapiring", "voice": "m1"})
    rid = r.json()["id"]
    end = time.time() + 15
    while client.get(f"/api/v1/jobs/{rid}").json()["state"] != "done" and time.time() < end:
        time.sleep(0.05)
    for kind, head in (("mp3", (b"ID3", b"\xff\xfb", b"\xff\xf3")), ("wav", b"RIFF"), ("ogg", b"OggS"), ("srt", b"1")):
        got = client.get(f"/api/v1/downloads/{rid}.{kind}")
        assert got.status_code == 200 and got.content.startswith(head), kind
    assert client.get("/api/v1/downloads/" + "0" * 32 + ".mp3").status_code == 404
    assert client.get(f"/api/v1/downloads/{rid}.exe").status_code == 404


def test_cancel_path(client, local):
    local.slow = 0.05
    rid = client.post("/api/v1/synthesis", json={"text": "Bu juda uzun gap. " * 40, "engine": "gapiring"}).json()["id"]
    time.sleep(0.3)
    assert client.post(f"/api/v1/jobs/{rid}/cancel").json()["state"] == "stopped"


def test_status_lists_scene(client):
    s = client.get("/api/status").json()
    assert {a["key"] for a in s["ambience"]} == set(AMBIENCE) and {e["key"] for e in s["emotions"]["effects"]} == set(EFFECTS)


# ====================================================================== balandlik, pauza, effekt
def _loud(x) -> float:
    return 20 * np.log10(np.sqrt((np.asarray(x, float) ** 2).mean()) + 1e-9)


def test_each_line_and_the_whole_voice_have_their_own_loudness(local, tmp_path):
    line = "Bugun havo juda yaxshi, quyosh charaqlab turibdi."
    r = asyncio.run(_render(f"{line}\n[balandlik +5] {line}\n[balandlik pastroq] {line}"))
    a, b, c = (_loud(r.track.pcm[int(x * RATE):int(y * RATE)]) for x, y in r.track.spans)
    assert 4 < b - a < 6 and -4 < c - a < -2 and np.array_equal(r.clips[0].pcm, r.clips[1].pcm)              # asl yozuv bir xil

    def wav(only=None, **k):
        path = str(tmp_path / "x.wav")
        asyncio.run(_render(line, only=only, wav=path, ambience="yomgir", **k))
        with wave.open(path) as w:
            return _loud(np.frombuffer(w.readframes(w.getnframes()), np.int16))
    assert -7 < wav("ovoz", voice_volume=-6) - wav("ovoz") < -5
    assert abs(wav("fon", voice_volume=-6) - wav("fon")) < 0.5 and abs(wav("asl", voice_volume=-6) - wav("asl")) < 0.1
    p = _plan("[balandlik baland] Salom. [balandlik zor] Xayr. [\u0431\u0430\u043b\u0430\u043d\u0434\u043b\u0438\u043a -40] Mayli.")
    assert [u.gain for u in p.units] == [6.0, 6.0, -12.0] and p.unknown[0]["suggest"] == "balandlik +3"


def test_raw_voice_does_not_follow_speed(local, tmp_path):
    frames = []
    for speed in (1.0, 1.5):
        path = str(tmp_path / "x.wav")
        asyncio.run(_render("Salom. Bugun havo yaxshi.", speed=speed, only="asl", wav=path))
        with wave.open(path) as w:
            frames.append(w.getnframes())
    assert abs(frames[0] - frames[1]) < 200


def test_last_effect_plays_to_its_end(local):
    from app.scene import effect_seconds
    r = asyncio.run(_render("Salom, aziz do\u02bbstlar! [effekt: qo\u02bbng\u02bbiroq]"))
    assert r.duration > r.spans[-1][1] + effect_seconds("qongiroq") - 0.1
    r = asyncio.run(_render("Salom, aziz do\u02bbstlar, bugun sizlarga ajoyib yangilik bor! [effekt: qo\u02bbng\u02bbiroq]", seconds=9))
    assert abs(r.duration - 9) < 0.3 or any(n["code"] == "fit" for n in r.notes)


def test_pause_after_a_sentence_follows_the_style(local):
    def gap(style):
        r = asyncio.run(_render("Bugun havo juda yaxshi.\nErtaga ham shunday bo\u02bbladi.", style=style))
        return r.track.spans[1][0] - r.track.spans[0][1]
    hurried, plain, tale, dictation = map(gap, ("emotional-hurried", "assistant-neutral", "narrator-tale", "assistant-dictation"))
    assert hurried < plain < tale < dictation and dictation > 0.8


def test_half_of_a_paused_sentence_can_be_redone(local):
    """Lokal model har bo'lakni alohida o'qiydi: bittasi qayta o'qilsa, ikkinchisi joyida qoladi."""
    text = "Bugun havo yaxshi [pauza 800ms] ertaga ham shunday bo\u02bbladi."
    r = asyncio.run(_render(text))
    assert len(r.plan.units) == 2
    again = asyncio.run(_render(text, stock=r.stock(), redo={r.plan.units[1].key}))
    assert again.fresh == 1 and np.array_equal(again.clips[0].pcm, r.clips[0].pcm)


def test_numbers_are_always_read_by_the_local_voice(local):
    """Lokal model raqamni o'zi o'qiy olmaydi: sozlama o'chiq bo'lsa ham so'zga aylantiriladi."""
    asyncio.run(_render("Narxi 527 000 so\u02bbm.", read_numbers=False))
    assert "527" not in local.calls[0]["text"] and "besh yuz yigirma yetti ming" in local.calls[0]["text"]


def test_redone_saida_line_is_never_the_same():
    from app.tts import _take
    for seed in range(1, 9):
        assert all(_take(f"tez:{seed}") % saida.VARIANTS != seed % saida.VARIANTS for _ in range(20))
    assert _take("") > 0 and saida.cyrillic("Caf\u00e9 M\u00fcller") == "\u043a\u0430\u0444\u0435 \u043c\u0443\u043b\u043b\u0435\u0440".replace("\u043a", saida.cyrillic("c"))


# ====================================================================== o'z kompyuterida chegara yo'q
def test_only_visitors_are_rate_limited(client, monkeypatch):
    for limiter in (studio.start_limiter, studio.upload_limiter, studio.check_limiter):
        monkeypatch.setattr(limiter, "limit", 3)
    ask = lambda: [client.post("/api/check", json={"text": "Salom.", "engine": "gapiring"}).status_code for _ in range(5)]
    assert ask() == [200] * 3 + [429] * 2
    monkeypatch.setattr(settings, "PERSONAL", True)
    client.base_url = "http://localhost"
    assert ask() == [200] * 5
    for n in range(5):
        make(client, f"Gap {n}.")
    names = [client.post("/api/music", files={"file": ("x.mp3", b"bu musiqa emas", "audio/mpeg")}).status_code for _ in range(5)]
    assert 429 not in names


def test_music_stays_on_the_own_computer(monkeypatch, tmp_path):
    import os
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    (tmp_path / "music").mkdir()

    def fill():
        for name, days in (("eski", 40), ("yangi", 0)):
            (tmp_path / "music" / f"{name}.mp3").write_bytes(b"x")
            os.utime(tmp_path / "music" / f"{name}.mp3", (time.time() - days * 86400,) * 2)
    for personal, left in ((True, ["eski", "yangi"]), (False, ["yangi"])):
        monkeypatch.setattr(settings, "PERSONAL", personal)
        fill()
        studio.sweep_music()
        assert sorted(f.stem for f in (tmp_path / "music").glob("*")) == left


def test_history_is_not_cut(client, monkeypatch):
    res = make(client)
    owner, row = next((v["owner"], v) for k, v in studio.library.items.items() if k == res["id"])
    for n in range(80):
        monkeypatch.setitem(studio.library.items, f"{n:032x}", row | {"created": row["created"] - n - 1, "title": f"audio {n}", "root": f"{n:032x}"})
    assert len(client.get("/api/history").json()["items"]) == 81 and len(studio.library.mine(owner, 10)) == 10


# ====================================================================== qatorlarni sinash va tahrirlash
def test_ten_tried_lines_are_all_reused(client, local):
    """Har qator alohida eshitilgan bo'lsa, to'liq audioda hech narsa qayta o'qilmaydi."""
    lines, base = [f"Bu {w} qator matni." for w in ("birinchi", "ikkinchi", "uchinchi", "to'rtinchi", "beshinchi", "oltinchi", "yettinchi", "sakkizinchi",
                                                    "to'qqizinchi", "o'ninchi")], None
    for line in lines:
        base = make(client, line, draft=True, **({"base": base} if base else {}))["id"]
    local.calls.clear()
    assert make(client, "\n".join(lines), base=base)["fresh"] == 0 and not local.calls
    assert len(client.get("/api/history").json()["items"]) == 1


def test_edited_lines_stay_one_audio(client):
    lines = [f"Bu {n} raqamli qator, unda oddiy gap yozilgan." for n in range(10)]
    first = make(client, "\n".join(lines))
    base = first["id"]
    for n in range(8):                                                                  # sakkizta qator tahrirlanib, har biri sinab eshitildi
        lines[n] = lines[n].replace("oddiy", "yangi")
        base = make(client, lines[n], draft=True, base=base)["id"]
    last = make(client, "\n".join(lines), base=base)
    assert last["root"] == first["root"] and last["version"] == 2 and last["fresh"] == 0


def test_trial_is_not_shown_as_the_main_work(client, local):
    local.slow = 0.05
    r = client.post("/api/jobs", json={"text": "Bu sinov qatori sekin o\u02bbqiladi.", "engine": "gapiring", "draft": True})
    assert r.status_code == 202 and client.get("/api/history").json()["active"] == []
    main_job = client.post("/api/jobs", json={"text": "Bu asosiy matn.", "engine": "gapiring"}).json()["id"]
    assert [j["id"] for j in client.get("/api/history").json()["active"]] == [main_job]


@pytest.mark.parametrize("text, more", [("Bu effekt juda yaxshi.", False), ("Salom. [effekt: pop] Xayr.", True),
                                        ("\u0421\u0430\u043b\u043e\u043c. [\u044d\u0444\u0444\u0435\u043a\u0442: \u043f\u043e\u043f] \u0425\u0430\u0439\u0440.", True)])
def test_separate_tracks_are_offered_only_when_there_are_any(client, text, more):
    assert make(client, text)["tracks"] is more


def test_old_dialog_keeps_its_voices(client, local, monkeypatch, tmp_path):
    """Saida keyin yuklansa, eski suhbatning ovozlari almashib ketmaydi: WAV va treklari ochilaveradi."""
    monkeypatch.setattr(ENGINE.store, "folder", lambda q: None if q in ("saida", "quloq") else tmp_path)
    res = make(client, "Malika: Assalomu alaykum.\nNodira: Vaalaykum assalom.\nAli: Yaxshimisizlar?", ambience="yomgir")
    assert len({r["voice"] for r in res["roles"]}) >= 2
    monkeypatch.setattr(ENGINE.store, "folder", lambda q: None if q == "quloq" else tmp_path)
    local.calls.clear()
    for url in (res["wav"], res["wav"] + "?trek=ovoz", res["ogg"]):
        assert client.get(url).status_code == 200, url
    assert not local.calls


# ====================================================================== rejadagi sozlama
def test_live_site_keeps_only_google(monkeypatch):
    """Internetdagi nusxada ENABLED_ENGINES=gemini: u yerda Gapiring na ko'rinadi, na model yuklaydi."""
    import os
    import subprocess
    import sys
    env = {**os.environ, "ENABLED_ENGINES": "gemini", "GEMINI_API_KEY": "k", "CALL_TTS_ENGINE": "gemini"}
    code = "from app.tts import ENGINES, DEFAULT_ENGINE; print(list(ENGINES), DEFAULT_ENGINE)"
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, encoding="utf-8", cwd=settings.BASE_DIR if hasattr(settings, "BASE_DIR") else ".")
    assert out.stdout.strip() == "['gemini'] gemini", out.stderr[-500:]


def test_talk_is_livelier_than_news_and_numbers_are_read_carefully():
    from app.tts import gapiring as g
    talk, news = g.spirit("Salom, qalaysiz?", "assistant"), g.spirit("Bugun yangi maktab ochildi.", "narrator")
    assert talk > news > g.spirit("Qarzingiz bir million ikki yuz ming so'm.", "assistant") == g.CAREFUL


def test_sound_is_worked_out_in_small_steps():
    """Paket bitta qadam kutadi: bir necha qadamdagi siljishlar yig'indisi qaytadi, vaqt esa 0 dan 1 gacha to'liq bosib o'tiladi."""
    from app.tts import gapiring as g
    seen = []

    class Session:
        def run(self, _, feed):
            seen.append((float(feed["s"][0, 0]), float(feed["t"][0, 0])))
            return [feed["x"] * 0 + 2.0]
    x = np.ones((1, 3), np.float32)
    out, = g.Flow(Session(), 4).run(None, {"c": x, "s": np.zeros((1, 1), np.float32), "t": np.ones((1, 1), np.float32), "x": x})
    assert np.allclose(out, 2.0) and seen == [(0, .25), (.25, .5), (.5, .75), (.75, 1)]
