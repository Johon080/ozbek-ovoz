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
import hashlib
import json
import logging
import re
import time
from dataclasses import replace
from datetime import datetime, timedelta
from typing import NamedTuple
from zoneinfo import ZoneInfo

import aiohttp
import numpy as np

from .. import listen
from ..audio import decode_to_pcm, read_wav, resample, to_float, to_int16
from ..config import settings
from ..cutter import cut, weight
from ..emotions import EMOTIONS, EVENTS, Segment
from ..manners import preset_list
from ..tone import quaver, shape
from .base import EMPTY, RATE, AudioChunk, Clip, SynthOptions, TTSEngine, TTSError, Unit, Voice, _all, half, http
from .breath import PHONE_PLUS

log = logging.getLogger("ozbek-ovoz.gemini")
API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
VOICES_API = "https://generativelanguage.googleapis.com/v1beta/voices?pageSize=50"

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
# Google yoshini faqat ba'zi ovozlarga yozgan. Qolganlari ro'yxatda "o'rta yoshli" guruhida: bu eshitilishiga qarab, rasmiy yoshi emas
_AGES = {"Leda": "yosh", "Puck": "yosh", "Gacrux": "katta"}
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


class Character(NamedTuple):
    """Personaj - Google ovoziga berilgan rol. Ko'rsatma ("a small seven-year-old boy") YUBORILMAYDI: u bilan Google teatrday cho'zib,
    so'zni buzib o'qigan (qizaloq 118 harfdan 13 tasini, tovushi xira), ko'rsatmasiz 0-2 tasini (2027-01-01). Yoshi audioning o'zida beriladi."""
    name: str
    sex: str
    base: str                # qaysi Google ovozi
    pitch: float             # ton va tembr alohida, yarim tonda: bolaning tomog'i ham kichik, faqat ton ko'tarilsa, ovoz soxta chiqadi
    timbre: float
    pace: float              # sur'at: 0.9 - o'ndan bir sekinroq
    quaver: float            # keksa ovoz titrog'i, 0..1
    note: str
    tags: str
    group: str
    age: str = ""
    mood: str = ""           # matnda ohang belgisi bo'lmasa shu ohangda o'qiydi


