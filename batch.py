"""Many files, one after the other, with one set of choices (1.7): what the window and `shrink360.py batch` run.

    found = find([card or folder or file, ...])            what's in there: Items, and how many were left out
    b = Batch(found.items, choice, {"mode": "folder", "folder": out})
    b.run()                                                every ticked Item gets a state, and what was made or why not

A choice is what the window's right side shows: which outputs to make from every video and from the photos, and how.

    {"video": ["small", "page"], "photo": ["album"], "small": {"fps": 12, ...}, "page": {...}, "album": {...}, ...}

One that fails doesn't stop the others. A raw clip is joined once for all that's made from it. Nothing is ever written
over, nothing is saved on a camera or card, and the originals are only read. Raw photos that are only wanted for a page
or a movie stay in the work folder until that's made, so stopping loses nothing.
"""
import collections
import datetime
import errno
import hashlib
import json
import math
import os
import re
import shutil
import tempfile
import threading
import time

import paths

paths.add_pylib()

import av                    # noqa: E402
from PIL import Image        # noqa: E402

import engine                # noqa: E402
import geo                   # noqa: E402
import htmlpack              # noqa: E402
import insta360              # noqa: E402
import osutil                # noqa: E402
import presets as presetlib  # noqa: E402
import settings              # noqa: E402
import stills                # noqa: E402

Image.MAX_IMAGE_PIXELS = None

# ---------------------------------------------------------------- the choice

VIDEO, PHOTO = ("small", "slides", "photos", "page", "full"), ("each", "album", "movie")
_WIDTH, _PICK, _SOUND = ("width", 0), ("sharpest", "nearest"), ("copy", "speech", "standard", "none")
_JPEG = (int, 30, 100, 80)
KNOBS = {   # what each can be: (type, least, most, usually) or (the words, usually)
    "small": {"fps": (int, 0, 60, 12), "width": _WIDTH, "audio": (_SOUND, "copy"), "cut": (int, 0, 50, 20),
              "qp": (int, 10, 51, 32), "chapter": (float, 0.5, 5, 2), "lapse_all": (int, 0, 1, 0)},
    "slides": {"every": (float, 0.5, 3600, 5), "hold": (float, 0, 600, 1.5), "width": _WIDTH, "crf": (int, 0, 63, 32),
               "codec": (("hevc", "h264", "av1"), "hevc"), "audio": (_SOUND, "none"), "skip": (int, 0, 1, 0),
               "pick": (_PICK, "sharpest")},
    "photos": {"every": (float, 0.5, 3600, 5), "width": _WIDTH, "quality": _JPEG, "skip": (int, 0, 1, 0),
               "pick": (_PICK, "sharpest")},
    "page": {"video": (int, 0, 1, 0), "every": (float, 0.5, 3600, 5), "width": ("width", 5760), "quality": _JPEG,
             "skip": (int, 0, 1, 0), "pick": (_PICK, "sharpest"), "audio": (_SOUND, "copy"), "map": (int, 0, 1, 1)},
    "full": {},
    "each": {"width": _WIDTH, "quality": (int, 30, 100, 90)},
    "album": {"title": ("text", ""), "map": (int, 0, 1, 1), "guess": (int, 0, 1, 1), "width": _WIDTH,
              "quality": _JPEG},
    "movie": {"hold": (float, 0.2, 60, 4), "width": ("width", 3840)}}


def knob(k, key, v):
    """This value if it can be used, else the usual one."""
    rule = KNOBS[k][key]
    usual = rule[-1]
    if rule[0] == "text":
        return " ".join(str(v or "").split())[:80]
    if isinstance(rule[0], tuple):
        return v if v in rule[0] else usual
    try:
        v = float(v)
        if not math.isfinite(v):
            return usual
    except (TypeError, ValueError):
        return usual
    if rule[0] == "width":
        return 0 if v < 1 else min(16384, max(640, int(v) - int(v) % 2))
    v = min(rule[2], max(rule[1], v))
    return int(round(v)) if rule[0] is int else v


def tidy(c):
    """A whole choice out of whatever was saved or sent."""
    c = c if isinstance(c, dict) else {}
    out = {"video": [k for k in VIDEO if k in c.get("video", ["small"])],
           "photo": [k for k in PHOTO if k in c.get("photo", ["each", "album"])]}
    for k, keys in KNOBS.items():
        had = c.get(k) if isinstance(c.get(k), dict) else {}
        out[k] = {key: knob(k, key, had.get(key, rule[-1])) for key, rule in keys.items()}
        if isinstance(had.get("base"), dict):               # a preset's finer settings, which the window doesn't show
            out[k]["base"] = {x: y for x, y in had["base"].items() if x in presetlib.FIELDS}
    return out


def preset_for(k, choice, encoder="auto"):
    """The engine's settings for one output of a video."""
    c, base = choice[k], choice[k].get("base", {})
    p = dict({"speed": "medium"} if k == "small" else {}, **base)
    p.update(name=OUT[k][0], encoder="cpu" if encoder == "cpu" else base.get("encoder", "auto"), html=k == "page")
    wide = lambda w: w or "original"                          # noqa: E731

    def whole(c):
        return dict(output="chapters", interval=c["chapter"], fps=c["fps"], width=wide(c["width"]), audio=c["audio"],
                    drop_blurry=c["cut"], video_qp=c["qp"], lapse_all=bool(c["lapse_all"]))
    if k == "small":
        p.update(whole(c))
    elif k == "page" and c["video"]:
        if base.get("output") != "video":                     # a slideshow saved as a page stays one
            p.update(whole(choice["small"]), audio=c["audio"])
    elif k == "slides":
        p.update(output="video", interval=c["every"], timing="hold" if c["hold"] else "real",
                 hold=c["hold"] or 1.5, width=wide(c["width"]), crf=c["crf"], codec=c["codec"],
                 audio="none" if c["hold"] else c["audio"], skip_unchanged=bool(c["skip"]), pick=c["pick"])
    else:
        p.update(output="photos", interval=c["every"], width=wide(c["width"]), jpeg_quality=c["quality"], audio="none",
                 skip_unchanged=bool(c["skip"]), pick=c["pick"], map=bool(c.get("map", 1)))
    return presetlib.normalize(p)


