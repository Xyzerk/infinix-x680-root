#!/usr/bin/env bash
# Restore the Infinix X680 packages removed on 2026-11-15 with:
#   adb shell pm uninstall -k --user 0 <package>
# Each one is re-installed for user 0 from /system (data was kept with -k).
# Usage: ./debloat_restore.sh [package ...]     (no args = restore all)
set -u

PKGS=(
  com.transsion.phonemaster
  com.infinix.xshare
  com.transsion.carlcare
  com.facebook.katana
  com.facebook.appmanager
  com.facebook.services
  com.facebook.system
  com.transsion.aibox
  com.transsion.magazineservice
  com.transsion.notebook
  com.transsion.manualguide
  com.transsion.repaircard
  com.transsion.wifiplaytogether
  com.trassion.infinix.xclub
  com.transsion.statisticalsales
  com.transsion.magicfont
  com.transsion.chromecustomization
)

if [ "$#" -gt 0 ]; then
  PKGS=("$@")
fi

adb wait-for-device
for p in "${PKGS[@]}"; do
  out=$(adb shell cmd package install-existing "$p" 2>&1 | tr -d '\r')
  printf '%-32s %s\n' "$p" "$out"
done
