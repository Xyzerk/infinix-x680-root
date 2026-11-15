#!/usr/bin/env bash
# Build TWRP for the Infinix Hot 9 Play X680 from the minimal-manifest tree.
#
# Prerequisite: the three trees are in place under <repo>/twrp_build/
#   twrp_build/        minimal-manifest-twrp (twrp-10.0-deprecated)
#   twrp_build/device/infinix/X680   <- copy of device/twrp_device_Infinix_X680
#   twrp_build/vendor/twrp           (from the manifest)
# and the host fixes from README.md ("Building TWRP from source") are applied
# (local m4 sysroot, bison 2.7 from prebuilts/, JDK 11).
set -e

REPO=$(cd "$(dirname "$0")" && pwd)
SYSROOT="$HOME/.local/sysroot"
JDK=$(ls -d "$HOME"/.local/jdk/jdk-11* 2>/dev/null | head -1)
if [ -z "$JDK" ]; then echo "JDK 11 not found in ~/.local/jdk"; exit 1; fi

export JAVA_HOME="$JDK"
export PATH="$SYSROOT/usr/bin:$JDK/bin:$HOME/.local/bin:/usr/bin:/bin"
export LD_LIBRARY_PATH="$SYSROOT/usr/lib/x86_64-linux-gnu:$SYSROOT/lib/x86_64-linux-gnu:$SYSROOT/usr/lib"
export C_INCLUDE_PATH="$SYSROOT/usr/include:$SYSROOT/usr/include/x86_64-linux-gnu"
export CPLUS_INCLUDE_PATH="$C_INCLUDE_PATH"
export PKG_CONFIG_PATH="$SYSROOT/usr/lib/x86_64-linux-gnu/pkgconfig:$SYSROOT/usr/share/pkgconfig"

cd "$REPO/twrp_build"
source build/envsetup.sh
lunch omni_X680-eng
export ALLOW_MISSING_DEPENDENCIES=true
export WITH_DEXPREOPT=false
mka recoveryimage -j1

echo "=== BUILD DONE ==="
ls -la "$OUT"/recovery.img 2>/dev/null || find out -name "recovery*.img" | head
echo
echo "Next: $REPO/x680.py build-recovery-avb   (frame the raw image for AVB)"
