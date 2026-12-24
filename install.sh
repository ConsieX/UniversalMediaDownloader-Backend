#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
chmod +x native/host.py
exec python3 register.py "$@"
