"""Gapiring: haqiqiy o'zbekcha ovoz shu kompyuterning o'zida. Kalit, kunlik limit va to'lov yo'q, matn tashqariga chiqmaydi.

Qanday ishlaydi:
- model fayllari bir marta yuklab olinadi (yig'indisi va hajmi shu yerda yozilgan, buzuq fayl qabul qilinmaydi),
  keyin internet kerak emas;
- model xotirada bitta nusxada turadi, gaplar bitta ishchi oqimda navbat bilan o'qiladi: ikkita ish bir vaqtda
  boshlansa, gaplari almashib o'qiladi;
- har bir gap o'lchab tekshiriladi (app/listen.py: shovqin, uzilish, chala o'qish), nuqsonlisi boshqa urinishda o'qiladi;
  "quloq" yuklab olingan bo'lsa, gap eshitib ham ko'riladi (ear.py): so'z tushib qolsa yoki buzilsa, qayta o'qiladi;
- ovoz effekti (ton, tembr) va gap tezligi eng oxirida beriladi: asl yozuv o'zgarmay saqlanadi.

Gapiring by Gapi (https://gapi.uz), an adaptation of Kyutai Pocket TTS (https://huggingface.co/kyutai/pocket-tts), CC BY 4.0.
"""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import importlib.metadata
import importlib.util
import json
import logging
import math
import os
import re
import shutil
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from types import SimpleNamespace

import aiohttp
import numpy as np

from .. import listen
from ..audio import to_int16
from ..config import settings
from ..cutter import activity, cut, weight
from ..emotions import EMOTIONS, EVENTS, Dialect, Segment, fold
from ..memory import give_back
from ..manners import GROUPS, HEARD, MANNERS, SOUNDS, TONES, WEAK, preset_list
from . import breath, ear, saida
from .base import EMPTY, RATE, AudioChunk, Clip, SynthOptions, TTSEngine, TTSError, Unit, Voice, http
from .cores import threads, tune

log = logging.getLogger("ozbek-ovoz.gapiring")
VERSION = "0.2.1"                                    # shu versiyada sinalgan: boshqasining buyruqlari farq qilishi mumkin
REPO = "islomov/gapi-uz-gapiring-v2"
REVISION = "6d66dbee4024c3a04b0ef7c74f035ff06251d758"
CREDIT = ("Gapiring by Gapi (https://gapi.uz), an adaptation of Kyutai Pocket TTS "
          "(https://huggingface.co/kyutai/pocket-tts), CC BY 4.0")

# fayl -> (hajmi, sha256): rasmiy repodagi shu versiya
_COMMON = {
    "large": {"large/bundle.json": (23346, "8414bed89acefd9b5ac4404d277d858a38a98360e1e8bd8f25d20a2c9cbcfc07"),
              "large/tokenizer.json": (130097, "7f210615ab309434b398f8b0323d68215b244ecca692a81652ea0c67cd1c2b44"),
              "large/voices/f1.npy": (266368, "f9ffdd3b3e278dc2355839cd451b91fc0e30e70030fd4b7a23e3bf482b1e5015"),
              "large/voices/m1.npy": (266368, "6e49071d8c54a88e53310c38365b09c48d3094f689f39f135d6970f46fbf0b39")},
}
FILES: dict[str, dict[str, tuple[int, str]]] = {
    "tez": _COMMON["large"] | {
        "large/flow_lm_flow_int8.onnx": (10048804, "7baffd61cf0e6e75995756526749e09c1a751aa6b254ca031c5c677408cc4703"),
        "large/flow_lm_main_int8.onnx": (305024392, "ecb7ec7d46baae92ba494ee118cf703814a5f44cdd1fb31c055e2a8cefde4eee"),
        "large/mimi_decoder_int8.onnx": (22599552, "7008df92f364372980819258bae820427ffb7ec6cf8c5b5f61e7be69e76a2af6"),
        "large/text_conditioner_int8.onnx": (8274203, "01db37318b2e4fb48718a200455683133f4799d8a60ba6b57f7632fb47ac9327")},
    "toliq": _COMMON["large"] | {
        "large/flow_lm_flow.onnx": (39090732, "b6b6b8c7506155038a78d116ab4a8ea650371786780eb1737b115cfceb14e163"),
        "large/flow_lm_main.onnx": (1209446807, "af61957b94df9118f1141932c43e3e5bfa12eb32e623693e8c44649ffb895510"),
        "large/mimi_decoder.onnx": (41362208, "25c6bbbebaa9981fdbb1b9c0f471924dfabf45b0d9619959c63cdeeb63aefbb6"),
        "large/text_conditioner.onnx": (16548060, "88a7f1db97613eb5d077ef590e7ea99bdcfe2a5842c148b36aeb6b01105fe4c9")},
    "yengil": {
        "edge/bundle.json": (10703, "f11272898d253ddb89bb89504c4a6460e2671ee0cd3b9ef5645fe2c455f2464f"),
        "edge/tokenizer.json": (130097, "7f210615ab309434b398f8b0323d68215b244ecca692a81652ea0c67cd1c2b44"),
        "edge/voices/f1.npy": (266368, "1c7bf3300cfb3bb68f44bf3ce48e9e25f242ef12297e37fd7995b81b6218c618"),
        "edge/voices/m1.npy": (266368, "cc537c2437aa55c56f1f60bcacfdaa5b99131d64a201362292aa65d0d73d1833"),
        "edge/flow_lm_flow_int8.onnx": (10048804, "7baffd61cf0e6e75995756526749e09c1a751aa6b254ca031c5c677408cc4703"),
        "edge/flow_lm_main_int8.onnx": (76290641, "a5af4e0e4a4126b449179737209a38140ce2fb15d2810d98f90162c439dc0d75"),
        "edge/mimi_decoder_int8.onnx": (22599552, "7008df92f364372980819258bae820427ffb7ec6cf8c5b5f61e7be69e76a2af6"),
        "edge/text_conditioner_int8.onnx": (8274203, "0e2b36275200e0ec547dd45638b08b01faad01aa8f2d0ec52214f51a76d0eda1")},
    "saida": saida.FILES,
    "quloq": ear.FILES,
}


@dataclass(frozen=True)
class Quality:
    key: str
    label: str
    model: str
    precision: str
    note: str
    speed: float                 # 1 soniyada necha soniyalik ovoz (o'lchangan: 4 yadroli server); birinchi ishgacha taxmin
    memory: int                  # MB, o'lchangan
    repo: str = REPO
    revision: str = REVISION
    place: str = "gapiring"      # MODELS_DIR ichidagi papka
    voice: str = ""              # model faqat shu ovoz uchun kerak
    title: str = "Gapiring Large V2"                 # ovoz kartasida yoziladigan nomi
    tool: bool = False           # ovoz emas, yordamchi: bo'lmasa ham hammasi ishlayveradi

    @property
    def size(self) -> int:
        return sum(size for size, _ in FILES[self.key].values())


QUALITIES = {q.key: q for q in (
    Quality("tez", "Tez", "large", "int8", "Large INT8: odatdagi tanlov, sinovda to\u02bbliq modeldan qolishmadi", 1.8, 800),
    Quality("toliq", "To\u02bbliq", "large", "full", "Large FULL: katta model, sekinroq ishlaydi", 0.8, 2250),
    Quality("yengil", "Yengil", "edge", "int8", "Edge: kuchsiz kompyuterlar uchun, ovozi soddaroq", 4.9, 330, title="Gapiring Edge V2"))}
SAIDA = Quality("saida", "Saida ovozi", "silero", "", "Silero: alohida ayol ovozi, juda yengil va tez", 22, 200,
                saida.REPO, saida.REVISION, "silero", "saida", "Silero v5")
EAR = Quality("quloq", "Quloq", "asr", "", "Har bir gapni eshitib tekshiradi: so\u02bbz buzilsa yoki son boshqacha chiqsa, qayta o\u02bbqitadi", 27, 850,
              ear.REPO, ear.REVISION, "quloq", title="FastConformer", tool=True)
