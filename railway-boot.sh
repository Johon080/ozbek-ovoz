#!/bin/sh
# Railway: kod GitHub'dan yuklangach shu skript kutubxonalarni oʻrnatib, saytni ishga tushiradi.
set -e
pip install -q --no-cache-dir -r requirements.txt imageio-ffmpeg
FFMPEG_BIN=$(python -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())')
export FFMPEG_BIN
mkdir -p "${DATA_DIR:-/data}"
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers \
  --timeout-graceful-shutdown 5 --ws-max-size 262144 --ws-per-message-deflate false
