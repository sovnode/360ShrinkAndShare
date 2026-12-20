"""360 stills (1.6): a set of 360 photos, such as a camera's interval shooting, made into a browser album (with a
map when the photos have GPS) and/or a 360 slideshow movie.

The photos can be Insta360 originals (.insp, stitched here by the Insta360 SDK, Mac only for now) or 360 JPEGs
(2:1 equirectangular, from any camera or app). They are put in the order they were taken (EXIF date, then name).

    collect(paths)                         the photos in files and folders, in shooting order
    make(photos, out_dir, ...)             -> result dict; writes the album (.html + .gpx) and / or the movie (.mp4)

Nothing is written beside the originals unless out_dir is their folder, and nothing is ever overwritten.
"""
import datetime
import os
import re
import shutil
import tempfile
import time
from fractions import Fraction

import paths

paths.add_pylib()

import av                    # noqa: E402
from PIL import Image        # noqa: E402

import engine                # noqa: E402
import geo                   # noqa: E402
import htmlpack              # noqa: E402
import insta360              # noqa: E402
import mp4meta               # noqa: E402
import presets as presetlib  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
PHOTO_IN = (".insp", ".jpg", ".jpeg")
MOVIE_WIDTH = 7680                 # 8K: what VLC and the Apple / NVIDIA HEVC encoders all handle
HOLD = 2.0                         # seconds each photo is shown in the movie
_OWN_OUTPUT = re.compile(r"\((360 album|360 slideshow)[^)]*\)", re.I)


class Cancelled(Exception):
    pass


def _is_photo(path):
    name = os.path.basename(path)
    return (name.lower().endswith(PHOTO_IN) and not name.startswith(".")
            and not _OWN_OUTPUT.search(name) and not insta360.is_second_lens(path))


def collect(items):
    """Files and folders (each folder's own files, not its subfolders) -> photo paths in shooting order."""
    found = []
    for it in items:
        it = os.path.abspath(it)
        if os.path.isdir(it):
            found += [os.path.join(it, f) for f in os.listdir(it) if _is_photo(os.path.join(it, f))]
        elif _is_photo(it):
            found.append(it)
    found = list(dict.fromkeys(found))

    def key(p):
        t = geo.photo_time(p)
        return (t or datetime.datetime.max, os.path.basename(p).lower())
    return sorted(found, key=key)


def default_title(photos):
    t = geo.photo_time(photos[0]) if photos else None
    folder = os.path.basename(os.path.dirname(photos[0])) if photos else ""
    if t:
        return "360 photos %s" % t.strftime("%Y-%m-%d %H-%M")
    return "360 photos %s" % folder if folder else "360 photos"


def _unique(path):
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(path)
    k = 2
    while os.path.exists("%s %d%s" % (stem, k, ext)):
        k += 1
    return "%s %d%s" % (stem, k, ext)


