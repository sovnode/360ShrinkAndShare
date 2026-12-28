"""Insta360 camera clips (.insv) straight from the camera, without Insta360 Studio. Light module: no video imports.

When Insta360's Media SDK is on this PC, an .insv clip is stitched to an 8K 360 video (8-bit H.265, optical-flow
stitching, stabilisation on, sound kept) and that video then goes through the chosen preset like any export.
The stitched video is built in the work folder and deleted afterwards unless it is asked for.

The SDK is Insta360's, under their developer agreement: it is not part of this app or its package. Where it is:
  1. the V360_INSTA360_SDK environment variable (the folder holding MediaSDKTest.exe), if set;
  2. "insta360_sdk" in install.json;
  3. <data folder>\\insta360-sdk\\MediaSDK\\bin.
Without it, .insv clips are listed as camera originals to export from Insta360 Studio first, as before 1.4.

macOS (1.5): Insta360's desktop SDK is Windows / Ubuntu only. tools/make_mac_insta360.py builds 'ins-stitch' from
the media part of Insta360's iOS SDK (INSCoreMedia, run through Mac Catalyst) into <data folder>/insta360-sdk/mac
(or V360_INSTA360_SDK). It takes the same settings, except deflicker, defringe and colour grading, which that SDK's
exporter does not have; "template" stitching becomes dynamic stitching there, and the stitch is always 10-bit H.265
(that SDK writes 8-bit as H.264, 3 times slower at 8K).

Measured on a laptop (4 GB NVIDIA GPU, 8K X6 clips): the stitch takes about 2.9 times the clip's length and
needs about 3 GB of free graphics memory; with less (another 3D program open) it ran about 4 times slower.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time

import paths

IS_MAC = sys.platform == "darwin"
SDK_DIR = os.path.expanduser(os.path.expandvars(
    os.environ.get("V360_INSTA360_SDK") or paths.INSTALL.get("insta360_sdk")
    or os.path.join(paths.DATA_DIR, "insta360-sdk", *(("mac",) if IS_MAC else ("MediaSDK", "bin")))))
# Windows: Insta360's MediaSDKTest.exe; macOS: ins-stitch, built by tools/make_mac_insta360.py from the iOS SDK
EXE = os.path.join(SDK_DIR, "ins-stitch" if IS_MAC else "MediaSDKTest.exe" if os.name == "nt" else "MediaSDKTest")
SIZE = (7680, 3840)                       # the SDK's own default is 1920x960, so the size is always given
STITCH_X = 2.0 if IS_MAC else 3.5         # minutes of optical-flow stitching per minute of 8K clip: a laptop
                                          # with a 4 GB NVIDIA GPU (2026-12-14); Mac: ins-stitch on an M1 Pro, AI
                                          # stitch 34 s for a 16.3 s X6 clip (2026-12-15)
NEED_MIB = 3000                           # free graphics memory the 8K stitch needs to run at full speed
LONG_MINUTES = 30                         # over this, suggest the MacBook (Insta360 Studio there is much faster)
SDK_LOG_DIR = os.path.join(paths.LOG_DIR, "insta360-sdk")
NO_WINDOW = 0x08000000 if os.name == "nt" else 0       # creationflags: Windows only
_PROGRESS = re.compile(r"process = (\d+)%")
_MAC_PROGRESS = re.compile(r"^progress ([0-9.]+)")                     # ins-stitch: "progress 0.375"
_SDK_CHATTER = re.compile(r"^(?:plane render out:)+")    # AI stitch: the SDK prints this with no newline, so it
                                                          # lands in front of ins-stitch's own "progress"/"error" lines
_LENS = re.compile(r"_(00|10)_(\d+)$")
ASIDE = " aside"                           # ins-stitch keeps its scratch files in "<output> aside" while it runs
COMPLAINS = 20_000_000                     # bytes of errors: with pictures it can't read, the Windows SDK writes the
                                           # same error for ever, 50 MB a minute, and never ends (1.7)


SETTINGS_FILE = os.path.join(paths.DATA_DIR, "insta360.json")
STITCH_TYPES = ("template", "optflow", "dynamicstitch", "aistitch")
# Lens guards and cases change how the lenses see; "auto" reads it from the clip (the SDK's own default is "none").
ACCESSORIES = {"auto": -1, "none": 0, "invisible dive case (air)": 9, "invisible dive case (water)": 10,
               "lens guard A (plastic)": 11, "lens guard S (glass)": 12}
GRADING = ("exposure", "highlights", "shadows", "contrast", "brightness", "blackpoint", "saturation", "vibrance",
           "warmth", "tint", "definition")
# What each setting does, in the words of Insta360's SDK notes; shown in the window and by 'shrink360.py sdk'.
HELP = {
    "stitch_type": "template = fastest, fixed seams; optflow = optical-flow seams; dynamicstitch = flow worked out "
                   "per frame, for moving scenes; aistitch = AI seams, highest quality, slowest",
    "accessory": "lens guard or case on the camera: auto reads it from the clip",
    "stabilize": "FlowState stabilisation (gyro); off leaves the horizon tilting with the camera",
    "direction_lock": "keep the view pointing one way instead of following the camera's heading",
    "stitch_fusion": "blends the exposure of the two lenses across the seam (not with template)",
    "denoise": "removes sensor noise", "colorplus": "AI colour enhancement",
    "deflicker": "removes flicker from mains-powered lights", "defringe": "removes purple fringes on bright edges",
    "ten_bit": "10-bit stitch (the 12 fps video is 8-bit either way)",
    "bitrate_mbps": "bitrate of the stitch; 0 = the camera's own (about 60 Mbps at 8K)",
}
# stitch_type aistitch: the user's choice after the 2026-12-14 evaluation
DEFAULTS = {"stitch_type": "aistitch", "accessory": "auto", "stabilize": True, "direction_lock": False,
            "stitch_fusion": False, "denoise": False, "colorplus": False, "deflicker": False, "defringe": False,
            "ten_bit": False, "bitrate_mbps": 0}
DEFAULTS.update({g: 0 for g in GRADING})


def _value(key, value):
    """A setting checked and turned into its type; raises ValueError."""
    if key not in DEFAULTS:
        raise ValueError("unknown Insta360 setting '%s' (known: %s)" % (key, ", ".join(DEFAULTS)))
    d = DEFAULTS[key]
    if isinstance(d, bool):
        if isinstance(value, str):
            if value.lower() not in ("1", "0", "true", "false", "on", "off", "yes", "no"):
                raise ValueError("%s must be on or off" % key)
            return value.lower() in ("1", "true", "on", "yes")
        return bool(value)
    if key == "stitch_type":
        if value not in STITCH_TYPES:
            raise ValueError("stitch_type must be one of %s" % ", ".join(STITCH_TYPES))
        return value
    if key == "accessory":
        if value not in ACCESSORIES:
            raise ValueError("accessory must be one of: %s" % ", ".join(ACCESSORIES))
        return value
    v = float(value) if key == "bitrate_mbps" else int(value)
    lo, hi = (0, 1000) if key == "bitrate_mbps" else (0, 100) if key == "definition" else (-100, 100)
    if not lo <= v <= hi:
        raise ValueError("%s must be from %s to %s" % (key, lo, hi))
    return v


def normalize(s):
    out = dict(DEFAULTS)
    for k, v in (s or {}).items():
        if k in DEFAULTS:
            try:
                out[k] = _value(k, v)
            except (ValueError, TypeError):
                pass
    return out


def load_settings():
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            return normalize(json.load(f))
    except (OSError, ValueError):
        return dict(DEFAULTS)


def save_settings(s):
    os.makedirs(os.path.dirname(SETTINGS_FILE), exist_ok=True)
    tmp = SETTINGS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(normalize(s), f, indent=2)
    os.replace(tmp, SETTINGS_FILE)


def apply_overrides(s, pairs):
    """key=value strings (command line) on top of settings s."""
    s = dict(s)
    for pair in pairs or ():
        if "=" not in pair:
            raise ValueError("expected key=value, got '%s'" % pair)
        k, v = pair.split("=", 1)
        s[k.strip()] = _value(k.strip(), v.strip())
    return s


def changed(s):
    """The settings that differ from the defaults, as 'key=value' text ('' when none)."""
    s = normalize(s)
    return ", ".join("%s=%s" % (k, s[k]) for k in DEFAULTS if s[k] != DEFAULTS[k])


def sdk_args(s):
    s = normalize(s)
    a = ["-stitch_type", s["stitch_type"], "-camera_accessory_type", str(ACCESSORIES[s["accessory"]])]
    if not s["stabilize"]:
        a.append("-disable_flowstate")
    for key, flag in (("direction_lock", "-enable_directionlock"), ("stitch_fusion", "-enable_stitchfusion"),
                      ("denoise", "-enable_denoise"), ("colorplus", "-enable_colorplus"),
                      ("deflicker", "-enable_deflicker"), ("defringe", "-enable_defringe"),
                      ("ten_bit", "-enable_10bit")):
        if s[key]:
            a.append(flag)
    if s["bitrate_mbps"]:
        a += ["-bitrate", str(int(s["bitrate_mbps"] * 1e6))]
    for g in GRADING:
        if s[g]:
            a += ["-" + g, str(s[g])]
    return a


# macOS: what ins-stitch takes for each setting (INSCoreMedia's names); lens guard / case bits are
# INSOffsetConvertOptions; "auto" leaves the SDK to read it from the clip.
MAC_STITCH = {"template": "dynamic", "optflow": "optflow", "dynamicstitch": "dynamic", "aistitch": "aiflow"}
MAC_PROTECT = {"none": 0, "invisible dive case (air)": 1 << 4, "invisible dive case (water)": 1 << 3,
               "lens guard A (plastic)": 1 << 8, "lens guard S (glass)": 1 << 7}
MAC_MISSING = ("deflicker", "defringe") + GRADING          # not in the iOS SDK's exporter: ignored on a Mac
MAC_BITRATE = 60          # Mbps when bitrate_mbps is 0: what the Windows SDK uses for an 8K stitch


def mac_model():
    """The AI-stitch model (.mlmodelc) beside ins-stitch, or None."""
    d = os.path.join(SDK_DIR, "models")
    names = sorted(n for n in os.listdir(d) if n.endswith(".mlmodelc")) if os.path.isdir(d) else []
    return os.path.join(d, names[-1]) if names else None


def mac_args(s):
    """ins-stitch options for settings s."""
    s = normalize(s)
    stitch = MAC_STITCH[s["stitch_type"]]
    model = mac_model() if stitch == "aiflow" else None
    if stitch == "aiflow" and not model:
        stitch = "optflow"                                   # no AI model in this SDK copy: the next best
    a = ["--stitch", stitch] + (["--model", model] if model else [])
    a += ["--stab", "off" if not s["stabilize"] else "still" if s["direction_lock"] else "zdir"]
    if s["accessory"] in MAC_PROTECT:
        a += ["--protect", str(MAC_PROTECT[s["accessory"]])]
    for key, flag in (("stitch_fusion", "--colorfusion"), ("denoise", "--denoise"), ("colorplus", "--colorplus")):
        if s[key]:
            a.append(flag)
    return a + ["--bitrate", str(s["bitrate_mbps"] or MAC_BITRATE)]


def mac_ignored(s):
    """The settings in s that the Mac stitcher can't do (empty on Windows)."""
    if not IS_MAC:
        return []
    s = normalize(s)
    return [k for k in MAC_MISSING if s[k] != DEFAULTS[k]]


