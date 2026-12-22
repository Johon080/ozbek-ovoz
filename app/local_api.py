"""Shu kompyuterdagi model fayllari, saqlangan loyihalar va tashqi dasturlar uchun sodda REST yo'llari (/api/v1)."""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from . import studio
from .config import settings
from .guard import RateLimiter, admin, admin_strict, auth_configured
from .library import ID, library, new_id, public_id
from .tts import DEFAULT_ENGINE, ENGINES, TTSError
from .tts.gapiring import GapiringEngine, offered, usual

log = logging.getLogger("ozbek-ovoz.lokal")
router = APIRouter(dependencies=[Depends(admin)])


# ====================================================================== model fayllari
def _local() -> GapiringEngine:
    engine = ENGINES.get("gapiring")
    if not isinstance(engine, GapiringEngine):
        raise HTTPException(404, "Gapiring bu saytda yoqilmagan.")
    return engine


async def keeper(request: Request) -> None:
    """Model fayllarini kompyuter egasi boshqaradi; umumiy saytda mehmon emas, faqat paroli bor admin."""
    if not settings.PERSONAL:
        await admin_strict(request)


def _known(name: str) -> str:
    if name not in offered():
        raise HTTPException(404, "Bunday model yo\u02bbq.")
    return name


@router.get("/api/models")
async def api_models():
    """Har bir modelning hajmi, holati (absent | loading | ready | error) va yuklanish foizi."""
    engine = _local()
    return {"available": engine.available(), "trouble": engine.trouble(), "default": usual(), "models": engine.models()}


@router.post("/api/models/{name}", status_code=202, dependencies=[Depends(keeper)])
async def api_model_get(name: str):
    """Modelni fonda yuklab olishni boshlaydi. Uzilib qolgan bo'lsa, kelgan joyidan davom etadi."""
    engine, name = _local(), _known(name)
    if engine.trouble():
        raise TTSError(f"Gapiring hali sozlanmagan: {engine.trouble()}.", "model")
    engine.store.start(name)
    return engine.store.status(name)


@router.delete("/api/models/{name}", dependencies=[Depends(keeper)])
async def api_model_remove(name: str):
    """Yuklanayotgan bo'lsa to'xtatadi (kelgani saqlanadi), tayyor bo'lsa faylini o'chiradi."""
    engine, name = _local(), _known(name)
    if name in engine.store.tasks:
        engine.store.stop(name)
        await engine.store.wait(name)
    elif any(j.active and j.req.engine == "gapiring" for j in studio.jobs.values()):
        raise HTTPException(409, "Hozir ovoz tayyorlanyapti. Tugagach o\u02bbchiring.")
    else:
        await engine.release(name)
        try:
            engine.store.remove(name)
        except OSError as e:                                      # Windows: boshqa dastur (antivirus) faylni ushlab turibdi
            log.warning("model o'chirilmadi (%s): %s", name, e)
            raise HTTPException(409, "Model fayli hozir band. Birozdan keyin qayta urinib ko\u02bbring.")
    return engine.store.status(name)


# ====================================================================== loyihalar
PROJECTS, PROJECT_SIZE = 200, 1_600_000                     # bitta odamga; bayt
save_limiter = RateLimiter(60, 300, "Juda tez-tez saqlandi. Birozdan keyin davom eting.", shared=True)


async def shelf_here() -> None:
    """Loyihalar o'z kompyuterida va parolli serverda shu yerda turadi. Parolsiz umumiy saytda - mehmonning o'z brauzerida:
    begona odam serverning diskini to'ldira olmaydi, matni ham serverda qolmaydi."""
    if not (settings.PERSONAL or auth_configured()):
        raise HTTPException(404, "Bu saytda loyihalar brauzerning o\u02bbzida saqlanadi.")


class Project(BaseModel):
    id: str | None = Field(None, max_length=40)
    name: str = Field(..., min_length=1, max_length=80)
    data: dict = Field(default_factory=dict, description="Sahifa holati: matn, ovoz, uslub, sozlamalar, oxirgi audio id si")


def _folder(owner: str) -> Path:
    return settings.DATA_DIR / "loyiha" / owner


def _read(path: Path) -> dict | None:
    try:
        row = json.loads(path.read_text(encoding="utf-8"))
        return row if isinstance(row, dict) and ID.fullmatch(str(row.get("id", ""))) else None
    except (OSError, ValueError):
        return None


BRIEF = ("id", "name", "saved", "engine", "chars")


