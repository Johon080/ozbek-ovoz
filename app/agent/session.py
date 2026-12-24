"""Jonli qo'ng'iroq sessiyasi: tinglash (VAD) -> matnga (STT) -> Claude -> ovoz (TTS) -> abonentga.

Transportdan mustaqil: Twilio Media Streams ham, Asterisk AudioSocket ham shu klassdan foydalanadi.
Gapni bo'lish (barge-in): mijoz bot gapirayotganda gapirsa, bot jim bo'ladi va mijozni tinglaydi.
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Protocol

import numpy as np

from ..audio import VAD, encode_wav
from ..config import settings
from ..db import DB
from ..emotions import strip_tags
from ..stt import STTEngine
from ..tts import speak_pcm
from .brain import AgentBrain
from .scenarios import SCENARIOS, build_system_prompt
from .tools import ToolContext, tool_schemas

log = logging.getLogger("ozbek-ovoz.session")

GREETING_EVENT = {
    "outbound": "[Qoʻngʻiroq ulandi. Mijoz telefonni koʻtardi. Birinchi boʻlib siz gapirasiz.]",
    "inbound": "[Kiruvchi qoʻngʻiroq ulandi. Mijozni kutib oling.]",
}
SILENCE_EVENT = "[Mijoz jim. Bir necha soniya javob boʻlmadi.]"
TIMEOUT_GOODBYE = "[mehribon] Vaqtingiz uchun rahmat. Xayr, salomat boʻling!"
NO_ANSWER_GOODBYE = "Sizni eshita olmayapman. Keyinroq qayta qoʻngʻiroq qilamiz. Xayr!"


class Transport(Protocol):
    rate: int
    can_transfer: bool

    async def send_audio(self, pcm: np.ndarray) -> None: ...
    async def clear_audio(self) -> None: ...
    def is_playing(self) -> bool: ...
    async def hangup(self) -> None: ...
    async def transfer(self, phone: str) -> bool: ...


class CallSession:
    def __init__(self, transport: Transport, db: DB, call: dict, stt: STTEngine, *, tts_engine: str | None = None,
                 tts_voice: str | None = None, campaign_instructions: str = "", brain: AgentBrain | None = None):
        self.t = transport
        self.db = db
        self.call = call
        self.stt = stt
        self.tts_engine = tts_engine or settings.CALL_TTS_ENGINE
        # boshqa dvigatel tanlangan bo'lsa-yu ovoz berilmagan bo'lsa - o'sha dvigatelning standart ovozi
        self.tts_voice = tts_voice or (settings.CALL_TTS_VOICE if self.tts_engine == settings.CALL_TTS_ENGINE else None)
        self.direction = call.get("direction", "outbound")
        scenario = call["scenario"] if call["scenario"] in SCENARIOS else "erkin"
        self.ctx = ToolContext(db=db, call_id=call["id"], channel="phone", phone=call.get("phone", ""),
                               name=call.get("name", ""), scenario=scenario, campaign_id=call.get("campaign_id"),
                               vars=call.get("vars") or {}, can_transfer=transport.can_transfer)
        system = build_system_prompt(scenario, channel="phone", direction=self.direction, phone=self.ctx.phone,
                                     name=self.ctx.name, vars=self.ctx.vars,
                                     campaign_instructions=campaign_instructions)
        self.brain = brain or AgentBrain(system, tool_schemas(SCENARIOS[scenario]["tools"]), self.ctx)
        if brain is not None:
            brain.ctx = self.ctx
        self.vad = VAD()
        self.utterances: asyncio.Queue[np.ndarray] = asyncio.Queue()
        self.speech_q: asyncio.Queue[tuple[int, str]] = asyncio.Queue()
        self.transcript: list[dict] = []
        self.turn_id = 0
        self.drop_turn = -1
        self.interrupted = False
        self.synthesizing = False
        self.closed = False
        self.started = time.monotonic()
        self.last_activity = time.monotonic()
        self.silence_prompts = 0
        self.user_spoke = False
        self.said = self.unsaid = 0                       # aytilgan va ovozi chiqmagan gaplar

    # ------------------------------------------------------------------ kiruvchi audio
    def on_audio(self, pcm: np.ndarray) -> None:
        """Transport har 20 ms audio freymini shu yerga beradi."""
        if self.closed:
            return
        speaking = self.t.is_playing() or self.synthesizing or not self.speech_q.empty()
        self.vad.extra_margin_db = 6.0 if speaking else 0.0
        n = self.vad.cfg.rate * self.vad.cfg.frame_ms // 1000
        for i in range(0, len(pcm) - n + 1, n):
            for kind, data in self.vad.feed(pcm[i:i + n]):
                self.last_activity = time.monotonic()
                if kind == "start" and speaking:
                    self._barge_in()
                elif kind == "end" and data is not None:
                    self.utterances.put_nowait(data)

    def _barge_in(self) -> None:
        log.info("barge-in on call %s", self.ctx.call_id)
        self.drop_turn = self.turn_id
        self.interrupted = True
        asyncio.ensure_future(self.t.clear_audio())

    # ------------------------------------------------------------------ chiquvchi ovoz
    async def _say(self, sentence: str) -> None:
        self.transcript.append({"role": "agent", "text": strip_tags(sentence), "t": round(self._elapsed(), 1)})
        await self.speech_q.put((self.turn_id, sentence))

    async def _speaker(self) -> None:
        while True:
            turn, sentence = await self.speech_q.get()
            try:
                if turn <= self.drop_turn or self.closed:
                    continue
                self.synthesizing = True
                try:
                    pcm = await speak_pcm(sentence, self.tts_engine, self.tts_voice, rate=self.t.rate)
                except Exception as e:  # ovoz serveri xatosi: jumlani o'tkazib yuboramiz
                    log.error("TTS failed: %s", e)
                    self.unsaid += 1
                    continue
                if turn <= self.drop_turn or self.closed:
                    continue
                await self.t.send_audio(pcm)
                self.said += 1
                self.last_activity = time.monotonic()
            finally:
                self.synthesizing = False
                self.speech_q.task_done()

    async def _drain(self, timeout: float = 30.0) -> None:
        """Navbatdagi barcha gaplar aytilib bo'lishini kutadi."""
        if self.closed:
            return
        try:
            await asyncio.wait_for(self.speech_q.join(), timeout)
        except asyncio.TimeoutError:
            return
        end = time.monotonic() + timeout
        while self.t.is_playing() and time.monotonic() < end and not self.closed:
            await asyncio.sleep(0.1)

    # ------------------------------------------------------------------ asosiy sikl
    def _elapsed(self) -> float:
        return time.monotonic() - self.started

    async def _turn(self, text: str, is_event: bool = False) -> None:
        self.turn_id += 1
        self.transcript.append({"role": "event" if is_event else "user", "text": text, "t": round(self._elapsed(), 1)})
        await self.brain.respond(text, self._say)

    async def run(self) -> None:
        speaker = asyncio.create_task(self._speaker())
        try:
            await self._turn(GREETING_EVENT.get(self.direction, GREETING_EVENT["outbound"]), is_event=True)
            while not self.closed and not self.ctx.ended and not self.ctx.transfer_requested:
                if self._elapsed() > settings.MAX_CALL_SECONDS:
                    self.turn_id += 1
                    await self._say(TIMEOUT_GOODBYE)
                    self.ctx.summary = self.ctx.summary or "Qo'ng'iroq vaqt chegarasiga yetdi."
                    break
                try:
                    pcm = await asyncio.wait_for(self.utterances.get(), timeout=0.5)
                except asyncio.TimeoutError:
                    busy = self.t.is_playing() or self.synthesizing or not self.speech_q.empty() or self.vad.in_speech
                    if busy:
                        self.last_activity = time.monotonic()
                    elif time.monotonic() - self.last_activity > settings.SILENCE_TIMEOUT_SECONDS:
                        self.silence_prompts += 1
                        self.last_activity = time.monotonic()
                        if self.silence_prompts > 2:
                            self.turn_id += 1
                            await self._say(NO_ANSWER_GOODBYE)
                            self.ctx.outcome = self.ctx.outcome or ("no_response" if not self.user_spoke else "other")
                            break
                        await self._turn(SILENCE_EVENT, is_event=True)
                    continue
                try:
                    text = await self.stt.transcribe(encode_wav(pcm, self.t.rate))
                except Exception as e:
                    log.error("STT failed: %s", e)
                    continue
                if not text.strip():
                    continue
                self.user_spoke = True
                self.silence_prompts = 0
                if self.interrupted:
                    text = "[Mijoz gapingizni boʻlib gapirdi.] " + text
                    self.interrupted = False
                await self._turn(text)
            await self._drain()
            if self.ctx.transfer_requested and not self.closed:
                ok = await self.t.transfer(settings.OPERATOR_PHONE)
                if not ok:
                    await self.t.hangup()
            elif not self.closed:
                await self.t.hangup()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("call session crashed")
            self.ctx.outcome = self.ctx.outcome or "other"
            self.ctx.summary = self.ctx.summary or "Texnik xato"
            if not self.closed:
                try:
                    await self.t.hangup()
                except Exception:
                    pass
        finally:
            speaker.cancel()
            self.save()

    def close(self) -> None:
        """Abonent go'shakni qo'ydi."""
        self.closed = True

    def save(self) -> None:
        summary = self.ctx.summary
        if self.ctx.notes:
            summary = (summary + " | " if summary else "") + "; ".join(self.ctx.notes)
        outcome = self.ctx.outcome or ("hung_up" if self.user_spoke else "no_response")
        if self.unsaid and not self.said:                          # mijoz hech narsa eshitmagan: "xabar berildi" deb yozilmaydi
            outcome, summary = "other", " | ".join(p for p in ("Texnik xato: ovoz chiqmadi", summary) if p)
        self.db.update_call(self.ctx.call_id, status="completed", outcome=outcome, summary=summary,
                            transcript=self.transcript, duration=round(self._elapsed(), 1))
