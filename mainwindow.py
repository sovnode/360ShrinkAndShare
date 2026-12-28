"""The program's window (1.7): the page in the `window` folder, shown by the browser that's part of the computer (WebKit on
a Mac, Edge WebView2 on Windows) through pywebview. What it shows and does is in desk.py. Here is only what needs the
computer's own window: the dialogs for picking files, files that are dropped, the menu bar, and closing.
"""
import os
import re
import threading
import time

import osutil
import paths

NAME = paths.APP_NAME
SIZE, SMALLEST = (1240, 820), (820, 560)
ADD = "Choose a camera card, folders, videos or photos. You can pick several at once."
PLACE = "Choose the folder where everything gets saved."


def _parse(geometry):
    """'1200x800+40+60' -> what pywebview takes."""
    m = re.match(r"^(\d+)x(\d+)(?:\+?(-?\d+)\+?(-?\d+))?$", geometry or "")
    if not m:
        return None
    d = {"width": int(m[1]), "height": int(m[2])}
    return dict(d, x=int(m[3]), y=int(m[4])) if m[3] else d


class _Host:
    """What both kinds of computer have in common."""

    def __init__(self):
        self.window, self.desk, self.quitting = None, None, False

    def is_quitting(self):
        return self.quitting


if osutil.IS_MAC:
    import AppKit
    import Foundation
    from PyObjCTools import AppHelper

    class _Chosen(AppKit.NSObject):
        def chosen_(self, item):
            what = item.representedObject()
            if what == "quit":
                AppKit.NSApplication.sharedApplication().terminate_(None)
            else:
                self.host.desk.tell(what)

    _OPTION = AppKit.NSEventModifierFlagOption | AppKit.NSEventModifierFlagCommand
    _CONTROL = AppKit.NSEventModifierFlagControl | AppKit.NSEventModifierFlagCommand
    MENUS = (
        (NAME, (("About " + NAME, "orderFrontStandardAboutPanel:", ""), None, ("Settings…", "m-set", ","), None,
                ("Hide " + NAME, "hide:", "h"), ("Hide Others", "hideOtherApplications:", "h", _OPTION),
                ("Show All", "unhideAllApplications:", ""), None, ("Quit " + NAME, "quit", "q"))),
        ("File", (("Add Files…", "add", "o"), ("Open a List of Parts…", "m-list", ""), None, ("Close", "performClose:", "w"))),
        ("Edit", (("Undo", "undo:", "z"), None, ("Cut", "cut:", "x"), ("Copy", "copy:", "c"), ("Paste", "paste:", "v"),
                  ("Select All", "m-all", "a"))),
        ("View", (("Enter Full Screen", "toggleFullScreen:", "f", _CONTROL),)),
        ("Window", (("Minimize", "performMiniaturize:", "m"), ("Zoom", "performZoom:", ""))),
        ("Help", (("How It Works", "m-help", ""),)))

    class Host(_Host):
        @staticmethod
        def named():
            """Without this, the menu bar says Python."""
            bundle = AppKit.NSBundle.mainBundle()
            info = bundle.localizedInfoDictionary() or bundle.infoDictionary()
            info["CFBundleName"] = NAME

        @staticmethod
        def background():
            dark = Foundation.NSUserDefaults.standardUserDefaults().stringForKey_("AppleInterfaceStyle") == "Dark"
            return "#1c1c1e" if dark else "#ffffff"

        def pick(self, what):
            """Shows a panel on the window and waits until it's answered. -> the paths. macOS would drop whatever goes
            wrong there, and this would wait forever, so it's raised here."""
            answered, got, wrong, panels = threading.Event(), [], [], []

            def done(answer):
                try:
                    if answer == AppKit.NSModalResponseOK:
                        got.extend(str(u.path()) for u in panels[0].URLs())
                except Exception as e:                          # noqa: BLE001 - see above
                    wrong.append(e)
                answered.set()

            def show():
                try:
                    p = AppKit.NSOpenPanel.openPanel()
                    panels.append(p)
                    p.setCanChooseFiles_(what != "place")
                    p.setCanChooseDirectories_(what != "list")
                    p.setCanCreateDirectories_(what == "place")
                    p.setAllowsMultipleSelection_(what not in ("place", "list"))
                    p.setPrompt_("Choose" if what in ("place", "list") else "Add")
                    p.setMessage_(PLACE if what == "place" else "Choose a list of parts. It’s a text file whose name ends in .md."
                                  if what == "list" else ADD)
                    p.beginSheetModalForWindow_completionHandler_(self.window.native, done)
                except Exception as e:                          # noqa: BLE001 - see above
                    wrong.append(e)
                    answered.set()
            AppHelper.callAfter(show)
            answered.wait()
            if wrong:
                raise wrong[0]
            return got

        def dropped(self):
            """What was just dropped on the window. The page itself only gets to see the names."""
            board = AppKit.NSPasteboard.pasteboardWithName_(AppKit.NSPasteboardNameDrag)
            urls = board.readObjectsForClasses_options_([Foundation.NSURL], {AppKit.NSPasteboardURLReadingFileURLsOnlyKey: True})
            return [str(u.path()) for u in urls or []]

        def front(self):
            AppHelper.callAfter(AppKit.NSApplication.sharedApplication().activateIgnoringOtherApps_, True)

        def ready(self, made, failed):
            """Everything's done: the picture in the Dock jumps once, if someone is busy with something else."""
            AppHelper.callAfter(AppKit.NSApplication.sharedApplication().requestUserAttention_, AppKit.NSInformationalRequest)

        def close(self):
            self.quitting = True
            AppHelper.callAfter(self.window.native.close)

        def frame(self):
            w = self.window.native
            f = w.frame()
            return None if w.styleMask() & AppKit.NSWindowStyleMaskFullScreen else [
                f.origin.x, f.origin.y, f.size.width, f.size.height]

        @staticmethod
        def place(frame):
            """Where it was the last time, if its title bar can still be reached there."""
            x, y, width, height = frame
            top, main = y + height, AppKit.NSScreen.screens()[0].frame()
            for screen in AppKit.NSScreen.screens():
                s = screen.visibleFrame()
                if s.origin.x - width + 120 < x < s.origin.x + s.size.width - 120 and \
                        s.origin.y + 60 < top <= s.origin.y + s.size.height + 1:
                    return {"x": x - main.origin.x, "y": main.origin.y + main.size.height - top, "width": width, "height": height}
            return {"width": min(width, main.size.width), "height": min(height, main.size.height - 80)}

        def dress(self):
            AppHelper.callAfter(self._dress)

        def _dress(self):
            app = AppKit.NSApplication.sharedApplication()
            icon = os.path.join(paths.APP_DIR, "icon.ico")
            if os.path.exists(icon) and AppKit.NSBundle.mainBundle().bundleIdentifier() in (None, "org.python.python"):
                app.setApplicationIconImage_(AppKit.NSImage.alloc().initByReferencingFile_(icon))
            self.chosen = _Chosen.alloc().init()
            self.chosen.host = self
            bar = AppKit.NSMenu.alloc().init()
            for title, items in MENUS:
                menu = AppKit.NSMenu.alloc().initWithTitle_(title)
                for item in items:
                    if item is None:
                        menu.addItem_(AppKit.NSMenuItem.separatorItem())
                        continue
                    text, what, key, *more = item
                    own = not what.endswith(":")
                    line = menu.addItemWithTitle_action_keyEquivalent_(text, "chosen:" if own else what, key)
                    if own:
                        line.setTarget_(self.chosen)
                        line.setRepresentedObject_(what)
                    if more:
                        line.setKeyEquivalentModifierMask_(more[0])
                head = AppKit.NSMenuItem.alloc().init()
                head.setSubmenu_(menu)
                bar.addItem_(head)
            app.setMainMenu_(bar)
            w = self.window.native
            w.setCollectionBehavior_(w.collectionBehavior() | AppKit.NSWindowCollectionBehaviorFullScreenPrimary)
            w.contentView().configuration().preferences().setTabFocusesLinks_(True)      # or Tab only stops at text fields
