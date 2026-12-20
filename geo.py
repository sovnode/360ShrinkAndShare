"""Where a 360 photo or clip was taken (1.6): GPS from photos' EXIF and from Insta360 clips, for the map in
browser albums and a GPX file beside them. Light module: Pillow only.

    photo_place(path)            {"lat", "lon", "alt", "time"} from a JPEG / .insp's EXIF, or None
    clip_track(path)             [(unix time, lat, lon, alt), ...] from an Insta360 .insv's GPS record, or []
    track_at(track, unix_time)   (lat, lon, alt) on the track at that moment, or None if it is not covered
    exif_with_place(...)         a PIL Exif with date, camera and GPS, for a JPEG the app writes
    put_jpeg_meta(jpg, exif, xmp)   puts EXIF and XMP into a JPEG without re-encoding it
    write_gpx(points, path)      the places as GPX waypoints (onX, Gaia GPS, Google Earth and others import it)

An Insta360 camera records GPS only while its phone app (or GPS remote) is connected and location is allowed.
A photo then has the usual EXIF GPS tags; a clip has a GPS record (about 10 fixes a second) in the Insta360
trailer at the end of the .insv, which this module reads the way exiftool's QuickTimeStream.pl documents it.
"""
import calendar
import datetime
import html
import os
import struct

from PIL import Image

Image.MAX_IMAGE_PIXELS = None

GPANO_XMP = ('<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
             '<rdf:Description rdf:about="" xmlns:GPano="http://ns.google.com/photos/1.0/panorama/" '
             'GPano:ProjectionType="equirectangular" GPano:UsePanoramaViewer="True" '
             'GPano:FullPanoWidthPixels="{w}" GPano:FullPanoHeightPixels="{h}" '
             'GPano:CroppedAreaImageWidthPixels="{w}" GPano:CroppedAreaImageHeightPixels="{h}" '
             'GPano:CroppedAreaLeftPixels="0" GPano:CroppedAreaTopPixels="0"/></rdf:RDF></x:xmpmeta>')
XMP_HEADER = b"http://ns.adobe.com/xap/1.0/\x00"

_GPS_IFD, _EXIF_IFD = 0x8825, 0x8769
_TRAILER_MAGIC = b"8db42d694ccc418790edff439fe026bf"
_GPS_RECORD = 0x700           # in the trailer's record list; 7 in its directory table (Insta360's newer files)
_GPS_ENTRY = struct.Struct("<IIHcdcdcddd")      # time s, ?, ms, fix A/V, lat, N/S, lon, E/W, speed, track, alt
MAX_GAP = 5.0                 # seconds: a frame further than this from any GPS fix gets no place


# ------------------------------------------------------------------ photos

def _deg(v):
    try:
        d, m, s = (float(x) for x in v)
        return d + m / 60.0 + s / 3600.0
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def _exif_time(exif):
    """DateTimeOriginal (or DateTime) as naive local time, or None."""
    sub = exif.get_ifd(_EXIF_IFD)
    for v in (sub.get(0x9003), exif.get(0x0132)):
        if v:
            try:
                return datetime.datetime.strptime(str(v).strip("\x00 ")[:19], "%Y:%m:%d %H:%M:%S")
            except ValueError:
                pass
    return None


def read_exif(path):
    """-> the file's PIL Exif (empty if it has none or can't be read)."""
    try:
        with Image.open(path) as im:
            return im.getexif()
    except (OSError, ValueError, SyntaxError):
        return Image.Exif()


