#!/usr/bin/env bash
# Wrapper for a user-local mtkclient install (no root needed).
#
#   MTKCLIENT_HOME=~/somewhere ./mtk.sh printgpt
#   ./mtk.sh r boot stock/boot.img
#   ./mtk.sh multi "r para stock/para.img;r lk stock/lk.img"
#
# Install once with:
#   git clone https://github.com/bkerler/mtkclient ~/.local/mtkclient
#   python3 -m pip install --target ~/.local/piptree pyusb pyserial
set -u

MTKC="${MTKCLIENT_HOME:-$HOME/.local/mtkclient}"
if [ ! -f "$MTKC/bin/mtk" ]; then
  echo "mtkclient not found at $MTKC (set MTKCLIENT_HOME)" >&2
  exit 1
fi

export PYTHONPATH="$MTKC:$HOME/.local/piptree/usr/lib/python3/dist-packages${PYTHONPATH:+:$PYTHONPATH}"
exec python3 "$MTKC/bin/mtk" "$@"
