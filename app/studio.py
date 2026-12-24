"""Ovoz studiyasi: ovozlar, matnni oldindan tekshirish, fonda ovozlashtirish, tarix va fayllar.

Ovozlashtirish fonda bajariladi (POST /api/jobs, keyin GET /api/jobs/{id}): telefon ekrani o'chsa yoki internet
uzilsa ham ish davom etadi va natija tarixda qoladi. O'zgarmagan gaplar qayta o'qitilmaydi.
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
import errno
import hashlib
import io
import logging
import lzma
import os
import re
import secrets
import tempfile
import time
import uuid
import zipfile
import zlib
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO
from xml.etree import ElementTree

import numpy as np
from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field, model_validator

from .audio import AudioError, clean_music, mp3_to_wav, to_opus
from .config import settings
from .cutter import weight
from .emotions import catalog, strip_tags, tone_names
from .guard import RateLimiter, admin
from .library import ID, library, new_id, public_id
from .memory import give_back, memory_mb
from .normalize import cyr_to_lat, normalize
from .scene import AMBIENCE
from .tts import (DEFAULT_ENGINE, ENGINES, Plan, Render, Stock, TTSError, get_engine, home, keep_as_was, make_plan,
                  reading_changes, render, reuse)
from .tts.base import RATE, TTSEngine
from .tts.render import breather
from .tts.gemini import MADE, PACE, day_over, limit_over, make_runs
from .web import STATIC, asset, client_ip, read_limited

log = logging.getLogger("ozbek-ovoz.studio")
router = APIRouter()
custom_voices = lambda engine: []  # noqa: E731   main.py bazadagi (rozilik bilan qo'shilgan) ovozlarni ulaydi
V1_STYLES = {"tabiiy": None, "oddiy": None, "diktor": "jiddiy"}
MUSIC_DAYS, MUSIC_MB = 7, 90                     # umumiy serverda (kichik diskda audio omborining uchdan biri); o'z kompyuterida musiqa loyihalar bilan birga turadi


# ====================================================================== so'rovlar
class TTSRequest(BaseModel):
    text: str = Field(..., max_length=200_000, description="O'zbekcha matn (lotin yoki kirill), ohang teglari bilan")
    engine: str = Field("", max_length=20, description="gapiring | gemini; bo'sh bo'lsa tanlangan ovoz qaysi tizimniki bo'lsa, o'sha")
    voice: str | None = Field(None, max_length=100, description="Ovoz id (bo'sh bo'lsa standart ovoz)")
    style: str | None = Field(None, max_length=30, description="Butun matn ohangi: xursand, reklama, pichirlab ...")
    speed: float = Field(1.0, ge=0.5, le=2.0)
    pitch: float = Field(0.0, ge=-6, le=6, description="Ovoz toni, yarim tonlarda: manfiy - yo'g'on, musbat - ingichka")
    seconds: float | None = Field(None, ge=2, le=900, description="Shu soniyaga sig'dirish (speed o'rniga)")
    dialog: bool | None = Field(None, description="'Ism: gap' qatorlari turli ovozda; bo'sh bo'lsa o'zi aniqlaydi")
    speakers: dict[str, str] = Field(default_factory=dict, max_length=200, description="{ism: ovoz id}")
    read_numbers: bool = True
    lexicon: dict[str, str] = Field(default_factory=dict, max_length=300, description="{yozilishi: o'qilishi}")
    music_id: str | None = Field(None, max_length=40)
    music_name: str = Field("", max_length=120)
    music_volume: float = Field(0.25, ge=0.0, le=1.0)
    rate: str | None = Field(None, max_length=10, description="1-versiya bilan moslik: '+10%'")
    include_base64: bool = True
    model: str = Field("", max_length=20, description="Gapiring modeli: tez | toliq | yengil")
    pace: str | None = Field(None, pattern="^(tez|sekin)$", description="Gapirish sur'ati (modelning o'z boshqaruvi): tez | sekin")
    timbre: float | None = Field(None, ge=-6, le=6, description="Tembr, yarim tonlarda, tondan alohida; bo'sh - ton bilan birga suriladi")
    ambience: str | None = Field(None, max_length=20, description="Fon tovushi: yomgir, dengiz, shamol, olov, tun, sokin")
    ambience_volume: float = Field(0.3, ge=0.0, le=1.0)
    effects_volume: float = Field(0.6, ge=0.0, le=1.0, description="[effekt: ...] tovushlarining balandligi")
    voice_volume: float = Field(0.0, ge=-12, le=6, description="Ovoz odatdagidan necha dB baland (musiqa va fon o'z joyida qoladi)")
    talaffuz: str | None = Field(None, pattern="^(diktor|toshkent)$",
                                 description="diktor - adabiy, professional diktordek; toshkent - jonli suhbatdagidek: 'men ham' - 'manam'")

    @model_validator(mode="after")
    def _whose_voice(self):
        self.engine = self.engine or home(self.voice, *self.speakers.values())
        return self

    def options(self) -> dict:
        """make_plan uchun."""
        engine, style = get_engine(self.engine), V1_STYLES.get(self.style or "", self.style)
        return {"dialog": self.dialog, "speakers": self.speakers, "read_numbers": self.read_numbers or engine.local,
                "style": engine.style(style) if style else None, "talaffuz": self.talaffuz,
                "lexicon": {k: v for k, v in self.lexicon.items() if k.strip() and v.strip() and len(k) + len(v) < 200},
                "pace": self.pace if engine.dialect else None, "model": engine.quality(self.model)}

    def scene(self) -> dict:
        """render uchun: ovozdan tashqari hamma narsa."""
        return {"pitch": self.pitch, "timbre": self.timbre, "music": _music(self), "music_volume": self.music_volume,
                "ambience": self.ambience if self.ambience in AMBIENCE else None, "ambience_volume": self.ambience_volume,
                "effects_volume": self.effects_volume, "voice_volume": self.voice_volume}

    def tempo(self) -> float:
        m = re.match(r"^\s*([+-]?\d{1,3})\s*%\s*$", self.rate or "")
        return max(0.5, min(2.0, 1 + int(m[1]) / 100)) if m else self.speed


class JobRequest(TTSRequest):
    base: str | None = Field(None, max_length=40, description="Oldingi audio id si: o'zgarmagan gaplar undan olinadi")
    redo: list[str] = Field(default_factory=list, max_length=2000, description="Qayta o'qiladigan gaplar; ['*'] - hammasi")
    draft: bool = Field(False, description="Sinab eshitish (bitta qator): tarixga yozilmaydi, bir kundan keyin o'chadi")


# ====================================================================== mehmon va chegaralar
COOKIE = "ovoz_id"


def visitor(request: Request, response: Response) -> str:
    """Tarix egasi: brauzerdagi tasodifiy belgi. Login ham, shaxsiy ma'lumot ham kerak emas."""
    if settings.PERSONAL:                                                      # shaxsiy kompyuter: telefon ham shu tarixni ko'radi
        return "shaxsiy"
    raw = request.cookies.get(COOKIE, "")
    if not re.fullmatch(r"[\w-]{24,64}", raw):
        raw = secrets.token_urlsafe(24)
    response.set_cookie(COOKIE, raw, max_age=390 * 86400, httponly=True, samesite="lax",
                        secure=request.url.scheme == "https")
    return hashlib.sha256(raw.encode()).hexdigest()[:24]


