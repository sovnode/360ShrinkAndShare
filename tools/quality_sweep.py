"""Quality sweep for the presets (2026-12-14): run one preset at several quality settings on one video and measure,
for each, the file size and how much detail it keeps against a near-lossless run of the same preset (same frames).

    python tools\\quality_sweep.py SOURCE OUTDIR "Preset name" [value ...]

The quality setting swept is the preset's own: video_qp (12 fps video), crf (slideshows) or jpeg_quality (photos).
Measures, on the middle half of the picture's height (what a viewer looks at), full resolution, luma:
  ssim  structural similarity (1 = identical; about 0.98+ hard to tell apart when zoomed in)
  psnr  dB (higher = closer)
Writes OUTDIR\\<preset>\\results.json and a crop sheet of one detailed spot at every setting (2x zoom).
"""
import glob
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import paths  # noqa: E402

paths.add_pylib()
import av  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

import engine  # noqa: E402
import presets  # noqa: E402

DEFAULT_VALUES = {"video_qp": [26, 29, 32, 35, 38, 41], "crf_hevc": [26, 28, 30, 32, 34, 36],
                  "crf_h264": [20, 22, 24, 26, 28, 30], "jpeg_quality": [70, 75, 80, 85, 88, 92]}
REFERENCE = {"video_qp": 14, "crf_hevc": 14, "crf_h264": 12, "jpeg_quality": 98}
SAMPLES = 8          # frames compared per run


def key_of(p):
    if p["output"] == "chapters":
        return "video_qp", "video_qp"
    if p["output"] == "photos":
        return "jpeg_quality", "jpeg_quality"
    return "crf", "crf_" + ("h264" if p["codec"] == "h264" else "hevc")


