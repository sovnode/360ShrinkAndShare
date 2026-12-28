# Porting 360 Shrink and Share to macOS

Notes for building a Mac version from this repository (written with 1.4, December 2026). **1.5 did steps 1-4
and a run-from-source launcher; see "Status (1.5)" at the end for what was done and what is left.** Read this whole
file before changing code; it is written so that a person or an AI assistant (Claude Code, Antigravity, Codex)
working on the Mac can start from it.

## The short version

- Most of the app is plain Python (tkinter, numpy, Pillow, PyAV) and runs on a Mac as it is: the window, presets,
  sharp-frame picking, 12 fps video, slideshows, photos, crop jobs, browser pages, the command line and the
  AI-assistant skill.
- About a dozen places call Windows directly. Each needs a Mac branch (listed below, with files).
- The GPU encoders change: NVIDIA (NVENC) and Intel Quick Sync do not exist on a Mac. Apple's hardware encoder
  (VideoToolbox, `hevc_videotoolbox`) takes their place, and its quality settings must be measured again.
- **Insta360 `.insv` clips:** Insta360's desktop Media SDK is published for Windows and Linux only (checked
  December 2026). 1.5 stitches them on Apple silicon Macs with `ins-stitch`, built by `tools/make_mac_insta360.py`
  from the media part of Insta360's **iOS** SDK (`INSCoreMedia`, through Mac Catalyst). Without it, `.insv` stays a
  camera original: export the 360 MP4 from Insta360 Studio (which runs on macOS). Never bundle or publish the SDK.

## Goals and rules for the port

1. **One codebase.** Keep Windows and Mac in the same files, with the platform differences in small functions
   (`if sys.platform == "darwin": ... else: ...`), ideally gathered in a new `platform_mac.py` / `osutil.py`.
   Do not fork the app. Windows behaviour must not change: run `selftest.py` on Windows before merging.
2. **Work on a branch** (for example `mac-port`) and open a pull request into `main`; merge only when the self-test
   passes on both systems.
3. **Privacy before every push:** `python3 tools/privacy_check.py`, and commit with `python3 tools/commit.py -m
   "..."` (UTC midnight dates; it runs the check). `tools/install_hooks.py` puts the check in the pre-push hook.
   Never commit presets, settings, logs, videos, photos, `install.json` or anything under `private/` (see
   `.gitignore`). On a fresh clone `private/` does not exist; the check then skips the deny-list but still finds
   e-mail addresses, user paths and the like. Add your Mac user name and computer name to a local
   `private/denylist.txt` (never committed) so the check catches them.
4. **Names follow OneDrive's rules** (no `" * : < > ? / \ |`, no trailing space or period): output files may be
   copied to OneDrive later. `engine.py` already cleans names; keep it that way.

## Setting up on the Mac

```
git clone https://github.com/sovnode/360ShrinkAndShare.git
cd 360ShrinkAndShare
git checkout -b mac-port
```

Python 3.14 from python.org (the universal installer includes Tk 8.6/9; Homebrew's Python needs `python-tk`
separately), then:

```
python3 -m venv .venv
source .venv/bin/activate
pip install av numpy pillow
python3 -c "import av, numpy, PIL, tkinter; print(av.__version__, tkinter.TkVersion)"
python3 -c "import av; print('hevc_videotoolbox' in av.codecs_available, 'libx265' in av.codecs_available)"
```

The last line tells whether the PyAV wheel's FFmpeg has VideoToolbox and x265. Both are needed. If
`hevc_videotoolbox` is missing, the CPU (`libx265`) still works, only slower.

First runs, in this order (each will fail somewhere Windows-only at first; that list is below):

```
python3 shrink360.py --help
python3 shrink360.py gpu
python3 shrink360.py convert SOME_360_VIDEO.mp4 --preset "Slideshow movie full quality" --json
python3 app.pyw
python3 selftest.py
```

