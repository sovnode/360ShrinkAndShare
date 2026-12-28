"""360 Shrink and Share - command line (for scripts and bulk runs). The window is app.pyw.

  python shrink360.py presets [--json]
  python shrink360.py probe FILE... [--preset NAME] [--allow-download] [--json]
  python shrink360.py scan FOLDER... [--min-mb 20] [--include-appdata] [--preset NAME] [--report out.csv] [--json]
  python shrink360.py convert FILE... --preset NAME [--html] [--out DIR] [--set key=value ...] [--keep-stitch]
                                     [--sdk key=value ...] [--allow-download] [--quiet] [--json]
  python shrink360.py sdk [--set key=value ...] [--reset] [--json]
        (is the Insta360 SDK here; its stitch settings, which --set / --reset change for good)
  python shrink360.py html PATH... [--out DIR] [--width N|original] [--quality Q] [--json]
        (a 360 .mp4, or a folder of 360 photos, that is already on disk -> one .html browser page beside it. A page
         made here before -> the same in today's viewer, as a new page beside it, e.g. when its map stopped working)
  python shrink360.py photos PATH... [--out DIR] [--title T] [--movie] [--no-album] [--hold S] [--keep-stitched]
                              [--json]
        (1.6: 360 photos, such as interval shooting: .insp (stitched here, Mac) or 360 JPEGs, files or folders ->
         one browser album with a street / terrain / lidar / satellite map when they have GPS, plus a .gpx;
         --movie also makes an 8K slideshow movie, --hold S seconds a photo (default 2))
  python shrink360.py batch PATH... [--make small,slides,photos,page,full,each,album,movie] [--preset NAME]
                             [--out DIR | --next-to-originals] [--set small.fps=24 ...] [--check] [--json]
        (1.7: many files or a whole camera card, photos and videos mixed, one after another with one set of choices.
         One that fails doesn't stop the others. small, slides, photos, page, full: from every video; each, album,
         movie: from the photos. --check only says what would be made)
  python shrink360.py recycle FILE... [--yes] [--json]
  python shrink360.py gpu [--json]                            (what the GPUs here can encode and decode)
  python shrink360.py log [--last N] [--json]
  python shrink360.py menu install|remove|status
  python shrink360.py job JOB.md [--check] [--allow-download] [--json]
        (crop job: each row of a markdown table = part of a 360 video -> its own output with any preset)
  python shrink360.py job --template NEW.md                    (write a crop job to fill in)
  python shrink360.py skill [--to FOLDER]     (the AI-assistant skill -> Downloads: folder + .zip)
  python shrink360.py docs                    (where the help files are: QUICK-HELP.md, REFERENCE.md)

Full description of every command, setting and file format, written for AI assistants: docs\\REFERENCE.md.

FILE may be @list.txt (one path per line). Nothing is ever overwritten; originals are only touched by
'recycle --yes', which sends them to the Recycle Bin and only when the log holds a checked conversion
of exactly that file. Online-only OneDrive files are skipped unless --allow-download is given.
Conversions use the GPU when the preset's encoder allows it (--set encoder=cpu for the CPU only).
FILE may be an Insta360 camera clip (.insv): with Insta360's Media SDK on this PC it is stitched to an 8K 360
video first (in the work folder; --keep-stitch also saves it as '<clip> (8K stitch).mp4'), then converted.
--html packs the result of any preset into one .html file that opens in Edge or Chrome with its own 360 viewer
(a video or slideshow plays there without VLC; photos become an album with arrow keys and thumbnails).
"""
import argparse
import csv
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import paths  # noqa: E402

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass


def _files(items):
    out = []
    for it in items:
        if it.startswith("@"):
            with open(it[1:], encoding="utf-8-sig") as f:
                out += [ln.strip().strip('"') for ln in f if ln.strip() and not ln.lstrip().startswith("#")]
        else:
            out.append(it)
    return out