class Cancelled(Exception):
    pass


class UnknownCamera(RuntimeError):
    """The SDK said it was done, but it doesn't know this camera: what it made is no 360 picture (looks_stitched)."""

    def __init__(self):
        super().__init__("this camera isn't known yet: Insta360's stitcher can't put its two round pictures together, "
                         "so nothing was made. Export this as 360 from Insta360 Studio first")


def available():
    return os.path.isfile(EXE)


def first_lens(path):
    """The file that stands for the clip: a _10_ file whose _00_ partner is beside it -> the _00_ file. So the user
    can pick either file of a pair, or both, and gets one video."""
    stem, ext = os.path.splitext(path)
    m = _LENS.search(stem)
    if m and m.group(1) == "10" and ext.lower() == ".insv":
        other = stem[:m.start()] + "_00_" + m.group(2) + ext
        if os.path.exists(other):
            return other
    return path


def lens_files(path):
    """The files the SDK needs for this clip. X4 / X5 / X6 (and X2 / X3 below 5.7K) keep both lenses in one .insv;
    ONE R / RS and X2 / X3 at 5.7K and up write the front lens to _00_ and the back lens to a _10_ file beside it,
    which then goes in too (the SDK's ins_stitcher.h)."""
    stem, ext = os.path.splitext(path)
    m = _LENS.search(stem)
    if m and m.group(1) == "00":
        other = stem[:m.start()] + "_10_" + m.group(2) + ext
        if os.path.exists(other):
            return [path, other]
    return [path]