@router.get("/api/projects", dependencies=[Depends(shelf_here)])
async def api_projects(owner: str = Depends(studio.visitor)):
    def brief() -> list[dict]:                                    # matnlar emas, faqat ro'yxat xotirada qoladi
        return [{k: r.get(k) for k in BRIEF} for f in _folder(owner).glob("*.json") if (r := _read(f))]
    return {"items": sorted(await asyncio.to_thread(brief), key=lambda r: -(r["saved"] or 0))}


@router.post("/api/projects", dependencies=[Depends(shelf_here)])
async def api_project_save(project: Project, request: Request, owner: str = Depends(studio.visitor)):
    save_limiter.check(studio.client_ip(request))
    rid = project.id or new_id()
    if not ID.fullmatch(rid):
        raise HTTPException(400, "Loyiha belgisi noto\u02bbg\u02bbri.")
    folder = _folder(owner)
    if len(json.dumps(project.data)) > PROJECT_SIZE:
        raise HTTPException(413, "Loyiha juda katta: matnni ikkiga bo\u02bbling.")
    path = folder / f"{rid}.json"
    if not path.exists() and sum(1 for _ in folder.glob("*.json")) >= PROJECTS:
        raise HTTPException(409, f"Loyihalar soni {PROJECTS} taga yetdi. Keraksizini o\u02bbchiring.")
    row = {"id": rid, "name": project.name.strip()[:80] or "Loyiha", "saved": time.time(),
           "engine": str(project.data.get("engine", ""))[:20], "chars": len(str(project.data.get("text", ""))), "data": project.data}

    def write() -> None:
        folder.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(row), encoding="utf-8")
            tmp.replace(path)
        except OSError:
            tmp.unlink(missing_ok=True)
            raise
    await asyncio.to_thread(write)
    return {k: row[k] for k in BRIEF}


@router.get("/api/projects/{rid}", dependencies=[Depends(shelf_here)])
async def api_project(rid: str, owner: str = Depends(studio.visitor)):
    row = _read(_folder(owner) / f"{rid}.json") if ID.fullmatch(rid) else None
    if not row:
        raise HTTPException(404, "Bu loyiha topilmadi.")
    return row


@router.delete("/api/projects/{rid}", dependencies=[Depends(shelf_here)])
async def api_project_delete(rid: str, owner: str = Depends(studio.visitor)):
    if not ID.fullmatch(rid) or not (path := _folder(owner) / f"{rid}.json").is_file():
        raise HTTPException(404, "Bu loyiha allaqachon o\u02bbchirilgan.")
    path.unlink()
    return {"ok": True}


# ====================================================================== tashqi dasturlar uchun qisqa yo'llar
@router.get("/api/v1/health")
async def v1_health():
    active = [j for j in studio.jobs.values() if j.active]
    return {"ok": True, "default_engine": DEFAULT_ENGINE, "queue": len(active),
            "engines": {n: {"available": e.available(), "local": e.local,
                            **({"models": {m["key"]: m["state"] for m in e.models()}} if isinstance(e, GapiringEngine) else {})}
                        for n, e in ENGINES.items()}}


@router.get("/api/v1/voices")
async def v1_voices(engine: str = DEFAULT_ENGINE):
    return {k: v for k, v in (await studio.api_voices(engine)).items() if k in ("voices", "default", "styles")}


@router.get("/api/v1/presets")
async def v1_presets(engine: str = DEFAULT_ENGINE):
    return {"presets": (await studio.api_voices(engine))["presets"]}


@router.post("/api/v1/synthesis", status_code=202)
async def v1_synthesis(req: studio.JobRequest, request: Request, owner: str = Depends(studio.visitor)):
    return await studio.api_start(req, request, owner)


@router.get("/api/v1/jobs/{rid}")
async def v1_job(rid: str):
    """Ishning holati va foizi; tayyor bo'lsa - fayllar manzili (result.audio, wav, ogg, srt)."""
    return await studio.api_job(rid)


@router.post("/api/v1/jobs/{rid}/cancel")
async def v1_cancel(rid: str):
    return await studio.api_stop(rid)


@router.get("/api/v1/downloads/{rid}.{kind}")
async def v1_download(rid: str, kind: str):
    meta = library.meta(rid)
    if not meta or meta.get("partial") or not re.fullmatch("mp3|wav|ogg|srt", kind):
        raise HTTPException(404, "Bu audio topilmadi.")
    return RedirectResponse(f"/api/audio/{public_id(rid)}/{meta['name']}.{kind}?yuklash=1", 307)