start_limiter = RateLimiter(20, 300, "Juda tez-tez bosildi. Bir necha daqiqadan keyin davom eting.", shared=True)
upload_limiter = RateLimiter(12, 600, "Fayllar juda ko\u02bbp yuklandi. O\u02bbn daqiqadan keyin davom eting.", shared=True)
check_limiter = RateLimiter(150, 60, shared=True)
day_limiter = RateLimiter(settings.MAX_DAY_CHARS, 86400,
                          f"Bir kunda ko\u02bbpi bilan {settings.MAX_DAY_CHARS:,} belgi ovozlashtirish mumkin. "
                          "Bugungi limitingiz bu matnga yetmaydi: uni qisqartiring yoki ertaga davom eting.".replace(",", " "), shared=True)

# Belgilar kam bo'lsa ham so'rov ko'p ketishi mumkin (har qatorda boshqa ovoz): bitta manzil kunlik limitni tugatmasin
day_requests = RateLimiter(200, 86400, "Bugun juda ko\u02bbp audio tayyorlandi: bir kunlik limit tugadi. Ertaga davom eting.", shared=True)


def spend(engine: TTSEngine, address: str, chars: int) -> None:
    """Bir kunlik belgilar (o'z kompyuterida chegara yo'q). Lokal model alohida hisoblanadi: Google limitiga tegmaydi."""
    day_limiter.check(f"lokal {address}" if engine.local else address, chars)


MAX_PAUSES = 300_000                             # bitta matndagi pauzalar jami, ms


# ====================================================================== ish (fonda)
RUNNING, WAITING, EACH = 2, 8, 2                 # bir vaqtda ishlaydi, navbatda turadi, bitta mehmonga
OWN_QUEUE = 100                                  # o'z kompyuterida (PERSONAL): hammasi navbatga turadi
SMALL = 700                                      # MB: shundan kichik serverda ishlar bittadan bajariladi
MIDDLE = 1500                                    # MB: shundan kichik serverda uzun audio yakka yig'iladi, model xotiradan bo'shatib turiladi


@dataclass
class Job:
    id: str
    owner: str
    req: JobRequest
    title: str
    voice: str
    created: float
    eta: float = 10.0                            # taxminiy davomiyligi, soniya
    state: str = "queued"                        # queued | reading | mixing | done | error | stopped
    done: int = 0
    total: int = 1
    began: float = 0.0
    finished: float = 0.0
    error: dict | None = None
    keep: Stock = field(default_factory=list)    # shu paytgacha tayyor gaplar
    task: asyncio.Task | None = None
    saved: int = 0                               # to'xtagan ishda saqlab qolingan gaplar soni
    address: str = ""                            # mehmon manzili: bitta odam navbatni to'ldirib qo'ymasin

    @property
    def active(self) -> bool:
        return self.state in ("queued", "reading", "mixing")

    def step(self, done: int, total: int, stage: str) -> None:
        self.done, self.total = done, max(1, total)
        self.state = "mixing" if stage == "yigish" else "reading"


jobs: dict[str, Job] = {}


def _doors() -> None:
    """Xotira tejaladi: bir vaqtda ikkita ish, bitta juda uzun matn, bitta WAV va ikkita yuklangan fayl."""
    global _gate, _long, _wavs, _uploads
    _gate, _long, _wavs, _uploads = (asyncio.Semaphore(n) for n in (RUNNING, 1, 1, 2))


_doors()


@contextlib.asynccontextmanager
async def _turn(text: str):
    """Ishning navbati: juda uzun matn bir vaqtda bitta, hammasi bo'lib RUNNING ta."""
    async with (_long if len(text) > 8000 else contextlib.nullcontext()), _gate:
        yield


def job_view(job: Job) -> dict:
    now = time.time()
    out = {"id": job.id, "state": job.state, "title": job.title, "created": job.created,
           "progress": round(job.done / job.total, 3) if job.state != "queued" else 0.0,
           "elapsed": round(now - (job.began or now), 1), "eta": round(job.eta, 1)}
    if job.state == "queued":
        out["ahead"] = sum(1 for j in jobs.values() if j.active and j.created < job.created)
    if job.error:
        out["error"] = job.error
    if job.saved:
        out["saved"] = job.saved
    if job.state == "done":
        meta = library.meta(job.id)
        out["result"] = result_view(meta) if meta else None
    return out


