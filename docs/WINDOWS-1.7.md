# 1.7 on Windows: what to check and what to build

**Done on 2026-12-28.** 1.7 runs on Windows, and there's a package. What came of it is right below; the list it came from follows as it was.

## What came of it

| Item | Result |
|---|---|
| 1, 2: the checks | `selftest.py` (190 checks, 2 skipped because they're for the Mac's chip) and the five groups of `batchtest.py`, all in the installed package with the real Media SDK. One check failed, because of a wrong sum in the check itself: with the SDK there, the list is higher. Put right, and it passes both with the SDK and without. All of `selftest.py` once more on the final code: 0 failed. |
| 3: the window | Opens at 125 %, light and dark, and comes back where it was, on both screens. 100 % and 150 % weren't tried. |
| 4: the dialogs | Files, a folder, and **Change...** all work, also with umlauts, a space and `%` in the path. |
| 5: dropping files | **Nothing arrived.** Put right (below). One file, several, a whole folder, and a name with `%20`, `#`, `&` and `'` in it work now. |
| 6: Stop, Carry on, closing | Stop takes 0.6 s, and Carry on makes the rest. **Closing while it worked froze the window for 10 s.** Put right: 0.8 s. No `MediaSDKTest.exe` stays, and no `batch-...` folder. |
| 7: the right-click menu | Tried by starting the program the way the menu does: several files at once, a folder, a saved choice. They arrive in the open window. |
| 8: Settings | The menu entries come and go with the box. Tried with a test name, so nobody's own menu was touched. |
| 9: the Recycle Bin | Offers only originals whose results are there. Only the one that was ticked went. |
| 10: no WebView2 | The window would have been empty. Now a message says what's missing and where to get it. |
| 11: real Media SDK | Normal clip, timelapse, TimeShift and a pair in two files come out right. **The SDK for Windows repeats the last picture once,** so a video has one more than the clip; `engine.joined_info` allows for it. |
| 12: `.insp` photos | Work on Windows now, through the same `MediaSDKTest.exe`. |
| 13: one heavy job at a time | The window says *Waiting for another job on this computer to finish*, and goes on when the command is done. |
| 15: a camera or card | Only tried with folders, not with a real card. |
| 16, 17: the package | 59 MB, 165 MB installed, texts written anew. Installed, updated over itself (settings stay, old program files go), and taken off again. Tried on this PC under a test name, not on a clean one. |
| 1.6: map layers | All four load from disk, in Edge and in Chrome. Lidar took up to half a minute. |
| 1.6: 8K slideshow | 7680 x 3840 HEVC comes out right on NVIDIA, Intel and the processor. |

**What had to be put right, all in the Windows part:**

- **Dropped files.** pywebview forgets its listeners each time a page has loaded, so `listen()` was sometimes too early and then never heard anything. It also turns `%20` in
  a name into a space. Now the page hands the files over itself, and only pywebview's list of paths is used (`Host.dress`, `Host.dropped`).
- **Closing.** `window.destroy()` waits for the window's own thread, which was waiting for the work to end. It's called from a thread of its own now (`Host.close`).
- **An empty window** while another Python program with a window was open. They all share one WebView2 folder, and it refuses a second program with other settings. This one
  has its own, `window` in the data folder.
- **A clip the SDK can't read** kept it going forever, with a list of errors that grew and grew. It's stopped now, and the clip is refused with a reason. So is a camera that it
  doesn't know: there it ended as if all was well, without a file.
- **The self-test in the package** stopped at its last group, because `tools\batchtest.py` wasn't in it.

**Not tried:** a real clip or photo from a camera (all of it was made up, also the `.insp` photos, which were smaller than a real one of 72 MP), a real camera card, a click in
File Explorer's own menu, 100 % and 150 %, and a PC without Python and without WebView2.

## What 1.7 added

- **Many files at once** (`batch.py`; `shrink360.py batch`): a whole card, videos and photos mixed, one after another.
- **Timelapses and TimeShifts** (`cliptime.py`, `engine.py`): every picture's real time and place.
- **A new window**: a page (`window/`) in Edge WebView2 through pywebview. `mainwindow.py` has the Windows part (`Host`),
  `serve.py` hands out the page, `desk.py` is what's behind it. `gui.py` and `tips.py` are gone.

## The list: first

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
