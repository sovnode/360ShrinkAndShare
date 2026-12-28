# Windows and Mac versions: what differs

360 Shrink and Share 1.5 and later run on Windows and on Apple silicon Macs from the same code. Nearly everything works the
same way: the window, the saved choices (presets), the command line, crop jobs, browser pages and the AI-assistant skill. This page
lists what differs, and what was noticed about picture quality while the Mac version was built (December 2026).
The Mac measurements come from an M1 Pro running macOS 27.

## At a glance

| | Windows | Mac |
|---|---|---|
| How it starts | installer from the zip package, Start menu shortcut | `Start 360 Shrink and Share.command`, or the `.app` that `tools/make_mac_app.py` puts in `~/Applications`. There is no Mac package yet |
| GPU encoding | Intel Quick Sync, NVIDIA NVENC | the Apple GPU (VideoToolbox): HEVC up to 8K, H.264 up to 4096 px wide |
| GPU decoding of HEVC | NVIDIA (NVDEC), else any GPU through D3D11 | VideoToolbox |
| AV1, and H.264 wider than 4096 px | CPU | CPU |
| The window (1.7) | a page shown by Edge WebView2 | the same page shown by WebKit |
| Adding files | **A camera card or folder...** and **Files...** are two choices, as Windows has no dialog for both | one dialog for everything |
| Right-click menu | File Explorer, one entry per saved choice | none yet (Finder Quick Actions are still to do): use **Add files** (Cmd+O), or drop files on the window |
| Originals sent away | Recycle Bin | Trash, through Finder, so **Put Back** works |
| Cloud files that aren't downloaded | OneDrive online-only files are listed but never opened | the same for iCloud Drive and OneDrive files that aren't on the Mac |
| Data folder (presets, settings, log) | `%LOCALAPPDATA%\360 Shrink and Share` | `~/Library/Application Support/360 Shrink and Share` |
| Insta360 `.insv` clips | Insta360's Media SDK for Windows | a stitcher built once from Insta360's iOS SDK (below) |
| Insta360 `.insp` photos (1.6) | not yet (see [WINDOWS-1.6.md](WINDOWS-1.6.md)): export them from Insta360 Studio, then use the JPEGs | stitched by the same stitcher (`tools/make_mac_insta360.py --rebuild` once after an update of the app) |
| Menu bar | none: everything is in the window's **...** menu | the Mac menu bar, with **Settings...**, **About** and **Quit** |

### Quality settings on the Apple GPU

The Apple GPU's encoder has no crf or quantizer (qp), only a constant quality from 1 to 100. On a Mac, each
preset's crf, and the 12 fps video's `video_qp`, are turned into the quality that gave the same picture quality
(PSNR) as the CPU encoder. `tools/vt_calibrate.py` measured this. Its HEVC files come out about 4-10 % bigger
than the CPU's at the same quality, as NVIDIA's do on Windows, and are many times faster to make.

The calibration used three real 360 photos, because there was no 360 video on the Mac at the time. Re-run it on
real footage when there is some.

## Presets

Both versions ship the same six built-in presets. `presets.json` can be copied between computers. A preset set
to the NVIDIA GPU becomes the Apple GPU on a Mac, and an Apple GPU preset becomes `auto` on Windows.

**The "X6 clip to 12fps (Insta360 SDK)" preset was deleted from the Windows PC on 2026-12-16**, as recommended
below, so both computers now have the same presets. It was never part of the app. It was made by
hand on that PC and is stored only in its `presets.json`, so the Mac doesn't have it.

- **Which file you add doesn't matter.** You can add an Insta360 `.insv` clip or an MP4 exported from Insta360
  Studio. The app stitches an `.insv` to an 8K MP4 first, then runs whichever preset you pick on that MP4.
- **The only difference is stronger compression.** That preset is the built-in **Reduce frame rate to 12fps**
  with `video_qp` 35 instead of 32. A higher qp means a smaller, slightly softer file.
- **Why it was made:** the Windows SDK's stitches were grainier than Studio exports, and grain makes video files
  big. On Windows, the 12 fps video at qp 35 came out about half the size of the stitch. At qp 26 it came out
  bigger than the stitch.
