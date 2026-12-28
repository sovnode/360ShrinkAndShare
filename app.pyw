"""360 Shrink and Share - starts the window. Shortcut: "360 Shrink and Share.lnk" (pythonw app.pyw).

The Explorer right-click menu runs:
  pythonw app.pyw --enqueue --preset NAME FILE    convert FILE with that preset now
  pythonw app.pyw --add FILE                      put FILE in the list, don't start
  pythonw app.pyw --scan FOLDER                   find the 360 videos in FOLDER and list them
  ... --out DIR                                   save in DIR ('Save in folder'), e.g. from the Field Capture
                                                  Dashboard for Insta360 clips still on the camera
Every call drops a small job file into the data folder's queue (see paths.py). The first call opens
the window; later calls see the window's named mutex and leave the job to it (Explorer starts one
process per selected file, and they must not each open a window). On macOS a lock on a file in the data folder
does what the mutex does (1.5).
"""
import ctypes
import json
import os
import sys
import time
from ctypes import wintypes

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import paths  # noqa: E402

MUTEX_NAME = "Local\\Video360Shrinker.Window" + paths.INSTANCE


def parse_job(argv):
    job = {"action": "show", "files": [], "preset": None, "start": False, "time": time.time()}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--enqueue":
            job.update(action="add", start=True)
        elif a == "--add":
            job["action"] = "add"
        elif a == "--scan":
            job["action"] = "scan"
        elif a == "--no-raise":                   # for scripted tests: don't bring the window forward
            job["raise"] = False
        elif a in ("--preset", "--geometry") and i + 1 < len(argv):
            job[a[2:]] = argv[i + 1]
            i += 1
        elif a == "--out" and i + 1 < len(argv):
            job["out"] = os.path.abspath(argv[i + 1])
            i += 1
        else:
            job["files"].append(os.path.abspath(a))
        i += 1
    return job


def write_job(job):
    paths.ensure_dirs()
    name = "%d-%d.json" % (time.time_ns(), os.getpid())
    tmp = os.path.join(paths.QUEUE_DIR, name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(job, f)
    os.replace(tmp, os.path.join(paths.QUEUE_DIR, name))


def _mac_lock():
    """macOS: the window process holds an exclusive lock on a file in the data folder. -> the open file (keep it
    open while the window runs), or None when another window holds it and will take the job."""
    import fcntl
    f = open(os.path.join(paths.DATA_DIR, "window%s.lock" % paths.INSTANCE), "a+")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def _open(job, lock):
    paths.add_pylib()
    import importlib.util
    if not importlib.util.find_spec("webview"):   # the window is a page, shown by the browser that's part of the computer (1.7)
        _say("One part of the program is missing (pywebview). " + (
            "Delete the .venv folder next to the program, then double-click Start 360 Shrink and Share.command again."
            if sys.platform == "darwin" else "Install the newest package again."))
        return
    if os.name == "nt":
        from webview.platforms import winforms    # without WebView2 it falls back to Internet Explorer, where the page stays empty
        if winforms.renderer != "edgechromium":
            _say("The window needs WebView2, a free part of Windows that's missing on this computer. Get the \"Evergreen "
                 "Bootstrapper\" from Microsoft, run it once, and start the program again:\n\n"
                 "https://developer.microsoft.com/microsoft-edge/webview2/")
            return
    import mainwindow                             # the heavy imports happen only in the window process
    mainwindow.run(geometry=job.get("geometry"), mutex=lock)


def _say(text):
    """A message without a window."""
    print(text, file=sys.stderr)
    if sys.platform == "darwin":
        import subprocess
        subprocess.run(["osascript", "-e", "on run a", "-e", "display alert (item 1 of a) message (item 2 of a)", "-e", "end run",
                        paths.APP_NAME, text], capture_output=True)
    elif os.name == "nt":
        ctypes.windll.user32.MessageBoxW(None, text, paths.APP_NAME, 0x30)


def main():
    job = parse_job(sys.argv[1:])
    write_job(job)
    if sys.platform == "darwin":
        lock = _mac_lock()
        if lock is None:                          # the open window takes the job
            return
        _open(job, lock)
        return
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = wintypes.HANDLE
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    handle = k32.CreateMutexW(None, False, MUTEX_NAME)
    if ctypes.get_last_error() == 183:            # ERROR_ALREADY_EXISTS: the open window takes the job
        try:                                      # Explorer gave this process the right to come to the
            ctypes.windll.user32.AllowSetForegroundWindow(wintypes.DWORD(0xFFFFFFFF))   # front: pass it on
        except OSError:
            pass
        return
    _open(job, handle)


if __name__ == "__main__":
    main()
