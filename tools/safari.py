"""Drive Safari's engine (WebKit) for tests on a Mac, with the same methods as cdp.Browser. Safari itself takes orders
only once its own settings are changed, so this is a WebKit view in a window that nobody sees (safari_view.m, built
with Xcode's compiler when it's needed). The page is opened from disk, as a colleague would, and can't reach the
internet.

    with safari.Browser() as b:
        b.open(path_to_html)
        print(b.eval("document.title"))
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

SOURCE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "safari_view.m")
# WebKit draws nothing for a window that isn't on a screen, so the page gets its turns from a clock instead.
# Its errors are written down for console().
FIRST = """window.requestAnimationFrame = f => setTimeout(() => f(performance.now()), 8);
window.testErrors = [];
addEventListener("error", e => testErrors.push(e.message));
addEventListener("unhandledrejection", e => testErrors.push("promise: " + e.reason));"""
OFFLINE = json.dumps([{"trigger": {"url-filter": "^%ss?://" % x}, "action": {"type": "block"}} for x in ("http", "ws")])
KEYS = {"ArrowLeft": (123, "\uf702"), "ArrowRight": (124, "\uf703"), "Home": (115, "\uf729"), "End": (119, "\uf72b"),
        " ": (49, " "), "t": (17, "t")}


def missing():
    """Why it can't be used here, or ''."""
    if sys.platform != "darwin":
        return "not a Mac"
    if subprocess.run(["xcode-select", "-p"], capture_output=True).returncode != 0:
        return "needs Xcode or its command-line tools"
    return ""


class Browser:
    def __init__(self, width=1280, height=720, profile_parent=None):
        self.events, self.proc = [], None
        self.dir = tempfile.mkdtemp(prefix="browser-test-", dir=profile_parent)
        try:
            exe = os.path.join(self.dir, "safari-view")
            r = subprocess.run(["xcrun", "clang", "-fobjc-arc", "-O1", "-framework", "AppKit", "-framework", "WebKit",
                                "-o", exe, SOURCE], capture_output=True, text=True)
            if r.returncode != 0:
                raise RuntimeError("safari_view.m can't be built: %s" % r.stderr[-400:])
            self.proc = subprocess.Popen([exe, str(width), str(height), FIRST, OFFLINE, self.dir],
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            self._answer(60)
        except BaseException:
            self.close()
            raise

    def _answer(self, timeout):
        late = threading.Timer(timeout, self.proc.kill)
        late.start()
        try:
            line = self.proc.stdout.readline()
        finally:
            late.cancel()
        if not line:
            raise ConnectionError("WebKit is gone, or didn't answer in %d s" % timeout)
        r = json.loads(line)
        if "error" in r:
            raise RuntimeError("page error: %s" % r["error"])
        return r["value"]

    def call(self, do, timeout=60, /, **params):
        self.proc.stdin.write(json.dumps(dict(params, do=do)).encode() + b"\n")
        self.proc.stdin.flush()
        return self._answer(timeout)

    def open(self, path, wait=1.0):
        self.call("open", path=os.path.abspath(path))
        end = time.time() + 60
        while self.call("loading") and time.time() < end:
            time.sleep(0.05)
        time.sleep(wait)

    def eval(self, expr, timeout=60):
        return json.loads(self.call("eval", timeout, js="const x = await (%s); return JSON.stringify(x === undefined "
                                                        "? null : x);" % expr))

    def wait_for(self, expr, timeout=60, step=0.25):
        end = time.time() + timeout
        while time.time() < end:
            v = self.eval(expr)
            if v:
                return v
            time.sleep(step)
        raise TimeoutError("waited %s s for: %s" % (timeout, expr))

    def _input(self, do, **params):
        self.call(do, **params)
        self.eval("0")                             # the page answers this only after it has handled the event

    def key(self, key, code=None, vk=0):
        for down in (True, False):
            self._input("key", down=down, code=KEYS[key][0], text=KEYS[key][1])

    def drag(self, x0, y0, x1, y1, steps=6):
        self._input("mouse", what="down", x=x0, y=y0)
        for i in range(1, steps + 1):
            self._input("mouse", what="drag", x=x0 + (x1 - x0) * i / steps, y=y0 + (y1 - y0) * i / steps)
        self._input("mouse", what="up", x=x1, y=y1)

    def click(self, x, y):
        self.drag(x, y, x, y, steps=1)

    def wheel(self, x, y, dy):
        self._input("wheel", x=x, y=y, dy=dy)

    def screenshot(self, path):
        self.call("screenshot", path=os.path.abspath(path))
        return path

    def console(self):
        return ["EXCEPTION " + e for e in self.eval("window.testErrors || []")]

    def close(self):
        if self.proc:
            self.proc.stdin.close()                # the program ends by itself then
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
            self.proc.stdout.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
