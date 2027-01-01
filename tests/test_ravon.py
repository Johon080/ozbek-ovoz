"""Ravonlik: keraksiz to'xtashlar qisqaradi, so'ralgani va uslubniki qoladi; bo'g'iq ovoz tiniqlashadi."""
import numpy as np
import pytest

from app.tts import clear
from app.normalize import normalize
from app.tts.breath import respell
from app.tts.ear import words
from app.tts.base import RATE, Clip, Unit
from app.tts.render import COMMA, INNER, _hush, assemble


def sound(*parts: float) -> np.ndarray:
    """Musbat - shuncha soniya ovoz, manfiy - jimlik."""
    return np.concatenate([np.sin(np.arange(int(abs(p) * RATE)) * 2 * np.pi * 220 / RATE).astype(np.float32) * (0.3 if p > 0 else 0) for p in parts])


def read(text: str, *parts: float, tail: float = 0.7, **kw) -> tuple[Unit, Clip]:
    x = sound(*parts)
    return Unit([], text, text, "Kore", **kw), Clip((np.concatenate([x, sound(-tail)]) * 32767).astype(np.int16), len(x) / RATE)


def gaps(*made) -> list[float]:
    track = assemble([u for u, _ in made], [c for _, c in made])
    return [b[0] - a[1] for a, b in zip(track.spans, track.spans[1:])]


def quiet(track) -> list[float]:
    on = np.abs(track.pcm) > 1e-3
    edge = np.flatnonzero(np.diff(np.concatenate([[1], np.convolve(on, np.ones(240), "same") > 0, [1]]).astype(int)))
    return [(b - a + 240) / RATE for a, b in zip(edge[::2], edge[1::2])][1:-1]


def test_short_sentences_do_not_stop_after_each_other():
    hello, long, last = read("Assalomu alaykum.", 1.0), read("Kunning asosiy xabarlari bilan tanishing.", 4.5), read("Bugun havo ochiq.", 1.0)
    first, second = gaps(hello, long, last)
    assert 0.12 <= first < second <= 0.32                                     # uzun gapdan keyin nafas olinadi


def test_asked_pause_and_unhurried_styles_stay():
    assert gaps(read("Va g\u02bbolib.", 1.0, pause=1500), read("Dilnoza!", 1.0)) == pytest.approx([1.5], abs=0.01)
    tale = gaps(read("Bir bor ekan.", 1.0, emotion="narrator-tale"), read("Bir yo\u02bbq ekan.", 1.0, emotion="narrator-tale"))
    slow = gaps(read("Yozib oling.", 1.0, emotion="operator-dictation"), read("Chilonzor tumani.", 1.0, emotion="operator-dictation"))
    assert 0.4 < tale[0] < 0.7 and slow[0] >= 0.7


def test_stop_inside_a_phrase_is_shorter_than_at_a_comma():
    unit, clip = read("Narxi arzon ekan, muddatli to\u02bblovga oyiga beriladi.", 1.0, -0.4, 0.8, -0.5, 1.0)
    comma, inner = quiet(assemble([unit], [clip]))
    assert comma == pytest.approx(COMMA, abs=0.03) and inner == pytest.approx(INNER, abs=0.03)


def test_phone_number_groups_stay_apart():
    unit, clip = read("To\u02bbqson, bir yuz yigirma uch, qirq besh, oltmish yetti.", 0.5, -0.45, 1.3, -0.45, 0.6, -0.45, 0.8)
    assert quiet(assemble([unit], [clip])) == pytest.approx([0.32] * 3, abs=0.03)


def test_wanted_silence_is_not_cut():
    unit, clip = read("Bilmadim\u2026 balki keladi.", 1.0, -0.7, 1.0)
    assert quiet(assemble([unit], [clip])) == pytest.approx([0.7], abs=0.03)


def test_breath_is_not_cut_in_the_middle():
    breath = np.random.default_rng(1).normal(0, 0.004, int(0.3 * RATE)).astype(np.float32)
    assert len(_hush(np.concatenate([np.zeros(int(0.15 * RATE), np.float32), breath]))) / RATE == pytest.approx(0.15, abs=0.03)
    assert len(_hush(np.zeros(RATE, np.float32))) == RATE


def test_plus_is_left_out_only_before_a_phone_number():
    digits = "to\u02bbqqiz yuz to\u02bbqson sakkiz, to\u02bbqson, yuz yigirma uch, qirq besh, oltmish yetti"
    assert respell(f"Telefon: plyus {digits}.") == f"Telefon: {digits}."
    assert respell(normalize("Tel: +7 (495) 123-45-67", True, None)).count("plyus") == 0
    for text in ("Harorat plyus yigirma besh daraja.", "Foyda plyus bir million ikki yuz ellik ming so\u02bbm.", "Ikki plyus ikki to\u02bbrt bo\u02bbladi."):
        assert respell(text) == text