- **On the Mac, measured 2026-12-15** on the same 16 s X6 clip, from the Mac's 8K stitch (123 MB):

  | `video_qp` | 12 fps video | Share of the stitch | Picture quality (PSNR against the stitch) |
  |---|---|---|---|
  | 32 (built-in preset) | 70.6 MB | 57 % | 36.2 dB |
  | 35 (the Windows "X6" preset) | 53.5 MB | 43 % | 35.5 dB |

  qp 35 saves about a quarter of the size, for a small loss of picture quality.

**Recommendation:** the separate preset isn't needed. Use the built-in 12 fps preset for clips and Studio
exports alike. Anyone who wants the smaller files can set `video_qp` to 35 in their own copy of that preset, or
keep a second preset like the Windows one. Deleting the X6 preset on Windows (**Saved choices**) makes the two
computers match, and changes nothing else.

## Insta360 clips: the two SDKs

Insta360 publishes its desktop Media SDK for Windows and Ubuntu only. On a Mac, `tools/make_mac_insta360.py`
builds a small stitcher, `ins-stitch`, from the media part of Insta360's iOS SDK. Neither SDK is part of this
repository. Each comes from Insta360 under its developer agreement and stays on the user's computer.

| | Windows | Mac |
|---|---|---|
| SDK | Media SDK 3.2.0 (`MediaSDKTest.exe`) | iOS SDK 1.11.3 (`INSCoreMedia` 2.878.4), run through Mac Catalyst |
| Runs on | the NVIDIA GPU when there is one; it needs about 3 GB of free graphics memory, and is about 4 times slower with less | the Apple GPU and Core ML; no graphics-memory limit (the memory is shared) |
| Stitch file | 8K H.265, 8-bit (10-bit if `ten_bit` is on) | 8K H.265, always 10-bit |
| Stitching methods | template, optical flow, dynamic, AI | optical flow, dynamic, AI; template is done as dynamic |
| Stabilisation, direction lock, lens guard or case, stitch fusion, denoise, Color Plus, bitrate | yes | yes |
| Deflicker, defringe, colour grading | yes | not in the iOS SDK's exporter. Left out, and the app says so in the settings window, before a long job and in `shrink360.py sdk` |
| Bitrate when `bitrate_mbps` is 0 | the SDK's own, about 60 Mbps at 8K | 60 Mbps, to match |
| 360 tag in the kept stitch (`--keep-stitch`) | added by the app if the SDK left it out | the SDK writes none; the app adds it, so VLC plays the kept stitch as 360 |

### Speed

| | Windows laptop, 4 GB NVIDIA GPU | Mac, M1 Pro |
|---|---|---|
| Test clip | X6, 28 s, 24 fps, indoors | X6, 16.3 s, 29.97 fps, sunny courtyard |
| AI stitch to 8K | 105 s (3.75 times the clip length) | 34 s (2.1 times) |
| Optical-flow stitch to 8K | 97 s (3.5 times) | about the same as AI |
| 12 fps step | about 1.6 times the clip length | about 1.15 times (18.7 s) |
| Whole job, `.insv` to 12 fps video | about 5.4 times the clip length | 50 s (3.1 times) |

The computers and clips differ, so these are not exact comparisons. The Mac clip also has 25 % more frames per
second, so per frame the Mac was even further ahead.

On the Mac, 8-bit stitching is far slower. The iOS SDK writes 8-bit stitches as H.264 rather than H.265, which
took 101-111 s instead of 34 s at 8K, and H.264 at 8K can't be decoded on the GPU in the next step. So
`ins-stitch` always writes 10-bit H.265. The 12 fps video is 8-bit on both computers, whatever the stitch was.

### Picture quality: what was noticed

No single clip has been stitched on both computers yet. Everything below compares two different X6 clips, so
treat it as observations, not a side-by-side test.

- **Seams on Windows** (2026-12-14, indoors, with straight edges crossing the seams): template and
  dynamic stitching ghosted the seams; a sign and a rail each showed up twice. Optical flow and AI were clean,
  and equally good.
- **Seams on the Mac** (2026-12-15, courtyard with people 1-3 m from the camera):
  - At first the iOS SDK's simple exporter ignored its own "stitching method" setting: optical flow, dynamic
    and AI gave identical pictures. `ins-stitch` now sets the method on the exporter's internal render model,
    and after that the three methods produce different pictures.
  - The differences are small: about 3 levels out of 255 on average, mostly at the top and bottom of the frame
    and near the seams.
  - In close-ups of the seams, no ghosting showed with any method. This scene had no straight lines crossing a
    seam, though, so it tests seams less hard than the Windows indoor clip did.