WOMEN, MEN = "O\u02bbrta yoshli ayollar", "O\u02bbrta yoshli erkaklar"
YOUNG, KIDS, OLD = "Yoshlar", "Bolalar va o\u02bbsmirlar", "Otaxon va onaxonlar"
DUB = "Dublaj va personajlar"
CHARACTERS: dict[str, Character] = {
    "@bola": Character("O\u02bbg\u02bbil bola", "bola", "Zephyr", 5.0, 3.5, 1.0, 0, "6\u20138 yosh", "multfilm dialog", KIDS, "ogil"),
    "@qizaloq": Character("Qizaloq", "bola", "Leda", 5.0, 3.5, 1.0, 0, "5\u20137 yosh", "multfilm dialog", KIDS, "qiz"),
    "@osmir_yigit": Character("O\u02bbsmir yigit", "erkak", "Puck", 2.5, 2.0, 0.94, 0, "15 yoshlarda", "video dialog", KIDS, "osmir"),
    "@osmir_qiz": Character("O\u02bbsmir qiz", "ayol", "Leda", 2.0, 1.8, 1.0, 0, "15 yoshlarda", "video dialog", KIDS, "osmir"),
    "@yigit18": Character("Yosh yigit", "erkak", "Zubenelgenubi", 2.0, 1.0, 1.0, 0, "18 yoshlarda", "video dialog reklama", YOUNG, "yosh"),
    "@qiz18": Character("Yosh qiz", "ayol", "Aoede", 1.5, 1.0, 1.0, 0, "18 yoshlarda", "video dialog reklama", YOUNG, "yosh"),
    "@otaxon": Character("Otaxon", "erkak", "Algieba", 0.5, 0.0, 0.95, 0.5, "60 yoshlarda, salobatli", "hikoya dialog tabrik", OLD, "katta"),
    "@onaxon": Character("Onaxon", "ayol", "Gacrux", 0.5, 0.0, 0.95, 0.5, "60 yoshlarda, mehribon", "hikoya dialog tabrik", OLD, "katta"),
    "@bobo": Character("Bobo", "erkak", "Enceladus", 0.0, -0.5, 0.88, 1.0, "75 yoshlarda, dono", "hikoya dialog", OLD, "bobo"),
    "@buvi": Character("Buvi", "ayol", "Vindemiatrix", -1.5, -1.0, 0.95, 1.0, "75 yoshlarda, yumshoq", "hikoya dialog", OLD, "buvi"),
    "@qahramon": Character("Bosh qahramon (yigit)", "erkak", "Fenrir", 0, 0, 1.0, 0, "jasur, kuchli", "multfilm dialog video", DUB),
    "@qahramon_qiz": Character("Bosh qahramon (qiz)", "ayol", "Despina", 0, 0, 1.0, 0, "mayin, dadil", "multfilm dialog video", DUB),
    "@yovuz": Character("Yovuz odam", "erkak", "Algenib", -1.0, -1.0, 1.0, 0, "kinoyali, sovuq", "multfilm dialog", DUB, "", "kinoya"),
    "@jodugar": Character("Jodugar kampir", "ayol", "Gacrux", 3.0, 1.0, 1.0, 0, "ayyor, kinoyali", "multfilm dialog", DUB, "", "kinoya"),
    "@podshoh": Character("Podshoh", "erkak", "Alnilam", -1.0, -1.0, 0.95, 0, "salobatli", "multfilm hikoya dialog", DUB),
    "@dev": Character("Dev", "erkak", "Iapetus", -4.0, -4.5, 0.85, 0, "juda yo\u02bbg\u02bbon, ulkan", "multfilm dialog", DUB),
    "@multfilm": Character("Multfilm qahramoni", "bola", "Puck", 4.5, 3.5, 1.0, 0, "quvnoq, ingichka", "multfilm video", DUB),
    "@quyoncha": Character("Kichkina jonivor", "bola", "Laomedeia", 4.0, 3.0, 1.0, 0, "chaqqon, ingichka", "multfilm", DUB),
    "@ertakchi": Character("Ertakchi (erkak)", "erkak", "Umbriel", 0, 0, 1.0, 0, "bosiq, sirli", "hikoya multfilm", DUB),
    "@ertakchi_ayol": Character("Ertakchi (ayol)", "ayol", "Vindemiatrix", 0, 0, 1.0, 0, "muloyim", "hikoya multfilm", DUB),
    "@yogon": Character("Kino treyleri", "erkak", "Umbriel", -1.5, -1.5, 1.0, 0, "yo\u02bbg\u02bbon, ta\u02bcsirli", "reklama video", DUB),
    "@reklama_erkak": Character("Reklama diktori (erkak)", "erkak", "Fenrir", 0, 0, 1.0, 0, "radio va TV reklamasi", "reklama", DUB),
    "@reklama_ayol": Character("Reklama diktori (ayol)", "ayol", "Zephyr", 0, 0, 1.0, 0, "radio va TV reklamasi", "reklama", DUB),
    # "Diktorlar" bo'limining o'z to'plami: diktor ovozlariga berilgan rollar. Google bo'limidagilardan boshqa ovozlarda
    "@d_qiz18": Character("Yosh diktor (qiz)", "ayol", "Autonoe", 1.0, 0.8, 1.0, 0, "18 yoshlarda", "reklama video dialog", YOUNG, "yosh"),
    "@d_yigit18": Character("Yosh diktor (yigit)", "erkak", "Sadachbia", 1.5, 1.0, 1.0, 0, "18 yoshlarda", "reklama video dialog", YOUNG, "yosh"),
    "@d_bola": Character("O\u02bbg\u02bbil bola (diktor)", "bola", "Autonoe", 5.0, 3.8, 1.0, 0, "7\u20139 yosh", "multfilm dialog reklama", KIDS, "ogil"),
    "@d_qizaloq": Character("Qizaloq (diktor)", "bola", "Achernar", 5.0, 3.5, 1.0, 0, "6\u20138 yosh", "multfilm dialog reklama", KIDS, "qiz"),
    "@d_osmir_yigit": Character("O\u02bbsmir yigit (diktor)", "erkak", "Achird", 3.5, 2.2, 1.0, 0, "15 yoshlarda", "video dialog", KIDS, "osmir"),
    "@d_osmir_qiz": Character("O\u02bbsmir qiz (diktor)", "ayol", "Autonoe", 2.5, 2.0, 1.0, 0, "15 yoshlarda", "video dialog", KIDS, "osmir"),
    "@d_otaxon": Character("Otaxon (diktor)", "erkak", "Charon", -0.5, 0.0, 0.95, 0.5, "60 yoshlarda, salobatli", "hikoya taqdimot tabrik", OLD, "katta"),
    "@d_onaxon": Character("Onaxon (diktor)", "ayol", "Callirrhoe", -1.0, -0.5, 0.95, 0.5, "60 yoshlarda, mehribon", "hikoya taqdimot tabrik", OLD, "katta"),
    "@d_bobo": Character("Bobo (diktor)", "erkak", "Rasalgethi", -1.0, -0.5, 0.9, 1.0, "75 yoshlarda, dono", "hikoya dialog", OLD, "bobo"),
    "@d_buvi": Character("Buvi (diktor)", "ayol", "Erinome", -2.0, -1.2, 0.93, 1.0, "75 yoshlarda, yumshoq", "hikoya dialog", OLD, "buvi"),
    "@d_qahramon": Character("Qahramon dublaji (yigit)", "erkak", "Sadaltager", 0, 0, 1.0, 0, "ishonchli, dadil", "multfilm dialog video", DUB),
    "@d_qahramon_qiz": Character("Qahramon dublaji (qiz)", "ayol", "Autonoe", 0, 0, 1.0, 0, "ochiq, dadil", "multfilm dialog video", DUB),
    "@d_yovuz": Character("Yovuz dublaji", "erkak", "Schedar", -2.0, -1.5, 1.0, 0, "kinoyali, sovuq", "multfilm dialog", DUB, "", "kinoya"),
    "@d_jodugar": Character("Jodugar dublaji", "ayol", "Erinome", 3.0, 0.5, 1.0, 0, "ayyor, kinoyali", "multfilm dialog", DUB, "", "kinoya"),
    "@d_podshoh": Character("Podshoh dublaji", "erkak", "Charon", -2.0, -1.5, 0.95, 0, "salobatli", "multfilm hikoya dialog", DUB),
    "@d_dev": Character("Dev dublaji", "erkak", "Orus", -4.5, -4.5, 0.87, 0, "juda yo\u02bbg\u02bbon, ulkan", "multfilm dialog", DUB),
    "@d_quyoncha": Character("Jonivor dublaji", "bola", "Achernar", 6.0, 4.5, 1.05, 0, "chaqqon, ingichka", "multfilm", DUB),
    "@d_ertakchi": Character("Ertak diktori (erkak)", "erkak", "Rasalgethi", 0, 0, 1.0, 0, "bosiq, ravon", "hikoya multfilm", DUB),
    "@d_ertakchi_ayol": Character("Ertak diktori (ayol)", "ayol", "Callirrhoe", 0, 0, 1.0, 0, "muloyim, ravon", "hikoya multfilm", DUB),
    "@d_treyler": Character("Treyler diktori", "erkak", "Orus", -2.0, -2.0, 1.0, 0, "yo\u02bbg\u02bbon, ta\u02bcsirli", "reklama video", DUB),
}
# Yashirilgani ro'yxatda turmaydi, lekin ishlayveradi: saqlangan loyihalar va API buzilmaydi.
# Keksalar: effekt bilan yasalgan keksa ovoz haqiqiyga o'xshamaydi (sayt egasi eshitib rad etdi, 2027-01-01).
# "tosh-katta-ayol" - o'lchovda so'zni buzib o'qigani. Qolganini sayt egasi o'zi eshitib saralaydi
# Yangi bobo va buvilar sayt egasi eshitib tanlamaguncha ro'yxatda ko'rinmaydi
ELDERLY = {"tosh-bobo", "tosh-bobo-2", "tosh-buvi", "tosh-buvi-2"}
HIDDEN = {c for c, x in CHARACTERS.items() if x.group == OLD} | {"tosh-katta-ayol"} | ELDERLY
# "Diktorlar" bo'limi: yaratilgan diktorlar yonida ravon, tiniq o'qiydigan Google ovozlari (ular istalgan kalit bilan, katta limitda ishlaydi)
ANNOUNCERS = {"Charon", "Orus", "Alnilam", "Callirrhoe", "Erinome", "Achernar"}
TALKERS = {"tosh-qiz", "tosh-yigit", "tosh-katta-ayol"} | ELDERLY          # yaratilgan, lekin diktor emas: Google bo'limida
SHRILL = 300.0                                       # Hz: bola ovozi shundan baland chiqmaydi
GROUPS = [WOMEN, MEN, YOUNG, KIDS, OLD, DUB]
# Yaratilgan diktorlar. Haqiqiy odam ovozi emas: Google'ning o'zi tavsifga qarab yasagan. Bunday ovoz FAQAT o'zini yaratgan
# kalit bilan o'qiydi, shuning uchun id si kodda yo'q: server uni kalitlardan so'rab topadi (find_made). Topilmagani ro'yxatda
# ko'rinmaydi: boshqa kalit bilan o'rnatilgan saytda bu guruhlar bo'lmaydi.
# Google'dagi nomi (display_name) -> (nom, jins, tavsif, nimaga mos, yoshi, tembri)
MADE: dict[str, tuple[str, str, str, str, str, str]] = {
    "yangilik-erkak": ("Teleyangilik diktori (erkak)", "erkak", "jiddiy, ishonchli", "yangilik taqdimot", "orta", "o\u02bbrta"),
    "yangilik-ayol": ("Teleyangilik diktori (ayol)", "ayol", "tiniq, vazmin", "yangilik taqdimot", "orta", "o\u02bbrta"),
    "tosh-diktor-ayol": ("Diktor (ayol)", "ayol", "iliq, ravon", "reklama yangilik taqdimot", "yosh", "o\u02bbrta"),
    "tosh-diktor-erkak": ("Diktor (erkak)", "erkak", "ishonchli, ravon", "reklama yangilik taqdimot", "orta", "o\u02bbrta"),
    "reklama-ayol": ("TV reklama diktori (ayol)", "ayol", "samimiy, jonli", "reklama video", "yosh", "o\u02bbrta"),
    "reklama-erkak": ("TV reklama diktori (erkak)", "erkak", "kuchli, salobatli", "reklama video", "orta", "yo\u02bbg\u02bbon"),
    "hujjatli-erkak": ("Hujjatli film diktori", "erkak", "vazmin, salobatli", "hikoya taqdimot", "katta", "yo\u02bbg\u02bbon"),
    "radio-qiz": ("Radio boshlovchisi (qiz)", "ayol", "quvnoq, jonli", "podkast video reklama", "yosh", "o\u02bbrta"),
    "radio-yigit": ("Radio boshlovchisi (yigit)", "erkak", "quvnoq, jonli", "podkast video reklama", "yosh", "o\u02bbrta"),
    "tosh-qiz": ("Toshkentlik qiz", "ayol", "yengil, quvnoq", "video dialog", "yosh", "ingichka"),
    "tosh-yigit": ("Toshkentlik yigit", "erkak", "samimiy, jonli", "video dialog", "yosh", "o\u02bbrta"),
    "tosh-katta-ayol": ("Katta yoshli ayol", "ayol", "iliq, mehribon", "hikoya tabrik dialog", "katta", "o\u02bbrta"),
    "tosh-katta-erkak": ("Katta yoshli erkak", "erkak", "bosiq, yumshoq", "hikoya podkast dialog", "katta", "yo\u02bbg\u02bbon"),
    "tosh-bobo": ("Keksa bobo", "erkak", "dono, bosiq", "hikoya dialog tabrik", "bobo", "yo\u02bbg\u02bbon"),
    "tosh-bobo-2": ("Quvnoq bobo", "erkak", "quvnoq, samimiy", "hikoya dialog video", "bobo", "o\u02bbrta"),
    "tosh-buvi": ("Mehribon buvi", "ayol", "mehribon, yumshoq", "hikoya dialog tabrik", "buvi", "o\u02bbrta"),
    "tosh-buvi-2": ("Quvnoq buvi", "ayol", "jonli, samimiy", "hikoya dialog video", "buvi", "o\u02bbrta"),
}
# Shu ohangda gap necha barobar cho'ziladi: audioni gaplarga bo'lishda kerak
PACE = {"pichirlab": 1.15, "gamgin": 1.25, "sokin": 1.3, "yiglab": 1.3, "hikoya": 1.15, "sekin": 1.4, "charchab": 1.5,
        "kinoya": 1.3, "jiddiy": 1.1, "mehribon": 1.1, "baqirib": 1.1, "tez": 0.7}

