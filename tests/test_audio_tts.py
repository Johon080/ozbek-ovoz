"""Audio yordamchilari va to'liq ovozlashtirish (ffmpeg bilan, soxta dvigatel orqali)."""
import asyncio
import io
import wave

import numpy as np
import pytest

from app.audio import VAD, decode_to_pcm, encode_mp3, encode_wav, mix_music, trim_silence, ulaw_decode, ulaw_encode
from app.tts import ENGINES, make_srt, render_script, speak_pcm
from app.tts.base import AudioChunk, TTSEngine, Voice
from conftest import tone


def test_ulaw_roundtrip():
    pcm = np.array([0, 1000, -1000, 8000, -8000, 32000, -32000], dtype=np.int16)
    back = ulaw_decode(ulaw_encode(pcm)).astype(np.int32)
    err = np.abs(back - pcm.astype(np.int32))
    assert np.all(err <= np.maximum(16, np.abs(pcm.astype(np.int32)) * 0.07))
    assert ulaw_encode(np.array([0], dtype=np.int16)) == b"\xff"


def test_vad_detects_utterance():
    vad = VAD()
    events = []
    pcm = np.concatenate([np.zeros(8000, np.int16), tone(1.0), np.zeros(8000, np.int16)])
    for i in range(0, len(pcm), 160):
        events += vad.feed(pcm[i:i + 160])
    kinds = [e[0] for e in events]
    assert kinds == ["start", "end"]
    utterance = events[1][1]
    assert 0.9 * 8000 < len(utterance) < 2.2 * 8000


def test_vad_ignores_short_click():
    vad = VAD()
    pcm = np.concatenate([np.zeros(8000, np.int16), tone(0.1), np.zeros(8000, np.int16)])
    kinds = []
    for i in range(0, len(pcm), 160):
        kinds += [e[0] for e in vad.feed(pcm[i:i + 160])]
    assert "end" not in kinds


def test_wav_and_trim():
    wav = encode_wav(tone(0.5), 8000)
    with wave.open(io.BytesIO(wav)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getnframes()) == (8000, 1, 4000)
    padded = np.concatenate([np.zeros(4000, np.int16), tone(0.5), np.zeros(4000, np.int16)])
    assert len(trim_silence(padded, 8000)) < 4000 + 2 * 400


def test_ffmpeg_roundtrip():
    async def go():
        mp3 = await encode_mp3(tone(1.0, rate=24000), 24000)
        assert mp3[:3] == b"ID3" or mp3[0] == 0xFF
        pcm = await decode_to_pcm(mp3, 8000)
        assert 0.9 * 8000 < len(pcm) < 1.2 * 8000
        mixed = await mix_music(tone(1.0, rate=24000), 24000, encode_wav(tone(3.0, rate=24000, freq=220), 24000))
        assert len(mixed) >= 24000
    asyncio.run(go())


def test_make_srt_splits_long_lines():
    srt = make_srt([(0.0, 10.0, "Birinchi gap juda uzun. " * 6)], max_chars=40)
    blocks = [b for b in srt.strip().split("\n\n") if b]
    assert len(blocks) > 1
    assert blocks[0].startswith("1\n00:00:00,000 --> ")


class ToneEngine(TTSEngine):
    """Har bir bo'lak uchun 0.3 s ohang qaytaradigan soxta dvigatel; chaqiruvlarni yozib boradi."""
    name = "tone"
    label = "Tone"
    emotion_support = "imitation"

    def __init__(self):
        self.calls = []

    async def voices(self):
        return [Voice("ayol1", "Ayol", "ayol"), Voice("erkak1", "Erkak", "erkak"), Voice("ayol2", "Ayol 2", "ayol")]

    async def synth_segment(self, seg, voice, opts):
        self.calls.append((seg.kind, seg.text, seg.emotion, voice))
        freq = 300 if voice.startswith("ayol") else 150
        return AudioChunk(encode_wav(tone(0.3, rate=24000, freq=freq), 24000), "wav",
                          "whisper" if seg.emotion == "pichirlab" else None)


@pytest.fixture
def tone_engine(monkeypatch):
    eng = ToneEngine()
    monkeypatch.setitem(ENGINES, "tone", eng)
    return eng


def test_render_script_full(tone_engine):
    text = "Ali: [pichirlab] Salom, 5-dekabr kuni keling!\n\nVali: [xursand] Rahmat [kulgi] [pauza 1s] albatta."
    result = asyncio.run(render_script(text, "tone", "ayol1", dialog=True, rate=24000))
    assert result.duration > 1.5
    assert "beshinchi dekabr" in result.text
    assert result.srt.count("-->") == 3        # pauza subtitrni ikkiga bo'ladi
    voices = {call[3] for call in tone_engine.calls}
    assert voices == {"ayol1", "erkak1"}      # ikkinchi so'zlovchiga boshqa jinsdagi ovoz
    assert ("text", "Salom, beshinchi dekabr kuni keling!", "pichirlab", "ayol1") in tone_engine.calls


def test_render_errors(tone_engine):
    from app.tts import TTSError
    with pytest.raises(TTSError):
        asyncio.run(render_script("[pauza 1s]", "tone"))
    with pytest.raises(TTSError):
        asyncio.run(render_script("x" * 50, "tone", max_chars=10))
    with pytest.raises(TTSError):
        asyncio.run(render_script("Salom", "gemini"))   # kalit yo'q


def test_speak_pcm_for_phone(tone_engine):
    pcm = asyncio.run(speak_pcm("[mehribon] Assalomu alaykum!", "tone", "ayol1", rate=8000))
    assert pcm.dtype == np.int16 and 0.2 * 8000 < len(pcm) < 0.5 * 8000
    calls_before = len(tone_engine.calls)
    asyncio.run(speak_pcm("[mehribon] Assalomu alaykum!", "tone", "ayol1", rate=8000))  # kesh
    assert len(tone_engine.calls) == calls_before
