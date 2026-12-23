"""O'zbek Ovoz: boshqa agentlar, botlar va skriptlar uchun ovozlashtirish vositasi.

Faqat standart kutubxona ishlatiladi, shuning uchun istalgan Python 3.9+ da ishlaydi.

Sozlash (muhit o'zgaruvchilari):
    OVOZ_URL      server manzili, standart http://localhost:8000
    OVOZ_API_KEY  serverdagi API_KEY qiymati (server himoyalangan bo'lsa)

1) Python'dan:
    from agent_tool import synthesize
    result = synthesize("[xursand] Assalomu alaykum!", voice="Kore", out="salom.mp3")
    print(result["mp3_path"], result["srt_path"], result["duration"])

2) LLM agentiga vosita sifatida:
    TOOL_SCHEMA ni agentning vositalar ro'yxatiga qo'shing va chaqiruv kelganda
    handle_tool_call(tool_input) natijasini tool_result sifatida qaytaring.

3) Buyruq qatoridan:
    python agent_tool.py "[reklama] Faqat bugun 30 foiz chegirma!" --engine gemini --out reklama.mp3

4) Boshqa tillardan to'g'ridan-to'g'ri HTTP:
    curl -X POST "$OVOZ_URL/api/tts/full" -H "X-API-Key: $OVOZ_API_KEY" -H "Content-Type: application/json" \\
         -d '{"text": "Salom!"}'
    Javob: {"audio_url", "srt_url", "srt", "text", "duration", "audio_base64"}
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import urllib.error
import urllib.request

OVOZ_URL = os.environ.get("OVOZ_URL", "http://localhost:8000").rstrip("/")
OVOZ_API_KEY = os.environ.get("OVOZ_API_KEY", "")

EMOTION_HELP = (
    "Inline emotion tags (a tag applies until the end of its line, [oddiy] resets): "
    "[pichirlab] whisper, [baqirib] shout, [kulib] speaking while laughing, "
    "[xursand] happy, [hayajon] excited, [gamgin] sad, [jahl] angry, [sokin] calm, [jiddiy] serious, "
    "[mehribon] warm, [hayron] surprised, [qorqib] scared, [yiglab] crying, [kinoya] sarcastic, [charchab] tired, "
    "[reklama] radio-ad announcer, [hikoya] storyteller, [tez] fast, [sekin] slow. "
    "Sounds at one point in the text: [kulgi] laugh, [yengil kulgi] chuckle, [qiqirlash] giggle, [xorsinib] sigh, "
    "[entikish] gasp, [hiqillash] sob, [nafas] deep breath, [yotal] cough, [tomoq qirish] throat clearing, "
    "[esnash] yawn, [pauza 1s] pause. A word in CAPITALS is stressed. "
    "Whispering, shouting, crying and most sounds need a Google voice (Kore and the others)."
)

TOOL_SCHEMA = {
    "name": "uzbek_tts",
    "description": (
        "Turns Uzbek text (Latin or Cyrillic) into natural speech and saves an MP3 plus SRT subtitles. "
        "Use it to voice videos, ads, announcements or messages in Uzbek. Numbers, dates, sums and phone "
        "numbers are read as words automatically. " + EMOTION_HELP + " Voices: native Uzbek f1 (woman, "
        "the default), m1 (man) and saida (woman); Google voices: female Kore, Zephyr, Leda, Aoede, Sulafat; male Puck, Charon, Fenrir, Orus, Algieba; characters @bola (boy), @qizaloq (girl), "
        "@bobo (grandfather), @buvi (grandmother), @yogon (movie trailer), @reklama_erkak and @reklama_ayol "
        "(commercial announcers), @multfilm (cartoon). GET /api/voices lists them all."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "text": {"type": "string", "description": "Uzbek text, optionally with emotion tags."},
            "engine": {"type": "string", "enum": ["gapiring", "gemini", "edge", "elevenlabs", "aisha"],
                       "description": "Speech engine. Omit it: the server finds it by the voice."},
            "voice": {"type": "string", "description": "Voice id. Omit to use the engine's default voice."},
            "style": {"type": "string",
                      "description": "One emotion for the whole text, e.g. reklama, xursand, jiddiy, pichirlab."},
            "speed": {"type": "number", "minimum": 0.5, "maximum": 2.0, "description": "1.0 is normal speed."},
            "dialog": {"type": "boolean",
                       "description": "If true, lines like 'Ali: Salom!' are read in different voices."},
            "output_path": {"type": "string", "description": "Where to save the MP3. Default ovoz-<id>.mp3."},
        },
        "required": ["text"],
    },
}


class OvozError(RuntimeError):
    pass


def _post(path: str, payload: dict, timeout: float = 300) -> dict:
    req = urllib.request.Request(
        OVOZ_URL + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **({"X-API-Key": OVOZ_API_KEY} if OVOZ_API_KEY else {})},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read().decode("utf-8")).get("detail", "")
        except (ValueError, AttributeError):
            detail = ""
        raise OvozError(f"Server xatosi {e.code}: {detail or e.reason}") from None
    except urllib.error.URLError as e:
        raise OvozError(f"Serverga ulanib bo'lmadi ({OVOZ_URL}): {e.reason}") from None


def synthesize(text: str, engine: str | None = None, voice: str | None = None, style: str | None = None,
               speed: float = 1.0, dialog: bool = False, out: str | None = None) -> dict:
    """Matnni ovozga aylantiradi, MP3 va SRT fayllarni saqlaydi."""
    payload = {"text": text, "engine": engine, "voice": voice, "style": style, "speed": speed,
               "dialog": dialog or None, "include_base64": True}
    data = _post("/api/tts/full", {k: v for k, v in payload.items() if v is not None})
    mp3_path = out or f"ovoz-{data['id'][:8]}.mp3"
    with open(mp3_path, "wb") as f:
        f.write(base64.b64decode(data["audio_base64"]))
    srt_path = None
    if data.get("srt"):
        srt_path = os.path.splitext(mp3_path)[0] + ".srt"
        with open(srt_path, "w", encoding="utf-8") as f:
            f.write(data["srt"])
    return {"mp3_path": mp3_path, "srt_path": srt_path, "duration": data.get("duration"),
            "text": data.get("text"), "audio_url": OVOZ_URL + data["audio_url"]}


def handle_tool_call(tool_input: dict) -> str:
    """LLM agentidan kelgan uzbek_tts chaqiruvini bajaradi va natijani matn (JSON) ko'rinishida qaytaradi."""
    try:
        result = synthesize(
            tool_input["text"],
            engine=tool_input.get("engine"),
            voice=tool_input.get("voice"),
            style=tool_input.get("style"),
            speed=float(tool_input.get("speed") or 1.0),
            dialog=bool(tool_input.get("dialog")),
            out=tool_input.get("output_path"),
        )
        return json.dumps({"ok": True, **result}, ensure_ascii=False)
    except (OvozError, KeyError, ValueError, OSError) as e:
        return json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False)


def main() -> None:
    parser = argparse.ArgumentParser(description="O'zbekcha matnni ovozga aylantirish")
    parser.add_argument("text", help="matn (emotsiya teglari bilan bo'lishi mumkin)")
    parser.add_argument("--engine", choices=["edge", "gemini", "elevenlabs", "aisha"])
    parser.add_argument("--voice")
    parser.add_argument("--style")
    parser.add_argument("--speed", type=float, default=1.0)
    parser.add_argument("--dialog", action="store_true")
    parser.add_argument("--out")
    args = parser.parse_args()
    try:
        result = synthesize(args.text, args.engine, args.voice, args.style, args.speed, args.dialog, args.out)
    except OvozError as e:
        raise SystemExit(str(e))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
