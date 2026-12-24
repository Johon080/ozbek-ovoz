"""Google Gemini TTS: o'zbekcha, haqiqiy ohang va kulgi bilan.

Qanday ishlaydi:
- matn so'zma-so'z o'qiladi, ohang alohida beriladi (`speechMetadata.style`), kulgi va xo'rsinish <laugh>, <sigh>
  belgilari bilan matn ichida turadi;
- bir necha gap bitta so'rovda yuboriladi: ohang tabiiyroq ulanadi va kunlik limit tejaladi;
- ikki kishilik suhbat bitta so'rovda, ikki ovozda o'qiladi; personajlar (bola, bobo) alohida;
- har bir natija eshitib tekshiriladi (app/listen.py) va gaplarga bo'linadi (app/cutter.py); so'z tushib qolgan
  yoki buzilgan gap qayta o'qitiladi.
"""
from __future__ import annotations

import asyncio
import base64
import logging
import re
import time
from dataclasses import replace
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import aiohttp
import numpy as np

from .. import listen
from ..audio import decode_to_pcm, read_wav, resample, to_float, to_int16, voice_fx
from ..config import settings
from ..cutter import cut, weight
from ..emotions import EMOTIONS, EVENTS, Segment
from ..manners import preset_list
from .base import EMPTY, RATE, AudioChunk, Clip, SynthOptions, TTSEngine, TTSError, Unit, Voice, _all, half, http

log = logging.getLogger("ozbek-ovoz.gemini")
API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

# (ism, jins, tavsif, nimaga mos)
VOICES = [
    ("Kore", "ayol", "aniq va ishonchli", "reklama yangilik"), ("Zephyr", "ayol", "yorqin, quvnoq", "reklama tabrik"),
    ("Leda", "ayol", "yosh, jonli", "video dialog"), ("Aoede", "ayol", "yengil, tabiiy", "video podkast"),
    ("Callirrhoe", "ayol", "xotirjam", "taqdimot hikoya"), ("Autonoe", "ayol", "yorqin, ingichka", "video tabrik"),
    ("Despina", "ayol", "silliq, mayin", "reklama taqdimot"), ("Erinome", "ayol", "tiniq", "taqdimot yangilik"),
    ("Laomedeia", "ayol", "quvnoq", "reklama video"), ("Achernar", "ayol", "yumshoq", "hikoya tabrik"),
    ("Gacrux", "ayol", "yetuk, vazmin", "yangilik hikoya"), ("Pulcherrima", "ayol", "dadil", "reklama taqdimot"),
    ("Vindemiatrix", "ayol", "muloyim", "hikoya dialog"), ("Sulafat", "ayol", "iliq, samimiy", "podkast hikoya"),
    ("Charon", "erkak", "tushuntiruvchi", "taqdimot yangilik"), ("Puck", "erkak", "quvnoq, yosh", "video dialog"),
    ("Fenrir", "erkak", "hayajonli, kuchli", "reklama video"), ("Orus", "erkak", "qat\u02bciy", "yangilik reklama"),
    ("Enceladus", "erkak", "nafasli, sirli", "hikoya podkast"), ("Iapetus", "erkak", "tiniq", "taqdimot video"),
    ("Umbriel", "erkak", "bosiq", "podkast hikoya"), ("Algieba", "erkak", "silliq", "reklama hikoya"),
    ("Algenib", "erkak", "xirildoq", "hikoya video"), ("Rasalgethi", "erkak", "diktorcha", "yangilik taqdimot"),
    ("Alnilam", "erkak", "salobatli", "yangilik reklama"), ("Schedar", "erkak", "bir tekis", "taqdimot yangilik"),
    ("Achird", "erkak", "do\u02bbstona", "podkast dialog"), ("Zubenelgenubi", "erkak", "oddiy, samimiy", "video podkast"),
    ("Sadachbia", "erkak", "jonli", "reklama video"), ("Sadaltager", "erkak", "bilimdon", "taqdimot podkast"),
]
PLAIN = {v[0] for v in VOICES}
# Yoshi faqat ma'lum bo'lganida yoziladi (Google hujjatidagi tavsif yoki personajning o'zi): qolganiga taxmin qo'yilmaydi
_AGES = {"Leda": "yosh", "Puck": "yosh", "Gacrux": "katta", "@bola": "ogil", "@qizaloq": "qiz", "@osmir_yigit": "osmir",
         "@osmir_qiz": "osmir", "@bobo": "bobo", "@buvi": "buvi"}
