"""Checks of what came with 1.7: many files at once, timelapses and TimeShifts, and the window's page. selftest.py runs
them, too.

    python tools/batchtest.py [timing] [batch] [window] [page] [list]       about half a minute; all of them without a name

Everything is made up here, in a data folder of its own, so nobody's settings, log or files are touched. Insta360's part
is played by a stand-in, so this runs on every computer.
"""
import base64
import collections
import contextlib
import datetime
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
import urllib.error
import urllib.request
import xml.dom.minidom

HERE = os.path.dirname(os.path.abspath(__file__))
PARTS = ("timing", "batch", "window", "page", "list")
if __name__ == "__main__" and "--in" in sys.argv:
    os.environ["V360_DATA_DIR"] = os.path.join(sys.argv[sys.argv.index("--in") + 1], "data")
sys.path[:0] = [os.path.dirname(HERE), HERE]
import paths  # noqa: E402
paths.add_pylib()
import av  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
import batch  # noqa: E402
import engine  # noqa: E402
import geo  # noqa: E402
import htmlpack  # noqa: E402
import insta360  # noqa: E402
import made_up_insta360 as mk  # noqa: E402
import osutil  # noqa: E402
import presets  # noqa: E402
import shrink360  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append([name, bool(ok), str(detail)[:600]])
    print("  %-4s %s%s" % ("OK" if ok else "FAIL", name, "  (%s)" % str(detail)[:600] if detail else ""), flush=True)


# ---------------------------------------------------------------- the stand-in for Insta360's software

def frames_of(path):
    with av.open(path) as c:
        return sum(1 for p in c.demux(c.streams.video[0]) if p.size)


