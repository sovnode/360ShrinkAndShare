"""Hover help (1.4): hold the mouse on a menu item or a setting for a moment and an explanation pops up.

Tk has no tooltips, and on Windows its menus are native: a menu sends <<MenuSelect>> to a clone of itself whose
path tkinter does not know, so the active entry is read with a raw Tcl call, and the pop-up is placed beside the
menu window found under the pointer (class #32768). Timers still run while a menu is open, so the same pop-up
window serves menus and widgets.
"""
import ctypes
import tkinter as tk

import osutil

DELAY_MS = 700
WRAP_PX = 430

# ------------------------------------------------------------------ texts: menus (by label)

RECYCLE = ("Frees the space the original took: it goes to the Recycle Bin (you can restore it from there), but "
           "only when the log shows a checked conversion of exactly this file and the converted file is still "
           "there, unchanged. It asks before moving anything.")

MENU = {
    # File
    "Add videos...": "Pick one or more 360 videos (.mp4, .insv, ...) to add to the list. Each row gets the preset "
                     "chosen at the bottom of the window; nothing starts until you press Start.",
    "Add folder (find 360 videos)...": "Looks through a folder and its subfolders for videos of 5 MB or more, "
                                       "checks each one's shape (a 360 video is twice as wide as high, or an "
                                       "Insta360 clip) and adds the 360 ones to the list.",
    "Open a crop job (.md)...": "A crop job is a small markdown file, usually written by an AI assistant, that "
                                "names a video and the parts to cut out of it. Each video in the job is added to "
                                "the list with its parts already set, so you can check them before pressing Start.",
    "Browser page from a 360 video or slideshow (.mp4)...": "Packs a 360 video you already have into one .html "
                                                            "file with its own 360 viewer. It opens in Edge or "
                                                            "Chrome, so people without VLC can watch it.",
    "360 photos (stills, interval) to an album or movie...": "Insta360 photos (.insp, stitched here) or 360 JPEGs, "
        "such as a set taken with the camera's interval mode: one browser album with a map of where they were taken "
        "(street, terrain, lidar or satellite) and a .gpx of the places, and / or an 8K slideshow movie.",
    "Browser album from a folder of 360 photos...": "Packs a folder of 360 JPEG photos into one .html album: arrow "
                                                    "keys for next and previous, drag to look around, scroll to "
                                                    "zoom. Nothing to install for whoever opens it.",
    "Remove selected from list": "Takes the selected rows off the list. The video files are not touched.",
    "Clear finished": "Takes every finished row (done, failed or not converted) off the list. Files are not "
                      "touched.",
    "Exit": "Closes the app. If a conversion is running, it asks first, then stops it.",
    # Presets
    "Edit presets...": "Opens the preset editor: what each preset makes (slideshow, 12 fps video or photos), how "
                       "often it takes a panorama, the size and the quality. Hold the mouse on any setting there "
                       "for its own explanation.",
    # Tools
    "Right-click menu in File Explorer": "Adds this app to the right-click menu of videos in File Explorer (on "
                                         "Windows 11: Show more options, or Shift + right-click), with one entry "
                                         "per preset. Untick to remove it again.",
    "Check the GPU...": "Tests which video encoders the graphics cards can run (NVIDIA, Intel Quick Sync) and up "
                        "to what size. The presets use the GPU when it works and fall back to the CPU when not.",
    "Insta360 stitch settings...": "How the Insta360 SDK stitches a raw .insv clip into one 8K 360 video before "
                                   "the preset runs: stitching method, stabilisation, denoise, colour and more. "
                                   "Used for every Insta360 clip.",
    "Insta360 clips: also keep the 8K stitch": (
        "Only for Insta360 clips (.insv). Other videos are not affected.\n\n"
        "An .insv clip is raw lens footage, so the app first has the Insta360 SDK stitch it into one full-size 8K "
        "360 MP4, then makes the preset's output from that.\n\n"
        "Off (the default): the 8K stitch is a temporary file, deleted when the conversion finishes.\n"
        "On: it is also kept in the output folder as \"<clip name> (8K stitch).mp4\" (an existing file of that "
        "name is never overwritten).\n\n"
        "Turn it on for a full-quality copy that plays in any 360 player or editor, so the clip need not be "
        "stitched again in Insta360 Studio. Expect around 1 GB for a few minutes of footage. Applies to clips "
        "added to the list after you tick it."),
    "Open the conversion log folder": "Opens the folder with one log file per conversion: what was read, which "
                                      "encoder ran, and any error in full.",
    "Open the data folder (presets)": "Opens the folder where the app keeps its presets (presets.json), its "
                                      "settings and the Insta360 stitch settings.",
    # Help
    "Quick help": "A short guide for people: adding videos, presets, parts, and what each kind of output is for.",
    "Full reference (for AI assistants)...": "The complete reference: every preset setting with its range, the "
                                             "command line, crop job files and the JSON output. Written so an AI "
                                             "assistant can drive the app, but readable by anyone.",
    "Download the AI-assistant skill...": "Saves the skill files to your Downloads folder (a folder and a zip). "
                                          "With them installed, Claude, Antigravity, Codex or another assistant "
                                          "can run this app for you. HOW TO INSTALL.txt inside says where they go.",
    "New crop job file...": "Saves an empty crop job (a markdown file) to fill in: the video, the output folder "
                            "and one table row per part. Open it with File > Open a crop job, or have an AI "
                            "assistant run it.",
    "Insta360 stitch settings: test results": "The test of every Insta360 stitch setting on an X6 clip (stitch "
                                              "time, size of the 12 fps file, what changed in the picture) that "
                                              "the default settings were chosen from.",
    "Read me": "The app's read-me: what it does, every feature by version, and how it is built. Opens with a "
               "Find box, like the other help windows.",
    # list right-click menu
    "Play in VLC": "Plays the converted file in VLC, which shows 360 video you can drag to look around.",
    "Play": "Plays the converted file in the default video player.",
    "Open in the browser": "Opens the browser page this row made.",
    "Show the output in its folder": "Opens File Explorer with the converted file selected.",
    "Show the original in its folder": "Opens File Explorer with the original video selected.",
    "Set preset": "Gives the selected rows another preset (rows that are waiting, stopped or not converted; "
                  "not one that is running or done).",
    "Parts of this video (crop)...": "Cut parts out of this video, each into its own file (the video stays 360), "
                                     "each with this row's preset or another one. No parts = the whole video.",
    "Remove from list": "Takes the selected rows off the list. The video files are not touched.",
    "Send the original to the Recycle Bin...": RECYCLE,
    "Send the originals to the Recycle Bin...": RECYCLE,
    "Send the original to the Trash...": RECYCLE.replace("Recycle Bin", "Trash"),
    "Send the originals to the Trash...": RECYCLE.replace("Recycle Bin", "Trash"),
}