# Ovoz balandligi 2026-12-18 da o'lchangan (asosiy ton, Hz): past ton - yo'g'on, baland ton - ingichka
_F0 = {"Algieba": 104, "Umbriel": 111, "Sadaltager": 128, "Alnilam": 128, "Iapetus": 131, "Enceladus": 134,
       "Achird": 141, "Pulcherrima": 143, "Charon": 145, "Puck": 147, "Rasalgethi": 147, "Fenrir": 149,
       "Gacrux": 149, "Orus": 152, "Zubenelgenubi": 154, "Algenib": 159, "Sadachbia": 162, "Schedar": 166,
       "Despina": 176, "Kore": 179, "Laomedeia": 192, "Aoede": 194, "Callirrhoe": 197, "Zephyr": 197,
       "Achernar": 207, "Leda": 207, "Vindemiatrix": 207, "Sulafat": 211, "Erinome": 211, "Autonoe": 214}


def _tone(name: str, gender: str) -> str:
    f0 = _F0.get(name)
    if not f0:
        return ""
    low, high = (160, 200) if gender == "ayol" else (135, 152)
    return "yo\u02bbg\u02bbon" if f0 <= low else "ingichka" if f0 > high else "o\u02bbrta"


# Personajlar: Google ovozi + qisqa ijro uslubi + ton siljishi (yarim ton). Bola va keksa ovozlar shu yo'l bilan olinadi.
# id -> (nom, jins, asosiy ovoz, uslub, ton, titroq, tavsif, nimaga mos)
CHARACTERS: dict[str, tuple] = {
    "@bola": ("Bola", "bola", "Leda", "a small seven-year-old boy, playful and innocent", 4.3, False,
              "o\u02bbg\u02bbil bola, 6\u20138 yosh", "multfilm dialog"),
    "@qizaloq": ("Qizaloq", "bola", "Autonoe", "a little six-year-old girl, sweet and cheerful", 4.5, False,
                 "qizcha, 5\u20137 yosh", "multfilm dialog"),
    "@osmir_yigit": ("O\u02bbsmir yigit", "erkak", "Puck", "a lively fifteen-year-old boy", 2.0, False,
                     "15 yoshlarda", "video dialog"),
    "@osmir_qiz": ("O\u02bbsmir qiz", "ayol", "Leda", "a lively fifteen-year-old girl", 1.5, False,
                   "15 yoshlarda", "video dialog"),
    "@bobo": ("Bobo", "erkak", "Algenib", "an old grandfather in his late seventies, raspy, slow, wise and warm", -1.3,
              True, "keksa erkak", "hikoya dialog"),
    "@buvi": ("Buvi", "ayol", "Gacrux", "an old grandmother in her seventies, gentle, slow and loving", 0.0, True,
              "keksa ayol", "hikoya dialog"),
    "@yogon": ("Yo\u02bbg\u02bbon ovoz", "erkak", "Algieba", "a deep, resonant movie trailer narrator, powerful bass", -2.2,
               False, "kino treyleri diktori", "reklama video"),
    "@reklama_erkak": ("Reklama diktori (erkak)", "erkak", "Fenrir",
                       "a professional radio commercial announcer, energetic and persuasive", 0.0, False,
                       "radio va TV reklamasi", "reklama"),
    "@reklama_ayol": ("Reklama diktori (ayol)", "ayol", "Zephyr",
                      "a professional radio commercial announcer, bright and persuasive", 0.0, False,
                      "radio va TV reklamasi", "reklama"),
    "@multfilm": ("Multfilm qahramoni", "bola", "Puck",
                  "an animated cartoon character, playful, exaggerated and funny", 5.0, False,
                  "kulgili, ingichka", "multfilm video"),
}
# Shu ohangda gap necha barobar cho'ziladi: audioni gaplarga bo'lishda kerak
PACE = {"pichirlab": 1.15, "gamgin": 1.25, "sokin": 1.3, "yiglab": 1.3, "hikoya": 1.15, "sekin": 1.4, "charchab": 1.5,
        "kinoya": 1.3, "jiddiy": 1.1, "mehribon": 1.1, "baqirib": 1.1, "tez": 0.7}

