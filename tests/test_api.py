"""HTTP API: himoya, studiya, agent chati, kampaniya importi/eksporti, Twilio vebxuklari va oqimi."""
import base64
import hashlib
import hmac
import io
import json

import numpy as np
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import app.main as main
from app.audio import encode_wav, ulaw_encode
from app.config import settings
from app.studio import TTSRequest
from app.tts import DEFAULT_ENGINE, ENGINES
from app.tts.base import AudioChunk, TTSEngine, Voice
from conftest import FakeBrain, FakeSTT, tone


@pytest.fixture
def client():
    with TestClient(main.app) as c:
        yield c


@pytest.fixture
def claude_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sinov")


@pytest.fixture
def auth(monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", "maxfiy-parol")
    token = base64.b64encode(b"admin:maxfiy-parol").decode()
    return {"Authorization": f"Basic {token}"}


# ---------------------------------------------------------------- himoya
def test_open_mode_blocks_dangerous_actions(client):
    assert client.get("/api/status").status_code == 200
    assert client.post("/api/calls/test", json={"phone": "901234567"}).status_code == 403
    r = client.post("/api/voices/clone", data={"name": "x", "consent_by": "men", "consent": "true"},
                    files={"files": ("a.mp3", b"123")})
    assert r.status_code == 403


def test_password_and_api_key(client, auth, monkeypatch):
    r = client.get("/api/status")
    assert r.status_code == 401 and "Basic" in r.headers["www-authenticate"]
    assert client.get("/", headers=auth).status_code == 200
    bad = {"Authorization": "Basic " + base64.b64encode(b"admin:xato").decode()}
    assert client.get("/api/status", headers=bad).status_code == 401
    monkeypatch.setattr(settings, "API_KEY", "kalit-123")
    assert client.get("/api/status", headers={"X-API-Key": "kalit-123"}).status_code == 200
    assert client.get("/api/status", headers={"Authorization": "Bearer kalit-123"}).status_code == 200
    assert client.get("/api/status", headers={"X-API-Key": "boshqa"}).status_code == 401


def test_widget_disabled_by_default(client):
    assert client.get("/widget").status_code == 404
    assert client.post("/api/widget/chat", json={"message": "salom"}).status_code == 404


# ---------------------------------------------------------------- studiya
class BeepEngine(TTSEngine):
    name = "beep"
    label = "Beep"
    emotion_support = "full"

    async def voices(self):
        return [Voice("v1", "Bir", "ayol"), Voice("v2", "Ikki", "erkak")]

    async def synth_segment(self, seg, voice, opts):
        return AudioChunk(encode_wav(tone(0.25, rate=24000), 24000), "wav")


@pytest.fixture
def beep(monkeypatch):
    monkeypatch.setitem(ENGINES, "beep", BeepEngine())


def test_tts_endpoints(client, beep):
    r = client.post("/api/tts", json={"text": "[xursand] Salom 2026-yil!", "engine": "beep"})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg" and len(r.content) > 1000
    r = client.post("/api/tts/full", json={"text": "Salom!\nYana bir gap.", "engine": "beep", "style": "reklama",
                                           "include_base64": False})
    data = r.json()
    assert r.status_code == 200 and "audio_base64" not in data and data["duration"] > 0.4
    assert client.get(data["audio_url"]).status_code == 200
    assert client.get(data["srt_url"]).text.startswith("1\n")
    assert client.get("/api/renders/../../etc/passwd").status_code == 404
    v1 = client.post("/api/tts/full", json={"text": "Salom", "engine": "beep", "rate": "+10%"}).json()
    assert base64.b64decode(v1["audio_base64"])[:3] in (b"ID3", b"\xff\xfb", b"\xff\xf3")


# Boshqa dasturlar ko'pincha tizimni yozmaydi: {"text": ..., "voice": "Kore"}. Ularga jimgina boshqa odamning ovozi chiqmasin
@pytest.mark.parametrize("body, engine", [
    ({"voice": "Kore"}, "gemini"), ({"voice": "@bobo"}, "gemini"), ({"voice": "m1"}, "gapiring"), ({"voice": "saida"}, "gapiring"),
    ({"voice": "f1-yogon"}, "gapiring"), ({"speakers": {"Ali": "Puck", "Vali": "Charon"}}, "gemini"),
    ({"voice": "m1", "engine": "gemini"}, "gemini"), ({"voice": "yo'q ovoz"}, DEFAULT_ENGINE), ({}, DEFAULT_ENGINE)])
def test_voice_tells_the_engine(body, engine):
    assert TTSRequest(text="Salom", **body).engine == engine


def test_script_without_engine_gets_the_voice_it_asked_for(client, monkeypatch):
    heard = []

    class Named(BeepEngine):
        def owns(self, voice):
            return voice in ("v1", "v2")

        async def synth_segment(self, seg, voice, opts):
            heard.append(voice)
            return await super().synth_segment(seg, voice, opts)

    monkeypatch.setitem(ENGINES, "beep", Named())
    assert client.post("/api/tts", json={"text": "Salom", "voice": "v2"}).status_code == 200 and heard == ["v2"]
    r = client.post("/api/tts", json={"text": "Salom", "voice": "Kore"})             # kalit yo'q: F1 emas, aniq javob
    assert r.status_code >= 400 and "kalit" in r.json()["detail"] and heard == ["v2"]


def test_all_voices_are_listed_when_no_engine_is_named(client, beep, monkeypatch):
    monkeypatch.setattr(ENGINES["gemini"], "available", lambda: True)
    got = client.get("/api/voices").json()
    whose = {v["id"]: v["engine"] for v in got["voices"]}
    assert (whose["Kore"], whose["@bobo"], whose["v1"]) == ("gemini", "gemini", "beep") and got["engine"]["name"] == DEFAULT_ENGINE
    assert {v["engine"] for v in client.get("/api/voices?engine=gemini").json()["voices"]} == {"gemini"}
    monkeypatch.setattr(ENGINES["gemini"], "available", lambda: False)
    assert "Kore" not in {v["id"] for v in client.get("/api/voices").json()["voices"]} or DEFAULT_ENGINE == "gemini"


def test_music_upload_and_mix(client, beep):
    r = client.post("/api/music", files={"file": ("fon.wav", encode_wav(tone(2, rate=24000, freq=220), 24000))})
    mid = r.json()["music_id"]
    r = client.post("/api/tts/full", json={"text": "Reklama matni", "engine": "beep", "music_id": mid,
                                           "music_volume": 0.3, "include_base64": False})
    assert r.status_code == 200
    assert client.post("/api/tts/full", json={"text": "x", "engine": "beep", "music_id": "../x"}).status_code == 400


def test_voices_include_registered_custom_voice(client, auth):
    assert client.post("/api/voices/custom", data={"engine": "aisha", "voice_id": "x", "name": "x"}).status_code == 401
    client.headers.update(auth)
    r = client.post("/api/voices/custom", data={"engine": "aisha", "voice_id": "abc-123", "name": "Mening ovozim",
                                               "consent_by": "Men o'zim", "consent": "true"})
    assert r.status_code == 200
    voices = client.get("/api/voices?engine=aisha").json()["voices"]
    assert voices[0]["id"] == "abc-123" and voices[0]["cloned"]
    no_consent = client.post("/api/voices/custom", data={"engine": "aisha", "voice_id": "zzz", "name": "x",
                                                         "consent_by": "", "consent": "false"})
    assert no_consent.status_code == 400


# ---------------------------------------------------------------- agent chati
def test_agent_chat_with_fake_brain(client, monkeypatch, beep, claude_key):
    brains = []

    class Brain(FakeBrain):
        def __init__(self, system, tools, ctx, **kw):
            super().__init__([(["[mehribon] Assalomu alaykum!", "Qanday yordam bera olaman?"], None),
                              (["Xayr!"], lambda c: setattr(c, "ended", True))])
            self.system, self.ctx = system, ctx
            brains.append(self)
    monkeypatch.setattr(main, "AgentBrain", Brain)
    r = client.post("/api/agent/chat", json={"message": "__start__", "scenario": "qarz", "channel": "phone",
                                             "name": "Aziz", "vars": {"summa": "1 000 000"}, "speak": True,
                                             "engine": "beep", "voice": "v1"}).json()
    assert r["reply"] == "Assalomu alaykum! Qanday yordam bera olaman?" and r["audio_url"].startswith("/api/renders/")
    assert brains[0].heard[0].startswith("[Qoʻngʻiroq ulandi")
    assert "summa: 1 000 000" in brains[0].system and "outbound" in brains[0].system
    r2 = client.post("/api/agent/chat", json={"message": "Rahmat", "session_id": r["session_id"]}).json()
    assert r2["ended"] and r2["session_id"] == r["session_id"]
    r3 = client.post("/api/agent/chat", json={"message": "Yana", "session_id": r["session_id"]}).json()
    assert r3["reply"] == "" and r3["ended"]


def test_widget_chat_rate_limit(client, monkeypatch, claude_key):
    monkeypatch.setattr(settings, "WIDGET_ENABLED", True)

    class Brain(FakeBrain):
        def __init__(self, system, tools, ctx, **kw):
            super().__init__([])
            self.ctx = ctx
    monkeypatch.setattr(main, "AgentBrain", Brain)
    monkeypatch.setattr(main, "widget_limiter", main.RateLimiter(3))
    assert client.get("/widget").status_code == 200
    codes = [client.post("/api/widget/chat", json={"message": "salom"}).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]


def test_widget_limit_ignores_spoofed_forwarded_for(client, monkeypatch, claude_key):
    monkeypatch.setattr(settings, "WIDGET_ENABLED", True)

    class Brain(FakeBrain):
        def __init__(self, system, tools, ctx, **kw):
            super().__init__([])
            self.ctx = ctx
    monkeypatch.setattr(main, "AgentBrain", Brain)
    monkeypatch.setattr(main, "widget_limiter", main.RateLimiter(2))
    codes = [client.post("/api/widget/chat", json={"message": "salom"},
                         headers={"X-Forwarded-For": f"10.0.0.{i}"}).status_code for i in range(3)]
    assert codes == [200, 200, 429]


def test_widget_global_hourly_cap(client, monkeypatch, claude_key):
    monkeypatch.setattr(settings, "WIDGET_ENABLED", True)

    class Brain(FakeBrain):
        def __init__(self, system, tools, ctx, **kw):
            super().__init__([])
            self.ctx = ctx
    monkeypatch.setattr(main, "AgentBrain", Brain)
    monkeypatch.setattr(main, "widget_limiter", main.RateLimiter(100))
    monkeypatch.setattr(main, "widget_global_limiter", main.RateLimiter(2, window=3600, message="band"))
    codes = [client.post("/api/widget/chat", json={"message": "salom"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


# ---------------------------------------------------------------- kampaniyalar
PRIVATE = ["/api/campaigns", "/api/campaigns/1", "/api/campaigns/1/export.csv", "/api/calls", "/api/calls/x",
           "/api/appointments", "/api/promises", "/api/optouts", "/docs", "/openapi.json"]


def test_personal_data_is_closed_without_password(client):
    """Parol o'rnatilmagan ochiq saytda mijozlar ro'yxati, telefonlar va qarzlar hech kimga ko'rinmaydi."""
    for path in PRIVATE:
        assert client.get(path).status_code == 403, path
    csv_file = {"file": ("a.csv", b"telefon\n901234567\n")}
    assert client.post("/api/campaigns", data={"name": "X", "scenario": "qarz"}, files=csv_file).status_code == 403
    assert client.post("/api/optouts", json={"phone": "901234567"}).status_code == 403
    assert client.delete("/api/optouts/901234567").status_code == 403


def test_icon_at_the_usual_addresses(client):
    """iPhone belgini sahifadan emas, shu manzillardan so'raydi: 404 bo'lsa, o'rniga harf chiqadi."""
    for path in ("/apple-touch-icon.png", "/apple-touch-icon-precomposed.png", "/favicon.ico"):
        r = client.get(path)
        assert r.status_code == 200 and r.headers["content-type"] == "image/png" and r.content[:4] == b"\x89PNG", path


def test_every_private_route_needs_login(client, auth):
    """Yangi qo'shilgan yo'l himoyasiz qolib ketmasin: ochiq yo'llar ro'yxati aniq yozilgan."""
    from fastapi.routing import APIRoute
    from app.main import admin, admin_strict, local_only
    open_paths = {"/widget", "/widget.js", "/healthz", "/api/renders/{name}", "/api/audio/{pub}/{name}", "/api/widget/config",
                  "/api/widget/chat", "/api/widget/voice", "/apple-touch-icon.png", "/apple-touch-icon-precomposed.png", "/favicon.ico", "/sw.js"}
    routes = [r for one in main.app.routes for r in getattr(getattr(one, "original_router", None), "routes", [one])]
    assert {"/api/jobs", "/api/history", "/api/campaigns"} <= {getattr(r, "path", "") for r in routes}
    for route in routes:                           # /twilio/... yo'llari Twilio imzosi bilan tekshiriladi
        if isinstance(route, APIRoute) and route.path not in open_paths and not route.path.startswith("/twilio/"):
            guards = {d.call for d in route.dependant.dependencies}
            assert guards & {admin, admin_strict, local_only}, route.path
            if route.path.startswith(("/api/campaigns", "/api/calls", "/api/appointments", "/api/promises", "/api/optouts")):
                assert admin_strict in guards, route.path


def test_campaign_csv_import_and_export(client, auth):
    client.headers.update(auth)
    csv_text = ("telefon;ism;summa;muddat\n"
                "+998 90 123 45 67;Aziz;1 200 000;2026-12-20\n"
                "901234567;Takror;1;x\n"
                "12345;Xato;1;x\n"
                "93 111 22 33;Dilnoza;500 000;2026-12-25\n")
    r = client.post("/api/campaigns", data={"name": "Dekabr qarzlari", "scenario": "qarz", "instructions": "Muloyim"},
                    files={"file": ("ro'yxat.csv", csv_text.encode("cp1251"))})
    data = r.json()
    assert r.status_code == 200 and data["added"] == 2 and data["skipped_count"] == 2
    cid = data["campaign_id"]
    camp = client.get(f"/api/campaigns/{cid}").json()
    phones = sorted(c["phone"] for c in camp["calls"])
    assert phones == ["+998901234567", "+998931112233"]
    assert {c["vars"]["summa"] for c in camp["calls"]} == {"1 200 000", "500 000"}
    export = client.get(f"/api/campaigns/{cid}/export.csv")
    assert export.status_code == 200 and export.text.startswith("﻿telefon,ism,summa,muddat,holat")


def test_campaign_xlsx_import(client, auth):
    client.headers.update(auth)
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Telefon", "Ism", "Voqea", "Vaqt"])
    ws.append([998901234567, "Aziz", "Stomatolog qabuli", "2026-12-20 14:30"])
    buf = io.BytesIO()
    wb.save(buf)
    r = client.post("/api/campaigns", data={"name": "Eslatma", "scenario": "eslatma"},
                    files={"file": ("list.xlsx", buf.getvalue())})
    assert r.json()["added"] == 1
    calls = client.get(f"/api/campaigns/{r.json()['campaign_id']}").json()["calls"]
    assert calls[0]["phone"] == "+998901234567" and calls[0]["vars"]["Voqea"] == "Stomatolog qabuli"


def _upload(client, name, data):
    return client.post("/api/campaigns", data={"name": "X", "scenario": "zapis"}, files={"file": (name, data)})


def test_broken_tables_are_explained_and_leave_nothing(client, auth):
    """Buzilgan fayl 500 xato bermaydi va bo'sh kampaniya qoldirmaydi."""
    import zipfile
    client.headers.update(auth)
    before = len(client.get("/api/campaigns").json()["campaigns"])
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("salom.txt", "bu excel emas")
    cases = {"buzilgan.xlsx": b"PK\x03\x04 buzilgan", "rasm.xlsx": b"\x89PNG\r\n\x1a\n" + b"\0" * 200, "arxiv.xlsx": buf.getvalue(),
             "eski.xls": b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 100, "rasm.csv": b"\x89PNG\0\0\0" * 50, "bosh.csv": b"",
             "telefonsiz.csv": b"ism;summa\nAziz;100\n", "raqamsiz.csv": b"telefon;ism\n12;Aziz\n;Vali\n"}
    for name, data in cases.items():
        r = _upload(client, name, data)
        assert r.status_code == 400 and len(r.json()["detail"]) > 20, (name, r.status_code, r.text[:200])
    assert "ism, summa" in _upload(client, "a.csv", cases["telefonsiz.csv"]).json()["detail"]
    assert len(client.get("/api/campaigns").json()["campaigns"]) == before


def test_export_does_not_run_formulas(client, auth):
    """Mijoz ismi "=HYPERLINK(...)" bo'lsa, Excel uni ishga tushirmasligi kerak; telefon raqami esa o'zgarmaydi."""
    client.headers.update(auth)
    data = 'telefon;ism;izoh;qoldiq\n901234567;"=HYPERLINK(""http://yomon"";""bos"")";@SUM(A1);-1 500\n'.encode()
    cid = _upload(client, "a.csv", data).json()["campaign_id"]
    text = client.get(f"/api/campaigns/{cid}/export.csv").text
    assert "\"'=HYPERLINK" in text and "'@SUM(A1)" in text and "+998901234567," in text and ",-1 500," in text


def test_start_requires_telephony(client, auth):
    r = client.post("/api/campaigns", headers=auth, data={"name": "X", "scenario": "zapis"},
                    files={"file": ("a.csv", b"phone\n901234567\n")})
    cid = r.json()["campaign_id"]
    r = client.post(f"/api/campaigns/{cid}/start", headers=auth)
    assert r.status_code == 400 and "Telefoniya" in r.json()["detail"]


def test_optouts_api(client, auth):
    client.headers.update(auth)
    assert client.post("/api/optouts", json={"phone": "90 123 45 67"}).json()["phone"] == "+998901234567"
    assert client.get("/api/optouts").json()["optouts"][0]["phone"] == "+998901234567"
    client.delete("/api/optouts/+998901234567")
    assert client.get("/api/optouts").json()["optouts"] == []


# ---------------------------------------------------------------- Twilio
def sign(url, params, token):
    data = url + "".join(k + params[k] for k in sorted(params))
    return base64.b64encode(hmac.new(token.encode(), data.encode(), hashlib.sha1).digest()).decode()


@pytest.fixture
def twilio_env(monkeypatch):
    monkeypatch.setattr(settings, "PUBLIC_URL", "https://ovoz.example.uz")
    monkeypatch.setattr(settings, "TWILIO_AUTH_TOKEN", "tw-secret")


def test_twilio_voice_webhook(client, twilio_env):
    call = main.db().create_call("zapis", "901234567", status="calling")
    url = f"https://ovoz.example.uz/twilio/voice?call_id={call['id']}"
    params = {"CallSid": "CA1", "AnsweredBy": "human"}
    assert client.post(f"/twilio/voice?call_id={call['id']}", data=params).status_code == 403
    r = client.post(f"/twilio/voice?call_id={call['id']}", data=params,
                    headers={"X-Twilio-Signature": sign(url, params, "tw-secret")})
    assert r.status_code == 200 and "<Stream" in r.text and call["token"] in r.text
    assert main.db().call(call["id"])["status"] == "in_progress"


def test_twilio_voicemail_is_retried(client, twilio_env):
    call = main.db().create_call("zapis", "901234567", status="calling")
    main.db().update_call(call["id"], attempts=1)
    url = f"https://ovoz.example.uz/twilio/voice?call_id={call['id']}"
    params = {"CallSid": "CA2", "AnsweredBy": "machine_end_beep"}
    r = client.post(f"/twilio/voice?call_id={call['id']}", data=params,
                    headers={"X-Twilio-Signature": sign(url, params, "tw-secret")})
    assert "<Hangup/>" in r.text
    row = main.db().call(call["id"])
    assert row["status"] == "retry" and row["outcome"] == "voicemail"


def test_twilio_status_no_answer(client, twilio_env):
    call = main.db().create_call("zapis", "901234567", status="calling")
    main.db().update_call(call["id"], attempts=1)
    url = f"https://ovoz.example.uz/twilio/status?call_id={call['id']}"
    params = {"CallSid": "CA3", "CallStatus": "busy"}
    client.post(f"/twilio/status?call_id={call['id']}", data=params,
                headers={"X-Twilio-Signature": sign(url, params, "tw-secret")})
    row = main.db().call(call["id"])
    assert row["status"] == "retry" and row["outcome"] == "busy"


def test_twilio_is_closed_until_it_is_connected(client):
    """Telefon ulanmagan saytda bu yo'llar yo'q: begona odam bazani va xotirani to'ldira olmaydi."""
    before = main.db().one("select count(*) as n from calls")["n"]
    for path in ("/twilio/inbound", "/twilio/voice?call_id=x", "/twilio/status?call_id=x"):
        assert client.post(path, data={"From": "9" * 5000}).status_code == 404
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/twilio/stream"):
            pass
    assert main.db().one("select count(*) as n from calls")["n"] == before


def test_twilio_media_stream_end_to_end(client, twilio_env, monkeypatch):
    """Twilio WebSocket: start -> agent salomlashadi (audio qaytadi) -> mijoz gapiradi -> agent yakunlaydi."""
    spoken = []

    async def fake_speak(text, engine, voice, rate=8000, speed=1.0):
        spoken.append(text)
        return np.zeros(1600, np.int16)
    from app.agent import session as session_mod
    monkeypatch.setattr(session_mod, "speak_pcm", fake_speak)
    monkeypatch.setattr(main, "get_stt", lambda: FakeSTT(["Ha, ertaga kelaman"]))
    hung = []

    async def fake_update(sid, **fields):
        hung.append((sid, fields))
        return True
    monkeypatch.setattr(main.twilio, "update_call", fake_update)

    original = main.CallSession

    def session_factory(transport, database, call, stt, **kw):
        def finish(ctx):
            ctx.ended, ctx.outcome, ctx.summary = True, "confirmed", "Keladi"
        brain = FakeBrain([(["Assalomu alaykum! Ertangi qabulni eslatmoqchiman."], None), (["Rahmat, xayr!"], finish)])
        return original(transport, database, call, stt, brain=brain, **kw)
    monkeypatch.setattr(main, "CallSession", session_factory)

    call = main.db().create_call("eslatma", "901234567", "Aziz", status="calling")
    with client.websocket_connect("/twilio/stream") as ws:
        ws.send_text(json.dumps({"event": "connected"}))
        ws.send_text(json.dumps({"event": "start", "streamSid": "MZ1",
                                 "start": {"streamSid": "MZ1", "callSid": "CA9",
                                           "customParameters": {"call_id": call["id"], "token": call["token"]}}}))
        first = json.loads(ws.receive_text())
        assert first["event"] == "media" and first["streamSid"] == "MZ1"
        mark = json.loads(ws.receive_text())
        assert mark["event"] == "mark"
        ws.send_text(json.dumps({"event": "mark", "mark": {"name": mark["mark"]["name"]}}))
        pcm = np.concatenate([np.zeros(1600, np.int16), tone(0.8), np.zeros(8000, np.int16)])
        payload = ulaw_encode(pcm)
        for i in range(0, len(payload), 160):
            ws.send_text(json.dumps({"event": "media", "media": {"payload": base64.b64encode(payload[i:i + 160]).decode()}}))
        events = []
        for _ in range(20):
            msg = json.loads(ws.receive_text())
            events.append(msg["event"])
            if msg["event"] == "mark":
                ws.send_text(json.dumps({"event": "mark", "mark": {"name": msg["mark"]["name"]}}))
                if len([e for e in events if e == "mark"]) >= 1:
                    break
        import time
        for _ in range(50):
            if hung:
                break
            time.sleep(0.05)
        ws.send_text(json.dumps({"event": "stop"}))
    assert spoken == ["Assalomu alaykum! Ertangi qabulni eslatmoqchiman.", "Rahmat, xayr!"]
    assert hung and hung[0] == ("CA9", {"Status": "completed"})
    row = main.db().call(call["id"])
    assert row["status"] == "completed" and row["outcome"] == "confirmed"
    assert [t["role"] for t in row["transcript"]] == ["event", "agent", "user", "agent"]


def test_twilio_stream_rejects_bad_token(client, twilio_env):
    call = main.db().create_call("eslatma", "901234567", status="calling")
    with client.websocket_connect("/twilio/stream") as ws:
        ws.send_text(json.dumps({"event": "start", "start": {"streamSid": "MZ", "callSid": "CA",
                                                             "customParameters": {"call_id": call["id"], "token": "xato"}}}))
        with pytest.raises(Exception):
            ws.receive_text()


# ---------------------------------------------------------------- Asterisk HTTP
def test_asterisk_endpoints(client):
    from app.telephony import asterisk
    main.app.dependency_overrides[main.local_only] = lambda: None
    try:
        import uuid
        cid = str(uuid.uuid4())
        assert client.get(f"/asterisk/inbound?call_id={cid}&phone=901234567").text == "OK"
        assert main.db().call(cid)["direction"] == "inbound"
        asterisk.TRANSFERS[cid] = "+998901112233"
        assert client.get(f"/asterisk/next?call_id={cid}").text == "+998901112233"
        assert client.get(f"/asterisk/next?call_id={cid}").text == ""
    finally:
        main.app.dependency_overrides.clear()
    assert client.get("/asterisk/next?call_id=x").status_code == 403


def test_gemini_key_rotation(monkeypatch):
    """Birinchi kalit limiti tugasa (429), keyingisiga o'tadi, qolgan so'rovlar bo'sh kalitlarga teng taqsimlanadi."""
    import asyncio
    from app.tts import gemini

    used = []

    class Resp:
        def __init__(self, status): self.status = status
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def json(self, content_type=None): return {"ok": self.status}

    class Sess:
        def post(self, url, json=None, headers=None, timeout=None):
            used.append(headers["x-goog-api-key"])
            return Resp(429 if headers["x-goog-api-key"] == "k1" else 200)

    async def fake_http(): return Sess()

    monkeypatch.setattr(gemini, "http", fake_http)
    monkeypatch.setattr(gemini.settings, "GEMINI_API_KEY", "k1, k2,k3")
    monkeypatch.setattr(gemini, "_key_index", {})
    monkeypatch.setattr(gemini, "_rest", {})
    assert gemini.gemini_keys() == ["k1", "k2", "k3"]
    for _ in range(4):
        assert asyncio.run(gemini.gemini_post("u", {}))[0] == 200
    assert used == ["k1", "k2", "k3", "k2", "k3"]


def test_gemini_phone_line_retries_cut_audio(monkeypatch):
    """Telefon yo'li: uzilib qolgan (matnga nisbatan juda qisqa) audio bir marta qayta so'raladi; personaj toni saqlanadi."""
    import asyncio
    import numpy as np
    from app.emotions import Segment
    from app.tts import gemini
    from app.tts.base import SynthOptions

    lengths, bodies = iter([1, 20, 4]), []

    async def fake(body, wait=90, fast=False):
        bodies.append(body)
        assert fast                                     # qo'ng'iroqda tez model
        return np.zeros(int(24000 * next(lengths)), np.int16), "m"

    monkeypatch.setattr(gemini, "request_audio", fake)
    eng = gemini.GeminiEngine()
    out = asyncio.run(eng.synth_line([Segment("text", "so\u02bbz " * 70, "pichirlab")], "Kore", SynthOptions()))
    assert len(bodies) == 2 and len(out[0].data) == 20 * 48000 and out[0].pitch == 0
    out = asyncio.run(eng.synth_line([Segment("text", "Salom bolalar, qalaysizlar", None)], "@bobo", SynthOptions()))
    speech = bodies[2]["generationConfig"]["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"]
    assert speech == "Enceladus" and "speechMetadata" not in bodies[2]["contents"][0]["parts"][0]      # yoshi Google'ga aytilmaydi
    assert len(out[0].data) > 4.3 * 48000                                                         # sekinroq: bobo shoshilmaydi


def test_voice_fx_keeps_duration():
    """Ton o'zgarganda davomiylik saqlanadi, balandlik esa o'zgaradi."""
    import asyncio
    import numpy as np
    from app.audio import voice_fx

    rate = 24000
    t = np.arange(rate * 2) / rate
    pcm = (np.sin(2 * np.pi * 200 * t) * 12000).astype(np.int16)

    def peak_hz(x):
        spec = np.abs(np.fft.rfft(x.astype(np.float64)))
        return np.argmax(spec) * rate / len(x)

    up = asyncio.run(voice_fx(pcm, rate, 4))
    down = asyncio.run(voice_fx(pcm, rate, -3))
    assert abs(len(up) - len(pcm)) < rate * 0.1 and abs(len(down) - len(pcm)) < rate * 0.1
    assert 240 < peak_hz(up) < 265 and 160 < peak_hz(down) < 176
    assert asyncio.run(voice_fx(pcm, rate, 0)) is pcm
