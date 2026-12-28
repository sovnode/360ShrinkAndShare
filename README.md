# 360 Shrink and Share

360 Shrink and Share turns large 360-degree videos into small files that are easy to keep and easy to share,
while you can still look all around every spot that was filmed.

A walk-through filmed on a 360 camera is often several gigabytes for a few minutes of video. Most of that is
there to make playback smooth, not to show anything new. This program keeps the sharp pictures and drops the
rest, so a survey that filled gigabytes fits in a few tens of megabytes and still shows every room, machine and
label you walked past.

## Download

- **Windows:** download the latest `360-Shrink-and-Share-<version>.zip` from the
  **[download page](https://github.com/sovnode/360ShrinkAndShare/releases/latest)**. It includes everything it
  needs, Python and the video libraries included, and installs without admin rights.
- **Mac:** runs from this repository. See [Installing on a Mac](#installing-on-a-mac).
- **Insta360 SDK (optional):** needed only to open Insta360 camera clips (`.insv`) directly. Apply for it on
  **[Insta360's SDK page](https://www.insta360.com/sdk/apply)**. See [Insta360 camera clips](#insta360-camera-clips).

## What it's for

- **Saving disk space.** Old 360 survey videos can be turned into small files and the originals sent to the
  Recycle Bin, without losing the ability to go back and look at the site.
- **Sharing 360 material with anyone.** The result can be a single web page (`.html`) with its own 360 viewer
  inside. It opens in Edge, Chrome or Safari with a double-click, with nothing to install and no internet connection.
- **Pulling stills out of a walk-through.** Get a folder of 360 photos, one every few seconds, each picked as the
  sharpest frame of its stretch of video.
- **Making camera files usable without editing software.** With Insta360's SDK the program takes a whole camera card,
  videos and photos mixed, and makes what you picked from each file, one after another.

## What it makes

Tick what you want. You can have several results from one file, and different ones for single files.

| From each video | What you get |
|---|---|
| **Smaller 360 video** | The whole video, still playable with its sound, at 12 frames a second (or as many as you like). The sharpest frame of every 2 seconds is marked as a chapter, so you can pause and jump from sharp frame to sharp frame. |
| **Slideshow video** | One sharp panorama every few seconds, each shown for 1.5 seconds. Each panorama is a chapter named by its time in the original video. |
| **360 photos** | A folder of 360 JPEG photos, tagged so 360 viewers open them as panoramas. |
| **Web page** (`.html`) | One web page with its own 360 viewer: photos you step through with the arrow keys, or the video. With GPS there's also a map of the way (see [360 photos](#360-photos)). |
| **Full-quality 360 video** | The joined camera clip itself: every frame, as sharp as it gets. Big files. |

| From the photos | What you get |
|---|---|
| **A 360 photo from each** | A 360 JPEG of every camera photo, with its date and place. |
| **One web page with a map** | Every photo in full 360 on one page, with a map of where they were taken (if they have GPS). |
| **One slideshow video of all** | One after another, with a chapter for each. |

Results are typically 1/20 to 1/600 of the original's size. Every result is tagged as 360, so VLC and other 360
players open it in their look-around view.

**Saved choices** keeps settings under a name, for the next time and for the right-click menu on Windows. These are there
from the start:

| Saved choice | Makes |
|---|---|
| Reduce frame rate to 12fps | the 12 fps video, with the blurriest frames left out |
| Slideshow movie full quality | a slideshow at the video's own resolution, one panorama every 5 seconds |
| Slideshow movie low quality | a smaller slideshow (2880 px wide) that skips repeats while the camera stands still |
| Slideshow high compatibility | a slideshow in H.264, for computers that can't play HEVC |
| Converter to 360 photos | a folder of 360 photos, one every 5 seconds |
| 360 photo album for a browser | one web page with a 360 photo every 5 seconds |

**More settings...** has the finer ones: picture size, quality, sound, kind of video (AV1 plays only on modern computers)
and more.

## Timelapses and TimeShifts

The program sees from the file itself that a clip is a timelapse or a TimeShift, and takes the same choices as for any
other video:

- **"Every 30 seconds" means 30 seconds that really passed**, not playing time. That holds for slideshows, photos and web
  pages, also when a TimeShift ran faster and slower in between.
- **Each picture gets the time and the place where it was really taken**, so the map and the `.gpx` file are right.
- **Frames a second and parts go by playing time**, as you see it. The window shows the real time next to it.
- **In timelapses: Every picture, slower** keeps all of a timelapse's pictures and plays them more slowly, instead of
  leaving some out.

## How it works

1. **It reads the video and finds the sharp frames.** For each stretch of video (every 2 or 5 seconds, say) it
   scores the candidate frames for sharpness and keeps the best one. Frames blurred by walking or turning lose
   out to the steadiest frame nearby.
2. **It writes the result** on the graphics card where there is one (Intel Quick Sync or NVIDIA on Windows, the
   Apple GPU on a Mac), or on the processor where there isn't. Quality is matched between the two, so the
   choice changes the speed, not the picture.
3. **It checks the result before keeping it.** Every frame must decode, the length and frame count must be
   right, and the 360 tags and chapters must be in place. A browser page is read back and compared with what
   went into it. If a GPU run fails, the video is redone on the next GPU or the processor, and the result says so.
4. **It never touches the original.** Results are saved in the folder that the window shows above the list, or next to
   the originals, and nothing is ever overwritten. An original goes to the Recycle Bin (or the Trash on a Mac) only when you ask, and only
   after a checked conversion of that exact file is in the log.

Files that are only in the cloud (OneDrive online-only, iCloud) are listed without being downloaded, and
converting one asks first.

## Using it

1. **Add files:** a camera card, folders, videos or photos, as many as you like at once. You can also drop them on the
   window. A clip that the camera saved in two files (`_00_` and `_10_`) counts as one.
2. **Tick what you want** on the right. The window says how big it all gets and how long it takes. Click a file to choose
   something else for it, or to use only parts of it.
3. **Look at where it's saved**, above the list, and change it if you like. Nothing is ever saved on a camera or card.
4. **Make files.** They're done one after another. You see how many are done, about how long the rest takes, and what's
   being done with the current file. **Stop** works at any time: what's done stays, and you can carry on later. A file
   that can't be made doesn't stop the others, and is listed at the end with the reason.

- **Right-click in File Explorer (Windows):** right-click 360 videos and pick **360 Shrink and Share** and a saved
  choice (on Windows 11, under **Show more options**).
- **A list of parts** can also be written in a small text file (a crop job) and opened from the menu.
- **Command line:** `shrink360.py` does everything the window does, for scripts and AI assistants. Run
  `python shrink360.py --help`. `shrink360.py batch` takes a whole camera card.
- **Help:** **How it works** in the window's menu. [docs/QUICK-HELP.md](docs/QUICK-HELP.md) covers everyday use,
  [docs/REFERENCE.md](docs/REFERENCE.md) every command, setting and file format.
- **AI assistants:** **How it works > Teach an AI assistant...** saves a skill that lets Claude, Codex and other
  assistants run the program for you.

**Watching the results:** VLC (free, from [videolan.org](https://www.videolan.org/vlc/)) plays the `.mp4`
results in 360. Drag to look around, use the mouse wheel to zoom, and press **Shift+N** / **Shift+P** to jump to
the next or previous panorama or sharp frame. Browser pages work the same way in Edge, Chrome or Safari, with the arrow
keys to step through.

## Insta360 camera clips

With Insta360's SDK installed, the program takes Insta360 camera clips (`.insv`) and photos (`.insp`) straight
from the camera's card. Each clip's two halves are joined ("stitched") to an 8K 360 video first, and everything you ticked
is made from that, so Insta360 Studio is needed only for editing by hand. How they're joined (method, keeping it steady,
lens guard, colors and others) is under **Joining the two lenses**.

The SDK is Insta360's and is not included with this program. It is free, but Insta360 gives it only to people
who apply:

1. Apply on **[Insta360's SDK page](https://www.insta360.com/sdk/apply)**. Insta360 asks for your name, e-mail
   address, camera model, serial number and what the SDK is for.
2. Insta360 replies by e-mail, usually within three working days, with a download link that stays valid and
   always gives the latest SDK.
3. Download the **Media SDK** for Windows, or the **iOS SDK** for a Mac. The Camera SDK is not needed.
4. **Windows:** unzip it into the `insta360-sdk` folder of the program's data folder (see
   [Where things are kept](#where-things-are-kept)), so that `MediaSDK\bin\MediaSDKTest.exe` is inside it, and
   restart the program. **Mac:** see [Installing on a Mac](#installing-on-a-mac).

`python shrink360.py sdk` says whether the SDK was found. Without it, `.insv` clips are listed but not
converted. Export a 360 MP4 from Insta360 Studio instead.

More about the SDK: [Insta360's SDK FAQ](https://onlinemanual.insta360.com/developer/en-us/resource/sdk) and
[Insta360 on GitHub](https://github.com/Insta360Develop).

Supported cameras: Insta360 ONE X, X2, X3, X4, X4 Air, X5, X6, ONE R and ONE RS. If a camera is newer than your copy
of the SDK, the program says that it isn't known yet, and keeps nothing: export the clip from Insta360 Studio, or get
the latest SDK. Files can stay on the camera or its card while they're worked on. Nothing is ever written there.

## 360 photos

Photos taken one at a time, or a series from the camera's interval mode. Insta360 photos (`.insp`) are joined by the
Insta360 SDK (at the camera's full 72 MP, about 1.5 seconds each on a Mac and about 40 on a Windows laptop); 360 JPEGs from any camera are used as they
are. The photos go in the order they were taken. From all of them together it makes:

- **one web page** (`.html`): every photo in full 360, the arrow keys for the next and previous one, and
  a **map** of where they were taken when the photos have GPS. The map has four layers: **Street**
  (Esri, or the USGS map if that one doesn't answer), **Terrain** (OpenTopoMap, with contour lines, for remote areas), **Lidar** (USGS 3DEP
  high-resolution lidar shaded relief, United States only, a few seconds to load) and **Satellite** (Esri). Click
  a dot to open that photo; the current photo is orange. **G** shows or hides the map. The photos are inside the
  file; the map pictures load from the internet when the page is opened. With hundreds of photos each one gets a bit
  smaller, so that browsers can still open the page.
- **a `.gpx` file** of the same places beside the album, for onX Backcountry, Gaia GPS, Google Earth and other
  map apps (import it as waypoints). You can turn the map off; then the page doesn't hold the places, either, and
  there's no `.gpx`.
- **Photos without GPS** that were taken between two places with GPS (from other photos or from the videos on the list) go on the
  map at a place estimated from the time. They're marked as estimated, with how far off they could be, and they aren't in the
  `.gpx`. This can be turned off.
- **a slideshow video** (`.mp4`, tagged as 360), each photo shown for 4 seconds or as long as you set, with a chapter per
  photo named by the time it was taken.

Command line: `python shrink360.py photos FOLDER --movie` (see `--help`).

**GPS** is recorded by an Insta360 camera only while its phone app (or the GPS remote) is connected and allowed
to use the location. Video clips recorded that way carry a GPS track too: web pages made from them get the same map and
`.gpx`. Insta360 cameras record local time with no time
zone, so the `.gpx` of a set of photos has no times; for clips the camera's time zone is worked out from the
file name and the clip's own UTC start time.

## Computer requirements

**Windows**

| | |
|---|---|
| System | Windows 10 or 11, 64-bit, with Microsoft's Edge WebView2 (part of Windows 11, and of Windows 10 where Edge is up to date) |
| Memory | 8 GB or more. Converting 8K video uses up to about 3 GB. |
| Disk | about 150 MB for the program, plus room for the results |
| Graphics | optional but much faster: Intel graphics with Quick Sync, or an NVIDIA card. Without one, everything runs on the processor. |
| Insta360 clips | the Insta360 Media SDK, and a graphics card with about 3 GB of free graphics memory for the 8K stitch (less works, but several times slower) |
| Admin rights | not needed |

**Mac**

| | |
|---|---|
| System | a Mac with Apple silicon (M1 or later), tested on macOS 27 |
| Software | Python 3.14 from [python.org](https://www.python.org/downloads/macos/) |
| Memory | 8 GB or more; 16 GB for 8K video |
| Graphics | the Mac's own GPU is used for encoding |
| Insta360 clips | the Insta360 iOS SDK and Xcode's command line tools (`xcode-select --install`) |

**Viewing the results**

| | |
|---|---|
| `.mp4` results | VLC or another 360 player. HEVC files need a computer that plays HEVC, which most made since about 2017 do. The "high compatibility" choice makes H.264 files that play everywhere. |
| Browser pages | Edge, Chrome or Safari on any recent computer. A page holding HEVC video needs hardware HEVC decoding; photo-album pages work everywhere. |
| Input videos | equirectangular 360 video up to 8K (7680 x 3840), H.264 or HEVC, 8- or 10-bit |

## Installing on Windows

1. Download the zip from the **[download page](https://github.com/sovnode/360ShrinkAndShare/releases/latest)**.
2. Right-click the zip, choose **Properties**, tick **Unblock** if it is shown, and press OK.
3. Right-click the zip, choose **Extract All...**, open the folder and double-click **Install.cmd**.

The program installs for your user only. It adds Start-menu and Desktop shortcuts, the File Explorer right-click
menu and an entry in **Settings > Apps**, which uninstalls it.

## Installing on a Mac

1. Install Python 3.14 from [python.org](https://www.python.org/downloads/macos/).
2. Download this repository (**Code > Download ZIP**, or `git clone`), open the folder in Finder and double-click
   **Start 360 Shrink and Share.command**. The first start sets up the program's own Python environment in the
   folder. If macOS asks whether to open a file from the internet, right-click it and choose **Open**.
3. Optional: `.venv/bin/python3 tools/make_mac_app.py` adds **360 Shrink and Share.app** to `~/Applications` for
   Spotlight and the Dock.
4. For Insta360 clips, install Xcode's command line tools (`xcode-select --install`), download the iOS SDK from
   Insta360 and run once: `.venv/bin/python3 tools/make_mac_insta360.py ~/Downloads/<the SDK zip>`. It builds a
   small stitcher from the SDK on your Mac. Nothing of the SDK is part of this repository. After an update of the
   program, `.venv/bin/python3 tools/make_mac_insta360.py --rebuild` brings the stitcher up to date, without the zip.

On a Mac there is no right-click menu in Finder yet, and a few of Insta360's
options are not available. [docs/WINDOWS-AND-MAC.md](docs/WINDOWS-AND-MAC.md) lists every difference.

## Running from source

Python 3.14 (64-bit) and the packages in `requirements.txt`. The window is a page in the `window` folder, shown by the
browser that's part of the system (WebKit on a Mac, Edge WebView2 on Windows):

```
pip install -r requirements.txt
pythonw app.pyw                  the window
python shrink360.py --help       the command line
python selftest.py               checks everything on generated test clips (a few minutes)
```

`package.ps1` builds the Windows install zip from a local Python.

## Where things are kept

Presets, settings, the conversion log and the work folder are in the program's data folder:

- Windows: `%LOCALAPPDATA%\360 Shrink and Share`
- Mac: `~/Library/Application Support/360 Shrink and Share`

The environment variable `V360_DATA_DIR` moves it elsewhere.

## Licence

The program is released under the MIT licence (see `LICENSE`). The Windows zip also contains Python (PSF
licence), numpy (BSD), Pillow (MIT-CMU), pywebview (BSD) with pythonnet (MIT), and PyAV with FFmpeg (BSD / LGPL / GPL,
built with x264 and x265); their
licence files are in the package's `python` folder. The Insta360 SDK is Insta360's, under their own terms, and is
never included.
