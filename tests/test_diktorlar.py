"""Yaratilgan diktor ovozlari: qaysi kalitda topilsa, faqat o'sha kalit bilan o'qiydi; limiti va xatolari alohida aytiladi."""
import asyncio
import base64
import json
import re
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

import app.main as main
from app import studio
from app.audio import encode_wav
from app.config import settings
from app.emotions import Segment
from app.tts import ALL_ENGINES, DEFAULT_ENGINE, gemini, home, make_plan, render, speak_pcm
from app.tts.base import RATE, SynthOptions, TTSError, Unit
from conftest import FakeStudio
from test_studio_api import TEXT, make, start, wait
from test_studio_voice import DAY, GOOD

run = asyncio.run
ENGINE = ALL_ENGINES["gemini"]
ROOT = Path(__file__).resolve().parent.parent


def row(name, vid, kind="prompted"):
    return {"id": vid, "type": kind, "display_name": name, "language_code": "uz-UZ"}


class Net:
    """Soxta Google: har kalitning o'z ovozlari bor. lists - kalit -> ovozlar, holat kodi yoki xato; used - kim nimani so'ragani."""

    def __init__(self, lists, answer):
        self.lists, self.answer, self.asked, self.used, self.bodies = lists, answer, [], [], []

    @staticmethod
    def reply(status, payload):
        class R:
            async def __aenter__(self): return self
            async def __aexit__(self, *a): return False
            async def json(self, content_type=None): return payload
        r = R()
        r.status = status
        return r

    def get(self, url, headers=None, timeout=None):
        key = headers["x-goog-api-key"]
        assert key not in url
        self.asked.append(key)
        got = self.lists.get(key, [])
        if isinstance(got, Exception):
            raise got
        return self.reply(got, {}) if isinstance(got, int) else self.reply(200, {"voices": got})

    def post(self, url, json=None, headers=None, timeout=None):
        self.used.append((re.search(r"models/([^:]+)", url)[1], headers["x-goog-api-key"]))
        self.bodies.append(json)
        return self.reply(*self.answer(*self.used[-1]))


SPOKEN = {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(encode_wav(
    (9000 * np.sin(np.arange(RATE) / 20)).astype(np.int16), RATE)).decode()}}]}}]}                 # bir soniya ovoz


find_really = gemini._made_by                                    # conftest uni har testda soxtasiga almashtiradi


def forget(monkeypatch):
    """Server qayta yoqildi: xotirada hech narsa yo'q."""
    for name, value in (("_made", {}), ("_made_for", []), ("_made_next", 0.0), ("_made_task", None)):
        monkeypatch.setattr(gemini, name, value)


LISTS = {"k1": [row("yangilik-erkak", "voice_aaaa1111"), row("yangilik-ayol", "voice_tayyor11", "prebuilt"), row("Kore", "Kore", "prebuilt")],
         "k2": [row("tosh-qiz", "voice_bbbb2222"), row("begona", "voice_cccc3333"), row("tosh-yigit", "../k1")],
         "k3": []}


@pytest.fixture
def net(monkeypatch, tmp_path):
    def setup(lists=LISTS, answer=lambda model, key: (200, GOOD), keys="k1,k2,k3"):
        n = Net(dict(lists), answer)

        async def http(): return n
        monkeypatch.setattr(gemini, "http", http)
        monkeypatch.setattr(gemini, "_made_by", find_really)
        monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
        monkeypatch.setattr(settings, "GEMINI_API_KEY", keys)
        monkeypatch.setattr(gemini, "_key_index", {})
        monkeypatch.setattr(gemini, "_rest", {})
        forget(monkeypatch)
        return n
    return setup


def names(voices):
    return [v.id for v in voices if v.own_limit]


async def listing():
    return await ENGINE.voices()


def body(voice, text="Salom, do\u02bbstlar!"):
    return gemini.build_body([Unit([], text, text, voice)], [0])