# Bu ohanglar tezlikni va'da qiladi: gap oddiy o'qishdan necha barobar uzun chiqishi kerak. Model bajarmasa, audio
# shu chegaraga keltiriladi (zaxira model "tez"ni 1.2 barobar SEKIN o'qigan, asosiysi "sekin"ni 2.3 barobar cho'zgan).
TEMPO = {"tez": (0.5, 0.74), "sekin": (1.3, 1.7)}
# Ko'rsatma berilsa, Google so'zni cho'zib, teatrday o'qiydi: bir xil reklama "reklama" ko'rsatmasi bilan 15-18 soniya, ko'rsatmasiz
# 12-14 soniya chiqdi (8 ovoz, 2027-01-01). Diktorlar soniyasiga 14 harf aytadi, ya'ni 1,0 atrofida. Shundan sust o'qilgani
# DRAG gacha tezlatiladi, ko'pi bilan HASTE marta: ovoz tabiiy qolsin. Ataylab sekin uslublar (sokin, gamgin ...) bunga kirmaydi
DRAG = {"": 1.12, "reklama": 1.08, "xursand": 1.12, "hayajon": 1.08, "mehribon": 1.15, "jiddiy": 1.15, "hikoya": 1.25}
HASTE = 1.2
PLAIN_READ = {"reklama"}                             # bu ohangda ko'rsatma yuborilmaydi: matnning o'zi yetadi

