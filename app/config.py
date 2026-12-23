"""Barcha sozlamalar muhit o'zgaruvchilaridan (.env) o'qiladi."""
from __future__ import annotations

import os
from pathlib import Path
from zoneinfo import ZoneInfo

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    """Oddiy .env o'quvchi (qo'shimcha kutubxonasiz). Mavjud o'zgaruvchilarni bosib yozmaydi."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _bool(value: str | None, default: bool = False) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "ha", "on")


def _int(value: str | None, default: int) -> int:
    try:
        return int(value) if value not in (None, "") else default
    except ValueError:
        return default


class Settings:
    def __init__(self) -> None:
        _load_dotenv(BASE_DIR / ".env")
        e = os.environ.get
        # Shaxsiy kompyuterdagi nusxa (ornat.sh / ornat.ps1): bitta egasi bor, disk ham, navbat ham o'ziniki.
        # Tarix hamma qurilmalarda bitta (telefon va kompyuter), begona sayt nomidan kirilmaydi (app/own.py)
        own = self.PERSONAL = _bool(e("PERSONAL"), False)

        # --- Umumiy ---
        self.API_KEY = e("API_KEY", "")                    # tashqi agentlar/saytlar uchun X-API-Key
        self.ADMIN_PASSWORD = e("ADMIN_PASSWORD", "")      # boshqaruv paneli paroli (login: admin)
        self.PUBLIC_URL = e("PUBLIC_URL", "").rstrip("/")  # masalan https://ovoz.example.uz
        self.DATA_DIR = Path(e("DATA_DIR", str(BASE_DIR / "data")))
        self.TIMEZONE = e("TIMEZONE", "Asia/Tashkent")
        self.MAX_TTS_CHARS = _int(e("MAX_TTS_CHARS"), 20000)
        self.LOCAL_MAX_CHARS = _int(e("LOCAL_MAX_CHARS"), 100000)  # shu kompyuterdagi modelda bitta audio (taxminan 2-3 soat)
        self.MAX_DAY_CHARS = _int(e("MAX_DAY_CHARS"), 60000)       # bitta mehmonga bir kunda (hamma limitni yeb qo'ymasin)
        self.WAV_MINUTES = _int(e("WAV_MINUTES"), 180 if own else 15)          # shundan uzun audio WAV qilib berilmaydi (disk to'lmasin)
        self.RENDER_KEEP_DAYS = _int(e("RENDER_KEEP_DAYS"), 3650 if own else 14)   # tayyor audio necha kun saqlanadi
        self.RENDER_STORE_MB = _int(e("RENDER_STORE_MB"), 5000 if own else 260)    # hammasi uchun disk joyi (to'lsa, eskisi o'chadi)

        # --- Kompaniya / agent ---
        self.COMPANY_NAME = e("COMPANY_NAME", "Kompaniya")
        self.AGENT_NAME = e("AGENT_NAME", "Madina")
        self.COMPANY_INFO = e("COMPANY_INFO", "")  # qisqa ma'lumot: manzil, ish vaqti, narxlar...

        # --- Claude (suhbat miyasi) ---
        # (CLAUDE_* nomlari Claude Code muhitida band bo'lishi mumkin, shuning uchun AGENT_* ishlatiladi)
        self.AGENT_MODEL = e("AGENT_MODEL", "claude-opus-5-5")
        self.AGENT_EFFORT = e("AGENT_EFFORT", "low")         # telefon uchun tez javob: low
        self.AGENT_FAST = _bool(e("AGENT_FAST"), False)      # Opus 5.5 fast mode (qimmatroq, tezroq)

        # --- Ovoz dvigatellari ---
        self.GEMINI_API_KEY = e("GEMINI_API_KEY", "")
        self.GEMINI_TTS_MODEL = e("GEMINI_TTS_MODEL", "gemini-3.8-flash-tts")
        self.GEMINI_TTS_FALLBACK = e("GEMINI_TTS_FALLBACK", "gemini-3.8-flash-lite-tts")   # asosiysining limiti tugasa
        self.GEMINI_STT_MODEL = e("GEMINI_STT_MODEL", "gemini-transcribe-1")
        self.ELEVENLABS_API_KEY = e("ELEVENLABS_API_KEY", "")
        self.ELEVENLABS_TTS_MODEL = e("ELEVENLABS_TTS_MODEL", "eleven_v3")
        self.ELEVENLABS_STT_MODEL = e("ELEVENLABS_STT_MODEL", "scribe_v1")
        self.ELEVENLABS_STABILITY = float(e("ELEVENLABS_STABILITY", "0.5") or 0.5)
        self.AISHA_API_KEY = e("AISHA_API_KEY", "")
        self.AISHA_BASE_URL = e("AISHA_BASE_URL", "https://back.aisha.group").rstrip("/")
        self.AISHA_MODEL = e("AISHA_MODEL", "Gulnoza")

        # Gapiring: shu kompyuterda ishlaydigan bepul o'zbekcha ovoz (app/tts/gapiring.py)
        self.MODELS_DIR = Path(e("MODELS_DIR", str(self.DATA_DIR / "modellar")))
        self.MODELS_URL = e("MODELS_URL", "https://huggingface.co").rstrip("/")
        self.MODELS_TEMP = [x.strip() for x in e("MODELS_TEMP", "").split(",") if x.strip()]     # doimiy diskka sig'maganlari: har ishga tushganda qayta yuklanadi
        self.GAPIRING_THREADS = _int(e("GAPIRING_THREADS"), 0)            # 0 - yadrolar soniga qarab o'zi tanlaydi (app/tts/cores.py)
        self.GAPIRING_MODELS = [x.strip() for x in e("GAPIRING_MODELS", "").split(",") if x.strip()]      # masalan "yengil,saida"; bo'sh - hammasi
        self.TIGHT = False                                               # uzun audio va model birga sig'maydigan server (sayt ochilganda o'lchanadi: app/studio.py)
        self.MODEL_IDLE_MINUTES = _int(e("MODEL_IDLE_MINUTES"), 0)       # shuncha ishlatilmagan model xotiradan bo'shatiladi; 0 - doim xotirada
        self.GAPIRING_AUTO_DOWNLOAD = _bool(e("GAPIRING_AUTO_DOWNLOAD"), True)     # birinchi ishga tushishda tez model o'zi yuklanadi

        # --- Qo'ng'iroq uchun standart ovoz/eshitish ---
        self.ENABLED_ENGINES = e("ENABLED_ENGINES", "") or ("gapiring,gemini" if own else "")   # masalan: gemini
        self.CALL_TTS_ENGINE = e("CALL_TTS_ENGINE", "edge")
        self.CALL_TTS_VOICE = e("CALL_TTS_VOICE", "madina")
        self.CALL_STT_ENGINE = e("CALL_STT_ENGINE", "auto")   # auto | elevenlabs | gemini

        # --- Telefoniya ---
        self.TELEPHONY = e("TELEPHONY", "none")               # none | twilio | asterisk
        self.TWILIO_ACCOUNT_SID = e("TWILIO_ACCOUNT_SID", "")
        self.TWILIO_AUTH_TOKEN = e("TWILIO_AUTH_TOKEN", "")
        self.TWILIO_FROM_NUMBER = e("TWILIO_FROM_NUMBER", "")
        self.TWILIO_MACHINE_DETECTION = _bool(e("TWILIO_MACHINE_DETECTION"), True)
        self.ASTERISK_ARI_URL = e("ASTERISK_ARI_URL", "http://127.0.0.1:8088").rstrip("/")
        self.ASTERISK_ARI_USER = e("ASTERISK_ARI_USER", "ozbekovoz")
        self.ASTERISK_ARI_PASSWORD = e("ASTERISK_ARI_PASSWORD", "")
        self.ASTERISK_ENDPOINT = e("ASTERISK_ENDPOINT", "PJSIP/{phone}@uztrunk")
        self.ASTERISK_CONTEXT = e("ASTERISK_CONTEXT", "ozbek-ovoz-out")
        self.ASTERISK_CALLER_ID = e("ASTERISK_CALLER_ID", "")
        self.AUDIOSOCKET_HOST = e("AUDIOSOCKET_HOST", "0.0.0.0")
        self.AUDIOSOCKET_PORT = _int(e("AUDIOSOCKET_PORT"), 9092)
        self.OPERATOR_PHONE = e("OPERATOR_PHONE", "")          # "odamga ulash" uchun raqam
        self.INBOUND_SCENARIO = e("INBOUND_SCENARIO", "zapis")

        # --- Qo'ng'iroq qoidalari (qonun va odob) ---
        self.DIALER_ENABLED = _bool(e("DIALER_ENABLED"), True)
        self.CALL_HOURS_START = _int(e("CALL_HOURS_START"), 9)
        self.CALL_HOURS_END = _int(e("CALL_HOURS_END"), 20)
        self.CALL_DAYS = e("CALL_DAYS", "1,2,3,4,5,6")        # 1=dushanba ... 7=yakshanba
        self.MAX_ATTEMPTS = _int(e("MAX_ATTEMPTS"), 3)
        self.MAX_ATTEMPTS_PER_DAY = _int(e("MAX_ATTEMPTS_PER_DAY"), 2)
        self.RETRY_MINUTES = _int(e("RETRY_MINUTES"), 120)
        self.MAX_CONCURRENT_CALLS = _int(e("MAX_CONCURRENT_CALLS"), 2)
        self.MAX_CALL_SECONDS = _int(e("MAX_CALL_SECONDS"), 300)
        self.SILENCE_TIMEOUT_SECONDS = _int(e("SILENCE_TIMEOUT_SECONDS"), 9)

        # --- Yozilish (zapis) ---
        self.BOOKING_SERVICES = [s.strip() for s in e("BOOKING_SERVICES", "Konsultatsiya").split(",") if s.strip()]
        self.WORK_HOURS = e("WORK_HOURS", "09:00-18:00")
        self.WORK_DAYS = e("WORK_DAYS", "1,2,3,4,5,6")
        self.SLOT_MINUTES = _int(e("SLOT_MINUTES"), 30)
        self.SLOT_CAPACITY = _int(e("SLOT_CAPACITY"), 1)

        # --- Sayt vidjeti ---
        self.WIDGET_ENABLED = _bool(e("WIDGET_ENABLED"), False)
        self.WIDGET_SCENARIO = e("WIDGET_SCENARIO", "maslahatchi")
        self.WIDGET_MAX_PER_HOUR = _int(e("WIDGET_MAX_PER_HOUR"), 300)   # barcha tashrif buyuruvchilar uchun jami

    # --- yordamchilar ---
    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.TIMEZONE)

    @property
    def call_days(self) -> set[int]:
        return {int(x) for x in self.CALL_DAYS.split(",") if x.strip().isdigit()}

    @property
    def work_days(self) -> set[int]:
        return {int(x) for x in self.WORK_DAYS.split(",") if x.strip().isdigit()}

    def public_ws_url(self, path: str) -> str:
        base = self.PUBLIC_URL
        if base.startswith("https://"):
            return "wss://" + base[len("https://"):] + path
        if base.startswith("http://"):
            return "ws://" + base[len("http://"):] + path
        return base + path


settings = Settings()
