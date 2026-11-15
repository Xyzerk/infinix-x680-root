# Device notes — Infinix Hot 9 Play X680 (MT6761)

Firmware the pack was verified on: `X680-H6116DE-QGo-OP-220822V461`
(2022-08-22). Partition sizes come from the phone's GPT.

## Stock images and hashes

| Partition | Size | sha256 / notes |
|---|---|---|
| `recovery` | `0x2700000` = 40,894,464 | stock 2022 `recovery.img` sha256 `d8636dd8d806b861298ba736c7f63179f4ac6c1f141609a2069243b4b1970a82`, sha1 `1bb3dd36…` — what the ROM restores over TWRP |
| `boot` | `0x2000000` = 33,554,432 | stock 2022 `boot.img` sha256 `b0d16ec1a5ffb5878680192a1646b8789060df0530944f0066cfa93461250acd`, sha1 `23639e37…` — `--source` of the ROM's boot→recovery patch; chained in vbmeta (key sha1 `9d808b09…`) |
| `lk` | 1,048,576 | `4deca88c…` — rollback source |
| `vbmeta` | 8,388,608 | declares the chained `recovery` partition |
| `para` | 524,288 | MTK env + Android BCB command at offset 0 |
| `expdb` | `0x1400000` = 20,971,520 | preloader/ATF logs + previous kernel pstore |

`boot-adb.img` in the stock pack is signed with the vbmeta key, not the boot
chain key, so it cannot replace `boot.img` on this device.

## Root: Magisk 31.1 on the boot partition

`stock/boot_magisk31_avb.img` (sha256 `963df4bf…`, 33,554,432 B) is the exact
`boot` partition dumped from the rooted phone (`/dev/block/by-name/boot`), so it
is the proven artifact rather than a rebuild.

How it was produced: Magisk v31.1 (versionCode 31100) patched the **full 32 MB**
stock `boot.img` (Install → Select and Patch a File). Magisk's repack then:

- writes the patched ramdisk/kernel (original image size 10,076,160 instead of
  the stock 10,004,480),
- keeps the stock vbmeta block byte-for-byte (sha256 `d167e19e…`, signed by the
  OEM boot key `9d808b09…`), only moving it to the new offset,
- pads back to the partition size and rewrites the footer.

LK therefore sees a valid OEM signature over stale content: the failure is
`ERROR_VERIFICATION` (hash mismatch), which is continuable because
`img_auth_required == 0`, so the phone boots with `boot state: orange`.

Checks on a rooted phone:

```
adb shell su -c id        # uid=0(root) ... context=u:r:magisk:s0
adb shell magisk -v       # 31.1:MAGISK:R
adb shell magisk -V       # 31100
```

## Why TWRP turns back into stock recovery

The ROM ships a `flash_recovery` service in `init.rc` with `class main` and **no
`disabled`**, so `/system/bin/install-recovery.sh` runs on every Android boot:

```sh
if ! applypatch --check EMMC:.../recovery:40894464:1bb3dd36...; then
  applypatch --patch /system/recovery-from-boot.p \
      --source EMMC:.../boot:33554432:23639e37... \
      --target EMMC:.../recovery:40894464:1bb3dd36...
fi
```

`recovery-from-boot.p` is a *boot→recovery* patch whose `--source` is the stock
`boot.img`. Any TWRP image fails `--check`, so the script rebuilds stock
recovery and overwrites it. The restore only fails once `boot` no longer
matches that sha1 — which is what a Magisk-patched boot does. Until then: flash
and boot **straight into recovery**, never Android in between.

## Touch hardware (probed over adb on the retail phone)

| Item | Value |
|---|---|
| Input device | `mtk-tpd`, `INPUT_PROP_DIRECT`, 10 MT slots |
| ABS / ABS_MT ranges | X `0..720`, Y `0..1640` (portrait) |
| Screen | 720×1640, density 320 |
| Bound driver | `ILITEK_TDDI` (SPI); kernel also carries the NT36xxx driver |
| Kernel config | `TOUCHSCREEN_MTK=y`, `…_ILITEK_NOFLASH_COMMON=y`, `…_NT36xxx_NOFLASH_COMMON=y`, `MTK_LCM_PHYSICAL_ROTATION="0"` |

Touch axes already match the framebuffer on this unit, so the runtime swap in
the patched minui never fires — it is a safety net for panels that report the
other orientation.

## TWRP build inputs

The pack's kernel/DTB is from the **2020-05-21** firmware, while this phone runs
the **2022-08-22** firmware; `prebuilt/zImage`, `dtb.img` and `dtbo.img` in
`device/` are byte-identical to the 2022 stock images (they were replaced in the
device tree during bring-up).

Working image contents: the 2022 kernel, the 2022 `recovery_dtbo` (65,018 B) and
the touch-autodetect TWRP ramdisk, re-framed with a 1,344-byte AVB footer and
padded to the exact partition size.

## BROM entry

Hold **Vol Up + Vol Down** *before* plugging the cable in, and keep holding
until the tool prints `DONE`. While the keys are held every reset lands back in
BROM; releasing them drops the phone into the (possibly broken) boot and the
handshake fails (`Wrong magic` / `USBError(5)`).

If Android is running, `adb reboot edl` (or `./x680.py edl`) drops straight to
BROM with no key presses. BROM is mask ROM: a refused `lk` can always be
reflashed.

## Misc

- `vbmeta.img` in the stock firmware is the stock one; the
  `--disable-verity --disable-verification` flags do not help with the
  per-partition chain check (see `avb-bootloop.md`).
- The GSI path (arm32_binder64 for X680) needs a `product.img` from the XDA GSI
  thread, which was not fetchable (XDA blocks non-browser clients). Not needed
  for rooting.
- Debloat list and restore script: `debloat_restore.sh` re-installs packages
  removed with `pm uninstall -k --user 0`.
