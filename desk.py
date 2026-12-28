"""What the window shows and does (1.7), without the window: the list, the choices, reading files in, and the work.

The page (window/app.js) asks for `news` and sends what was clicked to `ask`. It knows files by their number and never
where they are. `host` is the real window (window.py): it shows the dialogs for picking files and folders. Tests bring
one of their own.
"""
import json
import os
import threading
import time
import traceback

import batch
import engine
import insta360
import osutil
import paths
import presets as presetlib
import settings

GUIDE = os.path.join(paths.APP_DIR, "docs", "QUICK-HELP.md")
SOUND = {"copy": "with sound", "speech": "with voices", "standard": "with sound", "none": "no sound"}


def _seconds(n):
    return "%s second%s" % (presetlib.fmt_num(n), "" if n == 1 else "s") if n < 120 else "%s minutes" % presetlib.fmt_num(n / 60.0)


def say_preset(k, c):
    """A saved choice in a few words."""
    size = {0: "full size", 5760: "5.7K", 3840: "4K"}.get(c.get("width", 0), "%d wide" % c.get("width", 0))
    if k == "small" or k == "page" and c["video"]:
        return "%s, %s, %s" % ("The whole video on a page" if k == "page" else "%d frames a second" % c["fps"] if c["fps"]
                               else "All its frames", size, SOUND[c["audio"]])
    if k == "slides":
        return "A view every %s, %s, %s" % (_seconds(c["every"]), "each for %s" % _seconds(c["hold"]) if c["hold"] else
                                            "each until the next", size)
    return "%s every %s, %s" % ("A page with a view" if k == "page" else "A photo", _seconds(c["every"]), size)


def say_place(path):
    """A folder in words: Movies › 360 Shrink and Share"""
    home, path = os.path.expanduser("~"), os.path.abspath(path)
    if os.path.normcase(path).startswith(os.path.normcase(home) + os.sep):
        l = path[len(home) + 1:].split(os.sep)
        if l[:3] == ["Library", "Mobile Documents", "com~apple~CloudDocs"]:
            l = ["iCloud Drive"] + l[3:]
        elif l[:2] == ["Library", "CloudStorage"] and len(l) > 2:
            l = [l[2].split("-")[0]] + l[3:]
    else:
        l = [x for x in path.split(os.sep) if x]
        l = l[1:] if l[:1] == ["Volumes"] else l
    return " › ".join(l if len(l) < 5 else l[:1] + ["…"] + l[-2:]) or path


class NotNow(Exception):
    """The page asked for something that can't be done any more: what it shows was a moment old."""


