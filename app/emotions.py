"""Emotsiya teglari: [pichirlab], [baqirib], [kulib], [kulgi], [pauza 1s] ...

Matnni bo'laklarga (Segment) ajratadi. Har bir dvigatel bo'laklarni o'ziga mos
ko'rinishga o'tkazadi: ElevenLabs v3 -> inglizcha audio-teglar, Gemini -> uslub
ko'rsatmasi, Edge -> tezlik/ohang/ovoz balandligi, Aisha -> mood.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# key -> sozlamalar
EMOTIONS: dict[str, dict] = {
    "pichirlab": {"label": "Pichirlab", "el": "[whispers]",
                  "style": "whispering very softly and intimately, breathy voice",
                  "edge": (-10, -3, -40), "aisha": "Neutral", "fx": "whisper"},
    "baqirib": {"label": "Baqirib", "el": "[shouts]",
                "style": "shouting loudly and forcefully, with high energy",
                "edge": (8, 10, 60), "aisha": "Cheerful", "fx": "shout"},
    "kulib": {"label": "Kulib gapirib", "el": "[laughing]",
              "style": "speaking while laughing, amused and giggling",
              "edge": (5, 8, 0), "aisha": "Happy"},
    "xursand": {"label": "Xursand", "el": "[happy]",
                "style": "happy and cheerful, smiling while speaking",
                "edge": (5, 6, 5), "aisha": "Happy"},
    "hayajon": {"label": "Hayajonli", "el": "[excited]",
                "style": "very excited and enthusiastic, energetic",
                "edge": (12, 10, 15), "aisha": "Cheerful"},
    "gamgin": {"label": "G'amgin", "el": "[sad]",
               "style": "sad and sorrowful, slow and quiet",
               "edge": (-15, -6, -10), "aisha": "Sad"},
    "jahl": {"label": "Jahl bilan", "el": "[angry]",
             "style": "angry and irritated, firm and sharp",
             "edge": (5, -2, 30), "aisha": "Neutral"},
    "sokin": {"label": "Sokin", "el": "[calm]",
              "style": "calm, soothing and relaxed",
              "edge": (-10, -2, -5), "aisha": "Neutral"},
    "jiddiy": {"label": "Jiddiy", "el": "[serious]",
               "style": "serious and authoritative, like a news anchor",
               "edge": (-3, -4, 0), "aisha": "Neutral"},
    "mehribon": {"label": "Mehribon", "el": "[warmly]",
                 "style": "warm, kind and caring, friendly",
                 "edge": (-3, 3, 0), "aisha": "Cheerful"},
    "hayron": {"label": "Hayron", "el": "[surprised]",
               "style": "surprised and amazed",
               "edge": (5, 12, 5), "aisha": "Cheerful"},
    "qorqib": {"label": "Qo'rqib", "el": "[nervously]",
               "style": "frightened and nervous, trembling voice",
               "edge": (10, 8, -10), "aisha": "Sad"},
    "yiglab": {"label": "Yig'lab", "el": "[crying]",
               "style": "crying, tearful, voice breaking",
               "edge": (-15, 4, -10), "aisha": "Sad"},
    "kinoya": {"label": "Kinoya", "el": "[sarcastic]",
               "style": "sarcastic and ironic",
               "edge": (-5, 4, 0), "aisha": "Neutral"},
    "reklama": {"label": "Reklama diktori", "el": "[excited]",
                "style": "energetic radio advertisement announcer, punchy and persuasive",
                "edge": (10, 4, 20), "aisha": "Cheerful"},
    "hikoya": {"label": "Hikoyachi", "el": "[storytelling]",
               "style": "storyteller narrating a fairy tale, expressive and unhurried",
               "edge": (-12, -1, 0), "aisha": "Neutral"},
    "tez": {"label": "Tez", "el": "[rushed]", "style": "speaking fast",
            "edge": (25, 0, 0), "aisha": "Neutral", "speed": 1.25},
    "sekin": {"label": "Sekin", "el": "[slowly]", "style": "speaking slowly and clearly",
              "edge": (-25, 0, 0), "aisha": "Neutral", "speed": 0.8},
}

# Bir lahzalik tovushlar
EVENTS: dict[str, dict] = {
    "kulgi": {"label": "Kulgi", "el": "[laughs]", "tag": "[laughs]", "edge_text": "Ha-ha-ha!"},
    "xorsinib": {"label": "Xo'rsinish", "el": "[sighs]", "tag": "[sighs]", "edge_text": ""},
    "yotal": {"label": "Yo'tal", "el": "[clears throat]", "tag": "[clears throat]", "edge_text": ""},
    "nafas": {"label": "Chuqur nafas", "el": "[exhales]", "tag": "[exhales]", "edge_text": ""},
}

ALIASES = {
    "pichir": "pichirlab", "shivirlab": "pichirlab", "shivir": "pichirlab", "whisper": "pichirlab",
    "baqir": "baqirib", "qichqirib": "baqirib", "baland": "baqirib", "shout": "baqirib",
    "kulibgapirib": "kulib", "kulimsirab": "kulib",
    "kulish": "kulgi", "qahqaha": "kulgi", "laugh": "kulgi", "laughs": "kulgi",
    "quvnoq": "xursand", "shod": "xursand", "happy": "xursand",
    "hayajonli": "hayajon", "excited": "hayajon",
    "xafa": "gamgin", "sad": "gamgin", "gamginlik": "gamgin",
    "jahldor": "jahl", "jaxl": "jahl", "jahlbilan": "jahl", "gazab": "jahl", "angry": "jahl",
    "tinch": "sokin", "xotirjam": "sokin", "calm": "sokin",
    "rasmiy": "jiddiy", "serious": "jiddiy",
    "iliq": "mehribon", "samimiy": "mehribon", "warm": "mehribon",
    "ajablanib": "hayron", "surprised": "hayron",
    "qorquv": "qorqib", "chochib": "qorqib",
    "yigi": "yiglab", "crying": "yiglab",
    "masxara": "kinoya",
    "diktor": "reklama", "eʼlon": "reklama", "elon": "reklama",
    "ertak": "hikoya", "rivoyat": "hikoya",
    "xorsinish": "xorsinib", "uh": "xorsinib", "sigh": "xorsinib",
    "yotalib": "yotal",
    "tin": "pauza", "pause": "pauza", "toxtash": "pauza", "sukut": "pauza",
    "oddiy": "/", "normal": "/", "neytral": "/",
}

TAG_RE = re.compile(r"\[([^\[\]\n]{1,40})\]")
SPEAKER_RE = re.compile(r"^\s*([^\W\d_][\w ʻʼ'’\-]{0,23}?)\s*:\s+(.*)$", re.UNICODE)


@dataclass
class Segment:
    kind: str                     # "text" | "pause" | "event" | "raw"
    text: str = ""
    emotion: str | None = None
    speaker: str | None = None
    ms: int = 0                   # pauza uchun
    line: int = 0                 # qaysi qatorga tegishli


@dataclass
class Script:
    segments: list[Segment] = field(default_factory=list)
    speakers: list[str] = field(default_factory=list)


def tag_key(raw: str) -> str:
    key = raw.strip().lower()
    key = re.sub(r"[ʻʼ'’`‘]", "", key)
    key = key.replace(" ", "")
    return ALIASES.get(key, key)


def _pause_ms(arg: str) -> int:
    arg = arg.strip().lower().replace(",", ".")
    m = re.match(r"^(\d+(?:\.\d+)?)\s*(ms|s|sek|soniya)?$", arg)
    if not m:
        return 700
    val, unit = float(m[1]), m[2] or ("ms" if float(m[1]) > 20 else "s")
    ms = val if unit == "ms" else val * 1000
    return int(max(100, min(ms, 10000)))


def parse_script(text: str, dialog: bool = False, known_speakers: set[str] | None = None) -> Script:
    """Matnni bo'laklarga ajratadi.

    dialog=True bo'lsa, "Ism: gap" ko'rinishidagi qatorlar shu ism ovozida o'qiladi.
    Emotsiya tegi shu qatorning oxirigacha (yoki keyingi tegga qadar) amal qiladi.
    """
    script = Script()
    known = {s.lower() for s in (known_speakers or set())}
    current_speaker: str | None = None

    for line_no, line in enumerate(text.splitlines()):
        if not line.strip():
            if script.segments and script.segments[-1].kind != "pause":
                script.segments.append(Segment("pause", ms=350, line=line_no))
            continue
        if dialog:
            m = SPEAKER_RE.match(line)
            if m and (not known or m[1].strip().lower() in known):
                current_speaker = m[1].strip()
                line = m[2]
                if current_speaker not in script.speakers:
                    script.speakers.append(current_speaker)
        emotion: str | None = None
        pos = 0
        for m in TAG_RE.finditer(line):
            before = line[pos:m.start()]
            if before.strip():
                script.segments.append(Segment("text", before.strip(), emotion, current_speaker, line=line_no))
            pos = m.end()
            inner = m[1]
            head, _, arg = inner.partition(" ")
            key = tag_key(head)
            if key == "pauza":
                script.segments.append(Segment("pause", ms=_pause_ms(arg) if arg else 700,
                                               speaker=current_speaker, line=line_no))
            elif key == "/":
                emotion = None
            elif key in EMOTIONS:
                emotion = key
            elif key in EVENTS:
                script.segments.append(Segment("event", key, emotion, current_speaker, line=line_no))
            else:
                # noma'lum teg: ElevenLabs/Gemini uchun o'zicha yuboriladi, boshqalarda tashlanadi
                script.segments.append(Segment("raw", f"[{inner.strip()}]", emotion, current_speaker, line=line_no))
        rest = line[pos:]
        if rest.strip():
            script.segments.append(Segment("text", rest.strip(), emotion, current_speaker, line=line_no))
    while script.segments and script.segments[-1].kind == "pause" and script.segments[-1].ms == 350:
        script.segments.pop()
    return script


def strip_tags(text: str) -> str:
    """Subtitr va transkript uchun teglarni olib tashlaydi."""
    return re.sub(r"\s{2,}", " ", TAG_RE.sub("", text)).strip()


def catalog() -> dict:
    return {
        "emotions": [{"key": k, "label": v["label"]} for k, v in EMOTIONS.items()],
        "events": [{"key": k, "label": v["label"]} for k, v in EVENTS.items()],
        "pause": {"key": "pauza", "label": "Pauza", "example": "[pauza 1s]"},
    }
