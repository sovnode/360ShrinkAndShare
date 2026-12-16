# 360 Shrink and Share

Turns big 360-degree videos (walk-throughs) into small files that keep most of what
they're good for: you can still look all around every spot. It keeps **one sharp panorama every few
seconds** and writes either

- a **360 slideshow** (`.mp4`): each panorama shown 1.5 s, every one a keyframe and a chapter named by
  its time in the original, tagged as 360 so VLC opens it in its look-around view; or
- a **folder of 360 JPEG panoramas**, each tagged as a 360 photo (GPano); or
- a **12 fps video** (new in 1.2): the whole video stays playable, at 12 frames a second with its
  sound and every frame at the same quality, and the sharpest frame of every 2 s (any frame, not only the
  original's keyframes) is a keyframe with a chapter on it. Play it as a video, or pause and press
  Shift+N / Shift+P to jump from sharp frame to sharp frame. About 1/3 of an 8K export at qp 22
  (as sharp as the original), about 1/6 at qp 26, smaller again at qp 32 (the default since 1.4). Since 1.3.1 the 12 frames of each second
  are the ones nearest each 1/12 s mark, so a 25, 30 or 50 fps video also comes out at 12 fps (1.2 and 1.3
  kept every second frame of a 30 fps video, about 15 fps).

New in 1.3: any of these can be made as **one browser page** (`.html`) instead. It opens in Edge or Chrome
by double-click, with its own 360 viewer inside: nothing to install, no VLC, no internet. Photos become an
album you step through with the arrow keys; a video or slideshow plays in the page. See
[Browser pages](#browser-pages).

Works with equirectangular 360 videos up to 8K (7680 x 3840), 8- and 10-bit, H.264 or HEVC, mono or
stereo. Typical result: **1/20 to 1/600 of the original's size** (1/60 to 1/170 with the full-quality
slideshow preset). The GPU does the heavy work where there is one, so a 4-minute 5.7K survey takes about 15
seconds with a recent GPU.

Windows 10 / 11, 64-bit, and (new in 1.5) macOS on Apple silicon: see [Mac version](#mac-version).

## Install

**Easiest:** download `360 Shrink and Share <version>.zip` from the
[Releases](../../releases) page. It includes its own Python and video libraries; no admin rights.

1. Right-click the zip > Properties > tick **Unblock** (if shown) > OK.
2. Right-click > **Extract All...**, open the folder, double-click **Install.cmd**.
3. It installs to `%LOCALAPPDATA%\Programs\360 Shrink and Share` and adds Start-menu and Desktop shortcuts,
   a File Explorer right-click menu and an entry in Settings > Apps (which uninstalls it).

**From source:** Python 3.14 (64-bit, with tkinter) and `av` (PyAV), `numpy` and `Pillow`:

```
pip install av numpy pillow
pythonw app.pyw                  the window
python shrink360.py --help       the command line
python selftest.py               checks everything on synthetic clips (a few minutes)
```

## Use

- **Window:** add videos or a folder, pick a preset, press **Start**. The Status column says where each
  one was made ("Done - Intel GPU").
- **File Explorer:** right-click 360 videos (.mp4 .mov .m4v, and Insta360 .insv clips when the SDK is here) > **360 Shrink and Share** > a preset
  (Windows 11: under **Show more options**). On a folder: **Find 360 videos in this folder...**.
  Turn the menu on or off in **Tools > Right-click menu in File Explorer** (per user, HKCU).

### Watching the results in VLC

- Drag to look around; the mouse wheel zooms. Space pauses.
- **Shift+N / Shift+P**: next / previous panorama (they are chapters). **Playback > Chapter** lists them
  by their time in the original video.
- **E** (next frame) also steps one panorama at a time.
- 12 fps videos: play normally, or pause and use **Shift+N / Shift+P**: each chapter is the sharpest
  frame of its 2 s. Every frame has the same quality.

## Browser pages

For sending 360 material to people who can't install anything: the result is a single `.html` file with
the pictures and the viewer inside it.

- **In the window:** pick the **360 photo album for a browser** preset, or tick **Browser page** in any preset
  (**Edit presets...**); the right-click menu then makes pages too. (1.3's "Browser page" box in the main window
  was removed in 1.4: it repeated the preset setting.)
- **From what you already have:** **File > Browser page from a 360 video or slideshow (.mp4)...** and
  **File > Browser album from a folder of 360 photos...** (for example photos taken with a camera's
  interval timer; photos wider than 8192 px are reduced to that). Command line: `shrink360.py html`.
- **In the page:** drag to look around, mouse wheel (or + / -) to zoom, double-click to reset the zoom,
  F for full screen.
  - Album: Left / Right arrow for the previous / next photo, Home / End, T for the thumbnails. The
    direction you are looking in is kept from photo to photo.
  - Video: Space plays and pauses, Left / Right arrow steps through the panoramas (slideshow) or the
    sharp frames (12 fps video), click or drag the bar to jump, M for the sound.

What to expect:

| | |
|---|---|
| Size | the page is 1/3 bigger than the .mp4 or the photos it holds |
| Largest video | 1.5 GB of video in one page (tested in Edge and Chrome 157: opens in about 12 s, jumps in under 1 s). A bigger one is kept as the .mp4, and the result says so |
| Photo album | no fixed limit; 100 photos at 5760 px are about 200 MB |
| Browsers | Edge and Chrome (tested); a 360 view needs WebGL, which every current browser has |
| HEVC video | needs a PC whose graphics chip decodes HEVC (most since about 2017). Where it doesn't, the page says so: use the H.264 preset, or the photo album, which works everywhere |
| Slideshows made by 1.0 | were written as HEVC "Main Intra", which browsers can't play: convert the original again |

Why one file: a page opened from disk is not allowed to put a video or photo from a *separate* file into
a 360 view (the browser treats each local file as a different site), so everything is inside the page.
Videos are stored in pieces and only the few seconds around the playhead are handed to the browser, so a
long video doesn't have to fit in memory at once.

## Presets

| Preset | What it makes |
|---|---|
| Reduce frame rate to 12fps | the whole video at 12 fps with its sound, every frame at qp 32 (NVIDIA GPU), a chapter on the sharpest frame of every 2 s, blurriest 20 % of frames cut |
| Slideshow movie full quality | 1 panorama / 5 s at the video's own resolution, HEVC crf 32 |
| Slideshow movie low quality | 1 / 5 s at 2880 px, HEVC crf 34, skips repeats |
| Slideshow high compatibility | 1 / 5 s at the video's own resolution, H.264 crf 27, for PCs without HEVC |
| Converter to 360 photos | folder of JPEG panoramas at the video's own resolution, quality 80, 1 / 5 s |
| 360 photo album for a browser | one `.html` page: a 360 photo every 5 s (up to 5760 px, quality 80), arrow keys, thumbnails |

Every preset picks the sharpest frame of its interval.

**Cut the blurriest frames (12 fps video, 1.4):** the preset setting "Cut blurriest %" (`drop_blurry`, 0-50,
the built-in 12 fps preset 20) leaves out that share of frames from every 2 s, the blurriest by the same sharpness score,
never the chapter frame, the first frame or two frames in a row. Each frame left out is cut from the file (not
replaced): the next frame is shown longer, so the timeline and the sound stay in step and the file gets smaller.

**Quality settings (1.4):** every built-in preset was measured on a 5.7K survey and two 8K X6 clips against a
near-lossless copy, from the same frames, and set where a smaller setting started to show: 12 fps video qp 26 ->
32 (about half the size; at qp 26 a 12 fps file of an X6 stitch was bigger than the stitch), slideshows crf 30 ->
32, low quality 32 -> 34, H.264 24 -> 27, photos JPEG 88 -> 80 and the browser album 85 -> 80 (25 % smaller, no
visible difference at 2x zoom). The X6 preset stays at qp 35. Measurements and comparison pictures:
`quality-sweep 2026-12-14` in the data folder (tool: `tools\quality_sweep.py`).

Edit them in the window (**Edit presets...**): interval, width, sharpest or nearest frame, codec (HEVC,
H.264, AV1), quality, GPU, timing (1.5 s per panorama or the original's clock, with sound), skipping
repeats while the camera stands still, and which presets appear in the right-click menu.

A 12 fps video has one quality setting of its own, **12 fps video qp**, used for every frame (32 by
default since 1.4, about half the size of 26 with no visible loss; 22 measured as sharp as the original). There is no separate quality for the
frames between chapters: with softer frames between, the whole video looks soft while it plays. Its
interval is at most 5 s, because each interval's frames are held in memory until the sharpest is known
(about 1 GB per 2 s at 8K).

How the sharp frame is chosen: each candidate is shrunk to a 640 px grey copy and scored by the variance
of its Laplacian over the middle 60 % of the height (the stretched zenith and nadir are left out), so the
steadiest frame of each interval wins.

## Insta360 clips straight from the camera

With Insta360's Media SDK on the PC, the app also takes Insta360 camera clips (`.insv`, tested with the X6)
in the window, the right-click menu and the command line, so Insta360 Studio is only needed for editing by
hand. Each clip is first stitched to an 8K 360 video (7680x3840, 8-bit H.265, optical-flow stitching,
stabilisation on, sound kept) by the SDK's `MediaSDKTest.exe` in the work folder, then converted with the
chosen preset like any export, and the stitch is deleted (**Tools > Insta360 clips: also keep the 8K stitch**,
or `--keep-stitch`, to save it as `<clip> (8K stitch).mp4`). Results are named after the clip.

### Getting the Insta360 SDK

The SDK is free, but Insta360 gives it out only to people who apply:

1. Apply at **[insta360.com/sdk/apply](https://www.insta360.com/sdk/apply)**. Insta360 asks for your name, e-mail
   address, camera model and serial number, and what you will use the SDK for.
2. Insta360 answers by e-mail, usually within three working days. The e-mail holds a download link that stays
   valid and always gives the latest SDK.
3. Download the **Media SDK** for Windows, or the **iOS SDK** for a Mac (see "On a Mac" below). The Camera SDK is
   not needed.
4. Windows: unzip it into `<data folder>\insta360-sdk` so that `MediaSDK\bin\MediaSDKTest.exe` is inside, or
   point `V360_INSTA360_SDK` at the folder holding `MediaSDKTest.exe`. Then run `shrink360.py sdk` to check.

Insta360's SDK FAQ: [onlinemanual.insta360.com/developer/en-us/resource/sdk](https://onlinemanual.insta360.com/developer/en-us/resource/sdk).
SDK news and sample code: [github.com/Insta360Develop](https://github.com/Insta360Develop).


- The SDK is Insta360's, under their developer agreement (apply at insta360.com), and is not part of this app
  or its package. It is looked for in `V360_INSTA360_SDK` (the folder holding `MediaSDKTest.exe`), then
  `insta360_sdk` in `install.json`, then `<data folder>\insta360-sdk\MediaSDK\bin`. `shrink360.py sdk` says
  whether it was found. Without it, clips are listed as camera originals, as before.
- Insta360 asks for your name, e-mail and camera serial number before the download.
  `tools/sdk_privacy_scan.py SDK.zip --clip CLIP.insv --term "you@example.com"` checks that none of it is in
  the files you got (see `docs/WINDOWS-AND-MAC.md`, "Your details and the SDKs").
- **On a Mac (1.5):** Insta360's desktop SDK is for Windows and Ubuntu only, but the media part of its iOS SDK
  (`INSCoreMedia`) runs on Apple silicon Macs through Mac Catalyst. Get the iOS SDK from Insta360 (same developer
  agreement), install Xcode's command line tools (`xcode-select --install`), then run once:
  `.venv/bin/python3 tools/make_mac_insta360.py ~/Downloads/iOS-SDK-V1.11.3.zip`. It builds a small stitcher,
  `ins-stitch` (source in `tools/insta360_mac/`), and puts it with the SDK's library and AI model in
  `<data folder>/insta360-sdk/mac`; nothing of the SDK goes into this repository. Restart the app and `.insv`
  clips are taken as on Windows. The AI stitch runs on the Apple GPU at about 2 minutes per minute of 8K clip
  (M1 Pro; a 16 s X6 clip took 50 s from `.insv` to the finished 12 fps video). The same stitch settings apply, except deflicker, defringe and colour grading, which the iOS SDK's
  exporter does not have (the app says it leaves them out), and template stitching, done as dynamic. The stitch is
  always 10-bit H.265: that SDK writes 8-bit as H.264, which took 3 times as long at 8K. Tested with an X6 clip.
- **Stitch settings** (**Tools > Insta360 stitch settings...**, or
  `shrink360.py sdk --set key=value`; `convert --sdk key=value` for one run): stitching method (template,
  optical flow, dynamic, AI), lens guard or case (auto reads it from the clip), stabilisation, direction lock,
  stitch fusion, denoise, Color Plus, deflicker, defringe, 10-bit, bitrate and colour grading. **Help > Insta360 stitch
  settings: test results** shows the test below.
- **Test of every setting (2026-12-14),** one at a time from optical flow on a 28 s, 24 fps 8K clip in a plant,
  12 fps video at qp 35, a 4 GB NVIDIA laptop GPU:

  | Setting | Stitch | 12 fps file | What changed |
  |---|---|---|---|
  | optical flow | 97 s | 109 MB | clean seams |
  | template | 100 s | 109 MB | ghosted seams (a sign doubled) |
  | dynamic | 96 s | 109 MB | ghosted seams (a guard rail doubled) |
  | **AI stitch (default)** | 105 s | 109 MB | clean seams, the SDK's highest quality |
  | stitch fusion | 161 s | 109 MB | nothing visible |
  | denoise | 246 s | 86 MB | cleaner, sharpness down 6 % |
  | Color Plus | 132 s | 177 MB | brighter, more saturated |
  | deflicker / defringe / 10-bit | 97-112 s | 108 MB | nothing visible (the SDK made them 10-bit) |
  | bitrate 140 Mbps | 81 s | 117 MB | stitch 2.4x bigger, little gain |
  | lens guard auto / none | 90-97 s | 109 MB | identical (no guard on that clip) |

  Default: AI stitch, everything else off. `tools\sdk_eval.py CLIP OUTDIR` repeats the test on another clip.
- For a 12 fps video use a 12 fps preset at qp 35 (half the frames, about half the size of the 8K stitch);
  qp 26 makes a file bigger than the stitch, because the stitch is grainier than a Studio export.
- Timing on a laptop with a 4 GB NVIDIA laptop GPU: the AI stitch takes about 3.8 times the clip's length, the
  12 fps step about 1.6 times. The stitch needs about 3 GB of free graphics memory; with less (another 3D program
  open) it runs about 4 times slower. Before starting, the window says how long the stitch will take, which
  programs hold the graphics card, and over 30 minutes suggests exporting on a faster computer instead.
- Clips still on the camera or a card must be saved to a folder on the PC (**Save in folder**): nothing is
  written to the camera.
- Cameras: the SDK stitches ONE X / X2 / X3 / X4 / X5 / X6 / X4 Air and ONE R / RS clips (tested here: X6).
  X4, X5 and X6 write one `.insv` per video: add that. ONE R / RS and X2 / X3 at 5.7K and above write each lens
  to its own file (`_00_` and `_10_`): add either one, or both; you get one video, the `_00_` file stitched with
  its `_10_` partner. `LRV_` files are the camera's low-resolution previews: leave them.

## Crop jobs: parts of a video (1.4)

A crop job is a markdown file whose table lists parts of one or more 360 videos; each row becomes its own
output, made with any preset. The video always stays 360 (a crop is a time range). Written for AI assistants
as much as for people:

```markdown
# Crop job: bridge walk
source: %USERPROFILE%\Videos\360 Survey - Bridge.mp4
out: %USERPROFILE%\Videos\Crops
preset: Reduce frame rate to 12fps

| name        | from | to   | preset                       | settings   |
|-------------|------|------|------------------------------|------------|
| Bridge deck | 1:10 | 1:45 |                              |            |
| Pump P-101  | 2:05 | 2:20 | Converter to 360 photos      | interval=2 |
| Whole walk  |      |      | Slideshow movie full quality |            |
```

In the window, click a video's **Parts** cell (or right-click > **Parts of this video**) to give that one video
its own parts; each video in a batch has its own. **File > Open a crop job (.md)** loads a job file into the list
with its parts attached. `shrink360.py job "crop job.md" --check` checks every row and makes nothing; without `--check` it makes them
(`<video> - <row name> (...)`). The cut is exact to the frame and the sound stays in step. An Insta360 clip is
stitched once for all its rows. `job --template NEW.md` (or **Help > New crop job file...**) writes one to fill in.
Full format: `docs/REFERENCE.md`, section 7.

## Help, and the skill for AI assistants (1.4)

- **Help > Quick help** (F1): `docs/QUICK-HELP.md`, short, for people.
- **Help > Full reference**: `docs/REFERENCE.md`, every command, setting, file format and result field in
  detail, written for AI assistants (Claude, Antigravity, Codex and others) that run the app for you.
- **Help > Download the AI-assistant skill...** (`shrink360.py skill`): saves a skill (SKILL.md, the reference
  and a crop job template, filled in with where the app is on your PC) to your Downloads folder, as a folder
  and a .zip, with `HOW TO INSTALL.txt` for each assistant. Handy if you got the app from GitHub without it.
- **Hover help**: hold the mouse on a menu item, or on any setting in the preset editor, the Insta360 stitch
  settings or a video's parts, and an explanation pops up after a moment (beside the menu, or under the
  setting). The texts are in `tips.py`.
- **Find**: every help window (Quick help, Full reference, Read me) has a Find box at the top: every match is
  marked, Enter or F3 goes to the next, Shift+Enter or Shift+F3 back, Ctrl+F jumps to the box, Esc clears it.
  The stitch test results filter to the rows that contain the word. Read me now opens in the same window.

## The GPU

| Job | Done on |
|---|---|
| HEVC slideshow | Intel GPU (Quick Sync), else NVIDIA GPU (NVENC), else CPU (x265) |
| H.264 slideshow up to 4096 px wide | Intel GPU, else NVIDIA GPU, else CPU (x264) |
| H.264 wider than 4096 px, AV1 | CPU (x264, SVT-AV1) |
| 12 fps video (HEVC) | the preset's GPU (built-in preset: NVIDIA; Automatic = Intel, then NVIDIA), else CPU (x265) |
| Reading HEVC | NVIDIA GPU (NVDEC), else any GPU through D3D11, else CPU |
| On a Mac (1.5) | every GPU job above on the Apple GPU (VideoToolbox), else the CPU |

The preset's crf is turned into the GPU's constant quantizer with a table calibrated on real survey frames,
so a GPU file has about the same picture quality (PSNR) as the CPU encoder's. If a GPU run fails or its
file doesn't pass the check, the video is redone on the next GPU, then the CPU. `V360_NO_GPU=1` turns the
GPU off. **Tools > Check the GPU...** (or `shrink360.py gpu`) shows what the GPUs in your PC can do.

## Safety

- Outputs go next to the original, named `<video> (360 slideshow 5s 5760px HEVC, 1.5s each).mp4` or
  `<video> (360 frames 5s 3840px)\0012s 360.jpg` or `<video> (360 chapters 2s 7680px 12fps).mp4`;
  browser pages have the same names ending in `.html` (an album: `<video> (360 album 5s 5760px).html`).
  Nothing is ever overwritten.
- Every output is checked before it is moved into place: every frame decodes, count and length match,
  the 360 tags, keyframes and chapters are there. A browser page is then read back and compared with what
  was packed into it.
- **Originals are never changed or deleted**, except on request (right-click finished rows > **Send the
  original(s) to the Recycle Bin...**, or `shrink360.py recycle --yes`), and only when the log holds a
  checked conversion of exactly that file.
- OneDrive online-only files are not opened while scanning (that would download them); converting one
  asks first.
- Camera originals (`.insv` without the Insta360 SDK, `.360`, `.insp`, `.lrv`) and unstitched dual-fisheye
  videos are listed but not converted: export them as 360 MP4 from the camera's software first.

## Command line

```
python shrink360.py <command>
  presets                                   list presets
  probe FILE... [--preset NAME]             what a file is; estimated output size
  scan FOLDER... [--preset NAME] [--report out.csv] [--min-mb 20]
  convert FILE... --preset NAME [--html] [--out DIR] [--set key=value ...] [--keep-stitch] [--allow-download]
                                            FILE may be an Insta360 .insv clip (stitched by the SDK first)
  sdk                                       is the Insta360 Media SDK here; is the graphics card free enough
  html PATH... [--out DIR] [--width N|original] [--quality Q]
                                            a .mp4 or a folder of 360 photos on disk -> one browser page
  gpu                                       what the GPUs here can encode and decode
  log [--last N]                            what was done
  recycle FILE... [--yes]                   dry run, or send checked originals to the Recycle Bin
  menu install|remove|status                File Explorer right-click menu
  job JOB.md [--check]                      crop job: parts of videos, each its own output (job --template NEW.md)
  skill [--to FOLDER]                       the AI-assistant skill -> Downloads (folder + .zip)
  docs                                      where QUICK-HELP.md and REFERENCE.md are
```

`FILE` may be `@list.txt` (one path per line); `--json` gives machine-readable output.

## Data folder

Presets, settings, the conversion log and the work folder are in `%LOCALAPPDATA%\360 Shrink and Share`.
`V360_DATA_DIR` overrides it, and so does `data_dir` in an `install.json` beside `paths.py` (the
installer writes one; a source checkout can have its own, which is not committed).

## Building the install package

```
powershell -ExecutionPolicy Bypass -File package.ps1
```

makes `dist\360 Shrink and Share <version>.zip` from a local Python 3.14 (python.org) with numpy, Pillow and
PyAV. It contains no presets, settings, logs or other personal files; the build stops if one turns up.

## Files

| File | Purpose |
|---|---|
| `app.pyw` | starts the window; right-click calls become job files in the data folder (one window at a time) |
| `gui.py` | the window and the preset editor (tkinter) |
| `engine.py` | probe, frame picking, GPU / CPU encoding with fallback, chapters, JPEGs, checks, log, Recycle Bin, scan |
| `mp4meta.py` | reads and writes the 360 tags (Google Spherical V1 + V2) |
| `htmlpack.py` | browser pages: packs a video (as streaming pieces) or photos into one `.html`, reads a page back |
| `viewer.html` | the page itself: the 360 viewer (WebGL), album and video controls; no outside libraries |
| `presets.py` | preset fields, built-in presets, load / save / validate |
| `jobs.py` | crop jobs: reads the markdown job, checks every row, runs them (an Insta360 clip stitched once) |
| `tips.py` | hover help: the explanation of every menu item and setting, and the pop-up (also beside native menus) |
| `helpdocs.py`, `docs\` | the help files (QUICK-HELP.md for people, REFERENCE.md for AI assistants) and the skill export; WINDOWS-AND-MAC.md (the differences) and MAC-PORT.md (the porting guide) |
| `insta360.py` | Insta360 clips: finds the Media SDK, stitches a clip to 8K with progress, checks graphics memory |
| `contextmenu.py` | the File Explorer right-click menu (HKCU) |
| `osutil.py` | what differs between Windows and macOS (1.5): opening and showing files, Trash, cloud files, screens, VLC |
| `Start 360 Shrink and Share.command` | macOS: double-click to start (makes the `.venv` the first time) |
| `tools/make_mac_app.py`, `tools/vt_calibrate.py` | macOS: a `.app` for this folder; the Apple GPU's quality calibration |
| `tools/make_mac_insta360.py`, `tools/insta360_mac/` | macOS: builds the Insta360 stitcher from the iOS SDK |
| `tools/sdk_privacy_scan.py` | looks for your name, e-mail and camera serial number in a downloaded SDK (or any folder or zip) |
| `shrink360.py` | command line |
| `selftest.py` | builds synthetic clips (8K, 10-bit, untagged, fisheye, 16:9, stereo) and checks everything, including the pages in headless Edge and Chrome |
| `tools\browsertest.py`, `tools\cdp.py` | open pages from disk in headless Edge / Chrome and check picture, mouse, keys, playback |
| `make_icon.py` | draws `icon.ico` |
| `packaging\` | the per-user installer (`setup.py`, `Install.cmd`) and its read-me files |

## Mac version

New in 1.5: the same app runs on a Mac (Apple silicon; tested on macOS 27 with an M1 Pro), from this repository.

1. Install Python 3.14 from [python.org](https://www.python.org/downloads/macos/) (its installer includes Tk).
2. Download or `git clone` this repository, open the folder in Finder and double-click
   **Start 360 Shrink and Share.command**. The first time it makes its own Python environment in the folder
   (`.venv`, with PyAV, numpy and Pillow); after that it just opens the window. macOS may ask once whether to open
   a file from the internet: right-click > **Open**.
3. Optional: `.venv/bin/python3 tools/make_mac_app.py` puts **360 Shrink and Share.app** in `~/Applications`
   (it starts this folder's copy, so a `git pull` updates it), for Spotlight and the Dock. To keep it in the Dock,
   drag the `.app` from `~/Applications` onto the Dock (the running window's **Keep in Dock** would pin Python
   itself, which the window runs in).

What is different on a Mac:

| | Windows | Mac |
|---|---|---|
| GPU | Intel Quick Sync, NVIDIA NVENC | the Apple GPU (VideoToolbox): HEVC up to 8K, H.264 up to 4096 px, HEVC decoding |
| Right-click menu | in File Explorer | none yet: **File > Add videos...** (Cmd+O) |
| Originals sent away | Recycle Bin | Trash (through Finder, so Put Back works; macOS asks once to let the app use Finder) |
| Cloud files not downloaded | OneDrive online-only | iCloud Drive / OneDrive files not on the Mac |
| Insta360 `.insv` clips | stitched by Insta360's Media SDK | stitched by `ins-stitch`, built once from Insta360's iOS SDK (see "Insta360 clips straight from the camera"); deflicker, defringe and colour grading are not available. Without it: export the 360 MP4 from Insta360 Studio for Mac |
| Hover help | menus and settings | settings only (Mac menus don't let it show) |
| Data folder | `%LOCALAPPDATA%\360 Shrink and Share` | `~/Library/Application Support/360 Shrink and Share` |

The Apple GPU has no crf or quantizer, only a constant quality (1-100). Each preset's crf and the 12 fps video's qp
are turned into the quality that matched the CPU encoder's picture quality (PSNR) on real 360 pictures
(`tools/vt_calibrate.py`, which can be run again on other footage). At the same quality its HEVC files are about
4-10 % bigger than the CPU's (as NVIDIA's are on Windows), and many times faster to make.

**`docs/WINDOWS-AND-MAC.md`** lists every difference between the two versions, with the speed and picture-quality
notes from stitching Insta360 clips with each SDK, and why the Windows "X6 clip to 12fps" preset isn't needed.
`docs/MAC-PORT.md` is the porting guide; what is left to do is listed at its end.

## Licence

The program is released under the MIT licence (see `LICENSE`). The release zip also contains Python
(PSF licence), numpy (BSD), Pillow (MIT-CMU) and PyAV with FFmpeg (BSD / LGPL / GPL, built with x264 and
x265); their licence files are in the package's `python` folder.
