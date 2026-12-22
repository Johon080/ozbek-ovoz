#!/bin/bash
# Oʻzbek Ovoz ni kompyuterga oʻrnatish (Mac, Linux). Shu buyruq qayta berilsa, dastur yangilanadi:
#
#   curl -fsSL https://raw.githubusercontent.com/Johon080/ozbek-ovoz/main/ornat.sh | bash
#
# Hammasi bitta papkaga tushadi: ~/ozbek-ovoz (boshqa joy: OVOZ_PAPKA=/yoʻl). Administrator paroli soʻralmaydi.
# Kalitlaringiz (.env), audiolaringiz va modellar (data) yangilashda joyida qoladi.
# Butunlay oʻchirish: dasturni toʻxtatib, ~/ozbek-ovoz papkasini va ish stolidagi belgini oʻchiring.
set -euo pipefail

REPO="Johon080/ozbek-ovoz" UV_VERSION="0.11.32"
say() { printf '\n\033[1;34m> %s\033[0m\n' "$1"; }
fail() { printf '\n\033[1;31mXato: %s\033[0m\n\n' "$1" >&2; exit 1; }

get_code() {      # $1 - GitHub'dagi shox (main), $2 - papka
  local tmp; tmp="$(mktemp -d)"
  curl -fL --retry 3 --connect-timeout 20 -# -o "$tmp/kod.tgz" "${OVOZ_MANBA:-https://codeload.github.com/$REPO/tar.gz/refs/heads/$1}" \
    || fail "Dastur yuklab olinmadi. Internetni tekshirib, buyruqni qayta bering."
  mkdir "$tmp/kod" && tar -xzf "$tmp/kod.tgz" -C "$tmp/kod" --strip-components=1 || fail "Yuklab olingan fayl ochilmadi. Buyruqni qayta bering."
  [ -f "$tmp/kod/app/main.py" ] && [ -f "$tmp/kod/yurgiz.py" ] || fail "Yuklab olingan papka toʻliq emas. Buyruqni qayta bering."
  if [ -f "$2/yurgiz.py" ] && [ -x "$2/.venv/bin/python" ]; then "$2/.venv/bin/python" "$2/yurgiz.py" toxta || true; fi
  mkdir -p "$2" "$tmp/eski" || fail "$2 papkasi yaratilmadi."
  local old; for old in app static; do if [ -d "$2/$old" ]; then mv "$2/$old" "$tmp/eski/$old"; fi; done      # avval chetga olinadi
  if ! cp -R "$tmp/kod/." "$2/"; then
    for old in app static; do if [ -d "$tmp/eski/$old" ]; then cp -R "$tmp/eski/$old/." "$2/$old/" 2>/dev/null || true; fi; done
    fail "Fayllar $2 papkasiga yozilmadi (diskda joy bormi?). Eski versiya qaytarildi."
  fi
  rm -rf "$tmp"
}

get_uv() {        # Python va kutubxonalarni oʻrnatuvchi, foydalanuvchining oʻz papkasiga
  export PATH="$HOME/.local/bin:$PATH"
  command -v uv >/dev/null 2>&1 && return
  say "Yordamchi dastur (uv) oʻrnatilyapti"
  { curl -fLsS --connect-timeout 20 "https://astral.sh/uv/$UV_VERSION/install.sh" \
      || curl -fLsS --connect-timeout 20 "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-installer.sh"; } \
    | env UV_INSTALL_DIR="$HOME/.local/bin" UV_NO_MODIFY_PATH=1 sh || fail "uv oʻrnatilmadi. Internetni tekshirib, buyruqni qayta bering."
}

