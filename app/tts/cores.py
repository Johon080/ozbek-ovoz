"""Lokal model nechta oqimda hisoblaydi. Kichik serverda va oddiy kompyuterda eng tezi har xil (o'lchangan, Gapiring Edge):

  2 yadro: 2 oqim, kutganda aylanib turish yoqiq - 1,99x; 1 oqim, o'chiq - 4,07x
  1 yadro: 0,94x va 4,33x
4 yadroda esa aksincha: 2 oqim va aylanib turish 15-20% tezroq.
"""
from __future__ import annotations

import os
from pathlib import Path

from ..config import settings

FEW = 4                      # shundan kam yadro - kichik server


def cores(place: Path = Path("/sys/fs/cgroup")) -> float:
    """Shu dasturga berilgan yadrolar. Konteynerda (Railway, Docker) bu kompyuternikidan kam: chegarasi alohida yozilgan."""
    n = float(len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 2)
    for quota, period in (("cpu.max", ""), ("cpu/cpu.cfs_quota_us", "cpu/cpu.cfs_period_us")):
        try:
            text = " ".join((place / f).read_text(encoding="ascii") for f in (quota, period) if f)
            given, each = (int(x) for x in text.split())
        except (OSError, ValueError):                              # bunday fayl yo'q yoki "max"
            continue
        if given > 0 and each > 0:
            n = min(n, given / each)
    return n


def threads() -> int:
    return settings.GAPIRING_THREADS or (1 if cores() < FEW else 2)


def tune(options) -> None:
    """ONNX sozlamasi: xotira zaxirasi o'chiq (110 MB kam, tezligi o'sha), kam yadroda ish kutib aylanib turmaydi."""
    options.enable_cpu_mem_arena = False
    if cores() < FEW:
        for kind in ("intra_op", "inter_op"):
            options.add_session_config_entry(f"session.{kind}.allow_spinning", "0")
