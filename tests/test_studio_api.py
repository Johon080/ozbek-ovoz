"""Studiya API: oldindan tekshirish, fondagi ish, tarix, fayllar, chegaralar (soxta Google bilan)."""
import asyncio
import errno
import io
import re
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient

import app.main as main
from app import listen, studio
from app.audio import encode_wav, read_wav
from app.config import settings
from app.library import SPARE, library, public_id
from app.tts import gemini
from app.tts.base import TTSError
from conftest import FakeStudio, tone

TEXT = ("Assalomu alaykum, aziz mijozlar!\nBugun do'konda katta chegirma boshlandi. Hamma poyabzallar narxi 99 000 so'mdan boshlanadi.\n"
        "Sizni kutamiz!")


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


@pytest.fixture
def guest(client, monkeypatch):
    """guest(n) - boshqa manzildan kelgan yangi mehmon."""
    monkeypatch.setenv("RAILWAY_ENVIRONMENT", "sinov")

    def visit(n):
        client.cookies.clear()
        client.headers["x-real-ip"] = f"10.0.0.{n}"
    return visit


def start(client, text=TEXT, **k):
    return client.post("/api/jobs", json={"text": text, "engine": "gemini", "voice": "Kore", **k})


def wait(client, rid, seconds=20):
    end = time.time() + seconds
    while time.time() < end:
        j = client.get(f"/api/jobs/{rid}").json()
        if j["state"] in ("done", "error", "stopped"):
            return j
        time.sleep(0.05)
    raise AssertionError(j)


def make(client, text=TEXT, **k):
    r = start(client, text, **k)
    assert r.status_code == 202, r.text
    j = wait(client, r.json()["id"])
    assert j["state"] == "done", j
    return j["result"]


# ====================================================================== yozish paytidagi tekshiruv
def test_check_explains_the_text(client):
    r = client.post("/api/check", json={"text": "Ali: [pichrlab] Salom! Narxi 50%\nMalika: Voy, rostdanmi?", "engine": "gemini"}).json()
    assert r["dialog"] and [x["name"] for x in r["roles"]] == ["Ali", "Malika"] and r["roles"][0]["guessed"]
    assert r["unknown"] == [{"tag": "[pichrlab]", "line": 0, "suggest": "pichirlab"}]
    odd = client.post("/api/check", json={"text": "Birinchi <qichqir> gap.", "engine": "gemini"}).json()
    assert odd["unknown"] == [{"tag": "<qichqir>", "line": 0, "suggest": ""}]    # sahifadagi «O'chirish» aynan shu yozuvni qidiradi
    assert {"from": "50%", "to": "ellik foiz"} in r["changes"]
    assert 2 < r["seconds"] < 8 and r["problem"] == ""
    empty = client.post("/api/check", json={"text": " \n ", "engine": "gemini"})
    assert empty.status_code == 200 and empty.json()["code"] == "text" and empty.json()["problem"]


