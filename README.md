# Infinix Hot 9 Play X680 — root pack

Verified root pack for the **Infinix Hot 9 Play X680** (MediaTek MT6761), 2022
firmware `X680-H6116DE-QGo-OP-220822V461`. Tested on the retail phone on
2026-11-14 (TWRP) and 2026-11-15 (root/debloat).

What is verified working:

- `images/twrp_X680_touch_2022_avb.img` boots on the phone, correct colours,
  full screen, **touch works** (taps + list scrolling).
- TWRP can format `/data`, back up to internal storage and reboot.
- Root: TWRP + `Magisk-v21.0.zip`.

Known limitation: **USB does not enumerate inside this TWRP** (no `adb`, no
MTP). Everything is done from the touch UI. See
[docs/discarded-attempts.md](docs/discarded-attempts.md) for why.

## Contents

| File | Size | sha256 |
|---|---|---|
| `images/twrp_X680_touch_2022_avb.img` | 40,894,464 | `1eda9208c6d48efd607b0bbf77ba49f1f36d510ffc6149555c1be3f9d7ab94f0` |
| `images/Magisk-v21.0.zip` | 6,196,156 | `7a207fe1e7d7a28fffe7df5b8ff45ad188e22f6832b2035106c1fc38745aa792` |
| `images/Magisk-uninstaller-20201003.zip` | 2,660,755 | `7938ef76b74b65393b502374020a72ed5eb36c6747c080d9c93cd77c21872a4a` |
| `stock/boot.img` | 33,554,432 | `b0d16ec1a5ffb5878680192a1646b8789060df0530944f0066cfa93461250acd` |
| `stock/lk.img` | 1,048,576 | `4deca88c6b6f56e786c06f8eee60b5f370bd390bf6781178ee66ed812eea2336` |
| `stock/vbmeta.img` | 8,388,608 | `92b7abd7b0ac11e49e318372950205687348133004377c9a3109fbad1a4aaac3` |
| `stock/dtbo.img` | 8,388,608 | `ca002e273710dc6a316fd6f798ddca8a84423f4b2f41ee247b624944a7ad2ec6` |
| `stock/para.img` | 524,288 | `c0cb82afad58ddbe8e024f0c531e3aa0395f7f213597d53323bf537f1c0d21bd` |
| `stock/para_cleared.img` | 524,288 | `7866e85f9b168dd83e28ad75f7a83265b524783457aa8e9f3fcde1ba64b7529f` |

All hashes are also in [`SHA256SUMS`](SHA256SUMS). The original `expdb` boot
log is not committed (it contains the device serial); the diagnostic excerpt is
in [`docs/expdb-bootloop.txt`](docs/expdb-bootloop.txt).

The **stock 2022 ROM** (~2.9 GB, `X680-H6116DE-QGo-OP-220822V461`) is *not*
committed — download it and extract it to `firmware/<pack>/`:

```
./download_x680.sh phase2
```

`firmware/` and `logs/` are git-ignored.

## Rooting, step by step

Requirements: bootloader unlocked (`adb reboot bootloader` →
`fastboot flashing unlock`, wipes data), a USB cable, and the files above
copied to the phone (internal storage or SD card).

### 1. Flash the recovery

Fastboot:

```
fastboot flash recovery images/twrp_X680_touch_2022_avb.img
fastboot reboot recovery
```

or over BROM (mtkclient, no fastboot needed):

```
./x680.py flash-recovery-avb     # flash + read back
```

Do **not** flash a raw TWRP image (no AVB footer) or an image that is not
exactly `0x2700000` bytes — the phone bootloops, see
[docs/avb-bootloop.md](docs/avb-bootloop.md).

### 2. Boot straight into recovery

`fastboot reboot recovery`, or from the TWRP UI `Reboot → Recovery`. Never let
Android boot in between: its `install-recovery.sh` runs on every boot and
writes stock recovery back over TWRP (see
[docs/device-notes.md](docs/device-notes.md)).

### 3. Wipe and root

