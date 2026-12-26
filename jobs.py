"""Crop jobs (1.4): a markdown file lists parts of one or more 360 videos; each row becomes its own output, made with
any preset. Written for AI assistants (Claude, Antigravity, Codex) as much as for people: see docs/REFERENCE.md,
section "Crop jobs", for the format.

    # Crop job: bridge walk
    source: %USERPROFILE%\\Videos\\360 Survey - Bridge.mp4
    out: %USERPROFILE%\\Videos\\Crops
    preset: Reduce frame rate to 12fps

    | name        | from | to   | preset                       | settings        |
    |-------------|------|------|------------------------------|-----------------|
    | Bridge deck | 1:10 | 1:45 |                              |                 |
    | Pump P-101  | 2:05 | 2:20 | Converter to 360 photos      | interval=2      |
    | Whole walk  |      |      | Slideshow movie full quality |                 |

The video always stays 360 (no reframing). Times: seconds (83, 83.5), m:ss (1:23, 1:23.5) or h:mm:ss; an empty
"from" is the start, an empty "to" the end.
"""
import datetime
import os
import re
import shutil
import sys
import tempfile
import time

import engine
import insta360
import paths
import presets as presetlib

HEADER_KEYS = ("source", "out", "preset", "settings", "stitch", "keep_stitch")
COLUMNS = ("name", "from", "to", "preset", "settings", "source")
BAD_CHARS = set('"*:<>?/\\|')
RESERVED = {"CON", "PRN", "AUX", "NUL"} | {"COM%d" % i for i in range(10)} | {"LPT%d" % i for i in range(10)}
TIME_RE = re.compile(r"^(?:(\d+):)?(?:(\d+):)?(\d+(?:\.\d+)?)$")


class JobError(ValueError):
    pass


def safe_name(name, replacement="_"):
    """The nearest name OneDrive accepts (OneDrive's naming rules)."""
    s = "".join(replacement if (c in BAD_CHARS or ord(c) < 32) else c for c in name)
    s = s.strip(" ").rstrip(". ")
    while s.startswith(".."):
        s = s[1:]
    if s.startswith("~$"):
        s = replacement + s[2:]
    s = re.sub("_vti_", "vti_", s, flags=re.IGNORECASE)
    if s.split(".")[0].rstrip(" ").upper() in RESERVED:
        s = s + replacement
    return s or replacement


def parse_time(text):
    """'83', '83.5', '1:23', '1:23.5', '1:02:03' -> seconds; '' / 'start' / 'end' -> None."""
    t = (text or "").strip().lower()
    if t in ("", "-", "start", "end", "begin"):
        return None
    m = TIME_RE.match(t)
    if not m:
        raise JobError("'%s' is not a time (use seconds like 83.5, m:ss like 1:23, or h:mm:ss)" % text)
    a, b, c = m.groups()
    parts = [x for x in (a, b) if x is not None]
    secs = float(c)
    if parts and secs >= 60:
        raise JobError("'%s': seconds must be under 60 in m:ss" % text)
    if len(parts) == 2:
        if int(parts[1]) >= 60:
            raise JobError("'%s': minutes must be under 60 in h:mm:ss" % text)
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + secs
    if len(parts) == 1:
        return int(parts[0]) * 60 + secs
    return secs


def _pairs(text):
    """'video_qp=30, drop_blurry=0' -> ['video_qp=30', 'drop_blurry=0']."""
    return [x.strip() for x in re.split(r"[,;]", text or "") if x.strip()]


def _cells(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip().strip("`").strip() for c in s.split("|")]


