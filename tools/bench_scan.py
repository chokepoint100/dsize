#!/usr/bin/env python3
"""
Time dsize's scan with 1, 2, 4, 8 and 16 threads on the same folder and check that the runs agree
(sizes of every folder, file counts, type and age tables, file lists).

    python tools/bench_scan.py C:\\Users\\me              all thread counts, each run twice
    python tools/bench_scan.py D:\\ --threads 1 8 --runs 3
    python tools/bench_scan.py --selfcheck               build a test folder that nothing else touches,
                                                         scan it with every thread count, compare, delete it

A folder that is in use (a user profile, Temp, browser caches) changes between runs, so its totals can
differ even between two runs with the same thread count. 1.12: the tool now runs the first thread count
once more at the end; when that control run also differs, it says the folder changed (not a threading
problem) and names a few folders that changed. --selfcheck proves the thread counts agree on a folder
that can't change.

Windows can't be told to forget its file cache, so the first run of the first thread count is
usually the slowest (cold) and later runs are warm. Each count runs twice and both times are shown;
compare like with like. Read-only, except --selfcheck, which writes and then removes its own temp folder.
Stdlib only.
"""
import argparse
import importlib.util
import os
import random
import shutil
import sys
import tempfile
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


def differences(a, b, n=3):
    """A few folders whose own files differ between two summaries (deepest first), and how many differ."""
    sa, sb = a[0], b[0]
    diff = [p for p in set(sa) | set(sb) if sa.get(p) != sb.get(p)]
    own = [p for p in diff if p not in sa or p not in sb or sa[p][2:] != sb[p][2:]]
    pick = sorted(own or diff, key=lambda p: (-p.count(os.sep), p))[:n]
    return pick, len(own or diff)


def make_static_tree(base, folders=400, files=4000, seed=12):
    """A test folder nothing else writes to: nested folders, files of mixed sizes, types and dates."""
    rnd = random.Random(seed)
    dirs = [base]
    for i in range(folders):
        d = os.path.join(rnd.choice(dirs), "d%03d" % i)
        os.makedirs(d, exist_ok=True)
        dirs.append(d)
    exts = [".txt", ".jpg", ".mp4", ".pdf", ".bin", ".docx", ".mp3", ""]
    now = time.time()
    for i in range(files):
        p = os.path.join(rnd.choice(dirs), "f%05d%s" % (i, rnd.choice(exts)))
        size = rnd.choice([0, 10, 500, 4096, 70000, 200000, 1200000])
        with open(p, "wb") as f:
            f.write(b"x" * size)
        t = now - rnd.randint(0, 8 * 365) * 86400
        os.utime(p, (t, t))
    return base


def run(folder, threads, runs, min_mb=10):
    info = dsize.disk_info(folder)
    print("%s  %s  (auto would pick %d threads)" % (folder, dsize.media_label(info), dsize.pick_threads(folder)[0]))
    print("%8s  %s" % ("threads", "  ".join("run %d" % (i + 1) for i in range(runs))))
    want, base, bad, unsteady = None, None, [], None
    for n in threads:
        times, mine = [], []
        for _ in range(runs):
            sc = dsize.Scanner(folder, min_mb=min_mb, quiet=True, threads=n)
            t0 = time.perf_counter()
            node = sc.scan()
            times.append(time.perf_counter() - t0)
            got = summary(sc, node)
            if mine and got != mine[0] and unsteady is None:
                unsteady = (mine[0], got)     # two runs with the same thread count disagree: the folder changed
            mine.append(got)
            if want is None:
                want = got
                print("          %s in %s files, %s folders, %d unreadable" % (
                    dsize.hs(sc.scanned_bytes), "{:,}".format(sc.scanned_files), "{:,}".format(sc.scanned_dirs),
                    sc.errors))
            elif got != want:
                bad.append((n, got))
        best = min(times)
        if base is None:
            base = best
        print("%8d  %s   best %.2fx vs %d thread%s%s" % (
            n, "  ".join("%5.2fs" % t for t in times), base / best, threads[0], "" if threads[0] == 1 else "s",
            "   (totals differ from the first run)" if any(b[0] == n for b in bad) else ""))
    if not bad:
        print("identical totals in every run")
        return 0
    # control run: the first thread count again. If it differs too, the folder itself changed.
    sc = dsize.Scanner(folder, min_mb=min_mb, quiet=True, threads=threads[0])
    control = summary(sc, sc.scan())
    if control != want or unsteady:
        where, count = differences(*unsteady) if unsteady else differences(want, control)
        print("The folder changed while the test ran: two runs with the same thread count differ too,")
        print("so programs were writing files there (normal for a user profile, Temp or browser caches).")
        print("That is not a threading problem. %d folder%s changed, for example:" % (count, "" if count == 1 else "s"))
        for p in where:
            print("    %s" % p)
        print("To check threads on a folder that can't change:  %s --selfcheck" % (
            "python\\python.exe tools\\bench_scan.py" if os.name == "nt" else "python3 tools/bench_scan.py"))
        return 0
    where, count = differences(want, bad[0][1])
    print("TOTALS DIFFER between thread counts while the folder stayed the same - please report.")
    print("%d folder%s differ, for example:" % (count, "" if count == 1 else "s"))
    for p in where:
        print("    %s" % p)
    return 1


def selfcheck(threads, runs):
    tmp = tempfile.mkdtemp(prefix="dsize_selfcheck_")
    try:
        print("Building a test folder in %s ..." % tmp)
        make_static_tree(tmp)
        rc = run(tmp, threads, runs, min_mb=1)
        print("self-check %s" % ("passed: every thread count gives the same totals" if rc == 0 else "FAILED"))
        return rc
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        print("test folder removed" if not os.path.exists(tmp) else "could not remove %s - delete it by hand" % tmp)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("folder", nargs="?")
    ap.add_argument("--threads", type=int, nargs="+", default=[1, 2, 4, 8, 16])
    ap.add_argument("--runs", type=int, default=2)
    ap.add_argument("--selfcheck", action="store_true", help="scan a test folder nothing else touches, then remove it")
    a = ap.parse_args()
    if a.selfcheck:
        return selfcheck(a.threads, a.runs)
    if not a.folder:
        ap.error("give a folder, or --selfcheck")
    return run(a.folder, a.threads, a.runs)


if __name__ == "__main__":
    sys.exit(main())