- **AI stitching:**
  - The two SDKs use different AI implementations. On the Mac it is the Core ML model that ships with the iOS SDK
    (`model_export_v22`).
  - The Mac's SDK loads the model, but also logs "unknown version of aiflow" while setting it up. Whether the AI
    seams are fully applied on the Mac is not confirmed.
  - AI stays the default on both. If seams look wrong on a Mac clip, try optical flow
    (`stitch_type=optflow`).
- **Grain:**
  - Windows stitches were grainier than Studio exports, which is why the qp 35 preset was made.
  - The Mac stitch (10-bit, 60 Mbps) compressed to 57 % of its size at qp 32. On Windows, qp 26 gave a file
    bigger than the stitch, and qp 35 about half.
  - The cameras and scenes differ, so this doesn't show whether the Mac stitch is less grainy; only stitching the
    same clip on both can.
- **Colour and exposure:** the Mac frames looked natural, with level horizons, and the stitch-fusion setting is
  available on both. Colour grading is Windows-only. On Windows, deflicker and defringe changed nothing visible on
  the test clip, so leaving them out on the Mac costs little with the default settings.
- **Stabilisation:** both use FlowState, with the horizon level and the view following the camera's heading.
  Direction lock is available on both. The two haven't been compared side by side.

### Your details and the SDKs

Insta360 asks for your name, e-mail address and camera serial number before you can download either SDK.
`tools/sdk_privacy_scan.py` checks whether any of it ended up in the files you got. It looks inside the zip,
nested zips and the installed copy, and reads your camera's serial number from one of its clips:

```
python tools/sdk_privacy_scan.py SDK.zip "<data folder>/insta360-sdk" --clip CLIP.insv --term "you@example.com"
```

Add a `--term` for anything else you typed in, such as your name or phone number. Your computer's user name,
full name and computer name are searched automatically. Each term is searched for in any letter case, as text
(UTF-8 and UTF-16), and as hex and base64.

**iOS SDK 1.11.3 (Mac), checked 2026-12-15:**
- **No trace of the download form:** the name, user name, computer name, e-mail and camera serial number were in
  none of its 5,431 files (3 GB unpacked, including the sample app). The same was true of the copy installed for
  the app. The e-mail addresses and home-folder paths that do appear belong to open-source licences and to
  Insta360's and ByteDance's own build computers.
- **One file for everyone:** the download is a plain file on Insta360's download server, under a shared
  ("common") folder, with no personal token in the link.
- **Packed months earlier:** every file in the zip is dated 19-20 September 2026, long before the download.
- **Byte-for-byte the September build:** the zip includes a sample app that Insta360 signed on 2026-09-19.
  Its six libraries, `INSCoreMedia` included, match the SDK's own copies byte for byte. The only exception is
  one size field that code signing itself changes. Its AI model is identical. So the SDK's libraries were exactly
  as they are now before anyone downloaded them.

**Media SDK (Windows):** not checked yet; it is on the Windows PC. Run the same command there on the downloaded
zip and on `%LOCALAPPDATA%\360 Shrink and Share\insta360-sdk`. In PowerShell,
`Get-AuthenticodeSignature <file>.dll` shows whether a library is signed, and when.

**The app's results** (12 fps video, kept 8K stitch and browser page, made on the Mac from an X6 clip):
- **No serial number and no GPS position.** The camera writes both into the `.insv`, but none of them is copied
  into the results.
- **What the results do carry:** the clip's file name as the title, a description of the preset, and the 360
  tags.
- **Sharing the original:** an original `.insv` or Studio export does carry the serial number and the place it
  was recorded.

### Still to test

- Stitch one `.insv` on both computers with the same settings, and compare the seams, grain and colour, and the
  12 fps file sizes at qp 32 and 35.
- An X4 or X5 clip, and a two-file (`_00_` / `_10_`) clip, on the Mac.
- Run `tools/sdk_privacy_scan.py` on the Windows Media SDK (see "Your details and the SDKs").