MODELS = QUALITIES | {SAIDA.key: SAIDA, EAR.key: EAR}
DEFAULT_QUALITY = "tez"


def offered() -> list[str]:
    """Saytda taklif qilinadigan modellar: GAPIRING_MODELS (kichik serverda «yengil,saida»), bo'sh bo'lsa hammasi."""
    some = [k for k in MODELS if k in settings.GAPIRING_MODELS]
    return some if any(k in QUALITIES for k in some) else list(MODELS)


def usual() -> str:
    """Odatdagi model: «tez», u taklif qilinmasa birinchisi."""
    some = [k for k in offered() if k in QUALITIES]
    return DEFAULT_QUALITY if DEFAULT_QUALITY in some else some[0]


# Sur'at belgisi faqat shu uslublarda modelning o'zida bor; qolganida tayyor ovoz ozgina tezlatiladi yoki sekinlatiladi
_PACED = {"operator": ("neutral", "warm", "cheerful", "calm", "persuasive"), "assistant": ("neutral", "warm", "cheerful", "calm"),
          "assistant_formal": ("neutral", "warm", "cheerful", "calm")}
STRETCH = {"tez": 1.15, "sekin": 0.87}
NATIVE = {"tez": 0.78, "sekin": 1.36}                 # modelning o'z sur'ati gapni shuncha barobar qiladi (52 ta juftlikda o'lchangan)
QUIET = {"tired", "soothing", "empathetic", "calm", "elderly"}      # ovozi past uslublar: shovqin chegarasi yumshoqroq
LOUD = {"angry", "persuasive", "hurried"}
SECONDS, REST, HEAD = 0.09, 0.30, 0.17                # gap uzunligi: og'irlik birligiga (cutter.weight) + ichki tinish belgisiga + boshiga
LENGTH, HUM = "davomiylik matnga mos emas", "so\u02bbzsiz g\u02bbo\u02bbng\u02bbirlash"
TAIL = 0.65                                           # model har bir gapdan keyin shuncha jimlik ham o'qiydi
# Katta model odatda juda ehtiyotkor o'qiydi (0.3): ohangi 2,9 yarim ton atrofida yuradi, professional diktorlarda 3,2. Shu qiymatlarda
# 3,2-3,4 bo'ladi, so'z xatosi esa ko'paymaydi (F1 va M1, 128 o'qish, 2027-01-01 o'lchovi). Sonlar ehtiyotkor o'qiladi: adashmasin
LIVELY, EVEN, CAREFUL = 0.7, 0.5, 0.3                 # jonli uslublar, diktor o'qishi, sonli gap
FLOW_STEPS = 4                                        # tovush shuncha bosqichda hisoblanadi: tozaroq, vaqti deyarli o'zgarmaydi


def length(text: str, style: str, pace: str | None = None) -> float:
    """Gap shu uslubda odatda necha soniya davom etadi."""
    letters = sum(len(w) for w in re.findall(r"\b[A-Z]{2,6}\b", breath.stress(text)))              # qisqartma: har harfi bitta bo'g'in
    rests = len(re.findall(r"[,;:.!?\u2026](?=[\"\u201d\u00bb)]*\s)|\s[\u2014\u2013-]\s", text))
    usual = (SECONDS * (weight(text) + letters) + REST * rests + HEAD) * PACE.get(style, 1.0)
    usual *= 1 + 0.2 * min(1.0, listen.counting(text) / 0.4)                                       # sonlarni model shoshilmay, bo'lib-bo'lib o'qiydi
    return usual * (1.0 if not pace else NATIVE[pace] if native_pace(style, pace) else 1 / STRETCH[pace])


def native_pace(style: str, pace: str | None) -> bool:
    """Bu uslubda tez yoki sekin gapirishni modelning o'zi biladimi."""
    m = MANNERS.get(style)
    if not m or not pace or m.mark:
        return False
    if m.role == "narrator":
        return (m.manner, pace) in (("article", "sekin"), ("news", "tez"))
    return m.manner in _PACED.get(m.role, ())


# ====================================================================== model fayllari
class Store:
    """Model fayllari: bir marta yuklanadi, keyin shu yerdan o'qiladi. Uzilib qolsa, kelgan joyidan davom etadi."""

    def __init__(self) -> None:
        self.got: dict[str, int] = {}                 # yuklanayotgan sifat -> kelgan baytlar
        self.errors: dict[str, str] = {}
        self.tasks: dict[str, asyncio.Task] = {}

    def root(self, quality: str) -> Path:
        base = Path(tempfile.gettempdir()) / "ovoz-modellar" if quality in settings.MODELS_TEMP else settings.MODELS_DIR
        return base / MODELS[quality].place / MODELS[quality].revision[:12]

    def _places(self, quality: str) -> list[Path]:
        """O'zimizning papka va Hugging Face keshi (model oldin rasmiy paket bilan yuklangan bo'lishi mumkin)."""
        home = Path(os.environ.get("HF_HUB_CACHE") or Path(os.environ.get("HF_HOME") or Path.home() / ".cache" / "huggingface") / "hub")
        q = MODELS[quality]
        return [self.root(quality), home / ("models--" + q.repo.replace("/", "--")) / "snapshots" / q.revision]

    def folder(self, quality: str) -> Path | None:
        """Hamma fayli joyida bo'lgan papka."""
        for place in self._places(quality):
            with contextlib.suppress(OSError):
                if all((place / f).stat().st_size == size for f, (size, _) in FILES[quality].items()):
                    return place
        return None

    def status(self, quality: str) -> dict:
        q = MODELS[quality]
        busy = quality in self.tasks
        state = "loading" if busy else "ready" if self.folder(quality) else "error" if quality in self.errors else "absent"
        return {"key": q.key, "label": q.label, "title": q.title, "voice": q.voice, "tool": q.tool, "note": q.note, "mb": round(q.size / 1e6), "memory": q.memory, "state": state,
                "progress": round(self.got.get(quality, 0) / q.size, 3) if busy else float(state == "ready"),
                "error": self.errors.get(quality, "")}

    def start(self, quality: str) -> None:
        """Fonda yuklab olishni boshlaydi (ketayotgan bo'lsa tegilmaydi)."""
        if quality in self.tasks or self.folder(quality):
            return
        self.errors.pop(quality, None)
        self.tasks[quality] = task = asyncio.create_task(self._fetch(quality))
        task.add_done_callback(lambda _: self.tasks.pop(quality, None))

    async def wait(self, quality: str) -> None:
        if task := self.tasks.get(quality):
            await asyncio.wait([task])

    def stop(self, quality: str) -> None:
        if task := self.tasks.get(quality):
            task.cancel()

    def remove(self, quality: str) -> None:
        """Fayllarini o'chiradi; boshqa sifat ham ishlatadigan umumiy fayllar qoladi. Hugging Face keshiga tegilmaydi."""
        self.stop(quality)
        root = self.root(quality)
        others = {f for k in FILES if k != quality and self.folder(k) == root for f in FILES[k]}
        for f in FILES[quality]:
            if f not in others:
                for name in (f, f + ".part"):
                    (root / name).unlink(missing_ok=True)

    def tidy(self) -> None:
        """Kichik server: endi taklif qilinmaydigan yoki vaqtinchalik diskka ko'chgan modellar doimiy diskda joy olib turmaydi."""
        used = {self.root(k) / f for k in offered() for f in FILES[k]}
        for k, q in MODELS.items():
            for f in FILES[k]:
                path = settings.MODELS_DIR / q.place / q.revision[:12] / f
                if path not in used:
                    path.unlink(missing_ok=True)
                    path.with_name(path.name + ".part").unlink(missing_ok=True)

    async def _fetch(self, quality: str) -> None:
        try:
            root = self.root(quality)
            left = {f: v for f, v in FILES[quality].items() if _size(root / f) != v[0]}
            self.got[quality] = MODELS[quality].size - sum(size for size, _ in left.values())
            root.mkdir(parents=True, exist_ok=True)
            here = sum(min(size, _size(root / (f + ".part"))) for f, (size, _) in left.items())       # oldingi safar kelgani: joyi allaqachon band
            need, free = sum(size for size, _ in left.values()) - here + ((200 if settings.PERSONAL else 30) << 20), shutil.disk_usage(root).free
            if free < need:
                raise TTSError(f"Diskda joy yetmaydi: model uchun yana {round((need - free) / 1e6)} MB bo\u02bbshating.")
            for name, (size, digest) in left.items():
                await self._file(quality, name, size, digest)
            log.info("model yuklandi: %s", quality)
        except asyncio.CancelledError:
            raise
        except TTSError as e:
            self.errors[quality] = str(e)
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as e:
            log.warning("model yuklanmadi (%s): %s: %s", quality, type(e).__name__, e)
            self.errors[quality] = "Internet uzildi yoki diskka yozib bo\u02bblmadi. Qayta bosing: kelgan joyidan davom etadi."
        finally:
            self.got.pop(quality, None)

    async def _file(self, quality: str, name: str, size: int, digest: str) -> None:
        """Bitta fayl: bo'lib-bo'lib yoziladi, yig'indisi tekshirilgandan keyingina o'z nomini oladi."""
        path, part = self.root(quality) / name, self.root(quality) / (name + ".part")
        path.parent.mkdir(parents=True, exist_ok=True)
        base, tries = self.got[quality], 0
        while True:
            have = _size(part)
            if have >= size:
                break
            try:
                await self._pour(quality, name, part, have, base)
                tries = tries if part.stat().st_size > have else tries + 1
            except (aiohttp.ClientError, asyncio.TimeoutError):
                tries += 1
                if tries > 4:
                    raise
            if tries:
                await asyncio.sleep(min(2 ** tries, 15))
            if tries > 4:
                raise asyncio.TimeoutError
        if part.stat().st_size != size or await asyncio.to_thread(_sha256, part) != digest:
            part.unlink(missing_ok=True)
            raise TTSError("Model fayli buzilgan holda keldi va o\u02bbchirildi. Qayta bosing.")
        os.replace(part, path)
        self.got[quality] = base + size

    async def _pour(self, quality: str, name: str, part: Path, have: int, base: int) -> None:
        url = f"{settings.MODELS_URL}/{MODELS[quality].repo}/resolve/{MODELS[quality].revision}/{name}"
        session = await http()
        async with session.get(url, headers={"Range": f"bytes={have}-"} if have else {},
                               timeout=aiohttp.ClientTimeout(total=None, connect=20, sock_read=60)) as r:
            if r.status not in (200, 206):
                raise TTSError(f"Model saqlanadigan sayt javob bermadi ({r.status}). Birozdan keyin qayta bosing.")
            if r.status == 200:
                have = 0
            with open(part, "ab" if have else "wb") as f:
                async for block in r.content.iter_chunked(1 << 20):
                    f.write(block)
                    have += len(block)
                    self.got[quality] = base + have