def _prepare(photos, work, keep_dir, progress, cancel, notes):
    """-> 360 JPEG paths in order: .insp stitched into work (or keep_dir), JPEGs used where they are."""
    out = []
    for n, src in enumerate(photos):
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        name = os.path.basename(src)
        if progress:
            progress(n / float(len(photos)), "photo %d of %d: %s" % (n + 1, len(photos), name))
        if src.lower().endswith(".insp"):
            dest = os.path.join(keep_dir or work, os.path.splitext(name)[0] + " 360.jpg")
            if keep_dir and os.path.exists(dest):
                out.append(dest)                    # stitched by an earlier run
                continue
            try:
                insta360.stitch_photo(src, dest)
            except RuntimeError as e:
                notes.append("%s left out: %s" % (name, e))
                continue
            out.append(dest)
        else:
            try:
                with Image.open(src) as im:
                    w, h = im.size
            except OSError as e:
                notes.append("%s left out: %s" % (name, e))
                continue
            if w < 1000 or abs(w - 2 * h) > max(8, w // 100):
                notes.append("%s left out: %dx%d is not a 360 photo (twice as wide as high)" % (name, w, h))
                continue
            out.append(src)
    return out


def _movie_preset(hold):
    return presetlib.normalize({"name": "360 photos slideshow", "output": "video", "timing": "hold",
                                "hold": hold, "codec": "hevc", "crf": 32, "encoder": "auto", "keyframe_every": 1,
                                "audio": "none"})


class _Pick:
    def __init__(self, frame, t):
        self.frame, self.t, self.window = frame, t, 0


def _frame(path, width, height):
    with Image.open(path) as im:
        if im.size[0] > width:
            im.draft("RGB", (width, height))                 # JPEG: decode at 1/2, 1/4 ... when that is enough
        im = im.convert("RGB")
        if im.size != (width, height):
            im = im.resize((width, height), Image.LANCZOS)
    return av.VideoFrame.from_image(im)


def _write_movie(jpgs, out, title, hold, width, progress, cancel, notes):
    """-> (frames, encoder used). One frame per photo, each lasting `hold` s, a chapter per photo, 360 tags."""
    p = _movie_preset(hold)
    with Image.open(jpgs[0]) as im:
        width = min(width, im.size[0])
    width -= width % 2
    height = width // 2
    plan, plan_notes = engine.encoder_plan(p, width, height)
    tries = [e for e in plan[:-1] if engine.gpu_available(e, width, height)[0]] + [plan[-1]]
    last = None
    for enc in tries:
        try:
            if os.path.exists(out):
                os.remove(out)
            oc = av.open(out, "w", format="mp4", options={"movflags": "+disable_chpl"})
            try:
                vst, pix = engine._video_stream(oc, p, width, height, enc)
                oc.metadata["title"] = title
                oc.metadata["comment"] = "%s %s: %d 360 photos, %s s each; encoder %s" % (
                    paths.APP_NAME, paths.VERSION, len(jpgs), presetlib.fmt_num(hold), enc)
                writer = engine._VideoWriter(oc, vst, p, width, height, width, pix)
                labels = []
                for n, jpg in enumerate(jpgs):
                    if cancel is not None and cancel.is_set():
                        raise Cancelled()
                    if progress:
                        progress(n / float(len(jpgs)), "movie: photo %d of %d" % (n + 1, len(jpgs)))
                    writer.add(_Pick(_frame(jpg, width, height), n * hold))
                    t = geo.photo_time(jpg)
                    labels.append(t.strftime("%H:%M:%S") if t else os.path.splitext(os.path.basename(jpg))[0])
                end_ms = writer.fed[-1] + int(round(hold * 1000))
                writer.close(end_ms)
                chapters = []
                for i, ms in enumerate(writer.fed):
                    stop = writer.fed[i + 1] if i + 1 < len(writer.fed) else end_ms
                    chapters.append({"id": i + 1, "start": ms, "end": stop, "time_base": Fraction(1, 1000),
                                     "metadata": {"title": "%d  %s" % (i + 1, labels[i])}})
                oc.set_chapters(chapters)
                frames = writer.count
            finally:
                oc.close()
            mp4meta.inject_spherical(out, stereo="mono", software=paths.APP_NAME)
            check = engine.verify_output(out, p, frames, {})
            if not check["ok"]:
                raise RuntimeError("check failed: " + check["problem"])
            notes.extend(plan_notes)
            return frames, enc
        except Cancelled:
            raise
        except Exception as e:  # noqa: BLE001 - a GPU encoder that fails is retried on the next / the CPU
            last = e
            if enc != tries[-1]:
                notes.append("the %s run failed (%s) and was redone" % (engine.ENCODER_LABELS.get(enc, enc),
                                                                        engine._short(e)))
    raise last


def make(photos, out_dir, title=None, album=True, movie=False, hold=HOLD, movie_width=MOVIE_WIDTH,
         keep_stitched=False, progress=None, cancel=None):
    """photos: from collect(). -> result dict (also logged): status, message, outputs, notes."""
    started = time.time()
    photos = list(photos)
    title = title or default_title(photos)
    res = {"event": "photos", "time": datetime.datetime.now().isoformat(timespec="seconds"), "title": title,
           "sources": len(photos), "first": photos[0] if photos else None, "album": album, "movie": movie,
           "hold": hold, "status": None, "message": "", "outputs": [], "notes": []}
    notes = res["notes"]

    def finish(status, message):
        res["status"], res["message"], res["elapsed"] = status, message, round(time.time() - started, 1)
        engine.log_event(res)
        return res

    if not photos:
        return finish("failed", "no 360 photos (.insp, .jpg) were found")
    if not (album or movie):
        return finish("failed", "nothing to make: choose the album, the movie or both")
    out_dir = os.path.abspath(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    paths.ensure_dirs()
    work = tempfile.mkdtemp(prefix="photos-", dir=paths.WORK_DIR)
    keep_dir = None
    if keep_stitched and any(p.lower().endswith(".insp") for p in photos):
        keep_dir = _unique(os.path.join(out_dir, "%s (360 photos)" % title))
        os.makedirs(keep_dir)
    share_prep = 0.6 if any(p.lower().endswith(".insp") for p in photos) else 0.1
    share_album = (1 - share_prep) * (0.4 if movie else 1.0)

    def stage(a, b):
        return (lambda f, t: progress(a + (b - a) * f, t)) if progress else None
    try:
        jpgs = _prepare(photos, work, keep_dir, stage(0.0, share_prep), cancel, notes)
        if not jpgs:
            return finish("failed", "none of the %d photos could be used: %s" % (len(photos), notes[0]))
        made = []
        if album:
            page = _unique(os.path.join(out_dir, "%s (360 album).html" % title))
            tmp = os.path.join(work, "album.html")
            info = htmlpack.pack_photos(jpgs, tmp, title, width=htmlpack.ALBUM_MAX_WIDTH,
                                        progress=stage(share_prep, share_prep + share_album))
            chk = htmlpack.verify(tmp, info)
            if not chk["ok"]:
                raise RuntimeError("browser page check failed: " + chk["problem"])
            shutil.move(tmp, page)
            res["outputs"].append(page)
            gpx = htmlpack.write_gpx(info, page)
            if gpx:
                res["outputs"].append(gpx)
            res["on_map"] = len(info["places"])
            made.append("an album of %d photos (%s, %d on the map)" % (
                info["pieces"], engine.human(os.path.getsize(page)), len(info["places"])))
        if movie:
            mp4 = _unique(os.path.join(out_dir, "%s (360 slideshow %ss).mp4" % (title, presetlib.fmt_num(hold))))
            tmp = os.path.join(work, "movie.mp4")
            frames, enc = _write_movie(jpgs, tmp, title, hold, movie_width,
                                       stage(share_prep + share_album, 1.0), cancel, notes)
            shutil.move(tmp, mp4)
            res["outputs"].append(mp4)
            res["encoder"] = enc
            made.append("a %s slideshow movie (%s, %s)" % (engine._mmss(frames * hold), engine.human(
                os.path.getsize(mp4)), engine.ENCODER_LABELS.get(enc, enc)))
        if keep_dir:
            res["outputs"].append(keep_dir)
            made.append("the stitched photos in a folder")
        left = len(photos) - len(jpgs)
        msg = "made " + " and ".join(made) + (" (%d photo%s left out)" % (left, "" if left == 1 else "s") if left else "")
        return finish("done", msg)
    except Cancelled:
        return finish("cancelled", "stopped by the user")
    except Exception as e:  # noqa: BLE001 - reported to the user and logged
        return finish("failed", engine._short(e) if hasattr(engine, "_short") else str(e))
    finally:
        shutil.rmtree(work, ignore_errors=True)
