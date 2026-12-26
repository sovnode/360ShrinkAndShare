"""360 Shrink and Share - the window (tkinter). Started by app.pyw; see README.md."""
import ctypes
import json
import os
import queue
import re
import textwrap
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import paths
import presets as presetlib
import engine
import contextmenu
import insta360
import helpdocs
import osutil
import tips

IS_MAC = osutil.IS_MAC
COLS = [("size", "Size", 75, "e"), ("video", "Video", 190, "w"), ("length", "Length", 60, "e"),
        ("parts", "Parts (click)", 110, "w"), ("preset", "Preset", 210, "w"), ("status", "Status", 260, "w"), ("result", "Result", 80, "e"),
        ("saved", "Saved", 110, "w")]
FINISHED = ("done", "failed", "skipped", "unusable")
SCAN_MIN_MB = 5                     # "Find 360 videos in this folder" ignores smaller files


def find_vlc():
    return osutil.find_vlc()


def load_settings():
    try:
        with open(paths.SETTINGS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_settings(d):
    try:
        paths.ensure_dirs()
        with open(paths.SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=2)
    except OSError:
        pass


def _on_screen(geometry):
    """True when the top-left corner of a saved 'WxH+X+Y' geometry is on a monitor that is connected now."""
    import re
    m = re.match(r"^\d+x\d+([+-]-?\d+)([+-]-?\d+)$", geometry or "")
    if not m:
        return False
    x, y = int(m.group(1).replace("+", "")), int(m.group(2).replace("+", ""))
    if IS_MAC:
        return osutil.mac_on_screen(x + 40, y + 20)

    class POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
    try:
        fn = ctypes.windll.user32.MonitorFromPoint
        fn.restype = ctypes.c_void_p
        fn.argtypes = [POINT, ctypes.c_uint]
        return bool(fn(POINT(x + 40, y + 20), 0))                                    # 0 = MONITOR_DEFAULTTONULL
    except (AttributeError, OSError):
        return False


def video_text(info):
    if info and info.get("insv"):
        fps = (" %.0f fps" % info["fps"]) if info.get("fps") else ""
        return "Insta360 clip -> 8K%s" % fps
    if not info or not info.get("width"):
        return "online-only" if info and info.get("kind") == "online-only" else ""
    codec = {"hevc": "HEVC", "h264": "H.264", "av1": "AV1"}.get(info.get("vcodec"), (info.get("vcodec") or "").upper())
    fps = (" %.0f fps" % info["fps"]) if info.get("fps") else ""
    return "%dx%d %s%s" % (info["width"], info["height"], codec, fps)


class StillsDialog(tk.Toplevel):
    """File > 360 photos (1.6): a set of 360 photos (interval shooting, or any 360 JPEGs) -> a browser album with a
    map of where they were taken, and / or a slideshow movie."""

    def __init__(self, master, out_dir=None):
        super().__init__(master)
        import stills
        self.stills = stills
        self.title("360 photos to an album or movie - %s" % paths.APP_NAME)
        self.transient(master)
        _near(self, master)
        self.resizable(False, False)
        self.photos, self.thread, self.cancel, self.result = [], None, threading.Event(), None
        self.events = queue.Queue()
        f = ttk.Frame(self, padding=12)
        f.pack(fill="both", expand=True)
        ttk.Label(f, wraplength=560, text=(
            "For photos taken one by one or with the camera's interval mode. Insta360 photos (.insp) are stitched "
            "here%s; 360 JPEGs from any camera are used as they are. They go in the order they were taken." % (
                "" if insta360.photo_supported() else " once the Mac stitcher is built (not available on this "
                "computer, so .insp photos will be left out)"))).grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(f, text="Photos:").grid(row=1, column=0, sticky="w", pady=(10, 0))
        self.count = ttk.Label(f, text="none chosen yet")
        self.count.grid(row=1, column=1, sticky="w", pady=(10, 0))
        ttk.Button(f, text="Choose photos...", command=self.pick_files).grid(row=1, column=2, padx=4, pady=(10, 0))
        ttk.Button(f, text="Choose a folder...", command=self.pick_folder).grid(row=1, column=3, pady=(10, 0))
        ttk.Label(f, text="Title:").grid(row=2, column=0, sticky="w", pady=(6, 0))
        self.name = tk.StringVar()
        ttk.Entry(f, textvariable=self.name, width=48).grid(row=2, column=1, columnspan=3, sticky="we", pady=(6, 0))
        make = ttk.LabelFrame(f, text="Make", padding=8)
        make.grid(row=3, column=0, columnspan=4, sticky="we", pady=(10, 0))
        self.album = tk.BooleanVar(value=True)
        self.movie = tk.BooleanVar(value=False)
        self.keep = tk.BooleanVar(value=False)
        self.hold = tk.StringVar(value="2")
        ttk.Checkbutton(make, text="Browser album (.html): every photo in full 360, with a street / terrain / lidar / "
                                   "satellite map of where they were taken when they have GPS, plus a .gpx file of "
                                   "the places for onX or Gaia GPS", variable=self.album).grid(
            row=0, column=0, columnspan=3, sticky="w")
        ttk.Checkbutton(make, text="Slideshow movie (.mp4, 8K 360), each photo shown for", variable=self.movie).grid(
            row=1, column=0, sticky="w", pady=(4, 0))
        ttk.Spinbox(make, from_=0.5, to=60, increment=0.5, textvariable=self.hold, width=5).grid(
            row=1, column=1, sticky="w", padx=4, pady=(4, 0))
        ttk.Label(make, text="seconds").grid(row=1, column=2, sticky="w", pady=(4, 0))
        ttk.Checkbutton(make, text="Also keep the stitched 360 photos (a folder of full-size JPEGs with their GPS)",
                        variable=self.keep).grid(row=2, column=0, columnspan=3, sticky="w", pady=(4, 0))
        ttk.Label(f, text="Save in:").grid(row=4, column=0, sticky="w", pady=(10, 0))
        self.out = tk.StringVar(value=out_dir or "")
        ttk.Entry(f, textvariable=self.out, width=48).grid(row=4, column=1, columnspan=2, sticky="we", pady=(10, 0))
        ttk.Button(f, text="Browse...", command=self.pick_out).grid(row=4, column=3, pady=(10, 0))
        ttk.Label(f, foreground="#555555", wraplength=560, text=(
            "The map pictures in the album load from the internet when it is opened (OpenStreetMap, OpenTopoMap, "
            "USGS 3DEP lidar for the United States, Esri satellite); the photos themselves are inside the file.")
                  ).grid(row=5, column=0, columnspan=4, sticky="w", pady=(8, 0))
        self.bar = ttk.Progressbar(f, maximum=1.0, length=560)
        self.bar.grid(row=6, column=0, columnspan=4, sticky="we", pady=(10, 0))
        self.status = ttk.Label(f, text="", wraplength=560)
        self.status.grid(row=7, column=0, columnspan=4, sticky="w")
        b = ttk.Frame(f)
        b.grid(row=8, column=0, columnspan=4, sticky="e", pady=(10, 0))
        self.open_btn = ttk.Button(b, text="Open the result", command=self.open_result, state="disabled")
        self.open_btn.pack(side="left", padx=4)
        self.start_btn = ttk.Button(b, text="Start", command=self.start)
        self.start_btn.pack(side="left", padx=4)
        self.close_btn = ttk.Button(b, text="Close", command=self.close)
        self.close_btn.pack(side="left")
        self.protocol("WM_DELETE_WINDOW", self.close)

    def _set(self, photos):
        self.photos = self.stills.collect(photos)
        n, insp = len(self.photos), sum(1 for p in self.photos if p.lower().endswith(".insp"))
        if not n:
            self.count.configure(text="no 360 photos (.insp, .jpg) there")
            return
        self.count.configure(text="%d photo%s%s" % (n, "" if n == 1 else "s", " (%d Insta360 .insp)" % insp if insp else ""))
        self.name.set(self.stills.default_title(self.photos))
        if not self.out.get() or not os.path.isdir(self.out.get()):
            first = self.photos[0]
            self.out.set(osutil.downloads_folder() if removable(first) else os.path.dirname(first))

    def pick_files(self):
        files = filedialog.askopenfilenames(parent=self, title="360 photos", filetypes=[
            ("360 photos", "*.insp *.jpg *.jpeg *.INSP *.JPG *.JPEG"), ("All files", "*")])
        if files:
            self._set(list(files))

    def pick_folder(self):
        d = filedialog.askdirectory(parent=self, title="Folder of 360 photos")
        if d:
            self._set([d])

    def pick_out(self):
        d = filedialog.askdirectory(parent=self, title="Save the album / movie in")
        if d:
            self.out.set(os.path.normpath(d))

    def start(self):
        if self.thread and self.thread.is_alive():
            return
        if not self.photos:
            messagebox.showinfo(paths.APP_NAME, "Choose the photos first.", parent=self)
            return
        out = self.out.get().strip()
        if not out or not os.path.isdir(out):
            messagebox.showwarning(paths.APP_NAME, "Choose a folder to save in.", parent=self)
            return
        try:
            hold = float(self.hold.get())
            if not 0.2 <= hold <= 600:
                raise ValueError
        except ValueError:
            messagebox.showwarning(paths.APP_NAME, "Seconds per photo: a number from 0.2 to 600.", parent=self)
            return
        if not (self.album.get() or self.movie.get()):
            messagebox.showinfo(paths.APP_NAME, "Tick the album, the movie or both.", parent=self)
            return
        self.cancel.clear()
        self.start_btn.configure(state="disabled")
        self.open_btn.configure(state="disabled")
        self.close_btn.configure(text="Stop")
        args = dict(out_dir=out, title=self.name.get().strip() or None, album=self.album.get(),
                    movie=self.movie.get(), hold=hold, keep_stitched=self.keep.get(), cancel=self.cancel,
                    progress=lambda f, t: self.events.put(("progress", f, t)))
        photos = list(self.photos)
        self.thread = threading.Thread(target=lambda: self.events.put(("done", self.stills.make(photos, **args))),
                                       daemon=True)
        self.thread.start()
        self.after(200, self.poll)

    def poll(self):
        try:
            while True:
                ev = self.events.get_nowait()
                if ev[0] == "progress":
                    self.bar["value"] = ev[1]
                    self.status.configure(text=ev[2])
                else:
                    self.finished(ev[1])
                    return
        except queue.Empty:
            pass
        if self.winfo_exists():
            self.after(200, self.poll)

    def finished(self, res):
        self.result = res
        self.bar["value"] = 1.0 if res["status"] == "done" else 0
        text = res["message"]
        if res.get("notes"):
            text += "\n" + "\n".join(res["notes"][:6])
        self.status.configure(text=text)
        self.start_btn.configure(state="normal")
        self.close_btn.configure(text="Close")
        if res["status"] == "done" and res["outputs"]:
            self.open_btn.configure(state="normal")

    def open_result(self):
        if self.result and self.result["outputs"]:
            first = self.result["outputs"][0]
            osutil.open_path(first) if first.lower().endswith((".html", ".mp4")) else osutil.reveal(first)

    def close(self):
        if self.thread and self.thread.is_alive():
            self.cancel.set()
            self.status.configure(text="Stopping...")
            return
        self.destroy()



# ------------------------------------------------------------------ preset editor


def removable(path):
    """True for a file on a removable drive: a camera (the X6 shows up as a drive) or a card reader."""
    return osutil.removable(path)


def _readme():
    """README.txt in an installed copy (opens in Notepad), else README.md."""
    for name in ("README.txt",):
        p = os.path.join(paths.APP_DIR, name)
        if os.path.exists(p):
            return p
    return os.path.join(paths.APP_DIR, "README.md")

def _md_blocks(text, width=100):
    """Markdown -> [(kind, text)]: h1, h2, p (a paragraph or list item, lines joined), table (columns lined up),
    code. Enough for the app's own help files."""
    out, para, lines = [], [], text.splitlines()

    def end_para():
        if para:
            out.append(("p", " ".join(x.strip() for x in para)))
            para.clear()
    i = 0
    while i < len(lines):
        ln = lines[i]
        s = ln.strip()
        if s.startswith("```"):
            end_para()
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith("```"):
                j += 1
            out.append(("code", "\n".join(lines[i + 1:j])))
            i = j + 1
            continue
        if s.startswith("|"):
            end_para()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip().replace("**", "").replace("`", "") for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) for c in cells if c):
                    rows.append(cells)
                i += 1
            n = max(len(r) for r in rows)
            rows = [r + [""] * (n - len(r)) for r in rows]
            natural = [max(len(r[c]) for r in rows) for c in range(n)]
            wid = list(natural)
            while sum(wid) + 2 * (n - 1) > width and max(wid) > 12:     # narrow the widest column until it fits
                k = wid.index(max(wid))
                wid[k] -= 1
            body = []
            for k, r in enumerate(rows):
                parts = [textwrap.wrap(r[c], wid[c]) or [""] for c in range(n)]
                for j in range(max(len(x) for x in parts)):
                    body.append("  ".join((parts[c][j] if j < len(parts[c]) else "").ljust(wid[c])
                                          for c in range(n)).rstrip())
                if k == 0:
                    body.append("  ".join("-" * w for w in wid))
            out.append(("table", "\n".join(body)))
            continue
        if s.startswith("#"):
            end_para()
            out.append(("h1" if s.startswith("# ") else "h2", s.lstrip("#").strip()))
        elif not s or s.startswith("<!--") or re.fullmatch(r"-{3,}", s):
            end_para()
        elif re.match(r"^([-*]|\d+\.)\s", s):
            end_para()
            para.append(("  \u2022 " if s[0] in "-*" else "  ") + re.sub(r"^[-*]\s", "", s))
        elif ln.startswith("    ") and not para:
            out.append(("code", ln))
        else:
            para.append(s)
        i += 1
    end_para()
    return out