def _size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:                                   # hali yo'q
        return 0


def _sha256(path: Path) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


# ====================================================================== rozilik bilan qo'shilgan ovozlar
@dataclass(frozen=True)
class Own:
    """Odamning o'z ovozi: uning yozma roziligi bilan o'rgatilgan alohida model (Gapiring FINETUNE yo'riqnomasi)."""
    voice: Voice
    folder: Path
    name: str                    # model ichidagi ovoz nomi (voices/<nomi>.npy)


AGES = {fold(a): a for a in ("ogil", "qiz", "osmir", "yosh", "orta", "katta", "bobo", "buvi")} | {
    "ogilbola": "ogil", "qizbola": "qiz", "ortayosh": "orta", "kattayosh": "katta"}
TONE_NAMES = {fold(t): t for t in ("ingichka", "o\u02bbrta", "yo\u02bbg\u02bbon")} | {"ortacha": "o\u02bbrta"}


def own_voices() -> dict[str, Own]:
    """MODELS_DIR/ovozlar/<papka>: modelning o'zi va ovoz.json. Rozilik yozilmagan ovoz ro'yxatga chiqmaydi."""
    out = {}
    for card in sorted((settings.MODELS_DIR / "ovozlar").glob("*/ovoz.json")):
        try:
            data = json.loads(card.read_text(encoding="utf-8"))
            name, consent = str(data["name"]).strip()[:40], str(data["consent"]).strip()
            sounds = sorted(p.stem for p in (card.parent / "voices").glob("*.npy"))
            if not (name and consent and sounds and (card.parent / "bundle.json").is_file()):
                raise ValueError("nomi, rozilik, bundle.json yoki voices/*.npy yetishmaydi")
        except (OSError, KeyError, TypeError, ValueError) as e:
            log.warning("ovoz qo'shilmadi (%s): %s", card.parent.name, e)
            continue
        vid = "o-" + re.sub(r"[^a-z0-9]+", "-", card.parent.name.lower()).strip("-")
        sex = data.get("gender") if data.get("gender") in ("ayol", "erkak", "bola") else ""
        age, tone = (fold(str(data.get(k, ""))) for k in ("age", "tone"))
        out[vid] = Own(Voice(vid, name, sex, str(data.get("note", ""))[:80], group="Qo\u02bbshilgan ovozlar", model=QUALITIES["tez"].title,
                             age=AGES.get(age, ""), tone=TONE_NAMES.get(tone, ""),
                             license=f"{str(data.get('license', 'shaxsiy'))[:80]}. Rozilik: {consent[:80]}"), card.parent, sounds[0])
    return out


# ====================================================================== model (bitta ishchi oqimda)
class Stopped(Exception):
    pass


class Flow:
    """Modelning tovush hisoblaydigan qismi: bitta katta qadam o'rniga bir necha kichik qadam."""

    def __init__(self, session, steps: int) -> None:
        self.session, self.steps = session, steps

    def run(self, outputs, feed: dict) -> list[np.ndarray]:
        noise = x = feed["x"]
        for n in range(self.steps):
            s, t = (np.full_like(feed["s"], k / self.steps) for k in (n, n + 1))
            x = x + self.session.run(outputs, {"c": feed["c"], "s": s, "t": t, "x": x})[0] / self.steps
        return [x - noise]                            # paket shovqinni o'zi qo'shadi


def spirit(text: str, role: str) -> float:
    """Gap qanchalik erkin o'qiladi: yuqorisi jonliroq, pasti ehtiyotkorroq."""
    return CAREFUL if listen.counting(text) > 0 else EVEN if role == "narrator" else LIVELY


