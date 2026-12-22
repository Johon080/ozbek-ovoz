"""Ohang va tovush teglari: [pichirlab], [baqirib], [kulib], [kulgi], [pauza 1s] ...

Matnni bo'laklarga (Segment) ajratadi. Har bir dvigatel bo'laklarni o'ziga mos ko'rinishga o'tkazadi:
Gemini -> qisqa inglizcha uslub (`style`) va <laugh> kabi tovush belgilari (`tag`), ElevenLabs v3 -> audio-teglar,
Edge -> tezlik/ohang/balandlik, Aisha -> mood.

Uslublar 2026-12-21 da tinglab tanlangan: har biri xuddi shu gapning oddiy o'qilishi bilan yonma-yon eshitilgan
(.claude/skills/ovoz-tinglash). Gemini uchun uslub qisqa bo'lishi kerak: bitta ko'rsatma, 12 so'zgacha.
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field

from .normalize import cyr_to_lat

# kalit -> sozlamalar
EMOTIONS: dict[str, dict] = {
    "reklama": {"label": "Reklama", "el": "[excited]",
                "style": "booming radio ad voice, punchy, selling hard, huge energy",
                "edge": (10, 4, 20), "aisha": "Cheerful"},
    "xursand": {"label": "Xursand", "el": "[happy]",
                "style": "beaming with joy, bright high voice, laughing with happiness",
                "edge": (5, 6, 5), "aisha": "Happy"},
    "hayajon": {"label": "Hayajonli", "el": "[excited]",
                "style": "bursting with excitement, voice high and fast, breathless",
                "edge": (12, 10, 15), "aisha": "Cheerful"},
    "mehribon": {"label": "Mehribon", "el": "[warmly]",
                 "style": "speaking softly and lovingly, gentle smile in the voice, tender",
                 "edge": (-3, 3, 0), "aisha": "Cheerful"},
    "kulib": {"label": "Kulib gapirish", "el": "[laughing]",
              "style": "laughing while speaking, highly amused",
              "edge": (5, 8, 0), "aisha": "Happy"},
    "hikoya": {"label": "Hikoya", "el": "[storytelling]",
               "style": "captivating fairy-tale narrator",
               "edge": (-12, -1, 0), "aisha": "Neutral"},
    "jiddiy": {"label": "Jiddiy", "el": "[serious]",
               "style": "grave TV news anchor, low, formal, firm and measured",
               "edge": (-3, -4, 0), "aisha": "Neutral"},
    "sokin": {"label": "Sokin", "el": "[calm]",
              "style": "soft, slow, hushed and gentle, soothing",
              "edge": (-10, -2, -5), "aisha": "Neutral"},
    "pichirlab": {"label": "Pichirlash", "el": "[whispers]",
                  "style": "whispering, hushed and secretive",
                  "edge": (-10, -3, -40), "aisha": "Neutral", "fx": "whisper"},
    "baqirib": {"label": "Baqirish", "el": "[shouts]",
                "style": "yelling across a football field, hoarse full-volume shout",
                "edge": (8, 10, 60), "aisha": "Cheerful", "fx": "shout"},
    "gamgin": {"label": "G\u02bbamgin", "el": "[sad]",
               "style": "sad, heavy-hearted, slow and quiet",
               "edge": (-15, -6, -10), "aisha": "Sad"},
    "yiglab": {"label": "Yig\u02bblab", "el": "[crying]",
               "style": "crying, sobbing, voice breaking",
               "edge": (-15, 4, -10), "aisha": "Sad"},
    "jahl": {"label": "Jahl bilan", "el": "[angry]",
             "style": "furious, sharp, through clenched teeth",
             "edge": (5, -2, 30), "aisha": "Neutral"},
    "qorqib": {"label": "Qo\u02bbrqib", "el": "[nervously]",
               "style": "terrified, trembling, short breaths",
               "edge": (10, 8, -10), "aisha": "Sad"},
    "hayron": {"label": "Hayron", "el": "[surprised]",
               "style": "astonished, cannot believe it, pitch jumping up, drawn-out vowels",
               "edge": (5, 12, 5), "aisha": "Cheerful"},
    "kinoya": {"label": "Kinoya", "el": "[sarcastic]",
               "style": "sarcastic and mocking, rolling their eyes, drawing out the words",
               "edge": (-5, 4, 0), "aisha": "Neutral"},
    "charchab": {"label": "Charchagan", "el": "[tired]",
                 "style": "exhausted, sleepy, dragging every word",
                 "edge": (-18, -5, -10), "aisha": "Sad"},
    "tez": {"label": "Tez", "el": "[rushed]", "style": "speaking very rapidly",
            "edge": (25, 0, 0), "aisha": "Neutral", "speed": 1.25},
    "sekin": {"label": "Sekin", "el": "[slowly]", "style": "speaking slowly and clearly",
              "edge": (-25, 0, 0), "aisha": "Neutral", "speed": 0.8},
}

# Bir lahzalik tovushlar: shu joyda haqiqiy kulgi, xo'rsinish va h.k. eshitiladi.
# `write` - matnga yoziladigan ko'rinishi (bo'lmasa kalitning o'zi).
EVENTS: dict[str, dict] = {
    "kulgi": {"label": "Kulgi", "el": "[laughs]", "tag": "<laugh>", "edge_text": "Ha-ha-ha!"},
    "yengilkulgi": {"label": "Yengil kulgi", "write": "yengil kulgi", "el": "[chuckles]", "tag": "<chuckle>",
                    "edge_text": "He-he."},
    "qiqirlash": {"label": "Qiqirlash", "el": "[giggles]", "tag": "<giggle>", "edge_text": "Hi-hi-hi!"},
    "xorsinib": {"label": "Xo\u02bbrsinish", "el": "[sighs]", "tag": "<sigh>", "edge_text": ""},
    "entikish": {"label": "Entikish", "el": "[gasps]", "tag": "<gasp>", "edge_text": ""},
    "hiqillash": {"label": "Hiqillab yig\u02bblash", "el": "[sobs]", "tag": "<sob>", "edge_text": ""},
    "nafas": {"label": "Chuqur nafas", "el": "[exhales]", "tag": "<exhales>", "edge_text": ""},
    "yotal": {"label": "Yo\u02bbtal", "el": "[coughs]", "tag": "<cough>", "edge_text": ""},
    "tomoq": {"label": "Tomoq qirish", "write": "tomoq qirish", "el": "[clears throat]", "tag": "<throat-clearing>",
              "edge_text": ""},
    "esnash": {"label": "Esnash", "el": "[yawns]", "tag": "<yawn>", "edge_text": ""},
}

# Gemini tushunadigan tovush belgilari: tajribali foydalanuvchi ularni matnga o'zi yozishi ham mumkin
SOUND_TAGS = {"laugh", "laughter", "chuckle", "giggle", "snicker", "cackle", "sigh", "gasp", "cry", "sob", "whimper",
              "groan", "moan", "growl", "grunt", "hiss", "breath", "heavy breath", "exhales", "pant", "phew", "yawn",
              "cough", "throat-clearing", "sneeze", "snort", "tsk", "cheer", "shout", "scream", "shriek",
              "short pause", "long pause"}

ALIASES = {
    "pichir": "pichirlab", "pichirlash": "pichirlab", "shivirlab": "pichirlab", "shivir": "pichirlab",
    "shivirlash": "pichirlab", "whisper": "pichirlab", "whispers": "pichirlab",
    "baqir": "baqirib", "baqirish": "baqirib", "qichqirib": "baqirib", "baland": "baqirib", "shout": "baqirib",
    "kulibgapirib": "kulib", "kulibgapirish": "kulib", "kulimsirab": "kulib",
    "kulish": "kulgi", "qahqaha": "kulgi", "laugh": "kulgi", "laughs": "kulgi",
    "miyigidakulish": "yengilkulgi", "chuckle": "yengilkulgi", "chuckles": "yengilkulgi",
    "qiqir": "qiqirlash", "qiqirlab": "qiqirlash", "giggle": "qiqirlash", "giggles": "qiqirlash",
    "quvnoq": "xursand", "shod": "xursand", "happy": "xursand", "xursandchilik": "xursand",
    "hayajonli": "hayajon", "hayajonda": "hayajon", "hayajonlanib": "hayajon", "excited": "hayajon",
    "xafa": "gamgin", "sad": "gamgin", "gamginlik": "gamgin",
    "jahldor": "jahl", "jaxl": "jahl", "jahlbilan": "jahl", "gazab": "jahl", "angry": "jahl",
    "tinch": "sokin", "xotirjam": "sokin", "calm": "sokin",
    "rasmiy": "jiddiy", "serious": "jiddiy", "yangilik": "jiddiy", "yangiliklar": "jiddiy",
    "iliq": "mehribon", "samimiy": "mehribon", "warm": "mehribon", "erkalab": "mehribon",
    "ajablanib": "hayron", "surprised": "hayron",
    "qorquv": "qorqib", "chochib": "qorqib", "scared": "qorqib",
    "yigi": "yiglab", "yiglash": "yiglab", "crying": "yiglab",
    "masxara": "kinoya", "piching": "kinoya",
    "charchagan": "charchab", "charchoq": "charchab", "tired": "charchab",
    "diktor": "reklama", "e\u02bclon": "reklama", "elon": "reklama",
    "ertak": "hikoya", "rivoyat": "hikoya", "hikoyachi": "hikoya",
    "xorsinish": "xorsinib", "xorsin": "xorsinib", "uh": "xorsinib", "sigh": "xorsinib", "sighs": "xorsinib",
    "entikib": "entikish", "gasp": "entikish",
    "hiqillab": "hiqillash", "sob": "hiqillash",
    "chuqurnafas": "nafas", "nafasolish": "nafas",
    "yotalib": "yotal", "yotalish": "yotal", "cough": "yotal",
    "tomoqqirish": "tomoq", "tomoqqirib": "tomoq",
    "esnab": "esnash", "yawn": "esnash",
    "tin": "pauza", "pause": "pauza", "toxtash": "pauza", "sukut": "pauza", "jimlik": "pauza",
    "oddiy": "/", "normal": "/", "neytral": "/",
}

TAG_RE = re.compile(r"\[([^\[\]\n]{1,40})\]")
SOUND_RE = re.compile(r"<\s*/?\s*([a-zA-Z][a-zA-Z \-]{0,24}?)\s*/?\s*>")
_NAME = (r"(?:\d{1,2}-(?=(?:ovoz|odam|kishi|suhbatdosh|diktor|aktyor|aktrisa|qiz|bola|yigit|ayol|erkak|talaba|mijoz|qahramon)\b))?"   # "1-ovoz"
         r"[^\W\d_][\w \u02bb\u02bc'\u2019\u2018`\-]{0,39}?")
_BULLET = r"[\s*_#>\-\u2013\u2014\u2022\ufe0f\u200d\U0001F300-\U0001FAFF]{0,12}"
SPEAKER_RE = re.compile(                                         # "Ali: Salom", "**Ali:** Salom", "- Ali (kulib): Salom", "Ali [xursand]: Salom"
    rf"^{_BULLET}((?:\[[^\[\]\n]{{1,40}}\]\s*){{0,4}})[*_]{{0,3}}({_NAME})[*_]{{0,3}}"
    r"\s*((?:\[[^\[\]\n]{1,40}\]|\([^()\n]{1,30}\))?)[*_]{0,3}\s*:(?:[*_]{0,3}\s+|(?=[^\W\d_]|[\"\u00ab\u201c]))(\S.*)$", re.IGNORECASE)
ALONE_RE = re.compile(rf"^{_BULLET}({_NAME})[*_]{{0,3}}\s*:[*_\s]{{0,6}}$", re.IGNORECASE)      # ism alohida qatorda, gap keyingisida
# Dialogda ism emas, oddiy sarlavha bo'ladigan so'zlar: "Manzil: Chilonzor"
NOT_NAMES = set("""manzil manzilimiz telefon tel raqam narx narxi narxlar diqqat eslatma muhim sana vaqt vaqti joy joyi izoh masalan
 aksiya chegirma sayt instagram telegram email pochta moljal ishvaqti qoshimcha shart shartlar xulosa mavzu savol javob maqsad reja
 natija sabab misol fakt tavsiya maslahat xizmat kafolat tolov talab taklif vazifa tarkib tarkibi rang rangi yil yili nomi turi hajmi
 vazni olchami model modeli xotira viloyat shahar tuman filial ofis dokon bolim kun hafta oy ertalab kunduzi kechqurun nonushta
 kechkiovqat dushanba seshanba chorshanba payshanba shanba yakshanba yanvar fevral mart aprel iyun iyul avgust sentabr oktabr noyabr
 dekabr toshkent samarqand buxoro xiva andijon namangan fargona qoqon jizzax guliston qarshi termiz nukus urganch xorazm surxondaryo
 qashqadaryo sirdaryo qoraqalpogiston""".split())
_LABEL = re.compile(                                             # "Yetkazib berish", "Birinchidan", "Afzalliklari", "Holati", "Birinchi qadam"
    r"(?:\w{3}(?:ish|ash|ishi|ashi|ati)|\w{4}(?:dan|lik|ligi|liklar|liklari|lari|imiz|ingiz)|\b(?:qadam|bosqich|savol|javob|qism|kun|bosqichi|qismi))$",
    re.IGNORECASE)
_NARRATION = re.compile(r"\S\s+\S*(?:di|dilar)$", re.IGNORECASE)   # "Bo'ri undan so'radi:"

@dataclass
class Segment:
    kind: str                     # "text" | "pause" | "event" | "raw"
    text: str = ""
    emotion: str | None = None
    speaker: str | None = None
    ms: int = 0                   # pauza uchun
    line: int = 0                 # qaysi qatorga tegishli
    source: str = ""              # foydalanuvchi yozgan asl matn (subtitr uchun)
    soft: bool = False            # pauza: bo'sh qator (aniq vaqt so'ralmagan)


@dataclass
class Script:
    segments: list[Segment] = field(default_factory=list)
    speakers: list[str] = field(default_factory=list)
    unknown: list[dict] = field(default_factory=list)   # tushunilmagan teglar: {"tag", "line", "suggest"}


def fold(text: str) -> str:
    """Taqqoslash uchun: kichik harf, apostrof va bo'sh joylarsiz."""
    return re.sub(r"[\u02bb\u02bc'\u2019\u2018`\s]", "", text.strip().lower())


