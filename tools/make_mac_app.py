"""macOS (1.5): make '360 Shrink and Share.app' that starts this checkout's window with its own Python (.venv),
so the app can sit in Applications, the Dock and Spotlight. Nothing is copied: the app only points here, so a
git pull updates it. Run it again after moving this folder.

    python3 tools/make_mac_app.py [FOLDER]        default FOLDER: ~/Applications

Not a package for other Macs: that needs its own Python inside the app and Apple's signing (docs/MAC-PORT.md).
"""
import os
import plistlib
import shlex
import shutil
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import paths  # noqa: E402

LAUNCH = """#!/bin/sh
# Starts 360 Shrink and Share from {app_dir}. Made by tools/make_mac_app.py.
LOG={log}
mkdir -p "$(dirname "$LOG")"
exec {python} {app} "$@" 2>>"$LOG"
"""


def main():
    if sys.platform != "darwin":
        print("macOS only")
        return 2
    folder = os.path.expanduser(sys.argv[1] if len(sys.argv) > 1 else "~/Applications")
    python = os.path.join(HERE, ".venv", "bin", "python3")
    if not os.path.exists(python):
        print("No .venv here yet: double-click 'Start 360 Shrink and Share.command' once first.")
        return 1
    app = os.path.join(folder, paths.APP_NAME + ".app")
    if os.path.exists(app):
        shutil.rmtree(app)
    os.makedirs(os.path.join(app, "Contents", "MacOS"))
    os.makedirs(os.path.join(app, "Contents", "Resources"))
    with open(os.path.join(app, "Contents", "Info.plist"), "wb") as f:
        plistlib.dump({"CFBundleName": paths.APP_NAME, "CFBundleDisplayName": paths.APP_NAME,
                       "CFBundleIdentifier": "local.360-shrink-and-share", "CFBundleExecutable": "launch",
                       "CFBundleIconFile": "icon.icns", "CFBundlePackageType": "APPL",
                       "CFBundleShortVersionString": paths.VERSION, "CFBundleVersion": paths.VERSION,
                       "LSMinimumSystemVersion": "12.0", "NSHighResolutionCapable": True}, f)
    launch = os.path.join(app, "Contents", "MacOS", "launch")
    with open(launch, "w") as f:
        f.write(LAUNCH.format(app_dir=HERE, python=shlex.quote(python), app=shlex.quote(os.path.join(HERE, "app.pyw")),
                              log=shlex.quote(os.path.join(paths.LOG_DIR, "app-errors.log"))))
    os.chmod(launch, 0o755)
    try:
        from PIL import Image
        with Image.open(paths.ICON) as ico:
            ico.size = max(ico.info.get("sizes") or [ico.size])
            img = ico.convert("RGBA").resize((512, 512), Image.LANCZOS)
        img.save(os.path.join(app, "Contents", "Resources", "icon.icns"))
    except (ImportError, OSError, ValueError) as e:
        print("no icon:", e)
    print(app)
    return 0


if __name__ == "__main__":
    sys.exit(main())
