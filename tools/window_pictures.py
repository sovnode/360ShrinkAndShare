"""Pictures of the window's main screens, with made-up files, in light and dark. Nothing real is opened or made: the
page gets its data from this file instead of desk.py, and a hidden Chrome or Edge takes the pictures.

    python tools/window_pictures.py FOLDER [light|dark] [name ...]

Light and dark are two runs of their own, at the same time.
"""
import http.server
import json
import os
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))
import cdp  # noqa: E402

TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".svg": "image/svg+xml"}
T0 = 1782032400


def video(k, clip="", seconds=180.0, real=None, gps=True, sound=True, size=None, **more):
    n = int(seconds * (30 if clip else 24)) or 1
    f = {"id": k, "name": "VID_20260621_%02d%02d00_00_%03d.insv" % (9 + k // 3, k * 17 % 60, k), "kind": "video", "clip": clip,
         "raw": True, "made_here": False, "size": size or int(seconds * 14.6e6), "seconds": seconds, "real": real or seconds,
         "pictures": n, "every": [round((real or seconds) / n * .4, 1), round((real or seconds) / n * 2.2, 1)] if clip == "timeshift" else
         [round((real or seconds) / n, 1)] * 2, "fps": 30 if clip else 24, "gps": gps, "sound": sound and not clip, "taken": T0 + k * 900,
         "what": "" if clip else "360 video", "size_words": "8K", "on": True, "own": None, "parts": [], "why": "", "state": "waiting",
         "after": int(seconds * .92e6), "got": [], "reason": "", "notes": [], "when": [(real or seconds) * (k / 40) ** 1.2 for k in range(41)] if clip else None}
    return dict(f, **more)


def photo(k, gps=True, **more):
    f = video(k, seconds=0, gps=gps, size=int(31e6 + k * 137e3 % 6e6))
    f.update(name="IMG_20260621_%02d%02d%02d_00_%03d.insp" % (10 + k // 40, k * 7 % 60, k * 13 % 60, k), kind="photo", what="360 photo",
             size_words="72 megapixels", real=0, after=int(6.4e6), pictures=1)
    return dict(f, **more)


CHOICE = {"video": ["small"], "photo": ["each", "album"],
          "small": {"fps": 12, "width": 0, "audio": "copy", "cut": 20, "qp": 32, "chapter": 2, "lapse_all": 0},
          "slides": {"every": 5, "hold": 1.5, "width": 0, "crf": 32, "codec": "hevc", "audio": "none", "skip": False, "pick": "sharpest"},
          "photos": {"every": 5, "width": 0, "quality": 80, "skip": False, "pick": "sharpest"},
          "page": {"video": 0, "every": 5, "width": 5760, "quality": 80, "skip": False, "pick": "sharpest", "audio": "copy", "map": 1}, "full": {},
          "each": {"width": 0, "quality": 90}, "album": {"title": "", "map": 1, "guess": 1, "width": 0, "quality": 80}, "movie": {"hold": 4, "width": 3840}}


def base(phase="plan"):
    videos = [video(1, seconds=245), video(2, "timeshift", 72, 1860), video(3, seconds=431), video(4, "timelapse", 52, 7800, gps=False),
              video(5, seconds=170, gps=False), video(6, "timeshift", 38, 1140), video(7, seconds=96, parts=[[10, 45, ""]])]
    photos = [photo(k) for k in range(20, 62)]
    s = {"phase": phase, "computer": "Mac", "files_app": "Finder", "trash": "Trash", "version": "1.7", "reading": None, "cards": [],
         "kit": {"why": "", "what": ""}, "said": "", "said_now": "", "told": [0, ""], "closing": 0, "choice": CHOICE, "chip": "Uses the Apple graphics chip",
         "save": {"mode": "folder", "say": "Movies › 360 Shrink and Share", "folder_say": "Movies › 360 Shrink and Share", "why": "",
                  "next_ok": False, "next_why": "These files are on a camera card, and nothing gets saved there"},
         "est": {"small": {"bytes": 1.02e9}, "slides": {"bytes": 1.9e9, "n": 471}, "photos": {"bytes": 2.8e9, "n": 471}, "page": {"bytes": 1.3e9, "n": 471},
                 "full": {"bytes": 9.3e9}, "each": {"bytes": 420e6}, "album": {"bytes": 240e6}, "movie": {"bytes": 160e6}},
         "job": None, "done": None, "saved": [], "joining": {"stitch_type": "aistitch", "accessory": "auto", "stabilize": True}, "joins_more": False,
         "cfg": {"encoder": "auto", "awake": True, "menu": False}, "can_menu": False, "can_guide": True, "two_dialogs": False}
    vb, pb = sum(f["size"] for f in videos), sum(f["size"] for f in photos)
    s["totals"] = {"bytes": vb + pb, "after": 1.68e9, "seconds": 6900, "short": False, "free": 210e9, "video": vb, "photo": pb,
                   "video_after": 1.02e9, "photo_after": 660e6}
    return s, videos + photos


def mostly_photos():
    """A day with many photos, of which only some have GPS."""
    s, l = base()
    l = l[:7] + [photo(k, gps=k % 9 == 0, near=240 * (k % 9 > 0 and 27 < k < 72)) for k in range(20, 76)]
    return s, l


def hello():
    s, _ = base("hello")
    s["cards"] = ["Insta360"]
    return s, []


def running():
    s, l = base("run")
    for f in l[:3]:
        f.update(state="made", got=[{"name": f["name"][:-5] + " 360 small.mp4", "say": "Smaller 360 video", "size": f["after"]}])
    l[1].update(state="failed", got=[], reason="the camera file is damaged near its end")
    l[3]["state"] = "working"
    s["job"] = {"n": 3, "of": 49, "id": 4, "name": l[3]["name"], "step": "Joining the two lenses", "part": .41, "all": .17, "left": 5300, "failed": 1,
                "stopping": False, "steps": ["Joining the two lenses", "Making the smaller video", "Checking the result"], "at": 0}
    return s, l


def done():
    s, l = base("done")
    for f in l:
        f.update(state="made", got=[{"name": f["name"][:-5] + ".mp4", "say": SAY[f["kind"]], "size": f["after"]}])
    l[1].update(state="failed", got=[], reason="the camera file is damaged near its end")
    l[33].update(state="failed", got=[], reason="its two halves don’t belong together")
    s["done"] = {"made": 47, "left": 0, "stopped": "", "bytes": 1.61e9, "from": 17.2e9,
                 "bad": [], "together": False, "all": [{"name": "June 21, 2026.html", "say": "One web page with 41 photos and a map", "size": 238e6}]}
    return s, l


SAY = {"video": "Smaller 360 video", "photo": "360 photo"}
SHOTS = {"start": (hello, ""), "start 2": (hello, "document.getElementById('b-1').click()"), "start 3": (hello, "document.getElementById('b-2').click()"),
         "start 4": (hello, "document.getElementById('b-3').click()"),
         "list": (base, ""), "timeshift": (base, "document.querySelector('[data-file=\"2\"]').click()"), "working": (running, ""),
         "several": (mostly_photos, "document.getElementById('w-photo').ariaExpanded === 'false' && document.getElementById('w-photo').click();"
                     "setTimeout(() => { const l = [...document.querySelectorAll('[data-file]')].slice(-40), c = (e, k) => e.dispatchEvent(new MouseEvent('click', {bubbles: true, ...k}));"
                     " c(document.querySelector('[data-sort=s]'), {}); setTimeout(() => { const m = [...document.querySelectorAll('[data-file]')].slice(7); c(m[1], {}); c(m[5], {shiftKey: true}); c(m[7], {metaKey: true}); }, 200); }, 200)"),
         "map": (mostly_photos, ""), "map choice": (mostly_photos, "document.getElementById('tomap').click()"), "map help": (mostly_photos, "document.getElementById('gpshelp').click()"),
         "done": (done, ""), "where": (base, "document.getElementById('place').click()"),
         "more": (base, "document.getElementById('more-small').click()"), "parts": (base, "document.querySelector('[data-file=\"2\"]').click();setTimeout(()=>document.getElementById('parts').click(),200)")}


class Page(http.server.BaseHTTPRequestHandler):
    now = {}

    def do_GET(self):
        path = self.path.split("?")[0].lstrip("/") or "index.html"
        if path == "news":
            if not self.path.endswith("=0"):
                time.sleep(20)
            return self._say(json.dumps(self.now).encode(), "application/json")
        if path == "favicon.ico":
            return self._say(b"", "image/x-icon")
        with open(os.path.join(HERE, "window", os.path.basename(path)), "rb") as f:
            self._say(f.read(), TYPES[os.path.splitext(path)[1]])

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self._say(b"{}", "application/json")

    def _say(self, data, kind):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 32                                  # as in serve.py: with 5, a busy computer refuses a part of the page

    def handle_error(self, request, client_address):         # the browser went on to the next page
        pass


def main(folder, scheme, names=None, size=(1360, 860)):
    os.makedirs(folder, exist_ok=True)
    srv = Server(("127.0.0.1", 0), Page)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    with cdp.Browser(width=size[0], height=size[1]) as b:
        b.call("Emulation.setDeviceMetricsOverride", width=size[0], height=size[1], deviceScaleFactor=1.5, mobile=False)
        b.call("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": scheme},
                                                       {"name": "prefers-reduced-motion", "value": "reduce"}])
        for name, (made_up, then) in SHOTS.items():
            if names and name not in names:
                continue
            state, files = made_up()
            Page.now = {"v": 1, "state": state, "whole": True, "files": files}
            b.open("http://127.0.0.1:%d/" % srv.server_address[1], wait=.1)
            began = time.time()                              # on a busy computer the page may need a moment
            b.wait_for("document.readyState === 'complete' && [...document.querySelectorAll('#hello,#read,#app')].some(x => !x.hidden)", timeout=30)
            if time.time() - began > 3:
                print("  the page needed %.1f s" % (time.time() - began))
            time.sleep(.7)
            if then:
                b.eval(then)
                time.sleep(.6)
            if name.startswith("start"):
                time.sleep(8)                                # the drawings on the first screen move: wait for all of it
            b.screenshot(os.path.join(folder, "%s %s.png" % (name, scheme)))
            wide = b.eval("document.documentElement.scrollWidth > innerWidth")
            print(name, scheme, "too wide" if wide else "ok", *b.console())
            b.events.clear()
    srv.shutdown()


if __name__ == "__main__":
    out, rest = sys.argv[1], sys.argv[2:]
    if rest and rest[0] in ("light", "dark"):
        main(out, rest[0], rest[1:])
    else:
        runs = [subprocess.Popen([sys.executable, os.path.abspath(__file__), out, x] + rest) for x in ("light", "dark")]
        sys.exit(max(r.wait() for r in runs))
