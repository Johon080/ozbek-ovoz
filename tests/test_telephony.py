"""Dialer (vaqt oynasi, cheklovlar, qayta urinish), jonli sessiya, Twilio va Asterisk AudioSocket protokoli."""
import asyncio
import base64
import json
import uuid
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from app.agent import session as session_mod
from app.agent.session import NO_ANSWER_GOODBYE, CallSession
from app.audio import ulaw_encode
from app.config import settings
from app.telephony import asterisk, scheduler, twilio
from app.telephony.scheduler import Dialer, in_call_window, next_window_start, schedule_retry
from conftest import FakeBrain, FakeSTT, tone

TZ = settings.tz


def local(*args):
    return datetime(*args, tzinfo=TZ)


# ---------------------------------------------------------------- vaqt oynasi va dialer
def test_call_window():
    assert in_call_window(local(2026, 12, 14, 10, 0))        # dushanba
    assert not in_call_window(local(2026, 12, 14, 8, 59))
    assert not in_call_window(local(2026, 12, 14, 20, 0))
    assert not in_call_window(local(2026, 12, 20, 12, 0))    # yakshanba
    assert next_window_start(local(2026, 12, 19, 21, 30)) == local(2026, 12, 21, 9, 0)


def make_due(db):
    """Testdagi soxta vaqt haqiqiy soatdan oldin bo'lishi mumkin: barcha qo'ng'iroqlarni 'vaqti kelgan' qilamiz."""
    db.x("UPDATE calls SET next_attempt_at='2026-01-01T00:00:00+00:00' WHERE status IN ('pending','retry')")


@pytest.fixture
def dialer_env(db, monkeypatch):
    placed = []

    async def fake_place(phone, call_id):
        placed.append(phone)
        return "prov-" + call_id[:6]
    monkeypatch.setattr(scheduler, "place_call", fake_place)
    monkeypatch.setattr(scheduler, "telephony_configured", lambda: True)
    monkeypatch.setattr(settings, "MAX_CONCURRENT_CALLS", 2)
    return Dialer(db), placed


def test_dialer_respects_concurrency_window_and_campaign_status(db, dialer_env):
    dialer, placed = dialer_env
    cid = db.create_campaign("Test", "qarz")
    for i in range(4):
        db.create_call("qarz", f"90100000{i}", f"Mijoz {i}", campaign_id=cid)
    make_due(db)
    now = local(2026, 12, 14, 10, 0).astimezone(timezone.utc)
    assert asyncio.run(dialer.tick(now)) == []                # kampaniya to'xtatilgan
    db.set_campaign_status(cid, "running")
    night = local(2026, 12, 14, 22, 0).astimezone(timezone.utc)
    assert asyncio.run(dialer.tick(night)) == []              # tunda qo'ng'iroq yo'q
    started = asyncio.run(dialer.tick(now))
    assert len(started) == 2 and len(placed) == 2              # bir vaqtda 2 tadan ko'p emas
    rows = {r["id"]: r for r in db.calls()}
    assert all(rows[c]["status"] == "calling" and rows[c]["attempts"] == 1 for c in started)
    assert asyncio.run(dialer.tick(now)) == []
    dialer.finished(started[0])
    assert len(asyncio.run(dialer.tick(now))) == 1


def test_dialer_skips_opted_out(db, dialer_env):
    dialer, placed = dialer_env
    db.create_call("eslatma", "901234567", "A")
    make_due(db)
    db.x("UPDATE calls SET status='pending'")
    db.add_optout("+998901234567", "so'radi")
    db.x("UPDATE calls SET status='pending'")   # ro'yxatga keyin qo'shilgan raqam: dialer o'zi tekshiradi
    now = local(2026, 12, 14, 10, 0).astimezone(timezone.utc)
    assert asyncio.run(dialer.tick(now)) == [] and placed == []
    assert db.calls()[0]["status"] != "calling"


