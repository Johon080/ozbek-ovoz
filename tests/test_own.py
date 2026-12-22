"""Shaxsiy kompyuterdagi nusxa: begona manzil va sahifalar rad etiladi, telefon faqat Tailscale orqali va faqat egasiga ochiladi."""
from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import yurgiz
from app import own, phone
from app.config import BASE_DIR, Settings, settings
from app.main import app

ME, OTHER = "men@misol.uz", "begona@misol.uz"
NAME = "uymac.tarmoq.ts.net"


@pytest.fixture
def mine(monkeypatch, tmp_path):
    """Shaxsiy nusxa; manzil http://localhost:8000."""
    monkeypatch.setattr(settings, "PERSONAL", True)
    monkeypatch.setattr(phone, "_file", lambda: tmp_path / "telefon.json")
    monkeypatch.setattr(phone, "_link", {})
    monkeypatch.setattr(phone, "_read", True)
    with TestClient(app, base_url="http://localhost:8000") as client:
        yield client


@pytest.fixture
def linked(mine, monkeypatch):
    monkeypatch.setattr(phone, "_link", {"name": NAME, "port": 443, "login": ME, "target": 8000})
    return mine


# ====================================================================== manzil va so'rov manbasi
@pytest.mark.parametrize("host", ["localhost:8000", "127.0.0.1:8000", "[::1]:8000", "LOCALHOST:8000"])
def test_own_addresses_open(mine, host):
    assert mine.get("/", headers={"host": host}).status_code == 200
    assert mine.get("/api/status", headers={"host": host}).status_code == 200


@pytest.mark.parametrize("host", ["yovuz.uz", "localhost.yovuz.uz", "127.0.0.1.nip.io:8000", "192.168.1.7:8000", NAME, "", "localhost@yovuz.uz"])
def test_foreign_host_is_refused(mine, host):
    """DNS rebinding: begona domen 127.0.0.1 ga yo'naltirilsa ham hech narsa bermaymiz."""
    for path in ("/", "/api/status", "/static/app.js", "/healthz"):
        r = mine.get(path, headers={"host": host})
        assert r.status_code == 403 and "manzil" in r.json()["detail"], (host, path)


@pytest.mark.parametrize("headers", [
    {"sec-fetch-site": "cross-site"}, {"sec-fetch-site": "same-site"}, {"origin": "https://yovuz.uz"}, {"origin": "null"},
    {"origin": "http://localhost:3000"}, {"sec-fetch-site": "cross-site", "origin": "http://localhost:8000"}])
def test_other_sites_cannot_use_the_api(mine, headers):
    """Brauzerda ochilgan begona sahifa localhost ga so'rov yuborsa, bajarilmaydi."""
    assert mine.post("/api/check", json={"text": "salom"}, headers=headers).status_code == 403
    assert mine.post("/api/stop", headers=headers).status_code == 403
    assert mine.get("/api/keys", headers=headers).status_code == 403


def test_own_page_and_programs_can_use_the_api(mine):
    for headers in ({}, {"sec-fetch-site": "same-origin", "origin": "http://localhost:8000"}, {"sec-fetch-site": "none"}):
        assert mine.post("/api/check", json={"text": "salom"}, headers=headers).status_code == 200
    # havola orqali kirish (boshqa saytdan bosilgan) sahifani va faylni ochadi, lekin hech narsani o'zgartirmaydi
    assert mine.get("/", headers={"sec-fetch-site": "cross-site", "sec-fetch-mode": "navigate"}).status_code == 200


def test_tunnel_needs_a_password(mine, monkeypatch):
    """Egasi o'zi ngrok yoki boshqa tunnel qo'ysa: parolsiz ochilmaydi."""
    for name in ("x-forwarded-for", "forwarded", "x-real-ip", "cf-connecting-ip", "x-forwarded-host"):
        r = mine.get("/", headers={name: "203.0.113.5"})
        assert r.status_code == 403 and "ADMIN_PASSWORD" in r.json()["detail"], name
    monkeypatch.setattr(settings, "PUBLIC_URL", "https://ovoz.misol.uz")
    assert mine.get("/", headers={"host": "ovoz.misol.uz"}).status_code == 403
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", "uzun-parol")
    assert mine.get("/", headers={"host": "ovoz.misol.uz"}).status_code == 401
    assert mine.get("/", headers={"host": "ovoz.misol.uz"}, auth=("admin", "uzun-parol")).status_code == 200


