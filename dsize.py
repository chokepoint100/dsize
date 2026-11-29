#!/usr/bin/env python3
r"""
dsize.py - lightweight TreeSize-style disk auditor (stdlib only, Python 3.9+).

Usage:
    python dsize.py                pick drive(s) from a list of connected drives
    python dsize.py C:\            scan a drive/folder, then open the browser
    python dsize.py C:\ D:\        scan several drives (switch with 'drive D')
    python dsize.py C:\ --load     reopen the last saved scan without rescanning
    python dsize.py C:\ --min 5    keep files >= 5 MB in the file index (default 10)

Inside the browser type 'help'. Scanning is read-only. Files are only moved or
deleted by the 'move' and 'delete' commands, after you type a confirmation.
"""
import argparse
import cmd
import collections
import csv
import fnmatch
import glob
import hashlib
import heapq
import json
import os
import pickle
import re
import shutil
import stat
import struct as _st
import sys
import time

VERSION = "1.9"
IS_WIN = os.name == "nt"
NOW = time.time()
YEAR = 365.25 * 86400
DiskUsage = collections.namedtuple("DiskUsage", "total used free")   # shutil's own type can't be pickled
AGE_BUCKETS = [(1, "< 1 year"), (2, "1-2 years"), (3, "2-3 years"), (5, "3-5 years"), (99, "5+ years")]

# Windows file attributes and reparse tags
REPARSE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
ATTR_SYSTEM = 0x4
ATTR_SPARSE = 0x200
ATTR_COMPRESSED = 0x800
ATTR_OFFLINE = 0x1000
ATTR_RECALL_ON_DATA = 0x400000           # OneDrive "online-only" files
CLOUD_ATTRS = ATTR_OFFLINE | ATTR_RECALL_ON_DATA
TAG_MOUNT_POINT = 0xA0000003             # junctions and mounted volumes
TAG_SYMLINK = 0xA000000C
TAG_WOF = 0x80000017                     # CompactOS / WOF-compressed files

# Multimedia file types (the scan indexes these from MEDIA_MIN bytes up, for the 'media' command)
MEDIA_TYPES = {
    "video": ".mp4 .m4v .mkv .avi .mov .wmv .flv .webm .mpg .mpeg .m2ts .mts .ts .3gp .3g2 .vob .ogv .divx"
             " .rm .rmvb .asf .f4v",
    "audio": ".mp3 .m4a .m4b .aac .wav .flac .ogg .oga .opus .wma .aiff .aif .alac .ape .mid .midi .amr .ac3 .dts",
    "image": ".jpg .jpeg .jfif .png .gif .bmp .tif .tiff .webp .heic .heif .avif .psd .raw .dng .cr2 .cr3 .nef"
             " .nrw .arw .orf .rw2 .raf .srw .pef",
}
MEDIA_EXT = {x: kind for kind, exts in MEDIA_TYPES.items() for x in exts.split()}
MEDIA_MIN = 100 * 1024          # skip icons/thumbnails
MEDIA_WORDS = {"video": "video", "videos": "video", "movie": "video", "movies": "video",
               "audio": "audio", "music": "audio", "song": "audio", "songs": "audio",
               "image": "image", "images": "image", "photo": "image", "photos": "image", "picture": "image",
               "pictures": "image", "pics": "image"}
APP_TOP = {"windows", "program files", "program files (x86)", "programdata", "$recycle.bin",
           "system volume information", "windows.old", "$windows.~bt", "$windows.~ws"}
RUNNABLE = {".exe", ".com", ".bat", ".cmd", ".ps1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".msi", ".msp",
            ".scr", ".pif", ".lnk", ".hta", ".cpl", ".reg", ".jar", ".url", ".appref-ms"}


def media_kind(path):
    return MEDIA_EXT.get(os.path.splitext(path)[1].lower())


def in_app_folder(path):
    """True for program/system folders and AppData (game assets, caches, app icons)."""
    parts = [x for x in os.path.splitdrive(path.lower())[1].replace("/", "\\").split("\\") if x]
    return bool(parts) and (parts[0] in APP_TOP or "appdata" in parts[:-1])


def parse_size(tok):
    """'50MB', '1.5gb', '500k', '>100MB' -> bytes, or None if not a size."""
    t = tok.lower().lstrip(">=+")
    for unit, mult in (("tb", 1024 ** 4), ("gb", 1024 ** 3), ("mb", 1024 ** 2), ("kb", 1024),
                       ("t", 1024 ** 4), ("g", 1024 ** 3), ("m", 1024 ** 2), ("k", 1024)):
        if t.endswith(unit):
            try:
                return float(t[: -len(unit)]) * mult
            except ValueError:
                return None
    return None


DIVE_RE = re.compile(r"^\s*(\d+|\.\.)(\s*[,\s]\s*(\d+|\.\.))+\s*$")   # cd 1,1,3  /  cd ..,2

# ---------- pretty output ----------
if IS_WIN:
    os.system("")  # enables ANSI colours in Windows terminals
try:
    sys.stdout.reconfigure(errors="replace")   # never crash on characters the console/pipe can't show
except Exception:
    pass
C = {"b": "\033[1m", "c": "\033[36m", "y": "\033[33m", "g": "\033[32m", "r": "\033[31m", "d": "\033[2m", "x": "\033[0m"}


def hs(n):
    """Human-readable size."""
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return ("%.0f %s" if unit == "B" else "%.1f %s") % (n, unit)
        n /= 1024.0


def hsd(n):
    """Signed size for differences."""
    return ("+" if n > 0 else "-" if n < 0 else " ") + hs(abs(n))


def fd(mt, empty=""):
    """Safe date: Windows localtime() fails on dates before 1970 or after 3000."""
    if not mt:
        return empty
    try:
        return time.strftime("%Y-%m-%d", time.localtime(mt))
    except (OSError, OverflowError, ValueError):
        return "????-??-??"


def hms(sec):
    sec = int(sec)
    h, r = divmod(sec, 3600)
    m, s = divmod(r, 60)
    return "%d:%02d:%02d" % (h, m, s) if h else "%02d:%02d" % (m, s)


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


# ---------- paths ----------
def lp(p):
    """Long-path form (\\\\?\\) so Windows APIs accept paths over 260 characters."""
    if not IS_WIN or p.startswith("\\\\?\\"):
        return p
    p = os.path.abspath(p)
    if p.startswith("\\\\"):
        return "\\\\?\\UNC\\" + p[2:]
    return "\\\\?\\" + p


def disp(p):
    """Strip the long-path prefix for display."""
    if p.startswith("\\\\?\\UNC\\"):
        return "\\\\" + p[8:]
    if p.startswith("\\\\?\\"):
        return p[4:]
    return p


def norm_root(p):
    p = p.strip().strip('"')          # Windows turns "D:\My Stuff\" into D:\My Stuff"
    if IS_WIN and len(p) == 2 and p[1] == ":":
        p += "\\"                     # "D:" would mean "current folder on D:"
    return os.path.abspath(p)


def documents_dir():
    """Real Documents folder (it moves to OneDrive\\Documents when OneDrive backs it up)."""
    if IS_WIN:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
                d = os.path.expandvars(winreg.QueryValueEx(k, "Personal")[0])
            if os.path.isdir(d):
                return d
        except Exception:
            pass
    return os.path.join(os.path.expanduser("~"), "Documents")


def reports_dir():
    d = os.path.join(documents_dir(), "dsize_reports")
    os.makedirs(d, exist_ok=True)
    return d


def data_dir():
    d = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "dsize")
    os.makedirs(d, exist_ok=True)
    return d


_elevated = None


def is_elevated():
    global _elevated
    if _elevated is None:
        _elevated = False
        if IS_WIN:
            try:
                import ctypes
                _elevated = bool(ctypes.windll.shell32.IsUserAnAdmin())
            except Exception:
                pass
    return _elevated


def launch(p):
    """Open a file/folder with its default app. Returns None or an error text.
    From an Administrator window, Windows silently refuses to start Store apps (Photos,
    Media Player, ...), so the file is handed to Explorer, which opens it as you."""
    if not IS_WIN:
        return "opening files is only supported on Windows (%s)" % p
    try:
        if is_elevated():
            import subprocess
            subprocess.Popen(["explorer.exe", disp(p)])
        else:
            os.startfile(disp(p))
        return None
    except OSError as ex:
        return str(ex)


def log_action(action, size, path, result):
    try:
        with open(os.path.join(data_dir(), "actions.log"), "a", encoding="utf-8") as f:
            f.write("%s\t%s\t%d\t%s\t%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), action, size, path, result))
    except OSError:
        pass


_gcfs = None


def disk_size(path, fallback):
    """Real on-disk size of a compressed/sparse file (GetCompressedFileSizeW)."""
    global _gcfs
    if not IS_WIN or _gcfs is False:
        return fallback
    try:
        if _gcfs is None:
            import ctypes
            from ctypes import wintypes
            f = ctypes.WinDLL("kernel32", use_last_error=True).GetCompressedFileSizeW
            f.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD)]
            f.restype = wintypes.DWORD
            _gcfs = (ctypes, wintypes, f)
        ctypes, wintypes, f = _gcfs
        hi = wintypes.DWORD(0)
        lo = f(path, ctypes.byref(hi))
        if lo == 0xFFFFFFFF and ctypes.get_last_error():
            return fallback
        return (hi.value << 32) + lo
    except Exception:
        _gcfs = False
        return fallback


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
        parts.reverse()
        head = parts[0]
        if len(parts) == 1:
            return head + os.sep if head.endswith(":") else head
        if not head.endswith(("\\", "/")):
            head += os.sep
        return head + os.sep.join(parts[1:])


def child_ci(node, name):
    """Child folder by name, ignoring case (Windows names are case-insensitive)."""
    if node is None:
        return None
    hit = node.children.get(name)
    if hit is None:
        low = name.lower()
        hit = next((v for k, v in node.children.items() if k.lower() == low), None)
    return hit


def find_node(top, p):
    """Node for an absolute path inside the scanned tree, or None."""
    p = os.path.normcase(os.path.normpath(p)).rstrip("\\/")
    rootp = os.path.normcase(top.path()).rstrip("\\/")
    if p == rootp:
        return top
    if not p.startswith(rootp + os.sep):
        return None
    n = top
    for part in p[len(rootp) + 1:].split(os.sep):
        n = child_ci(n, part)
        if n is None:
            return None
    return n


# ---------- scanner ----------
class Scanner(object):
    def __init__(self, root, min_mb=10, quiet=False):
        self.root = norm_root(root)
        self.quiet = quiet                          # no progress line (used for safety re-checks)
        self.min_mb = min_mb
        self.min_bytes = min_mb * 1024 * 1024
        self.big = []          # list of (size, mtime, path) for files >= min_bytes
        self.ext = {}          # ext -> [bytes, count]
        self.age = {label: [0, 0] for _, label in AGE_BUCKETS}
        self.errors = 0
        self.skipped_links = 0
        self.scanned_bytes = 0
        self.scanned_files = 0
        self.scanned_dirs = 0
        self.cloud_bytes = self.cloud_files = 0     # online-only files: no local space
        self.hardlink_bytes = 0                     # WinSxS files shared with System32
        self.compress_saved = 0                     # logical minus on-disk size
        self.changes = []                           # (action, size, path) done after the scan
        self.media = []                             # (size, mtime, path) for media files >= MEDIA_MIN
        self.docs = []                              # (size, mtime, path) for documents (any size > 0)
        self.scanned_at = time.time()
        try:
            du = DiskUsage(*shutil.disk_usage(self.root))
            # if scanning a whole drive, "used" is the best progress target
            self.target = du.used if os.path.splitdrive(self.root)[1] in ("\\", "/", "") else 0
            self.disk = du
        except OSError:
            self.target, self.disk = 0, None
        self.started = self.last_draw = 0

    def progress(self, current, final=False):
        if getattr(self, "quiet", False):
            return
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
                                                    hs(self.target), hms(eta) if eta else "--:--")
        else:
            head = "%s  %s" % ("scanning", hs(self.scanned_bytes))
        line = "%s | %s files %.0f/s | %s" % (head, "{:,}".format(self.scanned_files), rate, current)
        if len(line) > cols - 1:
            line = line[: cols - 4] + "..."
        sys.stdout.write("\r" + line.ljust(cols - 1))
        sys.stdout.flush()

    @staticmethod
    def is_link(e, attrs, tag):
        """Symlinks and junctions are skipped (no double counting). Other reparse
        points - OneDrive files, dedup, CompactOS - are real data and are counted."""
        if e.is_symlink():
            return True
        if not attrs & REPARSE:
            return False
        if not tag:                      # no tag info available: only skip folders
            return e.is_dir(follow_symlinks=False)
        return tag in (TAG_MOUNT_POINT, TAG_SYMLINK)

    def scan(self):
        self.started = time.time()
        name = self.root.rstrip("\\/") or self.root
        root = Node(name)
        winsxs = os.path.normcase(os.path.join(os.environ.get("SystemRoot", "C:\\Windows"), "WinSxS")) if IS_WIN else None
        stack = [(lp(self.root), root, False)]
        min_b, big, ext, age, media, docs = self.min_bytes, self.big, self.ext, self.age, self.media, self.docs
        while stack:
            path, node, hardlinks = stack.pop()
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
                        tag = getattr(st, "st_reparse_tag", None)
                        if self.is_link(e, attrs, tag):
                            self.skipped_links += 1
                            continue
                        if e.is_dir(follow_symlinks=False):
                            child = Node(e.name, node)
                            node.children[e.name] = child
                            hl = hardlinks or (winsxs is not None and os.path.normcase(disp(e.path)) == winsxs)
                            stack.append((e.path, child, hl))
                            continue
                        sz, mt = st.st_size, st.st_mtime
                        if attrs & CLOUD_ATTRS:
                            self.cloud_bytes += sz
                            self.cloud_files += 1
                            continue
                        if attrs & (ATTR_SPARSE | ATTR_COMPRESSED) or tag == TAG_WOF:
                            real = disk_size(e.path, sz)
                            if real < sz:
                                self.compress_saved += sz - real
                                sz = real
                        if hardlinks:
                            # WinSxS: files hard-linked into System32 are counted once, there
                            try:
                                if os.lstat(e.path).st_nlink > 1:
                                    self.hardlink_bytes += sz
                                    continue
                            except OSError:
                                pass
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
                            big.append((sz, mt, disp(e.path)))
                            if x in MEDIA_EXT:
                                media.append(big[-1])
                        elif x in MEDIA_EXT and sz >= MEDIA_MIN:
                            media.append((sz, mt, disp(e.path)))
                        if x in DOC_EXT and sz > 0:
                            docs.append((sz, mt, disp(e.path)))
                    except OSError:
                        self.errors += 1
            self.progress(disp(path))
        self.progress("finalising...", final=True)
        self._rollup(root)
        self.elapsed = time.time() - self.started
        if not self.quiet:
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


# ---------- safety rules for move/delete ----------
WIN_TOP_BLOCK = {
    "windows": "Windows system folder",
    "program files": "installed programs - uninstall via Settings > Apps",
    "program files (x86)": "installed programs - uninstall via Settings > Apps",
    "windows.old": "previous Windows - remove via Disk Cleanup",
    "$recycle.bin": "Recycle Bin - empty it instead",
    "system volume information": "restore points - manage in System Protection",
    "recovery": "recovery partition files",
    "boot": "boot files",
    "$winreagent": "Windows update files",
    "$windows.~bt": "Windows upgrade files - remove via Disk Cleanup",
    "$windows.~ws": "Windows upgrade files - remove via Disk Cleanup",
    "pagefile.sys": "page file - change in System > Advanced > Performance",
    "hiberfil.sys": "hibernation file - use: powercfg /h off",
    "swapfile.sys": "swap file - managed by Windows",
    "bootmgr": "boot file",
}
USER_DIR_BLOCK = {"appdata", "appdata\\local", "appdata\\roaming", "appdata\\locallow", "documents", "desktop",
                  "downloads", "pictures", "music", "videos", "onedrive", "favorites", "contacts", "saved games"}
UNIX_BLOCK = {"bin", "boot", "dev", "etc", "lib", "lib64", "proc", "sbin", "sys", "usr", "var"}


def protected_reason(path):
    """Why a path must never be moved/deleted by dsize, or None if allowed."""
    p = os.path.normcase(os.path.abspath(disp(path))).rstrip("\\/")
    drive, rest = os.path.splitdrive(p)
    parts = [x for x in rest.split(os.sep) if x]
    if not parts:
        return "drive root"
    if IS_WIN:
        first = parts[0]
        if first in WIN_TOP_BLOCK:
            return WIN_TOP_BLOCK[first]
        if first == "programdata" and (len(parts) == 1 or parts[1] in ("microsoft", "package cache", "regid.1991-06.com.microsoft")):
            return "shared Windows/installer data - use Disk Cleanup or the program's uninstaller"
        if first == "users":
            if len(parts) <= 2:
                return "user profile folder"
            if "\\".join(parts[2:]) in USER_DIR_BLOCK:
                return "a main user folder - pick items inside it instead"
            if parts[2:4] == ["appdata", "local"] and len(parts) >= 5 and parts[4] == "microsoft" and len(parts) <= 6:
                return "Windows app data"
        try:
            if os.lstat(lp(p)).st_file_attributes & ATTR_SYSTEM:
                return "marked as a system file"
        except (OSError, AttributeError):
            pass
    else:
        if parts[0] in UNIX_BLOCK or (parts[0] == "home" and len(parts) <= 2):
            return "system or home folder"
    here = os.path.normcase(os.path.dirname(os.path.abspath(sys.argv[0] or __file__)))
    if here == p or here.startswith(p + os.sep):
        return "dsize's own folder"
    return None


# ---------- cloud-synced folders and drives without a Recycle Bin ----------
ATTR_RECALL_ON_OPEN = 0x40000
ATTR_PINNED = 0x80000
ATTR_UNPINNED = 0x100000
CLOUD_PROVIDER_ATTRS = ATTR_OFFLINE | ATTR_RECALL_ON_OPEN | ATTR_PINNED | ATTR_UNPINNED | ATTR_RECALL_ON_DATA
CLOUD_FOLDER_NAMES = {"google drive": "Google Drive", "icloud drive": "iCloud Drive", "iclouddrive": "iCloud Drive",
                      "nextcloud": "Nextcloud", "pcloud drive": "pCloud"}