def cmd_batch(a):
    import batch
    import engine
    import insta360
    import presets
    import settings
    choice = batch.tidy({})
    if a.preset:
        try:
            k, c = batch.from_preset(presets.find(a.preset))
        except KeyError as e:
            print(e.args[0], file=sys.stderr)
            return 2
        choice[k], choice["video"] = c, [k]
    if a.make:
        want = [x.strip() for x in a.make.split(",") if x.strip()]
        odd = [x for x in want if x not in batch.VIDEO + batch.PHOTO]
        if odd:
            print("--make doesn't know %s. There are: %s" % (", ".join(odd), ", ".join(batch.VIDEO + batch.PHOTO)),
                  file=sys.stderr)
            return 2
        if not a.preset:
            choice["video"] = [x for x in want if x in batch.VIDEO]
        choice["photo"] = [x for x in want if x in batch.PHOTO]
    for x in a.set or []:
        name, eq, v = x.partition("=")
        k, _, key = name.partition(".")
        if not eq or key not in batch.KNOBS.get(k, {}):
            print("--set needs OUTPUT.NAME=VALUE, for example small.fps=24. There are: %s" % ", ".join(
                "%s.%s" % (k, y) for k, l in batch.KNOBS.items() for y in l), file=sys.stderr)
            return 2
        choice[k][key] = batch.knob(k, key, v)
    engine.cleanup_work()
    found = batch.find(_files(a.files))
    items = sorted(found.items, key=batch.order)
    batch.estimate_places(items)
    place = {"mode": "next" if a.next_to_originals else "folder", "folder": os.path.abspath(a.out or batch.default_folder())}
    b = batch.Batch(items, choice, place, insta360.load_settings(), settings.load().get("encoder", "auto"))
    if a.check:
        rows = [dict(it.public(), path=it.path, outputs=it.outs(b.choice), about=sum(
            batch.bytes_for(it, k, b.choice) for k in it.outs(b.choice) if k not in ("album", "movie")) if not it.why else 0)
            for it in items]
        if a.json:
            _dump({"files": rows, "left_out": {"not_360": found.others, "made_by_this_app": found.ours},
                   "folder": place["folder"] if place["mode"] == "folder" else None, "choice": b.choice})
        else:
            for r in rows:
                print("  %s  %-10s %s  %s" % ("NO  " if r["why"] else "OK  ", r["clip"] or r["kind"], r["name"], r["why"] or (
                    "%s, about %s" % (", ".join(r["outputs"]) or "nothing", engine.human(r["about"])))))
            print("%d files, %d can't be used. Left out: %d not 360, %d made by this app before." % (
                len(rows), sum(1 for r in rows if r["why"]), found.others, found.ours))
        return 0
    state = {"n": -1, "step": None}

    def told(it):
        if a.json or it is None:
            return
        if it.state in ("made", "failed") and state["n"] != it.id:
            state["n"] = it.id
            print("[%d/%d] %s  %s%s" % (b.n, b.of, it.state.upper(), it.name, ": " + it.reason if it.reason else ""), flush=True)
            for g in it.got:
                print("        %s (%s)" % (g["path"], engine.human(g["size"])))
        elif it.state == "working" and state["step"] != (it.id, b.step):
            state["step"] = (it.id, b.step)
            print("    %3.0f%%  %s: %s" % (100 * b.share, it.name, b.step), file=sys.stderr, flush=True)
    for n, it in enumerate(items):
        it.id = n
    b.told = told
    b.run()
    if b.all and not b.stopped and not b.bad:
        b.forget()
    failed = [it for it in items if it.state == "failed"] + [it for it in items if it.why]
    if a.json:
        _dump({"made": sum(1 for it in items if it.state == "made"), "failed": len(failed), "stopped": b.stopped,
               "files": [{"path": it.path, "clip": it.clip, "state": it.state, "reason": it.reason or it.why,
                          "outputs": [g["path"] for g in it.got], "notes": it.notes} for it in items],
               "together": [g["path"] for g in b.all], "problems": b.bad})
    else:
        for g in b.all:
            print("%s\n        %s (%s)" % (g["say"], g["path"], engine.human(g["size"])))
        if b.stopped:
            print("Ended early: %s" % b.stopped)
        for x in b.bad:
            print("Couldn't be made: %s: %s" % (x["name"], x["reason"]))
        if failed:
            print("%d couldn't be made:" % len(failed))
            for it in failed:
                print("  %s: %s" % (it.name, it.reason or it.why))
        print("%d of %d done. Left out: %d not 360, %d made by this app before." % (
            sum(1 for it in items if it.state == "made"), len(items), found.others, found.ours))
    return 1 if failed or b.stopped or b.bad else 0


