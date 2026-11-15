# Attempts that did not work (and why)

Everything here was tried on the retail X680 during bring-up. It is documented
so it is not repeated; none of it is shipped.

## Raw TWRP build flashed directly → bootloop

`twrp_X680.img` / `twrp_X680_touch.img` are valid TWRP boot images but have no
AVB footer. The 2022 LK follows vbmeta's `recovery` chain on every boot and
fails with `ERROR_INVALID_METADATA`, which is fatal → `boot_info` assert →
bootloop. **Fixed** by AVB-framing the image (`build-recovery-avb`); the raw
builds were discarded.

## `fastboot --disable-verity --disable-verification flash vbmeta`

Only clears the top-level vbmeta flags. The failure is the per-partition
**chain** check, so nothing changes — and flashing a foreign vbmeta is a brick
risk on this device.

## Recovery padded to the partition size, no AVB footer

`recovery_2022_padded.img` was an early attempt: correct size, but no vbmeta
header, so LK still rejected it. **Superseded** by the AVB-framed image.

## Patching LK to satisfy the `boot_info` assert

`patches/lk_bootinfo_patch.py` hooked `boot_image_load` (`0x48052974`) to call
`boot_info_load` first. It cannot help when AVB returns `out_data == NULL`, and
pre-setting `hdr_loaded` makes `load_bootinfo_bootimg` take its cached path.
Flash attempts did not fix the loop. **Discarded.**

## Bringing up USB/adb inside TWRP

The stock `init.recovery.mt6761.rc` only starts USB when `ro.debuggable=0`, and
`init.rc` has no configfs trigger for TWRP's `mtp,adb` request. An init-rc fix
was swapped into the ramdisk (`init.recovery.mt6761.usb-fix.rc` +
`cpio_replace.py` + `rebuild_bootimg.py`) and the image was re-framed. The phone
still did not enumerate at all — no `adb`, no MTP, no `/tmp/recovery.log`
retrieval. **Discarded**; touch/display verification was done by hand instead.

## Trimmed / unframed Magisk-patched boot images

A patched boot image whose AVB footer was stripped (or that was rebuilt from a
trimmed payload) makes LK reject the `boot` chain: `boot` is a chained AVB
partition (key sha1 `9d808b09…`) and the footer has to sit at the end of the
32 MB partition. Bootloop, then stock `boot.img` written back over BROM to
recover.

The working route is Magisk's own repack output: when the **full 32 MB
`boot.img`** is patched, Magisk keeps the stock vbmeta block and footer in place,
so the signature stays valid and only the content hash differs (continuable).
`./x680.py build-boot-avb` checks exactly that before flashing.

## Magisk v21 flashable zip in TWRP → bootloop

Installing `Magisk-v21.0.zip` from TWRP bootloops this phone: the zip patches
`boot` from inside recovery and the result does not get past LK. Recovery meant
writing the stock `boot.img` back over BROM (TWRP has no USB, so the way out is
BROM, not adb). Magisk 31 ships **APK-only** (no zip) and patches the full 32 MB
`boot.img` in Android, which is the route that works — the zip and uninstaller
are therefore not in the pack.

## `para` experiments

Erasing `para`, restoring the original `para` and clearing the boot command
(`bootonce-bootloader`) do not fix an AVB loop. Writing `para_cleared.img` is
still part of the unbrick flow (it removes stale boot commands), but it is not
a fix by itself.

## Dead download links (checked 2026-11-13)

- TWRP X680 prebuilt: Google Drive `16Uv7o1SgZAcEMZibwW-mTeNiiaQNSaYq` → 404,
  file deleted. Not needed — TWRP is built from source.
- X680B/X680F TWRP links and the Orange State disabler: the developer's entire
  Drive folder is gone.
- GitHub builder repo `parvej789/OneI-in-All-Recovery-Builder-` → 404.
- XDA `product.img` attachment for the GSI path: blocked for non-browser
  clients. Not required for rooting.

## Build-tree artifacts

The 38 GB `twrp_build/` AOSP tree and the 173 MB raw run logs were removed; the
device tree, patches, tools and compressed build logs are kept in this repo.