# ====================================================================== topish
def test_voices_are_found_in_the_keys(net):
    n = net()
    got = run(listing())
    assert set(names(got)) == {"yangilik-erkak", "tosh-qiz"}             # begona nom, tayyor ovoz va shubhali id olinmaydi
    assert sorted(n.asked) == ["k1", "k2", "k3"] 
    assert len(got) == 75 and run(ENGINE.default_voice()) == "Kore"
    voice = next(v for v in got if v.id == "yangilik-erkak")
    assert voice.name == "Teleyangilik diktori (erkak)" and voice.section == "diktor" and voice.group == "Erkak diktorlar" and voice.real and voice.age == "orta"
    assert "tavsifdan yaratilgan" in voice.model                        # odam ovozi deb ko'rsatilmaydi
    assert ENGINE.info()["announcers"] == 23 and ENGINE.info()["voices"] == sum(not v.hidden and not v.section for v in got)


def test_a_site_without_such_voices_is_unchanged(net):
    n = net({})
    got = run(listing())
    assert len(got) == 73 and not names(got) and ENGINE.info()["announcers"] == 22
    assert not (settings.DATA_DIR / "diktorlar.json").exists()
    run(listing())
    assert len(n.asked) == 3                                              # ro'yxat har safar emas, olti soatda bir so'raladi


def test_list_survives_a_restart_and_a_silent_google(net, monkeypatch):
    n = net()
    run(listing())
    saved = (settings.DATA_DIR / "diktorlar.json").read_text()
    assert set(json.loads(saved)) == {"yangilik-erkak", "tosh-qiz"} and "k1" not in saved and "k2" not in saved
    forget(monkeypatch)
    n.lists = {"k1": 503, "k2": OSError("tarmoq yo'q"), "k3": []}
    assert set(names(run(listing()))) == {"yangilik-erkak", "tosh-qiz"}
    assert gemini._made_next < time.time() + 400                           # javob bermagan kalit tezroq qayta so'raladi

    async def later():
        await gemini._made_task if gemini._made_task and not gemini._made_task.done() else None
        return await listing()
    assert set(names(run(later()))) == {"yangilik-erkak", "tosh-qiz"}
    # kalit almashtirildi: uning ovozi ham ketadi
    forget(monkeypatch)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "k2")
    assert names(run(listing())) == ["tosh-qiz"]


def test_damaged_memory_file_is_ignored(net, monkeypatch):
    net({"k1": 503, "k2": 503, "k3": 503})
    for bad in ("{", "[]", '{"tosh-qiz": 5}', '{"tosh-qiz": ["x", "voice_aaaa"]}', '"matn"'):
        (settings.DATA_DIR / "diktorlar.json").write_text(bad)
        forget(monkeypatch)
        assert len(run(listing())) == 73


def test_dead_key_takes_its_voice_away(net):
    n = net({**LISTS, "k2": 403})
    assert names(run(listing())) == ["yangilik-erkak"]
    (settings.DATA_DIR / "diktorlar.json").unlink()
    n = net()
    gemini._rest[("*", "k1")] = time.time() + 3600                          # Google bu kalitni boshqa so'rovda rad etgan
    assert names(run(listing())) == ["tosh-qiz"] and sorted(n.asked) == ["k2", "k3"]


def test_a_strange_answer_does_not_hide_the_voices(net):
    n = net()
    run(listing())
    gemini._made_next = 0.0
    n.lists["k2"] = 400                                                     # kalitga aloqasi yo'q xato: diktor joyida qoladi

    async def again():
        await listing()
        await gemini._made_task
        return await listing()
    assert set(names(run(again()))) == {"yangilik-erkak", "tosh-qiz"}


# ====================================================================== o'z kaliti bilan o'qish
def test_voice_is_read_only_with_its_own_key(net):
    n = net()

    async def go():
        await listing()
        for _ in range(2):
            await gemini.request_audio(body("tosh-qiz"), voice="tosh-qiz")
        for _ in range(3):
            await gemini.request_audio(body("Kore"))
    run(go())
    assert [k for _, k in n.used] == ["k2", "k2", "k1", "k2", "k3"]       # boshqa ovozlar kalitlarga teng taqsimlanadi
    said = [b["generationConfig"]["speechConfig"]["voiceConfig"] for b in n.bodies]
    assert said[0] == {"voice": "voice_bbbb2222"} and said[2] == {"prebuiltVoiceConfig": {"voiceName": "Kore"}}


