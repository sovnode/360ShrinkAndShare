#!/bin/sh
# macOS: double-click in Finder to start 360 Shrink and Share from this folder (1.5).
# The first time it makes the app's own Python environment here (.venv, with the packages in requirements.txt), which
# needs Python 3.14 from python.org. After an update that needs another package, it gets that one, too. Close this
# Terminal window once the app is open.
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python3 ]; then
  PY=""
  for p in /Library/Frameworks/Python.framework/Versions/3.14/bin/python3.14 python3.14 python3; do
    if command -v "$p" >/dev/null 2>&1; then PY="$p"; break; fi
  done
  if [ -z "$PY" ]; then
    echo "No Python found. Install Python 3.14 from https://www.python.org/downloads/macos/"
    exit 1
  fi
  echo "Setting up (once): $PY -m venv .venv"
  "$PY" -m venv .venv || exit 1
fi
if ! .venv/bin/python3 -c "import av, numpy, PIL, webview" 2>/dev/null; then
  echo "Getting what the app needs (once), from requirements.txt"
  .venv/bin/python3 -m pip install --quiet -r requirements.txt || exit 1
fi
nohup .venv/bin/python3 app.pyw "$@" >/dev/null 2>&1 &