def from_preset(p):
    """The other way: a saved preset -> (the output it makes, its settings here)."""
    p = presetlib.normalize(p)
    width = 0 if p["width"] == "original" else p["width"]
    base = {x: p[x] for x in ("speed", "search", "keyframe_every", "encoder")}
    if p["html"]:
        c = {"video": int(p["output"] != "photos"), "every": p["interval"], "width": width, "quality": p["jpeg_quality"],
             "skip": int(p["skip_unchanged"]), "pick": p["pick"], "audio": p["audio"], "map": int(p["map"])}
        k = "page"
        if p["output"] != "photos":
            base = {x: y for x, y in p.items() if x not in ("name", "description", "menu", "html")}
    elif p["output"] == "chapters":
        k, c = "small", {"fps": p["fps"], "width": width, "audio": p["audio"], "cut": p["drop_blurry"], "qp": p["video_qp"],
                         "chapter": p["interval"], "lapse_all": int(p["lapse_all"])}
    elif p["output"] == "video":
        k, c = "slides", {"every": p["interval"], "hold": p["hold"] if p["timing"] == "hold" else 0, "width": width,
                          "crf": p["crf"], "codec": p["codec"], "audio": p["audio"], "skip": int(p["skip_unchanged"]),
                          "pick": p["pick"]}
    else:
        k, c = "photos", {"every": p["interval"], "width": width, "quality": p["jpeg_quality"],
                          "skip": int(p["skip_unchanged"]), "pick": p["pick"]}
    return k, dict({key: knob(k, key, v) for key, v in c.items()}, base=base)


# k: (what it's called, what's put behind the name, what the step is called)
OUT = {"small": ("Smaller 360 video", " 360 small", "Making the smaller video"),
       "slides": ("Slideshow video", " 360 slideshow", "Making the slideshow"),
       "photos": ("360 photos", " 360 photos", "Making the photos"),
       "page": ("Web page", " 360 page", "Making the web page"),
       "full": ("Full-quality 360 video", " 360 full", "Saving the full-quality video"),
       "each": ("360 photo", " 360", "Saving the photo"),
       "album": ("Web page", "", "Putting the photos on one page"),
       "movie": ("Slideshow video", " slideshow", "Making the slideshow of all photos")}
JOINING = "Joining the two lenses"

# ---------------------------------------------------------------- the files


class Item:
    """One file on the list, or a clip in two files."""

    def __init__(self, path, kind):
        self.id, self.path, self.name, self.kind = 0, path, os.path.basename(path), kind
        self.files = insta360.lens_files(path) if kind == "video" else [path]
        self.info, self.exif = None, None
        self.place, self.clock, self.near = None, None, None    # (lat, lon), the camera's time, and an estimated place
        self.clip, self.raw, self.made_here = "", False, False
        self.size, self.mtime = 0, 0.0
        self.seconds = self.real = 0.0
        self.pictures, self.every, self.fps, self.gps, self.sound = 1, [0, 0], 0, False, False
        self.taken, self.what, self.size_words, self.when = None, "", "", None
        self.width = self.height = 0
        self.on, self.own, self.parts, self.why = True, None, [], ""
        self.out = None                                         # a folder of its own to save in (from the right-click menu)
        self.joining = None                                     # its own way to join the lenses (from a list of parts)
        self.state, self.got, self.reason, self.notes, self.after = "waiting", [], "", [], 0

    def outs(self, choice):
        """The outputs it gets."""
        c = self.own or choice
        if self.kind == "photo":
            return list(c["photo"])
        return ["page"] if self.made_here else [k for k in c["video"] if k != "full" or self.raw]

    def public(self):
        """What the window knows about it: never where it is."""
        r = {k: getattr(self, k) for k in (
            "id", "name", "kind", "clip", "raw", "made_here", "size", "seconds", "real", "pictures", "every", "fps", "gps",
            "sound", "taken", "what", "size_words", "on", "own", "parts", "why", "state", "after", "reason", "notes", "when")}
        r["why"], r["reason"] = self.why.replace("'", "’"), self.reason.replace("'", "’")
        r["near"] = int(round(self.near["off"])) if self.near else 0
        r["got"] = [{x: g[x] for x in ("name", "say", "size")} for g in self.got]
        return r


Found = collections.namedtuple("Found", "items others ours")   # others: not 360. ours: made by this app before
_SKIP = re.compile(r"\.(app|photoslibrary|bundle|lrdata|fcpbundle)$", re.I)
_PHOTO, _MOVIE = (".insp", ".jpg", ".jpeg"), tuple(engine.VIDEO_EXT | engine.CAMERA_RAW_EXT - {".insp"})


def _walk(root, cancel):
    own = os.path.normcase(os.path.abspath(paths.DATA_DIR))
    inside = os.path.normcase(os.path.abspath(root)).startswith(own)       # unless it was asked for
    for folder, dirs, names in os.walk(root):
        if cancel.is_set():
            return
        dirs[:] = sorted(d for d in dirs if d[0] != "." and d.lower() not in engine.SKIP_DIRS and not _SKIP.search(d)
                         and (inside or not os.path.normcase(os.path.join(folder, d)).startswith(own)))
        for n in sorted(names):
            low = n.lower()
            if n[0] != "." and low.endswith(_PHOTO + _MOVIE) and not low.startswith("lrv_") and not low.endswith(".lrv"):
                yield os.path.join(folder, n)


def find(places, cancel=None, said=None, have=()):
    """-> Found, for files and folders (with everything in them). said(looked at, of) goes along with it. have: paths
    that are on the list already. A file that was picked by itself is always on it, with the reason if it can't be
    used. In a folder, whatever isn't 360 or was made by this app is only counted."""
    cancel = cancel or threading.Event()
    said = said or (lambda n, of: None)
    seen = {os.path.normcase(os.path.realpath(p)) for p in have}
    todo = []
    for place in places:
        single = not os.path.isdir(place)
        for p in [place] if single else _walk(place, cancel):
            p = os.path.abspath(p)
            if p.lower().endswith(".insv"):
                p = insta360.first_lens(p)
            key = os.path.normcase(os.path.realpath(p))
            if key not in seen:
                seen.add(key)
                todo.append((p, single))
                if len(todo) % 20 == 0:
                    said(0, len(todo))
    items, others, ours = [], 0, []
    for n, (p, single) in enumerate(todo):
        if cancel.is_set():
            break
        said(n + 1, len(todo))
        it, kind = look(p)
        if single or kind == "ok":
            items.append(it)
        elif kind == "ours":
            ours.append(it)
        elif kind == "bad":
            items.append(it)
        else:
            others += 1
    if ours and not items:                                      # a folder with nothing else in it: they're meant
        items, ours = ours, []
    return Found(items, others, len(ours))


