#!/usr/bin/env python3
"""
Time dsize's scan with 1, 2, 4, 8 and 16 threads on the same folder and check that the runs agree
(sizes of every folder, file counts, type and age tables, file lists).

    python tools/bench_scan.py C:\\Users\\me              all thread counts, each run twice
    python tools/bench_scan.py D:\\ --threads 1 8 --runs 3
    python tools/bench_scan.py --selfcheck               build a test folder that nothing else touches,
                                                         scan it with every thread count, compare, delete it
    python tools/bench_scan.py C:\\Users\\me --versus OLD\\dsize.py
                                                         1.16: this dsize's scan against another dsize.py
                                                         (e.g. 1.15.5), same folder, runs taken in turn
    python tools/bench_scan.py C:\\Users\\me --engines   1.16, Windows: how fast Windows lists the folders
                                                         with Python's os.scandir against one big buffered
                                                         read per folder (GetFileInformationByHandleEx); the
                                                         answer decides whether dsize should switch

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


def load_other(path):
    spec = importlib.util.spec_from_file_location("dsize_other", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def versus(folder, other_path, runs):
    """1.16: this dsize.py against another one (1 thread each), taken in turn so the disk cache treats both alike."""
    other = load_other(other_path)
    for m in (dsize, other):
        m.T.animate = False
    print("%s: this dsize %s against %s (%s), 1 thread, %d runs each" % (
        folder, dsize.VERSION, other_path, getattr(other, "VERSION", "?"), runs))
    times = {"this": [], "other": []}
    sums = {}
    for _ in range(runs):
        for name, m in (("other", other), ("this", dsize)):
            sc = m.Scanner(folder, quiet=True, threads=1)
            t0 = time.perf_counter()
            node = sc.scan()
            times[name].append(time.perf_counter() - t0)
            sums[name] = (sc.scanned_bytes, sc.scanned_files, sc.scanned_dirs)
    print("  %-6s %-8s %s" % ("", "version", "  ".join("run %d" % (i + 1) for i in range(runs))))
    for name, m in (("other", other), ("this", dsize)):
        print("  %-6s %-8s %s" % (name, getattr(m, "VERSION", "?"), "  ".join("%5.2fs" % t for t in times[name])))
    a, b = min(times["other"]), min(times["this"])
    print("  best: %.2fs -> %.2fs = %.2fx" % (a, b, a / b if b else 0))
    print("  totals %s" % ("agree" if sums["this"] == sums["other"] else
                           "differ (%s vs %s) - fine if programs were writing there" % (sums["other"], sums["this"])))
    return 0


def walk_scandir(root):
    """The bare listing: os.scandir per folder, links and junctions not followed (what dsize's scan does)."""
    files = size = dirs = 0
    stack = [root]
    while stack:
        p = stack.pop()
        dirs += 1
        try:
            it = os.scandir(p)
        except OSError:
            continue
        with it:
            for e in it:
                try:
                    st = e.stat(follow_symlinks=False)
                    if getattr(st, "st_file_attributes", 0) & 0x400:
                        continue
                    if e.is_dir(follow_symlinks=False):
                        stack.append(e.path)
                    else:
                        files += 1
                        size += st.st_size
                except OSError:
                    pass
    return files, size, dirs


def walk_bulk(root, bufsize=1 << 18):
    """The same walk with one GetFileInformationByHandleEx(FileFullDirectoryInfo) call per 256 KB of entries,
    parsed with struct (no DirEntry or stat objects). Windows only."""
    import ctypes
    import struct
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                              wintypes.DWORD, wintypes.HANDLE]
    k.CreateFileW.restype = wintypes.HANDLE
    k.GetFileInformationByHandleEx.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k.GetFileInformationByHandleEx.restype = wintypes.BOOL
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    bad = wintypes.HANDLE(-1).value
    buf = ctypes.create_string_buffer(bufsize)
    head = struct.Struct("<I20xq8xq8xIII")       # FILE_FULL_DIR_INFO: next, LastWriteTime, EndOfFile, attrs, name len, EaSize
    files = size = dirs = 0
    stack = [root if root.startswith("\\\\?\\") else "\\\\?\\" + os.path.abspath(root)]
    while stack:
        p = stack.pop()
        dirs += 1
        h = k.CreateFileW(p, 1, 7, None, 3, 0x02000000, None)    # FILE_LIST_DIRECTORY, share all, OPEN_EXISTING, BACKUP
        if h is None or h == bad:
            continue
        try:
            while k.GetFileInformationByHandleEx(h, 14, buf, bufsize):   # FileFullDirectoryInfo
                raw = buf.raw
                off = 0
                while True:
                    nxt, mtime, eof, attrs, nlen, ea = head.unpack_from(raw, off)
                    if attrs & 0x10:
                        if not attrs & 0x400:
                            name = raw[off + 68:off + 68 + nlen].decode("utf-16-le")
                            if name != "." and name != "..":
                                stack.append(p + "\\" + name)
                    elif not attrs & 0x400:
                        files += 1
                        size += eof
                    if not nxt:
                        break
                    off += nxt
        finally:
            k.CloseHandle(h)
    return files, size, dirs


def engines(folder, runs):
    if os.name != "nt":
        print("--engines measures a Windows-only way of listing folders; run it on Windows.")
        return 0
    print("%s: listing engines, %d runs each, taken in turn (bare walks: no dsize bookkeeping)" % (folder, runs))
    t = {"scandir": [], "bulk": []}
    got = {}
    for _ in range(runs):
        for name, fn in (("scandir", walk_scandir), ("bulk", walk_bulk)):
            t0 = time.perf_counter()
            got[name] = fn(folder)
            t[name].append(time.perf_counter() - t0)
    for name in t:
        f, b, d = got[name]
        print("  %-8s %s   %s files, %s folders, %s" % (name, "  ".join("%5.2fs" % x for x in t[name]),
                                                     "{:,}".format(f), "{:,}".format(d), dsize.hs(b)))
    a, b = min(t["scandir"]), min(t["bulk"])
    print("  bulk read is %.2fx the speed of os.scandir%s" % (a / b if b else 0,
          "" if got["scandir"] == got["bulk"] else "  (counts differ a little: folders changing, or names with"
                                                 " odd characters - please report it)"))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("folder", nargs="?")
    ap.add_argument("--threads", type=int, nargs="+", default=[1, 2, 4, 8, 16])
    ap.add_argument("--runs", type=int, default=2)
    ap.add_argument("--selfcheck", action="store_true", help="scan a test folder nothing else touches, then remove it")
    ap.add_argument("--versus", metavar="DSIZE_PY", help="time this dsize against another dsize.py on the same folder")
    ap.add_argument("--engines", action="store_true", help="Windows: os.scandir against a bulk buffered folder read")
    a = ap.parse_args()
    if a.folder and a.versus:
        return versus(a.folder, a.versus, max(a.runs, 3))
    if a.folder and a.engines:
        return engines(a.folder, max(a.runs, 3))
    if a.selfcheck:
        return selfcheck(a.threads, a.runs)
    if not a.folder:
        ap.error("give a folder, or --selfcheck")
    return run(a.folder, a.threads, a.runs)


if __name__ == "__main__":
    sys.exit(main())