# Bu ohanglar tezlikni va'da qiladi: gap oddiy o'qishdan necha barobar uzun chiqishi kerak. Model bajarmasa, audio
# shu chegaraga keltiriladi (zaxira model "tez"ni 1.2 barobar SEKIN o'qigan, asosiysi "sekin"ni 2.3 barobar cho'zgan).
TEMPO = {"tez": (0.5, 0.74), "sekin": (1.3, 1.7)}

# ====================================================================== kalitlar va limitlar
_key_index = 0                                       # oxirgi ishlagan kalit
_rest: dict[tuple[str, str], float] = {}             # (model yoki "*", kalit) -> shu vaqtgacha so'ralmaydi


def gemini_keys() -> list[str]:
    """GEMINI_API_KEY bir nechta kalit bo'lishi mumkin: vergul yoki bo'sh joy bilan ajratiladi."""
    return [k for k in re.split(r"[,\s]+", settings.GEMINI_API_KEY or "") if k]


def limit_reset(now: float | None = None) -> float:
    """Google kunlik limitni Kaliforniya vaqti bilan yarim tunda yangilaydi (Toshkentda 12:00 yoki 13:00)."""
    here = datetime.fromtimestamp(now or time.time(), ZoneInfo("America/Los_Angeles"))
    return (here + timedelta(days=1)).replace(hour=0, minute=1, second=0, microsecond=0).timestamp()


def _limit_until(payload: object) -> float:
    if "PerDay" in str(payload):
        return limit_reset()
    m = re.search(r"retryDelay['\"]?:\s*['\"](\d+(?:\.\d+)?)s", str(payload))
    return time.time() + (min(float(m[1]), 60) + 0.5 if m else 20)


def _model_of(url: str) -> str:
    m = re.search(r"/models/([^:/]+):", url)
    return m[1] if m else url


def _accepted() -> list[str]:
    """Google rad etmagan (401/403 qaytarmagan) kalitlar."""
    now = time.time()
    return [k for k in gemini_keys() if _rest.get(("*", k), 0) <= now]


def limited_until(model: str) -> float:
    """Hamma yaroqli kalit shu model uchun band bo'lsa - qachongacha; bo'sh kalit bo'lsa 0."""
    now = time.time()
    waits = [_rest.get((model, k), 0) for k in _accepted()]
    return min(waits) if waits and all(w > now for w in waits) else 0


async def gemini_post(url: str, body: dict, wait: float = 60, each: float = 90) -> tuple[int, object]:
    """So'rov yuboradi. Limiti tugagan (429) yoki rad etilgan (401/403) kalit o'z vaqtigacha chetda turadi,
    vaqtinchalik xatoda (5xx, tarmoq) qisqa kutib qayta urinadi. wait - daqiqalik limitni kutish chegarasi,
    each - bitta javobni kutish chegarasi: Google band paytda so'rov javobsiz osilib qolishi mumkin."""
    global _key_index
    keys = gemini_keys()
    if not keys:
        raise TTSError("Google kaliti sozlanmagan", "no_key")
    sess, model = await http(), _model_of(url)
    limited, refused = {"error": {"message": "limit"}}, {"error": {"message": "kalit rad etilgan"}}
    trouble, give_up = 0, time.monotonic() + wait
    while True:
        now = time.time()
        order = [keys[(_key_index + i) % len(keys)] for i in range(len(keys))]
        accepted = _accepted()
        if not accepted:
            return 403, refused
        free = [k for k in order if k in accepted and _rest.get((model, k), 0) <= now]
        if not free:                                    # yaroqlilari limitda: rad etilgan kalit kutishga xalaqit bermaydi
            pause = max(0.0, limited_until(model) - now)
            if time.monotonic() + pause > give_up:
                return 429, limited
            await asyncio.sleep(pause + 0.1)
            continue
        key = free[0]
        try:
            async with sess.post(url, json=body, headers={"x-goog-api-key": key, "Content-Type": "application/json"},
                                 timeout=aiohttp.ClientTimeout(total=each, connect=15)) as r:
                status = r.status
                payload = await r.json(content_type=None)
        except asyncio.TimeoutError:
            status, payload = 504, {"error": {"message": f"{each:.0f} soniyada javob kelmadi"}}
        except (aiohttp.ClientError, ValueError) as e:
            status, payload = 503, {"error": {"message": f"tarmoq xatosi: {type(e).__name__}", "network": True}}
        if status in (401, 403) or (status == 400 and "API key" in str(payload)):
            if _rest.get(("*", key), 0) <= now:
                log.warning("Google %d-kalitni rad etdi (%s)", keys.index(key) + 1, status)
            _rest[("*", key)], refused = time.time() + 6 * 3600, payload
        elif status == 429:
            _rest[(model, key)], limited = _limit_until(payload), payload
        elif status >= 500:
            trouble += 2 if status == 504 else 1
            if trouble >= 4:
                return status, payload
            _key_index = (keys.index(key) + 1) % len(keys)
            await asyncio.sleep(min(1.5 * 2 ** (trouble - 1), max(0.0, give_up - time.monotonic())))
        else:
            _key_index = keys.index(key)
            return status, payload


