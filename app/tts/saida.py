"""Saida: Gapiring yonidagi ikkinchi lokal model (Silero v5, uzb_saida). Bitta ayol ovozi, uslubi bitta, juda yengil va tez.

Model kirill yozuvda o'qiydi: matn imlo bo'yicha kirillga o'tkaziladi, brend va qisqartmalar aytilishicha yoziladi.
Hech qanday tasodif yo'q: bir xil matn har safar bir xil o'qiladi. "Boshqacha o'qi" deyilganda sur'at va ton ozgina o'zgaradi.

Silero Team (https://github.com/snakers4/silero-models), v5_cis_base_nostress, MIT litsenziyasi (LICENSE_CIS).
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

import numpy as np

from .cores import threads, tune

REPO, REVISION = "LeCogito/tts-silero-v5-cis-base", "7b3ff43adae1223c4feb135e428a9fc23e267ddc"       # shu modelning ONNX nusxasi
FILES = {
    "acoustic.opt.onnx": (30324992, "5f06be65f465ebe4eea53ca36a045fb05970fcb3796cf98e876bf5c10338d265"),
    "vocoder.opt.onnx": (58284720, "bb555ab482ac97fff01928ac3660141a765ee8e2b271e6837681655101ce7b78"),
    "frontend.json": (13545, "d5ccd12d22511826f3700f55367f2d387611acca59754f410016d5ec95834bf6"),
    "MODEL-LICENSE.txt": (1076, "a27fc071e03323fecda8a6ba416109bf36811801fa0c95e4371cf9105848718d"),
}
PACES = {"tez": 1.25, "sekin": 0.78}                 # sur'at: shuncha barobar tez
TAKES = ((1.0, 1.0), (0.92, 0.98), (1.09, 1.03), (0.95, 1.04), (1.07, 0.96))       # (sur'at, ton): birinchisi asosiy o'qish
VARIANTS = len(TAKES) - 1                            # boshqacha o'qishlar soni

# Aytilishi yozilishidan farq qiladigan so'zlar. Ro'yxatda yo'g'ini foydalanuvchi talaffuz lug'atiga yozadi.
FOREIGN = {
    "iphone": "ayfon", "ipad": "aypad", "apple": "epl", "xiaomi": "shaomi", "huawei": "xuavey", "honor": "xonor", "windows": "vindous",
    "google": "gugl", "youtube": "yutub", "facebook": "feysbuk", "whatsapp": "vatsap", "chatgpt": "chat ji-pi-ti", "wi-fi": "vay-fay",
    "wifi": "vay-fay", "bluetooth": "blutuz", "power bank": "pauer bank", "powerbank": "pauer bank", "click": "klik", "payme": "peymi",
    "online": "onlayn", "offline": "oflayn", "max": "maks", "plus": "plyus", "cashback": "keshbek", "office": "ofis", "business": "biznes",
    "center": "sentr", "city": "siti",
}
SHORT = {"SMS": "es-em-es", "USB": "yu-es-bi", "PDF": "pi-di-ef", "QR": "kyu-ar", "TV": "tivi", "IT": "ay-ti", "VIP": "vip", "HR": "eych-ar",
         "SMM": "es-em-em", "CEO": "si-i-o", "GPS": "ji-pi-es", "CNN": "si-en-en", "BBC": "bi-bi-si"}          # faqat bosh harfda: "it" - hayvon
_END = r"(?=(?:(?:lar)?(?:ning|ni|gacha|ga|ka|dagi|dan|da|i|im|imiz|ingiz)?|si|lik|chi)\b)"
_FOREIGN = re.compile(r"\b(" + "|".join(sorted(map(re.escape, FOREIGN), key=len, reverse=True)) + ")" + _END, re.I)
_SHORT = re.compile(r"\b(" + "|".join(SHORT) + ")" + _END)
_NAMES = dict(zip("BCDFGHJKLMNPQRSTVWXYZ", ("be", "se", "de", "ef", "ge", "ha", "je", "ka", "el", "em", "en", "pe", "qe", "er", "es", "te", "ve",
                                            "ve", "xa", "ye", "ze")))
_LETTERS = dict(zip("abdefgijklmnopqrstuvxyzhwc'", "абдефгижклмнопқрстувхйзҳвкъ"))
_PLAIN = {"\u0131": "i", "\u00f8": "o", "\u00e6": "e", "\u0153": "o", "\u00df": "ss", "\u0142": "l", "\u0111": "d", "\u00fe": "t", "\u00f0": "d", "\u015f": "sh", "\u00e7": "ch"}
_VOWEL = "аоуиеўэёюя"


def respell(text: str) -> str:
    """Brend va qisqartmalar aytilishicha: "iPhone'ni" -> "ayfonni", "BMT" -> "be-em-te"."""
    text = _SHORT.sub(lambda m: SHORT[m[1]], _FOREIGN.sub(lambda m: FOREIGN[m[1].lower()], text))
    return re.sub(r"\b([B-DF-HJ-NP-TV-XZ]{2,5})\b(?!['\u02bb\u02bc])", lambda m: "-".join(_NAMES[c] for c in m[1]), text)


def cyrillic(text: str) -> str:
    """O'zbek lotin yozuvi -> kirill, imlo bo'yicha: so'z boshida va unlidan keyin e = \u044d, yo/yu/ya/ye = \u0451/\u044e/\u044f/\u0435."""
    s = re.sub("[\u02bb\u02bc\u2018\u2019`\u00b4]", "'", text).lower()
    s = re.sub(r"[\u00c0-\u024f]", lambda m: _PLAIN.get(m[0]) or unicodedata.normalize("NFKD", m[0])[0], s)            # caf\u00e9, M\u00fcller
    s = re.sub(r"s'(?=h)", "\u0441", s)                                                    # Is'hoq: s va h alohida
    s = s.replace("yo'", "\u0439\u045e").replace("o'", "\u045e").replace("g'", "\u0493").replace("sh", "\u0448").replace("ch", "\u0447")
    s = re.sub(r"ts(?=iya|ion|ent|ikl)", "\u0446", s)                                      # konstitutsiya
    s = re.sub(r"(?<=[bcdfgjklmnpqrstvxz])ye", lambda m: "\u044a\u0435" if s[m.start() - 1] == "b" else "\u044c\u0435", s)   # obyekt, premyera
    s = s.replace("yo", "\u0451").replace("yu", "\u044e").replace("ya", "\u044f").replace("ye", "\u0435")
    s = re.sub(rf"(^|[^a-z\u0400-\u04ff']|[aiou{_VOWEL}])e", lambda m: m[1] + "\u044d", s)
    return "".join(_LETTERS.get(c, c) for c in s)


