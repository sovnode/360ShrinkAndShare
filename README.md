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
  inside. It opens in Edge or Chrome with a double-click, with nothing to install and no internet connection.
- **Pulling stills out of a walk-through.** Get a folder of 360 photos, one every few seconds, each picked as the
  sharpest frame of its stretch of video.
- **Making camera clips usable without editing software.** With Insta360's SDK the program stitches the
  camera's own clips and converts them in one step.

## What it makes

Pick a preset and the program makes one of these from each video:

| Result | What you get |
|---|---|
| **12 fps video** | The whole video, still playable with its sound, at 12 frames a second. The sharpest frame of every 2 seconds is marked as a chapter, so you can pause and jump from sharp frame to sharp frame. |
| **360 slideshow** (`.mp4`) | One sharp panorama every few seconds, each shown for 1.5 seconds. Each panorama is a chapter named by its time in the original video. |
| **360 photos** | A folder of 360 JPEG photos, tagged so 360 viewers open them as panoramas. |
| **Browser page** (`.html`) | Any of the above packed into one web page with its own 360 viewer: a photo album you step through with the arrow keys, or a video that plays in the page. |

Results are typically 1/20 to 1/600 of the original's size. Every result is tagged as 360, so VLC and other 360
players open it in their look-around view.

The built-in presets:

| Preset | Makes |
|---|---|
| Reduce frame rate to 12fps | the 12 fps video, with the blurriest frames left out |
| Slideshow movie full quality | a slideshow at the video's own resolution, one panorama every 5 seconds |
| Slideshow movie low quality | a smaller slideshow (2880 px wide) that skips repeats while the camera stands still |
| Slideshow high compatibility | a slideshow in H.264, for computers that can't play HEVC |
| Converter to 360 photos | a folder of 360 photos, one every 5 seconds |
| 360 photo album for a browser | one web page with a 360 photo every 5 seconds |

You can change any preset or make your own: interval, width, codec (HEVC, H.264, AV1), quality, GPU, timing
and more.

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
4. **It never touches the original.** Results are saved beside the original under a new name, and nothing is
   ever overwritten. An original goes to the Recycle Bin (or the Trash on a Mac) only when you ask, and only
   after a checked conversion of that exact file is in the log.

Files that are only in the cloud (OneDrive online-only, iCloud) are listed without being downloaded, and
converting one asks first.

## Using it

- **The window:** add videos or a folder, pick a preset and press **Start**. The list shows progress and where
  each result went. Double-click a finished row to play it.
- **Right-click in File Explorer (Windows):** right-click 360 videos and pick **360 Shrink and Share** and a
  preset (on Windows 11, under **Show more options**). On a folder, **Find 360 videos in this folder...**
  lists every 360 video inside it.
- **Parts of a video:** click a video's **Parts** cell to cut it into named parts, each made as its own result
  with any preset. The same parts can be written in a small text file (a crop job) and loaded later.
- **Browser pages from what you already have:** the File menu turns an existing 360 `.mp4` or a folder of 360
  photos into a browser page.
- **Command line:** `shrink360.py` does everything the window does, for scripts and AI assistants. Run
  `python shrink360.py --help`.
- **Help:** **Help > Quick help** (F1) covers everyday use. **Help > Full reference** documents every command,
  setting and file format in detail. Hold the mouse over any setting for an explanation.
- **AI assistants:** **Help > Download the AI-assistant skill...** saves a skill that lets Claude, Codex and
  other assistants run the program for you.

**Watching the results:** VLC (free, from [videolan.org](https://www.videolan.org/vlc/)) plays the `.mp4`
results in 360. Drag to look around, use the mouse wheel to zoom, and press **Shift+N** / **Shift+P** to jump to
the next or previous panorama or sharp frame. Browser pages work the same way in Edge or Chrome, with the arrow
keys to step through.

## Insta360 camera clips

With Insta360's SDK installed, the program also takes Insta360 camera clips (`.insv`) directly. Each clip is
stitched to an 8K 360 video and then converted with the preset you pick, so Insta360 Studio is needed only for
editing by hand. The stitch can be kept as well. Stitch settings (stitching method, stabilisation, lens guard,
colour and others) are under **Tools > Insta360 stitch settings...**.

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

Supported cameras: Insta360 ONE X, X2, X3, X4, X4 Air, X5, X6, ONE R and ONE RS. Camera clips still on the camera
or its card must be saved to a folder on the computer first. Nothing is ever written to the camera.

## Computer requirements

**Windows**

| | |
|---|---|
| System | Windows 10 or 11, 64-bit |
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
| `.mp4` results | VLC or another 360 player. HEVC files need a computer that plays HEVC, which most made since about 2017 do. The "high compatibility" preset makes H.264 files that play everywhere. |
| Browser pages | Edge or Chrome on any recent computer. A page holding HEVC video needs hardware HEVC decoding; photo-album pages work everywhere. |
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
   small stitcher from the SDK on your Mac. Nothing of the SDK is part of this repository.

On a Mac there is no right-click menu in Finder yet (use **File > Add videos...**, Cmd+O), and a few Insta360
stitch options are not available. [docs/WINDOWS-AND-MAC.md](docs/WINDOWS-AND-MAC.md) lists every difference.

## Running from source

Python 3.14 (64-bit, with tkinter) and the packages `av`, `numpy` and `Pillow`:

```
pip install av numpy pillow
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
licence), numpy (BSD), Pillow (MIT-CMU) and PyAV with FFmpeg (BSD / LGPL / GPL, built with x264 and x265); their
licence files are in the package's `python` folder. The Insta360 SDK is Insta360's, under their own terms, and is
never included.