def clock(ts: float) -> str:
    return datetime.fromtimestamp(ts, ZoneInfo(settings.TIMEZONE)).strftime("%H:%M")


def _explain(status: int, payload: object, model: str) -> TTSError:
    """Texnik xatoni foydalanuvchi tushunadigan gapga aylantiradi (tafsiloti jurnalda qoladi)."""
    err = payload.get("error") if isinstance(payload, dict) else None
    detail = (err or {}).get("message", "") if isinstance(err, dict) else str(payload)
    log.error("Gemini TTS xatosi (%s, %s): %s", model, status, str(detail)[:300])
    if status == 429:
        until = limited_until(model) or time.time() + 30
        if until - time.time() > 600:
            return TTSError(f"Bugungi limit tugadi. Yangi limit soat {clock(until)} da ochiladi.", "limit_day", until)
        if until - time.time() > 90:                               # kunlik limit yangilanishiga oz qoldi
            left = round((until - time.time()) / 60 + 0.5)
            return TTSError(f"Google limiti tugadi. {left} daqiqadan keyin qayta bosing.", "limit_minute", until)
        return TTSError("Google hozir band. Yarim daqiqadan keyin qayta bosing.", "limit_minute", until)
    if status in (401, 403):
        return TTSError("Google kalitlari ishlamayapti. Sayt egasi kalitni yangilashi kerak.", "no_key")
    if status >= 500:
        if isinstance(err, dict) and err.get("network"):
            return TTSError("Google bilan aloqa uzildi. Birozdan keyin qayta bosing.", "network")
        return TTSError("Google hozir juda band. Birozdan keyin qayta bosing.", "busy")
    return TTSError("Google bu matnni o\u02bbqiy olmadi. Matnni qisqartirib yoki sal o\u02bbzgartirib ko\u02bbring.", "refused")


# ====================================================================== matn -> so'rov
RUN_CHARS, RUN_UNITS = 1500, 24          # bitta so'rovga: 2 061 belgigacha sinalgan, so'z tushib qolmagan
DEFECTS = {"bo\u02bbsh audio", "shovqin", "xirillash", "uzilish", "bir xil ohang", "g\u02bbalati uzun tovush",
           "davomiylik matnga mos emas"}


def _style(emotion: str | None, voice: str) -> str:
    """Google uchun ko'rsatma: personaj fe'li + ohang. Oddiy ovoz va oddiy ohangda ko'rsatma berilmaydi: talaffuz uchun ham
    ("diktordek o'qi", "toshkentchasiga gapir") berilmaydi - sinovda pauza ko'paydi, so'zlar noaniqroq chiqdi."""
    manner = CHARACTERS[voice][3] if voice in CHARACTERS else ""
    mood = EMOTIONS.get(emotion or "", {}).get("style", "")
    return ", ".join(p for p in (manner, mood) if p)


