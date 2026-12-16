"""Help files and the AI-assistant skill (1.4).

docs\\QUICK-HELP.md   short, for people.
docs\\REFERENCE.md    every command, setting and file format in detail, written for AI assistants (Claude,
                     Antigravity, Codex and others) so they can drive the app without a person.
export_skill()       saves a ready-made skill (SKILL.md + REFERENCE.md + a crop job template) to the Downloads
                     folder, as a folder and a .zip, filled in with where the app and its Python are on this PC.
"""
import ctypes
import os
import sys
import zipfile
from ctypes import wintypes

import paths

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(APP_DIR, "docs")
QUICK = os.path.join(DOCS, "QUICK-HELP.md")
REFERENCE = os.path.join(DOCS, "REFERENCE.md")
SKILL_NAME = "360-shrink-and-share"


def downloads_folder():
    """The user's Downloads folder (where Windows has it, which may be moved or in OneDrive)."""
    if sys.platform == "darwin":
        return os.path.join(os.path.expanduser("~"), "Downloads")
    try:
        class GUID(ctypes.Structure):
            _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]
        g = GUID(0x374DE290, 0x123F, 0x4565, (ctypes.c_ubyte * 8)(0x91, 0x64, 0x39, 0xC4, 0x92, 0x5E, 0x46, 0x7B))
        p = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(p)) == 0:
            path = p.value
            ctypes.windll.ole32.CoTaskMemFree(p)
            if path and os.path.isdir(path):
                return path
    except Exception:  # noqa: BLE001 - fall back to the usual place
        pass
    return os.path.join(os.path.expanduser("~"), "Downloads")


def _free(path):
    """path, or 'path (2)', 'path (3)' ... whichever does not exist yet (nothing is overwritten)."""
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(path) if not os.path.isdir(path) and "." in os.path.basename(path) else (path, "")
    k = 2
    while os.path.exists("%s (%d)%s" % (stem, k, ext)):
        k += 1
    return "%s (%d)%s" % (stem, k, ext)


def _for_this_os(text):
    """The texts are written for Windows; on a Mac its paths and words (1.5)."""
    if sys.platform != "darwin":
        return text
    for a, b in (("%USERPROFILE%\\Videos\\", "~/Movies/"), ("%USERPROFILE%\\.claude\\skills\\", "~/.claude/skills/"),
                 ("%USERPROFILE%\\.codex\\skills\\", "~/.codex/skills/"), (".claude\\skills\\", ".claude/skills/"),
                 (".agents\\skills\\", ".agents/skills/"), ("Recycle Bin", "Trash"), ("on your PC", "on your Mac"),
                 ("the PC it was saved from", "the Mac it was saved from"), ("to another PC", "to another Mac"),
                 ("Saved from a PC", "Saved from a Mac"), ("on this PC", "on this Mac"),
                 ("`%LOCALAPPDATA%\\Programs\\360 Shrink and Share\\app\\` (the installed app; its Python is in "
                  "`..\\python\\python.exe`)", "a `360ShrinkAndShare` folder (the app's source, with its Python in "
                  "`.venv/bin/python3`)")):
        text = text.replace(a, b)
    return text


def skill_text():
    py = paths.PYTHON if os.path.exists(paths.PYTHON) else sys.executable
    cli = os.path.join(APP_DIR, "shrink360.py")
    return _for_this_os(SKILL_MD.format(version=paths.VERSION, app_dir=APP_DIR, python=py, cli=cli,
                                        data=paths.DATA_DIR))


