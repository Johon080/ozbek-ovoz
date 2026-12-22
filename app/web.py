"""Barcha so'rovlar uchun umumiy qoidalar: hajm chegarasi, himoya sarlavhalari, kesh, sahifalar va xato sahifalari."""
from __future__ import annotations

import hashlib
import html
import logging
import os
import re
import uuid
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.gzip import GZipMiddleware

from . import own
from .config import BASE_DIR, settings
from .guard import admin, admin_strict

log = logging.getLogger("ozbek-ovoz.web")
STATIC = BASE_DIR / "static"
MB = 1024 * 1024

# So'rov hajmi chegaralari: katta fayl serverga to'liq yozilmasdan oldin rad etiladi.
BODY_LIMITS = (("/api/music", 32 * MB), ("/api/document", 12 * MB), ("/api/voices/clone", 62 * MB),
               ("/api/campaigns", 21 * MB), ("/api/agent/voice", 11 * MB), ("/api/widget/voice", 11 * MB))
DEFAULT_BODY_LIMIT = 2 * MB
# Fayl qabul qiladigan yopiq yo'llar: ruxsat fayl diskka yozilishidan oldin tekshiriladi.
DOORS = (("/api/voices/clone", admin_strict), ("/api/campaigns", admin_strict), ("/api/music", admin),
         ("/api/document", admin), ("/api/agent/voice", admin))

CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; "
       "img-src 'self' data: blob:; media-src 'self' blob:; connect-src 'self'; object-src 'none'; "
       "base-uri 'none'; form-action 'self'; frame-ancestors {frame}")


def client_ip(request: Request) -> str:
    """Mehmon manzili (so'rovlar cheklovi uchun).

    X-Forwarded-For ni o'zimiz o'qimaymiz, uni har kim soxtalashtira oladi. Railway'da haqiqiy manzilni chekka
    server X-Real-IP ga yozadi (mehmon yuborgan qiymatni almashtirib); boshqa joyda uvicorn FORWARDED_ALLOW_IPS
    bo'yicha tekshirib, request.client ga yozadi.
    """
    if os.environ.get("RAILWAY_ENVIRONMENT_ID") or os.environ.get("RAILWAY_ENVIRONMENT"):
        real = request.headers.get("x-real-ip", "").strip()
        if real:
            return real
    return request.client.host if request.client else "?"


def _limit_for(path: str) -> int:
    return next((n for prefix, n in BODY_LIMITS if path.startswith(prefix)), DEFAULT_BODY_LIMIT)


def too_large(limit: int) -> str:
    return f"Fayl juda katta: {limit // MB} MB dan oshmasin."


async def read_limited(file: UploadFile, limit: int, message: str) -> bytes:
    """Yuklangan faylni bo'laklab o'qiydi; chegaradan oshsa, qolganini o'qimaydi."""
    out = bytearray()
    while chunk := await file.read(MB):
        out += chunk
        if len(out) > limit:
            raise HTTPException(413, message)
    return bytes(out)


