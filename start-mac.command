#!/bin/bash
# Oʻzbek Ovoz: Mac'da bitta buyruq bilan ishga tushirish.
#
#   Terminalda:  bash start-mac.command
#   (yoki Terminalga "bash " deb yozib, shu faylni oynaga sudrab tashlang va Enter bosing)
#
# Birinchi marta 2–5 daqiqa oladi: uv, Python 3.12, kutubxonalar va ffmpeg
# shu papkadagi .venv ga oʻrnatiladi. Keyingi safar bir necha soniyada ochiladi.
# Sayt shu Terminal oynasi ochiq turganda ishlaydi.

set -euo pipefail
cd "$(dirname "$0")"

PORT="${PORT:-8000}"
URL="http://localhost:$PORT"

step() { printf '\n\033[1;34m▸ %s\033[0m\n' "$1"; }
fail() { printf '\n\033[1;31m✗ %s\033[0m\n\n' "$1"; exit 1; }

# Sayt shu portda javob beryaptimi (200, parol oʻrnatilgan boʻlsa 401)
responding() {
  local code
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 2 "$URL/api/status" || true)
  [ "$code" = "200" ] || [ "$code" = "401" ]
}

[ -f app/main.py ] && [ -f requirements.txt ] || fail "Bu skriptni ozbek-ovoz papkasining ichidan ishga tushiring."

if responding; then
  step "Sayt allaqachon ishlayapti: $URL"
  open "$URL" 2>/dev/null || true
  exit 0
fi
if command -v lsof >/dev/null 2>&1 && lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  fail "$PORT-port boshqa dastur bilan band. Boshqa portda ochish: PORT=8001 bash start-mac.command"
fi

# 1) uv: Python va kutubxonalarni oʻrnatuvchi (bir marta, ~/.local/bin ga)
export PATH="$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  step "uv oʻrnatilmoqda (Python va kutubxonalarni oʻrnatish uchun, bir marta)…"
  { curl -LsSf https://astral.sh/uv/install.sh \
      || curl -LsSf https://github.com/astral-sh/uv/releases/latest/download/uv-installer.sh; } \
    | env UV_INSTALL_DIR="$HOME/.local/bin" UV_NO_MODIFY_PATH=1 sh \
    || fail "uv oʻrnatilmadi. Internet ulanishini tekshirib, qayta urinib koʻring."
fi

# 2) Python 3.12 muhiti (.venv). Eski yoki buzilgan muhit boʻlsa, qaytadan yaratiladi.
if [ -e .venv ] && ! .venv/bin/python -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
  step "Eski Python muhiti almashtirilmoqda…"
  rm -rf .venv
fi
if [ ! -d .venv ]; then
  step "Python 3.12 tayyorlanmoqda…"
  uv venv --python 3.12 .venv || fail "Python muhiti yaratilmadi."
fi

# 3) Kutubxonalar (requirements.txt oʻzgargandagina qayta oʻrnatiladi)
sum=$(shasum requirements.txt | cut -d' ' -f1)
if [ "$(cat .venv/.requirements-sum 2>/dev/null || true)" != "$sum" ]; then
  step "Kutubxonalar oʻrnatilmoqda…"
  uv pip install --python .venv/bin/python -r requirements.txt || fail "Kutubxonalar oʻrnatilmadi."
  echo "$sum" > .venv/.requirements-sum
fi

# 4) ffmpeg: tizimda boʻlsa oʻsha, boʻlmasa tayyor nusxa (imageio-ffmpeg) .venv ga
if [ -z "${FFMPEG_BIN:-}" ] && ! command -v ffmpeg >/dev/null 2>&1; then
  if ! .venv/bin/python -c 'import imageio_ffmpeg' 2>/dev/null; then
    step "ffmpeg oʻrnatilmoqda…"
    # --only-binary: faqat ffmpeg ichida keladigan tayyor nusxa (manba kod emas)
    uv pip install --python .venv/bin/python --only-binary :all: imageio-ffmpeg || fail "ffmpeg oʻrnatilmadi."
  fi
  FFMPEG_BIN=$(.venv/bin/python -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())')
  export FFMPEG_BIN
fi

# 5) Sozlamalar fayli
[ -f .env ] || cp .env.example .env

# 6) Server javob bera boshlaganda brauzerni ochish
(
  for _ in $(seq 1 90); do
    if responding; then open "$URL" 2>/dev/null || true; exit 0; fi
    sleep 1
  done
) &

step "Sayt ishga tushmoqda: $URL"
echo "  Brauzer oʻzi ochiladi. Bu Terminal oynasini yopmang: yopilsa, sayt ham toʻxtaydi."
echo "  Toʻxtatish: Ctrl+C. Keyingi safar yana: bash start-mac.command"
echo
exec .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT"