def test_mixed_text_goes_to_the_right_keys(net):
    n = net()

    async def go():
        voices = await listing()
        plan = make_plan("Ali: Salom, Malika!\nMalika: Voy, salom!\nAli: Qalaysan?", voices, "Kore",
                         speakers={"Ali": "yangilik-erkak", "Malika": "tosh-qiz"})
        await ENGINE.speak(plan.units, check=False)
    run(go())
    seen = {(b["generationConfig"]["speechConfig"]["voiceConfig"]["voice"], k) for b, (_, k) in zip(n.bodies, n.used)}
    assert seen == {("voice_aaaa1111", "k1"), ("voice_bbbb2222", "k2")}


def test_phone_line_uses_its_own_key_too(net):
    n = net(answer=lambda model, key: (200, SPOKEN))

    async def go():
        await listing()
        return await ENGINE.synth_line([Segment("text", "Salom!", None)], "tosh-qiz", SynthOptions())
    assert run(go()) and {k for _, k in n.used} == {"k2"}


def test_phone_line_looks_for_the_voice_itself(net):
    n = net(answer=lambda model, key: (200, GOOD))
    line = lambda voice: ENGINE.synth_line([Segment("text", "Salom!", None)], voice, SynthOptions())  # noqa: E731
    assert run(line("tosh-qiz")) and {k for _, k in n.used} == {"k2"}         # server yangi yoqilgan, ro'yxatni hech kim ochmagan
    asked = len(n.asked)
    assert run(line("Kore")) and len(n.asked) == asked


# ====================================================================== limit va xatolar
def test_its_day_limit_does_not_stop_the_others(net):
    n = net(answer=lambda model, key: (429, DAY) if key == "k2" else (200, GOOD))

    async def go():
        await listing()
        with pytest.raises(TTSError) as e:
            await gemini.request_audio(body("tosh-qiz"), voice="tosh-qiz")
        await gemini.request_audio(body("Kore"))
        return e.value
    e = run(go())
    assert e.code == "limit_day" and "\u00abToshkentlik qiz\u00bb" in str(e) and "boshqa ovozni" in str(e)      # boshqa diktor shu kalitda bo'lishi mumkin
    assert [m for m, k in n.used if k == "k2"] == [settings.GEMINI_TTS_MODEL, settings.GEMINI_TTS_FALLBACK]     # zaxira model ham sinab ko'riladi
    assert gemini.limited_until(settings.GEMINI_TTS_MODEL) == 0
    assert studio.limit_state() is None and studio.limit_state(["Kore"]) is None
    state = studio.limit_state(["Kore", "tosh-qiz"])
    assert state["voice"] == "tosh-qiz" and state["until"] > time.time() + 300
    # hamma kalitniki tugagan: aybdor bitta ovoz emas, boshqa ovoz ham yordam bermaydi
    until = time.time() + 7200
    gemini._rest.update({(m, k): until for m in (settings.GEMINI_TTS_MODEL, settings.GEMINI_TTS_FALLBACK) for k in ("k1", "k2", "k3")})
    assert studio.limit_state(["tosh-qiz"]) == {"until": until} == studio.limit_state(["yangilik-ayol"])
    assert gemini.limit_over(until, "tosh-qiz").startswith("Bugungi limit tugadi.") and "tanlang" not in gemini.limit_over(until, "tosh-qiz")


def test_deleted_voice_is_told_and_searched_again(net):
    n = net(answer=lambda model, key: (404, {"error": {"message": "voice not found"}}))

    async def go():
        await listing()
        with pytest.raises(TTSError) as e:
            await gemini.request_audio(body("tosh-qiz"), voice="tosh-qiz")
        n.lists["k2"] = []
        with pytest.raises(TTSError):                                  # ro'yxat yangilanguncha Google'ga behuda so'rov ketmaydi
            await gemini.request_audio({}, voice="tosh-qiz")
        await listing()
        await gemini._made_task
        return e.value, await listing()
    e, voices = run(go())
    assert e.code == "voice" and "Boshqa ovozni tanlang" in str(e) and len(n.used) == 1
    assert names(voices) == ["yangilik-erkak"] and n.asked.count("k2") == 2


KEY = "AIzaSyMaxfiy_kalit-1234567890"