# ====================================================================== asosiy yo'l
def test_job_from_start_to_files(client, google):
    google.slow = 0.3
    first = start(client).json()
    assert first["state"] in ("queued", "reading") and first["eta"] > 3
    assert start(client).json()["id"] == first["id"]                 # ikki marta bosilsa ham bitta ish
    res = wait(client, first["id"])["result"]
    assert len(google.bodies) == 1
    assert res["name"] == "assalomu-alaykum-aziz_kore" and res["voice"] == "Kore" and res["version"] == 1
    assert [x["text"] for x in res["lines"]] == ["Assalomu alaykum, aziz mijozlar!", "Bugun do'konda katta chegirma boshlandi.",
                                                "Hamma poyabzallar narxi 99 000 so'mdan boshlanadi.", "Sizni kutamiz!"]
    assert len(res["peaks"]) == 640 and max(res["peaks"]) == 100 and min(res["peaks"]) == 0
    at = [round(t / res["duration"] * 640) for x in res["lines"] for t in (x["start"], x["end"])]
    assert all(max(res["peaks"][a:b]) > 60 for a, b in zip(at[::2], at[1::2]))              # gaplar joyida baland,
    assert all(max(res["peaks"][a + 2:b - 2]) < 5 for a, b in zip(at[1::2], at[2::2]))      # oralarida jimlik
    mp3 = client.get(res["audio"])
    assert mp3.status_code == 200 and mp3.headers["content-type"] == "audio/mpeg"
    assert mp3.headers["content-disposition"].startswith("inline")
    part = client.get(res["audio"], headers={"Range": "bytes=0-99"})                 # iPhone shunday so'raydi
    assert part.status_code == 206 and len(part.content) == 100
    saved = client.get(res["audio"] + "?yuklash=1").headers["content-disposition"]
    assert saved.startswith("attachment") and "assalomu-alaykum-aziz_kore.mp3" in saved
    assert client.get(res["srt"]).text.startswith("1\n00:00:0") and "99 000" in client.get(res["srt"]).text
    wav = client.get(res["wav"])
    pcm = read_wav(wav.content, 48000)
    assert wav.status_code == 200 and len(pcm) / 48000 == pytest.approx(res["duration"], abs=0.05)
    assert int.from_bytes(wav.content[4:8], "little") == len(wav.content) - 8        # montaj dasturlari uchun to'g'ri hajm
    assert len(google.bodies) == 1                                                    # WAV uchun yangi so'rov ketmaydi


def test_history_belongs_to_the_browser(client):
    res = make(client)
    mine = client.get("/api/history").json()["items"]
    assert [x["id"] for x in mine] == [res["id"]] and mine[0]["expires"] > time.time() + 86400
    assert client.get(f"/api/history/{res['id']}").json()["request"]["text"] == TEXT
    cookie = client.cookies.get(studio.COOKIE)
    client.cookies.clear()
    assert client.get("/api/history").json()["items"] == []
    pub = public_id(res["id"])                                       # ulashilgan havoladan matn va o'chirish huquqi olinmaydi
    assert pub in res["audio"] and res["id"] not in res["audio"]
    for path in (f"/api/history/{pub}", f"/api/jobs/{pub}"):
        assert client.get(path).status_code == 404
    assert client.delete(f"/api/history/{pub}").status_code == 404
    assert client.get(res["audio"]).status_code == 200
    client.cookies.set(studio.COOKIE, cookie)
    assert client.delete(f"/api/history/{res['id']}").json() == {"ok": True}
    assert client.get("/api/history").json()["items"] == [] and client.get(res["audio"]).status_code == 404


def test_history_survives_restart(client, google):
    res = make(client)
    library.items.clear()
    studio.jobs.clear()
    library.load()
    assert [x["id"] for x in client.get("/api/history").json()["items"]] == [res["id"]]
    again = client.get(f"/api/jobs/{res['id']}").json()
    assert again["state"] == "done" and again["result"]["lines"] == res["lines"]
    second = make(client, TEXT.replace("Sizni kutamiz!", "Tezroq keling!"), base=res["id"])
    assert second["fresh"] == 1 and second["kept"] == 3 and second["version"] == 2 and second["name"].endswith("_v2")


def test_edit_redo_and_older_versions(client, google):
    a = make(client)
    check = client.post("/api/check", json={"text": TEXT + " Shoshiling!", "engine": "gemini", "voice": "Kore", "base": a["id"]}).json()
    assert check["fresh"] == 1
    b = make(client, TEXT.replace("Sizni kutamiz!", "Bizga keling!"), base=a["id"])
    assert (b["fresh"], b["kept"]) == (1, 3)
    c = make(client, TEXT, base=b["id"])                              # eski matnga qaytildi: birinchi variantdan olinadi
    assert (c["fresh"], c["kept"], c["version"]) == (0, 4, 3)
    n = len(google.bodies)
    d = make(client, TEXT, base=c["id"], redo=[c["lines"][1]["key"]])
    assert d["fresh"] == 1 and len(google.bodies) == n + 1
    assert google.bodies[-1]["contents"][0]["parts"][0]["text"].startswith("Bugun do\u02bbkonda")
    e = make(client, TEXT, base=d["id"], redo=["*"])
    assert e["fresh"] == 4
    f = make(client, TEXT, base=e["id"], speed=1.2)
    assert f["fresh"] == 0 and f["duration"] < e["duration"]


