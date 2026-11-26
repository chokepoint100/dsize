#!/usr/bin/env python3
"""
dsize.py - lightweight TreeSize-style disk auditor (read-only, stdlib only).

Usage:
    python dsize.py C:\            scan a drive/folder, then open the browser
    python dsize.py C:\ --load     reopen the last saved scan without rescanning
    python dsize.py C:\ --min 5    keep files >= 5 MB in the file index (default 10)

Inside the browser type 'help'. This tool NEVER deletes or changes anything.
"""
import argparse
import cmd
import csv
import fnmatch
import heapq
import os
import pickle
import shutil
import stat
import sys
import time

REPARSE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
NOW = time.time()
YEAR = 365.25 * 86400
AGE_BUCKETS = [(1, "< 1 year"), (2, "1-2 years"), (3, "2-3 years"), (5, "3-5 years"), (99, "5+ years")]

# ---------- pretty output ----------
if os.name == "nt":
    os.system("")  # enables ANSI colours in Windows terminals
C = {"b": "\033[1m", "c": "\033[36m", "y": "\033[33m", "g": "\033[32m", "r": "\033[31m", "d": "\033[2m", "x": "\033[0m"}


def hs(n):
    """Human-readable size."""
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return ("%.0f %s" if unit == "B" else "%.1f %s") % (n, unit)
        n /= 1024.0


def bar(frac, width=20):
    frac = max(0.0, min(1.0, frac))
    full = int(frac * width)
    return "█" * full + "░" * (width - full)


def age_label(mtime):
    yrs = (NOW - mtime) / YEAR
    for limit, label in AGE_BUCKETS:
        if yrs < limit:
            return label
    return AGE_BUCKETS[-1][1]


# ---------- data model ----------
class Node(object):
    __slots__ = ("name", "parent", "children", "size", "files", "own", "newest")

    def __init__(self, name, parent=None):
        self.name = name
        self.parent = parent
        self.children = {}
        self.size = 0      # total bytes incl. subfolders
        self.files = 0     # total file count incl. subfolders
        self.own = 0       # bytes of files directly in this folder
        self.newest = 0    # newest file mtime in subtree

    def path(self):
        parts, n = [], self
        while n is not None:
            parts.append(n.name)
            n = n.parent
        p = os.sep.join(reversed(parts))
        return p if not p.endswith(":") else p + os.sep


