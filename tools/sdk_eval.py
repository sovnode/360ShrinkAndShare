"""Compare Insta360 SDK stitch settings on one clip: time, graphics memory, size, sharpness, noise, colour,
and the size of the 12 fps video made from each stitch. Writes results.json, results.csv and crop sheets.

  python tools\\sdk_eval.py CLIP.insv OUTDIR [--only name,name] [--preset NAME] [--qp 35]

Each variant is the saved defaults plus the overrides in VARIANTS. A variant already stitched in OUTDIR is reused.
"""
import argparse
import csv
import json
import os
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import paths  # noqa: E402

paths.add_pylib()
import av  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

import engine  # noqa: E402
import insta360  # noqa: E402
import presets as presetlib  # noqa: E402

BASE = {"stitch_type": "optflow", "accessory": "auto"}
VARIANTS = [
    ("optflow", {}),
    ("accessory none", {"accessory": "none"}),
    ("template", {"stitch_type": "template"}),
    ("dynamicstitch", {"stitch_type": "dynamicstitch"}),
    ("aistitch", {"stitch_type": "aistitch"}),
    ("stitch fusion", {"stitch_fusion": True}),
    ("denoise", {"denoise": True}),
    ("colorplus", {"colorplus": True}),
    ("deflicker", {"deflicker": True}),
    ("defringe", {"defringe": True}),
    ("10-bit", {"ten_bit": True}),
    ("bitrate 140", {"bitrate_mbps": 140}),
]
TIMES = (3.0, 9.0, 15.0, 21.0, 26.0)


def gpu_watch(state):
    while not state["stop"]:
        try:
            q = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                               capture_output=True, text=True, timeout=10, creationflags=0x08000000)
            state["peak"] = max(state["peak"], int(q.stdout.strip().splitlines()[0]))
        except Exception:  # noqa: BLE001
            pass
        time.sleep(1)


def frames_at(path, times):
    """Grey (float32) and RGB (uint8) arrays of the first frame at or after each time."""
    out = []
    with av.open(path) as c:
        vs = c.streams.video[0]
        vs.thread_type = "AUTO"
        for t in times:
            c.seek(int(t / vs.time_base), stream=vs, backward=True)
            for fr in c.decode(vs):
                if fr.time is not None and fr.time >= t - 1e-3:
                    rgb = fr.to_ndarray(format="rgb24")
                    out.append((fr.time, rgb))
                    break
    return out


def laplacian_var(g):
    lap = g[1:-1, 1:-1] * 4 - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:]
    return float(lap.var())