def test_new_text_is_not_a_variant_of_the_old_one(client):
    a = make(client, "Bugun havo juda issiq bo'ldi. Hamma ko'lga cho'milgani ketdi.")
    b = make(client, "Bugun havo juda issiq bo'ldi. Hamma tog'ga dam olgani ketdi.", base=a["id"])
    c = make(client, "[reklama] Yangi do'konimizga marhamat! Chegirmalar kutmoqda.", base=b["id"])
    assert (a["version"], b["version"], c["version"]) == (1, 2, 1)
    assert a["root"] == b["root"] == a["id"] and c["root"] == c["id"]
    assert b["name"].endswith("_v2") and not c["name"].endswith("_v2")


def test_finished_lines_survive_a_failure(client, google, monkeypatch):
    text = "Bobo: Ertak aytib beraymi bolam?\nMalika: Ha bobojon, juda ham xohlayman.\nBola: Men ham eshitaman!"
    real = google.request

    async def second_fails(body, wait=90, fast=False):
        if len(google.bodies) >= 2:
            while not any(len(j.keep) == 2 for j in studio.jobs.values()):       # avval qolgan ikkitasi tayyor bo'lsin
                await asyncio.sleep(0.02)
            raise TTSError("Bugungi limit tugadi. Yangi limit soat 13:00 da ochiladi.", "limit_day", time.time() + 5000)
        return await real(body, wait, fast)
    monkeypatch.setattr(gemini, "request_audio", second_fails)
    j = wait(client, start(client, text).json()["id"])
    assert j["state"] == "error" and j["error"]["code"] == "limit_day" and j["error"]["until"] and j["saved"] == 2
    assert client.get("/api/history").json()["items"] == []
    monkeypatch.setattr(gemini, "request_audio", real)
    res = make(client, text, base=j["id"])
    assert (res["fresh"], res["kept"], res["version"]) == (1, 2, 1)


def test_stop(client, google):
    google.slow = 30
    rid = start(client).json()["id"]
    time.sleep(0.2)
    assert client.get("/api/history").json()["active"][0]["id"] == rid
    began = time.time()
    assert client.delete(f"/api/jobs/{rid}").json()["state"] == "stopped" and time.time() - began < 3
    google.slow = 0
    assert make(client)["duration"] > 2


def _half_done(client, google, monkeypatch):
    """Uch ovozli matnning ikkitasi o'qilgan, uchinchisi hali kutilyapti: (matn, ish id si)."""
    text = "Bobo: Ertak aytib beraymi bolam?\nMalika: Ha bobojon, juda ham xohlayman.\nBola: Men ham eshitaman!"
    real = google.request

    async def third_waits(body, wait=90, fast=False):
        if len(google.bodies) >= 2:
            await asyncio.sleep(30)
        return await real(body, wait, fast)
    monkeypatch.setattr(gemini, "request_audio", third_waits)
    rid = start(client, text).json()["id"]
    end = time.time() + 10
    while len(studio.jobs[rid].keep) < 2 and time.time() < end:
        time.sleep(0.02)
    monkeypatch.setattr(gemini, "request_audio", real)
    return text, rid


