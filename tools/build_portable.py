#!/usr/bin/env python3
"""
Build the portable Windows package: dist/dsize-portable-<version>.zip

The zip holds dsize.py, the Windows launchers and a trimmed copy of the official
64-bit Python 3.11.9 from the Python Software Foundation's NuGet package, so it
runs on Windows without installing anything. Runs on any OS (stdlib only).

    python tools/build_portable.py                 download Python, build the zip
    python tools/build_portable.py --nupkg FILE    use an already downloaded python.3.11.9.nupkg
    python tools/build_portable.py --no-terminal   leave out dsize's own window (about 12 MB smaller)
"""
import argparse
import hashlib
import os
import re
import sys
import urllib.request
import zipfile

PY_VERSION = "3.11.9"
NUPKG_URL = "https://api.nuget.org/v3-flatcontainer/python/%s/python.%s.nupkg" % (PY_VERSION, PY_VERSION)
NUPKG_SHA256 = "9283876d58c017e0e846f95b490da3bca0fc0a6ee1134b2870677cfb7eec3c67"

# Tab completion on Windows (1.10): pyreadline3 gives Python's cmd module the 'readline' it lacks on Windows.
# Only the portable zip carries it; dsize.py itself stays stdlib-only and works without it. BSD licence.
PYRL_VERSION = "3.5.6"
PYRL_URL = ("https://files.pythonhosted.org/packages/f7/5e/35c856e186b74678c24927847ad9895a51f1bc02a0c6126477a6c6040064/"
            "pyreadline3-%s-py3-none-any.whl" % PYRL_VERSION)
PYRL_SHA256 = "8449b734232e42a5dcd74048e39b60db2839a4c38cf3ae2bf7707d58b5389c0d"

# dsize's own window (2.1.3): Microsoft's Windows Terminal, the official portable ("unpackaged") x64 zip, unchanged.
# MIT licence; packaging/windows-terminal holds the licence texts. To update: change the version and the checksum.
WT_VERSION = "1.25.3551.0"
WT_URL = ("https://github.com/microsoft/terminal/releases/download/v%s/Microsoft.WindowsTerminal_%s_x64.zip"
          % (WT_VERSION, WT_VERSION))
WT_SHA256 = "46ec9ce3b2a5ab413bd16136302b8213fd56a2ea7d5f94a9f6a3866ff31ede52"

# Parts of Python that dsize never uses (keeps the zip around 10 MB)
SKIP = ("Lib/site-packages/", "Lib/test/", "Lib/idlelib/", "Lib/tkinter/", "Lib/turtledemo/", "Lib/ensurepip/",
        "Lib/lib2to3/", "Lib/venv/", "Lib/unittest/test/", "tcl/", "include/", "libs/", "Scripts/",
        "DLLs/_tkinter.pyd", "DLLs/tcl86t.dll", "DLLs/tk86t.dll", "Lib/turtle.py")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def add_terminal(z, data):
    """Windows Terminal in dsize/terminal, in portable mode, with dsize's own profile, looks and icon."""
    import io
    import json
    sys.path.insert(0, ROOT)
    sys.dont_write_bytecode = True
    import dsize
    with zipfile.ZipFile(io.BytesIO(data)) as tz:
        for name in tz.namelist():
            rel = name.partition("/")[2]
            if rel and not name.endswith("/"):
                z.writestr("dsize/terminal/" + rel, tz.read(name))
    z.writestr("dsize/terminal/.portable", b"")
    z.writestr("dsize/terminal/settings/settings.json", json.dumps(dsize.term_settings(), indent=4))
    for name, variant in dsize.TERM_ICONS:
        z.writestr("dsize/terminal/settings/" + name, dsize.dee_icon(variant, (16, 20, 24, 32, 40, 48, 64, 128, 256)))
    lic = os.path.join(ROOT, "packaging", "windows-terminal")
    for f in sorted(os.listdir(lic)):
        text = open(os.path.join(lic, f), encoding="utf-8").read().replace("\r\n", "\n")
        z.writestr("dsize/terminal/" + f, text.replace("\n", "\r\n"))


