"""Telefondan ulanish: Tailscale Serve orqali, faqat shu kompyuter egasining qurilmalariga.

Internetga port ochilmaydi. Tailscale kompyuter va telefonni yopiq tarmoqqa ulaydi, Serve esa saytni shu tarmoq ichida
https://<kompyuter>.<tarmoq>.ts.net manzilida beradi va har bir so'rovga kim kirganini yozib qo'yadi
(Tailscale-User-Login; mehmon yuborgan shunday sarlavhani o'zi o'chiradi). Biz faqat egasining akkauntini kiritamiz.
Buyruq ham, sozlama ham faqat foydalanuvchi tugmani bosganda ishlaydi.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
from pathlib import Path

from .config import settings

log = logging.getLogger("ozbek-ovoz.telefon")
PORTS = (443, 8443, 10000)
PLACES = ("/Applications/Tailscale.app/Contents/MacOS/Tailscale", "/usr/local/bin/tailscale", "/opt/homebrew/bin/tailscale",
          r"C:\Program Files\Tailscale\tailscale.exe")
_link: dict = {}                       # yoqilgan manzil: {"name", "port", "login", "target"}; target - saytning o'sha paytdagi porti
_read = False


class PhoneError(RuntimeError):
    pass


def _file() -> Path:
    return settings.DATA_DIR / "telefon.json"


def link() -> dict:
    """Yoqilgan manzil yoki bo'sh lug'at. Dastur qayta ochilganda ham esda qoladi."""
    global _link, _read
    if not _read:
        _read = True
        try:
            row = json.loads(_file().read_text(encoding="utf-8"))
            _link = row if isinstance(row, dict) and row.get("name") and row.get("login") else {}
        except (OSError, ValueError):
            _link = {}
    return _link


def _keep(row: dict) -> None:
    global _link, _read
    _link, _read = row, True
    if row:
        _file().parent.mkdir(parents=True, exist_ok=True)
        _file().write_text(json.dumps(row), encoding="utf-8")
    else:
        _file().unlink(missing_ok=True)


def tool() -> str | None:
    return shutil.which("tailscale") or next((p for p in PLACES if os.path.isfile(p)), None)


def call(*args: str, timeout: float = 10) -> tuple[int | None, str]:
    """Tailscale buyrug'i. Kod None bo'lsa, buyruq javob kutib qolgan (masalan, brauzerda ruxsat so'rayapti)."""
    exe = tool()
    if not exe:
        raise PhoneError("Tailscale topilmadi.")
    extra = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    proc = subprocess.Popen([exe, *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            env={**os.environ, "TAILSCALE_BE_CLI": "1"}, encoding="utf-8", errors="replace", **extra)
    try:
        out = proc.communicate(timeout=timeout)[0]
        return proc.returncode, out
    except subprocess.TimeoutExpired:
        proc.kill()
        return None, proc.communicate()[0] or ""


def _json(*args: str) -> dict:
    code, out = call(*args)
    try:
        row = json.loads(out[out.index("{"):]) if "{" in out else {}
    except ValueError:
        row = {}
    if code != 0 and not row:
        log.warning("tailscale %s: %s %s", " ".join(args), code, out.strip()[-200:])
        raise PhoneError("Tailscale javob bermadi. Tailscale dasturini ochib, qayta urinib ko\u02bbring.")
    return row if isinstance(row, dict) else {}


def me() -> dict:
    """Shu kompyuter: {"step": "ornatish" | "kirish" | "tayyor", "name", "login"}."""
    if not tool():
        return {"step": "ornatish"}
    try:
        row = _json("status", "--json", "--peers=false")
    except PhoneError:                                         # dastur o'rnatilgan, lekin ochilmagan
        return {"step": "kirish"}
    self_ = row.get("Self") or {}
    name = str(self_.get("DNSName") or "").rstrip(".").lower()
    login = str(((row.get("User") or {}).get(str(self_.get("UserID"))) or {}).get("LoginName") or "")
    if row.get("BackendState") != "Running" or not name or not login or self_.get("Tags"):
        return {"step": "kirish"}
    return {"step": "tayyor", "name": name, "login": login}


def _ours(config: dict, name: str, https: int, port: int) -> bool:
    """Shu portda aynan bizning sayt turibdimi (egasining boshqa Serve sozlamasiga tegmaymiz)."""
    handlers = (((config.get("Web") or {}).get(f"{name}:{https}") or {}).get("Handlers") or {})
    return bool(re.fullmatch(rf"(http://)?(127\.0\.0\.1|localhost):{port}/?", str((handlers.get("/") or {}).get("Proxy") or "")))


def view(port: int) -> dict:
    """Sahifa uchun: qaysi qadamdamiz, yoqilgan bo'lsa manzil va QR."""
    now, on = me(), link()
    if now["step"] != "tayyor":
        return {"step": now["step"]}
    if not on or on["name"] != now["name"] or on["login"] != now["login"] \
            or not _ours(_json("serve", "status", "--json"), on["name"], on["port"], port):
        return {"step": "tayyor"}
    url = f"https://{on['name']}" + ("" if on["port"] == 443 else f":{on['port']}")
    return {"step": "yoqilgan", "url": url, "qr": qr(url)}


def qr(url: str) -> str:
    """Telefon kamerasi uchun kod (data: rasm). Kutubxona bo'lmasa, sahifada faqat manzil ko'rinadi."""
    try:
        import segno
    except ImportError:
        return ""
    return segno.make(url, error="m").svg_data_uri(scale=6, border=3, dark="#152043", light="#ffffff")


def turn_on(port: int) -> dict:
    now = me()
    if now["step"] != "tayyor":
        return now
    config, was = _json("serve", "status", "--json"), link().get("target") or port       # sayt porti o'zgargan bo'lsa, manzil o'zgarmaydi
    https = next((p for p in PORTS if _ours(config, now["name"], p, port) or _ours(config, now["name"], p, was)), None) \
        or next((p for p in PORTS if str(p) not in (config.get("TCP") or {})), None)
    if https is None:
        raise PhoneError("Tailscale Serve\u02bcda bo\u02bbsh port qolmagan (443, 8443, 10000).")
    if (config.get("AllowFunnel") or {}).get(f"{now['name']}:{https}"):
        raise PhoneError("Bu portda Tailscale Funnel yoqilgan: manzil internetga ochiq. Avval Funnel\u02bcni o\u02bbchiring.")
    code, out = call("serve", "--bg", "--yes", f"--https={https}", f"http://127.0.0.1:{port}", timeout=8)
    if not _ours(_json("serve", "status", "--json"), now["name"], https, port):
        allow = re.search(r"https://login\.tailscale\.com/\S+", out)
        if allow:                                              # egasi tarmog'ida HTTPS ni bir marta yoqishi kerak
            return {"step": "ruxsat", "url": allow[0]}
        log.warning("tailscale serve: %s %s", code, out.strip()[-300:])
        raise PhoneError("Tailscale manzilni yoqmadi: " + (out.strip().splitlines() or ["sabab aytilmadi"])[-1][:160])
    _keep({"name": now["name"], "port": https, "login": now["login"], "target": port})
    log.info("telefon uchun manzil yoqildi (%s-port)", https)
    return view(port)


def turn_off(port: int) -> dict:
    on = link()
    _keep({})                                                  # buyruq o'tmasa ham bu manzildan endi hech kim kira olmaydi
    if on and tool() and _ours(_json("serve", "status", "--json"), on["name"], on["port"], on.get("target") or port):
        call("serve", "--yes", f"--https={on['port']}", "off")
    return view(port)