def test_stopped_job_keeps_its_finished_lines(client, google, monkeypatch):
    text, rid = _half_done(client, google, monkeypatch)
    got = client.delete(f"/api/jobs/{rid}").json()
    assert (got["state"], got["saved"]) == ("stopped", 2) and not studio.jobs[rid].keep       # xotira bo'shaydi
    res = make(client, text, base=rid)
    assert (res["fresh"], res["kept"]) == (1, 2)


def test_restart_does_not_lose_finished_lines(client, google, monkeypatch):
    """Sayt yangilanayotganda ish ketayotgan bo'lsa: sahifa qolganidan davom ettira oladi."""
    text, rid = _half_done(client, google, monkeypatch)
    client.portal.call(studio.stop)
    assert not studio.jobs
    client.portal.call(studio.start)
    got = client.get(f"/api/jobs/{rid}").json()
    assert (got["state"], got["restarted"], got["saved"]) == ("stopped", True, 2)
    assert client.get("/api/history").json()["items"] == []
    assert make(client, text, base=rid)["fresh"] == 1


def test_double_press_makes_one_audio(client, google):
    google.slow = 0.5
    client.get("/api/history")                                        # brauzer belgisi (cookie) birinchi so'rovda beriladi
    with ThreadPoolExecutor(4) as pool:
        ids = {r.json()["id"] for r in pool.map(lambda _: start(client), range(4))}
    assert len(ids) == 1 and wait(client, ids.pop())["state"] == "done" and len(google.bodies) == 1


def test_errors_are_clear(client, google, monkeypatch):
    r = start(client, "  ")
    assert r.status_code == 400 and r.json()["code"] == "text"
    r = start(client, "so\u02bbz " * 6000)
    assert r.status_code == 400 and "20 000" in r.json()["detail"]
    assert start(client, style="yoqbunday").status_code == 400
    google.fail = RuntimeError("maxfiy tafsilot /data")
    j = wait(client, start(client).json()["id"])
    assert j["state"] == "error" and "maxfiy" not in str(j) and "Xato kodi" in j["error"]["text"]
    assert client.get("/api/jobs/" + "0" * 32).status_code == 404
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    r = start(client)
    assert r.status_code == 503 and "GEMINI" not in r.json()["detail"]


def test_day_limit_is_told_before_starting(client, google, monkeypatch):
    until = time.time() + 7200
    monkeypatch.setattr(gemini, "limited_until", lambda model, only="": until)
    r = start(client)
    assert r.status_code == 429 and r.json()["code"] == "limit_day" and r.json()["until"] == until
    assert client.get("/api/history").json()["limit"] == {"until": until}
    assert not google.bodies


# ====================================================================== chegaralar
def test_queue_and_visitor_limits(client, google, guest):
    google.slow = 30
    guest(1)
    ids = [start(client, f"Bu {n}-matn.").json()["id"] for n in range(2)]
    r = start(client, "Uchinchi matn.")
    assert r.status_code == 429 and "to\u02bbxtating" in r.json()["detail"]
    for n in range(3):                                                # cookie o'chirilsa ham bitta manzil navbatni egallay olmaydi
        client.cookies.clear()
        assert start(client, f"Yana {n}.").status_code == (202 if n < 2 else 429)
    for n in range(6):
        guest(10 + n)
        assert start(client, f"Boshqa mehmon {n}.").status_code == 202
    guest(99)
    r = start(client, "Yana bitta.")
    assert r.status_code == 503 and "navbat" in r.json()["detail"]
    assert client.get(f"/api/jobs/{ids[1]}").json()["state"] == "reading"
    waiting = [client.get(f"/api/jobs/{k}").json() for k in studio.jobs]
    assert sorted(j.get("ahead", 0) for j in waiting) == [0, 0, 2, 3, 4, 5, 6, 7, 8, 9]


