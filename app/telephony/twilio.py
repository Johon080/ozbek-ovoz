"""Twilio: chiquvchi qo'ng'iroq, kiruvchi qo'ng'iroq, Media Streams (WebSocket) orqali jonli audio."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import logging
import time
from xml.sax.saxutils import escape, quoteattr

import aiohttp
import numpy as np

from ..audio import ulaw_decode, ulaw_encode
from ..config import settings
from ..tts.base import http

log = logging.getLogger("ozbek-ovoz.twilio")
API = "https://api.twilio.com/2010-04-01/Accounts/{sid}"


class TwilioError(RuntimeError):
    pass


def configured() -> bool:
    return bool(settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN and settings.TWILIO_FROM_NUMBER
                and settings.PUBLIC_URL)


def _auth() -> aiohttp.BasicAuth:
    return aiohttp.BasicAuth(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)


def validate_signature(url: str, params: dict, signature: str) -> bool:
    """X-Twilio-Signature tekshiruvi (HMAC-SHA1)."""
    if not settings.TWILIO_AUTH_TOKEN:                    # telefoniya ulanmagan: imzoni tekshirib bo'lmaydi, demak hech kim o'tmaydi
        return False
    data = url + "".join(k + str(params[k]) for k in sorted(params))
    digest = hmac.new(settings.TWILIO_AUTH_TOKEN.encode(), data.encode(), hashlib.sha1).digest()
    return hmac.compare_digest(base64.b64encode(digest).decode(), signature or "")


def stream_twiml(call_id: str, token: str) -> str:
    url = settings.public_ws_url("/twilio/stream")
    return ("<?xml version=\"1.0\" encoding=\"UTF-8\"?><Response><Connect>"
            f"<Stream url={quoteattr(url)}>"
            f"<Parameter name=\"call_id\" value={quoteattr(call_id)}/>"
            f"<Parameter name=\"token\" value={quoteattr(token)}/>"
            "</Stream></Connect></Response>")


def hangup_twiml() -> str:
    return "<?xml version=\"1.0\" encoding=\"UTF-8\"?><Response><Hangup/></Response>"


async def place_call(to: str, call_id: str) -> str:
    if not configured():
        raise TwilioError("Twilio sozlanmagan (TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM_NUMBER, PUBLIC_URL)")
    data = {
        "To": to,
        "From": settings.TWILIO_FROM_NUMBER,
        "Url": f"{settings.PUBLIC_URL}/twilio/voice?call_id={call_id}",
        "StatusCallback": f"{settings.PUBLIC_URL}/twilio/status?call_id={call_id}",
        "StatusCallbackEvent": "completed",
        "Timeout": "30",
    }
    if settings.TWILIO_MACHINE_DETECTION:
        data["MachineDetection"] = "Enable"
    sess = await http()
    async with sess.post(API.format(sid=settings.TWILIO_ACCOUNT_SID) + "/Calls.json", data=data, auth=_auth()) as r:
        payload = await r.json(content_type=None)
        if r.status >= 400:
            raise TwilioError(f"Twilio xatosi ({r.status}): {payload.get('message', payload)}")
    return payload["sid"]


async def update_call(call_sid: str, **fields: str) -> bool:
    sess = await http()
    url = API.format(sid=settings.TWILIO_ACCOUNT_SID) + f"/Calls/{call_sid}.json"
    async with sess.post(url, data=fields, auth=_auth()) as r:
        if r.status >= 400:
            log.error("Twilio update failed %s: %s", r.status, await r.text())
            return False
    return True


class TwilioTransport:
    """Media Streams WebSocket ustidagi transport (mu-law 8 kHz)."""

    rate = 8000

    def __init__(self, ws):
        self.ws = ws
        self.stream_sid = ""
        self.call_sid = ""
        self.marks_out = 0
        self.mark_seq = 0
        self.play_until = 0.0
        self.can_transfer = bool(settings.OPERATOR_PHONE)
        self._lock = asyncio.Lock()

    async def send_audio(self, pcm: np.ndarray) -> None:
        if not self.stream_sid or len(pcm) == 0:
            return
        payload = ulaw_encode(pcm)
        async with self._lock:
            for i in range(0, len(payload), 1600):  # 200 ms bo'laklar
                await self.ws.send_text(json.dumps({"event": "media", "streamSid": self.stream_sid,
                                                    "media": {"payload": base64.b64encode(payload[i:i + 1600]).decode()}}))
            self.mark_seq += 1
            self.marks_out += 1
            await self.ws.send_text(json.dumps({"event": "mark", "streamSid": self.stream_sid,
                                                "mark": {"name": f"m{self.mark_seq}"}}))
        self.play_until = max(self.play_until, time.monotonic()) + len(pcm) / self.rate

    def on_mark(self) -> None:
        self.marks_out = max(0, self.marks_out - 1)

    async def clear_audio(self) -> None:
        if self.stream_sid:
            await self.ws.send_text(json.dumps({"event": "clear", "streamSid": self.stream_sid}))
        self.marks_out = 0
        self.play_until = 0.0

    def is_playing(self) -> bool:
        # mark kelmasa ham taxminiy vaqt tugagach "o'ynalmoqda" holatidan chiqamiz
        return self.marks_out > 0 and time.monotonic() < self.play_until + 2.0

    async def hangup(self) -> None:
        if self.call_sid:
            await update_call(self.call_sid, Status="completed")

    async def transfer(self, phone: str) -> bool:
        if not (self.call_sid and phone):
            return False
        twiml = ("<?xml version=\"1.0\" encoding=\"UTF-8\"?><Response>"
                 f"<Dial>{escape(phone)}</Dial></Response>")
        return await update_call(self.call_sid, Twiml=twiml)

    @staticmethod
    def decode_media(payload_b64: str) -> np.ndarray:
        return ulaw_decode(base64.b64decode(payload_b64))