def is_second_lens(path):
    """A _10_ file whose _00_ partner is beside it: it is stitched with that one, not on its own."""
    stem, ext = os.path.splitext(path)
    m = _LENS.search(stem)
    return bool(m and m.group(1) == "10" and os.path.exists(stem[:m.start()] + "_00_" + m.group(2) + ext))


# extra stitch time per setting, from the 2026-12-14 evaluation (28 s X6 clip, 4 GB NVIDIA laptop GPU)
SPEED = {("stitch_type", "aistitch"): 1.08, ("stitch_type", "template"): 1.03, ("stitch_fusion", True): 1.66,
         ("denoise", True): 2.54, ("colorplus", True): 1.36, ("defringe", True): 1.16}

# The evaluation of 2026-12-14 (tools\sdk_eval.py): one setting changed at a time from optical flow, on a 28 s,
# 24 fps X6 clip indoors; the 12 fps video made from each stitch at qp 35. Shown by the "?" in the window.
EVAL_NOTE = ("28 s X6 clip (8K, 24 fps, indoors), one setting changed at a time from optical flow; 12 fps "
             "video at qp 35. Stitch times on a laptop with a 4 GB NVIDIA GPU.")
EVALUATION = [   # setting, stitch time, 12 fps file, what changed
    ("optflow", "97 s", "109 MB", "baseline; clean seams"),
    ("template", "100 s", "109 MB", "ghosted seams: a sign at the seam doubled"),
    ("dynamicstitch", "96 s", "109 MB", "ghosted seams: a guard rail at the seam doubled"),
    ("aistitch (default)", "105 s", "109 MB", "clean seams, as good as optical flow; the SDK's highest quality"),
    ("stitch fusion", "161 s", "109 MB", "nothing visible on this clip"),
    ("denoise", "246 s", "86 MB (-21 %)", "cleaner, measured sharpness down 6 %; hard to see"),
    ("Color Plus", "132 s", "177 MB (+62 %)", "clearly brighter and more saturated: a different look"),
    ("deflicker / defringe / 10-bit", "97-112 s", "108 MB", "no visible change; the SDK made all three 10-bit"),
    ("bitrate 140 Mbps", "81 s", "117 MB (+7 %)", "stitch 2.4x bigger; little gain in the final video"),
    ("lens guard: auto vs none", "90-97 s", "109 MB", "identical files: no guard on this clip"),
]