def test_one_visitor_cannot_use_everything(client, monkeypatch):
    monkeypatch.setattr(studio.day_limiter, "limit", 150)
    res = make(client)
    r = start(client, TEXT + " Yana bir gap.")
    # limit to'lmagan, shu matn sig'madi: odam qisqartirsa bo'lishini bilsin, son esa "60 000" ko'rinishida chiqsin
    assert r.status_code == 429 and "60 000 belgi" in r.json()["detail"] and "qisqartiring" in r.json()["detail"]
    assert make(client, TEXT, base=res["id"], speed=1.1)["fresh"] == 0      # tayyor gaplar chegaraga kirmaydi
    monkeypatch.setattr(studio.start_limiter, "limit", 2)
    r = start(client, "Qisqa.")
    assert r.status_code == 429 and "tez-tez" in r.json()["detail"]


def test_few_letters_cannot_spend_the_whole_quota(client, google, monkeypatch):
    """Har qatorda boshqa ovoz: belgi kam, Google'ga so'rov esa ko'p. Ular ham sanaladi."""
    text = "Bobo: Ha.\nBola: Yo'q.\nBuvi: Xo'p."
    monkeypatch.setattr(studio.day_requests, "limit", 5)
    make(client, text)
    assert len(google.bodies) == 3
    r = start(client, text.replace("Ha.", "Bor."))
    assert r.status_code == 429 and "bir kunlik" in r.json()["detail"] and len(google.bodies) == 3


def test_pauses_have_a_total_limit(client):
    long = "Salom. " + "[pauza 60s] Ha. " * 6
    r = start(client, long)
    assert r.status_code == 400 and "5 daqiqa" in r.json()["detail"]
    assert "5 daqiqa" in client.post("/api/check", json={"text": long, "engine": "gemini"}).json()["problem"]


def test_closed_uploads_are_refused_before_the_file_is_read(client, monkeypatch):
    async def post(path):
        sent = []

        async def receive(): raise AssertionError("fayl o'qildi")
        async def send(message): sent.append(message)
        await main.app({"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST", "path": path,
                        "raw_path": path.encode(), "query_string": b"", "root_path": "", "scheme": "http", "server": ("t", 80),
                        "client": ("1.1.1.1", 1), "headers": [(b"content-type", b"multipart/form-data; boundary=x"),
                                                              (b"content-length", b"9000000")]}, receive, send)
        return sent[0]["status"]
    for path in ("/api/voices/clone", "/api/campaigns"):
        assert asyncio.run(post(path)) == 403
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", "parol")
    for path in ("/api/voices/clone", "/api/campaigns", "/api/music", "/api/document", "/api/agent/voice"):
        assert asyncio.run(post(path)) == 401


def test_agent_files_do_not_push_out_visitors_audio(client, monkeypatch):
    res = make(client)
    monkeypatch.setattr(settings, "RENDER_STORE_MB", 4)
    names = [studio.save_reply(b"x" * 400_000)["id"] for _ in range(8)]
    left = [n for n in names if (library.root / f"{n}.mp3").is_file()]
    assert left == names[-2:] and client.get(res["audio"]).status_code == 200


def test_store_is_cleaned(client, monkeypatch):
    a, b, c = make(client), make(client, "Ikkinchi audio matni."), make(client, "Uchinchi audio matni.")
    folder = library.path(a["id"])
    assert (folder / "clips.flac").is_file()
    sizes = {x["id"]: library._size(x["id"]) for x in (a, b, c)}
    monkeypatch.setattr(settings, "RENDER_STORE_MB", (sum(sizes.values()) - 1000) / 1024 / 1024)
    library.sweep()                                                   # avval eng eskisining bo'laklari ketadi, audiosi qoladi
    assert not (folder / "clips.flac").exists() and client.get(a["audio"]).status_code == 200
    assert read_wav(client.get(a["wav"]).content, 48000) is not None  # WAV mp3 dan ochiladi
    assert make(client, TEXT, base=a["id"])["fresh"] == 4
    library.items[b["id"]]["created"] -= 15 * 86400
    library.sweep()
    assert client.get(b["audio"]).status_code == 404 and client.get(c["audio"]).status_code == 200


