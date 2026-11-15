# Infinix Hot 9 Play X680 — root pack

Verified root pack for the **Infinix Hot 9 Play X680** (MediaTek MT6761), 2022
firmware `X680-H6116DE-QGo-OP-220822V461`.

Root is done through the **boot partition** with **Magisk v31.1 (APK-only)**:
patch the stock `boot.img` in the Magisk app, flash the patched image over BROM.
No custom recovery and no Magisk zip involved.

What is verified on the retail phone (2026-11-15):

- `stock/boot_magisk31_avb.img` boots; `su` gives uid 0 (`u:r:magisk:s0`);
  `magisk -v` reports `31.1:MAGISK:R` (`versionCode 31100`).
- The image is the exact boot partition dumped from the running, rooted phone.
- `images/twrp_X680_touch_2022_avb.img` (optional recovery) boots with working
  display and touch, but **no USB** (`adb`/MTP never enumerate) — see
  [docs/discarded-attempts.md](docs/discarded-attempts.md).

## Contents

| File | Size | sha256 |
|---|---|---|
| `images/Magisk-v31.1.apk` | 10,679,283 | `89cefac0a318afa39fb3880c45c87b036c05bc1ebf02a7a715b7f8d7c26ac6e7` |
| `stock/boot_magisk31_avb.img` | 33,554,432 | `963df4bf994fa262591e6c288fd3cb78f6e04fae7e3a7e59ba4ba85b945e6861` |
| `stock/boot.img` | 33,554,432 | `b0d16ec1a5ffb5878680192a1646b8789060df0530944f0066cfa93461250acd` |
| `stock/lk.img` | 1,048,576 | `4deca88c6b6f56e786c06f8eee60b5f370bd390bf6781178ee66ed812eea2336` |
| `stock/vbmeta.img` | 8,388,608 | `92b7abd7b0ac11e49e318372950205687348133004377c9a3109fbad1a4aaac3` |
| `stock/dtbo.img` | 8,388,608 | `ca002e273710dc6a316fd6f798ddca8a84423f4b2f41ee247b624944a7ad2ec6` |
| `stock/para.img` | 524,288 | `c0cb82afad58ddbe8e024f0c531e3aa0395f7f213597d53323bf537f1c0d21bd` |
| `stock/para_cleared.img` | 524,288 | `7866e85f9b168dd83e28ad75f7a83265b524783457aa8e9f3fcde1ba64b7529f` |
| `images/twrp_X680_touch_2022_avb.img` | 40,894,464 | `1eda9208c6d48efd607b0bbf77ba49f1f36d510ffc6149555c1be3f9d7ab94f0` |

All hashes are also in [`SHA256SUMS`](SHA256SUMS). The original `expdb` boot log
is not committed (it carries the device serial); the diagnostic excerpt is in
[`docs/expdb-bootloop.txt`](docs/expdb-bootloop.txt).

The **stock 2022 ROM** (~2.9 GB extracted) is *not* committed — download and
extract it to `firmware/<pack>/`:

```
./download_x680.sh phase2                  # primary link, falls back to the mirror
./download_x680.sh mirror                  # mirror only
python3 tools/fetch_firmware.py --check    # report what each link serves
```

Both links serve the same 2022 firmware, as different archives:

| Source | Archive | Size (bytes) | Link |
|---|---|---|---|
| primary | `[Hovatek] Infinix Hot 9 Play (X680-H6116DE-QGo-OP-200521V290).7z` | 1,439,208,623 | <https://mega.nz/file/8hx1hDjJ#Rk5CWV3qX_gE_Ryb79hJsUjF4lvQeS2ggQJ38e7pXIo> |
| mirror | `X680-H6116DE-QGo-OP-220822V461.zip` | 1,810,431,708 | <https://mega.nz/file/WLwBWCYC#t6Zya72cCKNZhgjK0YqAngeqKL65S-ZuX7fZo0srK_Q> |

Both extract to `firmware/X680-H6116DE-QGo-OP-220822V461/` (`boot.img`,
`recovery.img`, `vbmeta.img`, `super.img`, `MT6761_Android_scatter.txt`, …).
`firmware/`, `logs/`, `build/` and `keys/` are git-ignored.

## Root with Magisk 31.1

You need: bootloader unlocked (`adb reboot bootloader` →
`fastboot flashing unlock`, wipes data), the stock `firmware/<pack>/boot.img`,
`images/Magisk-v31.1.apk`, and a USB cable for adb/BROM.

