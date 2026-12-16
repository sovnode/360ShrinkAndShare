#!/bin/sh
# macOS: double-click in Finder to start 360 Shrink and Share from this folder (1.5).
# The first time it makes the app's own Python environment here (.venv, with PyAV, numpy and Pillow), which
# needs Python 3.14 from python.org (its installer includes Tk). Close this Terminal window once the app is open.
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python3 ]; then
  PY=""
  for p in /Library/Frameworks/Python.framework/Versions/3.14/bin/python3.14 python3.14 python3; do
    if command -v "$p" >/dev/null 2>&1 && "$p" -c "import tkinter" 2>/dev/null; then PY="$p"; break; fi
  done
  if [ -z "$PY" ]; then
    echo "No Python with tkinter found. Install Python 3.14 from https://www.python.org/downloads/macos/"
    exit 1
  fi
  echo "Setting up (once): $PY -m venv .venv, then pip install av numpy pillow"
  "$PY" -m venv .venv && .venv/bin/python3 -m pip install --quiet av numpy pillow || exit 1
fi
nohup .venv/bin/python3 app.pyw "$@" >/dev/null 2>&1 &