def round_view(w=1920):
    view = mk.scene(w)
    return view, [mk.both(view, w // 2)]


def stitch(clip, out, progress=None, cancel=None, size=None, settings=None):
    """A 360 video with as many frames as the clip has, each a bit further round. What the name says, happens: with
    "again" the last one comes twice, as from Insta360's SDK for Windows."""
    if "broken" in clip:
        raise RuntimeError("the Insta360 SDK stopped with code 2: the file is damaged")
    if "unknown" in clip:
        raise insta360.UnknownCamera()
    with av.open(clip) as c:
        n, rate = frames_of(clip), c.streams.video[0].average_rate
    view = mk.scene(1920)
    with av.open(out, "w", format="mp4") as c:
        st = c.add_stream("libx264", rate=rate, options={"preset": "ultrafast", "crf": "26"})
        cc = st.codec_context
        cc.width, cc.height, cc.pix_fmt = 1920, 960, "yuv420p"
        for k in range(n + ("again" in clip)):
            if cancel is not None and cancel.is_set():
                raise insta360.Cancelled()
            f = av.VideoFrame.from_ndarray(np.ascontiguousarray(np.roll(view, min(k, n - 1) * 8, axis=1)), "rgb24")
            f.pts = k
            c.mux(st.encode(f))
            if progress:
                progress((k + 1) / n)
        c.mux(st.encode(None))
    engine.mp4meta.inject_spherical(out)
    return out


def stitch_photo(insp, out_jpg, settings=None, width=None, cancel=None, tick=None):
    if cancel is not None and cancel.wait(0.05):
        raise insta360.Cancelled()
    with Image.open(insp) as im:
        exif = geo.exif_with_place(im.getexif(), geo.photo_time(insp))
        w = width or 3840
        im.convert("RGB").resize((w, w // 2)).save(out_jpg, "JPEG", quality=90)
        geo.copy_gps(im.getexif(), exif)
    geo.put_jpeg_meta(out_jpg, exif, geo.GPANO_XMP)
    if tick:
        tick()
    return out_jpg


def play_insta360():
    insta360.available = insta360.photo_supported = lambda: True
    insta360.stitch, insta360.stitch_photo = stitch, stitch_photo


def raw_photo(path, view, n, place=True):
    """A photo as the camera writes it, 5 seconds and a few steps after the one before."""
    mk.photo(path, view)
    exif = geo.exif_with_place(when=datetime.datetime(2026, 6, 21, 10, 0) + datetime.timedelta(seconds=5 * n),
                               place=(mk.PLACE[0] + n * 1e-4, mk.PLACE[1], 5.0) if place else None)
    with open(path, "rb") as f:
        data = f.read()
    end = data.rfind(b"\xff\xd9") + 2                           # what the camera keeps behind the picture has to stay there
    with open(path, "wb") as f:
        f.write(data[:end])
    geo.put_jpeg_meta(path, exif)
    with open(path, "ab") as f:
        f.write(data[end:])
    return path


# ---------------------------------------------------------------- timelapses and TimeShifts

def timing(top):
    _view, pic = round_view()
    start = mk.START

    def film(name, lapse=None, gps=0, began=start, **k):
        return mk.film(os.path.join(top, name), pic, lapse=lapse, gps=mk.walk(start, gps) if gps else (), start=began, **k)
    slow, fast = mk.timelapse(90, 5.0), mk.timeshift(90)
    clips = [("a timelapse", film("VID_20260621_090000_00_001.insv", slow, 460), "timelapse", slow),
             ("a TimeShift", film("VID_20260621_090000_00_002.insv", fast, 110), "timeshift", fast),
             ("a TimeShift that counts in milliseconds", film("VID_20260621_090000_00_003.insv", mk.timeshift(90, 1000)),
              "timeshift", mk.timeshift(90, 1000)),
             ("a timelapse that only says how far apart its pictures are",
              film("VID_20260621_090000_00_004.insv", mk.timelapse(90, 5.0, stamps=False), 460), "timelapse", slow)]
    infos = {}
    for what, path, kind, lapse in clips:
        i = infos[path] = engine.probe(path)
        t = i["times"]
        worst = max(abs(a - b) for a, b in zip(t.at, lapse["at"])) if t and len(t.at) == 90 else 99
        check("%s is recognized from the file itself, and when each picture was taken" % what,
              t and t.kind == kind and worst < 0.002 and abs(t.start - start) < 1.5, "%s, off by %.4f s at most" % (t and t.kind, worst))
    late = film("late.insv", slow, 460, began=start + 450)
    t = engine.probe(late)["times"]
    check("a clip whose date was written when it ended still begins at the right moment", t and abs(t.start - start) < 6,
          t and t.start - start)
    with contextlib.redirect_stdout(io.StringIO()) as out:
        shrink360.cmd_probe(types.SimpleNamespace(files=[clips[1][1]], preset=None, allow_download=False, json=True))
    said = json.loads(out.getvalue())[0]["times"]
    check("probe --json says it in plain values", isinstance(said, dict) and said["kind"] == "timeshift" and said["pictures"] == 90
          and abs(said["start"] - start) < 1.5 and said["real_seconds"] > 90 / 30.0, said)
    usual = film("VID_20260621_090000_00_005.insv", None, 5, seconds=2)
    check("an ordinary clip isn't taken for one of these", engine.probe(usual)["times"] is None)

    twice = film("VID_20260621_090000_00_006 again.insv", slow, 460)
    joined = os.path.join(top, "again.mp4")
    t = engine.join(twice, engine.probe(twice), joined, dict(insta360.DEFAULTS))["times"]
    off = [k for k in range(90) if abs(t.taken(k / 30.0) - slow["at"][k]) > 0.01]
    check("a stitch that shows the last picture twice (Windows) doesn't move the times of the others",
          frames_of(joined) == 91 and not off, "%d pictures, wrong: %s" % (frames_of(joined), off))

    def make(path, name, span=None, **settings_):
        i, out = infos[path], os.path.join(top, "out")
        joined = os.path.join(top, os.path.basename(path) + ".mp4")
        if path not in ready:
            ready[path] = engine.join(path, i, joined, dict(insta360.DEFAULTS))
        p = presets.normalize(dict({"name": name, "width": 1920, "encoder": "cpu", "audio": "none"}, **settings_))
        r = engine.convert(path, p, out_dir=out, info=i, joined=(joined, ready[path]), span=span, name=name)
        if r["status"] != "done":
            raise RuntimeError(r["message"])
        return r["output"]

    def look(path):
        with av.open(path) as c:
            return c.streams.video[0].frames, c.duration / 1e6, [
                (float(x["start"] * x["time_base"]), x["metadata"]["title"]) for x in c.chapters()]
    ready = {}
    for (what, path, _k, lapse), every in ((clips[0], 30), (clips[1], 10)):
        folder = make(path, "photos " + what, output="photos", interval=every, pick="even")
        names, wrong = sorted(os.listdir(folder)), []
        places = [geo.photo_place(os.path.join(folder, n)) for n in names]
        for p in places:
            passed = p["utc"] - start
            if abs((p["lat"] - mk.PLACE[0]) / 1e-5 - passed) > 1.1 or min(abs(passed - a) for a in lapse["at"]) > 1.1:
                wrong.append(passed)
        want = lapse["at"][-1] / every
        check("%s, a photo every %d seconds: that's real time, and each has the place where it was really taken" % (what, every),
              names and not wrong and abs(len(names) - want) <= 1.5, "%d photos from %.0f s; wrong: %s" % (len(names), lapse["at"][-1], wrong))
    n, long, titles = look(make(clips[0][1], "small", output="chapters", interval=1, fps=12))
    check("a timelapse at 12 frames a second plays as fast as the original", abs(long - 3) < 0.2 and abs(n - 36) <= 1,
          "%d frames in %.2f s" % (n, long))
    # the camera's own clock is in the file's name (9:00), so chapters are called by the time of day
    check("its chapters are called by the time of day", len(titles) >= 3 and all(re.match(r"9:0\d:\d\d AM$", t) for _, t in titles[1:]), titles)
    n, long, _ = look(make(clips[0][1], "slow", output="chapters", interval=1, fps=12, lapse_all=True))
    check("with every picture kept, it plays slower instead", n == 90 and abs(long - 7.5) < 0.2, "%d frames in %.2f s" % (n, long))
    folder = make(clips[0][1], "part", span=(1.0, 2.0), output="photos", interval=30, pick="even")
    when = [geo.photo_place(os.path.join(folder, x))["utc"] - start for x in sorted(os.listdir(folder))]
    check("a part is chosen by playing time, and shows the real time it covers", when and 145 <= min(when) and max(when) <= 305,
          "%.0f to %.0f s after the start" % (min(when), max(when)))


# ---------------------------------------------------------------- many files at once

def make_card(top, photos=7):
    folder = os.path.join(top, "DCIM", "Camera01")
    os.makedirs(folder)
    view, pic = round_view()
    j = lambda n: os.path.join(folder, n)                      # noqa: E731
    mk.film(j("VID_20260621_090000_00_001.insv"), pic, seconds=2, gps=mk.walk(mk.START, 5), start=mk.START)
    mk.film(j("VID_20260621_091000_00_002.insv"), pic, lapse=mk.timelapse(60, 5.0), gps=mk.walk(mk.START + 600, 400), start=mk.START + 600)
    mk.film(j("VID_20260621_092000_00_003.insv"), pic, seconds=2, start=mk.START + 1200)
    shutil.copyfile(j("VID_20260621_092000_00_003.insv"), j("VID_20260621_092000_10_003.insv"))    # its other half
    mk.film(j("VID_broken_00_004.insv"), pic, seconds=1, start=mk.START + 1800)
    mk.film(j("VID_unknown_00_005.insv"), pic, seconds=1, start=mk.START + 2400)
    with open(j("LRV_20260621_090000_01_001.lrv"), "wb") as f:
        f.write(b"x" * 999)
    Image.new("RGB", (800, 600), (90, 120, 60)).save(j("IMG_flat.jpg"))
    for n in range(photos):
        raw_photo(j("IMG_20260621_1000%02d_00_%03d.insp" % (n * 5, 10 + n)), pic[0], n, n != 3)
    return folder


def prints(folder):
    out = {}
    for root, _d, names in os.walk(folder):
        for n in names:
            p = os.path.join(root, n)
            with open(p, "rb") as f:
                out[os.path.relpath(p, folder)] = hashlib.sha1(f.read()).hexdigest(), os.path.getmtime(p)
    return out


CHOICE = {"video": ["small", "page"], "photo": ["each", "album", "movie"], "small": {"width": 1920}, "movie": {"hold": 0.5, "width": 1920},
          "page": {"every": 30, "width": 1920}}


def many(top):
    card, out = make_card(os.path.join(top, "card")), os.path.join(top, "results")
    before = prints(card)
    found = batch.find([os.path.join(top, "card")])
    batch.estimate_places(found.items)
    names = [it.name for it in found.items]
    check("a camera card: videos and photos in one list, a clip in two files once, what isn't 360 left out",
          len(names) == 12 and not any("_10_" in n or "flat" in n or "LRV" in n for n in names) and found.others == 1
          and [len(it.files) for it in found.items if "_00_003" in it.name] == [2], "%d files, %d left out" % (len(names), found.others))
    place = {"mode": "folder", "folder": out}

    def run(items, stop_after=None, **k):
        cancel, steps, shares = threading.Event(), [], []

        def told(it):                                           # everything, not just what's told every 0.4 seconds
            shares.append(b.share)
            if b.step and (not steps or steps[-1] != (b.name, b.step)):
                steps.append((b.name, b.step))
            if stop_after and b.n >= stop_after:
                cancel.set()
        b = batch.Batch(items, k.pop("choice", CHOICE), k.pop("place", place), dict(insta360.DEFAULTS), "cpu", cancel, told, awake=False)
        b._tell = lambda now=False: told(b.item)
        b.run(**k)
        return b, steps, shares
    os.makedirs(out)
    mine = os.path.join(out, "VID_20260621_090000_00_001 360 small.mp4")
    with open(mine, "wb") as f:                                 # something with that name is there already
        f.write(b"mine")

    b, _s, _p = run(found.items, stop_after=2)
    states = collections.Counter(it.state for it in found.items)
    check("stopping: what's done stays done, and the rest waits", b.stopped and states["made"] == 2 and states["waiting"] == 10
          and not [x for x in os.listdir(paths.WORK_DIR) if x.startswith("batch-")], dict(states))
    b, steps, shares = run(found.items)
    failed = {it.name: it.reason for it in found.items if it.state == "failed"}
    check("carrying on: all the others are made, and the ones that can't be are listed with the reason",
          not b.stopped and sum(it.state == "made" for it in found.items) == 10 and sorted(failed) == [
              "VID_broken_00_004.insv", "VID_unknown_00_005.insv"] and all(failed.values()), failed)
    check("the progress only goes forward, and every file is named with what's being done",
          all(x <= y + 1e-9 for x, y in zip(shares, shares[1:])) and len({n for n, _ in steps}) >= 10
          and ("VID_20260621_091000_00_002.insv", batch.JOINING) in steps, "%d messages" % len(shares))
    check("the originals are exactly as they were, and nothing was put next to them", prints(card) == before)
    with open(mine, "rb") as f:
        kept = f.read() == b"mine"
    check("a file with the same name isn't written over", kept and os.path.exists(mine.replace(".mp4", " 2.mp4")))
    each = [r for r, _d, n in os.walk(out) if sum(x.endswith(" 360.jpg") for x in n) == 7]
    check("many photos get a folder of their own", len(each) == 1 and os.path.basename(each[0]) == "June 21, 2026 360 photos", each and os.path.basename(each[0]))
    pages = [g for g in b.all if g["path"].endswith(".html")]
    items = htmlpack.read_packed(pages[0]["path"])[0]["items"] if pages else []
    check("all photos are on one page, in order, with a map and a GPX file", len(items) == 7 and all(i.get("gps") for i in items)
          and os.path.exists(pages[0]["path"][:-5] + ".gpx"), pages and pages[0]["say"])
    lone = next((os.path.join(r, x) for r, _d, n in os.walk(out) for x in n if x.endswith("_013 360.jpg")), None)
    with open(pages[0]["path"][:-5] + ".gpx", encoding="utf-8") as f:
        wpt = f.read().count("<wpt")
    check("a camera photo without GPS is on it at an estimated place, which isn't written into the photo or the GPX file",
          ["about" in i for i in items] == [n == 3 for n in range(7)] and abs(items[3]["gps"][0] - (items[2]["gps"][0] + items[4]["gps"][0]) / 2) < 2e-5
          and wpt == 6 and lone and geo.photo_time(lone) and geo.photo_place(lone) is None, (
              ["about" in i for i in items], [i["gps"][0] - items[0]["gps"][0] for i in items], wpt, lone and str(geo.photo_time(lone)), lone and geo.photo_place(lone)))
    films = [g for g in b.all if g["path"].endswith(".mp4")]
    with av.open(films[0]["path"]) as c:
        check("and in one slideshow, with a chapter for each", c.streams.video[0].frames == 7 == len(c.chapters())
              and abs(c.duration / 1e6 - 3.5) < 0.1 and not b.bad, films[0]["say"])

    had, again = prints(out), batch.find([os.path.join(top, "card")]).items
    run(again, choice=dict(CHOICE, photo=["each"]))
    new = set(prints(out)) - set(had)
    check("the same files with the same settings aren't made twice", not new and sum(
        "Made earlier with the same settings." in it.notes for it in again) == 10, sorted(new))

    it = batch.find([os.path.join(card, "VID_20260621_091000_00_002.insv")]).items[0]
    it.parts = [[0.0, 1.0, "The start"], [1.0, 2.0, ""]]
    b, _s, _p = run([it], choice={"video": ["small", "full"], "small": {"width": 1920}})
    got = sorted(g["name"] for g in it.got)
    check("parts of a clip each become a file, small and in full quality", it.state == "made" and got == [
        "VID_20260621_091000_00_002 - The start 360 full.mp4", "VID_20260621_091000_00_002 - The start 360 small.mp4",
        "VID_20260621_091000_00_002 part 2 360 full.mp4", "VID_20260621_091000_00_002 part 2 360 small.mp4"], it.reason or got)

    # the parts of a clip that can't be joined say why, and the next one is made
    two = batch.find([os.path.join(card, "VID_broken_00_004.insv"), os.path.join(card, "VID_20260621_092000_10_003.insv")]).items
    two[0].parts = [[0.0, 0.5, "one"]]
    run(two, choice={"video": ["photos"], "photos": {"width": 1920}})
    check("a clip with parts that can't be joined says why, and the next one is made; the second half of a pair gives the whole clip",
          [x.state for x in two] == ["failed", "made"] and "damaged" in two[0].reason and "_00_" in two[1].name, two[0].reason)

    real = osutil.on_card, batch.free_bytes
    try:
        osutil.on_card = lambda p: True
        l = batch.find([os.path.join(card, "VID_20260621_090000_00_001.insv")]).items
        b, _s, _p = run(l, place={"mode": "next", "folder": out}, choice={"video": ["photos"]})
        check("nothing is ever saved on a camera or card", "camera or card" in b.stopped and l[0].state == "waiting" and prints(card) == before, b.stopped)
        osutil.on_card, batch.free_bytes = real[0], lambda f: 1000
        b, _s, _p = run(l, choice={"video": ["photos"], "photos": {"every": 7}})
        check("a full disk stops the work instead of failing file after file", "too full" in b.stopped and l[0].state == "waiting", b.stopped)
    finally:
        osutil.on_card, batch.free_bytes = real


# ---------------------------------------------------------------- the window's page, and what's behind it

def window(top):
    import desk
    import serve
    with open(os.path.join(serve.PAGE, "app.js"), encoding="utf-8") as f:
        js = f.read()
    asked = set(re.findall(r'(?:run|ask)\("(\w+)"', js))
    missing = sorted(n for n in asked if not hasattr(desk.Desk, "ask_" + n))
    check("everything the page asks for is there", len(asked) > 20 and not missing, ", ".join(missing) or "%d things" % len(asked))
    clicks = js[js.index("const CLICK = {"):js.index("const look = ")]
    if osutil.IS_MAC:
        import mainwindow
        own = [i[1] for _t, items in mainwindow.MENUS for i in items if i and not i[1].endswith(":") and i[1] not in ("quit", "add")]
        missing = [i for i in own if '"%s":' % i not in clicks]
        check("everything in the menu bar does something", own and not missing, ", ".join(missing) or ", ".join(own))
    texts = js + "".join(open(os.path.join(serve.PAGE, n), encoding="utf-8").read() for n in ("index.html",))
    missing = [k for k in insta360.DEFAULTS if '"%s"' % k not in js]
    check("every way to join the lenses can be set in the window", not set(missing) - {"bitrate_mbps", "ten_bit"}, ", ".join(missing))
    drawn = re.findall(r'<img src="([^"]+)"', texts)
    broken = []
    for n in drawn:
        try:
            xml.dom.minidom.parse(os.path.join(serve.PAGE, n))
        except Exception as e:                                   # noqa: BLE001 - named in the check
            broken.append("%s: %s" % (n, e))
    with open(os.path.join(serve.PAGE, "index.html"), encoding="utf-8") as f:
        ids = re.findall(r' id="([^"]+)"', f.read())
    twice = sorted(i for i, n in collections.Counter(ids).items() if n > 1)
    check("no two things on the page have the same name", ids and not twice, ", ".join(twice) or "%d names" % len(ids))
    buttons = [b for b in re.findall(r'<button[^>]* id="([^"]+)"', texts) if b.startswith("b-")]
    check("the cards on the first screen are there, and each button for them does something", len(drawn) == 4 and not broken
          and len(buttons) == 7 and not [b for b in buttons if '"%s":' % b not in clicks], "; ".join(broken) or ", ".join(drawn))
    check("the page fetches nothing from anywhere else", not re.search(r"https?://(?!www\.w3\.org)", texts))

    calls = []
    host = types.SimpleNamespace(pick=lambda what: calls.append(what) or nxt, front=lambda: calls.append("front"), close=lambda: calls.append("close"),
                                 dropped=lambda: nxt, ready=lambda made, failed: calls.append((made, failed)))
    nxt = []
    d = desk.Desk(host)
    d.folder, d.encoder, d.awake = os.path.join(top, "results"), "cpu", False
    server = serve.Server(d)
    server.start()

    def get(path, base=None, data=None, **headers):
        r = urllib.request.Request((base or server.address) + path, data=data, headers={k.replace("_", "-"): v for k, v in headers.items()})
        try:
            with urllib.request.urlopen(r, timeout=30) as a:
                return a.status, a.read(), a.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    def ask(name, /, **a):
        code, body, _h = get("ask/" + name, data=json.dumps(a).encode(), Content_Type="application/json")
        return code, json.loads(body or b"{}")

    def until(f, seconds=60):
        end = time.time() + seconds
        while time.time() < end and not f():
            time.sleep(0.05)
        return f()
    root = "http://%s/" % server.host
    codes = [get("", root)[0], get("wrong/", root)[0], get("", Host="example.com")[0], get("", Origin="http://example.com")[0],
             get("", Sec_Fetch_Site="cross-site")[0], get("ask/clear", root, b"{}")[0], get("../paths.py")[0], get("ask/nothing", data=b"{}")[0]]
    code, body, headers = get("")
    check("only this window can talk to the program: no other page, computer or address", codes[:6] == [403] * 6 and codes[6] == 404 and codes[7] >= 400
          and code == 200 and b"app.js" in body and "default-src 'none'" in headers["Content-Security-Policy"], codes)

    folder = make_card(os.path.join(top, "card"), 3)
    nxt[:] = [os.path.join(top, "card")]
    ask("dropped")
    until(lambda: d.phase == "plan")
    news = json.loads(get("news?since=0")[1])
    shown = json.dumps(news)
    check("dropped files get listed, and the page never learns where they are", d.phase == "plan" and len(d.items) == 8
          and "VID_20260621_091000_00_002.insv" in shown and top not in shown and folder not in shown, "%d files" % len(d.items))
    lapse = [it for it in d.items if it.clip == "timelapse"][0]
    ask("set", ids=None, k="photos", key="every", v="60")
    ask("own", ids=[lapse.id], on=True)
    ask("out", ids=[lapse.id], k="photos", on=True)
    codes = [ask("set", ids=[lapse.id], k="photos", key="every", v="nonsense")[0], ask("set", ids=[99999], k="photos", key="every", v=1)[0]]
    check("one file can have its own choice; a value that makes no sense and a file that's gone do no harm",
          d.choice["photos"]["every"] == 60 and "photos" in lapse.own["video"] and "photos" not in d.choice["video"] and codes == [200, 400], codes)
    ask("keep", k="small", name="My small one")
    again = desk.Desk(None)
    check("choices are kept for the next time", again.choice["photos"]["every"] == 60 and "My small one" in [m["name"] for m in again.saved])
    ask("clear")
    check("the list can be cleared", d.phase == "hello" and not d.items)

    app = {}
    with open(os.path.join(paths.APP_DIR, "app.pyw"), encoding="utf-8") as f:
        exec(compile(f.read(), os.path.join(paths.APP_DIR, "app.pyw"), "exec"), dict(app, __name__="app", __file__=os.path.join(paths.APP_DIR, "app.pyw")), app)
    one = os.path.join(folder, "VID_20260621_090000_00_001.insv")
    vars_ = app["write_job"].__globals__
    vars_.update(app)
    app["write_job"](app["parse_job"](["--enqueue", "--no-raise", "--preset", presets.DEFAULTS[0]["name"], "--out", os.path.join(top, "beside"), one]))
    d.take_jobs()
    until(lambda: d.phase == "done")
    made = os.listdir(os.path.join(top, "beside")) if os.path.isdir(os.path.join(top, "beside")) else []
    check("a video sent here with a preset (right-click menu) is made right away, in its folder", d.phase == "done" and len(made) >= 1
          and "front" not in calls, made)

    ask("again")
    nxt[:] = [folder]
    ask("add", what="any")
    until(lambda: d.phase == "plan")
    ask("go")
    until(lambda: d.batch and d.batch.item)
    first = d.may_close(), d.closing
    ask("leave")
    until(lambda: "close" in calls, 20)
    check("closing while it works asks first, then stops and leaves nothing half-made", first == (False, 1) and "close" in calls and d.may_close()
          and not [x for x in os.listdir(paths.WORK_DIR) if x.startswith("batch-")], calls)
    d.shut()
    wrong = [r["message"][-300:] for r in engine.read_log() if r.get("event") == "window" and "nothing is called" not in r.get("message", "")]
    check("nothing went wrong behind the page", not wrong, "; ".join(wrong))


# ---------------------------------------------------------------- very many photos on one page

def page(top):
    view = mk.scene(3840)
    rng = np.random.default_rng(1)
    big = Image.fromarray(np.clip(view.astype(np.int16) + rng.integers(-25, 26, view.shape), 0, 255).astype(np.uint8))
    big.save(os.path.join(top, "one.jpg"), quality=95)
    l = []
    for n in range(80):
        l.append(os.path.join(top, "IMG_%03d.jpg" % n))
        shutil.copyfile(os.path.join(top, "one.jpg"), l[-1])
    with open(l[7], "wb") as f:
        f.write(b"\xff\xd8 not a photo")
    real, htmlpack.MOST_PHOTOS = htmlpack.MOST_PHOTOS, 60_000_000
    try:
        out = os.path.join(top, "many.html")
        info = htmlpack.pack_photos(l, out, "Many", width=htmlpack.ALBUM_MAX_WIDTH, quality=85)
        chk = htmlpack.verify(out, info)
        check("very many photos: they get smaller until browsers can open the page, a damaged one is left out and named",
              chk["ok"] and info["pieces"] == 79 and len(info["skipped"]) == 1 and "IMG_007" in info["skipped"][0]
              and os.path.getsize(out) < 62_000_000 * 4 / 3, "%d photos of %.0f MB together, on a page of %.0f MB" % (
                  info["pieces"], 80 * os.path.getsize(l[0]) / 1e6, os.path.getsize(out) / 1e6))
    finally:
        htmlpack.MOST_PHOTOS = real

    there = raw_photo(os.path.join(top, "with a place.insp"), mk.scene(1920), 1)
    with Image.open(there) as im:
        wide = im.convert("RGB").resize((1920, 960))
        exif = geo.exif_with_place(im.getexif())
        geo.copy_gps(im.getexif(), exif)
    flat = os.path.join(top, "with a place.jpg")
    wide.save(flat, quality=90)
    geo.put_jpeg_meta(flat, exif, geo.GPANO_XMP)
    with open(there, "rb") as f:
        behind = f.read()
    n = int.from_bytes(behind[-40:-36], "little")
    with open(flat, "ab") as f:
        f.write(behind[-n:])                                    # what the camera keeps behind its pictures
    pages = {}
    for on in (True, False):
        out = os.path.join(top, "map %s.html" % on)
        info = htmlpack.pack_photos([flat], out, "One", places_too=on)
        meta, whole = htmlpack.read_packed(out)[0], open(out, "rb").read()
        data = [base64.b64decode(x) for x in re.findall(rb'>([A-Za-z0-9+/=\s]{5000,})<', whole)]
        pages[on] = (bool(meta["items"][0].get("gps")), meta["map"], bool(info["places"]), any(b"Exif\0\0" in d for d in data),
                     any(d[-32:] == geo._TRAILER_MAGIC for d in data), len(data), htmlpack.verify(out, info)["ok"])
    with open(flat, "rb") as f:
        bare = geo.without_place(f.read())
    same = np.array_equal(np.asarray(Image.open(io.BytesIO(bare))), np.asarray(Image.open(flat)))
    check("a page without the map doesn't hold the place anywhere, and the picture is the same", geo.photo_place(flat) and same
          and pages == {True: (True, True, True, True, True, 1, True), False: (False, False, False, False, False, 1, True)}, pages)
    estimates(top, flat)


def estimates(top, flat):
    """Photos without GPS, on the map at a place worked out from the time (made-up places far out at sea)"""
    known = [(1000, 10.0, 20.0), (1600, 10.004, 20.0), (9000, 10.004, 20.0), (9600, 10.5, 20.0), (20000, 0.0, 179.999), (20100, 0.0, -179.999)]
    at = {t: geo.place_between(known, t) for t in (900, 1000, 1150, 5000, 9300, 20075, 30000, None)}
    check("an estimated place lies between the real ones before and after it, and only if those are close enough",
          abs(at[1150]["lat"] - 10.001) < 1e-9 and at[1150]["lon"] == 20 and abs(at[1150]["off"] - 445) < 1 and at[1000]["lat"] == 10
          and abs(at[20075]["lon"] + 179.9995) < 1e-9 and at[20075]["off"] < 230 and [at[t] for t in (900, 5000, 9300, 30000, None)] == [None] * 5, at)

    def item(kind, when, place=None, **k):
        it = batch.Item(os.path.join(top, "%s %s.jpg" % (kind, when)), kind)
        it.clock, it.place, it.gps = when, place, bool(place)
        for a, b in k.items():
            setattr(it, a, b)
        return it
    clip = item("video", None, info={"camera_offset": -25200, "gps": [(25200 + 1000 + k / 10, 10 + k * 1e-6, 20.0, 5.0) for k in range(3000)]})
    l = [item("photo", 900, (10.0, 20.0)), item("photo", 950), item("photo", 1200.02), item("photo", 1299), item("photo", 1310), clip]
    batch.estimate_places(l)
    first = [it.near and round(it.near["lat"], 4) for it in l]
    l[2].why = "it is damaged"
    batch.estimate_places(l[:1] + l[2:5])
    check("what the videos on the list recorded on the way counts, too, and after the last place there's no estimate",
          first == [None, 10.0, 10.002, 10.003, None, None] and l[2].near is None and l[3].near is None and l[1].public()["near"] == 20, first)

    photos, bare = [], os.path.join(top, "bare.jpg")
    with open(flat, "rb") as f, open(bare, "wb") as g:
        g.write(geo.without_place(f.read()))
    for k in range(4):                                          # only the first has GPS
        photos.append(os.path.join(top, "step %d.jpg" % k))
        shutil.copyfile(flat if k == 0 else bare, photos[-1])
    real = geo.photo_place(flat)
    near = {photos[1]: {"lat": real["lat"] + .001, "lon": real["lon"], "off": 223.0}, photos[2]: {"lat": real["lat"] + .002, "lon": real["lon"], "off": 223.0},
            photos[0]: {"lat": 1.0, "lon": 1.0, "off": 20.0}}
    out = os.path.join(top, "estimated.html")
    info = htmlpack.pack_photos(photos, out, "Estimated", guesses=near)
    meta, gpx = htmlpack.read_packed(out)[0], open(htmlpack.write_gpx(info, out), encoding="utf-8").read()
    off = htmlpack.pack_photos(photos, out[:-5] + " 2.html", "Without", places_too=False, guesses=near)
    check("the page says which places are estimated, the GPX file holds only real ones, and without the map there are none",
          [i.get("about") for i in meta["items"]] == [None, 223, 223, None] and [bool(i.get("gps")) for i in meta["items"]] == [True, True, True, False]
          and abs(meta["items"][0]["gps"][0] - real["lat"]) < 1e-6 and info["guessed"] == 2 and gpx.count("<wpt") == 1 and "3 on the map, 2 at an estimated place" in meta["subtitle"]
          and not off["guessed"] and not htmlpack.read_packed(out[:-5] + " 2.html")[0]["map"], (meta["subtitle"], gpx.count("<wpt")))
    import cdp
    if not cdp.find_browser():
        print("  no Chrome or Edge here: the map's marks are left out")
        return
    with cdp.Browser() as b:
        b.open(out, wait=.2)
        b.wait_for("window.V360 && V360.ready && !!document.querySelector('#mapsvg circle')", 60, .05)
        look = """JSON.stringify([document.querySelectorAll('#mapsvg .est').length, document.querySelectorAll('#mapsvg .ring').length,
                  document.getElementById('mapnote').textContent, document.getElementById('mapkey').offsetHeight > 0])"""
        seen = []
        for k in range(4):
            if k:
                b.key("ArrowRight", vk=39)
                b.wait_for("V360.index === %d" % k, 30, .05)
                time.sleep(.1)
            seen.append(json.loads(b.eval(look)))
        check("on the map, estimated places look different, say how far off they could be, and there's a key", [x[:2] for x in seen] == [[2, 0], [1, 1], [1, 1], [2, 0]]
              and seen[0][2] == "" and "Estimated place" in seen[1][2] and "250 m (800 ft)" in seen[1][2] and "No GPS" in seen[3][2] and all(x[3] for x in seen), seen)

        # the map pictures: nothing from the internet is asked for here, every request is stopped
        hosts = "JSON.stringify([...new Set([...document.querySelectorAll('#mapview img')].map(e => new URL(e.src).host))])"
        told, found = "document.getElementById('mapnote').textContent", {}
        b.call("Network.enable")
        for name, stop in (("one", ["*arcgisonline.com*", "*opentopomap.org*"]), ("all", ["*://*.*"])):
            b.call("Network.setBlockedURLs", urls=stop + (["*nationalmap.gov/arcgis/rest/services/USGSTopo/MapServer/tile/*"] if name == "all" else []))
            if name == "one":                                   # the second map answers, with a made-up picture
                b.call("Page.addScriptToEvaluateOnNewDocument", source=ANSWER)
            b.open(out, wait=.2)
            b.wait_for("window.V360 && V360.ready && V360.map && %s" % ("V360.map.asked.got > 0" if name == "one" else "V360.map.lost.street && V360.map.asked.miss > 2"), 30, .05)
            found[name] = json.loads(b.eval(hosts)), b.eval(told), "USGS" in b.eval("document.getElementById('mapcredit').textContent"), b.eval("V360.map.z") <= 16
            if name == "one":
                b.call("Page.addScriptToEvaluateOnNewDocument", source="window.noAnswer = true")
        b.eval("document.querySelector('[data-layer=terrain]').click()")
        b.wait_for("V360.map.asked.miss > 2", 20, .05)
        found["other"] = json.loads(b.eval(hosts)), b.eval(told)
    with open(out, encoding="utf-8") as f:
        page_ = f.read()
    check("the map: another one when the first doesn't answer, and it says so when none does", found["one"] == (["basemap.nationalmap.gov"], "", True, True)
          and "can't be loaded" in found["all"][1] and found["all"][0] == ["basemap.nationalmap.gov"] and found["other"][0] == ["tile.opentopomap.org"] and "can't be loaded" in found["other"][1], found)
    old = os.path.join(top, "Made earlier.html")
    with open(old, "w", encoding="utf-8") as f:
        f.write(page_.replace("World_Topo_Map", "Gone_Map").replace("function drawDots", "function drawDotsOnce"))
    was = prints(top)["Made earlier.html"]
    got = []
    for _ in range(2):
        with contextlib.redirect_stdout(io.StringIO()) as said:
            shrink360.main(["html", old, "--json"])
        got.append(os.path.basename(json.loads(said.getvalue())[0].get("output", "")))
    new = open(os.path.join(top, "Made earlier 2.html"), encoding="utf-8").read()
    names = [os.path.join(top, "IMG_20260621_10%02d00_00_%03d.jpg" % (10 * k, k)) for k in range(4)]
    for k, p in enumerate(names):
        shutil.copyfile(flat if k in (0, 2) else bare, p)
    with Image.open(names[2]) as im:
        exif = geo.exif_with_place(im.getexif(), place=(real["lat"] + .004, real["lon"], 5.0))
    geo.put_jpeg_meta(names[2], exif, geo.GPANO_XMP)
    for on in (True, False):
        htmlpack.pack_photos(names, os.path.join(top, "Walk %s.html" % on), "Walk", places_too=on)
    walk, off = (htmlpack.read_packed(htmlpack.renew(os.path.join(top, "Walk %s.html" % on))["output"])[0] for on in (True, False))
    check("and photos without GPS get an estimated place on its map, from the others on the page, but none if it has no map",
          ["about" in i for i in walk["items"]] == [False, True, False, False] and abs(walk["items"][1]["gps"][0] - real["lat"] - .002) < 2e-5
          and walk["subtitle"].endswith("· 3 on the map, 1 at an estimated place") and not any("gps" in i for i in off["items"]), walk["subtitle"])
    check("a page made earlier gets today's viewer as a new page, with the same photos and places, and stays as it was",
          prints(top)["Made earlier.html"] == was and new == page_ and got == ["Made earlier 2.html", "Made earlier 3.html"], got)
    check("no map pictures from OpenStreetMap's own server, which refuses pages opened from disk", "https://tile.openstreetmap.org" not in page_)


# a stand-in for the second map: its address gets a small picture made here
ANSWER = """(() => { const d = Object.getOwnPropertyDescriptor(HTMLImageElement.prototype, 'src'), c = document.createElement('canvas'); c.width = c.height = 8;
  Object.defineProperty(HTMLImageElement.prototype, 'src', {get() { return this.was || d.get.call(this); }, set(v) {
    if (!window.noAnswer && v.includes('USGSTopo')) { this.was = v; d.set.call(this, c.toDataURL()); } else d.set.call(this, v); }}); })()"""


# ---------------------------------------------------------------- the list, with a real mouse and keyboard in a hidden browser

def the_list(top):
    import cdp
    import desk
    import serve
    if not cdp.find_browser():
        print("  no Chrome or Edge here: left out")
        return
    d = desk.Desk(types.SimpleNamespace(pick=lambda what: [], front=lambda: None, close=lambda: None, dropped=lambda: [], ready=lambda *a: None))
    d.folder = os.path.join(top, "results")
    for n in range(24):
        kind = "video" if n < 8 else "photo"
        it = batch.Item(os.path.join(top, "%s_%d.%s" % ("VID" if n < 8 else "IMG", (n * 7) % 24 + 1, "insv" if n < 8 else "insp")), kind)
        it.id, it.raw, it.size, it.taken, it.gps = n + 1, True, int(1e6 * ((n * 11) % 24 + 1)), 1782032400 + 60 * ((n * 5) % 24), n % 3 == 0
        it.what, it.size_words, it.width, it.height = "360 " + kind, "8K", 7680, 3840
        if kind == "video":
            it.seconds = it.real = 10.0 * ((n * 3) % 8 + 1)
            it.fps, it.info = 24, {"width": 7680, "height": 3840, "duration": it.seconds, "fps": 24.0}
        d.items.append(it)
    d.items[5].why = "it is damaged"
    d.by, d.next_id, d.phase = {it.id: it for it in d.items}, 99, "plan"
    d._plan()
    d._touch(whole=True)
    server = serve.Server(d)
    server.start()
    META, SHIFT = 4 if osutil.IS_MAC else 2, 8

    with cdp.Browser(width=1360, height=1500) as b:
        b.call("Emulation.setDeviceMetricsOverride", width=1360, height=1500, deviceScaleFactor=1, mobile=False)
        b.open(server.address, wait=.2)
        b.wait_for("document.querySelectorAll('[data-file]').length === 24", timeout=20, step=.05)

        def click(sel, mod=0, count=1):
            x, y = b.eval("(e => { e.scrollIntoView({block: 'nearest'}); const r = e.getBoundingClientRect(); return [r.x + Math.min(r.width / 2, 60), r.y + r.height / 2]; })"
                          "(document.querySelector(%s))" % json.dumps(sel))
            for kind in ("mousePressed", "mouseReleased"):
                b.call("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left", buttons=int(kind == "mousePressed"), clickCount=count, modifiers=mod)
            settle()

        def key(name, code, vk, mod=0, text=""):
            b.call("Input.dispatchKeyEvent", type="keyDown", key=name, code=code, windowsVirtualKeyCode=vk, modifiers=mod, text=text)
            b.call("Input.dispatchKeyEvent", type="keyUp", key=name, code=code, windowsVirtualKeyCode=vk, modifiers=mod)
            settle()

        def settle():
            b.eval("new Promise(r => setTimeout(() => requestAnimationFrame(() => requestAnimationFrame(r)), 40))")

        def order():
            return b.eval("[...document.querySelectorAll('[data-file]')].map(e => +e.dataset.file)")

        def chosen():
            """The places in the list, from the top, of the files that look picked."""
            return b.eval("[...document.querySelectorAll('.row1')].map((e, n) => e.classList.contains('on') ? n : -1).filter(n => n >= 0)")

        def row(n):
            return ".row1 [data-file='%d']" % order()[n]

        def ticked():
            return sorted(it.id for it in d.items if it.on and not it.why)

        # ---- every column, both ways, each kind for itself
        value = {"n": lambda it: int(re.search(r"_(\d+)\.", it.name).group(1)), "t": lambda it: it.taken, "l": lambda it: it.real, "s": lambda it: it.size,
                 "g": lambda it: (1 if it.why else 0, it.after)}
        wrong, first = [], {}
        b.eval("document.querySelector('[data-sort=n]').click()")            # so that none of them begins as the chosen one
        for k in "tlsgn":
            for turn in (0, 1):
                click("[data-sort=%s]" % k)
                l, sign = [d.by[i] for i in order()], b.eval("document.querySelector('.by').textContent")
                up = "↑" in sign
                first.setdefault(k, up)
                for kind in ("video", "photo"):
                    got = [value[k](it) for it in l if it.kind == kind]
                    if got != sorted(got, reverse=not up) or len(got) != (8 if kind == "video" else 16):
                        wrong.append((k, turn, kind, got))
                if turn and up == first[k]:
                    wrong.append((k, "doesn't turn around"))
        check("a click on the top of each column sorts by it, and one more turns it around", not wrong and first == dict(
            t=True, l=False, s=False, g=False, n=True), wrong[:2] or "names and dates begin going up, sizes and lengths going down")

        # ---- picking, with the sizes going down
        click("[data-sort=s]")
        l, said = order(), []

        def step(what, want):
            got = chosen()
            if got != want:
                said.append("%s: %s, not %s" % (what, got, want))
        click(row(9)), step("click", [9])
        click(row(14), SHIFT), step("shift-click further down", list(range(9, 15)))
        click(row(11), SHIFT), step("shift-click nearer: it gets shorter", [9, 10, 11])
        click(row(6), SHIFT), step("shift-click above, over both kinds", [6, 7, 8, 9])
        click(row(12), META), step("cmd-click adds one", [6, 7, 8, 9, 12])
        click(row(7), META), step("cmd-click takes one out", [6, 8, 9, 12])
        click(row(20), META), step("cmd-click far away", [6, 8, 9, 12, 20])
        click(row(22), META | SHIFT), step("cmd and shift add a stretch", [6, 8, 9, 12, 20, 21, 22])
        click(row(3)), step("a click takes only this one", [3])
        click(row(3)), step("and once more none", [])
        click(row(5)), click(row(5), count=2), step("a double click counts once", [5])
        click(".row1:nth-child(4) .t4"), step("a click anywhere on the line counts", [2])
        click("[data-key=gphoto] b"), step("the line of a kind takes all of it", list(range(8, 24)))
        key("Escape", "Escape", 27), step("Esc", [])
        click(row(10)), key("ArrowDown", "ArrowDown", 40, SHIFT), key("ArrowDown", "ArrowDown", 40, SHIFT), step("shift and arrow", [10, 11, 12])
        key("ArrowUp", "ArrowUp", 38, SHIFT), step("and back", [10, 11])
        key(" ", "Space", 32, text=" "), step("space takes one out", [10])
        key("Escape", "Escape", 27), click(row(10)), key("ArrowDown", "ArrowDown", 40), key("ArrowDown", "ArrowDown", 40), step("arrows alone pick nothing", [10])
        key("ArrowDown", "ArrowDown", 40, SHIFT), step("a stretch starts where the arrows were", [12, 13])
        key("Home", "Home", 36), key("ArrowDown", "ArrowDown", 40, SHIFT), step("Home, then shift and arrow", [0, 1])
        click(row(20)), key("End", "End", 35, SHIFT), step("shift and End", [20, 21, 22, 23])
        key("Home", "Home", 36, SHIFT), step("shift and Home", list(range(21)))
        page = b.eval("Math.floor((document.getElementById('list').clientHeight - 38) / 46) - 1")
        click(row(2)), key("PageDown", "PageDown", 34, SHIFT), step("shift and Page Down", list(range(2, min(23, 2 + page) + 1)))
        end = min(23, 2 + page)                                             # the list is higher when no notice stands above it
        key("PageUp", "PageUp", 33, SHIFT), step("shift and Page Up", list(range(max(0, end - page), 3)))
        click("[data-key=gphoto] b"), click("[data-key=gphoto] b", SHIFT), step("shift on the same open kind keeps all of it", list(range(8, 24)))
        key("a", "KeyA", 65, META), step("cmd-A", list(range(24)))
        click("[data-sort=n]")
        step("sorting keeps them", list(range(24)))
        check("click, Shift-click, %s-click, arrows, Space, Esc and select all pick files the way other programs do" % ("Cmd" if osutil.IS_MAC else "Ctrl"),
              not said and order() != l, "; ".join(said))

        b.call("Emulation.setDeviceMetricsOverride", width=1360, height=640, deviceScaleFactor=1, mobile=False)
        click("[data-sort=n]"), click(row(20))
        hidden = 0
        for _n in range(18):
            key("ArrowUp", "ArrowUp", 38)
            hidden += b.eval("document.activeElement.closest('.row1').getBoundingClientRect().top < document.getElementById('cols').getBoundingClientRect().bottom - 1")
        check("the arrow keys never lead under the headings", not hidden and b.eval("document.activeElement.dataset.file") == str(order()[2]), hidden)
        b.call("Emulation.setDeviceMetricsOverride", width=1360, height=1500, deviceScaleFactor=1, mobile=False)
        key("Escape", "Escape", 27)

        # ---- what's done with several files
        click(row(9)), click(row(12), SHIFT)
        four = sorted(order()[9:13])
        b.eval("document.getElementById('only').click()"), settle()
        only = ticked()
        click("#t-%d" % four[0])                                             # a box among the picked ones
        none = ticked()
        key("Escape", "Escape", 27)
        click("#t-%d" % order()[15]), click("#t-%d" % order()[18], SHIFT)
        check("only the picked files get made; a tick on one of them counts for all, and Shift ticks a stretch", only == four and none == []
              and ticked() == sorted(order()[15:19]) and chosen() == [], (four, only, none, ticked()))
        click(row(9)), click(row(12), SHIFT), click("#own")
        b.wait_for("document.querySelector('#u-movie') && document.getElementById('own').checked", 5, .05)
        click("#u-movie")
        b.wait_for("document.querySelector('#u-movie').checked", 5, .05)
        own = sorted(it.id for it in d.items if it.own and "movie" in it.own["photo"])
        click(row(13), META)
        mix = b.eval("[document.querySelector('#own').checked, !!document.querySelector('#u-movie')]")
        click("#own"), settle()
        b.wait_for("document.getElementById('own').checked", 5, .05)
        check("several files can get a choice of their own together, and all the others keep theirs", own == four and "movie" not in d.choice["photo"]
              and mix == [False, False] and sum(bool(it.own) for it in d.items) == 5 and len({json.dumps(it.own) for it in d.items if it.own}) == 1, (own, mix))
        click("#own"), key("Escape", "Escape", 27)

        # ---- the map
        d.ask_tick([it.id for it in d.items], True)
        d.ask_out(None, "album", False)
        b.wait_for("document.getElementById('tomap') && !document.getElementById('o-album-map')", 5, .05)
        text = b.eval("document.querySelector('.onmap').textContent")
        click("#tomap")
        b.wait_for("document.activeElement.id === 'o-album-map'", 5, .05)
        name = b.eval("document.querySelector('[for=u-album], label:has(#u-album) b').textContent")
        shown = b.eval("(r => r.top >= 0 && r.bottom <= innerHeight)(document.activeElement.getBoundingClientRect())")
        click("#o-album-map")
        b.wait_for("document.querySelector('label:has(#u-album) b').textContent.includes('all of them')", 5, .05)
        check("the panel says how many can go on a map, leads to that choice, and it can be turned off", "5 of 16 photos and 3 of 7 videos" in text
              and "map" in name and shown and "album" in d.choice["photo"] and d.choice["album"]["map"] == 0, (text, name, shown))
        for it in d.items[9:15]:
            it.near = None if it.gps else {"lat": 10.0, "lon": 20.0, "off": 150.0}
        d.ask_set(None, "album", "map", 1)
        d._touch(whole=True)
        b.wait_for("!!document.getElementById('o-album-guess')", 5, .05)
        text = [b.eval("document.querySelector('.onmap').textContent"), b.eval("document.querySelector('label:has(#u-album) small').textContent")]
        was = b.eval("document.getElementById('o-album-guess').checked")
        click("#o-album-guess")
        b.wait_for("!document.querySelector('label:has(#u-album) small').textContent.includes('estimated')", 5, .05)
        check("it says how many get an estimated place, and that can be turned off", was and "4 more at an estimated place" in text[0]
              and "9 of 16 go on the map, 4 at an estimated place" in text[1] and d.choice["album"]["guess"] == 0, text)
        wrong = b.console()
        check("nothing went wrong on the page", not wrong, "; ".join(wrong)[:300])
    d.shut()


def run_part(name, top):
    os.makedirs(top, exist_ok=True)
    paths.ensure_dirs()
    if name not in ("page", "list"):
        play_insta360()
    try:
        {"timing": timing, "batch": many, "window": window, "page": page, "list": the_list}[name](top)
    except Exception as e:                                      # noqa: BLE001 - counts as a check that failed
        import traceback
        traceback.print_exc()
        check("the checks called %s ran to their end" % name, False, "%s: %s" % (type(e).__name__, e))


def run(parts=PARTS):
    """Each part in a program of its own, side by side: they are light. -> [[name, ok, detail]]"""
    top = tempfile.mkdtemp(prefix="360 batch test ")
    try:
        jobs = [(p, subprocess.Popen([sys.executable, os.path.abspath(__file__), p, "--in", os.path.join(top, p)], stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                     env=dict(os.environ, PYTHONIOENCODING="utf-8"))) for p in parts]
        out = []
        for p, job in jobs:
            text = job.communicate(timeout=600)[0]
            print("\n%s\n%s" % (p.capitalize(), text[:text.rfind("\n@@")] if "\n@@" in text else text), flush=True)
            out += json.loads(text[text.rfind("\n@@") + 3:]) if "\n@@" in text else [["the checks called %s ran" % p, False, text[-600:]]]
        return out
    finally:
        shutil.rmtree(top, ignore_errors=True)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    names = [a for a in sys.argv[1:] if a in PARTS]
    if "--in" in sys.argv:
        run_part(names[0], sys.argv[sys.argv.index("--in") + 1])
        print("\n@@" + json.dumps(RESULTS), flush=True)
        os._exit(0)                                             # the window's threads would go on waiting
    t0, results = time.time(), run(names or PARTS)
    bad = [r[0] for r in results if not r[1]]
    print("\n%d checks, %d failed%s, %.0f s" % (len(results), len(bad), ": " + "; ".join(bad) if bad else "", time.time() - t0))
    sys.exit(1 if bad else 0)