def test_retry_and_daily_limit(db, dialer_env, monkeypatch):
    dialer, placed = dialer_env
    monkeypatch.setattr(settings, "MAX_ATTEMPTS_PER_DAY", 1)
    call = db.create_call("eslatma", "901234567", "A")
    make_due(db)
    now = local(2026, 12, 14, 10, 0).astimezone(timezone.utc)
    assert len(asyncio.run(dialer.tick(now))) == 1
    call = db.call(call["id"])
    schedule_retry(db, call, "no_answer", now)
    call = db.call(call["id"])
    assert call["status"] == "retry" and call["next_attempt_at"] == (now + timedelta(minutes=120)).isoformat()
    dialer.finished(call["id"])
    later = now + timedelta(minutes=121)
    assert asyncio.run(dialer.tick(later)) == []               # bugungi limit tugadi -> ertaga
    call = db.call(call["id"])
    assert call["next_attempt_at"] == local(2026, 12, 15, 9, 0).astimezone(timezone.utc).isoformat()


def test_schedule_retry_gives_up(db):
    call = db.create_call("qarz", "901234567")
    db.update_call(call["id"], attempts=settings.MAX_ATTEMPTS)
    schedule_retry(db, db.call(call["id"]), "busy")
    assert db.call(call["id"])["status"] == "failed"
    call2 = db.create_call("qarz", "901234568")
    schedule_retry(db, db.call(call2["id"]), "promise_to_pay")
    assert db.call(call2["id"])["status"] == "completed"


def test_expire_stuck_calls(db, dialer_env):
    dialer, _ = dialer_env
    call = db.create_call("zapis", "901234567")
    db.update_call(call["id"], status="calling", attempts=1, last_attempt_at="2026-12-14T05:00:00+00:00")
    dialer.active.add(call["id"])
    dialer._expire_stuck(datetime(2026, 12, 14, 5, 5, tzinfo=timezone.utc))
    row = db.call(call["id"])
    assert row["status"] == "retry" and row["outcome"] == "no_answer" and call["id"] not in dialer.active


# ---------------------------------------------------------------- jonli sessiya (soxta transport)
class FakeTransport:
    rate = 8000

    def __init__(self, can_transfer=False):
        self.can_transfer = can_transfer
        self.sent: list[int] = []
        self.cleared = 0
        self.hung_up = False
        self.transferred_to = None
        self.playing = False

    async def send_audio(self, pcm):
        self.sent.append(len(pcm))

    async def clear_audio(self):
        self.cleared += 1

    def is_playing(self):
        return self.playing

    async def hangup(self):
        self.hung_up = True

    async def transfer(self, phone):
        self.transferred_to = phone
        return True


@pytest.fixture
def fast_tts(monkeypatch):
    spoken = []

    async def fake_speak(text, engine, voice, rate=8000, speed=1.0):
        spoken.append(text)
        return np.zeros(800, np.int16)
    monkeypatch.setattr(session_mod, "speak_pcm", fake_speak)
    return spoken


def speech_then_silence(seconds=0.8):
    return np.concatenate([np.zeros(1600, np.int16), tone(seconds), np.zeros(8000, np.int16)])


def end_call(outcome, summary):
    def effect(ctx):
        ctx.ended, ctx.outcome, ctx.summary = True, outcome, summary
    return effect


def test_call_session_full_conversation(db, fast_tts):
    call = db.create_call("qarz", "901234567", "Aziz", {"summa": "500000"})
    brain = FakeBrain([
        (["[mehribon] Assalomu alaykum! Aziz aka bilan gaplashyapmanmi?"], None),
        (["Rahmat. Toʻlov sanasini yozib qoʻydim.", "Xayr, salomat boʻling!"], end_call("promise_to_pay", "20-dekabr")),
    ])
    transport = FakeTransport()
    s = CallSession(transport, db, call, FakeSTT(["Ha, menman. Yigirmanchi dekabrda toʻlayman."]), brain=brain)

    async def go():
        task = asyncio.create_task(s.run())
        await asyncio.sleep(0.05)
        pcm = speech_then_silence()
        for i in range(0, len(pcm), 160):
            s.on_audio(pcm[i:i + 160])
        await asyncio.wait_for(task, 10)
    asyncio.run(go())
    assert brain.heard[0].startswith("[Qoʻngʻiroq ulandi")
    assert brain.heard[1] == "Ha, menman. Yigirmanchi dekabrda toʻlayman."
    assert fast_tts == ["[mehribon] Assalomu alaykum! Aziz aka bilan gaplashyapmanmi?",
                        "Rahmat. Toʻlov sanasini yozib qoʻydim.", "Xayr, salomat boʻling!"]
    assert transport.hung_up and len(transport.sent) == 3
    row = db.call(call["id"])
    assert row["status"] == "completed" and row["outcome"] == "promise_to_pay"
    assert [t["role"] for t in row["transcript"]] == ["event", "agent", "user", "agent", "agent"]
    assert row["transcript"][1]["text"] == "Assalomu alaykum! Aziz aka bilan gaplashyapmanmi?"   # teglarsiz


