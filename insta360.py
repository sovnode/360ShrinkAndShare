"""Insta360 camera clips (.insv) straight from the camera, without Insta360 Studio. Light module: no video imports.

When Insta360's Media SDK is on this PC, an .insv clip is stitched to an 8K 360 video (8-bit H.265, optical-flow
stitching, stabilisation on, sound kept) and that video then goes through the chosen preset like any export.
The stitched video is built in the work folder and deleted afterwards unless it is asked for.

The SDK is Insta360's, under their developer agreement: it is not part of this app or its package. Where it is:
  1. the V360_INSTA360_SDK environment variable (the folder holding MediaSDKTest.exe), if set;
  2. "insta360_sdk" in install.json;
  3. <data folder>\\insta360-sdk\\MediaSDK\\bin.
Without it, .insv clips are listed as camera originals to export from Insta360 Studio first, as before 1.4.

Measured on a laptop (4 GB NVIDIA GPU, 8K X6 clips): the stitch takes about 2.9 times the clip's length and
needs about 3 GB of free graphics memory; with less (another 3D program open) it ran about 4 times slower.
"""
import json
import os
import re
import subprocess
import threading
import time

import paths

SDK_DIR = os.path.expandvars(os.environ.get("V360_INSTA360_SDK") or paths.INSTALL.get("insta360_sdk")
                             or os.path.join(paths.DATA_DIR, "insta360-sdk", "MediaSDK", "bin"))
EXE = os.path.join(SDK_DIR, "MediaSDKTest.exe")
SIZE = (7680, 3840)                       # the SDK's own default is 1920x960, so the size is always given
STITCH_X = 3.5                            # minutes of optical-flow stitching per minute of 8K clip (2026-12-14)
NEED_MIB = 3000                           # free graphics memory the 8K stitch needs to run at full speed
LONG_MINUTES = 30                         # over this, suggest the MacBook (Insta360 Studio there is much faster)
SDK_LOG_DIR = os.path.join(paths.LOG_DIR, "insta360-sdk")
NO_WINDOW = 0x08000000
_PROGRESS = re.compile(r"process = (\d+)%")
_LENS = re.compile(r"_(00|10)_(\d+)$")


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


class Cancelled(Exception):
    pass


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
# 24 fps X6 clip in a plant; the 12 fps video made from each stitch at qp 35. Shown by the "?" in the window.
EVAL_NOTE = ("28 s X6 clip (8K, 24 fps, plant interior), one setting changed at a time from optical flow; 12 fps "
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


def stitch(clip, out, progress=None, cancel=None, size=SIZE, settings=None):
    """Stitch one clip to `out` (.mp4) with the given settings (None = the saved ones).
    progress(fraction 0-1). Raises Cancelled or RuntimeError.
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
    cmd = ([EXE, "-inputs"] + lens_files(clip) + ["-output", partial, "-output_size", "%dx%d" % size,
                                                   "-enable_h265_encoder"]
           + sdk_args(load_settings() if settings is None else settings)
           + ["--log_level", "error", "--log_file", log])
    proc = subprocess.Popen(cmd, cwd=SDK_DIR, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
    state = {"pct": 0}

    def read():                                        # "\rprocess = 37%" lines from the SDK's demo program
        buf = b""
        while True:
            ch = proc.stdout.read(1)
            if not ch:
                break
            if ch in b"\r\n":
                m = _PROGRESS.search(buf.decode("utf-8", "replace"))
                if m:
                    state["pct"] = int(m.group(1))
                buf = b""
            else:
                buf = buf[-200:] + ch

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    last = -1
    try:
        while proc.poll() is None:
            if cancel is not None and cancel.is_set():
                proc.kill()
                proc.wait()
                raise Cancelled()
            if progress and state["pct"] != last:
                last = state["pct"]
                progress(last / 100.0)
            time.sleep(0.3)
        reader.join(5)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        if proc.returncode != 0 or not os.path.exists(partial) or not os.path.getsize(partial):
            if os.path.exists(partial):
                try:
                    os.remove(partial)
                except OSError:
                    pass
    if proc.returncode != 0 or not os.path.exists(partial):
        raise RuntimeError("the Insta360 SDK stopped with code %s (log: %s)" % (proc.returncode, log))
    os.replace(partial, out)
    if os.path.exists(log) and os.path.getsize(log) == 0:
        os.remove(log)
    return out
