#!/usr/bin/env python3
"""Download the X680 2022 stock ROM from Mega into ./firmware/.

The link is a public Mega folder item; no account is needed (mega.py logs in
anonymously). IPv4 is forced because mega.py hangs on hosts whose IPv6 route
is dead.

Usage: python3 tools/fetch_firmware.py [--dest DIR]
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

URL = "https://mega.nz/file/8hx1hDjJ#Rk5CWV3qX_gE_Ryb79hJsUjF4lvQeS2ggQJ38e7pXIo"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", default=os.path.join(ROOT, "firmware"),
                    help="output directory (default: <repo>/firmware)")
    a = ap.parse_args()
    os.makedirs(a.dest, exist_ok=True)

    try:
        from mega import Mega
    except ImportError:
        sys.exit("mega.py is missing: pip install mega.py")

    m = Mega()
    m.login()
    info = m.get_public_url_info(URL)
    print(f"file: {info['name']}  size: {info['size']:,} bytes", flush=True)

    dest = os.path.join(a.dest, info["name"])
    if os.path.exists(dest) and os.path.getsize(dest) == info["size"]:
        print(f"already downloaded: {dest}")
        return

    print(f"downloading to {dest}", flush=True)
    m.download_url(URL, dest_path=a.dest, dest_filename=info["name"])
    print(f"DONE {dest} {os.path.getsize(dest):,} bytes")


if __name__ == "__main__":
    main()
