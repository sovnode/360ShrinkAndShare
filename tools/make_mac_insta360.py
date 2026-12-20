"""macOS (1.5): build the Insta360 stitcher for this Mac from your own copy of Insta360's iOS SDK, so .insv clips
can be added like on Windows.

    .venv/bin/python3 tools/make_mac_insta360.py ~/Downloads/iOS-SDK-V1.11.3.zip [DEST]
    .venv/bin/python3 tools/make_mac_insta360.py --rebuild [DEST]

--rebuild (1.6) compiles ins_stitch.m again against the libraries already in DEST, for a new ins-stitch (such as
1.6's photo stitching) without the SDK zip.

DEST defaults to <data folder>/insta360-sdk/mac, where the app looks for it (or set V360_INSTA360_SDK to DEST).
Needs Xcode (its command-line tools: clang, vtool, install_name_tool, codesign). Apple silicon only.

Insta360's desktop Media SDK is Windows and Ubuntu only. Its iOS SDK has the same stitching in INSCoreMedia
(INSExportSimplify: .insv in, equirectangular MP4 out), built for iPhone / iPad. Apple silicon Macs run that code
through Mac Catalyst, so this script:
  1. takes INSCoreMedia and SSZipArchive (arm64 iOS slices) and the AI-stitch model out of the SDK;
  2. re-labels the two libraries as Mac Catalyst (vtool) and stores them as plain dylibs: as app-style .framework
     bundles, Gatekeeper holds every load for a "can't be verified" prompt; plain libraries load like any
     command-line tool's (macOS still scans them once, a few seconds);
  3. compiles tools/insta360_mac/ins_stitch.m against them, signs everything ad hoc for this Mac, and runs it once.
The SDK is Insta360's, under their developer agreement: it stays on this Mac and is never added to the repository.
"""
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import paths  # noqa: E402

SOURCE = os.path.join(HERE, "tools", "insta360_mac", "ins_stitch.m")
DEFAULT_DEST = os.path.join(paths.DATA_DIR, "insta360-sdk", "mac")
TARGET = "arm64-apple-ios16.0-macabi"
WANT = [   # (pattern on the path inside the SDK, where it goes under the build folder)
    (re.compile(r"(?:^|/)INSCoreMedia\.xcframework/ios-arm64/INSCoreMedia\.framework/INSCoreMedia$"),
     "lib/libINSCoreMedia.dylib"),
    (re.compile(r"(?:^|/)INSCoreMedia\.xcframework/ios-arm64/INSCoreMedia\.framework/(model_info\.json)$"), r"\1"),
    (re.compile(r"(?:^|/)INSCoreMedia\.xcframework/ios-arm64/INSCoreMedia\.framework/Info\.plist$"),
     "INSCoreMedia-Info.plist"),
    (re.compile(r"(?:^|/)SSZipArchive\.xcframework/ios-arm64/SSZipArchive\.framework/SSZipArchive$"),
     "lib/libSSZipArchive.dylib"),
    (re.compile(r"(?:^|/)models/([^/]+\.mlmodelc/.+)$"), r"models/\1"),
]


