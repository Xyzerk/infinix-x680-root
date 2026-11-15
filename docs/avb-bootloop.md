# Why a raw TWRP image bootloops — the `recovery` AVB chain

The phone's top-level `vbmeta` (`stock/vbmeta.img`) declares a **chained
partition** for `recovery` (rollback slot 1, key sha1
`0aa0987116fc792f36bc909b0a4d530413f02a54`). The 2022 LK's libavb follows that
chain descriptor on **every** boot — including a normal `boot` — before it loads
the requested partition.

Writing a raw recovery image breaks that chain:

- a raw TWRP image has no AVB footer; or
- overwriting an older recovery leaves a **stale footer** whose `vbmeta_offset`
  now points at overwritten data.

Either way `load_and_verify_vbmeta("recovery")` reads an invalid header and
returns `ERROR_INVALID_METADATA`. Unlike `ERROR_VERIFICATION` /
`ERROR_PUBLIC_KEY_REJECTED` / `ERROR_ROLLBACK_INDEX`, that result is **fatal**
(`result_should_continue()` is false), so `avb_slot_verify()` aborts and leaves
`*out_data == NULL`.

All 19 complete boots in the `expdb` dump (excerpt:
[`docs/expdb-bootloop.txt`](expdb-bootloop.txt)) show exactly this:

```
[832] [avb] img_auth_required = 0
[837] avb_slot_verify.c:744: ERROR: recovery: Error verifying vbmeta image: invalid vbmeta header
[837] [avb] avb_ret = 0
[837] [avb] ret = 2
[838] boot state: orange
[5845] load boot image takes 5018 ms
panic (caller 0x48024973): ASSERT at (platform/common/boot/boot_info.c:401): g_boot_info.img_loaded
```

Three log lines are easy to misread:

- `[avb] ret = 2` is **not** an AVB result. LK synthesizes it at `0x48052b8e`
  (`mov.w sb,#2`) when `out_data` is NULL.
- `[avb] avb_ret = 0` prints `r7`, which was already clobbered by the time the
  message is emitted.
- `boot_info.c:401` (`img_loaded`) is a **symptom**. The getters are only
  reached because `boot_linux` ignored the non-negative error from
  `boot_image_load`; the load block at `0x48052bc6` (which calls
  `boot_info_set_bootimg_addr`) is never reached.

LK does pass `AVB_SLOT_VERIFY_FLAGS_ALLOW_VERIFICATION_ERROR` when
`img_auth_required == 0` (at `0x48052a5c`, `r3 = r6 = (img_auth_required == 0)`),
so *continuable* chain failures are fine. Only the invalid metadata is fatal.

`fastboot --disable-verity --disable-verification flash vbmeta vbmeta.img` does
not help: those flags only clear the top-level vbmeta flags, and the failure is
the per-partition chain check. Flashing a foreign vbmeta is itself a brick risk
on this device.

## The fix: frame `recovery` with a valid AVB footer

Rebuild the recovery image with an AVB hash footer and pad it to the exact
partition size (`0x2700000`), so the chain sees valid vbmeta metadata:

```
./x680.py build-recovery-avb    # tools/avbtool.py add_hash_footer, deterministic salt
./x680.py flash-recovery-avb    # AVB recovery + stock LK + cleared para, read back
```

The verified image (`images/twrp_X680_touch_2022_avb.img`, 40,894,464 B) holds
the 2022 kernel + touch ramdisk, a 1,344-byte vbmeta and a footer at the
partition end. It is signed with a locally generated key
(`keys/avb_recovery_test.pem`, public key sha1
`bf521a76cf76a8ba76e726b51e6bdec24072be6d`), so the chain reports a
**continuable** key mismatch instead of fatal invalid metadata.

`flash-recovery-avb` also restores the stock `lk` and writes `para_cleared.img`,
removing stale `bootonce-bootloader` variables.

## `boot` is chained too — but Magisk keeps the OEM footer

The same top-level vbmeta chains `boot` (rollback slot 3, key sha1
`9d808b09…`). A Magisk-patched boot image is fine because Magisk preserves the
stock vbmeta block and footer: the signature still verifies against the OEM key,
only the hash descriptor no longer matches the payload. That is
`ERROR_VERIFICATION` → continuable → boots with `boot state: orange`.

Removing that footer (trimmed rebuild, `avbtool erase_footer` without re-adding)
turns it into fatal `ERROR_INVALID_METADATA` and the phone bootloops. For boot
images that genuinely lack a footer, `./x680.py build-boot-avb` adds one signed
with the local key (also a continuable key mismatch).

## Diagnosing a loop

`expdb` holds the preloader + ATF logs and the previous kernel pstore:

```
./x680.py boot-diag
strings -n 6 stock/expdb_full.img | grep -E 'RGU-ATF|BOOT_REASON|wdt'
```

A loop caused by a dead kernel shows `RGU-ATF HW_WDT` (hardware watchdog at
~16 s) and `pmic_check_rst: AP Watchdog` — i.e. the kernel never started.

`para` holds the MTK env **and** the Android BCB command at offset 0
(`bootonce-bootloader` when set). Erasing `para` does not fix an AVB loop; it
only clears the boot command.

## Timing

Once `boot` is Magisk-patched, the ROM's `install-recovery.sh` no longer matches
the `--source` sha1 and cannot rebuild stock recovery, so TWRP persists across
normal boots.