def test_websocket_from_a_foreign_page_is_refused(mine):
    from starlette.websockets import WebSocketDisconnect
    for headers in ({"host": "yovuz.uz"}, {"origin": "https://yovuz.uz"}):
        with pytest.raises(WebSocketDisconnect) as e, mine.websocket_connect("/ws/agent", headers=headers):
            pass
        assert e.value.code == 1008


def test_public_site_is_not_affected():
    """Umumiy saytda (Railway) bu tekshiruv yo'q va shaxsiy bo'lim yopiq."""
    assert not settings.PERSONAL
    with TestClient(app, base_url="https://ovoz.misol.uz") as client:
        assert client.get("/", headers={"x-forwarded-for": "203.0.113.5", "sec-fetch-site": "cross-site"}).status_code == 200
        for method, path in (("GET", "/api/phone"), ("GET", "/api/keys"), ("POST", "/api/keys"), ("POST", "/api/stop"), ("POST", "/api/phone")):
            assert client.request(method, path, json={"on": True, "keys": ""}).status_code == 404, path
        assert "home" not in client.get("/healthz").json()


def test_visitors_cannot_touch_model_files(monkeypatch):
    """Gapiring umumiy saytda yoqilsa ham, mehmon modelni yuklay yoki o'chira olmaydi."""
    with TestClient(app) as client:
        assert client.get("/api/models").status_code == 200
        assert client.post("/api/models/tez").status_code == 403
        assert client.delete("/api/models/tez").status_code == 403
        monkeypatch.setattr(settings, "ADMIN_PASSWORD", "uzun-parol")
        assert client.delete("/api/models/tez").status_code == 401
        assert client.delete("/api/models/tez", auth=("admin", "uzun-parol")).status_code == 200


# ====================================================================== telefon
def test_only_the_owner_enters_from_the_phone(linked):
    host = {"host": NAME}
    assert linked.get("/", headers={**host, "tailscale-user-login": ME, "x-forwarded-for": "100.64.0.2"}).status_code == 200
    ok = linked.post("/api/check", json={"text": "salom"}, headers={**host, "tailscale-user-login": ME, "origin": f"https://{NAME}", "sec-fetch-site": "same-origin"})
    assert ok.status_code == 200
    for bad in ({}, {"tailscale-user-login": OTHER}, {"tailscale-user-login": ""}, {"tailscale-user-login": ME, "tailscale-funnel-request": "?1"},
                {"tailscale-user-login": ME.upper()}):
        r = linked.get("/api/history", headers={**host, **bad})
        assert r.status_code == 403 and "egasining" in r.json()["detail"], bad


def test_phone_cannot_manage_the_computer(linked):
    """Kalitlar, telefon sozlamasi va dasturni to'xtatish faqat kompyuterning o'zida."""
    h = {"host": NAME, "tailscale-user-login": ME}
    for method, path in (("GET", "/api/keys"), ("POST", "/api/keys"), ("GET", "/api/phone"), ("POST", "/api/phone"), ("POST", "/api/stop")):
        assert linked.request(method, path, headers=h, json={"on": False, "keys": ""}).status_code == 403, path


