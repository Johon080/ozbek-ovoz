"""Sahifaning ruscha tarjimasi: oʻzbekcha yozuv oʻzgarsa-yu, static/til.js dagi lugʻat yangilanmasa, shu yerda bilinadi."""
import re
from html.parser import HTMLParser
from pathlib import Path

STATIC = Path(__file__).parent.parent / "static"
SAME = {"Google", "WAV", "MP3", "ASMR"}                                  # ikkala tilda bir xil


class Words(HTMLParser):
    """Sahifada koʻrinadigan va oʻqib eshittiriladigan yozuvlar. translate="no" ichidagilari - nom va foydalanuvchi matni."""
    EMPTY = {"meta", "link", "input", "br", "img", "use", "path", "rect", "circle", "source"}

    def __init__(self):
        super().__init__()
        self.found, self.open = [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        hidden = bool(self.open and self.open[-1]) or tag in ("script", "style", "head", "symbol", "noscript") or a.get("translate") == "no"
        if not hidden:
            self.found += [a[k] for k in ("aria-label", "title", "placeholder") if a.get(k)]
        if tag not in self.EMPTY:
            self.open.append(hidden)

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        if self.open and tag not in self.EMPTY:
            self.open.pop()

    def handle_data(self, data):
        text = " ".join(data.split())
        if re.search(r"[^\W\d_]{2}", text) and not (self.open and self.open[-1]):
            self.found.append(text)


def dictionary() -> set[str]:
    source = (STATIC / "til.js").read_text(encoding="utf-8")
    body = source[source.index("const RU = {"):source.index("const MANNER")]
    return set(re.findall(r'"((?:[^"\\]|\\.)*)": "', body))


def test_every_word_of_the_page_has_russian():
    page = Words()
    page.feed((STATIC / "index.html").read_text(encoding="utf-8"))
    assert len(page.found) > 120
    known = dictionary() | SAME
    assert not [t for t in page.found if t not in known and not re.fullmatch(r"\d+ belgi|.+: tinglash", t)]      # bular qoida bilan


def test_messages_of_the_page_have_russian():
    """Xabar oynasi, xato va tugma nomlari (sonsiz yozuvlar; son yoki nom qoʻshiladiganlari til.js dagi RULES da)."""
    known, missing = dictionary(), []
    for name in ("studio.js", "ustaxona.js"):
        code = (STATIC / name).read_text(encoding="utf-8")
        for text in re.findall(r'(?:toast|fault|say)\("([^"]+)"|label: "([^"]+)"', code):
            text = text[0] or text[1]
            if text not in known:
                missing.append(text)
    assert not missing


def test_hints_of_the_two_pronunciations_have_russian():
    code = (STATIC / "studio.js").read_text(encoding="utf-8")
    hints = re.findall(r'(?:diktor|toshkent|""): "([^"]+)",', code[code.index("const SPEECH = {"):code.index("const THREADS")])
    assert len(hints) == 3 and not [h for h in hints if h not in dictionary()]


def test_styles_and_sounds_have_russian():
    from app import manners, scene
    from app.emotions import EMOTIONS, EVENTS
    known = dictionary() | SAME
    words = [m.label for m in manners.MANNERS.values()] + [m.note for m in manners.MANNERS.values()] + list(manners.GROUPS)
    words += [p["label"] for p in manners.preset_list(True)] + [p["note"] for p in manners.preset_list(True)] + [p["why"] for p in manners.preset_list(True) if p.get("why")]
    words += [v["label"] for v in EMOTIONS.values()] + [v["label"] for v in EVENTS.values()]
    words += [v[0] for v in scene.AMBIENCE.values()] + [v[0] for v in scene.EFFECTS.values()]
    assert not [w for w in words if w not in known]


def test_voices_have_russian():
    import asyncio

    from app.tts import ALL_ENGINES, gapiring, gemini
    known, words = dictionary(), set()
    for v in [*asyncio.run(ALL_ENGINES["gemini"].voices()), *map(gemini._made_voice, gemini.MADE), *(x for x in gapiring.VOICES if x.base)]:
        words |= {v.group, *v.note.split(", "), *([] if v.id in gemini.PLAIN else [v.name])}
    assert not [w for w in words if w not in known]
    assert not {w for w in re.findall(r'\["([^"]+)", \(v\) =>', (STATIC / "studio.js").read_text(encoding="utf-8"))} - known


def test_what_is_heard_in_the_audio_has_russian(monkeypatch):
    """Tayyor audio yonidagi ogohlantirishlar serverdan keladi: ular ham ruscha boʻlsin."""
    from app import listen
    from app.tts import ALL_ENGINES, ear, gapiring, gemini
    from app.tts.base import Unit
    engine = ALL_ENGINES["gapiring"]
    monkeypatch.setattr(engine.store, "folder", lambda quality: None)
    notes = [n["text"] for n in engine.remarks([Unit([], "qarz besh milliard so\u02bbm", "", "f1")])]
    assert len(notes) == 1
    words = [*gemini.DEFECTS, *listen.WORD_FAULTS, ear.EXTRA, ear.BROKEN, gapiring.LENGTH, gapiring.HUM, gapiring.EAR.note, *notes]
    assert not [w for w in words if w not in dictionary()]
