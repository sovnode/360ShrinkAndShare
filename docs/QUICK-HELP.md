# 360 Shrink and Share - quick help

Makes big 360 videos small enough to keep and share, and you can still look all around every spot.

## The usual way

1. Add videos: **File > Add videos...**, or right-click them in File Explorer >
   **360 Shrink and Share** > a preset (Windows 11: **Show more options** first).
2. Pick a preset. **Reduce frame rate to 12fps** is the one to start with.
3. Press **Start**. The result is saved beside the original. The original is never changed.

You can add many videos, or a whole folder (**File > Add folder**). They run one after another.

## What the presets make

| Preset | Result |
|---|---|
| Reduce frame rate to 12fps | the whole video at 12 frames a second with its sound; a chapter on the sharpest frame every 2 s |
| Slideshow movie full quality | one sharp 360 picture every 5 s, shown 1.5 s each |
| Slideshow movie low quality | the same at a smaller size, skipping repeats |
| Slideshow high compatibility | for PCs that can't play HEVC video |
| Converter to 360 photos | a folder of 360 photos, one every 5 s |
| 360 photo album for a browser | one file that opens in Edge or Chrome, no VLC needed |

The **360 photo album for a browser** preset makes one file that opens in a web browser. Any preset can do
that too: **Edit presets...** > tick **Browser page**. Use this for people who can't install anything.

## Watching

Open the results in **VLC**. Drag to look around and scroll to zoom. **Shift+N / Shift+P** jumps to the next or
previous sharp picture.

## Insta360 clips (.insv)

If Insta360's SDK is on the PC, you can add camera clips directly. They are stitched to 8K first, which takes
about 4 minutes per minute of clip. With an X4, X5 or X6 just add the clip. Older cameras that save two files
(_00_ and _10_): add either one.

**Tools > Insta360 stitch settings...** changes how clips are stitched, and **Help** shows what each setting was
tested to do. **Tools > Insta360 clips: also keep the 8K stitch** keeps the full-quality stitched video as well.

## Cutting parts out of a video

Click a video's **Parts** cell in the list (or right-click > **Parts of this video**) to list parts of that video,
for example "Bridge deck, 1:10 to 1:45", each with its own preset if you like. Each part becomes its own file, and
the video stays 360. Every video in the list has its own parts. A video with no parts is converted whole.

A **crop job** is the same thing written as a short text file, usually by an AI assistant (Claude, Antigravity,
Codex). **File > Open a crop job** loads one into the list, with its parts already filled in. See **Help > Full
reference**.

## AI assistants

**Help > Download the AI-assistant skill** saves a skill to your Downloads folder. Give it to Claude, Antigravity,
Codex or another assistant, and it can run this app for you without your help. **Help > Full reference** is
the detailed manual the assistants read.

## Good to know

- Not sure what a menu item or setting does? Hold the mouse on it for a moment and an explanation pops up.
- Every help window has a **Find** box at the top (Ctrl+F; Enter for the next match).

- Nothing is ever overwritten. If a result already exists, that video is skipped.
- Originals stay unless you right-click a finished row > **Send the original to the Recycle Bin**.
- OneDrive files that are online-only are not downloaded without asking.