class Speaker:
    """Xotiradagi model. Hamma chaqiruv bitta oqimdan: ikkita og'ir hisob bir-birini sekinlashtirmaydi."""

    def __init__(self) -> None:
        self.pool = ThreadPoolExecutor(1, "gapiring")
        self.key: tuple[str, str] | None = None       # (papka, aniqlik)
        self.tts = None
        self.core = None                              # katta modelning ichi: jonlilik va bosqichlar shu yerda beriladi
        self.quality = ""
        self.signs: list[float] = []                  # modelning "gap tugadi" qiymatlari (breath.watch)
        self.saida: saida.Saida | None = None         # yengil: asosiy model bilan birga turaveradi (dialogda almashib o'qiladi)
        self.ear: ear.Ear | None = None               # tayyor gapni eshitadigan model (yuklab olingan bo'lsa)
        self.deaf = False                             # quloq ochilmadi: ovoz usiz tayyorlanaveradi
        self.rate: dict[str, float] = {}              # sifat -> o'lchangan tezlik
        self.used = time.monotonic()

    def load(self, folder: Path, q: Quality, own: bool = False):
        key, self.used = (str(folder), q.precision), time.monotonic()
        if self.key == key:
            return self.tts
        self.tts, self.core, self.key, self.quality = None, None, None, ""
        give_back()                                   # eskisi xotiradan ketgandan keyingina yangisi yuklanadi
        started = time.perf_counter()
        os.environ.setdefault("ORT_DISABLE_TELEMETRY", "1")
        os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
        from gapiring import Gapiring, engine
        ort = engine.ort
        if not isinstance(ort, SimpleNamespace):      # paket sozlamasini tashqaridan qabul qilmaydi

            def session(path, options, **kw):
                tune(options)
                return ort.InferenceSession(path, options, **kw)
            engine.ort = SimpleNamespace(InferenceSession=session, SessionOptions=ort.SessionOptions,
                                         GraphOptimizationLevel=ort.GraphOptimizationLevel)
        self.tts = Gapiring(q.model, precision=q.precision, threads=threads(), normalize=None, path=folder)
        self.signs = breath.watch(self.tts)
        self.core = getattr(self.tts, "_tts", None) if q.model == "large" else None
        if not (hasattr(self.core, "flow") and "temperature" in getattr(self.core, "meta", {})):
            self.core = None                          # kichik model yoki paketning ichi boshqacha: odatdagicha o'qiydi
        else:
            self.core.flow = Flow(self.core.flow, FLOW_STEPS)
        self.key, self.quality = key, "" if own else q.key
        log.info("Gapiring xotirada: %s, %.1f soniyada yuklandi", q.key if not own else folder.name, time.perf_counter() - started)
        return self.tts

    def among(self, text: str, voice: str, style: str, pace: str | None, seed: int, stop: threading.Event) -> np.ndarray | None:
        """Qisqa matn ikki yordamchi gap orasida o'qiladi va o'rtasi kesib olinadi; joyi aniq topilmasa None.

        "Muzdek.", "Tez. Arzon. Sifatli." kabi matnni yolg'iz o'qiganda katta model boshini buzadi yoki oxiriga so'z qo'shadi:
        32 o'qishdan 21 tasi toza chiqqan, shu usulda 64 tadan 62 tasi."""
        return breath.middle(self.say(breath.around(text), voice, style, pace, seed, stop, whole=True), text)

    def say(self, text: str, voice: str, style: str, pace: str | None, seed: int, stop: threading.Event, whole: bool = False) -> np.ndarray:
        """float32 24 kHz. Har 0,24 soniyalik bo'lakdan keyin to'xtatish so'ralganini tekshiradi. whole - oxirigacha o'qiladi."""
        m, text = MANNERS[style], breath.stress(breath.respell(text))
        marks = {"serious": m.mark == "serious", "hesitant": m.mark == "hesitant"}
        if native_pace(style, pace):
            marks["pace"] = {"tez": "fast", "sekin": "slow"}[pace]
        started, texts = time.perf_counter(), [breath.sums(part) for part in breath.pieces(text, m.role)]
        usual, parts = length(texts[0], style, pace) if len(texts) == 1 and breath.brief(text) and not whole else 0.0, []
        for part in texts:
            if self.core:
                self.core.meta["temperature"] = spirit(part, m.role)
            sound: list[np.ndarray] = []
            most = RATE * (1.6 * length(part, style, pace) + 1) if whole else math.inf                # bundan nariga so'zlab ketgan
            self.signs.clear()
            for piece in self.tts.stream(part, voice, m.role, m.manner, seed, **marks):
                if stop.is_set():
                    raise Stopped
                sound.append(piece)
                if usual and (end := breath.said(so_far := np.concatenate(sound), part, usual, self.signs, PACE.get(style, 1) > 1.55)):
                    sound = [breath.ending(so_far, end)]
                    break
                if (most := most - len(piece)) < 0:
                    break
            parts.append(np.concatenate(sound) if sound else np.zeros(0, np.float32))
        x, self.used = breath.join(parts, texts), time.monotonic()
        if self.quality and len(x) > RATE:
            now = len(x) / RATE / max(1e-3, time.perf_counter() - started)
            self.rate[self.quality] = 0.8 * self.rate.get(self.quality, now) + 0.2 * now
        return x

    def say_saida(self, folder: Path, text: str, pace: str | None, seed: int) -> np.ndarray:
        if self.saida is None or self.saida.folder != folder:
            self.saida = saida.Saida(folder)
        self.used = time.monotonic()
        return self.saida.say(breath.stress(text), pace, seed)

    def hear(self, folder: Path, x: np.ndarray, text: str, talaffuz: str | None = None) -> ear.Heard | None:
        """Gapni eshitadi. Quloq ishlamasa (xotira yetmadi, fayl buzildi) - None."""
        try:
            if not self.deaf and (self.ear is None or self.ear.folder != folder):
                self.ear = ear.Ear(folder)
            return None if self.deaf else self.ear.check(x, text, talaffuz)
        except Exception as e:                        # yordamchi tekshiruv tufayli tayyor ovoz yo'qolmasin
            log.warning("quloq ishlamadi: %s: %s", type(e).__name__, e)
            self.ear, self.deaf = None, True
            return None

    def rest(self, seconds: float) -> None:
        """Shuncha vaqt ishlatilmagan modelni xotiradan bo'shatadi: keyingi ovozda bir-ikki soniyada qaytadi."""
        if (self.tts or self.saida or self.ear) and time.monotonic() - self.used >= seconds:
            self.forget()
            log.info("Gapiring xotiradan bo'shatildi")

    def forget(self) -> None:
        self.core = None
        self.tts, self.key, self.quality, self.saida, self.ear, self.deaf = None, None, "", None, None, False
        give_back()


# ====================================================================== dvigatel
F1 = Voice("f1", "F1", "ayol", "tiniq, tabiiy, jonli", tone="o\u02bbrta", group="Haqiqiy ovozlar",
           tags=["reklama", "video", "podkast"], license="CC BY 4.0")
M1 = Voice("m1", "M1", "erkak", "bosiq, ishonchli", tone="o\u02bbrta", group="Haqiqiy ovozlar",
           tags=["yangilik", "taqdimot", "hikoya"], license="CC BY 4.0")
SAIDA_VOICE = Voice("saida", "Saida", "ayol", "aniq va ravon, uslubi bitta", tone="o\u02bbrta", group="Haqiqiy ovozlar",
                    tags=["kitob", "e\u02bclon", "avtojavob"], license="MIT", plain=True, model="Silero v5", hidden=True)


REAL, ANNOUNCE, EFFECTS = "Haqiqiy ovozlar", "Diktor uslubida", "Effektlar"
YOUNG, KIDS, OLD, DUB = "Yoshlar", "Bolalar va o\u02bbsmirlar", "Otaxon va onaxonlar", "Dublaj va personajlar"


def _effect(base: Voice, key: str, name: str, note: str, tone: str, pitch: float, timbre: float, tags: str, group: str = EFFECTS,
            habit: str = "", pace: float = 1.0, quaver: float = 0.0, age: str = "", sex: str = "") -> Voice:
    """F1 yoki M1 ga berilgan rol. Haqiqiy bola yoki keksa odam ovozi emas: ro'yxatda "effekt" deb yozilib turadi."""
    changed = bool(pitch or timbre or quaver)
    what = f"{note}, {base.name} ovoziga effekt" if changed else f"{note}, {base.name} ovozi"
    return Voice(f"{base.id}-{key}", name, sex or base.gender, what, tone=tone, group=group, tags=tags.split(), real=not changed, hidden=group == OLD,
                 base=base.id, pitch=pitch, timbre=timbre, pace=pace, quaver=quaver, habit=habit, age=age, license=base.license)


