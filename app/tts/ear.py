"""Quloq: tayyor gapni shu kompyuterning o'zida eshitib, matn bilan solishtiradi. Ixtiyoriy, alohida yuklab olinadi.

Nutqni tanish modeli gapni qayta yozib beradi. So'z tushib qolgan, ortiqcha so'z qo'shilgan yoki so'z buzilgan bo'lsa,
dvigatel gapni qayta o'qiydi. Talaffuz chiroyi, aksent va tabiiylikni bilmaydi: ularni odam qulog'i baholaydi.

uzinfocom-edu-ai/asr-uz-fastconformer-large (FastConformer CTC, 701 soat o'zbekcha nutq), Apache-2.0; ONNX nusxasi - OpenVoiceOS.
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .. import listen
from ..normalize import normalize
from .base import RATE
from .cores import threads, tune
from .saida import respell

REPO, REVISION = "OpenVoiceOS-Model-Exports/asr-uz-fastconformer-large-onnx", "45095a411d49d9e17c922640839ec723a9aaf284"
FILES = {
    "model.onnx": (458160971, "c89637efeb484e782dafecd98bb467850cd2c8daeabd987092c46be13e2aceeb"),
    "vocab.txt": (9759, "e742d3497df7ae6a82caa92d4bb5a72bdc564f9b718ac1e3914145344ee22c72"),
}
EXTRA, BROKEN = "ortiqcha yoki takror so\u02bbz", "so\u02bbz buzilgan bo\u02bblishi mumkin"
HEARING, SIZE, WINDOW, HOP = 16000, 512, 400, 160       # model shu chastotada eshitadi; 25 ms oyna, 10 ms qadam
PADS = (0.5, 1.0, 0.8)                                  # gap chetiga qo'shiladigan jimlik: ba'zan bittasida hech narsa eshitmaydi


def _filters(bands: int = 80) -> np.ndarray:
    """Quloqqa mos 80 ta chastota oralig'i (Slaney shkalasi, NeMo dagidek)."""
    steps = np.linspace(0, 15 + 27 * np.log(HEARING / 2000) / np.log(6.4), bands + 2)
    edge = np.where(steps < 15, steps * 200 / 3, 1000 * np.exp((steps - 15) * np.log(6.4) / 27))
    f = np.fft.rfftfreq(SIZE, 1 / HEARING)[:, None]
    rise, fall = (f - edge[:-2]) / (edge[1:-1] - edge[:-2]), (edge[2:] - f) / (edge[2:] - edge[1:-1])
    return (np.clip(np.minimum(rise, fall), 0, None) * 2 / (edge[2:] - edge[:-2])).astype(np.float32)