class Desk:
    def __init__(self, host=None):
        self.host = host
        self.lock = threading.RLock()
        self.changed = threading.Condition(self.lock)
        self.v, self.whole_v, self.stamp = 1, 1, {}             # what changed when: news() sends only that
        s = settings.load()
        self.choice = batch.tidy(s.get("choice"))
        self.choice["album"]["title"] = ""
        self.mode = s.get("place") if s.get("place") in ("folder", "next") else "folder"
        self.folder = s.get("folder") or (s.get("out_dir") if s.get("out_mode") == "folder" else None) or batch.default_folder()
        self.encoder = "cpu" if s.get("encoder") == "cpu" else "auto"
        self.awake = s.get("awake", True) is not False
        self.phase, self.items, self.by, self.next_id = "hello", [], {}, 1
        self.reading, self.read_stop, self.waiting_adds = None, None, []
        self.batch = self.worker = self.cancel = None
        self.stopping = self.leaving = self.closed = False
        self.closing = 0                                        # how often it was asked to close while it was busy
        self.result, self.said, self.now, self._now_n = None, "", "", 0
        self.look_ids, self.cards, self.chip = [], [], ""
        self.est, self.totals, self.auto = {}, {}, []
        self.saved, self.told = presetlib.load(), [0, ""]
        self._plan()

    # ---------------------------------------------------------------- news for the page

    def _touch(self, *items, whole=False):
        """Something changed: these files, or the whole list, or only the rest."""
        with self.lock:
            self.v += 1
            if whole:
                self.whole_v = self.v
            for it in items:
                self.stamp[it.id] = self.v
            self.changed.notify_all()

    def toast(self, text):
        """Said once at the bottom of the window. The same words again count as new."""
        with self.lock:
            self._now_n += 1
            self.now = text + "\u200b" * (self._now_n % 7) if text else ""
            self._touch()

    def news(self, since, wait=20.0):
        end = time.time() + wait
        with self.lock:
            while self.v <= since and not self.closed:
                left = end - time.time()
                if left <= 0:
                    break
                self.changed.wait(left)
            whole = since < self.whole_v
            l = self.items if whole else [it for it in self.items if self.stamp.get(it.id, 0) > since]
            return {"v": self.v, "state": self.state(), "whole": whole, "files": [it.public() for it in l]}

    def state(self):
        b, card = self.batch, any(osutil.on_card(it.path) for it in self.items if not it.why)
        mode = "folder" if card and self.mode == "next" else self.mode
        folder = say_place(self.folder)
        s = {"phase": self.phase, "computer": "Mac" if osutil.IS_MAC else "PC", "files_app": osutil.FILE_MANAGER,
             "trash": osutil.TRASH, "version": paths.VERSION, "reading": self.reading, "cards": [self._card_name(c) for c in self.cards],
             "kit": self._kit(), "said": self.said, "said_now": self.now, "told": self.told, "closing": self.closing, "choice": self.choice,
             "chip": self.chip, "est": self.est, "totals": self.totals, "job": None, "done": None,
             "save": {"mode": mode, "say": "the same folder as each original" if mode == "next" else folder, "folder_say": folder,
                      "why": "because nothing gets saved on a camera or card" if card and self.mode == "next" else "",
                      "next_ok": not card, "next_why": "These files are on a camera or its card, and nothing gets saved there"},
             "saved": [self._saved(p) for p in self.saved], "joining": insta360.load_settings(), "joins_more": not osutil.IS_MAC,
             "cfg": {"encoder": self.encoder, "awake": self.awake, "menu": self._menu()}, "can_menu": osutil.IS_WIN,
             "can_guide": os.path.exists(GUIDE), "two_dialogs": not osutil.IS_MAC}
        if b is not None and self.phase == "run":
            s["job"] = {"n": b.n, "of": b.of, "id": b.item.id if b.item else None, "name": b.name, "step": b.step, "part": round(b.part, 3),
                        "all": round(b.share, 4), "left": b.left, "failed": b.failed, "stopping": self.stopping, "steps": b.steps,
                        "at": b.at}
        if self.phase == "done":
            s["done"] = self.result
        return s

    @staticmethod
    def _card_name(path):
        return os.path.basename(path.rstrip("/\\")) or path

    @staticmethod
    def _saved(p):
        k, c = batch.from_preset(p)
        return {"name": p["name"], "k": k, "say": say_preset(k, c)}

    @staticmethod
    def _kit():
        if insta360.available():
            return {"why": "", "what": ""}
        return {"why": "Files straight from an Insta360 camera can’t be used on this computer yet.",
                "what": "Insta360’s joining software has to be set up first, once. The full guide says how. Videos and photos exported "
                        "as 360 from Insta360 Studio work right away."}

    @staticmethod
    def _menu():
        if not osutil.IS_WIN:
            return False
        import contextmenu
        return contextmenu.is_installed()

    # ---------------------------------------------------------------- what it would all come to

    def _plan(self):
        """Work out sizes and times again, after a choice or the list changed."""
        with self.lock:
            pace, c, moved = batch.paces(), self.choice, []
            total = {"bytes": 0, "after": 0, "seconds": 0.0, "short": False, "free": 0, "video": 0, "photo": 0, "video_after": 0,
                     "photo_after": 0}
            together = {"album": [], "movie": []}
            for it in self.items:
                if it.why:
                    continue
                own, outs = it.own or c, it.outs(c)
                after = sum(batch.bytes_for(it, k, own, self.encoder) for k in outs if k not in together)
                if after != it.after:
                    it.after = after
                    moved.append(it)
                if not it.on:
                    continue
                total["bytes"] += it.size
                total["after"] += after
                total[it.kind] += it.size
                total[it.kind + "_after"] += after
                total["seconds"] += batch.seconds_for(it, c, pace)
                for k in together:
                    if k in outs:
                        together[k].append(it)
            for k, l in together.items():
                n = batch.bytes_together(l, k, c)
                total["after"] += n
                total["photo_after"] += n
                total["seconds"] += pace[k] * len(l)
            free = batch.free_bytes(self.folder)
            total["free"], total["short"] = free or 0, free is not None and total["after"] > free - 1e9
            total["seconds"] = round(total["seconds"])
            self.totals = total
            look = [self.by[n] for n in self.look_ids if n in self.by and not self.by[n].why]
            l = look or [it for it in self.items if it.on and not it.own]
            own = look[0].own if look and all(it.own and it.own == look[0].own for it in look) else c
            v, p = ([it for it in l if it.kind == kind and not it.why] for kind in ("video", "photo"))
            self.est = {}
            for k in batch.VIDEO:
                some = [it for it in v if (it.made_here and k == "page") or not it.made_here and (k != "full" or it.raw)]
                self.est[k] = {"bytes": sum(batch.bytes_for(it, k, own, self.encoder) for it in some)}
                if k in ("slides", "photos") or k == "page" and not own["page"]["video"]:
                    self.est[k]["n"] = sum(batch.pictures_for(it, k, own) for it in some if not it.made_here)
            self.est["each"] = {"bytes": sum(batch.bytes_for(it, "each", own) for it in p)}
            for k in together:
                self.est[k] = {"bytes": batch.bytes_together(p, k, own)}
            self._touch(*moved)

    def _keep(self):
        """The choice is still there next time."""
        c = json.loads(json.dumps(self.choice))
        c["album"]["title"] = ""
        settings.change(choice=c, place=self.mode, folder=self.folder, encoder=self.encoder, awake=self.awake)

    # ---------------------------------------------------------------- files

    def add(self, places, change=None, start=False, then=None):
        """Put these files, or what's in these folders, on the list. change(item) sets it up, start: make them right away."""
        places = [p for p in places if p]
        if not places:
            return
        with self.lock:
            self.waiting_adds.append((places, change, start, then))
            if self.reading is not None:
                return
            self.reading, self.read_stop = {"n": 0, "of": 0}, threading.Event()
            if self.phase == "hello":
                self.phase, self.said = "read", ""
            self._touch()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        first = True
        while True:
            with self.lock:
                if self.read_stop.is_set():
                    self.waiting_adds.clear()
                if not self.waiting_adds:
                    self.reading = None
                    if self.phase == "read":
                        self.phase = "plan" if self.items else "hello"
                    self._plan()
                    self._touch(whole=True)
                    autos = bool(self.auto)
                    break
                places, change, start, then = self.waiting_adds.pop(0)
                have = [it.path for it in self.items] if change is None else []
            told = [0.0]

            def said(n, of):
                if time.time() - told[0] > 0.15:
                    told[0] = time.time()
                    self.reading = {"n": n, "of": of}
                    self._touch()
            try:
                found = batch.find(places, self.read_stop, said, have)
            except Exception as e:                              # noqa: BLE001 - said in the window
                self.log(e)
                self.toast("Those files couldn’t be read.")
                continue
            if self.read_stop.is_set():
                continue
            with self.lock:
                for it in found.items:
                    it.id, self.next_id = self.next_id, self.next_id + 1
                    if change and not it.why:
                        change(it)
                    if start and not it.why:
                        self.auto.append(it)
                    elif self.phase in ("run", "done"):
                        it.on = not it.why
                self.items = sorted(self.items + found.items, key=batch.order)
                batch.estimate_places(self.items)
                self.by = {it.id: it for it in self.items}
                self._touch(whole=True)
            left = []
            if found.others:
                left.append("%d that %s 360" % (found.others, "isn’t" if found.others == 1 else "aren’t"))
            if found.ours:
                left.append("%d that this app made" % found.ours)
            if not found.items:
                self.said = "Nothing new was found there." if have else "There were no 360 videos or photos in there."
                self.toast(self.said + (" Left out: %s." % " and ".join(left) if left else ""))
            elif left and first:
                self.toast("Left out: %s." % " and ".join(left))
            first = False
            if then:
                then(found.items)
        if autos:
            self._auto()

    def _auto(self):
        """Files that were sent here to be made right away, once nothing else is going on."""
        with self.lock:
            if self.phase == "run" or not self.auto:
                return
            l, self.auto = [it for it in self.auto if it.id in self.by and it.state == "waiting"], []
        if l:
            self._go(l)

    def job(self, j):
        """What the right-click menu, or another program, left for the window (see app.pyw)."""
        if j.get("raise", True) and self.host:
            self.host.front()
        if j.get("action") not in ("add", "scan") or not j.get("files"):
            return
        own, start = None, bool(j.get("start"))
        if j.get("preset"):
            try:
                k, c = batch.from_preset(presetlib.find(j["preset"], self.saved))
                own = dict(batch.tidy(self.choice), video=[k], photo=["each"], **{k: c})
            except KeyError:
                start = False
                self.toast("The saved choice “%s” isn’t there any more, so nothing was started." % j["preset"])
        out = j.get("out")

        def change(it):
            it.own, it.out = own and json.loads(json.dumps(own)), out
        self.add(j["files"], change if own or out else None, start)

    # ---------------------------------------------------------------- the work

    def _go(self, l=None, only_together=False):
        with self.lock:
            if self.phase == "run" or self.reading and l is None:
                return
            items = self.items if l is None else l
            self.cancel, self.stopping, self.result = threading.Event(), False, None
            self.batch = batch.Batch(items, self.choice, {"mode": self.state()["save"]["mode"], "folder": self.folder},
                                     insta360.load_settings(), self.encoder, self.cancel, self._told, self.awake)
            if not self.batch.todo and not only_together:
                return
            self.phase = "run"
            self._touch(*items)
            self.worker = threading.Thread(target=self._work, args=(self.batch, only_together), daemon=True)
            self.worker.start()

    def _told(self, it):
        self._touch(*([it] if it else []))

    def _work(self, b, only_together):
        b.run(only_together)
        with self.lock:
            made = [it for it in b.items if it.state == "made"]
            left = [it for it in self.items if it.on and not it.why and it.state == "waiting" and it.outs(self.choice)]
            wants = any(it.kind == "photo" and {"album", "movie"} & set(it.outs(self.choice)) for it in made)
            self.result = {"made": len(made), "left": len(left), "stopped": b.stopped, "from": sum(it.size for it in made),
                           "bytes": sum(g["size"] for it in made for g in it.got) + sum(g["size"] for g in b.all),
                           "all": [{k: g[k] for k in ("name", "say", "size")} for g in b.all], "bad": b.bad,
                           "together": bool(b.stopped and wants and not b.all)}
            self.phase, self.stopping = "done", False
            self._touch(whole=True)
            closing = self.leaving
        if closing:
            self._close()
        elif self.auto:
            self._auto()
        elif self.host and not b.stopped:
            self.host.ready(len(made), b.failed)

    def _close(self):
        self.closed = True
        self._touch()
        if self.host:
            self.host.close()

    def busy(self):
        return self.phase == "run"

    def may_close(self):
        """The window is about to close. False: it stays open and asks first."""
        if not self.busy() or self.leaving:
            return True
        with self.lock:
            self.closing += 1
            self._touch()
        return False

    def shut(self, patience=8.0):
        """The program ends: stop what's going on, so that nothing half-made is left."""
        if self.cancel:
            self.cancel.set()
        if self.read_stop:
            self.read_stop.set()
        if self.worker and self.worker.is_alive() and self.worker is not threading.current_thread():
            self.worker.join(patience)
        self.closed = True
        self._touch()

    # ---------------------------------------------------------------- what the page asks for

    def ask(self, name, a):
        f = getattr(self, "ask_" + name, None)
        if f is None:
            raise ValueError("nothing is called %r" % name)
        said = f(**a)
        return said if isinstance(said, dict) else {"said": said} if said else {}

    def _targets(self, ids):
        """The choice for all files, or the ones these files have of their own."""
        if ids is None:
            return [self.choice]
        l = [self.by.get(n) for n in ids]
        if not l or not all(it and it.own for it in l):
            raise NotNow("a file is gone, or has no choice of its own any more")
        return [it.own for it in l]

    def _planning(self):
        if self.phase in ("run", "read"):
            raise NotNow("not now")

    def ask_add(self, what, n=0):
        if what == "card":
            return self.add([self.cards[n]])
        self.add(self.host.pick(what))

    def ask_dropped(self):
        """Files were dropped on the window. Where they are only the window knows."""
        l = self.host.dropped()
        if self.phase in ("hello", "plan"):
            self.add(l)

    def tell(self, what):
        """Something was chosen in the menu bar: the page does what its button of that name does."""
        with self.lock:
            self.told = [self.told[0] + 1, what]
            self._touch()

    def ask_cancel(self):
        if self.read_stop:
            self.read_stop.set()

    def ask_clear(self):
        with self.lock:
            self._planning()
            if self.batch:
                self.batch.forget()
            self.items, self.by, self.stamp, self.phase, self.batch, self.said = [], {}, {}, "hello", None, ""
            self.choice["album"]["title"] = ""
            self.look_ids = []
            self._plan()
            self._touch(whole=True)

    def ask_again(self):
        self.ask_clear()

    def ask_go(self):
        self._go()

    def ask_together(self):
        """After a stop: the page or movie with the photos that are done."""
        self._go(only_together=True)

    def ask_retry(self):
        with self.lock:
            self._planning()
            for it in self.items:
                if it.state == "failed":
                    it.state, it.reason = "waiting", ""
        self._go()

    def ask_stop(self):
        with self.lock:
            if self.cancel and self.phase == "run":
                self.stopping = True
                self.cancel.set()
                self._touch()

    def ask_leave(self):
        with self.lock:
            self.leaving = True
            running = self.phase == "run"
            self.ask_stop()
        if not running:
            self._close()

    def ask_place(self, mode):
        if mode == "pick":
            got = self.host.pick("place")
            if not got:
                return None
            if osutil.on_card(got[0]):
                return "Nothing gets saved on a camera or card. Choose a folder on this computer."
            self.folder, self.mode = got[0], "folder"
        elif mode in ("folder", "next"):
            self.mode = mode
        self._keep()
        self._plan()

    def ask_open(self, what):
        if what == "folder":
            p = self.folder
            if self.state()["save"]["mode"] == "next" or self.batch and any(it.out for it in self.items):
                p = next((os.path.dirname(g["path"]) for it in self.items for g in it.got), p)
            if not os.path.isdir(p):
                return "That folder isn’t there any more."
            return osutil.open_path(p)
        if what == "guide":
            return osutil.open_path(GUIDE)
        whose, k = what.split(":")
        g = (self.batch.all if whose == "all" else self.by[int(whose)].got)[int(k)]
        if not os.path.exists(g["path"]):
            return "That file isn’t there any more. It may have been moved."
        vlc = osutil.find_vlc() if g["path"].lower().endswith(".mp4") else None      # a player that knows 360
        if vlc:
            return osutil.play_in_vlc(vlc, g["path"])
        osutil.open_path(g["path"])

    def ask_skill(self):
        """What an AI assistant needs to know to use this app by itself."""
        import helpdocs
        folder, zipped = helpdocs.export_skill()
        osutil.reveal(zipped)
        return "Saved in your Downloads folder. “HOW TO INSTALL.txt” in it says how to give it to an assistant."

    def ask_look(self, ids):
        """The files the panel on the right is about; none means all."""
        self.look_ids = list(ids)
        self._plan()

    def ask_parts(self, id, parts):
        with self.lock:
            self._planning()
            it = self.by[id]
            l = []
            for a, b, name in parts:
                a, b = max(0.0, float(a)), min(float(b), it.seconds)
                if b - a > 0.04:
                    l.append([round(a, 3), round(b, 3), batch.safe(name) if name.strip() else ""])
            if len(l) == 1 and l[0][0] == 0 and l[0][1] > it.seconds - 0.05 and not l[0][2]:
                l = []                                          # that's all of it
            it.parts = l
            self._plan()
            self._touch(it)

    def ask_tick(self, ids, on, only=False):
        """only: the others get the opposite, so that nothing but these is made."""
        with self.lock:
            self._planning()
            ids = set(ids)
            l = [it for it in self.items if not it.why and (only or it.id in ids)]
            for it in l:
                it.on = bool(on) == (it.id in ids)
            self._plan()
            self._touch(*l)

    def ask_out(self, ids, k, on):
        with self.lock:
            self._planning()
            kind = "photo" if k in batch.PHOTO else "video"
            for c in self._targets(ids):
                want = set(c[kind]) - {k} | ({k} if on else set())
                c[kind] = [x for x in (batch.PHOTO if kind == "photo" else batch.VIDEO) if x in want]
            self._changed(ids)

    def ask_set(self, ids, k, key, v):
        with self.lock:
            self._planning()
            for c in self._targets(ids):
                c[k][key] = batch.knob(k, key, v)
                if k == "page" and key == "video":
                    c[k].pop("base", None)
            self._changed(ids)

    def _changed(self, ids):
        self._keep()
        self._plan()
        self._touch(*(self.by[n] for n in ids or ()))

    def ask_own(self, ids, on):
        """These files get a choice of their own (the same one for all of them), or go along with all the others again."""
        with self.lock:
            self._planning()
            l = [self.by[n] for n in ids]
            for it in l:
                it.own = json.loads(json.dumps(self.choice)) if on else None
            self._plan()
            self._touch(*l)

    def ask_use(self, n, ids=None):
        with self.lock:
            self._planning()
            k, c = batch.from_preset(self.saved[n])
            for t in self._targets(ids):
                t[k], t["video"] = json.loads(json.dumps(c)), [k]
            self._changed(ids)
            return "From each video: %s." % batch.OUT[k][0].lower().replace("360 video", "360 video")

    def ask_forget(self, n):
        with self.lock:
            if len(self.saved) == 1:
                return "The last one stays."
            self._save([p for j, p in enumerate(self.saved) if j != n])

    def _save(self, l):
        self.saved = presetlib.save(l)
        if osutil.IS_WIN:
            import contextmenu
            contextmenu.refresh_if_installed(self.saved)
        self._touch()

    def ask_keep(self, k, name, ids=None):
        name = " ".join(name.split())
        if not name:
            return {"said": "Give it a name first."}
        if any(p["name"].lower() == name.lower() for p in self.saved):
            return {"said": "There’s already one called that. Choose another name."}
        p = dict(batch.preset_for(k, self._targets(ids)[0], self.encoder), name=name)
        if presetlib.validate(p):
            return {"said": "Use only letters, numbers, spaces and simple signs in the name."}
        with self.lock:
            self._save(self.saved + [p])
        return {"ok": True, "said": "Saved. It’s under Saved choices."}

    def ask_join(self, key=None, v=None, reset=False):
        s = dict(insta360.DEFAULTS) if reset else insta360.load_settings()
        if not reset:
            if key not in insta360.DEFAULTS:
                raise ValueError(key)
            s[key] = v
        insta360.save_settings(insta360.normalize(s))
        self._touch()

    def ask_cfg(self, key, v):
        if key == "encoder":
            self.encoder = "cpu" if v == "cpu" else "auto"
        elif key == "awake":
            self.awake = bool(v)
        elif key == "menu" and osutil.IS_WIN:
            import contextmenu
            contextmenu.install(self.saved) if v else contextmenu.uninstall()
        self._keep()
        self._plan()

    # ---- a list of parts, written by hand or by an assistant (see jobs.py)

    def ask_joblist(self):
        got = self.host.pick("list")
        if not got:
            return None
        import jobs
        try:
            job = jobs.load(got[0])
        except (OSError, UnicodeError, jobs.JobError) as e:
            return "That list can’t be read: %s." % batch.plain(e)
        groups, gone = {}, []
        for r in job["rows"]:
            src = insta360.first_lens(r["source"])
            if not os.path.exists(src):
                gone.append(os.path.basename(src))
                continue
            try:
                p = presetlib.apply_overrides(presetlib.find(r["preset"], self.saved), r["settings"])
            except (KeyError, ValueError) as e:
                return "Line %d of that list can’t be used: %s." % (r["line"], batch.plain(e.args[0] if e.args else e))
            groups.setdefault((src, json.dumps(p, sort_keys=True)), (p, []))[1].append(r)
        try:
            joining = insta360.apply_overrides(insta360.load_settings(), job["stitch"]) if job["stitch"] else None
        except (KeyError, ValueError) as e:
            return "That list can’t be used: %s." % batch.plain(e)
        for (src, _), (p, rows) in groups.items():
            k, c = batch.from_preset(p)
            own = dict(batch.tidy(self.choice), video=[k] + (["full"] if job["keep_stitch"] else []), **{k: c})

            def change(it, own=own, rows=rows):
                it.own, it.out, it.joining = own, job["out"], joining
                it.parts = [[min(r["from"] or 0.0, it.seconds), it.seconds if r["to"] is None else min(r["to"], it.seconds),
                             batch.safe(r["name"])] for r in rows if (r["from"] or 0) < it.seconds]
            self.add([src], change)
        return "Not found, so left out: %s." % ", ".join(sorted(set(gone))[:5]) if gone else None

    # ---- originals to the Trash, only when someone asks for it

    def _can_go(self):
        log, l = engine.read_log(), []
        for it in self.items:
            if it.why or osutil.removable(it.path) or it.id in {x.id for x in l} or any(x.path == it.path for x in l):
                continue
            if engine.recycle_check(it.path, log)["ok"]:
                l.append(it)
        return l

    def ask_bin(self):
        return {"files": [{"id": it.id, "name": it.name, "size": it.size} for it in self._can_go()]}

    def ask_binit(self, ids):
        self._planning()
        gone, kept = [], 0
        for it in self._can_go():
            if it.id not in ids:
                continue
            others = it.files[1:]
            if engine.recycle(it.path)["status"] != "recycled":
                kept += 1
                continue
            for f in others:                                    # the second half of the same clip
                engine.send_to_recycle_bin(f)
            gone.append(it)
        with self.lock:
            if self.phase == "plan":
                self.items = [it for it in self.items if it not in gone]
                self.by = {it.id: it for it in self.items}
                if not self.items:
                    self.phase = "hello"
            self._plan()
            self._touch(whole=True)
        n = len(gone)
        return "%s now in the %s.%s" % ("1 original is" if n == 1 else "%d originals are" % n, osutil.TRASH,
                                        " %d couldn’t be moved." % kept if kept else "")

    # ---------------------------------------------------------------- goes on by itself

    def watch(self, every=0.5):
        """Looks out for cards, and for files that were sent here. Runs until the window closes."""
        n = 0
        while not self.closed:
            try:
                if n % 4 == 0 and self.phase == "hello":
                    cards = osutil.cards()
                    if cards != self.cards:
                        self.cards = cards
                        self._touch()
                self.take_jobs()
            except Exception as e:                              # noqa: BLE001 - it looks again
                self.log(e)
            n += 1
            time.sleep(every)

    def take_jobs(self):
        try:
            names = sorted(n for n in os.listdir(paths.QUEUE_DIR) if n.endswith(".json"))
        except OSError:
            return
        for name in names:
            p = os.path.join(paths.QUEUE_DIR, name)
            try:
                with open(p, encoding="utf-8") as f:
                    j = json.load(f)
            except (OSError, ValueError):
                j = None
            try:
                os.remove(p)
            except OSError:
                continue
            if isinstance(j, dict) and time.time() - j.get("time", 0) < 600:
                self.job(j)

    def chips(self):
        """Which graphics chip does the work. Takes a moment, so it's asked in the background."""
        l = [n for n, e in (("Apple", "hevc_videotoolbox"), ("NVIDIA", "hevc_nvenc"), ("Intel", "hevc_qsv"))
             if engine.gpu_available(e, 3840, 1920)[0]]
        self.chip = "This computer has one from %s" % " and ".join(l) if l else "This computer has none that can do this"
        self._touch()

    def log(self, e):
        engine.log_event({"event": "window", "status": "failed", "time": batch._now(),
                          "message": "".join(traceback.format_exception(e))[-3000:]})
