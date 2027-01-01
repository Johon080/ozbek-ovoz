"""Testlar tashqi xizmatlarsiz ishlaydi: Claude, ovoz va telefon xizmatlari soxta (fake) obyektlar bilan almashtiriladi."""
from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

# app.config import qilinishidan oldin: alohida vaqtinchalik ma'lumotlar papkasi, kalitlarsiz muhit
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="ozbek-ovoz-test-")
for key in ("API_KEY", "ADMIN_PASSWORD", "GEMINI_API_KEY", "ELEVENLABS_API_KEY", "AISHA_API_KEY", "TWILIO_AUTH_TOKEN",
            "TWILIO_ACCOUNT_SID", "PUBLIC_URL", "OPERATOR_PHONE", "ANTHROPIC_API_KEY"):
    os.environ.pop(key, None)
os.environ["TELEPHONY"] = "none"
os.environ["TIMEZONE"] = "Asia/Tashkent"
os.environ["DIALER_ENABLED"] = "false"
os.environ["GAPIRING_AUTO_DOWNLOAD"] = "false"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import cutter, listen  # noqa: E402
from app.db import DB  # noqa: E402
from app.tts import gemini  # noqa: E402
from app.tts.base import RATE, sentences  # noqa: E402


@pytest.fixture
def db(tmp_path):
    return DB(tmp_path / "test.db")


def tone(seconds: float, rate: int = 8000, freq: float = 440.0, amp: int = 8000) -> np.ndarray:
    t = np.arange(int(seconds * rate)) / rate
    return (amp * np.sin(2 * np.pi * freq * t)).astype(np.int16)


# ---------------------------------------------------------------- soxta Claude oqimi
class FakeStream:
    def __init__(self, events, final, error=None):
        self.events, self.final, self.error = events, final, error

    async def __aenter__(self):
        if self.error is not None:
            raise self.error
        return self

    async def __aexit__(self, *exc):
        return False

    def __aiter__(self):
        async def gen():
            for e in self.events:
                yield e
        return gen()

    async def get_final_message(self):
        return self.final


def text_block(text):
    return SimpleNamespace(type="text", text=text)


def tool_block(name, input, id="toolu_1"):
    return SimpleNamespace(type="tool_use", name=name, input=input, id=id)


def response(blocks, stop_reason="end_turn"):
    """Bitta model javobi: matn bo'laklari oqim hodisasi sifatida ham beriladi."""
    events = [SimpleNamespace(type="text", text=b.text) for b in blocks if b.type == "text"]
    return events, SimpleNamespace(content=blocks, stop_reason=stop_reason)


class FakeClient:
    """client.beta.messages.stream(**kwargs) ni taqlid qiladi. Har chaqiruvda navbatdagi javobni qaytaradi."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls: list[dict] = []
        outer = self

        class _Messages:
            def stream(self, **kwargs):
                outer.calls.append({**kwargs, "messages": list(kwargs["messages"])})
                item = outer.responses.pop(0)
                if isinstance(item, Exception):
                    return FakeStream([], None, error=item)
                events, final = item
                return FakeStream(events, final)

        self.beta = SimpleNamespace(messages=_Messages())


class FakeBrain:
    """Skript bo'yicha javob beradigan soxta miya (CallSession va API testlari uchun)."""

    def __init__(self, script):
        self.script = list(script)   # har biri: (gaplar ro'yxati, ctx ni o'zgartiruvchi funksiya yoki None)
        self.heard: list[str] = []
        self.ctx = None

    async def respond(self, text, on_sentence=None):
        self.heard.append(text)
        sentences, effect = self.script.pop(0) if self.script else (["Tushundim."], None)
        for s in sentences:
            if on_sentence:
                await on_sentence(s)
        if effect:
            effect(self.ctx)
        return " ".join(sentences)


class FakeSTT:
    name = "fake"

    def __init__(self, texts):
        self.texts = list(texts)

    def available(self):
        return True

    async def transcribe(self, wav: bytes) -> str:
        return self.texts.pop(0) if self.texts else ""


# ---------------------------------------------------------------- soxta Google ovozi
class FakeStudio:
    """Har gapni uzunligiga mos ohang bilan "o'qiydi"; hear() shu gaplarning so'zlari va vaqtini qaytaradi."""

    def __init__(self):
        self.bodies, self.models = [], []
        self.asked: list[str] = []            # har so'rov qaysi yaratilgan diktor ovozi uchun ("" - oddiy ovoz)
        self.drop: dict[int, str] = {}        # so'rov raqami -> shu so'rovda aytilmay qoladigan so'z
        self.swap: dict[int, tuple[str, str]] = {}      # so'rov raqami -> (so'z, o'rniga aytiladigani)
        self.heard: dict[int, list] = {}
        self.gap = 0.35
        self.slow = 0.0                       # javobgacha kutish, soniya
        self.fail: Exception | None = None

    async def request(self, body, wait=90, fast=False, voice=""):
        n = len(self.bodies)
        self.bodies.append(body)
        self.asked.append(voice)
        if self.fail:
            raise self.fail
        if self.slow:
            await asyncio.sleep(self.slow)
        lines = [s for p in body["contents"][0]["parts"] for line in p["text"].split("\n") for s in sentences(line)]
        rng = np.random.default_rng(n)
        track, words, at = [np.zeros(int(RATE * 0.1))], [], 0.1
        for line in lines:
            spoken = cutter.bare(line).split()
            if self.drop.get(n):
                spoken = [w for w in spoken if self.drop[n] not in w]
            for w in spoken:
                dur = 0.05 + 0.055 * len(w)
                t = np.arange(int(RATE * dur)) / RATE
                pitch = 2 * np.pi * (150 + 90 * rng.random()) * t
                tone = (np.sin(pitch) + 0.5 * np.sin(2 * pitch + 1)) * np.hanning(len(t)) ** 0.5 * (0.2 + 0.1 * rng.random())
                track.append(tone + rng.normal(0, 2e-4, len(t)))
                words.append(listen.Word(w.replace(*self.swap.get(n, ("", ""))) if n in self.swap else w, at))
                at += len(t) / RATE
            pause = int(RATE * self.gap)
            track.append(rng.normal(0, 2e-4, pause))
            at += pause / RATE
        pcm = (np.concatenate(track) * 32767).astype(np.int16)
        self.heard[len(pcm)] = words
        return pcm, "model"

    async def hear(self, x, rate, model="", timeout=45):
        return self.heard.get(len(x))