def test_call_without_a_sound_is_not_reported_as_informed(db, monkeypatch):
    """Ovoz umuman chiqmagan qo'ng'iroq "xabar berildi" bo'lib yozilmaydi: mijoz hech narsa eshitmagan."""
    from app.tts import TTSError

    def talk(broken):
        async def speak(text, engine, voice, rate=8000, speed=1.0):
            if text in broken:
                raise TTSError("Bugungi limit tugadi.", "limit_day")
            return np.zeros(800, np.int16)
        monkeypatch.setattr(session_mod, "speak_pcm", speak)
        call = db.create_call("eslatma", "901234567", "Aziz")
        brain = FakeBrain([(["Assalomu alaykum!", "Ertaga soat uchda kutamiz."], end_call("informed", "Eslatildi"))])
        asyncio.run(asyncio.wait_for(CallSession(FakeTransport(), db, call, FakeSTT([]), brain=brain).run(), 10))
        row = db.call(call["id"])
        return row["outcome"], row["summary"]
    assert talk(["Assalomu alaykum!", "Ertaga soat uchda kutamiz."]) == ("other", "Texnik xato: ovoz chiqmadi | Eslatildi")
    assert talk(["Assalomu alaykum!"]) == ("informed", "Eslatildi")
    assert talk([]) == ("informed", "Eslatildi")


def test_barge_in_clears_audio_and_marks_interruption(db, fast_tts):
    call = db.create_call("zapis", "901234567")
    brain = FakeBrain([(["Salom, qaysi xizmat kerak?"], None), (["Tushundim."], end_call("other", "-"))])
    transport = FakeTransport()
    s = CallSession(transport, db, call, FakeSTT(["Kechirasiz, bir savol"]), brain=brain)

    async def go():
        task = asyncio.create_task(s.run())
        await asyncio.sleep(0.05)
        transport.playing = True                 # bot gapiryapti
        pcm = speech_then_silence()
        for i in range(0, len(pcm), 160):
            s.on_audio(pcm[i:i + 160])
            if i == 160 * 40:
                transport.playing = False
        await asyncio.wait_for(task, 10)
    asyncio.run(go())
    assert transport.cleared >= 1
    assert brain.heard[1].startswith("[Mijoz gapingizni boʻlib gapirdi.]")


def test_silence_timeout_ends_call(db, fast_tts, monkeypatch):
    monkeypatch.setattr(settings, "SILENCE_TIMEOUT_SECONDS", 0)
    call = db.create_call("eslatma", "901234567")
    brain = FakeBrain([(["Salom!"], None), (["Eshityapsizmi?"], None), (["Allo?"], None)])
    transport = FakeTransport()
    s = CallSession(transport, db, call, FakeSTT([]), brain=brain)
    asyncio.run(asyncio.wait_for(s.run(), 15))
    assert fast_tts[-1] == NO_ANSWER_GOODBYE and transport.hung_up
    assert db.call(call["id"])["outcome"] == "no_response"


def test_transfer_to_operator(db, fast_tts, monkeypatch):
    monkeypatch.setattr(settings, "OPERATOR_PHONE", "+998901112233")
    call = db.create_call("zapis", "901234567")

    def want_transfer(ctx):
        ctx.transfer_requested, ctx.outcome = True, "transferred"
    brain = FakeBrain([(["Iltimos, kuting, ulayman."], want_transfer)])
    transport = FakeTransport(can_transfer=True)
    s = CallSession(transport, db, call, FakeSTT([]), brain=brain)
    asyncio.run(asyncio.wait_for(s.run(), 10))
    assert transport.transferred_to == "+998901112233" and not transport.hung_up