# ====================================================================== kalitlar va limitlar
_key_index: dict[str, int] = {}                      # model -> navbatdagi kalit: so'rovlar teng taqsimlanadi, hech birining limiti erta tugamaydi
_rest: dict[tuple[str, str], float] = {}             # (model yoki "*", kalit) -> shu vaqtgacha so'ralmaydi


def gemini_keys() -> list[str]:
    """GEMINI_API_KEY bir nechta kalit bo'lishi mumkin: vergul yoki bo'sh joy bilan ajratiladi."""
    return list(dict.fromkeys(k for k in re.split(r"[,\s]+", settings.GEMINI_API_KEY or "") if k))      # takrori hisoblanmaydi


def hide_keys(message: object) -> str:
    """Google xatosida kalitning o'zi yozilgan bo'lishi mumkin ("Consumer 'api_key:...' has been suspended"): u jurnalga chiqmaydi."""
    out = str(message)
    for n, key in enumerate(gemini_keys(), 1):
        out = out.replace(key, f"{n}-kalit")
    return re.sub(r"\bAIza[\w-]{8,}|(?<=api_key:)(?!\d+-kalit)[\w.-]{8,}", "kalit", out)


def limit_reset(now: float | None = None) -> float:
    """Google kunlik limitni Kaliforniya vaqti bilan yarim tunda yangilaydi (Toshkentda 12:00 yoki 13:00)."""
    here = datetime.fromtimestamp(now or time.time(), ZoneInfo("America/Los_Angeles"))
    return (here + timedelta(days=1)).replace(hour=0, minute=1, second=0, microsecond=0).timestamp()


def _limit_until(payload: object) -> float:
    if "PerDay" in str(payload):
        return limit_reset()
    m = re.search(r"retryDelay['\"]?:\s*['\"](\d+(?:\.\d+)?)s", str(payload))
    return time.time() + (min(float(m[1]), 60) + 0.5 if m else 20)


def _reason(payload: object) -> str:
    """Google javobidagi xato matni."""
    err = payload.get("error") if isinstance(payload, dict) else None
    return str(err.get("message") or "") if isinstance(err, dict) else str(payload)


def _model_of(url: str) -> str:
    m = re.search(r"/models/([^:/]+):", url)
    return m[1] if m else url


def _accepted(only: str = "") -> list[str]:
    """Google rad etmagan (401/403 qaytarmagan) kalitlar. only - faqat shu kalit."""
    now = time.time()
    return [k for k in ([only] if only else gemini_keys()) if _rest.get(("*", k), 0) <= now]


def limited_until(model: str, only: str = "") -> float:
    """Hamma yaroqli kalit (only berilsa, faqat o'sha) shu model uchun band bo'lsa - qachongacha; bo'sh kalit bo'lsa 0."""
    now = time.time()
    waits = [_rest.get((model, k), 0) for k in _accepted(only)]
    return min(waits) if waits and all(w > now for w in waits) else 0