def run(*cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("failed: %s\n%s" % (" ".join(cmd), (r.stderr or r.stdout).strip()))
    return r.stdout


def _target(rel):
    for pat, where in WANT:
        m = pat.search(rel)
        if m:
            out = m.expand(where)
            if ".." in out.split("/"):
                return None
            return out
    return None


def extract(sdk, build):
    """The files needed, from the SDK zip or an unpacked SDK folder, into build. -> the set of targets found."""
    found = set()
    if os.path.isdir(sdk):
        for root, _dirs, files in os.walk(sdk):
            for name in files:
                full = os.path.join(root, name)
                out = _target(os.path.relpath(full, sdk).replace(os.sep, "/"))
                if out and out not in found:
                    os.makedirs(os.path.dirname(os.path.join(build, out)), exist_ok=True)
                    shutil.copyfile(full, os.path.join(build, out))
                    found.add(out)
        return found
    with zipfile.ZipFile(sdk) as z:
        for info in z.infolist():
            if info.is_dir() or info.filename.startswith("__MACOSX/"):
                continue
            out = _target(info.filename)
            if out and out not in found:
                os.makedirs(os.path.dirname(os.path.join(build, out)), exist_ok=True)
                with z.open(info) as src, open(os.path.join(build, out), "wb") as dst:
                    shutil.copyfileobj(src, dst)
                found.add(out)
    return found


def main():
    if sys.platform != "darwin" or os.uname().machine != "arm64":
        print("macOS on Apple silicon only")
        return 2
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    if sys.argv[1] == "--rebuild":
        return rebuild(os.path.expanduser(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_DEST)
    sdk = os.path.expanduser(sys.argv[1])
    dest = os.path.expanduser(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_DEST
    for tool in ("clang", "vtool", "install_name_tool", "codesign"):
        if subprocess.run(["xcrun", "--find", tool], capture_output=True).returncode != 0:
            print("Xcode's %s is missing: install Xcode (or its command-line tools) first." % tool)
            return 1
    build = tempfile.mkdtemp(prefix="ins-stitch-")
    try:
        found = extract(sdk, build)
        for need in ("lib/libINSCoreMedia.dylib", "lib/libSSZipArchive.dylib"):
            if need not in found:
                print("%s has no %s: is it Insta360's iOS SDK?" % (sdk, os.path.basename(need)))
                return 1
        version = "?"
        if "INSCoreMedia-Info.plist" in found:
            with open(os.path.join(build, "INSCoreMedia-Info.plist"), "rb") as f:
                version = plistlib.load(f).get("CFBundleShortVersionString", "?")
        lib = os.path.join(build, "lib")
        core, zipl = os.path.join(lib, "libINSCoreMedia.dylib"), os.path.join(lib, "libSSZipArchive.dylib")
        for f in (core, zipl):
            run("xcrun", "vtool", "-set-build-version", "maccatalyst", "14.0", "18.2", "-replace", "-output",
                f + ".new", f)
            os.replace(f + ".new", f)
        run("xcrun", "install_name_tool", "-id", "@rpath/libINSCoreMedia.dylib", "-change",
            "@rpath/SSZipArchive.framework/SSZipArchive", "@rpath/libSSZipArchive.dylib", core)
        run("xcrun", "install_name_tool", "-id", "@rpath/libSSZipArchive.dylib", zipl)
        for f in (core, zipl):
            run("codesign", "-f", "-s", "-", f)
        exe = os.path.join(build, "ins-stitch")
        run("xcrun", "-sdk", "macosx", "clang", "-target", TARGET, "-fobjc-arc", "-O2", "-Wall", "-L", lib,
            "-lINSCoreMedia", "-framework", "Foundation", "-Wl,-rpath,@executable_path/lib", "-o", exe, SOURCE)
        run("codesign", "-f", "-s", "-", exe)
        models = sorted(os.listdir(os.path.join(build, "models"))) if os.path.isdir(os.path.join(build, "models")) else []
        with open(os.path.join(build, "sdk.txt"), "w", encoding="utf-8") as f:
            f.write("INSCoreMedia %s from %s\nAI stitch model: %s\n" % (version, os.path.basename(sdk),
                                                                         ", ".join(models) or "none"))
        os.remove(os.path.join(build, "INSCoreMedia-Info.plist")) if "INSCoreMedia-Info.plist" in found else None
        if os.path.exists(dest):
            shutil.rmtree(dest)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copytree(build, dest, symlinks=True)
    finally:
        shutil.rmtree(build, ignore_errors=True)
    print("Built the Insta360 stitcher (INSCoreMedia %s) in %s" % (version, dest))
    print("First start: macOS scans the 150 MB Insta360 library once ...", flush=True)
    r = subprocess.run([os.path.join(dest, "ins-stitch")], capture_output=True, text=True, timeout=600)
    if "usage" not in r.stdout:
        print("It did not start: %s%s" % (r.stdout, r.stderr))
        return 1
    print("It runs. Restart 360 Shrink and Share: .insv clips can now be added.")
    return 0


def rebuild(dest):
    lib = os.path.join(dest, "lib")
    if not os.path.exists(os.path.join(lib, "libINSCoreMedia.dylib")):
        print("No stitcher in %s yet: build it from the SDK zip first." % dest)
        return 1
    exe = os.path.join(dest, "ins-stitch")
    new = exe + ".new"
    run("xcrun", "-sdk", "macosx", "clang", "-target", TARGET, "-fobjc-arc", "-O2", "-Wall", "-L", lib,
        "-lINSCoreMedia", "-framework", "Foundation", "-Wl,-rpath,@executable_path/lib", "-o", new, SOURCE)
    run("codesign", "-f", "-s", "-", new)
    os.replace(new, exe)
    r = subprocess.run([exe], capture_output=True, text=True, timeout=600)
    if "usage" not in r.stdout:
        print("It did not start: %s%s" % (r.stdout, r.stderr))
        return 1
    print("Rebuilt %s. Restart 360 Shrink and Share." % exe)
    return 0


if __name__ == "__main__":
    sys.exit(main())