def export_skill(to=None):
    """Write the skill to <to or Downloads>. -> (folder, zip path)."""
    base = to or downloads_folder()
    os.makedirs(base, exist_ok=True)
    folder = _free(os.path.join(base, "%s skill" % SKILL_NAME))
    inner = os.path.join(folder, SKILL_NAME)
    os.makedirs(inner)
    import jobs
    files = {"SKILL.md": skill_text(), "crop-job-template.md": jobs.TEMPLATE,
             "HOW TO INSTALL.txt": _for_this_os(INSTALL_TXT)}
    with open(REFERENCE, encoding="utf-8") as f:
        files["REFERENCE.md"] = f.read()
    for name, text in files.items():
        with open(os.path.join(inner, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    zpath = _free(os.path.join(base, "%s skill.zip" % SKILL_NAME))
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(files):
            z.write(os.path.join(inner, name), "%s/%s" % (SKILL_NAME, name))
    return folder, zpath


INSTALL_TXT = """360 Shrink and Share - skill for AI assistants
================================================

The folder "360-shrink-and-share" is a skill: instructions that let an AI assistant run 360 Shrink and Share
for you (convert 360 videos, cut parts out with crop jobs, stitch Insta360 clips, make browser pages).
SKILL.md says where the app is on the PC it was saved from; if you copy the skill to another PC, the
assistant finds the app again from the notes in SKILL.md.

Claude Code (desktop app or terminal)
  Copy the folder "360-shrink-and-share" into  %USERPROFILE%\\.claude\\skills\\
  (or into a project's  .claude\\skills\\  folder). Start a new session, or type /reload-plugins.

Claude on claude.ai or the Claude desktop chat
  In Settings, find Skills and upload "360-shrink-and-share skill.zip" (the menu names change now and then).
  (Those chats cannot run programs on your PC; the skill helps them write crop jobs and commands for you.)

Antigravity
  Copy the folder into your workspace's  .agents\\skills\\  folder (or the global skills folder in
  Antigravity's settings).

Codex (OpenAI)
  Copy the folder into  %USERPROFILE%\\.codex\\skills\\  , or point AGENTS.md at SKILL.md.

Any other assistant
  Give it SKILL.md and REFERENCE.md (attach them, or paste them in) and ask it to use the app.
"""

SKILL_MD = """---
name: 360-shrink-and-share
description: Drive the 360 Shrink and Share app (Windows or macOS) from the command line to process 360-degree videos without
  a person - shrink 360 videos into 12 fps videos, 360 slideshows, 360 JPEG photos or browser pages; cut one or
  more parts out of a 360 video into separate files with a markdown crop job; stitch Insta360 camera clips (.insv)
  with the Insta360 Media SDK; batch whole folders. Use for any 360 video or survey video processing, "cut the part
  from 1:10 to 1:45", "360 photos every 2 seconds", "shrink the walk-through", "make a browser page of the 360
  video", Insta360 X4 / X5 / X6 clips, instead of writing ffmpeg or Python scripts.
---

# 360 Shrink and Share {version}

The app does the video work; you write commands and crop job files. **Read REFERENCE.md (beside this file) before
the first command**: it describes every command, preset setting, stitch setting, file name and check in detail.

## Where the app is

Saved from a PC where it was installed at:

    app folder:  {app_dir}
    python:      {python}
    command:     "{python}" "{cli}" <command> ...
    data folder: {data}  (presets.json, settings, the conversion log)

If that path does not exist on this PC, look for `shrink360.py` in
`%LOCALAPPDATA%\\Programs\\360 Shrink and Share\\app\\` (the installed app; its Python is in `..\\python\\python.exe`),
or ask the user where the app is. With a source checkout, any Python 3.14 with `av numpy pillow` works.

## The commands you will use most

    shrink360.py presets --json                     the presets (names, settings)
    shrink360.py probe FILE... --json               what a file is, its length, the estimated output size
    shrink360.py convert FILE... --preset NAME [--set key=value ...] [--out DIR] [--json]
    shrink360.py scan FOLDER --preset NAME --json   find every 360 video in a folder tree (batch)
    shrink360.py job JOB.md --check                 test a crop job (makes nothing)
    shrink360.py job JOB.md --json                  make every row of a crop job
    shrink360.py job --template NEW.md              a crop job to fill in

## Crop jobs: parts of a video, each its own file

Write a markdown file like this (every row = one output; the video always stays 360, no reframing):

    # Crop job: bridge walk
    source: %USERPROFILE%\\Videos\\360 Survey - Bridge.mp4
    out: %USERPROFILE%\\Videos\\Crops
    preset: Reduce frame rate to 12fps

    | name        | from | to   | preset                       | settings    |
    |-------------|------|------|------------------------------|-------------|
    | Bridge deck | 1:10 | 1:45 |                              |             |
    | Pump P-101  | 2:05 | 2:20 | Converter to 360 photos      | interval=2  |
    | Whole walk  |      |      | Slideshow movie full quality |             |

Then run `job JOB.md --check`, fix every FAIL line, and run `job JOB.md --json`. Outputs are named
`<source name> - <row name> (<preset label>)`. Times: seconds (83.5), m:ss (1:23) or h:mm:ss; an empty "from" is
the start, an empty "to" the end. `settings` holds one-off preset changes (`key=value`, comma-separated).

## Rules

- Nothing is ever overwritten and originals are never changed. Do not run `recycle --yes` (it sends originals to
  the Recycle Bin) unless the user asked for exactly that.
- Always `--check` a crop job, and `probe` an unfamiliar file, before a long run. An 8K Insta360 clip takes about
  4 minutes of stitching per minute of clip on a laptop GPU.
- Use `--json` and read `status` ("done", "skipped", "failed") and `message` of every result; report failures.
- Do not change the user's presets (`presets.json`) unless asked; use `--set key=value` for one run instead.
"""