def estimate(plan: Plan, need: list[int], engine: TTSEngine | None = None, model: str = "") -> float:
    """Kutish vaqti: Google bir so'rovga 7-37 soniya sarflaydi (uzunligiga qarab), bir vaqtda uchta so'rov ketadi.
    Shu kompyuterdagi modelda esa o'lchangan tezligidan hisoblanadi."""
    if engine and engine.local:
        return (engine.estimate([plan.units[i] for i in need], model) if need else 0) + 2 + 0.0008 * plan.chars
    chars = sum(len(plan.units[i].text) for i in need)
    voices = len({plan.units[i].voice for i in need}) or 1
    runs = max(chars / 1500, 1, voices if voices > 2 else 1)
    lane = -(-runs // 3)
    return (lane * (10 + 0.016 * chars / runs) if need else 0) + 3 + 0.0015 * plan.chars


def spoken_seconds(plan: Plan, engine: TTSEngine | None = None) -> float:
    """Audio taxminan necha soniya chiqadi (30 ta ovozda o'lchangan o'rtacha sur'at)."""
    total = 0.0
    for u in plan.units:
        total += engine.seconds(u, weight(u.text)) if engine and engine.local else (
            0.118 * weight(u.text) * PACE.get(u.emotion or "", 1.0) / u.rate)
        total += max(0.3, breather(u.emotion)) if u.pause is None else u.pause / 1000
    return total + plan.lead / 1000


def slug(text: str) -> str:
    """Fayl nomi: "Yangi yil aksiyasi boshlandi!" -> "yangi-yil-aksiyasi"."""
    text = re.sub("[\u02bb\u02bc'\u2019\u2018`]", "", cyr_to_lat(strip_tags(text)).lower())
    text = text.replace("\u00f6", "o").replace("\u011f", "g").replace("\u015f", "sh").replace("\u00e7", "ch")
    words = re.findall(r"[a-z0-9]+", text)
    out = ""
    for w in words[:6]:
        if len(out) + len(w) > 28:
            break
        out += ("-" if out else "") + w
    return out or "ovoz"


def headline(plan: Plan) -> str:
    return re.sub(r"\s+", " ", next((u.source for u in plan.units if u.source), "Ovoz"))[:80]


async def _prepare(req: TTSRequest) -> tuple[Plan, list]:
    engine = get_engine(req.engine)
    if len(req.text) > engine.max_chars:
        raise TTSError(f"Matn juda uzun: {len(req.text):,} belgi. Ko\u02bbpi bilan {engine.max_chars:,} belgi bo\u02bblsin."
                       .replace(",", " "), "text")
    if not engine.local:                                    # shu kompyuterdagi model yuklanmagan bo'lsa ham matnni tekshirsa bo'ladi
        engine.ready(None)
    voices = await engine.voices() + engine.missing()       # hozir yo'q diktor ham taniladi: o'rniga jimgina boshqa odam o'qimasin
    default = await engine.default_voice()
    known = {v.id for v in voices}
    voice = req.voice if req.voice and (req.voice in known or req.engine not in ("gemini", "gapiring")) else default
    options = req.options()
    plan = await asyncio.to_thread(lambda: make_plan(req.text, voices, voice, salt=req.engine, dialect=engine.dialect, **options))
    if plan.lead + sum(u.pause or 0 for u in plan.units) > MAX_PAUSES:
        raise TTSError("Pauzalar jami 5 daqiqadan oshib ketdi. Ba\u02bczilarini qisqartiring.", "text")
    return plan, voices


CHAIN = 300                                      # shuncha oldingi audiogacha qidiriladi: har bir qator alohida sinab eshitilgan bo'lishi mumkin


READING = ("text", "engine", "voice", "style", "model", "pace", "dialog", "speakers", "read_numbers", "lexicon", "talaffuz")


def _old_lines(req: JobRequest) -> list[dict]:
    """Audioning bitta gapi qayta o'qilyapti (matn va sozlama o'sha): qolgan gaplari eski uslub va kalitida qoladi."""
    old = library.meta(req.base) if req.base and req.redo and "*" not in req.redo else None
    try:
        was = TTSRequest(**old["request"]) if old else None
    except (KeyError, ValueError):
        return []
    return old.get("lines") or [] if was and all(getattr(req, k) == getattr(was, k) for k in READING) else []


def _chain(rid: str | None) -> Iterator[str]:
    """Audio va u nimadan yangilangan bo'lsa, o'shalar: eng yangisidan boshlab."""
    seen: set[str] = set()
    while rid and rid not in seen and len(seen) < CHAIN and (meta := library.meta(rid)):
        seen.add(rid)
        yield rid
        rid = meta.get("base")


def _read_before(base: str | None, want: set[str]) -> set[str]:
    """Shu gaplardan qaysilarining ovozi oldingi audiolarda bor: ular qayta o'qilmaydi (_pieces ham shu yerlardan oladi)."""
    have: set[str] = set()
    for rid in _chain(base):
        have |= want & {k for keys in library.keys(rid) for k in keys}
        if have == want:
            break
    return have


async def _pieces(req: JobRequest, plan: Plan) -> tuple[Stock, set[str], list[dict]]:
    """Oldingi audiodan olinadigan gaplar. Unda yo'q gap undan ham oldingi variantlardan qidiriladi."""
    lines = _old_lines(req)
    keep_as_was(plan.units, lines)
    redo = {u.key for u in plan.units} if "*" in req.redo else set(req.redo)
    if not req.base:
        return [], redo, lines
    want = {u.key for u in plan.units} - redo
    stock: Stock = []
    for rid in _chain(req.base):
        if not want:
            break
        if any(want & set(keys) for keys in library.keys(rid)):
            stock += await library.stock(rid)
            want -= {k for keys, _ in stock for k in keys}
    return stock, redo, lines


def _music(req: TTSRequest) -> bytes | None:
    if not req.music_id:
        return None
    if not ID.fullmatch(req.music_id):
        raise HTTPException(400, "Musiqa topilmadi. Faylni qayta tanlang.")
    path = settings.DATA_DIR / "music" / f"{req.music_id}.mp3"
    try:
        data = path.read_bytes()
        path.touch()                             # ishlatilayotgan musiqa o'chib ketmasin
        return data
    except OSError:
        raise HTTPException(400, "Fon musiqasi serverda qolmagan. Faylni qayta tanlang.")


def peaks(r: Render, n: int = 640) -> list[int]:
    """To'lqin rasmi uchun balandliklar, 0-100: telefon audioni o'zi ochib hisoblamasin."""
    x, size = r.track.pcm, r.duration * RATE * r.speed / n                         # tayyor audiodagi bitta ustun - trekda shuncha
    edges = np.minimum((np.arange(n + 1) * size).astype(int), len(x))
    rms = np.sqrt(np.array([float(np.dot(x[a:b], x[a:b])) for a, b in zip(edges, edges[1:])]) / max(size, 1))
    return [int(v) for v in np.round(100 * (rms / max(rms.max(), 1e-6)) ** 0.75)]


def variant(text: str, old: str) -> bool:
    """Shu matnning yangi varianti (so'zlarining yarmidan ko'pi o'sha) yoki butunlay boshqa matnmi."""
    a, b = (Counter(re.findall(r"\w+", strip_tags(t).lower())) for t in (text, old))
    return 2 * sum((a & b).values()) >= 0.5 * (sum(a.values()) + sum(b.values()))


def make_meta(rid: str, owner: str, req: TTSRequest, r: Render, voices: list, base: dict | None) -> dict:
    names = {v.id: v.name for v in voices}
    used = list(dict.fromkeys(u.voice for u in r.plan.units))
    who = names.get(used[0], used[0]) if len(used) == 1 else f"{len(used)} ta ovoz"
    prev = base if base and variant(req.text, base["request"]["text"]) else None    # tarixda bitta guruhda turadi
    version = (prev or {}).get("version", 0) + 1
    title = headline(r.plan)
    name = f"{slug(title)}_{slug(who)}" + (f"_v{version}" if version > 1 else "")
    warn = {n["key"]: n["text"] for n in r.notes if n.get("key")}
    label, dialect, origin = get_engine(req.engine).tone_label, get_engine(req.engine).dialect, {v.id: v.base or v.id for v in voices}
    unasked = lambda u: not req.style and dialect and u.emotion == dialect.manner(req.talaffuz, origin.get(u.voice, u.voice))  # noqa: E731
    lines = [{"key": u.key, "text": u.source, "start": round(a, 3), "end": round(b, 3), "voice": u.voice,
              "voice_name": names.get(u.voice, u.voice), "speaker": u.speaker, "emotion": u.emotion, "line": u.line,
              "tone": label(u.emotion) if u.emotion and not unasked(u) else "",
              "joined": c.joined, "warn": warn.get(u.key, "")}
             for u, (a, b), c in zip(r.plan.units, r.spans, r.clips)]
    return {"id": rid, "owner": owner, "created": time.time(), "title": title, "name": name, "voice": who,
            "draft": getattr(req, "draft", False),
            "duration": round(r.duration, 2), "speed": round(r.speed, 3), "version": version,
            "root": (prev or {}).get("root") or rid, "base": (base or {}).get("id"),
            "fresh": r.fresh, "kept": len(r.plan.units) - r.fresh, "lines": lines,
            "captions": [[round(a, 3), round(b, 3), t] for a, b, t in r.captions], "peaks": peaks(r),
            "notes": [n for n in r.notes], "dialog": r.plan.dialog,
            "roles": [{"name": x.name, "voice": x.voice, "voice_name": names.get(x.voice, x.voice)} for x in r.plan.roles],
            "engine": req.engine, "request": req.model_dump(exclude={"rate", "include_base64", "base", "redo", "draft"})}


def _parent(rid: str | None) -> dict | None:
    """Variantlar guruhi uchun oldingi to'liq audio: orada bitta qatorni sinab eshitgan bo'lsa, u hisobga olinmaydi."""
    for _ in range(CHAIN):
        meta = library.meta(rid) if rid else None
        if not meta or not (meta.get("draft") or meta.get("partial")):
            return meta
        rid = meta.get("base")
    return None


def has_background(request: dict) -> bool:
    """Audioda ovozdan boshqa narsa ham bormi: musiqa, fon tovushi yoki [effekt: ...]. "Effekt" so'zining o'zi hisob emas."""
    return bool(request.get("music_id") or request.get("ambience") or re.search(r"\[\s*effekt\b", cyr_to_lat(request.get("text") or ""), re.I))


def result_view(meta: dict) -> dict:
    pub = public_id(meta["id"])
    base = f"/api/audio/{pub}/{meta['name']}"
    out = {k: v for k, v in meta.items() if k not in ("owner",)}
    return out | {"audio": f"{base}.mp3", "srt": f"{base}.srt", "wav": f"{base}.wav",
                  "ogg": f"{base}.ogg", "expires": library.expires(meta["created"]),
                  "tracks": has_background(meta["request"])}


async def _work(job: Job, stock: Stock, redo: set[str], lines: list[dict], scene: dict, voices: list) -> None:
    """Ishning o'zi. Holat eng oxirida yoziladi: mehmon "xato"ni ko'rganda tayyor gaplar allaqachon saqlangan bo'ladi."""
    req, state = job.req, "error"
    try:
        async with _turn(req.text):
            job.began, job.state = time.time(), "reading"
            r = await render(req.text, req.engine, job.voice, speed=req.tempo(), seconds=req.seconds, stock=stock,
                             redo=redo, on_progress=job.step, keep=job.keep, lines=lines, **scene, **req.options())
            job.state = "mixing"
            meta = make_meta(job.id, job.owner, req, r, voices, _parent(req.base))
            meta["base"] = req.base                                            # gaplar undan (sinovdan ham) olinadi
            stock, audio, srt = r.stock(), r.audio, r.srt
            del r                                                              # xom trek katta: saqlash paytida kerak emas
            await library.save(meta, stock, audio, srt)
            state, job.done, job.keep = "done", job.total, []
    except asyncio.CancelledError:
        state = "stopped"
    except TTSError as e:
        job.error = {"text": str(e), "code": e.code, "until": e.until}
    except AudioError as e:
        log.error("audio yig'ilmadi: %s", e)
        job.error = {"text": "Audioni yig\u02bbib bo\u02bblmadi. Qayta bosing.", "code": "audio", "until": None}
    except Exception as e:
        mark = uuid.uuid4().hex[:6]
        log.exception("ovozlashtirishda kutilmagan xato %s", mark)
        full = isinstance(e, OSError) and e.errno == errno.ENOSPC
        job.error = {"text": "Diskda joy qolmadi, audio saqlanmadi. Matnni qisqaroq bo\u02bblaklarga bo\u02bblib ko\u02bbring." if full else
                     f"Kutilmagan xato yuz berdi. Qayta bosing. Xato kodi: {mark}", "code": "server", "until": None}
    if job.keep:                                                               # tayyor gaplar keyingi urinishga qoladi
        try:
            await library.save({"id": job.id, "owner": job.owner, "created": time.time(), "partial": True,
                                "base": req.base}, list(job.keep))
        except (AudioError, OSError) as e:
            log.warning("tayyor gaplar saqlanmadi: %s", type(e).__name__)
    job.saved, job.keep = sum(len(k) for k, _ in job.keep), []
    job.finished, job.state = time.time(), state
    stock = audio = srt = None
    if len(req.text) > 4000:                                                   # uzun audiodan bo'shagan yuzlab MB darhol tizimga qaytadi
        await asyncio.to_thread(give_back)


def _forget() -> None:
    old = time.time() - 1800
    for k in [k for k, j in jobs.items() if not j.active and j.finished < old]:
        jobs.pop(k, None)


# ====================================================================== yo'llar
def sample(name: str) -> str | None:
    """Oldindan yozib qo'yilgan namuna (static/namuna): tinglash uchun Google limiti sarflanmaydi."""
    path = f"namuna/{name}.mp3"
    return asset(f"/static/{path}") if (STATIC / path).is_file() else None


def tones() -> dict:
    """Ohang va tovushlar ro'yxati, har birining namunasi bilan."""
    out = catalog()
    for kind, name in (("emotions", "ohang"), ("events", "tovush"), ("effects", "effekt")):
        out[kind] = [x | {"preview": sample(f"{name}-{x['key']}")} for x in out[kind]]
    return out


def scenery() -> list[dict]:
    """Fon tovushlari ro'yxati, namunasi bilan."""
    return [{"key": k, "label": label, "note": note, "preview": sample("fon-" + k)} for k, (label, note) in AMBIENCE.items()]


EXAMPLES = ("reklama", "video", "dialog", "hikoya", "multfilm", "tabrik", "yangilik", "avtojavob", "ertak", "vazira", "kitob")


def examples(kind: str = "misol-") -> dict:
    """Bosh sahifadagi namuna matnlarning tayyor audiosi: {kalit: manzil}. Har tizimning namunasi o'z ovozida."""
    return {k: url for k in EXAMPLES if (url := sample(kind + k))}


async def voice_rows(engine: str) -> list[dict]:
    """Bitta tizimning ovozlari: o'ziniki va egasining roziligi bilan qo'shilganlari."""
    rows = [v.as_dict() | {"engine": engine, "preview": sample("ovoz-" + v.id.lstrip("@").lower())}
            for v in await get_engine(engine).voices()]
    known = {v["id"] for v in rows}
    for row in custom_voices(engine):
        if row["voice_id"] not in known:
            rows.insert(0, {"id": row["voice_id"], "name": row["name"], "gender": "", "note": "sizning ovozingiz", "engine": engine,
                            "cloned": True, "tone": "", "group": "Sizning ovozlaringiz", "tags": [], "preview": None})
    return rows


@router.get("/api/voices", dependencies=[Depends(admin)])
async def api_voices(engine: str = ""):
    """Tizim yozilmasa hamma tizimning ovozlari qaytadi (boshqa dasturlar uchun): qaysi biriniki - har ovozning "engine" ida."""
    everyone, engine = not engine, engine or DEFAULT_ENGINE
    eng, voices = get_engine(engine), await voice_rows(engine)
    for name, other in ENGINES.items() if everyone else ():
        if name != engine and other.available():
            with contextlib.suppress(TTSError):                  # bittasining xizmati javob bermasa ham qolganlari ko'rinadi
                voices += await voice_rows(name)
    default = None
    if voices:
        try:
            default = await eng.default_voice()
        except TTSError:
            default = voices[0]["id"]
    return {"engine": eng.info(), "voices": voices, "default": default, "styles": eng.styles(sample), "presets": eng.presets(),
            "missing": {v.id: v.name for v in eng.missing()},          # saqlangan loyihada bo'lishi mumkin: sahifa ismini aytadi
            "speech": eng.dialect.speech if eng.dialect else {},      # uslub tanlanmaganda talaffuzga qarab qaysi biri ishlashi
            "names": tone_names(eng.dialect), "sounds": eng.sounds(sample), "examples": examples("gmisol-" if eng.local else "misol-")}


def limit_state(voices: Iterable[str] = ("",)) -> dict | None:
    """Google'ning bugungi limiti butunlay tugagan bo'lsa - qachon ochiladi. Faqat bitta diktorning kaliti tugagan bo'lsa, "voice" da
    o'sha diktor: qolgan ovozlar ishlayveradi."""
    for voice in voices:
        if until := day_over(voice):
            return {"until": until} | ({"voice": voice} if voice in MADE and not day_over() else {})
    return None


@router.post("/api/check", dependencies=[Depends(admin)])
async def api_check(req: JobRequest, request: Request):
    """Matn yozilayotganda: so'zlovchilar va ularga tanlangan ovoz, xato teglar, sonlar qanday o'qilishi, davomiyligi."""
    check_limiter.check(client_ip(request))
    limit = lambda *voices: limit_state(("", *voices)) if req.engine == "gemini" else None  # noqa: E731
    try:
        plan, _ = await _prepare(req)
    except TTSError as e:
        return {"problem": str(e), "code": e.code, "units": 0, "seconds": 0, "roles": [], "unknown": [], "changes": [],
                "dialog": False, "fresh": 0, "chars": len(req.text), "limit": limit(), "cannot": [], "weak": [], "flat": [], "needs": [], "lost": []}
    options, engine = req.options(), get_engine(req.engine)
    changes = await asyncio.to_thread(reading_changes, req.text, options["read_numbers"], options["lexicon"], engine.dialect, req.talaffuz)
    have = _read_before(req.base, {u.key for u in plan.units})
    left = list(dict.fromkeys(u.voice for u in plan.units if u.key not in have))      # hali o'qilmagan gaplarning ovozlari
    problem, code, lost = "", "", []
    for voice in left if not engine.local else ():                             # lokal model yuklanmagani "needs" da aytiladi
        try:
            engine.ready(req.model, voice)
        except TTSError as e:
            problem, code = problem or str(e), code or e.code
            lost += [voice] if e.code == "voice" else []
    out = {"problem": problem, "code": code, "chars": len(req.text), "units": len(plan.units),
           "seconds": round(spoken_seconds(plan, engine) / req.tempo(), 1),
           "dialog": plan.dialog, "roles": [vars(r) for r in plan.roles], "unknown": plan.unknown, "cannot": plan.cannot, "weak": plan.weak, "flat": plan.flat,
           "changes": changes[:200], "fresh": sum(u.key not in have for u in plan.units), "limit": limit(*left),
           "needs": engine.lacking({u.voice for u in plan.units}, req.model), "lost": lost}
    return out


def _place(owner: str, address: str, req: JobRequest) -> Job | None:
    """Yangi ishga joy bormi. Aynan shu ish allaqachon ketayotgan bo'lsa, o'sha qaytadi (tugma ikki marta bosilgan)."""
    active = [j for j in jobs.values() if j.active]
    for j in active:
        if j.owner == owner and j.req == req:
            return j
    if settings.PERSONAL:
        if len(active) >= OWN_QUEUE:
            raise HTTPException(503, "Hozir navbat to\u02bbla. Bir daqiqadan keyin qayta bosing.")
        return None
    if sum(j.owner == owner for j in active) >= EACH or sum(j.address == address for j in active) >= 2 * EACH:
        raise HTTPException(429, "Oldingi audio hali tayyorlanyapti. Tugashini kuting yoki to\u02bbxtating.")
    if len(active) >= RUNNING + WAITING:
        raise HTTPException(503, "Hozir navbat to\u02bbla. Bir daqiqadan keyin qayta bosing.")
    return None


@router.post("/api/jobs", dependencies=[Depends(admin)], status_code=202)
async def api_start(req: JobRequest, request: Request, owner: str = Depends(visitor)):
    """Ovozlashtirishni boshlaydi va darhol ish id sini qaytaradi."""
    _forget()
    address = client_ip(request)
    if same := _place(owner, address, req):
        return job_view(same)
    start_limiter.check(address)
    plan, voices = await _prepare(req)
    engine, scene = get_engine(req.engine), req.scene()
    stock, redo, lines = await _pieces(req, plan)
    need = [i for i, c in enumerate(reuse(plan.units, stock, redo, engine.local)) if c is None]
    for voice in {plan.units[i].voice for i in need}:
        engine.ready(req.model, voice)
    limited = limit_state(plan.units[i].voice for i in need) if req.engine == "gemini" else None
    if limited:
        raise TTSError(limit_over(limited["until"], limited.get("voice", "")), "limit_day", limited["until"])
    if same := _place(owner, address, req):                                    # tayyorlanguncha yana bosilgan bo'lishi mumkin
        return job_view(same)
    if need and req.engine == "gemini":
        day_requests.check(address, len(make_runs([plan.units[i] for i in need])))
    spend(engine, address, sum(len(plan.units[i].text) for i in need))
    job = Job(new_id(), owner, req, headline(plan), plan.voice, time.time(), estimate(plan, need, engine, req.model),
              total=max(1, plan.chars), address=address)
    jobs[job.id] = job
    job.task = asyncio.create_task(_work(job, stock, redo, lines, scene, voices))
    return job_view(job)


@router.get("/api/jobs/{rid}", dependencies=[Depends(admin)])
async def api_job(rid: str):
    job = jobs.get(rid)
    if job:
        return job_view(job)
    meta = library.meta(rid)                                                   # server qayta ishga tushgan bo'lsa ham
    if meta and meta.get("partial"):                                           # yarmida to'xtagan: tayyor gaplari saqlangan
        return {"id": rid, "state": "stopped", "restarted": True, "progress": 0.0, "title": "", "created": meta["created"],
                "saved": sum(len(k) for k in library.keys(rid))}
    if meta:
        return {"id": rid, "state": "done", "progress": 1.0, "title": meta["title"], "created": meta["created"],
                "result": result_view(meta)}
    raise HTTPException(404, "Bu audio endi tayyorlanmayapti: server yangilangan bo\u02bblishi mumkin. Matningiz saqlangan, qayta bosing.")


@router.delete("/api/jobs/{rid}", dependencies=[Depends(admin)])
async def api_stop(rid: str):
    """To'xtatish. Tayyor bo'lgan gaplar saqlanadi: davom ettirilsa, qayta o'qilmaydi."""
    job = jobs.get(rid)
    if not job:
        raise HTTPException(404, "Bu audio endi tayyorlanmayapti: server yangilangan bo\u02bblishi mumkin. Matningiz saqlangan, qayta bosing.")
    if job.active and job.task:
        job.task.cancel()
        await asyncio.wait([job.task], timeout=5)
    return job_view(job)


@router.get("/api/history", dependencies=[Depends(admin)])
async def api_history(owner: str = Depends(visitor)):
    active = [job_view(j) for j in jobs.values() if j.owner == owner and j.active and not j.req.draft]      # sinov asosiy ish emas
    rows = []
    for v in library.mine(owner, 5000 if settings.PERSONAL else 500):
        base = f"/api/audio/{public_id(v['id'])}/{v['name']}"
        rows.append({k: v.get(k) for k in ("id", "title", "created", "duration", "voice", "version", "root", "name", "engine")}
                    | {"audio": f"{base}.mp3", "srt": f"{base}.srt", "expires": library.expires(v["created"])})
    return {"items": rows, "active": active, "keep_days": settings.RENDER_KEEP_DAYS, "limit": limit_state()}


@router.get("/api/history/{rid}", dependencies=[Depends(admin)])
async def api_history_item(rid: str):
    meta = library.meta(rid)
    if not meta or meta.get("partial"):
        raise HTTPException(404, "Bu audio saqlash muddati tugab, o\u02bbchirilgan.")
    return result_view(meta)


@router.delete("/api/history/{rid}", dependencies=[Depends(admin)])
async def api_history_delete(rid: str):
    if not library.meta(rid):
        raise HTTPException(404, "Bu audio allaqachon o\u02bbchirilgan.")
    library.delete(rid)
    jobs.pop(rid, None)
    return {"ok": True}


@router.get("/api/audio/{pub}/{name}", include_in_schema=False)
async def api_audio(pub: str, name: str, request: Request, yuklash: int = 0, trek: str = ""):
    """Tayyor fayl. Havoladagi id ni taxmin qilib bo'lmaydi, shuning uchun havolani olgan odam tinglay oladi.

    trek (WAV va OGG uchun): ovoz - musiqa va fonsiz, fon - ovozsiz, asl - ishlov berilmagan ovozning o'zi."""
    m = re.fullmatch(r"([a-z0-9_-]{1,90})\.(mp3|srt|wav|ogg)", name)
    folder = library.root / pub
    if not m or not ID.fullmatch(pub) or not (folder / "audio.mp3").is_file():
        raise HTTPException(404, "Bu audio topilmadi: saqlash muddati tugagan bo\u02bblishi mumkin.")
    headers = {"Cache-Control": "private, max-age=86400"}
    place = "attachment" if yuklash or m[2] != "mp3" else "inline"
    if m[2] in ("wav", "ogg"):
        if trek not in ("", "ovoz", "fon", "asl"):
            raise HTTPException(400, "Bunday trek yo\u02bbq: ovoz, fon yoki asl.")
        address = client_ip(request)
        if _sending[address] >= EACH or _sending.total() >= 6:
            raise HTTPException(429, "Oldingi fayl (WAV yoki OGG) hali yuklab olinyapti. U tugagach qayta bosing.")
        upload_limiter.check(address)
        _sending[address] += 1
        try:
            async with _wavs:
                file = await _wav(folder, trek, m[2] == "ogg")
        except BaseException:
            _sent(address)
            raise
        given = f"{m[1]}_{trek}.{m[2]}" if trek else name
        return Once(file, address, media_type="audio/ogg" if m[2] == "ogg" else "audio/wav", headers=headers | {
            "Content-Disposition": f'{place}; filename="{given}"', "Content-Length": str(os.fstat(file.fileno()).st_size)})
    file, kind = ("audio.mp3", "audio/mpeg") if m[2] == "mp3" else ("subtitr.srt", "application/x-subrip")
    return FileResponse(folder / file, media_type=kind, filename=name, content_disposition_type=place, headers=headers)


_sending: Counter = Counter()                    # hozir yuklab olinayotgan WAV'lar: manzil -> soni


def _sent(address: str) -> None:
    _sending[address] -= 1
    if _sending[address] <= 0:
        del _sending[address]


class Once(StreamingResponse):
    """Vaqtinchalik faylni bo'lib-bo'lib yuboradi va yopadi, yuklab olish yarmida uzilsa yoki bir soatga cho'zilsa ham."""

    def __init__(self, file: IO[bytes], address: str, **options):
        super().__init__(iter(lambda: file.read(1 << 18), b""), **options)
        self.file, self.address = file, address

    async def __call__(self, scope, receive, send):
        try:
            await asyncio.wait_for(super().__call__(scope, receive, send), 3600)
        except asyncio.TimeoutError:
            log.info("WAV bir soatda yuklab olinmadi, to'xtatildi")
        finally:
            self.file.close()
            _sent(self.address)


async def _wav(folder: Path, only: str = "", opus: bool = False) -> IO[bytes]:
    """WAV so'ralganda saqlangan bo'laklardan yig'iladi (mp3 dan emas); bo'laklar qolmagan bo'lsa mp3 dan ochiladi.
    opus - Telegram ovozli xabari ko'rinishida (OGG/Opus).

    Hajmi 170 MB gacha, shuning uchun xotirada emas, vaqtinchalik faylda. Fayl nomi darhol o'chiriladi: yuklab olish
    yarmida uzilsa ham diskda hech narsa qolmaydi.
    """
    meta = library._read(folder / "meta.json") or {}
    long = meta.get("duration", 0) > settings.WAV_MINUTES * 60
    if long and (only or not opus):
        raise HTTPException(400, f"{'Alohida trek' if only else 'WAV'} {settings.WAV_MINUTES} daqiqagacha bo\u02bblgan audio uchun. MP3 ni yuklab oling.")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        path = os.path.join(tmp, "ovoz.wav")
        try:
            if long:                                                           # soatlik OGG kichik: tayyor mp3 dan, WAV yig'ilmaydi
                raise ValueError("uzun audio")
            req = TTSRequest(**meta["request"])
            if only == "fon" and not has_background(meta["request"]):
                raise HTTPException(400, "Bu audioda musiqa ham, fon tovushi ham yo\u02bbq.")
            options = req.options()                                            # rollar o'sha paytdagi ovozida qoladi, yangi model yuklangan bo'lsa ham
            options["speakers"] = {r["name"]: r["voice"] for r in meta.get("roles") or []} | options["speakers"]
            await render(req.text, req.engine, req.voice, speed=meta.get("speed", 1.0), stock=await library.stock(meta["id"]),
                         fresh_ok=False, wav=path, only=only or None, lines=meta.get("lines"), **req.scene(), **options)
        except (KeyError, ValueError, TTSError, AudioError, HTTPException) as e:
            if only:                                                           # alohida trek faqat bo'laklardan yig'iladi
                raise e if isinstance(e, HTTPException) else HTTPException(
                    400, "Alohida trek uchun audio qismlari saqlanmagan. Matnni ochib, qayta ovozlashtiring.")
            log.info("WAV bo'laklardan yig'ilmadi (%s), mp3 dan ochiladi", type(e).__name__)
            if opus:
                path = str(folder / "audio.mp3")
            else:
                await mp3_to_wav(str(folder / "audio.mp3"), path)
        if opus:
            await to_opus(path, os.path.join(tmp, "ovoz.ogg"))
            path = os.path.join(tmp, "ovoz.ogg")
        return open(path, "rb")


# ---------------------------------------------------------------------- fayl yuklash
@router.post("/api/music", dependencies=[Depends(admin)])
async def api_music(request: Request, file: UploadFile = File(...)):
    upload_limiter.check(client_ip(request))
    async with _uploads:
        data = await read_limited(file, 30 * 1024 * 1024, "Musiqa fayli juda katta: 30 MB dan oshmasin.")
        if not data:
            raise HTTPException(400, "Fayl bo\u02bbsh. Boshqa fayl tanlang.")
        try:
            ready, seconds = await clean_music(data)
        except AudioError as e:
            raise HTTPException(400, str(e))
    folder = settings.DATA_DIR / "music"
    folder.mkdir(parents=True, exist_ok=True)
    mid = new_id()
    try:
        (folder / f"{mid}.mp3").write_bytes(ready)
    except OSError:
        (folder / f"{mid}.mp3").unlink(missing_ok=True)
        raise HTTPException(507, "Serverda joy tugadi. Birozdan keyin qayta urinib ko\u02bbring.")
    sweep_music()
    return {"music_id": mid, "name": (file.filename or "musiqa")[:120], "seconds": round(seconds, 1)}


def sweep_music() -> None:
    files = []
    for f in (settings.DATA_DIR / "music").glob("*"):
        try:
            files.append((f.stat().st_mtime, f.stat().st_size, f))
        except OSError:
            pass
    total = sum(size for _, size, _ in files)
    days, most = (36500, 5000) if settings.PERSONAL else (MUSIC_DAYS, min(MUSIC_MB, settings.RENDER_STORE_MB / 3))
    for mtime, size, f in sorted(files, key=lambda x: x[0])[:-1]:
        if mtime < time.time() - days * 86400 or total > most * 1024 * 1024 or f.suffix != ".mp3":
            f.unlink(missing_ok=True)
            total -= size


@router.post("/api/document", dependencies=[Depends(admin)])
async def api_document(request: Request, file: UploadFile = File(...)):
    """Word (.docx) yoki matn (.txt, .srt) faylidan matn."""
    upload_limiter.check(client_ip(request))
    data = await read_limited(file, 10 * 1024 * 1024, "Fayl juda katta: 10 MB dan oshmasin.")
    text = await asyncio.to_thread(read_document, data, file.filename or "")
    text = re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t\u00a0]+", " ", text.replace("\r\n", "\n"))).strip()
    if not text:
        raise HTTPException(400, "Bu faylda matn topilmadi.")
    most = max(e.max_chars for e in ENGINES.values())
    return {"text": text[:most], "cut": len(text) > most}