async def gemini_post(url: str, body: dict, wait: float = 60, each: float = 90, only: str = "") -> tuple[int, object]:
    """So'rov yuboradi. Limiti tugagan (429) yoki rad etilgan (401/403) kalit o'z vaqtigacha chetda turadi,
    vaqtinchalik xatoda (5xx, tarmoq) qisqa kutib qayta urinadi. wait - daqiqalik limitni kutish chegarasi,
    each - bitta javobni kutish chegarasi: Google band paytda so'rov javobsiz osilib qolishi mumkin.
    only - faqat shu kalit bilan (yaratilgan diktor ovozi boshqa kalitda ishlamaydi)."""
    keys = [only] if only else gemini_keys()
    if not keys:
        raise TTSError("Google kaliti sozlanmagan", "no_key")
    sess, model = await http(), _model_of(url)
    limited, refused = {"error": {"message": "limit"}}, {"error": {"message": "kalit rad etilgan"}}
    trouble, give_up = 0, time.monotonic() + wait
    while True:
        now = time.time()
        order = [keys[(_key_index.get(model, 0) + i) % len(keys)] for i in range(len(keys))]
        accepted = _accepted(only)
        if not accepted:
            return 403, refused
        free = [k for k in order if k in accepted and _rest.get((model, k), 0) <= now]
        if not free:                                    # yaroqlilari limitda: rad etilgan kalit kutishga xalaqit bermaydi
            pause = max(0.0, limited_until(model, only) - now)
            if time.monotonic() + pause > give_up:
                return 429, limited
            await asyncio.sleep(pause + 0.1)
            continue
        key = free[0]
        if not only:
            _key_index[model] = (keys.index(key) + 1) % len(keys)
        try:
            async with sess.post(url, json=body, headers={"x-goog-api-key": key, "Content-Type": "application/json"},
                                 timeout=aiohttp.ClientTimeout(total=each, connect=15)) as r:
                status = r.status
                payload = await r.json(content_type=None)
        except asyncio.TimeoutError:
            status, payload = 504, {"error": {"message": f"{each:.0f} soniyada javob kelmadi"}}
        except (aiohttp.ClientError, ValueError) as e:
            status, payload = 503, {"error": {"message": f"tarmoq xatosi: {type(e).__name__}", "network": True}}
        if only and status == 403 and "voice" in _reason(payload).lower():
            return status, payload                      # shu ovozga tegishli xato: kalitning o'zi ishlayveradi
        if status in (401, 403) or (status == 400 and "API key" in str(payload)):
            if _rest.get(("*", key), 0) <= now:
                log.warning("Google %d-kalitni rad etdi (%s)", gemini_keys().index(key) + 1 if key in gemini_keys() else 0, status)
            _rest[("*", key)], refused = time.time() + 6 * 3600, payload
        elif status == 429:
            _rest[(model, key)], limited = _limit_until(payload), payload
        elif status >= 500:
            trouble += 2 if status == 504 else 1
            if trouble >= 4:
                return status, payload
            await asyncio.sleep(min(1.5 * 2 ** (trouble - 1), max(0.0, give_up - time.monotonic())))
        else:
            return status, payload


# ====================================================================== yaratilgan diktorlarni topish
_made: dict[str, tuple[str, str]] = {}               # diktor -> (kaliti, Google'dagi id si)
_made_for: list[str] = []                            # shu kalitlar bilan topilgan
_made_next = 0.0                                     # ro'yxat keyin qachon so'raladi
_made_task: asyncio.Task | None = None


def _made_file():
    return settings.DATA_DIR / "diktorlar.json"


def _mark(key: str) -> str:
    """Kalitning belgisi: faylda kalitning o'zi turmaydi."""
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def _recall() -> dict[str, tuple[str, str]]:
    """O'tgan safar topilganlari: server qayta yoqilgan payt Google javob bermasa ham diktorlar ro'yxatdan yo'qolmaydi."""
    try:
        keys = {_mark(k): k for k in gemini_keys()}
        rows = json.loads(_made_file().read_text(encoding="utf-8"))
        return {name: (keys[mark], vid) for name, (mark, vid) in rows.items() if name in MADE and mark in keys}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


async def _made_by(key: str) -> dict[str, tuple[str, str]]:
    """Shu kalit bilan yaratilgan diktorlar: Google egasining ovozlarini ro'yxat boshida beradi."""
    if not _accepted(key):                                         # Google bu kalitni rad etgan: ovozi ham o'qimaydi
        return {}
    sess = await http()
    async with sess.get(VOICES_API, headers={"x-goog-api-key": key}, timeout=aiohttp.ClientTimeout(total=15, connect=8)) as r:
        if r.status in (401, 403) or r.status == 400 and "API key" in str(await r.json(content_type=None)):      # kalitning o'zi yaroqsiz
            return {}
        if r.status != 200:
            raise ValueError(f"javob {r.status}")
        rows = (await r.json(content_type=None)).get("voices") or []
    return {v["display_name"]: (key, v["id"]) for v in rows if v.get("type") == "prompted" and v.get("display_name") in MADE
            and re.fullmatch(r"voice_\w{4,40}", v.get("id") or "")}


async def _search_made(keys: list[str]) -> None:
    global _made, _made_next
    found = await asyncio.gather(*map(_made_by, keys), return_exceptions=True)
    new: dict[str, tuple[str, str]] = {}
    for key, got in zip(keys, found):
        if isinstance(got, BaseException):                         # javob kelmadi: oldin topilgani joyida qoladi
            log.info("diktorlar ro'yxati kelmadi: %s", type(got).__name__)
            got = {n: where for n, where in _made.items() if where[0] == key}
        for name, where in got.items():
            new.setdefault(name, where)
    missed = any(isinstance(g, BaseException) for g in found)
    _made, _made_next = new, time.time() + (300 if missed else 6 * 3600)
    try:
        if new != _recall():
            _made_file().write_text(json.dumps({n: [_mark(k), vid] for n, (k, vid) in new.items()}), encoding="utf-8")
    except OSError:
        log.info("diktorlar ro'yxati diskka yozilmadi")