def cmd_job(a):
    import jobs
    if a.template:
        if os.path.exists(a.template):
            print("Not overwritten: %s already exists" % a.template, file=sys.stderr)
            return 1
        with open(a.template, "w", encoding="utf-8") as f:
            f.write(jobs.TEMPLATE)
        print("Wrote a crop job to fill in: %s" % os.path.abspath(a.template))
        return 0
    if not a.file:
        print("Give a crop job file (or --template NEW.md)", file=sys.stderr)
        return 2
    try:
        job = jobs.load(a.file)
    except (OSError, jobs.JobError) as e:
        if a.json:
            _dump({"ok": False, "problem": str(e)})
        else:
            print("Crop job not readable: %s" % e, file=sys.stderr)
        return 2
    import engine
    if a.check:
        res = jobs.check(job, a.allow_download)
        if a.json:
            _dump({"ok": all(r["ok"] for r in res), "title": job["title"], "rows": res})
        else:
            print("%s: %d rows" % (job["title"] or os.path.basename(a.file), len(res)))
            for r in res:
                span = "%s-%s" % (engine._mmss(r["from"] or 0), engine._mmss(r["to"]) if r["to"] is not None
                                  else "end")
                if r["ok"]:
                    print("  OK    line %d  %s  %s  about %s  -> %s" % (r["line"], r["name"], span,
                                                                       engine.human(r["estimate"] or 0), r["output"]))
                else:
                    print("  FAIL  line %d  %s  %s  %s" % (r["line"], r["name"], span, r["problem"]))
        return 0 if all(r["ok"] for r in res) else 1
    engine.cleanup_work()
    state = {"last": -1.0}

    def prog(frac, text):
        if a.json:
            return
        if frac - state["last"] >= 0.1 or frac < state["last"]:
            state["last"] = frac
            print("    %3.0f%%  %s" % (100 * frac, text), file=sys.stderr, flush=True)
    try:
        results = jobs.run(job, progress=prog, log=(lambda *x: None) if a.json else print,
                           allow_download=a.allow_download)
    except jobs.JobError as e:
        if a.json:
            _dump({"ok": False, "problem": str(e)})
        else:
            print("Crop job not started: %s" % e, file=sys.stderr)
        return 1
    if a.json:
        _dump({"ok": all(r["status"] == "done" for r in results), "results": results})
    else:
        print("\n%d of %d made" % (sum(r["status"] == "done" for r in results), len(results)))
    return 0 if all(r["status"] == "done" for r in results) else 1


def cmd_skill(a):
    import helpdocs
    folder, zipf = helpdocs.export_skill(a.to)
    print("Skill folder: %s\nSkill zip:    %s" % (folder, zipf))
    return 0


def cmd_docs(a):
    import helpdocs
    print("Quick help (people):          %s\nFull reference (AI assistants): %s" % (helpdocs.QUICK, helpdocs.REFERENCE))
    return 0


def _plain(v):
    return v.public() if hasattr(v, "public") else str(v)


def _dump(obj):
    print(json.dumps(obj, indent=2, default=_plain))