def parse(text, base_dir="."):
    """Read a crop job. -> {'title', 'header': {...}, 'rows': [{...}]}. Raises JobError with the line number."""
    header, rows, cols, title = {}, [], None, ""
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("<!--"):
            continue
        if line.startswith("#"):
            if not title:
                title = line.lstrip("#").strip()
            continue
        if line.startswith("|"):
            cells = _cells(line)
            if cols is None:
                cols = [c.lower() for c in cells]
                unknown = [c for c in cols if c not in COLUMNS]
                if unknown:
                    raise JobError("line %d: unknown column %s (known: %s)" % (n, ", ".join(unknown),
                                                                                  ", ".join(COLUMNS)))
                if "name" not in cols:
                    raise JobError("line %d: the table needs a 'name' column" % n)
                continue
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                continue                                    # the |---|---| line
            if len(cells) != len(cols):
                raise JobError("line %d: %d cells, the header has %d" % (n, len(cells), len(cols)))
            row = dict(zip(cols, cells))
            row["line"] = n
            rows.append(row)
            continue
        m = re.match(r"^[-*]?\s*\**([A-Za-z_ ]+?)\**\s*:\s*(.*)$", line)
        if m and m.group(1).strip().lower().replace(" ", "_") in HEADER_KEYS:
            if cols is not None:
                raise JobError("line %d: put '%s:' above the table" % (n, m.group(1).strip()))
            header[m.group(1).strip().lower().replace(" ", "_")] = m.group(2).strip().strip("`").strip('"').strip()
            continue
        # any other text (notes for people) is ignored
    if not rows:
        raise JobError("no rows: the job needs a markdown table with at least a 'name' column and one row")

    def path_of(p):
        p = os.path.expandvars(os.path.expanduser(p.strip().strip('"')))
        return os.path.normpath(p if os.path.isabs(p) else os.path.join(base_dir, p))

    out = []
    names = set()
    for r in rows:
        where = "line %d" % r["line"]
        name = r.get("name", "")
        if not name:
            raise JobError("%s: the name is empty" % where)
        src = r.get("source") or header.get("source")
        if not src:
            raise JobError("%s: no source (give 'source:' above the table or a 'source' column)" % where)
        a, b = parse_time(r.get("from")), parse_time(r.get("to"))
        if b is not None and b <= (a or 0.0):
            raise JobError("%s: 'to' (%s) must be after 'from' (%s)" % (where, r.get("to"), r.get("from") or "0:00"))
        preset = r.get("preset") or header.get("preset")
        if not preset:
            raise JobError("%s: no preset (give 'preset:' above the table or a 'preset' column)" % where)
        key = (os.path.normcase(path_of(src)), name.lower(), preset.lower())
        if key in names:
            raise JobError("%s: the name '%s' is used twice for the same source and preset" % (where, name))
        names.add(key)
        out.append({"line": r["line"], "name": name, "source": path_of(src), "from": a, "to": b, "preset": preset,
                    "settings": _pairs(header.get("settings")) + _pairs(r.get("settings"))})
    keep = header.get("keep_stitch", "").lower() in ("1", "true", "yes", "on")
    return {"title": title, "out": path_of(header["out"]) if header.get("out") else None,
            "stitch": _pairs(header.get("stitch")), "keep_stitch": keep, "rows": out}


def load(path):
    with open(path, encoding="utf-8-sig") as f:
        text = f.read()
    return parse(text, os.path.dirname(os.path.abspath(path)))


def stem_for(row):
    return safe_name("%s - %s" % (os.path.splitext(os.path.basename(insta360.first_lens(row["source"])))[0],
                                  row["name"]))


def check(job, allow_download=False):
    """Check every row without making anything. -> list of {'row', 'ok', 'problem', 'output', 'estimate', ...}."""
    probes, results = {}, []
    sdk = insta360.apply_overrides(insta360.load_settings(), job["stitch"]) if job["stitch"] else None
    _ = sdk
    for row in job["rows"]:
        r = {"line": row["line"], "name": row["name"], "source": row["source"], "ok": False, "problem": "",
             "output": None, "estimate": None, "from": row["from"], "to": row["to"]}
        results.append(r)
        try:
            p = presetlib.apply_overrides(presetlib.find(row["preset"]), row["settings"])
        except (KeyError, ValueError) as e:
            r["problem"] = "preset: %s" % (e.args[0] if e.args else e)
            continue
        r["preset"] = p["name"]
        src = insta360.first_lens(row["source"])
        if not os.path.exists(src):
            r["problem"] = "source not found: %s" % src
            continue
        if src not in probes:
            probes[src] = engine.probe(src, allow_download=allow_download)
        info = probes[src]
        if info["kind"] != "360":
            r["problem"] = "not a 360 video: %s" % (info.get("reason") or info["kind"])
            continue
        full = info.get("duration") or 0.0
        a, b = row["from"] or 0.0, row["to"] if row["to"] is not None else full
        if full and (a >= full or b > full + 0.05):
            r["problem"] = "%s-%s is outside the video (0:00-%s)" % (engine._mmss(a), engine._mmss(b),
                                                                     engine._mmss(full))
            continue
        r["seconds"] = round(b - a, 2)
        r["output"] = engine.output_path(src, p, info["width"], info["height"], job["out"] or os.path.dirname(src),
                                         stem_for(row))
        if os.path.exists(r["output"]):
            r["problem"] = "the output already exists: %s" % r["output"]
            continue
        r["estimate"] = engine.estimate_output(dict(info, duration=b - a), p)
        r["insv"] = bool(info.get("insv"))
        r["ok"] = True
    return results