def test_refusal_of_one_voice_does_not_stop_the_key(net):
    n = net(answer=lambda model, key: (403, {"error": {"message": "You do not have access to this voice."}}) if key == "k2" and len(n.used) == 1 else (200, GOOD))

    async def go():
        await listing()
        with pytest.raises(TTSError) as e:
            await gemini.request_audio(body("tosh-qiz"), voice="tosh-qiz")
        for _ in range(3):
            await gemini.request_audio(body("Kore"))
        return e.value
    assert run(go()).code == "voice" and [k for _, k in n.used] == ["k2", "k1", "k2", "k3"]


@pytest.mark.parametrize("status, message, code", [
    (400, "Voice voice_bbbb2222 has expired.", "voice"), (404, "Requested voice was not found.", "voice"), (404, "", "voice"),
    (400, "Request contains an invalid argument.", "refused"),
])
def test_which_error_means_the_voice_is_gone(net, status, message, code):
    net(answer=lambda model, key: (status, {"error": {"message": message}}))

    async def go():
        await listing()
        with pytest.raises(TTSError) as e:
            await gemini.request_audio(body("tosh-qiz"), voice="tosh-qiz")
        return e.value
    assert run(go()).code == code and ("tosh-qiz" in gemini._made) == (code != "voice")


def test_missing_model_is_not_blamed_on_the_voice(net):
    gone = {"error": {"message": f"models/{settings.GEMINI_TTS_MODEL} is not found for API version v1beta"}}
    n = net(answer=lambda model, key: (404, gone) if model == settings.GEMINI_TTS_MODEL else (200, GOOD))

    async def go():
        await listing()
        return [(await gemini.request_audio(body(v), voice=v if v != "Kore" else ""))[1] for v in ("tosh-qiz", "Kore")]
    assert run(go()) == [settings.GEMINI_TTS_FALLBACK] * 2 and "tosh-qiz" in gemini._made and len(n.used) == 4


def test_key_is_never_written_to_the_log(net, caplog, monkeypatch):
    says = f"Permission denied: Consumer 'api_key:{KEY}' has been suspended."
    net({}, answer=lambda model, key: (403, {"error": {"message": says}}), keys=f"{KEY},k2")
    with pytest.raises(TTSError) as e:
        run(gemini.request_audio(body("Kore")))
    from app.stt import GeminiSTT, STTError
    monkeypatch.setattr(gemini, "_rest", {})
    with pytest.raises(STTError):
        run(GeminiSTT().transcribe(b"RIFF"))
    assert caplog.text.count("api_key:1-kalit") == 2 and KEY not in caplog.text + str(e.value)
    assert gemini.hide_keys("begona AIzaSyBoshqa_kalit-123 ham, api_key:AQ.Ab8RN6x-y ham") == "begona kalit ham, api_key:kalit ham"


def test_requests_are_shared_between_two_keys_evenly(net):
    """Har matn bitta o'qish va bitta eshitish so'rovi: ikkalasi bitta navbatda bo'lsa, hamma o'qish bitta kalitga tushib qolardi."""
    n = net({}, keys="k1,k2")

    async def go():
        for _ in range(4):
            await gemini.request_audio(body("Kore"))
            await gemini.gemini_post(gemini.API.format(model="quloq"), {})
    run(go())
    for model in (settings.GEMINI_TTS_MODEL, "quloq"):
        assert [k for m, k in n.used if m == model] == ["k1", "k2"] * 2


# ====================================================================== telefon: jimlik bo'lmasin
def test_phone_call_is_never_silent(net, monkeypatch):
    monkeypatch.setattr("app.tts._CACHE", __import__("collections").OrderedDict())
    until = time.time() + 7200
    voice = lambda n: n.bodies[-1]["generationConfig"]["speechConfig"]["voiceConfig"].get("voice", "Kore")  # noqa: E731
    say = lambda text, who="tosh-qiz": run(speak_pcm(text, "gemini", who))  # noqa: E731
    n = net(answer=lambda model, key: (200, SPOKEN))
    assert len(say("Salom!")) and voice(n) == "voice_bbbb2222"
    gemini._rest.update({(m, "k2"): until for m in (settings.GEMINI_TTS_MODEL, settings.GEMINI_TTS_FALLBACK)})       # uning kaliti bugunga tugadi
    assert len(say("Qalaysiz?")) and voice(n) == "Kore"
    assert len(say("Yaxshimisiz?", "reklama-ayol")) and voice(n) == "Kore"         # bunday diktor hech bir kalitda yo'q
    n = net(answer=lambda model, key: (404, {"error": {"message": "voice not found"}}) if len(n.used) == 1 else (200, SPOKEN))
    assert len(say("Rahmat!")) and voice(n) == "Kore" and len(n.used) == 2          # aynan shu gapda o'chirilgan ekan
    n = net(answer=lambda model, key: (429, DAY))
    with pytest.raises(TTSError) as e:                                             # hamma kalit tugagan: buni yashirib bo'lmaydi
        say("Xayr!")
    assert e.value.code == "limit_day"