def test_hangup_by_customer_stops_quickly(db, fast_tts):
    call = db.create_call("zapis", "901234567")
    brain = FakeBrain([(["Salom!"], None)])
    s = CallSession(FakeTransport(), db, call, FakeSTT([]), brain=brain)

    async def go():
        task = asyncio.create_task(s.run())
        await asyncio.sleep(0.1)
        s.close()
        await asyncio.wait_for(task, 3)
    asyncio.run(go())
    assert db.call(call["id"])["status"] == "completed"


# ---------------------------------------------------------------- Twilio yordamchilari
def test_twilio_signature(monkeypatch):
    monkeypatch.setattr(settings, "TWILIO_AUTH_TOKEN", "12345")
    url = "https://example.uz/twilio/voice?call_id=abc"
    params = {"CallSid": "CA1", "AnsweredBy": "human"}
    import base64 as b64
    import hashlib
    import hmac
    data = url + "AnsweredBy" + "human" + "CallSid" + "CA1"
    sig = b64.b64encode(hmac.new(b"12345", data.encode(), hashlib.sha1).digest()).decode()
    assert twilio.validate_signature(url, params, sig)
    assert not twilio.validate_signature(url, params, "wrong")


def test_twiml_escapes(monkeypatch):
    monkeypatch.setattr(settings, "PUBLIC_URL", "https://ovoz.example.uz")
    xml = twilio.stream_twiml("id&1", "tok\"2")
    import xml.etree.ElementTree as ET
    stream = ET.fromstring(xml).find("Connect/Stream")
    assert stream.get("url") == "wss://ovoz.example.uz/twilio/stream"
    assert {p.get("name"): p.get("value") for p in stream} == {"call_id": "id&1", "token": 'tok"2'}


# ---------------------------------------------------------------- Asterisk AudioSocket protokoli
def test_audiosocket_protocol():
    received = []

    class Sess:
        def __init__(self, transport):
            self.t = transport
            self.closed = False

        def on_audio(self, pcm):
            received.append(len(pcm))

        def close(self):
            self.closed = True

        async def run(self):
            await self.t.send_audio(np.ones(800, np.int16))      # 100 ms = 5 freym
            while not self.closed:
                await asyncio.sleep(0.01)

    async def go():
        sessions = {}

        async def make(transport, call_id):
            sessions[call_id] = Sess(transport)
            return sessions[call_id]
        server = await asterisk.serve_audiosocket(make, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        cid = uuid.uuid4()
        writer.write(asterisk.pack_msg(asterisk.KIND_ID, cid.bytes))
        for _ in range(3):
            writer.write(asterisk.pack_msg(asterisk.KIND_AUDIO, b"\x00\x01" * 160))
        await writer.drain()
        frames = []
        for _ in range(5):
            kind, payload = await asyncio.wait_for(asterisk.read_msg(reader), 2)
            frames.append((kind, len(payload)))
        writer.write(asterisk.pack_msg(asterisk.KIND_HANGUP))
        await writer.drain()
        await asyncio.sleep(0.1)
        writer.close()
        server.close()
        return str(cid), frames, sessions
    cid, frames, sessions = asyncio.run(go())
    assert frames == [(asterisk.KIND_AUDIO, 320)] * 5
    assert received == [160, 160, 160]
    assert sessions[cid].closed


def test_audiosocket_transfer_hangs_up(monkeypatch):
    class W:
        def __init__(self):
            self.data = b""

        def write(self, b):
            self.data += b

        async def drain(self):
            pass
    w = W()
    t = asterisk.AudioSocketTransport(w, "call-1")
    assert asyncio.run(t.transfer("+998901112233"))
    assert asterisk.TRANSFERS.pop("call-1") == "+998901112233"
    assert w.data == asterisk.pack_msg(asterisk.KIND_HANGUP)
