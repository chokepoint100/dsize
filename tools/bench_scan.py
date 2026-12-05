#!/usr/bin/env python3
"""
Time dsize's scan with 1, 2, 4, 8 and 16 threads on the same folder and check that every run
gives exactly the same totals (sizes of every folder, file counts, type and age tables, file lists).

    python tools/bench_scan.py C:\\Users\\me              all thread counts, each run twice
    python tools/bench_scan.py D:\\ --threads 1 8 --runs 3

Windows can't be told to forget its file cache, so the first run of the first thread count is
usually the slowest (cold) and later runs are warm. Each count runs twice and both times are shown;
compare like with like. Read-only: it only lists folders. Stdlib only.
"""
import argparse
import importlib.util
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("dsize", os.path.join(os.path.dirname(HERE), "dsize.py"))
dsize = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dsize)


def summary(sc, node):
    sizes, stack = {}, [node]
    while stack:
        n = stack.pop()
        sizes[n.path()] = (n.size, n.files, n.own, n.newest)
        stack.extend(n.children.values())
    counts = tuple(getattr(sc, k) for k in dsize._Tally.COUNTS)
    return (sizes, counts, sorted(sc.ext.items()), sorted(sc.age.items()), sorted(sc.big), sorted(sc.media),
            sorted(sc.docs))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("folder")
    ap.add_argument("--threads", type=int, nargs="+", default=[1, 2, 4, 8, 16])
    ap.add_argument("--runs", type=int, default=2)
    a = ap.parse_args()
    info = dsize.disk_info(a.folder)
    print("%s  %s  (auto would pick %d threads)" % (a.folder, dsize.media_label(info), dsize.pick_threads(a.folder)[0]))
    want, base = None, None
    print("%8s  %s" % ("threads", "  ".join("run %d" % (i + 1) for i in range(a.runs))))
    ok = True
    for n in a.threads:
        times = []
        for _ in range(a.runs):
            sc = dsize.Scanner(a.folder, quiet=True, threads=n)
            t0 = time.perf_counter()
            node = sc.scan()
            times.append(time.perf_counter() - t0)
            got = summary(sc, node)
            if want is None:
                want = got
                print("          %s in %s files, %s folders, %d unreadable" % (
                    dsize.hs(sc.scanned_bytes), "{:,}".format(sc.scanned_files), "{:,}".format(sc.scanned_dirs),
                    sc.errors))
            elif got != want:
                ok = False
                print("  !! %d threads gave different totals" % n)
        best = min(times)
        if base is None:
            base = best
        print("%8d  %s   best %.2fx vs %d thread%s" % (n, "  ".join("%5.2fs" % t for t in times), base / best,
                                                     a.threads[0], "" if a.threads[0] == 1 else "s"))
    print("identical totals in every run" if ok else "TOTALS DIFFER - please report")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