# ------------------------------------------------------------------ texts: preset editor (by field key)

PRESET = {
    "name": "The preset's name, as shown in the preset list, the right-click menu and the command line. Letters, "
            "digits, spaces and , . ( ) + & ' _ - only.",
    "description": "A sentence saying what the preset makes. Shown beside the preset choice in the main window.",
    "output": "What the preset makes:\n"
              "- Video: a 360 slideshow MP4, one panorama per interval, each shown for a set time.\n"
              "- Photos: a folder of 360 JPEG panoramas, one per interval.\n"
              "- 12 fps video: the whole video kept at 12 frames a second, with a chapter on the sharpest frame "
              "of every interval.",
    "interval": "Seconds between panoramas: one is taken from every interval of the video. 5 s suits a walk; "
                "shorter catches more but makes a bigger file. For 12 fps video it is the chapter spacing (at "
                "most 5 s).",
    "width": "Width of the output in pixels; the height follows the video (360 video is twice as wide as it is "
             "high). Original keeps the video's own size (8K for an X6 stitch). Never enlarged. 5760 or 3840 is "
             "plenty on most screens and much smaller.",
    "pick": "Which frame of each interval becomes the panorama. Sharpest looks through the interval and keeps "
            "the least blurred frame (best for walking footage). Nearest takes the frame at the interval mark "
            "(faster, but may catch motion blur).",
    "search": "How hard the sharpest-frame search looks. Keyframes only is fast but sees few frames; every 0.5 s "
              "is thorough and slow. Auto uses keyframes when there are two or more per interval, otherwise "
              "every 0.5 s.",
    "skip_unchanged": "Leaves out a panorama that looks the same as the one before, for example while the "
                      "camera stands still. Makes the slideshow shorter and smaller.",
    "timing": "How long each panorama stays on screen. Fixed time shows each one for the same seconds (1.5 s), "
              "so the slideshow is short and VLC's next-frame key keeps stepping. Real time keeps the original "
              "timeline, so a panorama from minute 3 plays at minute 3, and it can carry sound.",
    "hold": "Seconds each panorama is shown when Timing is fixed time per panorama. 1.5 s in the built-in "
            "presets.",
    "codec": "The video format. HEVC (H.265) is the smallest and plays in VLC and on recent PCs. H.264 plays "
             "anywhere, at about twice the size. AV1 is small and quick to make but needs a newer player.",
    "crf": "Picture quality of the slideshow: lower = better and bigger, higher = smaller and softer. Each step "
           "of about 6 halves or doubles the size. HEVC 32 was measured in 1.4 to look the same as 30 at a "
           "smaller size; H.264 needs a lower number (27) for the same look.",
    "encoder": "What makes the video. The GPU (NVIDIA or Intel Quick Sync; on a Mac, the Apple GPU) is many times "
               "faster than the CPU and is set to the same picture quality. Automatic tries the GPU first and "
               "falls back to the CPU. AV1 is always made on the CPU.",
    "speed": "How long the encoder works on each frame. Slower makes a slightly smaller file at the same "
             "quality and takes longer. For 12 fps video it sets the GPU's own speed (Medium = Quick Sync "
             "medium / NVIDIA p7).",
    "keyframe_every": "A keyframe every this many panoramas. 1 = every panorama is a keyframe, so a player can "
                      "jump to any of them instantly. Higher numbers make the file a little smaller but stepping "
                      "back is slower.",
    "audio": "Sound in the output. Only with Real time (a fixed-time slideshow has no timeline to match) or 12 "
             "fps video. Speech is mono 48 kbps, Standard stereo 96 kbps, Original copies the sound unchanged.",
    "jpeg_quality": "JPEG quality of each photo, 30-100. Higher = sharper and bigger. 80 was measured in 1.4 to "
                    "look the same as 88 at a quarter less size.",
    "video_qp": "Picture quality of every frame of a 12 fps video (the quantizer): lower = better and bigger. "
                "32 is the default since 1.4, about half the size of 26 with the foliage still sharp; 26 is "
                "about twice the size; 35 is smaller and softer.",
    "drop_blurry": "12 fps video only: leaves out this percentage of frames, the blurriest ones of each chapter "
                   "interval (never the chapter frame, never two frames in a row). The frames are cut from the "
                   "file to make it smaller; the next frame stays on screen longer, so the timeline and sound "
                   "stay in step. 20 in the built-in preset.",
    "html": "Also packs the result into one .html file with its own 360 viewer. It opens in Edge or Chrome on any "
            "PC with nothing to install: a video or slideshow plays there, photos become an album.",
    "menu": "Lists this preset in the File Explorer right-click menu (when the right-click menu is turned on "
            "under Tools).",
}