def _near(w, master, dx=40, dy=40):
    """macOS opens a new window at the top left of the main display, whatever display the app is on; there it is
    placed just below and right of the window that opened it (Windows already puts it near that window)."""
    if IS_MAC:
        top = master.winfo_toplevel()
        w.geometry("+%d+%d" % (top.winfo_rootx() + dx, top.winfo_rooty() + dy))


def show_text(master, title, path, wide=False):
    """A help file in a read-only, scrollable window (no .md program needed)."""
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        messagebox.showerror(paths.APP_NAME, "%s is missing: %s" % (os.path.basename(path), e), parent=master)
        return None
    w = tk.Toplevel(master)
    w.title("%s - %s" % (paths.APP_NAME, title))
    if IS_MAC:     # its fonts are bigger: as wide as the widest table line (92 or 140 characters), at most 1500
        import tkinter.font as tkfont
        need = tkfont.Font(font=osutil.font(9, mono=True)).measure("0" * (140 if wide else 92)) + 70
        w.geometry("%dx%d" % (min(1500, max(1100 if wide else 760, need)), 780 if wide else 700))
        _near(w, master)
    else:
        w.geometry("1100x760" if wide else "760x640")
    find = ttk.Frame(w, padding=(6, 6, 6, 0))
    find.pack(fill="x")
    f = ttk.Frame(w, padding=6)
    f.pack(fill="both", expand=True)
    t = tk.Text(f, wrap="word", font=osutil.font(10), relief="flat", padx=10, pady=6)
    ys = ttk.Scrollbar(f, orient="vertical", command=t.yview)
    xs = ttk.Scrollbar(f, orient="horizontal", command=t.xview)
    t.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
    t.grid(row=0, column=0, sticky="nsew")
    ys.grid(row=0, column=1, sticky="ns")
    if wide:
        xs.grid(row=1, column=0, sticky="ew")
    f.rowconfigure(0, weight=1)
    f.columnconfigure(0, weight=1)
    t.tag_configure("h1", font=osutil.font(15, bold=True), spacing1=6, spacing3=4)
    t.tag_configure("h2", font=osutil.font(12, bold=True), spacing1=10, spacing3=3)
    t.tag_configure("b", font=osutil.font(10, bold=True))
    t.tag_configure("p", font=osutil.font(10), spacing3=4)
    t.tag_configure("code", font=osutil.font(9, mono=True), background="#f3f3f3", wrap="none")
    for kind, body in _md_blocks(text, 140 if wide else 92):
        if kind in ("h1", "h2"):
            t.insert("end", body + "\n", kind)
        elif kind in ("code", "table"):
            t.insert("end", body + "\n\n", "code")
        else:
            for k, part in enumerate(re.split(r"\*\*(.+?)\*\*", body)):
                t.insert("end", part.replace("`", ""), ("p", "b") if k % 2 else "p")
            t.insert("end", "\n", "p")
    t.configure(state="disabled")
    _find_bar(find, t)
    b = ttk.Frame(w, padding=(6, 0, 6, 6))
    b.pack(fill="x")
    ttk.Button(b, text="Show the file", command=lambda: osutil.reveal(path)).pack(side="left")
    ttk.Button(b, text="Close", command=w.destroy).pack(side="right")
    return w


def _find_bar(bar, t):
    """Search box over a help text: every match is marked, Enter / Next goes to the next one (Shift+Enter /
    Previous back), Ctrl+F (Cmd+F on a Mac) jumps to the box from anywhere in the window, Esc clears it."""
    q = tk.StringVar()
    ttk.Label(bar, text="Find:").pack(side="left")
    e = ttk.Entry(bar, textvariable=q, width=36)
    e.pack(side="left", padx=(4, 4))
    count = ttk.Label(bar, text="", foreground="#555555")
    t.tag_configure("hit", background="#fff2a8")
    t.tag_configure("cur", background="#ffb347")
    t.tag_raise("hit")
    t.tag_raise("cur")
    hits = []
    pos = [-1]

    def mark(*_):
        t.tag_remove("hit", "1.0", "end")
        t.tag_remove("cur", "1.0", "end")
        hits.clear()
        pos[0] = -1
        word = q.get().strip()
        if len(word) < 2:
            count.configure(text="")
            return
        start, n = "1.0", tk.IntVar()
        while True:
            i = t.search(word, start, stopindex="end", nocase=True, count=n)
            if not i or not n.get():
                break
            end = "%s+%dc" % (i, n.get())
            t.tag_add("hit", i, end)
            hits.append((i, end))
            start = end
        count.configure(text="%d found" % len(hits) if hits else "not found")
        if hits:
            go(1)

    def go(step):
        if not hits:
            return "break"
        pos[0] = (pos[0] + step) % len(hits)
        t.tag_remove("cur", "1.0", "end")
        a, z = hits[pos[0]]
        t.tag_add("cur", a, z)
        t.see(a)
        count.configure(text="%d of %d" % (pos[0] + 1, len(hits)))
        return "break"

    ttk.Button(bar, text="Next", width=8, command=lambda: go(1)).pack(side="left")
    ttk.Button(bar, text="Previous", width=9, command=lambda: go(-1)).pack(side="left", padx=(4, 0))
    count.pack(side="left", padx=(10, 0))
    q.trace_add("write", mark)
    e.bind("<Return>", lambda _e: go(1))
    e.bind("<Shift-Return>", lambda _e: go(-1))
    e.bind("<Escape>", lambda _e: q.set(""))
    top = bar.winfo_toplevel()
    top.bind("<%s-f>" % osutil.MOD, lambda _e: (e.focus_set(), e.select_range(0, "end")))
    top.bind("<F3>", lambda _e: go(1))
    top.bind("<Shift-F3>", lambda _e: go(-1))
    e.focus_set()
    return e


def show_evaluation(master):
    """The '?' buttons: the 2026-12-14 test of every Insta360 stitch setting, as a table."""
    w = tk.Toplevel(master)
    w.title("Insta360 stitch settings: test results")
    w.transient(master)
    _near(w, master)
    f = ttk.Frame(w, padding=10)
    f.pack(fill="both", expand=True)
    ttk.Label(f, text=insta360.EVAL_NOTE, wraplength=760).pack(anchor="w", pady=(0, 6))
    fb = ttk.Frame(f)
    fb.pack(fill="x", pady=(0, 6))
    ttk.Label(fb, text="Find:").pack(side="left")
    q = tk.StringVar()
    fe = ttk.Entry(fb, textvariable=q, width=36)
    fe.pack(side="left", padx=(4, 8))
    shown = ttk.Label(fb, text="", foreground="#555555")
    shown.pack(side="left")
    cols = (("setting", "Setting", 190), ("time", "Stitch time", 80), ("size", "12 fps file", 100),
            ("what", "What changed", 390))
    t = ttk.Treeview(f, columns=[c[0] for c in cols], show="headings", height=len(insta360.EVALUATION))
    for key, text, width in cols:
        t.heading(key, text=text, anchor="w")
        t.column(key, width=width, anchor="w", stretch=(key == "what"))
    def refill(*_):
        word = q.get().strip().lower()
        t.delete(*t.get_children())
        rows = [row for row in insta360.EVALUATION if not word or any(word in str(v).lower() for v in row)]
        for row in rows:
            t.insert("", "end", values=row)
        shown.configure(text="" if not word else "%d of %d settings" % (len(rows), len(insta360.EVALUATION)))
    q.trace_add("write", refill)
    fe.bind("<Escape>", lambda _e: q.set(""))
    w.bind("<%s-f>" % osutil.MOD, lambda _e: fe.focus_set())
    refill()
    t.pack(fill="both", expand=True)
    fe.focus_set()
    ttk.Label(f, text="Default since then: AI stitch, everything else off. Turn on denoise for a fifth smaller 12 fps "
                      "files at 2.5 times the stitch time; Color Plus for dim walks.", wraplength=760,
              foreground="#555555").pack(anchor="w", pady=(6, 0))
    ttk.Button(f, text="Close", command=w.destroy).pack(anchor="e", pady=(8, 0))
    return w


def _tclock(t):
    """Seconds -> m:ss or h:mm:ss, with tenths when there are any (so a time read back is the same time)."""
    t = round(float(t or 0), 1)
    h, rest = divmod(t, 3600)
    m, sec = divmod(rest, 60)
    secs = ("%04.1f" % sec) if abs(sec - round(sec)) > 0.01 else "%02d" % round(sec)
    return ("%d:%02d:%s" % (h, m, secs)) if h else "%d:%s" % (m, secs)


