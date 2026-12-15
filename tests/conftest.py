"""Testlar tashqi xizmatlarsiz ishlaydi: Claude, ovoz va telefon xizmatlari soxta (fake) obyektlar bilan almashtiriladi."""
from __future__ import annotations

import os
import sys
import tempfile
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

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db import DB  # noqa: E402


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