class Tail:
    """Soxta `tailscale`: haqiqiy dastur javoblariga o'xshash JSON (haqiqiysi bilan sinov alohida o'tkazilgan)."""

    def __init__(self, state="Running", tags=None, serve=None, allow=True, funnel=False):
        self.state, self.tags, self.web, self.allow, self.funnel, self.log = state, tags, dict(serve or {}), allow, funnel, []

    def __call__(self, *args, timeout=10):
        self.log.append(args)
        if args[0] == "status":
            return 0, json.dumps({"BackendState": self.state, "Self": {"DNSName": f"UyMac.tarmoq.ts.net.", "UserID": 7, "Tags": self.tags},
                                  "User": {"7": {"LoginName": ME}}})
        if args[:2] == ("serve", "status"):
            row = {"TCP": {p: {"HTTPS": True} for p in self.web},
                   "Web": {f"{NAME}:{p}": {"Handlers": {"/": {"Proxy": to}}} for p, to in self.web.items()}}
            return 0, "# ogohlantirish qatori\n" + json.dumps({**row, "AllowFunnel": {f"{NAME}:443": True}} if self.funnel else row)
        port = next(a for a in args if a.startswith("--https=")).split("=")[1]
        if args[-1] == "off":
            self.web.pop(port, None)
            return 0, ""
        if not self.allow:
            return None, "Serve is not enabled on your tailnet.\nTo enable, visit:\n\n         https://login.tailscale.com/f/serve?node=abc\n"
        self.web[port] = args[-1]
        return 0, ""


@pytest.fixture
def tail(mine, monkeypatch):
    def use(**kw):
        fake = Tail(**kw)
        monkeypatch.setattr(phone, "tool", lambda: "/bin/tailscale")
        monkeypatch.setattr(phone, "call", fake)
        return fake
    return use


def switch(client, on):
    return client.post("/api/phone", json={"on": on})


def test_phone_steps_before_tailscale_is_ready(mine, tail, monkeypatch):
    monkeypatch.setattr(phone, "tool", lambda: None)
    assert mine.get("/api/phone").json() == {"step": "ornatish"}
    for kw in ({"state": "NeedsLogin"}, {"state": "Stopped"}, {"tags": ["tag:server"]}):
        fake = tail(**kw)
        assert mine.get("/api/phone").json() == {"step": "kirish"}, kw
        assert switch(mine, True).json()["step"] == "kirish" and all(a[0] == "status" for a in fake.log)
    assert phone.link() == {}


def test_phone_on_and_off(mine, tail, tmp_path):
    fake = tail()
    assert mine.get("/api/phone").json() == {"step": "tayyor"}
    st = switch(mine, True).json()
    assert st["step"] == "yoqilgan" and st["url"] == f"https://{NAME}"
    assert json.loads((tmp_path / "telefon.json").read_text(encoding="utf-8")) == {"name": NAME, "port": 443, "login": ME, "target": 8000}
    assert ("serve", "--bg", "--yes", "--https=443", "http://127.0.0.1:8000") in fake.log
    assert mine.get("/", headers={"host": NAME, "tailscale-user-login": ME}).status_code == 200
    assert switch(mine, False).json() == {"step": "tayyor"}
    assert not fake.web and not (tmp_path / "telefon.json").exists()
    assert mine.get("/", headers={"host": NAME, "tailscale-user-login": ME}).status_code == 403


def test_owner_other_serve_settings_are_left_alone(mine, tail):
    fake = tail(serve={"443": "http://127.0.0.1:3000"})
    assert switch(mine, True).json()["url"] == f"https://{NAME}:8443"
    switch(mine, False)
    assert fake.web == {"443": "http://127.0.0.1:3000"}
    full = tail(serve={"443": "http://127.0.0.1:1", "8443": "http://127.0.0.1:2", "10000": "http://127.0.0.1:3"})
    assert switch(mine, True).status_code == 409 and len(full.web) == 3


def test_phone_address_follows_the_new_site_port(mine, tail, monkeypatch):
    """Port band bo'lib, sayt 8001 da ochilsa: telefondagi manzil o'zgarmaydi, faqat yo'nalishi yangilanadi."""
    fake = tail(serve={"443": "http://127.0.0.1:8000"})
    monkeypatch.setattr(phone, "_link", {"name": NAME, "port": 443, "login": ME, "target": 8000})
    assert phone.view(8001) == {"step": "tayyor"}
    assert phone.turn_on(8001)["url"] == f"https://{NAME}" and fake.web == {"443": "http://127.0.0.1:8001"}


def test_phone_refuses_a_public_address(mine, tail):
    """Funnel yoqilgan port internetga ochiq: u yerda sayt yoqilmaydi."""
    fake = tail(serve={"443": "http://127.0.0.1:8000"}, funnel=True)
    r = switch(mine, True)
    assert r.status_code == 409 and "Funnel" in r.json()["detail"] and phone.link() == {}
    assert not any("--bg" in a for a in fake.log)