def test_room_is_made_before_saving(client, monkeypatch):
    """Uzoq kutilgan audio eng oxirida "joy yo'q" deb yo'qolmasin: avval eskilaridan joy bo'shatiladi, keyin yoziladi."""
    a, b = make(client), make(client, "Ikkinchi audio matni.")
    parts = {x["id"]: library.path(x["id"]) / "clips.flac" for x in (a, b)}
    free = [SPARE + 5_000]
    monkeypatch.setattr("app.library.shutil.disk_usage", lambda p: SimpleNamespace(free=free[0]))
    library.sweep(5_000)
    assert all(p.exists() for p in parts.values())
    library.sweep(6_000)                                              # 1000 bayt yetishmaydi: eng eskisining bo'laklari ketadi
    assert [p.exists() for p in parts.values()] == [False, True] and client.get(a["audio"]).status_code == 200
    real, seen = library._write, []

    def write(*args):
        seen.append(client.get(a["audio"]).status_code)
        return real(*args)
    monkeypatch.setattr(library, "_write", write)
    free[0] = 0
    c = make(client, "Uchinchi audio matni.")
    assert seen == [404] and client.get(c["audio"]).status_code == 200
    monkeypatch.setattr(settings, "PERSONAL", True)                   # o'z kompyuterida disk odamniki: faqat ombor chegarasi amal qiladi
    library.sweep(5_000)
    assert library.keys(c["id"])


def test_full_disk_costs_the_parts_not_the_audio(client, monkeypatch):
    real = library._write

    def write(rid, meta, rows, flac, audio, srt):
        if flac:
            raise OSError(errno.ENOSPC, "joy yo'q")
        return real(rid, meta, rows, flac, audio, srt)
    monkeypatch.setattr(library, "_write", write)
    res = make(client)
    assert client.get(res["audio"]).status_code == 200 and not library.keys(res["id"])
    assert read_wav(client.get(res["wav"]).content, 48000) is not None

    def full(*args):
        raise OSError(errno.ENOSPC, "joy yo'q")
    monkeypatch.setattr(library, "_write", full)
    job = wait(client, start(client, "Umuman joy qolmagan.").json()["id"])
    assert job["state"] == "error" and job["error"]["text"].startswith("Diskda joy qolmadi")


# ====================================================================== musiqa va hujjat
def test_wav_does_not_fill_memory_or_disk(client, monkeypatch, tmp_path_factory):
    res = make(client)
    tmp = tmp_path_factory.mktemp("vaqtincha")
    monkeypatch.setattr("tempfile.tempdir", str(tmp))
    sizes = []

    class Peek(studio.Once):
        def __init__(self, file, address, **k):
            super().__init__(file, address, **k)
            sizes.append((list(tmp.iterdir()), dict(studio._sending)))
    monkeypatch.setattr(studio, "Once", Peek)
    r = client.get(res["wav"])
    assert r.status_code == 200 and int(r.headers["content-length"]) == len(r.content) > 100_000
    assert sizes == [([], {"testclient": 1})]                          # yuborilayotganda diskda nomi yo'q
    assert not studio._sending and not list(tmp.iterdir())
    monkeypatch.setitem(studio._sending, "testclient", studio.EACH)
    r = client.get(res["wav"])
    assert r.status_code == 429 and "WAV" in r.json()["detail"]
    del studio._sending["testclient"]
    monkeypatch.setattr(studio, "_wav", None)                          # yig'ishda xato: joy band bo'lib qolmaydi
    with pytest.raises(TypeError):
        client.get(res["wav"])
    assert not studio._sending