def photo_place(path, exif=None):
    """-> {"lat", "lon", "alt" (m or None), "time" (naive local datetime or None)} or None without GPS."""
    exif = read_exif(path) if exif is None else exif
    g = exif.get_ifd(_GPS_IFD)
    lat, lon = _deg(g.get(2)), _deg(g.get(4))
    if lat is None or lon is None or (lat == 0 and lon == 0):
        return None
    if str(g.get(1, "N")).upper().startswith("S"):
        lat = -lat
    if str(g.get(3, "E")).upper().startswith("W"):
        lon = -lon
    alt = g.get(6)
    try:
        alt = float(alt) * (-1 if g.get(5) in (1, b"\x01") else 1) if alt is not None else None
    except (TypeError, ValueError, ZeroDivisionError):
        alt = None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return {"lat": lat, "lon": lon, "alt": alt, "time": _exif_time(exif), "utc": _exif_utc(exif, g)}


def _exif_utc(exif, g=None):
    """Unix time of the picture when it is certain: GPS date and time stamps (UTC), or DateTimeOriginal with
    OffsetTimeOriginal. None otherwise (Insta360 cameras write local time only)."""
    g = exif.get_ifd(_GPS_IFD) if g is None else g
    try:
        if g.get(29) and g.get(7):
            h, m, sec = (float(x) for x in g[7])
            d = datetime.datetime.strptime(str(g[29]).strip("\x00 "), "%Y:%m:%d")
            return calendar.timegm(d.timetuple()) + h * 3600 + m * 60 + sec
    except (TypeError, ValueError, ZeroDivisionError):
        pass
    off = str(exif.get_ifd(_EXIF_IFD).get(0x9011) or "").strip("\x00 ")
    t = _exif_time(exif)
    if t and len(off) == 6 and off[0] in "+-":
        try:
            secs = (int(off[1:3]) * 3600 + int(off[4:6]) * 60) * (1 if off[0] == "+" else -1)
            return calendar.timegm(t.timetuple()) - secs
        except ValueError:
            pass
    return None


def photo_time(path, exif=None):
    exif = read_exif(path) if exif is None else exif
    return _exif_time(exif)


# ------------------------------------------------------------------ Insta360 clips

def _trailer_records(fh):
    """-> {record id: (offset in file, length)} of an Insta360 trailer, or {}."""
    fh.seek(0, 2)
    size = fh.tell()
    if size < 78:
        return {}
    fh.seek(size - 78)
    tail = fh.read(78)
    if tail[-32:] != _TRAILER_MAGIC:
        return {}
    trailer_len = struct.unpack_from("<I", tail, 38)[0]
    if not 78 <= trailer_len <= size:
        return {}
    start = size - trailer_len
    out = {}
    rid, ln = struct.unpack_from("<HI", tail, 0)
    if rid == 0 and ln and ln % 10 == 0 and ln < trailer_len:
        # newer cameras (X4 and later): a directory table of (id, size, offset from the trailer's start)
        fh.seek(size - 78 - ln)
        table = fh.read(ln)
        for k in range(0, ln, 10):
            i, sz, off = struct.unpack_from("<HII", table, k)
            if i and sz and off + sz <= trailer_len:
                out[i << 8 if i < 0x100 else i] = (start + off, sz)
        if out:
            return out
    # older ones: records back to front, each followed by its (id, length)
    end = size - 78
    while end - start > 6 and ln and end - ln >= start:
        out.setdefault(rid, (end - ln, ln))
        end -= ln
        if end - 6 < start:
            break
        fh.seek(end - 6)
        rid, ln = struct.unpack("<HI", fh.read(6))
        end -= 6
    return out


def clip_track(path):
    """-> [(unix time, lat, lon, alt), ...] in time order, valid fixes only; [] when the clip has no GPS."""
    try:
        with open(path, "rb") as fh:
            rec = _trailer_records(fh).get(_GPS_RECORD)
            if not rec:
                return []
            fh.seek(rec[0])
            data = fh.read(rec[1])
    except OSError:
        return []
    out = []
    for p in range(0, len(data) - _GPS_ENTRY.size + 1, _GPS_ENTRY.size):
        t, _, ms, fix, lat, ns, lon, ew, _speed, _track, alt = _GPS_ENTRY.unpack_from(data, p)
        if fix != b"A" or ns not in b"NS" or ew not in b"EWO":
            continue
        lat = -abs(lat) if ns == b"S" else lat
        lon = abs(lon) if ew == b"E" else -abs(lon)
        if -90 <= lat <= 90 and -180 <= lon <= 180 and (lat or lon):
            out.append((t + ms / 1000.0, lat, lon, alt))
    out.sort()
    return out


