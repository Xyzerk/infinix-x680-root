#!/usr/bin/env bash
# Fetch the X680 rooting files that are not committed to this repo.
#
#   ./download_x680.sh phase1        Magisk v31.1 APK        -> images/
#   ./download_x680.sh phase2        stock 2022 ROM          -> firmware/
#   ./download_x680.sh mirror        stock 2022 ROM from the mirror only
#   ./download_x680.sh               both phases (primary link, then mirror)
set -u
cd "$(dirname "$0")" || exit 1

MAGISK_URL="https://github.com/topjohnwu/Magisk/releases/download/v31.1/Magisk-v31.1.apk"
MAGISK_SHA="89cefac0a318afa39fb3880c45c87b036c05bc1ebf02a7a715b7f8d7c26ac6e7"

verify() {  # file sha256
  got=$(sha256sum "$1" | cut -d' ' -f1)
  if [ "$got" = "$2" ]; then
    echo "  ok  $(basename "$1")"
    return 0
  fi
  echo "  BAD $(basename "$1")  $got != $2" >&2
  rm -f "$1"
  return 1
}

phase1() {
  mkdir -p images
  echo "=== Magisk v31.1 (APK-only release) ==="
  if [ -f images/Magisk-v31.1.apk ] && verify images/Magisk-v31.1.apk "$MAGISK_SHA"; then
    return 0
  fi
  curl -fL --retry 3 -C - -o images/Magisk-v31.1.apk "$MAGISK_URL" \
    && verify images/Magisk-v31.1.apk "$MAGISK_SHA"
}

extract() {  # archive
  local archive=$1
  command -v 7z >/dev/null || { echo "7z not installed - extract $archive into firmware/ manually"; return 1; }
  echo "=== extracting $archive ==="
  7z x -y -ofirmware "$archive" && echo "extracted into firmware/"
}

phase2() {  # source: auto|primary|mirror
  local source=${1:-auto}
  echo "=== Stock ROM X680-H6116DE-QGo-OP-220822V461 (Mega, $source) ==="
  python3 tools/fetch_firmware.py --source "$source" || { echo "FAIL firmware download"; return 1; }
  local archive
  archive=$(find firmware -maxdepth 1 -type f \( -name '*.7z' -o -name '*.zip' \) | head -1)
  [ -n "$archive" ] || { echo "no archive found in firmware/"; return 1; }
  extract "$archive"
}

case "${1:-all}" in
  phase1) phase1 ;;
  phase2) phase2 auto ;;
  mirror) phase2 mirror ;;
  all) phase1; phase2 auto ;;
  *) echo "usage: $0 [phase1|phase2|mirror]" >&2; exit 1 ;;
esac