# ------------------------------------------------------------------ texts: Insta360 stitch settings (by key)

STITCH = {
    "stitch_type": "How the two lens images are joined at the seam:\n"
                   "- template: fastest, fixed seams; fine for distant scenes.\n"
                   "- optflow: optical-flow seams, smoother for near objects.\n"
                   "- dynamicstitch: the flow is worked out every frame, for moving scenes.\n"
                   "- aistitch: AI seams, the cleanest and slowest. The default since the 2026-12-14 test.",
    "accessory": "A lens guard or dive case on the camera bends the image, and the stitch must correct for it. "
                 "Auto reads it from the clip; set it only if the clip was recorded with the wrong setting.",
    "stabilize": "FlowState stabilisation from the camera's gyro: the horizon stays level and the shake is "
                 "smoothed out. Off leaves the view tilting with the camera.",
    "direction_lock": "Keeps the starting view pointing the same way for the whole clip, instead of turning "
                      "with the camera's heading. Useful when the camera was carried facing different ways.",
    "stitch_fusion": "Blends the exposure of the two lenses across the seam so one side is not brighter. Not "
                     "used with template stitching.",
    "denoise": "Removes sensor noise, mostly visible in dim rooms. The 12 fps files come out about a fifth "
               "smaller (noise is costly to store), but stitching takes about 2.5 times as long.",
    "colorplus": "Insta360's AI colour enhancement: brighter, more saturated colour. Helps dim walks; can look "
                 "overdone outdoors.",
    "deflicker": "Removes the flicker that mains-powered lights (some LEDs, fluorescent tubes) put in video.",
    "defringe": "Removes purple fringes along bright edges, such as windows and skylights against a dark "
                "ceiling.",
    "ten_bit": "Stitches in 10-bit colour. Only helps if you keep the 8K stitch for editing: the 12 fps video "
               "and slideshows are 8-bit either way.",
    "bitrate_mbps": "Bitrate of the 8K stitch in Mbps. 0 = the camera's own (about 60 Mbps at 8K). The stitch is "
                    "temporary unless you keep it, so a higher number mostly costs time and disk while it runs.",
    "grading": "Colour grading applied while stitching, the same sliders as in Insta360 Studio. 0 leaves the "
               "picture unchanged; -100 to 100 (definition 0 to 100). Applies to every Insta360 clip.",
}