### 1. Patch the stock boot image in Android

1. Install the APK on the phone and open **Magisk**:
   ```
   adb install images/Magisk-v31.1.apk
   ```
2. Copy the stock boot image to the phone and let Magisk patch it:
   ```
   adb push firmware/*/boot.img /sdcard/Download/boot.img
   ```
   In the app: **Install → Select and Patch a File → `Download/boot.img`**.
   Magisk writes `/sdcard/Download/magisk_patched-31100_XXXXX.img` (~32 MB).
3. Pull it back:
   ```
   adb pull /sdcard/Download/magisk_patched-31100_XXXXX.img
   ```

The patched image already keeps the stock AVB footer and vbmeta block, so it is
flashable as-is — Magisk only changes the payload, and LK treats the resulting
hash mismatch as a continuable error (boot state `orange`). `./x680.py
build-boot-avb --image <patched>` just verifies that and copies it to
`build/boot_magisk_avb.img`; it only adds a footer if one is missing.

For this exact firmware you can skip steps 1–3 and use the pre-made
`stock/boot_magisk31_avb.img`, which is the image dumped from the rooted phone.

### 2. Flash it over BROM

Power the phone off, then hold **Vol Up + Vol Down** *before* plugging the cable
in and keep holding until the tool prints `DONE`:

```
./mtk.sh multi "w boot stock/boot_magisk31_avb.img;r boot logs/verify/boot_rb.img;reset"
```

or the same thing with verification and logging:

```
./x680.py flash-boot-magisk --image stock/boot_magisk31_avb.img
```

`x680.py` refuses images that are not exactly `0x2000000` (32 MB) or that have
no AVB footer, then writes `boot`, reads it back and compares sha256.

Unplug and power on. **Magisk → Home** must show *Installed: 31.1*; verify with:

```
adb shell su -c id          # uid=0(root) ... context=u:r:magisk:s0
adb shell magisk -v         # 31.1:MAGISK:R
```

### Unroot / back to stock

- **In the app:** Magisk → **Uninstall → Restore Images** (uses the stock backup
  Magisk made), or
- **From a PC, over BROM:** `./x680.py repair-boot` writes the stock 2022
  `boot.img` back (`firmware/<pack>/boot.img`, sha1 `23639e37…`, or
  `stock/boot.img`).

Removing root does not touch user data. Re-locking the bootloader is not
recommended on this device.

## Optional: TWRP recovery

Only needed for formatting `/data`, backups or flashing zips. It has **no USB**,
so copy anything you need to the phone first and drive it from the touch UI.

```
fastboot flash recovery images/twrp_X680_touch_2022_avb.img
fastboot reboot recovery
```

BROM equivalent: `./x680.py flash-recovery-avb`.

Boot straight into recovery after flashing: the ROM's `install-recovery.sh` runs
on every Android boot and writes stock recovery back over TWRP (details in
[docs/device-notes.md](docs/device-notes.md)).

The recovery image must stay exactly `0x2700000` (40,894,464 B) and keep a valid
AVB footer, otherwise the phone bootloops — see
[docs/avb-bootloop.md](docs/avb-bootloop.md).

Do **not** install the Magisk v21 zip from TWRP: that bootloops this device.
Root is only done by flashing a Magisk-31.1-patched `boot.img` over BROM.

## Repo layout

```
images/    Magisk v31.1 APK + verified TWRP (optional recovery)
stock/     original partitions dumped from the phone + Magisk-patched boot
device/    TWRP device tree used for the source build
patches/   touch-axis fix for TWRP minui
tools/     avbtool, Mega firmware fetcher
docs/      AVB/bootloop analysis, device notes, discarded attempts, build logs
x680.py    BROM/partition tool (mtkclient wrapper)
mtk.sh     mtkclient launcher
download_x680.sh  fetch the 2022 stock ROM
build_twrp.sh     reproducible TWRP build script
debloat_restore.sh  re-enable Infinix apps removed with `pm uninstall -k`
```

Only the working path is kept. Everything that was tried and did not work is
documented in [docs/discarded-attempts.md](docs/discarded-attempts.md) instead
of being shipped.

## `x680.py`

Single entry point for everything that needs the MediaTek boot ROM. Needs a
user-local `mtkclient` install under `~/.local/mtkclient` (wrapped by
`./mtk.sh`) and Android platform-tools on `PATH`.