VOICES = [
    F1, M1, SAIDA_VOICE,
    _effect(F1, "yangilik", "Yangilik diktori (ayol)", "tiniq, rasmiy", "o\u02bbrta", 0, 0, "yangilik taqdimot", ANNOUNCE, "narrator-news"),
    _effect(M1, "yangilik", "Yangilik diktori (erkak)", "bosiq, rasmiy", "o\u02bbrta", 0, 0, "yangilik taqdimot", ANNOUNCE, "narrator-news"),
    _effect(F1, "reklama", "Reklama diktori (ayol)", "quvnoq, jonli", "o\u02bbrta", 0, 0, "reklama video", ANNOUNCE, "assistant-cheerful"),
    _effect(M1, "reklama", "Reklama diktori (erkak)", "kuchli, jonli", "o\u02bbrta", 0, 0, "reklama video", ANNOUNCE, "assistant-cheerful"),
    _effect(F1, "qiz18", "Yosh qiz", "18 yoshlarda", "ingichka", 1.9, 1.3, "video dialog reklama", YOUNG, "emotional-friendly", age="yosh"),
    _effect(M1, "yigit18", "Yosh yigit", "18 yoshlarda", "o\u02bbrta", 2.0, 1.2, "video dialog reklama", YOUNG, "emotional-friendly", age="yosh"),
    _effect(F1, "bola", "O\u02bbg\u02bbil bola", "6\u20138 yosh", "ingichka", 3.0, 3.8, "multfilm dialog", KIDS, "assistant-cheerful", age="ogil", sex="bola"),
    _effect(F1, "qizaloq", "Qizaloq", "5\u20137 yosh", "ingichka", 4.5, 3.5, "multfilm dialog", KIDS, "assistant-cheerful", age="qiz", sex="bola"),
    _effect(M1, "osmir_yigit", "O\u02bbsmir yigit", "15 yoshlarda", "o\u02bbrta", 4.0, 2.2, "video dialog", KIDS, "emotional-friendly", age="osmir"),
    _effect(F1, "osmir_qiz", "O\u02bbsmir qiz", "15 yoshlarda", "ingichka", 2.6, 2.0, "video dialog", KIDS, "emotional-friendly", age="osmir"),
    _effect(M1, "otaxon", "Otaxon", "60 yoshlarda, salobatli", "yo\u02bbg\u02bbon", -1.0, -0.5, "hikoya dialog tabrik", OLD, "assistant-calm", 0.95, 0.5, "katta"),
    _effect(F1, "onaxon", "Onaxon", "60 yoshlarda, mehribon", "o\u02bbrta", -2.0, -1.0, "hikoya dialog tabrik", OLD, "assistant-warm", 0.95, 0.5, "katta"),
    _effect(M1, "bobo", "Bobo", "75 yoshlarda, dono", "yo\u02bbg\u02bbon", -1.5, -1.5, "hikoya dialog", OLD, "emotional-elderly", 1.1, 1.0, "bobo"),
    _effect(F1, "buvi", "Buvi", "75 yoshlarda, yumshoq", "o\u02bbrta", -3.0, -1.5, "hikoya dialog", OLD, "emotional-elderly", 1.05, 1.0, "buvi"),
    _effect(M1, "qahramon", "Bosh qahramon (yigit)", "jasur, dadil", "o\u02bbrta", 1.0, 0.5, "multfilm dialog video", DUB, "assistant-serious"),
    _effect(F1, "qahramon_qiz", "Bosh qahramon (qiz)", "mayin, dadil", "o\u02bbrta", 0.7, 0.5, "multfilm dialog video", DUB, "assistant-serious"),
    _effect(M1, "yovuz", "Yovuz odam", "kinoyali, sovuq", "yo\u02bbg\u02bbon", -2.5, -2.0, "multfilm dialog", DUB, "emotional-sceptical", 0.95),
    _effect(F1, "jodugar", "Jodugar kampir", "ayyor, kinoyali", "ingichka", 2.5, -0.5, "multfilm dialog", DUB, "emotional-sceptical", 0.97),
    _effect(M1, "podshoh", "Podshoh", "salobatli", "yo\u02bbg\u02bbon", -2.0, -1.5, "multfilm hikoya dialog", DUB, "assistant_formal-serious", 0.93),
    _effect(M1, "dev", "Dev", "juda yo\u02bbg\u02bbon, ulkan", "yo\u02bbg\u02bbon", -4.5, -4.5, "multfilm dialog", DUB, "assistant_formal-serious", 0.9),
    _effect(F1, "quyoncha", "Kichkina jonivor", "chaqqon, ingichka", "ingichka", 4.8, 3.2, "multfilm", DUB, "assistant-cheerful", 1.0, sex="bola"),
    _effect(M1, "ertakchi", "Ertakchi (erkak)", "bosiq, sirli", "o\u02bbrta", 0, 0, "hikoya multfilm", DUB, "narrator-tale"),
    _effect(F1, "ertakchi_ayol", "Ertakchi (ayol)", "muloyim", "o\u02bbrta", 0, 0, "hikoya multfilm", DUB, "narrator-tale"),
    _effect(M1, "treyler", "Kino treyleri", "yo\u02bbg\u02bbon, ta\u02bcsirli", "yo\u02bbg\u02bbon", -3.5, -3.0, "reklama video", DUB, "narrator-news-serious", 0.95),
    _effect(F1, "ingichka", "F1 ingichka", "ingichkalash", "ingichka", 2.0, 1.2, "video"),
    _effect(F1, "yogon", "F1 yo\u02bbg\u02bbon", "yo\u02bbg\u02bbonlash", "yo\u02bbg\u02bbon", -2.5, -1.2, "podkast"),
    _effect(M1, "ingichka", "M1 ingichka", "ingichkalash", "ingichka", 2.0, 1.2, "video"),
    _effect(M1, "yogon", "M1 yo\u02bbg\u02bbon", "yo\u02bbg\u02bbonlash", "yo\u02bbg\u02bbon", -2.5, -1.5, "reklama"),
    _effect(F1, "multfilm", "Multfilm (F1)", "multfilm ovozi, haqiqiy bola emas", "ingichka", 5.0, 3.0, "multfilm"),
    _effect(M1, "multfilm", "Multfilm (M1)", "multfilm ovozi, haqiqiy bola emas", "ingichka", 6.0, 3.5, "multfilm"),
]


def _packages() -> str:
    """Bo'sh satr - hammasi joyida, aks holda nima yetishmaydi."""
    try:
        found = importlib.metadata.version("gapiring")
    except importlib.metadata.PackageNotFoundError:
        return "gapiring o\u02bbrnatilmagan"
    if found != VERSION:
        return f"gapiring {VERSION} kerak, {found} o\u02bbrnatilgan"
    missing = [m for m in ("onnxruntime", "tokenizers") if importlib.util.find_spec(m) is None]
    return f"{', '.join(missing)} o\u02bbrnatilmagan" if missing else ""