def cmd_presets(a):
    import presets
    items = presets.load()
    if a.json:
        return _dump(items)
    for i, p in enumerate(items, 1):
        print("%d. %s%s" % (i, p["name"], "" if p["menu"] else "   (not in right-click menu)"))
        print("     " + presets.summary(p))
        if p["description"]:
            print("     " + p["description"])
    print("\nPresets file: %s" % paths.PRESETS_FILE)


def _info_line(info, est=None):
    import engine
    if info["kind"] in ("online-only", "camera-raw", "unreadable"):
        return "%-11s %9s  %s  [%s]" % (info["kind"], engine.human(info["size"]), info["path"], info["reason"])
    v = "%sx%s %s %.2f fps %s" % (info["width"], info["height"], info["vcodec"], info["fps"] or 0,
                                  engine._mmss(info["duration"]))
    extra = ("  -> about %s" % engine.human(est)) if est else ""
    return "%-11s %9s  %-34s %s  [%s]%s" % (info["kind"], engine.human(info["size"]), v, info["path"],
                                            info["reason"], extra)


def cmd_probe(a):
    import engine
    import presets
    pre = presets.find(a.preset) if a.preset else None
    out = []
    for f in _files(a.files):
        info = engine.probe(f, allow_download=a.allow_download)
        info["estimate"] = engine.estimate_output(info, pre) if pre and info["kind"] == "360" else None
        out.append(info)
        if not a.json:
            print(_info_line(info, info["estimate"]))
    if a.json:
        _dump(out)