def track_at(track, when):
    """(lat, lon, alt) at unix time `when`, between the two nearest fixes; None if no fix within MAX_GAP s."""
    if not track or when is None:
        return None
    import bisect
    i = bisect.bisect_left(track, (when,))
    before = track[i - 1] if i > 0 else None
    after = track[i] if i < len(track) else None
    if before and after and after[0] - before[0] <= 2 * MAX_GAP and after[0] > before[0]:
        f = (when - before[0]) / (after[0] - before[0])
        return tuple(before[k] + f * (after[k] - before[k]) for k in (1, 2, 3))
    near = min((x for x in (before, after) if x), key=lambda x: abs(x[0] - when))
    return near[1:] if abs(near[0] - when) <= MAX_GAP else None


def camera_offset(path, start):
    """The camera's time zone in seconds (local - UTC), from an Insta360 file name, which holds the camera's local
    start time (VID_20261113_105354_...), and the clip's UTC start `start` (unix). None if it can't be told."""
    import re
    m = re.search(r"_(\d{8})_(\d{6})_", os.path.basename(path))
    if not m or start is None:
        return None
    try:
        local = datetime.datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S")
    except ValueError:
        return None
    off = calendar.timegm(local.timetuple()) - start
    q = round(off / 900.0) * 900                             # time zones are whole quarter hours
    return int(q) if abs(off - q) <= 120 and abs(q) <= 14 * 3600 else None


def unix_time(iso):
    """A video's creation_time ("2026-11-13T16:53:54.000000Z", UTC) -> unix seconds, or None."""
    if not iso:
        return None
    try:
        d = datetime.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=datetime.timezone.utc)
    return d.timestamp()


# ------------------------------------------------------------------ writing

def _rational(x, den=10000):
    from PIL.TiffImagePlugin import IFDRational
    return IFDRational(int(round(x * den)), den)


def _dms(v):
    v = abs(v)
    d = int(v)
    m = int((v - d) * 60)
    s = (v - d - m / 60.0) * 3600
    return (_rational(d, 1), _rational(m, 1), _rational(s, 1000))


