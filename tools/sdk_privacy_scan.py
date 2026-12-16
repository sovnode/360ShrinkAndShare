"""Looks for YOUR details in a copy of an Insta360 SDK (or any other download), on Windows or a Mac (1.5).

Insta360 asks for a name, e-mail address and camera serial number before you download its SDKs. This checks
whether any of that ended up inside the files you got: the zip, everything in it (nested zips too), or a folder
such as the installed SDK.

    python tools/sdk_privacy_scan.py SDK.zip|FOLDER [...] [--clip CLIP.insv] [--serial S] [--term TEXT ...]

  --clip    an .insv (or .insp / Studio .mp4) from your camera: its serial number is read from the file
  --serial  a serial number to look for (repeatable)
  --term    anything else you typed in: name, e-mail, phone, street (repeatable; quote it if it has spaces)

Your computer's user name, full name and computer name are added automatically (as tools/privacy_check.py
does), and also private/denylist.txt if you keep one. Each term is looked for in any case, as UTF-8 and
UTF-16 text, and as hex and base64. E-mail addresses and home-folder paths found anywhere are listed too, so
you can see whose they are. Nothing is sent anywhere, and nothing is written.

A hashed or encrypted stamp can't be found by searching. What helps instead is printed too: the dates of the
files in each zip (files dated long before you downloaded it can't hold what you typed in when you did), and on
a Mac whether the frameworks are code-signed, by whom and when.
"""
import argparse
import base64
import io
import os
import re
import subprocess
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import privacy_check  # noqa: E402

SERIAL_RX = re.compile(rb"\x0a([\x04-\x28])([A-Za-z0-9]{4,40})\x12[\x04-\x30]Insta360")   # extra metadata, field 1
KEY_RX = re.compile(rb"(?i)(?<![A-Za-z])(customer|account(?:_?id)?|e-?mail|user_?name|licen[cs]ee|"
                    rb"serial(?:_?(?:number|no))?|download(?:ed)?_?by|buyer|owner|phone(?:_?number)?)(?![A-Za-z])"
                    rb"\W{0,6}[\x20-\x7e]{0,60}")
TEXT_EXT = {".h", ".m", ".mm", ".swift", ".plist", ".json", ".txt", ".md", ".html", ".xml", ".strings",
            ".pbxproj", ".xcscheme", ".xcworkspacedata", ".cfg", ".ini", ".yml", ".yaml", ".cmake", ".hpp",
            ".cpp", ".c", ".cc", ".py", ".bat", ".cmd", ".ps1", ".sh", ".entitlements", ".modulemap"}


def serials_in(path):
    """Camera serial numbers in a clip's Insta360 metadata (the last few MB of the file)."""
    with open(path, "rb") as f:
        f.seek(0, 2)
        f.seek(max(0, f.tell() - 8_000_000))
        tail = f.read()
    return sorted({m.group(2).decode() for m in SERIAL_RX.finditer(tail) if len(m.group(2)) == m.group(1)[0]})


def forms(term):
    """The term as it might be stored: as is, plus hex and base64 of it (any of the three base64 alignments)."""
    b = term.encode("utf-8")
    out = {term, b.hex(), b.hex().upper()}
    for pad in range(3):                 # the term may start at any of 3 places in a base64 group: drop the
        enc = base64.b64encode(b"\0" * pad + b).decode()     # characters that also hold neighbouring bytes
        keep = enc[4 if pad else 0:-4]
        if len(keep) >= 6:
            out.add(keep)
    return sorted(out)


def walk(paths):
    """(name, bytes) of every file, inside zips too, and notes about the zips themselves."""
    for p in paths:
        if os.path.isdir(p):
            for d, _, files in os.walk(p):
                for n in sorted(files):
                    full = os.path.join(d, n)
                    yield from one(os.path.relpath(full, p), read(full))
        else:
            yield from one(os.path.basename(p), read(p))


def read(p):
    with open(p, "rb") as f:
        return f.read()


def one(name, data):
    yield name, data
    if data[:4] == b"PK\x03\x04":
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            return
        if z.comment:
            yield name + " [zip comment]", z.comment
        for i in z.infolist():
            if i.comment:
                yield "%s/%s [entry comment]" % (name, i.filename), i.comment
            if i.is_dir():
                continue
            yield from one(name + "/" + i.filename, z.read(i))


