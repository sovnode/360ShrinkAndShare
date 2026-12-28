"""Self-test: builds small synthetic 360 clips (including an 8K one) and checks the whole pipeline.

  python selftest.py            (a few minutes; files go to the selftest folder in the data folder)

Checks: file detection (360 tag, 2:1 without a tag, dual fisheye, ordinary 16:9, stereo top-bottom),
sharp-frame picking (only one second in each 5 s window is sharp; the rest is blurred), 8K output in
HEVC / H.264 / AV1 and as JPEGs, real-time length, 360 tags, skipping repeats while the camera stands
still, sound (copied and re-encoded), and peak memory.
1.1: the GPU encoders (NVIDIA and Intel) and GPU decoding, the CPU fallback when a GPU can't do a size or
fails part-way, one chapter per panorama, keyframes, and the HEVC Main profile of x265 slideshows.
1.2: chaptered video (24 fps clip -> 12 fps, a chapter on the one sharp frame of every 2 s, odd frames
included, the chapter frames as keyframes, every frame at one quality setting, sound kept) on every
encoder here.
1.3.1: 12 fps from a 30 fps clip (frames picked by time: 12 a second, not every second frame).
1.3: browser pages (one .html with the video or the photos inside and its own 360 viewer): made, read back,
and opened from disk in headless Edge and Chrome, where the picture, the mouse, the keys and playback are checked.
On a Mac the same in Safari's engine, in a window that nobody sees.
Insta360 clips and photos of a camera that the SDK doesn't know are refused, with nothing kept, and a clip that
can't be stitched doesn't stop the others. With Insta360's stitcher here (Media SDK, or ins-stitch on a Mac), made-up
clips and photos go through it, also from folders with a space, an accent or % in the name.
1.7: many files at once, timelapses and TimeShifts (each picture's real time and place), and what's behind the window's
page: tools/batchtest.py, which also runs by itself in half a minute.
GPU checks are reported as skipped on a PC without that GPU. Conversions are logged to
selftest\\selftest-log.jsonl, never to the real conversion log.
"""
import ctypes
import math
import os
import shutil
import sys
import time
from ctypes import wintypes
from fractions import Fraction

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths  # noqa: E402
import engine  # noqa: E402
import htmlpack  # noqa: E402
import mp4meta  # noqa: E402
import presets  # noqa: E402

import av  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

DIR = os.path.join(paths.DATA_DIR, "selftest")
OUT = os.path.join(DIR, "out")
FPS = 6
RESULTS = []
SKIPPED = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print("  %-4s %s%s" % ("OK" if ok else "FAIL", name, ("  (" + detail + ")") if detail else ""), flush=True)


def skip(name, why):
    SKIPPED.append(name)
    print("  SKIP %s  (%s)" % (name, why), flush=True)


def chapters_of(path):
    with av.open(path) as c:
        return [(float(ch["start"] * ch["time_base"]), ch["metadata"].get("title", "")) for ch in c.chapters()]


