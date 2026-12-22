"""Harfma-harf eshitish vositasi (.claude/skills/ovoz-tinglash/scripts/harflar.py): modelsiz, sun'iy ehtimollarda."""
import importlib.util
from pathlib import Path

import numpy as np
import pytest

SPEC = importlib.util.spec_from_file_location(
    "harflar", Path(__file__).resolve().parents[1] / ".claude/skills/ovoz-tinglash/scripts/harflar.py")
harflar = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(harflar)


class FakeEar:
    ids = {c: i + 1 for i, c in enumerate(" abcdefghijklmnopqrstuvwxyz'абвгдеёжзийклмнопрстуфхцчшъэюяўқғҳ")}


def spoken(text: str) -> np.ndarray:
    """Shu yozuvni aniq aytgan ovozning ehtimollari: har belgi 2 kadr, orasida bo'shliq."""
    p = np.full((3 * len(text) + 1, len(FakeEar.ids) + 1), 1e-5)
    for n, c in enumerate(text):
        p[3 * n + 1:3 * n + 3, FakeEar.ids[c]] = 0.98
    p[::3, 0] = 0.98
    return p / p.sum(1, keepdims=True)


@pytest.mark.parametrize("said, weak", [
    ("bo'ldi qoshiq", []), ("boldi qoshiq", ["bo'ldi"]), ("бўлди қошиқ", []), ("bo'ldi koshik", ["qoshiq", "qoshiq"])])
def test_right_sound_is_told_from_its_twin(said, weak):
    score, asked = harflar.measure(FakeEar, spoken(said), "Bo\u02bbldi, qoshiq!")
    assert [w for _, _, w, margin in asked if margin < 0] == weak
    assert (score > -0.2) == (not weak)


def test_numbers_and_ng_are_not_asked():
    _, asked = harflar.measure(FakeEar, spoken("o'ttiz yangi xat"), "O\u02bbttiz yangi xat")
    assert [(a, w) for a, _, w, _ in asked] == [("x", "xat")]


@pytest.mark.parametrize("read, tongue", [
    ("assalomu alaykum yangi yil", "o'zbekcha"), ("қадим замонда бир деҳқон яшаган экан", "o'zbekcha"),
    ("gözelli gingiz üçün en yaxşısı", "ozarbaycha yoki turkcha"), ("නමa රoස්tamම bොලෂm", "boshqa yozuv")])
def test_language(read, tongue):
    assert harflar.language(read) == tongue
