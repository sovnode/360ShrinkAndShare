# 1.7 on Windows: what to check and what to build

Version 1.7 was built and tested on the Mac (December 2026). The window is new, and **nothing of it has been run on
Windows yet**. This is the list for the PC, in the order it's worth doing. What's left from 1.6 is in
[WINDOWS-1.6.md](WINDOWS-1.6.md).

## What 1.7 added

- **Many files at once** (`batch.py`; `shrink360.py batch`): a whole card, videos and photos mixed, one after another.
- **Timelapses and TimeShifts** (`cliptime.py`, `engine.py`): every picture's real time and place.
- **A new window**: a page (`window/`) in Edge WebView2 through pywebview. `mainwindow.py` has the Windows part (`Host`),
  `serve.py` hands out the page, `desk.py` is what's behind it. `gui.py` and `tips.py` are gone.

## First

1. `python -m pip install --user -r requirements.txt` (adds pywebview, pythonnet and what they need), PyAV as before in
   `pylib`. pythonnet has to support this Python.
2. `python tools\batchtest.py` (half a minute, needs no SDK and no clips), then `python selftest.py`.

## The window

3. `pythonw app.pyw`: does it open, at the right size, light and dark, at 100 %, 125 % and 150 %, and on a second screen? Is
   the taskbar picture right, and does the window come back where it was? Do the four cards on the first screen go on by
   themselves every 12 seconds, and do their buttons work (back, next, the dots, stop and play)?
4. **Add files > A camera card or folder...** and **> Files...** (`Host.pick`), **Change...** for the folder, and **... > Open a list
   of parts**.
5. **Drop files on the window.** The page only sees names; the paths come through `mainwindow.listen()`. pywebview's own way
   (`dom.document.events.drop`) can't be used: it runs its script through `eval`, which the page's rules forbid. The
   listening was tried on the Mac, the paths can only be tried here. Try a folder and several files at once.
   The list: click, Shift-click, Ctrl-click, Ctrl-A, Shift and the arrow keys, and sorting by each column
   (`batchtest.py list` does this in a hidden Edge or Chrome; try it once by hand in the real window).
   The map: photos without GPS go on it at an estimated place (`batchtest.py page`). Nothing in it depends on the computer.
6. **Stop**, **Carry on**, and closing the window while it works: it asks first, then stops within a few seconds. Afterwards
   no `MediaSDKTest.exe` may be running, and `work` has no `batch-...` folder.
7. The right-click menu: one file, several files, a saved choice, **Find 360 videos in this folder...**. The files have to arrive
   in the window that's open already (queue and mutex in `app.pyw`), and the window comes to the front.
8. **... > Settings**: "Show saved choices when I right-click a video" puts the menu there and takes it away.
9. **... > Move originals to the Recycle Bin**, with made-up files.
10. A computer without WebView2 (some Windows 10): what does it say? If it's nothing useful, look for it in `app.pyw`
    (`_open`) and say in plain words what to install.

## The work

11. A card with made-up files (`tools\made_up_insta360.py`; `tools\batchtest.py` has `make_card`) through the real Media SDK:
    normal clip, timelapse, TimeShift, a pair in two files, a broken one. Does the stitched video have as many pictures as
    the clip? `engine.joined_info` counts on that for timelapses. If the SDK drops or doubles some, say so in `cliptime.py`.
12. **`.insp` photos**: `insta360.photo_supported()` is still Mac only (WINDOWS-1.6.md, item 1). Until then the window lists them
    with the reason, and 360 JPEGs work. `stitch_photo` now also takes `cancel` and `tick`.
13. Only one heavy job at a time: start `shrink360.py batch` while the window works. The second one has to wait
    (`batch._OneAtATime`, `msvcrt.locking`).
14. The computer must not go to sleep while it works. `osutil.keep_awake()` uses `SetThreadExecutionState`, which counts for the
    thread that called it: it's called in the thread that works, so it should be right.
15. A camera or card: it shows up on the first screen by itself (`osutil.cards`, drives with a `DCIM` folder), and nothing can be
    saved there.

## The package

16. `package.ps1` was changed for the new window but not run: it adds pywebview, pythonnet, clr_loader, cffi and the `window`
    folder, and leaves out tkinter. Run it, look at the license files, run `tools\privacy_check.py --zip`, install it on a
    clean PC. `*.exe` and `*.dll` inside `webview\lib` and `pythonnet` are new in the package: does the leave-out check
    need to know them?
17. `packaging\README-install.txt` and `READ ME FIRST.txt` still describe the old window. Bring them up to date with
    `docs\QUICK-HELP.md`.
