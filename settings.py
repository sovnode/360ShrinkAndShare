"""The window's own settings (settings.json in the data folder). Light module."""
import json
import os
import threading

import paths

_lock = threading.Lock()


def load():
    try:
        with open(paths.SETTINGS_FILE, encoding="utf-8") as f:
            s = json.load(f)
        return s if isinstance(s, dict) else {}
    except (OSError, ValueError):
        return {}


def change(**new):
    """Change these and keep the rest. One that can't be saved is no reason to stop."""
    with _lock:
        s = dict(load(), **new)
        try:
            paths.ensure_dirs()
            tmp = paths.SETTINGS_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(s, f, indent=1)
            os.replace(tmp, paths.SETTINGS_FILE)
        except OSError:
            pass
        return s
