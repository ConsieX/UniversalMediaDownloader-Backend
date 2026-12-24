#!/usr/bin/env python3
"""Register the same native messaging helper for desktop Linux WebExtensions."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
HOST = ROOT / "native" / "host.py"
NAME = "local.umd"
ORIGIN = re.compile(r"chrome-extension://[a-p]{32}/")
CHROME_ID = re.compile(r"[a-p]{32}")
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
CHROMIUM_PROFILES = (
    "google-chrome", "google-chrome-beta", "google-chrome-unstable",
    "chromium", "opera", "opera-gx", "opera-gx/Default",
    "BraveSoftware/Brave-Browser", "BraveSoftware/Brave-Browser-Beta",
    "BraveSoftware/Brave-Browser-Nightly", "microsoft-edge", "microsoft-edge-beta",
    "microsoft-edge-dev", "vivaldi", "vivaldi-snapshot",
)
FIREFOX = Path.home() / ".mozilla/native-messaging-hosts" / (NAME + ".json")
# Public Firefox add-on's stable ID. This must match the signed extension.
GECKO_ID = "universal-media-downloader@umd.local"
os.environ["PATH"] = os.pathsep.join((os.environ.get("PATH") or os.defpath,
                                     str(Path.home() / ".local/bin"), "/usr/local/bin"))

def targets():
    return [CONFIG / p / "NativeMessagingHosts" / (NAME + ".json") for p in CHROMIUM_PROFILES]

def load_manifest(path):
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text())
        if not isinstance(data, dict) or data.get("name") != NAME:
            raise ValueError("not a UMD registration")
        return data
    except (ValueError, OSError) as exc:
        raise SystemExit(f"Existing registration could not be read: {path}: {exc}. No replacement was made.")

def same_host(data):
    try:
        return Path(data["path"]).resolve() == HOST.resolve()
    except (KeyError, TypeError, OSError):
        return False

def atomic_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w",dir=path.parent,prefix=".umd-",delete=False) as tmp:
        json.dump(data,tmp,indent=2)
        tmp.write("\n")
        name = tmp.name
    try:
        os.replace(name,path)
    finally:
        Path(name).unlink(missing_ok=True)

def main():
    ap=argparse.ArgumentParser(description="UMD unified native host installer for Linux")
    ap.add_argument("ids",nargs="*",help="Extension IDs from each Chromium browser (32 letters a–p)")
    ap.add_argument("--uninstall",action="store_true",help="Remove only this project's host registrations")
    args=ap.parse_args()
    if sys.platform != "linux":
        ap.error("This installer is Linux-only.")
    if args.uninstall:
        for path in targets()+[FIREFOX]:
            data=load_manifest(path)
            if data and same_host(data):
                path.unlink()
                print("Removed:",path)
        print("Downloaded files and history retained.")
        return
    if any(CHROME_ID.fullmatch(i) is None for i in args.ids):
        ap.error("Each Chromium extension ID must contain exactly 32 letters a–p.")
    if not HOST.is_file():
        ap.error("The native helper is missing. Fully extract the UMD project first.")
    missing=[name for name in ("yt-dlp","ffmpeg") if not shutil.which(name)]
    if missing:
        print("Missing dependencies:",", ".join(missing))
        print("Install the missing commands using your distribution's package manager; see README.md.")
        sys.exit(1)
    if not shutil.which("xdg-open"):
        print("Optional xdg-utils is missing; Open file/folder/log buttons may not work.")
    registrations = []
    base={"name":NAME,"description":"Universal Media Downloader","path":str(HOST.resolve()),"type":"stdio"}
    # Firefox always has a fixed ID; no copy/paste required.
    old=load_manifest(FIREFOX)
    if old and not same_host(old):
        ap.error(f"{FIREFOX} points to another UMD installation; remove that registration before proceeding.")
    old_ids=old.get("allowed_extensions",[]) if old else []
    if not isinstance(old_ids,list): ap.error(f"Invalid allowed_extensions in {FIREFOX}")
    # Only authorize the current fixed Firefox add-on ID.
    registrations.append((FIREFOX,{**base,"allowed_extensions":[GECKO_ID]}))
    # Register the exact user-supplied IDs; keep existing UMD IDs instead of invalidating another browser.
    origins={f"chrome-extension://{i}/" for i in args.ids}
    if origins:
        for path in targets():
            old=load_manifest(path)
            if old and not same_host(old):
                ap.error(f"{path} points to another UMD installation; remove that registration before proceeding.")
            previous=old.get("allowed_origins",[]) if old else []
            if not isinstance(previous,list): ap.error(f"Invalid allowed_origins in {path}")
            previous={i for i in previous if isinstance(i,str) and ORIGIN.fullmatch(i)}
            registrations.append((path,{**base,"allowed_origins":sorted(origins|previous)}))
    for path,data in registrations:
        atomic_json(path,data)
        print("Registered:",path)
    print("\nFirefox: registered automatically.")
    if not origins:
        print("Chromium registration unchanged. To add Opera/Chrome/Chromium/Brave/Edge/Vivaldi, rerun install.sh with the ID of your installed UMD extension.")
    else:
        print("Chromium: registered supplied ID(s). Reload the unpacked extension in each browser.")
    print("Helper:",HOST.resolve())
if __name__ == "__main__":
    main()