def test_small_server_works_one_by_one(google, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    assert studio.memory_mb((tmp_path / "yo'q",)) is None
    for text, size in (("max\n", None), ("9223372036854771712\n", None), ("512000000\n", 512), ("1000000000\n", 1000)):
        (tmp_path / "chegara").write_text(text, encoding="utf-8")
        assert studio.memory_mb((tmp_path / "yo'q", tmp_path / "chegara")) == size
    monkeypatch.setattr(studio, "memory_mb", lambda: 512)
    google.slow = 1
    with TestClient(main.app) as c:
        ids = [start(c, f"Bu {n}-matn.").json()["id"] for n in range(2)]
        time.sleep(0.4)
        first, second = (c.get(f"/api/jobs/{k}").json() for k in ids)
        assert (first["state"], second["state"], second["ahead"]) == ("reading", "queued", 1)
        assert [wait(c, k)["state"] for k in ids] == ["done", "done"]
    monkeypatch.setattr(studio, "memory_mb", lambda: 1000)
    with TestClient(main.app):
        assert studio.RUNNING == 2 and settings.TIGHT is True          # 1 GB: ikkita ish sig'adi, uzun audio esa modelsiz yig'iladi
    monkeypatch.setattr(studio, "memory_mb", lambda: 4000)
    with TestClient(main.app):
        assert studio.RUNNING == 2 and settings.TIGHT is False


def test_music(client, google):
    song = encode_wav(tone(3, rate=24000, freq=220), 24000)
    up = client.post("/api/music", files={"file": ("fon.wav", song)}).json()
    assert up["name"] == "fon.wav" and up["seconds"] == pytest.approx(3, abs=0.2)
    plain, mixed = make(client), make(client, music_id=up["music_id"], music_name="fon.wav")
    assert mixed["duration"] == pytest.approx(plain["duration"] + 1.5, abs=0.4)
    assert mixed["request"]["music_name"] == "fon.wav"
    wav = client.get(mixed["wav"]).content
    assert int.from_bytes(wav[22:24], "little") == 2                  # musiqali audio - stereo
    bad = client.post("/api/music", files={"file": ("a.mp3", b"%PDF-1.7 musiqa emas" * 99)})
    assert bad.status_code == 400 and "musiqa emas" in bad.json()["detail"] and "ffmpeg" not in bad.text
    assert client.post("/api/music", files={"file": ("a.mp3", b"")}).status_code == 400
    n = len(google.bodies)
    r = start(client, music_id="0" * 32)
    assert r.status_code == 400 and "qayta tanlang" in r.json()["detail"] and len(google.bodies) == n


def docx(xml: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", xml)
    return buf.getvalue()


def test_document(client):
    def send(name, data):
        return client.post("/api/document", files={"file": (name, data)})
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    doc = docx(f"<w:document {ns}><w:body><w:p><w:r><w:t>Salom, </w:t></w:r><w:r><w:t>dunyo!</w:t></w:r></w:p>"
               "<w:p><w:r><w:t>Ikkinchi qator</w:t></w:r></w:p></w:body></w:document>")
    assert send("matn.docx", doc).json() == {"text": "Salom, dunyo!\nIkkinchi qator", "cut": False}
    assert send("matn.txt", "Салом, дунё!".encode("cp1251")).json()["text"] == "Салом, дунё!"
    assert send("m.txt", "O\u02bbzbek".encode("utf-16")).json()["text"] == "O\u02bbzbek"
    srt = "1\n00:00:00,000 --> 00:00:02,000\nBirinchi gap\n\n2\n00:00:02,000 --> 00:00:04,000\nIkkinchi gap\n"
    assert send("s.srt", srt.encode()).json()["text"] == "Birinchi gap\nIkkinchi gap"
    for name, data in (("a.pdf", b"%PDF-1.4 ..."), ("a.docx", b"PK\x03\x04buzuq"), ("a.txt", bytes(range(256)) * 9), ("b.txt", b"  "),
                       ("bomba.docx", docx("<a>" + "x" * (21 * 1024 * 1024) + "</a>")),
                       ("dtd.docx", docx('<!DOCTYPE a [<!ENTITY x "xxxx">]><a>&x;</a>'))):
        r = send(name, data)
        assert r.status_code == 400 and r.json()["detail"], name


def test_word_text_box_is_read_once(client):
    """Word yozuv maydonini faylga ikki nusxada yozadi va u boshqa xatboshi ichida turadi."""
    box = "<w:txbxContent><w:p><w:r><w:t>Katta chegirma!</w:t></w:r></w:p></w:txbxContent>"
    doc = docx('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
               'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" xmlns:x="x"><w:body>'
               "<w:p><w:r><w:t>Do'konga keling.</w:t></w:r></w:p><w:p><w:r><mc:AlternateContent>"
               f'<mc:Choice Requires="wps"><x:a>{box}</x:a></mc:Choice><mc:Fallback><x:b>{box}</x:b></mc:Fallback>'
               "</mc:AlternateContent></w:r><w:r><w:t>Manzil: Chilonzor.</w:t></w:r></w:p></w:body></w:document>")
    r = client.post("/api/document", files={"file": ("reklama.docx", doc)}).json()
    assert sorted(r["text"].split("\n")) == ["Do'konga keling.", "Katta chegirma!", "Manzil: Chilonzor."]


def test_subtitle_file_with_blank_lines_is_fast(client):
    srt = "1\n00:00:00,000 --> 00:00:02,000\nBirinchi gap\n" + "\n" * 200_000 + "2\n00:00:02,000 --> 00:00:04,000\n\nIkkinchi gap\n"
    began = time.time()
    r = client.post("/api/document", files={"file": ("s.srt", srt.encode())}).json()
    assert r["text"] == "Birinchi gap\nIkkinchi gap" and time.time() - began < 3


def test_voices_have_descriptions(client):
    data = client.get("/api/voices?engine=gemini").json()
    assert data["default"] == "Kore" and len(data["voices"]) == 40
    assert all({"id", "name", "note", "tone", "group", "tags", "preview"} <= set(v) for v in data["voices"])


def test_silence_from_google_does_not_break(client, google, monkeypatch):
    async def silent(body, wait=90, fast=False):
        google.bodies.append(body)
        return np.zeros(24000, np.int16), "m"
    monkeypatch.setattr(gemini, "request_audio", silent)
    j = wait(client, start(client, "Salom dunyo.").json()["id"])
    assert j["state"] in ("done", "error")
    if j["state"] == "done":
        assert j["result"]["notes"] and j["result"]["lines"][0]["warn"]


def test_every_sample_can_be_heard(client):
    """Tinglash tugmasi bor joyda tayyor audio ham bor: 40 ovoz, 19 ohang, 10 tovush, 8 misol, bosh sahifadagi namuna."""
    page = (studio.STATIC / "studio.js").read_text(encoding="utf-8").split("const LOCAL_STARTS")
    google, local = (re.findall(r'^  \{ key: "(\w+)"', part, re.M) for part in page)
    status = client.get("/api/status").json()
    assert len(google) == len(local) == 8 and set(google) | set(local) == set(studio.EXAMPLES)
    assert set(google) <= set(status["examples"])
    voices = [v["preview"] for v in client.get("/api/voices?engine=gemini").json()["voices"]]
    tones, sounds = ([x["preview"] for x in status["emotions"][k]] for k in ("emotions", "events"))
    assert [len(x) for x in (voices, tones, sounds)] == [40, 19, 10]
    for url in [*status["examples"].values(), *voices, *tones, *sounds, "/static/namuna/namuna.mp3"]:
        assert url, "namunasi yo'q"
        r = client.get(url)
        assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg" and len(r.content) > 5000, url
    demo = client.get("/static/namuna/namuna.json").json()
    assert demo["lines"] and demo["captions"] and len(demo["peaks"]) == 640 and demo["duration"] > 3