@pytest.fixture
def studio(monkeypatch):
    s = FakeStudio()
    monkeypatch.setattr(gemini, "request_audio", s.request)
    monkeypatch.setattr(listen, "hear", s.hear)
    monkeypatch.setattr(gemini.settings, "GEMINI_API_KEY", "k1")
    return s


class FakeModel:
    """Gapiring modeli o'rnida: har so'zga bitta tovush. calls - nima, qaysi ovozda, qanday uslubda o'qilgani."""

    def __init__(self):
        self.calls: list[dict] = []
        self.broken = 0                       # shuncha o'qish shovqinli chiqadi
        self.slow = 0.0

    def say(self, text, voice, style, pace, seed, stop):
        from app.tts.gapiring import Stopped
        rng = np.random.default_rng(seed + len(text))
        out = [np.zeros(int(RATE * 0.12), np.float32)]
        for w in text.split():
            time.sleep(self.slow)
            if stop.is_set():
                self.calls.append({"stopped": text})
                raise Stopped
            t = np.arange(int(RATE * (0.06 + 0.06 * len(w)))) / RATE
            pitch = 2 * np.pi * (110 if voice == "m1" else 210) * (1 + 0.3 * rng.random()) * t
            out.append((np.sin(pitch) + 0.4 * np.sin(2 * pitch)) * np.hanning(len(t)) ** 0.5 * 0.2)
            if w[-1] in ".!?":                # gap oxirida haqiqiy model ham to'xtaydi: 0,3-0,5 soniya
                out.append(np.zeros(int(RATE * (0.3 + 0.2 * rng.random())), np.float32))
        x = np.concatenate([*out, np.zeros(int(RATE * 0.4))]).astype(np.float32)
        x += rng.normal(0, 0.02 if self.broken > 0 else 1e-4, len(x)).astype(np.float32)
        self.broken -= 1
        self.calls.append({"text": text, "voice": voice, "style": style, "pace": pace, "seed": seed})
        return x


@pytest.fixture
def local(monkeypatch, tmp_path):
    """Gapiring o'rnatilgan va modeli yuklangan kompyuter (model soxta)."""
    from app.tts import ALL_ENGINES
    engine, model = ALL_ENGINES["gapiring"], FakeModel()
    model.engine = engine

    def load(folder, quality, own=False):
        engine.speaker.quality = "" if own else quality.key
    monkeypatch.setattr(engine, "_trouble", "")
    monkeypatch.setattr(engine.store, "folder", lambda quality: None if quality == "quloq" else tmp_path)      # quloq ixtiyoriy
    monkeypatch.setattr(engine.speaker, "load", load)
    monkeypatch.setattr(engine.speaker, "say", model.say)
    monkeypatch.setattr(engine.speaker, "among", model.say)          # yordamchi gaplar: tests/test_breath.py
    monkeypatch.setattr(engine.speaker, "say_saida",
                        lambda folder, text, pace, seed: model.say(text, "saida", engine.default_style, pace, seed, threading.Event()))
    monkeypatch.setattr(engine.speaker, "quality", "")
    return model


@pytest.fixture(autouse=True)
def no_made_voices(monkeypatch):
    """Yaratilgan diktorlar ro'yxati Google'dan so'raladi: testlar tarmoqqa chiqmaydi (tests/test_diktorlar.py o'z soxtasini qo'yadi)."""
    async def nobody(key):
        return {}
    monkeypatch.setattr(gemini, "_made_by", nobody)
    async def nothing(): pass
    monkeypatch.setattr("app.main.top_up", nothing)                  # server yoqilganda yangi ovoz yaratilmaydi
    for name, value in (("_made", {}), ("_made_for", []), ("_made_next", 0.0), ("_made_task", None)):
        monkeypatch.setattr(gemini, name, value)


@pytest.fixture(autouse=True)
def fresh_limits():
    """So'rovlar chegarasi testdan testga o'tib ketmasin."""
    from app import studio as st
    from app.tts import gemini as g
    for limiter in (st.start_limiter, st.upload_limiter, st.check_limiter, st.day_limiter, st.day_requests):
        limiter.hits.clear()
    g._rest.clear()
