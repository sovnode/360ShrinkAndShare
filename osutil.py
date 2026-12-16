"""What differs between Windows and macOS (1.5), in one place. Light module: no video imports.

Windows keeps the calls it always made; each function here only adds the macOS way beside it:
  open_path / reveal        os.startfile and Explorer  |  `open` and `open -R` (Finder, the file selected)
  find_vlc / play_in_vlc    VLC's .exe                 |  /Applications/VLC.app (`open -a`)
  move_to_trash             the Recycle Bin            |  the Trash, through Finder so Put Back works
  online_only               OneDrive's 'recall' flags  |  a dataless File Provider file (iCloud, OneDrive)
  screens / work_area       the monitors' work areas   |  every display's bounds (CoreGraphics)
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
MOD = "Command" if IS_MAC else "Control"          # the modifier of keyboard shortcuts, as Tk names it
MOD_LABEL = "Cmd" if IS_MAC else "Ctrl"            # ... and as the window shows it
# Tk on macOS: the right button is Button-2 in Tk 8.6 and Button-3 from Tk 8.7; Ctrl+click is a right-click too
RIGHT_CLICK = ("<Button-2>", "<Button-3>", "<Control-Button-1>") if IS_MAC else ("<Button-3>",)

SF_DATALESS = 0x40000000                          # macOS: the file's data is in the cloud, not on this disk
_WIN_RECALL = 0x00400000 | 0x00040000              # Windows: RECALL_ON_DATA_ACCESS | RECALL_ON_OPEN

VLC_PATHS = ([r"C:\Program Files\VideoLAN\VLC\vlc.exe", r"C:\Program Files (x86)\VideoLAN\VLC\vlc.exe"] if not IS_MAC
             else ["/Applications/VLC.app", os.path.expanduser("~/Applications/VLC.app")])


def accel(key):
    """A menu accelerator: 'O' -> 'Ctrl+O' on Windows, 'Command-O' on macOS (Tk draws it as the Cmd symbol)."""
    return ("Command-%s" if IS_MAC else "Ctrl+%s") % key


def font(size, bold=False, mono=False):
    """A font for help text. Sizes are the Windows ones (points at 96 dpi); Tk on macOS counts 72 dpi, so the
    same text needs about 1.3 times the number there."""
    if IS_MAC:
        f = ("Menlo" if mono else "Helvetica Neue", int(round(size * 1.3)))
    else:
        f = ("Consolas" if mono else "Segoe UI", size)
    return f + ("bold",) if bold else f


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


def downloads_folder():
    return os.path.join(os.path.expanduser("~"), "Downloads")


# ------------------------------------------------------------------ screens (macOS)

class _CGRect(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double), ("w", ctypes.c_double), ("h", ctypes.c_double)]


def mac_screens():
    """macOS: every display's (left, top, right, bottom) in Tk's screen coordinates (top-left of the main display
    is 0, 0; a display to the left or above has negative ones). [] if it can't be told."""
    try:
        cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
        cg.CGDisplayBounds.restype = _CGRect
        cg.CGDisplayBounds.argtypes = [ctypes.c_uint32]
        ids = (ctypes.c_uint32 * 16)()
        n = ctypes.c_uint32(0)
        if cg.CGGetActiveDisplayList(16, ids, ctypes.byref(n)) != 0:
            return []
        out = []
        for i in range(n.value):
            r = cg.CGDisplayBounds(ids[i])
            out.append((int(r.x), int(r.y), int(r.x + r.w), int(r.y + r.h)))
        return out
    except (OSError, AttributeError):
        return []


def mac_work_area(x, y):
    """macOS: the display the point is on (else the nearest), or None."""
    best, dist = None, None
    for l, t, r, b in mac_screens():
        dx = max(l - x, 0, x - r + 1)
        dy = max(t - y, 0, y - b + 1)
        d = dx * dx + dy * dy
        if dist is None or d < dist:
            best, dist = (l, t + 30, r, b), d          # below the menu bar
    return best


def mac_on_screen(x, y):
    return any(l <= x < r and t <= y < b for l, t, r, b in mac_screens())


def mac_activate():
    """macOS: bring this program to the front (Tk's lift() only orders the windows inside it)."""
    try:
        objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
        ctypes.CDLL("/System/Library/Frameworks/AppKit.framework/AppKit")
        objc.objc_getClass.restype = ctypes.c_void_p
        objc.sel_registerName.restype = ctypes.c_void_p
        send = objc.objc_msgSend
        send.restype = ctypes.c_void_p
        send.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        app = send(objc.objc_getClass(b"NSApplication"), objc.sel_registerName(b"sharedApplication"))
        send.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_bool]
        send(app, objc.sel_registerName(b"activateIgnoringOtherApps:"), True)
    except (OSError, AttributeError):
        pass


def mac_app_name(name):
    """macOS: the name in the menu bar and its app menu (About / Hide / Quit ...) instead of 'Python'. Call it
    before the first Tk window."""
    try:
        objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
        ctypes.CDLL("/System/Library/Frameworks/Foundation.framework/Foundation")
        objc.objc_getClass.restype = ctypes.c_void_p
        objc.sel_registerName.restype = ctypes.c_void_p
        send = objc.objc_msgSend
        send.restype = ctypes.c_void_p

        def call(obj, sel, *args):
            send.argtypes = [ctypes.c_void_p, ctypes.c_void_p] + [ctypes.c_void_p if not isinstance(a, bytes)
                                                                  else ctypes.c_char_p for a in args]
            return send(obj, objc.sel_registerName(sel), *args)

        def nsstring(text):
            return call(objc.objc_getClass(b"NSString"), b"stringWithUTF8String:", text.encode("utf-8"))

        bundle = call(objc.objc_getClass(b"NSBundle"), b"mainBundle")
        info = call(bundle, b"infoDictionary")              # mutable in practice; checked, since changing an
        if info and call(info, b"isKindOfClass:", objc.objc_getClass(b"NSMutableDictionary")):   # immutable one
            call(info, b"setObject:forKey:", nsstring(name), nsstring("CFBundleName"))           # would abort
    except (OSError, AttributeError):
        pass
