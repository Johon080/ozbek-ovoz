"""Ssenariydan reja: kim, qaysi ohangda, nimani o'qiydi va qayerda pauza bo'ladi."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field, replace

from ..emotions import EMOTIONS, EVENTS, Dialect, Segment, fold, name_alone, parse_script, speaker_of
from ..names import gender, is_person, role
from ..normalize import changes, cyr_to_lat, normalize
from ..scene import effect_seconds
from ..talaffuz import aytilishi, farqlar
from .base import TTSError, Unit, Voice, chunk_text, sentences

SHORT, LONG = 26, 170        # bo'lak uzunligi: juda qisqa gap keyingisiga qo'shiladi
SILENCE = 900                 # so'zsiz qoldirilgan navbat ("Bola: ..."), ms
# Dialogda birinchi navbatda shu ovozlar beriladi: bir-biridan aniq farq qiladi
# Bobo, buvi: effektsiz, yetuk ovozlar
ELDERS = {"erkak": ("Algieba", "Charon", "m1"), "ayol": ("Gacrux", "Sulafat", "f1")}
CAST = {"ayol": ["Leda", "Sulafat", "Callirrhoe", "Aoede", "Achernar", "Kore"],
        "erkak": ["Puck", "Charon", "Achird", "Orus", "Algieba", "Alnilam"]}


@dataclass
class Role:
    name: str
    voice: str
    guessed: bool = True         # ovozni sayt tanlagan (foydalanuvchi emas)


@dataclass
class Plan:
    units: list[Unit] = field(default_factory=list)
    roles: list[Role] = field(default_factory=list)
    voice: str = ""                                          # ismsiz qatorlar ovozi
    unknown: list[dict] = field(default_factory=list)        # tushunilmagan teglar
    weak: list[str] = field(default_factory=list)            # belgisi bor, lekin ko'pincha eshitilmaydigan tovushlar
    cannot: list[str] = field(default_factory=list)          # tushunarli, lekin bu dvigatel uddalay olmaydigan teglar
    flat: list[str] = field(default_factory=list)            # bitta uslubda o'qiydigan ovozlar: ularga uslub yoki tovush so'ralgan
    lead: int = 0                                            # matn boshidagi pauza, ms
    intro: list[tuple[int, str]] = field(default_factory=list)          # birinchi gapdan oldingi effektlar: (necha ms da, nomi)
    dialog: bool = False

    @property
    def chars(self) -> int:
        return sum(len(u.text) for u in self.units)


_SPEECH = re.compile(r"^(?!\W*\d).*[.!?\u2026][^\w]*$")


def find_dialog(text: str) -> list[str]:
    """Matn dialogga o'xshasa, so'zlovchilar ro'yxati: kamida ikki qator va ikki xil ism (yoki takrorlangan ism)."""
    seen: dict[str, str] = {}
    hits = lines = speech = 0
    rows = [line for line in text.splitlines() if line.strip()]
    for i, line in enumerate(rows):
        alone = name_alone(line)
        if alone and i + 1 < len(rows) and is_person(alone) and not name_alone(rows[i + 1]):      # "ALI:" va gapi keyingi qatorda
            hits += 1
            seen.setdefault(fold(alone), alone)
            continue
        lines += 1
        found = speaker_of(line)
        if found:
            hits += 1
            said = re.sub(r"\[[^\[\]]*\]", "", found[1]).strip()
            speech += bool(_SPEECH.search(said))             # "Rangi: oq", "Osh: 25 000 so'm" - gap emas, qiymat
            seen.setdefault(fold(found[0]), found[0])
    persons = sum(1 for n in seen.values() if is_person(n))
    if hits >= 2 and (len(seen) >= 2 or hits > len(seen)) and (
            persons >= 2 or speech > 0.5 * hits and (persons or hits >= 0.6 * lines)):
        return list(seen.values())
    return []