_cloud_roots = None
_cloud_labels = {}


def cloud_roots():
    """[(normcased folder, service)] for sync folders this user has set up (OneDrive, Dropbox, Box)."""
    global _cloud_roots
    if _cloud_roots is not None:
        return _cloud_roots
    roots = []
    for var in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        if os.environ.get(var):
            roots.append((os.environ[var], "OneDrive"))
    if IS_WIN:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\OneDrive\Accounts") as k:
                for i in range(winreg.QueryInfoKey(k)[0]):
                    try:
                        with winreg.OpenKey(k, winreg.EnumKey(k, i)) as sub:
                            roots.append((winreg.QueryValueEx(sub, "UserFolder")[0], "OneDrive"))
                    except OSError:
                        pass
        except OSError:
            pass
    for base in (os.environ.get("APPDATA"), os.environ.get("LOCALAPPDATA")):
        if not base:
            continue
        try:
            with open(os.path.join(base, "Dropbox", "info.json"), encoding="utf-8") as f:
                for v in json.load(f).values():
                    if isinstance(v, dict) and v.get("path"):
                        roots.append((v["path"], "Dropbox"))
        except (OSError, ValueError, AttributeError):
            pass
    box = os.path.join(os.path.expanduser("~"), "Box")
    if IS_WIN and os.path.isdir(box):
        roots.append((box, "Box"))
    _cloud_roots = [(os.path.normcase(os.path.abspath(r)).rstrip("\\/"), name) for r, name in roots if r]
    return _cloud_roots


def _volume_label(drive):
    if drive not in _cloud_labels:
        label = ""
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(261)
            if ctypes.windll.kernel32.GetVolumeInformationW(drive + "\\", buf, 261, None, None, None, None, 0):
                label = buf.value
        except Exception:
            pass
        _cloud_labels[drive] = label
    return _cloud_labels[drive]


def cloud_service(path):
    """Name of the sync service if path is inside a cloud-synced folder (deleting it there also deletes
    it in the cloud and on every synced device), else None."""
    p = os.path.normcase(os.path.abspath(disp(path))).rstrip("\\/")
    for root, name in cloud_roots():
        if p == root or p.startswith(root + os.sep):
            return name
    drive, rest = os.path.splitdrive(p)
    parts = [x.lower() for x in rest.replace("\\", "/").split("/") if x]
    for i, x in enumerate(parts):
        if x.startswith("onedrive"):
            return "OneDrive"
        if x == "dropbox" or x.startswith("dropbox ("):
            return "Dropbox"
        if x in CLOUD_FOLDER_NAMES:
            return CLOUD_FOLDER_NAMES[x]
        if x == "my drive" and i == 0:
            return "Google Drive"
    if IS_WIN:
        if drive and "google drive" in _volume_label(drive).lower():
            return "Google Drive"
        try:
            if os.lstat(lp(p)).st_file_attributes & CLOUD_PROVIDER_ATTRS:
                return "a cloud sync service"
        except (OSError, AttributeError):
            pass
    return None


def no_recycle_bin(path):
    """Why Windows has no Recycle Bin for this item (USB stick, network drive), or None."""
    if not IS_WIN:
        return None
    p = disp(os.path.abspath(disp(path)))
    if p.startswith("\\\\"):
        return "network location"
    try:
        import ctypes
        t = ctypes.windll.kernel32.GetDriveTypeW(os.path.splitdrive(p)[0] + "\\")
    except Exception:
        return None
    return {2: "USB stick / memory card", 4: "network drive", 6: "RAM disk"}.get(t)


def _retry_writable(func, path, *_):
    """rmtree error handler: clear the read-only flag and try once more."""
    os.chmod(path, stat.S_IWRITE)
    func(path)


def remove_path(p):
    """Permanently delete a file or folder (read-only items too). Returns None or an error text."""
    target = lp(p)
    is_dir = os.path.isdir(target) and not os.path.islink(target)
    try:
        if is_dir:
            if sys.version_info >= (3, 12):
                shutil.rmtree(target, onexc=_retry_writable)
            else:
                shutil.rmtree(target, onerror=_retry_writable)
        else:
            try:
                os.remove(target)
            except PermissionError:
                os.chmod(target, stat.S_IWRITE)
                os.remove(target)
        return None
    except OSError as ex:
        if is_dir and os.path.exists(target):
            return "%s - partly deleted, rescan to see what is left" % ex
        return str(ex)


def _n_items(n, total):
    """'This item is' / 'All 3 items are' / '2 of these 5 items are'."""
    if total == 1:
        return "This item is"
    return ("All %d items are" % n) if n == total else ("%d of these %d items %s" % (n, total, "is" if n == 1 else "are"))


def folder_now(path):
    """Measure a folder on disk again, the same way the scan does. Returns (Scanner, root Node)."""
    sc = Scanner(path, min_mb=1 << 30, quiet=True)
    return sc, sc.scan()


def parse_sel(arg, n):
    """'1 3 5-7', 'all' -> sorted 0-based indexes, or raise ValueError."""
    out = set()
    for tok in arg.replace(",", " ").split():
        if tok.lower() == "all":
            out.update(range(n))
        elif "-" in tok:
            a, b = tok.split("-", 1)
            a, b = int(a), int(b)
            if a < 1 or b > n or a > b:
                raise ValueError("range %s is outside 1-%d" % (tok, n))
            out.update(range(a - 1, b))
        else:
            i = int(tok)
            if i < 1 or i > n:
                raise ValueError("number %d is outside 1-%d" % (i, n))
            out.add(i - 1)
    if not out:
        raise ValueError("no items selected")
    return sorted(out)


# ---------- Recycle Bin (Windows shell) ----------
def recycle(path):
    """Send one file/folder to the Recycle Bin. Returns None on success, or an error text."""
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        if ctypes.sizeof(ctypes.c_void_p) == 4:
            _pack_ = 1
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", ctypes.c_void_p),
                    ("pTo", ctypes.c_void_p), ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", ctypes.c_void_p)]

    FO_DELETE = 3
    # ALLOWUNDO=Recycle Bin, NOCONFIRMATION+SILENT (we already confirmed), NOERRORUI,
    # WANTNUKEWARNING = Windows asks before deleting anything too big for the Recycle Bin.
    flags = 0x40 | 0x10 | 0x4 | 0x400 | 0x4000
    buf = ctypes.create_unicode_buffer(disp(path) + "\0")   # list must end with two NULs
    op = SHFILEOPSTRUCTW()
    op.wFunc = FO_DELETE
    op.pFrom = ctypes.cast(buf, ctypes.c_void_p)
    op.fFlags = flags
    rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if rc:
        return "Windows error 0x%X" % rc
    if op.fAnyOperationsAborted:
        return "cancelled"
    return None


# ---------- interactive browser ----------
def _read_at(f, off, n):
    f.seek(off)
    return f.read(n)