## Where the Windows-only code is

| Area | Where | Windows today | Mac replacement |
|---|---|---|---|
| Data folder | `paths.py` (`DEFAULT_DATA_DIR`, `PYTHONW`, `PYTHON`) | `%LOCALAPPDATA%\360 Shrink and Share`, `pythonw.exe` | `~/Library/Application Support/360 Shrink and Share`; `sys.executable` |
| One window at a time | `app.pyw` (`CreateMutexW`, `AllowSetForegroundWindow`) | named mutex; right-click calls become job files in the data folder's queue | a lock file with `fcntl.flock` in the data folder; keep the queue-folder hand-over as it is |
| Screen scaling, taskbar id | `gui.py` `run()` (`SetProcessDpiAwareness`, `SetCurrentProcessExplicitAppUserModelID`) | Windows calls | skip both on macOS (Tk on the Mac handles Retina itself) |
| Window placement on screen | `gui.py` `_on_screen()` (`MonitorFromPoint`) | checks the saved position is on a monitor | on macOS check against `winfo_screenwidth/height`, or skip |
| Removable drive check | `gui.py` (`GetDriveTypeW`) | warns about saving to a USB stick | `/Volumes/...` that is not the start-up disk, or skip |
| Open a file or folder | `gui.py` (`os.startfile`, about 5 places) | `os.startfile` | `subprocess.Popen(["open", path])` |
| Show in folder | `gui.py` (`explorer.exe /select,`, 4 places) | Explorer with the file selected | `subprocess.Popen(["open", "-R", path])` (Finder, file selected) |
| VLC | `gui.py` `VLC_PATHS`, `find_vlc()` | `C:\Program Files\VideoLAN\VLC\vlc.exe` | `/Applications/VLC.app/Contents/MacOS/VLC` (or `open -a VLC file`) |
| Recycle Bin | `engine.py` `recycle()` (`SHFileOperationW`) | to the Recycle Bin, undoable | to the Trash: Finder via `osascript -e 'tell application "Finder" to delete POSIX file "..."'` (keeps Put Back), or the `send2trash` package. Keep `recycle_check()` unchanged: it is the safety rule |
| OneDrive online-only files | `engine.py` (`RECALL_ON_DATA_ACCESS`, `GetFileAttributesW`), `is_online_only()` | file attributes say "not on disk"; such files are listed, never opened | OneDrive / iCloud on macOS use File Provider: a dataless file has `st_flags & 0x40000000` (`SF_DATALESS`). Use that, so reading never triggers a download |
| Downloads folder | `helpdocs.py` (`SHGetKnownFolderPath`) | the user's Downloads | `~/Downloads` |
| Right-click menu | `contextmenu.py` (all of it: `winreg`, `SHChangeNotify`) | Explorer menu entries under HKCU, one per preset | a Finder **Quick Action** per preset (an Automator `.workflow` in `~/Library/Services` that runs `python3 shrink360.py convert "$@" --preset "..."` or drops a job file in the queue folder and opens the app). Or leave out for version 1 and hide the Tools menu item on macOS |
| Hover help on menus | `tips.py` (`_menu_windows`, `_menu_rect`, `_work_area`: `user32`) | pop-up beside the native Windows menu, kept on the right monitor | the Mac menu bar sends Tk few hover events: menu pop-ups will probably not work. Keep the hover help on settings (plain Tk, works anywhere) and make the menu part a no-op on macOS. `_work_area` can return the screen size |
| Insta360 SDK | `insta360.py` (`MediaSDKTest.exe`) | stitches `.insv` | no desktop Mac SDK; done in 1.5 with `ins-stitch` from the iOS SDK (see "Status (1.5)"). Without it `available()` is False, `.insv` stays a camera original and the Insta360 menu items stay hidden |
| Browser tests | `tools/browsertest.py`, `tools/cdp.py` (Edge / Chrome paths) | headless Edge and Chrome | `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome`. Safari cannot be driven this way; `tools/safari.py` opens the pages in Safari's engine instead (WebKit, in a window that nobody sees) |
| Packaging | `package.ps1`, `packaging/`, `tools/make_zip.py` | a zip with its own Windows Python and an installer | see "Packaging" below |
| `ctypes.wintypes` imports | `engine.py`, `app.pyw` | | check that `from ctypes import wintypes` imports on macOS; if not, import it only on Windows |