class PartsEditor(tk.Toplevel):
    """The crop parts of one video in the list: each part (a time range, the video stays 360) becomes its own
    output with the row's preset or its own. The same thing as a crop job file, for one video."""

    def __init__(self, app, iid):
        super().__init__(app.root)
        self.app, self.iid = app, iid
        row = app.rows[iid]
        self.full = (row["info"] or {}).get("duration") or 0.0
        self.title("Parts of %s" % os.path.basename(row["path"]))
        self.transient(app.root)
        _near(self, app.root)
        self.parts = [dict(p) for p in row.get("parts") or []]
        f = ttk.Frame(self, padding=10)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="Each part becomes its own file (the video stays 360). No parts = the whole video. "
                          "Video length: %s." % _tclock(self.full), wraplength=640).pack(anchor="w")
        cols = (("name", "Name", 200), ("from", "From", 70), ("to", "To", 70), ("preset", "Preset", 230),
                ("settings", "Settings", 140))
        self.tv = ttk.Treeview(f, columns=[c[0] for c in cols], show="headings", height=8, selectmode="browse")
        for k, t, w in cols:
            self.tv.heading(k, text=t, anchor="w")
            self.tv.column(k, width=w, anchor="w")
        self.tv.pack(fill="both", expand=True, pady=(6, 6))
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._load())
        form = ttk.Frame(f)
        form.pack(fill="x")
        self.v = {k: tk.StringVar() for k in ("name", "from", "to", "preset", "settings")}
        tips.attach(ttk.Label(form, text="Name"), tips.PARTS["name"]).grid(row=0, column=0, sticky="w")
        tips.attach(ttk.Entry(form, textvariable=self.v["name"], width=28), tips.PARTS["name"]).grid(row=1, column=0, sticky="we", padx=(0, 6))
        tips.attach(ttk.Label(form, text="From (m:ss)"), tips.PARTS["from"]).grid(row=0, column=1, sticky="w")
        tips.attach(ttk.Entry(form, textvariable=self.v["from"], width=9), tips.PARTS["from"]).grid(row=1, column=1, padx=(0, 6))
        tips.attach(ttk.Label(form, text="To (empty = end)"), tips.PARTS["to"]).grid(row=0, column=2, sticky="w")
        tips.attach(ttk.Entry(form, textvariable=self.v["to"], width=9), tips.PARTS["to"]).grid(row=1, column=2, padx=(0, 6))
        tips.attach(ttk.Label(form, text="Preset"), tips.PARTS["preset"]).grid(row=0, column=3, sticky="w")
        names = ["(the video's preset)"] + [p["name"] for p in app.presets]
        tips.attach(ttk.Combobox(form, textvariable=self.v["preset"], values=names, state="readonly", width=32),
                    tips.PARTS["preset"]).grid(
            row=1, column=3, padx=(0, 6))
        tips.attach(ttk.Label(form, text="Settings (key=value, ...)"), tips.PARTS["settings"]).grid(row=0, column=4, sticky="w")
        tips.attach(ttk.Entry(form, textvariable=self.v["settings"], width=20), tips.PARTS["settings"]).grid(
            row=1, column=4)
        self.v["preset"].set(names[0])
        b = ttk.Frame(f)
        b.pack(fill="x", pady=(8, 0))
        ttk.Button(b, text="Add", command=self.add).pack(side="left")
        ttk.Button(b, text="Update", command=self.update_part).pack(side="left", padx=(6, 0))
        ttk.Button(b, text="Remove", command=self.remove).pack(side="left", padx=(6, 0))
        ttk.Button(b, text="Load crop job...", command=self.load_job).pack(side="left", padx=(24, 0))
        ttk.Button(b, text="Save as crop job...", command=self.save_job).pack(side="left", padx=(6, 0))
        ttk.Button(b, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(b, text="OK", command=self.ok).pack(side="right", padx=(0, 6))
        self._fill()

    def _fill(self, select=None):
        self.tv.delete(*self.tv.get_children())
        for k, p in enumerate(self.parts):
            self.tv.insert("", "end", iid=str(k), values=(
                p["name"], _tclock(p.get("from") or 0), _tclock(p["to"]) if p.get("to") is not None
                else "end", p.get("preset") or "(the video's preset)", ", ".join(p.get("settings") or [])))
        if select is not None and 0 <= select < len(self.parts):
            self.tv.selection_set(str(select))

    def _load(self):
        sel = self.tv.selection()
        if not sel:
            return
        p = self.parts[int(sel[0])]
        self.v["name"].set(p["name"])
        self.v["from"].set(_tclock(p.get("from") or 0) if p.get("from") else "")
        self.v["to"].set(_tclock(p["to"]) if p.get("to") is not None else "")
        self.v["preset"].set(p.get("preset") or "(the video's preset)")
        self.v["settings"].set(", ".join(p.get("settings") or []))

    def _read(self):
        import jobs
        name = self.v["name"].get().strip()
        if not name:
            raise ValueError("Give the part a name (it goes into the file name).")
        a, b = jobs.parse_time(self.v["from"].get()), jobs.parse_time(self.v["to"].get())
        if b is not None and b <= (a or 0):
            raise ValueError("'To' must be after 'From'.")
        if self.full and ((a or 0) >= self.full or (b is not None and b > self.full + 0.05)):
            raise ValueError("The part must be inside the video (0:00 - %s)." % _tclock(self.full))
        preset = self.v["preset"].get()
        preset = "" if preset.startswith("(") else preset
        settings = jobs._pairs(self.v["settings"].get())
        base = self.app._preset(preset or self.app.rows[self.iid]["preset"])
        if settings and base:
            presetlib.apply_overrides(base, settings)          # raises ValueError with the allowed range
        return {"name": name, "from": a, "to": b, "preset": preset, "settings": settings}

    def add(self, replace=None):
        import jobs
        try:
            part = self._read()
        except (ValueError, jobs.JobError) as e:
            messagebox.showwarning(paths.APP_NAME, str(e), parent=self)
            return
        if replace is None:
            self.parts.append(part)
            self._fill(len(self.parts) - 1)
        else:
            self.parts[replace] = part
            self._fill(replace)

    def update_part(self):
        sel = self.tv.selection()
        if sel:
            self.add(int(sel[0]))

    def remove(self):
        sel = self.tv.selection()
        if sel:
            del self.parts[int(sel[0])]
            self._fill()

    def load_job(self):
        import jobs
        f = filedialog.askopenfilename(parent=self, title="Crop job to take the parts from",
                                       filetypes=[("Crop job (markdown)", "*.md"), ("All files", "*.*")])
        if not f:
            return
        try:
            with open(f, encoding="utf-8-sig") as fh:
                text = fh.read()
            if not re.search(r"(?mi)^\W*source\W*:", text):        # a job without a source: this video's parts
                text = "source: %s\npreset: %s\n" % (self.app.rows[self.iid]["path"],
                                                     self.app.rows[self.iid]["preset"]) + text
            job = jobs.parse(text, os.path.dirname(f))
        except (OSError, jobs.JobError) as e:
            messagebox.showerror(paths.APP_NAME, "The crop job could not be read:\n\n%s" % e, parent=self)
            return
        # every row of the job applies to this video (its source lines are ignored here)
        self.parts += [{"name": r["name"], "from": r["from"], "to": r["to"], "preset": r["preset"],
                        "settings": r["settings"]} for r in job["rows"]]
        self._fill()

    def save_job(self):
        f = filedialog.asksaveasfilename(parent=self, title="Save these parts as a crop job",
                                         defaultextension=".md", initialfile="crop job.md",
                                         filetypes=[("Markdown", "*.md")])
        if not f:
            return
        row = self.app.rows[self.iid]
        lines = ["# Crop job: %s" % os.path.basename(row["path"]), "source: %s" % row["path"],
                 "preset: %s" % row["preset"], "", "| name | from | to | preset | settings |", "|---|---|---|---|---|"]
        for p in self.parts:
            lines.append("| %s | %s | %s | %s | %s |" % (p["name"], _tclock(p.get("from") or 0),
                                                         _tclock(p["to"]) if p.get("to") is not None else "",
                                                         p.get("preset") or "", ", ".join(p.get("settings") or [])))
        with open(f, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")

    def ok(self):
        self.app.set_parts(self.iid, self.parts)
        self.destroy()


class StitchSettings(tk.Toplevel):
    """Tools > Insta360 stitch settings: how the Insta360 SDK stitches a clip before the preset runs."""
    LABELS = {"stitch_type": "Stitching", "accessory": "On the lenses", "stabilize": "Stabilisation (FlowState)",
              "direction_lock": "Direction lock", "stitch_fusion": "Stitch fusion", "denoise": "Denoise",
              "colorplus": "Color Plus", "deflicker": "Deflicker", "defringe": "Defringe",
              "ten_bit": "10-bit stitch", "bitrate_mbps": "Bitrate (Mbps)"}

    def __init__(self, master):
        super().__init__(master)
        self.title("Insta360 stitch settings - %s" % paths.APP_NAME)
        self.transient(master)
        _near(self, master)
        self.resizable(False, False)
        self.vars = {}
        f = ttk.Frame(self, padding=12)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="Used for every Insta360 clip (.insv): the SDK stitches it to 8K with these settings, then "
                          "the preset runs." + (" On a Mac (Insta360's iOS SDK): deflicker, defringe and colour grading "
                                                "are not available and are left out; template stitching is done as "
                                                "dynamic stitching; the stitch is always 10-bit." if IS_MAC else ""),
                  wraplength=560).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 8))
        cur = insta360.load_settings()
        r = 1
        for k, d in insta360.DEFAULTS.items():
            if k in insta360.GRADING:
                continue
            lab = ttk.Label(f, text=self.LABELS[k])
            lab.grid(row=r, column=0, sticky="w", padx=(0, 8), pady=2)
            if isinstance(d, bool):
                v = tk.BooleanVar(value=cur[k])
                w = ttk.Checkbutton(f, variable=v)
                w.grid(row=r, column=1, sticky="w")
            elif k in ("stitch_type", "accessory"):
                v = tk.StringVar(value=cur[k])
                vals = insta360.STITCH_TYPES if k == "stitch_type" else list(insta360.ACCESSORIES)
                w = ttk.Combobox(f, textvariable=v, values=vals, state="readonly", width=24)
                w.grid(row=r, column=1, sticky="w")
            else:
                v = tk.StringVar(value=str(cur[k]))
                w = ttk.Entry(f, textvariable=v, width=8)
                w.grid(row=r, column=1, sticky="w")
            self.vars[k] = v
            h = ttk.Label(f, text=insta360.HELP.get(k, ""), foreground="#555555", wraplength=380)
            h.grid(row=r, column=2, sticky="w", padx=(10, 0))
            for x in (lab, w, h):
                tips.attach(x, tips.STITCH[k])
            r += 1
        g = ttk.LabelFrame(f, text="Colour grading (0 = unchanged; -100 to 100, definition 0 to 100)", padding=6)
        g.grid(row=r, column=0, columnspan=3, sticky="we", pady=(8, 0))
        tips.attach(g, tips.STITCH["grading"])
        for i, k in enumerate(insta360.GRADING):
            lab = ttk.Label(g, text=k.capitalize())
            lab.grid(row=i // 4, column=(i % 4) * 2, sticky="w", padx=(0, 4))
            v = tk.StringVar(value=str(cur[k]))
            sp = ttk.Spinbox(g, from_=-100 if k != "definition" else 0, to=100, textvariable=v, width=5)
            sp.grid(row=i // 4, column=(i % 4) * 2 + 1, sticky="w", padx=(0, 12), pady=2)
            for x in (lab, sp):
                tips.attach(x, tips.GRADE.get(k, "") + "\n\n" + tips.STITCH["grading"])
            self.vars[k] = v
        b = ttk.Frame(f)
        b.grid(row=r + 1, column=0, columnspan=3, sticky="we", pady=(10, 0))
        tips.attach(ttk.Button(b, text="?", width=3, command=lambda: show_evaluation(self)),
                    tips.MENU["Insta360 stitch settings: test results"]).pack(side="left")
        ttk.Label(b, text="test results of every setting").pack(side="left", padx=(4, 0))
        tips.attach(ttk.Button(b, text="Defaults", command=self.defaults),
                    "Puts every setting back to the default (AI stitch, stabilisation on, everything else off, no "
                    "grading). Nothing is saved until you press Save.").pack(side="left", padx=(40, 0))
        ttk.Button(b, text="Save", command=self.save).pack(side="left", padx=6)
        ttk.Button(b, text="Cancel", command=self.destroy).pack(side="left")

    def defaults(self):
        for k, v in self.vars.items():
            v.set(insta360.DEFAULTS[k])

    def save(self):
        try:
            s = insta360.apply_overrides(insta360.DEFAULTS, ["%s=%s" % (k, v.get()) for k, v in self.vars.items()])
        except ValueError as e:
            messagebox.showwarning(paths.APP_NAME, str(e), parent=self)
            return
        insta360.save_settings(s)
        self.destroy()


class PresetEditor(tk.Toplevel):
    FIELD_ORDER = ["name", "description", "output", "interval", "width", "pick", "search", "skip_unchanged",
                   "timing", "hold", "codec", "crf", "encoder", "speed", "keyframe_every", "audio", "jpeg_quality",
                   "video_qp", "drop_blurry", "html", "menu"]

    def __init__(self, master, items, on_save):
        super().__init__(master)
        self.title("Presets - %s" % paths.APP_NAME)
        self.transient(master)
        if not contextmenu.SUPPORTED:                    # macOS: no right-click menu to list presets in
            self.FIELD_ORDER = [k for k in self.FIELD_ORDER if k != "menu"]
        self.items = [dict(p) for p in items]
        self.on_save = on_save
        self.cur = None
        self.vars, self.widgets = {}, {}
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        left = ttk.Frame(self, padding=(10, 10, 4, 10))
        left.grid(row=0, column=0, sticky="ns")
        self.lb = tk.Listbox(left, height=18, width=36, exportselection=False, activestyle="none")
        self.lb.pack(fill="both", expand=True)
        self.lb.bind("<<ListboxSelect>>", self._on_select)
        btns = ttk.Frame(left)
        btns.pack(fill="x", pady=(6, 0))
        for text, cmd in (("New", self.new), ("Copy", self.copy), ("Delete", self.delete),
                          ("Up", lambda: self.move(-1)), ("Down", lambda: self.move(1))):
            ttk.Button(btns, text=text, width=6, command=cmd).pack(side="left", padx=1)

        form = ttk.Frame(self, padding=(8, 10, 12, 4))
        form.grid(row=0, column=1, sticky="nsew")
        form.columnconfigure(1, weight=1)
        L = presetlib.LABELS
        spec = {
            "name": ("Name", "entry", None, "shown in the menus; letters, digits, spaces , . ( ) + & ' _ -"),
            "description": ("Description", "entry", None, ""),
            "output": ("Make", "combo", L["output"], ""),
            "interval": ("Interval", "spin", (0.5, 3600, 0.5), "seconds between panoramas (chapters: at most 5)"),
            "width": ("Width", "combo-edit", ["original", "7680", "5760", "3840", "2880", "1920"],
                      "pixels, or original; height follows the video; never enlarged"),
            "pick": ("Pick", "combo", L["pick"], ""),
            "search": ("Search", "combo", L["search"], "Auto = keyframes when there are 2+ per interval"),
            "skip_unchanged": ("Repeats", "check", "Skip a panorama that looks the same as the one before", ""),
            "timing": ("Timing", "combo", L["timing"], ""),
            "hold": ("Seconds each", "spin", (0.5, 600, 0.5), "how long each panorama is shown (1.5 s in the built-in "
                                                               "presets)"),
            "codec": ("Codec", "combo", L["codec"], ""),
            "crf": ("Quality (CRF)", "spin", (0, 63, 1), ""),
            "encoder": ("GPU", "combo", L["encoder"],
                        "the GPU is set to the same picture quality; AV1 is always made on the CPU"),
            "speed": ("Encoder speed", "combo", L["speed"], "CPU encoders only"),
            "keyframe_every": ("Keyframe every", "spin", (1, 600, 1),
                               "panoramas; 1 = every panorama (instant stepping), higher = a little smaller"),
            "audio": ("Sound", "combo", L["audio"], "only with Real time; off in the built-in presets"),
            "jpeg_quality": ("JPEG quality", "spin", (30, 100, 1), "for Photos"),
            "video_qp": ("12 fps video qp", "spin", (10, 51, 1),
                         "for 12 fps video, every frame: 32 = default; 26 = about twice the size; lower = better"),
            "drop_blurry": ("Cut blurriest %", "spin", (0, 50, 5),
                            "12 fps video: leave out this share of frames, the blurriest of each chapter interval; "
                            "the frames are cut from the file; sound and timeline stay in step"),
            "html": ("Browser page", "check", "Pack the result into one .html file with its own 360 viewer",
                     "opens in %s; no VLC needed" % ("Safari or Chrome" if IS_MAC else "Edge or Chrome")),
            "menu": ("Right-click menu", "check", "Show this preset in the File Explorer right-click menu", ""),
        }
        self.hints = {}
        for r, key in enumerate(self.FIELD_ORDER):
            label, kind, arg, hint = spec[key]
            lab = ttk.Label(form, text=label + ":")
            lab.grid(row=r, column=0, sticky="w", padx=(0, 8), pady=2)
            if kind == "entry":
                v = tk.StringVar()
                w = ttk.Entry(form, textvariable=v, width=58)
            elif kind == "combo":
                v = tk.StringVar()
                w = ttk.Combobox(form, textvariable=v, values=list(arg.values()), state="readonly", width=46)
            elif kind == "combo-edit":
                v = tk.StringVar()
                w = ttk.Combobox(form, textvariable=v, values=arg, width=14)
            elif kind == "spin":
                v = tk.StringVar()
                w = ttk.Spinbox(form, textvariable=v, from_=arg[0], to=arg[1], increment=arg[2], width=10)
            else:
                v = tk.BooleanVar()
                w = ttk.Checkbutton(form, text=arg, variable=v)
            w.grid(row=r, column=1, sticky="w", pady=2)
            # macOS: its bigger system font made the longest hints wider than a screen; wrapped there
            h = ttk.Label(form, text=hint, foreground="#666666", wraplength=460 if IS_MAC else 0)
            h.grid(row=r, column=2, sticky="w", padx=(8, 0))
            self.hints[key] = h
            self.vars[key], self.widgets[key] = v, w
            for x in (lab, w, h):
                tips.attach(x, tips.PRESET[key])
        for key in ("output", "timing", "codec"):
            self.vars[key].trace_add("write", lambda *a: self._update_states())

        bottom = ttk.Frame(self, padding=(10, 4, 12, 10))
        bottom.grid(row=1, column=0, columnspan=2, sticky="ew")
        ttk.Button(bottom, text="Restore built-in presets", command=self.restore).pack(side="left")
        ttk.Button(bottom, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(bottom, text="Save", command=self.save).pack(side="right", padx=(0, 6))
        self._fill_list(0)
        self.geometry("+%d+%d" % (master.winfo_rootx() + 40, master.winfo_rooty() + 40))
        self.grab_set()
        self.focus_force()

    # list handling
    def _fill_list(self, select):
        self.lb.delete(0, "end")
        for p in self.items:
            self.lb.insert("end", p["name"])
        if self.items:
            select = max(0, min(select, len(self.items) - 1))
            self.lb.selection_clear(0, "end")
            self.lb.selection_set(select)
            self.lb.see(select)
            self._load(select)

    def _on_select(self, _e=None):
        sel = self.lb.curselection()
        if not sel or sel[0] == self.cur:
            return
        self._store()
        self._fill_names()
        self._load(sel[0])

    def _fill_names(self):
        for i, p in enumerate(self.items):
            if self.lb.get(i) != p["name"]:
                self.lb.delete(i)
                self.lb.insert(i, p["name"])

    def _load(self, i):
        self.cur = i
        p = presetlib.normalize(self.items[i])
        for key in self.FIELD_ORDER:
            v = p[key]
            if key in presetlib.LABELS:
                self.vars[key].set(presetlib.LABELS[key][v])
            elif isinstance(self.vars[key], tk.BooleanVar):
                self.vars[key].set(bool(v))
            else:
                self.vars[key].set(presetlib.fmt_num(v) if isinstance(v, float) else str(v))
        self._update_states()

    def _store(self):
        if self.cur is None or self.cur >= len(self.items):
            return
        p = self.items[self.cur]
        for key in self.FIELD_ORDER:
            v = self.vars[key].get()
            if key in presetlib.LABELS:
                v = {lab: val for val, lab in presetlib.LABELS[key].items()}.get(v, v)
            p[key] = v

    def _update_states(self):
        rev = {k: {lab: val for val, lab in presetlib.LABELS[k].items()} for k in ("output", "timing", "codec")}
        out = rev["output"].get(self.vars["output"].get(), "video")
        timing = rev["timing"].get(self.vars["timing"].get(), "real")
        codec = rev["codec"].get(self.vars["codec"].get(), "hevc")
        video = out == "video"
        chapters = out == "chapters"
        for key in ("timing", "codec", "crf", "speed", "keyframe_every"):
            self.widgets[key].configure(state="readonly" if (video and key in ("timing", "codec", "speed")) else
                                        ("normal" if video else "disabled"))
        self.widgets["hold"].configure(state="normal" if video and timing == "hold" else "disabled")
        self.widgets["audio"].configure(state="readonly" if (video and timing == "real") or chapters else "disabled")
        self.widgets["jpeg_quality"].configure(state="normal" if out == "photos" else "disabled")
        for key in ("pick", "search", "skip_unchanged"):
            self.widgets[key].configure(state="disabled" if chapters else ("normal" if key == "skip_unchanged"
                                                                           else "readonly"))
        self.widgets["video_qp"].configure(state="normal" if chapters else "disabled")
        self.widgets["drop_blurry"].configure(state="normal" if chapters else "disabled")
        if chapters:
            self.widgets["speed"].configure(state="readonly")
        self.hints["speed"].configure(text=("12 fps video: Fast = the Apple GPU's speed mode" if IS_MAC else
                                            "12 fps video: Medium = Quick Sync medium / NVIDIA p7") if chapters
                                      else "CPU encoders only")
        self.widgets["encoder"].configure(state="readonly")
        self.hints["encoder"].configure(
            text=("HEVC; Automatic = the Apple GPU, then the CPU" if IS_MAC else
                  "HEVC; Automatic = Intel GPU, then NVIDIA, then the CPU") if chapters else
            "Photos: the GPU reads the video" if not video else
            "AV1 is always made on the CPU" if codec == "av1" else
            "the GPU is set to the same picture quality as the CPU")
        self.hints["crf"].configure(text=presetlib.CRF_HINT.get(codec, "") + "; lower = better and bigger")

    # buttons
    def new(self):
        self._store()
        p = presetlib.normalize({"name": self._unique("New preset")})
        self.items.append(p)
        self._fill_list(len(self.items) - 1)

    def copy(self):
        self._store()
        if self.cur is None:
            return
        p = dict(self.items[self.cur])
        p["name"] = self._unique(str(p["name"]) + " copy")
        self.items.insert(self.cur + 1, p)
        self._fill_list(self.cur + 1)

    def delete(self):
        if self.cur is None or len(self.items) <= 1:
            messagebox.showinfo("Presets", "Keep at least one preset.", parent=self)
            return
        if not messagebox.askyesno("Delete preset", "Delete the preset '%s'?" % self.items[self.cur]["name"],
                                   parent=self):
            return
        del self.items[self.cur]
        i = self.cur
        self.cur = None
        self._fill_list(i)

    def move(self, d):
        self._store()
        i = self.cur
        if i is None or not (0 <= i + d < len(self.items)):
            return
        self.items[i], self.items[i + d] = self.items[i + d], self.items[i]
        self.cur = None
        self._fill_list(i + d)

    def restore(self):
        self._store()
        have = {str(p["name"]).lower() for p in self.items}
        added = [dict(p) for p in presetlib.DEFAULTS if p["name"].lower() not in have]
        self.items += added
        self._fill_list(self.cur or 0)
        messagebox.showinfo("Presets", "Added %d built-in preset(s) that were missing." % len(added), parent=self)

    def _unique(self, base):
        names = {str(p["name"]).lower() for p in self.items}
        name, k = base, 2
        while name.lower() in names:
            name = "%s %d" % (base, k)
            k += 1
        return name

    def save(self):
        self._store()
        try:
            saved = presetlib.save(self.items)
        except ValueError as e:
            messagebox.showerror("Presets", str(e), parent=self)
            return
        self.on_save(saved)
        self.destroy()


# ------------------------------------------------------------------ main window

class MainWindow:
    def __init__(self, root, geometry=None):
        self.root = root
        # Windows sizes are pixels at 96 dpi, scaled up on bigger screen settings; Tk on macOS counts 72 dpi points
        # and draws Retina by itself, so the same numbers are used as they are there
        self.scale = 1.0 if IS_MAC else root.winfo_fpixels("1i") / 96.0
        root.title("%s %s" % (paths.APP_NAME, paths.VERSION))
        try:
            if IS_MAC:                                   # the Dock icon, from the same .ico
                from PIL import Image, ImageTk
                with Image.open(paths.ICON) as ico:
                    ico.size = max(ico.info.get("sizes") or [ico.size])
                    self._icon = ImageTk.PhotoImage(ico.convert("RGBA"))
                root.iconphoto(True, self._icon)
            else:
                root.iconbitmap(default=paths.ICON)
        except (tk.TclError, OSError, ImportError, ValueError):
            pass
        self.settings = load_settings()
        self.explicit_geometry = bool(geometry)          # a placement given on the command line is not saved
        saved = self.settings.get("geometry")
        if not geometry and saved and _on_screen(saved):
            geometry = saved
        # macOS: wider, since its 13 pt system font needs more room than Windows' 9 pt one for the same columns
        root.geometry(geometry or ("1440x720" if IS_MAC else "%dx%d" % (int(1220 * self.scale), int(660 * self.scale))))
        if not self.explicit_geometry and self.settings.get("zoomed"):
            try:
                root.state("zoomed")
            except tk.TclError:
                pass
        root.minsize(int(820 * self.scale), int(420 * self.scale))
        style = ttk.Style(root)
        try:
            style.theme_use("vista")
        except tk.TclError:
            pass
        style.configure("Treeview", rowheight=int(22 * self.scale))
        self.presets = presetlib.load()
        self.events = queue.Queue()
        self.rows, self.order = {}, []
        self.lock = threading.Lock()
        self.cancel = threading.Event()
        self.worker = None
        self.autostart_pending = False
        self.closing = False
        self.probe_q = queue.Queue()
        threading.Thread(target=self._probe_loop, daemon=True).start()
        self.vlc = find_vlc()
        self._build()
        engine.cleanup_work()
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.after(150, self._poll_jobs)
        root.after(100, self._poll_events)

    # ---------------------------------------------------------- layout
    def _build(self):
        r = self.root
        bar = tk.Menu(r)
        m = tk.Menu(bar, tearoff=False)
        m.add_command(label="Add videos...", command=self.add_files, accelerator=osutil.accel("O"))
        m.add_command(label="Add folder (find 360 videos)...", command=self.add_folder)
        m.add_command(label="Open a crop job (.md)...", command=self.open_crop_job)
        m.add_separator()
        m.add_command(label="Browser page from a 360 video or slideshow (.mp4)...", command=self.page_from_video)
        m.add_command(label="360 photos (stills, interval) to an album or movie...", command=self.stills_dialog)
        m.add_command(label="Browser album from a folder of 360 photos...", command=self.page_from_folder)
        m.add_separator()
        m.add_command(label="Remove selected from list", command=self.remove_selected)
        m.add_command(label="Clear finished", command=self.clear_finished)
        if not IS_MAC:                                  # on a Mac: Quit in the app menu (Cmd+Q), see run()
            m.add_separator()
            m.add_command(label="Exit", command=self.on_close)
        bar.add_cascade(label="File", menu=tips.attach_menu(m))
        m = tk.Menu(bar, tearoff=False)
        m.add_command(label="Edit presets...", command=self.edit_presets)
        bar.add_cascade(label="Presets", menu=tips.attach_menu(m))
        m = tk.Menu(bar, tearoff=False)
        self.menu_var = tk.BooleanVar(value=contextmenu.is_installed())
        if contextmenu.SUPPORTED:
            m.add_checkbutton(label="Right-click menu in File Explorer", variable=self.menu_var,
                              command=self.toggle_menu)
            m.add_separator()
        m.add_command(label="Check the GPU...", command=self.check_gpu)
        self.keep_stitch_var = tk.BooleanVar(value=bool(self.settings.get("keep_stitch", False)))
        if insta360.available():
            m.add_command(label="Insta360 stitch settings...", command=lambda: StitchSettings(self.root))
            m.add_checkbutton(label="Insta360 clips: also keep the 8K stitch", variable=self.keep_stitch_var)
        m.add_separator()
        m.add_command(label="Open the conversion log folder", command=lambda: osutil.open_path(paths.LOG_DIR))
        m.add_command(label="Open the data folder (presets)", command=lambda: osutil.open_path(paths.DATA_DIR))
        bar.add_cascade(label="Tools", menu=tips.attach_menu(m))
        m = tk.Menu(bar, tearoff=False)
        m.add_command(label="Quick help", command=lambda: show_text(self.root, "Quick help", helpdocs.QUICK),
                      accelerator="F1")
        m.add_command(label="Full reference (for AI assistants)...",
                      command=lambda: show_text(self.root, "Full reference", helpdocs.REFERENCE, wide=True))
        m.add_command(label="Download the AI-assistant skill...", command=self.download_skill)
        m.add_command(label="New crop job file...", command=self.new_crop_job)
        if insta360.available():
            m.add_command(label="Insta360 stitch settings: test results", command=lambda: show_evaluation(self.root))
        m.add_separator()
        m.add_command(label="Read me", command=lambda: show_text(self.root, "Read me", _readme(), wide=True))
        bar.add_cascade(label="Help", menu=tips.attach_menu(m))
        r.config(menu=bar)
        r.bind("<%s-o>" % osutil.MOD, lambda e: self.add_files())
        r.bind("<F1>", lambda e: show_text(self.root, "Quick help", helpdocs.QUICK))

        top = ttk.Frame(r, padding=(8, 8, 8, 2))
        top.pack(fill="x")
        ttk.Button(top, text="Add videos...", command=self.add_files).pack(side="left")
        ttk.Button(top, text="Add folder...", command=self.add_folder).pack(side="left", padx=(6, 0))
        ttk.Label(top, text="Preset:").pack(side="left", padx=(18, 4))
        names = [p["name"] for p in self.presets]
        cur = self.settings.get("preset")
        self.preset_var = tk.StringVar(value=cur if cur in names else names[0])
        self.preset_box = ttk.Combobox(top, textvariable=self.preset_var, state="readonly", width=36, values=names)
        self.preset_box.pack(side="left")
        self.preset_box.bind("<<ComboboxSelected>>", lambda e: self._show_preset())
        ttk.Button(top, text="Use for selected", command=self.apply_preset_to_selected).pack(side="left", padx=(6, 0))
        ttk.Button(top, text="Edit presets...", command=self.edit_presets).pack(side="left", padx=(6, 0))
        self.preset_info = ttk.Label(r, padding=(10, 2, 8, 4), foreground="#555555")
        self.preset_info.pack(fill="x")

        out = ttk.Frame(r, padding=(8, 0, 8, 6))
        out.pack(fill="x")
        self.out_mode = tk.StringVar(value=self.settings.get("out_mode", "next"))
        ttk.Radiobutton(out, text="Save next to each original", value="next", variable=self.out_mode).pack(side="left")
        ttk.Radiobutton(out, text="Save in folder:", value="folder", variable=self.out_mode).pack(side="left",
                                                                                               padx=(16, 4))
        self.out_dir = tk.StringVar(value=self.settings.get("out_dir", ""))
        ttk.Entry(out, textvariable=self.out_dir).pack(side="left", fill="x", expand=True)
        ttk.Button(out, text="Browse...", command=self.browse_out).pack(side="left", padx=(6, 0))

        mid = ttk.Frame(r, padding=(8, 0, 8, 0))
        mid.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(mid, columns=[c[0] for c in COLS], selectmode="extended")
        self.tree.heading("#0", text="Video", anchor="w")
        self.tree.column("#0", width=int(300 * self.scale), anchor="w")
        for key, text, width, anchor in COLS:
            self.tree.heading(key, text=text, anchor=anchor)
            self.tree.column(key, width=int(width * self.scale), anchor=anchor, stretch=(key == "status"))
        ysb = ttk.Scrollbar(mid, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=ysb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        ysb.pack(side="left", fill="y")
        self.tree.tag_configure("done", foreground="#1a7f37")
        self.tree.tag_configure("bad", foreground="#b42318")
        self.tree.tag_configure("muted", foreground="#888888")
        self.tree.bind("<Double-1>", self.on_double)
        self.tree.bind("<ButtonRelease-1>", self.on_click)
        for ev in osutil.RIGHT_CLICK:
            self.tree.bind(ev, self.on_right_click)
        self.tree.bind("<Delete>", lambda e: self.remove_selected())
        if IS_MAC:                                      # a Mac's delete key is Tk's BackSpace
            self.tree.bind("<BackSpace>", lambda e: self.remove_selected())
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._show_selected())

        bottom = ttk.Frame(r, padding=8)
        bottom.pack(fill="x")
        self.progress = ttk.Progressbar(bottom, maximum=1000, length=int(240 * self.scale))
        self.progress.pack(side="left")
        self.status = ttk.Label(bottom, text="Add 360 videos, pick a preset, then Start." if IS_MAC else
                                "Add 360 videos (or right-click them in File Explorer), pick a preset, then Start.")
        self.status.pack(side="left", padx=10, fill="x", expand=True)
        self.stop_btn = ttk.Button(bottom, text="Stop", command=self.stop, state="disabled")
        self.stop_btn.pack(side="right")
        self.start_btn = ttk.Button(bottom, text="Start", command=self.start)
        self.start_btn.pack(side="right", padx=(0, 6))
        self.total_lbl = ttk.Label(bottom, text="")
        self.total_lbl.pack(side="right", padx=12)
        self._show_preset()

    def _preset(self, name):
        try:
            return presetlib.find(name, self.presets)
        except KeyError:
            return None

    def _row_preset(self, row):
        """The row's preset, with the browser page switched on when the row asks for it."""
        p = self._preset(row["preset"])
        return dict(p, html=True) if p and row.get("html") else p

    def _show_preset(self):
        p = self._preset(self.preset_var.get())
        self.preset_info.configure(text=(presetlib.summary(p) + (". " + p["description"] if p["description"] else ""))
                                   if p else "")

    # ---------------------------------------------------------- rows
    def _add_row(self, path, preset_name=None, autostart=False, info=None):
        path = os.path.abspath(insta360.first_lens(path))   # either file of an Insta360 _00_ / _10_ pair
        for iid in self.order:
            row = self.rows[iid]
            if os.path.normcase(row["path"]) == os.path.normcase(path) and row["state"] in ("checking", "waiting",
                                                                                              "running", "stopped"):
                if preset_name and row["state"] != "running":
                    row["preset"] = preset_name
                row["autostart"] = row["autostart"] or autostart
                self._refresh(iid)
                if autostart and row["state"] == "waiting":
                    self._schedule_autostart()
                return iid
        iid = self.tree.insert("", "end", text=os.path.basename(path))
        self.rows[iid] = {"iid": iid, "path": path, "preset": preset_name or self.preset_var.get(), "state": "checking",
                          "info": None, "result": None, "autostart": autostart, "message": "", "queued": False,
                          "allow_download": False, "progress": None, "out_dir": None,
                          "html": False,                # browser pages: the preset's own setting (1.4)
                          "parts": []}                  # crop parts (1.4): [] = the whole video
        self.order.append(iid)
        if info is None:
            self.probe_q.put(iid)
        else:
            self._apply_probe(iid, info)
        self._refresh(iid)
        return iid

    def _apply_probe(self, iid, info):
        row = self.rows[iid]
        row["info"] = info
        if info["kind"] in ("360", "online-only"):
            row["state"] = "waiting"
            p = self._row_preset(row)
            if p and info["kind"] == "360" and self.out_mode.get() == "next" and not row.get("parts"):
                out = engine.output_path(row["path"], p, info["width"], info["height"])
                if os.path.exists(out):
                    row["state"], row["message"] = "skipped", "already converted with this preset"
        else:
            row["state"], row["message"] = "unusable", info["reason"]

    def _refresh(self, iid):
        row = self.rows.get(iid)
        if not row or not self.tree.exists(iid):
            return
        info = row["info"] or {}
        res = row["result"] or {}
        st = row["state"]
        if st == "checking":
            status = "Checking..."
        elif st == "waiting":
            status = "Waiting" + (" (queued)" if row["queued"] else "")
            if info.get("kind") == "online-only":
                status += " - online-only, converting downloads it"
        elif st == "running":
            status = "Converting %s" % (row["progress"] or "")
        elif st == "done":
            status = "Done" + ((" - " + res["made_on"]) if res.get("made_on") else "") + (
                " - original in " + osutil.TRASH if row.get("recycled") else "")
        elif st == "stopped":
            status = "Stopped"
        elif st == "unusable":
            status = "Not converted: " + row["message"]
        else:
            status = "%s: %s" % (st.capitalize(), row["message"])
        result = saved = ""
        if st == "done":
            result = engine.human(res.get("output_size"))
            src = res.get("source_size") or 0
            saved = "%s, %s" % (engine.ratio_text(res.get("output_size"), src),
                                engine.human(max(0, src - (res.get("output_size") or 0))))
        elif st == "waiting" and info.get("kind") == "360":
            est = self._estimate(row)
            result = ("~" + engine.human(est)) if est else ""
        tags = ("done",) if st == "done" else ("bad",) if st == "failed" else ("muted",) if st in ("unusable",
                                                                                                    "skipped") else ()
        parts = row.get("parts") or []
        parts_text = ("\u2702 %d part%s" % (len(parts), "" if len(parts) == 1 else "s")) if parts else \
            "\u2702 whole video"
        self.tree.item(iid, values=(engine.human(info.get("size")) if info.get("size") else "", video_text(info),
                                    engine._mmss(info["duration"]) if info.get("duration") else "", parts_text,
                                    row["preset"], status, result, saved), tags=tags)

    def _estimate(self, row):
        """Estimated output size: the whole video, or the sum of its crop parts."""
        info = row["info"] or {}
        if not row.get("parts"):
            p = self._row_preset(row)
            return engine.estimate_output(info, p) if p else None
        total, full = 0, info.get("duration") or 0
        for part in row["parts"]:
            p = self._preset(part.get("preset") or row["preset"])
            if not p:
                continue
            try:
                p = presetlib.apply_overrides(p, part.get("settings") or [])
            except ValueError:
                continue
            a, b = part.get("from") or 0.0, part["to"] if part.get("to") is not None else full
            total += engine.estimate_output(dict(info, duration=max(0.0, b - a)), p) or 0
        return total or None

    def _selected(self):
        return [i for i in self.tree.selection() if i in self.rows]

    def _show_selected(self):
        sel = self._selected()
        if len(sel) == 1:
            row = self.rows[sel[0]]
            res = row["result"] or {}
            text = row["path"]
            if res.get("output") and row["state"] == "done":
                text = "Output: " + res["output"]
            elif row["message"]:
                text = row["message"]
            self.status.configure(text=text)

    # ---------------------------------------------------------- adding
    def download_skill(self):
        try:
            folder, zipf = helpdocs.export_skill()
        except OSError as e:
            messagebox.showerror(paths.APP_NAME, "The skill could not be saved: %s" % e, parent=self.root)
            return
        messagebox.showinfo(paths.APP_NAME,
                            "The AI-assistant skill is in your Downloads folder:\n\n%s\n%s\n\n"
                            "HOW TO INSTALL.txt inside says where it goes for Claude, Antigravity, Codex and "
                            "others. With it, an assistant can run this app for you." % (folder, zipf),
                            parent=self.root)
        osutil.reveal(zipf)

    def new_crop_job(self):
        f = filedialog.asksaveasfilename(parent=self.root, title="New crop job (a markdown file to fill in)",
                                         defaultextension=".md", initialfile="crop job.md",
                                         filetypes=[("Markdown", "*.md")])
        if not f:
            return
        import jobs
        with open(f, "w", encoding="utf-8") as fh:
            fh.write(jobs.TEMPLATE)
        messagebox.showinfo(paths.APP_NAME, "Saved %s.\n\nFill in the source, the out folder and one table row per "
                            "part, then run it with:\n\nshrink360.py job \"%s\"\n\n(or ask an AI assistant to do "
                            "both; Help > Full reference describes the format)." % (f, os.path.basename(f)),
                            parent=self.root)

    def add_files(self):
        files = filedialog.askopenfilenames(parent=self.root, title="Add 360 videos or Insta360 clips",
                                            filetypes=[("360 videos and Insta360 clips", "*.mp4 *.mov *.m4v *.insv"),
                                                       ("All files", "*.*")])
        for f in files:
            self._add_row(f)

    def add_folder(self):
        d = filedialog.askdirectory(parent=self.root, title="Find 360 videos in this folder (and its subfolders)")
        if d:
            self._scan_folder(d)

    def _scan_folder(self, folder):
        self.status.configure(text="Looking for 360 videos in %s ..." % folder)

        def work():
            try:
                found = engine.scan([folder], min_mb=SCAN_MIN_MB,
                                    progress=lambda n, p: self.events.put(("scan-progress", folder, n, p)))
                self.events.put(("scan-done", folder, found, None))
            except Exception as e:  # noqa: BLE001
                self.events.put(("scan-done", folder, [], str(e)))
        threading.Thread(target=work, daemon=True).start()

    def _probe_loop(self):
        while True:
            iid = self.probe_q.get()
            row = self.rows.get(iid)
            if not row:
                continue
            try:
                info = engine.probe(row["path"])
            except Exception as e:  # noqa: BLE001
                info = {"path": row["path"], "kind": "unreadable", "reason": str(e), "size": None}
            self.events.put(("probed", iid, info))

    # ---------------------------------------------------------- jobs from the right-click menu
    def _poll_jobs(self):
        try:
            names = sorted(f for f in os.listdir(paths.QUEUE_DIR) if f.endswith(".json"))
        except OSError:
            names = []
        for n in names:
            full = os.path.join(paths.QUEUE_DIR, n)
            try:
                with open(full, encoding="utf-8") as f:
                    job = json.load(f)
            except (OSError, ValueError):
                job = None
            try:
                os.remove(full)
            except OSError:
                pass
            if job:
                self._handle_job(job)
        if not self.closing:
            self.root.after(400, self._poll_jobs)

    def _handle_job(self, job):
        if job.get("raise", True):
            self._raise_window()
        preset = job.get("preset")
        if preset:
            p = self._preset(preset)
            if p is None:
                messagebox.showwarning(paths.APP_NAME, "There is no preset called '%s' any more; the file was "
                                                       "listed with '%s' and not started." % (preset,
                                                                                             self.preset_var.get()))
                job["start"] = False
            preset = p["name"] if p else None
        if job.get("out"):                        # the Field Capture Dashboard says where the results go
            self.out_mode.set("folder")
            self.out_dir.set(job["out"])
        if job.get("action") == "add":
            for f in job.get("files", []):
                self._add_row(f, preset, autostart=bool(job.get("start")))
        elif job.get("action") == "scan":
            for folder in job.get("files", []):
                self._scan_folder(folder)

    def _raise_window(self):
        r = self.root
        if IS_MAC:
            osutil.mac_activate()
        r.deiconify()
        r.lift()
        r.attributes("-topmost", True)
        r.after(300, lambda: r.attributes("-topmost", False))
        r.focus_force()

    def _schedule_autostart(self):
        if not self.autostart_pending:
            self.autostart_pending = True
            self.root.after(700, self._autostart)

    def _autostart(self):
        self.autostart_pending = False
        if any(self.rows[i]["autostart"] and self.rows[i]["state"] == "checking" for i in self.order):
            self._schedule_autostart()                   # wait until the rest of the batch is checked
            return
        rows = [i for i in self.order if self.rows[i]["autostart"] and self.rows[i]["state"] == "waiting"
                and not self.rows[i]["queued"]]
        for i in self.order:
            self.rows[i]["autostart"] = False
        if rows:
            self.start(rows)

    # ---------------------------------------------------------- converting
    def start(self, rows=None):
        if rows is None:
            rows = [i for i in self.order if self.rows[i]["state"] in ("waiting", "stopped") and not self.rows[i]["queued"]]
        if not rows:
            self.status.configure(text="Nothing waiting to convert.")
            return
        out_dir = None
        if self.out_mode.get() == "folder":
            out_dir = self.out_dir.get().strip()
            if not out_dir or not os.path.isdir(out_dir):
                messagebox.showwarning(paths.APP_NAME, "Choose an existing folder to save in, or pick "
                                                       "'Save next to each original'.")
                return
        online = [i for i in rows if (self.rows[i]["info"] or {}).get("kind") == "online-only"
                  and not self.rows[i]["allow_download"]]
        if online:
            total = sum((self.rows[i]["info"] or {}).get("size") or 0 for i in online)
            if messagebox.askyesno(paths.APP_NAME, (
                    "%d of these videos are in iCloud Drive or OneDrive but not on this Mac (%s in all).\n\n"
                    "Converting them downloads them first, and they then stay on this Mac until macOS frees the "
                    "space.\n\nDownload and convert them?" if IS_MAC else
                    "%d of these videos are OneDrive online-only files (%s in all).\n\n"
                    "Converting them downloads them to this PC first, and they then stay on this PC "
                    "until OneDrive frees the space.\n\nDownload and convert them?")
                    % (len(online), engine.human(total))):
                for i in online:
                    self.rows[i]["allow_download"] = True
            else:
                for i in online:
                    self.rows[i]["state"], self.rows[i]["message"] = "skipped", "online-only, not downloaded"
                    self._refresh(i)
                rows = [i for i in rows if i not in online]
        clips = [i for i in rows if (self.rows[i]["info"] or {}).get("insv")]
        if clips and not self._clips_ok(clips, out_dir):
            return
        with self.lock:
            for i in rows:
                row = self.rows[i]
                if row["state"] == "stopped":
                    row["state"] = "waiting"
                row["queued"], row["out_dir"] = True, out_dir
                row["keep_stitch"] = bool(self.keep_stitch_var.get())
        for i in rows:
            self._refresh(i)
        if self.worker is None or not self.worker.is_alive():
            self.cancel.clear()
            self.worker = threading.Thread(target=self._work, daemon=True)
            self.worker.start()
        self.stop_btn.configure(state="normal")

    def _clips_ok(self, clips, out_dir):
        """Insta360 clips: not saved onto the camera, enough graphics memory, and the MacBook for long jobs."""
        if out_dir is None and any(removable(self.rows[i]["path"]) for i in clips):
            messagebox.showwarning(paths.APP_NAME, "Some Insta360 clips are on the camera or a card. Pick 'Save in "
                                                   "folder' and a folder on this %s, so nothing is written to the "
                                                   "camera." % ("Mac" if IS_MAC else "PC"))
            return False
        secs = sum((self.rows[i]["info"] or {}).get("duration") or 0 for i in clips)
        stitch = insta360.stitch_seconds(secs)
        text = ("%d Insta360 clip(s), %s of video. The 8K stitch alone takes about %s on this %s, then the preset."
                % (len(clips), engine._mmss(secs), engine._mmss(stitch), "Mac" if IS_MAC else "PC"))
        ignored = insta360.mac_ignored(insta360.load_settings())
        if ignored:
            text += ("\n\nNot available in the Mac stitcher, so left out: %s." % ", ".join(ignored))
        warn = insta360.gpu_warning()
        if warn:
            text += "\n\n" + warn
        if stitch > insta360.LONG_MINUTES * 60 and not IS_MAC:
            text += ("\n\nThat is a long job here. The MacBook is much faster: export there in Insta360 Studio and "
                     "bring the exports back for this app.\n\nRun it on this PC anyway?")
            return messagebox.askyesno("Long job: use the MacBook?", text, icon="warning", default="no")
        if warn or ignored:
            return messagebox.askokcancel(paths.APP_NAME, text + "\n\nStart anyway?", icon="warning")
        return True

    def _work(self):
        while not self.cancel.is_set():
            with self.lock:
                iid = next((i for i in self.order if self.rows[i]["state"] == "waiting" and self.rows[i]["queued"]),
                           None)
                if iid is None:
                    break
                row = self.rows[iid]
                row["state"] = "running"
            self.events.put(("begin", iid))
            p = self._row_preset(row)
            try:
                if p is None:
                    res = {"status": "failed", "message": "the preset '%s' no longer exists" % row["preset"]}
                elif row.get("parts"):
                    res = self._run_parts(iid, row)
                else:
                    res = engine.convert(row["path"], p, out_dir=row["out_dir"], cancel=self.cancel,
                                         progress=lambda f, t, iid=iid: self.events.put(("progress", iid, f, t)),
                                         allow_download=row["allow_download"], info=row["info"],
                                         keep_stitch=row.get("keep_stitch", False))
            except Exception as e:  # noqa: BLE001 - a stitch that failed, say. An error that got past here would end
                # this thread: the row would say "Converting" for good, and the rest of the list would never start
                res = {"status": "failed", "message": "%s: %s" % (type(e).__name__, e)}
            self.events.put(("result", iid, res))
        self.events.put(("idle",))

    def _run_parts(self, iid, row):
        """A video with crop parts: each part becomes its own output (an Insta360 clip is stitched once)."""
        import jobs
        job = {"title": os.path.basename(row["path"]), "out": row["out_dir"], "stitch": [],
               "keep_stitch": row.get("keep_stitch", False),
               "rows": [{"line": k + 1, "name": part["name"], "source": row["path"], "from": part.get("from"),
                         "to": part.get("to"), "preset": part.get("preset") or row["preset"],
                         "settings": list(part.get("settings") or [])} for k, part in enumerate(row["parts"])]}
        n = len(job["rows"])
        state = {"k": 0}

        def log(text):
            if text.startswith("["):
                state["k"] += 1

        def prog(f, t):
            self.events.put(("progress", iid, f, "part %d of %d: %s" % (max(1, state["k"]), n, t)))
        try:
            results = jobs.run(job, progress=prog, cancel=self.cancel, log=log,
                               allow_download=row["allow_download"])
        except jobs.JobError as e:
            return {"status": "failed", "message": str(e)}
        except insta360.Cancelled:
            return {"status": "cancelled", "message": "stopped by the user"}
        done = [r for r in results if r["status"] == "done"]
        if any(r["status"] == "cancelled" for r in results):
            st = "cancelled"
        else:
            st = "done" if len(done) == n else "failed"
        unknown = str(insta360.UnknownCamera())
        if {r["message"] for r in results} == {unknown}:         # the same for every part: said once
            return {"status": "failed", "message": unknown, "parts": results}
        bad = ["%s: %s" % (r["job_row"]["name"], r["message"]) for r in results if r["status"] != "done"]
        return {"status": st, "parts": results, "output": done[0]["output"] if done else None,
                "output_size": sum(r.get("output_size") or 0 for r in done),
                "source_size": (row["info"] or {}).get("size"),
                "made_on": "%d of %d parts" % (len(done), n),
                "message": ("%d parts made" % len(done)) + ("; " + "; ".join(bad) if bad else "")}

    def stop(self):
        if self.worker and self.worker.is_alive():
            self.cancel.set()
            self.status.configure(text="Stopping after the current step...")
            with self.lock:
                for i in self.order:
                    if self.rows[i]["state"] == "waiting":
                        self.rows[i]["queued"] = False
            for i in self.order:
                self._refresh(i)

    def _poll_events(self):
        try:
            while True:
                ev = self.events.get_nowait()
                kind = ev[0]
                if kind == "probed":
                    iid, info = ev[1], ev[2]
                    if iid in self.rows:
                        self._apply_probe(iid, info)
                        self._refresh(iid)
                        if self.rows[iid]["autostart"]:
                            self._schedule_autostart()
                elif kind == "pages":
                    self._pages_done(ev[1], ev[2])
                elif kind == "begin":
                    row = self.rows[ev[1]]
                    row["progress"] = ""
                    self._refresh(ev[1])
                    n = sum(1 for i in self.order if self.rows[i]["queued"] or self.rows[i]["state"] == "running")
                    self.status.configure(text="Converting %s (%d to go)" % (os.path.basename(row["path"]), n))
                elif kind == "progress":
                    iid, frac, text = ev[1], ev[2], ev[3]
                    row = self.rows.get(iid)
                    if row:
                        row["progress"] = "%d%% - %s" % (100 * frac, text)
                        self._refresh(iid)
                        self.progress.configure(value=int(1000 * frac))
                        self.status.configure(text="%s: %s" % (os.path.basename(row["path"]), text))
                elif kind == "result":
                    iid, res = ev[1], ev[2]
                    row = self.rows.get(iid)
                    if row:
                        st = res.get("status")
                        row["result"] = res
                        row["queued"] = False
                        row["state"] = {"done": "done", "skipped": "skipped", "cancelled": "stopped"}.get(st, "failed")
                        row["message"] = res.get("message", "")
                        if st == "done":
                            row["info"] = row["info"] if (row["info"] or {}).get("kind") == "360" else row["info"]
                        self._refresh(iid)
                        self._update_total()
                    self.progress.configure(value=0)
                elif kind == "idle":
                    self.stop_btn.configure(state="disabled")
                    done = sum(1 for i in self.order if self.rows[i]["state"] == "done")
                    self.status.configure(text="Finished. %d converted in this list." % done)
                    if any(self.rows[i]["queued"] and self.rows[i]["state"] == "waiting" for i in self.order):
                        self.start([])                     # rows queued while the worker was finishing
                elif kind == "scan-progress":
                    self.status.configure(text="Looking in %s ... %d videos checked: %s"
                                          % (ev[1], ev[2] + 1, os.path.basename(ev[3])))
                elif kind == "scan-done":
                    self._scan_done(ev[1], ev[2], ev[3])
                elif kind == "gpu-report":
                    self._gpu_done(ev[1])
        except queue.Empty:
            pass
        if not self.closing:
            self.root.after(100, self._poll_events)

    def _scan_done(self, folder, found, error):
        if error:
            self.status.configure(text="Could not search %s: %s" % (folder, error))
            return
        add = [f for f in found if f["kind"] in ("360", "online-only")]
        for info in add:
            self._add_row(info["path"], info=info)
        n360 = [f for f in found if f["kind"] == "360"]
        online = [f for f in found if f["kind"] == "online-only"]
        other = len(found) - len(add)
        self.status.configure(text="%s: %d 360 videos (%s)%s%s." % (
            folder, len(n360), engine.human(sum(f["size"] or 0 for f in n360)),
            ", %d online-only videos listed unchecked" % len(online) if online else "",
            ", %d other videos left out" % other if other else ""))

    def _update_total(self):
        saved = sum(max(0, (self.rows[i]["result"].get("source_size") or 0) - (self.rows[i]["result"].get("output_size") or 0))
                    for i in self.order if self.rows[i]["state"] == "done" and self.rows[i]["result"])
        self.total_lbl.configure(text="Saved so far: %s" % engine.human(saved) if saved else "")

    # ---------------------------------------------------------- list actions
    def apply_preset_to_selected(self, name=None):
        name = name or self.preset_var.get()
        for iid in self._selected():
            row = self.rows[iid]
            if row["state"] in ("checking", "waiting", "stopped", "skipped") and not row["queued"]:
                row["preset"] = name
                if row["state"] == "skipped" and (row["info"] or {}).get("kind") in ("360", "online-only"):
                    self._apply_probe(iid, row["info"])
                self._refresh(iid)

    def remove_selected(self):
        for iid in self._selected():
            if self.rows[iid]["state"] == "running" or self.rows[iid]["queued"]:
                continue
            self.tree.delete(iid)
            self.order.remove(iid)
            del self.rows[iid]

    def clear_finished(self):
        for iid in list(self.order):
            if self.rows[iid]["state"] in FINISHED:
                self.tree.delete(iid)
                self.order.remove(iid)
                del self.rows[iid]

    # ---------------------------------------------------------- browser pages from what is already on disk
    def page_from_video(self):
        files = filedialog.askopenfilenames(parent=self.root, title="360 videos or slideshows to pack into browser pages",
                                            filetypes=[("MP4 video", "*.mp4 *.m4v *.mov")])
        if files:
            self._make_pages(list(files))

    def stills_dialog(self):
        out = self.out_dir.get().strip() if self.out_mode.get() == "folder" else ""
        StillsDialog(self.root, out if out and os.path.isdir(out) else None)

    def page_from_folder(self):
        d = filedialog.askdirectory(parent=self.root, title="Folder of 360 photos (.jpg) for a browser album")
        if d:
            self._make_pages([os.path.normpath(d)])

    def _make_pages(self, sources):
        if getattr(self, "page_thread", None) and self.page_thread.is_alive():
            messagebox.showinfo(paths.APP_NAME, "A browser page is still being made. Try again when it is done.")
            return
        import htmlpack
        self.status.configure(text="Making %d browser page%s..." % (len(sources), "" if len(sources) == 1 else "s"))

        def work():
            done, failed = [], []
            for src in sources:
                try:
                    info = htmlpack.pack(src)
                    chk = htmlpack.verify(info["output"], info)
                    if not chk["ok"]:
                        os.remove(info["output"])
                        raise RuntimeError("check failed: " + chk["problem"])
                    done.append(info)
                except Exception as e:  # noqa: BLE001 - shown to the user
                    failed.append("%s: %s" % (os.path.basename(src), e))
            self.events.put(("pages", done, failed))

        self.page_thread = threading.Thread(target=work, daemon=True)
        self.page_thread.start()

    def _pages_done(self, done, failed):
        lines = []
        for info in done:
            what = "%d photos" % info["pieces"] if info["kind"] == "photos" else "video"
            lines.append("%s (%s, %s)" % (os.path.basename(info["output"]), what, engine.human(info["output_size"])))
            for note in [info.get("warning")] + list(info.get("skipped") or [])[:3]:
                if note:
                    lines.append("    note: " + note)
        if failed:
            lines += ["", "Not made:"] + failed
        self.status.configure(text="%d browser page%s made." % (len(done), "" if len(done) == 1 else "s"))
        if done and not failed and len(done) == 1:
            if messagebox.askyesno(paths.APP_NAME, "Made, next to the original:\n\n" + "\n".join(lines)
                                   + "\n\nOpen it in the browser?"):
                osutil.open_path(done[0]["output"])
        else:
            (messagebox.showwarning if failed else messagebox.showinfo)(
                paths.APP_NAME, ("Made, next to the originals:\n\n" if done else "") + "\n".join(lines))

    def browse_out(self):
        d = filedialog.askdirectory(parent=self.root, title="Save the outputs in")
        if d:
            self.out_dir.set(os.path.normpath(d))
            self.out_mode.set("folder")

    def _output(self, iid):
        res = self.rows[iid]["result"] or {}
        out = res.get("output")
        return out if out and os.path.exists(out) and self.rows[iid]["state"] == "done" else None

    def play(self, iid):
        out = self._output(iid)
        if not out:
            return
        if os.path.isdir(out) or out.lower().endswith(".html"):
            osutil.open_path(out)                 # a folder, or a browser page in the default browser
        elif self.vlc:
            osutil.play_in_vlc(self.vlc, out)
        else:
            osutil.open_path(out)

    def on_click(self, event):
        """A click in the Parts column opens that video's crop parts."""
        if self.tree.identify_region(event.x, event.y) != "cell":
            return
        col = self.tree.identify_column(event.x)
        iid = self.tree.identify_row(event.y)
        if iid in self.rows and col == "#%d" % (1 + [c[0] for c in COLS].index("parts")):
            self.edit_parts(iid)

    def edit_parts(self, iid):
        row = self.rows[iid]
        if row["state"] in ("running",) or row["queued"]:
            messagebox.showinfo(paths.APP_NAME, "This video is being converted or is queued; stop it first to "
                                                "change its parts.", parent=self.root)
            return
        if (row["info"] or {}).get("kind") not in ("360", "online-only"):
            messagebox.showinfo(paths.APP_NAME, "This file is not a 360 video the app can convert.",
                                parent=self.root)
            return
        PartsEditor(self, iid)

    def set_parts(self, iid, parts):
        row = self.rows[iid]
        row["parts"] = parts
        if row["state"] in ("skipped", "done", "failed", "stopped") and row["info"]:
            row["state"], row["message"], row["result"] = "waiting", "", None
            self._apply_probe(iid, row["info"])
        self._refresh(iid)

    def open_crop_job(self):
        f = filedialog.askopenfilename(parent=self.root, title="Open a crop job (markdown)",
                                       filetypes=[("Crop job (markdown)", "*.md"), ("All files", "*.*")])
        if not f:
            return
        import jobs
        try:
            job = jobs.load(f)
        except (OSError, jobs.JobError) as e:
            messagebox.showerror(paths.APP_NAME, "The crop job could not be read:\n\n%s" % e, parent=self.root)
            return
        by_src = {}
        for r in job["rows"]:
            by_src.setdefault(os.path.normcase(insta360.first_lens(r["source"])), (r["source"], []))[1].append(r)
        if job["out"]:
            self.out_mode.set("folder")
            self.out_dir.set(job["out"])
        for src, rows in by_src.values():
            if not os.path.exists(src):
                messagebox.showwarning(paths.APP_NAME, "Not found, left out: %s" % src, parent=self.root)
                continue
            iid = self._add_row(src)
            self.rows[iid]["parts"] = [{"name": r["name"], "from": r["from"], "to": r["to"], "preset": r["preset"],
                                        "settings": r["settings"]} for r in rows]
            self._refresh(iid)
        self.status.configure(text="Crop job %s: %d videos, %d parts. Check the Parts column, then Start."
                              % (os.path.basename(f), len(by_src), len(job["rows"])))

    def on_double(self, event):
        iid = self.tree.identify_row(event.y)
        if iid in self.rows and self._output(iid):
            self.play(iid)

    def on_right_click(self, event):
        iid = self.tree.identify_row(event.y)
        if not iid:
            return
        if iid not in self.tree.selection():
            self.tree.selection_set(iid)
        sel = self._selected()
        out = self._output(iid)
        m = tk.Menu(self.root, tearoff=False)
        if out and os.path.isfile(out):
            m.add_command(label="Open in the browser" if out.lower().endswith(".html") else
                          "Play in VLC" if self.vlc else "Play", command=lambda: self.play(iid))
        if out:
            m.add_command(label="Show the output in its folder", command=lambda: osutil.reveal(out))
        m.add_command(label="Show the original in its folder", command=lambda: osutil.reveal(self.rows[iid]["path"]))
        m.add_separator()
        pm = tk.Menu(m, tearoff=False)
        for p in self.presets:
            pm.add_command(label=p["name"], command=lambda n=p["name"]: self.apply_preset_to_selected(n))
        m.add_cascade(label="Set preset", menu=tips.attach_menu(
            pm, {p["name"]: presetlib.summary(p) + (". " + p["description"] if p["description"] else "")
                 for p in self.presets}))
        if len(sel) == 1:
            m.add_command(label="Parts of this video (crop)...", command=lambda: self.edit_parts(iid))
        m.add_command(label="Remove from list", command=self.remove_selected)
        done = [i for i in sel if self.rows[i]["state"] == "done" and not self.rows[i].get("recycled")]
        if done:
            m.add_separator()
            m.add_command(label="Send the original%s to the %s..." % ("s" if len(done) > 1 else "", osutil.TRASH),
                          command=lambda: self.recycle_originals(done))
        tips.attach_menu(m)
        m.tk_popup(event.x_root, event.y_root)

    def recycle_originals(self, iids):
        checks = [(i, engine.recycle_check(self.rows[i]["path"])) for i in iids]
        ok = [(i, c) for i, c in checks if c["ok"]]
        kept = [c for _, c in checks if not c["ok"]]
        if not ok:
            messagebox.showinfo(paths.APP_NAME, "Nothing was moved:\n\n" + "\n".join(
                "%s: %s" % (os.path.basename(c["source"]), c["reason"]) for c in kept))
            return
        total = sum(c["size"] for _, c in ok)
        names = "\n".join("  %s  (%s)" % (os.path.basename(c["source"]), engine.human(c["size"])) for _, c in ok[:12])
        more = "\n  ... and %d more" % (len(ok) - 12) if len(ok) > 12 else ""
        if not messagebox.askyesno(
                "Send originals to the %s" % osutil.TRASH,
                "Send %d original video%s (%s) to the %s?\n\n%s%s\n\nThe 360 slideshows stay where they are. "
                "You can restore the originals from the %s." % (
                    len(ok), "s" if len(ok) > 1 else "", engine.human(total), osutil.TRASH, names, more,
                    osutil.TRASH),
                icon="warning", default="no"):
            return
        failed = []
        for i, c in ok:
            r = engine.recycle(c["source"])
            if r["status"] == "recycled":
                self.rows[i]["recycled"] = True
                self._refresh(i)
            else:
                failed.append(os.path.basename(c["source"]))
        msg = "%d original%s sent to the %s." % (len(ok) - len(failed), "" if len(ok) - len(failed) == 1 else "s",
                                                  osutil.TRASH)
        if failed:
            msg += "\n\nStill in place (%s did not move them):\n" % ("macOS" if IS_MAC else "Windows") + "\n".join(failed)
        if kept:
            msg += "\n\nKept:\n" + "\n".join("%s: %s" % (os.path.basename(c["source"]), c["reason"]) for c in kept)
        messagebox.showinfo(paths.APP_NAME, msg)

    # ---------------------------------------------------------- GPU check
    def check_gpu(self):
        self.status.configure(text="Checking what the GPUs can do ...")
        threading.Thread(target=lambda: self.events.put(("gpu-report", engine.gpu_report())), daemon=True).start()

    def _gpu_done(self, rep):
        lines = []
        if rep["no_gpu"]:
            lines.append("The GPU is switched off (V360_NO_GPU=1).")
        for r in rep["encoders"]:
            lines.append("%s on the %s: %s" % (r["codec"], r["gpu"], ("works up to %s" % r["largest_tested"])
                                               if r["largest_tested"] else "not available"))
        lines.append("AV1: always made on the CPU")
        lines.append("Reading HEVC on the GPU: %s" % ("yes" if any(rep["hevc_decoders"].values()) else "no"))
        self.status.configure(text="GPU check finished.")
        messagebox.showinfo(paths.APP_NAME, "\n".join(lines) + (
            "\n\nPresets set to 'Automatic' use the Apple GPU, at the same picture quality as the CPU, and the "
            "CPU for anything it can't do." if IS_MAC else
            "\n\nPresets set to 'Automatic' use the Intel GPU "
            "first (its files are the size of the CPU's), then the NVIDIA GPU (faster, files a little "
            "bigger), and the CPU for anything a GPU can't do."))

    # ---------------------------------------------------------- presets, menu, closing
    def edit_presets(self):
        PresetEditor(self.root, self.presets, self._presets_saved)

    def _presets_saved(self, saved):
        self.presets = saved
        names = [p["name"] for p in saved]
        self.preset_box.configure(values=names)
        if self.preset_var.get() not in names:
            self.preset_var.set(names[0])
        self._show_preset()
        for i in self.order:
            self._refresh(i)
        try:
            contextmenu.refresh_if_installed(saved)
        except OSError as e:
            messagebox.showwarning(paths.APP_NAME, "The right-click menu could not be updated: %s" % e)

    def toggle_menu(self):
        try:
            if self.menu_var.get():
                contextmenu.install(self.presets)
                messagebox.showinfo(paths.APP_NAME, "In File Explorer, right-click a video (on Windows 11: "
                                                    "Show more options, or Shift + right-click) and choose "
                                                    "%s." % paths.APP_NAME)
            else:
                contextmenu.uninstall()
        except OSError as e:
            messagebox.showerror(paths.APP_NAME, "Could not change the right-click menu: %s" % e)
        self.menu_var.set(contextmenu.is_installed())

    def on_close(self):
        if self.worker and self.worker.is_alive():
            if not messagebox.askyesno(paths.APP_NAME, "A conversion is running. Stop it and close?"):
                return
            self.cancel.set()
            self.status.configure(text="Stopping...")
            self._close_when_idle()
            return
        self._close()

    def _close_when_idle(self):
        if self.worker and self.worker.is_alive():
            self.root.after(200, self._close_when_idle)
        else:
            self._close()

    def _close(self):
        self.closing = True
        s = {"preset": self.preset_var.get(), "out_mode": self.out_mode.get(), "out_dir": self.out_dir.get(),
             "keep_stitch": bool(self.keep_stitch_var.get()),
             "geometry": self.settings.get("geometry"), "zoomed": self.settings.get("zoomed", False)}
        if not self.explicit_geometry:
            s["zoomed"] = self.root.state() == "zoomed"
            if self.root.state() == "normal":
                s["geometry"] = self.root.geometry()
        save_settings(s)
        self.root.destroy()


def _mac_dialogs(root):
    """macOS: a message box with no parent opens in the middle of the main display, wherever the window is; with
    one it slides out of that window. Every box gets the window in front as its parent unless it names one."""
    def parent():
        try:
            w = root.focus_get()
            return w.winfo_toplevel() if w is not None else root
        except (tk.TclError, KeyError):
            return root
    for name in ("showinfo", "showwarning", "showerror", "askyesno", "askokcancel", "askyesnocancel",
                 "askquestion", "askretrycancel"):
        def wrapped(*a, _fn=getattr(messagebox, name), **kw):
            kw.setdefault("parent", parent())
            return _fn(*a, **kw)
        setattr(messagebox, name, wrapped)


def _mac_about(root):
    messagebox.showinfo("About %s" % paths.APP_NAME, "%s %s\n\nShrinks 360 videos into 360 slideshows, 12 fps video "
                        "or panoramas, and shares them as one-file browser pages.\n\n%s" % (
                            paths.APP_NAME, paths.VERSION, paths.APP_DIR), parent=root)


def run(geometry=None, mutex=None):
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Video360Shrinker.App" + paths.INSTANCE)
    except (AttributeError, OSError):
        pass
    if IS_MAC:
        osutil.mac_app_name(paths.APP_NAME)
    root = tk.Tk()
    win = MainWindow(root, geometry)
    if IS_MAC:
        # the app menu's Quit (Cmd+Q) and the Dock's Quit close the window the usual way (asks if a job runs);
        # its Help goes to the quick help
        root.createcommand("::tk::mac::Quit", win.on_close)
        root.createcommand("::tk::mac::ShowHelp", lambda: show_text(root, "Quick help", helpdocs.QUICK))
        root.createcommand("::tk::mac::ShowPreferences", win.edit_presets)     # the app menu's Settings...
        root.createcommand("tkAboutDialog", lambda: _mac_about(root))
        _mac_dialogs(root)
    root.mainloop()