def test_ear_does_not_ask_for_the_plus_of_a_phone_number():
    said = "to\u02bbqqiz yuz to\u02bbqson sakkiz to\u02bbqson yuz yigirma uch qirq besh oltmish yetti"
    assert words(f"Telefon plyus {said}") == words(f"Telefon {said}")


# ====================================================================== tiniqlik
def voice(bright: float) -> np.ndarray:
    """Past chastotali "unli" va 5,5 kHz atrofidagi "s" (butun ovozdan bright dB past)."""
    t = np.arange(3 * RATE) / RATE
    return (0.2 * np.sin(2 * np.pi * 300 * t) + 0.2 * 10 ** (bright / 20) * np.sin(2 * np.pi * 5600 * t)
            + 0.05 * np.sin(2 * np.pi * 1700 * t) + 0.04 * np.sin(2 * np.pi * 3300 * t)).astype(np.float32)


def at(x: np.ndarray, hz: float) -> float:
    return 20 * np.log10(abs(np.vdot(np.exp(2j * np.pi * hz * np.arange(len(x)) / RATE), x)) / len(x) + 1e-9)


def test_dull_voice_becomes_clear_and_keeps_its_core():
    x = voice(-30)
    y = clear.apply(x, clear.curve([x]))
    assert len(y) == len(x) and 4 < at(y, 5600) - at(x, 5600) < 7 and abs(at(y, 300) - at(x, 300)) < 0.3


def test_bright_voice_and_silence_are_left_alone():
    assert at(clear.apply(x := voice(-8), g), 5600) - at(x, 5600) < 0.5 if (g := clear.curve([voice(-8)])) is not None else True
    assert clear.curve([np.zeros(RATE, np.float32)]) is None and clear.curve([]) is None
    assert len(clear.apply(np.zeros(0, np.float32), np.ones(513))) == 0


def test_each_voice_in_a_dialog_gets_its_own_fix():
    units = [Unit([], "a.", "a.", v) for v in ("Kore", "Puck")]
    clips = [Clip((voice(b) * 32767).astype(np.int16), 3.0) for b in (-30, -6)]
    found = clear.curves(units, clips)
    loud = lambda v: float(found[v][round(5600 * clear.SIZE / RATE)]) if v in found else 1.0  # noqa: E731
    assert loud("Kore") > 1.6 > 1.2 > loud("Puck")


def test_dragged_google_reading_is_brought_to_an_announcers_pace():
    """Cho'zib o'qilgan gap tezlashadi, me'yordagisi va sonlisi o'zgarmaydi, ko'pi bilan 1,2 marta."""
    import asyncio

    from app.cutter import weight
    from app.tts import gemini
    from app.tts.base import RATE, Clip, Unit
    text = "Unda bizning do'konga keling, chiroyli sovg'alar sizni kutmoqda."
    amount = "Qarzingiz bir million ikki yuz ellik ming so'm."

    def paced(text, ratio, emotion=None, voice="Puck"):
        speech = ratio * 0.118 * weight(text)
        x = (3000 * np.sin(np.arange(int(speech * RATE)) * 0.05)).astype(np.int16)
        unit = Unit([], text, text, voice, emotion)
        return asyncio.run(gemini._tempo([Clip(x, speech)], [unit]))[0].speech / speech
    assert abs(paced(text, 1.0) - 1) < 0.01 and abs(paced(amount, 1.6) - 1) < 0.01
    assert abs(paced(text, 1.25, "reklama") - 1.08 / 1.25) < 0.02
    assert abs(paced(text, 1.9) - 1 / 1.2) < 0.02
    assert abs(paced(text, 1.5, "sokin") - 1) < 0.01 and abs(paced(text, 1.0, None, "@bobo") - 1 / 0.88) < 0.02     # bobo shoshilmaydi


def test_google_is_not_told_to_sound_like_an_advert_and_skips_the_plus_of_a_phone_number():
    from app.tts import gemini
    from app.tts.breath import PHONE_PLUS
    assert gemini._style("reklama", "Puck") == "" and gemini._style("xursand", "Puck")
    assert gemini._style(None, "@qizaloq") == "" and "mocking" in gemini._style(None, "@yovuz") and gemini._style("xursand", "@yovuz") != gemini._style(None, "@yovuz")
    line = "plyus to'qqiz yuz to'qson sakkiz to'qson bir yuz yigirma uch raqamiga"
    assert PHONE_PLUS.sub("", line).startswith("to'qqiz") and PHONE_PLUS.sub("", "plyus besh daraja") == "plyus besh daraja"


def test_pauses_vary_but_stay_the_same_for_the_same_line():
    from app.tts.render import UNEVEN, vary
    got = [vary(f"Gap {i}.") for i in range(40)]
    assert got == [vary(f"Gap {i}.") for i in range(40)] and UNEVEN[0] <= min(got) < max(got) <= UNEVEN[1] and max(got) - min(got) > 0.4