Search for more with: `grep -n "windll\|wintypes\|startfile\|explorer\|winreg\|LOCALAPPDATA\|\.exe" *.py app.pyw tools/*.py`

## GPU encoding on the Mac

`engine.py` picks encoders from `GPU_ENCODERS`, `ENCODER_ORDER` and `ENCODER_LABELS`, and maps each preset's CPU
quality (crf) to a GPU setting with measured tables (`hevc_nvenc` / `hevc_qsv` rows near the top of the file),
so a GPU file looks like the CPU file. The 12 fps video uses a fixed quantizer (`video_qp`, 32 by default) per
frame, with speeds in `CHAPTER_SPEEDS`.

For the Mac:

1. Add a `"apple"` hardware choice: `("hevc", "apple"): "hevc_videotoolbox"`, `("h264", "apple"):
   "h264_videotoolbox"`, label "Apple GPU (VideoToolbox)", and make `auto` mean apple on macOS. Add the choice to
   `presets.py` (`FIELDS["encoder"]`, `LABELS["encoder"]`) and to `tips.PRESET["encoder"]`.
2. VideoToolbox has no crf and no constant qp. On Apple Silicon it has a constant-quality mode, `-q:v 1..100`
   (higher = better). In PyAV that is `stream.options = {"q:v": "..."}` or `stream.codec_context.qscale`; test
   which one the wheel honours. Set the tag `hvc1` so QuickTime and Safari play the HEVC files.
3. Measure the mapping crf -> q:v and qp -> q:v the way 1.4 measured the presets: `tools/quality_sweep.py` (SSIM
   and PSNR against a near-lossless copy, plus crop sheets to look at). Pick, for each preset, the smallest
   file that looks the same as the Windows CPU result, and put the table next to the NVENC and Quick Sync ones.
4. Keep the fallback: when the GPU encode fails, the conversion is redone on the CPU and the result says so
   (the self-test checks this).
5. On Intel Macs VideoToolbox HEVC exists from 2017 models up; on older ones `auto` falls back to the CPU.

## The window on macOS

- tkinter works, but test: the `vista` theme does not exist (use `aqua`, which `style.theme_use` picks by default
  when `vista` fails; the code already tolerates the failure), fonts are `Segoe UI` in places (macOS substitutes;
  better to use `TkDefaultFont`), and the menu bar moves to the top of the screen.
- Keyboard: Ctrl+O and Ctrl+F become Cmd+O and Cmd+F (`<Command-o>`); F1 help is fine as a second key. The
  help windows' Find box binds `<Control-f>`; add `<Command-f>` on macOS.
- Right-click on the list is `<Button-2>` (and Ctrl+click) on macOS, not `<Button-3>`.
- Double-click-to-play, the Parts cell and drag and drop: check each one.
- Hover help on settings (`tips.attach`) is plain Tk and should work as it is.

## Packaging

For a first version, run from source: a `Start 360 Shrink and Share.command` file (a shell script Finder can
double-click) that activates the venv and runs `python3 app.pyw`. That is enough for your own Mac.

For others: an `.app` bundle with its own Python, built on the Mac (py2app, or Briefcase, or a hand-made bundle
with the python.org framework). Without an Apple Developer ID, Gatekeeper blocks it until the user right-clicks
the app > Open once; signing and notarising needs the paid Apple Developer account. Ship it as a `.zip` or
`.dmg` beside the Windows zip in the GitHub release, and extend `tools/privacy_check.py --zip` to the Mac
package before publishing.