def stitch_seconds(clip_seconds, settings=None):
    s = normalize(load_settings() if settings is None else settings)
    x = STITCH_X * SPEED.get(("stitch_type", s["stitch_type"]), 1.0)
    for k, f in SPEED.items():
        if k[0] != "stitch_type" and s.get(k[0]) == k[1]:
            x *= f
    return (clip_seconds or 0) * x


def gpu():
    """(free MiB, total MiB, names of programs using the NVIDIA card), or None if nvidia-smi can't tell."""
    try:
        q = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=15, creationflags=NO_WINDOW)
        used, total = [int(x) for x in q.stdout.strip().splitlines()[0].split(",")]
        a = subprocess.run(["nvidia-smi", "--query-compute-apps=process_name", "--format=csv,noheader"],
                           capture_output=True, text=True, timeout=15, creationflags=NO_WINDOW)
        friendly = {"raystudio": "Ray Studio", "insta360 studio": "Insta360 Studio",
                    "cloudcompare": "CloudCompare", "blender": "Blender"}
        names = set()
        for n in a.stdout.splitlines():
            base = os.path.splitext(os.path.basename(n.strip()))[0]
            if base:
                names.add(friendly.get(base.lower(), base))
        return total - used, total, sorted(names)
    except Exception:  # noqa: BLE001 - no NVIDIA card or no nvidia-smi: nothing to warn about
        return None


