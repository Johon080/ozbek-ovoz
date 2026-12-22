#!/usr/bin/env python3
"""Ovozni haqiqatan eshitib tekshirish vositasi. Qo'llanma: ../SKILL.md

  tingla.py fayl ovoz.mp3 --matn "Assalomu alaykum!"     so'zlar, shovqin, xirillash, uzilish, jimlik, ohang tekisligi
  tingla.py taqqosla a.mp3 b.mp3 --savol gamgin           ikki yozuvdan qaysi biri g'amginroq
  tingla.py tovush ovoz.mp3 --nima kulgi                  shu yozuvda haqiqiy kulgi bormi
  tingla.py ohanglar [--ovoz Kore] [--lite]               saytning hamma ohangi oddiy o'qishdan ajraladimi
  tingla.py ovozlar [--lite] [--faqat Kore,@bola]         saytning hamma ovozi: so'zlar va nuqsonlar
  tingla.py sinov                                         vositaning o'zini ataylab buzilgan audioda sinaydi

Kalit: GEMINI_API_KEY muhitda yoki loyiha ildizidagi .env da. "ohanglar" va "ovozlar" kunlik ovoz limitini sarflaydi.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
if not os.environ.get("GEMINI_API_KEY") and (ROOT / ".env").is_file():
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if line.startswith("GEMINI_API_KEY="):
            os.environ["GEMINI_API_KEY"] = line.split("=", 1)[1].strip().strip("'\"")
os.environ.setdefault("ENABLED_ENGINES", "gemini")

import numpy as np  # noqa: E402

from app import listen  # noqa: E402
from app.audio import decode_to_pcm, encode_wav  # noqa: E402
from app.config import settings  # noqa: E402
from app.normalize import normalize  # noqa: E402
from app.tts import close_http, get_engine, render  # noqa: E402
from app.tts.gemini import gemini_post  # noqa: E402

RATE = 24000
JUDGE = "gemini-3.1-flash-lite"
URL = f"https://generativelanguage.googleapis.com/v1beta/models/{JUDGE}:generateContent"

# Juftlab beriladigan savollar. Haqiqiy aktyorlar yozuvida (hissiyot bilan va betaraf o'qilgan bir xil gap)
# 60 tadan 53 tasida to'g'ri javob bergan. "Qaysi biri tabiiyroq", "qaysi biri asl o'zbekcha" degan savollar bu yerda
# ATAYLAB YO'Q: sinovda ular ishonchsiz chiqdi (haqiqiy o'zbek so'zlovchisi 12 martadan 0 marta tanlandi).
ASK = {
    "reklama": "sounds more like an energetic advertisement announcer", "xursand": "sounds happier (smile in the voice)",
    "hayajon": "sounds more excited", "mehribon": "sounds warmer and more caring",
    "kulib": "laughs or chuckles while speaking", "hikoya": "sounds more like a storyteller telling a fairy tale",
    "jiddiy": "sounds more serious and formal", "sokin": "sounds calmer and more soothing", "pichirlab": "is whispered",
    "baqirib": "is shouted louder", "gamgin": "sounds sadder (grief, heavy heart)", "yiglab": "is crying or about to cry",
    "jahl": "sounds angrier", "qorqib": "sounds more frightened", "hayron": "sounds more surprised",
    "kinoya": "sounds more sarcastic and mocking", "charchab": "sounds more tired and exhausted",
    "keksa": "sounds like an older person", "yosh": "sounds younger",
}
# Tovush savollari: 20 ta haqiqiy tovushdan 20 tasi topilgan. Yolg'on "bor": kulgida 24 tadan 0, qolganlarida 14 tadan 3-5.
SOUND = {
    "kulgi": "an audible human laugh, giggle or chuckle", "xorsinib": "an audible human sigh or a long audible breath out",
    "entikish": "an audible human gasp (a sudden sharp breath in)", "yotal": "an audible human cough",
    "esnash": "an audible human yawn", "hiqillash": "audible human sobbing or crying",
    "tomoq": "the sound of a person clearing their throat", "nafas": "a clearly audible breath",
}
SOUND["yengilkulgi"] = SOUND["qiqirlash"] = SOUND["kulgi"]
# Har bir ohangga o'z gapi: ma'nosi ohangga mos, shunda model ham, odam ham adashmaydi
TONES = {
    "reklama": "Faqat shu hafta! Barcha mahsulotlarga katta chegirma!",
    "xursand": "Voy, qanday ajoyib yangilik! Juda xursandman!",
    "hayajon": "Tezroq kel, hozir boshlanadi! Ulgurishimiz kerak!",
    "mehribon": "Charchab qoldingmi, bolajonim? Kel, yonimga oʻtir.",
    "kulib": "Voy, buni koʻrib oʻzimni kulgidan tiyolmadim!",
    "hikoya": "Qadim zamonda, togʻlar ortida sehrli bir shahar boʻlgan ekan.",
    "jiddiy": "Hurmatli yurtdoshlar, eʼtiboringizga muhim xabarni yetkazamiz.",
    "sokin": "Koʻzingizni yuming. Chuqur nafas oling. Hammasi joyida.",
    "pichirlab": "Jim... Hech kimga aytma, bu faqat ikkimizning sirimiz.",
    "baqirib": "Hoy! Toʻxtanglar! Mashina kelyapti!",
    "gamgin": "U ketdi... Endi bu uy juda jim boʻlib qoldi.",
    "yiglab": "Nega bunday qildingiz? Men sizga ishongan edim...",
    "jahl": "Yetar! Necha marta aytish kerak senga?",
    "qorqib": "Eshityapsanmi? U yerda kimdir bor... Ketaylik bu yerdan.",
    "hayron": "Nima? Rostdanmi? Boʻlishi mumkin emas!",
    "kinoya": "Ha, albatta... Sen hech qachon kechikmaysan-ku.",
    "charchab": "Bugun juda charchadim... Oyogʻimda zoʻrgʻa turibman.",
    "tez": "Roʻyxatdan oʻting, kodni kiriting, sovgʻani oling! Hammasi bir daqiqada!",
    "sekin": "Diqqat bilan yozib oling: uchinchi qavat, toʻrtinchi xona.",
}
VOICE_TEXT = ("Assalomu alaykum! Yangi mavsum chegirmalari boshlandi. Barcha mahsulotlarga 30 foizgacha chegirma. "
              "Shoshiling, taklif faqat shu hafta oxirigacha amal qiladi.")


async def load(path: str) -> np.ndarray:
    return (await decode_to_pcm(Path(path).read_bytes(), RATE)).astype(np.float32) / 32768


def clip(x: np.ndarray) -> dict:
    return {"inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(
        encode_wav((np.clip(x, -1, 1) * 32767).astype(np.int16), RATE)).decode()}}


GATE = asyncio.Semaphore(8)                  # tinglovchi modelga bir vaqtda ko'pi bilan shuncha savol


async def judge(parts: list[dict], fields: dict) -> dict:
    body = {"contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json",
                                 "responseSchema": {"type": "OBJECT", "required": [k for k in fields if k != "second"],
                                                    "properties": fields}}}
    for _ in range(4):                                       # Google ba'zan 503 qaytaradi yoki jim qoladi
        async with GATE:
            status, data = await gemini_post(URL, body, 40, 15)
        if status == 200:
            break
    else:
        raise SystemExit(f"Tinglovchi model javob bermadi ({status}). Birozdan keyin qayta urining.")
    return json.loads(data["candidates"][0]["content"]["parts"][0]["text"])


async def compare(a: np.ndarray, b: np.ndarray, key: str) -> tuple[int, str]:
    """a yozuvi b dan ko'ra shu savolga mosmi: 2 - ikkala tartibda ham ha, 1 - bittasida, 0 - yo'q."""
    q = (f"Listen only to the tone of voice, loudness, pitch, speed and breath, not to the words. In which clip the speaker "
         f"{ASK.get(key, key)}? First describe how A sounds and how B sounds, then answer.")
    text = {"type": "STRING"}
    fields = {"a_sounds": text, "b_sounds": text, "answer": {"type": "STRING", "enum": ["A", "B"]}}
    first, second = await asyncio.gather(*(judge([{"text": "Clip A:"}, clip(x), {"text": "Clip B:"}, clip(y), {"text": q}], fields)
                                           for x, y in ((a, b), (b, a))))
    return (first["answer"] == "A") + (second["answer"] == "B"), first["a_sounds"]


async def has_sound(x: np.ndarray, key: str) -> tuple[bool, str]:
    q = (f"Listen to every sound in the clip, second by second, not only to the words. Is there {SOUND.get(key, key)} anywhere "
         "in this clip (also a short one, also inside or right before a word)? First list the non-speech sounds you hear, "
         "then answer.")
    got = await judge([clip(x), {"text": q}], {"sounds": {"type": "STRING"}, "answer": {"type": "BOOLEAN"},
                                               "second": {"type": "NUMBER"}})
    return got["answer"], got["sounds"]


def show(name: str, rep: listen.Report) -> bool:
    m = rep.measures
    match = "eshitilmadi" if rep.match is None else f"{rep.match:.0%}"
    print(f"{'YAXSHI' if rep.ok else 'NUQSON':7s}{name:22s} soʻzlar {match:5s} shovqin {m.get('noise', 0):6.1f} dB  "
          f"uzilish {m.get('cuts', 0)}  eng uzun jimlik {m.get('maxgap', 0):.1f} s  ohang oʻzgarishi {m.get('range', 0):4.1f} yarim ton")
    for line in rep.faults + rep.notes:
        print("        -", line)
    if rep.missing or rep.extra:
        print("        tushib qolgan:", rep.missing, " ortiqcha:", rep.extra)
    return rep.ok


async def cmd_file(a) -> bool:
    x = await load(a.audio)
    rep, words = await listen.inspect(x, RATE, [normalize(a.matn)] if a.matn else [])
    ok = show(Path(a.audio).name, rep)
    print("Eshitilgani:", " ".join(w.text for w in words) or "(soʻz eshitilmadi)")
    return ok


async def cmd_compare(a) -> bool:
    n, how = await compare(await load(a.a), await load(a.b), a.savol)
    print({2: f"{a.a}: ikkala tinglashda ham shu tanlandi", 1: "Farqi aniq emas: tartib almashsa javob ham almashdi",
           0: f"{a.b}: ikkala tinglashda ham shu tanlandi"}[n], "\nBirinchisi qanday eshitiladi:", how)
    return n == 2


async def cmd_sound(a) -> bool:
    ok, what = await has_sound(await load(a.audio), a.nima)
    print("BOR" if ok else "YOʻQ", "|", what)
    return ok


def lite(a) -> None:
    if a.lite:
        settings.GEMINI_TTS_MODEL, settings.GEMINI_TTS_FALLBACK = "gemini-3.8-flash-lite-tts", ""


async def cmd_tones(a) -> bool:
    lite(a)
    toned, plain = await asyncio.gather(
        render("\n".join(f"[{k}] {t}" for k, t in TONES.items()), "gemini", a.ovoz),
        render("\n".join(TONES.values()), "gemini", a.ovoz))
    keys = list(TONES)

    async def one(i: int) -> tuple[bool, str]:
        x, y, key = toned.clips[i].pcm, plain.clips[i].pcm, keys[i]
        if key in ("tez", "sekin"):
            k = len(x) / len(y)
            return (k < 0.92) if key == "tez" else (k > 1.08), f"oddiysidan {k:.2f} barobar uzun"
        n, how = await compare(x, y, key)
        return n == 2, ("" if n == 2 else "farqi aniq emas: " if n else "farq eshitilmadi: ") + how
    found = await asyncio.gather(*(one(i) for i in range(len(keys))))
    for key, (ok, how) in zip(keys, found):
        print(f"{'ESHITILADI' if ok else 'YOʻQ':11s}{key:10s} {how}")
    good = sum(ok for ok, _ in found)
    print(f"{good} / {len(keys)} ohang oddiy oʻqishdan aniq ajraladi")
    return good >= len(keys) - 2


async def cmd_voices(a) -> bool:
    lite(a)
    ids = a.faqat.split(",") if a.faqat else [v.id for v in await get_engine("gemini").voices()]
    gate, bad = asyncio.Semaphore(6), []

    async def one(voice: str) -> None:
        async with gate:
            r = await render(VOICE_TEXT, "gemini", voice)
            x = (await decode_to_pcm(r.audio, RATE)).astype(np.float32) / 32768        # aynan foydalanuvchi oladigan fayl
            rep, _ = await listen.inspect(x, RATE, [u.text for u in r.plan.units])
            if not show(voice, rep):
                bad.append(voice)
    await asyncio.gather(*(one(v) for v in ids))
    print(f"{len(ids) - len(bad)} / {len(ids)} ovoz nuqsonsiz", bad or "")
    return not bad


async def cmd_selftest(a) -> bool:
    """Toza ovozni ataylab buzadi: vosita buzilganini sezsin, tozasiga esa tegmasin."""
    texts = ["Bir bor ekan, bir yoʻq ekan, qadim zamonda bir dehqon yashagan ekan.",
             "Uning uchta oʻgʻli boʻlib, hammasi juda mehnatkash ekan."]
    if a.audio:
        x = await load(a.audio)
        texts = [normalize(a.matn)]
    else:
        settings.GEMINI_TTS_MODEL, settings.GEMINI_TTS_FALLBACK = "gemini-3.8-flash-lite-tts", ""
        x = (await render("\n".join(texts), "gemini", "Kore")).track.pcm
    rng, n, level = np.random.default_rng(1), len(x), float(np.abs(x).max())
    holes = x.copy()
    for at in rng.integers(RATE // 2, n - RATE // 2, 26):
        holes[at:at + int(0.03 * RATE)] = 0
    cases = {
        "toza": x,
        "shovqin": x + rng.normal(0, 0.03, n).astype(np.float32),
        "xirillash": np.clip(x * 9, -level, level),
        "uzilishlar": holes,
        "gap kesilgan": x[:int(n * 0.72)],
        "uzun jimlik": np.concatenate([x[:n // 2], np.zeros(int(4.5 * RATE), np.float32), x[n // 2:]]),
        "jim fayl": x * 0.0005,
    }
    good = 0
    for name, y in cases.items():
        rep, _ = await listen.inspect(y.astype(np.float32), RATE, texts)
        right = rep.ok == (name == "toza")
        good += right
        print("TOʻGʻRI " if right else "XATO    ", end="")
        show(name, rep)
    print(f"{good} / {len(cases)} holat toʻgʻri baholandi")
    return good == len(cases)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("fayl"); s.add_argument("audio"); s.add_argument("--matn", default=""); s.set_defaults(run=cmd_file)
    s = sub.add_parser("taqqosla"); s.add_argument("a"); s.add_argument("b"); s.add_argument("--savol", required=True, help=", ".join(ASK))
    s.set_defaults(run=cmd_compare)
    s = sub.add_parser("tovush"); s.add_argument("audio"); s.add_argument("--nima", required=True, help=", ".join(SOUND))
    s.set_defaults(run=cmd_sound)
    s = sub.add_parser("ohanglar"); s.add_argument("--ovoz", default="Kore"); s.add_argument("--lite", action="store_true")
    s.set_defaults(run=cmd_tones)
    s = sub.add_parser("ovozlar"); s.add_argument("--faqat", default=""); s.add_argument("--lite", action="store_true")
    s.set_defaults(run=cmd_voices)
    s = sub.add_parser("sinov"); s.add_argument("--audio", default=""); s.add_argument("--matn", default=""); s.set_defaults(run=cmd_selftest)
    a = p.parse_args()

    async def go() -> bool:
        try:
            return await a.run(a)
        finally:
            await close_http()
    sys.exit(0 if asyncio.run(go()) else 1)


if __name__ == "__main__":
    main()
