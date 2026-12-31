"""Time the normal delete against  delete fast  on a folder of small test files.

    python tools/bench_delete.py [--files 1000] [--in FOLDER] [--bin]

The test files are made in a new folder, and nothing else is touched. --bin (Windows) also times the Recycle Bin;
the test files stay in it afterwards. dsize's settings and history are kept apart (a temporary data folder).
"""
import argparse
import builtins
import contextlib
import io
import os
import shutil
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import dsize  # noqa: E402


def once(folder, files, line, others):
    root = tempfile.mkdtemp(prefix="dsize_bench_", dir=folder)
    try:
        old = time.time() - 3600
        d = os.path.join(root, "many")
        os.makedirs(d)
        for i in range(files):
            p = os.path.join(d, "test file %05d.txt" % i)
            with open(p, "w") as f:
                f.write("dsize bench %d" % i)
            os.utime(p, (old, old))
        sc = dsize.Scanner(root, quiet=True)
        b = dsize.Browser(sc.scan(), sc)
        # as after scanning a whole drive: long lists of other files in memory
        sc.media = list(getattr(sc, "media", None) or []) + [
            (1, 0, os.path.join(root, "other", "deep", "photo %d.jpg" % i)) for i in range(others)]
        asked = []

        def answer(prompt=""):
            asked.append(time.time())
            return ("DELETE %d" if not line.startswith("perma") else "PERMANENTLY DELETE %d") % files
        real, builtins.input = builtins.input, answer
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                b.onecmd("cd many")
                b.onecmd("ls files all")
                t0 = time.time()
                b.onecmd(line)
            t1 = time.time()
        finally:
            builtins.input = real
        left = len(os.listdir(d))
        print("  %-16s checks %6.2f s   delete %6.2f s   %s" % (
            line, asked[0] - t0 if asked else 0, t1 - asked[0] if asked else 0,
            "all gone" if not left else "%d LEFT" % left))
        return left
    finally:
        shutil.rmtree(root, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--files", type=int, default=1000)
    ap.add_argument("--in", dest="folder", help="where to make the test folder (default: the current folder)")
    ap.add_argument("--others", type=int, default=20000, help="other files in the scan's lists")
    ap.add_argument("--bin", action="store_true", help="Windows: time the Recycle Bin too (the files stay in it)")
    a = ap.parse_args()
    folder = os.path.abspath(a.folder or os.getcwd())
    data = tempfile.mkdtemp(prefix="dsize_bench_data_")
    os.environ["LOCALAPPDATA"] = os.environ["XDG_DATA_HOME"] = os.environ["HOME"] = data
    print("dsize %s, %d small files in %s, %d other files in the scan" % (dsize.VERSION, a.files, folder, a.others))
    try:
        lines = (["delete all", "delete fast all"] if a.bin and dsize.IS_WIN else []) + ["perma all", "perma fast all"]
        return 1 if sum(once(folder, a.files, line, a.others) for line in lines) else 0
    finally:
        shutil.rmtree(data, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
