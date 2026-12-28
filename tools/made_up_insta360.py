"""Made-up Insta360 files for tests (macOS): raw clips and photos as the cameras write them, of a scene that is drawn
here, with a made-up serial number and no place. With them the real stitcher can be checked without anyone's own clips:
what it makes is compared with what the lenses "saw".

    view = scene(1920)
    film("a.insv", [both(view, 960)])                      a camera that puts both lenses into one picture
    film("b.insv", lenses(view, 960), kind=UNKNOWN)        one with a track for each lens, that no SDK knows
    difference(first_picture("a stitched.mp4"), view)      -> (about 8, True) when it's stitched right
    film("c.insv", [both(view, 960)], lapse=timeshift(48), gps=walk(START, 60))      a TimeShift, with GPS points

How the part behind the pictures is laid out is from github.com/AdrianEddy/telemetry-parser.
"""
import datetime
import itertools
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import paths  # noqa: E402
paths.add_pylib()
import av  # noqa: E402
import geo  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

EDGE = math.tan(math.radians(50))          # each lens sees 100 degrees to all sides: how far out that is in its picture
KNOWN, UNKNOWN = 113, 250                  # kinds of lenses; the SDK has no entry for the second number


def scene(w):
    """All around the camera: every direction looks different, and the sky isn't the ground."""
    h = w // 2
    a = np.empty((h, w, 3), np.uint8)
    a[..., 0], a[..., 1], a[..., 2] = np.linspace(60, 200, w), np.linspace(190, 60, h)[:, None], 120
    im, rng = Image.fromarray(a), np.random.default_rng(4)
    d = ImageDraw.Draw(im)
    for n in range(0, w, w // 24):
        d.line([(n, 0), (n, h)], fill=(235, 235, 235), width=max(2, w // 960))
        d.line([(0, n), (w, n)], fill=(235, 235, 235), width=max(2, w // 960))
    for _ in range(70):
        x, y, r = rng.integers(0, w), rng.integers(h // 8, h - h // 8), rng.integers(w // 160, w // 32)
        d.ellipse([x - r, y - r, x + r, y + r], fill=tuple(int(c) for c in rng.integers(20, 255, 3)))
    return np.asarray(im)


def _look(view, d):
    """What's there in these directions (x, y and up)."""
    h, w = view.shape[:2]
    around, up = np.arctan2(d[..., 1], d[..., 0]), np.arcsin(np.clip(d[..., 2], -1, 1))
    return view[np.clip(((0.5 - up / np.pi) * h).astype(int), 0, h - 1),
                ((around / (2 * np.pi) + 0.5) * w).astype(int) % w]


def lenses(view, size):
    """The round pictures of the front and the back lens."""
    f, (y, x) = size / 2 * 0.97 / EDGE, np.mgrid[0:size, 0:size].astype(np.float32)
    u, v = (x - size / 2) / f, (y - size / 2) / f
    q = u * u + v * v
    right, down, ahead = 2 * u / (1 + q), 2 * v / (1 + q), (1 - q) / (1 + q)
    out = []
    for way in (1, -1):                                  # the back lens looks the other way
        a = _look(view, np.stack([ahead * way, -right * way, -down], -1))
        a[q > EDGE ** 2] = 0
        out.append(np.ascontiguousarray(a))
    return out


def both(view, size):
    return np.hstack(lenses(view, size))


def difference(got, view):
    """-> (how far a stitched picture is from the scene, out of 255; is it the right way up). Which way is ahead
    doesn't matter. Stitched right it is about 8 off, two round pictures are about 60 off."""
    w, h = 360, 180
    a = np.asarray(Image.fromarray(got).resize((w, h))).astype(int)
    up, around = np.pi * (0.5 - (np.arange(h) + 0.5) / h)[:, None], 2 * np.pi * ((np.arange(w) + 0.5) / w - 0.5)[None]
    d = np.stack(np.broadcast_arrays(np.cos(up) * np.cos(around), np.cos(up) * np.sin(around), np.sin(up)), -1)
    small = np.asarray(Image.fromarray(view).resize((1440, 720)))
    ways = [(o, s) for o in itertools.permutations(range(3)) for s in itertools.product((1, -1), repeat=3)]
    off, order, signs = min((float(np.abs(_look(small, d[..., o] * s).astype(int) - a).mean()), o, s) for o, s in ways)
    return off, order[2] == 2 and signs[2] == 1


def first_picture(path):
    if path.lower().endswith(".jpg"):
        with Image.open(path) as im:
            return np.asarray(im.convert("RGB"))
    with av.open(path) as c:
        return next(c.decode(video=0)).to_ndarray(format="rgb24")


# ---- the part behind the pictures: fields as in protocol buffers

def _number(v):
    out = b""
    while v > 127:
        out += bytes([v & 127 | 128])
        v >>= 7
    return out + bytes([v])


def _int(n, v):
    return _number(n << 3) + _number(v)


def _real(n, v):
    return _number(n << 3 | 1) + struct.pack("<d", v)


def _text(n, s):
    s = s if isinstance(s, bytes) else s.encode()
    return _number(n << 3 | 2) + _number(len(s)) + s


START = 1782032400                         # a made-up moment (unix), and a made-up place in the sea far from any land
PLACE = (-48.875, -123.375)


def timelapse(pictures, every=5.0, stamps=True):
    """A picture every so many seconds. stamps: also write down when each was taken, or only the interval."""
    return {"kind": 2, "at": [n * every for n in range(pictures)], "every": every, "stamps": stamps, "unit": 1000}


def timeshift(pictures, unit=1000000):
    """Now faster, now slower: the pictures are 0.2 to 2 seconds apart, and no interval is written down."""
    at, t = [], 0.0
    for n in range(pictures):
        at.append(t)
        t += 1.1 - 0.9 * math.cos(2 * math.pi * n / pictures)
    return {"kind": 9, "at": at, "every": 0, "stamps": True, "unit": unit}


def walk(start, seconds, every=1.0):
    """GPS points of a walk due north from the made-up place, 0.00001 degrees a second."""
    return [(start + n * every, PLACE[0] + 1e-5 * n * every, PLACE[1], 5.0) for n in range(int(seconds / every) + 1)]


def _camera(size, seconds, fps, kind, tracks, lapse=None):
    """The camera, and where the lenses are in the picture (written down twice: the older and the newer way)."""
    r, f = size / 2 * 0.97, size / 2 * 0.97 / EDGE
    old, new = ["2"], ["2"]
    for side in (0, 1):
        x, y = size * (side + 0.5), size / 2
        old += ["%.3f" % n for n in (r, x, y, 0, 0, 90)]
        new += ["%.3f" % n for n in (1, f, f, x, y, 0, 0, 90, 0, 0, 0, 0, 0, 0, 0, 0)]
        new += ["%d" % n for n in (size * 2, size, kind)]
    old = "_".join(old + ["%d" % n for n in (size * 2, size, 4 << 8 | kind)])
    new = "_".join(new + ["%d" % (3 << 16 | 4 << 8)])
    return (_text(1, "MADEUP000001") + _text(2, "Insta360 X5") + _text(3, "v1.0.00_build1") + _text(4, "insv")
            + _text(5, old) + _int(10, int(seconds)) + _text(17, old) + _text(19, _int(1, size * 2) + _int(2, size))
            + _int(20, fps) + _int(24, 0) + _real(25, 0.0) + _real(28, 0.0) + _int(29, 1) + _text(54, new)
            + _text(56, new) + (_int(79, 2) + _int(80, 2) if tracks == 2 else b"")
            + (_text(26, _int(1, lapse["kind"])) + (_int(133, int(lapse["every"] * 1000)) if lapse["every"] else b"")
               if lapse else b""))


def _sign(path, size, seconds, fps, kind, tracks, lapse=None, gps=()):
    """Add what a camera keeps behind the pictures: what the motion sensor felt (held upright), and the camera."""
    felt = b"".join(struct.pack("<Q6d", ms, -1.0, 0, 0, 0, 0, 0) for ms in range(0, int(seconds * 1000) + 500, 2))
    body, table = b"", b""
    parts = [(3, 0, felt), (1, 1, _camera(size, seconds, fps, kind, tracks, lapse))]
    if lapse and lapse["stamps"]:
        parts.append((6, 0, b"".join(struct.pack("<Q", int(round((100 + t) * lapse["unit"]))) for t in lapse["at"])))
    if gps:
        parts.append((7, 0, b"".join(geo._GPS_ENTRY.pack(
            int(t), 0, int(round(t % 1 * 1000)), b"A", abs(lat), b"N" if lat >= 0 else b"S", abs(lon),
            b"E" if lon >= 0 else b"W", 1.0, 0.0, alt) for t, lat, lon, alt in gps)))
    for number, form, data in parts:
        table += struct.pack("<BBII", number, form, len(data), len(body))
        body += data + struct.pack("<BBI", form, number, len(data))
    body += table + struct.pack("<BBI", 0, 0, len(table))
    with open(path, "ab") as f:                          # the last 6 bytes of the table are part of the closing 78
        f.write(body + bytes(32) + struct.pack("<II", len(body) - 6 + 78, 3) + geo._TRAILER_MAGIC)


def film(path, pictures, seconds=1, fps=24, kind=KNOWN, lapse=None, gps=(), start=None):
    """A clip of a camera that stands still, with a track for each of these pictures. Like a camera's, its pictures only
    look back (no B-frames): with others, Insta360's SDK for Windows never ends. lapse: timelapse(...) or
    timeshift(...), and the clip gets as many pictures as that. gps: from walk(...). start: when it began (unix)."""
    if lapse:
        fps, seconds = 30, len(lapse["at"]) / 30.0
    with av.open(path, "w", format="mp4") as c:
        if start is not None:
            c.metadata["creation_time"] = datetime.datetime.fromtimestamp(start, datetime.timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%S.000000Z")
        tracks = []
        for p in pictures:
            st = c.add_stream("libx265", rate=fps, options={"preset": "ultrafast", "crf": "20",
                                                            "x265-params": "log-level=error:keyint=%d:bframes=0" % fps})
            cc = st.codec_context
            cc.height, cc.width, cc.pix_fmt = p.shape[0], p.shape[1], "yuv420p"
            tracks.append((st, av.VideoFrame.from_ndarray(p, "rgb24").reformat(format="yuv420p")))
        for n in range(int(round(seconds * fps))):
            for st, frame in tracks:
                frame.pts = n
                c.mux(st.encode(frame))
        for st, _ in tracks:
            c.mux(st.encode(None))
    _sign(path, pictures[0].shape[0], seconds, fps, kind, len(pictures), lapse, gps)
    return path


def photo(path, picture, kind=KNOWN):
    Image.fromarray(picture).save(path, "JPEG", quality=92)
    _sign(path, picture.shape[0], 0, 24, kind, 1)
    return path
