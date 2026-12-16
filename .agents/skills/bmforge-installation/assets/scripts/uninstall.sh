#!/usr/bin/env bash
# Destroy owned application data. Keep credentials unless explicitly decommissioning.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
exec python3 -B scripts/install.py uninstall "$@"