def read_document(data: bytes, name: str) -> str:
    if data[:4] == b"PK\x03\x04":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z, z.open("word/document.xml") as f:
                xml = f.read(5 * 1024 * 1024 + 1)
            if len(xml) > 5 * 1024 * 1024:
                raise HTTPException(400, "Bu Word fayli juda katta. Matnni nusxalab qo\u02bbying.")
            if b"<!DOCTYPE" in xml or b"\0" in xml:                             # Word bunday yozmaydi: ataylab shishiradigan fayl
                raise ValueError("DOCTYPE")
            w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
            mc = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
            root, lines = ElementTree.fromstring(xml), []
            for box in root.iter(mc + "AlternateContent"):                     # yozuv maydoni faylda ikki nusxada turadi
                for copy in box.findall(mc + "Fallback"):
                    box.remove(copy)

            def own(node):                                                     # ichki xatboshilar o'z navbatida o'qiladi
                for n in node:
                    if n.tag != w + "p":
                        yield n
                        yield from own(n)
            for p in root.iter(w + "p"):
                bits = [n.text or "" if n.tag == w + "t" else "\n" if n.tag == w + "br" else " " if n.tag == w + "tab" else ""
                        for n in own(p)]
                lines.append("".join(bits))
            return "\n".join(lines)
        except (KeyError, zipfile.BadZipFile, ElementTree.ParseError, OSError, RuntimeError, ValueError, LookupError, EOFError,
                zlib.error, lzma.LZMAError):
            raise HTTPException(400, "Bu fayl Word hujjati emas yoki buzilgan. Matnni nusxalab qo\u02bbying.")
    if data[:4] == b"%PDF" or data[:4] == b"\xd0\xcf\x11\xe0" or name.lower().endswith((".pdf", ".doc")):
        raise HTTPException(400, "Bu turdagi fayl ochilmaydi. Word (.docx) yoki .txt tanlang, yoki matnni nusxalab qo\u02bbying.")
    for code in ("utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", "cp1251"):
        try:
            text = data.decode(code)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise HTTPException(400, "Bu fayl matn emas. Word (.docx) yoki .txt tanlang.")
    if sum(1 for c in text[:4000] if ord(c) < 32 and c not in "\n\r\t\f") > 5:
        raise HTTPException(400, "Bu fayl matn emas. Word (.docx) yoki .txt tanlang.")
    if name.lower().endswith(".srt") or re.search(r"^\d\d:\d\d:\d\d[,.]\d+ --> ", text, re.M):     # subtitr: faqat matni
        text = re.sub(r"\n\s*\n", "\n", text)                                 # bo'sh qatorlar pastdagi qidiruvni sekinlashtiradi
        text = re.sub(r"(?m)^\s*\d+\s*$\n^\s*\d\d:\d\d:\d\d[,.]\d+ --> .*$\n?", "", text)
    return text


