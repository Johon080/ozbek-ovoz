"""Diktor ovozlarini o'z Google kalitingizda yaratish: python -m app.tts.diktor_yarat

Google ovozni yozma tavsifdan yasaydi (voice design, bepul kalitda ham ishlaydi): hech kimning yozuvi ishlatilmaydi, hech kim klonlanmaydi.
Bunday ovoz faqat o'zini yaratgan kalit bilan o'qiydi. .env dagi kalitlar almashsa yoki ovozning muddati (taxminan bir yil) tugasa,
shu buyruq yetishmayotganlarini qayta yaratadi. Boshqa sozlash kerak emas: sayt ularni kalitlardan o'zi topadi (gemini.find_made)."""
from __future__ import annotations

import asyncio
import logging

import aiohttp

from . import gemini
from .base import close_http, http
from .gemini import MADE, VOICES_API, _made_by, _reason, gemini_keys, hide_keys

log = logging.getLogger(__name__)
_TV = ("born and raised in Tashkent. Native Uzbek speaker with exemplary standard literary Uzbek pronunciation "
       "as heard on national television in Tashkent. ")
_ANNOUNCER = "born and raised in Tashkent. Native Uzbek speaker with pure standard Tashkent pronunciation, "
_FLUENT = ", fluent, natural, conversational delivery with lively intonation."
# Keksa ovozning o'zi so'raladi, titratish yoki bo'g'iq gapirish emas: effektli keksalar haqiqiyga o'xshamagan
_ELDER = ("born and raised in Tashkent. Native Uzbek speaker with clear classic Tashkent pronunciation. The voice itself is naturally aged, "
          "as of a real healthy person of that age: ")
_ELDER_FLUENT = " Speaks fluently in whole connected phrases with every word distinct; no trembling, no croaking, no acting, not a cartoon."
_STREET = "Native Uzbek speaker who talks the way people really talk in Tashkent: "
# Google'dagi nomi -> tavsif. Aniq bir odam nomi yozilmaydi: ovoz kimgadir taqlid emas.
ABOUT = {
    "yangilik-erkak": f"The anchor of the main evening news on Uzbek national television, a man of 42, {_TV}Clear resonant baritone, "
                      "authoritative and trustworthy, fluent connected phrases, crisp articulation of every word.",
    "yangilik-ayol": f"The anchor of the main evening news on Uzbek national television, a woman of 36, {_TV}Clear elegant voice, "
                     "confident and poised, fluent connected phrases, crisp articulation of every word.",
    "tosh-diktor-ayol": f"A professional Uzbek radio and TV announcer, a woman in her early 30s, {_ANNOUNCER}warm bright voice{_FLUENT}",
    "tosh-diktor-erkak": f"A professional Uzbek radio and TV announcer, a man in his mid 30s, {_ANNOUNCER}rich confident baritone{_FLUENT}",
    "reklama-ayol": f"The voice of the best Uzbek TV commercials for family stores and banks, a woman of 32, {_TV}Warm, bright, friendly and "
                    "elegant voice, perfect diction, smooth and fluent.",
    "reklama-erkak": f"The voice of the best Uzbek TV commercials, a man of 38, {_TV}Deep warm persuasive voice of a premium brand, "
                     "perfect diction, smooth and fluent.",
    "hujjatli-erkak": f"The narrator of Uzbek documentary films, a man of 52, {_TV}Low thoughtful velvety voice, calm and wise, "
                      "perfect diction, smooth and fluent.",
    "radio-qiz": f"The host of a popular Tashkent FM radio show, a woman of 26, {_TV}Light sparkling voice, smiling, perfect diction, "
                 "quick, natural and fluent.",
    "radio-yigit": f"The host of a popular Tashkent FM radio morning show, a man of 28, {_TV}Bright smiling energetic tenor voice, "
                   "perfect diction, quick, light and fluent.",
    "tosh-qiz": f"A cheerful young Uzbek woman of 22 from Tashkent, a popular video blogger. {_STREET}fast, light, playful, smiling, "
                "completely natural everyday speech.",
    "tosh-yigit": f"A charismatic young Uzbek man of 25 from Tashkent, a YouTube and TV show host. {_STREET}energetic, friendly, confident, "
                  "completely natural everyday speech.",
    "tosh-katta-ayol": "A beloved Uzbek theatre actress, a woman of 55, born and raised in Tashkent. Native Uzbek speaker, warm, mature, "
                       "slightly low voice, clear classic Tashkent pronunciation, motherly and expressive.",
    "tosh-katta-erkak": "A respected Uzbek film dubbing actor and documentary narrator, a man of 58, born and raised in Tashkent. Native Uzbek "
                        "speaker, deep, calm, velvety bass voice, clear classic Tashkent pronunciation, unhurried and warm.",
    "tosh-bobo": f"A wise Uzbek grandfather, a man of 74, {_ELDER}low, warm, slightly husky and a little dry, calm and kind, "
                 f"telling his grandchildren about his life.{_ELDER_FLUENT}",
    "tosh-bobo-2": f"A cheerful Uzbek grandfather, a man of 70, {_ELDER}medium-low, lightly weathered, good-humoured and lively, "
                   f"chatting with neighbours over tea.{_ELDER_FLUENT}",
    "tosh-buvi": f"A loving Uzbek grandmother, a woman of 73, {_ELDER}soft, warm, slightly thin and a little breathy, gentle and tender, "
                 f"talking to her grandchildren.{_ELDER_FLUENT}",
    "tosh-buvi-2": f"A lively Uzbek grandmother, a woman of 69, {_ELDER}medium, lightly husky, hearty and smiling, "
                   f"welcoming guests at home.{_ELDER_FLUENT}",
}


