#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

if [[ "$(uname -s)" != "Linux" ]]; then
    echo "Error: install.sh is for Linux. Use run.ps1 or the Windows .bat installers on Windows." >&2
    exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
    echo "Error: Python 3 is required to patch Spotify on Linux." >&2
    exit 1
fi

if [[ ! -f "$SCRIPT_DIR/linux/spotx.py" || ! -f "$SCRIPT_DIR/patches/patches.json" ]]; then
    TEMP_DIR="$(mktemp -d)"
    trap 'rm -rf "$TEMP_DIR"' EXIT
    BASE_URL="https://raw.githubusercontent.com/WeLoveAddyTech/SpotX/refs/heads/main"
    if command -v curl >/dev/null 2>&1; then
        mkdir -p "$TEMP_DIR/linux" "$TEMP_DIR/patches"
        curl -fsSL "$BASE_URL/linux/spotx.py" -o "$TEMP_DIR/linux/spotx.py"
        curl -fsSL "$BASE_URL/patches/patches.json" -o "$TEMP_DIR/patches.json"
    elif command -v wget >/dev/null 2>&1; then
        mkdir -p "$TEMP_DIR/linux" "$TEMP_DIR/patches"
        wget -q "$BASE_URL/linux/spotx.py" -O "$TEMP_DIR/linux/spotx.py"
        wget -q "$BASE_URL/patches/patches.json" -O "$TEMP_DIR/patches.json"
    else
        echo "Error: curl or wget is required for the direct-download installer." >&2
        exit 1
    fi
    mv "$TEMP_DIR/patches.json" "$TEMP_DIR/patches/patches.json"
    python3 "$TEMP_DIR/linux/spotx.py" "$@"
    STATUS=$?
    rm -rf "$TEMP_DIR"
    trap - EXIT
    exit "$STATUS"
fi

exec python3 "$SCRIPT_DIR/linux/spotx.py" "$@"