# ---------------------------------------------------------------------- tashqi API (bitta so'rov - tayyor audio)
async def _once(req: TTSRequest, request: Request) -> Render:
    address = client_ip(request)
    start_limiter.check(address)
    plan, _ = await _prepare(req)
    engine, scene = get_engine(req.engine), req.scene()
    for voice in {u.voice for u in plan.units}:
        engine.ready(req.model, voice)
    spend(engine, address, plan.chars)
    async with _turn(req.text):
        return await render(req.text, req.engine, plan.voice, speed=req.tempo(), seconds=req.seconds, **scene, **req.options())


@router.post("/api/tts", dependencies=[Depends(admin)], response_class=Response)
async def api_tts(req: TTSRequest, request: Request):
    """MP3 qaytaradi (to'g'ridan-to'g'ri fayl)."""
    result = await _once(req, request)
    return Response(result.audio, media_type="audio/mpeg",
                    headers={"Content-Disposition": 'attachment; filename="ovoz.mp3"'})


@router.post("/api/tts/full", dependencies=[Depends(admin)])
async def api_tts_full(req: TTSRequest, request: Request):
    """Video uchun: MP3 + SRT subtitr + o'qilgan matn (+ ixtiyoriy base64)."""
    result = await _once(req, request)
    out = {**save_reply(result.audio, result.srt), "srt": result.srt, "text": result.text,
           "duration": round(result.duration, 2), "notes": result.notes}
    if req.include_base64:
        out["audio_base64"] = base64.b64encode(result.audio).decode()
    return out