def test_phone_shows_the_permission_page(mine, tail):
    tail(allow=False)
    assert switch(mine, True).json() == {"step": "ruxsat", "url": "https://login.tailscale.com/f/serve?node=abc"}
    assert phone.link() == {}


def test_phone_call_returns_when_tailscale_waits(monkeypatch, tmp_path):
    tool = tmp_path / "tailscale"
    tool.write_text("#!/bin/sh\necho kutyapman $TAILSCALE_BE_CLI\nexec sleep 30\n", encoding="utf-8")
    tool.chmod(0o755)
    monkeypatch.setattr(phone, "tool", lambda: str(tool))
    code, out = phone.call("serve", timeout=0.5)
    assert code is None and out == "kutyapman 1\n"


def test_link_survives_a_restart_and_bad_file(monkeypatch, tmp_path):
    monkeypatch.setattr(phone, "_file", lambda: tmp_path / "telefon.json")
    phone._keep({"name": NAME, "port": 443, "login": ME, "target": 8000})
    monkeypatch.setattr(phone, "_read", False)
    assert phone.link()["login"] == ME
    for bad in ("", "[]", '{"name": "x"}', "\x00"):
        (tmp_path / "telefon.json").write_text(bad, encoding="utf-8")
        monkeypatch.setattr(phone, "_read", False)
        assert phone.link() == {}, bad
    monkeypatch.setattr(phone, "_link", {})


# ====================================================================== kalitlar
KEY_A, KEY_B = "AIzaSy" + "a" * 33, "AQ." + "b" * 47


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.setattr(own, "BASE_DIR", tmp_path)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    return tmp_path / ".env"


def test_keys_are_saved_only_in_the_env_file(mine, env):
    env.write_text("# izoh\nGEMINI_API_KEY=eski\nADMIN_PASSWORD=\nGEMINI_API_KEY=takror\n", encoding="utf-8")
    r = mine.post("/api/keys", json={"keys": f"{KEY_A}\n{KEY_B}, {KEY_A}"})
    assert r.json() == {"count": 2, "ends": ["aaaa", "bbbb"]} and KEY_A not in r.text
    assert env.read_text(encoding="utf-8") == f"# izoh\nGEMINI_API_KEY={KEY_A},{KEY_B}\nADMIN_PASSWORD=\n"
    assert stat.S_IMODE(env.stat().st_mode) == 0o600 and os.listdir(env.parent) == [".env"]
    assert mine.get("/api/keys").json()["count"] == 2
    google = next(e for e in mine.get("/api/status").json()["engines"] if e["name"] == "gemini")
    assert google["available"]                                          # qayta ochmasdan ishlaydi
    assert mine.post("/api/keys", json={"keys": ""}).json() == {"count": 0, "ends": []}
    assert not next(e for e in mine.get("/api/status").json()["engines"] if e["name"] == "gemini")["available"]


@pytest.mark.parametrize("bad", ["qisqa", KEY_A + "\nADMIN_PASSWORD=x", KEY_A + "$(id)", "a" * 201, "kalit " + KEY_A])
def test_wrong_keys_change_nothing(mine, env, bad):
    env.write_text("GEMINI_API_KEY=eski\n", encoding="utf-8")
    assert mine.post("/api/keys", json={"keys": bad}).status_code == 400
    assert env.read_text(encoding="utf-8") == "GEMINI_API_KEY=eski\n"


# ====================================================================== to'xtatish va ishga tushirish
def test_stop_button(mine, monkeypatch):
    monkeypatch.delattr(app.state, "server", raising=False)
    assert mine.post("/api/stop").status_code == 409
    server = SimpleNamespace(should_exit=False)
    monkeypatch.setattr(app.state, "server", server, raising=False)
    assert mine.post("/api/stop").status_code == 202
    for _ in range(40):
        if server.should_exit:
            break
        mine.portal.call(__import__("asyncio").sleep, 0.05)
    assert server.should_exit


