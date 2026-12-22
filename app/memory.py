"""Serverga berilgan xotira va bo'shagan xotirani tizimga qaytarish."""
from __future__ import annotations

import contextlib
import ctypes
import gc
from pathlib import Path


def memory_mb(files=("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes")) -> int | None:
    """Konteynerga (Railway, Docker) berilgan xotira, MB. Chegara qo'yilmagan bo'lsa None."""
    for path in files:
        try:
            size = int(Path(path).read_text(encoding="ascii"))
        except (OSError, ValueError):            # bunday fayl yo'q yoki "max"
            continue
        return size // 1_000_000 if size < 1 << 40 else None
    return None


def give_back() -> None:
    """Linux kutubxonasi bo'shagan xotirani o'zida ushlab qoladi: tizimga qaytaradi (o'lchangan: 335 MB o'rniga 91 MB)."""
    gc.collect()
    with contextlib.suppress(OSError, AttributeError):                # Mac va Windowsda bu buyruq yo'q, kerak ham emas
        ctypes.CDLL("libc.so.6").malloc_trim(0)