## Testing

- `selftest.py` builds synthetic clips (8K, 10-bit, untagged, fisheye, 16:9, stereo) and checks every output; it
  should run on the Mac once the Windows-only calls are branched. Its GPU checks skip themselves when there is
  no such GPU; add VideoToolbox to them.
- The hover-help checks at the end of `selftest.py` read `gui.py` and `tips.py`, so new menu items or settings
  need an explanation in `tips.py`.
- Peak memory: the 8K conversions stay under 3 GB on Windows; check the same on the Mac.
- Real footage: one 8K and one 5.7K 360 MP4 exported from Insta360 Studio, through every built-in preset, then
  play the results in VLC for Mac and open the browser pages in Safari and Chrome.

## Suggested order

1. Make `shrink360.py convert` work on the CPU (paths, data folder, `wintypes` imports, Recycle Bin, online-only).
2. Run `selftest.py` until the CPU checks pass.
3. Add VideoToolbox and measure its quality table.
4. Make the window work (`app.pyw`, `gui.py`), with the Windows-only menu items hidden or replaced.
5. Finder Quick Actions (the right-click menu).
6. Packaging, then a release.

Update `README.md` (install and use on the Mac), `docs/QUICK-HELP.md` and `docs/REFERENCE.md` as features land,
and say clearly which features are Windows-only (the right-click menu, menu hover help). The list of differences
for users is `docs/WINDOWS-AND-MAC.md`; keep it current.

## Status (1.5, December 2026)

Done, on an M1 Pro with macOS 27 and Python 3.14 (python.org, Tk 9.0), PyAV 19.1 (its FFmpeg has
`hevc_videotoolbox`, `h264_videotoolbox` and x265):

- `osutil.py` holds the platform differences (open / reveal in Finder, VLC, Trash, dataless cloud files, display
  bounds through CoreGraphics, removable disks, fonts, Cmd shortcuts, right-click events, the menu bar's app name).
  Windows keeps its own calls unchanged beside them.
- `paths.py`: data folder in `~/Library/Application Support`; `app.pyw`: one window through `fcntl.flock` on
  `window.lock` in the data folder; the queue folder hand-over is unchanged.
- `engine.py`: the `apple` encoder (`hevc_videotoolbox`, `h264_videotoolbox`; nv12, constant quality through
  `flags=+qscale` and `global_quality = q * 118`, `realtime=0`, `allow_sw=0`), `auto` = apple on a Mac, VideoToolbox
  decoding, forced IDR keyframes work for chapters, the Trash, SF_DATALESS, `~/Library` skipped by scans.
  `presets.normalize` turns a GPU this kind of computer can't have into its own (a Windows `nvidia` preset becomes
  `apple` on a Mac, a Mac `apple` preset `auto` on Windows), so presets.json can move between them.
- Quality: `tools/vt_calibrate.py` measured `VT_QUALITY` (slideshows, per crf and width) and `VT_CHAPTER_QUALITY`
  (12 fps video, per qp) against x265 / x264 with the app's own stream settings, by PSNR. There was no 360 video
  on the Mac, so it ran on three real 12000x6000 360 photos (two views each; for the 12 fps video each photo turned
  0.5 degree a frame with sensor noise). **Run it again on real 360 video when there is some:**
  `.venv/bin/python3 tools/vt_calibrate.py OUTDIR clip1.mp4 clip2.mp4`.
- The window: aqua theme, Cmd+O / Cmd+F, right-click (Button-2, Button-3, Ctrl+click), Delete and Backspace,
  menu bar named "360 Shrink and Share" with Quit, Settings... (= Edit presets) and About, message boxes as sheets
  of the window in front, display-aware saved position, Dock icon from `icon.ico`, Trash wording. The right-click
  menu item and the preset's "Right-click menu" setting are hidden; menu hover help is off (the settings' works).
