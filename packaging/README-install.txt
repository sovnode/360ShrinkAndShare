360 Shrink and Share 1.7 - Read me
==================================

Turns your 360 camera's files into something you can keep and share, and you can still look all around
every spot.


THE USUAL WAY
1. Press Add files and choose your camera's card, a folder, or single videos and photos. You can also
   drop them on the window. Videos, timelapses, TimeShifts and photos can all go in together.
2. On the right, tick what you want to have. You can tick more than one.
3. Look at "Saves to" above the list. That's where everything goes. Change... picks another folder.
4. Press Make.
Files are done one after another. Stop works at any time: what's done stays done, and Carry on makes the
others. One file that can't be made doesn't stop the others. It's listed at the end with the reason.


WHAT YOU CAN MAKE
From each video:
  Smaller 360 video         the whole video with its sound, easy to play and send
  Slideshow video           one sharp view after another
  360 photos                photos to look around in, one every few seconds
  Web page with a map       one file that opens in any browser, with a map if the camera had GPS
  Full-quality 360 video    every frame, as sharp as it gets. Big files
From the photos:
  A 360 photo from each     to look around in, on any device that shows 360 photos
  One web page with a map   all photos on one page that opens in any browser
  One slideshow video       one after another
Which one should you send? The web page. It opens in any browser, with nothing to install.

"How it works" in the window explains the rest: timelapses, parts of a video, picking several files,
photos on a map.


WHICH FILES
- 360 videos up to 8K (.mp4 .mov .m4v), twice as wide as they're high, H.264 or HEVC, 8- and 10-bit.
- 360 photos (.jpg), twice as wide as they're high, from any camera or app.
- Straight from an Insta360 camera: videos (.insv) and photos (.insp). These need Insta360's own Media
  SDK once. It's free, but Insta360 gives it only to people who apply:
  https://www.insta360.com/sdk/apply. Unzip it into the folder insta360-sdk in the data folder (below),
  so that MediaSDK\bin\MediaSDKTest.exe is inside it, and start the program again.
The graphics chip does the heavy work where the computer has one (Intel Quick Sync, NVIDIA), otherwise
the processor.


FILE EXPLORER
Right-click one or more 360 videos > Show more options (or Shift + right-click) > 360 Shrink and Share >
a saved choice. The window opens and makes them. "Open in 360 Shrink and Share..." puts them on the list
without starting. On a folder (or inside one): "Find 360 videos in this folder...".
... > Settings in the window turns that menu on or off.


WATCHING
- Web pages open in any browser. Drag to look around, use the wheel to zoom and the arrow keys to go on.
  F is full screen, and G shows or hides the map.
- Videos: VLC (free, videolan.org). Drag to look around and scroll to zoom. Shift+N / Shift+P jumps to
  the next or previous sharp picture.


WHERE FILES GO, AND WHAT IS NEVER DONE
- Everything goes where "Saves to" says. Nothing is saved on a camera or its card.
- Nothing is ever written over. A file that was made before with the same settings isn't made again.
- Every result is checked before it's put in place.
- Originals are never changed or moved. Only when you ask (... > Move originals to the Recycle Bin), and
  only those whose results were checked.
- Files that are only in OneDrive are listed, but never downloaded by themselves.


YOUR DATA
%LOCALAPPDATA%\360 Shrink and Share holds your saved choices (presets.json), settings.json, the log
(log\conversions.jsonl) and work\ (results are built here, then moved into place).


COMMAND LINE (optional, for scripts)
  "%LOCALAPPDATA%\Programs\360 Shrink and Share\python\python.exe" ^
  "%LOCALAPPDATA%\Programs\360 Shrink and Share\app\shrink360.py" <command>
    batch PATH... [--make small,slides,photos,page,full,each,album,movie] [--check]
                                     many files or a whole camera card with one set of choices
    presets                          the saved choices
    probe FILE...                    what a file is
    convert FILE... --preset NAME    one saved choice for these videos
    photos PATH... [--movie]         360 photos -> one web page with a map, or a slideshow video
    html PATH...                     a .mp4 or a folder of 360 photos -> one web page
    gpu                              what the graphics chips here can do
    sdk                              is Insta360's software here, and how the lenses are joined
    log [--last N]                   what was done
    menu install|remove|status       the right-click menu
  --help after a command lists everything. docs\REFERENCE.md in the app folder is the detailed manual.
  selftest.py in the same folder checks the whole program on made-up clips (several minutes).


TROUBLESHOOTING
- The window needs WebView2, a free part of Windows. If it's missing, the program says so and where to
  get it.
- Nothing in the right-click menu: Windows 11 shows it under "Show more options"; or turn it on in
  ... > Settings.
- "This camera isn't known yet": the camera is newer than your copy of Insta360's software. Export the
  video from Insta360 Studio and add that, or get the latest Media SDK.
- Slow: ... > Settings shows which graphics chips can be used.
- Set the environment variable V360_NO_GPU=1 to switch them off.