GRADE = {
    "exposure": "Exposure: brightens or darkens the whole picture, as if the camera had let in more or less light.",
    "highlights": "Highlights: pulls bright areas (windows, skylights, lamps) down or up without touching the rest.",
    "shadows": "Shadows: lifts or deepens the dark areas, such as under machines and in corners.",
    "contrast": "Contrast: the difference between light and dark; higher looks punchier, lower flatter.",
    "brightness": "Brightness: shifts the mid-tones lighter or darker.",
    "blackpoint": "Black point: how dark the darkest parts are; higher gives deeper blacks.",
    "saturation": "Saturation: the strength of every colour; -100 is black and white.",
    "vibrance": "Vibrance: strengthens the weaker colours more than the strong ones, so skin and signs stay natural.",
    "warmth": "Warmth: shifts the colour towards yellow (warmer) or blue (cooler), for lighting that looks off.",
    "tint": "Tint: shifts the colour towards magenta or green, for a green cast under some lamps.",
    "definition": "Definition: sharpens edges and local contrast, 0 to 100. Sharper also means a bigger 12 fps file.",
}

# ------------------------------------------------------------------ texts: parts editor

PARTS = {
    "name": "The part's name. It goes into the output file name, after the video's name.",
    "from": "Where the part starts, as m:ss or h:mm:ss (tenths allowed, like 1:05.5). Empty = the start.",
    "to": "Where the part ends, as m:ss or h:mm:ss. Empty = the end of the video.",
    "preset": "The preset for this part: the one the video's row has, or any other, so one video can give, say, "
              "a 12 fps video of one stretch and photos of another.",
    "settings": "Changes to the preset for this part only, as key=value pairs separated by commas, for example "
                "interval=3, width=3840. The keys are the preset settings named in Help > Full reference.",
}


# ------------------------------------------------------------------ the pop-up

class _Pop:
    """One pop-up per main window, shared by menus and widgets."""

    def __init__(self, root):
        self.root = root
        self.win = None
        self.job = None
        self.key = None
        try:
            self.scale = root.winfo_fpixels("1i") / 96.0
        except tk.TclError:
            self.scale = 1.0

    def schedule(self, key, text, place):
        if key == self.key and (self.job or self.win):
            return
        self.hide()
        self.key = key
        self.job = self.root.after(DELAY_MS, lambda: self.show(text, place))

    def show(self, text, place):
        self.job = None
        if not text:
            return
        w = tk.Toplevel(self.root)
        w.overrideredirect(True)
        try:
            w.attributes("-topmost", True)
        except tk.TclError:
            pass
        tk.Label(w, text=text, justify="left", background="#ffffe1", foreground="#222222", relief="solid",
                 borderwidth=1, padx=8, pady=6, wraplength=int(WRAP_PX * self.scale),
                 font=osutil.font(9)).pack()
        w.update_idletasks()
        tw, th = w.winfo_reqwidth(), w.winfo_reqheight()
        x, y, ax, ay = place(tw, th)
        left, top, right, bottom = _work_area(ax, ay, w)     # the monitor the anchor is on, not the main one
        x = max(left, min(x, right - tw - 4))
        y = max(top, min(y, bottom - th - 4))
        w.geometry("+%d+%d" % (x, y))
        w.deiconify()
        w.lift()
        w.update()                      # draw now: inside a Windows menu loop the idle redraw would wait
        self.win = w

    def hide(self, *_):
        if self.job:
            self.root.after_cancel(self.job)
            self.job = None
        if self.win is not None:
            try:
                self.win.destroy()
                self.root.update_idletasks()
            except tk.TclError:
                pass
            self.win = None
        self.key = None


def _pop(widget):
    root = widget._root()
    if not hasattr(root, "_hover_pop"):
        root._hover_pop = _Pop(root)
    return root._hover_pop


def attach(widget, text):
    """Hover help on a widget; text is a string or a function giving one (read when it shows). Returns the
    widget, so it can be packed or gridded in the same line."""
    pop = _pop(widget)

    def place(w, h):
        ax, ay = widget.winfo_rootx(), widget.winfo_rooty()
        bottom = _work_area(ax, ay, widget)[3]
        y = ay + widget.winfo_height() + 4
        if y + h > bottom - 4:
            y = ay - h - 4
        return ax + 12, y, ax, ay

    def enter(_e):
        pop.schedule(widget, text() if callable(text) else text, place)

    widget.bind("<Enter>", enter, add="+")
    widget.bind("<Leave>", pop.hide, add="+")
    widget.bind("<ButtonPress>", pop.hide, add="+")
    widget.bind("<Destroy>", pop.hide, add="+")
    return widget