```
./x680.py status                    # phone state + available images
./x680.py firmware                  # check the stock ROM pack + key hashes
./x680.py wait                      # watch USB: preloader / BROM / adb / fastboot
./x680.py edl                       # running Android -> BROM ('adb reboot edl')
./x680.py backup                    # dump boot, dtbo, vbmeta, para, boot_para
./x680.py build-boot-avb            # check/frame a Magisk-patched boot image
./x680.py flash-boot-magisk         # write the Magisk-patched boot (BROM) + read back
./x680.py repair-boot               # write the stock boot.img (unroot)
./x680.py flash-recovery            # write recovery via BROM (default: verified TWRP)
./x680.py flash-recovery-fastboot   # flash + boot straight into TWRP (fastboot)
./x680.py build-recovery-avb        # frame a raw TWRP build with an AVB footer
./x680.py flash-recovery-avb        # unbrick: AVB recovery + stock LK + cleared para
./x680.py fix                       # clear para + write the verified TWRP
./x680.py erase-recovery            # format the recovery partition
./x680.py verify                    # read back boot/recovery/para, compare hashes
./x680.py restore-para              # original para -> one boot into fastboot
./x680.py clear-para                # para with the boot command cleared
./x680.py dump-expdb                # read the expdb boot/panic log
./x680.py log-lk                    # summarise the newest LK boot in expdb
./x680.py boot-diag                 # dump lk2 + expdb and summarise
```

Logs go to `logs/<timestamp>-<command>.log`; read-backs go to `logs/verify/`.

**BROM entry:** if Android is running, `./x680.py edl` is enough. Otherwise hold
**Vol Up + Vol Down** *before* plugging the cable in and keep holding until the
tool prints `DONE`. While the keys are held every reset lands back in BROM;
releasing them drops the phone into the (possibly broken) boot and the handshake
fails.

## Building TWRP from source

The tree in `device/twrp_device_Infinix_X680` is the working device tree
(upstream: `github.com/TECHPARVEJ/twrp_device_Infinix_X680`, with 2022 prebuilts
and build fixes applied locally).

```
repo init -u https://github.com/minimal-manifest-twrp/platform_manifest_twrp_omni.git -b twrp-10.0-deprecated
repo sync
cp -r device/twrp_device_Infinix_X680 twrp_build/device/infinix/X680
cd twrp_build && ../build_twrp.sh
```

Build fixes that were needed on this host:

1. `m4` installed into a local sysroot (`apt-get download` + `dpkg -x`, no root).
2. The repo sync had **truncated `prebuilts/build-tools/linux-x86/bin/bison` by
   1 byte** (GNU Bison 2.7) → restored with `git checkout` and its hardcoded
   `/usr/bin/m4` patched to the local path. Newer bison 3.x rejects AOSP's aidl
   grammar (`%pure-parser`), so bison 2.7 is required.

The build output is a raw `recovery.img`. Frame it before flashing:

```
./x680.py build-recovery-avb     # output: build/recovery_2022_touch_avb.img
```

The touch fix lives in
[`patches/0001-minui-runtime-touch-axis-autodetect.patch`](patches/0001-minui-runtime-touch-axis-autodetect.patch):
minui detects at runtime whether the touch controller's ABS ranges are rotated
relative to the framebuffer and swaps X/Y when needed, instead of relying on a
compile-time `RECOVERY_TOUCHSCREEN_SWAP_XY` flag.

Full build log: [`docs/build-logs/`](docs/build-logs/) (~1 h 46 m).

## Notes

- This pack is **X680 / MT6761 only**. Flashing another variant's images bricks
  the device.
- `boot` is a **chained** AVB partition: the signed vbmeta block inside the
  image is the stock, OEM-signed one, so the only verification failure is the
  content hash — continuable, which is why the patched boot boots with `boot
  state: orange`. Do not replace that vbmeta block unless you re-frame the whole
  image.
- The recovery image is different: TWRP has no stock footer, so it is framed
  with a locally generated key (`keys/avb_recovery_test.pem`, git-ignored,
  recreated by `build-recovery-avb`). Key mismatch is also continuable.
- `firmware/`, `logs/`, `build/` and `keys/` are git-ignored.

## Credits

- TWRP device tree: [TECHPARVEJ](https://github.com/TECHPARVEJ/twrp_device_Infinix_X680)
- Magisk by topjohnwu, TWRP / Team Win Recovery Project, `avbtool` from AOSP

License: MIT (see [LICENSE](LICENSE)); the bundled Magisk APK and TWRP image keep
their own licenses.
