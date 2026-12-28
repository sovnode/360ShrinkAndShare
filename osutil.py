"""What differs between Windows and macOS (1.5), in one place. Light module: no video imports.

Windows keeps the calls it always made; each function here only adds the macOS way beside it:
  open_path / reveal        os.startfile and Explorer  |  `open` and `open -R` (Finder, the file selected)
  find_vlc / play_in_vlc    VLC's .exe                 |  /Applications/VLC.app (`open -a`)
  move_to_trash             the Recycle Bin            |  the Trash, through Finder so Put Back works
  online_only               OneDrive's 'recall' flags  |  a dataless File Provider file (iCloud, OneDrive)
  cards / on_card           drives with a DCIM folder  |  the same, under /Volumes
  keep_awake                SetThreadExecutionState    |  caffeinate
  removable                 a removable drive          |  a disk under /Volumes (camera, card, USB stick)
"""
import ctypes
import os
import subprocess
import sys

IS_MAC = sys.platform == "darwin"
IS_WIN = os.name == "nt"

FILE_MANAGER = "Finder" if IS_MAC else "File Explorer"
TRASH = "Trash" if IS_MAC else "Recycle Bin"

SF_DATALESS = 0x40000000                          # macOS: the file's data is in the cloud, not on this disk
_WIN_RECALL = 0x00400000 | 0x00040000              # Windows: RECALL_ON_DATA_ACCESS | RECALL_ON_OPEN

VLC_PATHS = ([r"C:\Program Files\VideoLAN\VLC\vlc.exe", r"C:\Program Files (x86)\VideoLAN\VLC\vlc.exe"] if not IS_MAC
             else ["/Applications/VLC.app", os.path.expanduser("~/Applications/VLC.app")])


# ------------------------------------------------------------------ files

def open_path(path):
    """Open a file or folder with its usual program (a folder in Explorer / Finder, a page in the browser)."""
    if IS_MAC:
        subprocess.Popen(["open", path])
    else:
        os.startfile(path)


def reveal(path):
    """Show the file in its folder, selected."""
    if IS_MAC:
        subprocess.Popen(["open", "-R", path])
    else:
        subprocess.Popen('explorer /select,"%s"' % path)


def find_vlc():
    return next((p for p in VLC_PATHS if os.path.exists(p)), None)


def play_in_vlc(vlc, path):
    if IS_MAC:
        subprocess.Popen(["open", "-a", vlc, path])
    else:
        subprocess.Popen([vlc, path])


def online_only(path):
    """True for a cloud placeholder: reading it would download it (OneDrive on Windows; iCloud Drive or OneDrive's
    File Provider on macOS). Only the file's attributes are read, so nothing is downloaded here."""
    try:
        st = os.stat(path)
    except OSError:
        return False
    if IS_MAC:
        return bool(getattr(st, "st_flags", 0) & SF_DATALESS)
    return bool(getattr(st, "st_file_attributes", 0) & _WIN_RECALL)


_FINDER_TRASH = ('on run argv\n'
                 'tell application "Finder" to delete (POSIX file (item 1 of argv) as alias)\n'
                 'end run')
_FOUNDATION_TRASH = ('function run(argv) { ObjC.import("Foundation"); '
                     'return $.NSFileManager.defaultManager.trashItemAtURLResultingItemURLError('
                     '$.NSURL.fileURLWithPath(argv[0]), null, null); }')


def mac_trash(path):
    """macOS: to the Trash. Through Finder first, so Put Back works (the first time macOS asks to let the app
    control Finder); if that is refused, through Foundation (no Put Back, still in the Trash)."""
    path = os.path.abspath(path)
    for lang, script in (("AppleScript", _FINDER_TRASH), ("JavaScript", _FOUNDATION_TRASH)):
        try:
            subprocess.run(["osascript", "-l", lang, "-e", script, path], capture_output=True, timeout=120)
        except (OSError, subprocess.SubprocessError):
            continue
        if not os.path.exists(path):
            return True
    return False


def removable(path):
    """True for a file on a removable drive: a camera (the X6 shows up as a drive) or a card reader."""
    if IS_MAC:
        return os.path.realpath(path).startswith("/Volumes/")
    try:
        return ctypes.windll.kernel32.GetDriveTypeW(os.path.splitdrive(os.path.abspath(path))[0] + "\\") == 2
    except (AttributeError, OSError):
        return False


def volumes():
    """The cards, sticks and drives that are connected, besides this computer's own disk: their folders."""
    if IS_MAC:
        try:
            l = [os.path.join("/Volumes", n) for n in sorted(os.listdir("/Volumes")) if n[0] != "."]
        except OSError:
            return []
        return [p for p in l if os.path.ismount(p) and not os.path.samefile(p, "/")]
    if not IS_WIN:
        return []
    bits = ctypes.windll.kernel32.GetLogicalDrives()
    return [chr(65 + n) + ":\\" for n in range(26) if bits >> n & 1 and
            ctypes.windll.kernel32.GetDriveTypeW(chr(65 + n) + ":\\") in (2, 3)]


def _is_card(root):
    return os.path.isdir(os.path.join(root, "DCIM"))


def cards():
    """The folders of a connected camera or camera card: it has a DCIM folder."""
    return [v for v in volumes() if _is_card(v)]


def on_card(path):
    """Is this on a camera or its card? Nothing is ever saved there."""
    path = os.path.abspath(path)
    if IS_MAC:
        return path.startswith("/Volumes/") and _is_card(os.path.join("/Volumes", path.split("/")[2]))
    return removable(path) and _is_card(os.path.splitdrive(path)[0] + "\\")


def keep_awake():
    """The computer doesn't go to sleep by itself until the function this returns is called, or this program ends."""
    if IS_MAC:
        try:
            p = subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())])
        except OSError:
            return lambda: None
        return lambda: (p.terminate(), p.wait())
    if IS_WIN:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)       # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
        return lambda: ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
    return lambda: None


def downloads_folder():
    return os.path.join(os.path.expanduser("~"), "Downloads")