class _RECT(ctypes.Structure):
    _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long), ("r", ctypes.c_long), ("b", ctypes.c_long)]


class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_ulong), ("rc", _RECT), ("work", _RECT), ("flags", ctypes.c_ulong)]


def _work_area(x, y, widget):
    """Work area (left, top, right, bottom) of the monitor nearest the point. With a second monitor to the left of
    or above the main one its coordinates are negative, so the main screen's 0..width is not the limit."""
    if osutil.IS_MAC:
        area = osutil.mac_work_area(x, y)
        if area:
            return area
    try:
        u = ctypes.windll.user32
        u.MonitorFromPoint.argtypes = [_POINT, ctypes.c_ulong]
        u.MonitorFromPoint.restype = ctypes.c_void_p
        mon = u.MonitorFromPoint(_POINT(int(x), int(y)), 2)          # MONITOR_DEFAULTTONEAREST
        mi = _MONITORINFO()
        mi.cb = ctypes.sizeof(mi)
        if mon and u.GetMonitorInfoW(ctypes.c_void_p(mon), ctypes.byref(mi)):
            return mi.work.l, mi.work.t, mi.work.r, mi.work.b
    except Exception:  # noqa: BLE001
        pass
    return 0, 0, widget.winfo_screenwidth(), widget.winfo_screenheight()


def _menu_windows():
    """This process's open native menus (class #32768), topmost first: [(left, top, right, bottom)]."""
    found = []
    try:
        import os
        u = ctypes.windll.user32
        pid = os.getpid()
        proto = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

        def each(hwnd, _):
            buf = ctypes.create_unicode_buffer(16)
            u.GetClassNameW(ctypes.c_void_p(hwnd), buf, 16)
            if buf.value == "#32768" and u.IsWindowVisible(ctypes.c_void_p(hwnd)):
                owner = ctypes.c_ulong()
                u.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(owner))
                if owner.value == pid:
                    rc = _RECT()
                    u.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(rc))
                    found.append((rc.l, rc.t, rc.r, rc.b))
            return True
        u.EnumWindows(proto(each), None)
    except Exception:  # noqa: BLE001 - placement falls back to the pointer
        pass
    return found


def _menu_rect():
    """The open menu under the pointer (else the topmost one) and the pointer: (l, t, r, b, x, y), or None."""
    menus = _menu_windows()
    if not menus:
        return None
    pt = _POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
    over = [m for m in menus if m[0] <= pt.x < m[2] and m[1] <= pt.y < m[3]]
    return (over or menus)[0] + (pt.x, pt.y)


def attach_menu(menu, texts=None):
    """Hover help on a menu's entries, looked up by label in texts (MENU by default). Returns the menu.
    Not on macOS: its menus run their own event loop, so a pop-up would only show after the menu has closed."""
    if osutil.IS_MAC:
        return menu
    texts = MENU if texts is None else texts
    pop = _pop(menu)

    def place(w, h):
        rect = _menu_rect()
        if rect:
            l, t, r, b, px, py = rect
            x = r + 6 if r + 6 + w < _work_area(px, py, menu)[2] else l - w - 6
            return x, py - 10, px, py
        px, py = menu.winfo_pointerxy()
        return px + 24, py + 12, px, py

    def watch():
        if pop.win is not None and isinstance(pop.key, tuple) and pop.key[0] == "menu":
            if _menu_windows():
                menu.after(250, watch)
            else:
                pop.hide()

    def show_and_watch(text):
        def place_then_watch(w, h):
            menu.after(250, watch)
            return place(w, h)
        return place_then_watch

    def select(e):
        widget = str(e.widget)              # often a clone tkinter does not know: ask Tcl directly
        try:
            idx = menu.tk.call(widget, "index", "active")
            label = menu.tk.call(widget, "entrycget", idx, "-label") if str(idx) not in ("none", "") else ""
        except tk.TclError:
            label = ""
        label = str(label)
        if label and texts.get(label):
            pop.schedule(("menu", widget, label), texts[label], show_and_watch(texts[label]))
        else:
            pop.hide()

    menu.bind("<<MenuSelect>>", select, add="+")
    menu.bind("<Unmap>", pop.hide, add="+")
    return menu