class GapiringEngine(TTSEngine):
    name = "gapiring"
    label = "Gapiring"
    emotion_support = "full"
    local = True
    credit = CREDIT
    model_name = "Gapiring Large V2"
    license_url = "https://creativecommons.org/licenses/by/4.0/"
    description = "Haqiqiy o\u02bbzbekcha ovoz. Saytning o\u02bbzida ishlaydi: kalit, to\u02bblov va tashqi xizmat kerak emas."
    default_style = "assistant-warm"                  # modelni yaratganlarning birinchi misoli ham shu uslubda
    # Talaffuz tanlanib, uslub tanlanmagan bo'lsa. Diktorlar matnida "yangilik" uslubi qo'shimchalarni to'liq aytadi, sur'ati va pauzasi
    # diktorlarnikiga eng yaqin chiqqan; "operator" uslublari esa so'z oxirini yutadi ("bozorlarda" - "bozorlada")
    speech = {"diktor": {"": "narrator-news"}, "toshkent": {"": "emotional-friendly", "m1": "assistant-cheerful"}}
    dialect = Dialect(styles={fold(m.write): k for k, m in MANNERS.items()}, write={k: m.write for k, m in MANNERS.items()},
                      tones=TONES, sounds=SOUNDS, weak=WEAK, usual=default_style, speech=speech, habits={v.id: v.habit for v in VOICES if v.habit}, paces=True, words=breath.WHOLE)

    def __init__(self) -> None:
        self.store, self.speaker = Store(), Speaker()
        self._trouble: str | None = None

    # ------------------------------------------------------------------ holati
    @property
    def max_chars(self) -> int:
        return settings.LOCAL_MAX_CHARS if settings.PERSONAL else settings.MAX_TTS_CHARS

    def trouble(self) -> str:
        if self._trouble is None:
            self._trouble = _packages()
        return self._trouble

    def available(self) -> bool:
        return not self.trouble()

    def models(self) -> list[dict]:
        extra = {"saida": self.speaker.saida, "quloq": self.speaker.ear}
        return [self.store.status(k) | {"loaded": self.speaker.quality == k or extra.get(k) is not None} for k in offered()]

    def info(self) -> dict:
        return super().info() | {"voices": sum(not v.hidden for v in VOICES) + len(own_voices()), "trouble": self.trouble(), "models": self.models(), "version": VERSION, "default_model": usual(),
                                 "source": f"https://huggingface.co/{REPO}"}

    def quality(self, name: str | None) -> str:
        if not name:
            return usual()
        if name not in QUALITIES or name not in offered():
            raise TTSError(f"\u00ab{name}\u00bb degan model yo\u02bbq.", "text")
        return name

    def ready(self, name: str | None, voice: str = "") -> None:
        """Model shu kompyuterdami. Bo'lmasa nima qilish kerakligi aytiladi, boshqa xizmatga o'tilmaydi."""
        if self.trouble():
            raise TTSError(f"Gapiring hali sozlanmagan: {self.trouble()}.", "model")
        quality = "saida" if voice == "saida" else self.quality(name)
        if voice in own_voices() or self.store.folder(quality):
            return
        state = self.store.status(quality)
        if state["state"] == "loading":
            raise TTSError(f"Model yuklab olinyapti: {round(100 * state['progress'])}%. Tugashi bilan ovozlashtirish mumkin.", "model")
        if not settings.PERSONAL:                     # umumiy serverda mehmon modelni o'zi yuklay olmaydi
            raise TTSError("Bu ovoz serverda hali tayyor emas. Hozircha boshqa ovozni tanlang.", "model")
        raise TTSError(f"\u00ab{state['label']}\u00bb modeli hali yuklab olinmagan ({state['mb']} MB). Uni bir marta yuklab oling.", "model")

    def lacking(self, voices: set[str], model: str | None) -> list[str]:
        own = own_voices()
        need = {"saida" if v == "saida" else self.quality(model) for v in voices if v not in own}
        return [k for k in MODELS if k in need and not self.store.folder(k)]

    async def warm(self) -> None:
        """Server yoqilganda: model bor bo'lsa xotiraga olinadi, yo'q bo'lsa fonda yuklab olinadi."""
        if self.trouble():
            return
        first, wanted = usual(), []
        if settings.GAPIRING_MODELS and not settings.PERSONAL:
            await asyncio.to_thread(self.store.tidy)
        if settings.GAPIRING_AUTO_DOWNLOAD:                 # ro'yxat aniq berilgan bo'lsa hammasi, aks holda faqat odatdagisi
            wanted = [first, *(k for k in offered() if settings.GAPIRING_MODELS and k != first)]
        await self._bring(wanted)
        await self._greet(first)
        await asyncio.gather(self._idle(), self._again(wanted))

    async def _bring(self, keys: list[str]) -> None:
        for k in keys:
            if not self.store.folder(k):
                self.store.start(k)
                await self.store.wait(k)

    async def _greet(self, quality: str) -> None:
        """Model xotiraga olinadi va bitta qisqa gap o'qiydi: tezligi shu kompyuterda o'lchanadi, birinchi ovozga ham aytiladigan vaqt to'g'ri chiqadi."""
        if folder := self.store.folder(quality):
            turn = partial(asyncio.get_running_loop().run_in_executor, self.speaker.pool)
            try:
                await turn(self.speaker.load, folder, QUALITIES[quality])
                await turn(self.speaker.say, "Assalomu alaykum, xush kelibsiz!", "f1", self.default_style, None, 0, threading.Event())
            except Exception:                                             # ovoz so'ralganda yana ochiladi, sababi o'shanda odamga ham aytiladi
                log.exception("model ishga tushmadi: %s", quality)

    async def _idle(self) -> None:
        """Uzoq ishlatilmagan model xotirani band qilib turmaydi."""
        while limit := settings.MODEL_IDLE_MINUTES * 60:
            await asyncio.sleep(min(60, limit))
            await asyncio.get_running_loop().run_in_executor(self.speaker.pool, self.speaker.rest, limit)

    async def _again(self, wanted: list[str]) -> None:
        """Yuklanmay qolgan model birozdan keyin yana so'raladi: aks holda uning ovozi server qayta yoqilguncha o'chiq turardi."""
        for minutes in AGAIN:
            if not any(k in self.store.errors for k in wanted):
                return
            await asyncio.sleep(60 * minutes)
            for k in wanted:
                if k in self.store.errors:                                # kutilganda odam o'zi yuklagan yoki to'xtatgan bo'lishi mumkin
                    log.info("model yana so'ralyapti: %s", k)
                    await self._bring([k])
                    if k == usual():
                        await self._greet(k)

    @contextlib.asynccontextmanager
    async def asleep(self):
        """Model xotiradan bo'shatiladi va blok tugaguncha qaytib yuklanmaydi: boshqa ishlar navbatda kutadi."""
        loop, free, done = asyncio.get_running_loop(), asyncio.Event(), threading.Event()

        def hold() -> None:
            self.speaker.forget()
            with contextlib.suppress(RuntimeError):                       # server to'xtayapti
                loop.call_soon_threadsafe(free.set)
            done.wait(3600)                                               # eng uzun ertakni sekin serverda yig'ish 10 daqiqadan oshishi mumkin
        self.speaker.pool.submit(hold)
        try:
            await free.wait()
            yield
        finally:
            done.set()

    async def release(self, quality: str) -> None:
        """Shu model xotirada bo'lsa, bo'shatadi (fayli o'chirilishidan oldin)."""
        if self.speaker.quality == quality or quality in ("saida", "quloq"):
            await asyncio.get_running_loop().run_in_executor(self.speaker.pool, self.speaker.forget)

    async def close(self) -> None:
        for quality in list(self.store.tasks):
            self.store.stop(quality)
        self.speaker.pool.submit(self.speaker.forget)

    # ------------------------------------------------------------------ ovozlar va uslublar
    def owns(self, voice: str) -> bool:
        return any(v.id == voice for v in VOICES) or voice in own_voices()

    async def voices(self) -> list[Voice]:
        ours = [replace(v, here=bool(self.store.folder("saida"))) if v.id == "saida" else v for v in VOICES if v.id != "saida" or "saida" in offered()]
        return [*(v for v in ours if not v.base), *(o.voice for o in own_voices().values()), *(v for v in ours if v.base)]

    async def default_voice(self) -> str:
        return "f1"

    def style(self, name: str | None) -> str | None:
        if not name:
            return self.default_style
        if name in MANNERS:
            return name
        key = TONES.get(name, "") if name in EMOTIONS else self.dialect.styles.get(fold(name), "")
        if key:
            return key
        if name in ("tez", "sekin"):
            return self.default_style
        label = EMOTIONS.get(name, {}).get("label", name)
        raise TTSError(f"Gapiringda \u00ab{label}\u00bb uslubi yo\u02bbq. Boshqa uslub tanlang yoki Google ovoziga o\u02bbting.", "text")

    def tone_label(self, key: str) -> str:
        m = MANNERS.get(key)
        return m.write[:1].upper() + m.write[1:] if m and key != self.default_style else ""

    def styles(self, sample=None) -> list[dict]:
        """43 ta uslub va belgilari, guruhlari bilan. pace - tez/sekin gapirishni modelning o'zi biladi."""
        rows = [{"key": m.key, "group": m.group, "label": m.label, "write": m.write, "note": m.note, "text": m.sample,
                 "usual": m.key == self.default_style, "pace": [p for p in ("tez", "sekin") if native_pace(m.key, p)],
                 "previews": {v: sample(f"uslub-{v}-{m.key}") for v in ("f1", "m1")} if sample else {}} for m in MANNERS.values()]
        return sorted(rows, key=lambda r: GROUPS.index(r["group"]))

    def presets(self) -> list[dict]:
        return preset_list(True)

    def sounds(self, sample=None) -> list[dict]:
        """Modelning o'zi chiqaradigan tovushlar (o'lchab tekshirilganlari)."""
        return [{"key": k, "label": EVENTS[k]["label"], "write": EVENTS[k].get("write", k),
                 "preview": sample(f"gtovush-{k}") if sample else None} for k in HEARD]

    def seconds(self, unit: Unit, weight: float) -> float:
        """Bo'lak taxminan necha soniya chiqadi."""
        if unit.voice == "saida":
            return 0.127 * weight / saida.PACES.get(unit.pace or "", 1.0) / unit.rate
        return length(unit.text, unit.emotion or "", unit.pace) / unit.rate

    def estimate(self, units: list[Unit], model: str) -> float:
        """Shu gaplarni tayyorlash vaqti: birga o'qiladiganlari - bitta o'qish, juda qisqasi yordamchi gaplar bilan o'qiladi."""
        q, total = QUALITIES[model or usual()], 0.0
        for run in breath.runs(units):
            first = units[run[0]]
            total += TAIL + sum(self.seconds(units[i], weight(units[i].text)) for i in run)
            if q.key != "yengil" and first.voice != "saida" and breath.brief(" ".join(units[i].text for i in run)):
                total += TAIL + length(" ".join(breath.AROUND), first.emotion or "", first.pace)
        return total / self.speaker.rate.get(q.key, q.speed) + (0 if self.speaker.quality == q.key else 4)

    # ------------------------------------------------------------------ o'qish
    async def speak(self, units: list[Unit], on_done=None, check: bool = True) -> list[Clip]:
        clips: list[Clip] = []
        for run in breath.runs(units):
            got = await self._turn(self._read, [units[i] for i in run], check)
            clips += got
            if on_done:
                on_done(run, got)
        return clips

    async def _turn(self, work, *args):
        """Ishni navbatga qo'yadi. Bekor qilinsa, model shu gapni oxirigacha o'qib o'tirmaydi."""
        stop = threading.Event()
        try:
            return await asyncio.get_running_loop().run_in_executor(self.speaker.pool, work, *args, stop)
        except asyncio.CancelledError:
            stop.set()
            raise

    def _prepare(self, unit: Unit) -> str:
        """Kerakli modelni xotiraga oladi; model ichidagi ovoz nomini qaytaradi."""
        quality = QUALITIES[self.quality(unit.model)]
        own = own_voices().get(unit.voice)
        if own:
            full = (own.folder / "flow_lm_main.onnx").is_file() and not (own.folder / "flow_lm_main_int8.onnx").is_file()
            self.speaker.load(own.folder, replace(QUALITIES["toliq" if full else "tez"], key="oz"), own=True)
            return own.name
        folder = self.store.folder(quality.key)
        if not folder:
            self.ready(quality.key)
        self.speaker.load(folder, quality)
        return next((v.base for v in VOICES if v.id == unit.voice and v.base), "") or ("m1" if unit.voice == "m1" else "f1")

    def _read(self, run: list[Unit], check: bool, stop: threading.Event, tries: int = 6) -> list[Clip]:
        """Bir nafasda o'qiladigan gaplar: o'qiydi, o'lchab tekshiradi, nuqsonlisini boshqa urinishda qayta o'qiydi, eng yaxshisini oladi."""
        if stop.is_set():
            raise Stopped
        unit = run[0] if len(run) == 1 else replace(run[0], text=breath.flow(run), source="")
        take = next((u.take for u in run if u.take), 0)                        # "Qayta" guruhning istalgan qatorida bosilgan bo'lishi mumkin
        folder, sound = None, None
        if unit.voice == "saida" and not (folder := self.store.folder("saida")):
            self.ready(None, "saida")
        voice, best = "" if folder else self._prepare(unit), None
        style = unit.emotion if unit.emotion in MANNERS else self.default_style
        manner, short = MANNERS[style].manner, not folder and breath.brief(unit.text)
        usual = self.seconds(replace(unit, rate=1.0), weight(unit.text))
        most = 1.6 * usual + 0.1 if short else 1.8 * usual + 0.5 + 1.5 * unit.text.count("[")      # bundan uzuni: o'zidan so'z qo'shgan
        drawn = re.search(r"([^\W\d_])\1\1", unit.text)         # "Vooooy": bu yerda uzun tovush matnning o'zida bor
        among = short and check and self.speaker.quality != "yengil"      # yengil modelga foydasi yo'q, faqat sekinlashtiradi
        parts = breath.solid(run)
        listener, notes = self.store.folder("quloq") if check and "quloq" in offered() else None, set()
        for n in range(tries if check else 1):
            if best and (n > 1 and len(parts) > 1 or n > 2 and not short and listen.NUMBER not in best.faults):     # summa noto'g'ri bo'lsa, ko'proq urinadi
                break
            seed = take + 7919 * n
            x = self.speaker.among(unit.text, voice, style, unit.pace, seed, stop) if among and n < 3 else None
            if x is None:
                if among and n < 2:                        # boshqa urinishda joyi topiladi
                    continue
                x = (self.speaker.say_saida(folder, unit.text, unit.pace, seed) if folder
                     else self.speaker.say(unit.text, voice, style, unit.pace, seed, stop))
            clip, doubt = _clip(x, unit, seed), False
            if check:
                report = listen.check(x, RATE, [unit.text.replace("[", "<").replace("]", ">")], None,
                                      quiet_style=manner in QUIET, loud_style=manner in LOUD)
                clip.faults, clip.score = report.faults, report.score
                if clip.faults != ["bo\u02bbsh audio"] and not drawn:
                    if not 0.45 * usual <= clip.speech <= most:
                        clip.faults = [*(f for f in clip.faults if f != LENGTH), LENGTH]
                        clip.score += 10 + 20 * abs(math.log(max(0.05, clip.speech) / usual))
                    if (drone := breath.hum(x)) > breath.HUM:
                        clip.faults.append(HUM)
                        clip.score += 10 + 20 * drone
                if listener and clip.faults != ["bo\u02bbsh audio"]:
                    doubt = self._listen(listener, x, unit, clip, notes)
            if best is None or clip.score < best.score:
                best, sound = clip, x
            if not clip.faults and (not doubt or n > 1):
                break
        if len(run) == 1:
            return [best]
        alone = [c for part in parts for c in self._read(part, check, stop, tries)] if best.faults and check and len(parts) > 1 else []
        if alone and sum(len(c.faults) for c in alone) < len(best.faults):
            return alone
        clips = _slice(sound, run, best.model)
        for clip, one in zip(clips, alone or [best]):           # nuqson qaysi gapda ekani alohida o'qilganda bilinadi
            clip.faults, clip.missing, clip.score = one.faults, one.missing, one.score
        return clips

    def _listen(self, folder: Path, x: np.ndarray, unit: Unit, clip: Clip, notes: set[str]) -> bool:
        """Gapni eshitib, nuqsonini yozib qo'yadi. True - aniq xato emas, lekin yana bir marta o'qib ko'rishga arziydi.

        Ikki xil o'qish bir xil eshitilsa, bu tinglovchining o'z imlosi (brend, ism): gap buzilgan deyilmaydi, vaqt ham ketmaydi."""
        if not (got := self.speaker.hear(folder, x, unit.text, unit.talaffuz)):
            return False
        same, doubt = " ".join(ear.words(got.text)), got.doubt
        if same in notes:
            got.faults, doubt = [f for f in got.faults if f != ear.BROKEN], False
        notes.add(same)
        clip.faults += [f for f in got.faults if f not in clip.faults]
        clip.missing = got.missing if listen.LOST in got.faults else []
        clip.score += 10 * len(got.faults) + 20 * (listen.NUMBER in got.faults) + 40 * got.wrong / got.total
        return doubt

    def remarks(self, units: list[Unit]) -> list[dict]:
        """Katta summani model baribir ba'zan adashtiradi. Gaplarni "quloq" eshitmagan bo'lsa, egasi o'zi eshitishi kerak."""
        if "quloq" in offered() and self.store.folder("quloq") and not self.speaker.deaf:
            return []
        if not any(u.voice != "saida" and re.search(r"\b(?:million|milliard|trillion)", u.text, re.I) for u in units):
            return []
        return [{"code": "sum", "text": "Matnda katta summa bor, model bunday sonlarni ba\u02bczan adashtiradi. Yuborishdan oldin eshitib ko\u02bbring."}]

    async def finish(self, units: list[Unit], clips: list[Clip], pitch: float = 0.0, timbre: float = 0.0) -> list[Clip]:
        """Sur'atni model o'zi bajara olmaydigan uslublarda tezlik shu yerda beriladi."""
        ready = [replace(u, rate=u.rate * STRETCH[u.pace]) if u.pace and u.voice != "saida" and not native_pace(u.emotion or "", u.pace) else u
                 for u in units]
        return await super().finish(ready, clips, pitch, timbre)

    # ------------------------------------------------------------------ telefon: bitta gap
    async def synth_line(self, segments: list[Segment], voice: str, opts: SynthOptions) -> list[AudioChunk]:
        out: list[AudioChunk] = []
        for seg in segments:
            text = seg.text if seg.kind == "text" else "" if voice == "saida" else SOUNDS.get(seg.text) or ""
            if not text:
                continue
            style = TONES.get(seg.emotion, seg.emotion) if seg.emotion else None
            amounts = listen.counting(text) > 0           # kutdirmaslik uchun gaplar tekshirilmaydi, summa bundan mustasno: u noto'g'ri aytilmasin
            clip, = await self._turn(partial(self._read, tries=3), [Unit([], text, text, voice, style or self.default_style)], amounts)
            out.append(AudioChunk(clip.pcm.tobytes(), f"pcm_s16le_{RATE}"))
        return out