async def create(name: str, key: str) -> tuple[int, str]:
    """Bitta ovozni shu kalitda yaratadi: (holat kodi, ovoz id si yoki sabab)."""
    voice = {"type": "prompted", "model": "gemini-3.8-flash-tts", "display_name": name, "language_code": "uz-UZ",
             "gender": "female" if MADE[name][1] == "ayol" else "male", "prompted": {"input": ABOUT[name]}}
    sess = await http()
    async with sess.post(VOICES_API.partition("?")[0], json={"store": True, "voice": voice}, headers={"x-goog-api-key": key},
                         timeout=aiohttp.ClientTimeout(total=120, connect=15)) as r:
        got = await r.json(content_type=None)
        if r.status != 200:
            return r.status, hide_keys(_reason(got))[:200]
        if isinstance(got, dict) and got.get("id"):
            return 200, str(got["id"])
        raise ValueError("javobda ovoz yo'q")                       # yaratilgan-yaratilmagani noma'lum


async def create_missing(say=print) -> int:
    """Hech qaysi kalitda topilmagan diktorlarni yaratadi, kalitlarga teng taqsimlab. Qaytaradi: nechtasi hali ham yo'q."""
    keys = gemini_keys()
    if not keys:
        say("Google kaliti yo'q: .env ga GEMINI_API_KEY yozing.")
        return len(MADE)
    have: dict[str, set[str]] = {}
    for key, got in zip(keys, await asyncio.gather(*map(_made_by, keys), return_exceptions=True)):
        if isinstance(got, BaseException):
            say(f"{keys.index(key) + 1}-kalit javob bermadi, hozircha qoldirildi.")
        else:
            have[key] = set(got)
    left = [n for n in MADE if not any(n in names for names in have.values())]
    if len(have) < len(keys) and left:                              # javob bermagan kalitda bo'lishi mumkin: ikkinchi nusxa yaratilmaydi
        say("Hamma kalit javob bermaguncha yangi ovoz yaratilmaydi. Birozdan keyin qayta urining.")
        return len(left)
    before, closed = len(left), set()
    for name in list(left):
        for key in sorted((k for k in have if k not in closed), key=lambda k: len(have[k])):
            try:
                status, got = await create(name, key)
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):       # yaratilgan-yaratilmagani noma'lum: boshqa kalitda takrorlanmaydi
                say(f"{MADE[name][0]}: Google javob bermadi, buyruqni keyinroq qayta ishga tushiring.")
                break
            if status == 200:
                have[key].add(name)
                left.remove(name)
                say(f"{MADE[name][0]}: tayyor")
                break
            say(f"{MADE[name][0]}: {keys.index(key) + 1}-kalitda bo'lmadi ({status}) {got}")
            if status in (401, 403):                                # bu kalit ovoz yarata olmaydi
                closed.add(key)
    say(f"Jami {len(MADE) - len(left)} ta diktor ovozi bor" + (f", {len(left)} tasi yaratilmadi." if left else "."))
    if len(left) < before:                                          # sayt ro'yxatni olti soatda bir yangilaydi
        say("Sayt ochiq bo'lsa, uni qayta yoqing: yangi ovozlar shunda ko'rinadi.")
    return len(left)


async def top_up() -> None:
    """Server yoqilganda: shunday ovozlari bor saytda yangi qo'shilganlari fonda yaratiladi. Hech qaysi kalitda yaratilgan ovoz
    bo'lmasa, egasi bu imkoniyatdan foydalanmagan: uning Google hisobida so'ramasdan hech narsa yaratilmaydi."""
    try:
        have = await gemini.find_made()
        if gemini._made_task:
            await asyncio.wait({gemini._made_task}, timeout=60)
            have = await gemini.find_made()
        if have and MADE.keys() - have.keys() and await create_missing(log.info) < len(MADE.keys() - have.keys()):
            gemini._made_next = 1.0                                 # ro'yxat navbatdagi so'rovda yangilanadi
    except Exception as e:                                          # sayt busiz ham ishlaydi
        log.warning("yangi ovozlar yaratilmadi: %s", type(e).__name__)


async def _main() -> int:
    try:
        return await create_missing()
    finally:
        await close_http()


if __name__ == "__main__":
    raise SystemExit(1 if asyncio.run(_main()) else 0)
