#!/usr/bin/env python3
"""
x680.py - Infinix Hot 9 Play X680 recovery/partition tool (MTK BROM based).

Wraps a user-local mtkclient install (no root required) and adds:
  - live device-state detection (preloader / BROM / adb / fastboot)
  - guided BROM entry with feedback
  - safe write verification (read back + sha256 compare)
  - readable logs in ./logs/
  - AVB framing for the recovery partition (build-recovery-avb /
    flash-recovery-avb).  The 2022 LK follows the top-level vbmeta's
    'recovery' chain descriptor on every boot; a raw recovery image with no
    AVB footer makes that chain fail with ERROR_INVALID_METADATA, which is
    fatal and leaves avb_slot_verify's out_data NULL.

  The default recovery image is images/twrp_X680_touch_2022_avb.img (verified
  display + touch on the retail phone).  The ROM's flash_recovery service
  (/system/bin/install-recovery.sh) rebuilds stock recovery from 'boot' on
  every Android boot, so boot straight into recovery after flashing.

  Root is done through the boot partition instead: patch the stock
  firmware/boot.img with the Magisk v31.1 APK in the app, frame the result
  (build-boot-avb) and flash it (flash-boot-magisk).  stock/boot_magisk31_avb.img
  is that image, dumped from the running rooted phone and AVB-framed.

Run './x680.py help' for the command list.

IMPORTANT about BROM:
  If Android is running, './x680.py edl' ('adb reboot edl') drops it straight
  into BROM with no key presses.  Otherwise: hold Volume Up + Volume Down
  BEFORE plugging the cable in, and KEEP HOLDING until the tool says it is
  done. Every time the phone resets while the keys are held it comes back into
  BROM; if you let go it falls back into the broken boot and each attempt fails.
"""

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
STOCK = os.path.join(ROOT, "stock")
LOGS = os.path.join(ROOT, "logs")
BUILD = os.path.join(ROOT, "build")
MTK_SH = os.path.join(ROOT, "mtk.sh")

IMAGES = os.path.join(ROOT, "images")
# The verified image: boots on the retail X680 with working display + touch,
# AVB-framed to the exact recovery partition size.  Every flash command
# defaults to this file.
TWRP_CURRENT = os.path.join(IMAGES, "twrp_X680_touch_2022_avb.img")
# Where build-recovery-avb writes its output (raw build from a source checkout).
TWRP_2022_RAW = os.path.join(ROOT, "twrp_build/out/target/product/X680/recovery.img")
TWRP_BUILD_AVB = os.path.join(BUILD, "recovery_2022_touch_avb.img")
# sha256 of the exact recovery.img that the ROM's install-recovery.sh writes
# (2022 firmware recovery.img, sha1 1bb3dd36...); verification only.
STOCK_RECOVERY_SHA256 = "d8636dd8d806b861298ba736c7f63179f4ac6c1f141609a2069243b4b1970a82"
# sha1s hard-coded in the ROM's /system/bin/install-recovery.sh
STOCK_BOOT_SHA1 = "23639e3753c04c4f19b45ddbe18b902a851fc70a"
STOCK_RECOVERY_SHA1 = "1bb3dd368105c768b927243209044ca7e3ed4a34"


def _firmware_dir():
    """Locate the extracted stock ROM under firmware/ (if present)."""
    root = os.path.join(ROOT, "firmware")
    if not os.path.isdir(root):
        return None
    for name in sorted(os.listdir(root)):
        d = os.path.join(root, name)
        if os.path.isdir(d) and os.path.exists(os.path.join(d, "boot.img")):
            return d
    return None


FIRMWARE = _firmware_dir()
STOCK_BOOT = os.path.join(FIRMWARE, "boot.img") if FIRMWARE else None
STOCK_RECOVERY = os.path.join(FIRMWARE, "recovery.img") if FIRMWARE else None
AVB_KEY = os.path.join(ROOT, "keys", "avb_recovery_test.pem")
AVBTOOL = os.path.join(ROOT, "tools", "avbtool.py")
RECOVERY_SIZE = 0x2700000   # from the GPT
BOOT_SIZE = 0x2000000       # from the GPT
PARA_ORIG = os.path.join(STOCK, "para.img")
PARA_CLEAR = os.path.join(STOCK, "para_cleared.img")
LK_ORIG = os.path.join(STOCK, "lk.img")
# Magisk v31.1 (APK-only release) and the boot image it patched, already
# AVB-framed to the exact boot partition size and verified booting.
MAGISK_APK = os.path.join(IMAGES, "Magisk-v31.1.apk")
BOOT_MAGISK = os.path.join(STOCK, "boot_magisk31_avb.img")