# Uslubning cho'ziqligi: xuddi shu gap oddiy o'qishdan necha barobar uzun (F1 va M1 da o'lchangan o'rtacha)
PACE = {"operator-neutral": 1.15, "operator-warm": 1.24, "operator-cheerful": 1.07, "operator-empathetic": 1.54, "operator-calm": 1.21,
        "operator-dictation": 1.98, "operator-persuasive": 0.99, "operator-brisk": 0.82, "operator-serious": 1.08,
        "assistant-warm": 1.05, "assistant-cheerful": 1.02, "assistant-empathetic": 1.13, "assistant-calm": 1.09,
        "assistant-dictation": 1.43, "assistant-soothing": 1.43, "assistant-serious": 1.01, "assistant-neutral-hesitant": 1.2,
        "assistant_formal-neutral": 1.16, "assistant_formal-warm": 1.13, "assistant_formal-cheerful": 1.12,
        "assistant_formal-empathetic": 1.32, "assistant_formal-calm": 1.21, "assistant_formal-dictation": 1.88,
        "assistant_formal-soothing": 1.6, "assistant_formal-serious": 1.22,
        "narrator-book": 1.53, "narrator-article": 1.22, "narrator-news": 1.06, "narrator-tale": 2.02,
        "narrator-article-serious": 1.25, "narrator-news-serious": 1.1,
        "emotional-angry": 1.1, "emotional-upset": 1.37, "emotional-irritated": 1.04, "emotional-worried": 1.1, "emotional-tired": 1.52,
        "emotional-sceptical": 1.6, "emotional-confused": 1.74, "emotional-hurried": 0.63, "emotional-joking": 1.44,
        "emotional-grateful": 1.31, "emotional-curious": 1.06, "emotional-friendly": 1.02, "emotional-calm": 1.16,
        "emotional-elderly": 2.42}