# ====================================================================== reja: faqat odam tanlasa
def test_they_are_never_picked_by_themselves(net):
    net()
    voices = run(listing())
    crowd = "\n".join(f"{n}: Salom, men keldim!" for n in ("Ali", "Vali", "Malika", "Nodira", "Sardor", "Bekzod", "Aziz", "Jasur", "Dilnoza", "Zuhra",
                                                             "Hasan", "Husan", "Olim", "Karim", "Rustam", "Botir", "Anvar", "Farhod", "Laylo", "Kamola"))
    plan = make_plan(crowd, voices, "Kore")
    assert len(plan.roles) == 20 and not {r.voice for r in plan.roles} & set(names(voices))
    plan = make_plan("Ali: Salom!\nMalika: Voy, salom!", voices, "Kore", speakers={"Malika": "tosh-qiz"})
    assert [r.voice for r in plan.roles][1] == "tosh-qiz"


def test_catalogue_is_complete():
    page = (ROOT / "static/studio.js").read_text(encoding="utf-8")
    uses = set(re.findall(r'\["(\w+)"', re.search(r"const USES = (.+);", page)[1]))
    everyone = [v[0] for v in gemini.VOICES] + [c[0] for c in gemini.CHARACTERS.values()] + [m[0] for m in gemini.MADE.values()]
    assert len(everyone) == len(set(everyone)) == 90
    for vid, (_, sex, note, tags, age, tone) in gemini.MADE.items():
        assert vid in gemini.ELDERLY & gemini.HIDDEN or (ROOT / f"static/namuna/ovoz-{vid}.mp3").stat().st_size > 30_000, vid
        assert sex in ("ayol", "erkak") and note and set(tags.split()) <= uses and age in ("yosh", "orta", "katta", "bobo", "buvi") and tone
        assert vid not in gemini.PLAIN and home(vid) == "gemini"
    assert home("Kore") == home("@bobo") == "gemini" and home("f1") == "gapiring" and home(None) == DEFAULT_ENGINE


# ====================================================================== sayt
@pytest.fixture
def site(net, monkeypatch):
    """Butun yo'l: ro'yxat soxta Google'dan, o'qish - FakeStudio."""
    def setup(**k):
        n, s = net(**k), FakeStudio()
        monkeypatch.setattr(gemini, "request_audio", s.request)
        monkeypatch.setattr("app.listen.hear", s.hear)
        return n, s
    return setup


def test_page_lists_and_reads_with_the_new_voice(site):
    _, s = site()
    with TestClient(main.app) as c:
        got = c.get("/api/voices?engine=gemini").json()
        new = [v for v in got["voices"] if v["own_limit"]]
        assert {v["id"] for v in new} == {"yangilik-erkak", "tosh-qiz"} and got["default"] == "Kore"
        assert all(v["preview"].startswith(f"/static/namuna/ovoz-{v['id']}.mp3") for v in new)
        done = make(c, voice="yangilik-erkak")
        assert done["voice"] == "Teleyangilik diktori (erkak)" and s.asked == ["yangilik-erkak"]
        make(c, voice="Kore")
        assert s.asked == ["yangilik-erkak", ""]


SPLIT = "Ali: Salom!\nMalika: Voy, salom!"