def make_runs(units: list[Unit]) -> list[list[int]]:
    """Bo'laklarni so'rovlarga taqsimlaydi. Bitta ovoz yoki ikki oddiy ovoz - ketma-ket; aks holda har ovoz alohida."""
    voices = list(dict.fromkeys(u.voice for u in units))
    if len(voices) <= 1 or (len(voices) == 2 and all(v in PLAIN for v in voices)):
        groups = [list(range(len(units)))]
    else:
        groups = [[i for i, u in enumerate(units) if u.voice == v] for v in voices]

    def rank(i: int) -> int:                                       # shu bo'lakdan keyin bo'lish qanchalik o'rinli
        u = units[i]
        if u.soft or (u.pause or 0) >= 800:
            return 3
        return 2 if i + 1 < len(units) and units[i + 1].line != u.line else 1

    runs = []
    for group in groups:
        cur: list[int] = []
        for i in group:
            if cur and (sum(len(units[j].text) for j in cur) + len(units[i].text) > RUN_CHARS or len(cur) >= RUN_UNITS):
                at = max(range(len(cur) // 2, len(cur)), key=lambda k: (rank(cur[k]), k))
                runs.append(cur[:at + 1])
                cur = cur[at + 1:]
            cur.append(i)
        if cur:
            runs.append(cur)
    return runs


def build_body(run: list[Unit], ids: list[int]) -> dict:
    """Bitta so'rov: bir xil ohangdagi ketma-ket gaplar bitta bo'lakda, har qator alohida qatorda."""
    voices = list(dict.fromkeys(u.voice for u in run))
    label = {v: chr(65 + n) for n, v in enumerate(voices)} if len(voices) == 2 else {}
    parts: list[dict] = []
    for n, u in enumerate(run):
        text = u.text
        if n + 1 < len(run) and half(u, run[n + 1]):
            text += " <long pause>"                                # gap davom etadi: ohang uzilmaydi, chegara aniq
        meta = {k: v for k, v in (("speaker", label.get(u.voice)), ("style", _style(u.emotion, u.voice))) if v}
        if parts and parts[-1].get("speechMetadata", {}) == meta:
            prev = run[n - 1]
            near = prev.line == u.line and prev.pause is None and ids[n] == ids[n - 1] + 1
            parts[-1]["text"] += (" " if near else "\n") + text
        else:
            parts.append({"text": text, **({"speechMetadata": meta} if meta else {})})

    def config(v: str) -> dict:
        name = CHARACTERS[v][2] if v in CHARACTERS else v if v in PLAIN else "Kore"
        return {"prebuiltVoiceConfig": {"voiceName": name}}

    speech = {"multiSpeakerVoiceConfig": {"speakerVoiceConfigs": [
        {"speaker": label[v], "voiceConfig": config(v)} for v in voices]}} if label else {"voiceConfig": config(voices[0])}
    return {"contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": speech}}


def _audio_of(payload) -> tuple[bytes, str, str]:
    """Google javobidan (audio, turi, tugash sababi). Buzuq javobda (null, ro'yxat, yarim base64) audio bo'sh qaytadi."""
    try:
        cand = (payload.get("candidates") or [{}])[0]
        reason = str(cand.get("finishReason") or (payload.get("promptFeedback") or {}).get("blockReason") or "")
        for part in (cand.get("content") or {}).get("parts") or [] if reason != "MAX_TOKENS" else []:
            inline = part.get("inlineData") or part.get("inline_data") or {}
            if inline.get("data"):
                return base64.b64decode(inline["data"]), inline.get("mimeType") or inline.get("mime_type") or "", reason
        return b"", "", reason
    except (AttributeError, KeyError, TypeError, ValueError):
        return b"", "", "buzuq javob"


async def request_audio(body: dict, wait: float = 90, fast: bool = False) -> tuple[np.ndarray, str]:
    """(audio int16 24 kHz, model). Asosiy modelning kunlik limiti tugasa, zaxira model ishlatiladi."""
    models = [m for m in (settings.GEMINI_TTS_MODEL, settings.GEMINI_TTS_FALLBACK) if m]
    if fast:
        models.reverse()
    # 2 061 belgi 34-37 soniyada, qisqa gap 3-10 soniyada tayyor bo'ladi: undan ancha oshsa, javob kelmaydi
    each = (10 if fast else 25) + 0.045 * sum(len(p.get("text", "")) for c in body.get("contents", []) for p in c["parts"])
    error: TTSError | None = None
    for n, model in enumerate(models):
        last = n == len(models) - 1
        for attempt in range(3):
            until = limited_until(model)
            if until - time.time() > wait and not last:           # bugunga tugagan: behuda so'ramaymiz
                error = _explain(429, {}, model)
                break
            status, payload = await gemini_post(API.format(model=model), body, wait, each)
            if status >= 400:
                error = _explain(status, payload, model)
                break
            data, mime, reason = _audio_of(payload)
            if data:
                pcm = read_wav(data, RATE)
                if pcm is None:
                    m = re.search(r"rate=(\d+)", mime)
                    pcm = await decode_to_pcm(data, RATE, None if "wav" in mime else f"pcm_s16le_{m[1] if m else RATE}")
                return pcm, model
            log.warning("Gemini audio qaytarmadi (%s): %s", model, reason)
            if reason in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII"):
                raise TTSError("Google bu matnni o\u02bbz qoidalariga ko\u02bbra o\u02bbqimadi. Matnni o\u02bbzgartirib ko\u02bbring.", "refused")
            error = TTSError("Google audio qaytarmadi. Qayta bosing yoki matnni bo\u02bblaklarga ajrating.", "busy")
        if error and error.code in ("no_key", "refused", "network"):
            break
    raise error or TTSError("Google audio qaytarmadi. Qayta bosing.", "busy")


# ====================================================================== dvigatel
LICENSE = "Google Gemini API shartlari"


class GeminiEngine(TTSEngine):
    name = "gemini"
    label = "Google Gemini"
    model_name = "Gemini TTS"
    license_url = "https://ai.google.dev/gemini-api/terms"
    emotion_support = "full"
    needs_key = "GEMINI_API_KEY"
    description = "30 ta ovoz va 10 ta personaj: pichirlash, baqirish, kulish, yig\u02bblash haqiqiy ijroda."

    def available(self) -> bool:
        return bool(gemini_keys())

    def owns(self, voice: str) -> bool:
        return voice in CHARACTERS or any(voice == v[0] for v in VOICES)

    async def voices(self) -> list[Voice]:
        out = [Voice(n, n, g, d, tone=_tone(n, g), group="Ayol ovozlari" if g == "ayol" else "Erkak ovozlari",
                     tags=t.split(), license=LICENSE, age=_AGES.get(n, "")) for n, g, d, t in VOICES]
        # Personaj - Google ovoziga berilgan rol (uslub va ton), alohida odam ovozi emas
        out += [Voice(cid, c[0], c[1], c[6], group="Personajlar", tags=c[7].split(), real=False, license=LICENSE, age=_AGES.get(cid, ""))
                for cid, c in CHARACTERS.items()]
        return out

    def presets(self) -> list[dict]:
        return preset_list(False)

    def sounds(self, sample=None) -> list[dict]:
        return [{"key": k, "label": v["label"], "write": v.get("write", k), "preview": sample(f"tovush-{k}") if sample else None}
                for k, v in EVENTS.items()]

    async def default_voice(self) -> str:
        return "Kore"

    # ------------------------------------------------------------------ studiya
    async def speak(self, units: list[Unit], on_done=None, check: bool = True) -> list[Clip]:
        clips: list[Clip | None] = [None] * len(units)
        gate = asyncio.Semaphore(3)

        async def one(run: list[int]) -> None:
            try:
                async with gate:
                    await self._run(run, units, clips, check)
            finally:                                               # boshqa so'rov xato bersa ham tayyor gaplar saqlanadi
                if on_done and all(clips[i] is not None for i in run):
                    on_done(run, [clips[i] for i in run])

        await _all([one(r) for r in make_runs(units)])
        return clips                                               # type: ignore[return-value]

    async def _run(self, ids: list[int], units: list[Unit], clips: list, check: bool) -> None:
        """Bitta so'rovlik bo'laklar: o'qitadi, eshitadi, nuqsonli gaplarni ko'pi bilan ikki marta qayta o'qitadi."""
        for attempt in range(3 if check else 1):
            todo = [i for i in ids if clips[i] is None or (clips[i].faults and not clips[i].joined)]
            if attempt == 2:                                       # bitta so'z shubhasi uchun uchinchi marta so'ralmaydi
                todo = [i for i in todo if clips[i].score >= 10]
            if not todo:
                return
            whole = self._with_joined(todo, clips)
            try:
                fresh = await self._take(whole, units, check)
            except TTSError as e:
                if attempt and all(clips[i] is not None for i in ids):
                    log.info("qayta o'qitib bo'lmadi: %s", e)      # bor audio qoladi, ogohlantirish bilan
                    return
                raise
            before = sum(clips[i].score if clips[i] else 1e6 for i in whole)
            if attempt == 0 or len(whole) == 1:
                better = sum(c.score for c in fresh) < before
                if better:
                    for i, c in zip(whole, fresh):
                        clips[i] = c
                continue
            groups: list[list[int]] = []                           # qo'shilib ketgan gaplar faqat birga almashadi
            for n, i in enumerate(whole):
                if n and (clips[i].joined or fresh[n].joined):
                    groups[-1].append(n)
                else:
                    groups.append([n])
            for g in groups:
                if sum(fresh[n].score for n in g) < sum(clips[whole[n]].score for n in g):
                    for n in g:
                        clips[whole[n]] = fresh[n]

    @staticmethod
    def _leads(i: int, fresh: list[Clip], ids: list[int]) -> bool:
        """Yangi o'qishda shu gapga keyingisi qo'shilib ketganmi (unda yakka almashtirib bo'lmaydi)."""
        n = ids.index(i)
        return n + 1 < len(fresh) and fresh[n + 1].joined

    @staticmethod
    def _with_joined(todo: list[int], clips: list) -> list[int]:
        """Bir-biriga qo'shilib ketgan gaplar birga qayta o'qitiladi."""
        out = []
        for i in todo:
            out.append(i)
            while clips[i] is not None and i + 1 < len(clips) and clips[i + 1] is not None and clips[i + 1].joined:
                i += 1
                if i not in out:
                    out.append(i)
        return out

    async def _take(self, ids: list[int], units: list[Unit], check: bool) -> list[Clip]:
        run = [units[i] for i in ids]
        pcm, model = await request_audio(build_body(run, ids))
        x = to_float(pcm)
        texts = [u.text for u in run]
        moods = {u.emotion for u in run}
        flags = {"quiet_style": moods <= {"pichirlab", "sokin", "charchab", "gamgin", "nafas"} and None not in moods,
                 "loud_style": bool(moods & {"baqirib", "reklama", "hayajon", "jahl"}), "talaffuz": run[0].talaffuz}
        if check:
            report, words = await listen.inspect(x, RATE, texts, **flags)
        else:
            report, words = listen.Report(), None
        slow = [PACE.get(u.emotion or "", 1.0) for u in run]
        spans, trust = cut(x, RATE, texts, slow, listen.locate(texts, words, run[0].talaffuz) if words else None)
        hard = [n for n in range(len(run) - 1) if run[n].pause is not None or ids[n + 1] != ids[n] + 1]
        lost = hard if spans is None else [n for n in hard if trust[n] < 0.35]
        if lost:
            log.info("chegara topilmadi, %d bo'lak alohida o'qitiladi", len(lost) + 1)
            pieces = [ids[a:b] for a, b in zip([0] + [n + 1 for n in lost], [n + 1 for n in lost] + [len(ids)])]
            return [c for part in [await self._take(p, units, check) for p in pieces] for c in part]
        ch = CHARACTERS.get(run[0].voice)
        if ch and (ch[4] or ch[5]):
            y = to_float(await voice_fx(pcm, RATE, ch[4], ch[5]))
            x = np.pad(y, (0, max(0, len(x) - len(y))))[:max(len(x), 1)]
        return await _tempo(_clips(x, run, spans, trust, words, report, model), run)

    # ------------------------------------------------------------------ telefon: bitta gap, tez
    async def synth_line(self, segments: list[Segment], voice: str, opts: SynthOptions) -> list[AudioChunk]:
        units, last = [], object()
        for seg in segments:
            piece = seg.text if seg.kind in ("text", "raw") else EVENTS.get(seg.text, {}).get("tag", "") \
                if seg.kind == "event" else ""
            if not piece:
                continue
            if units and seg.emotion == last:
                units[-1].text += " " + piece
            else:
                units.append(Unit([], piece, piece, voice, seg.emotion))
            last = seg.emotion
        if not units:
            return []
        body = build_body(units, list(range(len(units))))
        letters = len(listen.letters(" ".join(u.text for u in units)))
        for _ in range(2):
            pcm, _model = await request_audio(body, wait=20, fast=True)
            if letters / 32 <= len(pcm) / RATE <= letters / 4 + 8:  # uzilgan yoki takrorlangan bo'lsa qayta so'raymiz
                break
        ch = CHARACTERS.get(voice)
        return [AudioChunk(pcm.astype(np.int16).tobytes(), f"pcm_s16le_{RATE}", None, ch[4] if ch else 0.0,
                           bool(ch and ch[5]))]


def _clips(x: np.ndarray, run: list[Unit], spans, trust: list[float], words, report: listen.Report,
           model: str) -> list[Clip]:
    """Audioni bo'laklarga ajratadi: har biri o'z boshidan keyingi gap boshigacha (tabiiy pauza bilan)."""
    from .render import captions
    count, total = len(run), len(x) / RATE
    if spans is None:
        spans, trust = [(0.0, total)] * count, [0.0] * (count - 1)
    heads = [0] + [n + 1 for n in range(count - 1) if trust[n] >= 0.35]
    sound = [f for f in report.faults if f in DEFECTS]
    worded = [f for f in report.faults if f in listen.WORD_FAULTS and f != listen.NUMBER]
    counted = listen.NUMBER in report.faults
    clips: list[Clip] = []
    for h, first in enumerate(heads):
        after = heads[h + 1] if h + 1 < len(heads) else count
        start, end = spans[first][0], spans[after - 1][1]
        if after - first > 1 and spans[first] == spans[after - 1]:
            start, end = _edges(x)
        lead = min(0.04, start if first == 0 else (start - spans[first - 1][1]) / 2)
        stop = total if after == count else spans[after][0] - min(0.04, (spans[after][0] - end) / 2)
        a, b = int(max(0.0, start - lead) * RATE), int(stop * RATE)
        faults, missing = list(sound), []
        if words:
            text = " ".join(u.text for u in run[first:after])
            near = [w for w in words if start - 0.25 <= w.start < stop - 0.02]
            lost, extra, _ = listen.compare(text, near, run[0].talaffuz)
            missing = lost if report.missing else []                # hamma so'z bor bo'lsa, faqat chegara surilgan
            if listen.serious(missing, text) or (worded and extra):
                faults += worded or [listen.LOST]
            if counted and listen.miscounted(text, near):
                faults.append(listen.NUMBER)
        elif worded:
            faults += worded
        clip = Clip(to_int16(x[a:b]), end - a / RATE, faults=faults, missing=missing, model=model,
                    score=10.0 * len([f for f in faults if f in DEFECTS or worded or f == listen.NUMBER]) + len(missing) + 0.1 * len(report.notes))
        clip.marks = captions(run[first:after], [(start, end)] * (after - first), a / RATE, end, words)
        clips.append(clip)
        clips += [Clip(EMPTY, joined=True, model=model) for _ in range(after - first - 1)]
    return clips


async def _tempo(clips: list[Clip], run: list[Unit]) -> list[Clip]:
    """"Tez" haqiqatan tez, "sekin" haqiqatan sekin chiqsin (TEMPO): farq katta bo'lsa, ohangni buzmay tezlatadi."""
    out = list(clips)
    for n, (clip, unit) in enumerate(zip(clips, run)):
        low, high = TEMPO.get(unit.emotion or "", (0.0, 0.0))
        if not high or clip.joined or clip.speech < 0.3:
            continue
        more = next((k for k in range(n + 1, len(clips)) if not clips[k].joined), len(clips))
        if any(u.emotion != unit.emotion for u in run[n:more]):    # boshqa ohang bilan qo'shilib ketgan
            continue
        ratio = clip.speech / (0.118 * sum(weight(u.text) for u in run[n:more]))
        speed = min(max(ratio / min(max(ratio, low), high), 0.75), 1.4)
        if abs(speed - 1) < 0.04:
            continue
        pcm = await resample(clip.pcm, RATE, RATE, speed)
        out[n] = replace(clip, pcm=pcm, speech=min(clip.speech / speed, len(pcm) / RATE),
                         marks=[(t / speed, text) for t, text in clip.marks])
    return out


def _edges(x: np.ndarray) -> tuple[float, float]:
    """Butun audiodagi birinchi va oxirgi tovush."""
    loud = np.flatnonzero(np.abs(x) > 0.008)
    return (loud[0] / RATE, loud[-1] / RATE) if len(loud) else (0.0, len(x) / RATE)
