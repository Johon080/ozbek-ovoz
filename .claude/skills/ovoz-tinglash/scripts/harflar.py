#!/usr/bin/env python3
"""Harfma-harf eshitish: o' va o, g' va g, x va h, q va k ajratib aytilganmi, gap boshqa tilga og'ib ketmaganmi.

  harflar.py ovoz.mp3 --matn "Aytilishi kerak bo'lgan matn"
  harflar.py a.mp3 b.mp3 c.mp3 --matn "Hammasi o'qigan bir xil matn"        ovozlarni solishtirish

Tinglovchi - ochiq "Omnilingual" modeli (1600 til, Apache 2.0). Til aytilmaydi: qaysi tilni eshitsa, o'sha tilning
yozuvida yozadi. Birinchi safar modelni (292 MB) o'zi yuklab oladi. Kalit kerak emas, audio hech qayerga yuborilmaydi.
Kutubxona: pip install onnxruntime. Natijani qanday o'qish: ../SKILL.md, "Harfma-harf eshitish" bo'limi.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from app.normalize import normalize  # noqa: E402

NAME = "sherpa-onnx-omnilingual-asr-1600-languages-300M-ctc-v2-int8-2026-02-05"
URL = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{NAME}.tar.bz2"
SHA256 = "951b32409aade32bd525310bb39e9666773ba3fc611a39e817f620936d76c631"
CACHE = Path(os.environ.get("OVOZ_MODEL_DIR") or Path.home() / ".cache" / "ovoz-tinglash")
RATE = 16000

# Harfning ikki yozuvi: model o'zbekchani ba'zan lotinda, ba'zan kirillda yozadi, ikkalasi teng hisoblanadi.
CYRILLIC = dict(zip("abvgdjziyklmnoprstufxqh", "абвгджзийклмнопрстуфхқҳ"))
SPELL = {"o'": ["o'", "ў"], "g'": ["g'", "ғ"], "sh": ["sh", "ш"], "ch": ["ch", "ч"], "ya": ["ya", "я", "йа"],
         "yu": ["yu", "ю"], "ye": ["ye", "е"], "yo": ["yo", "ё"], "e": ["e", "э", "е"], " ": [" "]}
TWIN = {"o'": "o", "o": "o'", "g'": "g", "g": "g'", "x": "h", "h": "x", "q": "k", "k": "q"}
# Model sonni raqam bilan yozadi ("30"), shuning uchun son so'zlaridagi harflar o'lchanmaydi
NUMBER = re.compile(r"(o'n|yigirma|o'ttiz|qirq|to'qson|to'qqiz|to'rt|ikki|sakkiz|yuz|ming)")


# ---------------------------------------------------------------- model
def model_dir() -> Path:
    home = CACHE / NAME
    if (home / "model.int8.onnx").is_file() and (home / "tokens.txt").is_file():
        return home
    CACHE.mkdir(parents=True, exist_ok=True)
    print("Model yuklanmoqda (292 MB, bir marta)...", file=sys.stderr)
    pack = CACHE / "model.tar.bz2"
    urllib.request.urlretrieve(URL, pack)
    if hashlib.sha256(pack.read_bytes()).hexdigest() != SHA256:
        pack.unlink()
        raise SystemExit("Yuklangan fayl kutilganidan boshqacha: ishlatilmadi.")
    home.mkdir(exist_ok=True)
    with tarfile.open(pack) as tar:                        # faqat kerakli ikki fayl, yo'li o'zimizniki
        for name in ("tokens.txt", "model.int8.onnx"):
            with tar.extractfile(f"{NAME}/{name}") as src, open(home / name, "wb") as out:
                while block := src.read(1 << 20):
                    out.write(block)
    pack.unlink()
    return home


class Ear:
    def __init__(self) -> None:
        try:
            import onnxruntime as ort
        except ImportError:
            raise SystemExit("Kutubxona kerak: pip install onnxruntime")
        home = model_dir()
        self.ids: dict[str, int] = {}
        for line in (home / "tokens.txt").read_text(encoding="utf-8").splitlines():
            token, _, i = line.rpartition(" ")
            self.ids[token or " "] = int(i)
        self.tokens = {i: t for t, i in self.ids.items()}
        self.session = ort.InferenceSession(str(home / "model.int8.onnx"), providers=["CPUExecutionProvider"])

    def listen(self, x: np.ndarray) -> np.ndarray:
        """Har 20 ms uchun har harfning ehtimoli."""
        x = (x - x.mean()) / (x.std() + 1e-7)
        y = self.session.run(None, {"x": x[None].astype(np.float32)})[0][0].astype(np.float64)
        y = np.exp(y - y.max(1, keepdims=True))
        return y / y.sum(1, keepdims=True)

    def write(self, p: np.ndarray) -> str:
        """Model eshitgan matn (til aytilmagan holda)."""
        out, last = [], 0
        for i in p.argmax(1):
            if i != last and i:
                out.append(self.tokens[int(i)])
            last = i
        return "".join(t for t in out if not t.startswith("<"))


# ---------------------------------------------------------------- matnni ovozga majburan tekislash (CTC)
def letters(text: str) -> list[str]:
    t = re.sub(r"[ʻʼ‘’`´]", "'", text.lower())
    t = re.sub(r"(?<![og])'", "", t)
    t = re.sub(r"\s+", " ", re.sub(r"[^a-z' ]", " ", t)).strip()
    return re.findall(r"o'|g'|sh|ch|y[aue](?!')|yo(?!')|.", t)


class Graph:
    """Bir nechta matn bir yo'la: har biri alohida zanjir, harf bir necha yozilishda bo'lishi mumkin."""

    def __init__(self, ids: dict[str, int]) -> None:
        self.ids, self.token, self.text, self.src, self.dst, self.first, self.last = ids, [], [], [], [], [], []

    def node(self, token: int, text: int) -> int:
        i = len(self.token)
        self.token.append(token)
        self.text.append(text)
        self.arc(i, i)
        return i

    def arc(self, a: int, b: int) -> None:
        self.src.append(a)
        self.dst.append(b)

    def add(self, units: list[str], text: int) -> None:
        blank = self.node(0, text)
        self.first.append(blank)
        ends = [(blank, 0)]
        for n, u in enumerate(units):
            new = []
            for spelling in SPELL.get(u) or [u] + ([CYRILLIC[u]] if u in CYRILLIC else []):
                before = list(ends)
                for k, char in enumerate(spelling):
                    token = self.ids[char]
                    i = self.node(token, text)
                    for j, other in before:
                        if other != token:
                            self.arc(j, i)
                    if n == 0 and k == 0:
                        self.first.append(i)
                    if k < len(spelling) - 1:
                        gap = self.node(0, text)
                        self.arc(i, gap)
                        before = [(i, token), (gap, 0)]
                    else:
                        new.append((i, token))
            blank = self.node(0, text)
            for i, _ in new:
                self.arc(i, blank)
            ends = new + [(blank, 0)]
        self.last += [i for i, _ in ends]

    def score(self, p: np.ndarray) -> np.ndarray:
        """Har matnning log-ehtimoli."""
        token, text = np.array(self.token), np.array(self.text)
        src, dst, size, count = np.array(self.src), np.array(self.dst), len(self.token), max(self.text) + 1
        a = np.zeros(size)
        a[self.first] = p[0, token[self.first]]
        total = np.zeros(count)
        for t in range(len(p)):
            if t:
                a = np.bincount(dst, a[src], size) * p[t, token]
            mass = np.maximum(np.bincount(text, a, count), 1e-300)
            total += np.log(mass)
            a /= mass[text]
        end = np.bincount(text[self.last], a[self.last], count)
        return total + np.log(np.maximum(end, 1e-300))


def measure(ear: Ear, p: np.ndarray, text: str) -> tuple[float, list[tuple[str, str, str, float]]]:
    """(bir harfga o'rtacha log-ehtimol, [(harf, o'xshashi, so'z, ustunlik)]). Ustunlik > 0 - to'g'ri tovush eshitildi."""
    p = np.maximum(p, 1e-7)
    units = letters(text)
    graph, asked = Graph(ear.ids), []
    graph.add(units, 0)
    for i, u in enumerate(units):
        if u not in TWIN or (u == "g" and i and units[i - 1] == "n"):      # "ng" bitta tovush
            continue
        a, b = i, i
        while a and units[a - 1] != " ":
            a -= 1
        while b < len(units) and units[b] != " ":
            b += 1
        word = "".join(units[a:b])
        if NUMBER.match(word):
            continue
        asked.append((u, TWIN[u], word))
        graph.add(units[:i] + [TWIN[u]] + units[i + 1:], len(asked))
    v = graph.score(p)
    return v[0] / len(units), [(*q, float(v[0] - z)) for q, z in zip(asked, v[1:])]


# ---------------------------------------------------------------- qaysi til yozuvida yozildi
def language(read: str) -> str:
    w = re.sub(r"[^\w']", "", read.lower())
    n = max(1, len(w))
    turkic = sum(c in "üöşçığəâîû" for c in w)
    kazakh = sum(c in "әіңөүұһ" for c in w)
    cyrillic = sum("а" <= c <= "ё" or c in "ўқғҳ" for c in w)
    latin = sum("a" <= c <= "z" or c == "'" or c.isdigit() for c in w)
    if n - turkic - kazakh - cyrillic - latin > 0.08 * n:
        return "boshqa yozuv"
    if turkic > 0.04 * n:
        return "ozarbaycha yoki turkcha"
    if kazakh > 0.04 * n:
        return "qozoqcha yoki qirg'izcha"
    return "o'zbekcha"


def load(path: str, semitones: float = 0) -> np.ndarray:
    """16 kHz mono. semitones - shuncha yarim ton pasaytirilgan, tezligi o'zgarmagan: model bolalar va juda ingichka
    ovozni yaxshi eshitmaydi (sinovda bola ovozi 5 yarim ton pasaytirilganda matn deyarli xatosiz yozildi)."""
    k = 2 ** (semitones / 12)
    pitch = f"aresample=48000,asetrate={48000 / k:.0f},aresample={RATE},atempo={k:.5f}" if semitones else "anull"
    run = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-af", pitch, "-ar", str(RATE), "-f", "f32le", "-"],
                         capture_output=True)
    if run.returncode or not run.stdout:
        raise SystemExit(f"{path}: audio ochilmadi. {run.stderr.decode(errors='replace')[:200]}")
    return np.frombuffer(run.stdout, np.float32)