def _wave(mag: np.ndarray, x: np.ndarray, y: np.ndarray, n: int = 2400, hop: int = 600) -> np.ndarray:
    """Vokoder bergan spektr -> to'lqin (ISTFT)."""
    w = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(n) / n)
    frames = np.fft.irfft(mag[0] * (x[0] + 1j * y[0]), n, axis=0) * w[:, None]
    count = frames.shape[1]
    out = np.zeros(n + hop * (count - 1))
    size = np.zeros_like(out)
    for i in range(count):
        out[i * hop:i * hop + n] += frames[:, i]
        size[i * hop:i * hop + n] += w * w
    cut = (n - hop) // 2
    return out[cut:-cut] / size[cut:-cut]


_HALF = np.sinc(0.48 * (np.arange(95) - 47)) * 0.48 * np.kaiser(95, 7)                     # 48 kHz -> 24 kHz oldidan past chastota filtri


class Saida:
    """Xotiradagi model (200 MB atrofida)."""

    def __init__(self, folder: Path):
        import onnxruntime as ort
        options = ort.SessionOptions()
        options.intra_op_num_threads, options.inter_op_num_threads = threads(), 1
        tune(options)
        self.folder = folder
        front = json.loads((folder / "frontend.json").read_text(encoding="utf-8"))
        self.ids: dict[str, int] = front["symbol_to_id"]
        self.speaker = np.array([front["speaker_to_id"]["uzb_saida"]], np.int64)
        self.acoustic, self.vocoder = (ort.InferenceSession(str(folder / f"{name}.opt.onnx"), options, providers=["CPUExecutionProvider"])
                                       for name in ("acoustic", "vocoder"))

    def say(self, text: str, pace: str | None = None, seed: int = 0) -> np.ndarray:
        """float32, 24 kHz."""
        kind = 1 + seed % VARIANTS if seed else 0
        text = re.sub(r"\s+", " ", cyrillic(respell(text)).replace("\u2014", "-").replace("\u2013", "-")).strip()
        ids = [self.ids["|"], *(self.ids[c] for c in text if c in self.ids and c not in "_~|"), self.ids["~"]]
        fast, tone = TAKES[kind]
        size = (1, len(ids))
        mel = self.acoustic.run(None, {"sequence": np.array([ids], np.int64), "speaker_ids": self.speaker,
                                       "durs_rate": np.full(size, fast * PACES.get(pace or "", 1.0), np.float32),
                                       "pitch_coefs": np.full(size, tone, np.float32)})[0]
        return np.convolve(_wave(*self.vocoder.run(None, {"mel": mel})), _HALF, "same")[::2].astype(np.float32)