def estimate_places(items):
    """Photos without GPS that were taken between two real places get an estimated one, in .near: from the photos with GPS
    on the list, and from what its videos recorded on the way. It's only for the map, and never written into a photo."""
    known = [(it.clock, *it.place) for it in items if it.place and it.clock is not None]
    for it in items:
        track, off = (it.info or {}).get("gps"), (it.info or {}).get("camera_offset")
        if track and off is not None and not it.why:
            last = -math.inf
            for t, lat, lon, _alt in track:                     # about ten a second: one every five seconds is plenty
                if t - last >= 5 or t == track[-1][0]:
                    known.append((t + off, lat, lon))
                    last = t
    known.sort()
    for it in items:
        it.near = geo.place_between(known, it.clock) if it.kind == "photo" and not it.place and not it.why else None


def _local(t):
    """A moment (unix) as this computer's clock shows it, counted as if that were UTC: how the window shows dates."""
    return t + datetime.datetime.fromtimestamp(t).astimezone().utcoffset().total_seconds()


def look(path):
    """-> (Item, "ok", "ours", "other" or "bad")."""
    low = path.lower()
    it = Item(path, "photo" if low.endswith(_PHOTO) else "video")
    try:
        it.size = sum(os.path.getsize(f) for f in it.files)
        it.mtime = os.path.getmtime(path)
    except OSError:
        it.why = "it isn't there any more"
        return it, "bad"
    if it.size == 0:
        it.why = "it's empty"
        return it, "bad"
    try:
        kind = _look_photo(it) if it.kind == "photo" else _look_video(it)
    except Exception as e:                                      # noqa: BLE001 - one odd file must not end the search
        it.why, kind = "it can't be opened (%s)" % engine._short(e), "bad"
    if it.taken is None:
        it.taken = _local(it.mtime)
    return it, kind