def test_health_tells_which_folder_it_is(mine):
    assert mine.get("/healthz").json()["home"] == yurgiz.MARK


def test_personal_defaults(monkeypatch):
    for name in ("PERSONAL", "ENABLED_ENGINES", "WAV_MINUTES", "RENDER_KEEP_DAYS", "RENDER_STORE_MB"):
        monkeypatch.delenv(name, raising=False)
    public = Settings()
    monkeypatch.setenv("PERSONAL", "true")
    own_ = Settings()
    assert not public.PERSONAL and own_.PERSONAL
    assert own_.WAV_MINUTES > public.WAV_MINUTES and own_.RENDER_STORE_MB > public.RENDER_STORE_MB
    assert own_.ENABLED_ENGINES == "gapiring,gemini"                    # pullik tizim o'zi yoqilib qolmaydi


def test_service_worker_is_served_from_the_root(mine):
    r = mine.get("/sw.js")
    assert r.status_code == 200 and "javascript" in r.headers["content-type"] and r.headers["cache-control"] == "no-cache"
    assert "/api/" not in r.text


def test_launcher_ignores_someone_else_on_the_port(monkeypatch, tmp_path):
    import http.server
    import threading

    class Other(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.end_headers(); self.wfile.write(b'{"ok": true, "version": "2.0"}')

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), Other)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    try:
        monkeypatch.setattr(yurgiz, "PLACE", tmp_path / "yurgiz.json")
        assert yurgiz.running() is None
        yurgiz.PLACE.write_text(json.dumps({"port": port}), encoding="utf-8")
        assert not yurgiz.ours(port) and yurgiz.running() is None       # eski nusxa yoki boshqa dastur
        assert yurgiz.free_port() != port and not yurgiz.stop()
        for bad in ("", "[]", '{"port": "8000"}'):
            yurgiz.PLACE.write_text(bad, encoding="utf-8")
            assert yurgiz.running() is None, bad
    finally:
        srv.shutdown()


def test_lock_file_matches_the_requirements():
    """requirements-lokal.lock o'rnatiladi: unda hamma kerakli kutubxona aniq versiyasi bilan bo'lishi shart."""
    import re
    names = lambda f: {re.split(r"[\[=<>;! ]", x)[0].lower(): x for x in (BASE_DIR / f).read_text(encoding="utf-8").splitlines() if x and not x.startswith("#")}
    lock = names("requirements-lokal.lock")
    for f in ("requirements.txt", "requirements-lokal.txt"):
        for name, line in names(f).items():
            assert name in lock and "==" in lock[name], (f, name)
            if "==" in line:
                assert lock[name].partition(";")[0].strip() == line.strip()


def test_install_scripts_are_well_formed():
    for f in ("ornat.sh", "start-mac.command"):
        assert subprocess.run(["bash", "-n", str(BASE_DIR / f)]).returncode == 0
    ps1 = (BASE_DIR / "ornat.ps1").read_bytes()
    assert not [b for b in ps1 if b > 126], "ornat.ps1 da faqat oddiy belgilar bo'lsin: eski PowerShell boshqasini buzadi"
    assert sys.version_info >= (3, 12)


def test_own_server_ignores_keys_of_other_programs(monkeypatch, tmp_path):
    """Tizimda boshqa dastur uchun qo'yilgan (balki pullik) Google kaliti bilinmay sarflanmaydi; data papkasi egasidan boshqaga yopiq."""
    import uvicorn
    ran = []
    monkeypatch.setattr(uvicorn, "Server", lambda config: type("S", (), {"run": lambda self: ran.append((config.host, config.port))})())
    monkeypatch.setattr(yurgiz, "PLACE", tmp_path / "data" / "yurgiz.json")
    monkeypatch.setenv("GEMINI_API_KEY", "boshqa-dastur-kaliti")
    monkeypatch.setenv("PERSONAL", "true")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "path", list(sys.path))
    yurgiz.server(8019)
    assert ran == [("127.0.0.1", 8019)] and "GEMINI_API_KEY" not in os.environ
    assert os.name == "nt" or (tmp_path / "data").stat().st_mode & 0o077 == 0