def test_missing_voice_is_never_replaced_silently(site):
    _, s = site()
    with TestClient(main.app) as c:
        for request in ({"voice": "reklama-ayol"}, {"text": SPLIT, "speakers": {"Malika": "reklama-ayol"}},
                        {"text": "Salom!\n[ovoz: TV reklama diktori (ayol)] Bugun chegirma boshlandi."}, {"text": "[ovoz: reklama-ayol] Bugun chegirma boshlandi."}):
            r = start(c, **request)
            assert r.status_code == 400 and r.json()["code"] == "voice" and "TV reklama diktori (ayol)" in r.json()["detail"], request
            check = c.post("/api/check", json={"text": TEXT, "engine": "gemini", **request}).json()
            assert check["code"] == "voice" and "Boshqa ovozni" in check["problem"] and check["units"] and not check["unknown"], request
            assert c.post("/api/tts", json={"text": TEXT, "engine": "gemini", **request}).status_code == 400, request
        assert not s.bodies
        got = c.get("/api/voices?engine=gemini").json()
        assert got["missing"]["reklama-ayol"] == "TV reklama diktori (ayol)" and len(got["missing"]) == 15      # sahifa ismini aytadi
        assert not set(got["missing"]) & {v["id"] for v in got["voices"]}
        assert make(c, voice="umuman-yoq")["voice"] == "Kore"             # eski dasturlar uchun: noma'lum ovoz - odatdagisi


def vanish(*gone):
    """Diktorlar o'chirildi: ro'yxat qayta so'ralmaydi."""
    gemini._made_next = time.time() + 3600
    for name in gone:
        gemini._made.pop(name)


def test_finished_audio_outlives_its_voice(site):
    _, s = site()
    with TestClient(main.app) as c:
        talk = dict(text=SPLIT, speakers={"Ali": "yangilik-erkak", "Malika": "tosh-qiz"}, ambience="yomgir")
        done = make(c, **talk)
        assert {x["voice"] for x in done["lines"]} == {"yangilik-erkak", "tosh-qiz"}
        asked = len(s.bodies)
        vanish("yangilik-erkak", "tosh-qiz")
        assert c.get(done["wav"]).status_code == 200
        for track in ("ovoz", "fon", "asl"):                               # alohida trek faqat bo'laklardan yig'iladi: rollar topilishi kerak
            assert c.get(done["wav"] + f"?trek={track}").status_code == 200, track
        check = c.post("/api/check", json={"engine": "gemini", "voice": "Kore", "base": done["id"], **talk}).json()
        assert check["problem"] == "" and check["fresh"] == 0
        mixed = make(c, base=done["id"], pitch=1.5, **talk)                  # o'qiladigan gap yo'q: musiqa, ton, tezlikni o'zgartirsa bo'ladi
        assert mixed["fresh"] == 0 and [x["voice_name"] for x in mixed["roles"]] == ["Teleyangilik diktori (erkak)", "Toshkentlik qiz"]
        assert len(s.bodies) == asked
        more = talk | {"text": SPLIT + "\nMalika: Yaxshimisiz?"}
        check = c.post("/api/check", json={"engine": "gemini", "voice": "Kore", "base": done["id"], **more}).json()
        assert check["code"] == "voice" and check["fresh"] == 1
        assert start(c, base=done["id"], **more).json()["code"] == "voice" and len(s.bodies) == asked


def test_check_sees_the_same_ready_lines_as_the_job(site):
    """Tayyor gap oldingi audioda emas, undan ham oldingisida bo'lsa ham "ovoz ishlamayapti" yoki "limit tugadi" deyilmaydi."""
    _, s = site()
    with TestClient(main.app) as c:
        old = make(c, text="Birinchi gap.\nIkkinchi gap.", voice="tosh-qiz")
        new = make(c, text="Mutlaqo boshqa matn.", voice="Kore", base=old["id"])
        vanish("tosh-qiz")
        ask = dict(text="Birinchi gap.\nIkkinchi gap.", voice="tosh-qiz", base=new["id"], engine="gemini")
        got = c.post("/api/check", json=ask).json()
        assert (got["problem"], got["code"], got["fresh"], got["lost"]) == ("", "", 0, [])
        asked = len(s.bodies)
        assert make(c, **{k: v for k, v in ask.items() if k != "engine"})["fresh"] == 0 and len(s.bodies) == asked
        got = c.post("/api/check", json=ask | {"text": ask["text"] + "\nUchinchi gap."}).json()
        assert (got["code"], got["fresh"], got["lost"]) == ("voice", 1, ["tosh-qiz"])


