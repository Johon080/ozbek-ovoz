"""Shaxsiy kompyuterdagi nusxa (PERSONAL=true): kim kira oladi, telefonni ulash, Google kaliti va dasturni to'xtatish.

Server faqat shu kompyuterning o'zini tinglaydi (127.0.0.1). Lekin brauzerda ochilgan begona sahifa ham shu manzilga so'rov
yubora oladi, shuning uchun:
- Host o'zimizniki bo'lishi shart: begona domen 127.0.0.1 ga yo'naltirilsa ham (DNS rebinding) sayt ochilmaydi;
- begona sahifadan kelgan so'rov bajarilmaydi (Sec-Fetch-Site, Origin);
- telefon faqat Tailscale Serve orqali va faqat shu kompyuter egasining akkauntidan kiradi (app/phone.py);
- boshqa proksi yoki tunnel orqali kelgan so'rovga parol (ADMIN_PASSWORD) shart.
"""
from __future__ import annotations

import asyncio
import os
import re
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from . import phone
from .config import BASE_DIR, settings
from .guard import admin, auth_configured

HOME = {"localhost", "127.0.0.1", "::1"}
PROXIED = ("x-forwarded-for", "x-forwarded-host", "forwarded", "x-real-ip", "cf-connecting-ip")
STRANGE = "Bu manzil saytniki emas. Kompyuterda http://localhost manzilini oching."
STRANGER = "Bu manzil faqat kompyuter egasining Tailscale qurilmalarida ochiladi."
OPEN = "Sayt tashqi manzil orqali ochildi, lekin parol qo\u02bbyilmagan. .env faylida ADMIN_PASSWORD yozing va dasturni qayta oching."
FOREIGN = "Bu so\u02bbrov boshqa saytdan keldi, bajarilmadi."


def host_name(value: str) -> str:
    """«localhost:8000» -> localhost, «[::1]:8000» -> ::1"""
    value = value.strip().lower()
    return value[1:].partition("]")[0] if value.startswith("[") else value.partition(":")[0].rstrip(".")


def refuse(scope) -> str | None:
    """So'rov rad etilishi kerak bo'lsa, sababi (faqat PERSONAL=true da so'raladi)."""
    h: dict[str, str] = {}
    for k, v in scope["headers"]:
        h.setdefault(k.decode("latin-1").lower(), v.decode("latin-1"))
    host, on = h.get("host", "").lower(), phone.link()
    name = host_name(host)
    if name in HOME:
        if any(x in h for x in PROXIED) and not auth_configured():
            return OPEN
    elif on and name == on["name"]:
        if h.get("tailscale-user-login") != on["login"] or "tailscale-funnel-request" in h:
            return STRANGER
    elif settings.PUBLIC_URL and name == host_name(urlsplit(settings.PUBLIC_URL).netloc):
        if not auth_configured():
            return OPEN
    else:
        return STRANGE
    if scope.get("method") in ("GET", "HEAD") and (not scope["path"].startswith("/api/") or h.get("sec-fetch-mode") == "navigate"):
        return None
    site, origin = h.get("sec-fetch-site"), h.get("origin")
    if site and site not in ("same-origin", "none"):
        return FOREIGN
    return FOREIGN if origin and urlsplit(origin).netloc.lower() != host else None


async def at_home(request: Request) -> None:
    """Faqat shaxsiy nusxada va faqat kompyuterning o'zida (telefondan emas)."""
    if not settings.PERSONAL:
        raise HTTPException(404, "Bu bo\u02bblim faqat kompyuterga o\u02bbrnatilgan nusxada bor.")
    if host_name(request.headers.get("host", "")) not in HOME:
        raise HTTPException(403, "Buni kompyuterning o\u02bbzida qiling.")


router = APIRouter(dependencies=[Depends(admin), Depends(at_home)])


# ====================================================================== telefon
class Switch(BaseModel):
    on: bool


async def _phone(work, request: Request) -> dict:
    try:
        return await asyncio.to_thread(work, request.scope["server"][1])
    except phone.PhoneError as e:
        raise HTTPException(409, str(e))


@router.get("/api/phone")
async def api_phone(request: Request):
    return await _phone(phone.view, request)


@router.post("/api/phone")
async def api_phone_switch(req: Switch, request: Request):
    return await _phone(phone.turn_on if req.on else phone.turn_off, request)


# ====================================================================== Google kalitlari
class Keys(BaseModel):
    keys: str = Field("", max_length=8000, description="Bitta yoki bir nechta kalit: bo'sh joy, vergul yoki yangi qator bilan")


def _state() -> dict:
    keys = [k for k in re.split(r"[,\s]+", settings.GEMINI_API_KEY or "") if k]
    return {"count": len(keys), "ends": [k[-4:] for k in keys]}


def save_env(name: str, value: str) -> None:
    """.env dagi bitta qatorni almashtiradi (bo'lmasa qo'shadi), qolgan qatorlarga tegmaydi. Faylni faqat egasi o'qiy oladi."""
    path = BASE_DIR / ".env"
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    at = [i for i, line in enumerate(lines) if re.match(rf"\s*{re.escape(name)}\s*=", line)]
    if at:
        lines[at[0]] = f"{name}={value}"
        lines = [line for i, line in enumerate(lines) if i not in at[1:]]
    else:
        lines.append(f"{name}={value}")
    tmp = path.with_name(".env.yangi")
    tmp.touch(mode=0o600)
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


@router.get("/api/keys")
async def api_keys():
    return _state()


@router.post("/api/keys")
async def api_keys_save(req: Keys):
    """Kalitlar faqat shu kompyuterdagi .env faylida turadi va faqat Googlega yuboriladi. Bo'sh matn - hammasini o'chirish."""
    keys = list(dict.fromkeys(k for k in re.split(r"[,;\s]+", req.keys) if k))
    wrong = [k for k in keys if not re.fullmatch(r"[A-Za-z0-9._-]{30,200}", k)]
    if wrong:
        raise HTTPException(400, f"Kalitga o\u02bbxshamaydi: «{wrong[0][:6]}…». Google AI Studio\u02bcdan to\u02bbliq nusxalang.")
    await asyncio.to_thread(save_env, "GEMINI_API_KEY", ",".join(keys))
    settings.GEMINI_API_KEY = ",".join(keys)
    return _state()


# ====================================================================== dasturni to'xtatish
@router.post("/api/stop", status_code=202)
async def api_stop(request: Request):
    server = getattr(request.app.state, "server", None)            # yurgiz.py qo'yadi
    if server is None:
        raise HTTPException(409, "Dastur Terminal orqali ochilgan: uni o\u02bbsha oynada to\u02bbxtating.")
    asyncio.get_running_loop().call_later(0.4, setattr, server, "should_exit", True)      # avval javob yetib borsin
    return {"stopping": True}
