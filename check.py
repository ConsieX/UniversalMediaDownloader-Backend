#!/usr/bin/env python3
"""Verify a local Firefox native-host installation without a media request."""
import json
from pathlib import Path
import struct
import subprocess
import sys

MANIFEST = Path.home() / ".mozilla/native-messaging-hosts/local.umd.json"
GECKO_ID = "universal-media-downloader@umd.local"

def main():
    if sys.platform != "linux":
        raise ValueError("This companion is Linux-only.")
    data = json.loads(MANIFEST.read_text())
    if data.get("name") != "local.umd" or data.get("type") != "stdio" or GECKO_ID not in data.get("allowed_extensions", []):
        raise ValueError("Incorrect Firefox registration. Re-run the installer.")
    path = Path(data["path"])
    if not path.is_absolute() or not path.is_file():
        raise ValueError("Registered helper is missing or has an invalid path.")
    req = b'{"action":"ping"}'
    result = subprocess.run([str(path)], input=struct.pack("=I", len(req)) + req,
                            capture_output=True, check=True, timeout=10)
    if len(result.stdout) < 4 or struct.unpack("=I", result.stdout[:4])[0] != len(result.stdout)-4:
        raise ValueError("Invalid response from the helper.")
    response = json.loads(result.stdout[4:])
    if not response.get("ok") or response.get("version") != "0.2.0":
        raise ValueError("Incompatible native helper.")
    print("Firefox host:", path)
    print("Companion release:", response.get("release", response["version"]))
    print("Download folder:", response.get("folder"))
    if not response.get("ready"):
        raise ValueError("Missing dependencies: " + ", ".join(response.get("missing", [])))
    print("Local ready. Native host and dependencies are available.")

if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(f"Not ready: {exc}", file=sys.stderr)
        sys.exit(1)