def _look_photo(it):
    if osutil.online_only(it.path):
        it.why = _CLOUD
        return "bad"
    raw = it.raw = it.path.lower().endswith(".insp")
    try:
        with Image.open(it.path) as im:
            it.width, it.height = im.size
            it.exif = im.getexif()
    except (OSError, ValueError, SyntaxError):
        it.why = "it can't be opened. It may be damaged, or not completely copied"
        return "bad"
    t = geo._exif_time(it.exif)
    it.taken = it.clock = t and t.replace(tzinfo=datetime.timezone.utc).timestamp()
    place = geo.photo_place(it.path, it.exif)
    it.place, it.gps = place and (place["lat"], place["lon"]), bool(place)
    w, h = it.width, it.height
    it.what, it.size_words = "360 photo", "%d megapixels" % round(w * h / 1e6)
    if raw:
        if not insta360.photo_supported():
            it.why = ("Insta360's joining software isn't set up on this computer yet" if osutil.IS_MAC else
                      "raw photos can only be joined on a Mac so far. Export it as a 360 photo from Insta360 Studio first")
            return "bad"
        return "ok"
    if w < 1000 or abs(w - 2 * h) > max(8, w // 100):
        it.what, it.why = "photo", "it isn't a 360 photo: those are exactly twice as wide as they're high"
        return "other"
    return "ours" if str(it.exif.get(0x0131) or "").startswith(paths.APP_NAME) else "ok"


_CLOUD = "it's only in the cloud. Download it to this computer first"


def _size_words(w, h):
    return next((t for least, t in ((7600, "8K"), (5600, "5.7K"), (3800, "4K")) if w >= least), "%d × %d" % (w, h))


def _look_video(it):
    i = it.info = engine.probe(it.path)
    kind = i["kind"]
    it.raw = bool(i.get("insv"))
    it.seconds, it.fps = float(i.get("duration") or 0), round(i.get("fps") or 0, 2)
    it.fps = int(it.fps) if it.fps == int(it.fps) else it.fps
    it.width, it.height, it.sound = i.get("width") or 0, i.get("height") or 0, bool(i.get("audio"))
    it.pictures = i.get("pictures") or max(1, int(round(it.seconds * (i.get("fps") or 24))))
    it.real, it.gps = it.seconds, bool(i.get("gps"))
    t = i.get("times")
    if t:
        it.clip = t.kind
        if t.known:
            it.real, it.pictures = t.real, t.pictures
            it.when = [round(t.flow(it.seconds * k / 40), 1) for k in range(41)]
        a, b = t.between()
        it.every = [round(a, 1), round(b, 1)]
    began = i.get("began") if i.get("began") is not None else geo.unix_time(i.get("creation_time"))
    if began and began > 1e8:                                   # some cameras write 1904 or 1970
        off = i.get("camera_offset")
        it.taken = began + off if off is not None else _local(began)
    it.what = "" if it.clip else "360 video"
    it.size_words = _size_words(it.width, it.height) if it.width else ""
    if kind == "slideshow":
        it.made_here, it.what = True, "360 video made here"
        return "ours"
    if kind == "360":
        if not it.seconds:
            it.why = "it has no pictures in it. The recording may have been cut off"
            return "bad"
        return "ok"
    low = it.path.lower()
    it.why = {"not-360": "it isn't a 360 video", "online-only": _CLOUD,
              "fisheye": "its two round halves aren't joined yet. Export it as 360 from the camera's app first",
              "unreadable": "it can't be opened. It may be damaged, or not completely copied"}.get(kind) or (
        "it's the camera's small preview. Add the .insv file with the same name" if low.endswith(".lrv") else
        "Insta360's joining software isn't set up on this computer yet" if low.endswith(".insv") else
        "it's a camera original. Export it as a 360 .mp4 from the camera's app first" if kind == "camera-raw" else i["reason"])
    return "other" if kind == "not-360" else "bad"


# ---------------------------------------------------------------- how much and how long

JOINED = 7.5e6                       # bytes a second of a joined 8K video, at the 60 Mbps it's made with
PACE = {"join": 0.055, "small": 0.05, "slides": 0.035, "photos": 0.035, "page": 0.035, "full": 0.0005,
        "photo": 15.0, "save": 1.5, "album": 0.4, "movie": 1.0}     # seconds for one picture, until it's known better


def paces():
    p = settings.load().get("pace")
    return dict(PACE, **{k: float(v) for k, v in p.items() if k in PACE and isinstance(v, (int, float)) and v > 0}
                if isinstance(p, dict) else {})


def _learn(pace, k, took, pictures, least=100):
    """The next guess leans on how long it took this time."""
    if pictures >= least and took > 0:
        pace[k] = round(0.5 * pace[k] + 0.5 * took / pictures, 5)
        settings.change(pace=pace)


def _spans(it):
    return [p[:2] for p in it.parts] or [None]


def _length(it):
    """How long the parts are together."""
    return sum(p[1] - p[0] for p in it.parts)


def _amount(it, pace, k, share=1.0):
    big = it.width * it.height / (7680.0 * 3840) if it.kind == "video" and it.width else 1.0
    return pace[k] * it.pictures * share * (max(0.1, big) if k != "full" else 1)


def seconds_for(it, choice, pace):
    """How long everything from this file takes, without the page and the movie of all photos."""
    outs = it.outs(choice)
    if not outs:
        return 0.0
    if it.kind == "photo":
        return (pace["photo"] if it.raw else 0) + pace["save"] * (("each" in outs) + bool(it.raw and {"album", "movie"} & set(outs)))
    share = _length(it) / it.seconds if it.parts and it.seconds else 1.0
    return (_amount(it, pace, "join") if it.raw else 0) + sum(_amount(it, pace, k, share) for k in outs)


def _jpeg(pixels, quality):
    return pixels * engine._interp({30: .035, 60: .06, 80: .09, 88: .12, 92: .145, 95: .2, 100: .45}, quality)


def _photo_size(it, width):
    w, h = (it.width, it.height)
    if it.raw and abs(w - 2 * h) > 8:                           # a raw photo's two halves may lie on top of each other
        w, h = insta360.SIZE
    return (width, width // 2) if width and width < w else (w, h)


def bytes_for(it, k, choice, encoder="auto"):
    """About how big this output of this file gets."""
    if k == "full":
        return int(JOINED * (_length(it) or it.seconds))
    if k == "each":
        w, h = _photo_size(it, choice["each"]["width"])
        return int(_jpeg(w * h, choice["each"]["quality"]))
    if it.made_here:
        return int(it.size * 4 / 3)
    p, total = preset_for(k, choice, encoder), 0
    for span in _spans(it):
        i = it.info if span is None else dict(it.info, _span=tuple(span), duration=span[1] - span[0])
        if k == "page" and choice["page"]["video"]:
            p = fits_page(i, p)
        total += engine.estimate_output(i, p) or 0
    return total


def pictures_for(it, k, choice):
    """How many views come out of a video."""
    p, n = preset_for(k, choice), 0
    for span in _spans(it):
        i = it.info if span is None else dict(it.info, _span=tuple(span), duration=span[1] - span[0])
        some = int(engine.real_seconds(i) // p["interval"]) + 1
        n += min(some, max(1, int(i["duration"] * (i.get("fps") or 30)))) if i.get("times") else some
    return n


def bytes_together(l, k, choice):
    """About how big the page or the movie of all these photos gets."""
    c = choice[k]
    if not l:
        return 0
    if k == "movie":
        w = min(c["width"] or stills.MOVIE_WIDTH, stills.MOVIE_WIDTH)
        return int(len(l) * engine._MB_PER_FRAME["hevc"][32] * 1e6 * (w * w / 2 / (5760.0 * 2880)) ** 0.72)
    size = 0
    for it in l:
        w, h = _photo_size(it, c["width"] or htmlpack.ALBUM_MAX_WIDTH)
        size += _jpeg(w * h, c["quality"]) if it.raw or w < it.width else it.size
    return int(min(size, htmlpack.MOST_PHOTOS) * 4 / 3)


def fits_page(info, p):
    """A whole video on a page: made smaller when a page couldn't hold it."""
    for w in (None, 5760, 3840, 2880):
        q = dict(p, width=w) if w and (p["width"] == "original" or w < p["width"]) else p
        if (engine.estimate_output(info, dict(q, html=False)) or 0) < htmlpack.MAX_VIDEO_BYTES:
            break
    return q


# ---------------------------------------------------------------- names

def default_folder():
    """Where results go when nothing else was chosen."""
    return os.path.join(os.path.expanduser("~"), "Movies" if osutil.IS_MAC else "Videos", paths.APP_NAME)


def safe(name):
    name = re.sub(r'[\x00-\x1f"*:<>?/\\|]+', "-", name).strip(" .")[:120]
    return name or "360"


def free_path(folder, name, *endings):
    """The first of "name", "name 2", "name 3" ... that nothing has yet, with none of these endings."""
    for n in range(1, 100000):
        p = os.path.join(folder, name if n == 1 else "%s %d" % (name, n))
        if not any(os.path.lexists(p + e) for e in endings):
            return p


def day_title(l):
    """What photos are called when nobody said: the day they were taken."""
    days = sorted({datetime.datetime.fromtimestamp(it.taken, datetime.timezone.utc).date() for it in l if it.taken})
    if not days:
        return "360 photos"
    a, b = days[0], days[-1]
    said = "%s %d" % (a.strftime("%B"), a.day)
    if a != b:
        said += (", %d" % a.year if a.year != b.year else "") + " to " + (
            "%d" % b.day if (a.year, a.month) == (b.year, b.month) else "%s %d" % (b.strftime("%B"), b.day))
    return "%s, %d" % (said, b.year)


def order(it):
    return (it.kind != "video", it.taken or 0, it.name.lower())


# ---------------------------------------------------------------- doing it

class Stop(Exception):
    """Nothing more can be done now, for this reason. What's left stays on the list."""


class Refused(Exception):
    """This one can't be made."""


def plain(e):
    """An error in words for the window: no paths, no names of programs' inner parts."""
    t = str(e) or type(e).__name__
    t = re.sub(r"\s*\(log: .*?\)\s*$", "", t)
    t = re.sub(r"^(?:[A-Z]\w*(?:Error|Exception)|Refused): ", "", t)
    m = re.match(r"the Insta360 SDK stopped with code (-?\d+)(?:: (.*))?$", t, re.S)
    if m:
        t = "its two halves couldn't be joined (%s)" % (m[2] or "code %s" % m[1])
    return re.sub(r"(?:[A-Za-z]:)?[/\\](?:[^/\\:'\"]+[/\\])+", "", t).strip(" .") or "it didn't work"


def _volume(path):
    """The card, stick or drive a file is on, or None for this computer's own disk."""
    p = os.path.abspath(path)
    if osutil.IS_MAC:
        m = re.match(r"/Volumes/[^/]+", p)
        return m and m[0]
    return os.path.splitdrive(p)[0] + "\\"


def free_bytes(folder):
    while folder and not os.path.isdir(folder):
        up = os.path.dirname(folder)
        if up == folder:
            return None
        folder = up
    try:
        return shutil.disk_usage(folder).free
    except OSError:
        return None


class _OneAtATime:
    """Heavy work is done by one program at a time: two windows, or a window and a command, take turns."""

    def __init__(self, cancel, waiting):
        self.cancel, self.waiting, self.f = cancel, waiting, None

    def _try(self):
        try:
            if osutil.IS_WIN:
                import msvcrt
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False

    def __enter__(self):
        paths.ensure_dirs()
        self.f = open(os.path.join(paths.DATA_DIR, "busy.lock"), "a+")
        while not self._try():
            self.waiting()
            if self.cancel.wait(1):
                self.f.close()
                raise engine.Cancelled()
        return self

    def __exit__(self, *a):
        self.f.close()                                          # and with it goes the lock


KEPT = os.path.join(paths.WORK_DIR, "joined photos")            # raw photos that wait for their page or movie


class Batch:
    """items: all on the list, in order. place: {"mode": "folder" or "next", "folder": ...}. told(item or None) is
    called from the thread that works whenever something changed."""

    def __init__(self, items, choice, place, joining=None, encoder="auto", cancel=None, told=None, awake=True):
        self.items, self.choice, self.place, self.encoder = list(items), tidy(choice), dict(place), encoder
        self.joining = insta360.normalize(insta360.load_settings() if joining is None else joining)
        self.cancel, self.told, self.awake = cancel or threading.Event(), told or (lambda it: None), awake
        self.pace = paces()
        self.todo = [it for it in self.items if it.on and not it.why and it.state != "made" and it.outs(self.choice)]
        self.of = len([it for it in self.items if it.on and not it.why and it.outs(self.choice)])
        self.item, self.step, self.steps, self.at, self.part = None, "", [], 0, 0.0
        self.name, self.all, self.bad, self.stopped = "", [], [], ""
        self._spent = self._done = 0.0                          # seconds, and how much of the work that was
        self._now = 0.0
        self._whole = sum(seconds_for(it, self.choice, self.pace) for it in self.todo) + self._together() or 1.0
        self._told = 0.0
        self._earlier = None

    # ---- how far it is

    @property
    def n(self):
        return sum(1 for it in self.items if it.on and it.state in ("made", "failed"))

    @property
    def failed(self):
        return sum(1 for it in self.items if it.on and it.state == "failed")

    @property
    def share(self):
        return min(0.999, (self._done + self._now) / self._whole) if self._whole else 0.0

    @property
    def left(self):
        """Seconds, or None while nobody can tell."""
        work, took = self._done + self._now, self._spent + (time.time() - self._began if self._began else 0)
        if took < 4 or not work:
            return None
        rate = min(8.0, max(0.12, (took + 30) / (work + 30)))   # the first guess counts for half a minute
        return max(1.0, (self._whole - work) * rate)

    _began = 0.0

    def _tell(self, now=False):
        if now or time.time() - self._told > 0.4:
            self._told = time.time()
            self.told(self.item)

    def _start_step(self, k):
        if self.cancel.is_set():
            raise engine.Cancelled()
        if k in self.steps[self.at:]:
            self.at = self.steps.index(k, self.at)
        self.step, self.part = k, 0.0
        self._tell(True)

    def _along(self, work):
        """-> progress(fraction, text) for a step that's this much work."""
        before = self._now

        def progress(f, text=""):
            if self.cancel.is_set():
                raise engine.Cancelled()
            f = min(1.0, max(0.0, f))
            if f >= self.part:                                  # one that starts over doesn't go back
                self.part, self._now = f, before + work * f
            if text == "checking the result":
                self.step = "Checking the result"
            self._tell()
        return progress

    # ---- where things go

    def folder_for(self, it):
        f = it.out or (os.path.dirname(it.path) if self.place.get("mode") == "next" else self.place["folder"])
        if osutil.on_card(f):
            raise Stop("Nothing gets saved on a camera or card. Choose another folder to save in.")
        return f

    def _ready(self, folder, need):
        """Is there a folder, and room in it and where the work is done?"""
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError as e:
            raise Stop("The folder where everything is saved can't be used (%s)." % engine._short(e))
        for f in {folder, paths.WORK_DIR}:
            free = free_bytes(f)
            if free is not None and free < need + 300e6:
                raise Stop("The disk is too full: the next file needs about %s, and there's %s free."
                           % (engine.human(need), engine.human(free)))

    def _gone(self, it):
        """The card it's on was taken out"""
        v = _volume(it.path)
        return bool(v and not os.path.isdir(v))

    # ---- what was made before with exactly the same settings

    def _key(self, it, k, part, settings_):
        if isinstance(settings_, dict) and settings_.get("map"):
            settings_ = {x: y for x, y in settings_.items() if x != "map"}      # what was made before there was a choice counts
        raw = [it.name, it.size, round(it.mtime), k, part, settings_, (it.joining or self.joining) if it.raw else None,
               paths.VERSION]
        return hashlib.sha1(json.dumps(raw, sort_keys=True).encode()).hexdigest()

    def _made_before(self, key, folder):
        if self._earlier is None:
            self._earlier = {r["key"]: r for r in engine.read_log() if r.get("key") and r.get("status") == "done"}
        r = self._earlier.get(key)
        out = r and r.get("output")
        if out and os.path.dirname(os.path.dirname(out) if r.get("deeper") else out) == os.path.abspath(folder) and \
                os.path.exists(out) and engine.size_of(out) == r.get("output_size"):
            return r
        return None

    # ---- running

    def run(self, only_together=False):
        """Everything that's waiting, then what's made of all photos. -> self. Raises nothing: `stopped` says why it
        ended early. only_together: just the page and movie, of the photos that are done."""
        paths.ensure_dirs()
        awake = osutil.keep_awake() if self.awake else None
        try:
            with _OneAtATime(self.cancel, self._waiting):
                for d in os.listdir(paths.WORK_DIR):            # of a run that was cut off: only one works at a time
                    if d.startswith("batch-"):
                        shutil.rmtree(os.path.join(paths.WORK_DIR, d), ignore_errors=True)
                if not only_together:
                    for it in self.todo:
                        self._one(it)
                self._all_photos()
        except engine.Cancelled:
            self.stopped = "You stopped it."
        except Stop as e:
            self.stopped = str(e)
        except Exception as e:                                  # noqa: BLE001 - said in the window
            engine.log_event({"event": "batch", "status": "failed", "message": repr(e), "time": _now()})
            self.stopped = "Something went wrong: %s." % plain(e)
        finally:
            if awake:
                awake()
            if self.item is not None and self.item.state == "working":
                self.item.state = "waiting"
            last, self.item, self.step, self.part = self.item, None, "", 0.0
            self.told(last)
        return self

    def _waiting(self):
        self.step = "Waiting for another job on this computer to finish"
        self._tell(True)

    def _one(self, it):
        if self.cancel.is_set():
            raise engine.Cancelled()
        self.item, self.name, it.state, it.reason, it.got, it.notes = it, it.name, "working", "", [], []
        work, self._now, self._began = seconds_for(it, self.choice, self.pace), 0.0, time.time()
        self.at, self.part = 0, 0.0
        try:
            if not os.path.exists(it.path):
                raise Refused("the file isn't there any more")
            (self._video if it.kind == "video" else self._photo)(it)
            it.state = "made"
        except (engine.Cancelled, Stop):
            it.state, it.got = "waiting", []
            raise
        except Exception as e:                                  # noqa: BLE001 - the others go on
            if self._gone(it):
                it.state, it.got = "waiting", []
                raise Stop("“%s” was taken out. Connect it again, then carry on." % os.path.basename(_volume(it.path)))
            if isinstance(e, OSError) and e.errno in (errno.ENOSPC, errno.EDQUOT):
                it.state, it.got = "waiting", []
                raise Stop("The disk is full.")
            it.state, it.reason = "failed", plain(e)
            engine.log_event({"event": "batch", "status": "failed", "source": it.path, "message": str(e), "time": _now()})
        finally:
            self._spent += time.time() - self._began
            self._began, self._now = 0.0, 0.0
            self._done += work
        self.told(it)

    def _log(self, it, k, key, out, started, part=None, deeper=False):
        engine.log_event({"event": "convert", "time": _now(), "source": it.path, "source_size": os.path.getsize(it.path),
                          "source_mtime": it.mtime, "preset": OUT[k][0], "output": out, "output_size": engine.size_of(out),
                          "status": "done", "verified": True, "key": key, "span": part, "deeper": deeper,
                          "elapsed": round(time.time() - started, 1)})

    # ---- a video

    def _video(self, it):
        c, outs, folder = it.own or self.choice, it.outs(self.choice), self.folder_for(it)
        parts = [(p[0], p[1], p[2]) for p in it.parts] or [None]
        stem, todo = os.path.splitext(it.name)[0], []
        for k in outs:
            p = None if k == "full" or it.made_here else preset_for(k, c, self.encoder)
            for n, part in enumerate(parts):
                name = stem if part is None else "%s - %s" % (stem, part[2]) if part[2] else "%s part %d" % (stem, n + 1)
                key = self._key(it, k, part and part[:2], p)
                todo.append((k, p, part, safe(name + OUT[k][1]), key, self._made_before(key, folder)))
        open_ = [t for t in todo if not t[5]]
        raw = it.raw and bool(open_)
        self.steps = ([JOINING] if raw else []) + [OUT[k][2] for k in outs]
        need = (JOINED * it.seconds if raw else 0) + sum(bytes_for(it, k, c, self.encoder) for k in {t[0] for t in open_})
        self._ready(folder, need)
        work = tempfile.mkdtemp(prefix="batch-", dir=paths.WORK_DIR)
        got = []
        try:
            joined = None
            if raw:
                self._start_step(JOINING)
                whole, t0 = _amount(it, self.pace, "join"), time.time()
                path = os.path.join(work, "joined.mp4")
                joined = (path, engine.join(it.path, it.info, path, it.joining or self.joining, self._along(whole),
                                              self.cancel))
                _learn(self.pace, "join", time.time() - t0, it.pictures)
            for k, p, part, name, key, before in todo:
                share = (part[1] - part[0]) / it.seconds if part and it.seconds else 1.0
                amount = _amount(it, self.pace, k, share)
                self._start_step(OUT[k][2])
                t0 = time.time()
                if before:
                    got.append(self._got(k, before["output"], before.get("frames"), before.get("gpx")))
                    if "Made earlier with the same settings." not in it.notes:
                        it.notes.append("Made earlier with the same settings.")
                    self._now += amount
                    continue
                along = self._along(amount)
                if k == "full":
                    got.append(self._full(it, joined[0], folder, name, part, len(outs) == 1 and len(parts) == 1, along))
                    self._log(it, k, key, got[-1]["path"], t0, part and list(part[:2]))
                elif it.made_here:
                    got.append(self._page_of(it, folder, name, along))
                    self._log(it, k, key, got[-1]["path"], t0)
                else:
                    got.append(self._convert(it, k, p, part, folder, name, key, joined, along))
                    _learn(self.pace, k, (time.time() - t0) / max(0.1, it.width * it.height / 29.5e6), it.pictures * share)
        except BaseException:
            it.got = got                                        # what's finished stays, and is found again next time
            raise
        finally:
            shutil.rmtree(work, ignore_errors=True)
        it.got = got

    def _convert(self, it, k, p, part, folder, name, key, joined, along):
        if k == "page" and p["output"] != "photos":
            i = dict(joined[1] if joined else it.info, insv=False)
            q = fits_page(dict(i, duration=part[1] - part[0]) if part else i, p)
            if q["width"] != p["width"]:
                it.notes.append("The video on the page is a little smaller, so that browsers can open it.")
                p = q
        path = free_path(folder, name, ".html", ".gpx", ".mp4") if k == "page" else free_path(
            folder, name, "" if k == "photos" else ".mp4")
        r = engine.convert(it.path, p, out_dir=folder, progress=along, cancel=self.cancel, info=it.info,
                           span=part and part[:2], joined=joined, name=os.path.basename(path), key=key)
        if r["status"] == "cancelled":
            raise engine.Cancelled()
        if r["status"] != "done":
            raise Refused(r["message"])
        it.notes += [n[0].upper() + n[1:] + "." for n in r.get("notes") or [] if "no browser page" in n]
        return self._got(k, r["output"], r["frames"], r.get("gpx"))

    def _got(self, k, path, frames=0, gpx=None):
        say = OUT[k][0]
        if k == "photos" and frames:
            say = "360 photos (%d)" % frames if frames > 1 else "One 360 photo"
        elif k == "page":
            say = "Web page with a map, and the way as a GPX file" if gpx else "Web page"
            if path.endswith(".mp4"):
                say = "360 video, too long for a web page"
        return {"name": os.path.basename(path), "say": say, "size": engine.size_of(path), "path": path, "k": k}

    def _full(self, it, joined, folder, name, part, last, along):
        """The joined video itself, or a part of it."""
        out = free_path(folder, name, ".mp4") + ".mp4"
        src = joined
        if part:
            src = joined + ".part.mp4"
            cut(joined, part[0], part[1], src)
        elif not last:                                          # the others are made from it, too
            src = joined + ".copy.mp4"
            _copy(joined, src, along)
        note = engine.keep_joined(src, out, it.mtime)
        if note:
            it.notes.append(note)
        return self._got("full", out)

    def _page_of(self, it, folder, name, along):
        """A video that this app made, on a page."""
        out = free_path(folder, name, ".html", ".gpx") + ".html"
        if it.size > htmlpack.MAX_VIDEO_BYTES:
            raise Refused("it's too big for one web page. Make a smaller one from the original")
        info = htmlpack.pack_video(it.path, out + ".new")
        try:
            chk = htmlpack.verify(out + ".new", info)
            if not chk["ok"]:
                raise Refused(chk["problem"])
            os.rename(out + ".new", out)
        finally:
            if os.path.exists(out + ".new"):
                os.remove(out + ".new")
        return self._got("page", out)

    # ---- a photo

    def _photo_folder(self, it):
        """Many photos in one folder of their own, unless they go next to the originals."""
        f = self.folder_for(it)
        l = [x for x in self.items if x.kind == "photo" and x.on and not x.why and "each" in x.outs(self.choice)]
        if self.place.get("mode") == "next" or it.out or len(l) <= 5:
            return f, False
        return os.path.join(f, safe(day_title(l) + " 360 photos")), True

    def _photo(self, it):
        c, outs = it.own or self.choice, it.outs(self.choice)
        stem = os.path.splitext(it.name)[0]
        for_page, for_movie = "album" in outs, "movie" in outs
        self.steps = ([JOINING] if it.raw else []) + ([OUT["each"][2]] if "each" in outs else [])
        folder, deeper = self._photo_folder(it) if "each" in outs else (None, False)
        key = self._key(it, "each", None, c["each"])
        before = self._made_before(key, os.path.dirname(folder) if deeper else folder) if folder else None
        waits = []                                              # (file, width, quality) for the page and the movie
        if it.raw and for_page:
            w, q = self._page_size()
            waits.append((self.kept(it, "page"), w, q))
        if it.raw and for_movie:
            waits.append((self.kept(it, "movie"), self._movie_width(), 92))
        waits = [w for w in waits if not os.path.exists(w[0])]
        each = "each" in outs and not before
        work = tempfile.mkdtemp(prefix="batch-", dir=paths.WORK_DIR)
        try:
            src = it.path
            if it.raw and (each or waits):
                self._ready(folder or paths.WORK_DIR, 60e6)
                self._start_step(JOINING)
                widths = ([c["each"]["width"]] if each else []) + [w[1] for w in waits]
                t0, src = time.time(), os.path.join(work, stem + ".jpg")
                along = self._along(self.pace["photo"])
                usual = self.pace["photo"]
                try:
                    insta360.stitch_photo(it.path, src, self.joining, None if 0 in widths else max(widths), self.cancel,
                                          lambda: along(1 - math.exp(-1.5 * (time.time() - t0) / usual)))
                except insta360.Cancelled:
                    raise engine.Cancelled()
                _learn(self.pace, "photo", time.time() - t0, 1, 1)
            for path, width, quality in waits:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                small = os.path.join(work, "small.jpg")
                shrink_photo(src, small, width, quality)
                os.replace(small, path)
            if before:
                it.got = [self._got("each", before["output"])]
                it.notes.append("Made earlier with the same settings.")
            elif each:
                self._start_step(OUT["each"][2])
                self._ready(folder, 60e6)
                t0, done = time.time(), os.path.join(work, "each.jpg")
                shrink_photo(src, done, c["each"]["width"], c["each"]["quality"], None if it.raw else it.size)
                out = free_path(folder, safe(stem + OUT["each"][1]), ".jpg") + ".jpg"
                shutil.move(done, out)
                os.utime(out, (time.time(), it.mtime))
                it.got = [self._got("each", out)]
                self._log(it, "each", key, out, t0, deeper=deeper)
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def kept(self, it, what):
        """Where a raw photo waits, joined, for the page or the movie."""
        size = self._page_size() if what == "page" else self._movie_width()
        return os.path.join(KEPT, self._key(it, what, None, size)[:20], safe(os.path.splitext(it.name)[0]) + ".jpg")

    # ---- the page and the movie of all photos

    def _of(self, k):
        return [it for it in self.items if it.kind == "photo" and it.on and not it.why and k in it.outs(self.choice)]

    def _page_size(self):
        """-> (width, quality) for the page's photos: smaller when there are very many."""
        c = self.choice["album"]
        room = htmlpack.Fitting(len(self._of("album")), min(c["width"] or htmlpack.ALBUM_MAX_WIDTH, htmlpack.ALBUM_MAX_WIDTH))
        return (room.width, htmlpack.PLAINER) if room.is_tight else (room.width, c["quality"])

    def _movie_width(self):
        return min(self.choice["movie"]["width"] or stills.MOVIE_WIDTH, stills.MOVIE_WIDTH)

    def _together(self):
        """How much work that is."""
        return sum(self.pace[k] * len(self._of(k)) for k in ("album", "movie"))

    def _all_photos(self):
        for k in ("album", "movie"):
            l = [it for it in self._of(k) if it.state == "made"]
            if not l:
                continue
            l.sort(key=order)
            title = self.choice["album"]["title"] or day_title(l)
            self.item, self.name = None, title
            self.steps, self.at, self._now, self._began, t0 = [OUT[k][2]], 0, 0.0, time.time(), time.time()
            self._start_step(OUT[k][2])
            share = self.pace[k] * len(l)                       # before this computer's speed is learned from it
            along = self._along(share)
            files = [self.kept(it, "page" if k == "album" else "movie") if it.raw else it.path for it in l]
            work = tempfile.mkdtemp(prefix="batch-", dir=paths.WORK_DIR)
            try:
                folder = self.folder_for(l[0])
                self._ready(folder, bytes_together(l, k, self.choice))
                self.all.append((self._album if k == "album" else self._movie)(l, files, folder, title, work, along))
                _learn(self.pace, k, time.time() - t0, len(l), 3)
            except (engine.Cancelled, Stop):
                raise
            except Exception as e:                              # noqa: BLE001 - said in the window
                self.bad.append({"name": OUT[k][0] + (" with all photos" if k == "album" else " of all photos"),
                                 "reason": plain(e)})
                engine.log_event({"event": "batch", "status": "failed", "message": str(e), "time": _now()})
            finally:
                shutil.rmtree(work, ignore_errors=True)
                self._spent += time.time() - self._began
                self._done += share
                self._began = self._now = 0.0

    def _album(self, l, files, folder, title, work, along):
        c = self.choice["album"]
        tmp = os.path.join(work, "page.html")
        info = htmlpack.pack_photos(files, tmp, title, width=min(c["width"] or 1 << 20, htmlpack.ALBUM_MAX_WIDTH),
                                    quality=c["quality"], progress=along, places_too=bool(c["map"]),
                                    guesses={p: it.near for it, p in zip(l, files) if it.near} if c["guess"] else None)
        chk = htmlpack.verify(tmp, info)
        if not chk["ok"]:
            raise Refused(chk["problem"])
        out = free_path(folder, safe(title), ".html", ".gpx") + ".html"
        shutil.move(tmp, out)
        gpx = htmlpack.write_gpx(info, out)
        engine.log_event({"event": "album", "status": "done", "time": _now(), "photos": info["pieces"], "output": out,
                          "output_size": os.path.getsize(out), "on_map": len(info["places"]), "estimated": info["guessed"]})
        for why in info["skipped"]:
            name = next((n for n in map(os.path.basename, files) if why.startswith(n)), "")
            self.bad.append({"name": name or "One photo", "reason": "it " + why[len(name):].strip() if name else plain(why)})
        n, guessed = info["pieces"], info["guessed"]
        m = len(info["places"]) + guessed
        say = "One web page with %d photo%s" % (n, "" if n == 1 else "s")
        say += "" if not m else " and a map" if m == n else ", %d of them on a map" % m
        say += ", %d at an estimated place" % guessed if guessed else ""
        return {"name": os.path.basename(out), "say": say + (". The %s in the GPX file next to it" % (
            "places from GPS are" if guessed else "places are") if gpx else ""),
                "size": os.path.getsize(out), "path": out}

    def _movie(self, l, files, folder, title, work, along):
        c, notes = self.choice["movie"], []
        tmp = os.path.join(work, "movie.mp4")
        frames, _enc = stills._write_movie(files, tmp, title, c["hold"], self._movie_width(), along, self.cancel, notes)
        out = free_path(folder, safe(title + OUT["movie"][1]), ".mp4") + ".mp4"
        shutil.move(tmp, out)
        engine.log_event({"event": "movie", "status": "done", "time": _now(), "photos": frames, "output": out,
                          "output_size": os.path.getsize(out)})
        return {"name": os.path.basename(out), "say": "One slideshow with %d photos, %s long" % (frames, engine._mmss(frames * c["hold"])),
                "size": os.path.getsize(out), "path": out}

    def forget(self):
        """The joined photos that waited aren't needed any more."""
        for it in self.items:
            if it.raw and it.kind == "photo":
                for what in ("page", "movie"):
                    shutil.rmtree(os.path.dirname(self.kept(it, what)), ignore_errors=True)


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def _copy(src, dst, along):
    size, n = os.path.getsize(src), 0
    with open(src, "rb") as a, open(dst, "wb") as b:
        while chunk := a.read(8 << 20):
            b.write(chunk)
            n += len(chunk)
            along(n / size)


def shrink_photo(src, out, width=0, quality=90, most=None):
    """A 360 JPEG again, no wider than `width` (0 = as it is), with its date, place and the 360 mark. most: when it gets
    no smaller than that, the photo stays as it is."""
    with Image.open(src) as im:
        exif, icc, w = im.getexif(), im.info.get("icc_profile"), im.size[0]
        if width and w > width:
            im.draft("RGB", (width, width // 2))
        im = im.convert("RGB")
        if width and im.size[0] > width:
            im = im.resize((width, width // 2), Image.LANCZOS)
        size = im.size
        im.save(out, "JPEG", quality=quality, optimize=True, **({"icc_profile": icc} if icc else {}))
    if most and size[0] == w and os.path.getsize(out) >= most:
        shutil.copyfile(src, out)
        return out
    new = Image.Exif()
    for tag, v in exif.items():
        if tag not in (0x8769, 0x8825, 0x0112, 0x0100, 0x0101, 0x0201, 0x0202):
            new[tag] = v
    t, sub = geo._exif_time(exif), exif.get_ifd(0x8769)
    if t:
        new.get_ifd(0x8769)[0x9003] = t.strftime("%Y:%m:%d %H:%M:%S")
        if sub.get(0x9011):
            new.get_ifd(0x8769)[0x9011] = sub[0x9011]
    geo.copy_gps(exif, new)
    new[0x0131] = "%s %s" % (paths.APP_NAME, paths.VERSION)
    geo.put_jpeg_meta(out, new, geo.GPANO_XMP.format(w=size[0], h=size[1]))
    with Image.open(out) as im:                                 # it can be read again
        im.draft("RGB", (512, 256))
        im.load()
    return out


def cut(src, a, b, out):
    """Seconds a to b of a video as they are, without making the pictures again: it starts at the full picture before a."""
    with av.open(src) as ic, av.open(out, "w", format="mp4") as oc:
        vs = ic.streams.video[0]
        to = {vs.index: oc.add_stream_from_template(vs)}
        for s in ic.streams.audio[:1]:
            to[s.index] = oc.add_stream_from_template(s)
        start = vs.start_time or 0
        if a > 0:
            ic.seek(int(a / vs.time_base) + start, stream=vs)
        first = None
        for pkt in ic.demux(*[ic.streams[i] for i in to]):
            if pkt.dts is None or pkt.pts is None:
                continue
            t = float(pkt.pts * pkt.time_base) - float(start * vs.time_base)
            if first is None:
                if pkt.stream.index != vs.index or not pkt.is_keyframe:
                    continue
                first = t
            if t < first - 1e-6:
                continue
            if t >= b:
                if pkt.stream.index == vs.index and float(pkt.dts * pkt.time_base) - float(start * vs.time_base) >= b:
                    break
                continue
            back = int(round((first + float(start * vs.time_base)) / pkt.time_base))
            pkt.pts, pkt.dts = pkt.pts - back, pkt.dts - back
            pkt.stream = to[pkt.stream.index]
            oc.mux(pkt)
    return out