# ---------- scanner ----------
class Scanner(object):
    def __init__(self, root, min_mb=10):
        self.root = os.path.abspath(root)
        self.min_bytes = min_mb * 1024 * 1024
        self.big = []          # list of (size, mtime, path) for files >= min_bytes
        self.ext = {}          # ext -> [bytes, count]
        self.age = {label: [0, 0] for _, label in AGE_BUCKETS}
        self.errors = 0
        self.skipped_links = 0
        self.scanned_bytes = 0
        self.scanned_files = 0
        self.scanned_dirs = 0
        try:
            du = shutil.disk_usage(self.root)
            # if scanning a whole drive, "used" is the best progress target
            self.target = du.used if os.path.splitdrive(self.root)[1] in ("\\", "/", "") else 0
            self.disk = du
        except OSError:
            self.target, self.disk = 0, None
        self.started = self.last_draw = 0

    def progress(self, current, final=False):
        now = time.time()
        if not final and now - self.last_draw < 0.25:
            return
        self.last_draw = now
        el = max(now - self.started, 0.001)
        rate = self.scanned_files / el
        cols = shutil.get_terminal_size((100, 20)).columns
        if self.target:
            frac = self.scanned_bytes / float(self.target)
            eta = (el / frac - el) if 0.02 < frac < 1 else 0
            head = "%s %5.1f%%  %s / %s  ETA %s" % (bar(frac), min(frac, 1) * 100, hs(self.scanned_bytes),
                                                    hs(self.target), time.strftime("%M:%S", time.gmtime(eta)) if eta else "--:--")
        else:
            head = "%s  %s" % ("scanning", hs(self.scanned_bytes))
        line = "%s | %s files %.0f/s | %s" % (head, "{:,}".format(self.scanned_files), rate, current)
        if len(line) > cols - 1:
            line = line[: cols - 4] + "..."
        sys.stdout.write("\r" + line.ljust(cols - 1))
        sys.stdout.flush()

    def scan(self):
        self.started = time.time()
        name = self.root.rstrip("\\/") or self.root
        root = Node(name)
        stack = [(self.root, root)]
        min_b, big, ext, age = self.min_bytes, self.big, self.ext, self.age
        while stack:
            path, node = stack.pop()
            self.scanned_dirs += 1
            try:
                it = os.scandir(path)
            except OSError:
                self.errors += 1
                continue
            with it:
                for e in it:
                    try:
                        st = e.stat(follow_symlinks=False)
                        attrs = getattr(st, "st_file_attributes", 0)
                        if e.is_symlink() or (attrs & REPARSE):
                            self.skipped_links += 1   # junctions/symlinks: avoid double counting
                            continue
                        if e.is_dir(follow_symlinks=False):
                            child = Node(e.name, node)
                            node.children[e.name] = child
                            stack.append((e.path, child))
                        else:
                            sz, mt = st.st_size, st.st_mtime
                            node.own += sz
                            node.files += 1
                            if mt > node.newest:
                                node.newest = mt
                            self.scanned_bytes += sz
                            self.scanned_files += 1
                            x = os.path.splitext(e.name)[1].lower() or "(none)"
                            rec = ext.get(x)
                            if rec is None:
                                ext[x] = [sz, 1]
                            else:
                                rec[0] += sz
                                rec[1] += 1
                            a = age[age_label(mt)]
                            a[0] += sz
                            a[1] += 1
                            if sz >= min_b:
                                big.append((sz, mt, e.path))
                    except OSError:
                        self.errors += 1
            self.progress(path)
        self.progress("finalising...", final=True)
        self._rollup(root)
        self.elapsed = time.time() - self.started
        sys.stdout.write("\n")
        return root

    @staticmethod
    def _rollup(root):
        # post-order without recursion (deep trees would hit recursion limit)
        order, stack = [], [root]
        while stack:
            n = stack.pop()
            order.append(n)
            stack.extend(n.children.values())
        for n in reversed(order):
            n.size += n.own
            if n.parent is not None:
                n.parent.size += n.size
                n.parent.files += n.files
                if n.newest > n.parent.newest:
                    n.parent.newest = n.newest


