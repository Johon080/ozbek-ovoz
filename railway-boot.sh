#!/bin/sh
# Railway: kod GitHub'dan yuklangach shu skript kutubxonalarni oʻrnatib, saytni ishga tushiradi.
# Versiyalar aniq (requirements.lock): yangi chiqqan kutubxona saytni toʻsatdan buzib qoʻymaydi.
# uv pip'dan bir necha barobar tez; ishlamay qolsa, oddiy pip oʻrnatadi.
set -e
LIBS="-r requirements.lock imageio-ffmpeg==0.8.2"
# Saytning oʻz serverida ishlaydigan ovoz soʻralgan boʻlsa (masalan GAPIRING_MODELS=yengil,saida), uning kutubxonalari ham
if [ -n "$GAPIRING_MODELS" ]; then LIBS="-r requirements-lokal.lock"; fi
PIP="pip install -q --no-cache-dir --root-user-action=ignore --disable-pip-version-check"
{ $PIP uv==0.11.32 && uv pip install -q --system --no-cache $LIBS; } || $PIP $LIBS || $PIP -r requirements.txt imageio-ffmpeg
FFMPEG_BIN=$(python -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())')
export FFMPEG_BIN
# Boʻshagan xotira darhol tizimga qaytadi: uzun matn uchun ham kichik server yetadi
export MALLOC_ARENA_MAX=2 MALLOC_MMAP_THRESHOLD_=262144 MALLOC_TRIM_THRESHOLD_=262144
mkdir -p "${DATA_DIR:-/data}"
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers \
  --timeout-graceful-shutdown 5 --ws-max-size 262144 --ws-per-message-deflate false