def main() -> int:
    ap = argparse.ArgumentParser(description="Harfma-harf eshitish")
    ap.add_argument("audio", nargs="+")
    ap.add_argument("--matn", required=True)
    a = ap.parse_args()
    ear, text, bad = Ear(), normalize(a.matn), 0
    for path in a.audio:
        best = None
        for semitones in (0, 3, 5):
            p = ear.listen(load(path, semitones))
            got = (*measure(ear, p, text), ear.write(p), semitones)
            best = got if best is None or got[0] > best[0] else best
            if best[0] > -0.5:                                                     # yetarlicha aniq eshitildi
                break
        score, asked, read, semitones = best
        weak = [q for q in asked if q[3] < 0]
        tongue = language(read)
        ok = tongue == "o'zbekcha" and score > -1 and len(weak) <= max(1, 0.15 * len(asked))
        bad += not ok
        print(f"{Path(path).name}: {'JOYIDA' if ok else 'QARAB CHIQING'}")
        print(f"  eshitildi ({tongue}{f', {semitones} yarim ton pasaytirilgan' if semitones else ''}): {read}")
        print(f"  aniqlik {score:.2f} (0 ga yaqin - aniq), o'xshash harflar {len(asked) - len(weak)}/{len(asked)}"
              + (": sust " + ", ".join(f"{w} ({u}, {t} kabi)" for u, t, w, _ in weak) if weak else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