def save_reply(audio: bytes, srt: str | None = None) -> dict:
    """Bir kunlik fayl: tashqi API natijasi va agent javoblari."""
    rid = new_id()
    library.root.mkdir(parents=True, exist_ok=True)
    (library.root / f"{rid}.mp3").write_bytes(audio)
    out = {"id": rid, "audio_url": f"/api/renders/{rid}.mp3"}
    if srt is not None:
        (library.root / f"{rid}.srt").write_text(srt, encoding="utf-8")
        out["srt_url"] = f"/api/renders/{rid}.srt"
    library.sweep()
    return out


@router.get("/api/renders/{name}", include_in_schema=False)
def api_render_file(name: str):
    # nomlar 128-bit tasodifiy, shuning uchun havolaning o'zi kalit vazifasini bajaradi (vidjet uchun ham)
    if not re.fullmatch(r"[0-9a-f]{32}\.(mp3|srt)", name):
        raise HTTPException(404)
    path = library.root / name
    if not path.is_file():
        raise HTTPException(404, "Fayl muddati o\u02bbtgan (24 soat).")
    media = "audio/mpeg" if name.endswith(".mp3") else "application/x-subrip"
    return FileResponse(path, media_type=media, filename=f"ovoz{path.suffix}")


@router.post("/api/normalize", dependencies=[Depends(admin)])
def api_normalize(req: TTSRequest):
    return {"text": normalize(strip_tags(req.text[:settings.MAX_TTS_CHARS]), req.read_numbers, req.lexicon or None)}