def peak_mb():
    if sys.platform != "win32":                  # macOS: ru_maxrss is in bytes (on Linux it is in KB)
        import resource
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return rss / 2**20 if sys.platform == "darwin" else rss / 2**10

    class PMC(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                    ("a", ctypes.c_size_t), ("b", ctypes.c_size_t), ("c", ctypes.c_size_t), ("d", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
    k32 = ctypes.WinDLL("kernel32")
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    k32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
    pmc = PMC()
    pmc.cb = ctypes.sizeof(PMC)
    k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb)
    return pmc.PeakWorkingSetSize / 2**20


def base_image(w, h, seed=1):
    """Detailed test pattern: grid, lettering, circles (sharp edges everywhere)."""
    small_w, small_h = w // 4, h // 4
    img = Image.new("RGB", (small_w, small_h), (40, 60, 80))
    d = ImageDraw.Draw(img)
    rng = np.random.default_rng(seed)
    try:
        font = ImageFont.truetype(r"C:\Windows\Fonts\arialbd.ttf", max(10, small_h // 40))
    except OSError:
        font = ImageFont.load_default()
    step = max(8, small_w // 96)
    for x in range(0, small_w, step):
        d.line([(x, 0), (x, small_h)], fill=(90, 110, 130), width=1)
    for y in range(0, small_h, step):
        d.line([(0, y), (small_w, y)], fill=(90, 110, 130), width=1)
    for i in range(60):
        x, y = int(rng.integers(0, small_w)), int(rng.integers(0, small_h))
        r = int(rng.integers(step, step * 6))
        d.ellipse([x - r, y - r, x + r, y + r], outline=tuple(int(v) for v in rng.integers(120, 255, 3)), width=2)
    for i in range(160):
        x, y = int(rng.integers(0, small_w - 80)), int(rng.integers(0, small_h - 20))
        d.text((x, y), "TEST %03d ABCD" % i, fill=(240, 240, 220), font=font)
    return np.asarray(img.resize((w, h), Image.NEAREST))


def blurred(a):
    h, w = a.shape[:2]
    return np.asarray(Image.fromarray(a).resize((w // 16, h // 16), Image.BILINEAR).resize((w, h), Image.BILINEAR))


def make_clip(path, w, h, seconds, codec="libx265", sharp_seconds=None, still_from=None, audio=False,
              tag=None, frame_fn=None, pix_fmt="yuv420p", fps=None):
    """Encode a test clip; keyframe every second. sharp_seconds: only these whole seconds are sharp."""
    if os.path.exists(path):
        return path
    FPS = fps or globals()["FPS"]
    sharp = base_image(w, h)
    soft = blurred(sharp)
    oc = av.open(path + ".tmp", "w", format="mp4")
    vst = oc.add_stream(codec, rate=FPS, options={"preset": "ultrafast", "crf": "30"} if codec != "libsvtav1" else {})
    vst.width, vst.height, vst.pix_fmt = w, h, pix_fmt
    vst.codec_context.gop_size = FPS
    vst.codec_context.max_b_frames = 0
    if codec == "libx265":
        vst.codec_context.options = {"preset": "ultrafast", "crf": "30",
                                     "x265-params": "keyint=%d:min-keyint=%d:scenecut=0:bframes=0:log-level=error" % (FPS, FPS)}
        vst.codec_context.codec_tag = "hvc1"
    elif codec == "libx264":
        vst.codec_context.options = {"preset": "ultrafast", "crf": "30",
                                     "x264-params": "keyint=%d:min-keyint=%d:scenecut=0:bframes=0" % (FPS, FPS)}
    ast = None
    if audio:
        ast = oc.add_stream("aac", rate=48000)
        ast.codec_context.layout = "stereo"
        ast.codec_context.format = "fltp"
    for i in range(seconds * FPS):
        t = i / FPS
        if frame_fn is not None:
            rgb = frame_fn(t)
        else:
            sec = int(t)
            src = sharp if (sharp_seconds is None or sec in sharp_seconds) else soft
            shift = int((min(t, still_from) if still_from is not None else t) * w / 40)
            rgb = np.roll(src, shift, axis=1)
        fr = av.VideoFrame.from_ndarray(np.ascontiguousarray(rgb), format="rgb24").reformat(format=pix_fmt)
        fr.pts = i
        for p in vst.encode(fr):
            oc.mux(p)
    for p in vst.encode(None):
        oc.mux(p)
    if ast is not None:
        n = 0
        while n < seconds * 48000:
            k = min(1024, seconds * 48000 - n)
            tt = (np.arange(n, n + k) / 48000.0).astype(np.float32)
            tone = (0.2 * np.sin(2 * math.pi * 440 * tt)).astype(np.float32)
            af = av.AudioFrame.from_ndarray(np.stack([tone, tone]), format="fltp", layout="stereo")
            af.sample_rate = 48000
            af.pts = n
            af.time_base = Fraction(1, 48000)
            for p in ast.encode(af):
                oc.mux(p)
            n += k
        for p in ast.encode(None):
            oc.mux(p)
    oc.close()
    if tag:
        mp4meta.inject_spherical(path + ".tmp", stereo=tag)
    os.replace(path + ".tmp", path)
    return path


def fisheye_frame(w, h):
    a = np.zeros((h, w, 3), np.uint8)
    pat = base_image(h, h, seed=3)
    yy, xx = np.mgrid[0:h, 0:h]
    mask = (xx - h / 2) ** 2 + (yy - h / 2) ** 2 < (h / 2 - 4) ** 2
    for x0 in (0, h):
        a[:, x0:x0 + h][mask] = pat[mask]
    return a


# The presets the checks run with: fixed here, so renaming or removing a preset in the app changes nothing
TEST_PRESETS = {"standard": presets._p(name="standard"),
                "compact": presets._p(name="compact", width=3840),
                "any player": presets._p(name="any player", width=3840, codec="h264", crf=24),
                "photos": presets._p(name="photos", output="photos", width=3840),
                "chapters": presets._p(name="chapters", output="chapters", interval=2.0, speed="medium",
                                       audio="copy")}


def run(src, preset_name, overrides=(), out=OUT):
    p = presets.apply_overrides(TEST_PRESETS[preset_name], list(overrides))
    t = time.time()
    r = engine.convert(src, p, out_dir=out)
    r["wall"] = time.time() - t
    print("     %s: %s  [%s, %.0f s]" % (r["status"], r["message"], os.path.basename(r["output"] or "-"), r["wall"]),
          flush=True)
    return r


def build_clips():
    os.makedirs(DIR, exist_ok=True)
    sharp_secs = {0, 6, 12, 18, 24}                        # one sharp second per 5 s window
    return (make_clip(os.path.join(DIR, "8k_tagged.mp4"), 7680, 3840, 25, sharp_seconds=sharp_secs,
                      still_from=15, tag="mono"),
            make_clip(os.path.join(DIR, "4k_untagged_with_sound.mp4"), 3840, 1920, 12, codec="libx264", audio=True),
            make_clip(os.path.join(DIR, "dual_fisheye.mp4"), 3840, 1920, 4, codec="libx264",
                      frame_fn=lambda t, f=fisheye_frame(3840, 1920): f),
            make_clip(os.path.join(DIR, "ordinary_16x9.mp4"), 1920, 1080, 4, codec="libx264"),
            make_clip(os.path.join(DIR, "stereo_top_bottom.mp4"), 2880, 2880, 6, codec="libx264", tag="top-bottom"),
            make_clip(os.path.join(DIR, "8k_10bit.mp4"), 7680, 3840, 6, tag="mono", pix_fmt="yuv420p10le"),
            make_clip(os.path.join(DIR, "4k_24fps_chapters.mp4"), 3840, 1920, 8, tag="mono", audio=True, fps=24,
                      frame_fn=_chapter_frame()),
            make_clip(os.path.join(DIR, "2k_30fps_chapters.mp4"), 1920, 960, 4, tag="mono", fps=30,
                      frame_fn=_chapter_frame(1920, 960, 30, CHAPTER_SHARP_30)))


CHAPTER_SHARP = (13, 59, 100, 155)                         # the one sharp frame in each 2 s window (24 fps)
CHAPTER_SHARP_30 = (31, 76)              # 30 fps: frames that are not nearest a 1/12 s mark (12 fps keeps 0, 2, 5, 7, ...)


def _chapter_frame(w=3840, h=1920, fps=24, sharp_frames=CHAPTER_SHARP):
    sharp = base_image(w, h, seed=5)
    soft = blurred(sharp)

    def fn(t):
        i = int(round(t * fps))
        return np.roll(sharp if i in sharp_frames else soft, i * 16 * w // 3840, axis=1)
    return fn


def pretend_sdk_checks(clip_fish, clip_good):
    """With a camera it doesn't know, Insta360's SDK says it's done as well, but it makes plain magenta or leaves the
    two round pictures. Here the SDK is played by a stand-in that does the same, or that stops with an error."""
    import subprocess
    import types
    import batch
    import insta360
    import jobs

    def plain(name, colour):
        return make_clip(os.path.join(DIR, name), 1920, 960, 2, codec="libx264",
                         frame_fn=lambda t, f=np.full((960, 1920, 3), colour, np.uint8): f)
    magenta, black = plain("plain_magenta.mp4", (255, 0, 255)), plain("plain_black.mp4", (0, 0, 0))
    judged = [insta360.looks_stitched([raw], result) for raw, result in (
        (clip_fish, clip_good), (black, black), (clip_fish, os.path.join(DIR, "not there.mp4")),
        (clip_fish, clip_fish), (clip_fish, magenta))]
    check("plain magenta and two round pictures don't count as stitched; a real 360 picture, a lens cap and a file "
          "that can't be read do", judged == [True, True, True, False, False], str(judged))

    raws, made = os.path.join(DIR, "camera test"), os.path.join(OUT, "camera test")
    for d in (raws, made):
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d)
    paths.ensure_dirs()
    becomes = {"VID_1_00_001.insv": clip_good, "VID_2_00_002.insv": magenta, "VID_3_00_003.insv": clip_fish,
               "VID_4_00_004.insv": None,                      # with this one it stops
               "VID_5_00_005.insv": "nothing", "VID_6_00_006.insv": "nothing", "VID_7_00_007.insv": "endless"}
    known, unknown, unknown2, broken, nothing, half, endless = (
        shutil.copyfile(clip_fish, os.path.join(raws, n)) for n in becomes)
    os.truncate(half, os.path.getsize(half) // 2)

    def stand_in(cmd, cwd=None, **k):
        out = next(c for c in cmd if c.endswith(" stitching.mp4"))
        os.makedirs(out + insta360.ASIDE)                      # scratch files that a stopped SDK would leave
        result = next(becomes[os.path.basename(c)] for c in cmd if c.endswith(".insv"))
        if result == "nothing":                                # as the one for Windows does: it ends well, without a file
            return subprocess.Popen([sys.executable, "-c", "pass"], **k)
        if result == "endless":                                # and this, with pictures it can't read
            return subprocess.Popen([sys.executable, "-c", "import sys, time\nwith open(sys.argv[1], 'w') as f:\n"
                                     "    while True: f.write('the same error once more ' * 40); f.flush(); time.sleep(.01)",
                                     cmd[cmd.index("--log" if insta360.IS_MAC else "--log_file") + 1]], **k)
        if result:
            shutil.copyfile(result, out)
        return subprocess.Popen([sys.executable, "-c", "pass" if result else
                                 "print('error 2 the disk is full'); raise SystemExit(2)"], **k)
    real = insta360.subprocess, insta360.EXE, set(os.listdir(paths.WORK_DIR))
    insta360.EXE = os.path.join(raws, "stand-in.exe")
    open(insta360.EXE, "wb").close()
    insta360.subprocess = types.SimpleNamespace(**dict(vars(subprocess), Popen=stand_in))
    small = dict(TEST_PRESETS["standard"], width=1920)
    says = "this camera isn't known yet"
    try:
        res = [engine.convert(c, small, out_dir=made, keep_stitch=True) for c in (unknown, unknown2)]
        left = [f for _, _, files in os.walk(made) for f in files] + sorted(set(os.listdir(paths.WORK_DIR)) - real[2])
        check("a clip from a camera the SDK doesn't know: the app says so in plain words and keeps nothing",
              all(r["status"] == "failed" and r["message"].startswith(says) for r in res) and not left,
              "; ".join([res[0]["message"]] + left))
        r = engine.convert(known, small, out_dir=made)
        check("a clip from a known camera still goes through", r["status"] == "done", r["message"])
        cant = "Insta360's software can't read the pictures in "
        wanted = {endless: cant + os.path.basename(endless)}
        if not insta360.IS_MAC:
            wanted.update({nothing: says, half: cant + os.path.basename(half)})
        was, insta360.COMPLAINS = insta360.COMPLAINS, 200_000
        logs = set(os.listdir(insta360.SDK_LOG_DIR))
        about = engine.probe(nothing)
        try:
            got = {c: engine.convert(c, small, out_dir=os.path.join(made, "never"), info=dict(about, path=c)) for c in wanted}
        finally:
            insta360.COMPLAINS = was
        longest = max([os.path.getsize(os.path.join(insta360.SDK_LOG_DIR, f)) for f in
                       set(os.listdir(insta360.SDK_LOG_DIR)) - logs] or [0])
        check("a stitcher that ends well without a file, or that repeats an error for ever: the app stops it, says what's "
              "wrong with which file, and keeps no huge log",
              all(got[c]["status"] == "failed" and w in got[c]["message"] for c, w in wanted.items())
              and longest <= 100_000, "; ".join(r["message"][:90] for r in got.values()) + "; %d bytes" % longest)
        rows = [{"line": n, "name": "part %d" % n, "source": c, "from": 0, "to": 3, "preset": presets.load()[0]["name"],
                 "settings": ["width=1920"]} for n, c in enumerate((unknown, unknown, known), 1)]
        res = jobs.run({"title": "", "out": made, "stitch": [], "keep_stitch": False, "rows": rows},
                       log=lambda *x: None)
        check("crop parts of an unknown camera's clip say the same, and the parts of other clips are made",
              [r["status"] for r in res] == ["failed", "failed", "done"] and res[1]["message"].startswith(says),
              ", ".join(r["status"] for r in res))
        # many files in one go, as the window does it
        l = batch.find([broken, clip_good]).items
        l[0].parts = [[0.0, 2.0, "one"], [2.0, 4.0, "two"]]
        batch.Batch(l, {"video": ["small"], "small": {"width": 1920}}, {"mode": "folder", "folder": made},
                    dict(insta360.DEFAULTS), awake=False).run()
        check("many files: a clip with parts that can't be stitched says why, and the rest of the list is made",
              [it.state for it in l] == ["failed", "made"] and "the disk is full" in l[0].reason, l[0].reason)
    finally:
        insta360.subprocess, insta360.EXE = real[:2]
        shutil.rmtree(raws, ignore_errors=True)


def real_stitcher_checks():
    """The real stitcher, with made-up clips: is what it makes what the lenses saw? On Windows it takes 20 seconds to
    start, so there three run at a time."""
    import subprocess
    import tempfile
    from concurrent.futures import ThreadPoolExecutor
    import insta360
    if not insta360.available():
        skip("made-up clips go through Insta360's stitcher", "not built here: tools/make_mac_insta360.py" if insta360.IS_MAC
             else "Insta360's Media SDK isn't here")
        return
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
    import made_up_insta360 as mk
    view = mk.scene(1920)
    each, one, large = mk.lenses(view, 960), mk.both(view, 960), mk.both(view, 1920)
    top = os.path.join(DIR, "stitcher test")
    shutil.rmtree(top, ignore_errors=True)
    out = os.path.join(top, "out")
    os.makedirs(out)
    # the Mac's own temporary folder: the stitcher is a Mac Catalyst program, and TMPDIR means nothing to those
    temp = subprocess.run(["getconf", "DARWIN_USER_TEMP_DIR"], capture_output=True, text=True).stdout.strip() if \
        insta360.IS_MAC else tempfile.gettempdir()
    pool = ThreadPoolExecutor(1 if insta360.IS_MAC else 3)

    def scratch():
        return {f for f in os.listdir(temp) if f.startswith("ins-stitch")}
    before = scratch()

    def stitch(src):
        dest = os.path.join(out, os.path.basename(src) + (".jpg" if src.endswith(".insp") else ".mp4"))
        try:
            if src.endswith(".insp"):
                insta360.stitch_photo(src, dest, settings=dict(insta360.DEFAULTS), width=1920)
            else:
                insta360.stitch(src, dest, size=(1920, 960), settings=dict(insta360.DEFAULTS))
        except insta360.UnknownCamera:
            return "unknown camera"
        except RuntimeError as e:
            return str(e)
        off, level = mk.difference(mk.first_picture(dest), view)
        return "right" if off < 15 and level else "wrong: %.0f off%s" % (off, "" if level else ", not level")
    try:
        folders = ("My trip 50%", "\u00c9t\u00e9 \u00e0 la mer?") if insta360.IS_MAC else ("\u00c9t\u00e9 \u00e0 la mer 50%",)
        for n, folder in enumerate(folders):
            d = os.path.join(top, folder)
            os.makedirs(d)
            got = list(pool.map(stitch, [mk.film(os.path.join(d, "VID_%d_00_001.insv" % n), [one]),
                                         mk.film(os.path.join(d, "VID_%d_00_002.insv" % n), each),
                                         mk.photo(os.path.join(d, "IMG_%d_00_003.insp" % n), large)]))
            check("two clips and a photo in a folder called '%s' are stitched, and show what the lenses saw" % folder,
                  got == ["right"] * 3, ", ".join(got))
        got = list(pool.map(stitch, [mk.film(os.path.join(top, "VID_9_00_001.insv"), [one], kind=mk.UNKNOWN),
                                     mk.film(os.path.join(top, "VID_9_00_002.insv"), each, kind=mk.UNKNOWN),
                                     mk.photo(os.path.join(top, "IMG_9_00_003.insp"), large, mk.UNKNOWN)]))
        check("two clips and a photo of a camera the stitcher doesn't know are refused", got == ["unknown camera"] * 3,
              ", ".join(got))
        left = sorted(scratch() - before) + sorted(set(os.listdir(out)) - {
            "%s_%d_00_00%d.%s" % (a, n, k, b) for n in (0, 1) for a, k, b in (
                ("VID", 1, "insv.mp4"), ("VID", 2, "insv.mp4"), ("IMG", 3, "insp.jpg"))})
        check("the stitcher leaves nothing behind, beside its output or in the temporary folder", not left,
              ", ".join(left))
    finally:
        shutil.rmtree(top, ignore_errors=True)


def main():
    if "--build" in sys.argv:
        build_clips()
        return 0
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):                              # outputs of the last self-test run
        full = os.path.join(OUT, f)
        shutil.rmtree(full) if os.path.isdir(full) else os.remove(full)
    paths.MANIFEST = os.path.join(DIR, "selftest-log.jsonl")   # keep the real conversion log clean
    if os.path.exists(paths.MANIFEST):
        os.remove(paths.MANIFEST)
    print("Building test clips in %s ..." % DIR, flush=True)
    import subprocess                                      # separate process, so the memory check below
    subprocess.run([sys.executable, os.path.abspath(__file__), "--build"], check=True)   # covers conversions only
    clip8k, clip_untagged, clip_fish, clip_flat, clip_stereo, clip10, clip_ch, clip_ch30 = build_clips()

    print("\nDetection", flush=True)
    kinds = {clip8k: "360", clip_untagged: "360", clip_fish: "fisheye", clip_flat: "not-360", clip_stereo: "360"}
    for clip, want in kinds.items():
        info = engine.probe(clip)
        check("%s -> %s" % (os.path.basename(clip), want), info["kind"] == want, info["reason"])
    info = engine.probe(clip_stereo)
    check("stereo mode read", info["stereo"] == "top-bottom", info["stereo"])

    print("\nInsta360 clips (.insv)", flush=True)
    import insta360
    lens = os.path.join(DIR, "lens test")
    os.makedirs(lens, exist_ok=True)
    one, two, solo = (os.path.join(lens, n) for n in ("VID_1_00_001.insv", "VID_1_10_001.insv", "VID_2_00_002.insv"))
    for f in (one, two, solo):
        shutil.copyfile(clip_ch, f)
    check("a _00_ clip goes to the SDK with its _10_ partner", insta360.lens_files(one) == [one, two])
    check("a one-file clip goes alone", insta360.lens_files(solo) == [solo])
    check("picking the _10_ file of a pair gives the _00_ clip (either file, or both, = one video)",
          insta360.first_lens(two) == one and insta360.first_lens(one) == one and insta360.first_lens(solo) == solo)
    check("the _10_ partner is not listed on its own", engine.probe(two)["kind"] == "camera-raw")
    real_exe = insta360.EXE
    insta360.EXE = os.path.join(lens, "no such", "MediaSDKTest.exe")
    info = engine.probe(solo)
    check("without the SDK an .insv is a camera original", info["kind"] == "camera-raw" and "SDK" in info["reason"],
          info["reason"])
    insta360.EXE = os.path.join(DIR, "MediaSDKTest.exe")              # pretend it is here: probe only, no stitch
    open(insta360.EXE, "wb").close()
    info = engine.probe(solo)
    check("with the SDK an .insv becomes an 8K 360 job", info["kind"] == "360" and info.get("insv")
          and (info["width"], info["height"]) == insta360.SIZE and info.get("duration"), info["reason"])
    insta360.EXE = real_exe
    args = insta360.sdk_args(insta360.apply_overrides(insta360.DEFAULTS, [
        "stitch_type=aistitch", "denoise=on", "stabilize=off", "bitrate_mbps=140", "warmth=-10", "accessory=none"]))
    check("stitch settings become the SDK's options",
          args[:4] == ["-stitch_type", "aistitch", "-camera_accessory_type", "0"] and "-disable_flowstate" in args
          and "-enable_denoise" in args and args[args.index("-bitrate") + 1] == "140000000"
          and args[args.index("-warmth") + 1] == "-10", " ".join(args))
    margs = insta360.mac_args(insta360.apply_overrides(insta360.DEFAULTS, [
        "stitch_type=template", "denoise=on", "direction_lock=on", "accessory=lens guard S (glass)", "ten_bit=on"]))
    check("macOS: stitch settings become ins-stitch's options (1.5)",
          margs[:2] == ["--stitch", "dynamic"] and margs[margs.index("--stab") + 1] == "still"
          and margs[margs.index("--protect") + 1] == "128" and "--denoise" in margs and "--8bit" not in margs
          and margs[margs.index("--bitrate") + 1] == "60", " ".join(margs))
    bad = 0
    for pair in ("warmth=500", "stitch_type=fast", "denoise=maybe", "nonsense=1", "definition=-5"):
        try:
            insta360.apply_overrides(insta360.DEFAULTS, [pair])
        except ValueError:
            bad += 1
    check("out-of-range or unknown stitch settings are refused", bad == 5, "%d of 5 refused" % bad)
    os.remove(os.path.join(DIR, "MediaSDKTest.exe"))
    shutil.rmtree(lens, ignore_errors=True)

    gpu = {n: engine.gpu_available(n, 7680, 3840)[0] for n in ("hevc_nvenc", "hevc_qsv", "hevc_videotoolbox")}
    hwdec = any(engine.hwdec_available(d) for d in engine.HWDEC_DEVICES)
    print("\nGPU here: %s; HEVC decoding on the GPU: %s" % (
        ", ".join("%s %s" % (n, "yes" if ok else "no") for n, ok in gpu.items()), "yes" if hwdec else "no"), flush=True)

    print("\n8K, sharp-frame picking (photos at full resolution)", flush=True)
    r = run(clip8k, "photos", ["width=original"])
    names = sorted(os.listdir(r["output"])) if r["status"] == "done" else []
    check("photos picked the sharp seconds", [n[:5] for n in names] == ["0000s", "0006s", "0012s", "0018s", "0024s"],
          ", ".join(names))
    if names:
        with Image.open(os.path.join(r["output"], names[0])) as im:
            check("8K JPEG size", im.size == (7680, 3840), "%dx%d" % im.size)
    if hwdec:
        check("photos: the 8K HEVC video was read on the GPU", r.get("decoder") in engine.HWDEC_DEVICES,
              str(r.get("decoder")))
    else:
        skip("photos read on the GPU", "no GPU decoder here")

    print("\nBuilt-in presets: every slideshow shows each panorama 1.5 s (the default)", flush=True)
    vids = [p for p in presets.DEFAULTS if p["output"] == "video"]
    check("built-in slideshow presets are 1.5 s per panorama, whatever the interval",
          all(p["timing"] == "hold" and p["hold"] == 1.5 for p in vids),
          ", ".join("%s: %s %s" % (p["name"].split(" - ")[0], p["timing"], p["hold"]) for p in vids))

    print("\n8K slideshows", flush=True)
    for preset_name, ov, label, want in (("standard", [], "HEVC", "gpu"), ("any player", ["width=original"], "H.264",
                                                                           "libx264"),
                                         ("standard", ["codec=av1", "crf=22"], "AV1", "libsvtav1")):
        r = run(clip8k, preset_name, ov)
        ok = r["status"] == "done"
        check("8K %s slideshow made and checked" % label, ok, r["message"])
        if ok:
            ps = r["settings"]
            step = ps["interval"] if ps["timing"] == "real" else ps["hold"]
            want_len = 25.0 if ps["timing"] == "real" else ps["hold"] * r["frames"]
            c = av.open(r["output"])
            vs = c.streams.video[0]
            size_ok = (vs.codec_context.width, vs.codec_context.height) == (7680, 3840)
            dur = c.duration / 1e6
            c.close()
            check("8K %s keeps 7680x3840 and its length (%s)" % (
                label, "real time" if ps["timing"] == "real" else "%g s per panorama" % ps["hold"]),
                size_ok and abs(dur - want_len) < 0.3, "%.2f s, expected %.2f s" % (dur, want_len))
            sph = mp4meta.read_spherical(r["output"])
            check("8K %s has 360 tags V1+V2" % label, bool(sph["v1"] and sph["v2"]))
            ki = mp4meta.keyframe_info(r["output"])
            check("8K %s: every panorama is a keyframe" % label, ki["keyframes"] == ki["frames"] == r["frames"],
                  "%d of %d" % (ki["keyframes"], ki["frames"]))
            ch = chapters_of(r["output"])
            check("8K %s: one chapter per panorama, at its start, named by its time in the original" % label,
                  [t for _, t in ch] == ["0:00", "0:06", "0:12", "0:18", "0:24"]
                  and [round(s, 2) for s, _ in ch] == [round(k * step, 2) for k in range(5)],
                  ", ".join("%s@%g" % (t, s) for s, t in ch))
            if ps["timing"] == "hold":
                check("8K %s: the name says the time per panorama" % label,
                      ", %gs each)" % ps["hold"] in os.path.basename(r["output"]), os.path.basename(r["output"]))
            if want == "gpu":
                with av.open(r["output"]) as c:
                    prof = c.streams.video[0].codec_context.profile
                check("8K HEVC is HEVC Main profile (hardware decoders play it)", prof == "Main", prof)
                if any(gpu.values()):
                    check("8K HEVC made on the GPU", r.get("encoder") in engine.GPU_ENCODER_NAMES,
                          "%s, read with %s" % (r.get("encoder"), r.get("decoder")))
                    if hwdec:
                        check("8K HEVC source read on the GPU", r.get("decoder") in engine.HWDEC_DEVICES,
                              str(r.get("decoder")))
                else:
                    skip("8K HEVC made on the GPU", "no GPU HEVC encoder here")
            else:
                check("8K %s made on the CPU (no GPU here encodes it at 7680 px)" % label, r.get("encoder") == want,
                      str(r.get("encoder")))

    print("\nGPU choices in a preset", flush=True)
    if gpu["hevc_qsv"]:
        r = run(clip8k, "standard", ["encoder=intel", "width=3840"], out=os.path.join(OUT, "intel"))
        ki = mp4meta.keyframe_info(r["output"]) if r["status"] == "done" else {"keyframes": 0, "frames": -1}
        check("encoder=intel: made on the Intel GPU (Quick Sync), every panorama a keyframe",
              r["status"] == "done" and r.get("encoder") == "hevc_qsv" and ki["keyframes"] == ki["frames"],
              r["message"])
    else:
        skip("encoder=intel", "no Intel Quick Sync HEVC encoder here")
    if gpu["hevc_videotoolbox"]:                           # 1.5: the Mac's GPU
        r = run(clip8k, "standard", ["encoder=apple", "width=3840"], out=os.path.join(OUT, "apple"))
        ki = mp4meta.keyframe_info(r["output"]) if r["status"] == "done" else {"keyframes": 0, "frames": -1}
        check("encoder=apple: made on the Apple GPU (VideoToolbox), every panorama a keyframe",
              r["status"] == "done" and r.get("encoder") == "hevc_videotoolbox" and ki["keyframes"] == ki["frames"],
              r["message"])
    else:
        skip("encoder=apple", "no Apple VideoToolbox HEVC encoder here")
    r = run(clip8k, "standard", ["encoder=cpu", "width=3840"], out=os.path.join(OUT, "cpu"))
    check("encoder=cpu: x265 and software decoding, as in 1.0",
          r["status"] == "done" and r.get("encoder") == "libx265" and r.get("decoder") == "software", r["message"])
    cpu_slideshow = r["output"] if r["status"] == "done" else None
    if cpu_slideshow:
        with av.open(cpu_slideshow) as c:
            prof = c.streams.video[0].codec_context.profile
        ki = mp4meta.keyframe_info(cpu_slideshow)
        check("x265 slideshow is HEVC Main (not Main Intra), every panorama still a keyframe",
              prof == "Main" and ki["keyframes"] == ki["frames"], "%s, %d of %d keyframes" % (prof, ki["keyframes"],
                                                                                         ki["frames"]))
    if engine.gpu_available("h264_nvenc", 1920, 960)[0]:
        r = run(clip8k, "any player", ["width=original", "encoder=nvidia"], out=os.path.join(OUT, "nvidia-h264"))
        check("encoder=nvidia, H.264 at 7680 px: made on the CPU, and the result says why",
              r["status"] == "done" and r.get("encoder") == "libx264" and "4096" in r["message"], r["message"])
    else:
        skip("encoder=nvidia H.264 fallback", "no NVIDIA H.264 encoder here")
    if engine.gpu_available("h264_videotoolbox", 1920, 960)[0]:
        r = run(clip8k, "any player", ["width=original", "encoder=apple"], out=os.path.join(OUT, "apple-h264"))
        check("encoder=apple, H.264 at 7680 px: made on the CPU, and the result says why",
              r["status"] == "done" and r.get("encoder") == "libx264" and "4096" in r["message"], r["message"])
    else:
        skip("encoder=apple H.264 fallback", "no Apple H.264 encoder here")

    print("\n8K 10-bit HEVC source (as some 8K cameras record)", flush=True)
    info = engine.probe(clip10)
    check("10-bit 8K clip detected as 360", info["kind"] == "360" and "10" in (info["pix_fmt"] or ""),
          "%s %s" % (info["kind"], info["pix_fmt"]))
    r = run(clip10, "standard")
    check("10-bit 8K slideshow made and checked", r["status"] == "done", r["message"])
    if hwdec:
        check("10-bit 8K HEVC read on the GPU", r.get("decoder") in engine.HWDEC_DEVICES, str(r.get("decoder")))
    r = run(clip10, "photos", ["width=original"])
    check("10-bit 8K photos made", r["status"] == "done" and r["frames"] >= 1, r["message"])

    print("\nThorough search (every 0.5 s) picks the same seconds", flush=True)
    r = run(clip8k, "photos", ["width=1920", "search=every"])
    names = sorted(os.listdir(r["output"])) if r["status"] == "done" else []
    check("every-0.5 s search picked the sharp seconds",
          [n[:5] for n in names] == ["0000s", "0006s", "0012s", "0018s", "0024s"], ", ".join(names))

    print("\nRepeats are skipped while the camera stands still (from 15 s on)", flush=True)
    r = run(clip8k, "standard", ["skip_unchanged=true", "width=1920", "timing=real"])
    check("skip unchanged dropped the one repeat (24 s = 18 s)",
          r["status"] == "done" and r.get("skipped_repeats") == 1 and r["frames"] == 4,
          "%s repeats skipped, %s panoramas" % (r.get("skipped_repeats"), r["frames"]))
    if r["status"] == "done":
        c = av.open(r["output"])
        dur = c.duration / 1e6
        c.close()
        check("real time: a skipped repeat keeps the full 25 s timeline", abs(dur - 25) < 0.5, "%.2f s" % dur)
        ch = chapters_of(r["output"])
        check("chapters only for the panoramas kept (no chapter for the repeat)",
              [t for _, t in ch] == ["0:00", "0:06", "0:12", "0:18"], ", ".join(t for _, t in ch))

    print("\nSound and the untagged 2:1 clip", flush=True)
    r = run(clip_untagged, "compact")
    c = av.open(r["output"])
    check("no sound by default", not c.streams.audio)
    c.close()
    check("untagged 2:1 clip gets 360 tags", bool(mp4meta.read_spherical(r["output"])["v1"]))
    r = run(clip_untagged, "compact", ["audio=copy", "interval=4", "timing=real"])
    check("sound copied when a preset asks", r["status"] == "done" and (r.get("check") or {}).get("audio"), r["message"])
    r = run(clip_untagged, "compact", ["audio=speech", "interval=3", "timing=real"])
    check("sound re-encoded (speech) when a preset asks",
          r["status"] == "done" and (r.get("check") or {}).get("audio"), r["message"])
    r = run(clip_untagged, "compact", ["timing=hold", "hold=2"])
    ok = r["status"] == "done"
    if ok:
        c = av.open(r["output"])
        dur = c.duration / 1e6
        c.close()
        ok = abs(dur - 2 * r["frames"]) < 0.2
    check("fixed time per panorama", ok, r["message"])
    if r["status"] == "done":
        ch = chapters_of(r["output"])
        secs = [int(t.split(":")[0]) * 60 + int(t.split(":")[1]) for _, t in ch]
        check("fixed time: a chapter every 2 s, named by its time in the original (window k = 5k..5k+5 s)",
              [round(s, 2) for s, _ in ch] == [0, 2, 4] and all(5 * k <= x < 5 * (k + 1) for k, x in enumerate(secs)),
              ", ".join("%s@%g" % (t, s) for s, t in ch))

    print("\nStereo top-bottom keeps its stereo tag", flush=True)
    r = run(clip_stereo, "compact")
    check("stereo output tagged top-bottom", mp4meta.read_spherical(r["output"])["stereo"] == "top-bottom")

    print("\nChaptered video (whole video at 12 fps, a chapter on the sharpest frame of every 2 s)", flush=True)
    encs = [("auto", None)] + [(e, n) for e, n in (("intel", "hevc_qsv"), ("nvidia", "hevc_nvenc"),
                                                    ("apple", "hevc_videotoolbox"))
                               if engine.gpu_available(n, 3840, 1920)[0]] + [("cpu", "libx265")]
    for enc, want in encs:
        r = run(clip_ch, "chapters", ["encoder=" + enc], out=os.path.join(OUT, "chapters-" + enc))
        ok = r["status"] == "done"
        check("chapters, encoder=%s: made and checked" % enc, ok, r["message"])
        if not ok:
            continue
        if want:
            check("chapters, encoder=%s: made with %s" % (enc, want), r.get("encoder") == want, str(r.get("encoder")))
        chs = chapters_of(r["output"])
        times = [t for t, _ in chs[1:]]
        check("chapters, encoder=%s: 'Start' at 0, then one on each sharp frame (odd frames too)" % enc,
              len(chs) == 5 and chs[0] == (0.0, "Start") and
              all(abs(t - i / 24.0) < 0.01 for t, i in zip(times, CHAPTER_SHARP)),
              " ".join("%.3f %s" % c for c in chs))
        check("chapters, encoder=%s: 12 fps plus the odd chapter frames (99 of 192)" % enc, r["frames"] == 99,
              str(r["frames"]))
        with av.open(r["output"]) as c:
            vs = c.streams.video[0]
            sizes = [(p.is_keyframe, p.size) for p in c.demux(vs) if p.pts is not None]
            has_audio = bool(c.streams.audio)
            dur = c.duration / 1e6
        keys = [z for k, z in sizes if k]
        other = sorted(z for k, z in sizes if not k)
        check("chapters, encoder=%s: the chapter frames are keyframes" % enc,
              len(keys) >= 4 and min(keys) > other[len(other) // 2],
              "keyframes %d, smallest %d B, median other %d B" % (len(keys), min(keys), other[len(other) // 2]))
        check("chapters, encoder=%s: sound kept, length 8 s" % enc, has_audio and abs(dur - 8) < 0.3,
              "%.2f s" % dur)
    r = run(clip_ch30, "chapters", ["encoder=auto"], out=os.path.join(OUT, "chapters-30fps"))
    ok = r["status"] == "done"
    check("chapters from 30 fps: made and checked", ok, r["message"])
    if ok:
        with av.open(r["output"]) as c:
            vs = c.streams.video[0]
            pts = sorted(float(p.pts * vs.time_base) for p in c.demux(vs) if p.pts is not None)
        chs = chapters_of(r["output"])
        gaps = [b - a for a, b in zip(pts, pts[1:])]
        check("chapters from 30 fps: 12 a second (48 frames in 4 s) plus the 2 chapter frames, not every second "
              "frame (60)", r["frames"] == 50 and len(pts) == 50, "%s frames" % r["frames"])
        check("chapters from 30 fps: no gap longer than 3 source frames",
              max(gaps) < 3 / 30 + 0.002, "longest %.3f s" % max(gaps))
        check("chapters from 30 fps: one on each sharp frame",
              [round(t * 30) for t, _ in chs[1:]] == list(CHAPTER_SHARP_30), " ".join("%.3f %s" % c for c in chs))
    r = run(clip_ch, "chapters", ["encoder=auto", "drop_blurry=20"], out=os.path.join(OUT, "chapters-cut20"))
    ok = r["status"] == "done"
    check("chapters, blurriest 20 % cut: made and checked", ok, r["message"])
    if ok:
        with av.open(r["output"]) as c:
            vs = c.streams.video[0]
            pts = sorted(float(q.pts * vs.time_base) for q in c.demux(vs) if q.pts is not None)
            dur = c.duration / 1e6
            has_audio = bool(c.streams.audio)
        chs = chapters_of(r["output"])
        check("chapters, blurriest 20 % cut: about a fifth of the 12 fps frames left out (99 -> about 79)",
              r.get("dropped_blurry") and 76 <= r["frames"] <= 82 and r["frames"] + r["dropped_blurry"] == 99,
              "%s frames, %s cut" % (r["frames"], r.get("dropped_blurry")))
        gap = max(b - a for a, b in zip(pts, pts[1:]))
        check("chapters, blurriest 20 % cut: never two neighbours cut (no frame held over 2/12 s)",
              gap <= 2 / 12.0 + 0.01, "longest %.3f s" % gap)
        check("chapters, blurriest 20 % cut: every chapter kept, first frame at 0, length and sound kept",
              len(chs) == 5 and pts[0] < 0.01 and abs(dur - 8) < 0.3 and has_audio,
              "%d chapters, first %.3f s, %.2f s" % (len(chs), pts[0], dur))
    print("\nCrop jobs: parts of a video (1.4)", flush=True)
    import jobs
    check("crop job times: 83.5 / 1:23 / 1:02:03 / empty",
          (jobs.parse_time("83.5"), jobs.parse_time("1:23"), jobs.parse_time("1:02:03"), jobs.parse_time("")) ==
          (83.5, 83.0, 3723.0, None))
    bad = 0
    for t in ("1:75", "abc", "1:2:3:4"):
        try:
            jobs.parse_time(t)
        except jobs.JobError:
            bad += 1
    check("crop job times: nonsense refused", bad == 3, "%d of 3" % bad)
    job = jobs.parse("# t\nsource: a.mp4\npreset: chapters\nsettings: drop_blurry=0\n\n| name | from | to | settings |\n"
                     "|---|---|---|---|\n| Part one | 0:02 | 6 | video_qp=30 |\n| Bad/name: x | | | |\n", OUT)
    r0 = job["rows"][0]
    check("crop job: header and rows read (source, preset, times, settings in order)",
          (r0["name"], r0["from"], r0["to"], r0["settings"], os.path.basename(r0["source"])) ==
          ("Part one", 2.0, 6.0, ["drop_blurry=0", "video_qp=30"], "a.mp4"), str(r0))
    check("crop job: output names safe for OneDrive",
          jobs.stem_for(job["rows"][1]) == "a - Bad_name_ x", jobs.stem_for(job["rows"][1]))
    errs = 0
    for text in ("no table here", "| from |\n|---|\n| 1 |", "source: a\npreset: x\n| name | to |\n|--|--|\n| a | 0 |",
                 "source: a\npreset: x\n| name | wrong |\n|--|--|\n| a | b |"):
        try:
            jobs.parse(text)
        except jobs.JobError:
            errs += 1
    check("crop job: broken files refused with a reason", errs == 4, "%d of 4" % errs)
    r = engine.convert(clip_ch, presets.normalize(dict(TEST_PRESETS["chapters"], encoder="auto")),
                       out_dir=os.path.join(OUT, "crop"), span=(2.0, 6.0), stem="crop 2-6")
    ok = r["status"] == "done"
    check("crop 2-6 s of a 12 fps video: made and checked", ok, r["message"])
    if ok:
        with av.open(r["output"]) as c:
            vs = c.streams.video[0]
            pts = sorted(float(q.pts * vs.time_base) for q in c.demux(vs) if q.pts is not None)
            dur = c.duration / 1e6
            has_audio = bool(c.streams.audio)
        check("crop 2-6 s: starts at 0, 4 s long, 12 fps, with sound",
              pts[0] < 0.01 and abs(dur - 4) < 0.2 and 47 <= len(pts) <= 51 and has_audio,
              "first %.3f, %.2f s, %d frames" % (pts[0], dur, len(pts)))
        check("crop 2-6 s: named after the row", os.path.basename(r["output"]).startswith("crop 2-6 ("),
              os.path.basename(r["output"]))
    r = engine.convert(clip_ch, presets.normalize(dict(TEST_PRESETS["chapters"])), out_dir=os.path.join(OUT, "crop"),
                       span=(5.0, 30.0), stem="crop past end")
    check("crop past the video's end refused", r["status"] == "failed" and "after the video" in r["message"],
          r["message"])
    p = presets.normalize(dict(TEST_PRESETS["chapters"], interval=6))
    old = presets.normalize({"name": "old", "output": "chapters", "chapter_qp": 24, "between_qp": 38})
    check("chapters: a preset saved with the two old quality settings loads with one (the chapter one)",
          old["video_qp"] == 24 and "between_qp" not in old, str(old.get("video_qp")))
    check("chapters: interval over 5 s refused", any("interval" in e for e in presets.validate(p)))

    print("\nBrowser pages (1.3): the result packed into one .html, read back, and opened in Edge and Chrome%s"
          % (" and in Safari's engine" if insta360.IS_MAC else ""), flush=True)
    pages = []
    r = run(clip8k, "photos", ["html=true"])
    ok = r["status"] == "done" and r["output"].endswith("(360 album 5s 3840px).html") and os.path.isfile(r["output"])
    check("photo album page made and checked", ok and (r.get("check") or {}).get("page", {}).get("ok"), r["message"])
    if ok:
        meta, n, _total, _sha = htmlpack.read_packed(r["output"])
        check("album holds the 5 sharp photos with their times and thumbnails",
              n == 5 and [i["label"] for i in meta["items"]] == ["0:00", "0:06", "0:12", "0:18", "0:24"]
              and all(i["thumb"].startswith("data:image/jpeg;base64,") for i in meta["items"]),
              ", ".join(i["label"] for i in meta["items"]))
        pages.append(r["output"])
    for label, clip, preset, over in (("HEVC slideshow", clip8k, "compact", ["html=true"]),
                                      ("H.264 slideshow", clip_untagged, "any player", ["html=true"]),
                                      ("12 fps video with sound", clip_ch, "chapters", ["html=true"])):
        r = run(clip, preset, over)
        ok = r["status"] == "done" and r["output"].endswith(".html")
        page = (r.get("check") or {}).get("page", {})
        check("%s page made, checked, in the streaming form" % label, ok and page.get("ok") and page.get("streaming"),
              r["message"])
        if ok:
            meta = htmlpack.read_packed(r["output"])[0]["video"]
            check("%s page lists its chapters%s" % (label, " and has sound" if preset == "chapters" else ""),
                  len(meta["chapters"]) == r.get("chapters", r["frames"]) and (preset != "chapters" or meta["audio"]),
                  "%d chapters, %s" % (len(meta["chapters"]), meta["mse"]))
            pages.append(r["output"])
    frames_dir = next((os.path.join(OUT, d) for d in sorted(os.listdir(OUT)) if "(360 frames" in d
                       and os.path.isdir(os.path.join(OUT, d))), None)
    if frames_dir:
        info = htmlpack.pack(frames_dir, width=2880)
        check("a folder of photos already on disk -> album, reduced to the width asked for",
              htmlpack.verify(info["output"], info)["ok"] and "2880 × 1440" in htmlpack.read_packed(
                  info["output"])[0]["subtitle"], os.path.basename(info["output"]))
        try:
            htmlpack.pack(frames_dir, width=2880)
            check("an existing page is not overwritten", False)
        except FileExistsError:
            check("an existing page is not overwritten", True)
    flat_dir = os.path.join(OUT, "not 360")
    os.makedirs(flat_dir, exist_ok=True)
    Image.new("RGB", (1920, 1080), (90, 120, 150)).save(os.path.join(flat_dir, "ordinary.jpg"))
    try:
        htmlpack.pack(flat_dir)
        check("ordinary (not 2:1) photos are refused", False)
    except ValueError as e:
        check("ordinary (not 2:1) photos are refused", "not a 360 photo" in str(e), str(e))
    limit = htmlpack.MAX_VIDEO_BYTES
    htmlpack.MAX_VIDEO_BYTES = 600 * 1000              # the estimate (about 760 KB) passes, the real 1.1 MB doesn't
    try:
        r = run(clip8k, "standard", ["width=1920", "html=true"], out=os.path.join(OUT, "too-big"))
    finally:
        htmlpack.MAX_VIDEO_BYTES = limit
    check("a video too big for a page is kept as the .mp4, and the result says so",
          r["status"] == "done" and r["output"].endswith(".mp4") and os.path.isfile(r["output"])
          and "no browser page" in r["message"], r["message"])
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
    import browsertest
    _ok, rows = browsertest.run(pages, quiet=True)
    for name in browsertest.HERE:
        mine = [x for x in rows if x[0] == name]
        if any(x[3] is None for x in mine):
            skip("pages open in %s" % name, mine[0][4])
            continue
        bad = ["%s: %s (%s)" % (x[1][-34:], x[2], x[4]) for x in mine if x[3] is False]
        check("%s, pages opened from disk: pictures show, drag and wheel work, arrow keys step, video plays "
              "(%d checks on %d pages)" % (name.capitalize(), len(mine), len(pages)), not bad and len(mine) > 0,
              "; ".join(bad))

    print("\nNever overwrites, never converts non-360", flush=True)
    r = run(clip8k, "standard")
    check("existing output is skipped, not overwritten", r["status"] == "skipped")
    r = run(clip_flat, "standard")
    check("ordinary video is skipped", r["status"] == "skipped", r["message"])

    print("\nA GPU run that fails part-way is redone on the CPU", flush=True)
    if any(gpu.values()):
        real_add = engine._VideoWriter.add

        def flaky(self, pick):
            if self.st.codec_context.name in engine.GPU_ENCODER_NAMES and self.count >= 1:
                raise RuntimeError("simulated GPU failure")
            return real_add(self, pick)
        engine._VideoWriter.add = flaky
        try:
            r = run(clip8k, "standard", ["width=1920"], out=os.path.join(OUT, "gpu-fails"))
        finally:
            engine._VideoWriter.add = real_add
            engine._gpu_state.clear()
        check("GPU failure: redone on the CPU, checked, and the result says so",
              r["status"] == "done" and r.get("encoder") == "libx265" and r.get("made_on") == "CPU"
              and "run failed (RuntimeError: simulated GPU failure) and was redone" in r["message"], r["message"])
    else:
        skip("GPU failure fallback", "no GPU HEVC encoder here")

    peak = peak_mb()
    check("peak memory of the 8K conversions under 3 GB", peak < 3072, "%.0f MB" % peak)

    # after the memory check: what these use would count there too
    print("\nInsta360 clips: what the app makes of the SDK's answers", flush=True)
    pretend_sdk_checks(clip_fish, clip_ch)
    real_stitcher_checks()

    print("\nMany files at once, timelapses and TimeShifts, the window's page", flush=True)
    import batchtest
    for name, ok, detail in batchtest.run():
        RESULTS.append((name, ok, detail))
    failed = [n for n, ok, _ in RESULTS if not ok]
    print("\n%d checks, %d failed%s%s" % (len(RESULTS), len(failed), (": " + "; ".join(failed)) if failed else "",
                                         ("; %d skipped (no such GPU here)" % len(SKIPPED)) if SKIPPED else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