- `.insv`: the Insta360 SDK of December 2026 has Windows, Linux, Android and iOS versions; the iOS one is an
  `ios-arm64` framework with no macOS or Mac Catalyst slice. `tools/make_mac_insta360.py` uses it anyway, from the
  SDK zip the user downloaded (nothing of it is committed):
  - extracts `INSCoreMedia`, `SSZipArchive`, `model_info.json` and the AI model (`models/*.mlmodelc`);
  - retags both binaries from iOS to Mac Catalyst (`vtool -set-build-version maccatalyst 14.0 18.2 -replace`),
    renames them to plain `lib/lib*.dylib` (`install_name_tool`) and signs them ad hoc. Plain dylibs matter:
    as `.framework` bundles, Gatekeeper stopped the first launch with a prompt and dyld waited on it;
  - compiles `tools/insta360_mac/ins_stitch.m` with `-target arm64-apple-ios16.0-macabi` (UIKit, OpenGL ES and
    GLKit come from `/System/iOSSupport`), into `<data folder>/insta360-sdk/mac`.
  `ins-stitch` drives `INSExportSimplify` (PlaneStitch = 2:1 equirect). In INSCoreMedia 1.11.3 that class ignores
  its own `opticalFlowType` / `aiStitchPath` (optflow, dynamic and AI gave identical frames), so ins-stitch sets
  the stitch on the exporter's private render model (`INSRenderModelType`: `opticalFlowType`,
  `dynamicStitchType`, `modelPath`, finer sphere mesh for 8K) after the exporter's own `updateParam`; the SDK log
  then shows the AI flow estimator being made. It prints `progress 0.375`, `done`, or `error ...` for
  `insta360.stitch()`, and SIGTERM cancels. `insta360.mac_args()` maps the stitch settings; deflicker, defringe
  and grading have no equivalent there. The stitch is always 10-bit: INSCoreMedia writes 10-bit as H.265 and
  8-bit as H.264, and H.264 at 8K took 3 times as long. Speed (M1 Pro, 16.3 s X6 clip, AI stitch, 8K): stitch
  34 s, whole job with the 12 fps preset 50 s (`STITCH_X` 2.0 on a Mac).
- `Start 360 Shrink and Share.command` (makes the `.venv` the first time) and `tools/make_mac_app.py` (a small
  `.app` in `~/Applications` that starts this checkout).
- `selftest.py` has Apple GPU checks (encoder=apple, the H.264 4096 px fallback, 12 fps video on the Apple GPU);
  `tools/cdp.py` finds Chrome and Edge on a Mac. `tools/privacy_check.py` also looks for the Mac's user name, full
  name, computer names and `/Users/<name>` paths.

Fixed after 1.6 (December 2026), each with a check in `selftest.py`:

- Browser pages with a video didn't open in Safari. From a page on disk, Safari takes a MediaSource only through
  `srcObject`; Chrome and Edge refuse that and still get the `blob:` address (`viewer.html`, `stream()`).
- Clips in a folder with a space, an accent, `%` or `?` in its name were not stitched ("read local file failed").
  INSCoreMedia uses a clip's URL as its plain path in some places and decodes it in others, so `ins-stitch` now hands
  over an `NSURL` that gives the plain path in both (`PlainAddress`). Its scratch files went into the Mac's temporary
  folder and stayed there; they are now in `<output> aside` and removed. (A Mac Catalyst program ignores `TMPDIR`.)
- A clip or photo from a camera that INSCoreMedia doesn't know was reported as done, as plain magenta or two round
  pictures. `insta360.looks_stitched()` finds that out, on Windows too.
- A clip with crop parts that couldn't be stitched (a full disk, say) left its row in the window on "Converting" for
  good, and the rest of the list never started. It is now listed as failed, with the reason (`gui.py`, `_work()`).
