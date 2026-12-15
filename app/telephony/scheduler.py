"""Avtomatik qo'ng'iroq qiluvchi (dialer): ruxsat etilgan soatlarda, cheklov va qayta urinishlar bilan."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from ..config import settings
from ..db import DB
from . import asterisk, twilio

log = logging.getLogger("ozbek-ovoz.dialer")

RETRY_OUTCOMES = {"no_answer", "busy", "failed", "voicemail", "no_response"}


def in_call_window(now_local: datetime) -> bool:
    if now_local.isoweekday() not in settings.call_days:
        return False
    return settings.CALL_HOURS_START <= now_local.hour < settings.CALL_HOURS_END


def next_window_start(now_local: datetime) -> datetime:
    t = now_local
    for _ in range(8 * 24):
        if in_call_window(t):
            return t
        t = (t + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
    return now_local + timedelta(days=1)


def telephony_configured() -> bool:
    if settings.TELEPHONY == "twilio":
        return twilio.configured()
    if settings.TELEPHONY == "asterisk":
        return asterisk.configured()
    return False


async def place_call(phone: str, call_id: str) -> str:
    if settings.TELEPHONY == "twilio":
        return await twilio.place_call(phone, call_id)
    if settings.TELEPHONY == "asterisk":
        return await asterisk.originate(phone, call_id)
    raise RuntimeError("TELEPHONY sozlanmagan (twilio yoki asterisk)")


def schedule_retry(db: DB, call: dict, outcome: str, now_utc: datetime | None = None) -> None:
    """Javob bo'lmasa/band bo'lsa - keyinroq qayta urinish yoki yakunlash."""
    now_utc = now_utc or datetime.now(timezone.utc)
    if call["attempts"] < settings.MAX_ATTEMPTS and outcome in RETRY_OUTCOMES:
        nxt = now_utc + timedelta(minutes=settings.RETRY_MINUTES)
        db.update_call(call["id"], status="retry", outcome=outcome,
                       next_attempt_at=nxt.isoformat(timespec="seconds"))
    else:
        db.update_call(call["id"], status="failed" if outcome in RETRY_OUTCOMES else "completed", outcome=outcome)


class Dialer:
    def __init__(self, db: DB, interval: float = 10.0):
        self.db = db
        self.interval = interval
        self.active: set[str] = set()      # hozir jarayondagi qo'ng'iroqlar
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            self._task = None

    def finished(self, call_id: str) -> None:
        self.active.discard(call_id)

    async def _loop(self) -> None:
        while True:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("dialer tick failed")
            await asyncio.sleep(self.interval)

    async def tick(self, now_utc: datetime | None = None) -> list[str]:
        """Bir qadam: vaqti kelgan qo'ng'iroqlarni boshlaydi. Boshlangan qo'ng'iroq id'larini qaytaradi."""
        now_utc = now_utc or datetime.now(timezone.utc)
        self._expire_stuck(now_utc)
        if not telephony_configured():
            return []
        now_local = now_utc.astimezone(settings.tz)
        if not in_call_window(now_local):
            return []
        free = settings.MAX_CONCURRENT_CALLS - len(self.active)
        if free <= 0:
            return []
        started = []
        day_start = now_local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
        for call in self.db.due_calls(now_utc.isoformat(timespec="seconds"), free * 3):
            if len(started) >= free:
                break
            if self.db.is_opted_out(call["phone"]):
                self.db.update_call(call["id"], status="opted_out")
                continue
            if self.db.attempts_today(call["phone"], day_start.isoformat(timespec="seconds")) >= settings.MAX_ATTEMPTS_PER_DAY:
                tomorrow = next_window_start((now_local + timedelta(days=1)).replace(hour=settings.CALL_HOURS_START, minute=0))
                self.db.update_call(call["id"], status="retry",
                                    next_attempt_at=tomorrow.astimezone(timezone.utc).isoformat(timespec="seconds"))
                continue
            self.db.update_call(call["id"], status="calling", attempts=call["attempts"] + 1,
                                last_attempt_at=now_utc.isoformat(timespec="seconds"))
            self.active.add(call["id"])
            try:
                provider_id = await place_call(call["phone"], call["id"])
                self.db.update_call(call["id"], provider_id=provider_id)
                started.append(call["id"])
            except Exception as e:
                log.error("call %s failed to start: %s", call["id"], e)
                self.active.discard(call["id"])
                call["attempts"] += 1
                schedule_retry(self.db, call, "failed", now_utc)
                self.db.update_call(call["id"], summary=str(e)[:300])
        return started

    def _expire_stuck(self, now_utc: datetime) -> None:
        """Ulanmagan (javob berilmagan) qo'ng'iroqlarni 'no_answer' deb belgilaydi."""
        limit = (now_utc - timedelta(seconds=150)).isoformat(timespec="seconds")
        for call in self.db.q("SELECT * FROM calls WHERE status='calling' AND last_attempt_at<?", (limit,)):
            self.active.discard(call["id"])
            schedule_retry(self.db, call, "no_answer", now_utc)
