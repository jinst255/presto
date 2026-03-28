#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
	if command -v python >/dev/null 2>&1; then
		PYTHON_BIN="python"
	else
		echo "No Python executable found. Set PYTHON_BIN or install python3."
		exit 127
	fi
fi

"$PYTHON_BIN" -m pip install --upgrade pip --break-system-packages
"$PYTHON_BIN" -m pip install -r requirements.txt --break-system-packages

"$PYTHON_BIN" -m PyInstaller \
	--noconfirm \
	--clean \
	--onefile \
	--name presto \
	--add-data "strings:strings" \
	--add-data "audio:audio" \
	main.py

echo "Build complete: dist/presto"
