# 360 Shrink and Share 1.7 - full reference

This file describes every command, setting, file format, output and check of the app in detail. It is written
mainly for AI assistants (Claude, Antigravity, Codex and others) that drive the app from the command line for a
person; people will find the short version in `QUICK-HELP.md`. Everything here is true of version 1.7.

Contents: 1 What the app does - 2 Running it - 3 Input files - 4 Outputs and names - 5 Presets and every preset
setting - 6 Commands - 7 Crop jobs - 8 Insta360 clips and stitch settings - 9 Browser pages - 10 Batch work -
11 Checks and safety - 12 The GPU - 13 Data folder, log, environment variables - 14 JSON results -
15 Recipes - 16 Troubleshooting.

---------------------------------------------------------------------------------------------------------------

## 1 What the app does

It turns big equirectangular 360-degree videos (survey walk-throughs) into much smaller files that keep what the
video is used for: looking all around each spot. Output kinds:

| Kind (`output`) | What it is | Typical size |
|---|---|---|
| `chapters` ("12 fps video") | the whole video, kept playable at 12 frames a second with its sound; the sharpest frame of every interval (2 s) is a keyframe with a chapter on it | 1/4 to 1/8 of an 8K export |
| `video` ("360 slideshow") | one sharp panorama per interval (5 s), each shown for a fixed time (1.5 s) or on the original's clock; every panorama a keyframe and a chapter named by its time in the original | 1/50 to 1/600 |
| `photos` | a folder of 360 JPEG panoramas, one per interval, tagged as 360 photos (GPano XMP) | depends on the count |
| any of them with `html=true` | one `.html` file that opens in Edge, Chrome or Safari with its own 360 viewer (no VLC, nothing to install, no internet) | the .mp4 / photos + 1/3 |

All outputs stay 360 (equirectangular, tagged with Google Spherical V1 + V2 metadata so VLC and others open them in
a look-around view). The app never reframes a 360 video into a flat view.

Accepted sources: equirectangular 360 videos up to 8K (7680 x 3840), 8- or 10-bit, H.264 or HEVC, mono or stereo
(top-bottom stays top-bottom), any frame rate; and Insta360 camera clips (`.insv`) when Insta360's Media SDK is on
the PC (section 8).