class Front:
    """Eng tashqi qatlam: HEAD so'rovlari, so'rov hajmi va javob sarlavhalari."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        why = own.refuse(scope) if settings.PERSONAL and scope["type"] in ("http", "websocket") else None
        if scope["type"] != "http":
            if why:
                return await send({"type": "websocket.close", "code": 1008})
            return await self.app(scope, receive, send)
        path, head = scope["path"], scope["method"] == "HEAD"
        if head:                                       # havola ko'rinishini tekshiruvchilar HEAD yuboradi
            scope = {**scope, "method": "GET"}
        versioned = b"v=" in scope.get("query_string", b"")

        async def out(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                have = {k.lower() for k, _ in headers}

                def add(name: str, value: str) -> None:
                    if name.encode() not in have:
                        headers.append((name.encode(), value.encode()))
                add("x-content-type-options", "nosniff")
                add("referrer-policy", "strict-origin-when-cross-origin")
                if path.startswith("/static/") and message["status"] == 200:
                    add("cache-control", "public, max-age=31536000, immutable" if versioned else "public, max-age=3600")
                elif path.startswith("/api/"):
                    add("cache-control", "no-store")
                if dict(headers).get(b"content-type", b"").startswith(b"text/html") and path != "/docs":
                    frame = "*" if path == "/widget" else "'self'"    # vidjet boshqa saytlarda ichki oynada ochiladi
                    add("content-security-policy", CSP.format(frame=frame))
                    if path != "/widget":
                        add("x-frame-options", "SAMEORIGIN")
                    add("cache-control", "no-cache")
                message = {**message, "headers": headers}
            elif message["type"] == "http.response.body" and head:
                message = {"type": "http.response.body", "body": b"", "more_body": message.get("more_body", False)}
            await send(message)

        if why:
            return await _answer(Request(scope), 403, why)(scope, receive, out)
        limit = _limit_for(path)
        length = dict(scope["headers"]).get(b"content-length", b"")
        if length.isdigit() and int(length) > limit:
            return await JSONResponse({"detail": too_large(limit)}, 413)(scope, receive, out)
        door = next((check for prefix, check in DOORS if path.startswith(prefix)), None) if scope["method"] == "POST" else None
        if door:
            try:
                await door(Request(scope))
            except HTTPException as e:
                return await JSONResponse({"detail": e.detail}, e.status_code, headers=e.headers)(scope, receive, out)
        seen = 0

        async def counted():
            nonlocal seen
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > limit:                       # hajmi oldindan aytilmagan (bo'laklab yuborilgan) so'rov
                    raise HTTPException(413, too_large(limit))
            return message

        await self.app(scope, counted, out)


class Compress(GZipMiddleware):
    """Faqat matnli narsalar siqiladi. Audio siqilmaydi: iPhone uni bo'laklab (Range) so'raydi."""

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if scope["type"] == "http" and not path.endswith((".mp3", ".wav", ".ogg", ".woff2", ".png")) \
                and not path.startswith(("/api/renders", "/twilio", "/asterisk")):
            return await super().__call__(scope, receive, send)
        await self.app(scope, receive, send)


# ====================================================================== sahifalar
@lru_cache(maxsize=64)
def _digest(path: str, mtime: float, size: int) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:10]


def asset(url: str) -> str:
    """/static/app.js -> /static/app.js?v=<fayl izi>: yangi versiya chiqqanda brauzer eskisini ishlatmaydi."""
    path = STATIC / url.removeprefix("/static/")
    if not path.is_file():
        return url
    st = path.stat()
    return f"{url}?v={_digest(str(path), st.st_mtime, st.st_size)}"


def page(name: str, request: Request | None = None, status: int = 200, headers: dict | None = None,
         **values: str) -> HTMLResponse:
    """static/ dagi HTML sahifa. {{base}} - saytning to'liq manzili (havola ko'rinishi uchun)."""
    text = (STATIC / name).read_text(encoding="utf-8")
    text = re.sub(r'(?<=["\'(])/static/[\w./-]+(?=["\')])', lambda m: asset(m[0]), text)
    base = settings.PUBLIC_URL or (str(request.base_url).rstrip("/") if request else "")
    for key, value in {"base": base, **values}.items():
        text = text.replace("{{" + key + "}}", html.escape(value))
    return HTMLResponse(text, status_code=status, headers=headers)


# ====================================================================== xatolar
WORDS = {400: "So\u02bbrovda xato bor.", 403: "Bu bo\u02bblim yopiq.", 404: "Bunday sahifa yoki fayl yo\u02bbq.",
         405: "Bu manzil bunday so\u02bbrovni qabul qilmaydi.", 413: "Fayl juda katta.",
         429: "So\u02bbrovlar juda ko\u02bbp. Bir daqiqadan keyin urinib ko\u02bbring."}
ENGLISH = {"Not Found", "Method Not Allowed", "Forbidden", "Bad Request", "Unauthorized",
           "There was an error parsing the body"}
FIELDS = {"text": "matn", "speed": "tezlik", "pitch": "ton", "music_volume": "musiqa balandligi", "file": "fayl",
          "message": "xabar", "phone": "telefon", "name": "nom"}


def _wants_page(request: Request) -> bool:
    return (request.method in ("GET", "HEAD") and "text/html" in request.headers.get("accept", "")
            and not request.url.path.startswith(("/api/", "/static/", "/twilio", "/asterisk")))


def _answer(request: Request, status: int, detail, headers: dict | None = None) -> Response:
    if _wants_page(request):
        title = "Sahifa topilmadi" if status == 404 else "Sahifa ochilmadi"
        return page("xato.html", request, status, headers, title=title, text=str(detail))
    return JSONResponse({"detail": detail}, status_code=status, headers=headers)


async def http_error(request: Request, exc: StarletteHTTPException) -> Response:
    detail = exc.detail
    if not detail or detail in ENGLISH:
        detail = WORDS.get(exc.status_code, f"Xato ({exc.status_code}).")
    return _answer(request, exc.status_code, detail, getattr(exc, "headers", None))


async def validation_error(_: Request, exc: RequestValidationError) -> Response:
    """Pydantic xabarlari inglizcha: qisqa o'zbekcha izoh beramiz, asl ro'yxat dasturchilar uchun `errors` da."""
    parts = []
    for e in exc.errors()[:3]:
        loc = [str(x) for x in e.get("loc", ()) if x not in ("body", "query", "path")]
        name = FIELDS.get(loc[-1], loc[-1]) if loc else "so\u02bbrov"
        ctx, kind = e.get("ctx") or {}, e.get("type", "")
        if kind == "missing":
            parts.append(f"{name}: kiritilmagan")
        elif kind in ("greater_than_equal", "less_than_equal"):
            parts.append(f"{name}: " + (f"{ctx.get('ge')} dan kichik bo\u02bblmasin" if "ge" in ctx else f"{ctx.get('le')} dan oshmasin"))
        elif kind == "string_too_long":
            parts.append(f"{name}: {ctx.get('max_length')} belgidan oshmasin")
        else:
            parts.append(f"{name}: qiymat noto\u02bbg\u02bbri")
    errors = [{"loc": list(e.get("loc", ())), "type": e.get("type", ""), "msg": e.get("msg", "")} for e in exc.errors()[:20]]
    return JSONResponse({"detail": "So\u02bbrovda xato bor. " + "; ".join(parts), "errors": errors}, status_code=422)


async def server_error(request: Request, exc: Exception) -> Response:
    code = uuid.uuid4().hex[:6]
    log.error("kutilmagan xato %s: %s %s", code, request.method, request.url.path, exc_info=exc)
    return _answer(request, 500, f"Serverda kutilmagan xato yuz berdi. Birozdan keyin qayta urinib ko\u02bbring. Xato kodi: {code}")


def install(app: FastAPI) -> None:
    app.add_exception_handler(StarletteHTTPException, http_error)
    app.add_exception_handler(RequestValidationError, validation_error)
    app.add_exception_handler(Exception, server_error)
    app.add_middleware(Compress, minimum_size=1000)
    app.add_middleware(Front)