def main():
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("--nupkg", help="path to python.%s.nupkg (otherwise downloaded)" % PY_VERSION)
    ap.add_argument("--wheel", help="path to pyreadline3-%s-py3-none-any.whl (otherwise downloaded)" % PYRL_VERSION)
    ap.add_argument("--terminal", help="path to Microsoft.WindowsTerminal_%s_x64.zip (otherwise downloaded)" % WT_VERSION)
    ap.add_argument("--no-terminal", action="store_true", help="build without dsize's own window")
    ap.add_argument("--out", default=os.path.join(ROOT, "dist"), help="output folder (default dist/)")
    a = ap.parse_args()

    src = open(os.path.join(ROOT, "dsize.py"), encoding="utf-8").read()
    version = re.search(r'^VERSION = "([^"]+)"', src, re.M).group(1)

    if a.nupkg:
        data = open(a.nupkg, "rb").read()
    else:
        print("Downloading %s" % NUPKG_URL)
        data = urllib.request.urlopen(NUPKG_URL).read()
    digest = hashlib.sha256(data).hexdigest()
    if digest != NUPKG_SHA256:
        sys.exit("Python package checksum mismatch (%s) - refusing to build." % digest)

    if a.wheel:
        wheel = open(a.wheel, "rb").read()
    else:
        print("Downloading %s" % PYRL_URL)
        wheel = urllib.request.urlopen(PYRL_URL).read()
    digest = hashlib.sha256(wheel).hexdigest()
    if digest != PYRL_SHA256:
        sys.exit("pyreadline3 checksum mismatch (%s) - refusing to build." % digest)

    term = None
    if not a.no_terminal:
        if a.terminal:
            term = open(a.terminal, "rb").read()
        else:
            print("Downloading %s" % WT_URL)
            term = urllib.request.urlopen(WT_URL).read()
        digest = hashlib.sha256(term).hexdigest()
        if digest != WT_SHA256:
            sys.exit("Windows Terminal checksum mismatch (%s) - refusing to build." % digest)

    os.makedirs(a.out, exist_ok=True)
    out = os.path.join(a.out, "dsize-portable-%s.zip" % version)
    tmp = out + ".part"
    import io
    with zipfile.ZipFile(io.BytesIO(data)) as nz, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name in nz.namelist():
            if not name.startswith("tools/") or name.endswith("/") or "__pycache__/" in name:
                continue
            rel = name[len("tools/"):]
            if rel.startswith(SKIP):
                continue
            z.writestr("dsize/python/" + rel, nz.read(name))
        with zipfile.ZipFile(io.BytesIO(wheel)) as wz:
            for name in wz.namelist():
                if name.endswith("/"):
                    continue
                if name.startswith("pyreadline3/") or name.startswith("readline.py") or ".dist-info/" in name:
                    z.writestr("dsize/python/Lib/site-packages/" + name, wz.read(name))
        if term:
            add_terminal(z, term)
        z.write(os.path.join(ROOT, "dsize.py"), "dsize/dsize.py")
        z.write(os.path.join(ROOT, "tools", "bench_scan.py"), "dsize/tools/bench_scan.py")     # 1.11 scan timing
        z.write(os.path.join(ROOT, "docs", "dsize-colours.html"), "dsize/dsize-colours.html")   # 1.12.8 colour chart
        z.write(os.path.join(ROOT, "CHANGELOG.md"), "dsize/CHANGELOG.md")                   # 2.0: what changed
        lic = open(os.path.join(ROOT, "LICENSE"), encoding="utf-8").read().replace("\r\n", "\n")
        z.writestr("dsize/LICENSE.txt", lic.replace("\n", "\r\n"))     # MIT licence (GitHub release)
        win = os.path.join(ROOT, "packaging", "windows")
        for f in sorted(os.listdir(win)):
            text = open(os.path.join(win, f), encoding="utf-8").read().replace("\r\n", "\n")
            z.writestr("dsize/" + f, text.replace("\n", "\r\n"))     # Windows line endings for .cmd/.txt
    os.replace(tmp, out)
    print("Built %s (%.1f MB)" % (out, os.path.getsize(out) / 1048576.0))


if __name__ == "__main__":
    main()