def cast(names: list[str], given: dict[str, str], default: str, voices: list[Voice]) -> list[Role]:
    """Har bir so'zlovchiga ovoz: tanlangani, bo'lmasa ismiga qarab (Bobo - keksa, Malika - ayol, Ali - erkak)."""
    known = {v.id: v for v in voices}
    chosen = {fold(k): v for k, v in given.items() if v and (v in known or not known)}
    used = {chosen[fold(n)] for n in names if fold(n) in chosen}
    out: list[Role] = []
    before = ""
    for name in names:
        if fold(name) in chosen:
            out.append(Role(name, chosen[fold(name)], False))
            before = known[out[-1].voice].gender if out[-1].voice in known else ""
            continue
        part, sex = role(name), gender(name)
        if part and part not in known:                       # har tizimning o'z personaji bor: Google'da "@bobo", Gapiringda "m1-bobo"
            part = next((v.id for v in voices if v.base and v.id.endswith("-" + part.lstrip("@"))), part)
        if part in known and known[part].hidden:             # ro'yxatdan olingan rol: o'rniga yoshi kattaroq tabiiy ovoz
            part = next((x for x in ELDERS.get(sex or known[part].gender, ()) if x in known and x not in used), "")
        if part in known and part not in used:
            pick = part
        else:
            if not sex:                                      # ism noma'lum: oldingisidan boshqacha ovoz
                mine = known[default].gender if default in known else ""
                sex = {"ayol": "erkak", "erkak": "ayol"}.get(before, mine)
            order = ([default] if default in known and known[default].gender == sex else []) + CAST.get(sex, [])
            free = [v for v in voices if v.here and not v.own_limit and not v.hidden]           # kunlik limiti kichik ovozni faqat odamning o'zi tanlaydi
            own = [v.id for v in free if v.gender == sex and v.real and not v.base and not v.id.startswith("@")]
            order += own + [v.id for v in sorted(voices, key=lambda v: v.age != "yosh") if v.gender == sex and v.base and not v.hidden] + [v.id for v in free if v.real]
            pick = next((v for v in order if v in known and v not in used), own[0] if own else default)
        used.add(pick)
        out.append(Role(name, pick))
        before = known[pick].gender if pick in known else sex or ""
    return out


_WORD = re.compile(r"[^\W\d_][^\W\d_\u02bb\u02bc'\u2019]*(?:[\u02bb\u02bc'\u2019][^\W\d_]*)*")


def _calm_caps(text: str) -> str:
    """Butun gap BOSH HARFLARDA yozilsa, bu urg'u emas, bezak: oddiy yozuvga o'tkaziladi. Yakka so'z o'zgarmaydi."""
    out = []
    for s in sentences(text):
        words = [w for w in _WORD.findall(s) if len(w) > 2]
        loud = [w for w in words if w.isupper()]
        if len(loud) >= 3 and len(loud) >= 0.6 * len(words):
            s = re.sub(r"[^\W\d_]", lambda m: m[0].upper(), s.lower(), count=1)
        out.append(s)
    return " ".join(out)


