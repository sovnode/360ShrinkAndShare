# 1.6 on Windows: what is left to match the Mac

> **The window was rewritten in 1.7.** `gui.py`, `tips.py` and their dialogs are gone: do
> [WINDOWS-1.7.md](WINDOWS-1.7.md) first. Items 1 (stitching `.insp`), 3 (map tiles), 4 (movie encoders) and 9 here still
> hold; 5 (the dialog) doesn't any more.

Version 1.6 was built and tested on the Mac (December 2026). Most of it is shared code and should work on
Windows unchanged, but none of it has been run on Windows yet. This note lists what to check and what to build
there, in the order it is worth doing.

## What 1.6 added

- **360 photos to an album or movie** (`stills.py`, **File > 360 photos (stills, interval) to an album or
  movie...** in `gui.py` (`StillsDialog`), `shrink360.py photos`): a set of photos (Insta360 `.insp`, or 360
  JPEGs from any camera) in shooting order becomes a browser album and / or an 8K HEVC slideshow movie with a
  chapter per photo. `.insp` photos are stitched first; the stitched JPEGs can be kept.
- **GPS** (`geo.py`): reads EXIF GPS from photos, and the GPS track from an Insta360 clip's trailer (record
  0x700; in X4 and later files through the trailer's directory table, where it is id 7). Frames taken from a
  clip get the place and time of their moment (`engine._exif`), with the camera's time zone worked out from the
  file name (camera local time) against the clip's `creation_time` (UTC).
- **Map in browser albums** (`viewer.html`): Street (OpenStreetMap), Terrain (OpenTopoMap), Lidar (USGS 3DEP
  shaded relief, `exportImage`, one picture for the whole view, US only) and Satellite (Esri). Dots for the photos,
  the current one orange, click a dot to open that photo, G shows / hides. Plain `<img>` tiles and SVG, no library.
- **A `.gpx` beside every album that has GPS** (`htmlpack.write_gpx`), for onX, Gaia GPS and Google Earth.
- **Stitch progress fix** (`insta360.py`, `_SDK_CHATTER`): the iOS SDK's AI stitch prints `plane render out:`
  with no newline, which hid ins-stitch's `progress` lines and froze the progress bar at 3 %. Windows reads
  `process = N%` with `search()`, so it was not affected, but check that the change does no harm there.

## To build on Windows

1. **Stitch `.insp` photos with the Windows Media SDK.** `insta360.stitch_photo()` and `photo_supported()` are
   Mac only (`IS_MAC and available()`). Insta360's `MediaSDKTest.exe` takes photos too
   (`-inputs X.insp -output X.jpg -output_size WxH` plus the stitch options from `sdk_args()`; check the SDK's
   own README for the exact image options, and whether it needs `-image_processing_accelerator` or similar).
   Then, as on the Mac: write to `<out> stitching.jpg`, rename only when it worked, and copy the date, camera and
   GPS with `geo.exif_with_place` + `geo.copy_gps` + `geo.put_jpeg_meta` (the SDK's JPEG loses the EXIF), with
   `geo.GPANO_XMP`. Size: the photo's own (an X6 `.insp` is 15520 x 7760, 72 MP); watch memory and the GPU.
   On the Mac one photo takes about 1.5 s. Then make `photo_supported()` true on Windows and update the `.insp`
   reason in `engine.probe` (already uses `photo_supported()`).
2. **Run `selftest.py`** (117 checks on the Mac, all passing). Nothing in it covers 1.6 yet; add:
   - `geo`: a small synthetic `.insv`-like file with an Insta360 trailer (directory table and the older
     back-to-front form) holding a few GPS entries; `clip_track`, `track_at`, `camera_offset`.
   - `stills.make` on synthetic 2:1 JPEGs with GPS: album (map meta, items with `gps`, `.gpx` written, never
     overwritten), movie (frames, one chapter per photo, 360 tags), both, cancel part-way.
   - `tools/browsertest.py`: open an album with GPS from disk, check the map panel opens, the dots are drawn
     (SVG circles), a dot click changes `V360.index`, G toggles. The tiles need internet: don't fail the test on
     missing tiles.
3. **Map tiles from a page opened from disk in Edge and Chrome on Windows.** On the Mac the map was checked over
   `http://127.0.0.1`, not from `file://`. A `file://` page sends no Referer; OpenStreetMap's tile policy asks for
   one from web pages. If OSM tiles come back blocked from `file://`, switch Street to a source without that
   rule and say so in the credits. Check all four layers. **They did come back blocked** (1.7): Street is Esri's map now, with
   the USGS one behind it. Still to do here: look at all four layers once from disk in Edge and Chrome on Windows.
4. **The 8K stills movie on the Windows encoders.** `stills._write_movie` uses `engine.encoder_plan`, so NVENC,
   then Quick Sync, then x265. Check 7680 x 3840 HEVC on both GPUs and the CPU fallback.
5. **The dialog on Windows.** Layout and wrapping with Segoe UI at 100 % and 150 % scaling; hover help is on
   (`tips.MENU` has the new menu entry); the default output folder for photos on a camera or card is Downloads
   (`osutil.removable`, drive type 2).
6. **Explorer right-click menu** (optional): an entry for a folder (or a set of `.insp` / `.jpg` files) that opens
   the photos dialog with them, like the per-preset video entries in `contextmenu.py`.
7. **Package**: `package.ps1` already copies `geo.py` and `stills.py`. Build the zip, run
   `tools/privacy_check.py --zip`, and install it on a clean PC.
8. **Docs** once done: the `.insp` row in `docs/WINDOWS-AND-MAC.md`, and the "Mac only so far" notes in
   `README.md` (360 photos section) and `docs/REFERENCE.md` (`photos` command).
9. **Fixes made on the Mac after 1.6** (December 2026; the list is at the end of the status in `docs/MAC-PORT.md`).
   Three are in shared code, and have not been run on Windows:
   - `viewer.html` now offers the video to the browser as `srcObject` first. Edge and Chrome refuse that and get the
     address, as before. Checked in Chrome on the Mac; `selftest.py` checks it in Edge and Chrome.
   - After every stitch, `insta360.looks_stitched()` compares the start of the result with the clip. `selftest.py`
     checks it with a stand-in for the SDK. Put one real clip through as well: it must still come out as done, and
     the check should take about a second.
   - In the window, a clip with crop parts that can't be stitched is listed as failed and the list goes on (`gui.py`,
     `_work()`). `selftest.py` checks that too.

## Good to know

- `engine.py`, `presets.py` and `selftest.py` are CRLF in git. Keep them CRLF (a Python text-mode rewrite on the
  Mac turned `engine.py` into LF once in 1.6 development).
- Insta360 cameras record GPS only while the phone app (or GPS remote) is connected. Photos and clips without it
  still make albums, just without a map. Photo `.gpx` files carry no times: the camera writes local time with no
  time zone, and GPX times must be UTC.
- The USGS lidar layer is slow (about 5 s a request); that is why it asks for one picture per view, 350 ms after
  the map stops moving.
- onX Backcountry was asked for as a map layer: it has no tile service for other programs and its maps need the
  subscriber's login, so it can't be one. The `.gpx` is how album places get into onX.