def quick_hash(path, size):
    """SHA-256 of the first, middle and last 64 KB - cheap pre-check before the full hash."""
    h = hashlib.sha256()
    with open(lp(path), "rb") as f:
        for off in sorted({0, max(0, size // 2 - 32768), max(0, size - 65536)}):
            h.update(_read_at(f, off, 65536))
    return h.hexdigest()


def full_hash(path, size=None):
    h = hashlib.sha256()
    with open(lp(path), "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------- documents ----------
DOC_TYPES = {
    "pdf": ".pdf",
    "word": ".doc .docx .docm .dot .dotx .rtf .odt .wpd .pages",
    "excel": ".xls .xlsx .xlsm .xlsb .xlt .xltx .csv .ods .numbers",
    "ppt": ".ppt .pptx .pptm .pps .ppsx .pot .potx .odp .key",
    "text": ".txt .md .rst .tex .epub",
}
DOC_ORDER = ("pdf", "word", "excel", "ppt", "text")
DOC_EXT = {x: kind for kind, exts in DOC_TYPES.items() for x in exts.split()}
DOC_WORDS = {"pdf": "pdf", "pdfs": "pdf", "word": "word", "doc": "word", "docs": "word", "docx": "word",
             "excel": "excel", "xls": "excel", "xlsx": "excel", "sheet": "excel", "sheets": "excel",
             "spreadsheet": "excel", "spreadsheets": "excel", "ppt": "ppt", "pptx": "ppt", "powerpoint": "ppt",
             "slides": "ppt", "presentation": "ppt", "presentations": "ppt", "text": "text", "txt": "text"}
DOC_TEXT_MAX = 200 * 1024 * 1024        # don't read inside files bigger than this


def fdt(mt):
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(mt))
    except (OSError, OverflowError, ValueError):
        return "????-??-??"


def doc_kind(path):
    return DOC_EXT.get(os.path.splitext(path)[1].lower())


def _xml_text(data):
    """Text from Office/OpenDocument XML: paragraph/cell ends become spaces, other tags vanish."""
    import html
    s = data.decode("utf-8", "replace")
    s = re.sub(r"</(?:w:p|a:p|text:p|text:h|si|c|row|table:table-cell)>|<(?:w:tab|w:br|text:tab|text:s|a:br)\b[^>]*/?>",
               " ", s)
    return html.unescape(re.sub(r"<[^>]+>", "", s))


def _pdf_text(raw):
    """Best-effort PDF text: literal strings from (de)compressed content streams."""
    import zlib
    parts = []
    for m in re.finditer(rb"stream\r?\n", raw):
        start = m.end()
        end = raw.find(b"endstream", start)
        if end < 0:
            break
        chunk = raw[start:end]
        try:
            chunk = zlib.decompress(chunk)
        except zlib.error:
            try:
                chunk = zlib.decompressobj().decompress(chunk)
            except zlib.error:
                pass
        if b"Tj" in chunk or b"TJ" in chunk:
            for s in re.findall(rb"\((?:\\.|[^\\)])*\)", chunk):
                s = s[1:-1]
                s = re.sub(rb"\\([nrtbf()\\])", lambda x: {b"n": b"\n", b"r": b"\r", b"t": b"\t"}.get(x.group(1), x.group(1)), s)
                s = re.sub(rb"\\([0-7]{1,3})", lambda x: bytes([int(x.group(1), 8) & 255]), s)
                parts.append(s.decode("latin-1"))
            parts.append(" ")
    return "".join(parts)


def doc_text(path, size):
    """(text, None) or (None, reason) - plain text of a document for keyword search."""
    ext = os.path.splitext(path)[1].lower()
    if size > DOC_TEXT_MAX:
        return None, "too big"
    try:
        if ext in (".docx", ".docm", ".dotx", ".xlsx", ".xlsm", ".xltx", ".pptx", ".pptm", ".ppsx", ".potx",
                   ".odt", ".ods", ".odp", ".epub"):
            import zipfile
            try:
                z = zipfile.ZipFile(lp(path))
            except zipfile.BadZipFile:
                return None, "password-protected or damaged"
            with z:
                names = z.namelist()
                want = [n for n in names if n == "content.xml" or n == "word/document.xml"
                        or re.match(r"word/(header|footer|footnotes|endnotes|comments)\d*\.xml$", n)
                        or n == "xl/sharedStrings.xml" or re.match(r"xl/worksheets/sheet\d+\.xml$", n)
                        or re.match(r"ppt/(slides/slide|notesSlides/notesSlide)\d+\.xml$", n)
                        or (ext == ".epub" and n.lower().endswith((".xhtml", ".html", ".htm")))]
                return " ".join(_xml_text(z.read(n)) for n in want), None
        with open(lp(path), "rb") as f:
            raw = f.read()
        if ext == ".pdf":
            text = _pdf_text(raw)
            if not text.strip():
                return None, "PDF without readable text (scanned/encoded)"
            return text, None
        if ext in (".doc", ".dot", ".xls", ".xlt", ".xlsb", ".ppt", ".pps", ".pot", ".wpd"):
            # old binary Office: text is stored as 8-bit or UTF-16 runs - search both
            return raw.decode("latin-1") + " " + raw.decode("utf-16-le", "ignore"), None
        if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
            return raw.decode("utf-16", "replace"), None
        if ext == ".rtf":
            s = raw.decode("latin-1")
            return re.sub(r"\\[a-z]+-?\d* ?|[{}]", "", s), None
        try:
            return raw.decode("utf-8"), None
        except UnicodeDecodeError:
            return raw.decode("cp1252", "replace"), None
    except (OSError, KeyError, ValueError, RuntimeError) as ex:
        return None, "unreadable (%s)" % ex.__class__.__name__


# ---------- file metadata (stdlib only, best effort per format) ----------

META_LABELS = [
    ("title", "Title"), ("artist", "Artist"), ("albumartist", "Album artist"), ("album", "Album"),
    ("track", "Track"), ("genre", "Genre"), ("author", "Author"), ("last_saved_by", "Last saved by"),
    ("company", "Company"), ("subject", "Subject"), ("keywords", "Keywords"), ("description", "Description"),
    ("comment", "Comment"), ("publisher", "Publisher"), ("language", "Language"),
    ("date_taken", "Date taken"), ("created", "Created (in file)"), ("modified_meta", "Modified (in file)"),
    ("year", "Year"), ("duration", "Duration"), ("width", "Width"), ("height", "Height"),
    ("camera", "Camera"), ("lens", "Lens"), ("iso", "ISO"), ("exposure", "Exposure"), ("aperture", "Aperture"),
    ("focal", "Focal length"), ("gps", "GPS"), ("pages", "Pages"), ("slides", "Slides"), ("words", "Words"),
    ("lines", "Lines"), ("bitrate", "Bitrate"), ("samplerate", "Sample rate"), ("channels", "Channels"),
    ("application", "Made with"), ("software", "Software"), ("copyright", "Copyright"),
]
META_ALIASES = {
    "author": ("author", "artist", "albumartist", "last_saved_by"), "creator": ("author", "artist"),
    "artist": ("artist", "albumartist", "author"), "camera": ("camera",), "make": ("camera",), "model": ("camera",),
    "date": ("date_taken", "created", "modified_meta", "year"), "taken": ("date_taken",),
    "app": ("application", "software"), "program": ("application", "software"),
    "minutes": ("duration",), "mins": ("duration",), "length": ("duration",), "seconds": ("duration",),
    "secs": ("duration",), "resolution": ("width",), "page": ("pages",), "tag": ("keywords",), "tags": ("keywords",),
}
META_NUMERIC = {"duration", "width", "height", "pages", "slides", "words", "lines", "year", "iso", "bitrate",
                "samplerate", "channels", "track"}


def _clean(s):
    s = re.sub(r"[\x00-\x1f]+", " ", s or "").strip()
    return s


def _year_of(*vals):
    for v in vals:
        m = re.search(r"(1[89]\d\d|20\d\d)", str(v or ""))
        if m:
            return int(m.group(1))
    return None


def _norm_date(s):
    """'2019:07:14 10:22:01' / '2019-07-14T10:22:01Z' / 'D:20190714102201' -> '2019-07-14 10:22'."""
    m = re.search(r"(\d{4})[:\-]?(\d{2})[:\-]?(\d{2})(?:[ T]?(\d{2}):?(\d{2}))?", str(s or ""))
    if not m:
        return _clean(str(s or ""))
    y, mo, d, h, mi = m.groups()
    return "%s-%s-%s%s" % (y, mo, d, " %s:%s" % (h, mi) if h else "")


def _ratio(v):
    try:
        n, d = v
        return n / float(d) if d else 0.0
    except (TypeError, ValueError):
        return None


# --- images ---
def _tiff_exif(data, meta):
    if data[:2] not in (b"II", b"MM"):
        return
    e = "<" if data[:2] == b"II" else ">"
    L = len(data)
    sizes = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 9: 4, 10: 8}

    def ifd(off):
        out = {}
        if not 0 < off < L - 2:
            return out
        n = _st.unpack_from(e + "H", data, off)[0]
        for i in range(min(n, 400)):
            p = off + 2 + i * 12
            if p + 12 > L:
                break
            tag, typ, cnt = _st.unpack_from(e + "HHI", data, p)
            sz = sizes.get(typ, 1) * cnt
            v = p + 8 if sz <= 4 else _st.unpack_from(e + "I", data, p + 8)[0]
            if v + sz > L or cnt == 0:
                continue
            if typ == 2:
                out[tag] = data[v:v + cnt].split(b"\0")[0].decode("utf-8", "replace").strip()
            elif typ in (3, 4, 9):
                f = {3: "H", 4: "I", 9: "i"}[typ]
                vals = [_st.unpack_from(e + f, data, v + k * sizes[typ])[0] for k in range(min(cnt, 4))]
                out[tag] = vals[0] if cnt == 1 else vals
            elif typ in (5, 10):
                f = "II" if typ == 5 else "ii"
                vals = [_st.unpack_from(e + f, data, v + k * 8) for k in range(min(cnt, 4))]
                out[tag] = vals[0] if cnt == 1 else vals
        return out

    i0 = ifd(_st.unpack_from(e + "I", data, 4)[0])
    ex = ifd(i0[0x8769]) if isinstance(i0.get(0x8769), int) else {}
    gp = ifd(i0[0x8825]) if isinstance(i0.get(0x8825), int) else {}
    make, model = i0.get(0x010F, ""), i0.get(0x0110, "")
    if model or make:
        meta["camera"] = _clean(model if make and model.lower().startswith(make.split()[0].lower()) else
                                ("%s %s" % (make, model)).strip())
    for tag, key in ((0x010E, "description"), (0x013B, "author"), (0x0131, "software"), (0x8298, "copyright")):
        if i0.get(tag):
            meta[key] = _clean(str(i0[tag]))
    dt = ex.get(0x9003) or ex.get(0x9004) or i0.get(0x0132)
    if dt:
        meta["date_taken"] = _norm_date(dt)
    if ex.get(0xA434):
        meta["lens"] = _clean(ex[0xA434])
    iso = ex.get(0x8827)
    if iso:
        meta["iso"] = iso[0] if isinstance(iso, list) else iso
    r = _ratio(ex.get(0x829A))
    if r:
        meta["exposure"] = ("1/%d s" % round(1 / r)) if r < 1 else ("%g s" % r)
    r = _ratio(ex.get(0x829D))
    if r:
        meta["aperture"] = "f/%.1f" % r
    r = _ratio(ex.get(0x920A))
    if r:
        meta["focal"] = "%g mm" % r
    for tag, key in ((0xA002, "width"), (0xA003, "height")):
        v = ex.get(tag)
        if isinstance(v, int) and v:
            meta.setdefault(key, v)
    for tag, key in ((0x0100, "width"), (0x0101, "height")):
        v = i0.get(tag)
        if isinstance(v, int) and v and key not in meta:
            meta[key] = v
    try:
        def dms(v):
            return sum(_ratio(x) / f for x, f in zip(v, (1, 60, 3600)))
        lat, lon = dms(gp[2]), dms(gp[4])
        if gp.get(1, "N").upper().startswith("S"):
            lat = -lat
        if gp.get(3, "E").upper().startswith("W"):
            lon = -lon
        if lat or lon:
            meta["gps"] = "%.5f, %.5f" % (lat, lon)
    except (KeyError, TypeError, ZeroDivisionError):
        pass


def _meta_jpeg(f, meta):
    data = f.read(512 * 1024)
    i = 2
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        mk = data[i + 1]
        if mk in (0xD8, 0x01) or 0xD0 <= mk <= 0xD7:
            i += 2
            continue
        if mk == 0xDA:
            break
        ln = _st.unpack_from(">H", data, i + 2)[0]
        seg = data[i + 4:i + 2 + ln]
        if mk == 0xE1 and seg[:6] == b"Exif\0\0":
            _tiff_exif(seg[6:], meta)
        elif mk in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF) and len(seg) >= 5:
            meta["height"], meta["width"] = _st.unpack_from(">HH", seg, 1)
        i += 2 + ln


def _meta_png(f, meta):
    if f.read(8) != b"\x89PNG\r\n\x1a\n":
        return
    for _ in range(2000):
        h = f.read(8)
        if len(h) < 8:
            break
        ln, typ = _st.unpack(">I4s", h)
        if typ == b"IHDR":
            meta["width"], meta["height"] = _st.unpack(">II", f.read(8))
            f.seek(ln - 8 + 4, 1)
        elif typ in (b"tEXt", b"iTXt", b"eXIf") and ln < 1 << 20:
            body = f.read(ln)
            f.seek(4, 1)
            if typ == b"eXIf":
                _tiff_exif(body, meta)
                continue
            key, _, val = body.partition(b"\0")
            if typ == b"iTXt":
                val = val[2:].split(b"\0", 2)[-1]
            key = key.decode("latin-1").lower()
            val = _clean(val.decode("utf-8", "replace"))
            k = {"title": "title", "author": "author", "description": "description", "copyright": "copyright",
                 "software": "software", "creation time": "created", "comment": "comment"}.get(key)
            if k and val:
                meta[k] = _norm_date(val) if k == "created" else val
        elif typ == b"IEND":
            break
        else:
            f.seek(ln + 4, 1)


def _meta_image_basic(path, f, meta, ext):
    head = f.read(64 * 1024)
    if ext == ".gif" and head[:3] == b"GIF":
        meta["width"], meta["height"] = _st.unpack_from("<HH", head, 6)
    elif ext == ".bmp" and head[:2] == b"BM":
        w, h = _st.unpack_from("<ii", head, 18)
        meta["width"], meta["height"] = w, abs(h)
    elif ext == ".webp" and head[:4] == b"RIFF":
        if head[12:16] == b"VP8X":
            meta["width"] = 1 + int.from_bytes(head[24:27], "little")
            meta["height"] = 1 + int.from_bytes(head[27:30], "little")
        elif head[12:16] == b"VP8 ":
            meta["width"] = _st.unpack_from("<H", head, 26)[0] & 0x3FFF
            meta["height"] = _st.unpack_from("<H", head, 28)[0] & 0x3FFF
        j = head.find(b"EXIF")
        if j > 0:
            _tiff_exif(head[j + 8:].lstrip(b"Exif\0"), meta)
    elif head[:4] in (b"II*\0", b"MM\0*"):          # TIFF and most camera RAW files
        f.seek(0)
        _tiff_exif(f.read(4 * 1024 * 1024), meta)
    elif ext in (".heic", ".heif", ".avif"):
        j = head.find(b"Exif\0\0")
        if j > 0:
            _tiff_exif(head[j + 6:], meta)


# --- audio ---
def _vorbis_comments(data, meta):
    try:
        vl = _st.unpack_from("<I", data, 0)[0]
        p = 4 + vl
        n = _st.unpack_from("<I", data, p)[0]
        p += 4
        for _ in range(min(n, 500)):
            ln = _st.unpack_from("<I", data, p)[0]
            kv = data[p + 4:p + 4 + ln].decode("utf-8", "replace")
            p += 4 + ln
            k, _, v = kv.partition("=")
            k = {"title": "title", "artist": "artist", "album": "album", "albumartist": "albumartist",
                 "album artist": "albumartist", "date": "year", "year": "year", "genre": "genre",
                 "tracknumber": "track", "comment": "comment", "description": "comment",
                 "copyright": "copyright"}.get(k.lower())
            if k and v:
                meta[k] = _clean(v)
    except _st.error:
        pass


def _id3_text(b):
    if not b:
        return ""
    enc, b = b[0], b[1:]
    try:
        s = b.decode({0: "latin-1", 1: "utf-16", 2: "utf-16-be", 3: "utf-8"}.get(enc, "latin-1"))
    except UnicodeDecodeError:
        s = b.decode("latin-1")
    return _clean(s.replace("\0", " / ").strip(" /"))


def _meta_mp3(f, meta, size):
    head = f.read(10)
    tagsize = 0
    if head[:3] == b"ID3":
        ver = head[3]
        tagsize = 10 + ((head[6] << 21) | (head[7] << 14) | (head[8] << 7) | head[9])
        data = f.read(min(tagsize - 10, 4 * 1024 * 1024))
        p = 0
        if head[5] & 0x40 and ver >= 3:
            p = 4 + (_st.unpack_from(">I", data, 0)[0] if ver == 3 else
                     ((data[0] << 21) | (data[1] << 14) | (data[2] << 7) | data[3]) - 4)
        ids = {"TIT2": "title", "TT2": "title", "TPE1": "artist", "TP1": "artist", "TALB": "album",
               "TAL": "album", "TPE2": "albumartist", "TP2": "albumartist", "TYER": "year", "TYE": "year",
               "TDRC": "year", "TCON": "genre", "TCO": "genre", "TRCK": "track", "TRK": "track",
               "TCOP": "copyright", "TENC": "software"}
        while p + 10 <= len(data):
            if ver == 2:
                fid, ln = data[p:p + 3].decode("latin-1"), int.from_bytes(data[p + 3:p + 6], "big")
                hl = 6
            else:
                fid = data[p:p + 4].decode("latin-1")
                b = data[p + 4:p + 8]
                ln = ((b[0] << 21) | (b[1] << 14) | (b[2] << 7) | b[3]) if ver == 4 else _st.unpack(">I", b)[0]
                hl = 10
            if not fid.strip("\0") or ln <= 0:
                break
            body = data[p + hl:p + hl + ln]
            if fid in ids:
                v = _id3_text(body)
                if v:
                    if ids[fid] == "genre":
                        v = re.sub(r"^\(\d+\)", "", v) or v
                    meta[ids[fid]] = v
            elif fid in ("COMM", "COM") and len(body) > 4:
                v = _id3_text(body[:1] + body[4:].split(b"\0", 1)[-1])
                if v:
                    meta["comment"] = v
            p += hl + ln
    # first MPEG frame: bitrate, sample rate, duration (Xing/Info frame count, else constant bitrate)
    f.seek(tagsize)
    buf = f.read(64 * 1024)
    for i in range(len(buf) - 4):
        if buf[i] == 0xFF and buf[i + 1] & 0xE0 == 0xE0:
            b1, b2, b3 = buf[i + 1], buf[i + 2], buf[i + 3]
            ver_bits, layer, bri, sri = (b1 >> 3) & 3, (b1 >> 1) & 3, b2 >> 4, (b2 >> 2) & 3
            if layer != 1 or ver_bits == 1 or bri in (0, 15) or sri == 3:
                continue
            mpeg1 = ver_bits == 3
            br = ([0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320] if mpeg1 else
                  [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160])[bri]
            sr = [44100, 48000, 32000][sri] // (1 if mpeg1 else 2 if ver_bits == 2 else 4)
            mono = (b3 >> 6) == 3
            spf = 1152 if mpeg1 else 576
            xo = i + 4 + ((17 if mono else 32) if mpeg1 else (9 if mono else 17))
            meta["samplerate"], meta["channels"] = sr, 1 if mono else 2
            if buf[xo:xo + 4] in (b"Xing", b"Info") and _st.unpack_from(">I", buf, xo + 4)[0] & 1:
                frames = _st.unpack_from(">I", buf, xo + 8)[0]
                meta["duration"] = frames * spf / float(sr)
                if meta["duration"]:
                    meta["bitrate"] = int((size - tagsize) * 8 / meta["duration"] / 1000)
            else:
                meta["bitrate"] = br
                meta["duration"] = (size - tagsize) * 8 / (br * 1000.0)
            break
    if "title" not in meta and size > 128:
        f.seek(size - 128)
        t = f.read(128)
        if t[:3] == b"TAG":
            for k, a, b in (("title", 3, 33), ("artist", 33, 63), ("album", 63, 93), ("year", 93, 97)):
                v = _clean(t[a:b].decode("latin-1").strip("\0 "))
                if v:
                    meta.setdefault(k, v)


def _meta_flac(f, meta):
    if f.read(4) != b"fLaC":
        return
    for _ in range(64):
        h = f.read(4)
        if len(h) < 4:
            break
        last, typ, ln = h[0] & 0x80, h[0] & 0x7F, int.from_bytes(h[1:4], "big")
        body = f.read(ln)
        if typ == 0 and len(body) >= 18:
            x = int.from_bytes(body[10:18], "big")
            sr, ch, total = x >> 44, ((x >> 41) & 7) + 1, x & 0xFFFFFFFFF
            meta["samplerate"], meta["channels"] = sr, ch
            if sr:
                meta["duration"] = total / float(sr)
        elif typ == 4:
            _vorbis_comments(body, meta)
        if last:
            break


def _meta_ogg(f, meta, size):
    head = f.read(128 * 1024)
    sr = 48000 if b"OpusHead" in head else None
    j = head.find(b"\x01vorbis")
    if j >= 0 and sr is None:
        sr = _st.unpack_from("<I", head, j + 12)[0]
        meta["channels"] = head[j + 11]
    for marker in (b"\x03vorbis", b"OpusTags"):
        j = head.find(marker)
        if j >= 0:
            _vorbis_comments(head[j + len(marker):], meta)
            break
    if sr:
        meta["samplerate"] = sr
        f.seek(max(0, size - 64 * 1024))
        tail = f.read()
        k = tail.rfind(b"OggS")
        if k >= 0 and k + 14 <= len(tail):
            gran = _st.unpack_from("<q", tail, k + 6)[0]
            if gran > 0:
                meta["duration"] = gran / float(sr)


def _meta_riff(f, meta, size):
    head = f.read(12)
    if head[:4] != b"RIFF":
        return
    form = head[8:12]
    data = f.read(min(size, 2 * 1024 * 1024))
    if form == b"WAVE":
        j = data.find(b"fmt ")
        if j >= 0:
            ch, rate, byterate = _st.unpack_from("<HII", data, j + 10)
            meta["channels"], meta["samplerate"] = ch, rate
            k = data.find(b"data", j)
            if k >= 0 and byterate:
                meta["duration"] = _st.unpack_from("<I", data, k + 4)[0] / float(byterate)
                meta["bitrate"] = byterate * 8 // 1000
    elif form == b"AVI ":
        j = data.find(b"avih")
        if j >= 0:
            usf, = _st.unpack_from("<I", data, j + 8)
            frames, = _st.unpack_from("<I", data, j + 24)
            meta["width"], meta["height"] = _st.unpack_from("<II", data, j + 40)
            if usf and frames:
                meta["duration"] = frames * usf / 1e6
    j = data.find(b"INFO")
    if j >= 0:
        p, end = j + 4, min(len(data), j + 64 * 1024)
        names = {b"INAM": "title", b"IART": "artist", b"IPRD": "album", b"ICRD": "year", b"IGNR": "genre",
                 b"ICMT": "comment", b"ISFT": "software", b"ICOP": "copyright"}
        while p + 8 <= end:
            cid, ln = data[p:p + 4], _st.unpack_from("<I", data, p + 4)[0]
            if cid in names:
                meta[names[cid]] = _clean(data[p + 8:p + 8 + ln].decode("latin-1").strip("\0"))
            elif not cid.isalnum():
                break
            p += 8 + ln + (ln & 1)


def _meta_mp4(f, meta, size):
    def atoms(buf, start, end):
        p = start
        while p + 8 <= end:
            sz, typ = _st.unpack_from(">I4s", buf, p)
            hl = 8
            if sz == 1:
                sz, hl = _st.unpack_from(">Q", buf, p + 8)[0], 16
            elif sz == 0:
                sz = end - p
            if sz < hl:
                break
            yield typ, p + hl, min(p + sz, end)
            p += sz

    # find moov at top level by seeking (it can sit at the end of the file)
    pos, moov = 0, None
    while pos + 8 <= size:
        f.seek(pos)
        h = f.read(16)
        if len(h) < 8:
            break
        sz, typ = _st.unpack_from(">I4s", h, 0)
        if sz == 1:
            sz = _st.unpack_from(">Q", h, 8)[0]
        elif sz == 0:
            sz = size - pos
        if sz < 8:
            break
        if typ == b"moov":
            f.seek(pos)
            moov = f.read(min(sz, 64 * 1024 * 1024))
            break
        pos += sz
    if not moov:
        return
    keys = []
    names = {b"\xa9nam": "title", b"\xa9ART": "artist", b"aART": "albumartist", b"\xa9alb": "album",
             b"\xa9day": "year", b"\xa9gen": "genre", b"\xa9cmt": "comment", b"\xa9too": "software",
             b"cprt": "copyright", b"desc": "description", b"\xa9wrt": "author"}
    mdta = {"com.apple.quicktime.make": "make", "com.apple.quicktime.model": "model",
            "com.apple.quicktime.creationdate": "date_taken", "com.apple.quicktime.location.iso6709": "gps",
            "com.apple.quicktime.software": "software", "com.apple.quicktime.title": "title"}
    extra = {}

    def walk(start, end, depth):
        for typ, s, e in atoms(moov, start, end):
            if typ == b"mvhd":
                v = moov[s]
                if v == 1:
                    ct, _, ts, dur = _st.unpack_from(">QQIQ", moov, s + 4)
                else:
                    ct, _, ts, dur = _st.unpack_from(">IIII", moov, s + 4)
                if ts:
                    meta["duration"] = dur / float(ts)
                if ct > 2082844800:
                    meta["created"] = time.strftime("%Y-%m-%d %H:%M", time.gmtime(ct - 2082844800))
            elif typ == b"tkhd" and e - s >= 84:
                w, h = _st.unpack_from(">II", moov, e - 8)
                if w >> 16 and h >> 16 and "width" not in meta:
                    meta["width"], meta["height"] = w >> 16, h >> 16
            elif typ in (b"trak", b"udta", b"mdia", b"ilst") and depth < 6:
                walk(s, e, depth + 1)
            elif typ == b"meta" and depth < 6:
                walk(s + (4 if moov[s:s + 4] == b"\0\0\0\0" else 0), e, depth + 1)
            elif typ == b"keys":
                n = _st.unpack_from(">I", moov, s + 4)[0]
                p = s + 8
                for _ in range(min(n, 200)):
                    ln = _st.unpack_from(">I", moov, p)[0]
                    keys.append(moov[p + 8:p + ln].decode("utf-8", "replace"))
                    p += max(ln, 8)
            elif typ in names or (len(typ) == 4 and typ[:3] == b"\0\0\0" and keys):
                for t2, s2, e2 in atoms(moov, s, e):
                    if t2 == b"data":
                        val = _clean(moov[s2 + 8:e2].decode("utf-8", "replace"))
                        if typ in names:
                            meta[names[typ]] = val
                        else:
                            idx = _st.unpack(">I", typ)[0] - 1
                            if 0 <= idx < len(keys) and keys[idx] in mdta:
                                extra[mdta[keys[idx]]] = val
            elif typ == b"\xa9xyz":
                meta["gps"] = _clean(moov[s + 4:e].decode("latin-1"))

    walk(8, len(moov), 0)
    if extra.get("make") or extra.get("model"):
        meta["camera"] = ("%s %s" % (extra.get("make", ""), extra.get("model", ""))).strip()
    for k in ("date_taken", "gps", "software", "title"):
        if extra.get(k):
            meta[k] = _norm_date(extra[k]) if k == "date_taken" else extra[k]


def _meta_mkv(f, meta):
    data = f.read(2 * 1024 * 1024)

    def vint(p, keep_marker=False):
        b = data[p]
        n = 1
        while n <= 8 and not b & (0x80 >> (n - 1)):
            n += 1
        if n > 8:
            raise ValueError
        v = b if keep_marker else b & (0xFF >> n)
        for k in range(1, n):
            v = (v << 8) | data[p + k]
        return v, n

    scale = 1000000

    def walk(p, end, depth):
        nonlocal scale
        while p < end and p < len(data) - 2:
            eid, n1 = vint(p, True)
            sz, n2 = vint(p + n1)
            s = p + n1 + n2
            if eid == 0x1F43B675:          # Cluster: media data starts, stop
                return
            if eid in (0x18538067, 0x1549A966, 0x1654AE6B, 0xAE, 0xE0) and depth < 5:
                walk(s, min(s + sz, len(data)), depth + 1)
            elif eid == 0x2AD7B1:
                scale = int.from_bytes(data[s:s + sz], "big")
            elif eid == 0x4489:
                meta["_mkvdur"] = _st.unpack(">f" if sz == 4 else ">d", data[s:s + sz])[0]
            elif eid == 0x7BA9:
                meta["title"] = _clean(data[s:s + sz].decode("utf-8", "replace"))
            elif eid == 0x4D80:
                meta["software"] = _clean(data[s:s + sz].decode("utf-8", "replace"))
            elif eid == 0x4461 and sz == 8:
                ns = _st.unpack(">q", data[s:s + 8])[0]
                meta["created"] = time.strftime("%Y-%m-%d %H:%M", time.gmtime(978307200 + ns / 1e9))
            elif eid == 0xB0 and "width" not in meta:
                meta["width"] = int.from_bytes(data[s:s + sz], "big")
            elif eid == 0xBA and "height" not in meta:
                meta["height"] = int.from_bytes(data[s:s + sz], "big")
            p = s + sz

    try:
        if data[:4] == b"\x1a\x45\xdf\xa3":
            walk(0, len(data), 0)
    except (ValueError, IndexError, _st.error):
        pass
    d = meta.pop("_mkvdur", None)
    if d:
        meta["duration"] = d * scale / 1e9


# --- documents ---
def _xml_tag(xml, *tags):
    import html
    for t in tags:
        m = re.search(r"<%s(?:\s[^>]*)?>(.*?)</%s>" % (t, t), xml, re.S)
        if m:
            v = _clean(html.unescape(re.sub(r"<[^>]+>", " ", m.group(1))))
            if v:
                return v
    return ""


def _meta_office(path, meta, ext):
    import zipfile
    with zipfile.ZipFile(lp(path)) as z:
        names = set(z.namelist())
        if "docProps/core.xml" in names:
            core = z.read("docProps/core.xml").decode("utf-8", "replace")
            for key, tags in (("title", ("dc:title",)), ("subject", ("dc:subject",)), ("author", ("dc:creator",)),
                              ("keywords", ("cp:keywords",)), ("description", ("dc:description",)),
                              ("last_saved_by", ("cp:lastModifiedBy",)), ("created", ("dcterms:created",)),
                              ("modified_meta", ("dcterms:modified",))):
                v = _xml_tag(core, *tags)
                if v:
                    meta[key] = _norm_date(v) if key in ("created", "modified_meta") else v
        if "docProps/app.xml" in names:
            app = z.read("docProps/app.xml").decode("utf-8", "replace")
            for key, tag in (("application", "Application"), ("company", "Company"), ("pages", "Pages"),
                             ("words", "Words"), ("slides", "Slides")):
                v = _xml_tag(app, tag)
                if v:
                    meta[key] = int(v) if key in ("pages", "words", "slides") and v.isdigit() else v
        if "meta.xml" in names:          # OpenDocument
            mx = z.read("meta.xml").decode("utf-8", "replace")
            for key, tags in (("title", ("dc:title",)), ("subject", ("dc:subject",)),
                              ("author", ("meta:initial-creator", "dc:creator")), ("last_saved_by", ("dc:creator",)),
                              ("keywords", ("meta:keyword",)), ("created", ("meta:creation-date",)),
                              ("modified_meta", ("dc:date",)), ("application", ("meta:generator",))):
                v = _xml_tag(mx, *tags)
                if v:
                    meta[key] = _norm_date(v) if key in ("created", "modified_meta") else v
            for key, attr in (("pages", "page-count"), ("words", "word-count")):
                m = re.search(r'meta:%s="(\d+)"' % attr, mx)
                if m:
                    meta[key] = int(m.group(1))
        if ext == ".epub" and "META-INF/container.xml" in names:
            m = re.search(r'full-path="([^"]+)"', z.read("META-INF/container.xml").decode("utf-8", "replace"))
            if m and m.group(1) in names:
                opf = z.read(m.group(1)).decode("utf-8", "replace")
                for key, tag in (("title", "dc:title"), ("author", "dc:creator"), ("publisher", "dc:publisher"),
                                 ("language", "dc:language"), ("created", "dc:date"), ("subject", "dc:subject")):
                    v = _xml_tag(opf, tag)
                    if v:
                        meta[key] = _norm_date(v) if key == "created" else v


def _pdf_str(b):
    b = b.strip()
    if b.startswith(b"<") and not b.startswith(b"<<"):
        try:
            b = bytes.fromhex(re.sub(rb"[^0-9a-fA-F]", b"", b[1:-1]).decode())
        except ValueError:
            return ""
    elif b.startswith(b"("):
        b = b[1:-1]
        b = re.sub(rb"\\([nrtbf()\\])", lambda x: {b"n": b"\n", b"r": b"\r", b"t": b"\t"}.get(x.group(1), x.group(1)), b)
        b = re.sub(rb"\\([0-7]{1,3})", lambda x: bytes([int(x.group(1), 8) & 255]), b)
    if b[:2] in (b"\xfe\xff", b"\xff\xfe"):
        return _clean(b.decode("utf-16", "replace"))
    try:
        return _clean(b.decode("utf-8"))
    except UnicodeDecodeError:
        return _clean(b.decode("latin-1"))


def _meta_pdf(f, meta, size):
    data = f.read(min(size, 64 * 1024 * 1024))
    m = re.match(rb"%PDF-(\d\.\d)", data)
    if m:
        meta["software"] = "PDF %s" % m.group(1).decode()
    for key, name in (("title", b"Title"), ("author", b"Author"), ("subject", b"Subject"), ("keywords", b"Keywords"),
                      ("application", b"Creator"), ("software", b"Producer"), ("created", b"CreationDate"),
                      ("modified_meta", b"ModDate")):
        for mm in re.finditer(rb"/" + name + rb"\s*(\((?:\\.|[^\\)])*\)|<[0-9A-Fa-f\s]*>)", data):
            v = _pdf_str(mm.group(1))
            if v:
                meta[key] = _norm_date(v) if key in ("created", "modified_meta") else v
    if "title" not in meta or "author" not in meta:      # XMP metadata (uncompressed in most files)
        x = data.find(b"<x:xmpmeta")
        if x >= 0:
            xmp = data[x:x + 200000].decode("utf-8", "replace")
            for key, tag in (("title", "dc:title"), ("author", "dc:creator"), ("created", "xmp:CreateDate"),
                             ("application", "xmp:CreatorTool")):
                if key not in meta:
                    v = _xml_tag(xmp, tag)
                    if v:
                        meta[key] = _norm_date(v) if key == "created" else v
    counts = [int(c) for c in re.findall(rb"/Type\s*/Pages\b[^>]*?/Count\s+(\d+)", data)]
    counts += [int(c) for c in re.findall(rb"/Count\s+(\d+)[^>]*?/Type\s*/Pages\b", data)]
    if counts:
        meta["pages"] = max(counts)
    else:
        n = len(re.findall(rb"/Type\s*/Page\b", data))
        if n:
            meta["pages"] = n


def _meta_text(f, meta, ext, size):
    raw = f.read(min(size, 20 * 1024 * 1024))
    if ext == ".rtf":
        s = raw.decode("latin-1")
        for key, w in (("title", "title"), ("subject", "subject"), ("author", "author"), ("company", "company"),
                       ("keywords", "keywords"), ("last_saved_by", "operator")):
            m = re.search(r"\{\\%s ([^}]*)\}" % w, s)
            if m:
                meta[key] = _clean(m.group(1))
        m = re.search(r"\{\\creatim\\yr(\d+)\\mo(\d+)\\dy(\d+)", s)
        if m:
            meta["created"] = "%04d-%02d-%02d" % tuple(int(x) for x in m.groups())
        return
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        s = raw.decode("utf-16", "replace")
    else:
        try:
            s = raw.decode("utf-8")
        except UnicodeDecodeError:
            s = raw.decode("cp1252", "replace")
    meta["lines"] = s.count("\n") + (1 if s and not s.endswith("\n") else 0)
    meta["words"] = len(s.split())


def file_meta(path, size=None):
    """Metadata dict for a file (best effort). Keys from META_LABELS; '_error' if it could not be read."""
    meta = {}
    ext = os.path.splitext(path)[1].lower()
    try:
        if size is None:
            size = os.stat(lp(path)).st_size
        if ext in (".docx", ".docm", ".dotx", ".xlsx", ".xlsm", ".xltx", ".pptx", ".pptm", ".ppsx", ".potx",
                   ".odt", ".ods", ".odp", ".epub"):
            _meta_office(path, meta, ext)
        else:
            with open(lp(path), "rb") as f:
                if ext in (".jpg", ".jpeg", ".jfif"):
                    _meta_jpeg(f, meta)
                elif ext == ".png":
                    _meta_png(f, meta)
                elif ext in MEDIA_EXT and MEDIA_EXT[ext] == "image":
                    _meta_image_basic(path, f, meta, ext)
                elif ext == ".mp3":
                    _meta_mp3(f, meta, size)
                elif ext == ".flac":
                    _meta_flac(f, meta)
                elif ext in (".ogg", ".oga", ".opus", ".ogv"):
                    _meta_ogg(f, meta, size)
                elif ext in (".wav", ".avi"):
                    _meta_riff(f, meta, size)
                elif ext in (".mp4", ".m4v", ".m4a", ".m4b", ".mov", ".3gp", ".3g2", ".f4v", ".alac", ".aac"):
                    _meta_mp4(f, meta, size)
                elif ext in (".mkv", ".webm"):
                    _meta_mkv(f, meta)
                elif ext == ".pdf":
                    _meta_pdf(f, meta, size)
                elif ext in (".txt", ".md", ".rst", ".tex", ".csv", ".rtf"):
                    _meta_text(f, meta, ext, size)
    except Exception as ex:      # damaged/unusual files must never break a listing
        meta["_error"] = "%s" % ex.__class__.__name__
    if "track" in meta:
        m = re.match(r"\s*(\d+)", str(meta["track"]))
        meta["track"] = int(m.group(1)) if m else meta["track"]
    y = _year_of(meta.get("date_taken"), meta.get("year"), meta.get("created"))
    if y:
        meta["year"] = y
    for k in ("iso", "width", "height", "pages", "words", "slides", "samplerate", "channels", "bitrate"):
        if k in meta and not isinstance(meta[k], (int, float)):
            m = re.match(r"\s*(\d+)", str(meta[k]))
            if m:
                meta[k] = int(m.group(1))
            else:
                del meta[k]
    return meta


def meta_fmt(key, v):
    if key == "duration":
        s = int(round(v))
        return "%d:%02d:%02d" % (s // 3600, s % 3600 // 60, s % 60) if s >= 3600 else "%d:%02d" % (s // 60, s % 60)
    if key == "bitrate":
        return "%d kbps" % v
    if key == "samplerate":
        return "%.1f kHz" % (v / 1000.0)
    if key in ("words", "lines") and isinstance(v, int):
        return "{:,}".format(v)
    return str(v)


def meta_summary(meta):
    """One short line: the most useful fields for the file type."""
    parts = []
    if meta.get("width") and meta.get("height"):
        parts.append("%dx%d" % (meta["width"], meta["height"]))
    for k in ("duration", "artist", "album", "title", "author", "camera", "date_taken", "pages", "slides", "words",
              "created"):
        if meta.get(k) and not (k == "created" and meta.get("date_taken")) and not (k == "words" and meta.get("pages")):
            v = meta_fmt(k, meta[k])
            parts.append("%s %s" % (v, k) if k in ("pages", "slides", "words") else v)
    return "  |  ".join(parts[:6]) or "(no metadata found)"


def parse_meta_filters(text):
    """'artist=adele year>=2015 camera="EOS 80D" holiday' -> [(keys, op, value, name)].
    A bare word (or "quoted phrase") must appear in any metadata field."""
    out = []
    for cond, quoted, bare in re.findall(r'(\w+\s*(?:>=|<=|!=|=|>|<|~)\s*(?:"[^"]*"|\S+))|"([^"]+)"|(\S+)', text):
        if cond:
            key, op, val = re.match(r'(\w+)\s*(>=|<=|!=|=|>|<|~)\s*"?(.*?)"?$', cond).groups()
            key = key.lower()
            out.append((META_ALIASES.get(key, (key,)), op, val, key))
        else:
            out.append((None, "~", quoted or bare, "any"))
    return out


def _num(val, key):
    """'10m', '1:30', '90s', '1.5h', '1920' -> number (seconds for durations)."""
    v = str(val).strip().lower()
    if key in ("minutes", "mins"):
        return float(v) * 60
    if ":" in v:
        return sum(float(x) * 60 ** i for i, x in enumerate(reversed(v.split(":"))))
    m = re.match(r"^([\d.]+)\s*(h|hr|m|min|s|sec)?$", v)
    if not m:
        raise ValueError(val)
    n, unit = float(m.group(1)), m.group(2)
    if unit in ("h", "hr"):
        return n * 3600
    if unit in ("m", "min"):
        return n * 60
    return n


def meta_matches(meta, filters):
    for keys, op, val, name in filters:
        if keys is None:
            if not any(val.lower() in str(v).lower() for k, v in meta.items() if not k.startswith("_")):
                return False
            continue
        vals = [meta[k] for k in keys if k in meta]
        if op == "!=":           # none of the fields may contain it
            if any(val.lower() in str(v).lower() for v in vals):
                return False
            continue
        if not vals:
            return False
        ok = False
        for v in vals:
            if op in ("=", "~"):
                ok = val.lower() in str(v).lower()
            elif op == "!=":
                ok = val.lower() not in str(v).lower()
            else:
                try:
                    a = float(v) if not isinstance(v, (int, float)) else v
                    b = _num(val, name)
                except (TypeError, ValueError):
                    continue
                ok = {">": a > b, "<": a < b, ">=": a >= b, "<=": a <= b}[op]
            if ok:
                break
        if not ok:
            return False
    return True


class Browser(cmd.Cmd):
    intro = None

    def __init__(self, root, sc, cache_file=None, min_mb=None):
        cmd.Cmd.__init__(self)
        self.min_mb = min_mb
        self.scans = {}               # this session's scans: normcase(root) -> (root, sc, cache_file)
        self.drive_list = None
        self._switch(root, sc, cache_file)

    def _switch(self, root, sc, cache_file):
        self.scans[os.path.normcase(sc.root)] = (root, sc, cache_file)
        self.top_node = self.cur = root
        self.sc = sc
        self.cache_file = cache_file
        self.prev = None
        self.last_list = []
        self.last_rows = (None, [])   # (description, [(type, size, mtime, path)])
        self.set_prompt()

    def _show_new(self):
        print()
        self.do_info("")
        print()
        self.do_ls("")

    # --- drives ---
    def do_drives(self, arg):
        """drives       list connected drives with size, free space and saved scans"""
        self.drive_list = list_drives()
        show_drives(self.drive_list, self.sc.root)
        print("%sSwitch with:  drive <#|letter|path>   e.g.  drive 2   drive D   drive E:\\Photos   (add --rescan to rescan)%s"
              % (C["d"], C["x"]))

    def do_drive(self, arg):
        """drive <#|letter|path> [--rescan]   switch to another drive or folder (no argument: list drives)
                 Uses this session's scan or the saved one (asks first); otherwise scans it."""
        args = arg.split()
        rescan = "--rescan" in args
        arg = " ".join(a for a in args if a != "--rescan")
        if not arg.strip():
            return self.do_drives("")
        targets = parse_drive_choice(arg, self.drive_list or list_drives())
        if len(targets) != 1:
            print("Pick one drive at a time here (all drives you scan stay available).")
            return
        path = norm_root(targets[0])
        if not os.path.isdir(path):
            print("%s is not available." % path)
            return
        key = os.path.normcase(path)
        if key in self.scans and not rescan:
            self._switch(*self.scans[key])
        else:
            cp = cache_path(path)
            load = False
            if os.path.exists(cp) and not rescan:
                ans = input("Saved scan of %s from %s. Use it?  Enter = use it, r = rescan: "
                            % (path, time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(cp)))))
                load = ans.strip().lower() not in ("r", "n", "no", "rescan")
            self._switch(*open_scan(path, load, self.min_mb))
        self._show_new()

    def do_rescan(self, arg):
        """rescan       scan the current drive/folder again (the old scan is kept for diff)"""
        self._switch(*open_scan(self.sc.root, False, self.min_mb))
        self._show_new()

    def set_prompt(self):
        try:
            with open(os.path.join(data_dir(), "memory.json"), encoding="utf-8") as f:
                nmem = len(json.load(f))
        except (OSError, ValueError):
            nmem = 0
        mem = " %s[mem %d]%s" % (C["g"], nmem, C["x"]) if nmem else ""
        self.prompt = "%s%s%s [%s]%s > " % (C["c"], self.cur.path(), C["x"], hs(self.cur.size), mem)

    def emptyline(self):
        pass

    def onecmd(self, line):
        # one bad command must not end the session
        try:
            return cmd.Cmd.onecmd(self, line)
        except KeyboardInterrupt:
            print("\n(cancelled)")
        except Exception as ex:
            print("%sError: %s%s" % (C["r"], ex, C["x"]))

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
            print("%s%3d  %-10s %5.1f%%  %s %10s  %-10s  %s%s" % (col, i, hs(k.size), frac * 100, bar(frac),
                                                                   "{:,}".format(k.files), fd(k.newest, "-"), k.name, C["x"]))
        if self.cur.own:
            print("%s     %-10s %5.1f%%  (files directly in this folder)%s" % (C["d"], hs(self.cur.own),
                                                                             self.cur.own * 100.0 / total, C["x"]))
        if len(kids) > n:
            print("%s     ... %d more folders (ls %d to see all)%s" % (C["d"], len(kids) - n, len(kids), C["x"]))

    def do_cd(self, arg):
        """cd <#|#,#,#|name|path|..|home>   enter a folder by list number, name or full path
                 cd 1,1,3   dive several levels: #1 here, then #1 inside it, then #3 (ls numbering)
                 cd ..,2    up one level, then into #2;   '..' up;  home (or / ~) = scan root"""
        arg = arg.strip().strip('"')
        if DIVE_RE.match(arg) and child_ci(self.cur, arg) is None and ("," in arg or " " in arg):
            return self._dive(arg)
        if arg in ("..", "up"):
            if self.cur.parent:
                self.cur = self.cur.parent
        elif arg.lower() in ("/", "\\", "~", "root", "home", "top"):
            self.cur = self.top_node
        elif arg.isdigit() and 0 < int(arg) <= len(self.last_list):
            self.cur = self.last_list[int(arg) - 1]
        elif os.path.isabs(arg) or (len(arg) > 1 and arg[1] == ":"):
            target = find_node(self.top_node, arg)
            if target is None:
                print("'%s' is not inside this scan (%s)." % (arg, self.top_node.path()))
                return
            self.cur = target
        else:
            target = self.cur
            for part in [p for p in arg.replace("/", "\\").split("\\") if p]:
                match = target.parent if part == ".." else child_ci(target, part)
                if match is None:
                    print("No folder '%s' here. Use 'ls' and 'cd <#>'." % part)
                    return
                target = match
            self.cur = target
        self.set_prompt()
        self.do_ls("")

    def _dive(self, arg):
        """cd 1,1,3 - one ls-number per level. Stops at the last valid level if a step fails."""
        steps = [t for t in re.split(r"[,\s]+", arg) if t]
        node, trail = self.cur, []
        for n, step in enumerate(steps, 1):
            if step == "..":
                if node.parent is None:
                    print("%sStep %d (..): already at the top of the scan.%s" % (C["y"], n, C["x"]))
                    break
                node = node.parent
                trail.append("..")
                continue
            if n == 1 and self.last_list and all(k.parent is node for k in self.last_list):
                kids = self.last_list            # first step: the numbers on screen (ls, diff...)
            else:
                kids = sorted(node.children.values(), key=lambda k: k.size, reverse=True)
            i = int(step)
            if not 1 <= i <= len(kids):
                print("%sStep %d (#%d): %s has %s - stopped there.%s" % (
                    C["y"], n, i, node.path(), "no subfolders" if not kids else "only %d subfolder%s" % (
                        len(kids), "" if len(kids) == 1 else "s"), C["x"]))
                break
            node = kids[i - 1]
            trail.append("%s" % node.name)
        if trail:
            print("%s%s%s" % (C["d"], " > ".join(trail), C["x"]))
        self.cur = node
        self.set_prompt()
        self.do_ls("")

    def do_home(self, arg):
        """home         jump back to the root of the current scan (same as cd home, cd /, cd ~)"""
        self.do_cd("home")

    def do_up(self, arg):
        """up [n]       go up one level (or n levels), e.g. up 2"""
        n = int(arg) if arg.strip().isdigit() else 1
        for _ in range(max(n, 1)):
            if self.cur.parent:
                self.cur = self.cur.parent
        self.set_prompt()
        self.do_ls("")

    def do_tree(self, arg):
        """tree [depth] [minGB]   folder tree from here (default depth 3, folders >= 1 GB)"""
        a = arg.split()
        depth = int(a[0]) if a and a[0].isdigit() else 3
        min_b = float(a[1]) * 1024 ** 3 if len(a) > 1 else 1024 ** 3

        def walk(n, d, pre):
            kids = [k for k in sorted(n.children.values(), key=lambda k: k.size, reverse=True) if k.size >= min_b]
            for i, k in enumerate(kids):
                last = i == len(kids) - 1
                print("%s%s %s%-9s%s %s" % (pre, "└─" if last else "├─", C["y"], hs(k.size), C["x"], k.name))
                if d > 1:
                    walk(k, d - 1, pre + ("   " if last else "│  "))
        print("%s%s %s%s" % (C["b"], hs(self.cur.size), self.cur.path(), C["x"]))
        walk(self.cur, depth, "")

    # --- analysis ---
    def _big_here(self, sc=None, node=None):
        sc = sc or self.sc
        node = node or self.cur
        if node is self.top_node and sc is self.sc:
            return sc.big
        base = os.path.normcase(node.path().rstrip("\\/") + os.sep)
        return [b for b in sc.big if os.path.normcase(b[2]).startswith(base)]

    def do_top(self, arg):
        """top [n]      largest files under current folder (default 30)"""
        n = int(arg) if arg.strip().isdigit() else 30
        rows = heapq.nlargest(n, self._big_here())
        self.remember('top %d in %s' % (n, self.cur.path()), [('file', a, b, c) for a, b, c in rows])
        if not rows:
            print("No files >= %s here (change with --min on startup)." % hs(self.sc.min_bytes))
        for i, (sz, mt, p) in enumerate(rows, 1):
            print("%3d  %s%-10s%s %s  %s" % (i, C["y"], hs(sz), C["x"], fd(mt), p))

    def do_old(self, arg):
        """old [years] [n]   largest files not modified for N years under current folder (default 2)"""
        a = arg.split()
        yrs = float(a[0]) if a else 2
        n = int(a[1]) if len(a) > 1 else 30
        cutoff = NOW - yrs * YEAR
        old = [b for b in self._big_here() if b[1] < cutoff]
        rows = heapq.nlargest(n, old)
        self.remember('old %g years in %s' % (yrs, self.cur.path()), [('file', a, b, c) for a, b, c in rows])
        print("%sFiles >= %s untouched for %g+ years: %s total%s" % (C["b"], hs(self.sc.min_bytes), yrs,
                                                                     hs(sum(b[0] for b in old)), C["x"]))
        for i, (sz, mt, p) in enumerate(rows, 1):
            print("%3d  %-10s %s  %s" % (i, hs(sz), fd(mt), p))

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
            print('  (showing 50 - use print to save all %d, or move/delete work on all of them)' % len(rows))
        for i, (sz, mt, p) in enumerate(rows[:50], 1):
            print("%3d  %-10s %s  %s" % (i, hs(sz), fd(mt), p))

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
        top_path = self.top_node.path()
        base = os.path.splitdrive(top_path)[0] + os.sep if IS_WIN else top_path

        def node_at(rel):
            return find_node(self.top_node, os.path.join(base, rel.replace("\\", os.sep)))

        users = node_at("Users")
        for u in (users.children.values() if users else ()):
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
            n = node_at(rel)
            if n and n.size > 50 * 1024 * 1024:
                found.append((n.size, rel, why))
        for sz, rel, why in sorted(found, reverse=True):
            print("  %s%-10s%s %-60s %s%s%s" % (C["y"], hs(sz), C["x"], rel, C["d"], why, C["x"]))
        if not found:
            print("  Nothing over 50 MB in the usual places%s." % ("" if users else " (scan a whole drive for this check)"))

    def do_info(self, arg):
        """info         scan summary"""
        sc = self.sc
        if sc.disk:
            print("  Drive: %s total, %s used, %s free (%.0f%% full)" % (hs(sc.disk.total), hs(sc.disk.used), hs(sc.disk.free),
                                                                       sc.disk.used * 100.0 / sc.disk.total))
        print("  Scanned: %s in %s files, %s folders, %.0fs" % (hs(sc.scanned_bytes), "{:,}".format(sc.scanned_files),
                                                                "{:,}".format(sc.scanned_dirs), getattr(sc, "elapsed", 0)))
        if sc.target and sc.target > sc.scanned_bytes:
            print("  %sUnaccounted: %s%s (hidden system files, restore points, or folders we couldn't read"
                  " - run as Administrator to reduce)" % (C["y"], hs(sc.target - sc.scanned_bytes), C["x"]))
        print("  Unreadable items: %s, junctions/links skipped: %s" % ("{:,}".format(sc.errors), "{:,}".format(sc.skipped_links)))
        if getattr(sc, "cloud_files", 0):
            print("  Online-only cloud files (OneDrive etc., not using local space): %s in %s files"
                  % (hs(sc.cloud_bytes), "{:,}".format(sc.cloud_files)))
        if getattr(sc, "hardlink_bytes", 0):
            print("  WinSxS files shared with System32 (counted once, not in WinSxS): %s" % hs(sc.hardlink_bytes))
        if getattr(sc, "compress_saved", 0):
            print("  Saved by NTFS/CompactOS compression (sizes shown are on-disk): %s" % hs(sc.compress_saved))
        ch = getattr(sc, "changes", [])
        if ch:
            print("  %sChanged since the scan by dsize: %d items, %s%s" % (C["y"], len(ch), hs(sum(c[1] for c in ch)), C["x"]))

    def do_diff(self, arg):
        """diff [n]     compare with the previous scan of this drive: what grew or shrank here"""
        n = int(arg) if arg.strip().isdigit() else 20
        if self.prev is None:
            pp = prev_path(self.cache_file) if self.cache_file else None
            if not pp or not os.path.exists(pp):
                print("No previous scan saved yet. It is kept automatically each time you rescan this path.")
                return
            with open(pp, "rb") as f:
                self.prev = pickle.load(f)
        proot, psc = self.prev
        pnode = find_node(proot, self.cur.path())
        when = fd(getattr(psc, "scanned_at", 0) or os.path.getmtime(prev_path(self.cache_file)))
        old_size = pnode.size if pnode else 0
        print("%sCompared with scan from %s: %s -> %s (%s)%s" % (C["b"], when, hs(old_size), hs(self.cur.size),
                                                                 hsd(self.cur.size - old_size), C["x"]))
        rows = []
        names = set(self.cur.children) | set(pnode.children if pnode else ())
        for name in names:
            now_n = self.cur.children.get(name)
            was_n = child_ci(pnode, name) if pnode else None
            d = (now_n.size if now_n else 0) - (was_n.size if was_n else 0)
            if d:
                rows.append((d, name, now_n, was_n))
        rows.sort(key=lambda r: abs(r[0]), reverse=True)
        self.last_list = [r[2] for r in rows[:n] if r[2] is not None]
        keep = []
        for d, name, now_n, was_n in rows[:n]:
            tag = "" if now_n and was_n else " (new)" if now_n else " (gone)"
            col = C["r"] if d > 0 else C["g"]
            print("  %s%-11s%s %-10s %s%s" % (col, hsd(d), C["x"], hs(now_n.size if now_n else 0), name, tag))
            if now_n is not None and d > 0:
                keep.append(('folder', now_n.size, now_n.newest, now_n.path()))
        if not rows:
            print("  No change in the subfolders here.")
        own_d = self.cur.own - (pnode.own if pnode else 0)
        if own_d:
            print("  %-11s files directly in this folder" % hsd(own_d))
        was = set(os.path.normcase(b[2]) for b in self._big_here(psc, pnode)) if pnode else set()
        new = sorted((b for b in self._big_here() if os.path.normcase(b[2]) not in was), reverse=True)
        if new:
            print("%sNew big files since then (%d, %s):%s" % (C["b"], len(new), hs(sum(b[0] for b in new)), C["x"]))
            for sz, mt, p in new[:10]:
                print("  %-10s %s  %s" % (hs(sz), fd(mt), p))
        keep += [('file', a, b, c) for a, b, c in new]
        self.remember('diff in %s' % self.cur.path(), keep)
        if self.last_list:
            print("%s(cd <#> uses the order above; print/move/delete use the grown folders + new files)%s" % (C["d"], C["x"]))

    def do_export(self, arg):
        """export [file.csv]   save folder sizes (from here, 4 levels) + big files to CSV (in dsize_reports)"""
        fn = arg.strip().strip('"') or "export_%s.csv" % time.strftime("%Y%m%d_%H%M%S")
        if not os.path.isabs(fn):
            fn = os.path.join(reports_dir(), fn)
        with open(fn, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["type", "size_bytes", "size", "files", "last_modified", "path"])
            stack = [(self.cur, 0)]
            while stack:
                n, d = stack.pop()
                w.writerow(["folder", n.size, hs(n.size), n.files, fd(n.newest), n.path()])
                if d < 4:
                    stack.extend((k, d + 1) for k in n.children.values() if k.size > 100 * 1024 * 1024)
            for sz, mt, p in sorted(self._big_here(), reverse=True):
                w.writerow(["file", sz, hs(sz), 1, fd(mt), p])
        print("Saved %s" % fn)

    def remember(self, desc, rows):
        self.last_rows = (desc, rows)

    def do_print(self, arg):
        """print [name]  save the last ls/top/old/find/diff result to a file and open it
                 e.g.  find *.iso   then   print isos
                 Saved in Documents\\dsize_reports as .csv (opens in Excel) and .txt checklist.
                 Tick [x] lines in the .txt, save it, then use 'ticked' to act on them."""
        desc, rows = self.last_rows
        if not rows:
            print("Nothing to print yet - run ls, top, old, find or diff first.")
            return
        name = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in (arg.strip() or desc.split()[0]))
        base = os.path.join(reports_dir(), "%s_%s" % (name, time.strftime("%Y%m%d_%H%M%S")))
        total = sum(r[1] for r in rows)
        with open(base + ".csv", "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["#", "type", "size", "size_bytes", "last_modified", "folder", "name", "full_path", "mtime"])
            for i, (t, sz, mt, p) in enumerate(rows, 1):
                w.writerow([i, t, hs(sz), sz, fd(mt), os.path.dirname(p.rstrip("\\/")), os.path.basename(p.rstrip("\\/")), p,
                            "" if mt is None else repr(mt)])
        with open(base + ".txt", "w", encoding="utf-8") as f:
            f.write("dsize report: %s\nCreated: %s\nItems: %d   Total: %s\n" % (desc, time.strftime("%Y-%m-%d %H:%M"), len(rows), hs(total)))
            f.write("Tick [x] what you want gone and save this file. Then in dsize type:  ticked\n"
                    "and then  delete all  (Recycle Bin) or  move all  (to a holding folder).\n\n")
            for i, (t, sz, mt, p) in enumerate(rows, 1):
                f.write("[ ] %4d  %-10s %-10s  %s\n" % (i, hs(sz), fd(mt), p))
        print("Saved %d items (%s):\n  %s.csv\n  %s.txt" % (len(rows), hs(total), base, base))
        if IS_WIN:
            launch(base + ".txt")

    def do_ticked(self, arg):
        """ticked [file.txt]   load the items you ticked [x] in a print checklist (default: newest one)"""
        fn = arg.strip().strip('"')
        if not fn:
            txts = glob.glob(os.path.join(reports_dir(), "*.txt"))
            if not txts:
                print("No checklists in %s yet - use print first." % reports_dir())
                return
            fn = max(txts, key=os.path.getmtime)
        elif not os.path.isabs(fn):
            fn = os.path.join(reports_dir(), fn if fn.lower().endswith(".txt") else fn + ".txt")
        nums = []
        with open(fn, encoding="utf-8-sig", errors="replace") as f:
            for line in f:
                s = line.lstrip()
                if s[:3].lower() == "[x]":
                    tok = s[3:].split()
                    if tok and tok[0].isdigit():
                        nums.append(int(tok[0]))
        by_num = {}
        with open(fn[:-4] + ".csv", newline="", encoding="utf-8-sig") as f:
            rd = csv.DictReader(f)
            if "mtime" not in (rd.fieldnames or []):
                print("%s%s was made by dsize 1.8 or older and has no scan dates, so dsize can't tell whether the"
                      " files changed since.%s\n  Run the list again (top, find, media...), print it, tick it, then ticked."
                      % (C["y"], os.path.basename(fn), C["x"]))
                return
            for r in rd:
                mt = float(r["mtime"]) if r["mtime"] else None
                by_num[int(r["#"])] = (r["type"], int(r["size_bytes"]), mt, r["full_path"])
        rows = [by_num[i] for i in nums if i in by_num]
        print("%s%s: %d ticked items, %s%s" % (C["b"], os.path.basename(fn), len(rows), hs(sum(r[1] for r in rows)), C["x"]))
        if not rows:
            print("  Nothing ticked. Change [ ] to [x] on the lines you want, save the file, then run ticked again.")
            return
        for i, (t, sz, mt, p) in enumerate(rows, 1):
            print("%3d  %-10s %-6s %s" % (i, hs(sz), t, p))
        self.remember("ticked %s" % os.path.basename(fn), rows)
        print("%sNow: delete all  (Recycle Bin)   or   move all  (holding folder)%s" % (C["d"], C["x"]))

    # --- changes (the only commands that touch files) ---
    def _pick(self, arg, verb):
        desc, rows = self.last_rows
        if not rows:
            print("Nothing selected. List items first with ls, top, old, find, diff or ticked,"
                  " then e.g.  %s 1 3 5-7  or  %s all" % (verb, verb))
            return None
        if not arg.strip():
            print("Say which items from the last list (%s): e.g.  %s 1 3 5-7  or  %s all" % (desc, verb, verb))
            return None
        self.pick_desc = desc
        return [rows[i] for i in parse_sel(arg, len(rows))]

    def _check(self, items):
        """Safety + freshness checks. Returns (ok_items, problems). Also fills self.cloud ([(path, service)])
        and self.check_notes (extra lines for the confirmation)."""
        ok, bad, seen = [], [], []
        self.cloud, self.check_notes = [], []
        nfolders = sum(1 for r in items if r[0] == "folder")
        if nfolders:
            print("%sChecking %d folder%s for changes since the scan ...%s" % (C["d"], nfolders, "" if nfolders == 1 else "s", C["x"]))
        for t, sz, mt, p in sorted(items, key=lambda r: len(r[3])):   # folders before their contents
            why = protected_reason(p)
            online = 0
            if why is None:
                try:
                    st = os.lstat(lp(p))
                    if t == "file":
                        if mt is None:
                            why = "no scan date recorded - list it again (top, find...) first"
                        elif abs(st.st_mtime - mt) > 2:
                            why = "changed since the scan (modified %s) - rescan first" % fd(st.st_mtime)
                    elif t == "folder":
                        why, sz, online = self._folder_changed(p, mt, sz)
                except OSError:
                    why = "no longer exists"
            if why is None:
                np = os.path.normcase(p).rstrip("\\/")
                if any(np == s or np.startswith(s + os.sep) for s in seen):
                    why = "already included in a selected folder"
            if why:
                bad.append((p, why))
                continue
            ok.append((t, sz, mt, p))
            seen.append(os.path.normcase(p).rstrip("\\/"))
            svc = cloud_service(p) or ("a cloud sync service" if online else None)
            if svc:
                self.cloud.append((p, svc))
            if online:
                self.check_notes.append("%s holds %s in %d online-only files that exist only in the cloud."
                                        % (p, hs(online[1]), online[0]))
        return ok, bad

    def _folder_changed(self, p, newest, sz):
        """Re-measure a selected folder. Returns (reason or None, size now, (online files, bytes) or 0)."""
        node = find_node(self.top_node, p)
        if newest is None and node is None:
            return "no scan data for this folder - list it again first", sz, 0
        fsc, now = folder_now(p)
        changes = []
        if newest is not None and now.newest > newest + 2:
            changes.append("a file inside was changed or added on %s" % fd(now.newest))
        if node is not None and now.files != node.files:
            changes.append("%s files now, %s at the scan" % ("{:,}".format(now.files), "{:,}".format(node.files)))
        if changes:
            return "changed since the scan (%s) - rescan first" % "; ".join(changes), sz, 0
        if fsc.errors:
            self.check_notes.append("%s: %d items inside could not be read, so the size may be higher." % (p, fsc.errors))
        return None, now.size, ((fsc.cloud_files, fsc.cloud_bytes) if fsc.cloud_files else 0)

    def _confirm(self, title, items, bad, phrase, notes=(), source=None, warnings=()):
        if source:
            print("%sFrom the list: %s%s" % (C["d"], source, C["x"]))
        print("%s%s%s" % (C["b"], title, C["x"]))
        for i, (t, sz, mt, p) in enumerate(items, 1):
            print("  %3d  %-10s %-6s %s" % (i, hs(sz), t, p))
        if bad:
            print("%sLeft out for safety (%d):%s" % (C["y"], len(bad), C["x"]))
            for p, why in bad:
                print("       %s  %s- %s%s" % (p, C["d"], why, C["x"]))
        if not items:
            print("Nothing left to do.")
            return False
        print("%sTotal: %d items, %s%s" % (C["b"], len(items), hs(sum(r[1] for r in items)), C["x"]))
        for n in notes:
            print("  %s" % n)
        for w in warnings:
            print("%s  ! %s%s" % (C["r"], w, C["x"]))
        try:
            ans = input("%sType  %s  to go ahead (anything else cancels): %s" % (C["r"], phrase, C["x"]))
        except (EOFError, KeyboardInterrupt):
            ans = ""
        if ans.strip() != phrase:
            print("Cancelled - nothing was changed.")
            return False
        return True

    def _forget(self, path, action, size):
        """Update the in-memory tree after an item is moved/deleted."""
        np = os.path.normcase(path).rstrip("\\/")
        node = find_node(self.top_node, path)
        if node is not None and node is not self.top_node:
            parent, sz, nf = node.parent, node.size, node.files
            parent.children.pop(node.name, None)
            if self.cur is node or find_node(node, self.cur.path()) is not None:
                self.cur = parent
        else:
            parent, sz, nf = find_node(self.top_node, os.path.dirname(path.rstrip("\\/"))), size, 1
            if parent is not None:
                parent.own -= sz
        n = parent
        while n is not None:
            n.size -= sz
            n.files -= nf
            n = n.parent
        keep = lambda b: os.path.normcase(b[2]) != np and not os.path.normcase(b[2]).startswith(np + os.sep)
        self.sc.big = [b for b in self.sc.big if keep(b)]
        if getattr(self.sc, "media", None):
            self.sc.media = [b for b in self.sc.media if keep(b)]
        if getattr(self.sc, "docs", None):
            self.sc.docs = [b for b in self.sc.docs if keep(b)]
        self.sc.scanned_bytes -= sz
        self.sc.scanned_files -= nf
        if not hasattr(self.sc, "changes"):
            self.sc.changes = []
        self.sc.changes.append((action, sz, path))

    def _after(self):
        self.last_rows = (None, [])
        self.last_list = []
        if self.cache_file:
            save_cache(self.cache_file, self.top_node, self.sc, rotate=False)
        self.set_prompt()
        print("%sList cleared so numbers can't point at the wrong items - run ls/top/find again.%s" % (C["d"], C["x"]))

    def do_delete(self, arg):
        """delete <#s|all> [--permanent]   delete items from the last list (e.g. delete 1 3 5-7)
                 Default: to the Recycle Bin (restore from there). --permanent skips the Bin.
                 You see the full list and must type the confirmation shown. System
                 folders, Program Files, user profile folders etc. are always refused.
                 Files and folders that changed since the scan are left out (rescan first).
                 USB sticks and network drives have no Recycle Bin: you must type the
                 PERMANENTLY DELETE phrase. In OneDrive/Dropbox/Google Drive folders the
                 phrase ends in EVERYWHERE, because the cloud copy is deleted too."""
        permanent = "--permanent" in arg.split()
        arg = " ".join(a for a in arg.split() if a != "--permanent")
        if not permanent and not IS_WIN:
            print("The Recycle Bin is only available on Windows. Use  delete ... --permanent  here.")
            return
        items = self._pick(arg, "delete")
        if items is None:
            return
        items, bad = self._check(items)
        warnings = []
        no_bin = set()
        if not permanent:
            for t, sz, mt, p in items:
                why = no_recycle_bin(p)
                if why:
                    no_bin.add(p)
                    warnings.append("%s is on a %s, which has no Recycle Bin: it will be deleted PERMANENTLY." % (p, why))
        if permanent:
            title, phrase = "PERMANENTLY DELETE (no Recycle Bin, cannot be undone):", "PERMANENTLY DELETE %d" % len(items)
        elif no_bin:
            title, phrase = "Send to the Recycle Bin (where the drive has one):", "PERMANENTLY DELETE %d" % len(items)
        else:
            title, phrase = "Send to the Recycle Bin:", "DELETE %d" % len(items)
        if self.cloud:
            svcs = sorted(set(svc for _, svc in self.cloud))
            warnings.append("%s in a cloud-synced folder (%s). Deleting here also deletes it in the cloud and on every"
                            " device that syncs it." % (_n_items(len(self.cloud), len(items)), ", ".join(svcs)))
            phrase += " EVERYWHERE"
        if not self._confirm(title, items, bad, phrase, self.check_notes, getattr(self, "pick_desc", None), warnings):
            return
        done = 0
        for t, sz, mt, p in items:
            perm = permanent or p in no_bin
            err = remove_path(p) if perm else recycle(p)
            action = "delete-permanent" if perm else "recycle"
            log_action(action, sz, p, err or "ok")
            if err:
                print("  %sFAILED%s %s - %s" % (C["r"], C["x"], p, err))
            else:
                done += 1
                print("  %sdone%s   %s" % (C["g"], C["x"], p))
                self._forget(p, action, sz)
        print("%d of %d done. Log: %s" % (done, len(items), os.path.join(data_dir(), "actions.log")))
        self._after()

    def do_move(self, arg):
        """move <#s|all> [to <folder>]   move items from the last list to a holding folder
                 Default holding folder: <drive>\\_dsize_moved\\<date_time>\\ (keeps the
                 original folder structure). Undo with 'restore'. Same confirmation and
                 safety rules as delete. Moving out of a cloud-synced folder removes the
                 items from the cloud too: the phrase then ends in OUT OF THE CLOUD."""
        dest = None
        if " to " in " %s " % arg:
            arg, dest = (" %s " % arg).split(" to ", 1)
            dest = norm_root(dest)
        items = self._pick(arg, "move")
        if items is None:
            return
        items, bad = self._check(items)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        if dest is None:
            top = self.top_node.path()
            dest = os.path.join(os.path.splitdrive(top)[0] + os.sep if IS_WIN else top, "_dsize_moved", stamp)
        else:
            dest = os.path.join(dest, stamp)
        why = protected_reason(dest)
        if why:
            print("Refusing to move into %s (%s)." % (dest, why))
            return
        plan = []
        for t, sz, mt, p in items:
            rel = os.path.splitdrive(p)[1].lstrip("\\/")
            plan.append((t, sz, mt, p, os.path.join(dest, rel)))
        notes = ["Destination: %s" % dest]
        drives = set(os.path.splitdrive(os.path.normcase(x[3]))[0] for x in items)
        if IS_WIN and drives and drives != {os.path.splitdrive(os.path.normcase(dest))[0]}:
            notes.append("%sOther drive: files are copied then removed - slower, and needs free space there.%s" % (C["y"], C["x"]))
        notes.append("Undo later with:  restore %s" % stamp)
        notes += self.check_notes
        phrase, warnings = "MOVE %d" % len(items), []
        leaving = [(p, svc) for p, svc in self.cloud if cloud_service(dest) != svc]
        if leaving:
            svcs = sorted(set(svc for _, svc in leaving))
            warnings.append("%s in a cloud-synced folder (%s). Moving out removes it from the cloud and from every"
                            " device that syncs it; online-only files are downloaded first."
                            % (_n_items(len(leaving), len(items)), ", ".join(svcs)))
            phrase += " OUT OF THE CLOUD"
        if not self._confirm("Move to holding folder:", items, bad, phrase, notes, getattr(self, "pick_desc", None), warnings):
            return
        manifest = os.path.join(data_dir(), "moves_%s.csv" % stamp)
        done = 0
        with open(manifest, "w", newline="", encoding="utf-8-sig") as mf:
            w = csv.writer(mf)
            w.writerow(["original", "moved_to", "size_bytes", "type"])
            for t, sz, mt, p, target in plan:
                try:
                    if os.path.exists(lp(target)):
                        raise OSError("something already exists at %s" % target)
                    os.makedirs(lp(os.path.dirname(target)), exist_ok=True)
                    shutil.move(lp(p), lp(target))
                    err = None
                except (OSError, shutil.Error) as ex:
                    err = str(ex)
                log_action("move", sz, p, err or "-> %s" % target)
                if err:
                    print("  %sFAILED%s %s - %s" % (C["r"], C["x"], p, err))
                else:
                    done += 1
                    w.writerow([p, target, sz, t])
                    mf.flush()
                    print("  %sdone%s   %s" % (C["g"], C["x"], p))
                    self._forget(p, "move", sz)
        print("%d of %d moved to %s\nWhen you're sure, delete that folder yourself in Explorer; or undo with: restore %s"
              % (done, len(items), dest, stamp))
        self._after()

    def do_restore(self, arg):
        """restore [batch]   put back items from a 'move' (no argument lists the batches)"""
        batches = sorted(glob.glob(os.path.join(data_dir(), "moves_*.csv")))
        if not arg.strip():
            if not batches:
                print("No moves recorded.")
            for b in batches[-15:]:
                with open(b, newline="", encoding="utf-8-sig") as f:
                    rows = list(csv.DictReader(f))
                left = [r for r in rows if os.path.exists(lp(r["moved_to"]))]
                print("  %s  %d items, %s still in holding folder" % (os.path.basename(b)[6:-4], len(rows),
                                                                    hs(sum(int(r["size_bytes"]) for r in left))))
            if batches:
                print("Use: restore <batch>   e.g. restore %s" % os.path.basename(batches[-1])[6:-4])
            return
        name = arg.strip()
        fn = os.path.join(data_dir(), "moves_%s.csv" % ("" if name == "last" else name))
        if name == "last" and batches:
            fn = batches[-1]
        if not os.path.exists(fn):
            print("No batch '%s'. Type restore to list them." % name)
            return
        with open(fn, newline="", encoding="utf-8-sig") as f:
            rows = [r for r in csv.DictReader(f)]
        items, bad = [], []
        for r in rows:
            if not os.path.exists(lp(r["moved_to"])):
                bad.append((r["moved_to"], "not in the holding folder any more"))
            elif os.path.exists(lp(r["original"])):
                bad.append((r["original"], "something already exists at the original place"))
            else:
                items.append((r["type"], int(r["size_bytes"]), None, r["original"], r["moved_to"]))
        shown = [(t, sz, mt, p) for t, sz, mt, p, _ in items]
        if not self._confirm("Move back to the original places:", shown, bad, "RESTORE %d" % len(items)):
            return
        for t, sz, mt, p, src in items:
            try:
                os.makedirs(lp(os.path.dirname(p)), exist_ok=True)
                shutil.move(lp(src), lp(p))
                log_action("restore", sz, p, "ok")
                print("  %sdone%s   %s" % (C["g"], C["x"], p))
            except (OSError, shutil.Error) as ex:
                log_action("restore", sz, p, str(ex))
                print("  %sFAILED%s %s - %s" % (C["r"], C["x"], p, ex))
        print("Restored items are back on disk; rescan to see them in the tree.")

    # --- multimedia ---
    def do_media(self, arg):
        """media [video|audio|image] [n] [size] [*name*] [Ny] [new|old|name] [all]
                 list multimedia files under the current folder, biggest first (default 50)
                 video|audio|image  only that kind (also: movies, music, photos, pictures)
                 n          how many to show, e.g. 100
                 size       minimum size, e.g. 500MB  1GB  2m
                 *name*     name pattern, e.g. *holiday*  *.mkv  IMG_2019*
                 Ny         not modified for N years, e.g. 3y
                 new|old|name   sort newest first / oldest first / by name (default: biggest)
                 all        include program, Windows and AppData folders (hidden by default)
                 details    show a metadata line under each file (size in pixels, length, artist, camera...)
                 with ...   filter by metadata, e.g. with artist=adele / camera=canon / duration>10m (help meta)
                 e.g.  media video 1GB      media photos *2019*      media music new 100
                 Then: play <#s|all>, open <#>, show <#>, print, move, delete."""
        sc = self.sc
        if not hasattr(sc, "media"):
            print("This scan was made by an older dsize. Type  rescan  to build the media list.")
            return
        arg, mfilters, details = self._split_meta(arg)
        kinds, n, min_b, pats, yrs, order, include_app = set(), 50, 0, [], None, "size", False
        for tok in arg.split():
            low = tok.lower()
            if low in MEDIA_WORDS:
                kinds.add(MEDIA_WORDS[low])
            elif low.isdigit():
                n = int(low)
            elif parse_size(low) is not None:
                min_b = parse_size(low)
            elif low.endswith("y") and low[:-1].replace(".", "", 1).isdigit():
                yrs = float(low[:-1])
            elif low in ("new", "newest", "old", "oldest", "name"):
                order = low[:3] if low != "name" else "name"
            elif low in ("all", "--all", "system"):
                include_app = True
            elif low.startswith("."):
                pats.append("*" + low)
            else:
                pats.append(low if any(c in low for c in "*?") else "*" + low + "*")
        base = None if self.cur is self.top_node else os.path.normcase(self.cur.path().rstrip("\\/") + os.sep)
        cutoff = NOW - yrs * YEAR if yrs else None
        rows, hidden = [], 0
        for b in sc.media:
            sz, mt, p = b
            if sz < min_b or (cutoff and mt >= cutoff):
                continue
            k = media_kind(p)
            if kinds and k not in kinds:
                continue
            if base and not os.path.normcase(p).startswith(base):
                continue
            if pats and not any(fnmatch.fnmatch(os.path.basename(p).lower(), pt) for pt in pats):
                continue
            if not include_app and in_app_folder(p):
                hidden += 1
                continue
            rows.append(b)
        if mfilters:
            rows = self._meta_filter(rows, mfilters)
        by = {}
        for sz, mt, p in rows:
            r = by.setdefault(media_kind(p), [0, 0])
            r[0] += 1
            r[1] += sz
        print("%s%s media files, %s%s   %s" % (C["b"], "{:,}".format(len(rows)), hs(sum(r[0] for r in rows)), C["x"],
              "   ".join("%s: %s (%s)" % (k, "{:,}".format(by[k][0]), hs(by[k][1])) for k in ("video", "audio", "image") if k in by)))
        if order == "new":
            rows.sort(key=lambda r: r[1], reverse=True)
        elif order == "old":
            rows.sort(key=lambda r: r[1])
        elif order == "name":
            rows.sort(key=lambda r: os.path.basename(r[2]).lower())
        else:
            rows.sort(reverse=True)
        shown = rows[:n]
        for i, (sz, mt, p) in enumerate(shown, 1):
            k = media_kind(p)
            col = C["c"] if k == "video" else C["g"] if k == "audio" else C["y"]
            print("%4d  %s%-5s%s %-10s %s  %s" % (i, col, k, C["x"], hs(sz), fd(mt), p))
            if details or mfilters:
                print("        %s%s%s" % (C["d"], meta_summary(self._meta_for(p)), C["x"]))
        if len(rows) > n:
            print("%s      ... %d more (media ... %d to show all, or print to save the list)%s"
                  % (C["d"], len(rows) - n, len(rows), C["x"]))
        if hidden:
            print("%s      %d files in program/Windows/AppData folders hidden (add 'all' to include)%s"
                  % (C["d"], hidden, C["x"]))
        if not rows and not hidden:
            if mfilters:
                print("  No files match those metadata conditions here (see: help meta).")
            else:
                print("  Nothing matches. Images/audio are indexed from %s, everything else from %s."
                      % (hs(MEDIA_MIN), hs(sc.min_bytes)))
        if shown:
            self.remember("media %s in %s" % (arg.strip() or "all", self.cur.path()), [("file", a, b, c) for a, b, c in shown])
            print("%sNext: play 1  |  play 1-5  |  open 3  |  show 3 (in Explorer)  |  print  |  move/delete%s"
                  % (C["d"], C["x"]))

    # --- identical-file search (match) and the file memory (mem) ---
    def _scope(self, txt):
        """'all'/'here'/#/folder path -> Node, or None (message printed)."""
        sl = txt.strip().strip('"').lower()
        if sl in ("all", "scan", "everything", "home", "root", "top"):
            return self.top_node
        if sl in ("here", ".", "this", ""):
            return self.cur
        if sl.isdigit() and 0 < int(sl) <= len(self.last_list):
            return self.last_list[int(sl) - 1]
        p = txt.strip().strip('"')
        if os.path.isabs(p) or p[1:2] == ":":
            node = find_node(self.top_node, p)
        else:       # relative: try the current folder first, then the scan root
            node = (find_node(self.top_node, os.path.join(self.cur.path(), p))
                    or find_node(self.top_node, os.path.join(self.top_node.path(), p)))
        if node is None:
            print("'%s' is not a folder inside this scan (%s)." % (txt.strip(), self.top_node.path()))
        return node

    def _file_arg(self, text):
        """'#' from the last list or a path -> list of file paths (or None)."""
        text = text.strip().strip('"')
        desc, rows = self.last_rows
        if text and all(re.match(r"^(\d+(-\d+)?|all)$", t, re.I) for t in text.replace(",", " ").split()) \
                and not os.path.exists(text):
            if not rows:
                print("No list yet - list files first (top, find, media, old, match...) or give a full path.")
                return None
            picked = [rows[i] for i in parse_sel(text, len(rows))]
            folders = [r for r in picked if r[0] != "file"]
            if folders:
                print("Left out %d folder(s) - this works on files." % len(folders))
            return [r[3] for r in picked if r[0] == "file"]
        if not text:
            return []
        p = norm_root(text if os.path.isabs(text) or text[1:2] == ":" else os.path.join(self.cur.path(), text))
        return [p]

    def _same_size_files(self, scope, sizes, exclude):
        """{path: size} for files in scope whose size is in sizes (index for big sizes, disk walk otherwise)."""
        if min(sizes) >= self.sc.min_bytes:
            how = "file index"
            base = os.path.normcase(scope.path().rstrip("\\/") + os.sep)
            pool = {os.path.normcase(b[2]): b[2] for b in self.sc.big + list(getattr(self.sc, "media", []))
                    + list(getattr(self.sc, "docs", []))
                    if scope is self.top_node or os.path.normcase(b[2]).startswith(base)}
            out = {}
            for np, p in pool.items():
                if np in exclude:
                    continue
                try:
                    sz = os.stat(lp(p)).st_size
                except OSError:
                    continue
                if sz in sizes:
                    out[p] = sz
            return out, how
        print("  Includes files under %s - walking %s on disk. Ctrl+C stops." % (hs(self.sc.min_bytes), scope.path()))
        out, stack, seen, last = {}, [lp(scope.path())], 0, 0
        while stack:
            path = stack.pop()
            try:
                it = os.scandir(path)
            except OSError:
                continue
            with it:
                for e in it:
                    try:
                        st = e.stat(follow_symlinks=False)
                        attrs = getattr(st, "st_file_attributes", 0)
                        if Scanner.is_link(e, attrs, getattr(st, "st_reparse_tag", None)):
                            continue
                        if e.is_dir(follow_symlinks=False):
                            stack.append(e.path)
                            continue
                        seen += 1
                        if st.st_size in sizes and not attrs & CLOUD_ATTRS:
                            p = disp(e.path)
                            if os.path.normcase(p) not in exclude:
                                out[p] = st.st_size
                    except OSError:
                        pass
            if time.time() - last > 0.25:
                last = time.time()
                sys.stdout.write("\r  %s files checked, %d same size" % ("{:,}".format(seen), len(out)))
                sys.stdout.flush()
        sys.stdout.write("\r" + " " * 70 + "\r")
        return out, "disk walk"

    def _find_copies(self, targets, scope):
        """targets: [{'path','size','quick','sha256'(may be None)}] -> {target index: [copy paths]}."""
        exclude = set(os.path.normcase(t["path"]) for t in targets)
        cands, how = self._same_size_files(scope, set(t["size"] for t in targets), exclude)
        print("  %d other file(s) with a matching size in %s (%s)" % (len(cands), scope.path(), how))
        found = {}
        qcache, fcache = {}, {}
        try:
            for n, (p, sz) in enumerate(sorted(cands.items()), 1):
                sys.stdout.write("\r  comparing %d/%d %s" % (n, len(cands), os.path.basename(p)[:50].ljust(50)))
                sys.stdout.flush()
                for ti, t in enumerate(targets):
                    if t["size"] != sz:
                        continue
                    try:
                        if p not in qcache:
                            qcache[p] = quick_hash(p, sz)
                        if qcache[p] != t["quick"]:
                            continue
                        if t.get("sha256") is None:
                            t["sha256"] = full_hash(t["path"])
                        if p not in fcache:
                            fcache[p] = full_hash(p)
                        if fcache[p] != t["sha256"]:
                            continue
                        try:
                            if os.path.exists(lp(t["path"])) and os.path.samefile(lp(p), lp(t["path"])):
                                print("\r  (%s is the same file via a hard link - left out)" % p)
                                continue
                        except OSError:
                            pass
                        found.setdefault(ti, []).append(p)
                    except OSError as ex:
                        print("\r  could not read %s (%s)" % (p, ex))
                        break
        finally:
            sys.stdout.write("\r" + " " * 70 + "\r")
        return found

    def _copy_rows(self, paths, size):
        rows = []
        for p in sorted(paths, key=str.lower):
            try:
                rows.append(("file", size, os.stat(lp(p)).st_mtime, p))
            except OSError:
                pass
        return rows

    def do_match(self, arg):
        r"""match <#|file path> [in <#|folder path|here|all>]
                 find exact copies of one file, compared by content (SHA-256), not by name.
                 <#>      a file from the last list (top, find, media, old, diff...)
                 in here  search only the current folder;  in 3  folder #3 from ls;
                 in D:\Backup  any folder in the scan;  default: the whole scan
                 e.g.  media video   then   match 2          match "C:\Users\me\a.mp4" in here
                 Copies found become the list for print / show / open / move / delete.
                 To compare several files at once, put them in memory:  mem add 1 3 5  then  mem check"""
        text, scope_txt = self._split_in(arg, "all")
        if not text:
            print("Say which file: match <#> (from the last list) or match <full path>.")
            return
        files = self._file_arg(text)
        if not files:
            return
        if len(files) > 1:
            print("match takes one file. For several: mem add %s  then  mem check" % text)
            return
        src = files[0]
        if not os.path.isfile(lp(src)):
            print("Not a file (or no longer there): %s" % src)
            return
        scope = self._scope(scope_txt)
        if scope is None:
            return
        size = os.stat(lp(src)).st_size
        if size == 0:
            print("The file is empty - every empty file would match.")
            return
        print("%sSource:%s %s  (%s)" % (C["b"], C["x"], src, hs(size)))
        t = {"path": src, "size": size, "quick": quick_hash(src, size), "sha256": None}
        found = self._find_copies([t], scope)
        if t["sha256"]:
            print("  SHA-256 %s" % t["sha256"])
        rows = self._copy_rows(found.get(0, []), size)
        if not rows:
            print("  %sNo identical copies%s in %s." % (C["g"], C["x"], scope.path()))
            return          # keep the previous list so its numbers stay usable
        print("%s%d identical cop%s (%s could be freed):%s" % (C["b"], len(rows), "y" if len(rows) == 1 else "ies",
                                                            hs(size * len(rows)), C["x"]))
        for i, (tt, sz, mt, p) in enumerate(rows, 1):
            print("%4d  %-10s %s  %s" % (i, hs(sz), fd(mt), p))
        print("%sThe source is not in this list. Next: show 1 | open 1 | print | move 1 | delete 1%s" % (C["d"], C["x"]))
        self.remember("match %s" % os.path.basename(src), rows)

    do_same = do_match

    @staticmethod
    def _split_in(arg, default):
        low = " %s " % arg.lower()
        if " in " in low:
            i = low.rindex(" in ")
            full = " %s " % arg
            return full[:i].strip(), full[i + 4:].strip() or default
        return arg.strip(), default

    # memory basket
    def _mem_load(self):
        try:
            with open(os.path.join(data_dir(), "memory.json"), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return []

    def _mem_save(self, items):
        fn = os.path.join(data_dir(), "memory.json")
        with open(fn + ".tmp", "w", encoding="utf-8") as f:
            json.dump(items, f, indent=1)
        os.replace(fn + ".tmp", fn)
        self.set_prompt()

    def do_mem(self, arg):
        r"""mem                  show the files in memory (kept between sessions and drives)
                 mem add <#s|all|path>   remember files from the last list (e.g. mem add 1 3 5-7) or by path
                 mem check [in <#|folder|here|all>]   look for copies of ALL remembered files at once
                                     (default: the folder you are in now)
                 mem remove <#s|all>    forget some;   mem clear   forget all
                 Each file is fingerprinted (SHA-256) when added, so it can still be found later
                 even if the original is moved, renamed or deleted."""
        words = arg.split(None, 1)
        sub = words[0].lower() if words else "list"
        rest = words[1] if len(words) > 1 else ""
        if sub in ("list", "ls", "show"):
            return self._mem_list()
        if sub == "add":
            return self._mem_add(rest)
        if sub in ("remove", "rm", "del", "forget"):
            return self._mem_remove(rest)
        if sub == "clear":
            return self._mem_remove("all")
        if sub in ("check", "find", "match", "search"):
            return self._mem_check(rest)
        if sub == "in" or sub.startswith(("here", "all")):
            return self._mem_check(arg)
        print("Use: mem | mem add <#s|path> | mem check [in <folder>] | mem remove <#s> | mem clear")

    def _mem_list(self):
        items = self._mem_load()
        if not items:
            print("Memory is empty. Add files from any list:  mem add 1 3   or by path:  mem add \"D:\\x\\file.mp4\"")
            return
        print("%s%d file(s) in memory, %s%s" % (C["b"], len(items), hs(sum(i["size"] for i in items)), C["x"]))
        for n, it in enumerate(items, 1):
            gone = "" if os.path.exists(lp(it["path"])) else "  %s(original no longer there)%s" % (C["d"], C["x"])
            print("%4d  %-10s %s  %s%s%s  %s%s" % (n, hs(it["size"]), fd(it.get("mtime")), C["d"], it["sha256"][:12],
                                                C["x"], it["path"], gone))
        print("%sCheck them all:  mem check  (here)  |  mem check in all  |  mem check in D:\\Backup%s" % (C["d"], C["x"]))

    def _mem_add(self, text):
        if not text.strip():
            print("Say which: mem add 1 3 5-7 (from the last list), mem add all, or mem add <path>")
            return
        files = self._file_arg(text)
        if not files:
            return
        items = self._mem_load()
        have = {i["sha256"] for i in items}
        added = 0
        for p in files:
            if not os.path.isfile(lp(p)):
                print("  skipped (not a file): %s" % p)
                continue
            st = os.stat(lp(p))
            if st.st_size == 0:
                print("  skipped (empty file): %s" % p)
                continue
            sys.stdout.write("  fingerprinting %s (%s)..." % (os.path.basename(p), hs(st.st_size)))
            sys.stdout.flush()
            try:
                digest = full_hash(p)
            except OSError as ex:
                print(" could not read it (%s)" % ex)
                continue
            if digest in have:
                print(" already in memory (same content)")
                continue
            items.append({"path": p, "size": st.st_size, "mtime": st.st_mtime, "quick": quick_hash(p, st.st_size),
                          "sha256": digest, "added": time.strftime("%Y-%m-%d %H:%M")})
            have.add(digest)
            added += 1
            print(" done")
        self._mem_save(items)
        print("%d added - %d file(s) in memory. Go to any folder and type:  mem check" % (added, len(items)))

    def _mem_remove(self, text):
        items = self._mem_load()
        if not items:
            print("Memory is already empty.")
            return
        if not text.strip():
            print("Say which: mem remove 2  |  mem remove 1-3  |  mem clear")
            return
        drop = set(parse_sel(text, len(items)))
        keep = [it for i, it in enumerate(items) if i not in drop]
        self._mem_save(keep)
        print("Removed %d - %d file(s) left in memory." % (len(items) - len(keep), len(keep)))

    def _mem_check(self, text):
        items = self._mem_load()
        if not items:
            print("Memory is empty - add files first:  mem add 1 3")
            return
        _, scope_txt = self._split_in(text if " in " in " %s " % text.lower() else "x in " + (text or "here"), "here")
        scope = self._scope(scope_txt)
        if scope is None:
            return
        print("%sLooking for %d remembered file(s) in %s%s" % (C["b"], len(items), scope.path(), C["x"]))
        targets = [dict(it) for it in items]
        found = self._find_copies(targets, scope)
        rows, total = [], 0
        for ti, it in enumerate(items):
            copies = self._copy_rows(found.get(ti, []), it["size"])
            head = "%s#%d %s%s (%s)" % (C["b"], ti + 1, os.path.basename(it["path"]), C["x"], hs(it["size"]))
            if not copies:
                print("%s - %sno copies%s" % (head, C["g"], C["x"]))
                continue
            print("%s - %d cop%s:" % (head, len(copies), "y" if len(copies) == 1 else "ies"))
            for c in copies:
                rows.append(c)
                total += c[1]
                print("%4d  %-10s %s  %s" % (len(rows), hs(c[1]), fd(c[2]), c[3]))
        if rows:
            print("%s%d cop%s found, %s. The remembered originals are never in this list.%s"
                  % (C["b"], len(rows), "y" if len(rows) == 1 else "ies", hs(total), C["x"]))
            print("%sNext: show 1 | open 1 | print | move 1-3 | delete 2%s" % (C["d"], C["x"]))
            self.remember("mem check in %s" % scope.path(), rows)
        else:
            print("No copies of any remembered file in %s." % scope.path())

    # --- metadata ---
    def _split_meta(self, arg):
        """Pull 'with <filters>' and 'details' out of a media/docs argument string."""
        filters = []
        m = re.search(r"(?:^|\s)(?:with|where)\s+(.+)$", arg, re.I)
        if m:
            filters = parse_meta_filters(m.group(1))
            arg = arg[:m.start()]
        toks = arg.split()
        details = any(t.lower() in ("details", "detail", "meta") for t in toks)
        return " ".join(t for t in toks if t.lower() not in ("details", "detail", "meta")), filters, details

    def _meta_for(self, p):
        if getattr(self, "_mcache", None) is None:
            try:
                with open(os.path.join(data_dir(), "meta_cache.pkl"), "rb") as f:
                    self._mcache = pickle.load(f)
            except Exception:
                self._mcache = {}
        try:
            st = os.stat(lp(p))
        except OSError:
            return {"_error": "file not found"}
        key = (os.path.normcase(p), st.st_size, st.st_mtime)
        m = self._mcache.get(key)
        if m is None:
            m = file_meta(p, st.st_size)
            self._mcache[key] = m
            self._mdirty = True
        return m

    def _meta_save(self):
        if getattr(self, "_mdirty", False):
            try:
                items = list(self._mcache.items())[-200000:]
                with open(os.path.join(data_dir(), "meta_cache.pkl"), "wb") as f:
                    pickle.dump(dict(items), f, protocol=pickle.HIGHEST_PROTOCOL)
                self._mdirty = False
            except Exception:
                pass

    def _meta_filter(self, rows, filters):
        desc = "  ".join(("%s%s%s" % (name, op, val)) if keys else '"%s"' % val for keys, op, val, name in filters)
        print("Reading metadata of %d file(s) for: %s   (Ctrl+C stops and keeps what was found)" % (len(rows), desc))
        kept, last = [], 0
        try:
            for i, b in enumerate(rows, 1):
                if time.time() - last > 0.25:
                    last = time.time()
                    sys.stdout.write("\r  %d/%d  %d match  %s" % (i, len(rows), len(kept), os.path.basename(b[2])[:40].ljust(40)))
                    sys.stdout.flush()
                if meta_matches(self._meta_for(b[2]), filters):
                    kept.append(b)
        except KeyboardInterrupt:
            print("\n  %sStopped early - results are partial.%s" % (C["y"], C["x"]))
        sys.stdout.write("\r" + " " * 90 + "\r")
        self._meta_save()
        return kept

    def do_meta(self, arg):
        """meta <#s>     show the metadata of items from the last list, e.g.  meta 1   meta 1-5
                 photos: camera, date taken, size in pixels, lens, ISO, exposure, GPS
                 music: title, artist, album, year, genre, track, length, bitrate
                 video: length, width x height, title, date recorded (MP4/MOV/MKV/AVI)
                 documents: title, author, last saved by, company, created/modified, pages/words/slides
                 Search by metadata with 'with' in media and docs (all conditions must match):
                   media photos with camera=canon year=2019     media music with artist=adele
                   media video with duration>10m width>=1920    docs with author=chokepoint
                   docs pdf with title=invoice pages>10         media with holiday   (word in any field)
                 Operators: = (contains)  !=  >  <  >=  <=   Durations: 90s, 10m, 1h, 1:30:00
                 Add 'details' to media/docs to show a metadata line under each file."""
        rows = self._items(arg, "meta")
        if not rows:
            return
        for t, sz, mt, p in rows[:20]:
            print("%s%s%s" % (C["b"], p, C["x"]))
            if t != "file":
                print("  (folder)")
                continue
            try:
                st = os.stat(lp(p))
            except OSError:
                print("  (no longer there)")
                continue
            print("  %-18s %s" % ("Size", hs(st.st_size)))
            print("  %-18s %s" % ("Modified (disk)", fdt(st.st_mtime)))
            if IS_WIN:
                print("  %-18s %s" % ("Created (disk)", fdt(st.st_ctime)))
            m = self._meta_for(p)
            shown = 0
            for key, label in META_LABELS:
                if key in m and m[key] not in ("", None):
                    print("  %-18s %s" % (label, meta_fmt(key, m[key])))
                    shown += 1
            if m.get("_error"):
                print("  %s(could not read the file's metadata: %s)%s" % (C["y"], m["_error"], C["x"]))
            elif not shown:
                print("  %s(no metadata found - this file type may not carry any, or isn't supported)%s" % (C["d"], C["x"]))
        if len(rows) > 20:
            print("%s(showing the first 20 of %d)%s" % (C["d"], len(rows), C["x"]))
        self._meta_save()

    # --- documents ---
    def do_docs(self, arg):
        r"""docs [pdf|word|excel|ppt|text] [n] [size] [*name*|word] [Ny] [new|old|name] [all] [contains <keywords>]
                 list documents under the current folder, biggest first (default 50)
                 pdf|word|excel|ppt|text   only that kind (several allowed; also: doc, xls, slides, txt)
                 n           how many to show, e.g. 100
                 size        minimum size, e.g. 5MB
                 *name* or a plain word   match the FILE NAME, e.g.  docs invoice   docs *2023*.pdf
                 Ny          not modified for N years, e.g. 3y
                 new|old|name   sort newest first / oldest first / by name
                 all         include program, Windows and AppData folders (hidden by default)
                 details     show a metadata line under each file (title, author, pages...)
                 with ...    filter by metadata, e.g. with author=chokepoint pages>10 (see: help meta)
                 contains <keywords>   search INSIDE the documents (case-insensitive, all words must
                             appear; use quotes for an exact phrase): docs word contains "annual report"
                 Inside-search reads Word/Excel/PowerPoint (.docx .xlsx .pptx and OpenDocument) fully,
                 text files fully, old .doc/.xls/.ppt mostly, and PDFs best-effort (scanned PDFs have no text).
                 Then: open <#>, show <#>, print, mem add, move, delete."""
        sc = self.sc
        if not hasattr(sc, "docs"):
            print("This scan was made by an older dsize. Type  rescan  to build the document list.")
            return
        # split off "contains ..." (everything after it is the keyword search)
        m = re.search(r"(?:^|\s)(?:contains|has)\s+(.+)$", arg, re.I)
        terms = []
        if m:
            q = m.group(1).strip()
            arg = arg[:m.start()]
            terms = [(a or b).lower() for a, b in re.findall(r'"([^"]+)"|(\S+)', q)]
        arg, mfilters, details = self._split_meta(arg)
        kinds, n, min_b, pats, yrs, order, include_app = set(), 50, 0, [], None, "size", False
        for tok in arg.split():
            low = tok.lower()
            if low in DOC_WORDS:
                kinds.add(DOC_WORDS[low])
            elif low.isdigit():
                n = int(low)
            elif parse_size(low) is not None:
                min_b = parse_size(low)
            elif low.endswith("y") and low[:-1].replace(".", "", 1).isdigit():
                yrs = float(low[:-1])
            elif low in ("new", "newest", "old", "oldest", "name"):
                order = low[:3] if low != "name" else "name"
            elif low in ("all", "--all", "system"):
                include_app = True
            elif low.startswith("."):
                pats.append("*" + low)
            else:
                pats.append(low if any(c in low for c in "*?") else "*" + low + "*")
        base = None if self.cur is self.top_node else os.path.normcase(self.cur.path().rstrip("\\/") + os.sep)
        cutoff = NOW - yrs * YEAR if yrs else None
        rows, hidden = [], 0
        for b in sc.docs:
            sz, mt, p = b
            if sz < min_b or (cutoff and mt >= cutoff):
                continue
            k = doc_kind(p)
            if kinds and k not in kinds:
                continue
            if base and not os.path.normcase(p).startswith(base):
                continue
            if pats and not any(fnmatch.fnmatch(os.path.basename(p).lower(), pt) for pt in pats):
                continue
            if not include_app and in_app_folder(p):
                hidden += 1
                continue
            rows.append(b)
        if mfilters:
            rows = self._meta_filter(rows, mfilters)
        snippets, unread, stopped = {}, [], False
        if terms:
            print("Searching inside %d document(s) for %s ... (Ctrl+C stops and shows what was found so far)"
                  % (len(rows), " + ".join('"%s"' % t for t in terms)))
            hits, last = [], 0
            try:
                for i, b in enumerate(rows, 1):
                    if time.time() - last > 0.25:
                        last = time.time()
                        sys.stdout.write("\r  %d/%d  %d found  %s" % (i, len(rows), len(hits), os.path.basename(b[2])[:40].ljust(40)))
                        sys.stdout.flush()
                    text, why = doc_text(b[2], b[0])
                    if text is None:
                        unread.append((b[2], why))
                        continue
                    low = text.lower()
                    if all(t in low for t in terms):
                        hits.append(b)
                        j = low.find(terms[0])
                        snip = text[max(0, j - 50): j + len(terms[0]) + 60]
                        snippets[b[2]] = re.sub(r"\s+", " ", "".join(c if c.isprintable() else " " for c in snip)).strip()
            except KeyboardInterrupt:
                stopped = True
            sys.stdout.write("\r" + " " * 90 + "\r")
            rows = hits
        by = {}
        for sz, mt, p in rows:
            r = by.setdefault(doc_kind(p), [0, 0])
            r[0] += 1
            r[1] += sz
        print("%s%s document(s), %s%s   %s" % (C["b"], "{:,}".format(len(rows)), hs(sum(r[0] for r in rows)), C["x"],
              "   ".join("%s: %s (%s)" % (k, "{:,}".format(by[k][0]), hs(by[k][1])) for k in DOC_ORDER if k in by)))
        if order == "new":
            rows.sort(key=lambda r: r[1], reverse=True)
        elif order == "old":
            rows.sort(key=lambda r: r[1])
        elif order == "name":
            rows.sort(key=lambda r: os.path.basename(r[2]).lower())
        else:
            rows.sort(reverse=True)
        shown = rows[:n]
        for i, (sz, mt, p) in enumerate(shown, 1):
            print("%4d  %s%-5s%s %-10s %s  %s" % (i, C["c"], doc_kind(p), C["x"], hs(sz), fd(mt), p))
            if details or mfilters:
                print("        %s%s%s" % (C["d"], meta_summary(self._meta_for(p)), C["x"]))
            if p in snippets:
                print("        %s...%s...%s" % (C["d"], snippets[p], C["x"]))
        if len(rows) > n:
            print("%s      ... %d more (docs ... %d to show all, or print to save the list)%s" % (C["d"], len(rows) - n, len(rows), C["x"]))
        if hidden:
            print("%s      %d in program/Windows/AppData folders hidden (add 'all' to include)%s" % (C["d"], hidden, C["x"]))
        if stopped:
            print("%s      Search stopped early - results above are partial.%s" % (C["y"], C["x"]))
        if unread:
            kinds_u = {}
            for p, why in unread:
                kinds_u[why] = kinds_u.get(why, 0) + 1
            print("%s      Could not search inside %d file(s): %s%s" % (C["y"], len(unread),
                  ", ".join("%d %s" % (c, w) for w, c in sorted(kinds_u.items(), key=lambda kv: -kv[1])), C["x"]))
        if not rows and not hidden:
            print("  No documents %s here." % ("contain %s" % " + ".join('"%s"' % t for t in terms) if terms else "match"))
        if shown:
            self.remember("docs %s in %s" % (arg.strip() or "all", self.cur.path()), [("file", a, b, c) for a, b, c in shown])
            print("%sNext: open 1  |  show 1  |  print  |  mem add 1  |  move/delete%s" % (C["d"], C["x"]))

    def _items(self, arg, verb):
        rows = self._pick(arg, verb)
        if rows is None:
            return None
        missing = [r for r in rows if not os.path.exists(lp(r[3]))]
        for r in missing:
            print("  %s no longer exists" % r[3])
        return [r for r in rows if r not in missing]

    def do_open(self, arg):
        """open [#]      open item # from the last list with its default app (video plays, photo opens);
                 no number: open the current folder in Explorer"""
        if not arg.strip():
            err = launch(self.cur.path())
            if err:
                print(err)
            return
        rows = self._items(arg, "open")
        if not rows:
            return
        if len(rows) > 5:
            print("That would open %d windows - pick up to 5, or use 'play' for a playlist." % len(rows))
            return
        for t, sz, mt, p in rows:
            if t == "file" and os.path.splitext(p)[1].lower() in RUNNABLE:
                print("  Not opening %s - it would run a program. Use  show  to see it in Explorer." % p)
                continue
            self._launch(p)

    def do_show(self, arg):
        """show <#>     show item # from the last list selected in Explorer (no number: current folder)"""
        if not arg.strip():
            return self.do_open("")
        rows = self._items(arg, "show")
        for t, sz, mt, p in (rows or [])[:5]:
            print("  %s" % p)
            if IS_WIN:
                import subprocess
                subprocess.Popen('explorer /select,"%s"' % p)

    def do_play(self, arg):
        """play <#s|all>  play items from the last list: one file opens in its player;
                 several audio/video files become a playlist (e.g. play 1-10, play all).
                 Several photos open the first one - use the arrow keys in the viewer for the rest."""
        rows = self._items(arg, "play")
        if not rows:
            return
        files = [r for r in rows if r[0] == "file" and media_kind(r[3])]
        if not files:
            print("Nothing playable selected - play works on video, audio and image files (see 'media').")
            return
        av = [r for r in files if media_kind(r[3]) in ("video", "audio")]
        if len(files) == 1 or not av:
            return self._launch(files[0][3])
        pl = os.path.join(data_dir(), "playlist.m3u8")
        with open(pl, "w", encoding="utf-8") as f:
            f.write("#EXTM3U\n")
            for t, sz, mt, p in av:
                f.write("#EXTINF:-1,%s\n%s\n" % (os.path.splitext(os.path.basename(p))[0], p))
        print("Playlist of %d files (%s): %s" % (len(av), hs(sum(r[1] for r in av)), pl))
        if len(av) < len(files):
            print("  (%d photos left out of the playlist)" % (len(files) - len(av)))
        self._launch(pl)

    def _launch(self, p):
        print("  opening %s" % p)
        err = launch(p)
        if err:
            print("  %sCould not open it: %s%s  (Is an app set for this file type? Try: show)" % (C["y"], err, C["x"]))

    def do_quit(self, arg):
        """quit         exit"""
        return True

    do_exit = do_q = do_quit

    def do_help(self, arg):
        if arg:
            return cmd.Cmd.do_help(self, arg)
        print("dsize %s - TreeSize-style disk auditor" % VERSION)
        print("%sDrives  %s  drives | drive <#|letter|path> [--rescan] | rescan" % (C["b"], C["x"]))
        print("%sNavigate%s  ls [n] | cd <#|#,#,#|name|path|..> | up [n] | home | tree [depth] [minGB] | open" % (C["b"], C["x"]))
        print("%sAnalyse %s  top [n] | old [years] [n] | find <pattern> | ext | age | hogs | info | diff [n]" % (C["b"], C["x"]))
        print("%sCompare %s  match <#|file> [in <#|folder|here|all>]   (exact copies by SHA-256)" % (C["b"], C["x"]))
        print("%sMemory  %s  mem | mem add <#s|path> | mem check [in <#|folder|here|all>] | mem remove <#s> | mem clear"
              % (C["b"], C["x"]))
        print("%sReports %s  print [name] (save last result as checklist) | ticked [file] | export [file.csv]" % (C["b"], C["x"]))
        print("%sMeta    %s  meta <#s> | media/docs ... with artist=x camera=y author=z year>=2019 duration>10m | details"
              % (C["b"], C["x"]))
        print("%sDocs    %s  docs [pdf|word|excel|ppt|text] [n] [size] [name] [Ny] [new|old|name] [all] [contains <keywords>]"
              % (C["b"], C["x"]))
        print("%sMedia   %s  media [video|audio|image] [n] [size] [*name*] [Ny] [new|old|name] [all] | play <#s> | open <#> | show <#>"
              % (C["b"], C["x"]))
        print("%sChange  %s  delete <#s|all> [--permanent] | move <#s|all> [to <folder>] | restore [batch]" % (C["b"], C["x"]))
        print("          quit       (help <command> for details)")
        print("%sScanning is read-only. delete/move always show the list and need a typed confirmation.%s" % (C["d"], C["x"]))


def cache_path(root):
    tag = "".join(ch if ch.isalnum() else "_" for ch in norm_root(root)).strip("_") or "root"
    return os.path.join(data_dir(), "scan_%s.pkl" % tag)


def prev_path(cp):
    return cp[:-4] + ".prev.pkl"


def save_cache(cp, root, sc, rotate=True):
    try:
        if rotate and os.path.exists(cp):
            os.replace(cp, prev_path(cp))     # keep the previous scan for 'diff'
        tmp = cp + ".tmp"
        with open(tmp, "wb") as f:
            pickle.dump((root, sc), f, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(tmp, cp)
    except Exception as ex:
        print("(could not save scan cache: %s)" % ex)


DRIVE_KINDS = {2: "USB/removable", 3: "local disk", 4: "network", 5: "CD/DVD", 6: "RAM disk"}


def list_drives():
    """[(root, kind, label, DiskUsage or None)] for every connected drive."""
    if not IS_WIN:
        try:
            du = DiskUsage(*shutil.disk_usage("/"))
        except OSError:
            du = None
        return [("/", "local disk", "", du)]
    import ctypes
    k = ctypes.windll.kernel32
    k.SetErrorMode(1)    # SEM_FAILCRITICALERRORS: no "insert a disk" pop-ups for empty card readers/DVD drives
    mask = k.GetLogicalDrives()
    out = []
    for i in range(26):
        if not (mask >> i) & 1:
            continue
        root = "%s:\\" % chr(65 + i)
        t = k.GetDriveTypeW(root)
        if t < 2:
            continue
        label = ctypes.create_unicode_buffer(261)
        if not k.GetVolumeInformationW(root, label, 261, None, None, None, None, 0):
            label.value = ""
        try:
            du = DiskUsage(*shutil.disk_usage(root))
        except OSError:
            du = None
        out.append((root, DRIVE_KINDS.get(t, "drive"), label.value, du))
    return out


def show_drives(drives, current=None):
    print("%s    #  Drive  %-20s %-13s %9s %9s %9s  %-20s %s%s" % (C["b"], "Label", "Type", "Size", "Used", "Free",
                                                                   "", "Saved scan", C["x"]))
    for i, (root, kind, label, du) in enumerate(drives, 1):
        cp = cache_path(root)
        saved = time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(cp))) if os.path.exists(cp) else "-"
        mark = "*" if current and os.path.normcase(root) == os.path.normcase(current) else " "
        if du:
            frac = du.used / float(du.total or 1)
            col = C["r"] if frac > 0.9 else C["y"] if frac > 0.75 else ""
            print("%s  %s%2d  %-5s  %-20s %-13s %9s %9s %9s  %s %3.0f%%  %s%s" % (
                col, mark, i, root, label[:20], kind, hs(du.total), hs(du.used), hs(du.free), bar(frac, 15),
                frac * 100, saved, C["x"]))
        else:
            print("%s  %s%2d  %-5s  %-20s %-13s  (not ready - no disk inserted or no access)%s" % (
                C["d"], mark, i, root, label[:20], kind, C["x"]))
    if current:
        print("%s  * = the drive you are looking at%s" % (C["d"], C["x"]))


def parse_drive_choice(text, drives):
    """'1 3', 'C D', 'c: e:', 'all' or a folder path -> list of paths. Raises ValueError."""
    text = text.strip().strip('"')
    if not text:
        raise ValueError("Nothing chosen.")
    out = []
    for tok in text.replace(",", " ").split():
        letter = tok.rstrip("\\/:")
        if tok.lower() == "all":
            out += [d[0] for d in drives if d[3]]
        elif tok.isdigit():
            i = int(tok)
            if not 1 <= i <= len(drives):
                raise ValueError("There is no drive number %d (1-%d)." % (i, len(drives)))
            if not drives[i - 1][3]:
                raise ValueError("%s is not ready (no disk inserted or no access)." % drives[i - 1][0])
            out.append(drives[i - 1][0])
        elif len(letter) == 1 and letter.isalpha() and len(tok) <= 3:
            hit = next((d for d in drives if d[0][0].upper() == letter.upper()), None)
            if hit is None:
                raise ValueError("No drive %s: is connected." % letter.upper())
            if not hit[3]:
                raise ValueError("%s is not ready (no disk inserted or no access)." % hit[0])
            out.append(hit[0])
        else:
            p = norm_root(text)
            if os.path.isdir(p):
                return [p]
            raise ValueError("'%s' is not a drive number, a drive letter or an existing folder." % text)
    seen, uniq = set(), []
    for p in out:
        if os.path.normcase(p) not in seen:
            seen.add(os.path.normcase(p))
            uniq.append(p)
    return uniq


def pick_start(load=False):
    """Ask which drive(s) to scan. Returns [(path, load)]; empty list = quit."""
    drives = list_drives()
    ready = [d[0] for d in drives if d[3]]
    default = next((r for r in ready if r.upper().startswith("C:")), ready[0] if ready else None)
    print("%sConnected drives%s" % (C["b"], C["x"]))
    show_drives(drives)
    while True:
        try:
            ans = input("\nScan which?  number(s) or letter(s), e.g.  1   or  C D   or  all   - or a folder path\n"
                        "(Enter = %s, q = quit) > " % (default or "-"))
        except (EOFError, KeyboardInterrupt):
            return []
        if ans.strip().lower() in ("q", "quit", "exit"):
            return []
        try:
            if ans.strip():
                chosen = parse_drive_choice(ans, drives)
            elif default:
                chosen = [default]
            else:
                raise ValueError("No drive is ready.")
            break
        except ValueError as ex:
            print(ex)
    saved = [p for p in chosen if os.path.exists(cache_path(p))]
    if saved and not load:
        try:
            ans = input("Saved scans exist for %s.\nUse them instead of scanning again?  y = use saved, Enter = scan now: "
                        % ", ".join("%s (%s)" % (norm_root(p), fd(os.path.getmtime(cache_path(p)))) for p in saved))
        except (EOFError, KeyboardInterrupt):
            return []
        load = ans.strip().lower() in ("y", "yes")
    return [(p, load) for p in chosen]


def open_scan(path, load, min_mb):
    """Load the saved scan (if asked and present) or scan now. Returns (root, sc, cache_file).
    Ctrl+C during a scan raises KeyboardInterrupt."""
    cp = cache_path(path)
    if load and os.path.exists(cp):
        with open(cp, "rb") as f:
            root, sc = pickle.load(f)
        print("Loaded scan of %s from %s" % (sc.root, time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(cp)))))
        if min_mb is not None and min_mb * 1024 * 1024 != sc.min_bytes:
            print("%sNote: this scan indexed files >= %s; --min only applies to a new scan.%s"
                  % (C["y"], hs(sc.min_bytes), C["x"]))
        return root, sc, cp
    if load:
        print("No saved scan of %s yet - scanning now." % norm_root(path))
    print("Scanning %s  (read-only, Ctrl+C to stop)" % norm_root(path))
    sc = Scanner(path, 10 if min_mb is None else min_mb)
    root = sc.scan()
    save_cache(cp, root, sc)
    return root, sc, cp


