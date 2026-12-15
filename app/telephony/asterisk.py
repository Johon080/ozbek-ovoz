"""Asterisk: mahalliy SIP-trank (Uzmobile, Beeline, Ucell, UzOnline va h.k.) orqali qo'ng'iroq.

- Chiquvchi qo'ng'iroq: ARI (REST) orqali originate.
- Jonli audio: AudioSocket protokoli (TCP, 8 kHz 16-bit slin, 20 ms freymlar).
"""
from __future__ import annotations

import asyncio
import logging
import struct
import time
import uuid
from typing import Awaitable, Callable

import aiohttp
import numpy as np

from ..config import settings
from ..tts.base import http

log = logging.getLogger("ozbek-ovoz.asterisk")

KIND_HANGUP, KIND_ID, KIND_SILENCE, KIND_DTMF, KIND_AUDIO, KIND_ERROR = 0x00, 0x01, 0x02, 0x03, 0x10, 0xFF
FRAME_BYTES = 320  # 20 ms @ 8 kHz, 16-bit


class AsteriskError(RuntimeError):
    pass


def configured() -> bool:
    return bool(settings.ASTERISK_ARI_URL and settings.ASTERISK_ARI_PASSWORD)


async def originate(phone: str, call_id: str) -> str:
    if not configured():
        raise AsteriskError("Asterisk ARI sozlanmagan (ASTERISK_ARI_URL, ASTERISK_ARI_PASSWORD)")
    digits = phone.lstrip("+")
    params = {
        "endpoint": settings.ASTERISK_ENDPOINT.format(phone=digits, plus_phone=phone),
        "context": settings.ASTERISK_CONTEXT, "extension": "s", "priority": "1",
        "timeout": "30", "channelId": call_id,
    }
    if settings.ASTERISK_CALLER_ID:
        params["callerId"] = settings.ASTERISK_CALLER_ID
    sess = await http()
    auth = aiohttp.BasicAuth(settings.ASTERISK_ARI_USER, settings.ASTERISK_ARI_PASSWORD)
    async with sess.post(f"{settings.ASTERISK_ARI_URL}/ari/channels", params=params, auth=auth,
                         json={"variables": {"OVOZ_CALL_ID": call_id}}) as r:
        if r.status >= 400:
            raise AsteriskError(f"ARI originate xatosi ({r.status}): {(await r.text())[:200]}")
        data = await r.json(content_type=None)
    return data.get("id", call_id)


async def read_msg(reader: asyncio.StreamReader) -> tuple[int, bytes]:
    head = await reader.readexactly(3)
    kind, length = head[0], struct.unpack(">H", head[1:3])[0]
    payload = await reader.readexactly(length) if length else b""
    return kind, payload


def pack_msg(kind: int, payload: bytes = b"") -> bytes:
    return bytes([kind]) + struct.pack(">H", len(payload)) + payload


class AudioSocketTransport:
    rate = 8000

    def __init__(self, writer: asyncio.StreamWriter, call_id: str):
        self.writer = writer
        self.call_id = call_id
        self.queue: asyncio.Queue[bytes] = asyncio.Queue()
        self.can_transfer = bool(settings.OPERATOR_PHONE)
        self.transfer_to = ""
        self.closed = False
        self._pacer: asyncio.Task | None = None

    def start(self) -> None:
        self._pacer = asyncio.create_task(self._pace())

    async def _pace(self) -> None:
        """Audio freymlarni real vaqtda (har 20 ms) yuboramiz - Asterisk buferini to'ldirib yubormaslik uchun."""
        next_t = time.monotonic()
        while not self.closed:
            frame = await self.queue.get()
            now = time.monotonic()
            if next_t < now - 0.1:
                next_t = now
            delay = next_t - now
            if delay > 0:
                await asyncio.sleep(delay)
            try:
                self.writer.write(pack_msg(KIND_AUDIO, frame))
                await self.writer.drain()
            except (ConnectionError, RuntimeError):
                self.closed = True
                return
            next_t += 0.02

    async def send_audio(self, pcm: np.ndarray) -> None:
        data = pcm.astype("<i2").tobytes()
        if len(data) % FRAME_BYTES:
            data += b"\x00" * (FRAME_BYTES - len(data) % FRAME_BYTES)
        for i in range(0, len(data), FRAME_BYTES):
            self.queue.put_nowait(data[i:i + FRAME_BYTES])

    async def clear_audio(self) -> None:
        while not self.queue.empty():
            self.queue.get_nowait()

    def is_playing(self) -> bool:
        return not self.queue.empty()

    async def hangup(self) -> None:
        if self.closed:
            return
        self.closed = True
        try:
            self.writer.write(pack_msg(KIND_HANGUP))
            await self.writer.drain()
        except (ConnectionError, RuntimeError):
            pass

    async def transfer(self, phone: str) -> bool:
        # Dialplan AudioSocket'dan keyin /asterisk/next?call_id=... dan raqamni o'qib Dial() qiladi
        self.transfer_to = phone
        TRANSFERS[self.call_id] = phone
        await self.hangup()
        return True

    def stop(self) -> None:
        self.closed = True
        if self._pacer:
            self._pacer.cancel()


TRANSFERS: dict[str, str] = {}

SessionFactory = Callable[[AudioSocketTransport, str], Awaitable[object]]


async def serve_audiosocket(make_session: Callable[[AudioSocketTransport, str], Awaitable[object]],
                            host: str, port: int) -> asyncio.base_events.Server:
    """make_session(transport, call_id) -> CallSession (run(), on_audio(), close() metodlari bilan)."""

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        transport = None
        session = None
        task = None
        try:
            kind, payload = await asyncio.wait_for(read_msg(reader), timeout=10)
            if kind != KIND_ID or len(payload) != 16:
                log.warning("AudioSocket: first message is not ID")
                return
            call_id = str(uuid.UUID(bytes=payload))
            transport = AudioSocketTransport(writer, call_id)
            transport.start()
            session = await make_session(transport, call_id)
            task = asyncio.create_task(session.run())
            while not transport.closed:
                kind, payload = await read_msg(reader)
                if kind == KIND_AUDIO:
                    session.on_audio(np.frombuffer(payload, dtype="<i2"))
                elif kind in (KIND_HANGUP, KIND_ERROR):
                    break
        except (asyncio.IncompleteReadError, ConnectionError, asyncio.TimeoutError):
            pass
        except Exception:
            log.exception("AudioSocket handler error")
        finally:
            if session is not None:
                session.close()
            if task is not None:
                try:
                    await asyncio.wait_for(task, timeout=15)
                except (asyncio.TimeoutError, Exception):
                    task.cancel()
            if transport is not None:
                transport.stop()
            try:
                writer.close()
            except Exception:
                pass

    return await asyncio.start_server(handle, host, port)
