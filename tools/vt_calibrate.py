"""Calibrate the Apple GPU (VideoToolbox) against the CPU encoders (1.5, macOS only).

VideoToolbox has no crf and no quantizer, only a constant quality 1-100. This finds, for every crf of the
slideshow presets (x265 / x264) and every qp of the 12 fps video (x265), the VideoToolbox quality that gives the
same picture quality (PSNR of the luma against the frame the encoders were given), the way 1.1 calibrated NVENC
and Quick Sync. The encoders are set up by the app's own code (engine._video_stream, engine._chapter_stream).

    python3 tools/vt_calibrate.py OUTDIR INPUT [INPUT ...]

INPUT: 360 videos (6 frames spread over each; 2 s at 12 fps from the middle for the 12 fps video) or 360 photos
(equirectangular JPEGs; for the 12 fps video each photo is turned slowly, 0.5 degrees a frame, with a little
sensor noise, since a still has no motion of its own). Prints the tables for engine.VT_QUALITY and
engine.VT_CHAPTER_QUALITY and writes OUTDIR/vt-calibration.json.
"""
import json
import math
import os
import sys
import time
from fractions import Fraction

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import paths  # noqa: E402

paths.add_pylib()
import av  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

import engine  # noqa: E402
import presets  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
WIDTHS = {"hevc": (2880, 3840, 5760, 7680), "h264": (2880, 3840)}       # H.264 on the GPU: up to 4096 px
CRFS = {"hevc": (24, 27, 30, 32, 34, 36), "h264": (18, 21, 24, 27, 30)}
QPS = (22, 26, 29, 32, 35, 38, 41)
VT_SWEEP = list(range(10, 96, 5))
CHAPTER_WIDTH = 3840
FRAMES_PER_INPUT = 6


def _yuv(rgb, w):
    h = w // 2
    f = av.VideoFrame.from_ndarray(rgb, format="rgb24")
    return f.reformat(width=w, height=h, format="yuv420p", interpolation="AREA")


def _luma(frame):
    h = frame.height
    return frame.reformat(format="yuv420p").to_ndarray()[:h].astype(np.float64)


def psnr(refs, outs):
    mse = np.mean([np.mean((a - b) ** 2) for a, b in zip(refs, outs)])
    return 99.0 if mse == 0 else 10 * math.log10(255.0 ** 2 / mse)