# ---------- interactive browser ----------
class Browser(cmd.Cmd):
    intro = None

    def __init__(self, root, sc):
        cmd.Cmd.__init__(self)
        self.top_node = self.cur = root
        self.sc = sc
        self.last_list = []
        self.last_rows = (None, [])   # (description, [(type, size, mtime, path)])
        self.set_prompt()

    def set_prompt(self):
        self.prompt = "%s%s%s [%s] > " % (C["c"], self.cur.path(), C["x"], hs(self.cur.size))

    def emptyline(self):
        pass

    # --- navigation ---
    def do_ls(self, arg):
        """ls [n]        list subfolders of current folder by size (default 25)"""
        n = int(arg) if arg.strip().isdigit() else 25
        kids = sorted(self.cur.children.values(), key=lambda k: k.size, reverse=True)
        self.last_list = kids[:n]
        self.remember('ls %s' % self.cur.path(), [('folder', k.size, k.newest, k.path()) for k in self.last_list])
        total = self.cur.size or 1
        print("%s  #   %-10s %6s  %-20s %10s  %-10s  %s%s" % (C["b"], "Size", "%", "", "Files", "Newest", "Name", C["x"]))
        for i, k in enumerate(self.last_list, 1):
            frac = k.size / float(total)
            col = C["r"] if frac > 0.25 else C["y"] if frac > 0.05 else ""
            newest = time.strftime("%Y-%m-%d", time.localtime(k.newest)) if k.newest else "-"
            print("%s%3d  %-10s %5.1f%%  %s %10s  %-10s  %s%s" % (col, i, hs(k.size), frac * 100, bar(frac),
                                                                   "{:,}".format(k.files), newest, k.name, C["x"]))
        if self.cur.own:
            print("%s     %-10s %5.1f%%  (files directly in this folder)%s" % (C["d"], hs(self.cur.own),
                                                                             self.cur.own * 100.0 / total, C["x"]))
        if len(kids) > n:
            print("%s     ... %d more folders (ls %d to see all)%s" % (C["d"], len(kids) - n, len(kids), C["x"]))

    def do_cd(self, arg):
        """cd <#|name|..|/>   enter a folder by list number or name; '..' up, '/' to root"""
        arg = arg.strip().strip('"')
        if arg in ("..", "up"):
            if self.cur.parent:
                self.cur = self.cur.parent
        elif arg in ("/", "\\", "~", "root"):
            self.cur = self.top_node
        elif arg.isdigit() and 0 < int(arg) <= len(self.last_list):
            self.cur = self.last_list[int(arg) - 1]
        else:
            target = self.cur
            for part in [p for p in arg.replace("/", "\\").split("\\") if p]:
                match = target.children.get(part) or next(
                    (v for k, v in target.children.items() if k.lower() == part.lower()), None)
                if match is None:
                    print("No folder '%s' here. Use 'ls' and 'cd <#>'." % part)
                    return
                target = match
            self.cur = target
        self.set_prompt()
        self.do_ls("")

    def do_up(self, arg):
        """up           same as cd .."""
        self.do_cd("..")

    def do_tree(self, arg):
        """tree [depth] [minGB]   folder tree from here (default depth 3, folders >= 1 GB)"""
        a = arg.split()
        depth = int(a[0]) if a and a[0].isdigit() else 3
        min_b = float(a[1]) * 1024 ** 3 if len(a) > 1 else 1024 ** 3

        def walk(n, d, pre):
            kids = [k for k in sorted(n.children.values(), key=lambda k: k.size, reverse=True) if k.size >= min_b]
            for i, k in enumerate(kids):
                last = i == len(kids) - 1
                print("%s%s%s %s%-9s%s %s" % (pre, "└─" if last else "├─", "", C["y"], hs(k.size), C["x"], k.name))
                if d > 1:
                    walk(k, d - 1, pre + ("   " if last else "│  "))
        print("%s%s %s%s" % (C["b"], hs(self.cur.size), self.cur.path(), C["x"]))
        walk(self.cur, depth, "")

    # --- analysis ---
    def _big_here(self):
        base = self.cur.path().rstrip("\\/") + os.sep
        if self.cur is self.top_node:
            return self.sc.big
        return [b for b in self.sc.big if b[2].startswith(base)]

    def do_top(self, arg):
        """top [n]      largest files under current folder (default 30)"""
        n = int(arg) if arg.strip().isdigit() else 30
        rows = heapq.nlargest(n, self._big_here())
        self.remember('top %d in %s' % (n, self.cur.path()), [('file', a, b, c) for a, b, c in rows])
        if not rows:
            print("No files >= %s here (change with --min on startup)." % hs(self.sc.min_bytes))
        for i, (sz, mt, p) in enumerate(rows, 1):
            print("%3d  %s%-10s%s %s  %s" % (i, C["y"], hs(sz), C["x"], time.strftime("%Y-%m-%d", time.localtime(mt)), p))

    def do_old(self, arg):
        """old [years] [n]   largest files not modified for N years under current folder (default 2)"""
        a = arg.split()
        yrs = float(a[0]) if a else 2
        n = int(a[1]) if len(a) > 1 else 30
        cutoff = NOW - yrs * YEAR
        rows = heapq.nlargest(n, [b for b in self._big_here() if b[1] < cutoff])
        tot = sum(b[0] for b in self._big_here() if b[1] < cutoff)
        self.remember('old %g years in %s' % (yrs, self.cur.path()), [('file', a, b, c) for a, b, c in rows])
        print("%sFiles >= %s untouched for %.0f+ years: %s total%s" % (C["b"], hs(self.sc.min_bytes), yrs, hs(tot), C["x"]))
        for i, (sz, mt, p) in enumerate(rows, 1):
            print("%3d  %-10s %s  %s" % (i, hs(sz), time.strftime("%Y-%m-%d", time.localtime(mt)), p))

    def do_find(self, arg):
        """find <pattern>   search big files by wildcard, e.g. find *.iso   find *setup*"""
        pat = arg.strip().lower() or "*"
        if not any(ch in pat for ch in "*?"):
            pat = "*" + pat + "*"
        rows = [b for b in self._big_here() if fnmatch.fnmatch(os.path.basename(b[2]).lower(), pat)]
        rows.sort(reverse=True)
        self.remember('find %s in %s' % (pat, self.cur.path()), [('file', a, b, c) for a, b, c in rows])
        print("%s%d matches, %s total%s" % (C["b"], len(rows), hs(sum(r[0] for r in rows)), C["x"]))
        if len(rows) > 50:
            print('  (showing 50 - use print to save all %d)' % len(rows))
        for sz, mt, p in rows[:50]:
            print("  %-10s %s  %s" % (hs(sz), time.strftime("%Y-%m-%d", time.localtime(mt)), p))

    def do_ext(self, arg):
        """ext [n]      space by file type across the whole scan (default 25)"""
        n = int(arg) if arg.strip().isdigit() else 25
        tot = float(self.sc.scanned_bytes or 1)
        for x, (b, c) in sorted(self.sc.ext.items(), key=lambda kv: kv[1][0], reverse=True)[:n]:
            print("  %-12s %-10s %5.1f%%  %s %10s files" % (x, hs(b), b * 100 / tot, bar(b / tot, 15), "{:,}".format(c)))

    def do_age(self, arg):
        """age          space by last-modified age across the whole scan"""
        tot = float(self.sc.scanned_bytes or 1)
        for _, label in AGE_BUCKETS:
            b, c = self.sc.age[label]
            print("  %-10s %-10s %5.1f%%  %s %10s files" % (label, hs(b), b * 100 / tot, bar(b / tot, 15), "{:,}".format(c)))

    def do_hogs(self, arg):
        """hogs         check well-known space hogs (temp, caches, installers, updates)"""
        checks = [
            ("Windows\\Temp", "Windows temp files - safe via Disk Cleanup"),
            ("Windows\\SoftwareDistribution\\Download", "Windows Update downloads - safe via Disk Cleanup"),
            ("Windows\\Installer", "MSI cache - DO NOT delete manually"),
            ("Windows\\WinSxS", "Component store - shrink only with DISM"),
            ("Windows.old", "Previous Windows install - safe via Disk Cleanup"),
            ("$Recycle.Bin", "Recycle Bin - empty it"),
            ("ProgramData\\Package Cache", "Installer caches - mostly needed for repair/uninstall"),
            ("Windows\\LiveKernelReports", "Crash dumps - safe to remove"),
            ("ProgramData\\Microsoft\\Windows\\WER", "Error reports - safe via Disk Cleanup"),
        ]
        for u in (self.top_node.children.get("Users") or Node("x")).children.values():
            for rel, why in (("AppData\\Local\\Temp", "User temp files - safe"),
                             ("Downloads", "Review manually"),
                             ("AppData\\Local\\Google\\Chrome\\User Data\\Default\\Cache", "Browser cache - safe"),
                             ("AppData\\Local\\Microsoft\\Edge\\User Data\\Default\\Cache", "Browser cache - safe"),
                             ("AppData\\Local\\pip\\cache", "pip cache - safe (pip cache purge)"),
                             ("AppData\\Local\\npm-cache", "npm cache - safe (npm cache clean --force)"),
                             ("AppData\\Local\\NVIDIA\\DXCache", "Shader cache - safe"),
                             ("AppData\\Local\\D3DSCache", "Shader cache - safe"),
                             ("AppData\\Local\\CrashDumps", "Crash dumps - safe")):
                checks.append(("Users\\%s\\%s" % (u.name, rel), why))
        found = []
        for rel, why in checks:
            n = self.top_node
            for part in rel.split("\\"):
                n = n.children.get(part) if n else None
            if n and n.size > 50 * 1024 * 1024:
                found.append((n.size, rel, why))
        for sz, rel, why in sorted(found, reverse=True):
            print("  %s%-10s%s %-60s %s%s%s" % (C["y"], hs(sz), C["x"], rel, C["d"], why, C["x"]))
        if not found:
            print("  Nothing over 50 MB in the usual places.")

    def do_info(self, arg):
        """info         scan summary"""
        sc = self.sc
        if sc.disk:
            print("  Drive: %s total, %s used, %s free (%.0f%% full)" % (hs(sc.disk.total), hs(sc.disk.used), hs(sc.disk.free),
                                                                       sc.disk.used * 100.0 / sc.disk.total))
        print("  Scanned: %s in %s files, %s folders, %.0fs" % (hs(sc.scanned_bytes), "{:,}".format(sc.scanned_files),
                                                                "{:,}".format(sc.scanned_dirs), getattr(sc, "elapsed", 0)))
        if sc.target and sc.target > sc.scanned_bytes:
            print("  %sUnaccounted: %s%s (hidden system files like pagefile/hiberfil, restore points,"
                  " or folders we couldn't read - run as Administrator to reduce)" % (C["y"], hs(sc.target - sc.scanned_bytes), C["x"]))
        print("  Unreadable items: %s, junctions/links skipped: %s" % ("{:,}".format(sc.errors), "{:,}".format(sc.skipped_links)))

    def do_export(self, arg):
        """export [file.csv]   save folder sizes (from here, 4 levels) + big files to CSV"""
        fn = arg.strip() or "dsize_export.csv"
        with open(fn, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["type", "size_bytes", "size", "files", "last_modified", "path"])
            stack = [(self.cur, 0)]
            while stack:
                n, d = stack.pop()
                w.writerow(["folder", n.size, hs(n.size), n.files,
                            time.strftime("%Y-%m-%d", time.localtime(n.newest)) if n.newest else "", n.path()])
                if d < 4:
                    stack.extend((k, d + 1) for k in n.children.values() if k.size > 100 * 1024 * 1024)
            for sz, mt, p in sorted(self._big_here(), reverse=True):
                w.writerow(["file", sz, hs(sz), 1, time.strftime("%Y-%m-%d", time.localtime(mt)), p])
        print("Saved %s" % os.path.abspath(fn))

    def remember(self, desc, rows):
        self.last_rows = (desc, rows)

    def do_print(self, arg):
        """print [name]  save the last ls/top/old/find result to a file and open it
                 e.g.  find *.iso   then   print isos
                 Saved in Documents\\dsize_reports as .csv (opens in Excel) and .txt"""
        desc, rows = self.last_rows
        if not rows:
            print("Nothing to print yet - run ls, top, old or find first.")
            return
        folder = os.path.join(os.path.expanduser("~"), "Documents", "dsize_reports")
        os.makedirs(folder, exist_ok=True)
        name = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in (arg.strip() or desc.split()[0]))
        base = os.path.join(folder, "%s_%s" % (name, time.strftime("%Y%m%d_%H%M%S")))
        total = sum(r[1] for r in rows)
        with open(base + ".csv", "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["#", "type", "size", "size_bytes", "last_modified", "folder", "name", "full_path"])
            for i, (t, sz, mt, p) in enumerate(rows, 1):
                w.writerow([i, t, hs(sz), sz, time.strftime("%Y-%m-%d", time.localtime(mt)) if mt else "",
                            os.path.dirname(p.rstrip("\\/")), os.path.basename(p.rstrip("\\/")), p])
        with open(base + ".txt", "w", encoding="utf-8") as f:
            f.write("dsize report: %s\nCreated: %s\nItems: %d   Total: %s\n" % (desc, time.strftime("%Y-%m-%d %H:%M"), len(rows), hs(total)))
            f.write("Tick [x] what you decide to remove, then delete it yourself in Explorer.\n\n")
            for i, (t, sz, mt, p) in enumerate(rows, 1):
                f.write("[ ] %4d  %-10s %s  %s\n" % (i, hs(sz), time.strftime("%Y-%m-%d", time.localtime(mt)) if mt else "          ", p))
        print("Saved %d items (%s):\n  %s.csv\n  %s.txt" % (len(rows), hs(total), base, base))
        if os.name == "nt":
            try:
                os.startfile(base + ".txt")
            except OSError:
                pass

    def do_open(self, arg):
        """open         open current folder in Explorer (to review/delete yourself)"""
        if os.name == "nt":
            os.startfile(self.cur.path())
        else:
            print(self.cur.path())

    def do_quit(self, arg):
        """quit         exit"""
        return True

    do_exit = do_q = do_quit

    def do_help(self, arg):
        if arg:
            return cmd.Cmd.do_help(self, arg)
        print(__doc__.split("Inside")[0].strip().splitlines()[0])
        print("%sNavigate%s  ls [n] | cd <#|name|..|/> | up | tree [depth] [minGB] | open" % (C["b"], C["x"]))
        print("%sAnalyse %s  top [n] | old [years] [n] | find <pattern> | ext | age | hogs | info" % (C["b"], C["x"]))
        print("%sOther   %s  print [name] (save last result) | export [file.csv] | quit       (help <command> for details)" % (C["b"], C["x"]))
        print("%sRead-only: nothing is ever deleted by this tool.%s" % (C["d"], C["x"]))


def cache_path(root):
    tag = "".join(ch if ch.isalnum() else "_" for ch in os.path.abspath(root)).strip("_") or "root"
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "dsize")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "scan_%s.pkl" % tag)