def main():
    ap = argparse.ArgumentParser(description="Lightweight TreeSize-style disk auditor.")
    ap.add_argument("path", nargs="*", help="drive(s) or folder(s) to scan; leave out to pick from a list")
    ap.add_argument("--load", action="store_true", help="reuse the last saved scan instead of rescanning")
    ap.add_argument("--min", type=float, default=None, help="index files >= this many MB (default 10)")
    ap.add_argument("--version", action="version", version="dsize %s" % VERSION)
    a = ap.parse_args()

    sys.setrecursionlimit(10000)
    print("%sdsize %s%s - disk space auditor" % (C["b"], VERSION, C["x"]))
    if IS_WIN:
        try:
            import ctypes
            if not ctypes.windll.shell32.IsUserAnAdmin():
                print("%sTip: run as Administrator (dsize-admin.cmd) for a complete scan.%s" % (C["y"], C["x"]))
        except Exception:
            pass
    picks = [(p, a.load) for p in a.path] if a.path else pick_start(a.load)
    opened = []
    for p, load in picks:
        try:
            opened.append(open_scan(p, load, a.min))
        except KeyboardInterrupt:
            print("\nStopped.")
            break
    if not opened:
        return
    b = Browser(*opened[0], min_mb=a.min)
    for root, sc, cp in opened[1:]:
        b.scans[os.path.normcase(sc.root)] = (root, sc, cp)
    print()
    b.do_info("")
    if len(opened) > 1:
        print("\n%sScanned: %s. Showing %s - switch with:  drive <letter>   (drives lists them all)%s"
              % (C["g"], ", ".join(o[1].root for o in opened), opened[0][1].root, C["x"]))
    print("\nType 'help' for commands.\n")
    b.do_ls("")
    try:
        b.cmdloop()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