def stills(inputs):
    """-> RGB arrays: FRAMES_PER_INPUT spread over each video; each photo, and the photo turned half way round."""
    out = []
    for path in inputs:
        if path.lower().endswith((".jpg", ".jpeg", ".png", ".tif", ".tiff")):
            a = np.asarray(Image.open(path).convert("RGB"))
            out += [a, np.roll(a, a.shape[1] // 2, axis=1)]
            continue
        with av.open(path) as c:
            vs = c.streams.video[0]
            dur = float(vs.duration * vs.time_base) if vs.duration else c.duration / 1e6
            for k in range(FRAMES_PER_INPUT):
                t = dur * (k + 0.5) / FRAMES_PER_INPUT
                c.seek(int(t / vs.time_base), stream=vs, backward=True)
                for fr in c.decode(vs):
                    if float(fr.pts * vs.time_base) >= t - 0.05:
                        out.append(fr.to_ndarray(format="rgb24"))
                        break
    return out


def motion(inputs, w, seconds=2.0):
    """-> clips (lists of yuv420p frames at width w, 12 fps) for the 12 fps video's calibration."""
    clips = []
    rng = np.random.default_rng(7)
    for path in inputs:
        frames = []
        if path.lower().endswith((".jpg", ".jpeg", ".png", ".tif", ".tiff")):
            big = np.asarray(_yuv(np.asarray(Image.open(path).convert("RGB")), w * 2).to_ndarray(format="rgb24"))
            for i in range(int(seconds * 12)):
                shift = i * (w * 2) * 0.5 / 360.0                   # 0.5 degrees a frame, at twice the size
                a = np.roll(big, -int(shift), axis=1)
                a = np.clip(a.astype(np.int16) + rng.normal(0, 1.5, a.shape).astype(np.int16), 0, 255).astype(np.uint8)
                frames.append(_yuv(a, w))
        else:
            with av.open(path) as c:
                vs = c.streams.video[0]
                dur = float(vs.duration * vs.time_base) if vs.duration else c.duration / 1e6
                t0 = max(0.0, dur / 2 - seconds / 2)
                c.seek(int(t0 / vs.time_base), stream=vs, backward=True)
                mark = t0
                for fr in c.decode(vs):
                    t = float(fr.pts * vs.time_base)
                    if t + 1e-6 < mark:
                        continue
                    frames.append(_yuv(fr.to_ndarray(format="rgb24"), w))
                    mark += 1 / 12.0
                    if len(frames) >= seconds * 12:
                        break
        clips.append(frames)
    return clips


def _decode(path):
    with av.open(path) as c:
        return [_luma(f) for f in c.decode(video=0)]


def slideshow_run(frames, w, codec, encoder, value, tmp):
    """frames (yuv420p) as an all-intra slideshow, set up the app's way. value: crf (CPU) or quality (GPU)."""
    p = presets.normalize(dict(codec=codec, crf=value if not encoder.endswith("_videotoolbox") else 30,
                               keyframe_every=1, timing="hold", hold=1.0, speed="fast"))
    saved = engine.gpu_qp
    engine.gpu_qp = lambda name, crf, width: value                 # the GPU gets this quality as it is
    try:
        with av.open(tmp, "w", format="mp4") as oc:
            st, pix = engine._video_stream(oc, p, w, w // 2, encoder)
            for i, f in enumerate(frames):
                g = f.reformat(format=pix)
                g.pts, g.time_base = i * 1000, Fraction(1, 1000)
                g.pict_type = av.video.frame.PictureType.I        # every panorama a keyframe (_VideoWriter)
                for pkt in st.encode(g):
                    oc.mux(pkt)
            for pkt in st.encode(None):
                oc.mux(pkt)
    finally:
        engine.gpu_qp = saved
    return os.path.getsize(tmp), psnr([_luma(f) for f in frames], _decode(tmp))


def chapter_run(clip, w, encoder, value, tmp):
    """A 12 fps clip set up the app's way (one constant qp / quality, a forced keyframe every 2 s)."""
    p = presets.normalize(dict(output="chapters", video_qp=min(51, max(10, value)), speed="medium"))
    saved = engine.chapter_vt_quality
    engine.chapter_vt_quality = lambda qp: value
    tb = Fraction(1, 12)
    try:
        with av.open(tmp, "w", format="mp4") as oc:
            st, pix = engine._chapter_stream(oc, p, w, w // 2, encoder, tb)
            for i, f in enumerate(clip):
                g = f.reformat(format=pix)
                g.pts, g.time_base = i, tb
                g.pict_type = av.video.frame.PictureType.I if i % 24 == 0 else av.video.frame.PictureType.NONE
                for pkt in st.encode(g):
                    oc.mux(pkt)
            for pkt in st.encode(None):
                oc.mux(pkt)
    finally:
        engine.chapter_vt_quality = saved
    return os.path.getsize(tmp), psnr([_luma(f) for f in clip], _decode(tmp))


def match(curve, target):
    """curve [(quality, psnr, size)] sorted by quality: the quality (interpolated) whose psnr is target."""
    for (q1, p1, s1), (q2, p2, s2) in zip(curve, curve[1:]):
        if p1 <= target <= p2 and p2 > p1:
            f = (target - p1) / (p2 - p1)
            return q1 + f * (q2 - q1), s1 * (s2 / s1) ** f
    return (curve[0][0], curve[0][2]) if target < curve[0][1] else (curve[-1][0], curve[-1][2])


def main():
    if len(sys.argv) < 3 or sys.platform != "darwin":
        print(__doc__)
        return 2
    out, inputs = sys.argv[1], sys.argv[2:]
    os.makedirs(out, exist_ok=True)
    tmp = os.path.join(out, "calibrate.tmp.mp4")
    res = {"inputs": [os.path.basename(i) for i in inputs], "slideshow": {}, "chapters": {}}
    rgb = stills(inputs)
    print("%d frames from %d inputs" % (len(rgb), len(inputs)), flush=True)
    for codec, widths in WIDTHS.items():
        cpu = engine.CODECS[codec]
        gpu = engine.GPU_ENCODERS[(codec, "apple")]
        res["slideshow"][gpu] = {}
        for w in widths:
            frames = [_yuv(a, w) for a in rgb]
            t = time.time()
            curve = [(q,) + slideshow_run(frames, w, codec, gpu, q, tmp)[::-1] for q in VT_SWEEP]
            row = {}
            for crf in CRFS[codec]:
                size, ps = slideshow_run(frames, w, codec, cpu, crf, tmp)
                q, gsize = match(curve, ps)
                row[crf] = {"quality": round(q, 1), "psnr": round(ps, 2), "cpu_bytes": size, "gpu_bytes": int(gsize)}
            res["slideshow"][gpu][w] = row
            print("%s %d px (%.0f s): %s" % (gpu, w, time.time() - t, ", ".join(
                "crf %d -> q %.0f (%+.0f%% size)" % (c, r["quality"], 100.0 * (r["gpu_bytes"] / r["cpu_bytes"] - 1))
                for c, r in row.items())), flush=True)
    del rgb
    clips = motion(inputs, CHAPTER_WIDTH)
    rows = {}
    for k, clip in enumerate(clips):
        curve = [(q,) + chapter_run(clip, CHAPTER_WIDTH, "hevc_videotoolbox", q, tmp)[::-1] for q in VT_SWEEP]
        for qp in QPS:
            size, ps = chapter_run(clip, CHAPTER_WIDTH, "libx265", qp, tmp)
            q, gsize = match(curve, ps)
            rows.setdefault(qp, []).append((q, ps, size, gsize))
        print("12 fps clip %d of %d measured" % (k + 1, len(clips)), flush=True)
    for qp, vals in rows.items():
        res["chapters"][qp] = {"quality": round(float(np.mean([v[0] for v in vals])), 1),
                               "psnr": round(float(np.mean([v[1] for v in vals])), 2),
                               "size_change": round(float(np.mean([v[3] / v[2] - 1 for v in vals])), 3)}
    os.remove(tmp)
    with open(os.path.join(out, "vt-calibration.json"), "w") as f:
        json.dump(res, f, indent=1)
    print("\nVT_QUALITY = {")
    for gpu, by_w in res["slideshow"].items():
        print('    "%s": {%s},' % (gpu, ",\n          ".join(
            "%d: {%s}" % (w, ", ".join("%d: %d" % (c, round(r["quality"])) for c, r in row.items()))
            for w, row in by_w.items())))
    print("}\nVT_CHAPTER_QUALITY = {%s}" % ", ".join("%d: %d" % (qp, round(r["quality"]))
                                                   for qp, r in res["chapters"].items()))
    for qp, r in res["chapters"].items():
        print("  12 fps qp %d -> q %.1f (PSNR %.1f dB, GPU file %+.0f%%)" % (qp, r["quality"], r["psnr"],
                                                                            100 * r["size_change"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