def frames_of(out, p):
    """-> list of luma arrays (uint8) of the output, at most SAMPLES evenly spread; and a list of RGB arrays."""
    if p["output"] == "photos":
        files = sorted(glob.glob(os.path.join(out, "*.jpg")))
        pick = files[:: max(1, len(files) // SAMPLES)][:SAMPLES]
        rgb = [np.asarray(Image.open(f).convert("RGB")) for f in pick]
    else:
        with av.open(out) as c:                       # count first: an 8K video does not fit in memory
            n = sum(1 for k in c.demux(c.streams.video[0]) if k.pts is not None)
        pick = set(list(range(0, n, max(1, n // SAMPLES)))[:SAMPLES])
        rgb = []
        with av.open(out) as c:
            for i, f in enumerate(c.decode(video=0)):
                if i in pick:
                    rgb.append(f.to_ndarray(format="rgb24"))
    luma = [(0.299 * r[..., 0] + 0.587 * r[..., 1] + 0.114 * r[..., 2]).astype(np.float32) for r in rgb]
    return luma, rgb


def band(a):
    h = a.shape[0]
    return a[h // 4: 3 * h // 4]


def _box(x, k=8):
    c = np.cumsum(np.cumsum(np.pad(x, ((1, 0), (1, 0))), 0), 1)
    return (c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]) / (k * k)


def ssim(a, b):
    a, b = band(a).astype(np.float64), band(b).astype(np.float64)
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    ma, mb = _box(a), _box(b)
    va, vb, cov = _box(a * a) - ma * ma, _box(b * b) - mb * mb, _box(a * b) - ma * mb
    s = ((2 * ma * mb + c1) * (2 * cov + c2)) / ((ma * ma + mb * mb + c1) * (va + vb + c2))
    return float(s.mean())


def psnr(a, b):
    d = band(a).astype(np.float64) - band(b).astype(np.float64)
    mse = float((d * d).mean())
    return 99.0 if mse == 0 else 10 * np.log10(255 * 255 / mse)


def size_of(out):
    if os.path.isdir(out):
        return sum(os.path.getsize(f) for f in glob.glob(os.path.join(out, "*")))
    return os.path.getsize(out)


def run_one(src, p, key, value, folder):
    q = dict(p, html=False, menu=False, **{key: value})
    os.makedirs(folder, exist_ok=True)
    t = time.time()
    r = engine.convert(src, presets.normalize(q), out_dir=folder)
    if r["status"] != "done":
        raise RuntimeError("%s=%s: %s" % (key, value, r["message"]))
    return r["output"], time.time() - t


def detail_spot(luma):
    """The 512x288 window with the most fine detail in the middle band of the first frame."""
    a = luma
    h, w = a.shape
    best, where = -1, (0, 0)
    for y in range(h // 4, 3 * h // 4 - 288, 96):
        for x in range(0, w - 512, 128):
            win = a[y:y + 288, x:x + 512]
            v = float(np.abs(np.diff(win, axis=1)).mean() + np.abs(np.diff(win, axis=0)).mean())
            if v > best:
                best, where = v, (y, x)
    return where


def main():
    src, outdir, name = sys.argv[1], sys.argv[2], sys.argv[3]
    allp = {p["name"]: p for p in presets.load()}
    p = presets.normalize(allp[name])
    key, kind = key_of(p)
    values = [int(v) for v in sys.argv[4:]] or DEFAULT_VALUES[kind]
    tag = os.path.splitext(os.path.basename(src))[0][:40]
    base = os.path.join(outdir, name.replace("(", "").replace(")", ""), tag)
    os.makedirs(base, exist_ok=True)
    print("%s on %s: %s %s (reference %d)" % (name, tag, key, values, REFERENCE[kind]), flush=True)
    ref_out, _ = run_one(src, p, key, REFERENCE[kind], os.path.join(base, "ref"))
    ref_l, ref_rgb = frames_of(ref_out, p)
    y, x = detail_spot(ref_l[0])
    crops = [("reference %d" % REFERENCE[kind], ref_rgb[0][y:y + 288, x:x + 512])]
    rows = []
    for v in values:
        out, secs = run_one(src, p, key, v, os.path.join(base, "%s %d" % (key, v)))
        lum, rgb = frames_of(out, p)
        if len(lum) != len(ref_l):
            print("  %s=%d: %d frames vs %d in the reference, skipped" % (key, v, len(lum), len(ref_l)))
            continue
        s = [ssim(a, b) for a, b in zip(lum, ref_l)]
        ps = [psnr(a, b) for a, b in zip(lum, ref_l)]
        row = {"value": v, "mb": round(size_of(out) / 1e6, 2), "ssim": round(float(np.mean(s)), 4),
               "ssim_min": round(float(np.min(s)), 4), "psnr": round(float(np.mean(ps)), 2), "secs": round(secs, 1)}
        rows.append(row)
        print("  %s=%-3d %8.2f MB  ssim %.4f (min %.4f)  psnr %.2f dB  %.0f s" % (
            key, v, row["mb"], row["ssim"], row["ssim_min"], row["psnr"], secs), flush=True)
        crops.append(("%s %d  %.1f MB  ssim %.3f" % (key, v, row["mb"], row["ssim"]), rgb[0][y:y + 288, x:x + 512]))
        del lum, rgb
    json.dump({"preset": name, "source": src, "key": key, "reference": REFERENCE[kind],
               "ref_mb": round(size_of(ref_out) / 1e6, 2), "rows": rows}, open(os.path.join(base, "results.json"), "w"),
              indent=1)
    cols = 2
    W, H = 1024, 576
    sheet = Image.new("RGB", (cols * W, ((len(crops) + 1) // cols) * (H + 24)), "white")
    d = ImageDraw.Draw(sheet)
    for i, (label, c) in enumerate(crops):
        cx, cy = (i % cols) * W, (i // cols) * (H + 24)
        sheet.paste(Image.fromarray(np.ascontiguousarray(c)).resize((W, H), Image.NEAREST), (cx, cy + 24))
        d.text((cx + 6, cy + 5), label, fill="black")
    sheet.save(os.path.join(base, "crops.png"))
    print("  ->", base, flush=True)


if __name__ == "__main__":
    main()
