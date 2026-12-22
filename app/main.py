"""O'zbek Ovoz 2.0 - FastAPI server.

- Ovoz studiyasi: emotsiyali, dialogli ovozlashtirish (MP3 + SRT), fon musiqasi, ovoz klonlash (rozilik bilan).
- Ovozli agent: sayt chati / vidjet va test sahifasi (Claude + tools).
- Telefon: Twilio yoki Asterisk orqali chiquvchi/kiruvchi qo'ng'iroqlar, kampaniyalar, natijalar.
"""
from __future__ import annotations

import asyncio
import base64
import csv
import hmac
import io
import ipaddress
import itertools
import json
import logging
import os
import re
import time
import uuid
import zipfile
from contextlib import asynccontextmanager
from datetime import date, datetime

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .agent.brain import AgentBrain
from .agent.scenarios import SCENARIOS, build_system_prompt, scenario_list
from .agent.session import GREETING_EVENT, CallSession
from .agent.tools import ToolContext, tool_schemas
from .audio import AudioError, decode_to_pcm, encode_wav
from .config import BASE_DIR, settings
from .db import DB, normalize_phone, now_iso
from .emotions import EMOTIONS, catalog, strip_tags
from .stt import STTError, get_stt, stt_available
from .telephony import asterisk, twilio
from .telephony.scheduler import RETRY_OUTCOMES, Dialer, place_call, schedule_retry, telephony_configured
from .web import client_ip, install, page, read_limited
from .tts import ALL_ENGINES, DEFAULT_ENGINE, ENGINES, TTSError, close_http, get_engine, render_script

log = logging.getLogger("ozbek-ovoz")
STATIC = BASE_DIR / "static"
VERSION = "2.0"

CONSENT_TEXT = ("Men, {by}, \"{name}\" ovozining egasi ekanligimni yoki egasining aniq roziligini olganimni "
                "tasdiqlayman. Bu ovoz faqat egasi rozi bo'lgan maqsadlarda ishlatiladi. Sana: {date}.")


# ====================================================================== holat
class WebChat:
    """Sayt chati yoki test sahifasidagi bitta suhbat."""

    def __init__(self, kind: str, scenario: str, *, channel: str = "web", name: str = "", phone: str = "",
                 vars: dict | None = None, instructions: str = ""):
        scenario = scenario if scenario in SCENARIOS else "maslahatchi"
        self.kind = kind
        self.channel = channel
        self.ctx = ToolContext(db=state.db, call_id="web-" + uuid.uuid4().hex[:12], channel=channel,
                               phone=normalize_phone(phone) if phone else "", name=name, scenario=scenario,
                               vars=vars or {})
        system = build_system_prompt(scenario, channel="phone" if channel == "phone" else "web",
                                     direction="outbound" if channel == "phone" else "inbound",
                                     phone=self.ctx.phone, name=name, vars=vars or {},
                                     campaign_instructions=instructions)
        self.brain = AgentBrain(system, tool_schemas(SCENARIOS[scenario]["tools"]), self.ctx)
        self.lock = asyncio.Lock()
        self.last = time.monotonic()
        self.turns = 0


class State:
    def __init__(self) -> None:
        self.db: DB | None = None
        self.dialer: Dialer | None = None
        self.audiosocket = None
        self.live: dict[str, CallSession] = {}
        self.chats: dict[str, WebChat] = {}


state = State()


def db() -> DB:
    assert state.db is not None
    return state.db


# ====================================================================== ishga tushirish
@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    for sub in ("", "renders", "music"):
        (settings.DATA_DIR / sub).mkdir(parents=True, exist_ok=True)
    state.db = DB(settings.DATA_DIR / "ozbek_ovoz.db")
    state.dialer = Dialer(state.db)
    if settings.DIALER_ENABLED:
        state.dialer.start()
    if settings.TELEPHONY == "asterisk":
        state.audiosocket = await asterisk.serve_audiosocket(make_asterisk_session, settings.AUDIOSOCKET_HOST,
                                                             settings.AUDIOSOCKET_PORT)
        log.info("AudioSocket server: %s:%s", settings.AUDIOSOCKET_HOST, settings.AUDIOSOCKET_PORT)
    if not auth_configured():
        log.warning("ADMIN_PASSWORD o'rnatilmagan: panel parolsiz ochiq, qo'ng'iroq va klonlash o'chiq. "
                    "Internetga chiqarishdan oldin .env da ADMIN_PASSWORD o'rnating.")
    try:
        yield
    finally:
        await state.dialer.stop()
        if state.audiosocket is not None:
            state.audiosocket.close()
        await close_http()