def _clip(x: np.ndarray, unit: Unit, seed: int) -> Clip:
    """Model bergan ovoz -> bo'lak: boshidagi ortiqcha jimlik kesiladi, oxiridagisi tabiiy pauza bo'lib qoladi."""
    from .render import captions
    model = f"{unit.model or usual()}:{seed}"
    if not len(x):
        return Clip(EMPTY, model=model, faults=["bo\u02bbsh audio"], score=100.0)
    peak = float(np.abs(x).max())
    if peak > 0.99:
        x = x * (0.99 / peak)
    on = np.flatnonzero(activity(x, RATE))
    start = max(0.0, on[0] * 0.01 - 0.04) if len(on) else 0.0
    end = min(len(x) / RATE, (on[-1] + 1) * 0.01 + 0.02) if len(on) else len(x) / RATE
    speech = end - start
    return Clip(to_int16(x[int(start * RATE):]), speech, captions([unit], [(0.0, speech)], 0.0, speech, None), model=model)


AGAIN = (1, 5, 15, 30, *[60] * 8)                     # daqiqa: yuklanmay qolgan model shuncha kutib yana so'raladi
SURE = 0.35                                           # gaplar chegarasiga ishonch shundan past bo'lsa, ular ajratilmaydi
LEAST = 0.6                                           # ... yoki gapga kutilgan nutqning shu ulushidan kami tushgan bo'lsa (to'g'ri chegarada 0,7 dan kam emas, xatosida 0,1-0,5)


def _slice(x: np.ndarray, run: list[Unit], model: str) -> list[Clip]:
    """Bir nafasda o'qilgan gaplarni ajratadi: har biri o'z boshidan keyingisining boshigacha, orasidagi pauza modelniki.

    Chegarasi aniq topilmagan gap oldingisiga qo'shilib turadi (Clip.joined)."""
    from .render import captions
    parts = breath.solid(run)
    texts = [breath.flow(part) for part in parts]
    spans, trust = cut(x, RATE, texts, rests=[breath.stops(t) for t in texts], least=LEAST)
    total = len(x) / RATE
    if spans is None:
        on = np.flatnonzero(activity(x, RATE))
        spans, trust = [(float(on[0]) * 0.01, float(on[-1] + 1) * 0.01) if len(on) else (0.0, total)] * len(parts), [0.0] * (len(parts) - 1)
    peak = float(np.abs(x).max())
    pcm = to_int16(x * (0.99 / peak) if peak > 0.99 else x)
    heads = [0] + [n + 1 for n, sure in enumerate(trust) if sure >= SURE]
    clips: list[Clip] = []
    for first, after in zip(heads, [*heads[1:], len(parts)]):
        start, end = spans[first][0], spans[after - 1][1]
        begin = max(0.0, start - (0.04 if first == 0 else min(0.04, (start - spans[first - 1][1]) / 2)))
        stop = total if after == len(parts) else spans[after][0] - min(0.04, (spans[after][0] - end) / 2)
        part = [u for same in parts[first:after] for u in same]
        clips.append(Clip(pcm[int(begin * RATE):int(stop * RATE)], end - begin, model=model, breath=f"{run[0].key}:{model}",
                          marks=captions(part, [(start, end)] * len(part), begin, end, None)))
        clips += [Clip(EMPTY, joined=True, model=model) for _ in part[1:]]
    return clips