def gpu_warning():
    """A sentence if the graphics card is too full for the 8K stitch, else ''."""
    g = gpu()
    if not g or g[0] >= NEED_MIB:
        return ""
    free, total, names = g
    return ("The graphics card has %.1f of %.0f GB free; the 8K stitch needs about %.0f GB or it runs several times "
            "slower. Close %s first." % (free / 1024, total / 1024, NEED_MIB / 1000,
                                         ", ".join(names) if names else "other 3D programs"))


PHOTO_EXT = (".insp",)


def photo_supported():
    """.insp photos are stitched by ins-stitch on a Mac (1.6) and by Insta360's Media SDK on Windows (1.7)."""
    return available()


def _complains(log):
    """Does the SDK only repeat an error by now? See COMPLAINS."""
    try:
        return os.path.getsize(log) > COMPLAINS
    except OSError:                            # no error yet, so no log
        return False


def _nothing_made(raw, log):
    """-> the error when the SDK for Windows ends well and has made nothing: it does that with a camera it doesn't know,
    and with a file it can't open."""
    try:
        for f in raw:
            if not _pictures(f, 0):
                raise ValueError("no pictures")
    except Exception:  # noqa: BLE001 - whatever is wrong with it
        return _cant_read(os.path.basename(raw[0]), log)
    return UnknownCamera()


def _cant_read(name, log):
    """-> the error for a file like that. Of the log, the beginning is enough: the rest says the same."""
    try:
        if os.path.getsize(log) > 100_000:
            os.truncate(log, 100_000)
    except OSError:
        pass
    return RuntimeError("Insta360's software can't read the pictures in %s. The file may be damaged, or changed by "
                        "another program (log: %s)" % (name, log))


def _pictures(path, t):
    """The picture at t seconds as a small image, once for each video track: some cameras record every lens on its
    own. A photo has only the one."""
    from PIL import Image
    if path.lower().endswith(PHOTO_EXT + (".jpg",)):
        with Image.open(path) as im:
            im.draft("RGB", (1024, 512))
            return [im.convert("RGB")]
    paths.add_pylib()
    import av
    out = []
    with av.open(path) as c:
        for v in c.streams.video[:2]:
            v.codec_context.thread_count = 1                    # 8K: every thread would hold pictures of its own
            c.seek(int(t / v.time_base), stream=v)              # to the full picture before it
            for f in c.decode(v):
                if f.time is None or f.time >= t:
                    break
            out.append(f.reformat(width=512, height=256, format="rgb24").to_image())
    return out