async def find_made() -> dict[str, tuple[str, str]]:
    """Hozir ishlaydigan diktorlar. Ro'yxat fonda yangilanadi; faqat hali hech narsa ma'lum bo'lmasa, Google'ning javobi bir oz kutiladi."""
    global _made, _made_for, _made_next, _made_task
    keys = gemini_keys()
    if keys != _made_for:                                          # server endi yoqildi yoki egasi kalitlarni almashtirdi
        _made_for, _made_next = keys, 0.0
        _made = _recall()
        if _made_task:
            _made_task.cancel()
        _made_task = None
    if keys and time.time() >= _made_next and (_made_task is None or _made_task.done()):
        _made_task = asyncio.create_task(_search_made(keys))
    if keys and not _made and not _made_next and _made_task:
        await asyncio.wait({_made_task}, timeout=4)
    return _made


def own_key(voice: str) -> str:
    """Yaratilgan diktor ovozining kaliti; boshqa ovozlar uchun bo'sh (ular istalgan kalit bilan o'qiydi)."""
    if voice not in MADE:
        return ""
    if voice not in _made:
        raise TTSError(f"«{MADE[voice][0]}» ovozi hozir ishlamayapti. Boshqa ovozni tanlang.", "voice")
    return _made[voice][0]


def day_over(voice: str = "") -> float:
    """Kunlik limit asosiy modelda ham, zaxirasida ham tugagan bo'lsa - qachon ochiladi, aks holda 0. Limit ovozniki emas, kalitniki:
    diktor faqat o'z kaliti bilan o'qiydi, shuning uchun boshqa kalitlar bo'sh bo'lsa ham u to'xtashi mumkin."""
    only = _made.get(voice, ("",))[0]
    waits = [limited_until(m, only) for m in (settings.GEMINI_TTS_MODEL, settings.GEMINI_TTS_FALLBACK) if m]
    return min(waits) if waits and all(w > time.time() + 300 for w in waits) else 0


def limit_over(until: float, voice: str = "") -> str:
    """Kunlik limit tugagani haqidagi xabar. Faqat diktorning kaliti tugagan bo'lsa, istalgan kalit bilan o'qiydigan ovozlar aytiladi."""
    if voice in MADE and not day_over():
        return (f"«{MADE[voice][0]}» ovozining bugungi limiti tugadi. Yangi limit soat {clock(until)} da ochiladi. "
                "Hozircha boshqa ovozni tanlang.")
    return f"Bugungi limit tugadi. Yangi limit soat {clock(until)} da ochiladi."


def clock(ts: float) -> str:
    return datetime.fromtimestamp(ts, ZoneInfo(settings.TIMEZONE)).strftime("%H:%M")


def _explain(status: int, payload: object, model: str, voice: str = "") -> TTSError:
    """Texnik xatoni foydalanuvchi tushunadigan gapga aylantiradi (tafsiloti jurnalda qoladi)."""
    global _made_next
    err, detail = payload.get("error") if isinstance(payload, dict) else None, _reason(payload)
    about_voice = "voice" in detail.lower()
    log.error("Gemini TTS xatosi (%s, %s): %s", model, status, hide_keys(detail)[:300])
    if status == 429:
        until = limited_until(model, _made.get(voice, ("",))[0]) or time.time() + 30
        if until - time.time() > 600:
            return TTSError(limit_over(until, voice), "limit_day", until)
        if until - time.time() > 90:                               # kunlik limit yangilanishiga oz qoldi
            left = round((until - time.time()) / 60 + 0.5)
            return TTSError(f"Google limiti tugadi. {left} daqiqadan keyin qayta bosing.", "limit_minute", until)
        return TTSError("Google hozir band. Yarim daqiqadan keyin qayta bosing.", "limit_minute", until)
    if status == 404 and not about_voice and "model" in detail.lower():       # modelning o'zi yo'q: ovoz aybdor emas, zaxira model sinab ko'riladi
        return TTSError("Google bu ovoz modelini hozir bermayapti. Birozdan keyin qayta bosing.", "busy")
    if voice in MADE and (status in (401, 403, 404) or status == 400 and about_voice):      # ovoz o'chirilgan, muddati tugagan yoki kaliti yaroqsiz
        _made.pop(voice, None)
        _made_next = 1.0                                           # ro'yxat navbatdagi so'rovda yangilanadi
        return TTSError(f"«{MADE[voice][0]}» ovozi hozir ishlamayapti. Boshqa ovozni tanlang.", "voice")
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


def _mood(voice: str) -> str:
    return CHARACTERS[voice].mood if voice in CHARACTERS else ""


def _style(emotion: str | None, voice: str = "") -> str:
    """Google uchun ko'rsatma: faqat ohang. Oddiy ohangda va personajning yoshi uchun berilmaydi (Character), talaffuz uchun ham
    ("diktordek o'qi", "toshkentchasiga gapir") berilmaydi - sinovda pauza ko'paydi, so'zlar noaniqroq chiqdi."""
    emotion = emotion or _mood(voice)
    return "" if emotion in PLAIN_READ else EMOTIONS.get(emotion or "", {}).get("style", "")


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
        if own_key(v):
            return {"voice": _made[v][1]}
        name = CHARACTERS[v].base if v in CHARACTERS else v if v in PLAIN else "Kore"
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