def main():
    ap = argparse.ArgumentParser(description="Lightweight TreeSize-style disk auditor (read-only).")
    ap.add_argument("path", nargs="?", default="C:\\" if os.name == "nt" else "/")
    ap.add_argument("--load", action="store_true", help="reuse the last saved scan of this path")
    ap.add_argument("--min", type=float, default=10, help="index files >= this many MB (default 10)")
    a = ap.parse_args()

    sys.setrecursionlimit(10000)
    cp = cache_path(a.path)
    if a.load and os.path.exists(cp):
        with open(cp, "rb") as f:
            root, sc = pickle.load(f)
        print("Loaded scan from %s" % time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(cp))))
    else:
        if os.name == "nt":
            try:
                import ctypes
                if not ctypes.windll.shell32.IsUserAnAdmin():
                    print("%sTip: run the terminal as Administrator for a complete scan.%s" % (C["y"], C["x"]))
            except Exception:
                pass
        print("Scanning %s  (read-only, Ctrl+C to stop)" % os.path.abspath(a.path))
        sc = Scanner(a.path, a.min)
        try:
            root = sc.scan()
        except KeyboardInterrupt:
            print("\nStopped.")
            return
        try:
            with open(cp, "wb") as f:
                pickle.dump((root, sc), f, protocol=pickle.HIGHEST_PROTOCOL)
        except Exception as ex:
            print("(could not save scan cache: %s)" % ex)
    b = Browser(root, sc)
    print()
    b.do_info("")
    print("\nType 'help' for commands.\n")
    b.do_ls("")
    try:
        b.cmdloop()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