def exif_with_place(source_exif=None, when=None, place=None, description=None, software=None, utc=None,
                    offset=None):
    """A new Exif for a JPEG the app writes: the camera's make and model from source_exif, the date `when`
    (naive local datetime), and GPS `place` (lat, lon, alt or None). With `utc` (unix) the GPS time stamp is
    written too, and with `offset` (seconds, local - UTC) OffsetTimeOriginal."""
    exif = Image.Exif()
    if source_exif is not None:
        for tag in (0x010F, 0x0110):                       # Make, Model
            if source_exif.get(tag):
                exif[tag] = source_exif[tag]
    if description:
        exif[0x010E] = description
    if software:
        exif[0x0131] = software
    if when:
        exif.get_ifd(_EXIF_IFD)[0x9003] = when.strftime("%Y:%m:%d %H:%M:%S")
        if offset is not None:
            exif.get_ifd(_EXIF_IFD)[0x9011] = "%s%02d:%02d" % ("+" if offset >= 0 else "-", abs(offset) // 3600,
                                                               abs(offset) % 3600 // 60)
    if place:
        lat, lon, alt = (tuple(place) + (None,))[:3]
        g = exif.get_ifd(_GPS_IFD)
        g[0] = b"\x02\x03\x00\x00"                           # GPSVersionID 2.3
        g[1], g[2] = ("N" if lat >= 0 else "S"), _dms(lat)
        g[3], g[4] = ("E" if lon >= 0 else "W"), _dms(lon)
        if alt is not None:
            g[5], g[6] = (b"\x00" if alt >= 0 else b"\x01"), _rational(abs(alt), 100)
        if utc is not None:
            d = datetime.datetime.fromtimestamp(utc, datetime.timezone.utc)
            g[29] = d.strftime("%Y:%m:%d")
            g[7] = (_rational(d.hour, 1), _rational(d.minute, 1), _rational(d.second + d.microsecond / 1e6, 1000))
    return exif


def copy_gps(source_exif, exif):
    """Copy the GPS block of source_exif into exif, as it is."""
    g = source_exif.get_ifd(_GPS_IFD)
    if g:
        dst = exif.get_ifd(_GPS_IFD)
        for k, v in g.items():
            dst[k] = v
    return exif


def put_jpeg_meta(jpg, exif=None, xmp=None):
    """Rewrite the JPEG's metadata segments in place: its own EXIF (APP1 Exif) and XMP (APP1 XMP) go, the given
    ones are written right after the start marker. The picture data is copied byte for byte (no re-encoding)."""
    with open(jpg, "rb") as f:
        data = f.read()
    if data[:2] != b"\xff\xd8":
        raise ValueError("%s is not a JPEG" % jpg)
    keep, p = [], 2
    while p + 4 <= len(data) and data[p] == 0xFF:
        marker = data[p + 1]
        if marker == 0xDA:                                   # start of scan: the rest is picture data
            break
        ln = struct.unpack(">H", data[p + 2:p + 4])[0]
        seg = data[p:p + 2 + ln]
        if not (marker == 0xE1 and (seg[4:10] == b"Exif\x00\x00" or seg[4:4 + len(XMP_HEADER)] == XMP_HEADER)):
            keep.append(seg)
        p += 2 + ln
    head = []
    if exif is not None:
        payload = exif.tobytes()
        payload = payload if payload.startswith(b"Exif\x00\x00") else b"Exif\x00\x00" + payload
        if len(payload) <= 65533:
            head.append(b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload)
    if xmp:
        payload = XMP_HEADER + (xmp.encode("utf-8") if isinstance(xmp, str) else xmp)
        head.append(b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload)
    tmp = jpg + ".meta"
    with open(tmp, "wb") as f:
        f.write(b"\xff\xd8")
        for seg in head + keep:
            f.write(seg)
        f.write(data[p:])
    os.replace(tmp, jpg)


def write_gpx(points, path, name):
    """points: [{"lat", "lon", "alt", "utc" (unix or None), "name"}]. -> path. A time is written only when it is
    known in UTC (GPX times are UTC; a camera's local time with no time zone is left out)."""
    def utc(t):
        if t is None:
            return ""
        return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<gpx version="1.1" creator="360 Shrink and Share" xmlns="http://www.topografix.com/GPX/1/1">',
             "  <metadata><name>%s</name></metadata>" % html.escape(name)]
    for p in points:
        lines.append('  <wpt lat="%.7f" lon="%.7f">' % (p["lat"], p["lon"]))
        if p.get("alt") is not None:
            lines.append("    <ele>%.1f</ele>" % p["alt"])
        if utc(p.get("utc")):
            lines.append("    <time>%s</time>" % utc(p.get("utc")))
        lines.append("    <name>%s</name>" % html.escape(p.get("name") or ""))
        lines.append("  </wpt>")
    if len(points) > 1:
        lines.append("  <trk><name>%s</name><trkseg>" % html.escape(name))
        for p in points:
            lines.append('    <trkpt lat="%.7f" lon="%.7f">%s%s</trkpt>' % (
                p["lat"], p["lon"], "<ele>%.1f</ele>" % p["alt"] if p.get("alt") is not None else "",
                "<time>%s</time>" % utc(p.get("utc")) if utc(p.get("utc")) else ""))
        lines.append("  </trkseg></trk>")
    lines.append("</gpx>")
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(tmp, path)
    return path
