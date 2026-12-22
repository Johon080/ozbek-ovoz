"""Himoya: login, API kalit, ichki tarmoq va so'rovlar chegarasi."""
from __future__ import annotations

import base64
import hmac
import ipaddress
import time

from fastapi import HTTPException, Request

from .config import settings


def auth_configured() -> bool:
    return bool(settings.ADMIN_PASSWORD or settings.API_KEY)


def same(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


def credentials_ok(request: Request) -> bool:
    auth = request.headers.get("authorization", "")
    if settings.API_KEY:
        key = request.headers.get("x-api-key", "")
        if not key and auth.lower().startswith("bearer "):
            key = auth[7:].strip()
        if key and same(key, settings.API_KEY):
            return True
    if settings.ADMIN_PASSWORD and auth.lower().startswith("basic "):
        try:
            _, _, pwd = base64.b64decode(auth[6:]).decode("utf-8").partition(":")
        except (ValueError, UnicodeDecodeError):
            return False
        return same(pwd, settings.ADMIN_PASSWORD)
    return False


async def admin(request: Request) -> None:
    """Panel va API: parol o'rnatilgan bo'lsa, login (admin / ADMIN_PASSWORD) yoki X-API-Key kerak."""
    if not auth_configured() or credentials_ok(request):
        return
    headers = {"WWW-Authenticate": 'Basic realm="Ozbek Ovoz", charset="UTF-8"'} if settings.ADMIN_PASSWORD else None
    raise HTTPException(401, "Login kerak (foydalanuvchi: admin, parol: ADMIN_PASSWORD) yoki X-API-Key", headers)


async def admin_strict(request: Request) -> None:
    """Qo'ng'iroqlar, kampaniyalar (ism, telefon, qarz) va ovoz klonlash: parol o'rnatilmagan bo'lsa butunlay yopiq."""
    if not auth_configured():
        raise HTTPException(403, "Bu boʻlim hozircha yopiq. Ovoz studiyasi ishlayapti.")
    await admin(request)


async def local_only(request: Request) -> None:
    """Asterisk dialplan so'rovlari: faqat ichki tarmoqdan (va API_KEY bo'lsa ?key= bilan)."""
    if settings.TELEPHONY != "asterisk":
        raise HTTPException(403, "forbidden")
    host = request.client.host if request.client else ""
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        raise HTTPException(403, "forbidden")
    if not (ip.is_loopback or ip.is_private):
        raise HTTPException(403, "forbidden")
    if settings.API_KEY and not same(request.query_params.get("key", ""), settings.API_KEY):
        raise HTTPException(403, "forbidden")


class RateLimiter:
    """Bitta manzildan `window` soniyada ko'pi bilan `limit` marta (yoki shuncha birlik).

    shared - chegara mehmonlar uchun: shaxsiy kompyuterda (PERSONAL) saytning egasini to'xtatmaydi."""

    def __init__(self, limit: int, window: float = 60,
                 message: str = "Soʻrovlar juda koʻp. Bir daqiqadan keyin urinib koʻring.", shared: bool = False):
        self.limit = limit
        self.window = window
        self.message = message
        self.shared = shared
        self.hits: dict[str, list[tuple[float, float]]] = {}

    def used(self, key: str) -> float:
        now = time.monotonic()
        recent = [(t, n) for t, n in self.hits.get(key, []) if now - t < self.window]
        self.hits[key] = recent
        return sum(n for _, n in recent)

    def check(self, key: str, amount: float = 1) -> None:
        if self.shared and settings.PERSONAL:
            return
        if self.used(key) + amount > self.limit:
            raise HTTPException(429, self.message)
        self.hits[key].append((time.monotonic(), amount))
        if len(self.hits) > 5000:
            now = time.monotonic()
            for k in [k for k, v in self.hits.items() if not v or now - v[-1][0] > self.window]:
                self.hits.pop(k, None)