1. **Wipe → Format Data → yes** (needed once; `/data` is encrypted).
2. **Reboot → Recovery** again (so TWRP starts cleanly on the fresh `/data`).
3. **Install → `Magisk-v21.0.zip`**.
4. Reboot to system.

Magisk Manager should come up with green checks. Once `boot` is patched the ROM's
boot→recovery `applypatch --check` no longer matches, so the stock recovery
restore fails and TWRP stays installed.

There is no `adb` in TWRP, so push nothing — keep the Magisk zip on the phone
before you start.

### Unroot / back to stock

- In TWRP: install `images/Magisk-uninstaller-20201003.zip`, or
- from a PC: `./x680.py repair-boot` (writes the stock 2022 `boot.img` back),
  then flash the stock `recovery.img` from the firmware pack with fastboot or
  BROM.

## Repo layout

```
images/    verified TWRP + Magisk zips
stock/     original partitions dumped from the phone (unbrick sources)
device/    TWRP device tree used for the source build
patches/   touch-axis fix for TWRP minui
tools/     avbtool (AVB footer framing)
docs/      AVB/bootloop analysis, device notes, discarded attempts, build logs
x680.py    BROM/partition tool (mtkclient wrapper)
mtk.sh     mtkclient launcher
download_x680.sh  fetch Magisk zips / the 2022 stock ROM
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
./x680.py flash-recovery            # write recovery via BROM (default: verified TWRP)
./x680.py flash-recovery-fastboot   # flash + boot straight into TWRP (fastboot)
./x680.py build-recovery-avb        # frame a raw TWRP build with an AVB footer
./x680.py flash-recovery-avb        # unbrick: AVB recovery + stock LK + cleared para
./x680.py fix                       # clear para + write the verified TWRP
./x680.py erase-recovery            # format the recovery partition
./x680.py repair-boot               # rewrite boot from the stock firmware boot.img
./x680.py verify                    # read back boot/recovery/para, compare hashes
./x680.py restore-para              # original para -> one boot into fastboot
./x680.py clear-para                # para with the boot command cleared
./x680.py dump-expdb                # read the expdb boot/panic log
./x680.py log-lk                    # summarise the newest LK boot in expdb
./x680.py boot-diag                 # dump lk2 + expdb and summarise
```

Every recovery command defaults to the verified image and refuses anything that
is not exactly `0x2700000` bytes. Logs go to `logs/<timestamp>-<command>.log`.

**BROM entry:** if Android is running, `./x680.py edl` is enough. Otherwise
hold **Vol Up + Vol Down** *before* plugging the cable in and keep holding
until the tool prints `DONE`. While the keys are held every reset lands back in
BROM; releasing them drops the phone into the (possibly broken) boot and the
handshake fails.

## Building TWRP from source

The tree in `device/twrp_device_Infinix_X680` is the working device tree
(upstream: `github.com/TECHPARVEJ/twrp_device_Infinix_X680`, with 2022
prebuilts and build fixes applied locally).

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

Full build log: [`docs/build-logs/build_twrp.log.gz`](docs/build-logs/) (~1 h 46 m).

## Notes

- This pack is **X680 / MT6761 only**. Flashing another variant's images bricks
  the device.
- The pack's kernel/DTB is from the 2020-05-21 firmware, but the 2022 versions
  are byte-identical in the working image; see
  [docs/device-notes.md](docs/device-notes.md).
- The AVB footer is signed with a locally generated test key. The `recovery`
  chain reports a **continuable** key mismatch instead of fatal invalid
  metadata; that is what makes the image boot. Regenerate the key with
  `./x680.py build-recovery-avb` (it creates `keys/avb_recovery_test.pem` if
  missing); the key is git-ignored.
- `firmware/` (2.9 GB) and `logs/` are git-ignored.

## Credits

- TWRP device tree: [TECHPARVEJ](https://github.com/TECHPARVEJ/twrp_device_Infinix_X680)
- TWRP / Team Win Recovery Project, Magisk by topjohnwu
- `avbtool` from AOSP

License: MIT (see [LICENSE](LICENSE)); the bundled TWRP/Magisk binaries keep
their own licenses.