def test_only_present_voices_are_suggested(site):
    site()
    with TestClient(main.app) as c:
        hint = lambda name: [u["suggest"] for u in c.post("/api/check", json={"text": f"[ovoz: {name}] Salom!", "engine": "gemini"}).json()["unknown"]]  # noqa: E731
        assert hint("toshkentlik kiz") == ["ovoz: tosh-qiz"]
        vanish("tosh-qiz")
        assert hint("toshkentlik qiz") == [] and hint("toshkentlik kiz") == [""]       # aniq yozilgani taniladi, taklif esa qilinmaydi
        assert hint("katta yoshli ayl") == [""]                      # ro'yxatda yo'q (HIDDEN) ovoz ham


def test_voice_that_vanished_in_the_queue_is_told(site):
    _, s = site()

    async def go():
        await listing()
        vanish("tosh-qiz")
        with pytest.raises(TTSError) as e:                                 # ish navbatda turganda diktor o'chirilgan
            await render(SPLIT, "gemini", "Kore", speakers={"Malika": "tosh-qiz"})
        return e.value
    e = run(go())
    assert e.code == "voice" and "«Toshkentlik qiz»" in str(e) and not s.bodies


def test_page_is_warned_about_the_voice_limit(site, monkeypatch):
    _, s = site()
    until = time.time() + 7200
    with TestClient(main.app) as c:
        c.get("/api/voices?engine=gemini")
        gemini._rest.update({(m, "k2"): until for m in (settings.GEMINI_TTS_MODEL, settings.GEMINI_TTS_FALLBACK)})
        ask = lambda **k: c.post("/api/check", json={"text": TEXT, "engine": "gemini", **k}).json()["limit"]  # noqa: E731
        assert ask(voice="Kore") is None and ask(voice="yangilik-erkak") is None
        assert ask(voice="tosh-qiz") == {"until": until, "voice": "tosh-qiz"}
        r = start(c, voice="tosh-qiz")
        assert r.status_code == 429 and r.json()["until"] == until and "Toshkentlik qiz" in r.json()["detail"] and not s.bodies
        assert c.get("/api/history").json()["limit"] is None                # butun sayt emas, bitta ovoz to'xtagan
        done = make(c, voice="yangilik-erkak")
        gemini._rest.update({(m, "k1"): until for m in (settings.GEMINI_TTS_MODEL, settings.GEMINI_TTS_FALLBACK)})
        again = start(c, voice="yangilik-erkak", base=done["id"])            # hamma gap tayyor: limit xalaqit bermaydi
        assert again.status_code == 202 and wait(c, again.json()["id"])["state"] == "done"


# ====================================================================== yangi kalitda yaratish
def test_missing_voices_are_created_evenly(net, monkeypatch):
    from app.tts import diktor_yarat as made
    assert set(made.ABOUT) == set(gemini.MADE) and all(len(t) > 80 and "Tashkent" in t for t in made.ABOUT.values())
    n, born, said = net(), [], []

    async def create(name, key):
        born.append((name, key))
        return (429, "limit") if key == "k3" and len(born) < 3 else (200, "voice_yangi123")
    monkeypatch.setattr(made, "_made_by", find_really)
    monkeypatch.setattr(made, "create", create)
    assert run(made.create_missing(said.append)) == 0
    done = {name: key for name, key in born}
    assert set(done) == set(gemini.MADE) - {"yangilik-erkak", "tosh-qiz"}                   # bori qayta yaratilmaydi
    assert sorted(list(done.values()).count(k) + (k != "k3") for k in ("k1", "k2", "k3")) == [5, 6, 6]      # eskilari bilan birga teng
    assert not any("k1" in line or "k2" in line or "k3" in line for line in said)            # kalitning o'zi ekranga chiqmaydi
    # bitta kalit javob bermasa, ikkinchi nusxa yaratib qo'yilmaydi
    n.lists["k2"], born[:] = 503, []
    assert run(made.create_missing(said.append)) == 16 and not born