_FILTERS = _filters()
_SOFT = np.pad(np.hanning(WINDOW), (SIZE - WINDOW) // 2).astype(np.float32)
_LOW = (np.sinc((np.arange(97) - 48) / 3.2) / 3.2 * np.kaiser(97, 8) * 2).astype(np.float32)          # 48 kHz da 7,5 kHz dan pasti


def features(x: np.ndarray) -> tuple[np.ndarray, int]:
    """float32 24 kHz -> model kutadigan spektr (80 x kadr) va kadrlar soni."""
    wide = np.zeros(2 * len(x), np.float32)
    wide[::2] = x
    y = np.convolve(wide, _LOW, "same")[::3]                      # 24 -> 48 -> 16 kHz
    y = np.pad(np.concatenate([y[:1], y[1:] - 0.97 * y[:-1]]), SIZE // 2)
    frames = np.lib.stride_tricks.sliding_window_view(y, SIZE)[::HOP] * _SOFT
    mel = np.log(np.abs(np.fft.rfft(frames)).astype(np.float32) ** 2 @ _FILTERS + 2.0 ** -24)
    n = (len(y) - SIZE) // HOP
    mel = (mel - mel[:n].mean(0)) / (mel[:n].std(0, ddof=1) + 1e-5)
    mel[n:] = 0
    return mel.T.astype(np.float32), n


@dataclass
class Heard:
    """Nima eshitildi va u matndan qancha farq qiladi."""
    text: str = ""
    wrong: int = 0                                      # noto'g'ri, tushgan va ortiqcha harflar
    total: int = 1
    missing: list[str] = field(default_factory=list)
    faults: list[str] = field(default_factory=list)

    @property
    def doubt(self) -> bool:
        """Tinglovchining o'zi adashadiganidan ko'proq farq bormi: aniq xato bo'lmasa ham yana bir marta o'qib ko'rishga arziydi."""
        return self.wrong > max(1, 0.05 * self.total)


def words(text: str) -> list[str]:
    """Solishtiriladigan ko'rinish: brendlar aytilishicha, "-inchi"siz ("26-dekabr"ni model "yigirma olti-dekabr" deb yozadi)."""
    text = re.sub(r"\[[^\]]*\]|<[^>]*>", " ", text)
    found = (listen.letters(re.sub(r"(?<=\w)i?nchi\b", "", w, flags=re.I)) for w in re.split(r"[\s\-\u2013\u2014/]+", respell(text)))
    return [w for w in found if w]


def _distance(a: str, b: str) -> int:
    row, other, at = np.arange(len(b) + 1), np.array([ord(c) for c in b]), np.arange(len(b) + 1)
    for i, c in enumerate(a, 1):
        row = np.concatenate([[i], np.minimum(row[1:] + 1, row[:-1] + (other != ord(c)))])
        row = np.minimum.accumulate(row - at) + at                # qo'shilgan harf: chapdan bittalab
    return int(row[-1])


def judge(text: str, heard: str) -> Heard:
    """Eshitilganini matn bilan solishtiradi."""
    want, got = words(text), words(normalize(heard))
    out, extra = Heard(heard, _distance("".join(want), "".join(got)), max(1, len("".join(want)))), []
    if not out.doubt:
        return out
    for op, a, b, c, d in difflib.SequenceMatcher(None, want, got, autojunk=False).get_opcodes():
        left, right = (listen.sound("".join(x)) for x in (want[a:b], got[c:d]))
        if op == "equal" or left and right and difflib.SequenceMatcher(None, left, right, autojunk=False).ratio() >= 0.6:
            continue
        if len(right) < 0.5 * len(left):
            out.missing += want[a:b]
        elif len(left) < 0.5 * len(right):
            extra += got[c:d]
    if listen.serious(out.missing, " ".join(want)):
        out.faults.append(listen.LOST)
    if sum(map(len, extra)) >= 4:
        out.faults.append(EXTRA)
    if not out.faults and out.wrong > max(3, 0.15 * out.total):
        out.faults.append(BROKEN)
    return out


class Ear:
    """Xotiradagi model (800 MB atrofida)."""

    def __init__(self, folder: Path):
        import onnxruntime as ort
        options = ort.SessionOptions()
        options.intra_op_num_threads, options.inter_op_num_threads = threads(), 1
        options.log_severity_level = 3
        tune(options)
        self.folder = folder
        self.signs = [line.rsplit(" ", 1)[0].replace("\u2581", " ") for line in (folder / "vocab.txt").read_text(encoding="utf-8").splitlines()]
        self.model = ort.InferenceSession(str(folder / "model.onnx"), options, providers=["CPUExecutionProvider"])

    def write(self, x: np.ndarray) -> str:
        """Eshitganini yozadi. x - float32, 24 kHz."""
        mel, n = features(x)
        best = self.model.run(["logprobs"], {"audio_signal": mel[None], "length": np.array([n], np.int64)})[0][0].argmax(-1)[:(n - 1) // 8 + 1]
        blank = len(self.signs) - 1
        return "".join(self.signs[t] for t, before in zip(best, [blank, *best[:-1]]) if t != blank and t != before).strip()

    def check(self, x: np.ndarray, text: str) -> Heard:
        """Matn eshitildimi. Shubha bo'lsa, chetidagi jimlikni o'zgartirib yana eshitadi: tinglovchi ham adashadi."""
        best = None
        for pad in PADS:
            quiet = np.zeros(int(pad * RATE), np.float32)
            now = judge(text, self.write(np.concatenate([quiet, x, quiet])))
            if best is None or now.wrong < best.wrong:
                best = now
            if not best.doubt:
                break
        return best