def zip_dates(paths):
    """(zip, earliest, latest, number of files) for each zip given: when its files were last changed."""
    out = []
    for p in paths:
        if os.path.isfile(p) and zipfile.is_zipfile(p):
            with zipfile.ZipFile(p) as z:
                d = sorted(i.date_time for i in z.infolist() if not i.is_dir())
            if d:
                fmt = "%04d-%02d-%02d %02d:%02d"
                out.append((os.path.basename(p), fmt % d[0][:5], fmt % d[-1][:5], len(d)))
    return out


def mac_signature(paths):
    """macOS: who signed each framework / dylib in the download, and when (any change after signing breaks it)."""
    if sys.platform != "darwin":
        return []
    out = []
    for p in paths:
        if not os.path.isdir(p):
            continue
        for d, dirs, files in os.walk(p):
            for x in list(dirs):
                if x.endswith(".framework"):
                    fw = os.path.join(d, x)
                    r = subprocess.run(["codesign", "-dvv", "--verbose=2", fw], capture_output=True, text=True)
                    v = subprocess.run(["codesign", "-v", "--strict", fw], capture_output=True, text=True)
                    info = [ln for ln in r.stderr.splitlines() if ln.startswith(("Authority=", "Timestamp=",
                                                                                   "Signed Time=", "TeamIdentifier="))]
                    out.append((os.path.relpath(fw, p), "signature intact" if v.returncode == 0
                                else "signature NOT intact: " + v.stderr.strip().splitlines()[-1], info))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--clip", action="append", default=[])
    ap.add_argument("--serial", action="append", default=[])
    ap.add_argument("--term", action="append", default=[])
    a = ap.parse_args()

    serials = list(a.serial)
    for c in a.clip:
        found = serials_in(c)
        print("%s: camera serial %s" % (os.path.basename(c), ", ".join(found) if found else "not found"))
        serials += found
    words = privacy_check.terms()
    for t in serials + a.term:
        if t and len(t) >= 3:
            words.append((t, forms(t) + ([t.replace(" ", "")] if " " in t else [])))
    print("Looking for %d terms: %s" % (len(words), ", ".join(_mask(t) for t, _ in words)))

    hit_terms, emails, homes, keys, n, total = {}, {}, {}, [], 0, 0
    for name, data in walk(a.paths):
        n += 1
        total += len(data)
        for _, kind, _what in privacy_check.scan_bytes(name, data, words, binary=True):
            if kind.startswith("term:"):
                hit_terms.setdefault(kind[5:], []).append(name)
            elif kind.startswith("email:"):
                emails.setdefault(kind[6:], []).append(name)
            elif "path:" in kind:
                homes.setdefault(kind.split(":", 1)[1], []).append(name)
        if os.path.splitext(name.split(" [")[0])[1].lower() in TEXT_EXT:
            for m in KEY_RX.finditer(data):
                keys.append((name, m.group().decode("latin-1").strip()))

    print("\nScanned %d files, %.0f MB (zips opened, nested zips too)." % (n, total / 1e6))
    print("\nYour details:")
    for t, _ in words:
        where = hit_terms.get(t)
        print("  %-28s %s" % (_mask(t), "FOUND in " + ", ".join(sorted(set(where))[:5]) if where else "not found"))
    print("\nE-mail addresses in the files (%d): %s" % (len(emails), "none" if not emails else ""))
    for e, where in sorted(emails.items()):
        print("  %-40s %d file(s), e.g. %s" % (e, len(set(where)), sorted(set(where))[0]))
    print("\nHome-folder paths in the files (%d): %s" % (len(homes), "none" if not homes else ""))
    for h, where in sorted(homes.items()):
        print("  %-40s %d file(s), e.g. %s" % (h, len(set(where)), sorted(set(where))[0]))
    print("\nText files mentioning customer / account / e-mail / serial / licence / owner (%d):" % len(keys))
    for name, s in keys[:40]:
        print("  %s: %s" % (name, s[:100]))
    for z, first, last, n in zip_dates(a.paths):
        print("\n%s: its %d files are dated %s to %s (the clock of whoever packed it). If that is well before you"
              " downloaded it, nothing you typed in for the download can be in them." % (z, n, first, last))
    sig = mac_signature(a.paths)
    if sig:
        print("\nCode signatures (a library changed after signing, for example to stamp it, fails this):")
        for fw, state, info in sig:
            print("  %s: %s; %s" % (fw, state, "; ".join(info)))
    print("\nNot covered: a stamp that is hashed or encrypted cannot be found by searching.")
    return 1 if hit_terms else 0


def _mask(t):
    """Show enough of a term to recognise it, not all of it."""
    return t if len(t) <= 4 else t[:2] + "*" * (len(t) - 4) + t[-2:]


if __name__ == "__main__":
    sys.exit(main())