# ====================================================================== ishga tushirish va to'xtatish
sweepers = [sweep_music]                         # har soatda bir marta: eski fayllarni tozalash


async def _hourly() -> None:
    while True:
        await asyncio.sleep(3600)
        try:
            for clean in (library.sweep, *sweepers):
                await asyncio.to_thread(clean)
            _forget()
        except Exception:
            log.exception("eski fayllarni tozalashda xato")


_cleaner: asyncio.Task | None = None


async def start() -> None:
    global _cleaner, RUNNING
    size = memory_mb()
    settings.TIGHT = bool(size and size < MIDDLE)
    RUNNING = 1 if size and size < SMALL else 2
    log.info("Xotira: %s, bir vaqtda %d ta ish", f"{size} MB" if size else "cheklanmagan", RUNNING)
    _doors()
    await asyncio.to_thread(library.load)
    (settings.DATA_DIR / "music").mkdir(parents=True, exist_ok=True)
    sweep_music()
    if not settings.PERSONAL:                                                  # endi vaqtinchalik diskda (audio.scene_folder): eski nusxasi joy olmasin
        for f in (settings.DATA_DIR / "sahna").glob("*-*.wav"):
            f.unlink(missing_ok=True)
    _cleaner = asyncio.create_task(_hourly())
    _warmers[:] = [asyncio.create_task(_warm(e)) for e in ENGINES.values()]


_warmers: list[asyncio.Task] = []


async def _warm(engine: TTSEngine) -> None:
    """Shu kompyuterdagi model fonda tayyorlanadi: sayt shu payt ham ochiq, birinchi audio kutib qolmaydi."""
    try:
        await engine.warm()
    except Exception:
        log.exception("%s tayyorlanmadi", engine.label)


async def stop() -> None:
    for t in [_cleaner, *_warmers]:
        if t:
            t.cancel()
    tasks = [j.task for j in jobs.values() if j.active and j.task]
    for t in tasks:
        t.cancel()
    if tasks:
        await asyncio.wait(tasks, timeout=8)
    for e in ENGINES.values():
        await e.close()
    jobs.clear()