Timelapses and TimeShifts (1.7): an Insta360 clip made of single pictures taken over a longer time is recognized from the
file itself (the kind of recording, and when each picture was taken, from the clip's trailer; `cliptime.py`). `probe
--json` then has `times` (null for any other video): `kind` (`timelapse`, `timeshift` or `starlapse`), `pictures`,
`real_seconds` (how long it was filmed), `speed` (how many times faster than life it plays), `seconds_apart` (shortest
and longest usual step between two pictures), `start` (unix time of the first picture) and `known_from` (`each` = the
clip has a time for every picture, `interval` or `gps` = worked out from those, null = not known). Two kinds of time
matter for them:

| Setting | Goes by |
|---|---|
| `interval` of slideshows, photos and browser pages | **real time**: 30 = a picture for every 30 s that passed while filming |
| `fps`, `interval` of `chapters` (at most 5 s), `hold`, crop times (`from`, `to`) | **playing time**, as a player shows it |
| the time and place written into photos, the map, the `.gpx` | when each picture was really taken |
| chapter names | the time of day if the clip's date is certain, else the time since the start ("5:00 after the start") |
| photo file names (`0120s 360.jpg`) | real seconds since the start |

An ordinary video's two times are the same, so nothing changed for those.

## 2 Running it

The command line is `shrink360.py` in the app folder, run with the app's Python:

| Install kind | Command |
|---|---|
| Installed from the release zip | `"%LOCALAPPDATA%\Programs\360 Shrink and Share\python\python.exe" "%LOCALAPPDATA%\Programs\360 Shrink and Share\app\shrink360.py" <command>` |
| Source checkout | `python shrink360.py <command>` (Python 3.14 64-bit with the packages in `requirements.txt`) |
| macOS (source checkout, 1.5) | `.venv/bin/python3 shrink360.py <command>` in the `360ShrinkAndShare` folder (the `.venv` is made by `Start 360 Shrink and Share.command`) |

`shrink360.py docs` prints where this file is; `shrink360.py skill` saves the assistant skill (SKILL.md, this file
and a crop job template) to the Downloads folder.

On macOS (1.5) the same commands and files work, with these differences: the data folder is
`~/Library/Application Support/360 Shrink and Share`; the GPU is the Apple GPU (`encoder` `apple`, VideoToolbox);
`recycle` moves originals to the Trash; `menu` (the right-click menu) is Windows-only; Insta360 `.insv` clips need
the Mac stitcher built from Insta360's iOS SDK (section 8), else export the 360 MP4 from Insta360 Studio for Mac;
paths in crop jobs are Mac paths (`~/Movies/walk.mp4`). All differences: `docs/WINDOWS-AND-MAC.md`.

The window (`app.pyw`, run with `pythonw.exe`; on a Mac with the venv's `python3`) does the same work with buttons and a queue. Everything the window
can do, the command line can do, except editing presets interactively (edit `presets.json`, or use `--set` for a
single run, section 5.3).

The window (1.7: a page in the `window` folder, shown by the system's own browser through pywebview; `desk.py` is what's
behind it) uses plain names: "Smaller 360 video" = `chapters`, "Slideshow video" = `video`, "360 photos" = `photos`, "Web
page" = `html`, "Full-quality 360 video" = the kept stitch, "Saved choices" = presets, "Joining the two lenses" = the stitch
settings, "a list of parts" = a crop job.

Exit codes: 0 = everything asked for was done; 1 = something failed or was skipped / a check found problems;
2 = the command could not start (bad arguments, unreadable job file).

Long runs print progress lines to stderr (`  40%  1:12 of 4:19 read, 14 chapters`); results go to stdout. With
`--json` only the JSON result is printed to stdout.

## 3 Input files

`probe FILE --json` says what a file is (`kind`):

| kind | Meaning | Converted? |
|---|---|---|
| `360` | an equirectangular 360 video (2:1, or tagged as spherical), or an `.insv` clip with the SDK present | yes |
| `camera-raw` | an Insta360 / other camera original that is not stitched (`.insv` without the SDK, `.360`, `.insp`, `.lrv`), or an unstitched dual-fisheye video | no: stitch it first (Insta360 Studio, or install the SDK). `.insp` photos go through `photos` or `batch` |
| `not-360` | an ordinary flat video (e.g. 16:9) | no |
| `online-only` | a OneDrive file that is not on the PC; opening it would download it | only with `--allow-download` |
| `unreadable` | not a video, damaged, or locked | no |

Insta360 file pairs: ONE R / RS and X2 / X3 at 5.7K and above save each lens to its own file, `..._00_NNN.insv`
(front) and `..._10_NNN.insv` (back). The app treats the pair as one video: give it either file, or both, and it
makes one output from the `_00_` file stitched with its `_10_` partner. X4, X5 and X6 write both lenses into one
`.insv` file; give that file. The small `LRV_...lrv` files beside clips are low-resolution previews: ignore them.

## 4 Outputs and names

Outputs go beside the original unless `--out DIR` (or `out:` in a crop job) says otherwise. Names:

| Output | Name |
|---|---|
| 12 fps video | `<video> (360 chapters 2s 7680px 12fps).mp4` |
| slideshow | `<video> (360 slideshow 5s 5760px HEVC, 1.5s each).mp4` (`real time` timing: no ", 1.5s each") |
| photos | folder `<video> (360 frames 5s 3840px)\` holding `0012s 360.jpg` (seconds from the start of the video, or of the crop) |
| browser page | the same names ending in `.html`; a photo album is `<video> (360 album 5s 5760px).html` |
| crop job row | `<video> - <row name> (...)` with the same label |
| kept Insta360 stitch | `<clip> (8K stitch).mp4` |
| window and `batch` (1.7) | shorter names, see `batch` in section 6 |

`<video>` is the source file name without its extension. Nothing is ever overwritten: if the output name exists,
the file is skipped with status `skipped` and message `output already exists: ...`. Delete or rename the old output
first (ask the user) to make it again.

Each output is built in the work folder and moved into place only after it passed its check (section 11).
The output file's modified time is set to the original's, so outputs sort by when the video was taken.
Each 12 fps video and slideshow carries in its MP4 metadata: title = source name, comment = app version, preset
summary, encoder and source file name.

## 5 Presets

A preset is a named set of the settings below. The user's presets are in `<data folder>\presets.json`
(section 13). `presets --json` lists them with every setting. Preset names may be shortened to a unique prefix
(`--preset "reduce"`).

### 5.1 The presets as installed

| Preset | What it makes |
|---|---|
| Reduce frame rate to 12fps | `chapters`: the whole video at 12 fps with its sound (copied), every frame at `video_qp` 32 on the NVIDIA GPU, a chapter on the sharpest frame of every 2 s, `drop_blurry` 20. For Insta360 Studio exports and other 360 MP4s |
| Slideshow movie full quality | `video`: one panorama every 5 s at the video's own resolution, HEVC crf 32, each shown 1.5 s, no sound |
| Slideshow movie low quality | `video`: one every 5 s at 2880 px, HEVC crf 34, repeats skipped while the camera stands still |
| Slideshow high compatibility | `video`: one every 5 s, H.264 crf 27, for PCs that cannot play HEVC |
| Converter to 360 photos | `photos`: JPEG quality 80 at the video's own resolution, one every 5 s |
| 360 photo album for a browser | `photos` + `html`: one page, a photo every 5 s, 5760 px, JPEG quality 80 |

A user may have changed these or added others (for example "X6 clip to 12fps (Insta360 SDK)", a 12 fps preset at
qp 35 for Insta360 clips). Always read `presets --json` rather than trusting this table.

### 5.2 Every preset setting

| Key | Type / allowed | Default | Applies to | Meaning |
|---|---|---|---|---|
| `name` | text, 1-60 of letters, digits, space and `, . ( ) + & ' _ -` | "New preset" | all | the preset's name |
| `description` | text | "" | all | shown under the preset in the window |
| `output` | `video`, `photos`, `chapters` | `video` | all | slideshow, JPEG panoramas, or 12 fps video |
| `interval` | 0.5-3600 s (`chapters`: at most 5) | 5 | all | one panorama (or one chapter) per this many seconds |
| `width` | `original` or 640-16384 px | `original` | all | output width; height follows (2:1). Never larger than the source |
| `pick` | `sharpest`, `nearest` | `sharpest` | video, photos | the sharpest frame of each interval, or the frame nearest each interval mark |
| `search` | `auto`, `keyframes`, `every` | `auto` | video, photos | which frames are candidates: auto = the source's keyframes when there are at least about two in every interval, else frames every 0.5 s; keyframes = fast; every = every 0.5 s (thorough, slow) |
| `skip_unchanged` | true / false | false | video, photos | leave out a panorama that looks the same as the one before (camera standing still) |
| `timing` | `hold`, `real` | `hold` | video | hold = each panorama shown `hold` seconds; real = on the original's clock (the slideshow is as long as the video and can have sound) |
| `hold` | 0.2-600 s | 1.5 | video, timing hold | seconds each panorama is shown. 1.5 lets VLC's next-frame key (E) keep stepping |
| `codec` | `hevc`, `h264`, `av1` | `hevc` | video | HEVC smallest; H.264 plays anywhere (GPU up to 4096 px wide); AV1 (CPU only) |
| `crf` | 0-51 (AV1 0-63) | 32 | video | quality, lower = better and bigger. HEVC 24 (best) - 34 (smallest); H.264 18-30; AV1 16-32. On a GPU it is turned into the GPU quantizer that gives the same picture quality |
| `speed` | `fast`, `medium`, `slow` | `fast` | video (CPU), chapters | encoder effort; for 12 fps video medium = Quick Sync medium / NVIDIA p7 (Apple GPU: fast = its speed mode, else its quality mode) |
| `encoder` | `auto`, `nvidia`, `intel`, `apple`, `cpu` | `auto` | video, chapters | where to encode; auto = Intel, then NVIDIA, then CPU (on a Mac: the Apple GPU, then CPU). A GPU that fails falls back to the next, then the CPU. A preset's GPU that this kind of computer can't have becomes this one's (`nvidia` on a Mac = `apple`) |
| `keyframe_every` | 1-600 | 1 | video | a keyframe every N panoramas (1 = every one, instant stepping) |
| `audio` | `none`, `speech`, `standard`, `copy` | `none` | chapters; video with timing real | speech = mono AAC 48 kbps; standard = stereo AAC 96 kbps; copy = the original sound unchanged |
| `jpeg_quality` | 30-100 | 80 | photos | JPEG quality |
| `video_qp` | 10-51 | 32 | chapters | the quantizer of every frame of a 12 fps video, lower = better and bigger. One setting for all frames on purpose (softer in-between frames make the whole video look soft) |
| `fps` | 0-60 | 12 | chapters | frames a second; 0 = every frame of the source (1.7) |
| `lapse_all` | true / false | false | chapters | timelapses and TimeShifts only: keep every picture and play at `fps`, so it plays slower, instead of leaving pictures out (1.7) |
| `drop_blurry` | 0-50 % | 0 | chapters | leave out this share of the 12 fps frames, the blurriest of each interval (never the chapter frame, never the first frame, never two neighbouring frames). The frames are not in the file at all; a player keeps the previous frame on screen until the next frame's time, so the length and the sound do not change. 20 cuts about 20 % of the size |
| `map` | true / false | true | photos with `html` | show on a map where the photos were taken. false: no map, no `.gpx`, and no place in the photos on the page (1.7) |
| `html` | true / false | false | all | pack the result into one `.html` page with its own 360 viewer (section 9) |
| `menu` | true / false | true | all | show this preset in the File Explorer right-click menu (Windows only) |

How the sharp frame is chosen: each candidate is shrunk to a 640 px grey copy and scored by the variance of its
Laplacian over the middle 60 % of its height (the stretched top and bottom are left out); the highest score wins.
`drop_blurry` uses the same score.

12 fps video details: the 12 frames of each second are the source frames nearest each 1/12 s mark, so 24, 25, 30,
50 and 60 fps sources all give 12 fps. The sharpest frame of each interval is added if it is not one of them,
becomes an IDR keyframe and gets a chapter; a chapter "Start" is added at 0:00 when the first sharp frame is later.
In VLC, pause and press Shift+N / Shift+P to jump from sharp frame to sharp frame.

### 5.3 Changing settings for one run

`convert ... --set key=value --set key=value` (or a crop job row's `settings` cell) changes settings for that run
only; `presets.json` is not changed. Example: `--set video_qp=30 --set drop_blurry=0`. Invalid values are refused
before anything starts, with the allowed range in the message.

To change a preset for good, edit `<data folder>\presets.json` (a JSON object `{"presets": [ ... ]}`; keys as in
5.2; missing keys get their defaults; back it up first) or save a choice under a name in the window.

## 6 Commands

All commands accept `--json` unless noted. FILE may be `@list.txt`: a text file with one path per line (lines
starting with `#` are ignored).

### presets
`shrink360.py presets [--json]` - the presets, with a one-line summary each (JSON: every setting).

### probe
`shrink360.py probe FILE... [--preset NAME] [--allow-download] [--json]` - what each file is: kind, width, height,
fps, duration, codec, bit depth, stereo mode, keyframe spacing, size, whether it is online-only, the reason it
would be skipped, and (with `--preset`) the estimated output size. Reads only the file header
and a few frames; fast.

### scan
`shrink360.py scan FOLDER... [--min-mb 20] [--include-appdata] [--preset NAME] [--report out.csv] [--json]` - finds
every video of at least `--min-mb` MB under the folders, probes each and lists the 360 ones with their estimated
output size. Online-only OneDrive files are listed without being opened. `--report` writes a CSV. Use it to plan a
batch, then pass the list to `convert` (`@list.txt`).

### convert
`shrink360.py convert FILE... --preset NAME [--set key=value ...] [--html] [--out DIR] [--keep-stitch]
[--sdk key=value ...] [--allow-download] [--quiet] [--json]` - converts each file with the preset, one after
another. `--html` = `--set html=true`. `--out` puts every output in that folder (default: beside each source).
`--keep-stitch` and `--sdk` apply to Insta360 clips (section 8). `--quiet` drops the progress lines. One result per
file (section 14); a file that is not 360 is `skipped`, not an error for the others.

### batch
`shrink360.py batch PATH... [--make OUTPUT,...] [--preset NAME] [--out DIR | --next-to-originals]
[--set OUTPUT.NAME=VALUE ...] [--check] [--json]` (1.7) - what the window does: files, folders or a whole camera card,
videos and photos mixed, one after another. `--check` lists what would be made, with sizes and time, and makes nothing. Do
that first.

| Output | From | Name of the result | Settings (`--set small.fps=24`) |
|---|---|---|---|
| `small` | each video | `<video> 360 small.mp4` | `fps` (0 = all), `width` (0 = full), `audio`, `cut` (% of blurry frames left out), `qp`, `chapter`, `lapse_all` (0 / 1) |
| `slides` | each video | `<video> 360 slideshow.mp4` | `every`, `hold` (0 = until the next), `width`, `crf`, `codec`, `audio`, `skip` (0 / 1), `pick` |
| `photos` | each video | folder `<video> 360 photos` | `every`, `width`, `quality`, `skip`, `pick` |
| `page` | each video | `<video> 360 page.html` (+ `.gpx`) | `video` (1 = the video, 0 = views), `every`, `width`, `quality`, `skip`, `pick`, `audio`, `map` (0 / 1) |
| `full` | each camera clip | `<video> 360 full.mp4` | |
| `each` | each photo | `<photo> 360.jpg`; more than 5 go into a folder `<day> 360 photos` | `width`, `quality` |
| `album` | all photos | `<day>.html` (+ `.gpx`) | `title`, `map` (0 / 1), `guess` (0 / 1: estimated places for photos without GPS), `width`, `quality` |
| `movie` | all photos | `<day> slideshow.mp4` | `hold`, `width` |

Without `--make`: `small` from videos, `each,album` from photos. Results go to `~/Movies/360 Shrink and Share` (Windows: the
Videos folder) unless `--out` says otherwise, never onto a camera or card. If a name is taken, the next one gets " 2". A
result that was already made with exactly the same settings, and is still there, is used again, so a run that was
stopped can simply be started again. A `_00_` / `_10_` pair counts as one clip. A file that fails is listed with its
reason and the others go on; the command then ends with 1. Only one heavy job runs at a time on a computer: a second
window or command waits for its turn.

### job
`shrink360.py job JOB.md [--check] [--allow-download] [--json]` - a crop job (section 7). `--check` checks every row
and makes nothing. `shrink360.py job --template NEW.md` writes a job file to fill in.

### html
`shrink360.py html PATH... [--out DIR] [--width N|original] [--quality Q] [--json]` - packs something already on
disk into one browser page: a 360 `.mp4` (a 12 fps video, slideshow or any 360 video), or a folder of 360 photos
(`.jpg`, 2:1; photos wider than `--width`, default 8192, are reduced, at `--quality`, default 85).
A page this app made before (`.html`) gets today's viewer, as a new page beside it ("... 2.html"); the old one stays, and the
photos in it are copied as they are. If it has a map, photos without GPS get an estimated place on it (1.7).

### photos
`shrink360.py photos PATH... [--out DIR] [--title T] [--movie] [--no-album] [--hold S] [--keep-stitched] [--json]`
(1.6) - a set of 360 photos (files and / or folders, each folder's own files): Insta360 `.insp` (stitched by the
SDK) and 360 JPEGs (2:1). Sorted by EXIF date, then name. Makes `<title> (360 album).html` with a
map when photos have GPS, `<title> (360 album).gpx` beside it, and with `--movie` `<title> (360 slideshow Ns).mp4`
(8K HEVC, `--hold` seconds a photo, default 2, a chapter per photo). `--keep-stitched` keeps the stitched `.insp`
photos in `<title> (360 photos)/`. Default `--out`: Downloads for photos on a camera or card, else the photos'
folder. Title default: `360 photos <date of the first photo>`. Logged as event `photos`.

### sdk
`shrink360.py sdk [--set key=value ...] [--reset] [--json]` - whether Insta360's Media SDK was found and where, how
long a stitch takes per minute of clip, a warning when other programs hold the graphics memory, and the stitch
settings with their meaning. `--set` and `--reset` change the saved stitch settings for good (section 8).

### gpu
`shrink360.py gpu [--json]` - which GPU encoders and decoders work on this PC, tested at 3840 and 7680 px.

### log
`shrink360.py log [--last N] [--json]` - the last N conversions from the log (section 13).

### recycle
`shrink360.py recycle FILE... [--yes] [--json]` - without `--yes`: says which originals could go to the Recycle Bin.
With `--yes`: sends them, but only originals for which the log holds a checked conversion of exactly that file
(same size and modified time) whose output still exists. Never run `--yes` unless the user asked for it.

### menu
`shrink360.py menu install|remove|status` - the File Explorer right-click menu (per user, no admin rights).

### skill, docs
`shrink360.py skill [--to FOLDER]` saves the assistant skill to the Downloads folder (or FOLDER) as a folder and a
`.zip`. `shrink360.py docs` prints where QUICK-HELP.md and this file are.

## 7 Crop jobs

A crop job is a markdown file. Each row of its table makes one output from part of a 360 video (or the whole
video), with any preset. Use it to cut several sections out of a video, to make different kinds of output from
the same video, or to process several videos in one run. The video always stays 360: a crop is a time range,
never a part of the picture.

### 7.1 Format

```markdown
# Crop job: bridge walk
<!-- notes for people can go anywhere; HTML comments and any non-table text are ignored -->
source: %USERPROFILE%\Videos\360 Survey - Bridge.mp4
out: %USERPROFILE%\Videos\Crops
preset: Reduce frame rate to 12fps
settings: drop_blurry=0
stitch: stitch_type=optflow
keep_stitch: no

| name        | from    | to   | preset                       | settings    | source |
|-------------|---------|------|------------------------------|-------------|--------|
| Bridge deck | 1:10    | 1:45 |                              |             |        |
| Pump P-101  | 2:05    | 2:20 | Converter to 360 photos      | interval=2  |        |
| Whole walk  |         |      | Slideshow movie full quality |             |        |
| Other video | 0:00:30 | 95.5 |                              | video_qp=30 | %USERPROFILE%\Videos\walk2.mp4 |
```

Header lines (above the table, `key: value`, all optional; `- key: value` and `**key**: value` also work):

| Header | Meaning |
|---|---|
| `source:` | the video for every row that has no `source` cell. Relative paths are relative to the job file's folder |
| `out:` | the folder for every output (made if missing). Default: beside each source |
| `preset:` | the preset for every row that has no `preset` cell |
| `settings:` | preset changes for every row (`key=value`, separated by commas); a row's own `settings` come after and win |
| `stitch:` | Insta360 stitch settings for this job (`key=value`, section 8); default: the saved ones |
| `keep_stitch:` | yes = also save each Insta360 clip's 8K stitch in the out folder |

Table columns (the header row names them, in any order; only `name` is required; column names are lower case):

| Column | Meaning |
|---|---|
| `name` | becomes part of the output name: `<source name> - <name> (...)`. Characters Windows / OneDrive refuse (`" * : < > ? / \ |`) become `_` |
| `from` | start time. Empty, `-` or `start` = the start of the video |
| `to` | end time. Empty, `-` or `end` = the end of the video |
| `preset` | a preset name (or unique prefix); empty = the `preset:` header |
| `settings` | preset changes for this row only, `key=value, key=value` (section 5.2) |
| `source` | this row's video; empty = the `source:` header |

Times: seconds (`83`, `83.5`), m:ss (`1:23`, `1:23.5`) or h:mm:ss (`1:02:03`). Seconds must be under 60 in the
m:ss / h:mm:ss forms.

### 7.2 What the output of a crop is

- The crop's start becomes 0:00 of the output; its length is `to - from`. Chapter titles of a 12 fps video and
  photo file names (`0012s 360.jpg`) count from the crop's start.
- The cut is exact to the frame: reading starts at the keyframe before `from` and frames before it are dropped.
  The sound (12 fps video, and slideshows on the original's clock) is cut with the picture and stays in step.
- Slideshows and photos pick one panorama per interval inside the crop; a crop shorter than the interval gives
  one panorama.
- Rows run in order, one at a time. An Insta360 clip is stitched once for all of its rows.
- Each row is logged like a `convert` and its result has `job_row` (line, name, clip) and `span` [from, to].

### 7.3 Steps for an assistant

1. `probe` the source(s) to learn their length (`duration`) and kind.
2. Write the job file (UTF-8). Keep row names short and unique; describe what is in the part ("Pump P-101").
3. `job JOB.md --check` - every row gets `OK` with its output path and estimated size, or `FAIL` with the line
   number and the problem (time outside the video, unknown preset, bad setting, output already exists, source
   missing). Fix and check again until every row is OK. `--check --json` gives `{"ok": bool, "rows": [...]}`.
4. `job JOB.md --json` - runs every row; `{"ok": bool, "results": [convert result, ...]}`. The run refuses to
   start if any row fails its check.
5. Report each output path to the user, and any row whose `status` is not `done` with its `message`.

## 8 Insta360 clips and stitch settings

With Insta360's Media SDK on the PC, `.insv` clips are accepted everywhere a video is (window, right-click menu,
`convert`, `scan`, crop jobs). Each clip is first stitched to an 8K 360 video (7680 x 3840, H.265, sound kept) by
the SDK's `MediaSDKTest.exe` in the work folder, then converted with the preset; the stitch is deleted afterwards
unless `--keep-stitch` (window: tick "Full-quality 360 video"; crop job: `keep_stitch: yes`).

- Where the SDK is looked for: the folder in `V360_INSTA360_SDK` (holding `MediaSDKTest.exe`), then
  `insta360_sdk` in `install.json`, then `<data folder>\insta360-sdk\MediaSDK\bin`. The SDK is Insta360's, under
  their developer agreement (apply at insta360.com); it is not part of the app. `sdk` says whether it was found.
- macOS (1.5): Insta360's desktop SDK has no Mac version. `tools/make_mac_insta360.py <iOS SDK zip or folder>`
  builds `ins-stitch` (Mac Catalyst, source `tools/insta360_mac/ins_stitch.m`) against the iOS SDK's
  `INSCoreMedia` and installs it, the library and the AI model in `<data folder>/insta360-sdk/mac` (or
  `V360_INSTA360_SDK`). It needs Apple silicon and Xcode's command line tools. Same settings, except: `deflicker`,
  `defringe` and the colour grading keys are not in the iOS SDK's exporter and are left out (the window and `sdk`
  say so); `template` is done as dynamic stitching; `bitrate_mbps` 0 means 60 Mbps; `ten_bit` makes no
  difference, as the stitch is always 10-bit H.265 (the iOS SDK writes 8-bit as H.264, 3 times slower at 8K).
  About 2 minutes per minute of 8K clip on an M1 Pro (AI stitch), on the Apple GPU. After an update of the app, run
  `tools/make_mac_insta360.py --rebuild` once (no SDK zip needed): `ins-stitch` may have changed too.
- Cameras: the SDK (3.2.0) stitches ONE X / X2 / X3 / X4 / X5 / X6 / X4 Air and ONE R / RS 360 clips. Tested with
  this app: X6. File pairs: section 3.
- A camera the SDK doesn't know yet: the SDK says it is done, but what it makes is plain magenta, or still the two round
  pictures. So every stitch is compared with what the lenses saw. If it is no 360 picture, the result is `failed` with
  "this camera isn't known yet ...", and nothing is kept (a photo is left out of the album and named in the notes).
- Speed on a laptop with a 4 GB NVIDIA laptop GPU: the AI stitch takes about 3.8 minutes per minute of 8K clip, the
  12 fps step about 1.6. The stitch needs about 3 GB of free graphics memory; with less (CAD programs open) it is
  about 4 times slower. `sdk` and `probe` estimate the time.
- A clip on the camera or a memory card: give `--out` (a folder on the PC); nothing is written to the camera.
- For a 12 fps video of a stitched clip, a preset at `video_qp` 35 gives about half the size of the stitch; qp 26
  makes a file bigger than the stitch (the stitch is grainier than a Studio export).

Stitch settings (saved in `<data folder>\insta360.json`; `sdk --set key=value` changes them for good,
`convert --sdk key=value` or a job's `stitch:` line for one run):

| Key | Allowed | Default | Meaning |
|---|---|---|---|
| `stitch_type` | `template`, `optflow`, `dynamicstitch`, `aistitch` | `aistitch` | template = fastest, fixed seams; optflow = optical-flow seams; dynamicstitch = flow worked out per frame, for moving scenes; aistitch = AI seams, highest quality |
| `accessory` | `auto`, `none`, `invisible dive case (air)`, `invisible dive case (water)`, `lens guard A (plastic)`, `lens guard S (glass)` | `auto` | lens guard or case on the camera; auto reads it from the clip |
| `stabilize` | on / off | on | FlowState stabilisation; off leaves the horizon tilting with the camera |
| `direction_lock` | on / off | off | keep the view pointing one way instead of following the camera's heading |
| `stitch_fusion` | on / off | off | blends the two lenses' exposure across the seam |
| `denoise` | on / off | off | removes sensor noise (2.5 x the stitch time; 12 fps file about 20 % smaller) |
| `colorplus` | on / off | off | AI colour enhancement (brighter, more saturated; 12 fps file about 60 % bigger) |
| `deflicker` | on / off | off | removes flicker from mains-powered lights |
| `defringe` | on / off | off | removes purple fringes on bright edges |
| `ten_bit` | on / off | off | 10-bit stitch (the 12 fps video is 8-bit either way) |
| `bitrate_mbps` | 0-1000 | 0 | bitrate of the stitch; 0 = the SDK's own (about 60 Mbps at 8K) |
| `exposure`, `highlights`, `shadows`, `contrast`, `brightness`, `blackpoint`, `saturation`, `vibrance`, `warmth`, `tint` | -100 to 100 | 0 | colour grading; 0 = unchanged |
| `definition` | 0-100 | 0 | detail enhancement |

Test of each setting (2026-12-14; 28 s 8K X6 clip indoors, one setting changed at a time from optflow; 12 fps
video at qp 35): template and dynamicstitch ghosted the seams (doubled signs and rails); aistitch was as clean as
optflow at +8 % time; stitch fusion, deflicker, defringe, 10-bit and a higher bitrate changed nothing visible;
denoise and Color Plus as above. Hence the default: AI stitch, everything else off.

## 9 Browser pages

`html=true` (a preset setting; `--html` or `--set html=true` for one run; or the `html` command) makes one `.html` file holding the pictures and a 360 viewer.
It opens by double-click in Edge, Chrome or Safari; nothing to install, no internet. Video pages: Space plays / pauses,
Left / Right step through the panoramas or sharp frames, drag to look around, wheel zooms, F full screen, M sound.
Albums: Left / Right for the previous / next photo, T thumbnails.

Map (1.6): an album whose photos carry GPS (EXIF GPS tags; frames from an Insta360 clip get the place from the
clip's GPS track at that moment) shows a map panel: Street (Esri World Topographic Map), Terrain (OpenTopoMap), Lidar (USGS
3DEP shaded relief, US only, one picture for the whole view, a few seconds) and Satellite (Esri World Imagery).
G shows / hides it; click a dot to open that photo; the layer and open / closed state are remembered per page.
The map pictures come from those services over the internet; without internet the album still works, with an
empty map that says so. When nothing comes from the Street map, the page takes the USGS map instead (United States). Street isn't
taken from `tile.openstreetmap.org`: its rules ask web pages for a Referer, a page opened from disk has none, and it answers
"Access blocked". Pages made before that change: `shrink360.py html PAGE.html` makes a new one beside it. A `.gpx` of the places is written beside the page (never overwritten); its times are UTC and only
written when certain (clips: yes; Insta360 photos: no, the camera writes local time without a time zone).

Estimated places (1.7; the window and `batch`, not `photos`): `batch.estimate_places` gives a photo without GPS a place on the
straight line between the real ones before and after it, by the camera's clock. Real ones are the photos with GPS on the list,
ticked or not, and the GPS tracks of its Insta360 videos. The two may be at most 30 minutes and 1 km apart (`GUESS_GAP`,
`GUESS_APART` in `geo.py`), or there's no estimate. In the page's data such a photo has `about`: how far apart the two are, in
meters, which is also about the most it's off by. Tried with 18 real photos whose GPS was hidden: half were less than 100 m off,
the worst was 232 m. Estimates are only for the map: not in the `.gpx`, and not written into any photo.

Limits: at most about 1.5 GB of video in one page (`V360_HTML_MAX_GB` changes it); a bigger video is kept as
the .mp4 and the result says so. Photos: about 500 MB in one page (1.7). With more of them, each gets smaller, down to 2048
px, because Safari takes up to a minute to open a page of that size. HEVC video pages need a PC whose graphics decode HEVC (most since 2017); use the
H.264 preset or a photo album for older PCs. The page is about 1/3 bigger than what it holds.

## 10 Batch work

- A camera card or folder, videos and photos mixed: `batch FOLDER --check`, then `batch FOLDER` (section 6).
- Several files: `convert A.mp4 B.mp4 C.insv --preset NAME --json`, or `convert @list.txt ...`.
- A whole folder tree: `scan FOLDER --preset NAME --report list.csv`, pick the files, then `convert @list.txt`.
- Several parts or several presets: a crop job (section 7) - rows can name different sources.
- In the window: add many files, folders or a card; everything ticked gets the same choice, and a file that's clicked can
  have its own choice and its own parts. **... > Open a list of parts** adds each source of a crop job with its parts
  filled in, so a job an assistant wrote can be checked and started by a person. The right-click menu on many selected
  files queues them all.
- Files are done one at a time (the GPU is the limit); a failure in one does not stop the others.

## 11 Checks and safety

- Every output is checked before it is moved into place: every frame decodes; the frame count and the length
  match what was written; the 360 tags, the keyframes and the chapters are there; the sound is there when asked
  for. A browser page is read back and compared with what was packed into it. A file that fails its check is not
  kept; the run is redone on the next encoder (GPU, then CPU) and fails only if the CPU run fails too.
- Nothing is overwritten. Originals are never changed or moved. `recycle --yes` is the only command that removes
  an original, and only to the Recycle Bin, only after a checked conversion of exactly that file.
- OneDrive online-only files are not opened (that would download them) unless `--allow-download`.
- Work files go to `<data folder>\work` and are cleaned up; leftovers older than 12 hours are removed at the next
  run.

## 12 The GPU

| Job | Done on |
|---|---|
| HEVC slideshow | Intel GPU (Quick Sync), else NVIDIA (NVENC), else CPU (x265); on a Mac the Apple GPU (VideoToolbox), else CPU |
| H.264 slideshow up to 4096 px | Intel, else NVIDIA, else CPU (x264); on a Mac the Apple GPU, else CPU |
| H.264 wider than 4096 px, AV1 | CPU |
| 12 fps video | the preset's `encoder` (auto = Intel, then NVIDIA; on a Mac the Apple GPU), else CPU (x265) |
| Reading HEVC | NVIDIA (NVDEC), else any GPU through D3D11, else CPU; on a Mac VideoToolbox, else CPU |
| Insta360 stitch | the SDK, on the NVIDIA GPU when there is one; on a Mac the Apple GPU (Insta360's iOS SDK) |

The Apple GPU has no quantizer, only a constant quality (1-100); the preset's crf or `video_qp` is turned into the
quality that gave the same picture quality (PSNR) as the CPU encoder in a calibration (`engine.VT_QUALITY`,
`tools/vt_calibrate.py`).

`V360_NO_GPU=1` turns the GPU off (everything on the CPU). `gpu` reports what works.

## 13 Data folder, log, environment variables

Data folder: `%LOCALAPPDATA%\360 Shrink and Share` (installed app; on a Mac `~/Library/Application Support/360 Shrink and Share`), or `data_dir` in `install.json` beside
`paths.py`, or `V360_DATA_DIR`. It holds:

| File | What |
|---|---|
| `presets.json` | the presets |
| `settings.json` | the window's settings (last preset, folders, ticks) |
| `insta360.json` | the stitch settings (when changed) |
| `log\conversions.jsonl` | one JSON line per conversion (the result in section 14) |
| `work\` | temporary files while converting |

Environment variables: `V360_DATA_DIR` (data folder), `V360_INSTA360_SDK` (SDK folder), `V360_NO_GPU=1`,
`V360_HTML_MAX_GB` (largest video in a browser page, default 1.5).

## 14 JSON results

`convert --json` prints a list, `job --json` an object with `results`; each result:

```json
{"event": "convert", "time": "2026-12-14T19:05:11", "source": "%USERPROFILE%\\Videos\\walk.mp4", "preset": "Reduce frame rate to 12fps",
 "settings": {"...": "every preset setting used"}, "status": "done", "message": "14 sharp-frame chapters (274 frames), ...",
 "output": "%USERPROFILE%\\Videos\\walk (360 chapters 2s 7680px 12fps).mp4", "output_size": 90382206, "source_size": 443388805,
 "frames": 274, "elapsed": 288.1, "verified": true, "encoder": "hevc_nvenc", "chapters": 15, "dropped_blurry": 70,
 "span": [70.0, 105.0], "job_row": {"line": 9, "name": "Bridge deck", "clip": "%USERPROFILE%\\Videos\\walk.mp4"},
 "source_info": {"width": 7680, "height": 3840, "fps": 24.0, "duration": 27.96, "vcodec": "hevc"},
 "check": {"ok": true, "problem": "", "frames": 274, "duration": 27.958, "audio": true}}
```

`status`: `done` (made and checked), `skipped` (not 360, camera original, output exists, online-only), `failed`
(`message` says why), `cancelled`. `span` and `job_row` appear only for crop jobs; `stitch` and `stitch_settings`
only for Insta360 clips; `chapters` and `dropped_blurry` only for 12 fps videos.

## 15 Recipes

| The user wants | Do |
|---|---|
| a small version of a 360 walk-through that still plays | `convert FILE --preset "Reduce frame rate to 12fps"` |
| the smallest possible version of 12 fps | add `--set video_qp=32 --set drop_blurry=30` (check the look first) |
| 360 photos every 2 s | `convert FILE --preset "Converter to 360 photos" --set interval=2` |
| photos of one stretch only | a crop job row with `from`/`to` and that preset |
| to send it to someone without VLC | `--html` on any preset, or the "360 photo album for a browser" preset |
| sections 1:10-1:45 and 3:00-3:20 as separate videos | a crop job with two rows |
| an Insta360 X4/X5/X6 clip to 12 fps | `convert CLIP.insv --preset "Reduce frame rate to 12fps" --set video_qp=35` (or the user's Insta360 preset) |
| every 360 video in a folder | `scan FOLDER --preset NAME --report list.csv`, then `convert @list.txt --preset NAME` |
| the full-frame-rate 8K stitch of a clip too | `--keep-stitch` |

## 16 Troubleshooting

| Message | Meaning / what to do |
|---|---|
| `output already exists` | the output is there from an earlier run; ask the user before removing it |
| `camera original` / `camera-raw` | an unstitched clip: install the Insta360 SDK, or export a 360 MP4 from Insta360 Studio |
| `online-only` | the OneDrive file is not on the PC: add `--allow-download` (downloads it) or ask the user |
| `the end ... is after the video's end` | a crop's `to` is past the end: `probe` for the length |
| `interval: at most 5 s for a chaptered video` | 12 fps presets hold each interval in memory |
| stitch very slow / out of memory | other programs hold the graphics memory; `sdk` names them; close them or run later |
| `the NVIDIA GPU run failed ... and was redone` | informational: the next encoder made it; the file is fine |
| HEVC page shows "can't play" | the viewing PC has no HEVC decoder: use H.264 or a photo album |