else:
    import ctypes

    class Host(_Host):
        @staticmethod
        def named():
            """Without this, the taskbar takes it for Python."""
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(NAME)

        @staticmethod
        def background():
            import winreg
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                    r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
                    return "#ffffff" if winreg.QueryValueEx(k, "AppsUseLightTheme")[0] else "#1c1c1e"
            except OSError:
                return "#ffffff"

        def pick(self, what):
            """Windows can't offer files and folders in one dialog, so the page asks which (two_dialogs)."""
            import webview
            if what in ("folder", "place"):
                return list(self.window.create_file_dialog(webview.FileDialog.FOLDER, allow_multiple=what == "folder") or [])
            kinds = ("Lists of parts (*.md)",) if what == "list" else (
                "360 videos and photos (*.insv;*.insp;*.mp4;*.mov;*.m4v;*.jpg;*.jpeg)", "All files (*.*)")
            return list(self.window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=what != "list", file_types=kinds) or [])

        def dropped(self):
            """The paths arrive by another way than the page's own message, so it may take a moment."""
            from webview.dom import _dnd_state
            until = time.monotonic() + 3
            while not _dnd_state["paths"] and time.monotonic() < until:
                time.sleep(0.02)
            fell, _dnd_state["paths"] = _dnd_state["paths"], []
            return [path for _, path in fell]

        def _handle(self):
            return ctypes.c_void_p(int(str(self.window.native.Handle)))

        def front(self):
            user = ctypes.windll.user32
            if user.IsIconic(self._handle()):
                user.ShowWindow(self._handle(), 9)              # SW_RESTORE
            user.SetForegroundWindow(self._handle())

        def ready(self, made, failed):
            if ctypes.windll.user32.GetForegroundWindow() != self._handle().value:
                ctypes.windll.user32.FlashWindow(self._handle(), True)

        def close(self):
            """Whoever calls this must not wait for the window: closing it waits for the work to end, and the work may be what calls."""
            self.quitting = True
            threading.Thread(target=self.window.destroy, daemon=True).start()

        def frame(self):
            if str(self.window.native.WindowState) != "Normal":
                return None
            return [self.window.x, self.window.y, self.window.width, self.window.height]

        @staticmethod
        def place(frame):
            import webview
            x, y, width, height = frame
            for s in webview.screens:
                if s.x - width + 120 < x < s.x + s.width - 120 and s.y <= y < s.y + s.height - 60:
                    return {"x": x, "y": y, "width": width, "height": height}
            return {"width": width, "height": height}

        def dress(self):
            """pywebview keeps the paths of dropped files (webview.dom._dnd_state) when someone listens for them and the page
            hands the files over. The rest of its way isn't used: it forgets who listens once the page has loaded, and it takes
            a %20 in a name for a space."""
            from webview.dom import _dnd_state
            _dnd_state["num_listeners"] += 1
            self.window.run_js("document.addEventListener('drop', e => window.chrome.webview.postMessageWithAdditionalObjects("
                               "'FilesDropped', e.dataTransfer.files)); 1")