async def request_audio(body: dict, wait: float = 90, fast: bool = False, voice: str = "") -> tuple[np.ndarray, str]:
    """(audio int16 24 kHz, model). Asosiy modelning kunlik limiti tugasa, zaxira model ishlatiladi.
    voice - yaratilgan diktor ovozi: faqat o'z kaliti bilan so'raladi."""
    only = own_key(voice)
    models = [m for m in (settings.GEMINI_TTS_MODEL, settings.GEMINI_TTS_FALLBACK) if m]
    if fast:
        models.reverse()
    # 2 061 belgi 34-37 soniyada, qisqa gap 3-10 soniyada tayyor bo'ladi: undan ancha oshsa, javob kelmaydi
    each = (10 if fast else 25) + 0.045 * sum(len(p.get("text", "")) for c in body.get("contents", []) for p in c["parts"])
    error: TTSError | None = None
    for n, model in enumerate(models):
        last = n == len(models) - 1
        for attempt in range(3):
            until = limited_until(model, only)
            if until - time.time() > wait and not last:           # bugunga tugagan: behuda so'ramaymiz
                error = _explain(429, {}, model, voice)
                break
            status, payload = await gemini_post(API.format(model=model), body, wait, each, only)
            if status >= 400:
                error = _explain(status, payload, model, voice)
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
        if error and error.code in ("no_key", "refused", "network", "voice"):
            break
    raise error or TTSError("Google audio qaytarmadi. Qayta bosing.", "busy")


# ====================================================================== dvigatel
LICENSE = "Google Gemini API shartlari"


MIDDLE = {"ayol": WOMEN, "erkak": MEN}


def _plain_voice(name: str, sex: str, note: str, tags: str) -> Voice:
    diktor = name in ANNOUNCERS
    age = _AGES.get(name, "")
    group = f"{sex.capitalize()} diktorlar" if diktor else YOUNG if age == "yosh" else MIDDLE[sex]
    return Voice(name, name, sex, note, tone=_tone(name, sex), group=group, section="diktor" if diktor else "", tags=tags.split(),
                 license=LICENSE, age=age or ("" if diktor else "orta"), hidden=name in HIDDEN)


def _made_voice(name: str) -> Voice:
    title, sex, note, tags, age, tone = MADE[name]
    section = "" if name in TALKERS else "diktor"
    group = f"{sex.capitalize()} diktorlar" if section else OLD if name in ELDERLY else MIDDLE[sex] if age == "katta" else YOUNG
    return Voice(name, title, sex, note, tone=tone, group=group, section=section, hidden=name in HIDDEN, tags=tags.split(), license=LICENSE, age=age,
                 model="Gemini TTS, tavsifdan yaratilgan", own_limit=True)


class GeminiEngine(TTSEngine):
    name = "gemini"
    label = "Google Gemini"
    model_name = "Gemini TTS"
    license_url = "https://ai.google.dev/gemini-api/terms"
    emotion_support = "full"
    needs_key = "GEMINI_API_KEY"
    description = "Har xil yoshdagi ovozlar, diktorlar va dublaj personajlari: pichirlash, baqirish, kulish, yig\u02bblash haqiqiy ijroda."

    def available(self) -> bool:
        return bool(gemini_keys())

    def info(self) -> dict:
        return super().info() | {"announcers": len(ANNOUNCERS) + sum(c.startswith("@d_") for c in CHARACTERS.keys() - HIDDEN) + len(_made.keys() - TALKERS - HIDDEN),
                                 "voices": len((PLAIN | {c for c in CHARACTERS if not c.startswith("@d_")} | (_made.keys() & TALKERS)) - HIDDEN - ANNOUNCERS)}

    async def warm(self) -> None:
        await find_made()

    async def close(self) -> None:
        if _made_task:
            _made_task.cancel()

    def owns(self, voice: str) -> bool:
        return voice in PLAIN or voice in CHARACTERS or voice in MADE

    def ready(self, model: str | None, voice: str = "") -> None:
        super().ready(model, voice)
        own_key(voice)

    async def voices(self) -> list[Voice]:
        out = [_plain_voice(*v) for v in VOICES]
        # Personaj - Google ovoziga berilgan rol (uslub va ton), alohida odam ovozi emas
        out += [Voice(cid, c.name, c.sex, c.note, group=c.group, tags=c.tags.split(), real=not (c.pitch or c.timbre or c.quaver),
                      license=LICENSE, age=c.age, hidden=cid in HIDDEN,
                      section="diktor" if cid.startswith("@d_") else "") for cid, c in CHARACTERS.items()]
        made = await find_made()
        out += [_made_voice(n) for n in MADE if n in made]
        return sorted(out, key=lambda v: (v.hidden, bool(v.section), GROUPS.index(v.group) + 2 if v.group in GROUPS else int(v.gender == "erkak"),
                                          not v.own_limit and bool(v.section)))

    def missing(self) -> list[Voice]:
        return [replace(_made_voice(n), here=False) for n in MADE if n not in _made]

    def presets(self) -> list[dict]:
        return preset_list(False)

    def sounds(self, sample=None) -> list[dict]:
        return [{"key": k, "label": v["label"], "write": v.get("write", k), "preview": sample(f"tovush-{k}") if sample else None}
                for k, v in EVENTS.items()]

    async def default_voice(self) -> str:
        return "Kore"

    async def phone_voice(self, voice: str) -> str:
        """Diktor hozir o'qiy olmasa (topilmadi yoki kalitining kunlik limiti tugagan), mijoz jimlik eshitmasin: odatdagi ovoz gapiradi."""
        if voice not in MADE:
            return voice
        await find_made()                                          # qo'ng'iroqda ro'yxat ochilmaydi: diktor shu yerda qidiriladi
        return voice if voice in _made and not day_over(voice) else await self.default_voice()

    # ------------------------------------------------------------------ studiya
    async def speak(self, units: list[Unit], on_done=None, check: bool = True) -> list[Clip]:
        units = [replace(u, text=PHONE_PLUS.sub("", u.text)) for u in units]         # "plyus"ni Google ham buzadi ("ply yuz")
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

    @staticmethod
    def _bound(voice: str) -> dict:
        return {"voice": voice} if voice in MADE else {}

    async def _take(self, ids: list[int], units: list[Unit], check: bool) -> list[Clip]:
        run = [units[i] for i in ids]
        pcm, model = await request_audio(build_body(run, ids), **self._bound(run[0].voice))
        x = to_float(pcm)
        texts = [u.text for u in run]
        moods = {u.emotion for u in run}
        flags = {"quiet_style": moods <= {"pichirlab", "sokin", "charchab", "gamgin", "nafas"} and None not in moods,
                 "loud_style": bool(moods & {"baqirib", "reklama", "hayajon", "jahl"}), "talaffuz": run[0].talaffuz}
        if check:
            report, words = await listen.inspect(x, RATE, texts, **flags)
        else:
            report, words = listen.Report(), None
        slow = [PACE.get(u.emotion or _mood(u.voice), 1.0) for u in run]
        spans, trust = cut(x, RATE, texts, slow, listen.locate(texts, words, run[0].talaffuz) if words else None)
        hard = [n for n in range(len(run) - 1) if run[n].pause is not None or ids[n + 1] != ids[n] + 1]
        lost = hard if spans is None else [n for n in hard if trust[n] < 0.35]
        if lost:
            log.info("chegara topilmadi, %d bo'lak alohida o'qitiladi", len(lost) + 1)
            pieces = [ids[a:b] for a, b in zip([0] + [n + 1 for n in lost], [n + 1 for n in lost] + [len(ids)])]
            return [c for part in [await self._take(p, units, check) for p in pieces] for c in part]
        x = await _play(x, run[0].voice)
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
        if voice in MADE:                                          # qo'ng'iroqda ro'yxat ochilmaydi: diktor shu yerda qidiriladi
            await find_made()
        units = [replace(u, text=PHONE_PLUS.sub("", u.text)) for u in units]
        body = build_body(units, list(range(len(units))))
        letters = len(listen.letters(" ".join(u.text for u in units)))
        for _ in range(2):
            pcm, _model = await request_audio(body, wait=20, fast=True, **self._bound(voice))
            if letters / 32 <= len(pcm) / RATE <= letters / 4 + 8:  # uzilgan yoki takrorlangan bo'lsa qayta so'raymiz
                break
        if voice in CHARACTERS:
            pcm = to_int16(await _play(to_float(pcm), voice))
            if CHARACTERS[voice].pace != 1:
                pcm = await resample(pcm, RATE, RATE, CHARACTERS[voice].pace)
        return [AudioChunk(pcm.astype(np.int16).tobytes(), f"pcm_s16le_{RATE}", None)]