def _stitched_at(raw, path, t):
    import numpy as np
    from PIL import Image

    def small(im, width):
        return np.asarray(im.resize((width, 128), Image.BOX), float)
    lenses = [p for f in raw for p in _pictures(f, t)]
    lenses = [small(p, 256 // len(lenses)) for p in lenses]
    got = small(_pictures(path, t)[0], 256)
    if got.std(axis=(0, 1)).max() < 1:         # one colour. In fog or in the dark that's right: the lens saw it too
        seen = np.hstack(lenses)[32:96, 32:96].mean(axis=(0, 1))
        return bool(abs(got.mean(axis=(0, 1)) - seen).max() < 30)
    with np.errstate(all="ignore"):            # still the camera's own picture: the two lenses side by side
        return not any(np.corrcoef(got.ravel(), np.hstack(x).ravel())[0, 1] > 0.95 for x in (lenses, lenses[::-1]))


def looks_stitched(raw, path):
    """Is `path` really a 360 picture of what the lenses saw? raw: the camera's own file, or both of a pair. With a
    camera it doesn't know, the SDK says "done" as well, but it makes plain magenta, or still the two round pictures.
    One odd moment doesn't count: a clip is refused only if a second one, half a minute in or halfway, is no better.
    Nor is it refused because something can't be read here."""
    try:
        if _stitched_at(raw, path, 0):
            return True
        if path.lower().endswith(".jpg"):
            return False
        import av
        with av.open(path) as c:
            later = min((c.duration or 0) / 2e6, 30.0)
        return _stitched_at(raw, path, later)
    except Exception:  # noqa: BLE001 - see above
        return True


def _photo_run(cmd, name, log, cancel, tick):
    """Run the stitcher for one photo. -> (exit code, what it said). cancel (an Event) stops it."""
    proc = subprocess.Popen(cmd, cwd=SDK_DIR, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
    said, end = [], time.time() + 600
    reader = threading.Thread(target=lambda: said.append(proc.stdout.read()), daemon=True)
    reader.start()
    try:
        while proc.poll() is None:
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            if _complains(log):
                proc.kill()
                proc.wait()
                raise _cant_read(name, log)
            if time.time() > end:
                raise RuntimeError("the Insta360 SDK took over 10 minutes on %s (log: %s)" % (name, log))
            if tick:
                tick()
            time.sleep(0.1)
        reader.join(5)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
    return proc.returncode, b"".join(said)


def stitch_photo(insp, out_jpg, settings=None, width=None, cancel=None, tick=None):
    """Stitch one Insta360 photo (.insp) to an equirectangular JPEG at the photo's own size (or `width`), with
    the photo's date, camera and GPS and the 360 tags copied in. -> out_jpg. Raises RuntimeError, its UnknownCamera, or
    Cancelled once `cancel` (an Event) is set. tick() is called while it works (1.7)."""
    import geo
    if not photo_supported():
        raise RuntimeError("Insta360's stitching software isn't here (%s). Export this photo from Insta360 Studio "
                           "instead" % EXE)
    try:
        from PIL import Image
        with Image.open(insp) as im:
            w, h = im.size
        exif = geo.read_exif(insp)
    except (OSError, ValueError) as e:
        raise RuntimeError("%s can't be read: %s" % (os.path.basename(insp), e))
    if width and width < w:
        w, h = int(width) - int(width) % 2, (int(width) - int(width) % 2) // 2
    elif abs(w - 2 * h) > 8:
        w, h = SIZE
    partial = os.path.splitext(out_jpg)[0] + " stitching.jpg"
    if os.path.exists(partial):
        os.remove(partial)
    os.makedirs(SDK_LOG_DIR, exist_ok=True)
    log = os.path.join(SDK_LOG_DIR, "%s %s.log" % (time.strftime("%Y-%m-%d %H-%M-%S"),
                                                   os.path.splitext(os.path.basename(insp))[0]))
    s = load_settings() if settings is None else settings
    if IS_MAC:
        cmd = [EXE] + lens_files(insp) + ["-o", partial, "--width", str(w), "--height", str(h)] + mac_args(s) + ["--log", log]
    else:                                      # what's only for videos (bitrate, 10 bits) does nothing here
        cmd = [EXE, "-inputs"] + lens_files(insp) + ["-output", partial, "-output_size", "%dx%d" % (w, h)] + sdk_args(s) + \
            ["--log_level", "error", "--log_file", log]
    code = None
    try:
        code, said = _photo_run(cmd, os.path.basename(insp), log, cancel, tick)
    finally:
        shutil.rmtree(partial + ASIDE, ignore_errors=True)
        if code is None and os.path.exists(partial):
            os.remove(partial)
    lines = [_SDK_CHATTER.sub("", x) for x in said.decode("utf-8", "replace").splitlines()]
    err = next((x[6:].strip() for x in lines if x.startswith("error ")), "")
    if code != 0 or not os.path.exists(partial) or not os.path.getsize(partial):
        if os.path.exists(partial):
            os.remove(partial)
        if code == 0 and not IS_MAC:
            raise _nothing_made(lens_files(insp), log)
        raise RuntimeError("the Insta360 SDK stopped with code %s%s (log: %s)" % (
            code, ": " + err if err else "", log))
    if not looks_stitched(lens_files(insp), partial):
        os.remove(partial)
        raise UnknownCamera()
    try:
        new = geo.exif_with_place(exif, geo.photo_time(insp, exif), software="%s %s" % (paths.APP_NAME, paths.VERSION),
                                  description="360 photo stitched from %s" % os.path.basename(insp))
        geo.copy_gps(exif, new)
        geo.put_jpeg_meta(partial, new, geo.GPANO_XMP.format(w=w, h=h))
    except (OSError, ValueError) as e:
        os.remove(partial)
        raise RuntimeError("the stitched photo's tags could not be written: %s" % e)
    os.replace(partial, out_jpg)
    if os.path.exists(log) and os.path.getsize(log) == 0:
        os.remove(log)
    return out_jpg


def stitch(clip, out, progress=None, cancel=None, size=SIZE, settings=None):
    """Stitch one clip to `out` (.mp4) with the given settings (None = the saved ones).
    progress(fraction 0-1). Raises Cancelled or RuntimeError, or its UnknownCamera.
    The file is written as '<out> stitching.mp4' and renamed only when the SDK finishes cleanly."""
    if not available():
        raise RuntimeError("the Insta360 Media SDK is not here: %s" % EXE)
    os.makedirs(SDK_LOG_DIR, exist_ok=True)
    name = os.path.splitext(os.path.basename(clip))[0]
    log = os.path.join(SDK_LOG_DIR, "%s %s.log" % (time.strftime("%Y-%m-%d %H-%M-%S"), name))
    partial = os.path.splitext(out)[0] + " stitching.mp4"
    for f in (partial, out):
        if os.path.exists(f):
            os.remove(f)
    s = load_settings() if settings is None else settings
    if IS_MAC:     # ins-stitch: its own messages on stdout, the SDK's console chatter (stderr) dropped
        cmd = ([EXE] + lens_files(clip) + ["-o", partial, "--width", str(size[0]), "--height", str(size[1])]
               + mac_args(s) + ["--log", log])
        err = subprocess.DEVNULL
    else:
        cmd = ([EXE, "-inputs"] + lens_files(clip) + ["-output", partial, "-output_size", "%dx%d" % size,
                                                       "-enable_h265_encoder"]
               + sdk_args(s) + ["--log_level", "error", "--log_file", log])
        err = subprocess.STDOUT
    proc = subprocess.Popen(cmd, cwd=SDK_DIR, stdout=subprocess.PIPE, stderr=err,
                            stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
    state = {"pct": 0, "error": ""}

    def read():          # Windows: "\rprocess = 37%" from the SDK's demo program; Mac: "progress 0.37", "error ..."
        buf = b""
        while True:
            ch = proc.stdout.read(1)
            if not ch:
                break
            if ch in b"\r\n":
                line = _SDK_CHATTER.sub("", buf.decode("utf-8", "replace"))
                m = _PROGRESS.search(line)
                if m:
                    state["pct"] = int(m.group(1))
                m = _MAC_PROGRESS.search(line)
                if m:
                    state["pct"] = int(float(m.group(1)) * 100)
                if line.startswith("error "):
                    state["error"] = line[6:].strip()
                buf = b""
            else:
                buf = buf[-400:] + ch

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    last = -1
    try:
        while proc.poll() is None:
            if cancel is not None and cancel.is_set():
                proc.kill()
                proc.wait()
                raise Cancelled()
            if _complains(log):
                proc.kill()
                proc.wait()
                raise _cant_read(os.path.basename(clip), log)
            if progress and state["pct"] != last:
                last = state["pct"]
                progress(last / 100.0)
            time.sleep(0.3)
        reader.join(5)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        shutil.rmtree(partial + ASIDE, ignore_errors=True)
        if proc.returncode != 0 or not os.path.exists(partial) or not os.path.getsize(partial):
            if os.path.exists(partial):
                try:
                    os.remove(partial)
                except OSError:
                    pass
    if proc.returncode == 0 and not IS_MAC and not os.path.exists(partial):
        raise _nothing_made(lens_files(clip), log)
    if proc.returncode != 0 or not os.path.exists(partial):
        raise RuntimeError("the Insta360 SDK stopped with code %s%s (log: %s)" % (
            proc.returncode, ": " + state["error"] if state["error"] else "", log))
    if not looks_stitched(lens_files(clip), partial):
        os.remove(partial)
        raise UnknownCamera()
    os.replace(partial, out)
    if os.path.exists(log) and os.path.getsize(log) == 0:
        os.remove(log)
    return out