# API ro'yxati (/docs) hammaga ochiq emas: pastda, login bilan.
app = FastAPI(title="O'zbek Ovoz", version=VERSION, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
install(app)


@app.exception_handler(TTSError)
async def _tts_error(_: Request, exc: TTSError):
    return JSONResponse({"detail": str(exc)}, status_code=400)


@app.exception_handler(STTError)
async def _stt_error(_: Request, exc: STTError):
    return JSONResponse({"detail": str(exc)}, status_code=400)


@app.exception_handler(AudioError)
async def _audio_error(_: Request, exc: AudioError):
    return JSONResponse({"detail": f"Audio xatosi: {exc}"}, status_code=400)


# ====================================================================== himoya
def auth_configured() -> bool:
    return bool(settings.ADMIN_PASSWORD or settings.API_KEY)


def _same(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


def _credentials_ok(request: Request) -> bool:
    auth = request.headers.get("authorization", "")
    if settings.API_KEY:
        key = request.headers.get("x-api-key", "")
        if not key and auth.lower().startswith("bearer "):
            key = auth[7:].strip()
        if key and _same(key, settings.API_KEY):
            return True
    if settings.ADMIN_PASSWORD and auth.lower().startswith("basic "):
        try:
            _, _, pwd = base64.b64decode(auth[6:]).decode("utf-8").partition(":")
        except (ValueError, UnicodeDecodeError):
            return False
        return _same(pwd, settings.ADMIN_PASSWORD)
    return False


async def admin(request: Request) -> None:
    """Panel va API: parol o'rnatilgan bo'lsa, login (admin / ADMIN_PASSWORD) yoki X-API-Key kerak."""
    if not auth_configured() or _credentials_ok(request):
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
    if settings.API_KEY and not _same(request.query_params.get("key", ""), settings.API_KEY):
        raise HTTPException(403, "forbidden")


class RateLimiter:
    def __init__(self, limit: int, window: float = 60,
                 message: str = "Juda ko'p so'rov. Bir daqiqadan keyin urinib ko'ring."):
        self.limit = limit
        self.window = window
        self.message = message
        self.hits: dict[str, list[float]] = {}

    def check(self, key: str) -> None:
        now = time.monotonic()
        recent = [t for t in self.hits.get(key, []) if now - t < self.window]
        if len(recent) >= self.limit:
            raise HTTPException(429, self.message)
        recent.append(now)
        self.hits[key] = recent
        if len(self.hits) > 5000:
            for k in [k for k, v in self.hits.items() if not v or now - v[-1] > self.window]:
                self.hits.pop(k, None)


widget_limiter = RateLimiter(20)
# Umumiy chegara: IP manzilni almashtirib yuborilgan so'rovlar ham Claude xarajatini cheksiz oshira olmaydi.
widget_global_limiter = RateLimiter(settings.WIDGET_MAX_PER_HOUR, window=3600,
                                    message="Yordamchi hozir band. Birozdan keyin urinib ko'ring.")


# ====================================================================== sahifalar
@app.get("/", dependencies=[Depends(admin)], include_in_schema=False)
def page_studio(request: Request):
    return page("index.html", request)


@app.get("/agent", dependencies=[Depends(admin)], include_in_schema=False)
def page_agent(request: Request):
    return page("agent.html", request)


@app.get("/calls", dependencies=[Depends(admin)], include_in_schema=False)
def page_calls(request: Request):
    return page("calls.html", request)


@app.get("/widget", include_in_schema=False)
def page_widget(request: Request):
    if not settings.WIDGET_ENABLED:
        raise HTTPException(404, "Yordamchi bu saytda yoqilmagan.")
    return page("widget.html", request)


@app.get("/widget.js", include_in_schema=False)
def widget_js():
    if not settings.WIDGET_ENABLED:
        raise HTTPException(404, "Vidjet o'chirilgan")
    return FileResponse(STATIC / "widget.js", media_type="application/javascript")


app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/openapi.json", dependencies=[Depends(admin_strict)], include_in_schema=False)
def openapi_json():
    return app.openapi()


@app.get("/docs", dependencies=[Depends(admin_strict)], include_in_schema=False)
def api_docs():
    return get_swagger_ui_html(openapi_url="/openapi.json", title="O'zbek Ovoz API")


@app.get("/healthz", include_in_schema=False)
def healthz():
    return {"ok": True, "version": VERSION}


def agent_ready() -> bool:
    """Suhbatdosh agent uchun Claude kaliti bormi."""
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


async def need_agent() -> None:
    if not agent_ready():
        raise HTTPException(503, "Suhbatdosh agent hali ulanmagan. Ovoz studiyasi ishlayapti.")


def features() -> dict:
    """Saytda nima haqiqatan ishlaydi: sozlanmagan bo'limlar menyuda ko'rsatilmaydi."""
    cloner = ENGINES.get("elevenlabs")
    return {"studio": any(e.available() for e in ENGINES.values()), "agent": agent_ready(),
            "calls": auth_configured(), "clone": bool(auth_configured() and cloner and cloner.available())}


@app.get("/api/status", dependencies=[Depends(admin)])
async def api_status():
    return {
        "version": VERSION,
        "features": features(),
        "company": settings.COMPANY_NAME,
        "agent_name": settings.AGENT_NAME,
        "engines": [e.info() for e in ENGINES.values()],
        "stt": {"available": stt_available(), "engine": settings.CALL_STT_ENGINE},
        "claude": {"model": settings.AGENT_MODEL, "effort": settings.AGENT_EFFORT,
                   "key": agent_ready()},
        "telephony": {"mode": settings.TELEPHONY, "configured": telephony_configured(),
                      "hours": f"{settings.CALL_HOURS_START:02d}:00-{settings.CALL_HOURS_END:02d}:00",
                      "days": settings.CALL_DAYS, "timezone": settings.TIMEZONE,
                      "operator": bool(settings.OPERATOR_PHONE), "dialer": settings.DIALER_ENABLED},
        "call_tts": {"engine": settings.CALL_TTS_ENGINE, "voice": settings.CALL_TTS_VOICE},
        "widget": settings.WIDGET_ENABLED,
        "auth": auth_configured(),
        "emotions": catalog(),
        "scenarios": scenario_list(),
        "services": settings.BOOKING_SERVICES,
        "max_chars": settings.MAX_TTS_CHARS,
    }


# ====================================================================== ovoz studiyasi
RENDERS = lambda: settings.DATA_DIR / "renders"  # noqa: E731
MUSIC = lambda: settings.DATA_DIR / "music"  # noqa: E731
V1_STYLES = {"tabiiy": None, "oddiy": None, "diktor": "jiddiy", "reklama": "reklama", "hikoya": "hikoya", "tez": "tez"}


class TTSRequest(BaseModel):
    text: str = Field(..., description="O'zbekcha matn (lotin yoki kirill), emotsiya teglari bilan")
    engine: str = Field(DEFAULT_ENGINE, description="edge | gemini | elevenlabs | aisha")
    voice: str | None = Field(None, description="Ovoz id (bo'sh bo'lsa dvigatelning standart ovozi)")
    style: str | None = Field(None, description="Butun matn uchun emotsiya: xursand, reklama, pichirlab ...")
    speed: float = Field(1.0, ge=0.5, le=2.0)
    pitch: float = Field(0.0, ge=-6, le=6, description="Ovoz toni, yarim tonlarda: manfiy - yo'g'on, musbat - ingichka")
    dialog: bool = Field(False, description="'Ism: gap' qatorlari turli ovozlarda o'qiladi")
    speakers: dict[str, str] = Field(default_factory=dict, description="{ism: voice_id}")
    read_numbers: bool = True
    music_id: str | None = None
    music_volume: float = Field(0.25, ge=0.0, le=1.0)
    rate: str | None = Field(None, description="1-versiya bilan moslik: '+10%'")
    include_base64: bool = True


def _cleanup_renders(max_age_hours: float = 24) -> None:
    cutoff = time.time() - max_age_hours * 3600
    for f in RENDERS().glob("*"):
        try:
            if f.stat().st_mtime < cutoff:
                f.unlink()
        except OSError:
            pass


def _save_render(audio: bytes, srt: str | None = None) -> dict:
    _cleanup_renders()
    rid = uuid.uuid4().hex
    (RENDERS() / f"{rid}.mp3").write_bytes(audio)
    out = {"id": rid, "audio_url": f"/api/renders/{rid}.mp3"}
    if srt is not None:
        (RENDERS() / f"{rid}.srt").write_text(srt, encoding="utf-8")
        out["srt_url"] = f"/api/renders/{rid}.srt"
    return out


async def _render(req: TTSRequest):
    text = req.text
    style = V1_STYLES.get(req.style, req.style) if req.style else None
    if style and style in EMOTIONS and not req.dialog:
        text = "\n".join(f"[{style}] {line}" if line.strip() else line for line in text.splitlines())
    speed = req.speed
    if req.rate:
        m = re.match(r"^\s*([+-]?\d{1,3})\s*%\s*$", req.rate)
        if m:
            speed = max(0.5, min(2.0, 1 + int(m[1]) / 100))
    music = None
    if req.music_id:
        if not re.fullmatch(r"[0-9a-f]{32}", req.music_id):
            raise HTTPException(400, "music_id noto'g'ri")
        path = MUSIC() / f"{req.music_id}.bin"
        if not path.is_file():
            raise HTTPException(400, "Musiqa topilmadi, qaytadan yuklang")
        music = path.read_bytes()
    return await render_script(text, req.engine, req.voice or None, dialog=req.dialog, speaker_voices=req.speakers,
                               speed=speed, read_numbers=req.read_numbers, music=music,
                               music_volume=req.music_volume, max_chars=settings.MAX_TTS_CHARS, pitch=req.pitch)


@app.get("/api/voices", dependencies=[Depends(admin)])
async def api_voices(engine: str = DEFAULT_ENGINE):
    eng = get_engine(engine)
    voices = [v.as_dict() for v in await eng.voices()]
    known = {v["id"] for v in voices}
    for row in db().voices(engine):
        if row["voice_id"] not in known:
            voices.insert(0, {"id": row["voice_id"], "name": row["name"], "gender": "", "note": "sizning ovozingiz",
                              "cloned": True})
    default = None
    if voices:
        try:
            default = await eng.default_voice()
        except TTSError:
            default = voices[0]["id"]
    return {"engine": eng.info(), "voices": voices, "default": default}


@app.post("/api/tts", dependencies=[Depends(admin)], response_class=Response)
async def api_tts(req: TTSRequest):
    """MP3 qaytaradi (to'g'ridan-to'g'ri fayl)."""
    result = await _render(req)
    return Response(result.audio, media_type="audio/mpeg",
                    headers={"Content-Disposition": 'attachment; filename="ovoz.mp3"'})


@app.post("/api/tts/full", dependencies=[Depends(admin)])
async def api_tts_full(req: TTSRequest):
    """Video uchun: MP3 + SRT subtitr + o'qilgan matn (+ ixtiyoriy base64)."""
    result = await _render(req)
    out = {**_save_render(result.audio, result.srt), "srt": result.srt, "text": result.text,
           "duration": round(result.duration, 2)}
    if req.include_base64:
        out["audio_base64"] = base64.b64encode(result.audio).decode()
    return out


@app.get("/api/renders/{name}", include_in_schema=False)
def api_render_file(name: str):
    # nomlar 128-bit tasodifiy, shuning uchun havolaning o'zi kalit vazifasini bajaradi (vidjet uchun ham)
    if not re.fullmatch(r"[0-9a-f]{32}\.(mp3|srt)", name):
        raise HTTPException(404)
    path = RENDERS() / name
    if not path.is_file():
        raise HTTPException(404, "Fayl muddati o'tgan (24 soat)")
    media = "audio/mpeg" if name.endswith(".mp3") else "application/x-subrip"
    return FileResponse(path, media_type=media, filename=f"ovoz{path.suffix}")


@app.post("/api/normalize", dependencies=[Depends(admin)])
def api_normalize(req: TTSRequest):
    from .normalize import normalize
    return {"text": normalize(strip_tags(req.text), req.read_numbers)}


@app.post("/api/music", dependencies=[Depends(admin)])
async def api_music(file: UploadFile = File(...)):
    data = await file.read()
    if not data:
        raise HTTPException(400, "Fayl bo'sh")
    if len(data) > 30 * 1024 * 1024:
        raise HTTPException(400, "Musiqa fayli 30 MB dan oshmasin")
    mid = uuid.uuid4().hex
    (MUSIC() / f"{mid}.bin").write_bytes(data)
    return {"music_id": mid, "name": file.filename}


@app.post("/api/voices/clone", dependencies=[Depends(admin_strict)])
async def api_clone(name: str = Form(...), consent_by: str = Form(""), consent: bool = Form(False),
                    files: list[UploadFile] = File(...)):
    """ElevenLabs Instant Voice Cloning - faqat ovoz egasining roziligi bilan."""
    if not consent or not consent_by.strip():
        raise HTTPException(400, "Ovoz egasining roziligi kerak: belgini qo'ying va kim rozi bo'lganini yozing.")
    engine = ALL_ENGINES["elevenlabs"]
    if not engine.available():
        raise HTTPException(400, "Klonlash uchun ELEVENLABS_API_KEY kerak")
    blobs, total = [], 0
    for i, f in enumerate(files):
        data = await f.read()
        total += len(data)
        if data:
            blobs.append((f.filename or f"namuna{i}.mp3", data))
    if not blobs:
        raise HTTPException(400, "Kamida bitta audio namuna yuklang (1-3 daqiqa toza ovoz)")
    if total > 60 * 1024 * 1024:
        raise HTTPException(400, "Namunalar jami 60 MB dan oshmasin")
    voice_id = await engine.clone(name.strip()[:60], blobs, description=f"Rozilik bergan: {consent_by.strip()[:80]}")
    db().add_voice("elevenlabs", voice_id, name.strip()[:60], consent_by.strip()[:120],
                   CONSENT_TEXT.format(by=consent_by.strip(), name=name.strip(), date=now_iso()))
    return {"engine": "elevenlabs", "voice_id": voice_id, "name": name}


@app.post("/api/voices/custom", dependencies=[Depends(admin)])
async def api_custom_voice(engine: str = Form(...), voice_id: str = Form(...), name: str = Form(...),
                           consent_by: str = Form(""), consent: bool = Form(False)):
    """O'z akkauntingizdagi ovozni (Aisha/VoiceLab yoki ElevenLabs voice_id) ro'yxatga qo'shish."""
    if engine not in ("aisha", "elevenlabs"):
        raise HTTPException(400, "engine: aisha yoki elevenlabs")
    if not consent or not consent_by.strip():
        raise HTTPException(400, "Ovoz egasining roziligi kerak")
    if not re.fullmatch(r"[\w\-]{3,80}", voice_id.strip()):
        raise HTTPException(400, "voice_id noto'g'ri")
    db().add_voice(engine, voice_id.strip(), name.strip()[:60], consent_by.strip()[:120],
                   CONSENT_TEXT.format(by=consent_by.strip(), name=name.strip(), date=now_iso()))
    return {"ok": True}


@app.get("/api/clones", dependencies=[Depends(admin)])
def api_clones():
    return {"voices": db().voices()}


# ====================================================================== ovozli agent (sayt / test)
MAX_CHATS = 1000
CHAT_TTL = 30 * 60


def _prune_chats() -> None:
    now = time.monotonic()
    for sid in [k for k, c in state.chats.items() if now - c.last > CHAT_TTL]:
        state.chats.pop(sid, None)
    while len(state.chats) > MAX_CHATS:
        oldest = min(state.chats, key=lambda k: state.chats[k].last)
        state.chats.pop(oldest, None)


def _get_chat(session_id: str | None, kind: str, **kwargs) -> tuple[str, WebChat]:
    _prune_chats()
    chat = state.chats.get(session_id or "")
    if chat is not None and chat.kind == kind:
        return session_id, chat
    sid = uuid.uuid4().hex
    chat = WebChat(kind, **kwargs)
    state.chats[sid] = chat
    return sid, chat


async def _chat_turn(sid: str, chat: WebChat, message: str, speak: bool, engine: str | None,
                     voice: str | None) -> dict:
    message = message.strip()
    if not message:
        raise HTTPException(400, "Xabar bo'sh")
    if chat.ctx.ended:
        return {"session_id": sid, "reply": "", "ended": True, "outcome": chat.ctx.outcome,
                "summary": chat.ctx.summary, "events": []}
    if message == "__start__":  # telefon simulyatsiyasi: agent birinchi gapiradi
        message = GREETING_EVENT["outbound"]
    sentences: list[str] = []

    async def collect(sentence: str) -> None:
        sentences.append(sentence)

    async with chat.lock:
        chat.last = time.monotonic()
        chat.turns += 1
        n_events = len(chat.ctx.events)
        await chat.brain.respond(message[:2000], collect)
    raw = " ".join(sentences)
    out = {"session_id": sid, "reply": strip_tags(raw), "reply_raw": raw, "ended": chat.ctx.ended,
           "outcome": chat.ctx.outcome, "summary": chat.ctx.summary, "events": chat.ctx.events[n_events:],
           "transfer": chat.ctx.transfer_requested}
    if speak and raw.strip():
        try:
            result = await render_script(raw, engine or settings.CALL_TTS_ENGINE,
                                         voice or (settings.CALL_TTS_VOICE if not engine or engine == settings.CALL_TTS_ENGINE else None),
                                         rate=24000)
            out["audio_url"] = _save_render(result.audio)["audio_url"]
        except (TTSError, AudioError) as e:
            out["tts_error"] = str(e)
    return out


async def _transcribe_upload(file: UploadFile) -> str:
    data = await read_limited(file, 10 * 1024 * 1024, "Audio juda katta: 10 MB dan oshmasin.")
    if not data:
        raise HTTPException(400, "Audio bo'sh")
    pcm = await decode_to_pcm(data, 16000)
    if len(pcm) < 16000 * 0.3:
        raise HTTPException(400, "Audio juda qisqa")
    try:
        return (await asyncio.wait_for(get_stt().transcribe(encode_wav(pcm, 16000)), 60)).strip()
    except asyncio.TimeoutError:
        raise HTTPException(504, "Nutqni tanish juda uzoq davom etdi. Qisqaroq gapirib, qayta urinib ko\u02bbring.")


class ChatRequest(BaseModel):
    message: str = Field(..., max_length=2000)
    session_id: str | None = None
    scenario: str = "maslahatchi"
    channel: str = Field("web", description="web | phone (telefon simulyatsiyasi)")
    name: str = ""
    phone: str = ""
    vars: dict[str, str] = Field(default_factory=dict)
    instructions: str = ""
    speak: bool = False
    engine: str | None = None
    voice: str | None = None


def _chat_kwargs(scenario: str, channel: str, name: str, phone: str, vars: dict, instructions: str) -> dict:
    return {"scenario": scenario, "channel": "phone" if channel == "phone" else "web", "name": name, "phone": phone,
            "vars": vars, "instructions": instructions}


@app.post("/api/agent/chat", dependencies=[Depends(admin), Depends(need_agent)])
async def api_agent_chat(req: ChatRequest):
    sid, chat = _get_chat(req.session_id, "admin",
                          **_chat_kwargs(req.scenario, req.channel, req.name, req.phone, req.vars, req.instructions))
    return await _chat_turn(sid, chat, req.message, req.speak, req.engine, req.voice)


@app.post("/api/agent/voice", dependencies=[Depends(admin), Depends(need_agent)])
async def api_agent_voice(file: UploadFile = File(...), session_id: str = Form(""), scenario: str = Form("maslahatchi"),
                          channel: str = Form("web"), name: str = Form(""), phone: str = Form(""),
                          vars: str = Form("{}"), instructions: str = Form(""), speak: bool = Form(True),
                          engine: str = Form(""), voice: str = Form("")):
    try:
        parsed_vars = {str(k): str(v) for k, v in json.loads(vars or "{}").items()}
    except (ValueError, AttributeError):
        raise HTTPException(400, "vars JSON obyekt bo'lishi kerak")
    heard = await _transcribe_upload(file)
    sid, chat = _get_chat(session_id, "admin", **_chat_kwargs(scenario, channel, name, phone, parsed_vars, instructions))
    if not heard:
        return {"session_id": sid, "heard": "", "reply": "", "ended": chat.ctx.ended, "events": []}
    out = await _chat_turn(sid, chat, heard, speak, engine or None, voice or None)
    out["heard"] = heard
    return out


class WidgetChat(BaseModel):
    message: str = Field(..., max_length=1000)
    session_id: str | None = None
    speak: bool = False


def _widget_guard(request: Request) -> None:
    if not settings.WIDGET_ENABLED:
        raise HTTPException(404, "Vidjet o'chirilgan")
    widget_limiter.check(client_ip(request))
    widget_global_limiter.check("all")
    if not agent_ready():
        raise HTTPException(503, "Yordamchi hozircha ulanmagan.")


@app.get("/api/widget/config")
def api_widget_config():
    if not settings.WIDGET_ENABLED:
        raise HTTPException(404, "Vidjet o'chirilgan")
    return {"company": settings.COMPANY_NAME, "agent_name": settings.AGENT_NAME, "voice_input": stt_available()}


@app.post("/api/widget/chat")
async def api_widget_chat(req: WidgetChat, request: Request):
    _widget_guard(request)
    sid, chat = _get_chat(req.session_id, "widget", scenario=settings.WIDGET_SCENARIO)
    if chat.turns >= 40:
        return {"session_id": sid, "reply": "Suhbat juda uzun bo'ldi. Iltimos, sahifani yangilang.", "ended": True}
    return await _chat_turn(sid, chat, req.message, req.speak, None, None)


@app.post("/api/widget/voice")
async def api_widget_voice(request: Request, file: UploadFile = File(...), session_id: str = Form(""),
                           speak: bool = Form(True)):
    _widget_guard(request)
    heard = await _transcribe_upload(file)
    sid, chat = _get_chat(session_id, "widget", scenario=settings.WIDGET_SCENARIO)
    if not heard:
        return {"session_id": sid, "heard": "", "reply": "", "ended": chat.ctx.ended}
    if chat.turns >= 40:
        return {"session_id": sid, "heard": heard, "reply": "Suhbat juda uzun bo'ldi.", "ended": True}
    out = await _chat_turn(sid, chat, heard, speak, None, None)
    out["heard"] = heard
    return out


# ====================================================================== kampaniyalar
PHONE_COLS = {"telefon", "phone", "tel", "raqam", "telefon raqami", "telefon_raqami", "nomer", "number",
              "телефон", "номер", "тел"}
NAME_COLS = {"ism", "name", "fio", "f.i.o", "f.i.o.", "fish", "mijoz", "ism familiya", "ism_familiya", "имя", "фио"}


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d") if (value.hour, value.minute) == (0, 0) else value.strftime("%Y-%m-%d %H:%M")
    if isinstance(value, date):
        return value.strftime("%Y-%m-%d")
    return str(value).strip()


MAX_ROWS = 20000


def _read_excel(data: bytes) -> list[dict]:
    import openpyxl
    broken = HTTPException(400, "Excel fayl ochilmadi: u buzilgan yoki Excel fayli emas. Uni CSV qilib saqlab, qayta yuklang.")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:     # siqilgan "bomba" xotirani to'ldirmasin
            if sum(i.file_size for i in z.infolist()) > 200 * 1024 * 1024:
                raise HTTPException(400, "Excel fayl juda katta. Uni bo\u02bblib yuklang.")
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        sheet = wb.active if hasattr(wb.active, "iter_rows") else next(iter(wb.worksheets), None)
        rows = list(itertools.islice(sheet.iter_rows(values_only=True), MAX_ROWS + 1)) if sheet is not None else []
    except HTTPException:
        raise
    except Exception as e:                               # openpyxl buzilgan faylda har xil xato beradi
        log.info("excel ochilmadi: %s: %s", type(e).__name__, e)
        raise broken from None
    if not rows:
        return []
    header = [_cell(h) for h in rows[0]]
    return [{header[i]: _cell(v) for i, v in enumerate(r) if i < len(header) and header[i]} for r in rows[1:]]


def read_table(data: bytes, filename: str) -> list[dict]:
    """CSV (vergul yoki nuqta-vergul, UTF-8 yoki Windows-1251) yoki Excel (.xlsx) jadvalini o'qiydi."""
    if data[:4] == b"\xd0\xcf\x11\xe0":       # eski .xls yoki parol qo'yilgan Excel
        raise HTTPException(400, "Bu eski (.xls) yoki parol qo\u02bbyilgan Excel fayl. Uni .xlsx yoki CSV qilib saqlab, "
                                 "qayta yuklang.")
    if data[:2] == b"PK" or filename.lower().endswith((".xlsx", ".xlsm")):
        return _read_excel(data)
    text = None
    for enc in ("utf-8-sig", "cp1251"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None or "\0" in text:
        raise HTTPException(400, "Bu jadval emas yoki fayl buzilgan. CSV (UTF-8) yoki .xlsx yuklang.")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    try:
        reader = csv.DictReader(io.StringIO(text, newline=""), dialect=dialect)
        return [{(k or "").strip(): _cell(v) for k, v in row.items() if k} for row in itertools.islice(reader, MAX_ROWS)]
    except csv.Error:
        raise HTTPException(400, "Jadvalni o\u02bbqib bo\u02bblmadi. CSV (UTF-8) yoki .xlsx yuklang.")


def check_rows(rows: list[dict]) -> tuple[list[tuple[str, str, dict]], list[dict]]:
    """Jadval qatorlari -> [(telefon, ism, qolgan ustunlar)] va tashlab ketilgan qatorlar (sababi bilan)."""
    good, skipped, seen = [], [], set()
    for i, row in enumerate(rows, start=2):
        phone_key = next((k for k in row if k.lower() in PHONE_COLS), None)
        name_key = next((k for k in row if k.lower() in NAME_COLS), None)
        if phone_key is None:
            skipped.append({"row": i, "reason": "telefon ustuni yo'q"})
            continue
        phone = normalize_phone(row.get(phone_key, ""))
        if not 11 <= len(phone.lstrip("+")) <= 15:
            skipped.append({"row": i, "reason": f"telefon noto'g'ri: {row.get(phone_key, '')}"})
            continue
        if phone in seen:
            skipped.append({"row": i, "reason": "takroriy raqam"})
            continue
        seen.add(phone)
        variables = {k: v for k, v in row.items() if k not in (phone_key, name_key) and v and not k.startswith("_")}
        good.append((phone, row.get(name_key, "") if name_key else "", variables))
    return good, skipped


def import_campaign(database: DB, data: bytes, filename: str, name: str, scenario: str, instructions: str,
                    engine: str, voice: str) -> dict:
    """Jadvalni tekshiradi, keyin kampaniya yaratadi: yaroqsiz fayldan bo'sh kampaniya qolmaydi."""
    rows = read_table(data, filename)
    if not rows:
        raise HTTPException(400, "Jadval bo\u02bbsh: birinchi qatorda ustun nomlari, keyin mijozlar bo\u02bblsin.")
    columns = [k for k in dict.fromkeys(k for r in rows for k in r) if k]
    if not any(k.lower() in PHONE_COLS for k in columns):
        raise HTTPException(400, "Jadvalda telefon ustuni topilmadi. Birinchi qatorda \u00abtelefon\u00bb degan ustun bo\u02bblsin. "
                                 f"Hozirgi ustunlar: {', '.join(columns[:8]) or 'nomsiz'}.")
    good, skipped = check_rows(rows)
    if not good:
        raise HTTPException(400, "Jadvalda birorta ham to\u02bbg\u02bbri telefon raqami topilmadi. Namuna: 901234567 yoki +998901234567.")
    cid = database.create_campaign(name.strip()[:100] or "Kampaniya", scenario, instructions.strip()[:4000], engine, voice)
    for phone, person, variables in good:
        database.create_call(scenario, phone, person, variables, campaign_id=cid,
                             status="opted_out" if database.is_opted_out(phone) else "pending")
    return {"campaign_id": cid, "added": len(good), "skipped_count": len(skipped), "skipped": skipped[:50]}


@app.post("/api/campaigns", dependencies=[Depends(admin_strict)])
async def api_create_campaign(name: str = Form(...), scenario: str = Form(...), instructions: str = Form(""),
                              tts_engine: str = Form(""), tts_voice: str = Form(""), file: UploadFile = File(...)):
    if scenario not in SCENARIOS:
        raise HTTPException(400, f"Ssenariy: {', '.join(SCENARIOS)}")
    if tts_engine and tts_engine not in ENGINES:
        raise HTTPException(400, f"Dvigatel: {', '.join(ENGINES)}")
    data = await read_limited(file, 20 * 1024 * 1024, "Fayl juda katta: 20 MB dan oshmasin.")
    return await asyncio.to_thread(import_campaign, db(), data, file.filename or "", name, scenario, instructions,
                                   tts_engine, tts_voice.strip())


@app.get("/api/campaigns", dependencies=[Depends(admin_strict)])
def api_campaigns():
    return {"campaigns": db().campaigns()}


@app.get("/api/campaigns/{cid}", dependencies=[Depends(admin_strict)])
def api_campaign(cid: int):
    camp = db().campaign(cid)
    if not camp:
        raise HTTPException(404, "Kampaniya topilmadi")
    return {"campaign": camp, "calls": db().calls(cid, limit=2000)}


@app.post("/api/campaigns/{cid}/start", dependencies=[Depends(admin_strict)])
def api_campaign_start(cid: int):
    if not db().campaign(cid):
        raise HTTPException(404, "Kampaniya topilmadi")
    if not telephony_configured():
        raise HTTPException(400, "Telefoniya sozlanmagan: .env da TELEPHONY=twilio yoki asterisk va kalitlarni kiriting")
    if not stt_available():
        raise HTTPException(400, "Mijozni eshitish uchun ELEVENLABS_API_KEY yoki GEMINI_API_KEY kerak")
    db().set_campaign_status(cid, "running")
    return {"ok": True, "status": "running"}


@app.post("/api/campaigns/{cid}/pause", dependencies=[Depends(admin_strict)])
def api_campaign_pause(cid: int):
    db().set_campaign_status(cid, "paused")
    return {"ok": True, "status": "paused"}


def _csv_safe(value) -> str:
    """Excel "=", "+", "-", "@" bilan boshlangan katakni formula deb ishga tushiradi: oldiga ' qo'yamiz.

    Telefon raqami (+998901234567) va oddiy manfiy son formula bo'la olmaydi, ular o'zgarishsiz qoladi.
    """
    text = "" if value is None else str(value)
    if text[:1] in ("=", "+", "-", "@", "\t", "\r") and not re.fullmatch(r"[+-]?\d[\d ]*(?:[.,]\d+)?", text):
        return "'" + text
    return text


@app.get("/api/campaigns/{cid}/export.csv", dependencies=[Depends(admin_strict)])
def api_campaign_export(cid: int):
    camp = db().campaign(cid)
    if not camp:
        raise HTTPException(404, "Kampaniya topilmadi")
    calls = db().calls(cid, limit=100000)
    promises = {p["call_id"]: p for p in db().q(
        "SELECT p.* FROM promises p JOIN calls c ON c.id=p.call_id WHERE c.campaign_id=? ORDER BY p.id", (cid,))}
    var_keys: list[str] = []
    for c in calls:
        for k in c["vars"]:
            if k not in var_keys and not k.startswith("_"):
                var_keys.append(k)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["telefon", "ism", *map(_csv_safe, var_keys), "holat", "natija", "urinishlar", "xulosa", "va'da sanasi",
                "va'da summasi", "davomiylik (s)", "yangilangan"])
    for c in reversed(calls):
        p = promises.get(c["id"], {})
        w.writerow([_csv_safe(v) for v in (
            c["phone"], c["name"], *[c["vars"].get(k, "") for k in var_keys], c["status"], c["outcome"],
            c["attempts"], c["summary"], p.get("date", ""), p.get("amount", ""), c["duration"], c["updated_at"])])
    return Response("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="kampaniya-{cid}.csv"'})


# ====================================================================== qo'ng'iroqlar
@app.get("/api/calls", dependencies=[Depends(admin_strict)])
def api_calls(campaign_id: int | None = None, status: str | None = None, limit: int = 300):
    return {"calls": db().calls(campaign_id, min(max(limit, 1), 2000), status)}


@app.get("/api/calls/{call_id}", dependencies=[Depends(admin_strict)])
def api_call(call_id: str):
    call = db().call(call_id)
    if not call:
        raise HTTPException(404, "Qo'ng'iroq topilmadi")
    call.pop("token", None)
    return call


class TestCall(BaseModel):
    phone: str
    scenario: str = "zapis"
    name: str = ""
    vars: dict[str, str] = Field(default_factory=dict)
    instructions: str = ""
    tts_engine: str = ""
    tts_voice: str = ""


@app.post("/api/calls/test", dependencies=[Depends(admin_strict)])
async def api_test_call(req: TestCall):
    """Bitta sinov qo'ng'irog'i (masalan, o'z raqamingizga) - darhol, qayta urinishsiz."""
    if req.scenario not in SCENARIOS:
        raise HTTPException(400, f"Ssenariy: {', '.join(SCENARIOS)}")
    if not telephony_configured():
        raise HTTPException(400, "Telefoniya sozlanmagan (TELEPHONY=twilio yoki asterisk)")
    if not stt_available():
        raise HTTPException(400, "Mijozni eshitish uchun ELEVENLABS_API_KEY yoki GEMINI_API_KEY kerak")
    phone = normalize_phone(req.phone)
    if not 11 <= len(phone.lstrip("+")) <= 15:
        raise HTTPException(400, "Telefon raqam noto'g'ri")
    if db().is_opted_out(phone):
        raise HTTPException(400, "Bu raqam 'qo'ng'iroq qilmang' ro'yxatida")
    variables = {**req.vars, "_instructions": req.instructions, "_tts_engine": req.tts_engine,
                 "_tts_voice": req.tts_voice}
    call = db().create_call(req.scenario, phone, req.name, variables, status="calling")
    db().update_call(call["id"], attempts=settings.MAX_ATTEMPTS, last_attempt_at=now_iso())
    state.dialer.active.add(call["id"])
    try:
        provider_id = await place_call(phone, call["id"])
    except Exception as e:
        state.dialer.finished(call["id"])
        db().update_call(call["id"], status="failed", outcome="failed", summary=str(e)[:300])
        raise HTTPException(502, f"Qo'ng'iroq boshlanmadi: {e}")
    db().update_call(call["id"], provider_id=provider_id)
    return {"call_id": call["id"], "provider_id": provider_id}


@app.post("/api/calls/{call_id}/cancel", dependencies=[Depends(admin_strict)])
def api_call_cancel(call_id: str):
    call = db().call(call_id)
    if not call:
        raise HTTPException(404)
    if call["status"] in ("pending", "retry", "operator_task"):
        db().update_call(call_id, status="cancelled")
    return {"ok": True}


@app.post("/api/calls/{call_id}/done", dependencies=[Depends(admin_strict)])
def api_call_done(call_id: str):
    """Operator vazifasi bajarildi."""
    call = db().call(call_id)
    if not call:
        raise HTTPException(404)
    if call["status"] == "operator_task":
        db().update_call(call_id, status="completed", outcome=call["outcome"] or "callback")
    return {"ok": True}


@app.get("/api/appointments", dependencies=[Depends(admin_strict)])
def api_appointments(date: str | None = None):
    if date and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        raise HTTPException(400, "Sana YYYY-MM-DD")
    return {"appointments": db().appointments(date)}


@app.post("/api/appointments/{appt_id}/cancel", dependencies=[Depends(admin_strict)])
def api_appointment_cancel(appt_id: int):
    db().x("UPDATE appointments SET status='cancelled' WHERE id=?", (appt_id,))
    return {"ok": True}


@app.get("/api/promises", dependencies=[Depends(admin_strict)])
def api_promises():
    return {"promises": db().promises()}


class OptOut(BaseModel):
    phone: str
    reason: str = "qo'lda qo'shildi"


@app.get("/api/optouts", dependencies=[Depends(admin_strict)])
def api_optouts():
    return {"optouts": db().q("SELECT * FROM optouts ORDER BY created_at DESC LIMIT 2000")}


@app.post("/api/optouts", dependencies=[Depends(admin_strict)])
def api_optout_add(req: OptOut):
    phone = normalize_phone(req.phone)
    if len(phone) < 10:
        raise HTTPException(400, "Telefon raqam noto'g'ri")
    db().add_optout(phone, req.reason)
    return {"ok": True, "phone": phone}


@app.delete("/api/optouts/{phone}", dependencies=[Depends(admin_strict)])
def api_optout_delete(phone: str):
    db().x("DELETE FROM optouts WHERE phone=?", (normalize_phone(phone),))
    return {"ok": True}


# ====================================================================== jonli qo'ng'iroq sessiyalari
def _make_call_session(transport, call: dict) -> CallSession | None:
    try:
        stt = get_stt()
    except STTError as e:
        log.error("call %s: %s", call["id"], e)
        db().update_call(call["id"], status="failed", outcome="failed", summary=str(e))
        return None
    campaign = db().campaign(call["campaign_id"]) if call.get("campaign_id") else None
    v = call.get("vars") or {}
    instructions = (campaign or {}).get("instructions") or v.get("_instructions", "")
    engine = (campaign or {}).get("tts_engine") or v.get("_tts_engine") or settings.CALL_TTS_ENGINE
    voice = (campaign or {}).get("tts_voice") or v.get("_tts_voice") or None
    try:
        session = CallSession(transport, db(), call, stt, tts_engine=engine, tts_voice=voice,
                              campaign_instructions=instructions)
    except Exception as e:
        log.exception("call session init failed")
        db().update_call(call["id"], status="failed", outcome="failed", summary=f"Sessiya xatosi: {e}"[:300])
        return None
    db().update_call(call["id"], status="in_progress")
    return session


def _after_call(call_id: str) -> None:
    call = db().call(call_id)
    if call and call["direction"] == "outbound" and call["outcome"] in RETRY_OUTCOMES:
        schedule_retry(db(), call, call["outcome"])


async def _run_session(session: CallSession, call_id: str) -> None:
    state.live[call_id] = session
    try:
        await session.run()
    finally:
        state.live.pop(call_id, None)
        state.dialer.finished(call_id)
        _after_call(call_id)


# ---------------------------------------------------------------- Twilio
TWIML = "application/xml"
MACHINE = {"machine_start", "machine_end_beep", "machine_end_silence", "machine_end_other", "fax"}
TWILIO_STATUS = {"busy": "busy", "no-answer": "no_answer", "failed": "failed", "canceled": "no_answer"}


async def _twilio_params(request: Request) -> dict:
    form = await request.form()
    params = {k: str(v) for k, v in form.items()}
    url = settings.PUBLIC_URL + request.url.path + (f"?{request.url.query}" if request.url.query else "")
    if not twilio.validate_signature(url, params, request.headers.get("x-twilio-signature", "")):
        raise HTTPException(403, "Twilio imzosi noto'g'ri")
    return params


@app.post("/twilio/voice", include_in_schema=False)
async def twilio_voice(request: Request, call_id: str):
    p = await _twilio_params(request)
    call = db().call(call_id)
    if not call or call["status"] not in ("calling", "pending", "retry"):
        return Response(twilio.hangup_twiml(), media_type=TWIML)
    if p.get("AnsweredBy", "") in MACHINE:  # avtojavob/ovozli pochta - keyinroq qayta urinamiz
        db().update_call(call_id, provider_id=p.get("CallSid", call["provider_id"]))
        schedule_retry(db(), call, "voicemail")
        state.dialer.finished(call_id)
        return Response(twilio.hangup_twiml(), media_type=TWIML)
    db().update_call(call_id, status="in_progress", provider_id=p.get("CallSid", call["provider_id"]))
    return Response(twilio.stream_twiml(call_id, call["token"]), media_type=TWIML)


@app.post("/twilio/inbound", include_in_schema=False)
async def twilio_inbound(request: Request):
    p = await _twilio_params(request)
    call = db().create_call(settings.INBOUND_SCENARIO, p.get("From", ""), "", {}, direction="inbound",
                            status="in_progress")
    db().update_call(call["id"], provider_id=p.get("CallSid", ""))
    return Response(twilio.stream_twiml(call["id"], call["token"]), media_type=TWIML)


@app.post("/twilio/status", include_in_schema=False)
async def twilio_status(request: Request, call_id: str):
    p = await _twilio_params(request)
    call = db().call(call_id)
    if call is None:
        return Response(status_code=204)
    live = state.live.get(call_id)
    if live is not None:
        live.close()  # abonent go'shakni qo'ydi; sessiya o'zi saqlaydi
    elif call["status"] in ("calling", "in_progress"):
        outcome = TWILIO_STATUS.get(p.get("CallStatus", ""), "no_answer" if call["status"] == "calling" else "no_response")
        schedule_retry(db(), call, outcome)
        state.dialer.finished(call_id)
    return Response(status_code=204)


@app.websocket("/twilio/stream")
async def twilio_stream(ws: WebSocket):
    await ws.accept()
    transport = twilio.TwilioTransport(ws)
    session: CallSession | None = None
    task: asyncio.Task | None = None
    try:
        while True:
            msg = json.loads(await ws.receive_text())
            event = msg.get("event")
            if event == "media" and session is not None:
                session.on_audio(transport.decode_media(msg["media"]["payload"]))
            elif event == "mark":
                transport.on_mark()
            elif event == "start":
                start = msg.get("start") or {}
                params = start.get("customParameters") or {}
                call = db().call(params.get("call_id", "")) if params.get("call_id") else None
                if call is None or not _same(call["token"], params.get("token", "")):
                    log.warning("Twilio stream rejected: bad call_id/token")
                    await ws.close(code=1008)
                    return
                transport.stream_sid = start.get("streamSid") or msg.get("streamSid", "")
                transport.call_sid = start.get("callSid", "")
                session = _make_call_session(transport, call)
                if session is None:
                    await transport.hangup()
                    state.dialer.finished(call["id"])
                    return
                task = asyncio.create_task(_run_session(session, call["id"]))
            elif event == "stop":
                break
    except WebSocketDisconnect:
        pass
    except Exception:
        log.exception("Twilio stream error")
    finally:
        if session is not None:
            session.close()
        if task is not None:
            try:
                await asyncio.wait_for(task, timeout=20)
            except (asyncio.TimeoutError, Exception):
                task.cancel()


# ---------------------------------------------------------------- Asterisk
class _Runner:
    """AudioSocket serveri uchun sessiya o'rami (yakunda qayta urinish va dialer hisobini yuritadi)."""

    def __init__(self, session: CallSession, call_id: str):
        self.session, self.call_id = session, call_id

    def on_audio(self, pcm) -> None:
        self.session.on_audio(pcm)

    def close(self) -> None:
        self.session.close()

    async def run(self) -> None:
        await _run_session(self.session, self.call_id)


class _Reject:
    def __init__(self, transport):
        self.transport = transport

    def on_audio(self, pcm) -> None:
        pass

    def close(self) -> None:
        pass

    async def run(self) -> None:
        await self.transport.hangup()


async def make_asterisk_session(transport, call_id: str):
    call = db().call(call_id)
    if call is None:  # kiruvchi qo'ng'iroq (dialplan /asterisk/inbound ni chaqirmagan bo'lsa)
        call = db().create_call(settings.INBOUND_SCENARIO, "", "", {}, direction="inbound", status="in_progress",
                                call_id=call_id)
    session = _make_call_session(transport, call)
    if session is None:
        state.dialer.finished(call_id)
        return _Reject(transport)
    return _Runner(session, call_id)


@app.get("/asterisk/inbound", dependencies=[Depends(local_only)], include_in_schema=False)
def asterisk_inbound(call_id: str, phone: str = ""):
    try:
        call_id = str(uuid.UUID(call_id.strip()))
    except ValueError:
        raise HTTPException(400, "call_id UUID bo'lishi kerak")
    if db().call(call_id) is None:
        db().create_call(settings.INBOUND_SCENARIO, phone, "", {}, direction="inbound", status="in_progress",
                         call_id=call_id)
    return PlainTextResponse("OK")


@app.get("/asterisk/next", dependencies=[Depends(local_only)], include_in_schema=False)
def asterisk_next(call_id: str):
    """AudioSocket tugagach dialplan shu yerdan operator raqamini oladi (bo'sh bo'lsa - go'shak qo'yiladi)."""
    number = asterisk.TRANSFERS.pop(call_id.strip(), "")
    return PlainTextResponse("".join(c for c in number if c.isdigit() or c == "+"))