def cmd_scan(a):
    import engine
    import presets
    pre = presets.find(a.preset) if a.preset else None
    started = time.time()

    def prog(n, path):
        if not a.json and not a.quiet:
            print("  [%d] %s" % (n + 1, path), file=sys.stderr, flush=True)

    found = engine.scan(a.folders, min_mb=a.min_mb, include_appdata=a.include_appdata, progress=prog)
    for info in found:
        info["estimate"] = engine.estimate_output(info, pre) if pre and info["kind"] == "360" else None
    if a.report:
        cols = ["path", "kind", "reason", "size", "width", "height", "vcodec", "fps", "duration", "tagged",
                "stereo", "online_only", "mtime", "estimate"]
        with open(a.report, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(cols)
            for info in found:
                w.writerow([info.get(c) for c in cols])
    summary = {}
    for info in found:
        s = summary.setdefault(info["kind"], {"files": 0, "bytes": 0, "estimate": 0})
        s["files"] += 1
        s["bytes"] += info["size"] or 0
        s["estimate"] += info.get("estimate") or 0
    if a.json:
        return _dump({"files": found, "summary": summary, "seconds": round(time.time() - started, 1)})
    for info in found:
        print(_info_line(info, info.get("estimate")))
    print("\nSummary (%.0f s):" % (time.time() - started))
    for kind, s in sorted(summary.items()):
        line = "  %-11s %4d files  %10s" % (kind, s["files"], engine.human(s["bytes"]))
        if s["estimate"]:
            line += "  -> about %s with '%s'" % (engine.human(s["estimate"]), pre["name"])
        print(line)
    if a.report:
        print("Report: %s" % a.report)


def cmd_convert(a):
    import engine
    import presets
    pre = presets.apply_overrides(presets.find(a.preset), a.set + (["html=true"] if a.html else []))
    engine.cleanup_work()
    import insta360
    sdk = insta360.apply_overrides(insta360.load_settings(), a.sdk) if a.sdk else None
    results = []
    files = []
    for f in _files(a.files):                         # either file of an Insta360 _00_ / _10_ pair: one video
        f = insta360.first_lens(f)
        if os.path.normcase(f) not in [os.path.normcase(x) for x in files]:
            files.append(f)
    for i, f in enumerate(files, 1):
        if not a.json:
            print("[%d/%d] %s" % (i, len(files), f), flush=True)
        state = {"last": -1.0}

        def prog(frac, text, _state=state):
            if a.quiet or a.json:
                return
            if frac - _state["last"] >= 0.1 or frac >= 1.0 and _state["last"] < 1.0:
                _state["last"] = frac
                print("    %3.0f%%  %s" % (100 * frac, text), file=sys.stderr, flush=True)

        res = engine.convert(f, pre, out_dir=a.out, progress=prog, allow_download=a.allow_download,
                             keep_stitch=a.keep_stitch, sdk=sdk)
        results.append(res)
        if not a.json:
            print("    %s: %s  (%.0f s)%s" % (res["status"].upper(), res["message"], res["elapsed"],
                                             ("\n    -> " + res["output"]) if res["status"] == "done" else ""),
                  flush=True)
    if a.json:
        _dump(results)
    done = [r for r in results if r["status"] == "done"]
    if not a.json and len(files) > 1:
        src = sum(r["source_size"] or 0 for r in done)
        out = sum(r["output_size"] or 0 for r in done)
        print("\n%d of %d converted: %s -> %s" % (len(done), len(files), engine.human(src), engine.human(out)))
    return 0 if all(r["status"] in ("done", "skipped") for r in results) else 1


def cmd_html(a):
    import engine
    import htmlpack
    width = "auto" if a.width is None else None if a.width.lower() in ("original", "orig", "full") else int(a.width)
    out, bad = [], 0
    for f in _files(a.paths):
        rec = {"source": os.path.abspath(f)}
        try:
            info = htmlpack.renew(f, a.out) if f.lower().endswith((".html", ".htm")) else htmlpack.pack(
                f, out_dir=a.out, width=width, quality=a.quality)
            chk = htmlpack.verify(info["output"], info)
            if not chk["ok"]:
                os.remove(info["output"])
                raise RuntimeError("check failed: " + chk["problem"])
            rec.update(status="done", output=info["output"], output_size=info["output_size"], kind=info["kind"],
                       items=info["pieces"] if info["kind"] == "photos" else info.get("chapters"),
                       warning=info.get("warning") or "", skipped=info.get("skipped") or [])
        except Exception as e:  # noqa: BLE001 - reported per file
            rec.update(status="failed", message="%s: %s" % (type(e).__name__, e))
            bad += 1
        out.append(rec)
        if not a.json:
            if rec["status"] == "done":
                what = "%d photos" % rec["items"] if rec["kind"] == "photos" else "video"
                print("DONE    %s, %s\n    -> %s" % (what, engine.human(rec["output_size"]), rec["output"]))
                for note in [rec["warning"]] + rec["skipped"]:
                    if note:
                        print("    note: %s" % note)
            else:
                print("FAILED  %s\n    %s" % (f, rec["message"]))
    if a.json:
        _dump(out)
    return 1 if bad else 0


def cmd_photos(a):
    import osutil
    import stills
    photos = stills.collect(_files(a.paths))
    if not photos:
        print("No 360 photos (.insp, .jpg) in: %s" % ", ".join(a.paths))
        return 1
    out = a.out or (osutil.downloads_folder() if osutil.removable(photos[0]) else os.path.dirname(photos[0]))

    def progress(f, text):
        if not a.json:
            print("\r  %3d%%  %-70s" % (100 * f, text[:70]), end="", flush=True)
    res = stills.make(photos, out, title=a.title, album=not a.no_album, movie=a.movie, hold=a.hold,
                      keep_stitched=a.keep_stitched, progress=progress)
    if a.json:
        _dump(res)
    else:
        print("\r" + " " * 78 + "\r", end="")
        print("%s  %s" % (res["status"].upper(), res["message"]))
        for o in res["outputs"]:
            print("    -> %s" % o)
        for n in res["notes"]:
            print("    note: %s" % n)
    return 0 if res["status"] == "done" else 1


def cmd_recycle(a):
    import engine
    log = engine.read_log()
    out = []
    for f in _files(a.files):
        chk = engine.recycle_check(f, log)
        if a.yes and chk["ok"]:
            chk = engine.recycle(f)
        else:
            chk["status"] = "would recycle" if chk["ok"] else "kept"
        out.append(chk)
        if not a.json:
            print("%-14s %9s  %s  [%s]" % (chk["status"], engine.human(chk.get("size")), chk["source"], chk["reason"]))
    if a.json:
        _dump(out)
    elif not a.yes and any(c["ok"] for c in out):
        print("\nDry run: nothing was moved. Add --yes to send the listed originals to the Recycle Bin.")


def cmd_gpu(a):
    import engine
    rep = engine.gpu_report()
    if a.json:
        return _dump(rep)
    if rep["no_gpu"]:
        print("The GPU is switched off (V360_NO_GPU=1): everything runs on the CPU.")
    for r in rep["encoders"]:
        state = ("works up to %s (largest size tested)" % r["largest_tested"]) if r["largest_tested"] else \
            ("not available: %s" % r["reason"])
        print("%-5s on the %-10s (%s): %s" % (r["codec"], r["gpu"], r["encoder"], state))
    print("AV1   always on the CPU (SVT-AV1): no GPU here encodes AV1")
    dec = ", ".join("%s %s" % (d, "works" if ok else "not available") for d, ok in rep["hevc_decoders"].items())
    print("HEVC decoding on the GPU: %s" % dec)


def cmd_sdk(a):
    import insta360
    s = insta360.load_settings()
    if a.reset or a.set:
        s = insta360.apply_overrides(dict(insta360.DEFAULTS) if a.reset else s, a.set)
        insta360.save_settings(s)
    rep = {"available": insta360.available(), "exe": insta360.EXE, "gpu_warning": insta360.gpu_warning(),
           "settings": s, "settings_file": insta360.SETTINGS_FILE,
           "stitch_minutes_per_clip_minute": insta360.stitch_seconds(60, s) / 60}
    if a.json:
        return _dump(rep)
    print("Insta360 Media SDK: %s  (%s)" % ("found" if rep["available"] else "NOT FOUND", rep["exe"]))
    print("8K stitch with these settings: about %.1f minutes per minute of clip on this %s."
          % (rep["stitch_minutes_per_clip_minute"], "Mac" if sys.platform == "darwin" else "PC"))
    if insta360.mac_ignored(s):
        print("Not available in the Mac stitcher (left out): %s" % ", ".join(insta360.mac_ignored(s)))
    print(rep["gpu_warning"] or "Graphics memory: enough free for the 8K stitch.")
    print("\nStitch settings (%s):" % insta360.SETTINGS_FILE)
    for k in insta360.DEFAULTS:
        if k in insta360.GRADING and not s[k]:
            continue
        mark = "" if s[k] == insta360.DEFAULTS[k] else "   (default %s)" % insta360.DEFAULTS[k]
        print("  %-15s %-10s %s%s" % (k, s[k], insta360.HELP.get(k, ""), mark))
    print("  grading: %s" % ", ".join(insta360.GRADING) + " (each -100..100, definition 0..100; 0 = off)")
    return 0 if rep["available"] else 1


def cmd_log(a):
    import engine
    recs = engine.read_log()[-a.last:]
    if a.json:
        return _dump(recs)
    for r in recs:
        if r.get("event") == "recycle":
            print("%s  RECYCLED %s  %s" % (r["time"], engine.human(r.get("size")), r["source"]))
        else:
            print("%s  %-9s %s  [%s] %s" % (r["time"], r["status"].upper(), r["source"], r.get("preset"),
                                           r.get("message", "")))


def cmd_menu(a):
    import contextmenu
    import presets
    if a.action == "install":
        contextmenu.install(presets.load())
        print("Right-click menu installed for %s and folders." % ", ".join(contextmenu.EXTS))
    elif a.action == "remove":
        contextmenu.uninstall()
        print("Right-click menu removed.")
    print("Installed: %s" % contextmenu.is_installed())


def main(argv=None):
    ap = argparse.ArgumentParser(prog="shrink360", description="360 Shrink and Share %s" % paths.VERSION)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("presets")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("probe")
    s.add_argument("files", nargs="+")
    s.add_argument("--preset")
    s.add_argument("--allow-download", action="store_true")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("scan")
    s.add_argument("folders", nargs="+")
    s.add_argument("--min-mb", type=float, default=20)
    s.add_argument("--include-appdata", action="store_true")
    s.add_argument("--preset")
    s.add_argument("--report")
    s.add_argument("--quiet", action="store_true")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("convert")
    s.add_argument("files", nargs="+")
    s.add_argument("--preset", required=True)
    s.add_argument("--out")
    s.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    s.add_argument("--allow-download", action="store_true")
    s.add_argument("--html", action="store_true", help="pack the result into one browser page (.html)")
    s.add_argument("--sdk", action="append", default=[], metavar="KEY=VALUE",
                   help="Insta360 clips: stitch setting for this run (see 'shrink360.py sdk')")
    s.add_argument("--keep-stitch", action="store_true",
                   help="Insta360 clips: also keep the 8K stitched video ('<clip> (8K stitch).mp4')")
    s.add_argument("--quiet", action="store_true")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("html")
    s.add_argument("paths", nargs="+")
    s.add_argument("--out")
    s.add_argument("--width", help="photos: reduce wider photos to this many pixels (default: 8192; 'original' = never)")
    s.add_argument("--quality", type=int, help="photos that are reduced: JPEG quality (default 85)")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("photos")
    s.add_argument("paths", nargs="+")
    s.add_argument("--out", help="folder for the results (default: Downloads for a camera, else the photos' folder)")
    s.add_argument("--title")
    s.add_argument("--movie", action="store_true", help="also make an 8K 360 slideshow movie")
    s.add_argument("--no-album", action="store_true", help="no browser album (with --movie)")
    s.add_argument("--hold", type=float, default=2.0, help="movie: seconds each photo is shown (default 2)")
    s.add_argument("--keep-stitched", action="store_true", help=".insp: also keep the stitched 360 JPEGs")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("batch")
    s.add_argument("files", nargs="+")
    s.add_argument("--make", help="what to make, for example small,page,each,album (default: small, each, album)")
    s.add_argument("--preset", help="for the videos: this preset instead of --make")
    s.add_argument("--out", help="folder for the results (default: %s%s)" % ("~/Movies/" if sys.platform == "darwin" else "Videos\\", paths.APP_NAME))
    s.add_argument("--next-to-originals", action="store_true", help="save each result in its original's folder (never on a camera card)")
    s.add_argument("--set", action="append", default=[], metavar="OUTPUT.NAME=VALUE")
    s.add_argument("--check", action="store_true", help="say what would be made, make nothing")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("recycle")
    s.add_argument("files", nargs="+")
    s.add_argument("--yes", action="store_true")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("gpu")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("sdk")
    s.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    s.add_argument("--reset", action="store_true")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("log")
    s.add_argument("--last", type=int, default=20)
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("menu")
    s.add_argument("action", choices=["install", "remove", "status"])
    s = sub.add_parser("job")
    s.add_argument("file", nargs="?")
    s.add_argument("--check", action="store_true", help="check every row, make nothing")
    s.add_argument("--template", metavar="NEW.md", help="write a crop job to fill in")
    s.add_argument("--allow-download", action="store_true")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("skill")
    s.add_argument("--to", help="folder to save the skill in (default: your Downloads folder)")
    s = sub.add_parser("docs")
    a = ap.parse_args(argv)
    return {"presets": cmd_presets, "probe": cmd_probe, "scan": cmd_scan, "convert": cmd_convert,
            "html": cmd_html, "photos": cmd_photos, "batch": cmd_batch, "recycle": cmd_recycle, "gpu": cmd_gpu, "sdk": cmd_sdk, "log": cmd_log, "menu": cmd_menu,
            "job": cmd_job, "skill": cmd_skill, "docs": cmd_docs}[a.cmd](a) or 0


if __name__ == "__main__":
    sys.exit(main())
