#!/usr/bin/env python3
"""Download the X680 2022 stock ROM from Mega into ./firmware/.

Two public Mega links are known (same firmware, different archives):

  primary  X680-H6116DE-QGo-OP-220822V461.7z   (Hovatek pack, 1.44 GB)
  mirror   X680-H6116DE-QGo-OP-220822V461.zip  (1.81 GB)

Both contain the 2022 firmware tree (boot.img, recovery.img, vbmeta.img,
super.img, MT6761_Android_scatter.txt, ...).  `--source auto` (default) tries
the primary link and falls back to the mirror.

No Mega account is needed (mega.py logs in anonymously).  IPv4 is forced
because mega.py hangs on hosts whose IPv6 route is dead.

Usage:
  python3 tools/fetch_firmware.py [--source auto|primary|mirror] [--dest DIR]
Requires: pip install mega.py
"""

import argparse
import os
import socket
import sys

# Force IPv4: mega.py does not fall back when AAAA lookups hang.
_orig = socket.getaddrinfo


def ipv4_only(*a, **k):
    return [x for x in _orig(*a, **k) if x[0] == socket.AF_INET]


socket.getaddrinfo = ipv4_only

LINKS = {
    "primary": "https://mega.nz/file/8hx1hDjJ#Rk5CWV3qX_gE_Ryb79hJsUjF4lvQeS2ggQJ38e7pXIo",
    "mirror": "https://mega.nz/file/WLwBWCYC#t6Zya72cCKNZhgjK0YqAngeqKL65S-ZuX7fZo0srK_Q",
}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def fetch(mega, source, dest_dir, url):
    try:
        info = mega.get_public_url_info(url)
    except Exception as e:  # dead link, removed file, API error ...
        print(f"  {source}: cannot read link ({type(e).__name__}: {e})",
              file=sys.stderr)
        return None
    print(f"  {source}: {info['name']}  {info['size']:,} bytes", flush=True)

    dest = os.path.join(dest_dir, info["name"])
    if os.path.exists(dest) and os.path.getsize(dest) == info["size"]:
        print(f"  already downloaded: {dest}", flush=True)
        return dest

    print(f"  downloading to {dest}", flush=True)
    try:
        mega.download_url(url, dest_path=dest_dir, dest_filename=info["name"])
    except Exception as e:
        print(f"  {source}: download failed ({type(e).__name__}: {e})",
              file=sys.stderr)
        return None
    if os.path.getsize(dest) != info["size"]:
        print(f"  {source}: size mismatch, keeping partial file", file=sys.stderr)
        return None
    print(f"  DONE {dest} {os.path.getsize(dest):,} bytes", flush=True)
    return dest


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--source", choices=["auto", "primary", "mirror"],
                    default="auto", help="which Mega link to use (default: auto)")
    ap.add_argument("--dest", default=os.path.join(ROOT, "firmware"),
                    help="output directory (default: <repo>/firmware)")
    ap.add_argument("--check", action="store_true",
                    help="only report what each Mega link serves, don't download")
    a = ap.parse_args()
    os.makedirs(a.dest, exist_ok=True)

    try:
        from mega import Mega
    except ImportError:
        sys.exit("mega.py is missing: pip install mega.py")

    mega = Mega()
    mega.login()

    order = ["primary", "mirror"] if a.source == "auto" else [a.source]
    if a.check:
        for source in order:
            try:
                info = mega.get_public_url_info(LINKS[source])
                print(f"  {source:8s} {info['name']}  {info['size']:,} bytes")
            except Exception as e:
                print(f"  {source:8s} FAILED ({type(e).__name__}: {e})")
        return

    for source in order:
        path = fetch(mega, source, a.dest, LINKS[source])
        if path:
            print("\nExtract it into firmware/ (7z or unzip both work):")
            print(f"  7z x -y -ofirmware '{path}'")
            return
    sys.exit("all firmware sources failed - try again later or use a browser")


if __name__ == "__main__":
    main()