def tag_key(raw: str) -> str:
    key = fold(cyr_to_lat(raw))
    return ALIASES.get(key, key)


def _pause_ms(arg: str) -> int | None:
    """"1,5 soniya" -> 1500, "300ms" -> 300, "2" -> 2000. Tushunarsiz bo'lsa None. Bitta pauza ko'pi bilan bir daqiqa."""
    m = re.match(r"^(\d+(?:[.,]\d+)?)([a-z]*)\.?$", fold(cyr_to_lat(arg)))
    if not m:
        return None
    value = float(m[1].replace(",", "."))
    unit = m[2] or ("s" if value < 100 else "ms")
    size = {"ms": 1, "millisekund": 1, "s": 1000, "sek": 1000, "sekund": 1000, "soniya": 1000, "son": 1000, "sec": 1000,
            "daqiqa": 60000, "daq": 60000, "min": 60000, "minut": 60000}.get(unit)
    return int(max(100, min(value * size, 60000))) if size else None


def _suggest(inner: str) -> str:
    """Xato yozilgan tegga eng yaqini: "pichrlab" -> "pichirlab"."""
    key = fold(cyr_to_lat(inner))
    names = {fold(v.get("write", k)): v.get("write", k) for k, v in {**EMOTIONS, **EVENTS}.items()}
    names |= {fold(a): "pauza" if k == "pauza" else k for a, k in ALIASES.items() if k != "/"}
    names["pauza"] = "pauza"
    near = difflib.get_close_matches(key, list(names), 1, 0.74)
    if not near:
        return ""
    found = names[near[0]]
    return EVENTS.get(found, {}).get("write", found)