def run(geometry=None, mutex=None):
    """Open the window, and come back when it's closed. mutex: whatever keeps a second one from opening (app.pyw)."""
    paths.add_pylib()
    Host.named()
    import webview
    import desk as desklib
    import engine
    import serve
    import settings
    host = Host()
    desk = host.desk = desklib.Desk(host)
    engine.cleanup_work()
    server = serve.Server(desk)
    kept = settings.load().get("frame")
    where = _parse(geometry) or (host.place(kept) if isinstance(kept, list) and len(kept) == 4 else None) or {
        "width": SIZE[0], "height": SIZE[1]}
    w = host.window = webview.create_window(NAME, server.start(), min_size=SMALLEST, background_color=host.background(),
                                            text_select=True, **where)

    def closing():
        """False keeps it open."""
        if not host.is_quitting() and not desk.may_close():
            return False
        frame = host.frame()
        if frame and not geometry:
            settings.change(frame=frame)
        desk.shut()
        return True
    w.events.closing += closing

    def shown():
        for f in (desk.watch, desk.chips):
            threading.Thread(target=f, daemon=True).start()
    w.events.shown += shown
    # not in private mode: that would clear what other Python programs with a window have stored. This one stores nothing.
    # On Windows it has a folder of its own: they all share one otherwise, and while one of them is open with other settings,
    # WebView2 refuses this one, whose window then stays empty.
    webview.start(host.dress, private_mode=False, **({} if osutil.IS_MAC else {
        "icon": paths.ICON, "storage_path": os.path.join(paths.DATA_DIR, "window")}))
    desk.shut()
    return mutex


if __name__ == "__main__":
    run()
