"""Time the checked copy against  copy ... fast  with big test files, and show where the time of the checked copy goes.

    python tools/bench_copy.py [--files 3] [--mb 300] [--from FOLDER] [--to FOLDER]

The test files are made in a new folder and deleted afterwards; nothing else is touched. Use --from and --to for two
drives. Files that fit in memory are often still there when the check reads them back; files bigger than that are not.
"""
import argparse
import os
import shutil
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import dsize  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--files", type=int, default=3)
    ap.add_argument("--mb", type=int, default=300)
    ap.add_argument("--from", dest="src", default=None)
    ap.add_argument("--to", dest="dst", default=None)
    a = ap.parse_args()
    src = tempfile.mkdtemp(prefix="dsize_bench_", dir=a.src)
    dst = tempfile.mkdtemp(prefix="dsize_bench_", dir=a.dst or a.src)
    try:
        names = ["test %d.bin" % i for i in range(a.files)]
        for n in names:
            with open(os.path.join(src, n), "wb") as f:
                for _ in range(a.mb):
                    f.write(os.urandom(1 << 20))
        for turn in ("warm up", "checked", "fast", "checked", "fast"):
            dsize.COPY_CLOCK = clock = dsize.CopyClock()
            t0 = time.time()
            for n in names:
                dsize.copy_verified(os.path.join(src, n), os.path.join(dst, n), fast=turn == "fast")
            took = time.time() - t0
            share = clock.share()
            if turn != "warm up":
                print("  %-8s %6.2f s%s" % (turn, took, "" if share is None else
                                            "   (fast would save about %d%% of it)" % round(share * 100)))
            for n in names:
                os.remove(os.path.join(dst, n))
    finally:
        shutil.rmtree(src, ignore_errors=True)
        shutil.rmtree(dst, ignore_errors=True)


if __name__ == "__main__":
    main()
