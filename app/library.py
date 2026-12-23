"""Tayyor audiolar ombori: har bir audio o'z papkasida, jami hajmi va saqlash muddati cheklangan.

renders/<id>/  audio.mp3, subtitr.srt, meta.json va bo'laklar (clips.flac + clips.json). Bo'laklar bitta gapni qayta
o'qitish, matn o'zgarganda faqat yangi gapni o'qitish va WAV uchun kerak. Joy tugasa avval eski bo'laklar, keyin eski
audiolarning o'zi o'chiriladi.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import shutil
import threading
import time
import uuid
from pathlib import Path

from .audio import AudioError, decode_to_pcm, encode_flac
from .config import settings
from .tts import Clip, Stock
from .tts.base import EMPTY, RATE

log = logging.getLogger("ozbek-ovoz.library")
MB = 1024 * 1024
SPARE = 5 * MB                                              # baza, subtitr va jurnallarga doim qoladigan joy
ID = re.compile(r"[0-9a-f]{32}")
BRIEF = ("title", "created", "duration", "voice", "version", "root", "owner", "name", "engine", "draft")


def public_id(rid: str) -> str:
    """Havolalarda ko'rinadigan id: undan asl id ni (matnni ko'rish, o'chirish huquqini) bilib bo'lmaydi."""
    return hashlib.sha256(("ovoz:" + rid).encode()).hexdigest()[:32]


def new_id() -> str:
    return uuid.uuid4().hex


class Library:
    def __init__(self) -> None:
        self.items: dict[str, dict] = {}                    # id -> qisqa ma'lumot (ro'yxat uchun)
        self._lock = threading.RLock()                      # ikki audio bir paytda saqlansa, bo'shatilgan joy talashilmaydi

    @property
    def root(self) -> Path:
        return settings.DATA_DIR / "renders"

    def path(self, rid: str) -> Path:
        return self.root / public_id(rid)

    # ------------------------------------------------------------------ ochish
    def load(self) -> None:
        """Server ishga tushganda diskdagi audiolar ro'yxatini tiklaydi."""
        self.root.mkdir(parents=True, exist_ok=True)
        self.items = {}
        for d in self.root.iterdir():
            if not d.is_dir():
                continue
            if d.name.startswith("."):                      # yozilishi tugamagan
                shutil.rmtree(d, ignore_errors=True)
                continue
            meta = self._read(d / "meta.json")
            if meta and ID.fullmatch(str(meta.get("id", ""))):
                self.items[meta["id"]] = self._brief(meta)
            else:
                shutil.rmtree(d, ignore_errors=True)
        self.sweep()

    @staticmethod
    def _read(path: Path) -> dict | None:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    @staticmethod
    def _brief(meta: dict) -> dict:
        return {k: meta.get(k) for k in BRIEF} | {"partial": bool(meta.get("partial"))}

    def meta(self, rid: str) -> dict | None:
        return self._read(self.path(rid) / "meta.json") if ID.fullmatch(rid) and rid in self.items else None

    # ------------------------------------------------------------------ yozish
    async def save(self, meta: dict, stock: Stock, audio: bytes | None = None, srt: str = "") -> None:
        """meta["id"] - audio id si. audio berilmasa, faqat tayyor bo'laklar saqlanadi (ish yarmida to'xtagan)."""
        rid = meta["id"]
        rows, sound = [], []
        for keys, clips in stock:
            head = clips[0]
            rows.append({"keys": list(keys), "size": len(head.pcm), "speech": head.speech, "marks": head.marks,
                         "faults": head.faults, "missing": head.missing, "score": head.score, "model": head.model, "breath": head.breath})
            sound.append(head.pcm)
        flac = await encode_flac(sound, RATE) if sound else b""
        await asyncio.to_thread(self._keep, rid, meta, rows, flac, audio, srt)

    def _keep(self, rid: str, meta: dict, rows: list[dict], flac: bytes, audio: bytes | None, srt: str) -> None:
        """Avval joy bo'shatiladi, keyin yoziladi: to'la diskda uzoq kutilgan audio eng oxirida yo'qolib qolmasin."""
        with self._lock:
            self.root.mkdir(parents=True, exist_ok=True)
            self.sweep(len(flac) + len(audio or b""))
            try:
                self._write(rid, meta, rows, flac, audio, srt)
            except OSError as e:
                if audio is None or not flac:
                    raise
                log.warning("audio bo'laklarisiz saqlanyapti: %s", e)          # eshitsa va yuklab olsa bo'ladi, bitta gapini qayta o'qitib bo'lmaydi
                self._write(rid, meta, [], b"", audio, srt)
            self.items[rid] = self._brief(meta)
            self.sweep()

    def _write(self, rid: str, meta: dict, rows: list[dict], flac: bytes, audio: bytes | None, srt: str) -> None:
        final, tmp = self.path(rid), self.root / f".{public_id(rid)}"
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        try:
            if flac:
                (tmp / "clips.flac").write_bytes(flac)
                (tmp / "clips.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
            if audio is not None:
                (tmp / "audio.mp3").write_bytes(audio)
                (tmp / "subtitr.srt").write_text(srt, encoding="utf-8")
            (tmp / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
            shutil.rmtree(final, ignore_errors=True)
            tmp.rename(final)
        except OSError:
            shutil.rmtree(tmp, ignore_errors=True)
            raise

    # ------------------------------------------------------------------ bo'laklar
    def keys(self, rid: str) -> list[tuple[str, ...]]:
        """Shu audioda saqlangan gaplar kalitlari (ovozini ochmasdan)."""
        if not ID.fullmatch(rid) or rid not in self.items:
            return []
        try:
            return [tuple(r["keys"]) for r in json.loads((self.path(rid) / "clips.json").read_text(encoding="utf-8"))]
        except (OSError, ValueError, KeyError, TypeError):
            return []

    async def stock(self, rid: str) -> Stock:
        if not self.keys(rid):
            return []
        d = self.path(rid)
        try:
            rows = json.loads((d / "clips.json").read_text(encoding="utf-8"))
            pcm = await decode_to_pcm((d / "clips.flac").read_bytes(), RATE)
        except (OSError, ValueError, AudioError) as e:
            log.warning("bo'laklar ochilmadi: %s", type(e).__name__)
            return []
        out: Stock = []
        at = 0
        for r in rows:
            clip = Clip(pcm[at:at + r["size"]], r["speech"], [(float(t), str(p)) for t, p in r["marks"]], r["faults"],
                        r["missing"], r["score"], model=r["model"], breath=r.get("breath", ""))
            at += r["size"]
            rest = [Clip(EMPTY, joined=True, model=r["model"]) for _ in r["keys"][1:]]
            out.append((tuple(r["keys"]), [clip, *rest]))
        return out if at <= len(pcm) + RATE // 10 else []

    # ------------------------------------------------------------------ ro'yxat va tozalash
    def mine(self, owner: str, limit: int) -> list[dict]:
        rows = [{"id": rid, **v} for rid, v in self.items.copy().items() if v["owner"] == owner and not v["partial"] and not v["draft"]]
        return sorted(rows, key=lambda r: -r["created"])[:limit]

    def expires(self, created: float) -> float:
        return created + settings.RENDER_KEEP_DAYS * 86400

    def delete(self, rid: str) -> bool:
        if not ID.fullmatch(rid) or self.items.pop(rid, None) is None:
            return False
        shutil.rmtree(self.path(rid), ignore_errors=True)
        return True

    def sweep(self, need: int = 0) -> None:
        """Muddati o'tgan audiolarni va joy yetmasa eng eskilarini o'chiradi. need - hozir yoziladigan audio uchun kerak bo'lgan joy, bayt."""
        with self._lock:
            self._sweep(need)

    def _sweep(self, need: int) -> None:
        now = time.time()
        for rid, v in list(self.items.items()):
            if now > (v["created"] + 86400 if v["partial"] or v["draft"] else self.expires(v["created"])):
                self.delete(rid)
        limit = settings.RENDER_STORE_MB * MB
        loose = []
        for f in self.root.glob("*.*"):                      # agent javoblari: bir kunlik fayllar
            try:
                if f.is_file():
                    loose.append((f.stat().st_mtime, f.stat().st_size, f))
            except OSError:
                pass
        extra = sum(size for _, size, _ in loose)
        for mtime, size, f in sorted(loose, key=lambda x: x[0])[:-1]:     # ularga omborning choragi; eng yangisi qoladi
            if mtime < now - 86400 or extra > limit / 4:
                f.unlink(missing_ok=True)
                extra -= size
        limit -= extra
        old = [rid for rid, _ in sorted(self.items.copy().items(), key=lambda x: x[1]["created"])]
        sizes = {rid: self._size(rid) for rid in old}
        total = sum(sizes.values())
        if need:
            limit -= need
            if not settings.PERSONAL:                        # umumiy serverda diskning o'zi ham kichik: musiqa va model ham shu yerda
                limit = min(limit, total - (need + SPARE - shutil.disk_usage(self.root).free))
        else:
            old = old[:-1]                                   # eng yangisi, hozirgina yozilgani qoladi
        for rid in old:                                      # avval eski audiolarning bo'laklari
            if total <= limit:
                return
            for name in ("clips.flac", "clips.json"):
                (self.path(rid) / name).unlink(missing_ok=True)
            left = self._size(rid)
            total, sizes[rid] = total - sizes[rid] + left, left
        for rid in old:
            if total <= limit:
                return
            total -= sizes[rid]
            self.delete(rid)

    def _size(self, rid: str) -> int:
        try:
            return sum(f.stat().st_size for f in self.path(rid).iterdir())
        except OSError:
            return 0


library = Library()