- `tools/made_up_insta360.py` makes raw clips and photos for tests, so no real ones are needed.

1.7 (December 2026): many files at once, timelapses and TimeShifts, and a new window.

- **The window** is a page (`window/`), shown by WebKit through pywebview (`mainwindow.py`: dialogs, drop, menu bar,
  closing), served by `serve.py` to this window only (a secret in the address, strict page rules), with `desk.py` behind
  it. `gui.py` and `tips.py` are gone, and Tk isn't needed any more. The page never learns a path: it calls files by number.
- **Picking and sorting in the list** (`choose`, `sorted` in `window/app.js`) follow the same rules as TrueShrink's list: names
  and dates begin going up, sizes and lengths going down; a click takes one, Cmd or Ctrl adds or removes, Shift takes the
  stretch from the last click *instead of* what was picked, Cmd and Shift together add it. Shift with the arrow keys, Page Up and
  Down, Home and End does the same, from where the keys were last without Shift. The picked files are what the
  panel is about. The ticks are something else: what gets made. Change the rules in both programs or in neither.
- **The map** (`map` in a preset, `album.map` and `page.map` in a choice): without it `geo.without_place` takes EXIF, XMP and the
  camera's own data off the photos that go into the page. The files themselves keep them.
- **Estimated places** (`album.guess`): `batch.estimate_places` and `geo.place_between`, see "Map" in REFERENCE.md. Never write one
  into a file as if it came from GPS.
- **The cards on the first screen** (`window/brochure*.svg`) fade from one to the next every 12 s. The clock is the CSS animation
  of the line in the shown card's button (`turn` in `style.css`), so it rests by itself while the window is hidden. Turning them
  by hand stops it, and with "reduce motion" it doesn't start by itself.
- **`batch.py`** does the work for the window and for `shrink360.py batch`: one file after another, one heavy job at a time
  on the whole computer (`busy.lock`), a failure doesn't stop the others, stopping loses nothing that's done, results with
  the same settings are found again. A raw clip is joined once for everything that's made from it.
- **`cliptime.py`** reads what kind of clip it is and when each picture was taken (trailer record 0x101: field 26 the kind,
  133 and 30 / 59 the interval, 24 the first picture; record 0x600: one time per picture, in ms or us, which is worked
  out). `engine.py` picks views by real time, and gives each its own time and place. **So far this was only tried with
  made-up clips**, laid out as github.com/AdrianEddy/telemetry-parser reads real ones: try a real timelapse and a real
  TimeShift.
- **Album pages** hold about 500 MB of photos at most: with more, each gets smaller (`htmlpack.Fitting`).
- Checks: `tools/batchtest.py` (half a minute, also part of `selftest.py`). `tools/window_pictures.py` makes pictures of the
  window's screens, light and dark, with made-up files.
- WebKit pauses drawing in a window that nobody can see. A test that runs it hidden has to replace
  `requestAnimationFrame`.

Left to do:

1. Finder Quick Actions (the right-click menu), step 5 above.
2. A package for other Macs: an `.app` with its own Python, signed and notarised (needs a paid Apple Developer
   account), as a `.dmg` beside the Windows zip; extend `tools/privacy_check.py --zip` to it.
3. Re-run `tools/vt_calibrate.py` on real 360 video (one 8K and one 5.7K Insta360 Studio export), and the
   real-footage checks in "Testing" above (VLC for Mac, Safari and Chrome).
4. Run `selftest.py` on Windows before merging: Windows behaviour must not have changed.
5. Files dropped on the Dock icon would be a small addition (`application:openFiles:`, and document types in the `.app`).
6. `.insv` on a Mac: tested with one X6 clip only. Try an X4 / X5 clip and a two-file (`_00_` / `_10_`) clip,
   and stitch one clip on both computers to compare (see `docs/WINDOWS-AND-MAC.md`). A newer iOS SDK may need the
   `ins_stitch.m` declarations checked against its headers.