def test_creation_survives_a_silent_google(net, monkeypatch):
    from app.tts import diktor_yarat as made
    net()
    born, said = [], []

    async def create(name, key):
        born.append(name)
        if name in ("yangilik-ayol", "radio-qiz"):
            raise asyncio.TimeoutError if name == "radio-qiz" else made.aiohttp.ClientError("uzildi")
        return 200, "voice_yangi123"
    monkeypatch.setattr(made, "_made_by", find_really)
    monkeypatch.setattr(made, "create", create)
    assert run(made.create_missing(said.append)) == 2 and len(born) == len(set(born)) == 15      # ikkinchi nusxa chiqib ketmasin: boshqa kalitda takrorlanmaydi
    assert sum("javob bermadi" in line for line in said) == 2 and "qayta yoqing" in said[-1]

    async def nothing(name, key): return 429, "limit"
    monkeypatch.setattr(made, "create", nothing)
    said.clear()
    assert run(made.create_missing(said.append)) == 15 and "qayta yoqing" not in said[-1]        # hech narsa o'zgarmadi


def test_new_voices_appear_only_on_a_site_that_already_has_such(net, monkeypatch):
    from app.tts import diktor_yarat as made
    born = []

    async def create(name, key):
        born.append(name)
        return 200, "voice_yangi123"
    monkeypatch.setattr(made, "_made_by", find_really)
    monkeypatch.setattr(made, "create", create)
    net({})
    run(made.top_up())
    assert not born                                                       # egasi hech qachon ovoz yaratmagan: so'ramasdan yaratilmaydi


def test_new_voices_are_created_when_the_site_starts(net, monkeypatch):
    from app.tts import diktor_yarat as made
    born = []

    async def create(name, key):
        born.append(name)
        return 200, "voice_yangi123"
    monkeypatch.setattr(made, "_made_by", find_really)
    monkeypatch.setattr(made, "create", create)
    net()
    run(made.top_up())
    assert gemini.ELDERLY <= set(born) and len(born) == len(set(born)) and gemini._made_next == 1.0
    assert gemini.ELDERLY <= gemini.HIDDEN                                # sayt egasi eshitmaguncha ro'yxatda ko'rinmaydi


def test_creation_request(monkeypatch):
    from app.tts import diktor_yarat as made
    sent = {}

    class Sess:
        def post(self, url, json=None, headers=None, timeout=None):
            sent.update(url=url, body=json, headers=headers)
            return Net.reply(200, {"id": "voice_abcd1234"})

    async def http(): return Sess()
    monkeypatch.setattr(made, "http", http)
    assert run(made.create("tosh-qiz", "k1")) == (200, "voice_abcd1234")
    assert sent["url"].endswith("/v1beta/voices") and "k1" not in sent["url"] and sent["headers"] == {"x-goog-api-key": "k1"}
    voice = sent["body"]["voice"]
    assert sent["body"]["store"] is True and voice["display_name"] == "tosh-qiz" and voice["gender"] == "female" and voice["language_code"] == "uz-UZ"


@pytest.mark.parametrize("status, answer, said", [
    (200, {"id": ""}, "javob bermadi"), (200, {"name": "voices/1"}, "javob bermadi"), (200, None, "javob bermadi"), (200, [], "javob bermadi"),
    (500, None, "(500) None"), (500, ["x"], "(500) ['x']"), (429, {"error": "band"}, "(429) {'error': 'band'}"), (400, {"error": {"message": None}}, "(400) "),
    (403, {"error": {"message": f"Consumer 'api_key:{KEY}' has been suspended."}}, "(403) Consumer 'api_key:1-kalit' has been suspended."),
])
def test_creation_understands_strange_answers(net, monkeypatch, status, answer, said):
    from app.tts import diktor_yarat as made
    sent, lines = [], []

    class Sess:
        def post(self, url, json=None, headers=None, timeout=None):
            sent.append(headers["x-goog-api-key"])
            return Net.reply(status, answer)

    async def http(): return Sess()
    n = net({}, keys=f"{KEY},{KEY}")                                           # bitta kalit adashib ikki marta yozilgan
    monkeypatch.setattr(made, "_made_by", find_really)
    monkeypatch.setattr(made, "http", http)
    assert run(made.create_missing(lines.append)) == len(gemini.MADE) and n.asked == [KEY]
    assert said in lines[0] and "tayyor" not in " ".join(lines) and KEY not in " ".join(lines)
    assert len(sent) == (1 if status == 403 else len(gemini.MADE))              # rad etilgan kalit qayta-qayta so'ralmaydi