get_libs() {      # joriy papkada
  if [ -e .venv ] && ! .venv/bin/python -c 'import sys; sys.exit(sys.version_info[:2] != (3, 12))' 2>/dev/null; then rm -rf .venv; fi
  if [ ! -d .venv ]; then
    say "Python 3.12 tayyorlanyapti"
    uv venv -q --python 3.12 .venv || fail "Python oʻrnatilmadi. Internetni tekshirib, buyruqni qayta bering."
  fi
  local sum; sum="$(cksum requirements-lokal.lock | cut -d' ' -f1,2)"
  [ "$(cat .venv/.lokal 2>/dev/null || true)" = "$sum" ] && return
  say "Kutubxonalar oʻrnatilyapti (taxminan 100 MB)"
  if uv pip install --python .venv/bin/python --only-binary :all: -r requirements-lokal.lock; then
    echo "$sum" > .venv/.lokal
  else
    say "Lokal ovoz bu kompyuterga mos kelmadi (Mac uchun macOS 13 yoki yangisi kerak). Faqat Google ovozlari oʻrnatilyapti"
    uv pip install --python .venv/bin/python -r requirements.lock imageio-ffmpeg==0.8.2 || fail "Kutubxonalar oʻrnatilmadi. Buyruqni qayta bering."
  fi
}

make_icon() {     # $1 - dastur papkasi
  [ "$(uname -s)" = Darwin ] || return 0
  local desk="$HOME/Desktop" app="$HOME/Desktop/Oʻzbek Ovoz.app" size pics
  [ -d "$desk" ] || return 0
  rm -rf "$app"
  if osacompile -o "$app" -e "do shell script quoted form of \"$1/.venv/bin/python\" & \" \" & quoted form of \"$1/yurgiz.py\"" 2>/dev/null; then
    pics="$(mktemp -d)/belgi.iconset" && mkdir -p "$pics"
    for size in 16 32 128 256 512; do sips -z $size $size "$1/static/belgi-512.png" --out "$pics/icon_${size}x${size}.png" >/dev/null 2>&1 || true; done
    if iconutil -c icns "$pics" -o "$app/Contents/Resources/applet.icns" 2>/dev/null; then
      rm -f "$app/Contents/Resources/Assets.car"; codesign --force --deep -s - "$app" 2>/dev/null || true; touch "$app"
    fi
  else
    rm -rf "$app"; app="$desk/Oʻzbek Ovoz.command"
    printf '#!/bin/bash\n%q %q\n' "$1/.venv/bin/python" "$1/yurgiz.py" > "$app" && chmod +x "$app"
  fi
  say "Ish stolingizda «Oʻzbek Ovoz» belgisi paydo boʻldi: keyingi safar shuni bosing"
}

main() {
  local dir="${OVOZ_PAPKA:-$HOME/ozbek-ovoz}" ref="${1:-main}"
  case "$(uname -s)" in Darwin|Linux) ;; *) fail "Bu buyruq Mac va Linux uchun. Windows uchun: ornat.ps1";; esac
  if [ "$ref" = joyida ]; then                                      # start-mac.command: kod allaqachon shu papkada
    dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  else
    if [ -d "$dir" ] && [ -n "$(ls -A "$dir")" ] && [ ! -f "$dir/app/main.py" ]; then
      fail "$dir papkasida boshqa fayllar bor. Boshqa joy tanlang: OVOZ_PAPKA=\$HOME/ovoz va buyruqni qayta bering."
    fi
    say "Oʻzbek Ovoz yuklab olinyapti: $dir"
    get_code "$ref" "$dir"
  fi
  get_uv
  cd "$dir"
  get_libs
  [ -f .env ] || { cp .env.example .env && chmod 600 .env; }
  [ "$ref" = joyida ] || make_icon "$dir"
  say "Dastur ochilyapti"
  .venv/bin/python yurgiz.py ${OVOZ_OCHISH:-och}
  echo "Ochish: ish stolidagi belgi yoki  $dir/.venv/bin/python $dir/yurgiz.py"
  echo "Toʻxtatish: sahifadagi Sozlamalar ichida «Dasturni toʻxtatish»."
}
main "$@"