async def _play(x: np.ndarray, voice: str) -> np.ndarray:
    """Personajning yoshi va qiyofasi: ton, tembr va titroq. Oddiy ovozga tegilmaydi, davomiylik o'zgarmaydi."""
    ch = CHARACTERS.get(voice)
    if ch is None:
        return x
    up, size = ch.pitch, ch.timbre
    if up >= 4:                                                    # quvnoq ohangda Google o'zi ham ko'taradi: ustiga qo'shilaversa, so'z chiyillab ketadi
        tone = await asyncio.to_thread(listen.pitch, x[:20 * RATE], RATE)
        now = float(np.median(tone[tone > 0])) if (tone > 0).any() else 0.0
        up = float(np.clip(12 * np.log2(SHRILL / now), 1.0, up)) if now else up
        size *= up / ch.pitch
    return await asyncio.to_thread(quaver, await shape(x, RATE, up, size), RATE, ch.quaver)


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


def _paused(text: str) -> bool:
    """Son, telefon raqami, kulgi yoki uch nuqta: bu yerda sekinlik o'rinli, yozib olishga yoki kulishga ulgurilsin."""
    return bool(re.search(r"\d|[<\[]|\.{3}|\u2026", text)) or listen.counting(text) > 0


async def _tempo(clips: list[Clip], run: list[Unit]) -> list[Clip]:
    """"Tez" haqiqatan tez, "sekin" haqiqatan sekin chiqsin (TEMPO), cho'zilgani diktor sur'atiga kelsin (DRAG): ohangni buzmay tezlatadi."""
    out = list(clips)
    for n, (clip, unit) in enumerate(zip(clips, run)):
        low, high = TEMPO.get(unit.emotion or "", (0.0, 0.0))
        most = 1.4
        pace = CHARACTERS[unit.voice].pace if unit.voice in CHARACTERS else 1.0
        if not high and not _paused(unit.text):
            high, most = DRAG.get(unit.emotion or _mood(unit.voice), 0.0), HASTE
        if not high and pace == 1 or clip.joined or clip.speech < 0.3:
            continue
        more = next((k for k in range(n + 1, len(clips)) if not clips[k].joined), len(clips))
        if any(u.emotion != unit.emotion for u in run[n:more]):    # boshqa ohang bilan qo'shilib ketgan
            continue
        ratio = clip.speech / (0.118 * sum(weight(u.text) for u in run[n:more]))
        speed = (min(max(ratio / min(max(ratio, low), high), 0.75), most) if high else 1.0) * pace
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
