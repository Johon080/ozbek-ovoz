"""Sahifalar, xato sahifalari, hajm chegarasi, kesh va himoya sarlavhalari."""
import re

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app import web
from app.config import settings


@pytest.fixture
def client():
    with TestClient(main.app, raise_server_exceptions=False) as c:
        yield c


BROWSER = {"Accept": "text/html,application/xhtml+xml"}


def test_pages_have_versioned_files_and_headers(client):
    r = client.get("/", headers=BROWSER)
    links = re.findall(r'/static/[\w./-]+\.(?:js|css)(\?v=[0-9a-f]{10})?', r.text)
    assert r.status_code == 200 and links and all(links)
    assert r.headers["cache-control"] == "no-cache" and r.headers["x-frame-options"] == "SAMEORIGIN"
    assert "frame-ancestors 'self'" in r.headers["content-security-policy"]
    assert r.headers["x-content-type-options"] == "nosniff"
    url = re.search(r'/static/style\.css\?v=[0-9a-f]+', r.text)[0]
    assert "immutable" in client.get(url).headers["cache-control"]
    assert "immutable" not in client.get("/static/style.css").headers["cache-control"]
    assert client.get("/api/status").headers["cache-control"] == "no-store"


def test_no_inline_scripts_that_the_policy_would_block():
    for f in web.STATIC.glob("*.html"):
        text = f.read_text(encoding="utf-8")
        assert not re.search(r"<script(?![^>]*\bsrc=)", text), f.name
        assert not re.search(r"\son\w+=[\"']", text), f.name


def test_head_request_for_link_preview(client):
    r = client.head("/")
    assert r.status_code == 200 and r.content == b"" and r.headers["content-type"].startswith("text/html")


def test_unknown_page_is_friendly(client):
    r = client.get("/yoq-sahifa", headers=BROWSER)
    assert r.status_code == 404 and r.headers["content-type"].startswith("text/html")
    assert "Sahifa topilmadi" in r.text and 'href="/"' in r.text and "Not Found" not in r.text
    r = client.get("/api/yoq", headers=BROWSER)
    assert r.status_code == 404 and "Not Found" not in r.json()["detail"]
    assert client.put("/api/status").status_code == 405


def test_error_text_is_escaped(client, monkeypatch):
    r = web.page("xato.html", title="X", text="<script>alert(1)</script>")
    assert b"<script>alert" not in r.body and b"&lt;script&gt;" in r.body


def test_server_error_has_code_not_details(client, monkeypatch):
    def broken(*a, **k):
        raise RuntimeError("maxfiy yo'l /data/kalit")
    monkeypatch.setattr(main, "features", broken)
    r = client.get("/api/status")
    assert r.status_code == 500 and re.search(r"Xato kodi: [0-9a-f]{6}", r.json()["detail"])
    assert "maxfiy" not in r.text and "RuntimeError" not in r.text


def test_validation_errors_in_uzbek(client):
    r = client.post("/api/tts", json={"speed": 9})
    assert r.status_code == 422
    assert "matn: kiritilmagan" in r.json()["detail"] and "tezlik: 2.0 dan oshmasin" in r.json()["detail"]
    assert r.json()["errors"]


def test_big_body_is_refused_early(client):
    r = client.post("/api/tts", content=b"x" * (web.DEFAULT_BODY_LIMIT + 1), headers={"Content-Type": "application/json"})
    assert r.status_code == 413 and "MB" in r.json()["detail"]

    def pieces():                                  # hajmi aytilmagan so'rov
        for _ in range(web.DEFAULT_BODY_LIMIT // 65536 + 2):
            yield b"x" * 65536
    r = client.post("/api/tts", content=pieces(), headers={"Content-Type": "application/json"})
    assert r.status_code == 413


def test_agent_without_key_says_so(client, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    r = client.post("/api/agent/chat", json={"message": "salom"})
    assert r.status_code == 503 and "ulanmagan" in r.json()["detail"]
    assert client.get("/api/status").json()["features"] == {"studio": True, "agent": False, "calls": False, "clone": False}


def test_client_ip_on_railway(monkeypatch):
    """Railway'da X-Real-IP ga ishonamiz; boshqa joyda mehmon yozgan sarlavhaga ishonmaymiz."""
    from starlette.requests import Request
    req = Request({"type": "http", "headers": [(b"x-real-ip", b"1.2.3.4"), (b"x-forwarded-for", b"9.9.9.9")], "client": ("10.0.0.1", 1)})
    monkeypatch.delenv("RAILWAY_ENVIRONMENT_ID", raising=False)
    monkeypatch.delenv("RAILWAY_ENVIRONMENT", raising=False)
    assert web.client_ip(req) == "10.0.0.1"
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_ID", "x")
    assert web.client_ip(req) == "1.2.3.4"


def test_docs_need_login(client, monkeypatch):
    import base64
    assert client.get("/docs").status_code == 403
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", "p")
    head = {"Authorization": "Basic " + base64.b64encode(b"admin:p").decode()}
    assert client.get("/docs", headers=head).status_code == 200
    assert "/api/tts" in client.get("/openapi.json", headers=head).json()["paths"]