def _not_made(src, row, why):
    """The result of a row that never got as far as engine.convert: in the same shape, and logged like one."""
    return engine._finish({"event": "convert", "time": datetime.datetime.now().isoformat(timespec="seconds"),
                           "source": src, "preset": row["preset"], "output": None, "output_size": 0,
                           "source_size": os.path.getsize(src), "verified": False}, "failed", why, time.time())


def run(job, progress=None, cancel=None, log=print, allow_download=False):
    """Make every row. An Insta360 clip is stitched once for all its rows. -> list of engine.convert results."""
    problems = [c for c in check(job, allow_download) if not c["ok"]]
    if problems:
        raise JobError("; ".join("line %d (%s): %s" % (c["line"], c["name"], c["problem"]) for c in problems))
    sdk = insta360.apply_overrides(insta360.load_settings(), job["stitch"]) if job["stitch"] else None
    results, stitched, refused = [], {}, {}
    paths.ensure_dirs()
    tmp = tempfile.mkdtemp(prefix="cropjob-", dir=paths.WORK_DIR)
    try:
        for i, row in enumerate(job["rows"], 1):
            src = insta360.first_lens(row["source"])
            out_dir = job["out"] or os.path.dirname(src)
            os.makedirs(out_dir, exist_ok=True)
            log("[%d/%d] %s: %s %s-%s" % (i, len(job["rows"]), row["name"], os.path.basename(src),
                                          engine._mmss(row["from"] or 0), engine._mmss(row["to"])
                                          if row["to"] is not None else "end"))
            read_from, info = src, None
            if src.lower().endswith(".insv") and insta360.available():
                if src not in stitched and src not in refused:   # stitch once, use it for every row of this clip
                    st = os.path.join(tmp, "%d.mp4" % len(stitched))
                    log("    stitching %s with the Insta360 SDK (once for all its rows)" % os.path.basename(src))
                    try:
                        insta360.stitch(src, st, cancel=cancel, settings=insta360.normalize(
                            insta360.load_settings() if sdk is None else sdk),
                            progress=(lambda f: progress(f, "stitching %d%%" % (100 * f))) if progress else None)
                        stitched[src] = st
                    except insta360.UnknownCamera as e:          # none of its rows can be made; other clips go on
                        refused[src] = str(e)
                    if job["keep_stitch"] and src in stitched:
                        keep = os.path.join(out_dir, safe_name(os.path.splitext(os.path.basename(src))[0]
                                                               + " (8K stitch).mp4"))
                        if not os.path.exists(keep):
                            shutil.copyfile(st, keep)
                if src in stitched:
                    read_from = stitched[src]
                    info = engine.probe(read_from)
                    info["mtime"] = os.path.getmtime(src)
            if src in refused:
                res = _not_made(src, row, refused[src])
            else:
                p = presetlib.apply_overrides(presetlib.find(row["preset"]), row["settings"])
                res = engine.convert(read_from, p, out_dir=out_dir, progress=progress, cancel=cancel, info=info,
                                     allow_download=allow_download, span=(row["from"] or 0.0, row["to"]),
                                     stem=stem_for(row))
            res["job_row"] = {"line": row["line"], "name": row["name"], "clip": src}
            results.append(res)
            log("    %s: %s%s" % (res["status"].upper(), res["message"],
                                  ("\n    -> " + res["output"]) if res["status"] == "done" else ""))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return results


TEMPLATE = """# Crop job: <what this is>
<!-- 360 Shrink and Share crop job. Run: shrink360.py job "this file.md" (add --check to test it first).
     Every row makes its own output from part of a 360 video, with any preset. The video stays 360.
     Times: seconds (83.5), m:ss (1:23) or h:mm:ss; empty 'from' = the start, empty 'to' = the end. -->
source: %USERPROFILE%\\Videos\\360 video.mp4
out: %USERPROFILE%\\Videos\\output folder
preset: Reduce frame rate to 12fps

| name | from | to | preset | settings |
|---|---|---|---|---|
| First part | 0:00 | 0:30 | | |
| Photos of the pump | 1:10 | 1:40 | Converter to 360 photos | interval=2 |
| Whole video | | | Slideshow movie full quality | |
"""
if sys.platform == "darwin":                       # 1.5: a Mac's videos are in ~/Movies
    TEMPLATE = TEMPLATE.replace("%USERPROFILE%\\Videos\\", "~/Movies/")
