"""Oʻzbek Ovoz ni oʻz kompyuterida ishlatish (Mac, Windows, Linux). Ish stolidagi belgi ham shu faylni ochadi.

    python yurgiz.py          fonda yoqadi va brauzerda ochadi; yoqilgan boʻlsa, faqat ochadi
    python yurgiz.py toxta    toʻxtatadi
    python yurgiz.py server   serverning oʻzi, shu oynada (Ctrl+C toʻxtatadi)

Server faqat shu kompyuterning oʻzini tinglaydi (127.0.0.1): tarmoqqa ham, internetga ham port ochilmaydi.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLACE, LOG = HERE / "data" / "yurgiz.json", HERE / "ozbek-ovoz.log"
MARK = hashlib.sha256(str(HERE).encode()).hexdigest()[:12]           # portda aynan shu papkadagi dastur turibdimi
PORTS, WAIT = range(8000, 8020), 120
WINDOWS = os.name == "nt"
_web = urllib.request.build_opener(urllib.request.ProxyHandler({}))    # tizimdagi proksi localhost ga aralashmasin


def ask(port: int, path: str, method: str = "GET") -> dict | None:
    try:
        with _web.open(urllib.request.Request(f"http://127.0.0.1:{port}{path}", method=method), timeout=2) as res:
            return json.loads(res.read() or b"{}")
    except (OSError, ValueError):
        return None


def ours(port: int) -> bool:
    return (ask(port, "/healthz") or {}).get("home") == MARK


def place() -> dict:
    try:
        row = json.loads(PLACE.read_text(encoding="utf-8"))
        return row if isinstance(row.get("port"), int) else {}
    except (OSError, ValueError, AttributeError):
        return {}


def running() -> int | None:
    port = place().get("port")
    return port if port and ours(port) else None


def free_port() -> int:
    """Oxirgi safargi port (telefon manzili shunga ulangan), band boʻlsa keyingi boʻshi."""
    for port in dict.fromkeys([place().get("port") or PORTS[0], *PORTS]):
        with socket.socket() as s:
            if not WINDOWS:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                with socket.socket() as probe:                        # boshqa dastur hamma manzilda tinglayotgan boʻlishi mumkin
                    probe.settimeout(0.3)
                    if probe.connect_ex(("127.0.0.1", port)):
                        return port
            except OSError:
                continue
    fail(f"{PORTS[0]}-{PORTS[-1]} portlarning hammasi band. Kompyuterni qayta yoqib, yana oching.")


def fail(text: str):
    """Belgidan ochilganda ham koʻrinsin: Mac'da bu matnni belgining oʻzi oynada chiqaradi, Windows'da oynani biz ochamiz."""
    if WINDOWS and sys.executable.lower().endswith("pythonw.exe"):
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, "O'zbek Ovoz", 0x10)
    elif sys.stderr:
        print(text, file=sys.stderr)
    raise SystemExit(1)


def last_words() -> str:
    try:
        lines = [x.strip() for x in LOG.read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()]
    except OSError:
        return ""
    return lines[-1][:300] if lines else ""


def start() -> int:
    port = running()
    if port:
        return port
    port = free_port()
    PLACE.parent.mkdir(parents=True, exist_ok=True)
    if LOG.exists() and LOG.stat().st_size > 2_000_000:
        LOG.unlink()
    apart = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {"start_new_session": True}
    with open(LOG, "ab") as log:
        proc = subprocess.Popen([sys.executable, str(HERE / "yurgiz.py"), "server", str(port)], cwd=HERE, stdin=subprocess.DEVNULL,
                                stdout=log, stderr=log, **apart)
    PLACE.write_text(json.dumps({"port": port, "pid": proc.pid}), encoding="utf-8")
    end = time.monotonic() + WAIT
    while time.monotonic() < end:
        if ours(port):
            return port
        if proc.poll() is not None:
            fail(f"Dastur ochilmadi. Sababi: {last_words() or 'nomaʼlum'}\n\nBatafsil: {LOG}")
        time.sleep(0.3)
    fail(f"Dastur {WAIT} soniyada ochilmadi. Yana bir marta oching. Batafsil: {LOG}")


def stop() -> bool:
    port = running()
    if not port:
        return False
    if ask(port, "/api/stop", "POST") is None:                         # parol qoʻyilgan: jarayonning oʻzini toʻxtatamiz
        try:
            os.kill(place()["pid"], signal.SIGTERM)
        except (OSError, KeyError):
            pass
    end = time.monotonic() + 20
    while time.monotonic() < end and ours(port):
        time.sleep(0.2)
    return not ours(port)


def ffmpeg() -> str | None:
    """Kutubxona bilan kelgan (sinalgan) ffmpeg, boʻlmasa tizimdagisi."""
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        return shutil.which("ffmpeg")


def server(port: int) -> None:
    os.chdir(HERE)
    sys.path.insert(0, str(HERE))
    if sys.stdout is None or sys.stderr is None:                       # Windows, oynasiz (pythonw)
        sys.stdout = sys.stderr = open(LOG, "a", encoding="utf-8", buffering=1)
    os.environ.setdefault("PERSONAL", "true")
    os.environ.pop("GEMINI_API_KEY", None)                             # faqat saytda yozilgan kalit: boshqa dasturning (balki pullik) kaliti sarflanmasin
    PLACE.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        PLACE.parent.chmod(0o700)                                      # kompyuterdagi boshqa foydalanuvchi matn va audiolarni oʻqiy olmasin
    if not os.environ.get("FFMPEG_BIN") and (tool := ffmpeg()):
        os.environ["FFMPEG_BIN"] = tool
    import uvicorn

    from app.main import app
    app.state.server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, timeout_graceful_shutdown=5, access_log=False))
    app.state.server.run()


def main(args: list[str]) -> None:
    what = args[0] if args else "och"
    for stream in (sys.stdout, sys.stderr):                            # eski Windows oynasi ʻ belgisida toʻxtab qolmasin
        if stream and what != "server":
            stream.reconfigure(errors="replace")
    if what == "server":
        port = int(args[1]) if len(args) > 1 else free_port()
        if len(args) < 2:
            print(f"Oʻzbek Ovoz: http://localhost:{port}  (toʻxtatish: Ctrl+C)")
        server(port)
    elif what == "toxta":
        print("Toʻxtatildi." if stop() else "Dastur yoqilmagan edi.")
    elif what in ("och", "yoq"):                                      # yoq: brauzersiz (oʻrnatish dasturi va sinov uchun)
        port = start()
        if sys.stdout:
            print(f"Oʻzbek Ovoz ishlayapti: http://localhost:{port}")
        if what == "och":
            webbrowser.open(f"http://localhost:{port}")
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