MTK_VID = "0e8d:0003"   # boot ROM (exploitable)
PRELOADER = "0e8d:2000"  # preloader (refuses unsigned DA)

# partitions we care about: name -> (offset, length) from the GPT
PARTS = {
    "boot":      (0x1F500000, 0x02000000),
    "dtbo":      (0x21D00000, 0x00800000),
    "vbmeta":    (0x22F00000, 0x00800000),
    "para":      (0x00408000, 0x00080000),
    "boot_para": (0x00008000, 0x00100000),
    "recovery":  (0x0F900000, 0x02700000),
    "expdb":     (0x00488000, 0x01400000),
    "lk":        (0x1F300000, 0x00100000),
    "lk2":       (0x1F400000, 0x00100000),
}


# ----------------------------------------------------------------------------- io
def say(msg=""):
    print(msg, flush=True)


def step(msg):
    say(f"\n\033[1;36m==> {msg}\033[0m")


def ok(msg):
    say(f"\033[1;32m  OK  \033[0m {msg}")


def warn(msg):
    say(f"\033[1;33m  !!  \033[0m {msg}")


def err(msg):
    say(f"\033[1;31m FAIL \033[0m {msg}")


def sha256(path, limit=None):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
            if limit:
                limit -= len(b)
                if limit <= 0:
                    break
    return h.hexdigest()


def sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def human(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


# ----------------------------------------------------------------------- device
def usb_ids():
    try:
        out = subprocess.run(["lsusb"], capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return []
    return re.findall(r"ID ([0-9a-f]{4}:[0-9a-f]{4})", out.lower())


def tool(name):
    p = shutil.which(name)
    if p:
        return p
    for cand in (os.path.expanduser(f"~/.local/bin/{name}"),
                 f"/home/{os.environ.get('USER','')}/Android/Sdk/platform-tools/{name}"):
        if os.path.exists(cand):
            return cand
    return None


def run_quiet(name, *args, timeout=8):
    exe = tool(name)
    if not exe:
        return ""
    try:
        return subprocess.run([exe, *args], capture_output=True, text=True,
                              timeout=timeout).stdout
    except Exception:
        return ""


def device_state():
    """Return (kind, description)."""
    ids = usb_ids()
    if MTK_VID in ids:
        return "brom", "boot ROM (BROM) - ready for flashing"
    if PRELOADER in ids:
        return "preloader", "preloader loop - not usable for writing"
    fb = run_quiet("fastboot", "devices")
    fbline = [l for l in fb.splitlines() if l.strip()]
    if fbline:
        return "fastboot", fbline[0]
    adb = run_quiet("adb", "devices")
    adlines = [l for l in adb.splitlines()[1:] if l.strip()]
    if adlines:
        return "adb", adlines[0]
    return "absent", "nothing on USB"


def print_state():
    kind, desc = device_state()
    say(f"  phone: {desc}")
    say(f"  state: {kind}")
    say(f"  mtk.sh: {'present' if os.path.exists(MTK_SH) else 'MISSING'}")
    say(f"  stock:  {STOCK if os.path.isdir(STOCK) else 'MISSING'}")
    return kind


# --------------------------------------------------------------------- mtkclient
LINE_NOISE = re.compile(
    r"^(For brom mode|For preloader mode|If it is already|Progress:|\s*$)")


def run_mtk(args, log_name, hold_hint=True, timeout=600):
    """Run mtk.sh with live output; return (exit_code, log_path)."""
    os.makedirs(LOGS, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    log_path = os.path.join(LOGS, f"{stamp}-{log_name}.log")
    env = dict(os.environ, PYTHONUNBUFFERED="1")

    say("")
    if hold_hint:
        say("\033[1;33m  >>> Hold Volume Up + Volume Down and plug in the USB cable now.")
        say("  >>> KEEP HOLDING the keys until this message says DONE. <<<\033[0m")

    proc = subprocess.Popen([MTK_SH, *args], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, bufsize=1, env=env)
    detected = {"brom": False, "done": False}
    wrote = []
    reads = []
    failed = False

    def watch_usb():
        while proc.poll() is None:
            if MTK_VID in usb_ids() and not detected["brom"]:
                detected["brom"] = True
                say("\033[1;32m  >>> BROM detected - keep holding the keys. <<<\033[0m")
            time.sleep(0.5)

    th = threading.Thread(target=watch_usb, daemon=True)
    th.start()

    t0 = time.time()
    with open(log_path, "w") as lf:
        for raw in proc.stdout:
            lf.write(raw)
            line = raw.replace("\r", "\n")
            for part in line.split("\n"):
                p = part.strip()
                if not p or LINE_NOISE.match(p):
                    continue
                p = re.sub(r"\x1b\[[0-9;]*m", "", p)
                low = p.lower()
                if "brom mode detected" in low and not detected["brom"]:
                    detected["brom"] = True
                    say("\033[1;32m  >>> BROM mode detected <<<\033[0m")
                elif p.startswith("Wrote ") or "successsfully formatted" in low:
                    wrote.append(p)
                    say(f"\033[1;32m  {p}\033[0m")
                elif "dumped sector" in low:
                    reads.append(p)
                    say(f"\033[1;32m  {p}\033[0m")
                elif any(k in low for k in ("error", "failed", "wrong magic",
                                            "usbexception", "no such device")):
                    failed = True
                    say(f"\033[1;31m  {p}\033[0m")
                elif any(k in low for k in ("detected", "da extensions", "reset command",
                                            "bypassing", "upload", "extensions")):
                    say(f"  {p}")
            if time.time() - t0 > timeout:
                proc.kill()
                warn("timeout - aborting")
                break

    rc = proc.wait()
    take = time.time() - t0

    say("")
    if (wrote or reads) and not failed:
        ok(f"finished in {take:.1f}s")
        detected["done"] = True
    elif (wrote or reads) and failed:
        warn("partially completed - check the log")
    else:
        err("no write or dump completed")
        if not detected["brom"]:
            say("  The phone never reached BROM. Retry: unplug, hold Power 20s,")
            say("  then hold Vol Up + Vol Down and plug in while holding.")

    say(f"  log: {log_path}")
    if detected["done"]:
        say("\033[1;32m  >>> DONE - you can release the buttons. <<<\033[0m")
    return rc, log_path


# ----------------------------------------------------------------------- actions
def need(path):
    if not os.path.exists(path):
        err(f"missing file: {path}")
        sys.exit(1)
    return path


def recovery_image(a):
    """Resolve --image (or the verified TWRP) and check it is flashable."""
    img = getattr(a, "image", None) or TWRP_CURRENT
    need(img)
    size = os.path.getsize(img)
    if size != RECOVERY_SIZE:
        err(f"{os.path.basename(img)} is {size} bytes, but LK's AVB chain "
            f"needs exactly {RECOVERY_SIZE} (0x{RECOVERY_SIZE:x})")
        sys.exit(1)
    with open(img, "rb") as f:
        f.seek(-64, os.SEEK_END)
        if f.read(4) != b"AVBf":
            warn(f"{os.path.basename(img)} has no AVB footer - LK may refuse it")
    return img


def cmd_status(_):
    step("Device state")
    print_state()
    say("\n  Images:")
    for label, p in (("recovery (verified)", TWRP_CURRENT),
                     ("recovery (build output)", TWRP_BUILD_AVB),
                     ("recovery (raw build)", TWRP_2022_RAW),
                     ("boot (magisk+AVB)", BOOT_MAGISK),
                     ("magisk apk", MAGISK_APK),
                     ("avb key", AVB_KEY),
                     ("para (original)", PARA_ORIG),
                     ("para (cleared)", PARA_CLEAR),
                     ("lk (original)", LK_ORIG)):
        if os.path.exists(p):
            say(f"    {label:24s} {human(os.path.getsize(p)):>10s}  {sha256(p)[:16]}")
        else:
            say(f"    {label:24s} missing")

    say("\n  Firmware:")
    if not FIRMWARE:
        say("    missing (expected firmware/<pack>/boot.img)")
        return
    say(f"    {FIRMWARE}")
    for label, p, want in (("boot.img", STOCK_BOOT, STOCK_BOOT_SHA1),
                           ("recovery.img", STOCK_RECOVERY, STOCK_RECOVERY_SHA1)):
        if not os.path.exists(p):
            say(f"    {label:13s} missing")
            continue
        got = sha1(p)
        say(f"    {label:13s} sha1 {got}  "
            f"{'ok' if got == want else 'DIFFERS from install-recovery.sh'}")


def cmd_firmware(_):
    """Check the extracted stock ROM and the hashes install-recovery.sh uses."""
    step("Stock firmware pack")
    if not FIRMWARE:
        err("no pack under firmware/ (need <pack>/boot.img)")
        sys.exit(1)
    say(f"  {FIRMWARE}")
    for name in ("boot.img", "recovery.img", "vbmeta.img", "vbmeta_system.img",
                 "vbmeta_vendor.img", "super.img", "lk.img", "dtbo.img",
                 "preloader_x680_h6116.bin", "MT6761_Android_scatter.txt"):
        p = os.path.join(FIRMWARE, name)
        if os.path.exists(p):
            ok(f"{name:32s} {human(os.path.getsize(p)):>10s}")
        else:
            warn(f"{name:32s} missing")

    step("Hashes the ROM itself relies on")
    for label, p, want in (("boot.img", STOCK_BOOT, STOCK_BOOT_SHA1),
                           ("recovery.img", STOCK_RECOVERY, STOCK_RECOVERY_SHA1)):
        got = sha1(p)
        if got == want:
            ok(f"{label}: sha1 {got}\n            matches install-recovery.sh")
        else:
            warn(f"{label}: sha1 {got}\n            expected {want}")
    say("\n  boot.img     = --source of the boot->recovery patch")
    say("  recovery.img = what the ROM writes over TWRP on every Android boot")
    say("  boot-adb.img is signed with the vbmeta key, not the boot chain key,")
    say("  so it cannot replace boot.img on this device.")


def cmd_backup(_):
    step("Dumping partitions (read-only)")
    exprs = ";".join(f"r {p} {STOCK}/{p}.img" for p in
                     ("boot", "dtbo", "vbmeta", "para", "boot_para"))
    run_mtk(["multi", exprs], "backup")
    for p in ("boot", "dtbo", "vbmeta", "para", "boot_para"):
        f = os.path.join(STOCK, f"{p}.img")
        if os.path.exists(f):
            ok(f"{p}: {human(os.path.getsize(f))}  {sha256(f)[:16]}")


def cmd_restore_para(_):
    step("Restoring para (original: bootonce-bootloader -> fastboot once)")
    need(PARA_ORIG)
    rc, _log = run_mtk(["multi", f"w para {PARA_ORIG};reset"], "write-para")
    if rc == 0:
        say("\n  Next: press Power. The phone should come up in FASTBOOT mode.")


def cmd_clear_para(_):
    step("Writing para (boot command cleared)")
    need(PARA_CLEAR)
    run_mtk(["multi", f"w para {PARA_CLEAR};reset"], "write-para-cleared")


def cmd_flash_recovery(a):
    img = recovery_image(a)
    step(f"Writing recovery <- {os.path.basename(img)}")
    say(f"  size {human(os.path.getsize(img))}  sha256 {sha256(img)[:16]}")
    run_mtk(["multi", f"w recovery {img};reset"], "write-recovery")
    say("\n  The tool reset the phone into Android, where the ROM's "
        "flash_recovery\n  service overwrites recovery with the stock image "
        "again.  Boot straight into\n  recovery instead, e.g. "
        "./x680.py flash-recovery-fastboot")


def _wait_state(kind, timeout=60):
    for _ in range(timeout * 2):
        if device_state()[0] == kind:
            return True
        time.sleep(0.5)
    return False


def cmd_flash_recovery_fastboot(a):
    """Flash the verified TWRP over fastboot and boot straight into it.

    This is the working flow on the X680: fastboot flash recovery + fastboot
    reboot recovery.  Booting Android in between lets the ROM's flash_recovery
    service restore stock recovery (unless boot is Magisk-patched).
    """
    img = recovery_image(a)
    fb = tool("fastboot")
    if not fb:
        err("fastboot not found")
        sys.exit(1)
    kind, desc = device_state()
    if kind == "adb":
        step("Rebooting Android to the bootloader")
        run_quiet("adb", "reboot", "bootloader")
        kind = "absent"
    if kind != "fastboot":
        step("Waiting for fastboot (hold Vol Down while plugging in if needed)")
        if not _wait_state("fastboot", 60):
            err(f"fastboot did not appear; device is: {desc}")
            sys.exit(1)
    step(f"fastboot flash recovery {os.path.basename(img)}")
    say(f"  size {human(os.path.getsize(img))}  sha256 {sha256(img)[:16]}")
    if subprocess.run([fb, "flash", "recovery", img]).returncode != 0:
        err("fastboot flash failed")
        sys.exit(1)
    ok("recovery written")
    step("Booting straight into recovery - do not boot Android first")
    subprocess.run([fb, "reboot", "recovery"])


def _ensure_avb_key():
    need(AVBTOOL)
    if os.path.exists(AVB_KEY):
        return
    os.makedirs(os.path.dirname(AVB_KEY), exist_ok=True)
    step("Generating a local AVB signing key")
    for cmd in (["openssl", "genrsa", "-traditional", "-out", AVB_KEY, "2048"],
                ["openssl", "genrsa", "-out", AVB_KEY, "2048"]):
        if subprocess.run(cmd, capture_output=True).returncode == 0:
            ok(f"key: {AVB_KEY}")
            return
    err("openssl could not create the AVB key")
    sys.exit(1)


def cmd_build_recovery_avb(_):
    """Wrap the raw TWRP build in a valid AVB footer, padded to the partition."""
    step("Building AVB-framed recovery image")
    need(TWRP_2022_RAW)
    _ensure_avb_key()
    os.makedirs(BUILD, exist_ok=True)
    if os.path.exists(TWRP_BUILD_AVB):
        os.remove(TWRP_BUILD_AVB)
    shutil.copyfile(TWRP_2022_RAW, TWRP_BUILD_AVB)
    # deterministic salt so rebuilding the same raw image gives the same hash
    salt = sha256(TWRP_2022_RAW)
    rc = subprocess.run([
        sys.executable, AVBTOOL, "add_hash_footer",
        "--image", TWRP_BUILD_AVB,
        "--partition_size", hex(RECOVERY_SIZE),
        "--partition_name", "recovery",
        "--key", AVB_KEY,
        "--algorithm", "SHA256_RSA2048",
        "--rollback_index", "0",
        "--salt", salt,
    ]).returncode
    if rc != 0:
        err("avbtool add_hash_footer failed")
        sys.exit(1)
    size = os.path.getsize(TWRP_BUILD_AVB)
    if size != RECOVERY_SIZE:
        err(f"unexpected size {size} (want {RECOVERY_SIZE})")
        sys.exit(1)
    step("Result")
    say(f"  {TWRP_BUILD_AVB}")
    say(f"  size   {human(size)}  sha256 {sha256(TWRP_BUILD_AVB)}")
    say("  footer:")
    subprocess.run([sys.executable, AVBTOOL, "info_image",
                    "--image", TWRP_BUILD_AVB])
    if os.path.exists(TWRP_CURRENT) and sha256(TWRP_BUILD_AVB) == sha256(TWRP_CURRENT):
        ok(f"identical to the verified image {os.path.basename(TWRP_CURRENT)}")
    else:
        warn("differs from the verified image - boot-test it before publishing")
        say(f"  publish: cp {TWRP_BUILD_AVB} {TWRP_CURRENT}")
    say("\n  Next: ./x680.py flash-recovery-fastboot")


def cmd_flash_recovery_avb(a):
    """Write the verified AVB recovery, restore the stock LK and clear para."""
    step("Unbrick flow: AVB recovery + stock LK + cleared para")
    img = recovery_image(a)
    need(LK_ORIG)
    need(PARA_CLEAR)
    for label, p in (("recovery", img), ("lk", LK_ORIG),
                     ("para", PARA_CLEAR)):
        say(f"  {label:9s} {human(os.path.getsize(p)):>10s}  {sha256(p)[:16]}")
    tmp = os.path.join(LOGS, "verify")
    os.makedirs(tmp, exist_ok=True)
    rb_rec = os.path.join(tmp, "recovery_avb.img")
    rb_lk = os.path.join(tmp, "lk.img")
    rb_para = os.path.join(tmp, "para_avb.img")
    for p in (rb_rec, rb_lk, rb_para):
        if os.path.exists(p):
            os.remove(p)
    expr = (f"w recovery {img};"
            f"w lk {LK_ORIG};"
            f"w para {PARA_CLEAR};"
            f"r lk {rb_lk};"
            f"r para {rb_para};"
            f"r recovery {rb_rec};reset")
    run_mtk(["multi", expr], "flash-avb", timeout=1200)
    step("Read-back")
    for label, got, want in (("recovery", rb_rec, img),
                             ("lk", rb_lk, LK_ORIG),
                             ("para", rb_para, PARA_CLEAR)):
        if not os.path.exists(got):
            warn(f"{label}: no readback")
            continue
        a, b = sha256(got), sha256(want)
        if a == b:
            ok(f"{label}: read back and matches ({a[:16]})")
        else:
            warn(f"{label}: read back differs\n       device {a[:16]}\n       local  {b[:16]}")
    say("\n  Next: unplug, then press Power once (do NOT hold any key).")


def cmd_erase_recovery(_):
    step("Formatting recovery")
    run_mtk(["multi", "e recovery;reset"], "erase-recovery")


def cmd_fix(a):
    img = recovery_image(a)
    step("Fix flow: para (cleared) + verified TWRP recovery")
    need(PARA_CLEAR)
    say(f"  recovery {human(os.path.getsize(img))}  sha256 {sha256(img)[:16]}")
    expr = f"w para {PARA_CLEAR};w recovery {img};reset"
    run_mtk(["multi", expr], "fix")


def cmd_repair_boot(a):
    step("Restore the boot partition (stock boot.img)")
    if getattr(a, "image", None):
        img = need(a.image)
    elif STOCK_BOOT and os.path.exists(STOCK_BOOT) and sha1(STOCK_BOOT) == STOCK_BOOT_SHA1:
        img = STOCK_BOOT
    else:
        img = need(os.path.join(STOCK, "boot.img"))
    size = os.path.getsize(img)
    if size != BOOT_SIZE:
        err(f"{os.path.basename(img)} is {size} bytes, want {BOOT_SIZE}")
        sys.exit(1)
    say(f"  using {img}")
    say(f"  size {human(size)}  sha1 {sha1(img)}")
    if sha1(img) != STOCK_BOOT_SHA1:
        warn("this boot.img does not match the 2022 stock sha1 - only do this "
             "if you know the image is correct")
    warn("This rewrites the whole 32 MB boot partition. Do not unplug.")
    run_mtk(["multi", f"w boot {img};reset"], "write-boot")


def _has_avb_footer(path):
    with open(path, "rb") as f:
        f.seek(-64, os.SEEK_END)
        return f.read(4) == b"AVBf"


def cmd_build_boot_avb(a):
    """Check/frame a Magisk-patched boot image for the `boot` partition.

    Magisk preserves the original AVB vbmeta block and footer when it repacks a
    partition dump, so its output is already flashable: LK sees a valid OEM
    signature and only a content-hash mismatch, which is continuable.  Framing
    is therefore only needed for images that lost their footer (e.g. a boot
    image rebuilt from a trimmed payload).
    """
    step("Preparing a Magisk-patched boot image for the boot partition")
    src = need(getattr(a, "image", None) or os.path.join(BUILD, "magisk_patched.img"))
    os.makedirs(BUILD, exist_ok=True)
    out = os.path.join(BUILD, "boot_magisk_avb.img")
    shutil.copyfile(src, out)
    size = os.path.getsize(out)

    if _has_avb_footer(out) and size == BOOT_SIZE:
        ok("already AVB-framed at the exact boot partition size")
        say("  keeping the OEM vbmeta block Magisk preserved - only the image")
        say("  hash differs, which LK treats as a continuable error")
    elif _has_avb_footer(out):
        err(f"{os.path.basename(src)} carries an AVB footer but is {size} bytes, "
            f"not {BOOT_SIZE} (0x{BOOT_SIZE:x})")
        say("  patch the full partition dump (32 MB boot.img) so Magisk keeps")
        say("  the footer at the partition end")
        sys.exit(1)
    else:
        _ensure_avb_key()
        if size >= BOOT_SIZE:
            err(f"{os.path.basename(src)} is {size} bytes and has no AVB footer")
            sys.exit(1)
        sal = sha256(out)
        rc = subprocess.run([
            sys.executable, AVBTOOL, "add_hash_footer",
            "--image", out,
            "--partition_size", hex(BOOT_SIZE),
            "--partition_name", "boot",
            "--key", AVB_KEY,
            "--algorithm", "SHA256_RSA2048",
            "--rollback_index", "0",
            "--salt", sal,
        ]).returncode
        if rc != 0:
            err("avbtool add_hash_footer failed")
            sys.exit(1)
        size = os.path.getsize(out)
        if size != BOOT_SIZE:
            err(f"unexpected size {size} (want {BOOT_SIZE})")
            sys.exit(1)

    step("Result")
    say(f"  {out}")
    say(f"  size   {human(size)}  sha256 {sha256(out)}")
    subprocess.run([sys.executable, AVBTOOL, "info_image", "--image", out])
    say("\n  Next: ./x680.py flash-boot-magisk --image " + out)


def cmd_flash_boot_magisk(a):
    """Write the Magisk-patched boot image over BROM and read it back."""
    img = getattr(a, "image", None) or BOOT_MAGISK
    need(img)
    size = os.path.getsize(img)
    if size != BOOT_SIZE:
        err(f"{os.path.basename(img)} is {size} bytes, but the boot partition "
            f"is exactly {BOOT_SIZE} (0x{BOOT_SIZE:x})")
        sys.exit(1)
    if not _has_avb_footer(img):
        err(f"{os.path.basename(img)} has no AVB footer - LK will refuse it "
            "(frame it with ./x680.py build-boot-avb)")
        sys.exit(1)
    step(f"Writing boot <- {os.path.basename(img)} (Magisk-patched)")
    say(f"  size {human(size)}  sha256 {sha256(img)}")
    tmp = os.path.join(LOGS, "verify")
    os.makedirs(tmp, exist_ok=True)
    rb = os.path.join(tmp, "boot_rb.img")
    if os.path.exists(rb):
        os.remove(rb)
    run_mtk(["multi", f"w boot {img};r boot {rb};reset"], "write-boot-magisk",
            timeout=900)
    if os.path.exists(rb):
        a_, b_ = sha256(rb), sha256(img)
        if a_ == b_:
            ok(f"boot read back and matches ({a_[:16]})")
        else:
            warn(f"boot read back differs\n       device {a_[:16]}\n       local  {b_[:16]}")
    else:
        warn("no readback - cannot confirm the write; check the log above")
    say("\n  Unplug the cable, then power the phone on. Magisk must show "
        "31.1 installed.")


def cmd_dump_expdb(a):
    step("Dumping expdb (boot/panic log)")
    out = a.image or os.path.join(STOCK, "expdb_full.img")
    run_mtk(["r", "expdb", out, "--skipwdt"], "dump-expdb", timeout=900)
    if os.path.exists(out):
        ok(f"{os.path.basename(out)}: {human(os.path.getsize(out))}")
        say("  Search it with:  ./x680.py log-lk")


def cmd_log_lk(_):
    """Summarise the newest LK boot recorded in stock/expdb_full.img."""
    step("LK boot log summary")
    path = os.path.join(STOCK, "expdb_full.img")
    need(path)
    data = open(path, "rb").read()

    # expdb is cumulative: each boot appends one record, so only the tail
    # after the last "platform_init takes" describes the most recent boot.
    start = data.rfind(b"platform_init takes")
    if start < 0:
        warn("no readable LK boot record in expdb")
        return
    tail = data[start:]
    say(f"  newest record: {human(len(tail))}")
    if b"g_boot_info.hdr_loaded" in tail or b"ASSERT at" in tail:
        warn("the newest boot still died on the boot_info.hdr_loaded assert")
        say("  -> that boot used the ORIGINAL (unpatched) LK")
    elif b"load_bootinfo_bootimg" in tail:
        ok("the newest boot loaded boot_info in the normal path")
        say("  (no hdr_loaded assert)")
    else:
        ok("the newest boot did not panic on boot_info (no assert in record)")


def cmd_boot_diag(_):
    step("Boot diagnosis: dump lk2 + expdb, then summarise")
    lk2 = os.path.join(STOCK, "lk2.img")
    if os.path.exists(lk2):
        os.remove(lk2)
    run_mtk(["multi", f"r lk2 {lk2};r expdb {os.path.join(STOCK, 'expdb_full.img')}"],
            "boot-diag", timeout=900)
    if os.path.exists(lk2):
        a, b = sha256(lk2), sha256(LK_ORIG)
        say(f"\n  lk2: {human(os.path.getsize(lk2))}")
        if a == b:
            ok(f"lk2 is identical to the original lk ({a[:16]})")
        else:
            warn(f"lk2 differs from lk\n       lk2 {a[:16]}\n       lk  {b[:16]}")
    cmd_log_lk(None)


def cmd_verify(a):
    step("Reading back boot + recovery + para and comparing")
    img = recovery_image(a)
    tmp = os.path.join(LOGS, "verify")
    os.makedirs(tmp, exist_ok=True)
    run_mtk(["multi", f"r para {tmp}/para.img;r recovery {tmp}/recovery.img;"
                      f"r boot {tmp}/boot.img"], "verify", timeout=900)

    # compare against the last known-good local copies
    for name, readback, candidate in (
            ("boot", os.path.join(tmp, "boot.img"), os.path.join(STOCK, "boot.img")),
            ("para", os.path.join(tmp, "para.img"), PARA_CLEAR)):
        if not os.path.exists(readback):
            warn(f"{name}: no readback")
            continue
        if not os.path.exists(candidate):
            warn(f"{name}: nothing to compare against")
            continue
        got, want_h = sha256(readback), sha256(candidate)
        if got == want_h:
            ok(f"{name}: matches what was written ({got[:16]})")
        else:
            warn(f"{name}: differs\n       device {got[:16]}\n       local  {want_h[:16]}")

    rb = os.path.join(tmp, "recovery.img")
    if not os.path.exists(rb):
        warn("recovery: no readback")
        return
    got = sha256(rb)
    stock_sha = (sha256(STOCK_RECOVERY)
                 if STOCK_RECOVERY and os.path.exists(STOCK_RECOVERY)
                 else STOCK_RECOVERY_SHA256)
    if got == sha256(img):
        ok(f"recovery: {os.path.basename(img)} is on the device ({got[:16]})")
    elif got == stock_sha:
        warn("recovery: stock recovery - the ROM's flash_recovery service "
             "has restored it")
        say("  Boot straight into recovery after flashing; it stays once boot "
            "is Magisk-patched.")
    else:
        warn(f"recovery: differs from the expected image\n"
             f"       device {got[:16]}\n       local  {sha256(img)[:16]}")


def cmd_edl(_):
    """Reboot a running Android straight into BROM, no key combo needed."""
    step("Reboot to BROM (EDL) via adb")
    kind, desc = device_state()
    if kind != "adb":
        err(f"needs a running Android over adb; device is: {desc}")
        sys.exit(1)
    run_quiet("adb", "reboot", "edl")
    say("  sent 'adb reboot edl', waiting for BROM ...")
    for _ in range(120):
        if MTK_VID in usb_ids():
            ok("BROM is up")
            return
        time.sleep(0.5)
    err("BROM did not appear; use the Volume Up + Volume Down key combo")
    sys.exit(1)


def cmd_wait(_):
    step("Waiting for BROM (Ctrl-C to stop)")
    say("  Hold Vol Up + Vol Down and plug in. Keep holding.")
    last = None
    try:
        while True:
            kind, desc = device_state()
            if kind != last:
                say(f"  {datetime.now():%H:%M:%S}  {desc}")
                last = kind
                if kind == "brom":
                    say("\033[1;32m  BROM is up <<<\033[0m")
            time.sleep(0.5)
    except KeyboardInterrupt:
        say("\n  stopped")


def cmd_help(_=None):
    say(__doc__)
    say("commands:")
    for name, doc in COMMANDS.items():
        say(f"  {name:16s} {doc[1]}")


COMMANDS = {
    "status":           (cmd_status, "show device state + available images"),
    "firmware":         (cmd_firmware, "check the stock ROM pack and its key hashes"),
    "wait":             (cmd_wait, "watch the phone come and go on USB"),
    "edl":              (cmd_edl, "reboot Android into BROM ('adb reboot edl')"),
    "backup":           (cmd_backup, "dump boot/dtbo/vbmeta/para/boot_para to stock/"),
    "restore-para":     (cmd_restore_para, "write original para (boots to fastboot once)"),
    "clear-para":       (cmd_clear_para, "write para with the boot command cleared"),
    "flash-recovery":   (cmd_flash_recovery, "write recovery via BROM (default: verified TWRP)"),
    "flash-recovery-fastboot": (cmd_flash_recovery_fastboot,
                                "flash verified TWRP over fastboot + boot into it"),
    "build-recovery-avb": (cmd_build_recovery_avb,
                           "frame the raw TWRP build with an AVB footer"),
    "flash-recovery-avb": (cmd_flash_recovery_avb,
                           "unbrick: AVB recovery + stock LK + cleared para"),
    "erase-recovery":   (cmd_erase_recovery, "format the recovery partition"),
    "fix":              (cmd_fix, "clear para + write the verified TWRP recovery"),
    "repair-boot":      (cmd_repair_boot, "rewrite boot from the stock firmware boot.img"),
    "build-boot-avb":   (cmd_build_boot_avb,
                         "frame a Magisk-patched boot.img for the boot partition"),
    "flash-boot-magisk": (cmd_flash_boot_magisk,
                          "write the Magisk-patched boot image (BROM) + read back"),
    "verify":           (cmd_verify, "read back and compare recovery/para"),
    "dump-expdb":       (cmd_dump_expdb, "read the expdb boot/panic log"),
    "log-lk":           (cmd_log_lk, "summarise the last LK boot in expdb"),
    "boot-diag":        (cmd_boot_diag, "dump lk2 + expdb and summarise the boot"),
    "help":             (cmd_help, "this help"),
}


def main():
    names = list(COMMANDS)
    parser = argparse.ArgumentParser(
        prog="x680.py", add_help=False,
        usage="x680.py <command> [options]",
        description="Infinix Hot 9 Play X680 partition/flash tool (MTK BROM).")
    parser.add_argument("-h", "--help", action="store_true")
    parser.add_argument("command", nargs="?", default="help")
    parser.add_argument("--image", help="custom recovery image (default: the verified TWRP)")
    a = parser.parse_args()

    if a.help or a.command in ("help", "-h", "--help"):
        cmd_help()
        return

    fn = COMMANDS.get(a.command)
    if not fn:
        err(f"unknown command: {a.command}")
        cmd_help()
        sys.exit(2)

    say("\033[1mX680 tool\033[0m")
    try:
        fn[0](a)
    except KeyboardInterrupt:
        say("\n  interrupted")


if __name__ == "__main__":
    main()
