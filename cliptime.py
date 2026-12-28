"""When each picture of a clip was really taken (1.7). Light module: no video imports.

A normal clip plays as fast as it was filmed. A timelapse has a picture every few seconds and a TimeShift one every
moment or so, faster and slower as it goes, and both play at 30 pictures a second: a minute to watch is an hour
outside. Insta360's cameras write down which kind a clip is and when each picture was taken, behind the pictures:

    record 0x101   the camera's data, in protocol buffers: field 26 (file group) > 1 = the kind of clip,
                   133 = the interval in ms, or 30 = the interval, in ms when 59 is set and in seconds when not,
                   24 = the first picture's time stamp
    record 0x600   one little-endian u64 for each picture: when it was taken, in ms or in us (the file doesn't say
                   which: _unit works it out)

The layout is from the messages in Insta360's own iOS kit and from exiftool's QuickTimeStream.pl.

    times = read(path, pictures, seconds, creation, track)    a Times, or None for a normal clip
    times.taken(3.2)                                           seconds after the first picture, at 3.2 s of playing
    times.start                                                when the first picture was taken (unix), or None
"""
import bisect
import math
import struct

import geo

KINDS = {2: "timelapse", 8: "timelapse", 9: "timeshift", 21: "starlapse"}
_CAMERA, _STAMPS = 0x101, 0x600


def _varint(b, p):
    v = shift = 0
    while True:
        c = b[p]
        p += 1
        v |= (c & 127) << shift
        if c < 128:
            return v, p
        shift += 7
        if shift > 63:
            raise ValueError("not a number")


def fields(b):
    """Protocol buffers without their description: {field number: [value, ...]}, numbers as int, the rest as bytes."""
    out, p = {}, 0
    try:
        while p < len(b):
            key, p = _varint(b, p)
            n, wire = key >> 3, key & 7
            if wire == 0:
                v, p = _varint(b, p)
            elif wire in (1, 5):
                size = 8 if wire == 1 else 4
                v, p = b[p:p + size], p + size
            elif wire == 2:
                size, p = _varint(b, p)
                v, p = b[p:p + size], p + size
            else:
                break
            out.setdefault(n, []).append(v)
    except (IndexError, ValueError):
        pass                                            # what was read up to there is still good
    return out


def _number(f, n):
    v = f.get(n, [0])[0]
    return v if isinstance(v, int) else 0