def _full_name(name: str) -> bool:
    """24 belgidan uzuni faqat "Abdurahmonbek Abdullajonovich" ko'rinishida ism bo'ladi, aks holda u sarlavha."""
    return len(name) <= 24 or all(w[:1].isupper() and not w.isupper() for w in name.split())


def speaker_of(line: str, known: set[str] | None = None) -> tuple[str, str] | None:
    """"Ism: gap" qatori bo'lsa (ism, qolgan matn). Ism oldidagi teg gapga o'tkaziladi: "[kulib] Ali: ha"."""
    m = SPEAKER_RE.match(line)
    if not m:
        return None
    name = m[2].strip()
    if known:
        if fold(name) not in known:
            return None
    elif fold(name) in NOT_NAMES or len(name.split()) > 3 or not _full_name(name) or _NARRATION.search(name) or _LABEL.search(fold(name.split()[-1])):
        return None
    return name, " ".join(p for p in (m[1].strip(), m[3] if m[3][:1] == "[" else "", m[4]) if p)


def name_alone(line: str) -> str:
    """Ssenariy yozuvi: "ALI:" alohida qatorda, gapi keyingi qatorda."""
    m = ALONE_RE.match(line)
    return m[1].strip() if m and _full_name(m[1].strip()) else ""


def parse_script(text: str, dialog: bool = False, known_speakers: set[str] | None = None) -> Script:
    """Matnni bo'laklarga ajratadi.

    dialog=True bo'lsa, "Ism: gap" ko'rinishidagi qatorlar shu ism ovozida o'qiladi.
    Ohang tegi shu qatorning oxirigacha (yoki keyingi tegga qadar) amal qiladi.
    Tushunilmagan teg hech qachon ovozga yuborilmaydi: `unknown` ro'yxatiga yoziladi, foydalanuvchiga aytiladi.
    """
    script = Script()
    known = {fold(s) for s in (known_speakers or set())}
    names: dict[str, str] = {}
    current_speaker: str | None = None

    for line_no, line in enumerate(text.splitlines()):
        if not line.strip():
            if script.segments and script.segments[-1].kind != "pause":
                script.segments.append(Segment("pause", ms=350, line=line_no, soft=True))
            continue
        if dialog:
            alone = name_alone(line)
            if alone and fold(alone) in known:
                current_speaker = names.setdefault(fold(alone), alone)
                if current_speaker not in script.speakers:
                    script.speakers.append(current_speaker)
                continue
            found = speaker_of(line, known)
            if found:
                current_speaker = names.setdefault(fold(found[0]), found[0])
                line = found[1]
                if current_speaker not in script.speakers:
                    script.speakers.append(current_speaker)
        emotion: str | None = None
        pos = 0

        def add_text(chunk: str) -> None:
            """Oddiy matn; ichidagi <laugh> kabi belgilar alohida bo'lak bo'ladi."""
            at = 0
            for s in SOUND_RE.finditer(chunk):
                before = chunk[at:s.start()].strip()
                if before:
                    script.segments.append(Segment("text", before, emotion, current_speaker, line=line_no, source=before))
                at = s.end()
                name = re.sub(r"\s+", " ", s[1].strip().lower())
                if name in SOUND_TAGS:
                    script.segments.append(Segment("raw", f"<{name}>", emotion, current_speaker, line=line_no))
                else:
                    script.unknown.append({"tag": s[0], "line": line_no, "suggest": ""})
            rest = chunk[at:].strip()
            if rest:
                script.segments.append(Segment("text", rest, emotion, current_speaker, line=line_no, source=rest))

        for m in TAG_RE.finditer(line):
            add_text(line[pos:m.start()])
            pos = m.end()
            inner = m[1].strip()
            head, _, arg = re.sub(r"^(\D*?)\s*[:=]?\s*(?=\d)", r"\1 ", inner, count=1).partition(" ")     # [pauza: 2s], [pauza2]
            key = tag_key(inner)                    # avval butun ibora: [yengil kulgi]
            if key not in EMOTIONS and key not in EVENTS and key not in ("/", "pauza"):
                key = tag_key(head) if tag_key(head) == "pauza" else key
            if key == "pauza":
                ms = _pause_ms(arg) if arg.strip() else 700
                if ms is None:
                    script.unknown.append({"tag": f"[{inner}]", "line": line_no, "suggest": "pauza 1s"})
                script.segments.append(Segment("pause", ms=ms or 700, speaker=current_speaker, line=line_no))
            elif key == "/":
                emotion = None
            elif key in EMOTIONS:
                emotion = key
            elif key in EVENTS:
                script.segments.append(Segment("event", key, emotion, current_speaker, line=line_no))
            else:
                script.unknown.append({"tag": f"[{inner}]", "line": line_no, "suggest": _suggest(inner)})
        add_text(line[pos:])
    while script.segments and script.segments[-1].kind == "pause" and script.segments[-1].soft:
        script.segments.pop()
    return script


def strip_tags(text: str) -> str:
    """Subtitr va transkript uchun teglarni olib tashlaydi."""
    text = SOUND_RE.sub(lambda m: "" if m[1].strip().lower() in SOUND_TAGS else m[0], TAG_RE.sub("", text))
    return re.sub(r"\s{2,}", " ", text).strip()


def catalog() -> dict:
    return {
        "emotions": [{"key": k, "label": v["label"]} for k, v in EMOTIONS.items()],
        "events": [{"key": k, "label": v["label"], "write": v.get("write", k)} for k, v in EVENTS.items()],
        "pause": {"key": "pauza", "label": "Pauza", "example": "[pauza 1s]"},
    }
