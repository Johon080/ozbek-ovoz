"""Ssenariydan reja: kim, qaysi ohangda, nimani o'qiydi va qayerda pauza bo'ladi."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

from ..emotions import EVENTS, Segment, fold, name_alone, parse_script, speaker_of
from ..names import gender, is_person, role
from ..normalize import changes, normalize
from .base import TTSError, Unit, Voice, chunk_text, sentences

SHORT, LONG = 26, 170        # bo'lak uzunligi: juda qisqa gap keyingisiga qo'shiladi
SILENCE = 900                 # so'zsiz qoldirilgan navbat ("Bola: ..."), ms
# Dialogda birinchi navbatda shu ovozlar beriladi: bir-biridan aniq farq qiladi
CAST = {"ayol": ["Leda", "Sulafat", "Zephyr", "Aoede", "Vindemiatrix", "Kore"],
        "erkak": ["Puck", "Charon", "Achird", "Orus", "Umbriel", "Fenrir"]}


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
    lead: int = 0                                            # matn boshidagi pauza, ms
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
        if part in known and part not in used:
            pick = part
        else:
            if not sex:                                      # ism noma'lum: oldingisidan boshqacha ovoz
                mine = known[default].gender if default in known else ""
                sex = {"ayol": "erkak", "erkak": "ayol"}.get(before, mine)
            order = ([default] if default in known and known[default].gender == sex else []) + CAST.get(sex, [])
            order += [v.id for v in voices if v.gender == sex and not v.id.startswith("@")] + [v.id for v in voices]
            pick = next((v for v in order if v in known and v not in used), default)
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
    return [Segment("text", g, seg.emotion, seg.speaker, line=seg.line, source=g) for g in groups]


def _spoken(segments: list[Segment], read_numbers: bool, lexicon: dict | None) -> str:
    out = []
    for s in segments:
        if s.kind == "text":
            s.text = _calm_caps(_clean(normalize(s.text, read_numbers, lexicon)))
            out.append(s.text)
        elif s.kind == "event":
            out.append(EVENTS.get(s.text, {}).get("tag", ""))
        elif s.kind == "raw":
            out.append(s.text)
    return re.sub(r"\s+([,.!?;:])", r"\1", " ".join(p for p in out if p)).strip()


def _has_voice(unit: Unit) -> bool:
    return any(s.kind == "text" and re.search(r"\w", s.text) for s in unit.segments)


def make_plan(text: str, voices: list[Voice], default: str, *, dialog: bool | None = None,
              speakers: dict[str, str] | None = None, style: str | None = None, read_numbers: bool = True,
              lexicon: dict[str, str] | None = None, salt: str = "") -> Plan:
    """dialog: True/False - foydalanuvchi aytgan, None - matnga qarab aniqlanadi. style - butun matn ohangi."""
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    names = find_dialog(text)
    on = bool(names) if dialog is None else dialog
    script = parse_script(text, on, set(names))          # ovozi tanlanmagan so'zlovchi ham topiladi: ismi o'qilib ketmaydi
    plan = Plan(unknown=script.unknown, voice=default, dialog=on)
    plan.roles = cast(script.speakers, speakers or {}, default, voices) if on else []
    voice_of = {r.name: r.voice for r in plan.roles}

    def add(group: list[Segment]) -> None:
        who = group[0].speaker
        mood = next((s.emotion for s in group if s.emotion), None) or style
        raw = [Segment(s.kind, s.text, mood, who, line=s.line, source=s.source) for s in group]
        spoken = _spoken(raw, read_numbers, lexicon)
        if not re.search(r"\w", spoken):                         # o'qiladigan so'z yo'q: "—", emoji
            if plan.units and any(re.search(r"\.\.|\u2026", s.source or s.text) for s in raw):
                plan.units[-1].pause = (plan.units[-1].pause or 0) + SILENCE       # "Bola: ..." - u jim qoldi
            return
        source = re.sub(r"\s+", " ", " ".join(s.source for s in raw if s.source)).strip()
        plan.units.append(Unit(raw, spoken, source, voice_of.get(who, default) if who else default, mood, who,
                               raw[0].line))

    cur: list[Segment] = []
    for seg in script.segments:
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
                         or (part.kind == "text" and worded and part.emotion != next(
                             s.emotion for s in reversed(cur) if s.kind == "text"))
                         or (part.kind == "text" and last.kind == "text")):
                add(cur)
                cur = []
            cur.append(part)
    if cur:
        add(cur)
    _attach_sounds(plan.units)
    if not any(_has_voice(u) for u in plan.units):
        raise TTSError("Matn yozing: o\u02bbqiladigan so\u02bbz topilmadi.", "text")
    for u in plan.units:
        u.key = hashlib.sha1("\x1f".join([salt, u.voice, u.emotion or "", u.text]).encode()).hexdigest()[:16]
    return plan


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
            nxt.segments = [Segment(s.kind, s.text, nxt.emotion, s.speaker, line=s.line) for r in run for s in r.segments] + nxt.segments
            nxt.text = " ".join([r.text for r in run] + [nxt.text])
            del units[i:j]
            continue
        elif prv and prv.voice == u.voice and prv.speaker == u.speaker and prv.pause is None:
            prv.segments += [Segment(s.kind, s.text, prv.emotion, s.speaker, line=s.line) for s in u.segments]
            prv.text = f"{prv.text} {u.text}"
            prv.pause, prv.soft = u.pause, prv.soft or u.soft
        else:
            i += 1
            continue
        units.pop(i)


def reading_changes(text: str, read_numbers: bool = True, lexicon: dict | None = None) -> list[dict]:
    """Foydalanuvchiga ko'rsatish uchun: qaysi yozuv qanday o'qiladi ("50%" -> "ellik foiz")."""
    names = find_dialog(text)
    script = parse_script(text, bool(names), set(names))
    out: list[dict] = []
    seen = set()
    for seg in script.segments:
        if seg.kind != "text":
            continue
        for c in changes(seg.text, read_numbers, lexicon):
            key = (c["from"], c["to"])
            if key not in seen:
                seen.add(key)
                out.append(c)
    return out