class Times:
    """When the pictures of a sped-up clip were taken. at: seconds after the first one, for every picture."""

    def __init__(self, kind, at, seconds, known):
        self.kind, self.at, self.seconds, self.known = kind, at, float(seconds), known
        steps = [b - a for a, b in zip(at, at[1:])]
        self.steps = sorted(steps) or [self.seconds]
        self.real = at[-1] + (steps[-1] if steps else self.seconds)      # the last picture stands for a while, too
        self.start = None

    @property
    def pictures(self):
        return len(self.at)

    @property
    def speed(self):
        """How many times faster than life it plays."""
        return self.real / self.seconds if self.seconds else 1.0

    def index(self, t):
        """The picture that's on screen at t seconds of playing. A picture's own start may be a little off."""
        return min(len(self.at) - 1, max(0, int(t / self.seconds * len(self.at) + 0.25)))

    def taken(self, t):
        return self.at[self.index(t)]

    def flow(self, t):
        """Like taken, but between two pictures it's between their times."""
        x = min(max(t / self.seconds, 0.0), 1.0) * len(self.at)
        i = int(x)
        if i >= len(self.at):
            return self.real
        after = self.at[i + 1] if i + 1 < len(self.at) else self.real
        return self.at[i] + (x - i) * (after - self.at[i])

    def shown(self, real):
        """The other way: at how many seconds of playing the picture nearest to this moment comes."""
        i = bisect.bisect_left(self.at, real)
        if i and (i == len(self.at) or real - self.at[i - 1] <= self.at[i] - real):
            i -= 1
        return i * self.seconds / len(self.at)

    def between(self):
        """How far the pictures are apart: (short, long), leaving out the odd ones."""
        s = self.steps
        return s[len(s) // 20], s[len(s) - 1 - len(s) // 20]

    def gap(self):
        """How far from a GPS point a picture may be and still get a place."""
        return max(geo.MAX_GAP, min(1.5 * self.between()[1], 60.0))

    def public(self):
        """For `probe --json`: plain values, without the time of every single picture."""
        a, b = self.between()
        return {"kind": self.kind, "pictures": self.pictures, "real_seconds": round(self.real, 3), "speed": round(self.speed, 2),
                "seconds_apart": [round(a, 3), round(b, 3)], "start": self.start, "known_from": self.known or None}


def _unit(step, kind, interval, pictures, track, fps):
    """Seconds in one count of the time stamps (step: the usual distance between two of them): 1/1000 or 1/1000000.
    The interval that's written down says it, or else how long the GPS went on, or else what's likely."""
    ms, us = step / 1e3, step / 1e6
    if interval:
        want = interval
    elif len(track) > 1 and track[-1][0] - track[0][0] > 20:
        want = (track[-1][0] - track[0][0]) / pictures
    elif kind == "timeshift" or not kind:
        want = 8.0 / fps                                  # a TimeShift is 2 to 60 times faster than life
    else:
        want = 5.0
    return 1e-3 if abs(math.log(ms / want)) <= abs(math.log(us / want)) else 1e-6


def _stamps(data, first):
    n = len(data) // 8
    v = list(struct.unpack("<%dQ" % n, data[:n * 8]))
    if first and first in v:                              # pictures from before the clip's first one
        v = v[v.index(first):]
    return v


def _fit(v, pictures):
    """One time for each picture. A camera may write down a few more or fewer than there are pictures."""
    if len(v) >= pictures:
        return v[:pictures]
    if len(v) < 2 or len(v) < 0.9 * pictures:
        return None
    k = (len(v) - 1) / float(pictures - 1)
    out = []
    for n in range(pictures):
        i = min(int(n * k), len(v) - 2)
        out.append(v[i] + (n * k - i) * (v[i + 1] - v[i]))
    return out


def read(path, pictures, seconds, creation=None, track=()):
    """-> Times for a timelapse, a TimeShift or a starlapse, None for any other clip. creation: the clip's
    creation time (unix), track: its GPS points (geo.clip_track)."""
    if not pictures or pictures < 2 or not seconds:
        return None
    try:
        with open(path, "rb") as fh:
            rec = geo._trailer_records(fh)
            blob = {}
            for n in (_CAMERA, _STAMPS):
                if n in rec:
                    fh.seek(rec[n][0])
                    blob[n] = fh.read(rec[n][1])
    except (OSError, struct.error):
        return None
    f = fields(blob.get(_CAMERA, b""))
    group = f.get(26, [b""])[0]
    kind = KINDS.get(_number(fields(group), 1)) if isinstance(group, bytes) else None
    interval = _number(f, 133) / 1e3 or _number(f, 30) / (1e3 if _number(f, 59) else 1.0)
    fps = pictures / float(seconds)
    v = _stamps(blob.get(_STAMPS, b""), _number(f, 24))
    v = _fit(v, pictures)
    at = None
    if v and v[-1] > v[0] and all(b >= a for a, b in zip(v, v[1:])):
        steps = sorted(b - a for a, b in zip(v, v[1:]))
        step = steps[len(steps) // 2] or (v[-1] - v[0]) / float(len(v) - 1)
        if not kind and min(abs(step * u * fps - 1) for u in (1e-3, 1e-6)) < 0.25:
            return None                                   # it plays as fast as it was filmed
        unit = _unit(step, kind, interval, pictures, track, fps)
        at = [(x - v[0]) * unit for x in v]
        if not kind:                                      # an older camera that doesn't say what it is
            if at[-1] < 1.5 * seconds:
                return None
            kind = "timelapse"
    if not kind:
        return None
    known = "each"
    if at is None and interval:
        at, known = [n * interval for n in range(pictures)], "interval"
    elif at is None and len(track) > 1 and track[-1][0] - track[0][0] > 1.5 * seconds:
        at, known = [n * (track[-1][0] - track[0][0]) / pictures for n in range(pictures)], "gps"
    elif at is None:
        at, known = [n / fps for n in range(pictures)], ""
    t = Times(kind, at, seconds, known)
    t.start = _start(path, creation, t.real, track)
    return t


def _start(path, creation, real, track):
    """When the first picture was taken. The creation time of a clip should be its start; if a camera writes down the
    end instead, the time in the file's name gives it away, or else the GPS points do."""
    if creation is None:
        return None
    both = [creation, creation - real]
    named = [s for s in both if geo.camera_offset(path, s) is not None]
    if len(named) == 1:
        return named[0]
    if track:
        inside = [sum(1 for p in track if s - 5 <= p[0] <= s + real + 5) for s in both]
        return both[1] if inside[1] > 1.2 * inside[0] else both[0]
    return creation