def noise_sigma(g):
    """Immerkaer's fast noise estimate on the flattest quarter of 64 px tiles (texture left out)."""
    k = (g[:-2, :-2] - 2 * g[:-2, 1:-1] + g[:-2, 2:] - 2 * g[1:-1, :-2] + 4 * g[1:-1, 1:-1] - 2 * g[1:-1, 2:]
         + g[2:, :-2] - 2 * g[2:, 1:-1] + g[2:, 2:])
    h, w = k.shape
    t = 64
    k = np.abs(k[:h // t * t, :w // t * t]).reshape(h // t, t, w // t, t)
    gg = g[1:h // t * t + 1, 1:w // t * t + 1].reshape(h // t, t, w // t, t)
    tex = gg.std(axis=(1, 3))
    per = k.mean(axis=(1, 3)) * np.sqrt(np.pi / 2) / 6
    flat = per[tex <= np.quantile(tex, 0.25)]
    return float(np.median(flat))


def measure(path):
    sharp, noise, sat, lum = [], [], [], []
    rgbs = []
    for t, rgb in frames_at(path, TIMES):
        h = rgb.shape[0]
        band = rgb[int(h * 0.2):int(h * 0.8)].astype(np.float32)   # middle 60 %: no stretched poles
        g = band @ np.array([0.299, 0.587, 0.114], np.float32)
        sharp.append(laplacian_var(g))
        noise.append(noise_sigma(g))
        mx, mn = band.max(axis=2), band.min(axis=2)
        sat.append(float(np.mean((mx - mn) / np.maximum(mx, 1))))
        lum.append(float(g.mean()))
        rgbs.append(rgb)
    return {"sharpness": float(np.mean(sharp)), "noise": float(np.mean(noise)), "saturation": float(np.mean(sat)),
            "brightness": float(np.mean(lum))}, rgbs


def crops(rgbs, w):
    """Three 640x400 crops of frame 2 (the seams at a quarter and three quarters across, and the front)."""
    rgb = rgbs[1]
    h = rgb.shape[0]
    y = h // 2 - 200
    out = []
    for cx in (w // 4, 3 * w // 4, w // 2):
        out.append(rgb[y:y + 400, cx - 320:cx + 320])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("clip")
    ap.add_argument("out")
    ap.add_argument("--only")
    ap.add_argument("--preset", default="Reduce frame rate to 12fps")
    ap.add_argument("--qp", type=int, default=35)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    rpath = os.path.join(a.out, "results.json")
    results = json.load(open(rpath, encoding="utf-8")) if os.path.exists(rpath) else {}
    want = set(x.strip() for x in a.only.split(",")) if a.only else None
    pre = presetlib.apply_overrides(presetlib.find(a.preset), ["video_qp=%d" % a.qp])
    sheet_rows = []
    for name, ov in VARIANTS:
        if want and name not in want:
            continue
        settings = insta360.normalize(dict(BASE, **ov))
        stitch = os.path.join(a.out, "%s.mp4" % name)
        r = results.get(name, {})
        if not os.path.exists(stitch):
            print("[%s] stitching ..." % name, flush=True)
            st = {"stop": False, "peak": 0}
            th = threading.Thread(target=gpu_watch, args=(st,), daemon=True)
            th.start()
            t0 = time.time()
            try:
                insta360.stitch(a.clip, stitch, settings=settings)
                r = {"settings": insta360.changed(settings) or "defaults", "stitch_s": round(time.time() - t0, 1)}
            except Exception as e:  # noqa: BLE001
                r = {"settings": insta360.changed(settings), "error": str(e), "stitch_s": round(time.time() - t0, 1)}
                print("    FAILED: %s" % e, flush=True)
            st["stop"] = True
            th.join()
            r["gpu_peak_mib"] = st["peak"]
        if "error" in r:
            results[name] = r
            continue
        info = engine.probe(stitch)
        r.update(stitch_mb=round(os.path.getsize(stitch) / 1e6, 1), pix_fmt=info.get("pix_fmt"),
                 stitch_mbps=round(info["bitrate"] / 1e6, 1) if info.get("bitrate") else None)
        m, rgbs = measure(stitch)
        r.update({k: round(v, 3 if k in ("saturation",) else 2) for k, v in m.items()})
        twelve = os.path.join(a.out, "12fps")
        os.makedirs(twelve, exist_ok=True)
        done = [f for f in os.listdir(twelve) if f.startswith(name + " (")]
        if not done:
            print("[%s] 12 fps at qp %d ..." % (name, a.qp), flush=True)
            res = engine.convert(stitch, pre, out_dir=twelve)
            r["twelve_mb"] = round((res.get("output_size") or 0) / 1e6, 1)
            r["twelve_s"] = res.get("elapsed")
            r["twelve_status"] = res["status"]
        sheet_rows.append((name, crops(rgbs, info["width"])))
        results[name] = r
        print("[%s] %s" % (name, {k: v for k, v in r.items() if k != "settings"}), flush=True)
        with open(rpath, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=1)
    # crop sheet: one row per variant, three crops across, name on the left
    if sheet_rows:
        from PIL import ImageDraw
        cw, ch, lw = 640, 400, 190
        img = Image.new("RGB", (lw + 3 * cw, ch * len(sheet_rows)), "white")
        d = ImageDraw.Draw(img)
        for i, (name, cs) in enumerate(sheet_rows):
            d.text((8, i * ch + ch // 2), name, fill="black")
            for j, c in enumerate(cs):
                img.paste(Image.fromarray(np.ascontiguousarray(c)), (lw + j * cw, i * ch))
        img.save(os.path.join(a.out, "crops %s.png" % time.strftime("%H-%M-%S")))
    with open(rpath, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=1)
    keys = ["settings", "stitch_s", "gpu_peak_mib", "stitch_mb", "stitch_mbps", "pix_fmt", "sharpness", "noise",
            "saturation", "brightness", "twelve_mb", "twelve_s", "error"]
    with open(os.path.join(a.out, "results.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["variant"] + keys)
        for name, _ in VARIANTS:
            if name in results:
                w.writerow([name] + [results[name].get(k) for k in keys])


if __name__ == "__main__":
    main()