def _clean(text: str) -> str:
    """Dvigatel uchun maxsus belgilar matnda qolmasin."""
    text = re.sub(r"\s*\|\s*", ", ", text)
    text = re.sub(r"[<>{}\[\]\\^~_=]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _split(seg: Segment) -> list[Segment]:
    """Uzun matnni gap bo'laklariga ajratadi."""
    if len(seg.text) <= LONG // 2:
        return [seg]
    groups: list[str] = []
    for s in (p for one in sentences(seg.text) for p in chunk_text(one, 2 * LONG)):       # tinish belgisiz uzun matn
        if groups and (len(groups[-1]) < SHORT or len(s) < SHORT // 2) and len(groups[-1]) + len(s) < LONG:
            groups[-1] += " " + s
        else:
            groups.append(s)
    if len(groups) > 1 and len(groups[-1]) < SHORT and len(groups[-2]) + len(groups[-1]) < LONG:
        last = groups.pop()
        groups[-1] += " " + last
    return [replace(seg, text=g, source=g) for g in groups]


def _written(text: str, read_numbers: bool, lexicon: dict | None) -> str:
    """Matnning so'z bilan yozilgan ko'rinishi: son va qisqartmalar ochilgan, bezak belgilar olingan."""
    return _calm_caps(_clean(normalize(text, read_numbers, lexicon)))


def _spoken(segments: list[Segment], read_numbers: bool, lexicon: dict | None, sounds: dict[str, str | None] | None = None,
            talaffuz: str | None = None, own: tuple[str, ...] = ()) -> str:
    """O'qiladigan matn. sounds - dvigatelning o'z tovush belgilari ("kulgi" -> "[laugh]").

    talaffuz - yozilishi yoki aytilishi (app/talaffuz.py). own - foydalanuvchi lug'atidagi o'qilishlar: ularga tegilmaydi."""
    out = []
    for s in segments:
        if s.kind == "text":
            s.text = aytilishi(_written(s.text, read_numbers, lexicon), talaffuz, own)
            out.append(s.text)
        elif s.kind == "event":
            out.append((sounds.get(s.text) or "") if sounds is not None else EVENTS.get(s.text, {}).get("tag", ""))
        elif s.kind == "raw" and sounds is None:
            out.append(s.text)
    return re.sub(r"\s+([,.!?;:])", r"\1", " ".join(p for p in out if p)).strip()


def _has_voice(unit: Unit) -> bool:
    return any(s.kind == "text" and re.search(r"\w", s.text) for s in unit.segments)


def _words(text: str, lexicon: dict[str, str] | None, dialect: Dialect | None) -> dict[str, str] | None:
    """Foydalanuvchi lug'ati va dvigatel buzib o'qiydigan so'zlar (matnda borlari). Foydalanuvchi yozgani ustun."""
    if not dialect or not dialect.words:
        return lexicon
    here, mine = cyr_to_lat(text), {cyr_to_lat(k).casefold().strip() for k in lexicon or {}}
    return {**(lexicon or {}), **{k: v for k, v in dialect.words.items() if k in here and k.casefold() not in mine}} or None


def voice_names(voices: list[Voice]) -> dict[str, str]:
    """[ovoz: ...] da yozsa bo'ladigan nomlar: id, ism, "ayol" va "erkak" (shu jinsdagi birinchi ovoz)."""
    out = {fold(sex): v.id for sex in ("ayol", "erkak") for v in reversed(voices) if v.gender == sex and v.real and not v.base}
    return out | {fold(v.name): v.id for v in reversed(voices)} | {fold(v.id): v.id for v in voices}


def make_plan(text: str, voices: list[Voice], default: str, *, dialog: bool | None = None,
              speakers: dict[str, str] | None = None, style: str | None = None, read_numbers: bool = True,
              lexicon: dict[str, str] | None = None, salt: str = "", dialect: Dialect | None = None,
              pace: str | None = None, model: str = "", talaffuz: str | None = None) -> Plan:
    """dialog: True/False - foydalanuvchi aytgan, None - matnga qarab aniqlanadi. style - butun matn ohangi (None - tanlanmagan).
    talaffuz: "diktor" | "toshkent", None - tanlanmagan (dastur orqali kelgan so'rov): hammasi avvalgidek."""
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    own_words = tuple((lexicon or {}).values())
    lexicon = _words(text, lexicon, dialect)
    names = find_dialog(text)
    on = bool(names) if dialog is None else dialog
    # ovozi tanlanmagan so'zlovchi ham topiladi: ismi o'qilib ketmaydi
    script = parse_script(text, on, set(names), dialect, voice_names(voices), {v.id for v in voices if v.gone or v.hidden})
    plan = Plan(unknown=script.unknown, voice=default, dialog=on)
    plan.roles = cast(script.speakers, speakers or {}, default, voices) if on else []
    voice_of = {r.name: r.voice for r in plan.roles}
    origin = {v.id: v.base for v in voices if v.base}                    # effektli ovoz -> asl ovoz
    if dialect:
        plan.cannot = _impossible(script.segments, dialect)
        plan.weak = list(dict.fromkeys(EVENTS[s.text].get("write", s.text) for s in script.segments if s.kind == "event" and s.text in dialect.weak))

    def tone(mood: str | None) -> str | None:
        return dialect.tones.get(mood, mood) if dialect else mood        # None: dvigatel uddalay olmaydi, odatdagicha o'qiydi

    def add(group: list[Segment]) -> None:
        who = group[0].speaker
        own = next((s.voice for s in group if s.voice), None) or (voice_of.get(who, default) if who else default)
        mood = tone(next((s.emotion for s in group if s.emotion), None)) or style
        if not mood and dialect:
            mood = dialect.habits.get(own) or dialect.manner(talaffuz, origin.get(own, own))
        raw = [replace(s, emotion=mood, speaker=who) for s in group]
        spoken = _spoken(raw, read_numbers, lexicon, dialect.sounds if dialect else None, talaffuz, own_words)
        if not re.search(r"\w", spoken):                         # o'qiladigan so'z yo'q: "—", emoji
            if plan.units and any(re.search(r"\.\.|\u2026", s.source or s.text) for s in raw):
                plan.units[-1].pause = (plan.units[-1].pause or 0) + SILENCE       # "Bola: ..." - u jim qoldi
            return
        source = re.sub(r"\s+", " ", " ".join(s.source for s in raw if s.source)).strip()
        plan.units.append(Unit(raw, spoken, source, own, mood, who, raw[0].line, model=model, talaffuz=talaffuz,
                               pace=next((s.pace for s in raw if s.pace), pace),
                               rate=next((s.rate for s in raw if s.rate != 1.0), 1.0),
                               gain=next((s.gain for s in raw if s.gain), 0.0)))

    cur: list[Segment] = []
    for seg in script.segments:
        if seg.kind == "effect":                                 # gap shu yerda tugaydi, effekt chalinadi, keyin davom etadi
            if cur:
                add(cur)
                cur = []
            hold = int(1000 * min(1.6, 0.75 * effect_seconds(seg.text)))
            if plan.units:
                plan.units[-1].effects.append((plan.units[-1].pause or 0, seg.text))
                plan.units[-1].pause = (plan.units[-1].pause or 0) + hold
            else:
                plan.intro.append((plan.lead, seg.text))
                plan.lead += hold
            continue
        if seg.kind == "pause":
            if cur:
                add(cur)
                cur = []
            if not plan.units:
                plan.lead += 0 if seg.soft else seg.ms
            elif seg.soft:
                plan.units[-1].soft = True
            else:
                plan.units[-1].pause = (plan.units[-1].pause or 0) + seg.ms
            continue
        for part in (_split(seg) if seg.kind == "text" else [seg]):
            last = cur[-1] if cur else None
            worded = any(s.kind == "text" for s in cur)
            if last and (part.line != last.line or part.speaker != last.speaker
                         or (part.kind == "text" and worded and part.look != next(
                             s.look for s in reversed(cur) if s.kind == "text"))
                         or (part.kind == "text" and last.kind == "text")):
                add(cur)
                cur = []
            cur.append(part)
    if cur:
        add(cur)
    _attach_sounds(plan.units)
    if not any(_has_voice(u) for u in plan.units):
        raise TTSError("Matn yozing: o\u02bbqiladigan so\u02bbz topilmadi.", "text")
    plan.flat = _flatten(plan.units, {v.id: v.name for v in voices if v.plain}, dialect)
    for u in plan.units:                                     # effekt va tezlik oxirida beriladi: ular o'zgarsa qayta o'qitilmaydi
        own = [salt, origin.get(u.voice, u.voice), u.emotion or "", u.text] + ([u.pace or "", u.model] if u.pace or u.model else [])
        own += ["2"] if u.voice.startswith("@") else []      # personajlar 2027-01-01 da boshqacha bo'ldi: eskisi bilan aralashib ketmasin
        u.key = hashlib.sha1("\x1f".join(own).encode()).hexdigest()[:16]
    return plan


def _flatten(units: list[Unit], plain: dict[str, str], dialect: Dialect | None) -> list[str]:
    """Uslubi bitta ovozning bo'laklaridan ohang va tovush belgilarini oladi; so'ralgan bo'lsa, shu ovozlar nomini qaytaradi."""
    out = []
    for u in units:
        if u.voice in plain:
            text = re.sub(r"\s*\[[a-z]+\]\s*", " ", u.text).strip()
            if u.emotion not in (None, *((dialect.usual, dialect.manner(u.talaffuz, u.voice)) if dialect else ())) or text != u.text:
                out.append(plain[u.voice])
            u.text, u.emotion = text, None
            u.segments = [replace(s, emotion=None) for s in u.segments if s.kind == "text"]
    return list(dict.fromkeys(out))


def _impossible(segments: list[Segment], dialect: Dialect) -> list[str]:
    """Matndagi belgilardan qaysilarini bu dvigatel uddalay olmaydi: foydalanuvchiga aytiladi, soxtasi chiqarilmaydi."""
    out = []
    for s in segments:
        if s.kind == "event" and dialect.sounds.get(s.text) is None:
            out.append(EVENTS[s.text].get("write", s.text))
        elif s.kind == "raw":
            out.append(s.text)
        elif s.emotion in EMOTIONS and dialect.tones.get(s.emotion) is None:
            out.append(s.emotion)
    return list(dict.fromkeys(out))


def _attach_sounds(units: list[Unit]) -> None:
    """Yakka turgan tovush ([kulgi] alohida qatorda) yonidagi gapga qo'shiladi: yolg'iz so'rov ishonchsiz."""
    i = 0
    while i < len(units):
        u = units[i]
        if _has_voice(u) or len(units) == 1:
            i += 1
            continue
        nxt = units[i + 1] if i + 1 < len(units) else None
        prv = units[i - 1] if i else None
        if nxt and nxt.voice == u.voice and nxt.speaker == u.speaker and u.pause is None:
            j = i + 1
            while (j + 1 < len(units) and not _has_voice(units[j]) and units[j].pause is None
                   and units[j + 1].voice == u.voice and units[j + 1].speaker == u.speaker):
                j += 1
            nxt, run = units[j], units[i:j]
            nxt.segments = [replace(s, emotion=nxt.emotion) for r in run for s in r.segments] + nxt.segments
            nxt.text = " ".join([r.text for r in run] + [nxt.text])
            del units[i:j]
            continue
        elif prv and prv.voice == u.voice and prv.speaker == u.speaker and prv.pause is None:
            prv.segments += [replace(s, emotion=prv.emotion) for s in u.segments]
            prv.text = f"{prv.text} {u.text}"
            prv.pause, prv.soft, prv.effects = u.pause, prv.soft or u.soft, prv.effects + u.effects
        else:
            i += 1
            continue
        units.pop(i)


def reading_changes(text: str, read_numbers: bool = True, lexicon: dict | None = None, dialect: Dialect | None = None,
                    talaffuz: str | None = None) -> list[dict]:
    """Foydalanuvchiga ko'rsatish uchun: qaysi yozuv qanday o'qiladi ("50%" -> "ellik foiz", "men ham" -> "manam")."""
    own = tuple((lexicon or {}).values())
    lexicon = _words(text, lexicon, dialect)
    names = find_dialog(text)
    script = parse_script(text, bool(names), set(names), dialect)
    out: list[dict] = []
    seen = set()
    for seg in script.segments:
        if seg.kind != "text":
            continue
        found = changes(seg.text, read_numbers, lexicon)
        for c in farqlar(_written(seg.text, read_numbers, lexicon), talaffuz, own):
            opened = next((x for x in found if c["from"] in x["to"]), None)     # "iPhone'lar" -> "ayfonlar" -> "ayfonla": bitta qatorda ko'rinadi
            if opened:
                opened["to"] = opened["to"].replace(c["from"], c["to"], 1)
            else:
                found.append(c)
        for c in found:
            key = (c["from"], c["to"])
            if key not in seen:
                seen.add(key)
                out.append(c)
    return out
