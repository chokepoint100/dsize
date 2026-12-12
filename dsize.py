#!/usr/bin/env python3
r"""
dsize.py - lightweight disk space auditor (stdlib only, Python 3.9+).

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
import base64
import builtins
import cmd
import collections
import csv
import fnmatch
import glob
import hashlib
import heapq
import io
import json
import os
import pickle
import platform
import random
import re
import shutil
import stat
import struct as _st
import sys
import threading
import time
import unicodedata
import zlib

VERSION = "1.17"
IS_WIN = os.name == "nt"
NOW = time.time()
YEAR = 365.25 * 86400
DiskUsage = collections.namedtuple("DiskUsage", "total used free")   # shutil's own type can't be pickled
AGE_BUCKETS = [(1, "< 1 year"), (2, "1-2 years"), (3, "2-3 years"), (5, "3-5 years"), (99, "5+ years")]

# Windows file attributes and reparse tags
REPARSE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
HAS_ATTRS = hasattr(os.stat_result, "st_file_attributes")   # Windows: DirEntry.stat carries the attributes
ATTR_SYSTEM = 0x4
ATTR_SPARSE = 0x200
ATTR_READONLY = 0x1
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
           "system volume information", "windows.old", "$windows.~bt", "$windows.~ws",
           # 1.12.6: more top-level system folders
           "recovery", "boot", "$winreagent", "msocache", "perflogs", "$sysreset", "$getcurrent", "esd", "drivers"}
RUNNABLE = {".exe", ".com", ".bat", ".cmd", ".ps1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".msi", ".msp",
            ".scr", ".pif", ".lnk", ".hta", ".cpl", ".reg", ".jar", ".url", ".appref-ms"}


def media_kind(path):
    return MEDIA_EXT.get(os.path.splitext(path)[1].lower())


def in_app_folder(path):
    """True for program/system folders and AppData (game assets, caches, app icons)."""
    parts = [x for x in os.path.splitdrive(path.lower())[1].replace("/", "\\").split("\\") if x]
    return bool(parts) and (parts[0] in APP_TOP or "appdata" in parts[:-1])


# ---------- 1.12.6: system and app files (Chokepoint Labs: "default protection ... from sys/app config files") ----------
# dupes, similar, empty, inactive and old leave these out unless the word  system  is added; delete/move of one
# gets an extra red warning. ONE place decides, for every command: system_reason().
SYSTEM_EXTS = {
    ".dll", ".sys", ".exe", ".com", ".drv", ".ocx", ".cpl", ".scr", ".efi", ".ax", ".tlb", ".mui", ".mun",
    ".msi", ".msp", ".msu", ".cab", ".cat", ".inf", ".pnf", ".manifest", ".config", ".ini", ".reg", ".pol",
    ".dat", ".hve", ".regtrans-ms", ".blf", ".etl", ".evtx", ".pyd", ".so", ".dylib", ".node", ".jar", ".winmd"}
SYSTEM_DIR_NAMES = {"appdata", "node_modules", "site-packages", "dist-packages", "__pycache__", ".git", ".svn",
                    ".venv", "venv", ".gradle", ".m2", ".nuget", ".cargo", ".rustup", ".npm", ".conda", "winsxs",
                    "system32", "syswow64", "driverstore"}
UNIX_SYSTEM_TOP = {"bin", "boot", "dev", "etc", "lib", "lib32", "lib64", "libx32", "proc", "sbin", "sys", "usr", "var",
                   "opt", "snap", "run", "srv"}
_app_dir_cache = {}


def _is_app_dir(folder):
    """A folder holding an .exe next to a .dll (an installed or portable program, dsize's own folder too)."""
    key = os.path.normcase(folder)
    hit = _app_dir_cache.get(key)
    if hit is None:
        exe = dll = False
        try:
            with os.scandir(lp(folder)) as it:
                for e in it:
                    ext = os.path.splitext(e.name)[1].lower()
                    exe = exe or ext == ".exe"
                    dll = dll or ext in (".dll", ".pyd")
                    if exe and dll:
                        break
        except OSError:
            pass
        hit = _app_dir_cache[key] = exe and dll
    return hit


def system_reason(path, is_file=None, deep=True):
    """Why a file or folder counts as a system/app file that dsize leaves out by default, or None.
    deep=False skips the on-disk 'program folder' check (only names and locations are used)."""
    full = disp(path)
    p = os.path.normcase(full).rstrip("\\/")
    rest = re.sub(r"^(\\\\\?\\)?[a-z]:", "", full.lower())          # works for Windows paths on any OS (tests)
    parts = [x for x in rest.replace("/", "\\").split("\\") if x]
    if not parts:
        return None
    if is_file is None:
        is_file = os.path.isfile(lp(full))
    dirs = parts[:-1] if is_file else parts
    if IS_WIN or "\\" in full:
        if dirs and dirs[0] in APP_TOP:
            return "Windows or program folder (%s)" % dirs[0]
    elif dirs and dirs[0] in UNIX_SYSTEM_TOP:
        return "system folder (/%s)" % dirs[0]
    for d in dirs:
        if d in SYSTEM_DIR_NAMES or (not IS_WIN and d in (".config", ".local", ".cache", ".mozilla")):
            return "app data or program files (%s)" % d
    if is_file:
        ext = os.path.splitext(parts[-1])[1]
        if ext in SYSTEM_EXTS:
            return "program or settings file (%s)" % ext
        if parts[-1] in ("ntuser.dat", "usrclass.dat", "desktop.ini", "thumbs.db", "iconcache.db"):
            return "Windows settings file"
    here = os.path.normcase(os.path.dirname(os.path.abspath(sys.argv[0] or __file__)))
    if p == here or p.startswith(here + os.sep):
        return "dsize's own folder"
    if deep:
        d = os.path.dirname(full.rstrip("\\/")) if is_file else full.rstrip("\\/")
        for _ in range(4):                       # the folder itself and up to 3 above it
            if not d or os.path.dirname(d) == d:
                break
            if _is_app_dir(d):
                return "inside a program's folder (%s)" % os.path.basename(d)
            d = os.path.dirname(d)
    return None


def skip_note(n, what="system/app files"):
    """'412 system/app files skipped - add  system  to include them' (empty string when n is 0)."""
    if not n:
        return ""
    if n == 1:
        what = what.replace("files", "file").replace("folders", "folder")
    return "%s %s skipped - add  system  to include them" % ("{:,}".format(n), what)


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


MONTH = YEAR / 12.0
AGE_RE = re.compile(r"^(\d+(?:\.\d+)?)\s*(d|days?|w|wks?|weeks?|m|mo|mos|mths?|months?|y|yrs?|years?)?$", re.I)


def parse_age(tok, bare="y"):
    """1.12: '6m' or '18mo' (months), '1y', '90d', '2w', or a bare number (years) -> seconds; None if not an age.
    Note: here 'm' means months. Sizes (50m = 50 MB) are read by parse_size, never by this."""
    m = AGE_RE.match(tok.strip())
    if not m:
        return None
    n, u = float(m.group(1)), (m.group(2) or bare).lower()
    if u.startswith("d"):
        return n * 86400
    if u.startswith("w"):
        return n * 7 * 86400
    if u.startswith("m"):
        return n * MONTH
    return n * YEAR


def age_words(sec):
    """seconds -> '18 months', '2 years', '90 days' (for headers)."""
    days = sec / 86400.0
    if days < 60:
        n, unit = days, "day"
    elif sec < 2 * YEAR and abs(sec / MONTH - round(sec / MONTH)) < 0.05 and round(sec / MONTH) % 12:
        n, unit = sec / MONTH, "month"
    else:
        n, unit = sec / YEAR, "year"
    txt = ("%d" % round(n)) if abs(n - round(n)) < 0.05 else ("%.1f" % n)
    return "%s %s%s" % (txt, unit, "" if txt == "1" else "s")


DIVE_RE = re.compile(r"^\s*(\d+|\.\.)(\s*[,\s]\s*(\d+|\.\.))+\s*$")   # cd 1,1,3  /  cd ..,2

# ---------- pretty output ----------
if IS_WIN:
    os.system("")  # enables ANSI colours in Windows terminals
try:
    sys.stdout.reconfigure(errors="replace")   # never crash on characters the console/pipe can't show
except Exception:
    pass
C = {}     # colour codes by short name; filled by the theme (T.setup) and blank when colour is off


# ---------- theme: colours, glyphs, Dee, live status lines, splash (1.10) ----------
# Everything that colours or animates output goes through the one Theme object T. Detection runs once at start-up:
#   colour level  true / 256 / 16 / none   (none when piped, NO_COLOR, --plain, or the console refuses VT codes)
#   glyphs        unicode / ascii           (ascii by default in the classic Windows console, whose fonts lack ◔◑◕)
#   animate       Dee moves on a side thread (off when piped, NO_COLOR, --plain or --no-anim; 'anim on|off' inside)
# Delete/move confirmations never use the theme's motion or palette: they stay static bold red (C["danger"]).
_ANSI_RE = re.compile(r"\033\[[0-9;?]*[A-Za-z]")


def vis_len(s):
    """Length of s on screen (colour codes take no space)."""
    return len(_ANSI_RE.sub("", s))


def fit(s, width):
    """Cut s to `width` visible characters, keeping colour codes intact, and reset colour at the end."""
    if vis_len(s) <= width:
        return s
    out, n, i = [], 0, 0
    for m in _ANSI_RE.finditer(s):
        chunk = s[i:m.start()]
        if n + len(chunk) >= width:
            out.append(chunk[:max(width - n - 1, 0)] + "…" if T.unicode else chunk[:max(width - n - 3, 0)] + "...")
            return "".join(out) + "\033[0m"
        out.append(chunk)
        n += len(chunk)
        out.append(m.group(0))
        i = m.end()
    chunk = s[i:]
    out.append(chunk[:max(width - n - 1, 0)] + "…" if T.unicode else chunk[:max(width - n - 3, 0)] + "...")
    return "".join(out) + ("\033[0m" if T.color != "none" else "")


def term_cols():
    return shutil.get_terminal_size((100, 20)).columns


# 1.13.1: which colour family each command's words take in hints, usage lines and help (T.hint). A new command
# goes in here; the help screen's section colours use the same five families.
CMD_FAMILY = {}
for _fam, _words in (
        ("look", "prev next back fwd forward last drives drive rescan refresh ls cd up home tree xtree goto top old find ext age hogs offenders"
                 " info diff mem meta media docs play open show limit bin sort lookup"),
        ("clean", "scour inactive empty dupes similar longpaths"),
        ("change", "delete perma move restore mkdir md rename ren renames collect bridge unbridge keep close end hunt seal"
                   " unseal copy cut paste undo tweak lock unlock"),
        ("tools", "match print ticked export hash diskinfo bench threads whouses whouse whousing snap compare"
                  " rate review history safepoint"),
        ("settings", "colours colors anim glyphs plain theme wt admin console version quit exit q help layout")):
    for _w in _words.split():
        CMD_FAMILY[_w] = _fam
HINT_ALIASES = ("same", "big")       # aliases that are everyday words: never coloured as commands in hints
# words that continue a command phrase (switches and sub-commands)
HINT_SWITCHES = set((
    "add cd check remove clear paste copy trace in here all to fast tree flat on off keep old new short long group"
    " groups t b s a d n f p system files deep levels last set preview load save reset families symlink hardlink"
    " junction shortcut auto quick full history test now exact near clean apps min unicode ascii dark reader campbell"
    " large font size fonttest md5 sha1 sha256 name video audio image pdf word excel ppt text with details contains"
    " drive by path go folder where adv advanced label source date year day ext reset html csv list info register"
    " unregister remove new edit run prev auto perma fix missing forget everywhere folders profile"
    " dry replace regex prefix suffix number upper lower title tidy readonly hidden taken from step front open"
    " settings none").split())
CHANGE_WORDS = set("move delete perma paste copy clean restore flush purge keep".split())     # these make a mem/dupes phrase 'change'
HINT_STARTERS = set("| or then next: use: now: try: e.g. e.g.: type with also basket: example: examples:".split())


class Theme(object):
    # token: (truecolor rgb, 256-colour index, 16-colour SGR, bold)
    BRAND = [((0x2D, 0xD4, 0xBF), 43, "36"), ((0x26, 0xC6, 0xCF), 44, "36"), ((0x22, 0xB5, 0xDD), 38, "36"),
             ((0x2A, 0x9D, 0xE8), 39, "94"), ((0x34, 0x83, 0xEE), 33, "94"), ((0x3B, 0x6E, 0xF0), 27, "94")]
    TOKENS = {
        "dee": ((0x2D, 0xD4, 0xBF), 43, "36", False),
        "eyes": ((0xF1, 0xF5, 0xF9), 255, "97", True),
        "value": ((0x22, 0xD3, 0xEE), 45, "96", False),       # cyan: sizes (1.12.8; was mint 99F6E4)
        "dust": ((0x3A, 0x42, 0x50), 238, "90", False),
        "meta": ((0x8B, 0x95, 0xA5), 245, "90", False),
        # 1.13.1 (Chokepoint Labs): the plain words of every hint, usage line and help text, in one fixed colour
        "explain": ((0xB4, 0xBF, 0xCF), 250, "37", False),
        "ok": ((0x4A, 0xDE, 0x80), 78, "32", False),
        "warn": ((0xFB, 0xBF, 0x24), 214, "33", False),
        "error": ((0xF8, 0x71, 0x71), 203, "91", False),    # 1.12.9: 16-colour form bright red (31 was 3.5:1)
        # 1.12.2 (Chokepoint Labs): goto codes, dupes group numbers and row numbers each get their own colour.
        # 1.12.8: Chokepoint Labs' own picks from dsize-colours.html (the 1.12.7 values are the 'classic' palette).
        "code": ((0xC0, 0x84, 0xFC), 177, "95", True),       # not used as text colour since 1.12.4: see CODE_BADGE
        "group": ((0xF4, 0x72, 0xB6), 205, "91", True),      # hot pink: Group 2
        "row": ((0xC0, 0x84, 0xFC), 141, "37", True),        # violet: row 5 (every numbered list)
        "count": ((0xFD, 0xE0, 0x47), 221, "93", False),     # lemon: how many files / folders
        "date": ((0xFD, 0xA4, 0xAF), 217, "37", False),      # rose: dates
        "rating": ((0xA3, 0xE6, 0x35), 149, "92", True),     # lime: review ratings *0-*5 *K *D (1.16.2)
        "head": ((0x9C, 0xA3, 0xAF), 248, "37", True),       # grey bold: column headers, help section names
        "bar": ((0xA5, 0xB4, 0xFC), 147, "37", False),       # periwinkle: the share bars in ls / top
        # command families (help section names), 1.12.8, Chokepoint Labs
        "look": ((0x3B, 0x78, 0xFF), 69, "94", True),
        "clean": ((0x16, 0xC6, 0x0C), 40, "92", True),
        "change": ((0xF4, 0x72, 0xB6), 205, "91", True),
        "tools": ((0xFB, 0x92, 0x3C), 209, "33", True),
        "settings": ((0x81, 0x8C, 0xF8), 105, "94", True),
    }
    # Number colours (1.12.2, Chokepoint Labs: "distinct color profiles for any numbers ... throughout the app"):
    #   1.12.8 defaults (Chokepoint Labs' picks): row numbers violet, group numbers hot pink, view codes CODE_BADGE (white
    #   on purple), sizes cyan, counts lemon, dates rose, headings grey, bars periwinkle, help sections in five
    #   command-family colours. 'colours set / load / preview' change them (Theme.apply_colours, settings 'colours').
    # All of them are plain text with --plain, NO_COLOR or piped output.
    # 1.12.4: view codes are a badge - bright white on a purple background - written with the basic 16-colour
    # codes, because pyreadline3 (Tab completion on Windows) draws the prompt and only knows those; a violet *text*
    # colour in 16 colours is too dark on black (3.4:1). The same badge is used in the prompt, goto list and help,
    # so the code looks identical everywhere.
    CODE_BADGE = "\033[1;37;45m"
    EYES_U, EYES_A = "○◔◑◕●", ".oO@"
    GLYPHS = {   # name: (unicode, ascii)
        "clean": ("░", "-"), "dirty": ("█", "#"), "ok": ("✓", " ok"), "warn": ("!", "!"), "error": ("⚡", "!!"),
        "bullet": ("▸", ">"), "dot": ("·", "-"), "full": ("█", "#"), "empty": ("░", "-"), "refresh": ("↻", "<~"),
        "speed": ("≡", "="), "track": ("░", "-"),
        # 1.12: tree view and refresh
        "arrow": ("→", "->"), "tee": ("├─", "|--"), "elbow": ("└─", "`--"), "ell": ("…", "..."), "stale": ("░", "."), "star": ("★", "*"),
        # 1.13: collect and bridge
        "box": ("▤", "#"), "line": ("─", "-"), "head": ("▶", ">"), "bin": ("░", "."), "plank": ("═╤", "=+"),
        # 1.15: seal / unseal (wax-seal stamp: the seal ◉ cracks open ○ when unsealed)
        "sealbox": ("▣", "#"), "stamp": ("⊥", "T"), "seal": ("◉", "(@)"), "cracked": ("○", "( )"),
        # 1.17: lock / unlock (a padlock-like box: shut ⊠, open □)
        "locked": ("⊠", "[x]"), "unlocked": ("□", "[ ]"),
    }

    def __init__(self):
        self.color, self.unicode, self.animate, self.faces, self.plain = "none", False, False, False, False
        self.splash, self.tab, self.reader, self.vt, self.tty = False, False, False, False, False
        self.font, self.wt = None, False
        self.why = {}
        self.tokens, self.badge, self.families, self.custom = dict(self.TOKENS), self.CODE_BADGE, True, {}

    # --- detection ---
    @staticmethod
    def _enable_vt():
        """Turn on ANSI/VT processing in the Windows console. True when the console accepts it."""
        if not IS_WIN:
            return True
        try:
            import ctypes
            k = ctypes.windll.kernel32
            k.GetStdHandle.restype = ctypes.c_void_p
            h = ctypes.c_void_p(k.GetStdHandle(-11))
            mode = ctypes.c_uint32()
            if not k.GetConsoleMode(h, ctypes.byref(mode)):
                return False
            if mode.value & 0x4:
                return True
            return bool(k.SetConsoleMode(h, mode.value | 0x4))     # ENABLE_VIRTUAL_TERMINAL_PROCESSING
        except Exception:
            return False

    @staticmethod
    def _conpty():
        """True when the console is hosted by Windows Terminal (also when Windows 11 hands a cmd/PowerShell
        window to it as the default terminal, where WT_SESSION is not set)."""
        if not IS_WIN:
            return False
        try:
            import ctypes
            ctypes.windll.kernel32.GetConsoleWindow.restype = ctypes.c_void_p
            hwnd = ctypes.windll.kernel32.GetConsoleWindow()
            if not hwnd:
                return False
            buf = ctypes.create_unicode_buffer(64)
            ctypes.windll.user32.GetClassNameW(ctypes.c_void_p(hwnd), buf, 64)
            return buf.value == "PseudoConsoleWindow"
        except Exception:
            return False

    EYE_TEST = "◔◑◕‿"     # the characters classic console fonts (Consolas, Lucida Console, raster) usually lack

    @staticmethod
    def _console_font(chars=EYE_TEST):
        """(font name, True if that font can draw every character in `chars`) for the classic Windows console,
        or None when it can't be told. The classic console has no font fallback: a missing glyph is a box."""
        if not IS_WIN:
            return None
        try:
            import ctypes
            from ctypes import wintypes

            class FontInfo(ctypes.Structure):      # CONSOLE_FONT_INFOEX
                _fields_ = [("cbSize", wintypes.ULONG), ("nFont", wintypes.DWORD), ("X", wintypes.SHORT),
                            ("Y", wintypes.SHORT), ("FontFamily", wintypes.UINT), ("FontWeight", wintypes.UINT),
                            ("FaceName", wintypes.WCHAR * 32)]
            k = ctypes.windll.kernel32
            k.GetStdHandle.restype = ctypes.c_void_p
            h = ctypes.c_void_p(k.GetStdHandle(-11))
            info = FontInfo()
            info.cbSize = ctypes.sizeof(FontInfo)
            if not k.GetCurrentConsoleFontEx(h, False, ctypes.byref(info)):
                return None
            face = info.FaceName or "?"
            if not info.FontFamily & 0x4:           # TMPF_TRUETYPE clear: raster font, only the OEM code page
                return face, False
            u, g = ctypes.windll.user32, ctypes.windll.gdi32
            u.GetDC.restype = ctypes.c_void_p
            g.CreateFontW.restype = ctypes.c_void_p
            g.SelectObject.restype = ctypes.c_void_p
            g.GetGlyphIndicesW.restype = ctypes.c_uint32
            hdc = u.GetDC(None)
            if not hdc:
                return None
            try:
                hf = g.CreateFontW(-16, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 0, 0, ctypes.c_wchar_p(face))
                if not hf:
                    return None
                old = g.SelectObject(ctypes.c_void_p(hdc), ctypes.c_void_p(hf))
                try:
                    idx = (ctypes.c_ushort * len(chars))()
                    n = g.GetGlyphIndicesW(ctypes.c_void_p(hdc), ctypes.c_wchar_p(chars), len(chars), idx, 1)
                    if n == 0xFFFFFFFF or n != len(chars):          # GDI_ERROR
                        return None
                    return face, all(i != 0xFFFF for i in idx)       # 0xFFFF: glyph not in the font
                finally:
                    g.SelectObject(ctypes.c_void_p(hdc), ctypes.c_void_p(old))
                    g.DeleteObject(ctypes.c_void_p(hf))
            finally:
                u.ReleaseDC(None, ctypes.c_void_p(hdc))
        except Exception:
            return None

    @staticmethod
    def screen_reader():
        """True when Windows says a screen reader (Narrator, NVDA, JAWS...) is running."""
        if not IS_WIN:
            return False
        try:
            import ctypes
            on = ctypes.c_int(0)
            if ctypes.windll.user32.SystemParametersInfoW(0x0046, 0, ctypes.byref(on), 0):   # SPI_GETSCREENREADER
                return bool(on.value)
        except Exception:
            pass
        return False

    def setup(self, plain=False, glyphs=None, splash=True, fancy=False, tab=None, stream=None, anim=None):
        stream = stream or sys.stdout
        self.stream = stream
        env = os.environ
        try:
            self.tty = bool(stream.isatty())
        except Exception:
            self.tty = False
        self.reader = self.screen_reader()
        no_color = bool(env.get("NO_COLOR"))
        self.vt = self.tty and self._enable_vt()
        wt = bool(env.get("WT_SESSION")) or (self.tty and self._conpty())
        why = {}
        if plain or not self.tty or no_color or not self.vt:
            self.color = "none"
            why["color"] = ("plain mode" if plain else "output is not a console" if not self.tty
                            else "NO_COLOR is set" if no_color else "this console does not accept colour codes")
        elif wt or env.get("COLORTERM", "").lower() in ("truecolor", "24bit") \
                or env.get("TERM_PROGRAM") in ("vscode", "iTerm.app", "WezTerm"):
            self.color, why["color"] = "true", "terminal supports 24-bit colour"
        elif IS_WIN or "256" in env.get("TERM", ""):
            self.color, why["color"] = "256", "VT console"
        else:
            self.color, why["color"] = "16", "basic terminal"
        enc = (getattr(stream, "encoding", None) or "ascii")
        try:
            "○◔◑◕●░█‿✓⚡▸·↻╗".encode(enc)
            can_encode = True
        except (LookupError, UnicodeError):
            can_encode = False
        # classic console only: (font name, can draw Dee's round eyes) or None
        fnt = self._console_font() if (IS_WIN and self.tty and not wt and not plain) else None
        self.font, self.wt = fnt, wt
        if plain:
            self.unicode, why["glyphs"] = False, "plain mode"
        elif glyphs in ("unicode", "ascii"):
            self.unicode, why["glyphs"] = glyphs == "unicode" and can_encode, "glyphs %s" % glyphs
        elif not self.tty:
            self.unicode, why["glyphs"] = False, "output is not a console"
        elif not can_encode:
            self.unicode, why["glyphs"] = False, "output encoding %s has no room for them" % enc
        else:
            # 1.10.1: Unicode is the default wherever it can be drawn (Chokepoint Labs' choice).
            # 1.10.3: the classic console (cmd/PowerShell window without Windows Terminal) has no font fallback, so
            # when its font lacks Dee's eyes they show as boxes: ASCII there unless 'glyphs unicode' was chosen.
            if fnt and not fnt[1]:
                self.unicode, why["glyphs"] = False, ("classic console font %s has no round eyes "
                                                      "(Windows Terminal shows them; glyphs unicode forces them)" % fnt[0])
            else:
                self.unicode, why["glyphs"] = True, "default (type  glyphs ascii  in dsize if you see boxes)"
        # 1.10.1: animation, faces and Tab are on by default, also when a screen reader runs (Chokepoint Labs' choice).
        self.plain = bool(plain)
        self.motion_ok = self.tty and self.vt and not plain and not no_color
        if fancy and anim is None:
            anim = True
        self.can_splash = can_encode
        self.faces = self.tty and not plain
        why["faces"] = "on" if self.faces else "--plain" if plain else "output is not a console"
        self.why = why
        self.set_animate(anim is not False, "--no-anim" if anim is False else
                         "--anim" if anim else "interactive console")
        self.splash = splash and self.animate and self.can_splash
        try:
            interactive_in = sys.stdin.isatty()
        except Exception:
            interactive_in = False
        if tab is not None:
            self.tab, why["tab"] = bool(tab), "--tab" if tab else "--no-tab"
        else:
            self.tab = interactive_in and self.tty
            why["tab"] = "interactive" if self.tab else "input or output is not a console"
        self.why = why
        self._fill_c()
        return self

    def set_animate(self, on, reason=""):
        """Turn Dee's motion on or off (start-up flags, or 'anim on|off' inside dsize). Returns the new state."""
        if on and not self.motion_ok:
            self.animate = False
            self.why["animate"] = self.why.get("color", "not possible here")
        else:
            self.animate = bool(on)
            self.why["animate"] = reason or ("on" if on else "off")
        return self.animate

    def _fill_c(self):
        C.clear()
        keys = {"c": "dee", "y": "warn", "g": "ok", "r": "error", "d": "meta", "v": "value"}
        for k, tok in keys.items():
            C[k] = self.code(tok)
        on = self.color != "none"
        C["b"] = self.code("head") if on else ""     # 1.12.8: headings in Chokepoint Labs' grey (was plain bold)
        C["x"] = "\033[0m" if on else ""
        C["danger"] = "\033[1;31m" if on else ""      # confirmations: plain bold red at every colour level

    def apply_colours(self, over=None):
        """1.12.8: your own colours on top of the defaults (settings 'colours', or a preview). Bad values are
        skipped. NO_COLOR / --plain still turn every colour off."""
        over = dict(over or {})
        self.tokens, self.badge, self.families, self.custom = dict(self.TOKENS), self.CODE_BADGE, True, {}
        for k, v in over.items():
            try:
                if k == "families":
                    self.families = bool(v)
                elif k == "code":
                    if v in BADGE_COLOURS.values():
                        self.badge = "\033[%s;%sm" % ("30" if v in ("43", "46", "47") else "1;37", v)
                    else:
                        continue
                elif k in self.TOKENS:
                    h, n, s = str(v).split("/")
                    if not re.match(r"^[0-9A-Fa-f]{6}$", h) or s not in CAMPBELL16 or not 16 <= int(n) <= 255:
                        continue
                    self.tokens[k] = spec_token(v, self.TOKENS[k][3])
                else:
                    continue
                self.custom[k] = v
            except (ValueError, TypeError):
                continue
        self._fill_c()
        return self.custom

    # --- colour ---
    def _sgr(self, rgb, n256, s16, bold=False):
        if self.color == "none":
            return ""
        b = "1;" if bold else ""
        if self.color == "true":
            return "\033[%s38;2;%d;%d;%dm" % ((b,) + tuple(rgb))
        if self.color == "256":
            return "\033[%s38;5;%dm" % (b, n256)
        return "\033[%s%sm" % (b, s16)

    def code(self, token):
        if token == "code":
            return self.badge if self.color != "none" else ""
        if token.startswith("brand."):
            rgb, n, s = self.BRAND[max(1, min(6, int(token[6:]))) - 1]
            return self._sgr(rgb, n, s)
        rgb, n, s, bold = self.tokens[token]
        return self._sgr(rgb, n, s, bold)

    def c(self, token, text):
        code = self.code(token)
        return "%s%s\033[0m" % (code, text) if code else text

    def num(self, n, width=3):
        """A list row number, right-aligned, in the row colour."""
        return self.c("row", "%*d" % (width, n))

    def size(self, text, width=-10):
        """A size column (already formatted with hs), padded, in the size colour."""
        return self.c("value", "%*s" % (width, text))

    def count(self, n, width=0):
        return self.c("count", "%*s" % (width, "{:,}".format(n)))

    def date(self, text, width=0):
        return self.c("date", "%*s" % (width, text))

    HINT_NUM = re.compile(r"(?<![\w.:\\\-\[])(\d+(?:-\d+)?)(?![\w.%:])")
    NUM_TOKEN = re.compile(r"^\d+(?:-\d+)?(?:,\d+(?:-\d+)?)*$")

    def hint(self, text, base="explain"):
        """1.13.1 (Chokepoint Labs): THE colour rule for guidance text - 'Next:' lines, usage and error hints, help and
        help <command>. Commands and their switches take their command-family colour (CMD_FAMILY), numbers the
        row-number colour, every other word one fixed colour (base, the 'explain' element). Colour codes already
        in the text are kept. base=None leaves plain words uncoloured. --plain / NO_COLOR / piped: text unchanged.
        A command phrase starts with a command word at the start of the line, after |, 'or', 'then', a word
        ending in ':' or 2+ spaces, and runs on across single spaces while the words are switches, numbers,
        <placeholders>, [options], paths or other command words. A phrase with a changing word (mem paste,
        dupes move) takes the Change colour as a whole."""
        if not self.code("row"):
            return text
        items = []                    # [colour token | ('cmd', phrase#) | 'raw' | None, text]
        st = {"fam": None, "start": True, "ph": 0, "fams": {}}
        inraw = False
        for j, seg in enumerate(re.split(r"(\033\[[0-9;]*m)", text)):
            if j % 2:
                items.append(["raw", seg])
                inraw = seg not in ("\033[0m", "\033[m")
                continue
            if inraw:                 # text the caller already coloured keeps its colour
                items.append(["raw", seg])
                continue
            pieces = [x for x in re.split(r"(\s+)", seg) if x]
            for k, piece in enumerate(pieces):
                if piece.isspace():
                    if len(piece) >= 2 or "\n" in piece:
                        # a wide gap right after a command is usually its description column ("move  moves them")
                        st["after"] = st["fam"] is not None
                        st["fam"], st["start"] = None, True
                    prev = items[-1][0] if items else base
                    items.append([prev if isinstance(prev, tuple) and st["fam"] is not None else base, piece])
                    continue
                nxt = pieces[k + 2] if k + 2 < len(pieces) and pieces[k + 1] == " " else None
                items += self._hint_word(piece, st, base, nxt)
        out = []
        for tok, t in items:
            if isinstance(tok, tuple):
                tok = self._fam(st["fams"][tok[1]])
            if out and out[-1][0] == tok and tok != "raw":
                out[-1][1] += t
            else:
                out.append([tok, t])
        return "".join(self.c(tok, t) if tok not in (None, "raw") and t.strip() else t for tok, t in out)

    def _phrase_word(self, word):
        """Would this word carry on a command phrase (switch, number, <placeholder>, [option], path ...)?"""
        m = re.match(r"^([(\"']*)(.*?)([.,;:)\"'!?]*)$", word)
        core = m.group(2)
        low = core.lower()
        parts = [x for x in low.split("/") if x]
        return bool(core) and (self.NUM_TOKEN.match(core) or low in CMD_FAMILY or low in HINT_SWITCHES or
                               core[0] in "-<[#*" or "\\" in core or core[1:3] in (":\\", ":/") or "|" in core or
                               re.match(r"^\d", core) or
                               (len(parts) > 1 and all(x in HINT_SWITCHES or x in CMD_FAMILY for x in parts)))

    def _hint_word(self, word, st, base, nxt=None):
        if st["fam"] is not None and st.get("depth", 0) > 0:      # inside <...> or [...]: part of the phrase
            st["depth"] += word.count("<") + word.count("[") - word.count(">") - word.count("]")
            return [[("cmd", st["ph"]), word]]
        if word == "|":
            st["fam"], st["start"] = None, True
            return [[base, word]]
        m = re.match(r"^([(\"']*)(.*?)([.,;:)\"'!?]*)$", word)
        lead, core, trail = m.groups()
        if not core:
            st["start"] = True
            st["fam"] = None
            return [[base, word]]
        low = core.lower()
        if RATING_TOKEN.match(core):           # 1.16.2: *5 / *D in hints take the rating colour, phrase goes on
            return [x for x in [[base, lead], ["rating", core], [base, trail]] if x[1]]
        res = []
        if st["fam"] is not None and "(" in lead:      # a bracketed remark ends the command phrase
            st["fam"] = None
        if st["fam"] is not None:
            ph = ("cmd", st["ph"])
            parts = [x for x in low.split("/") if x]
            if self.NUM_TOKEN.match(core):
                res = [[base, lead], ["row", core], [base, trail]]
            elif self._phrase_word(word):
                if low in CHANGE_WORDS:
                    st["fams"][st["ph"]] = "change"
                st["depth"] = max(0, word.count("<") + word.count("[") - word.count(">") - word.count("]"))
                res = [[base, lead], [ph, core], [base, trail]]
            else:
                st["fam"] = None
        if st["fam"] is None and not res:
            if (st["start"] or lead) and low in CMD_FAMILY and core == low and \
                    (not st.get("after") or nxt is None or self._phrase_word(nxt)):
                st["ph"] += 1
                st["fam"] = st["fams"][st["ph"]] = CMD_FAMILY[low]
                st["depth"] = 0
                res = [[base, lead], [("cmd", st["ph"]), core], [base, trail]]
            elif self.NUM_TOKEN.match(core):
                res = [[base, lead], ["row", core], [base, trail]]
            else:
                res = [[base, word]]
        if st["fam"] is not None or low in HINT_STARTERS:
            st["after"] = False
        if st["fam"] is None:
            st["start"] = low in HINT_STARTERS or word.lower() in HINT_STARTERS or bool(lead) or \
                any(ch in trail for ch in ",;:)")
        if trail and any(ch in trail for ch in ",;:)!?") and st["fam"] is not None:
            st["fam"], st["start"] = None, True
        return [x for x in res if x[1]]

    def _fam(self, fam):
        return fam if self.families else "head"

    def brand(self, i, n, text):
        """text coloured with the brand gradient step for position i of n (left = teal, right = blue)."""
        return self.c("brand.%d" % (1 + min(5, int(i * 6 / max(n, 1)))), text)

    def g(self, name):
        u, a = self.GLYPHS[name]
        return u if self.unicode else a

    # --- Dee ---
    def eye(self, frac=None, tick=0):
        eyes = self.EYES_U if self.unicode else self.EYES_A
        if frac is None:
            return eyes[tick % len(eyes)]
        frac = max(0.0, min(1.0, frac))
        return eyes[min(len(eyes) - 1, int(frac * len(eyes)))]

    def face(self, state, frac=None, tick=0):
        """Dee's face: idle, thinking, working, done, warn, error. Empty when faces are off."""
        if not self.faces:
            return ""
        u = self.unicode
        if state == "error":
            return self.c("error", "(x_x)" + self.g("error"))
        if state == "done":
            return self.c("dee", "(") + self.c("eyes", "◕" if u else "^") + self.c("dee", "‿" if u else "_") + \
                self.c("eyes", "◕" if u else "^") + self.c("dee", ")") + self.c("ok", self.g("ok"))
        if state == "warn":
            e = "◔" if u else "o"
            return self.c("warn", "(%s_%s)!" % (e, e))
        if state == "idle":
            e, m = ("◕", "‿") if u else ("o", "_")
        elif state == "thinking":
            e, m = self.eye(None, tick), "~"
        else:     # working
            e, m = self.eye(frac, tick), "‿" if u else "_"
        return self.c("dee", "(") + self.c("eyes", e) + self.c("dee", m) + self.c("eyes", e) + self.c("dee", ")")

    # 1.16.3 (Chokepoint Labs): Dee reacts to the rating just given. (eyes, mouth) unicode / ascii; extra mark after it.
    RATING_FACES = {"5": (("◕", "‿", "✓"), ("^", "_", " ok")), "K": (("◕", "‿", "✓"), ("^", "_", " ok")),
                    "4": (("◕", "‿", ""), ("^", "_", "")), "3": (("◕", "_", ""), ("o", "_", "")),
                    "2": (("◑", "_", ""), ("o", "_", "")), "1": (("◔", "_", ""), (".", "_", "")),
                    "0": (("○", "_", ""), (".", "_", "")), "D": (("x", "_", ""), ("x", "_", ""))}

    def rating_face(self, r):
        """Dee's face for a rating: happy for *5 / *K, calmer down to *1, empty eyes for *0, x_x for *D.
        Faces off (plain mode, screen readers): 'Done:' like every other result."""
        if not self.faces or r not in self.RATING_FACES:
            return self.mark("done")
        (e, m, extra) = self.RATING_FACES[r][0 if self.unicode else 1]
        face = self.c("dee", "(") + self.c("eyes", e) + self.c("dee", m) + self.c("eyes", e) + self.c("dee", ")")
        return face + (self.c("ok", extra) if extra else "")

    def mark(self, state):
        """Start of a result line: Dee's face, or a word when faces are off (plain mode, screen readers)."""
        f = self.face(state)
        if f:
            return f
        return {"done": "Done:", "warn": "Warning:", "error": "Error:", "idle": ""}.get(state, "")

    def dee_bar(self, frac, width=24, tick=0):
        """Dee cleaning a bar: cleaned cells (brand gradient) - Dee - dirty cells (dust)."""
        frac = max(0.0, min(1.0, frac))
        pos = int(round(frac * width))
        clean = "".join(self.brand(i, width, self.g("clean")) for i in range(pos)) if self.color != "none" \
            else self.g("clean") * pos
        dirty = self.c("dust", self.g("dirty") * (width - pos))
        face = self.face("working", frac, tick) if self.animate else ""
        if not face:          # faces off, or animation off (1.10.3: Dee stays still, a plain bar fills instead)
            return bar(frac, width)
        return clean + face + dirty

    def speed_bar(self, frac, width=24, tick=0):
        """1.11 bench: Dee at speed - speed lines behind it (brand gradient), clean track ahead (dust)."""
        frac = max(0.0, min(1.0, frac))
        pos = int(round(frac * width))
        face = self.face("working", frac, tick) if self.animate else ""
        if not face:
            return bar(frac, width)
        lines = "".join(self.brand(i, width, self.g("speed")) for i in range(pos)) if self.color != "none" \
            else self.g("speed") * pos
        return lines + face + self.c("dust", self.g("track") * (width - pos))

    # --- splash ---
    LETTERS = [
        "██████╗ ███████╗██╗███████╗███████╗",
        "██╔══██╗██╔════╝██║╚══███╔╝██╔════╝",
        "██║  ██║███████╗██║  ███╔╝ █████╗  ",
        "██║  ██║╚════██║██║ ███╔╝  ██╔══╝  ",
        "██████╔╝███████║██║███████╗███████╗",
        "╚═════╝ ╚══════╝╚═╝╚══════╝╚══════╝",
    ]

    def tagline(self):
        d = " %s " % self.g("dot")
        return self.c("eyes", "disk audit") + self.c("meta", "%sv%s%sChokepoint Labs" % (d, VERSION, d))

    def splash_frame(self, x):
        """Rows of the splash with letters revealed up to column x and Dee riding the middle row."""
        w = len(self.LETTERS[0])
        rows = []
        for r, row in enumerate(self.LETTERS):
            cells = []
            for col in range(w):
                if col < x:
                    cells.append(self.brand(col, w, row[col]) if row[col] != " " else " ")
                elif r == 2 and x <= col < x + 5:
                    continue
                else:
                    cells.append(self.c("dust", "·"))
            line = "".join(cells)
            if r == 2:
                if x >= w:
                    line += "    " + self.face("done")
                else:
                    f = self.face("working", x / float(w))
                    k = len([c for c in range(w) if c < x])
                    line = "".join(cells[:k]) + f + "".join(cells[k:])
            rows.append("  " + line)
        return rows

    def one_liner(self):
        f = self.face("done")
        return "  %sDSIZE  %s" % (f + " " if f else "", self.tagline())

    def show_splash(self, frames=12, seconds=0.9):
        """B-center reveal, about 0.9 s; any key skips to the end. Falls back to one line."""
        out = sys.stdout
        if not (self.splash and self.animate) or term_cols() < 50:
            print(self.one_liner() if self.faces else "dsize %s - disk audit %s Chokepoint Labs" % (VERSION, self.g("dot")))
            return
        w = len(self.LETTERS[0])
        out.write("\033[?25l")
        try:
            for i in range(frames):
                last = i == frames - 1 or _key_pressed()
                x = w if last else int(round(i * w / float(frames - 1)))
                if i:
                    out.write("\033[%dF" % len(self.LETTERS))
                out.write("\n".join(r + "\033[K" for r in self.splash_frame(x)) + "\n")
                out.flush()
                if last:
                    break
                time.sleep(seconds / frames)
            out.write("\n  %s\n" % self.tagline())
        finally:
            out.write("\033[?25h")
            out.flush()
            _drain_keys()

    def test_screen(self):
        """dsize --theme-test / theme: everything the theme can draw, on one screen."""
        print(self.c("eyes", "dsize %s theme test" % VERSION))
        print("  colour     %-8s %s" % (self.color, self.c("meta", self.why.get("color", ""))))
        print("  glyphs     %-8s %s" % ("unicode" if self.unicode else "ascii", self.c("meta", self.why.get("glyphs", ""))))
        print("  animation  %-8s %s" % ("on" if self.animate else "off", self.c("meta", self.why.get("animate", ""))))
        print("  Tab        %-8s %s" % ("on" if self.tab else "off", self.c("meta", self.why.get("tab", ""))))
        print("  screen reader %s" % ("detected" if self.reader else "not detected"))
        print("  window     %d columns" % term_cols())
        print()
        print("Brand gradient: " + "".join(self.brand(i, 6, "██") for i in range(6)) if self.color != "none"
              else "Brand gradient: (no colour)")
        print("Tokens:  " + "  ".join(self.c(t, t) for t in ("dee", "eyes", "value", "dust", "meta", "ok", "warn", "error"))
              + "  " + C["danger"] + "danger" + C["x"])
        print("Glyphs:  eyes %s   bar %s %s   marks %s %s %s   bullet %s" % (
            " ".join(self.EYES_U if self.unicode else self.EYES_A), self.g("clean"), self.g("dirty"),
            self.g("ok"), self.g("warn"), self.g("error"), self.g("bullet")))
        print()
        if self.faces:
            for st in ("idle", "thinking", "working", "done", "warn", "error"):
                print("  %-9s %s" % (st, self.face(st, 0.5)))
        else:
            print("  Dee's faces are off (%s) - results start with words: Done: / Warning: / Error:"
                  % self.why.get("faces", ""))
        print()
        for f in (0.0, 0.25, 0.5, 0.75, 1.0):
            print("  %s %3.0f%%" % (self.dee_bar(f), f * 100))
        print()
        print("  list bar: %s 40%%" % bar(0.4))
        print()
        print("  %s spotless %s 238.4 GB in 1,284,551 files %s 41 s" % (self.mark("done"), self.g("dot"), self.g("dot")))
        print("  %s done with 12 unreadable folders %s run as Administrator to see them" % (self.mark("warn"), self.g("dot")))
        print("  %s can't read E:\\ %s the drive isn't ready" % (self.mark("error"), self.g("dot")))
        if self.animate:
            print()
            with Job("demo", total=40) as j:
                for i in range(41):
                    j.set(i, "sample file %d.txt" % i)
                    time.sleep(0.04)
            print("  %s demo finished" % self.mark("done"))
            print()
            self.show_splash()


def _key_pressed():
    try:
        if IS_WIN:
            import msvcrt
            return msvcrt.kbhit()
        import select
        return bool(select.select([sys.stdin], [], [], 0)[0])
    except Exception:
        return False


def _drain_keys():
    """Throw away keys pressed during the splash, so they don't land in the first prompt."""
    try:
        if IS_WIN:
            import msvcrt
            while msvcrt.kbhit():
                msvcrt.getwch()
    except Exception:
        pass


# ---------- 1.14.7: which programs are using a file or folder (Chokepoint Labs) ----------
APP_KINDS = {0: "program", 1: "app window", 2: "app window", 3: "service", 4: "Explorer", 5: "console", 1000: "critical"}
NEVER_END = set("system registry smss.exe csrss.exe wininit.exe winlogon.exe services.exe lsass.exe lsaiso.exe"
                " svchost.exe fontdrvhost.exe dwm.exe memory compression secure system sihost.exe"
                " init systemd launchd kernel_task".split()) | {"memory compression", "secure system"}
USERS_FILE_CAP = 2000            # a folder is checked through its files, at most this many at once
USERS_PER_FILE = 60              # up to this many files, each one is checked alone so we can say which file


def busy_note(err, path):
    """' - another program has it open:  whouses <path>  shows which' for sharing violations, else ''."""
    t = str(err or "")
    if any(w in t for w in ("WinError 32", "WinError 33", "being used by another process", "Text file busy",
                            "error 0x20", "error 0x21")):
        return "  (another program has it open:  whouses \"%s\"  shows which)" % path
    return ""


def _users_rm(paths):
    """Windows Restart Manager: [{'pid','start','name','kind','service','critical'}] using any of paths."""
    import ctypes
    from ctypes import wintypes

    class UNIQUE(ctypes.Structure):
        _fields_ = [("dwProcessId", wintypes.DWORD), ("ProcessStartTime", wintypes.FILETIME)]

    class INFO(ctypes.Structure):
        _fields_ = [("Process", UNIQUE), ("strAppName", wintypes.WCHAR * 256),
                    ("strServiceShortName", wintypes.WCHAR * 64), ("ApplicationType", ctypes.c_int),
                    ("AppStatus", wintypes.ULONG), ("TSSessionId", wintypes.DWORD), ("bRestartable", wintypes.BOOL)]
    rm = ctypes.WinDLL("rstrtmgr")
    session = wintypes.DWORD()
    key = ctypes.create_unicode_buffer(64)
    rc = rm.RmStartSession(ctypes.byref(session), 0, key)
    if rc:
        raise OSError("Windows Restart Manager could not start (error %d)" % rc)
    try:
        arr = (wintypes.LPCWSTR * len(paths))(*[disp(p) for p in paths])
        rc = rm.RmRegisterResources(session, len(paths), arr, 0, None, 0, None)
        if rc:
            raise OSError("Windows could not check these files (error %d)" % rc)
        needed, count, reasons = wintypes.UINT(0), wintypes.UINT(0), wintypes.DWORD(0)
        info = (INFO * 1)()
        for _ in range(3):
            count = wintypes.UINT(len(info))
            rc = rm.RmGetList(session, ctypes.byref(needed), ctypes.byref(count), info, ctypes.byref(reasons))
            if rc == 234:                     # ERROR_MORE_DATA
                info = (INFO * (needed.value + 4))()
                continue
            break
        if rc:
            raise OSError("Windows could not list the programs (error %d)" % rc)
        out = []
        for i in range(count.value):
            x = info[i]
            ft = x.Process.ProcessStartTime
            out.append({"pid": int(x.Process.dwProcessId), "start": (ft.dwHighDateTime << 32) | ft.dwLowDateTime,
                        "name": x.strAppName or "", "kind": APP_KINDS.get(x.ApplicationType, "program"),
                        "service": x.strServiceShortName or "", "critical": x.ApplicationType == 1000})
        return out
    finally:
        rm.RmEndSession(session)


def _proc_exe(pid):
    """(exe path or '', start time or None, denied) of a running process."""
    if IS_WIN:
        import ctypes
        from ctypes import wintypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return "", None, True
        try:
            buf = ctypes.create_unicode_buffer(1024)
            n = wintypes.DWORD(1024)
            exe = buf.value if k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) else ""
            c, e, kk, u = (wintypes.FILETIME() for _ in range(4))
            start = None
            if k.GetProcessTimes(h, ctypes.byref(c), ctypes.byref(e), ctypes.byref(kk), ctypes.byref(u)):
                start = (c.dwHighDateTime << 32) | c.dwLowDateTime
            return exe, start, False
        finally:
            k.CloseHandle(h)
    try:
        exe = os.readlink("/proc/%d/exe" % pid)
    except OSError:
        exe = ""
    try:
        with open("/proc/%d/stat" % pid) as f:
            start = int(f.read().rsplit(")", 1)[1].split()[19])
    except (OSError, ValueError, IndexError):
        return exe, None, False
    return exe, start, False


def _users_proc(paths):
    """Linux/other: /proc/<pid>/fd links that point at one of paths."""
    want = set(os.path.realpath(p) for p in paths)
    out = []
    for d in os.listdir("/proc") if os.path.isdir("/proc") else []:
        if not d.isdigit():
            continue
        pid = int(d)
        try:
            held = set(os.path.realpath(os.path.join("/proc", d, "fd", fd)) for fd in os.listdir("/proc/%d/fd" % pid))
        except OSError:
            continue
        hit = held & want
        if hit:
            try:
                with open("/proc/%d/comm" % pid) as f:
                    name = f.read().strip()
            except OSError:
                name = "?"
            out.append({"pid": pid, "start": _proc_exe(pid)[1], "name": name, "kind": "program", "service": "",
                        "critical": False, "files": sorted(hit)})
    return out


def find_users(paths):
    """Programs that have any of paths open: list of dicts (pid, start, name, kind, service, critical, files)."""
    if not paths:
        return []
    if not IS_WIN:
        return _users_proc(paths)
    found = {}
    if len(paths) <= USERS_PER_FILE:          # one check per file, so each program says which files it holds
        for p in paths:
            for u in _users_rm([p]):
                k = (u["pid"], u["start"])
                found.setdefault(k, dict(u, files=[]))["files"].append(p)
    else:
        for u in _users_rm(paths):
            found[(u["pid"], u["start"])] = dict(u, files=[])
    return list(found.values())


def end_refusal(u):
    """Why a process must never be closed or ended by dsize, or None."""
    exe = re.split(r"[\\/]", u.get("exe") or u.get("name") or "")[-1].lower()
    if u["pid"] in (0, 4) or u.get("critical"):
        return "Windows marks it critical"
    if exe in NEVER_END or (u.get("name") or "").lower() in NEVER_END:
        return "%s is part of Windows itself" % (u.get("exe") and os.path.basename(u["exe"]) or u["name"])
    if u["pid"] == os.getpid():
        return "that is dsize itself"
    return None


def proc_alive(pid, start):
    """Still running (and the same process, not a new one that got its number)?"""
    exe, now, denied = _proc_exe(pid)
    if IS_WIN:
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x00100000 | 0x1000, False, pid)      # SYNCHRONIZE | QUERY_LIMITED
        if not h:
            return False
        try:
            if k.WaitForSingleObject(h, 0) == 0:                # signalled = it has ended
                return False
        finally:
            k.CloseHandle(h)
    elif not os.path.exists("/proc/%d" % pid):
        return False
    else:
        try:
            with open("/proc/%d/stat" % pid) as f:
                if f.read().rsplit(")", 1)[1].split()[0] == "Z":
                    return False                                # a zombie has ended; only its parent hasn't noticed
        except (OSError, IndexError):
            return False
    return start is None or now is None or now == start


def ask_close(u):
    """Ask politely: WM_CLOSE to the program's windows, 'sc stop' for a service, SIGTERM elsewhere.
    Returns None when the request went out, or why it couldn't."""
    if not IS_WIN:
        try:
            os.kill(u["pid"], 15)
            return None
        except OSError as ex:
            return str(ex)
    if u.get("service"):
        import subprocess
        r = subprocess.run(["sc", "stop", u["service"]], capture_output=True, text=True)
        return None if r.returncode == 0 else ("sc stop said: %s" % (r.stdout.strip().splitlines() or ["?"])[-1])
    import ctypes
    from ctypes import wintypes
    u32 = ctypes.windll.user32
    sent = [0]
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def each(hwnd, _):
        pid = wintypes.DWORD()
        u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == u["pid"] and u32.IsWindowVisible(hwnd):
            u32.PostMessageW(hwnd, 0x0010, 0, 0)               # WM_CLOSE, like clicking its X
            sent[0] += 1
        return True
    u32.EnumWindows(proto(each), 0)
    if not sent[0]:
        return "it has no window to close (a console or background program) - only  end  can stop it"
    return None


def force_end(u):
    """TerminateProcess / SIGKILL, after checking it is still the same process. None or why not."""
    if not proc_alive(u["pid"], u.get("start")):
        return "it is not running any more (or its number now belongs to another program)"
    if not IS_WIN:
        try:
            os.kill(u["pid"], 9)
            return None
        except OSError as ex:
            return str(ex)
    import ctypes
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x0001, False, u["pid"])                  # PROCESS_TERMINATE
    if not h:
        return "Windows refused (it runs as administrator or another user - try  admin  first)"
    try:
        return None if k.TerminateProcess(h, 1) else "Windows refused to end it"
    finally:
        k.CloseHandle(h)


# ---------- a little something for Dee ----------
class _GameKeys(object):
    """Single key presses while the rescue plays (cbreak on POSIX, msvcrt on Windows). Always restores the console."""
    def __init__(self):
        self.saved = None

    def __enter__(self):
        if not IS_WIN:
            try:
                import termios
                import tty
                fd = sys.stdin.fileno()
                self.saved = (fd, termios.tcgetattr(fd))
                tty.setcbreak(fd)
            except Exception:
                self.saved = None
        return self

    def __exit__(self, *exc):
        if self.saved:
            try:
                import termios
                termios.tcsetattr(self.saved[0], termios.TCSADRAIN, self.saved[1])
            except Exception:
                pass
        _drain_keys()
        return False

    @staticmethod
    def read():
        """The key pressed, or '' when none is waiting."""
        if not _key_pressed():
            return ""
        try:
            if IS_WIN:
                import msvcrt
                return msvcrt.getwch()
            return os.read(sys.stdin.fileno(), 1).decode("utf-8", "replace")
        except Exception:
            return "\n"


def dee_rescue(key=None, sleep=None, out=None, rng=None, frame=0.07, limit=20.0):
    """Dee fell in. Time the throw, the float lands, pull him aboard. Returns how it ended
    ('caught', 'wave' or 'skipped'). key() -> '' or the key pressed (Esc or q skips to the happy end)."""
    key = key or _GameKeys.read
    sleep = sleep or time.sleep
    out = out or sys.stdout
    rng = rng or random.Random()
    W, BOAT = 44, 7
    u = T.unicode
    dee = rng.randint(26, 36)
    boat = T.c("value", "\\____/")
    t0, ticks = time.time(), [0]

    def water(col):
        return T.brand(col, W, "~") if T.color != "none" else "~"

    def draw(float_at=None, rope=0, face=None, msg="", meter=None, first=False):
        sky = [" "] * W
        sea = [water(c) for c in range(W)]
        for c in range(BOAT, min(W, BOAT + rope)):
            sea[c] = T.c("meta", "-")
        if float_at is not None:
            col, row = float_at
            if 0 <= col < W:
                (sky if row == 0 else sea)[col] = T.c("warn", "○" if u else "o")
        f = face or T.face("warn")
        span = vis_len(f)
        cells = sea[:dee] + [f] + sea[dee + span:]
        sea_line = boat + " " + "".join(cells[BOAT:])
        if meter is not None:
            pos = int(meter * 19)
            gauge = "".join(T.c("eyes", "|") if i == pos else T.c("dust", "-") for i in range(20))
            msg = "throw  [%s]  %s" % (gauge, msg)
        lines = ["  " + "".join(sky), "  " + sea_line, "  " + msg]
        if not first:
            out.write("\033[%dF" % len(lines))
        out.write("\n".join(l + "\033[K" for l in lines) + "\n")
        out.flush()
        ticks[0] += 1

    def wait(n=1):
        for _ in range(n):
            sleep(frame)

    def timed_out():
        return time.time() - t0 > limit

    out.write("\033[?25l")
    result = "caught"
    try:
        draw(msg="Dee went overboard! Any key throws the float.", first=True)
        wait(10)
        for attempt in range(3):
            p, d, k = 0.0, 1, ""
            for n in range(int(5.0 / frame)):           # the gauge swings; a key throws (on its own after 5 s)
                p += d * 0.06
                if p >= 1 or p <= 0:
                    p, d = max(0.0, min(1.0, p)), -d
                draw(meter=p, msg="any key throws")
                k = key()
                if k or timed_out():
                    break
                wait()
            if k in ("\x1b", "q", "Q"):
                result = "skipped"
                break
            target = BOAT + 2 + int(p * (W - BOAT - 4))
            steps = 8
            for s in range(1, steps + 1):
                col = BOAT + int((target - BOAT) * s / float(steps))
                draw(float_at=(col, 0 if s < steps else 1), msg="...")
                wait()
            miss = target - (dee + 2)
            if abs(miss) <= 2:
                break
            if attempt == 2 or timed_out():
                result = "wave"
                draw(float_at=(target, 1), msg="A friendly wave carries Dee to the float.")
                wait(12)
                break
            dee = max(BOAT + 3, min(W - 7, dee + (-2 if miss < 0 else 2)))
            draw(float_at=(target, 1), msg="Splash! %s. Dee paddles closer - try again." %
                 ("Too short" if miss < 0 else "Too far"))
            wait(14)
        if result != "skipped":
            draw(rope=dee - BOAT, msg="Got him! Pulling in...")
            wait(6)
            start = dee
            while dee > BOAT + 1:
                dee -= 1
                frac = (start - dee) / float(max(1, start - BOAT - 1))
                draw(rope=dee - BOAT, face=T.face("working", frac), msg="Pulling in...")
                wait()
        dee = BOAT + 1
        boat = T.c("value", "\\_") + T.face("done") + T.c("value", "_/")
        span_end = "Dee is aboard and dry. Thanks for the lift!"
        sky = "  " + " " * W
        sea = "  " + boat + " " + "".join(water(c) for c in range(BOAT + 6, W))
        out.write("\033[3F" + sky + "\033[K\n" + sea + "\033[K\n  " + T.c("ok", span_end) + "\033[K\n")
    except KeyboardInterrupt:
        result = "skipped"
        out.write("\n  %s Dee climbs back in on his own. He's fine.\n" % T.face("done"))
    finally:
        out.write("\033[?25h")
        out.flush()
    return result


WHOIS_DEE = [
    "Dee was put together late one night at Chokepoint Labs: a spare vacuum motor,",
    "two pie-chart eyes, and one stubborn idea - nobody should lose an afternoon",
    "hunting for a file they already own.",
    "His maker, whose name is in no log file, gave him one order before sending him into the drives:",
    "  \"Sweep the dark bars clean, count every byte twice,",
    "   and never throw away what someone still needs.\"",
    "Since then Dee has rolled through folders deeper than any map, past duplicates,",
    "forgotten downloads and bins nobody emptied, and he always comes back with his eyes full.",
    "He asks for one thing only: type the phrase before anything is deleted. That is his oath too.",
    "His mission: show you where the space went, keep what matters in one place,",
    "and leave every drive spotless.",
]


def whois_dee():
    print("%s  %s" % (T.face("done") or "Dee", T.c("eyes", "whois dee")))
    for line in WHOIS_DEE:
        print("  " + T.c("explain", line))
    print("  " + T.c("meta", "- from the Chokepoint Labs archive"))


class Live(object):
    """A live status area for a long job.
    Animated consoles: a daemon thread redraws it up to 10 times a second, so the work itself never waits on the
    console. Consoles without animation: one line, rewritten at most 4 times a second (as in 1.9).
    Not a console (piped): nothing is drawn. Use say() to print a line while it runs."""
    def __init__(self, render):
        self.render = render              # render(tick) -> list of lines
        self.mode = "anim" if T.animate else "line" if T.tty else "off"
        self.lock = threading.Lock()
        self.tick = self.shown = 0
        self.last = 0.0
        self._stop = threading.Event()
        self.th = None
        self.t0 = time.time()             # 1.12.1: elapsed time on the progress line

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.close()
        return False

    def start(self):
        self.t0 = time.time()
        if self.mode == "anim":
            sys.stdout.write("\033[?25l")
            with self.lock:
                self._draw()
            self.th = threading.Thread(target=self._run, name="dsize-dee")
            self.th.daemon = True
            self.th.start()
        return self

    def _run(self):
        while not self._stop.wait(0.1):
            with self.lock:
                if not self._stop.is_set():
                    self._draw()

    def _lines(self):
        try:
            lines = self.render(self.tick)
        except Exception:
            return None
        self.tick += 1
        return lines

    def _draw(self):
        lines = self._lines()
        if lines is None:
            return
        cols = term_cols() - 1
        buf = []
        if self.shown > 1:
            buf.append("\033[%dF" % (self.shown - 1))
        buf.append("\r")
        buf.append("\n".join(fit(l, cols) + "\033[K" for l in lines))
        try:
            sys.stdout.write("".join(buf))
            sys.stdout.flush()
        except Exception:
            pass
        self.shown = len(lines)

    def poke(self, force=False):
        """Called by the job after it updates its counters. Only the no-animation mode draws here."""
        if self.mode != "line":
            return
        now = time.time()
        if not force and now - self.last < 0.25:
            return
        # 1.11: scan workers poke from several threads; one draws, the others carry on without waiting
        if not self.lock.acquire(force):
            return
        try:
            self._poke_line(now)
        finally:
            self.lock.release()

    def _poke_line(self, now):
        self.last = now
        lines = self._lines()
        if lines is None:
            return
        cols = term_cols() - 1
        line = (" %s " % T.g("dot")).join(l.strip() for l in lines)
        line = "  " + line if lines and lines[0].startswith("  ") else line
        line = fit(line, cols)
        sys.stdout.write("\r" + line + " " * max(cols - vis_len(line), 0))
        sys.stdout.flush()
        self.shown = 1

    def _clear(self):
        if not self.shown:
            return
        if self.mode == "anim":
            sys.stdout.write(("\033[%dF" % (self.shown - 1) if self.shown > 1 else "") + "\r\033[J")
        else:
            sys.stdout.write("\r" + " " * (term_cols() - 1) + "\r")
        sys.stdout.flush()
        self.shown = 0

    def say(self, text):
        """Print a line above the live area without garbling it."""
        with self.lock:
            self._clear()
            print(text)
            if self.mode == "anim":
                self._draw()

    def close(self):
        self._stop.set()
        if self.th is not None:
            self.th.join(1.0)
            self.th = None
        with self.lock:
            self._clear()
            if self.mode == "anim":
                sys.stdout.write("\033[?25h")
                sys.stdout.flush()


class Busy(Live):
    """1.16.2 (Chokepoint Labs): '  saving the scan ...' with blinking dots while dsize works without a progress count
    (saving or loading a scan), so a pause of a few seconds doesn't look like a hang. Shows only after 0.3 s, so
    quick saves don't flicker. Animation off: one still line instead (no motion), cleared when done. Piped: nothing."""
    DELAY = 0.3

    def __init__(self, label):
        self.label = label
        Live.__init__(self, self._render)

    def _render(self, tick):
        dots = "." * ((tick // 3 + 1) % 4) if self.mode == "anim" else "..."
        return ["  %s %s" % (T.c("meta", self.label), T.c("dee", dots.ljust(3)))]

    def start(self):
        self.t0 = time.time()
        if self.mode == "off":
            return self
        self.th = threading.Thread(target=self._wait_run, name="dsize-busy")
        self.th.daemon = True
        self.th.start()
        return self

    def _wait_run(self):
        if self._stop.wait(self.DELAY):
            return
        with self.lock:
            if self._stop.is_set():
                return
            if self.mode == "anim":
                sys.stdout.write("\033[?25l")
                self._draw()
            else:
                self._poke_line(time.time())
        if self.mode == "anim":
            self._run()

    def close(self):
        self._stop.set()
        if self.th is not None:
            self.th.join(1.0)
            self.th = None
        with self.lock:
            was = self.shown
            self._clear()
            if self.mode == "anim" and was:
                sys.stdout.write("\033[?25h")
                sys.stdout.flush()


class Job(Live):
    """Live line for a job with a count: Dee's eyes fill with progress (known total) or spin (unknown)."""
    def __init__(self, label, total=None):
        self.label, self.total, self.n, self.text, self.extra = label, total, 0, "", ""
        Live.__init__(self, self._render)

    def set(self, n=None, text=None, extra=None):
        if n is not None:
            self.n = n
        if text is not None:
            self.text = text
        if extra is not None:
            self.extra = extra
        self.poke()

    def _render(self, tick):
        dot = " %s " % T.g("dot")
        still = not T.animate          # 1.10.3: anim off = no moving Dee or spinner, only words and numbers
        if self.total:
            frac = self.n / float(self.total)
            face = "" if still else T.face("working", frac, tick)
            count = "%s/%s" % ("{:,}".format(self.n), "{:,}".format(self.total))
            if still:
                count += " (%.0f%%)" % (frac * 100)
        else:
            face = "" if still else T.face("thinking", None, tick // 2)
            count = "{:,}".format(self.n) if self.n else ""
        head = " ".join(x for x in (face, self.label, count) if x)
        tm = T.c("meta", clock(self.t0, (self.n / float(self.total)) if self.total else None))
        parts = [head] + [x for x in (self.extra, T.c("meta", self.text) if self.text else "", tm) if x]
        return ["  " + dot.join(parts)]


T = Theme()
T.setup()


def pct_text(part, whole):
    """1.14.2: '12%', '3.4%', '0.1%' or '<0.1%' (never '0.0%' for something that is there)."""
    if not whole or part <= 0:
        return "0%"
    p = part * 100.0 / whole
    if p < 0.1:
        return "<0.1%"
    return "%.0f%%" % p if p >= 10 else "%.1f%%" % p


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


def clock(started, frac=None):
    """1.12.1 (Chokepoint Labs): 'elapsed 00:12 · ETA 00:30' for every progress line; ETA only when the share done is known."""
    el = max(time.time() - started, 0.0)
    out = "elapsed %s" % hms(el)
    if frac is not None:
        eta = (el / frac - el) if 0.02 < frac < 1 else 0
        out += " %s ETA %s" % (T.g("dot"), hms(eta) if eta else "--:--")
    return out


def bar(frac, width=20, col=""):
    """A share bar. col: a colour code (C["y"], C["r"]) so the bar follows its % colour (1.12.9, Chokepoint Labs);
    without one it is in the bar colour."""
    frac = max(0.0, min(1.0, frac))
    full = int(frac * width)
    text = T.g("full") * full + T.g("empty") * (width - full)
    return "%s%s%s" % (col, text, C["x"]) if col else T.c("bar", text)


DRIVE_AMBER, DRIVE_RED = 0.75, 0.90       # 1.12.9 (Chokepoint Labs): drive 75% full or more amber, 90% or more red


def drive_colour(frac):
    """Colour code for a whole drive line by how full the drive is ('' below 75%). Goes by the % shown on the line
    (rounded), so a drive that says 75% is amber."""
    pct = round(frac * 100)
    return C["r"] if pct >= DRIVE_RED * 100 else C["y"] if pct >= DRIVE_AMBER * 100 else ""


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


SETTINGS_KEYS = ("anim", "glyphs", "plain", "wt", "threads", "console", "colours", "layout", "keep_to",
                 "snap_auto", "dee_offer", "catchup", "safepoint_auto", "lock_offer")   # chosen with anim / glyphs / plain / wt / threads


def load_settings():
    """{'anim': bool, 'glyphs': 'unicode'|'ascii', 'plain': bool} saved by earlier sessions ({} if none)."""
    try:
        with open(os.path.join(data_dir(), "settings.json"), encoding="utf-8") as f:
            d = json.load(f)
        return {k: d[k] for k in SETTINGS_KEYS if k in d} if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_setting(key, value):
    d = load_settings()
    if value is None:
        d.pop(key, None)            # back to automatic
    else:
        d[key] = value
    try:
        p = os.path.join(data_dir(), "settings.json")
        with open(p + ".tmp", "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1)
        os.replace(p + ".tmp", p)
        return True
    except OSError:
        return False


def admin_command(paths):
    """(program, parameters, folder) that start dsize again on `paths`: through the portable dsize.cmd when it
    sits next to dsize.py, otherwise through this Python."""
    import subprocess
    here = os.path.dirname(os.path.abspath(__file__))
    launcher = os.path.join(here, "dsize.cmd")
    paths = list(paths) + ["--from-admin"]          # the new window checks it really got Administrator rights
    if os.path.isfile(launcher):
        return launcher, subprocess.list2cmdline(paths), here
    args = (["-I"] if sys.flags.isolated else []) + [os.path.abspath(__file__)] + paths
    return sys.executable, subprocess.list2cmdline(args), here


def run_as_admin(paths):
    """Start dsize elevated (Windows asks through UAC). Returns (ok, message)."""
    if not IS_WIN:
        return False, "Administrator mode is a Windows feature. On this system start dsize with sudo instead."
    prog, params, folder = admin_command(paths)
    try:
        import ctypes
        sh = ctypes.windll.shell32
        sh.ShellExecuteW.restype = ctypes.c_void_p
        r = sh.ShellExecuteW(None, "runas", prog, params, folder, 1)
    except Exception as ex:
        return False, "Could not start the Administrator window (%s)." % ex
    r = r or 0
    if r > 32:
        return True, "An Administrator window is opening (Windows asks for permission first)."
    if r == 5:      # SE_ERR_ACCESSDENIED: No was chosen, no administrator password was given, or policy refused
        return False, NO_ADMIN_TEXT
    return False, "Could not start the Administrator window (Windows error %d)." % r


NO_ADMIN_TEXT = ("Windows did not give Administrator permission (the request was cancelled, or no administrator "
                 "password was given). Nothing changed: this window keeps running without Administrator rights, and "
                 "folders it can't read stay counted as unreadable.")


def elevation_type():
    """Windows token: 'full' (running as Administrator), 'limited' (an administrator account, not elevated: UAC
    asks Yes/No), 'standard' (not an administrator, or UAC is off: Windows asks for an administrator's
    password) or '' when unknown / not Windows."""
    if not IS_WIN:
        return ""
    try:
        import ctypes
        from ctypes import wintypes
        a = ctypes.windll.advapi32
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = wintypes.HANDLE
        tok = wintypes.HANDLE()
        if not a.OpenProcessToken(k.GetCurrentProcess(), 0x0008, ctypes.byref(tok)):     # TOKEN_QUERY
            return ""
        try:
            t, n = wintypes.DWORD(), wintypes.DWORD()
            if not a.GetTokenInformation(tok, 18, ctypes.byref(t), 4, ctypes.byref(n)):   # TokenElevationType
                return ""
        finally:
            k.CloseHandle(tok)
        return {1: "standard", 2: "full", 3: "limited"}.get(t.value, "")
    except Exception:
        return ""


def wt_args(argv, cwd=None):
    """Windows Terminal's arguments (after wt.exe) that open dsize (same Python, same arguments) in a new window."""
    import subprocess
    inner = [sys.executable] + (["-I"] if sys.flags.isolated else []) + [os.path.abspath(__file__)] + list(argv)
    inner.append("--no-wt")             # never bounce again, whatever Windows Terminal reports
    # Windows Terminal reads ; as "new tab": escape it in the dsize part
    return subprocess.list2cmdline(["-w", "new", "--title", "dsize", "-d", cwd or os.getcwd()]) + " " + \
        subprocess.list2cmdline(inner).replace(";", "\\;")


def wt_command(argv, wt="wt.exe", cwd=None):
    """Command line that opens dsize (same Python, same arguments) in a new Windows Terminal window."""
    import subprocess
    return subprocess.list2cmdline([wt]) + " " + wt_args(argv, cwd)


WT_ALIAS_HINT = ("Windows Terminal is missing or its 'wt.exe' alias is off: Windows Settings > Apps > Advanced app "
                 "settings > App execution aliases > Terminal (wt.exe) on, or install Windows Terminal from the "
                 "Microsoft Store.")


def find_wt():
    """(path, where it was found) of Windows Terminal's wt.exe, or (None, '').  1.12.7: besides PATH, looks at the
    App Execution Alias in Microsoft/WindowsApps under LOCALAPPDATA directly (a 0-byte link that a PATH search can
    miss, or that is there while WindowsApps is missing from PATH) and the App Paths registry entries."""
    for name in ("wt.exe", "wt"):
        try:
            p = shutil.which(name)
        except Exception:
            p = None
        if p:
            return p, "PATH"
    la = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    alias = os.path.join(la, "Microsoft", "WindowsApps", "wt.exe")
    try:
        if os.path.lexists(alias):
            return alias, "app execution alias"
    except Exception:
        pass
    if IS_WIN:
        try:
            import winreg
            for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                try:
                    with winreg.OpenKey(root, r"Software\Microsoft\Windows\CurrentVersion\App Paths\wt.exe") as k:
                        v = winreg.QueryValue(k, None)
                    if v and os.path.lexists(v.strip('"')):
                        return v.strip('"'), "App Paths registry"
                except OSError:
                    pass
        except Exception:
            pass
    return None, ""


def console_processes():
    """How many processes share this console window (cmd.exe + python.exe = 2 for a double-click), or 0."""
    if not IS_WIN:
        return 0
    try:
        import ctypes
        return int(ctypes.windll.kernel32.GetConsoleProcessList((ctypes.c_uint32 * 16)(), 16))
    except Exception:
        return 0


def wt_check(no_wt=False):
    """1.12.7: (go, reason, wt path) - whether this start should move to Windows Terminal, and in words why
    (not). The same checks run for the double-click hand-off and for 'wt test'."""
    if not IS_WIN:
        return False, "not Windows", None
    if no_wt:
        return False, "started with --no-wt (or already moved to Windows Terminal once)", None
    if os.environ.get("DSIZE_CLICK") != "1":
        return False, "not a double-click start (typed in an open window, or not through dsize.cmd)", None
    if os.environ.get("WT_SESSION"):
        return False, "already in Windows Terminal (WT_SESSION is set)", None
    if load_settings().get("wt") is False:
        return False, "the 'wt off' setting", None
    if Theme._conpty():
        return False, "already in Windows Terminal (Windows 11 default terminal)", None
    n = console_processes()
    if not 0 < n <= 2:              # only cmd.exe + python.exe: a console made just for this double-click
        return False, ("this console window is shared by %d programs (started from another window)" % n if n else
                       "Windows did not say which programs share this console window"), None
    wt, how = find_wt()
    if not wt:
        return False, WT_ALIAS_HINT, None
    return True, "Windows Terminal found (%s)" % how, wt


WT_START = {"tried": False, "reason": "", "error": ""}       # what the hand-off did for this start, for 'wt test'


def _start_wt(wt, argv, cwd=None):
    """Start Windows Terminal running dsize. '' when started, else the error text. Tries CreateProcess first, then
    ShellExecute (which also resolves app aliases and App Paths, and works from an Administrator window)."""
    errors = []
    import subprocess
    try:
        subprocess.Popen(wt_command(argv, wt, cwd), close_fds=True)
        return ""
    except Exception as ex:
        errors.append("start: %s" % ex)
    try:
        import ctypes
        sh = ctypes.windll.shell32
        sh.ShellExecuteW.restype = ctypes.c_void_p
        for prog in (wt, "wt.exe"):
            r = sh.ShellExecuteW(None, "open", prog, wt_args(argv, cwd), cwd or os.getcwd(), 1) or 0
            if r > 32:
                return ""
            errors.append("shell %s: Windows error %d" % (os.path.basename(prog), r))
    except Exception as ex:
        errors.append("shell: %s" % ex)
    return "; ".join(errors)


def open_in_terminal(argv, no_wt=False):
    """1.10.3: a double-clicked dsize.cmd / dsize-admin.cmd opens dsize in Windows Terminal (round eyes, smooth
    colour) when it is installed. True when that window was started and this one can close. Anything else - typed
    in an open cmd/PowerShell window, already in Windows Terminal, no wt.exe, 'wt off', --no-wt - runs right here.
    1.12.7: finds wt.exe also as an app alias / App Paths entry, falls back to ShellExecute, and remembers why it
    stayed (wt test)."""
    go, reason, wt = wt_check(no_wt)
    WT_START.update(tried=go, reason=reason, error="")
    if not go:
        return False
    err = _start_wt(wt, argv)
    if err:
        WT_START.update(reason="Windows Terminal did not start", error=err)
        return False
    return True


# ---------------------------------------------------------------------------------------------------------------
# 1.12.8: your own colours (Chokepoint Labs). colours set / preview / load / save / reset; kept in settings.json as
# {"colours": {"row": "C084FC/141/37", "code": "45", "families": true, ...}} - only what differs from the defaults.
# The file format is what dsize-colours.html copies (one 'element = ... #RRGGBB / 256:n / 16:n' line each).

CAMPBELL16 = {"31": "C50F1F", "32": "13A10E", "33": "C19C00", "34": "0037DA", "35": "881798", "36": "3A96DD",
              "37": "CCCCCC", "90": "767676", "91": "E74856", "92": "16C60C", "93": "F9F1A5", "94": "3B78FF",
              "95": "B4009E", "96": "61D6D6", "97": "F2F2F2"}      # how cmd / Windows Terminal draw SGR 31-37, 90-97
COLOUR_NAMES = collections.OrderedDict([      # the palette of dsize-colours.html (all 4.5:1 or better on black)
    ("sky blue", "7DD3FC"), ("light blue", "93C5FD"), ("cyan", "22D3EE"), ("bright cyan", "67E8F9"),
    ("teal", "2DD4BF"), ("mint", "99F6E4"), ("aqua green", "5EEAD4"), ("green", "4ADE80"), ("lime", "A3E635"),
    ("pale green", "BBF7D0"), ("yellow", "FACC15"), ("lemon", "FDE047"), ("amber", "FBBF24"), ("orange", "FDBA74"),
    ("deep orange", "FB923C"), ("coral", "FB7185"), ("red", "F87171"), ("rose", "FDA4AF"), ("pink", "F9A8D4"),
    ("hot pink", "F472B6"), ("violet", "C084FC"), ("lavender", "D8B4FE"), ("periwinkle", "A5B4FC"),
    ("indigo light", "818CF8"), ("silver", "CBD5E1"), ("grey", "9CA3AF"), ("slate grey", "8B95A5"),
    ("white", "F1F5F9"), ("sand", "FDE68A"), ("peach", "FED7AA"),
    ("console bright cyan", "61D6D6"), ("console bright green", "16C60C"), ("console bright yellow", "F9F1A5"),
    ("console bright red", "E74856"), ("console bright blue", "3B78FF"), ("console bright magenta", "B4009E"),
    ("console yellow", "C19C00"), ("console cyan", "3A96DD"), ("console white", "CCCCCC"),
    ("console bright white", "F2F2F2"), ("console grey", "767676"),
])
BADGE_COLOURS = collections.OrderedDict([("purple", "45"), ("blue", "44"), ("green", "42"), ("red", "41"),
                                         ("cyan", "46"), ("yellow", "43"), ("white", "47")])
FAMILIES = ("look", "clean", "change", "tools", "settings")
COLOUR_ELEMENTS = collections.OrderedDict([     # element: (what it colours, sample)
    ("row", ("list row numbers", "  7")), ("group", ("group numbers (dupes, similar)", "Group 2")),
    ("code", ("view code badge (prompt, goto)", "f7b")), ("value", ("sizes", "1.4 GB")),
    ("count", ("file / folder counts", "7,753")), ("date", ("dates", "2026-12-06")),
    ("rating", ("review ratings", "*5 *K *D")),
    ("head", ("headings, column titles", "Size  Files  Name")), ("bar", ("share bars in ls / top", "██████░░░░")),
    ("dee", ("Dee, prompt folder", "(◕‿◕)")), ("eyes", ("Dee's eyes", "◕‿◕")), ("meta", ("notes, file lists, times", "List: actions.log")),
    ("explain", ("words in hints, usage lines and help", "goes to its folder")),
    ("ok", ("done, [mem 1]", "✓ done")), ("warn", ("warnings, folder 5-25%, drive 75%+ full", "! 19.5%")),
    ("error", ("errors, folder 25%+, drive 90%+ full", "(x_x) 41.3%")), ("dust", ("Dee's unswept bar", "████")),
    ("look", ("help: Look commands", "Navigate")), ("clean", ("help: Clean up commands", "Clean")),
    ("change", ("help: Change files commands", "Change")), ("tools", ("help: Tools commands", "Hash")),
    ("settings", ("help: Settings commands", "Settings")),
])
COLOUR_PALETTES = collections.OrderedDict([
    ("default", ({}, "dsize 1.12.8: Chokepoint Labs' picks, command families on")),
    ("classic", ({"row": "7DD3FC/117/96", "group": "FACC15/220/93", "value": "99F6E4/122/36",
                  "count": "FDBA74/216/33", "date": "A5B4FC/147/94", "head": "F2F2F2/255/97", "bar": "CCCCCC/252/37",
                  "families": False}, "the 1.12.7 colours: sky-blue rows, yellow groups, mint sizes, plain help")),
    ("bright", ({"row": "61D6D6/80/96", "group": "F9F1A5/229/93", "value": "16C60C/40/92", "count": "F2F2F2/255/97",
                 "date": "E74856/167/91", "head": "F2F2F2/255/97", "bar": "CCCCCC/252/37", "meta": "CCCCCC/252/37",
                 "error": "E74856/167/91"},
                "only the bright console colours: looks the same in every console, 16 colours included")),
])
HINT_SWITCHES.update(list(COLOUR_ELEMENTS) + list(COLOUR_PALETTES) + ["danger"])     # colours set row ... in hints


def _hrgb(h):
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def contrast_on_black(h):
    """WCAG contrast ratio of colour 'RRGGBB' against black (4.5 = easy to read, 7 = very easy)."""
    def lin(v):
        v /= 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(v) for v in _hrgb(h))
    return (0.2126 * r + 0.7152 * g + 0.0722 * b + 0.05) / 0.05


def _cdist(p, q):
    rm = (p[0] + q[0]) / 2.0
    return ((2 + rm / 256) * (p[0] - q[0]) ** 2 + 4 * (p[1] - q[1]) ** 2 + (2 + (255 - rm) / 256) * (p[2] - q[2]) ** 2) ** .5


def x256_rgb(n):
    if n >= 232:
        v = 8 + 10 * (n - 232)
        return v, v, v
    lv = (0, 95, 135, 175, 215, 255)
    n -= 16
    return lv[n // 36], lv[(n // 6) % 6], lv[n % 6]


def near256(h):
    p = _hrgb(h)
    return min(range(16, 256), key=lambda n: _cdist(p, x256_rgb(n)))


def near16(h):
    p = _hrgb(h)
    return min(CAMPBELL16, key=lambda k: _cdist(p, _hrgb(CAMPBELL16[k])))


def colour_value(text):
    """'#C084FC', 'c084fc' or a palette name ('violet', 'Hot pink') -> 'C084FC', else None."""
    t = text.strip().lower()
    m = re.match(r"^#?([0-9a-f]{6})$", t)
    if m:
        return m.group(1).upper()
    t = re.sub(r"[\s_\-]+", " ", t)
    return COLOUR_NAMES.get(t)


def colour_spec(h, n256=None, s16=None):
    """'RRGGBB/n256/s16' with the 256 / 16-colour forms worked out when not given."""
    n256 = n256 if n256 is not None and 16 <= int(n256) <= 255 else near256(h)
    s16 = s16 if s16 in CAMPBELL16 else near16(h)
    return "%s/%d/%s" % (h.upper(), int(n256), s16)


def spec_token(spec, bold):
    h, n, s = spec.split("/")
    return (_hrgb(h), int(n), s, bold)


def token_spec(tok):
    (r, g, b), n, s, _ = tok
    return "%02X%02X%02X/%d/%s" % (r, g, b, n, s)


def colour_warnings(spec):
    """Readability warnings for a colour on black ([] when fine)."""
    h, n, s = spec.split("/")
    out = []
    c = contrast_on_black(h)
    if c < 4.5:
        out.append("hard to read on black (%.1f:1, 4.5 or more is easy)" % c)
    c16 = contrast_on_black(CAMPBELL16[s])
    if c16 < 4.5:
        out.append("in 16-colour consoles (and the Tab prompt) it shows as console colour %s, hard to read (%.1f:1)"
                   % (s, c16))
    return out


def parse_colour_file(text):
    """Colours from a palette file / the text dsize-colours.html copies. Returns (overrides, notes): overrides
    hold only what differs from the built-in defaults."""
    over, notes, seen = {}, [], False
    for raw in text.splitlines():
        line = raw.strip().lstrip("*").strip()
        if not line or line.startswith(("#", "(", "dsize colours")):
            continue
        m = re.match(r"^command\s+families\s*=\s*(on|off)\s*(?::\s*(.*))?$", line, re.I)
        if m:
            seen = True
            over["families"] = m.group(1).lower() == "on"
            for fam, h in re.findall(r"([a-z]+)\s+#?([0-9A-Fa-f]{6})", m.group(2) or ""):
                if fam.lower() in FAMILIES:
                    over[fam.lower()] = colour_spec(h)
                else:
                    notes.append("unknown command family: %s" % fam)
            continue
        m = re.match(r"^([a-z]+)\s*=\s*(.+)$", line, re.I)
        if not m:
            notes.append("not understood: %s" % line[:60])
            continue
        key, val = m.group(1).lower(), m.group(2)
        if key == "danger":
            if "current" not in val.lower():
                notes.append("danger stays bold red: delete/move confirmations never change colour")
            continue
        if key not in COLOUR_ELEMENTS:
            notes.append("unknown element: %s" % key)
            continue
        seen = True
        if key == "code":
            b = re.search(r"1?;?3[07];(4[1-7])", val) or re.search(r"\bon\s+([a-z]+)", val, re.I)
            bg = b.group(1) if b else ""
            bg = BADGE_COLOURS.get(bg.lower(), bg)
            if bg in BADGE_COLOURS.values():
                over["code"] = bg
            else:
                notes.append("code: badge colour not understood: %s" % val[:40])
            continue
        if re.search(r"\bcurrent\b", val, re.I):
            continue            # the chart's 'current' = keep dsize's own default (1.12.9)
        hm = re.search(r"#?\b([0-9A-Fa-f]{6})\b", val)
        if not hm:
            if "current" not in val.lower():
                h = colour_value(val.split("/")[0])
                if h:
                    over[key] = colour_spec(h)
                else:
                    notes.append("%s: colour not understood: %s" % (key, val[:40]))
            continue
        n = re.search(r"256\s*:\s*(\d{1,3})", val)
        s16 = re.search(r"\b16\s*:\s*(\d{2})\b", val)
        over[key] = colour_spec(hm.group(1), n and int(n.group(1)), s16 and s16.group(1))
    if not seen:
        notes.append("no colour lines found")
    # keep only what differs from the defaults
    for k in list(over):
        if k == "families" and over[k] is True:
            del over[k]
        elif k == "code" and over[k] == "45":
            del over[k]
        elif k in Theme.TOKENS and over[k] == token_spec(Theme.TOKENS[k]):
            del over[k]
    return over, notes


def colour_file_text(over):
    """A palette file (the format dsize-colours.html copies), for colours save."""
    lines = ["dsize colours (saved by dsize %s; colours load <file> reads it back)" % VERSION]
    for k, (what, _) in COLOUR_ELEMENTS.items():
        if k in FAMILIES:
            continue
        mark = "* " if k in over else "  "
        if k == "code":
            bg = over.get("code", "45")
            name = next(n for n, v in BADGE_COLOURS.items() if v == bg)
            lines.append("%scode = %s on %s (16-col %s;%s)" % (mark, "Black" if bg in ("43", "46", "47") else "White",
                                                               name, "30" if bg in ("43", "46", "47") else "1;37", bg))
            continue
        h, n, s = (over.get(k) or token_spec(Theme.TOKENS[k])).split("/")
        lines.append("%s%s = #%s / 256:%s / 16:%s" % (mark, k, h, n, s))
    lines.append("  danger = current")
    fam_on = over.get("families", True)
    fams = ", ".join("%s #%s" % (f, (over.get(f) or token_spec(Theme.TOKENS[f])).split("/")[0]) for f in FAMILIES)
    lines.append("%scommand families = %s: %s" % ("* " if any(k in over for k in FAMILIES + ("families",)) else "  ",
                                                 "on" if fam_on else "off", fams))
    lines.append("(* = changed from the dsize defaults)")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------------------------------------------
# 1.12.7: 'console' - font, size and colours of the CLASSIC console window, for this window only while dsize runs.
# Uses the Windows console API (SetCurrentConsoleFontEx, SetConsoleScreenBufferInfoEx). Nothing goes to the registry
# or the shortcut: the old values come back on quit / 'console reset', and everything is gone when the window closes.
# Does nothing in Windows Terminal (it has its own settings) or when the output is not a console.

def _rgb(h):
    """'RRGGBB' -> Windows COLORREF 0x00BBGGRR."""
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return r | (g << 8) | (b << 16)


# console colour slots (Windows order): black, blue, green, cyan, red, magenta, yellow, white, then the bright ones
CAMPBELL = ("0C0C0C", "0037DA", "13A10E", "3A96DD", "C50F1F", "881798", "C19C00", "CCCCCC",
            "767676", "3B78FF", "16C60C", "61D6D6", "E74856", "B4009E", "F9F1A5", "F2F2F2")
HICONTRAST = ("000000", "5C9DFF", "3FD94A", "4FE0F0", "FF5C5C", "E07CFF", "FFD75F", "E8E8E8",
              "A0A0A0", "8AB8FF", "7CFF7C", "8CF6FF", "FF8C8C", "F0A8FF", "FFF08C", "FFFFFF")
CONSOLE_PRESETS = collections.OrderedDict([
    ("dark", dict(fonts=("Cascadia Mono", "Consolas", "Lucida Console"), size=None, colours=HICONTRAST,
                  what="high-contrast dark: pure black, brighter colours, Cascadia Mono or Consolas")),
    ("reader", dict(fonts=("Consolas", "Cascadia Mono", "Lucida Console"), size=24, colours=HICONTRAST,
                    what="screen-reader / low-vision friendly: large 24 font, high contrast")),
    ("campbell", dict(fonts=("Cascadia Mono", "Consolas", "Lucida Console"), size=None, colours=CAMPBELL,
                      what="Windows Terminal's own default colours and font, in the classic window")),
    ("large", dict(fonts=(), size=22, colours=None, what="same font and colours, size 22")),
])
FONT_TEST = "◔ ◑ ◕ ● ○ ‿ ✓ ↻ █▓░ ╔═╗║╚╝ ▸"     # Dee's eyes and face, the splash's block letters and box lines
CONSOLE_FONTS_KNOWN = ("Cascadia Mono", "Cascadia Code", "Consolas", "Lucida Console", "Courier New", "MS Gothic",
                       "NSimSun", "SimSun-ExtB", "Lucida Sans Typewriter", "DejaVu Sans Mono", "Source Code Pro")


def font_missing(face, chars=FONT_TEST):
    """Characters of `chars` that font `face` has no glyph for ([] = it draws them all), or None when Windows
    can't tell (not Windows, font not installed). GDI glyph lookup: the classic console has no font fallback,
    so a missing glyph is drawn as a box."""
    if not IS_WIN:
        return None
    chars = "".join(c for c in chars if not c.isspace())
    try:
        import ctypes
        u, g = ctypes.windll.user32, ctypes.windll.gdi32
        u.GetDC.restype = ctypes.c_void_p
        g.CreateFontW.restype = ctypes.c_void_p
        g.SelectObject.restype = ctypes.c_void_p
        g.GetGlyphIndicesW.restype = ctypes.c_uint32
        hdc = u.GetDC(None)
        if not hdc:
            return None
        try:
            hf = g.CreateFontW(-16, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 0, 0, ctypes.c_wchar_p(face))
            if not hf:
                return None
            old = g.SelectObject(ctypes.c_void_p(hdc), ctypes.c_void_p(hf))
            try:
                buf = ctypes.create_unicode_buffer(64)
                g.GetTextFaceW(ctypes.c_void_p(hdc), 64, buf)
                if buf.value.lower() != face.lower():       # Windows substituted another font: not installed
                    return None
                idx = (ctypes.c_ushort * len(chars))()
                n = g.GetGlyphIndicesW(ctypes.c_void_p(hdc), ctypes.c_wchar_p(chars), len(chars), idx, 1)
                if n == 0xFFFFFFFF:
                    return None
                return [c for c, i in zip(chars, idx) if i == 0xFFFF]
            finally:
                g.SelectObject(ctypes.c_void_p(hdc), ctypes.c_void_p(old))
                g.DeleteObject(ctypes.c_void_p(hf))
        finally:
            u.ReleaseDC(None, ctypes.c_void_p(hdc))
    except Exception:
        return None


def fixed_width_fonts():
    """Names of the installed fixed-width TrueType fonts, known console fonts first."""
    found = []
    if IS_WIN:
        try:
            import ctypes
            from ctypes import wintypes

            class LogFont(ctypes.Structure):
                _fields_ = [("lfHeight", wintypes.LONG), ("lfWidth", wintypes.LONG),
                            ("lfEscapement", wintypes.LONG), ("lfOrientation", wintypes.LONG),
                            ("lfWeight", wintypes.LONG), ("lfItalic", wintypes.BYTE), ("lfUnderline", wintypes.BYTE),
                            ("lfStrikeOut", wintypes.BYTE), ("lfCharSet", wintypes.BYTE),
                            ("lfOutPrecision", wintypes.BYTE), ("lfClipPrecision", wintypes.BYTE),
                            ("lfQuality", wintypes.BYTE), ("lfPitchAndFamily", wintypes.BYTE),
                            ("lfFaceName", wintypes.WCHAR * 32)]
            names = set()

            def cb(lf, tm, kind, lp):
                f = lf.contents
                if f.lfPitchAndFamily & 3 == 1 and kind & 4 and not f.lfFaceName.startswith("@"):
                    names.add(f.lfFaceName)        # FIXED_PITCH, TRUETYPE_FONTTYPE, not a vertical (@) font
                return 1
            proto = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.POINTER(LogFont), ctypes.c_void_p, wintypes.DWORD,
                                       wintypes.LPARAM)
            u, g = ctypes.windll.user32, ctypes.windll.gdi32
            u.GetDC.restype = ctypes.c_void_p
            hdc = u.GetDC(None)
            try:
                lf = LogFont()
                lf.lfCharSet = 1                     # DEFAULT_CHARSET: every font
                g.EnumFontFamiliesExW(ctypes.c_void_p(hdc), ctypes.byref(lf), proto(cb), 0, 0)
            finally:
                u.ReleaseDC(None, ctypes.c_void_p(hdc))
            found = sorted(names, key=str.lower)
        except Exception:
            found = []
    known = [f for f in CONSOLE_FONTS_KNOWN if f in found or (not found and font_missing(f) is not None)]
    return known + [f for f in found if f not in known]


class Console:
    """The classic console window's font and colour table: read, change, put back."""
    saved = None            # (font, buffer info) before dsize changed anything
    preset = ""             # what is applied now

    @staticmethod
    def usable():
        """'' when this window can be changed, else why not."""
        if not IS_WIN:
            return "the console command changes the classic Windows console window only"
        try:
            if not sys.stdout.isatty():
                return "output is not a console window"
        except Exception:
            return "output is not a console window"
        if os.environ.get("WT_SESSION") or Theme._conpty():
            return "this is Windows Terminal: its own Settings (Ctrl+,) set font and colours"
        return ""

    @staticmethod
    def _api():
        import ctypes
        from ctypes import wintypes

        class Coord(ctypes.Structure):
            _fields_ = [("X", wintypes.SHORT), ("Y", wintypes.SHORT)]

        class Rect(ctypes.Structure):
            _fields_ = [("Left", wintypes.SHORT), ("Top", wintypes.SHORT), ("Right", wintypes.SHORT),
                        ("Bottom", wintypes.SHORT)]

        class FontInfo(ctypes.Structure):      # CONSOLE_FONT_INFOEX
            _fields_ = [("cbSize", wintypes.ULONG), ("nFont", wintypes.DWORD), ("X", wintypes.SHORT),
                        ("Y", wintypes.SHORT), ("FontFamily", wintypes.UINT), ("FontWeight", wintypes.UINT),
                        ("FaceName", wintypes.WCHAR * 32)]

        class BufInfo(ctypes.Structure):       # CONSOLE_SCREEN_BUFFER_INFOEX
            _fields_ = [("cbSize", wintypes.ULONG), ("dwSize", Coord), ("dwCursorPosition", Coord),
                        ("wAttributes", wintypes.WORD), ("srWindow", Rect), ("dwMaximumWindowSize", Coord),
                        ("wPopupAttributes", wintypes.WORD), ("bFullscreenSupported", wintypes.BOOL),
                        ("ColorTable", wintypes.DWORD * 16)]
        k = ctypes.windll.kernel32
        k.GetStdHandle.restype = ctypes.c_void_p
        return ctypes, k, ctypes.c_void_p(k.GetStdHandle(-11)), FontInfo, BufInfo

    @classmethod
    def read(cls):
        """(font face, size, colour table as 16 COLORREFs) of this window, or None."""
        try:
            ctypes, k, h, FontInfo, BufInfo = cls._api()
            f = FontInfo()
            f.cbSize = ctypes.sizeof(FontInfo)
            b = BufInfo()
            b.cbSize = ctypes.sizeof(BufInfo)
            if not k.GetCurrentConsoleFontEx(h, False, ctypes.byref(f)) or \
                    not k.GetConsoleScreenBufferInfoEx(h, ctypes.byref(b)):
                return None
            return {"face": f.FaceName, "size": f.Y, "width": f.X, "family": f.FontFamily, "weight": f.FontWeight,
                    "colours": tuple(b.ColorTable)}
        except Exception:
            return None

    @classmethod
    def _remember(cls):
        if cls.saved is None:
            cls.saved = cls.read()
            if cls.saved is not None:
                import atexit
                atexit.register(cls.reset)
        return cls.saved is not None

    @classmethod
    def set_font(cls, face=None, size=None):
        """Change this window's font (face and/or height in pixels). Returns the face Windows actually took."""
        ctypes, k, h, FontInfo, BufInfo = cls._api()
        f = FontInfo()
        f.cbSize = ctypes.sizeof(FontInfo)
        k.GetCurrentConsoleFontEx(h, False, ctypes.byref(f))
        if face:
            f.FaceName = face[:31]
            f.FontFamily = 54          # FF_MODERN | TMPF_TRUETYPE | TMPF_VECTOR
            f.FontWeight = 400
            f.X = 0
        if size:
            f.Y = int(size)
            f.X = 0
        f.nFont = 0
        k.SetCurrentConsoleFontEx(h, False, ctypes.byref(f))
        now = cls.read()
        return now["face"] if now else ""

    @classmethod
    def set_colours(cls, table):
        ctypes, k, h, FontInfo, BufInfo = cls._api()
        b = BufInfo()
        b.cbSize = ctypes.sizeof(BufInfo)
        if not k.GetConsoleScreenBufferInfoEx(h, ctypes.byref(b)):
            return False
        for i, c in enumerate(table[:16]):
            b.ColorTable[i] = c if isinstance(c, int) else _rgb(c)
        b.srWindow.Right += 1          # Windows quirk: Get returns the window one smaller than Set expects
        b.srWindow.Bottom += 1
        return bool(k.SetConsoleScreenBufferInfoEx(h, ctypes.byref(b)))

    @classmethod
    def apply(cls, name):
        """Apply a preset to this window. Returns (ok, message)."""
        why = cls.usable()
        if why:
            return False, why
        p = CONSOLE_PRESETS.get(name)
        if not p:
            return False, "no preset called %s (presets: %s)" % (name, ", ".join(CONSOLE_PRESETS))
        if not cls._remember():
            return False, "Windows did not let dsize read this window's font and colours"
        face = next((f for f in p["fonts"] if font_missing(f) is not None), None)
        got = cls.set_font(face, p["size"]) if (face or p["size"]) else ""
        if p["colours"]:
            cls.set_colours(p["colours"])
        cls.preset = name
        note = ""
        if face and got and got.lower() != face.lower():
            note = " (the console did not take %s, it kept %s)" % (face, got)
        return True, "%s applied to this window%s" % (name, note)

    @classmethod
    def reset(cls):
        """Put back the font, size and colours this window had before dsize changed them."""
        s = cls.saved
        if not s:
            return False
        try:
            ctypes, k, h, FontInfo, BufInfo = cls._api()
            f = FontInfo()
            f.cbSize = ctypes.sizeof(FontInfo)
            f.FaceName, f.Y, f.X, f.FontFamily, f.FontWeight = s["face"], s["size"], s["width"], s["family"], \
                s["weight"]
            k.SetCurrentConsoleFontEx(h, False, ctypes.byref(f))
            cls.set_colours(s["colours"])
        except Exception:
            return False
        cls.preset = ""
        return True


def start_console(name):
    """At start: apply the remembered/--console preset in a classic console window; quietly nothing elsewhere."""
    if not name or name == "off" or Console.usable():
        return False
    try:
        return Console.apply(name)[0]
    except Exception:
        return False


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


def explorer_select(p):
    """Open Explorer on p's folder with p selected. Returns None or an error text."""
    if not IS_WIN:
        return "Explorer is only on Windows (%s)" % p
    try:
        import subprocess
        subprocess.Popen('explorer /select,"%s"' % disp(p))
        return None
    except OSError as ex:
        return str(ex)


def _rmdir_quiet(p):
    try:
        os.rmdir(lp(p))
    except OSError:
        pass


def _bsize(n):
    return "%d KB" % (n // 1024) if n and n >= 1024 and n % 1024 == 0 else "%d B" % (n or 0)


def _mbs(v):
    return "{:,.0f}".format(v) if v >= 10 else "%.1f" % v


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
class _Tally(object):
    """One worker's share of a threaded scan (1.11): the same counters and lists the Scanner keeps,
    merged into the Scanner when every worker is done, so no lock is ever taken per file."""
    COUNTS = ("errors", "skipped_links", "scanned_bytes", "scanned_files", "scanned_dirs", "cloud_bytes",
              "cloud_files", "readonly_files", "hardlink_bytes", "compress_saved")
    LISTS = ("big", "media", "docs")

    def __init__(self, min_bytes):
        for k in self.COUNTS:
            setattr(self, k, 0)
        for k in self.LISTS:
            setattr(self, k, [])
        self.min_bytes = min_bytes
        self.ext = {}
        self.age = {label: [0, 0] for _, label in AGE_BUCKETS}


class Scanner(object):
    def __init__(self, root, min_mb=10, quiet=False, threads=1):
        self.root = norm_root(root)
        self.quiet = quiet                          # no progress line (used for safety re-checks)
        self.threads = max(1, int(threads or 1))    # 1.11: 1 = the single-thread loop of 1.10.3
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
        self.readonly_files = 0                     # files with the read-only flag (delete warns about them)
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
        """Cheap: only notes where the scan is. Drawing is done by the Live area (Dee on a side thread,
        or a plain line at most 4 times a second when animation is off)."""
        if getattr(self, "quiet", False):
            return
        self._at = current
        lv = getattr(self, "_live", None)
        if lv is not None:
            lv.poke(final)

    def _render(self, tick):
        """Live lines for the scan: Dee cleaning the bar (drive scan: total known) or a spinner (folder scan)."""
        now = time.time()
        el = max(now - self.started, 0.001)
        done_b, done_f = self._totals()
        rate = done_f / el
        dot = " %s " % T.g("dot")
        at = getattr(self, "_at", "") or ""
        if self.target:
            frac = min(done_b / float(self.target), 1.0)
            # anim off (1.10.3): the word "scanning" instead of a bar, so nothing moves and screen readers say words
            lead = T.dee_bar(frac, 24, tick) if T.animate else "scanning"
            line1 = "  %s  %s  %s  %s" % (lead, T.c("eyes", "%3.0f%%" % (frac * 100)),
                                          T.c("value", "%s / %s" % (hs(done_b), hs(self.target))),
                                          T.c("meta", clock(self.started, frac)))
            return [line1, "  " + T.c("meta", "%s files%s%s/s%s%s" % ("{:,}".format(done_f), dot,
                                                                      "{:,.0f}".format(rate), dot, at))]
        face = T.face("thinking", None, tick // 2) if T.animate else ""
        return ["  " + (face + " " if face else "") + "scanning" + dot + T.c("value", hs(done_b)) + dot
                + "%s files" % "{:,}".format(done_f) + dot + T.c("meta", clock(self.started)) + dot + T.c("meta", at)]

    def _totals(self):
        """(bytes, files) so far; during a threaded scan the workers' tallies are added up (approximate)."""
        tallies = getattr(self, "_tallies", None)
        if not tallies:
            return self.scanned_bytes, self.scanned_files
        return sum(t.scanned_bytes for t in tallies), sum(t.scanned_files for t in tallies)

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
        self._live = None if self.quiet else Live(self._render).start()
        try:
            return self._scan()
        except KeyboardInterrupt:
            self._close_live()
            print("  %s %s" % (T.mark("warn"), getattr(self, "stop_msg", "scan stopped - nothing was saved")))
            raise
        finally:
            self._close_live()

    def _close_live(self):
        lv = getattr(self, "_live", None)
        self._live = None
        if lv is not None:
            lv.close()
        self.__dict__.pop("_at", None)
        self.__dict__.pop("_live", None)      # never pickled with the scan
        self.__dict__.pop("_tallies", None)
        self.__dict__.pop("_stop", None)

    def _entries(self, it, acc=None):
        """Folder entries; a folder that fails half-way through listing counts as one unreadable item
        instead of ending the scan (seen on Linux /proc; can happen on a dropped network drive)."""
        acc = self if acc is None else acc
        while True:
            try:
                e = next(it)
            except StopIteration:
                return
            except OSError:
                acc.errors += 1
                return
            yield e

    def _scan(self):
        # 1.16: where the drive's change journal stands as the scan begins, so a saved scan can catch up later
        self.usn = usn_query(self.root) if not self.quiet else None
        name = self.root.rstrip("\\/") or self.root
        root = Node(name)
        winsxs = os.path.normcase(os.path.join(os.environ.get("SystemRoot", "C:\\Windows"), "WinSxS")) if IS_WIN else None
        if self.threads > 1:
            self._scan_threaded(root, winsxs)
        else:
            # 1 thread: the loop of 1.10.3 (depth first, one stack)
            stack = [(lp(self.root), root, getattr(self, "root_hardlinks", False))]
            while stack:
                path, node, hardlinks = stack.pop()
                stack.extend(self._scan_dir(self, path, node, hardlinks, winsxs))
                self.progress(disp(path))
        self.progress("finalising...", final=True)
        self._rollup(root)
        self.elapsed = time.time() - self.started
        return root

    def _scan_dir(self, acc, path, node, hardlinks, winsxs):
        """Read one folder: fill its Node and add to acc (the Scanner itself, or one worker's _Tally).
        Returns the subfolders still to read as [(path, Node, hardlinks)].
        1.16: the per-file work is kept in local variables and written back once per folder, the extension is
        found without os.path.splitext, and the read-only/age checks are inlined (same results as 1.15.5,
        measured ~35% less Python time per file)."""
        subdirs = []
        acc.scanned_dirs += 1
        try:
            it = os.scandir(path)
        except OSError:
            acc.errors += 1
            return subdirs
        min_b, big, ext, age, media, docs = acc.min_bytes, acc.big, acc.ext, acc.age, acc.media, acc.docs
        children = node.children
        is_link = self.is_link
        own = nfiles = nro = nlinks = nerr = 0
        cloud_b = cloud_n = saved = hl_b = 0
        newest = node.newest
        ext_get = ext.get
        media_ext, doc_ext = MEDIA_EXT, DOC_EXT
        with it:
            while True:
                try:
                    e = next(it)
                except StopIteration:
                    break
                except OSError:          # a folder that fails half-way through listing: one unreadable item
                    nerr += 1
                    break
                try:
                    st = e.stat(follow_symlinks=False)
                    if HAS_ATTRS:
                        attrs = st.st_file_attributes
                        tag = getattr(st, "st_reparse_tag", None)
                    else:
                        attrs, tag = 0, None
                    if (attrs & REPARSE or e.is_symlink()) and is_link(e, attrs, tag):
                        nlinks += 1
                        continue
                    name = e.name
                    if e.is_dir(follow_symlinks=False):
                        child = Node(name, node)
                        children[name] = child
                        hl = hardlinks or (winsxs is not None and os.path.normcase(disp(e.path)) == winsxs)
                        subdirs.append((e.path, child, hl))
                        continue
                    sz, mt = st.st_size, st.st_mtime
                    if attrs & CLOUD_ATTRS:
                        cloud_b += sz
                        cloud_n += 1
                        continue
                    if attrs & (ATTR_SPARSE | ATTR_COMPRESSED) or tag == TAG_WOF:
                        real = disk_size(e.path, sz)
                        if real < sz:
                            saved += sz - real
                            sz = real
                    if hardlinks:
                        # WinSxS: files hard-linked into System32 are counted once, there
                        try:
                            if os.lstat(e.path).st_nlink > 1:
                                hl_b += sz
                                continue
                        except OSError:
                            pass
                    own += sz
                    nfiles += 1
                    if (attrs & ATTR_READONLY) if HAS_ATTRS else not st.st_mode & stat.S_IWUSR:
                        nro += 1
                    if mt > newest:
                        newest = mt
                    # extension exactly as os.path.splitext: the last dot, unless only dots come before it
                    i = name.rfind(".")
                    if i > 0 and (name[0] != "." or name[:i].lstrip(".")):
                        x = name[i:].lower()
                    else:
                        x = "(none)"
                    rec = ext_get(x)
                    if rec is None:
                        ext[x] = [sz, 1]
                    else:
                        rec[0] += sz
                        rec[1] += 1
                    yrs = (NOW - mt) / YEAR
                    for limit, label in AGE_BUCKETS:
                        if yrs < limit:
                            break
                    a = age[label]
                    a[0] += sz
                    a[1] += 1
                    if sz >= min_b:
                        big.append((sz, mt, disp(e.path)))
                        if x in media_ext:
                            media.append(big[-1])
                    elif x in media_ext and sz >= MEDIA_MIN:
                        media.append((sz, mt, disp(e.path)))
                    if x in doc_ext and sz > 0:
                        docs.append((sz, mt, disp(e.path)))
                except OSError:
                    nerr += 1
        node.own += own
        node.files += nfiles
        node.newest = newest
        acc.scanned_bytes += own
        acc.scanned_files += nfiles
        acc.readonly_files += nro
        acc.skipped_links += nlinks
        acc.errors += nerr
        acc.cloud_bytes += cloud_b
        acc.cloud_files += cloud_n
        acc.compress_saved += saved
        acc.hardlink_bytes += hl_b
        return subdirs

    def _scan_threaded(self, root, winsxs):
        """1.11: several workers read folders at once. os.scandir and stat let go of Python's lock while
        Windows reads the disk, so folders on an SSD or network share are listed in parallel.
        Each folder's Node is filled only by the worker that reads it, so the tree needs no locks;
        counters go into one _Tally per worker and are added up at the end."""
        import queue
        n = self.threads
        work = queue.LifoQueue()           # last in, first out: depth first, like the 1-thread loop
        lock = threading.Lock()
        done = threading.Event()
        self._stop = stop = threading.Event()
        tallies = self._tallies = [_Tally(self.min_bytes) for _ in range(n)]
        state = {"pending": 1, "fail": None}
        work.put((lp(self.root), root, getattr(self, "root_hardlinks", False)))

        def worker(acc):
            while not stop.is_set():
                try:
                    item = work.get(timeout=0.1)
                except queue.Empty:
                    continue
                if item is None:
                    return
                path, node, hardlinks = item
                try:
                    subs = self._scan_dir(acc, path, node, hardlinks, winsxs)
                except BaseException as ex:       # never leave the main thread waiting forever
                    state["fail"] = ex
                    stop.set()
                    done.set()
                    return
                for sub in subs:
                    work.put(sub)
                with lock:
                    state["pending"] += len(subs) - 1
                    finished = state["pending"] == 0
                self.progress(disp(path))
                if finished:
                    done.set()

        ths = [threading.Thread(target=worker, args=(t,), name="dsize-scan-%d" % i) for i, t in enumerate(tallies)]
        for th in ths:
            th.daemon = True
            th.start()
        try:
            while not done.wait(0.2):      # a timed wait, so Ctrl+C reaches the main thread on Windows
                pass
        finally:
            stop.set()                     # Ctrl+C or an error: every worker stops after its current folder
            for _ in ths:
                work.put(None)
            for th in ths:
                th.join(5.0)
        if state["fail"] is not None:
            raise state["fail"]
        self._merge(tallies)

    def _merge(self, tallies):
        for t in tallies:
            for k in _Tally.COUNTS:
                setattr(self, k, getattr(self, k) + getattr(t, k))
            for x, (b, c) in t.ext.items():
                rec = self.ext.get(x)
                if rec is None:
                    self.ext[x] = [b, c]
                else:
                    rec[0] += b
                    rec[1] += c
            for label, (b, c) in t.age.items():
                self.age[label][0] += b
                self.age[label][1] += c
            for k in _Tally.LISTS:
                getattr(self, k).extend(getattr(t, k))
        for k in _Tally.LISTS:       # workers finish in any order: sort by path so every run lists the same way
            getattr(self, k).sort(key=lambda r: r[2])
        self._tallies = None

    def done_line(self):
        """Dee's last word on a scan: spotless, done with problems, or couldn't read it."""
        dot = " %s " % T.g("dot")
        took = "%.0f s" % self.elapsed if getattr(self, "elapsed", 0) < 120 else hms(self.elapsed)
        if self.errors and not self.scanned_files and self.scanned_dirs <= 1:
            return "  %s can't read %s%sno access, or the drive isn't ready" % (T.mark("error"), self.root, dot)
        summary = "%s in %s files%s%s" % (T.c("value", hs(self.scanned_bytes)), "{:,}".format(self.scanned_files),
                                           dot, took)
        if self.errors:
            hint = "" if is_elevated() or not IS_WIN else "\n         " + T.c(
                "meta", "type  admin  to scan again as Administrator and read them")
            return "  %s done%s%s%s%s unreadable%s" % (T.mark("warn"), dot, summary, dot,
                                                     T.c("warn", "{:,}".format(self.errors)), hint)
        return "  %s spotless%s%s" % (T.mark("done"), dot, summary)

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


# ---------- 1.16: NTFS change journal catch-up (idea from rustyfiles' usn.rs) ----------
# Windows keeps a per-volume log of every change (the USN change journal). Since Windows 10 1709 any user can read
# which FOLDERS had something created, deleted, renamed or written in them (the names are left out). A full scan notes
# where the journal stood when it began; later dsize reads only the records since then and lists just those folders
# again, instead of the whole drive. Anything unexpected -> the caller falls back to a full scan. Read-only throughout.
FSCTL_QUERY_USN_JOURNAL = 0x000900F4
FSCTL_READ_UNPRIVILEGED_USN_JOURNAL = 0x000903AB
USN_MAX_FOLDERS = 50000            # more changed folders than this: a full scan is about as quick, and simpler
_usn_k32 = None


class UsnGap(Exception):
    """The journal can't tell what changed since the saved point (reset, wrapped, not readable)."""


def _usn_api():
    global _usn_k32
    if _usn_k32 is None:
        import ctypes
        from ctypes import wintypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                  wintypes.DWORD, wintypes.HANDLE]
        k.CreateFileW.restype = wintypes.HANDLE
        k.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p,
                                      wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
        k.DeviceIoControl.restype = wintypes.BOOL
        k.OpenFileById.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                   wintypes.DWORD]
        k.OpenFileById.restype = wintypes.HANDLE
        k.GetFinalPathNameByHandleW.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
        k.GetFinalPathNameByHandleW.restype = wintypes.DWORD
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        _usn_k32 = (ctypes, wintypes, k)
    return _usn_k32


def _usn_open(path):
    """A handle on the folder (attributes only, any folder of the volume will do), or None."""
    ctypes, wintypes, k = _usn_api()
    h = k.CreateFileW(lp(path), 0x80, 7, None, 3, 0x02000000, None)    # FILE_READ_ATTRIBUTES, share all, OPEN_EXISTING, BACKUP_SEMANTICS
    if h is None or h == wintypes.HANDLE(-1).value:
        return None
    return h


def _usn_query_handle(h):
    ctypes, wintypes, k = _usn_api()
    buf = ctypes.create_string_buffer(64)
    got = wintypes.DWORD(0)
    if not k.DeviceIoControl(h, FSCTL_QUERY_USN_JOURNAL, None, 0, buf, 64, ctypes.byref(got), None) or got.value < 24:
        return None
    jid, first, nxt = _st.unpack_from("<Qqq", buf.raw, 0)
    return jid, first, nxt


def usn_supported():
    """The change journal can be asked here (Windows; tests replace this)."""
    return IS_WIN


def usn_query(path):
    """(journal id, first USN kept, next USN) of the volume holding path; None when there is no journal
    (FAT/exFAT USB sticks, network drives, journal turned off) or not on Windows."""
    if not IS_WIN:
        return None
    try:
        h = _usn_open(path)
        if h is None:
            return None
        try:
            return _usn_query_handle(h)
        finally:
            _usn_api()[2].CloseHandle(h)
    except Exception:
        return None


def usn_changed_folders(path, jid, start, limit=USN_MAX_FOLDERS):
    """File ids of the folders with any change since USN `start` of journal `jid`, and the journal's next USN.
    Raises UsnGap when that can't be told (another journal, records already dropped, too many changes)."""
    ctypes, wintypes, k = _usn_api()
    h = _usn_open(path)
    if h is None:
        raise UsnGap("the drive can't be opened")
    try:
        now = _usn_query_handle(h)
        if now is None:
            raise UsnGap("this drive has no change journal")
        if now[0] != jid:
            raise UsnGap("the change journal was reset since that scan")
        if start < now[1]:
            raise UsnGap("the change journal no longer goes back to that scan")
        if start > now[2]:
            raise UsnGap("the saved position is ahead of the journal")
        end = now[2]
        out = ctypes.create_string_buffer(1 << 20)
        got = wintypes.DWORD(0)
        folders = set()
        at = start
        while at < end:
            # READ_USN_JOURNAL_DATA_V1: StartUsn, ReasonMask, ReturnOnlyOnClose, Timeout, BytesToWaitFor, UsnJournalID,
            # MinMajorVersion, MaxMajorVersion (2: plain USN_RECORD_V2 records)
            req = ctypes.create_string_buffer(_st.pack("<qIIQQQHH4x", at, 0xFFFFFFFF, 0, 0, 0, jid, 2, 2), 48)
            if not k.DeviceIoControl(h, FSCTL_READ_UNPRIVILEGED_USN_JOURNAL, req, 48, out, len(out), ctypes.byref(got),
                                     None):
                again = _usn_query_handle(h)
                if again is None or again[0] != jid or at < again[1]:
                    raise UsnGap("the change journal dropped records while reading")
                raise UsnGap("the change journal could not be read (error %d)" % ctypes.get_last_error())
            n = got.value
            if n < 8:
                break
            raw = out.raw[:n]
            nxt = _st.unpack_from("<q", raw, 0)[0]
            off = 8
            while off + 60 <= n:
                rlen, major = _st.unpack_from("<IH", raw, off)
                if rlen == 0:
                    break
                if major == 2:
                    folders.add(_st.unpack_from("<Q", raw, off + 16)[0])       # ParentFileReferenceNumber
                    if len(folders) > limit:
                        raise UsnGap("more than %s folders changed" % "{:,}".format(limit))
                off += rlen
            if nxt <= at:
                break
            at = nxt
        return folders, max(at, end)
    finally:
        k.CloseHandle(h)


def _final_path(h):
    """Real path of an open handle (GetFinalPathNameByHandleW), without the long-path prefix; None on failure."""
    ctypes, wintypes, k = _usn_api()
    buf = ctypes.create_unicode_buffer(1024)
    n = k.GetFinalPathNameByHandleW(h, buf, 1024, 0)
    if n > 1024:
        buf = ctypes.create_unicode_buffer(n + 1)
        n = k.GetFinalPathNameByHandleW(h, buf, n + 1, 0)
    return disp(buf.value) if n else None


def usn_folder_path(vol_handle, frn):
    """Path of the folder with file id frn (None when it is gone or can't be opened)."""
    ctypes, wintypes, k = _usn_api()
    desc = ctypes.create_string_buffer(_st.pack("<IIQ8x", 24, 0, frn), 24)      # FILE_ID_DESCRIPTOR, FileIdType
    h = k.OpenFileById(vol_handle, desc, 0x80, 7, None, 0x02000000)
    if h is None or h == wintypes.HANDLE(-1).value:
        return None
    try:
        return _final_path(h)
    finally:
        k.CloseHandle(h)


def usn_changed_paths(root, saved):
    """Folders under the scan root `root` that changed since `saved` = (jid, first, next) noted by a scan.
    Returns (sorted paths, new journal position). Raises UsnGap."""
    jid, _, start = saved
    frns, end = usn_changed_folders(root, jid, start)
    h = _usn_open(root)
    if h is None:
        raise UsnGap("the drive can't be opened")
    paths = set()
    try:
        # the journal names folders by their real path; the scan root may be reached another way (subst drive,
        # a junction, other letter case), so compare with the root's own real path and map back
        real = _final_path(h)
        if not real:
            raise UsnGap("the scanned folder's real path can't be read")
        base = os.path.normcase(real.rstrip("\\/"))
        mine = root.rstrip("\\/")
        for frn in frns:
            p = usn_folder_path(h, frn)
            if p is None:
                continue               # gone: its parent's own record covers the delete
            n = os.path.normcase(p.rstrip("\\/"))
            if n == base:
                paths.add(root)
            elif n.startswith(base + os.sep):
                paths.add(mine + os.sep + p.rstrip("\\/")[len(base) + 1:])
    finally:
        _usn_api()[2].CloseHandle(h)
    pos = usn_query(root)
    return sorted(paths, key=lambda p: (p.count(os.sep), p.lower())), (jid, pos[1] if pos else 0, end)


def catch_up_tree(top, sc, paths, min_mb=10):
    """List the folders in `paths` again (only their own files; sub-folders that are new are scanned whole, ones that
    are gone are dropped, the rest are kept as they were) and update every total above them. Works on any OS: the
    paths come from the change journal on Windows and from the tests elsewhere.
    Returns (folders listed again, sub-folders scanned whole, bytes difference, unreadable)."""
    fresh = set()                  # ids of nodes scanned whole in this catch-up: never listed twice
    winsxs = os.path.normcase(os.path.join(os.environ.get("SystemRoot", "C:\\Windows"), "WinSxS")) if IS_WIN else None
    listed = scanned = errors = 0
    delta_total = 0
    gone_prefixes = []
    added = {"big": [], "media": [], "docs": []}
    own_dirs = set()
    paths = sorted(set(paths), key=lambda p: (len(p.rstrip("\\/").split(os.sep)), p.lower()))
    for p in paths:
        node = find_node(top, p)
        if node is None:
            continue                   # inside a folder that is new or gone: handled by its parent
        n, attached = node, True
        while n.parent is not None:
            if id(n) in fresh or n.parent.children.get(n.name) is not n:
                attached = False
                break
            n = n.parent
        if not attached or n is not top or id(node) in fresh:
            continue
        here = node.path()
        acc = _Tally(sc.min_bytes)
        old_size, old_files, old_newest = node.size, node.files, node.newest
        probe = Node(node.name, None)
        hn = os.path.normcase(here.rstrip("\\/"))
        hl = winsxs is not None and (hn == winsxs or hn.startswith(winsxs + os.sep))
        subs = sc._scan_dir(acc, lp(here), probe, hl, winsxs)
        listed += 1
        errors += acc.errors
        if acc.errors and not acc.scanned_files and not subs:
            continue                   # can't be listed now (gone, no access): keep what the scan had
        own_dirs.add(hn)
        for k in ("big", "media", "docs"):
            added[k].extend(getattr(acc, k))
        new_children = {}
        for path_, child, hl2 in subs:
            old = node.children.get(child.name)
            if old is not None:
                new_children[child.name] = old
                continue
            s2 = Scanner(disp(path_), min_mb, quiet=True)
            s2.root_hardlinks = hl2
            got = s2.scan()
            scanned += 1
            errors += s2.errors
            got.name = child.name
            got.parent = node
            fresh.add(id(got))
            new_children[child.name] = got
            for k in ("big", "media", "docs"):
                added[k].extend(getattr(s2, k))
            sc.scanned_dirs += s2.scanned_dirs
        for name, old in node.children.items():
            if new_children.get(name) is not old:
                gone_prefixes.append(os.path.normcase(old.path()).rstrip("\\/") + os.sep)
                sc.scanned_dirs -= Browser._count_dirs(old)
        node.children = new_children
        node.own = acc.scanned_bytes
        node.size = node.own + sum(c.size for c in new_children.values())
        node.files = acc.scanned_files + sum(c.files for c in new_children.values())
        node.newest = max([probe.newest] + [c.newest for c in new_children.values()])
        d_size, d_files = node.size - old_size, node.files - old_files
        delta_total += d_size
        p_ = node.parent
        while p_ is not None:
            p_.size += d_size
            p_.files += d_files
            if node.newest >= old_newest:
                p_.newest = max(p_.newest, node.newest)
            else:
                p_.newest = max([k.newest for k in p_.children.values()] + [Browser._own_newest(p_)])
            p_ = p_.parent
        sc.scanned_bytes += d_size
        sc.scanned_files += d_files
    if own_dirs or gone_prefixes:
        def keep(b):
            q = os.path.normcase(b[2])
            if os.path.dirname(q).rstrip("\\/") in own_dirs:
                return False
            return not any(q.startswith(g) for g in gone_prefixes)
        for k in ("big", "media", "docs"):
            setattr(sc, k, [b for b in getattr(sc, k, []) if keep(b)] + added[k])
    return listed, scanned, delta_total, errors


def catch_up_saved(top, sc, cache_file, quiet=False):
    """1.16: bring a saved scan up to date from the drive's change journal. True when the tree is now current.
    quiet: say nothing when the scan has no journal position (older scans, USB sticks, network drives)."""
    saved = getattr(sc, "usn", None)
    dot = " %s " % T.g("dot")
    if not usn_supported() or not saved:
        if not quiet:
            why = ("this works on Windows NTFS drives only" if not usn_supported() else
                   "this scan has no change-journal position (made before 1.16, or the drive keeps no journal:"
                   " USB sticks, network drives)")
            print(T.hint("  %s can't catch up: %s. Type  rescan all  for a full scan." % (T.mark("warn"), why)))
        return False
    t0 = time.time()
    try:
        paths, pos = usn_changed_paths(sc.root, saved)
        listed, scanned, delta, errs = catch_up_tree(top, sc, paths, getattr(sc, "min_mb", 10)) if paths else (0, 0, 0, 0)
    except UsnGap as ex:
        print(T.hint("  %s can't catch up: %s. Type  rescan all  for a full scan." % (T.mark("warn"), ex)))
        return False
    except OSError as ex:
        print(T.hint("  %s can't catch up (%s). Type  rescan all  for a full scan." % (T.mark("warn"), ex)))
        return False
    sc.usn = pos
    first = not getattr(sc, "refreshes", None)
    sc.refreshes = list(getattr(sc, "refreshes", None) or []) + [(time.time(), "changes", errs)]
    if cache_file:
        # like refresh: the first update after a full scan keeps that full scan as the 'previous' one for diff
        save_cache(cache_file, top, sc, rotate=first)
    took = "%.1f s" % (time.time() - t0)
    if not paths:
        print("  %s %s up to date%snothing changed since the scan%s%s" % (
            T.c("brand.1", T.g("refresh")), T.mark("done"), dot, dot, took))
        return True
    change = ""
    if delta:
        change = dot + T.c("ok" if delta < 0 else "error", hsd(delta))
    extra = (dot + "%s new folder%s scanned" % ("{:,}".format(scanned), "" if scanned == 1 else "s")) if scanned else ""
    warn = (dot + T.c("warn", "%s unreadable" % "{:,}".format(errs))) if errs else ""
    print("  %s %s caught up%s%s folder%s changed%s%s%s%s%s" % (
        T.c("brand.1", T.g("refresh")), T.mark("warn" if errs else "done"), dot, "{:,}".format(len(paths)),
        "" if len(paths) == 1 else "s", extra, change, warn, dot, took))
    print("%s  (from the Windows change journal; ext and age stay as of the full scan of %s)%s"
          % (C["d"], fd(getattr(sc, "scanned_at", 0)), C["x"]))
    return True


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


def is_read_only(st):
    """True if a file's lstat result says it is read-only (Windows attribute, or no write bit elsewhere)."""
    attrs = getattr(st, "st_file_attributes", None)
    if attrs is not None:
        return bool(attrs & ATTR_READONLY)
    return not st.st_mode & stat.S_IWUSR


def _retry_writable(func, path, *_):
    """rmtree error handler: clear the read-only flag and try once more."""
    os.chmod(path, stat.S_IWRITE)
    func(path)


def remove_path(p):
    """Permanently delete a file or folder (read-only items too). Returns None or an error text."""
    target = lp(p)
    is_dir = os.path.isdir(target) and not os.path.islink(target)
    if is_link(p):                     # 1.13: a symbolic link or junction (e.g. from bridge): remove only the link
        try:
            if os.path.isdir(target) and not os.path.islink(target):
                os.rmdir(target)       # a junction
            else:
                try:
                    os.unlink(target)
                except (IsADirectoryError, PermissionError):
                    os.rmdir(target)   # a symbolic link to a folder on Windows
            return None
        except OSError as ex:
            return str(ex)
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


def recycle_bin_size(path):
    """(bytes, items) in the Recycle Bin of the drive holding path (Windows), or None."""
    if not IS_WIN:
        return None
    try:
        import ctypes

        class SHQUERYRBINFO(ctypes.Structure):
            if ctypes.sizeof(ctypes.c_void_p) == 4:
                _pack_ = 1
            _fields_ = [("cbSize", ctypes.c_uint32), ("i64Size", ctypes.c_int64), ("i64NumItems", ctypes.c_int64)]
        q = SHQUERYRBINFO()
        q.cbSize = ctypes.sizeof(SHQUERYRBINFO)
        root = os.path.splitdrive(disp(path))[0] + "\\"
        if ctypes.windll.shell32.SHQueryRecycleBinW(ctypes.c_wchar_p(root), ctypes.byref(q)) != 0:
            return None
        return q.i64Size, q.i64NumItems
    except Exception:
        return None


# ---------- 1.14: Recycle Bin viewer (read the bin's own records; restore, delete, flush) ----------
class BinItem(object):
    """One item in the Recycle Bin: the $I record (original path, size, deletion time) and its $R data."""
    __slots__ = ("drive", "info", "data", "orig", "size", "deleted", "is_dir")

    def __init__(self, drive, info, data, orig, size, deleted, is_dir):
        self.drive, self.info, self.data, self.orig = drive, info, data, orig
        self.size, self.deleted, self.is_dir = size, deleted, is_dir

    def key(self):
        return (os.path.normcase(self.orig), round(self.deleted or 0, 3))


def parse_bin_info(raw):
    """$I record -> (original path, size, deletion time as epoch seconds) or None. Version 1 (Windows Vista/7/8):
    fixed 260-character path; version 2 (Windows 10/11): length-prefixed path."""
    if len(raw) < 24:
        return None
    ver, size, ft = _st.unpack_from("<qqq", raw, 0)
    if ver == 1:
        path = raw[24:24 + 520].decode("utf-16-le", "replace").split("\0")[0]
    elif ver == 2 and len(raw) >= 28:
        n = _st.unpack_from("<i", raw, 24)[0]
        path = raw[28:28 + 2 * max(0, n)].decode("utf-16-le", "replace").split("\0")[0]
    else:
        return None
    deleted = ft / 1e7 - 11644473600 if ft > 0 else None
    return (path, max(0, size), deleted) if path else None


def make_bin_info(path, size, deleted):
    """A version-2 $I record (used by the tests, and to understand the format)."""
    ft = int((deleted + 11644473600) * 1e7)
    text = (path + "\0").encode("utf-16-le")
    return _st.pack("<qqqi", 2, size, ft, len(path) + 1) + text


def current_sid():
    """This Windows user's SID string (S-1-5-21-...), or None."""
    if not IS_WIN:
        return None
    try:
        import ctypes
        from ctypes import wintypes
        adv, k = ctypes.windll.advapi32, ctypes.windll.kernel32
        k.GetCurrentProcess.restype = wintypes.HANDLE
        adv.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
        adv.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                            ctypes.POINTER(wintypes.DWORD)]
        adv.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.LPWSTR)]
        tok = wintypes.HANDLE()
        if not adv.OpenProcessToken(k.GetCurrentProcess(), 0x0008, ctypes.byref(tok)):     # TOKEN_QUERY
            return None
        try:
            n = wintypes.DWORD()
            adv.GetTokenInformation(tok, 1, None, 0, ctypes.byref(n))                         # TokenUser
            buf = ctypes.create_string_buffer(n.value)
            if not adv.GetTokenInformation(tok, 1, buf, n, ctypes.byref(n)):
                return None
            psid = ctypes.cast(buf, ctypes.POINTER(ctypes.c_void_p))[0]
            s = wintypes.LPWSTR()
            if not adv.ConvertSidToStringSidW(psid, ctypes.byref(s)):
                return None
            val = s.value
            k.LocalFree(s)
            return val
        finally:
            k.CloseHandle(tok)
    except Exception:
        return None


def bin_folders():
    """[(drive root, this user's Recycle Bin folder)] on every drive that has one (local disks; USB sticks and
    network drives have no Recycle Bin)."""
    if not IS_WIN:
        return []
    sid = current_sid()
    out = []
    for root, kind, label, du in list_drives():
        if du is None or kind not in ("local disk", "USB/removable"):
            continue
        base = os.path.join(root, "$Recycle.Bin")
        if sid:
            cands = [os.path.join(base, sid)]
        else:                                   # SID unknown: the bin folders this account can open
            try:
                cands = [e.path for e in os.scandir(base) if e.name.upper().startswith("S-1-5-21")]
            except OSError:
                cands = []
        for c in cands:
            if os.path.isdir(c):
                out.append((root, c))
    return out


def read_bin(folders=None):
    """(items newest-deleted first, problems) for the Recycle Bin folders given (default: this user's, every drive).
    Records whose data is gone and data without a record are skipped and counted."""
    items, odd = [], 0
    for root, folder in (bin_folders() if folders is None else folders):
        try:
            entries = list(os.scandir(lp(folder)))
        except OSError:
            continue
        for e in entries:
            if not e.name.upper().startswith("$I"):
                continue
            data = os.path.join(folder, "$R" + e.name[2:])
            try:
                with open(e.path, "rb") as f:
                    rec = parse_bin_info(f.read(4096))
            except OSError:
                rec = None
            if rec is None or not os.path.lexists(lp(data)):
                odd += 1
                continue
            orig, size, deleted = rec
            items.append(BinItem(root, os.path.join(folder, e.name), data, orig, size, deleted,
                                 os.path.isdir(lp(data)) and not is_link(data)))
    items.sort(key=lambda it: it.deleted or 0, reverse=True)
    return items, odd


def empty_bin_drive(root):
    """Empty this user's Recycle Bin on one drive with Windows' own call (no dialogs). None or error text."""
    if not IS_WIN:
        return "not Windows"
    try:
        import ctypes
        r = ctypes.windll.shell32.SHEmptyRecycleBinW(None, ctypes.c_wchar_p(root), 0x7)   # no confirm/progress/sound
        h = r & 0xFFFFFFFF
        return None if h in (0, 0x8000FFFF) else "Windows answered %#x" % h      # 0x8000FFFF: it was empty
    except Exception as ex:
        return str(ex)


# ---------- 1.13 gather: collect, bridge, mkdir, rename ----------
WIN_RESERVED = set(["con", "prn", "aux", "nul"] + ["com%d" % i for i in range(1, 10)] + ["lpt%d" % i for i in range(1, 10)])
BAD_NAME_CHARS = '<>:"/\\|?*'
FAT_MAX = 4 * 1024 ** 3 - 1              # biggest file FAT32 can hold
COPY_BLOCK = 1 << 20
LINK_KINDS = ("symlink", "hardlink", "junction", "shortcut")
LINK_WORDS = {"symlink": "symbolic link", "hardlink": "hard link", "junction": "junction", "shortcut": "shortcut"}


def name_problem(name):
    """Why `name` can't be a file or folder name on Windows, or None. (Windows rules on every system: dsize is
    for Windows, and a name that works here but not there would surprise later.)"""
    if not name or not name.strip():
        return "the name is empty"
    if name in (".", ".."):
        return "'%s' is not a name" % name
    bad = sorted(set(ch for ch in name if ch in BAD_NAME_CHARS or ord(ch) < 32))
    if bad:
        return "it contains %s, which Windows does not allow in names" % " ".join(
            repr(ch) if ord(ch) < 32 else ch for ch in bad)
    if name.endswith((" ", ".")):
        return "Windows does not allow a name that ends in a space or a dot"
    if name.split(".")[0].strip().lower() in WIN_RESERVED:
        return "%s is a reserved device name in Windows" % name.split(".")[0].upper()
    if len(name) > 255:
        return "the name is longer than 255 characters"
    return None


# ---------- 1.14.1: sub-folder layout for collect / keep ----------
LAYOUT_RULES = collections.OrderedDict([          # by <word>: template
    ("source", "{source}"), ("type", "{type}"), ("date", "{yyyy}-{mm}"), ("month", "{yyyy}-{mm}"),
    ("year", "{yyyy}"), ("day", "{yyyy}-{mm}-{dd}"), ("drive", "{drive}"), ("label", "{label}"), ("ext", "{ext}"),
    ("tree", "{path}"), ("flat", ""),
])
LAYOUT_DEFAULT = ""                                 # 1.14.7: flat by default (Chokepoint Labs); layout source = sub-folders
LAYOUT_FIELDS = ("source", "type", "yyyy", "mm", "dd", "drive", "label", "ext", "path")
ARCHIVE_EXT = set(".zip .rar .7z .tar .gz .tgz .bz2 .xz .iso .img .cab".split())
PROGRAM_EXT = set(".exe .msi .msix .appx .bat .cmd .ps1 .apk .dmg .jar".split())
TYPE_FOLDERS = {"image": "Images", "video": "Videos", "audio": "Audio"}


def layout_template(word):
    """'type' / 'by type' / '{type}/{yyyy}' / 'flat' -> template text, or None when it isn't one."""
    w = (word or "").strip().strip('"')
    if w.lower() in LAYOUT_RULES:
        return LAYOUT_RULES[w.lower()]
    if "{" in w:
        bad = [f for f in re.findall(r"\{([^}]*)\}", w) if f not in LAYOUT_FIELDS]
        return None if bad else w.replace("\\", "/").strip("/")
    return None


def layout_name(tpl):
    """How a template is said in messages: 'flat', 'by type', or the template itself."""
    for k, v in LAYOUT_RULES.items():
        if v == tpl and k not in ("month",):
            return "flat (all side by side)" if k == "flat" else "keep original paths (tree)" if k == "tree" \
                else "by %s  (%s)" % (k, v)
    return tpl


def type_folder(t, path):
    if t == "folder":
        return "Folders"
    kind = media_kind(path)
    if kind:
        return TYPE_FOLDERS[kind]
    if doc_kind(path):
        return "Documents"
    ext = os.path.splitext(path)[1].lower()
    if ext in ARCHIVE_EXT:
        return "Archives"
    if ext in PROGRAM_EXT:
        return "Programs"
    return "Other"


def _safe_part(text):
    """One folder name made safe for Windows (bad characters become _, never empty or reserved)."""
    t = "".join("_" if ch in BAD_NAME_CHARS or ord(ch) < 32 else ch for ch in text).strip().rstrip(".")
    if not t:
        return "_"
    if t.split(".")[0].lower() in WIN_RESERVED:
        t = "_" + t
    return t[:120]


def layout_subfolder(tpl, t, path, mtime=None, label=None):
    """The sub-folder (relative) an item goes into under the destination, for a layout template."""
    if not tpl:
        return ""
    parent = os.path.dirname(path.rstrip("\\/"))
    drive = os.path.splitdrive(path)[0].rstrip(":") or "root"
    try:
        tm = time.localtime(mtime if mtime else os.stat(lp(path)).st_mtime)
    except (OSError, OverflowError, ValueError):
        tm = None
    vals = {
        "source": os.path.basename(parent.rstrip("\\/")) or drive,
        "type": type_folder(t, path),
        "yyyy": time.strftime("%Y", tm) if tm else "no date", "mm": time.strftime("%m", tm) if tm else "00",
        "dd": time.strftime("%d", tm) if tm else "00",
        "drive": drive, "label": label or "no label",
        "ext": (os.path.splitext(path)[1].lower().lstrip(".") or "no extension") if t == "file" else "folders",
        "path": os.path.splitdrive(parent)[1].strip("\\/"),
    }
    parts = []
    for seg in tpl.split("/"):
        if seg == "{path}":
            parts += [_safe_part(x) for x in re.split(r"[\\/]", vals["path"]) if x]
            continue
        text = re.sub(r"\{(\w+)\}", lambda m: vals.get(m.group(1), m.group(0)), seg)
        if text.strip():
            parts.append(_safe_part(text))
    return os.path.join(*parts) if parts else ""


def is_link(p):
    """True for a symbolic link or a junction (the link itself, never what it points at)."""
    try:
        st = os.lstat(lp(p))
    except OSError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    return bool(getattr(st, "st_file_attributes", 0) & REPARSE) and \
        getattr(st, "st_reparse_tag", 0) in (TAG_MOUNT_POINT, TAG_SYMLINK)


def link_target(p):
    """Where a symbolic link or junction points, or None."""
    try:
        t = os.readlink(lp(p))
    except (OSError, ValueError, AttributeError, NotImplementedError):
        return None
    if t.startswith("\\??\\"):
        t = t[4:]
    return disp(t)


def same_path(a, b):
    return os.path.normcase(os.path.normpath(disp(a))).rstrip("\\/") == \
        os.path.normcase(os.path.normpath(disp(b))).rstrip("\\/")


def inside(p, folder):
    """Is p the folder itself or somewhere below it?"""
    a = os.path.normcase(os.path.normpath(disp(p))).rstrip("\\/")
    f = os.path.normcase(os.path.normpath(disp(folder))).rstrip("\\/")
    return a == f or a.startswith(f + os.sep)


def unique_path(folder, name):
    """folder\\name, or 'name (2).ext', 'name (3).ext'... when something already has that name. Never an existing path."""
    p = os.path.join(folder, name)
    if not os.path.lexists(lp(p)):
        return p
    stem, ext = os.path.splitext(name)
    if ext.lower() == ".lnk":                      # photo.jpg.lnk -> photo (2).jpg.lnk
        stem, ext2 = os.path.splitext(stem)
        ext = ext2 + ext
    n = 2
    while True:
        p = os.path.join(folder, "%s (%d)%s" % (stem, n, ext))
        if not os.path.lexists(lp(p)):
            return p
        n += 1


def existing_parent(p):
    p = os.path.abspath(p)
    while not os.path.exists(lp(p)):
        up = os.path.dirname(p)
        if up == p:
            break
        p = up
    return p


def free_space(path):
    try:
        return shutil.disk_usage(lp(existing_parent(path))).free
    except OSError:
        return None


def fs_name(path):
    """File system of the drive that holds path ('NTFS', 'FAT32', 'exFAT', ...), or None when it can't be told."""
    if not IS_WIN:
        return None
    try:
        import ctypes
        root, _ = _win_volume(existing_parent(path))
        fs = ctypes.create_unicode_buffer(261)
        if ctypes.windll.kernel32.GetVolumeInformationW(root, None, 0, None, None, None, fs, 261):
            return fs.value
    except Exception:
        pass
    return None


def same_volume(a, b):
    """True when both paths are on the same drive (hard links only work there)."""
    try:
        return os.stat(lp(existing_parent(a))).st_dev == os.stat(lp(existing_parent(b))).st_dev
    except OSError:
        return False


def on_network(path):
    p = disp(os.path.abspath(disp(path)))
    return p.startswith("\\\\") or no_recycle_bin(p) == "network drive"


def new_stamp(*kinds):
    """A date_time batch name no earlier batch of these kinds uses (two batches in one second get _2, _3...)."""
    base = time.strftime("%Y%m%d_%H%M%S")
    stamp, n = base, 2
    while any(os.path.exists(os.path.join(data_dir(), "%s_%s.csv" % (k, stamp))) for k in kinds):
        stamp, n = "%s_%d" % (base, n), n + 1
    return stamp


def last_batches():
    """1.15.2: [(stamp, kind, [(path where it went, type)])] oldest first, from the collect_/moves_ records in the
    data folder. A collect record (copy, move, paste, keep) wins over the moves_ record of the same batch."""
    got = {}
    for fn in glob.glob(os.path.join(data_dir(), "moves_*.csv")) + glob.glob(os.path.join(data_dir(), "collect_*.csv")):
        kind, stamp = os.path.basename(fn)[:-4].split("_", 1)
        if kind == "moves" and stamp in got:
            continue
        try:
            with open(fn, newline="", encoding="utf-8-sig") as f:
                rows = list(csv.DictReader(f))
            mt = os.path.getmtime(fn)
        except (OSError, csv.Error, UnicodeError):
            continue
        if kind == "collect":
            places = [(r.get("destination", ""), "") for r in rows
                      if r.get("result") in ("copied", "moved", "renamed", "already there", "kept")]
            what = "move" if any(r.get("result") == "moved" for r in rows) else \
                "keep" if any(r.get("result") == "kept" for r in rows) else "copy"
        else:
            places = [(r.get("moved_to", ""), r.get("type", "")) for r in rows]
            what = "move"
        places = [x for x in places if x[0]]
        if places:
            got[stamp] = (mt, stamp, what, places)
    return [(stamp, what, places) for mt, stamp, what, places in sorted(got.values())]


def prune_holding(paths):
    """1.15.2: after items left a holding folder (<drive>\\_dsize_moved\\<batch>\\...), remove the folders that
    are now empty, up to and including the batch folder. Only empty folders; never _dsize_moved itself."""
    for p in paths:
        parts = re.split(r"[\\/]+", p)
        low = [x.lower() for x in parts]
        if "_dsize_moved" not in low:
            continue
        stop = low.index("_dsize_moved")
        d = os.path.dirname(p.rstrip("\\/"))
        while len(re.split(r"[\\/]+", d.rstrip("\\/"))) > stop + 1:
            try:
                os.rmdir(lp(d))
            except OSError:
                break
            d = os.path.dirname(d.rstrip("\\/"))


PERMA_WORDS = ("perma", "--perma", "permanent", "--permanent", "-p")


def perma_switch(arg):
    """1.15.4 (Chokepoint Labs): 'perma' (or the old --permanent) anywhere in a delete line -> (True, the rest)."""
    words = arg.split()
    perm = any(w.lower() in PERMA_WORDS for w in words)
    return perm, " ".join(w for w in words if w.lower() not in PERMA_WORDS)


class CopyFailed(OSError):
    pass


def _drop_copy(dst):
    try:
        os.chmod(lp(dst), stat.S_IWRITE)
    except OSError:
        pass
    try:
        os.remove(lp(dst))
    except OSError:
        pass


def copy_verified(src, dst, fast=False, expect=None, on_bytes=None):
    """Copy one file to dst (which must not exist yet: nothing is ever overwritten). The source is hashed while it
    is read; afterwards the copy is read back and its SHA-256 compared (fast: sizes only). Dates and the read-only
    flag are kept. Returns the source's SHA-256 (None with fast). On any problem - also Ctrl+C - the copy is
    removed and the error raised."""
    h = None if fast else hashlib.sha256()
    created = False
    try:
        with open(lp(src), "rb") as fi:
            with open(lp(dst), "xb") as fo:
                created = True
                while True:
                    b = fi.read(COPY_BLOCK)
                    if not b:
                        break
                    fo.write(b)
                    if h is not None:
                        h.update(b)
                    if on_bytes:
                        on_bytes(len(b))
        shutil.copystat(lp(src), lp(dst))
        a, c = os.stat(lp(src)).st_size, os.stat(lp(dst)).st_size
        if a != c:
            raise CopyFailed("the copy is %s but the original is %s" % (hs(c), hs(a)))
        if fast:
            return None
        digest = h.hexdigest()
        if expect and digest != expect:
            raise CopyFailed("the original changed since it was added to mem (its SHA-256 is not the fingerprint any"
                             " more) - mem add it again")
        if full_hash(dst) != digest:
            raise CopyFailed("the copy does not match the original (SHA-256 differs) - the disk or USB stick may be"
                             " failing")
        return digest
    except BaseException:
        if created:
            _drop_copy(dst)
        raise


def tree_files(folder):
    """[(path, size)] of the files under folder, links and junctions left out (as the scanner does)."""
    out, stack = [], [folder]
    while stack:
        d = stack.pop()
        try:
            it = os.scandir(lp(d))
        except OSError:
            continue
        with it:
            for e in it:
                p = os.path.join(d, e.name)
                if is_link(p):
                    continue
                try:
                    if e.is_dir(follow_symlinks=False):
                        stack.append(p)
                    elif e.is_file(follow_symlinks=False):
                        out.append((p, e.stat(follow_symlinks=False).st_size))
                except OSError:
                    pass
    return out


def copy_folder_verified(src, dst, fast=False, on_bytes=None, on_file=None):
    """Copy a folder to dst (must not exist) file by file with copy_verified. Links inside are not followed or
    copied. Returns ([(copied file, size)], [(source file, error)], links left out). Ctrl+C: what is done stays,
    the half-written file is removed, KeyboardInterrupt goes on up."""
    done, failed, links = [], [], 0
    os.makedirs(lp(dst))
    for d, dirs, files in os.walk(lp(src)):
        rel = os.path.relpath(d, lp(src))
        tgt = os.path.normpath(os.path.join(lp(dst), rel))
        keep = []
        for n in dirs:
            if is_link(os.path.join(d, n)):
                links += 1
            else:
                keep.append(n)
                os.makedirs(os.path.join(tgt, n), exist_ok=True)
        dirs[:] = keep
        for n in files:
            s, t = os.path.join(d, n), os.path.join(tgt, n)
            if is_link(s):
                links += 1
                continue
            if on_file:
                on_file(disp(s))
            try:
                copy_verified(s, t, fast, on_bytes=on_bytes)
                done.append((disp(t), os.stat(t).st_size))
            except OSError as ex:
                failed.append((disp(s), str(ex)))
        try:
            shutil.copystat(d, tgt)
        except OSError:
            pass
    return done, failed, links


def make_link(kind, target, link, is_dir):
    """Create one link. Raises OSError (also NotImplementedError for a kind this system lacks)."""
    if kind == "symlink":
        # the link stores a plain path (no \\?\ prefix), so Explorer and every app can follow it
        os.symlink(os.path.abspath(disp(target)), lp(link), target_is_directory=is_dir)
    elif kind == "hardlink":
        os.link(lp(target), lp(link))
    elif kind == "junction":
        if not IS_WIN:
            raise NotImplementedError("junctions exist only on Windows")
        import _winapi
        _winapi.CreateJunction(os.path.abspath(disp(target)), os.path.abspath(disp(link)))
    else:
        raise NotImplementedError(kind)


def can_symlink(folder):
    """Try one symbolic link in folder (removed at once). True when Windows allows it (Administrator or
    Developer Mode; anywhere on Linux/macOS)."""
    probe = os.path.join(folder, ".dsize_linktest_%d" % os.getpid())
    try:
        os.symlink(os.path.abspath(sys.executable), lp(probe))
    except (OSError, NotImplementedError, AttributeError):
        return False
    try:
        os.remove(lp(probe))
    except OSError:
        pass
    return True


def make_shortcuts(pairs):
    """Windows .lnk shortcuts through one PowerShell WScript.Shell call. pairs: [(target, link .lnk path)].
    The paths go in a temporary JSON file, never on the command line. Returns {link: None or error text}."""
    if not IS_WIN:
        return dict((l, "shortcuts (.lnk) exist only on Windows") for _, l in pairs)
    import subprocess
    import tempfile
    fd_, tmp = tempfile.mkstemp(prefix="dsize_lnk_", suffix=".json", dir=data_dir())
    with os.fdopen(fd_, "w", encoding="utf-8") as f:
        json.dump([{"target": t, "link": l, "dir": os.path.dirname(t.rstrip("\\/"))} for t, l in pairs], f)
    ps = ("$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.Encoding]::UTF8; "
          "$j = Get-Content -Raw -Encoding UTF8 -LiteralPath '%s' | ConvertFrom-Json; "
          "$s = New-Object -ComObject WScript.Shell; "
          "foreach ($e in @($j)) { try { $l = $s.CreateShortcut($e.link); $l.TargetPath = $e.target; "
          "$l.WorkingDirectory = $e.dir; $l.Save(); 'OK' } catch { 'ERR ' + $_.Exception.Message } }"
          % tmp.replace("'", "''"))
    res = {}
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                              "-Command", ps], capture_output=True, timeout=120 + 2 * len(pairs),
                             creationflags=0x08000000).stdout.decode("utf-8", "replace").splitlines()
    except (OSError, subprocess.SubprocessError) as ex:
        out = ["ERR %s" % ex] * len(pairs)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    out = [l.strip().lstrip("﻿") for l in out if l.strip()]
    for i, (t, l) in enumerate(pairs):
        line = out[i] if i < len(out) else "ERR no answer from PowerShell"
        if line == "OK" and os.path.exists(lp(l)):
            res[l] = None
        else:
            res[l] = line[4:] if line.startswith("ERR ") else "the shortcut was not created"
    return res


class Carry(Live):
    """1.13 collect: Dee carries items from a pile across to the destination bin; eyes fill with progress.
    anim off: one plain line (collecting 3/8, 1.4 GB of 4.2 GB, name)."""
    def __init__(self, verb, n, total_bytes):
        self.verb, self.total, self.n, self.bytes, self.total_bytes, self.name = verb, n, 0, 0, total_bytes, ""
        Live.__init__(self, self._render)

    def add_bytes(self, k):
        self.bytes += k
        self.poke()

    def item(self, i, name):
        self.n, self.name = i, name
        self.poke(True)

    def _render(self, tick):
        dot = " %s " % T.g("dot")
        frac = (self.bytes / float(self.total_bytes)) if self.total_bytes else (self.n / float(self.total or 1))
        frac = max(0.0, min(1.0, frac))
        count = "%s/%s" % ("{:,}".format(self.n), "{:,}".format(self.total))
        amount = "%s of %s" % (hs(self.bytes), hs(self.total_bytes))
        tm = T.c("meta", clock(self.t0, frac))
        if not T.animate:
            return ["  " + dot.join(x for x in ("%s %s (%.0f%%)" % (self.verb, count, frac * 100), amount,
                                                T.c("meta", self.name), tm) if x)]
        box, line, head = T.g("box"), T.g("line"), T.g("head")
        k = max(0, min(5, self.total - self.n))
        pile = T.c("dust", box * k) + " " * (5 - k)
        w = 8
        track = T.c("meta", line * 7 + head)
        filled = int(round(frac * w))
        binbar = "[" + T.c("dee", box * filled) + T.c("dust", T.g("bin") * (w - filled)) + "]"
        face = T.face("working", frac, tick) + T.c("eyes", box)
        return ["  %s %s %s %s  %s  %s" % (pile, face, track, binbar, count, amount),
                "  " + dot.join(x for x in (T.c("meta", self.name), tm) if x)]


class Planks(Live):
    """1.13 bridge: Dee lays one plank per link from the source side towards the destination."""
    def __init__(self, n, src, dest):
        self.total, self.n, self.src, self.dest = n, 0, src, dest
        Live.__init__(self, self._render)

    def step(self, i):
        self.n = i
        self.poke(True)

    def _render(self, tick):
        frac = self.n / float(self.total or 1)
        count = "%s/%s" % ("{:,}".format(self.n), "{:,}".format(self.total))
        tm = T.c("meta", clock(self.t0, frac))
        if not T.animate:
            return ["  bridging %s (%.0f%%) %s %s %s %s" % (count, frac * 100, T.g("dot"), self.dest, T.g("dot"), tm)]
        w = 14
        laid = int(round(frac * w))
        planks = T.c("dee", (T.g("plank") * w)[:laid])
        gap = " " * (w - laid)
        src = fit(self.src, 14)
        return ["  %s  %s%s%s %s   %s  %s" % (T.c("meta", src), planks, T.face("working", frac, tick), gap,
                                           fit(self.dest, 30), count, tm)]


# ---------- 1.15: HTML reports, treemap, snapshots and compare ----------
REPORT_GROUPS = collections.OrderedDict([      # file group: (label, colour) - treemap and the types table
    ("image", ("Images", "#2DD4BF")), ("video", ("Video", "#3B82F6")), ("audio", ("Audio", "#A78BFA")),
    ("document", ("Documents", "#FBBF24")), ("archive", ("Archives", "#F472B6")),
    ("program", ("Programs", "#FB923C")), ("other", ("Other", "#8B95A5")),
])
TREEMAP_CAP = 5000            # rectangles in the page at most (spec 9)
TREEMAP_LEVELS = 4            # folder levels below the report folder
TREEMAP_SHARE = 0.001         # items under 0.1% of the total are folded into "other files"


def file_group(path):
    """image / video / audio / document / archive / program / other, from the extension."""
    kind = media_kind(path)
    if kind:
        return kind
    if doc_kind(path):
        return "document"
    ext = os.path.splitext(path)[1].lower()
    if ext in ARCHIVE_EXT:
        return "archive"
    if ext in PROGRAM_EXT or ext in (".dll", ".sys", ".msu", ".cab"):
        return "program"
    return "other"


def _esc(text):
    import html as _html
    return _html.escape("" if text is None else str(text), quote=True)


def _json_script(obj):
    """JSON that is safe inside <script type=application/json>: no < > & can end the tag or start markup."""
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False).replace("<", "\\u003c") \
        .replace(">", "\\u003e").replace("&", "\\u0026").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def tree_data(node, big, cap=TREEMAP_CAP, levels=TREEMAP_LEVELS, share=TREEMAP_SHARE):
    """The folder tree under node as nested dicts for the treemap: n name, s size, f files, t newest, g main file
    group (from the big-file index), c children; big files are leaves (k 'file'). Small items fold into one
    '(other files)' leaf per folder. At most `cap` entries."""
    total = max(node.size, 1)
    floor = total * share
    base = os.path.normcase(node.path().rstrip("\\/"))
    groups = {}                     # normcase folder -> {group: bytes}
    files_in = {}                   # normcase folder -> [(size, mtime, path)] (big files directly in it)
    for sz, mt, p in big:
        np = os.path.normcase(p)
        if not (np.startswith(base + os.sep) or (base.endswith(os.sep) and np.startswith(base))):
            continue
        g = file_group(p)
        d = os.path.dirname(np)
        files_in.setdefault(d, []).append((sz, mt, p))
        while True:
            groups.setdefault(d, {})
            groups[d][g] = groups[d].get(g, 0) + sz
            if d == base or len(d) <= len(base):
                break
            up = os.path.dirname(d)
            if up == d:
                break
            d = up
    count = [0]

    def main_group(np):
        gs = groups.get(np)
        if not gs:
            return "other"
        return max(gs.items(), key=lambda kv: kv[1])[0]

    def build(n, depth):
        count[0] += 1
        np = os.path.normcase(n.path().rstrip("\\/"))
        out = {"n": n.name if n is not node else n.path(), "s": n.size, "f": n.files, "t": int(n.newest or 0),
               "g": main_group(np)}
        if depth >= levels or count[0] >= cap:
            return out
        kids = []
        shown = 0
        for k in sorted(n.children.values(), key=lambda x: x.size, reverse=True):
            if k.size < floor or count[0] >= cap:
                break
            kids.append(build(k, depth + 1))
            shown += k.size
        for sz, mt, p in sorted(files_in.get(np, ()), reverse=True):
            if sz < floor or count[0] >= cap:
                break
            count[0] += 1
            kids.append({"n": os.path.basename(p), "s": sz, "f": 1, "t": int(mt or 0), "g": file_group(p), "k": "file"})
            shown += sz
        rest = n.size - shown
        if kids and rest > 0:
            count[0] += 1
            kids.append({"n": "(other files)", "s": rest, "f": 0, "t": int(n.newest or 0), "g": "other", "k": "rest"})
        if kids:
            out["c"] = kids
        return out
    return build(node, 0)


REPORT_CSS = """
:root{--bg:#0B0F14;--panel:#121821;--line:#243041;--text:#E6EDF5;--meta:#8B95A5;--value:#22D3EE;--ok:#4ADE80;
--warn:#FBBF24;--error:#F87171;--b1:#2DD4BF;--b2:#26C6CF;--b3:#22B5DD;--b4:#2A9DE8;--b5:#3483EE;--b6:#3B6EF0;
--row:#C084FC;--count:#FDE047;--date:#FDA4AF}
@media (prefers-color-scheme: light){:root{--bg:#F7F9FC;--panel:#FFFFFF;--line:#D8DEE8;--text:#111827;
--meta:#556070;--value:#0E7490;--ok:#15803D;--warn:#B45309;--error:#B91C1C;--row:#7E22CE;--count:#A16207;
--date:#BE185D}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:15px/1.45 "Segoe UI",system-ui,sans-serif}
header{background:linear-gradient(90deg,var(--b1),var(--b2),var(--b3),var(--b4),var(--b5),var(--b6));color:#04121A;
padding:18px 28px;display:flex;align-items:center;justify-content:space-between;gap:16px}
header .logo{font:800 30px/1 "Cascadia Mono",Consolas,monospace;letter-spacing:4px}
header .tag{font-size:13px;opacity:.85}
header .dee{font:700 22px "Cascadia Mono",Consolas,monospace}
main{max-width:1180px;margin:0 auto;padding:20px 24px 40px}
h1{font-size:22px;margin:6px 0 2px}h2{font-size:17px;margin:28px 0 10px;border-bottom:1px solid var(--line);padding-bottom:6px}
.sub{color:var(--meta);margin-bottom:14px;word-break:break-all}
.cards{display:flex;flex-wrap:wrap;gap:10px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:10px 14px;min-width:150px}
.card .k{color:var(--meta);font-size:12px;text-transform:uppercase;letter-spacing:.5px}.card .v{font-size:19px;font-weight:600}
table{border-collapse:collapse;width:100%;background:var(--panel);border:1px solid var(--line);border-radius:8px}
th,td{text-align:left;padding:5px 10px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--meta);font-weight:600;font-size:12px;text-transform:uppercase;letter-spacing:.4px}
td.n{text-align:right;color:var(--row);font-variant-numeric:tabular-nums;width:3em}
td.sz{color:var(--value);white-space:nowrap;font-variant-numeric:tabular-nums}td.ct{color:var(--count);white-space:nowrap}
td.dt{color:var(--date);white-space:nowrap}td.p{word-break:break-all}
.ok{color:var(--ok)}.warn{color:var(--warn)}.err{color:var(--error)}.meta{color:var(--meta)}
.barc{background:var(--line);height:8px;border-radius:4px;min-width:90px}.barc i{display:block;height:8px;border-radius:4px;
background:linear-gradient(90deg,var(--b1),var(--b6))}
#tm{position:relative;height:520px;background:var(--panel);border:1px solid var(--line);border-radius:8px;overflow:hidden}
#tm .r{position:absolute;overflow:hidden;border:1px solid rgba(0,0,0,.45);border-radius:2px;cursor:default;
color:#04121A;font-size:12px;padding:1px 4px;line-height:1.25}
#tm .r.dir{cursor:zoom-in}#tm .r b{font-weight:600}#tm .r .s{opacity:.8}
#tm .r.in{border-color:rgba(0,0,0,.25);font-size:11px}
.tmbar{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:8px 0}
.tmbar button{background:var(--panel);color:var(--text);border:1px solid var(--line);border-radius:6px;padding:3px 10px;
cursor:pointer}.tmbar button[aria-pressed=true]{border-color:var(--b3);color:var(--b1)}
#crumbs a{color:var(--b1);cursor:pointer;text-decoration:underline}
.legend{display:flex;flex-wrap:wrap;gap:12px;font-size:13px;color:var(--meta)}.legend i{display:inline-block;width:12px;
height:12px;border-radius:3px;margin-right:5px;vertical-align:-1px}
footer{color:var(--meta);font-size:13px;text-align:center;padding:18px}
.kv td:first-child{color:var(--meta);width:180px}
"""

REPORT_TREEMAP_JS = r"""
(function(){
var data=JSON.parse(document.getElementById('tm-data').textContent);
var groups=JSON.parse(document.getElementById('tm-groups').textContent);
var box=document.getElementById('tm'),crumbs=document.getElementById('crumbs'),mode='type',stack=[data];
function hs(n){var u=['B','KB','MB','GB','TB'],i=0;while(Math.abs(n)>=1024&&i<4){n/=1024;i++}return (i?n.toFixed(1):n)+' '+u[i]}
function day(t){if(!t)return '';var d=new Date(t*1000);return d.toISOString().slice(0,10)}
function ageCol(t){if(!t)return '#8B95A5';var y=(Date.now()/1000-t)/31557600;var f=Math.max(0,Math.min(1,y/5));
 var a=[74,222,128],b=[251,191,36],c=[248,113,113],p=f<.5?a:b,q=f<.5?b:c,g=f<.5?f*2:(f-.5)*2;
 return 'rgb('+[0,1,2].map(function(i){return Math.round(p[i]+(q[i]-p[i])*g)}).join(',')+')'}
function col(d){return mode==='age'?ageCol(d.t):(groups[d.g]||groups.other)[1]}
function squarify(items,x,y,w,h){var out=[],rest=items.slice(),total=rest.reduce(function(a,b){return a+b.s},0);
 if(total<=0)return out;var scale=w*h/total;
 while(rest.length){var row=[],side=Math.min(w,h),best=Infinity;
  while(rest.length){var cand=row.concat([rest[0]]),sum=cand.reduce(function(a,b){return a+b.s*scale},0),
   mx=Math.max.apply(null,cand.map(function(c){return c.s*scale})),mn=Math.min.apply(null,cand.map(function(c){return c.s*scale})),
   worst=Math.max(side*side*mx/(sum*sum),(sum*sum)/(side*side*mn));if(worst>best)break;best=worst;row=cand;rest.shift()}
  var sum=row.reduce(function(a,b){return a+b.s*scale},0);
  if(w>=h){var cw=sum/h,yy=y;row.forEach(function(c){var ch=c.s*scale/cw;out.push([c,x,yy,cw,ch]);yy+=ch});x+=cw;w-=cw}
  else{var rh=sum/w,xx=x;row.forEach(function(c){var cw2=c.s*scale/rh;out.push([c,xx,y,cw2,rh]);xx+=cw2});y+=rh;h-=rh}}
 return out}
function tip(d){return d.n+'\n'+hs(d.s)+(d.f>1?' · '+d.f.toLocaleString()+' files':'')+(d.t?' · newest '+day(d.t):'')}
function draw(){box.innerHTML='';var cur=stack[stack.length-1],W=box.clientWidth,H=box.clientHeight;
 var kids=(cur.c||[]).filter(function(c){return c.s>0});
 squarify(kids,0,0,W,H).forEach(function(r){var d=r[0],el=document.createElement('div');el.className='r'+(d.c?' dir':'');
  el.style.left=r[1]+'px';el.style.top=r[2]+'px';el.style.width=Math.max(r[3]-1,0)+'px';el.style.height=Math.max(r[4]-1,0)+'px';
  el.style.background=col(d);el.title=tip(d);
  if(r[3]>60&&r[4]>18){var b=document.createElement('b');b.textContent=d.n;el.appendChild(b);
   var s=document.createElement('span');s.className='s';s.textContent=' '+hs(d.s);el.appendChild(s)}
  if(d.c){el.addEventListener('click',function(){stack.push(d);draw()})}
  box.appendChild(el);
  if(d.c&&r[3]>80&&r[4]>60){squarify(d.c.filter(function(c){return c.s>0}),r[1]+3,r[2]+18,r[3]-6,r[4]-21).forEach(function(q){
   var e=document.createElement('div');e.className='r in';e.style.left=q[1]+'px';e.style.top=q[2]+'px';
   e.style.width=Math.max(q[3]-1,0)+'px';e.style.height=Math.max(q[4]-1,0)+'px';e.style.background=col(q[0]);
   e.style.opacity='.85';e.title=tip(q[0]);if(q[3]>70&&q[4]>16)e.textContent=q[0].n;
   if(q[0].c){e.style.cursor='zoom-in';e.addEventListener('click',function(ev){ev.stopPropagation();stack.push(d);stack.push(q[0]);draw()})}
   box.appendChild(e)})}});
 crumbs.innerHTML='';stack.forEach(function(s,i){if(i){crumbs.appendChild(document.createTextNode(' \u203a '))}
  var a=document.createElement(i<stack.length-1?'a':'span');a.textContent=s.n+' ('+hs(s.s)+')';
  if(i<stack.length-1)a.addEventListener('click',function(){stack=stack.slice(0,i+1);draw()});crumbs.appendChild(a)})}
document.querySelectorAll('[data-mode]').forEach(function(b){b.addEventListener('click',function(){mode=b.getAttribute('data-mode');
 document.querySelectorAll('[data-mode]').forEach(function(o){o.setAttribute('aria-pressed',o===b?'true':'false')});
 document.getElementById('leg-type').style.display=mode==='type'?'':'none';
 document.getElementById('leg-age').style.display=mode==='age'?'':'none';draw()})});
window.addEventListener('resize',draw);draw();
})();
"""


def html_page(title, heading, sub, body, script=""):
    """One self-contained page (inline CSS and script, no internet needed) in dsize's look."""
    dee = "(&#9685;&#8255;&#9685;)&#10003;"
    return ("<!DOCTYPE html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            "<meta name=\"generator\" content=\"dsize %s\"><title>%s</title><style>%s</style></head><body>"
            "<header><div><div class=\"logo\">DSIZE</div><div class=\"tag\">disk space auditor &middot; v%s &middot; "
            "Chokepoint Labs</div></div><div class=\"dee\" aria-hidden=\"true\">%s</div></header><main>"
            "<h1>%s</h1><div class=\"sub\">%s</div>%s</main>"
            "<footer>made with dsize %s &middot; Chokepoint Labs &middot; %s</footer>%s</body></html>\n"
            % (_esc(VERSION), _esc(title), REPORT_CSS, _esc(VERSION), dee, _esc(heading), sub, body, _esc(VERSION),
               _esc(time.strftime("%Y-%m-%d %H:%M")), script))


def h_cards(pairs):
    return "<div class=\"cards\">%s</div>" % "".join(
        "<div class=\"card\"><div class=\"k\">%s</div><div class=\"v\">%s</div></div>" % (_esc(k), _esc(v))
        for k, v in pairs)


def h_kv(pairs):
    return "<table class=\"kv\">%s</table>" % "".join("<tr><td>%s</td><td>%s</td></tr>" % (_esc(k), v) for k, v in pairs)


def h_table(head, rows, classes=None):
    """rows: lists of cells; cells are plain text (escaped) unless given as ('html', text)."""
    classes = classes or [""] * len(head)

    def cell(c, cls):
        txt = c[1] if isinstance(c, tuple) and c and c[0] == "html" else _esc(c)
        return "<td%s>%s</td>" % (" class=\"%s\"" % cls if cls else "", txt)
    if not rows:
        return "<p class=\"meta\">Nothing to show.</p>"
    return "<table><thead><tr>%s</tr></thead><tbody>%s</tbody></table>" % (
        "".join("<th>%s</th>" % _esc(h) for h in head),
        "".join("<tr>%s</tr>" % "".join(cell(c, classes[i] if i < len(classes) else "") for i, c in enumerate(r))
                for r in rows))


def h_bar(frac):
    return ("html", "<div class=\"barc\" title=\"%.1f%%\"><i style=\"width:%.1f%%\"></i></div>"
            % (frac * 100, max(0.5, min(100.0, frac * 100))))


def h_treemap(node, big, min_bytes=0):
    groups = dict((k, list(v)) for k, v in REPORT_GROUPS.items())
    legend = "".join("<span><i style=\"background:%s\"></i>%s</span>" % (c, _esc(l)) for l, c in REPORT_GROUPS.values())
    return ("<h2>Treemap</h2><div class=\"tmbar\"><button data-mode=\"type\" aria-pressed=\"true\">Colour by type"
            "</button><button data-mode=\"age\" aria-pressed=\"false\">Colour by age</button><span id=\"crumbs\"></span></div>"
            "<div class=\"legend\" id=\"leg-type\">%s</div><div class=\"legend\" id=\"leg-age\" style=\"display:none\">"
            "<span><i style=\"background:#4ADE80\"></i>changed this year</span><span><i style=\"background:#FBBF24\">"
            "</i>2-3 years</span><span><i style=\"background:#F87171\"></i>5 years or more</span></div>"
            "<div id=\"tm\" role=\"img\" aria-label=\"Treemap of the folder sizes. The tables below list the same"
            " folders and files.\"></div><p class=\"meta\">Click a folder to look inside, the path above to go back. Each"
            " folder is coloured by the type that takes most space in its big files (%s and over); small items are"
            " grouped as (other files).</p>"
            "<script type=\"application/json\" id=\"tm-data\">%s</script>"
            "<script type=\"application/json\" id=\"tm-groups\">%s</script>"
            % (legend, _esc(hs(min_bytes)),
               _json_script(tree_data(node, big)), _json_script(groups)))


def free_text(path):
    try:
        du = shutil.disk_usage(lp(path))
        return "%s of %s" % (hs(du.free), hs(du.total))
    except (OSError, ValueError):
        return "-"


def scan_report_html(node, sc, big, title=None):
    """export html: summary, treemap, biggest folders, biggest files, types and ages."""
    path = node.path()
    when = fd(getattr(sc, "scanned_at", 0)) or "-"
    nfolders = [0]

    def count(n):
        stack = [n]
        while stack:
            x = stack.pop()
            nfolders[0] += 1
            stack.extend(x.children.values())
    count(node)
    body = [h_cards([("Size", hs(node.size)), ("Files", "{:,}".format(node.files)), ("Folders", "{:,}".format(nfolders[0])),
                     ("Newest file", fd(node.newest) or "-"), ("Scanned", when), ("Free on the drive", free_text(path))])]
    body.append(h_treemap(node, big, sc.min_bytes))
    kids = sorted(node.children.values(), key=lambda k: k.size, reverse=True)[:30]
    total = max(node.size, 1)
    body.append("<h2>Biggest folders here</h2>")
    body.append(h_table(["#", "Size", "Share", "", "Files", "Newest", "Folder"],
                        [[i, hs(k.size), pct_text(k.size, total), h_bar(k.size / float(total)), "{:,}".format(k.files),
                          fd(k.newest), k.name] for i, k in enumerate(kids, 1)],
                        ["n", "sz", "meta", "", "ct", "dt", "p"]))
    if node.own:
        body.append("<p class=\"meta\">Files directly in %s: %s</p>" % (_esc(path), _esc(hs(node.own))))
    files = heapq.nlargest(50, big)
    body.append("<h2>Biggest files (%s and over)</h2>" % _esc(hs(sc.min_bytes)))
    body.append(h_table(["#", "Size", "Type", "Modified", "File"],
                        [[i, hs(sz), REPORT_GROUPS[file_group(p)][0], fd(mt), p] for i, (sz, mt, p) in enumerate(files, 1)],
                        ["n", "sz", "meta", "dt", "p"]))
    whole = " (whole scan of %s)" % sc.root if node.parent is not None else ""
    ext = sorted(getattr(sc, "ext", {}).items(), key=lambda kv: kv[1][0], reverse=True)[:20]
    allb = max(sum(v[0] for v in getattr(sc, "ext", {}).values()), 1)
    body.append("<h2>File types%s</h2>" % _esc(whole))
    body.append(h_table(["#", "Extension", "Size", "Share", "", "Files"],
                        [[i, e or "(none)", hs(v[0]), pct_text(v[0], allb), h_bar(v[0] / float(allb)), "{:,}".format(v[1])]
                         for i, (e, v) in enumerate(ext, 1)], ["n", "", "sz", "meta", "", "ct"]))
    age = getattr(sc, "age", {})
    aall = max(sum(v[0] for v in age.values()), 1)
    body.append("<h2>Age of the data%s</h2>" % _esc(whole))
    body.append(h_table(["Last changed", "Size", "Share", "", "Files"],
                        [[label, hs(age[label][0]), pct_text(age[label][0], aall), h_bar(age[label][0] / float(aall)),
                          "{:,}".format(age[label][1])] for _, label in AGE_BUCKETS if label in age],
                        ["", "sz", "meta", "", "ct"]))
    sub = "%s &middot; scanned %s &middot; report made %s" % (_esc(path), _esc(when), _esc(time.strftime("%Y-%m-%d %H:%M")))
    return html_page(title or "dsize report - %s" % path, "Disk report: %s" % path, sub, "".join(body),
                     "<script>%s</script>" % REPORT_TREEMAP_JS)


# --- snapshots (spec 10) ---
SNAP_EXT = ".dsnap"
SNAP_AUTO_KEEP = 10               # automatic snapshots kept per scanned path (one per day)
SNAP_NAME_RE = re.compile(r"^[\w .\-]{1,40}$", re.U)


def snap_dir():
    d = os.path.join(data_dir(), "snapshots")
    os.makedirs(d, exist_ok=True)
    return d


def snap_tag(root_path):
    return "".join(ch if ch.isalnum() else "_" for ch in norm_root(root_path)).strip("_") or "root"


def snap_files(tag, name):
    base = os.path.join(snap_dir(), "%s__%s" % (tag, name))
    return base + SNAP_EXT, base + ".json"


def snap_save(root, sc, name, auto=False, from_file=None):
    """Save the whole scan (tree + file index) as a named snapshot. Returns its info dict.
    from_file: a scan cache file holding exactly this (root, sc) pickle - gzipped as it is (1.16.2, much faster)."""
    tag = snap_tag(sc.root)
    data_p, info_p = snap_files(tag, name)
    import gzip
    tmp = data_p + ".tmp"
    with gzip.open(tmp, "wb", compresslevel=1) as f:
        if from_file:
            with open(from_file, "rb") as src:
                shutil.copyfileobj(src, f, 1 << 20)
        else:
            pickle.dump((root, sc), f, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(tmp, data_p)
    info = {"name": name, "root": sc.root, "tag": tag, "created": time.time(),
            "scanned": getattr(sc, "scanned_at", 0) or time.time(), "size": root.size, "files": root.files,
            "auto": bool(auto), "bytes": os.path.getsize(data_p), "version": VERSION}
    with open(info_p, "w", encoding="utf-8") as f:
        json.dump(info, f, indent=1)
    return info


def snap_all(root_path=None):
    """[info] newest first; only for one scanned path when root_path is given."""
    out = []
    tag = snap_tag(root_path) if root_path else None
    for p in glob.glob(os.path.join(snap_dir(), "*.json")):
        try:
            with open(p, encoding="utf-8") as f:
                info = json.load(f)
        except (OSError, ValueError):
            continue
        if not isinstance(info, dict) or "name" not in info or "tag" not in info:
            continue
        if tag and info["tag"] != tag:
            continue
        if not os.path.exists(snap_files(info["tag"], info["name"])[0]):
            continue
        out.append(info)
    out.sort(key=lambda i: i.get("created", 0), reverse=True)
    return out


def snap_load(info):
    import gzip
    with Busy("loading the snapshot"), gzip.open(snap_files(info["tag"], info["name"])[0], "rb") as f:
        return pickle.load(f)


def snap_delete(info):
    for p in snap_files(info["tag"], info["name"]):
        try:
            os.remove(p)
        except OSError:
            pass


def snap_auto(root, sc, from_file=None):
    """1.15: one automatic snapshot per scanned path per day (the newest scan of the day), last 10 days kept.
    Off with  snap auto off."""
    if load_settings().get("snap_auto") == "off":
        return None
    try:
        info = snap_save(root, sc, "auto-%s" % time.strftime("%Y-%m-%d"), auto=True, from_file=from_file)
        autos = [i for i in snap_all(sc.root) if i.get("auto")]
        for old in autos[SNAP_AUTO_KEEP:]:
            snap_delete(old)
        return info
    except Exception as ex:          # a snapshot must never break a scan
        print("(could not save the automatic snapshot: %s)" % ex)
        return None


def compare_trees(old_node, old_sc, new_node, new_sc):
    """What changed between two scans of one folder. Returns a dict:
    rows [(delta, name, now_node, was_node)] biggest change first, grew, shrank, own (files directly in it),
    new_big / gone_big [(size, mtime, path)], old_size, new_size."""
    rows = []
    names = {}
    for k in (new_node.children if new_node else {}):
        names[k.lower()] = k
    for k in (old_node.children if old_node else {}):
        names.setdefault(k.lower(), k)
    for low, name in names.items():
        now_n = child_ci(new_node, name) if new_node else None
        was_n = child_ci(old_node, name) if old_node else None
        d = (now_n.size if now_n else 0) - (was_n.size if was_n else 0)
        if d:
            rows.append((d, now_n.name if now_n else was_n.name, now_n, was_n))
    rows.sort(key=lambda r: abs(r[0]), reverse=True)

    def big_under(sc, node):
        if node is None:
            return []
        base = os.path.normcase(node.path().rstrip("\\/") + os.sep)
        return [b for b in sc.big if os.path.normcase(b[2]).startswith(base)]
    was = dict((os.path.normcase(b[2]), b) for b in big_under(old_sc, old_node))
    now = dict((os.path.normcase(b[2]), b) for b in big_under(new_sc, new_node))
    new_big = sorted((b for k, b in now.items() if k not in was), reverse=True)
    gone_big = sorted((b for k, b in was.items() if k not in now), reverse=True)
    own = (new_node.own if new_node else 0) - (old_node.own if old_node else 0)
    grew = sum(r[0] for r in rows if r[0] > 0) + max(own, 0)
    shrank = -sum(r[0] for r in rows if r[0] < 0) - min(own, 0)
    return {"rows": rows, "grew": grew, "shrank": shrank, "own": own, "new_big": new_big, "gone_big": gone_big,
            "old_size": old_node.size if old_node else 0, "new_size": new_node.size if new_node else 0}


def compare_report_html(path, res, old_label, new_label):
    d = res["new_size"] - res["old_size"]
    body = [h_cards([("Before", hs(res["old_size"])), ("After", hs(res["new_size"])), ("Change", hsd(d)),
                     ("Shrank", hs(res["shrank"])), ("Grew", hs(res["grew"])),
                     ("New big files", "{:,}".format(len(res["new_big"])))])]
    rows = []
    for i, (dd, name, now_n, was_n) in enumerate(res["rows"][:300], 1):
        tag = "" if now_n and was_n else "new" if now_n else "gone"
        rows.append([i, ("html", "<span class=\"%s\">%s</span>" % ("err" if dd > 0 else "ok", _esc(hsd(dd)))),
                     hs(was_n.size if was_n else 0), hs(now_n.size if now_n else 0), tag, name])
    body.append("<h2>Folders that changed</h2>")
    body.append(h_table(["#", "Change", "Before", "After", "", "Folder"], rows, ["n", "sz", "sz", "sz", "meta", "p"]))
    if res["own"]:
        body.append("<p class=\"meta\">Files directly in this folder: %s</p>" % _esc(hsd(res["own"])))
    for title, items, cls in (("New big files", res["new_big"], "err"), ("Big files that are gone", res["gone_big"], "ok")):
        body.append("<h2>%s (%d, %s)</h2>" % (title, len(items), _esc(hs(sum(b[0] for b in items)))))
        body.append(h_table(["#", "Size", "Modified", "File"],
                            [[i, hs(sz), fd(mt), p] for i, (sz, mt, p) in enumerate(items[:500], 1)],
                            ["n", "sz", "dt", "p"]))
    sub = "%s &middot; %s &rarr; %s" % (_esc(path), _esc(old_label), _esc(new_label))
    return html_page("dsize compare - %s" % path, "What changed: %s" % path, sub, "".join(body))


def write_report(text, name, folder=None):
    """Write an HTML report (Documents\\dsize_reports by default) and return its path."""
    folder = folder or reports_dir()
    p = name if os.path.isabs(name) else os.path.join(folder, name)
    if not p.lower().endswith((".html", ".htm")):
        p += ".html"
    os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
    with open(lp(p), "w", encoding="utf-8") as f:
        f.write(text)
    return p


def open_report(p):
    """Open a report in the default browser. Returns None or a reason."""
    if IS_WIN:
        return launch(p)
    try:
        import webbrowser
        if os.environ.get("DISPLAY") or sys.platform == "darwin":
            webbrowser.open("file://" + os.path.abspath(p))
            return None
    except Exception:
        pass
    return "no browser here"

# ---------- 1.15: seal / unseal - the .dee passphrase lock (spec 17, stdlib only) ----------
# Format v1 (decided by Chokepoint Labs 2026-12-08: stdlib-only, home-built from standard parts, labelled as such):
#   header (76 bytes, not secret): b"DEE" | version 1 | log2 N | r | p | salt 16 | nonce 16 | chunk size u32 |
#                                  flags (1 = deflate) | key check 32
#   keys: scrypt(passphrase NFC UTF-8, salt, N, r, p) -> 32 bytes encryption key + 32 bytes check key
#   key check: keyed BLAKE2b-256 of the first 44 header bytes
#   body: chunks of `chunk size` plaintext bytes (the last one may be shorter or empty), each XORed with
#         SHAKE-256(key, nonce, chunk number, last flag) and followed by a 32-byte keyed BLAKE2b tag over the whole
#         header, chunk number, last flag, length and ciphertext. Swapped, removed, added or cut chunks fail.
#   plaintext: a tar stream (PAX) of the sealed items, first member .dee-index.json (counts, sizes), last member
#         .dee-manifest.json (SHA-256 of every file). Names, sizes and dates are only inside the sealed part.
DEE_MAGIC = b"DEE"
DEE_VERSION = 1
DEE_LOGN, DEE_R, DEE_P = 17, 8, 1          # about 128 MB of memory and 0.3-0.5 s per try
DEE_CHUNK = 1 << 20
DEE_TAG = 32
DEE_HEAD = "<3sBBBB16s16sIB32s"
DEE_HEAD_LEN = _st.calcsize(DEE_HEAD)       # 76
DEE_FLAG_DEFLATE = 1
DEE_INDEX = ".dee-index.json"
DEE_MANIFEST = ".dee-manifest.json"
DEE_MIN_PASS = 10
PACKED_EXT = set(".zip .rar .7z .gz .tgz .bz2 .xz .zst .cab .jpg .jpeg .png .gif .webp .heic .heif .avif .mp4 .m4v"
                 " .mkv .avi .mov .wmv .webm .mp3 .m4a .aac .ogg .opus .flac .wma .docx .xlsx .pptx .pdf .epub .iso"
                 " .dee .msi .apk .jar".split())


class DeeError(Exception):
    pass


class DeeWrongPass(DeeError):
    pass


class DeeDamaged(DeeError):
    def __init__(self, msg, frac=None):
        DeeError.__init__(self, msg)
        self.frac = frac


def dee_norm(passphrase):
    return unicodedata.normalize("NFC", passphrase).encode("utf-8")


def dee_keys(passphrase, salt, logn, r, p):
    k = hashlib.scrypt(dee_norm(passphrase), salt=salt, n=1 << logn, r=r, p=p,
                       maxmem=256 * r * (1 << logn) + (32 << 20), dklen=64)
    return k[:32], k[32:]


def dee_keycheck(mac_key, prefix):
    return hashlib.blake2b(prefix, key=mac_key, digest_size=32, person=b"dee-keycheck").digest()


def _dee_stream(enc_key, nonce, i, last, n):
    return hashlib.shake_256(b"dee-stream" + enc_key + nonce + _st.pack("<QB", i, last)).digest(n)


def _xor(data, pad):
    if not data:
        return b""
    return (int.from_bytes(data, "little") ^ int.from_bytes(pad, "little")).to_bytes(len(data), "little")


def _dee_tag(mac_key, header, i, last, ct):
    h = hashlib.blake2b(key=mac_key, digest_size=DEE_TAG, person=b"dee-chunk")
    h.update(header)
    h.update(_st.pack("<QBI", i, last, len(ct)))
    h.update(ct)
    return h.digest()


def read_dee_header(f):
    """(fields dict, raw header bytes) of an open .dee file; DeeError when it isn't one dsize can open."""
    raw = f.read(DEE_HEAD_LEN)
    if len(raw) < DEE_HEAD_LEN or raw[:3] != DEE_MAGIC:
        raise DeeError("this is not a sealed .dee file")
    magic, ver, logn, r, p, salt, nonce, chunk, flags, check = _st.unpack(DEE_HEAD, raw)
    if ver != DEE_VERSION:
        raise DeeError("this .dee file uses format %d; this dsize opens format %d - a newer dsize is needed"
                       % (ver, DEE_VERSION))
    if not (10 <= logn <= 20 and 1 <= r <= 16 and 1 <= p <= 4 and 4096 <= chunk <= (16 << 20)) or flags & ~1:
        raise DeeError("the header of this .dee file is damaged (settings out of range)")
    return {"version": ver, "logn": logn, "r": r, "p": p, "salt": salt, "nonce": nonce, "chunk": chunk,
            "flags": flags, "check": check}, raw


class DeeWriter(object):
    """File-like: everything written is (deflated,) cut into chunks, encrypted and tagged into fileobj."""
    def __init__(self, fileobj, passphrase, compress=True, logn=None, chunk=None):
        self.f = fileobj
        logn = DEE_LOGN if logn is None else logn
        self.chunk = chunk or DEE_CHUNK
        salt, self.nonce = os.urandom(16), os.urandom(16)
        self.enc, self.mac = dee_keys(passphrase, salt, logn, DEE_R, DEE_P)
        flags = DEE_FLAG_DEFLATE if compress else 0
        prefix = _st.pack(DEE_HEAD[:-3], DEE_MAGIC, DEE_VERSION, logn, DEE_R, DEE_P, salt, self.nonce, self.chunk, flags)
        self.header = prefix + dee_keycheck(self.mac, prefix)
        self.f.write(self.header)
        self.z = zlib.compressobj(3) if compress else None
        self.buf = bytearray()
        self.i = 0
        self.plain = 0               # bytes given to write()
        self.closed = False

    def _emit(self, data, last):
        ct = _xor(bytes(data), _dee_stream(self.enc, self.nonce, self.i, last, len(data)))
        self.f.write(ct)
        self.f.write(_dee_tag(self.mac, self.header, self.i, last, ct))
        self.i += 1

    def _push(self, data):
        self.buf += data
        while len(self.buf) > self.chunk:          # always keep the last chunk back: it gets the 'last' flag
            self._emit(self.buf[:self.chunk], 0)
            del self.buf[:self.chunk]

    def write(self, data):
        self.plain += len(data)
        self._push(self.z.compress(data) if self.z else data)
        return len(data)

    def close(self):
        if self.closed:
            return
        if self.z:
            self._push(self.z.flush())
        self._emit(self.buf, 1)
        self.buf = bytearray()
        self.closed = True

    def flush(self):
        pass


class DeeReader(object):
    """File-like over a .dee: checks the passphrase at once (DeeWrongPass), then every chunk's tag as it is read
    (DeeDamaged with where). Nothing unchecked is ever handed on."""
    def __init__(self, fileobj, passphrase, size=None, on_bytes=None):
        self.f = fileobj
        self.size = size
        self.on_bytes = on_bytes
        info, self.header = read_dee_header(fileobj)
        self.info = info
        self.enc, self.mac = dee_keys(passphrase, info["salt"], info["logn"], info["r"], info["p"])
        if not hmac_eq(dee_keycheck(self.mac, self.header[:-32]), info["check"]):
            raise DeeWrongPass("wrong passphrase, or this file was changed")
        self.chunk = info["chunk"]
        self.z = zlib.decompressobj() if info["flags"] & DEE_FLAG_DEFLATE else None
        self.i = 0
        self.out = bytearray()
        self.done = False
        self.pending = self.f.read(self.chunk + DEE_TAG)

    def _where(self):
        try:
            pos = self.f.tell()
            return min(1.0, pos / float(self.size)) if self.size else None
        except (OSError, ValueError):
            return None

    def _next(self):
        cur = self.pending
        if not cur:
            raise DeeDamaged("the file ends too early", self._where())
        self.pending = self.f.read(self.chunk + DEE_TAG)
        last = 0 if self.pending else 1
        if len(cur) < DEE_TAG or (not last and len(cur) != self.chunk + DEE_TAG):
            raise DeeDamaged("a piece of the file is missing", self._where())
        ct, tag = cur[:-DEE_TAG], cur[-DEE_TAG:]
        if not hmac_eq(_dee_tag(self.mac, self.header, self.i, last, ct), tag):
            raise DeeDamaged("the file is damaged or was changed", self._where())
        data = _xor(ct, _dee_stream(self.enc, self.nonce_(), self.i, last, len(ct)))
        self.i += 1
        if self.on_bytes:
            self.on_bytes(len(cur))
        if self.z:
            data = self.z.decompress(data)
            if last:
                data += self.z.flush()
        self.out += data
        if last:
            self.done = True

    def nonce_(self):
        return self.info["nonce"]

    def read(self, n=-1):
        while not self.done and (n < 0 or len(self.out) < n):
            self._next()
        if n < 0:
            n = len(self.out)
        data = bytes(self.out[:n])
        del self.out[:n]
        return data

    def drain(self):
        """Read and check every remaining chunk (so a file damaged after the end of the tar is still caught)."""
        while not self.done:
            self._next()
            self.out = bytearray()


def hmac_eq(a, b):
    import hmac
    return hmac.compare_digest(a, b)


class _HashRead(object):
    """Reads a file for tarfile while hashing it and counting bytes."""
    def __init__(self, f, on_bytes=None):
        self.f, self.h, self.on_bytes = f, hashlib.sha256(), on_bytes

    def read(self, n=-1):
        b = self.f.read(n)
        self.h.update(b)
        if self.on_bytes and b:
            self.on_bytes(len(b))
        return b


def seal_plan(items):
    """items [(type, path)] -> (entries [(arcname, path, is_dir, size)], links left out, problems).
    Top-level names stay as they are (a second 'a.txt' becomes 'a (2).txt'); links are never followed."""
    entries, links, bad, used = [], 0, [], set()
    for t, p in items:
        base = os.path.basename(disp(p).rstrip("\\/")) or (os.path.splitdrive(p)[0].rstrip(":") or "item")
        name, n = base, 2
        while name.lower() in used:
            stem, ext = os.path.splitext(base) if t == "file" else (base, "")
            name = "%s (%d)%s" % (stem, n, ext)
            n += 1
        used.add(name.lower())
        if t == "file":
            try:
                entries.append((name, p, False, os.stat(lp(p)).st_size))
            except OSError as ex:
                bad.append((p, str(ex)))
            continue
        entries.append((name, p, True, 0))
        for d, dirs, files in os.walk(lp(p)):
            rel = os.path.relpath(d, lp(p))
            keep = []
            for x in sorted(dirs):
                if is_link(os.path.join(d, x)):
                    links += 1
                else:
                    keep.append(x)
                    entries.append(("/".join([name] + ([] if rel == "." else rel.split(os.sep)) + [x]),
                                    disp(os.path.join(d, x)), True, 0))
            dirs[:] = keep
            for x in sorted(files):
                fp = os.path.join(d, x)
                if is_link(fp):
                    links += 1
                    continue
                try:
                    sz = os.stat(fp).st_size
                except OSError as ex:
                    bad.append((disp(fp), str(ex)))
                    continue
                entries.append(("/".join([name] + ([] if rel == "." else rel.split(os.sep)) + [x]), disp(fp), False, sz))
    return entries, links, bad


def mostly_packed(entries):
    """True when compressing would only cost time: most of the data is photos, video, archives (by extension), or
    the biggest files' first 256 KB hardly shrink (random or already compressed data)."""
    files = [e for e in entries if not e[2]]
    total = sum(e[3] for e in files) or 1
    packed = sum(e[3] for e in files if os.path.splitext(e[0])[1].lower() in PACKED_EXT)
    if packed * 2 > total:
        return True
    raw = small = 0
    for name, p, is_dir, size in sorted((e for e in files if os.path.splitext(e[0])[1].lower() not in PACKED_EXT),
                                        key=lambda e: e[3], reverse=True)[:8]:
        try:
            with open(lp(p), "rb") as f:
                b = f.read(256 * 1024)
        except OSError:
            continue
        raw += len(b) * size
        small += len(zlib.compress(b, 1)) * size
    return raw > 0 and small > raw * 0.9 and (total - packed) > (1 << 20)


def _tar_info(name, is_dir, size, mtime, mode=None):
    import tarfile
    ti = tarfile.TarInfo(name)
    ti.type = tarfile.DIRTYPE if is_dir else tarfile.REGTYPE
    ti.size = 0 if is_dir else size
    ti.mtime = int(mtime or time.time())
    ti.mode = (mode or (0o755 if is_dir else 0o644)) & 0o7777
    ti.uid = ti.gid = 0
    ti.uname = ti.gname = ""
    return ti


def seal_write(out_path, entries, passphrase, compress=None, on_bytes=None, on_file=None, logn=None):
    """Write the .dee (to out_path + '.part' first). Returns {arcname: sha256}. Any error or Ctrl+C removes the
    partial file and goes on up."""
    import tarfile
    if compress is None:
        compress = not mostly_packed(entries)
    tmp = out_path + ".part"
    shas = {}
    total = sum(e[3] for e in entries)
    try:
        folder = os.path.dirname(out_path)
        if folder:
            os.makedirs(lp(folder), exist_ok=True)      # 1.15.5: "to D:\x\Sealed\trip" with Sealed not made yet
        with open(lp(tmp), "xb") as raw:
            w = DeeWriter(raw, passphrase, compress=compress, logn=logn)
            tar = tarfile.open(fileobj=w, mode="w|", format=tarfile.PAX_FORMAT)
            idx = json.dumps({"format": DEE_VERSION, "made_by": "dsize %s" % VERSION, "created": time.time(),
                              "files": sum(1 for e in entries if not e[2]), "folders": sum(1 for e in entries if e[2]),
                              "bytes": total, "top": sorted(set(e[0].split("/")[0] for e in entries))}).encode("utf-8")
            tar.addfile(_tar_info(DEE_INDEX, False, len(idx), time.time()), io.BytesIO(idx))
            for name, p, is_dir, size in entries:
                try:
                    st = os.stat(lp(p))
                except OSError as ex:
                    raise DeeError("%s can't be read any more: %s" % (p, ex))
                if is_dir:
                    tar.addfile(_tar_info(name, True, 0, st.st_mtime))
                    continue
                if on_file:
                    on_file(name)
                with open(lp(p), "rb") as f:
                    if st.st_size != size:
                        size = st.st_size
                    hr = _HashRead(f, on_bytes)
                    tar.addfile(_tar_info(name, False, size, st.st_mtime, st.st_mode), hr)
                    if f.read(1):
                        raise DeeError("%s grew while it was being sealed - close the program using it and try again" % p)
                shas[name] = hr.h.hexdigest()
            man = json.dumps({"format": DEE_VERSION, "sha256": shas}, ensure_ascii=False).encode("utf-8")
            tar.addfile(_tar_info(DEE_MANIFEST, False, len(man), time.time()), io.BytesIO(man))
            tar.close()
            w.close()
            raw.flush()
            os.fsync(raw.fileno())
        if os.path.exists(lp(out_path)):
            raise DeeError("%s appeared while sealing - nothing was overwritten" % out_path)
        os.replace(lp(tmp), lp(out_path))
        return shas
    except BaseException:
        _drop_copy(tmp)
        raise


def dee_safe_name(name):
    """The parts of a name inside a .dee, or None when it must be refused (absolute, .., drive letter, empty).
    On Windows, characters Windows forbids become _ (Linux names can hold them)."""
    if not name or "\x00" in name:
        return None
    n = name.replace("\\", "/")
    if n.startswith("/") or re.match(r"^[A-Za-z]:", n):
        return None
    parts = [x for x in n.split("/") if x not in ("", ".")]
    if not parts or any(x == ".." for x in parts):
        return None
    if IS_WIN:
        parts = [_safe_part(x) if name_problem(x) else x for x in parts]
    return parts


def unseal_read(path, passphrase, dest_parent=None, list_only=False, on_bytes=None, on_file=None, check_space=None):
    """Open a .dee. list_only: returns {'files': [(name, size, mtime)], ...} after checking every chunk, nothing
    written. Otherwise unpacks into a hidden partial folder in dest_parent, checks every file against the manifest,
    and only then renames it to <stem>_unsealed (or (2)...). Returns a result dict. Errors: DeeWrongPass,
    DeeDamaged, DeeError; nothing is left behind on any of them."""
    import tarfile
    size = os.path.getsize(lp(path))
    res = {"files": [], "folders": 0, "bytes": 0, "refused": [], "renamed": 0, "index": None, "dest": None}
    partial = None
    try:
        with open(lp(path), "rb") as raw:
            rd = DeeReader(raw, passphrase, size=size, on_bytes=on_bytes)
            if not list_only:
                stem = os.path.splitext(os.path.basename(path))[0]
                partial = os.path.join(dest_parent, ".dee-partial-%s" % base64.b32encode(os.urandom(5)).decode().lower())
                os.makedirs(lp(partial))
                if IS_WIN:
                    try:
                        import ctypes
                        ctypes.windll.kernel32.SetFileAttributesW(lp(partial), 0x2)
                    except Exception:
                        pass
            got, manifest = {}, None
            tar = tarfile.open(fileobj=rd, mode="r|")
            first = True
            for m in tar:
                if first:
                    first = False
                    if m.name == DEE_INDEX and m.isfile() and m.size < (1 << 20):
                        try:
                            res["index"] = json.loads(tar.extractfile(m).read().decode("utf-8"))
                        except ValueError:
                            res["index"] = None
                        if check_space and isinstance(res["index"], dict):
                            check_space(int(res["index"].get("bytes") or 0))
                        continue
                if m.name == DEE_MANIFEST and m.isfile() and m.size < (64 << 20):
                    try:
                        manifest = json.loads(tar.extractfile(m).read().decode("utf-8"))
                    except ValueError:
                        raise DeeDamaged("the list of fingerprints inside is unreadable")
                    continue
                parts = dee_safe_name(m.name)
                if parts is None or not (m.isfile() or m.isdir()):
                    res["refused"].append((m.name, "a link, device or a name that points outside the folder"
                                           if parts is not None else "a name that points outside the folder"))
                    continue
                if m.isdir():
                    res["folders"] += 1
                    if not list_only:
                        os.makedirs(lp(os.path.join(partial, *parts)), exist_ok=True)
                    continue
                f = tar.extractfile(m)
                h = hashlib.sha256()
                if list_only:
                    while True:
                        b = f.read(COPY_BLOCK)
                        if not b:
                            break
                        h.update(b)
                else:
                    if on_file:
                        on_file(m.name)
                    folder = os.path.join(partial, *parts[:-1])
                    os.makedirs(lp(folder), exist_ok=True)
                    target = os.path.join(folder, parts[-1])
                    if os.path.exists(lp(target)):             # a.txt and A.txt from Linux land on one Windows name
                        target = unique_path(folder, parts[-1])
                        res["renamed"] += 1
                    with open(lp(target), "xb") as out:
                        while True:
                            b = f.read(COPY_BLOCK)
                            if not b:
                                break
                            h.update(b)
                            out.write(b)
                    try:
                        os.utime(lp(target), (m.mtime, m.mtime))
                    except (OSError, OverflowError, ValueError):
                        pass
                got[m.name] = h.hexdigest()
                res["files"].append((m.name, m.size, m.mtime))
                res["bytes"] += m.size
            tar.close()
            rd.drain()
        if manifest is None or not isinstance(manifest.get("sha256"), dict):
            raise DeeDamaged("the list of fingerprints at the end is missing", 1.0)
        want = manifest["sha256"]
        wrong = [n for n, d in got.items() if want.get(n) != d]
        missing = [n for n in want if n not in got and dee_safe_name(n) is not None]
        if wrong or missing:
            raise DeeDamaged("%d file%s inside do not match their fingerprint" % (
                len(wrong) + len(missing), "" if len(wrong) + len(missing) == 1 else "s"), None)
        if not list_only:
            final = unique_path(dest_parent, "%s_unsealed" % stem)
            os.rename(lp(partial), lp(final))
            partial = None
            if IS_WIN:
                try:
                    import ctypes
                    ctypes.windll.kernel32.SetFileAttributesW(lp(final), 0x80)
                except Exception:
                    pass
            res["dest"] = final
        return res
    except tarfile.TarError as ex:
        raise DeeDamaged("the contents can't be read (%s)" % ex)
    except zlib.error as ex:
        raise DeeDamaged("the contents can't be unpacked (%s)" % ex)
    finally:
        if partial:
            shutil.rmtree(lp(partial), onerror=_retry_writable)


def seal_check(out_path, passphrase, shas, on_bytes=None):
    """Verify after seal: re-read the new .dee, check every tag and every file's SHA-256 against the ones taken
    while sealing. Nothing is written. Returns None, or what is wrong."""
    try:
        res = unseal_read(out_path, passphrase, list_only=True, on_bytes=on_bytes)
    except DeeError as ex:
        return str(ex)
    got = dict((n, None) for n, _, _ in res["files"])
    if set(got) != set(shas):
        return "the sealed file holds %d files, %d were sealed" % (len(got), len(shas))
    return None


def dee_registered():
    """The command a .dee double-click runs for this Windows account, or None."""
    if not IS_WIN:
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\dsize.sealed\shell\open\command") as k:
            return winreg.QueryValue(k, None) or None
    except OSError:
        return None


def dee_open_command():
    """What a double-click on a .dee should run: the portable launcher (dsize.cmd) when it is there."""
    here = os.path.dirname(os.path.abspath(__file__))
    launcher = os.path.join(here, "dsize.cmd")
    if os.path.isfile(launcher):
        return '"%s" --unseal "%%1"' % launcher
    return '"%s" "%s" --unseal "%%1"' % (sys.executable, os.path.abspath(__file__))


def dee_register(on=True):
    """1.15 (Chokepoint Labs): .dee double-click opens dsize at unseal - for this Windows account only (HKCU, no admin).
    Returns None or an error text."""
    if not IS_WIN:
        return "double-click registration is for Windows"
    import winreg
    base = r"Software\Classes"
    try:
        if on:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + r"\.dee") as k:
                winreg.SetValue(k, "", winreg.REG_SZ, "dsize.sealed")
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + r"\dsize.sealed") as k:
                winreg.SetValue(k, "", winreg.REG_SZ, "dsize sealed file")
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + r"\dsize.sealed\shell\open\command") as k:
                winreg.SetValue(k, "", winreg.REG_SZ, dee_open_command())
        else:
            for sub in (r"\dsize.sealed\shell\open\command", r"\dsize.sealed\shell\open", r"\dsize.sealed\shell",
                        r"\dsize.sealed"):
                try:
                    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, base + sub)
                except OSError:
                    pass
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, base + r"\.dee") as k:
                    mine = winreg.QueryValue(k, None) == "dsize.sealed"
                if mine:
                    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, base + r"\.dee")
            except OSError:
                pass
        try:
            import ctypes
            ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)      # SHCNE_ASSOCCHANGED
        except Exception:
            pass
        return None
    except OSError as ex:
        return str(ex)


def ask_secret(prompt):
    """Hidden passphrase prompt (nothing is shown while typing). Tests replace this."""
    import getpass
    return getpass.getpass(prompt)


def pass_problem(pw):
    if len(pw) < DEE_MIN_PASS:
        return "at least %d characters, please (4 or more random words are best)" % DEE_MIN_PASS
    if len(set(pw)) < 4:
        return "that is too repetitive - use 4 or more random words"
    return None


class Stamp(Live):
    """1.15 seal / unseal: wax-seal stamp. Sealing: files drop into a box, Dee holds the stamp over it, eyes fill.
    Checking: the box is shut and Dee reads it back. Unsealing: the seal cracks open (◉ -> ○)."""
    def __init__(self, mode, total_bytes):
        self.mode, self.total, self.bytes, self.name = mode, max(total_bytes, 1), 0, ""
        Live.__init__(self, self._render)

    def add(self, k):
        self.bytes += k
        self.poke()

    def item(self, name):
        self.name = name
        self.poke(True)

    def phase(self, mode, total=None):
        self.mode, self.bytes = mode, 0
        if total is not None:
            self.total = max(total, 1)
        self.poke(True)

    def _render(self, tick):
        frac = max(0.0, min(1.0, self.bytes / float(self.total)))
        dot = " %s " % T.g("dot")
        tm = T.c("meta", clock(self.t0, frac))
        words = {"seal": "sealing", "check": "checking", "unseal": "unsealing", "list": "reading", "lock": "locking",
                 "unlock": "unlocking"}[self.mode]
        amount = "%s of %s" % (hs(self.bytes), hs(self.total))
        if not T.animate:
            return ["  " + dot.join(x for x in ("%s %.0f%%" % (words, frac * 100), amount, T.c("meta", self.name), tm) if x)]
        w = 8
        full = int(round(frac * w))
        box = "[" + T.c("dee", T.g("sealbox") * full) + T.c("dust", T.g("bin") * (w - full)) + "]"
        face = T.face("working", frac, tick)
        if self.mode in ("seal", "lock"):
            art = "%s %s %s%s %s" % (T.c("dust", T.g("box") * 3), T.c("meta", T.g("line") + T.g("head")), box,
                                     T.c("warn", T.g("stamp") if self.mode == "seal" else T.g("locked")), face)
        elif self.mode in ("check", "list"):
            art = "%s %s %s" % (box, T.c("error", T.g("seal")), face)
        elif self.mode == "unlock":
            mark = T.g("locked") if tick % 6 < 3 else T.g("unlocked")
            art = "%s %s %s %s" % (T.c("error", mark), face, T.c("meta", T.g("line") + T.g("head")), box)
        else:
            mark = T.g("seal") if tick % 6 < 3 else T.g("cracked")
            art = "%s %s %s %s" % (T.c("error", mark), face, T.c("meta", T.g("line") + T.g("head")), box)
        return ["  %s  %s  %s" % (art, T.c("eyes", "%3.0f%%" % (frac * 100)), words),
                "  " + dot.join(x for x in (amount, T.c("meta", self.name), tm) if x)]

# ---------- 1.15: Hunter - run a saved hunt profile, visibly, with the PC's owner present (spec 11) ----------
# Boundary agreed with Chokepoint Labs: Hunter always runs in a normal visible window with someone at the keyboard.
# It shows the splash, a plan screen that waits for the owner, and the report. It never copies silently, never
# starts on USB insert, at log-on or on a schedule, and the profile format has no field for any of that.
HUNT_KEYS = ("name", "search", "name_contains", "text_contains", "types", "size", "modified", "exclude",
             "include_system", "action", "destination", "layout", "verify", "notes")
HUNT_FORBIDDEN = ("silent", "hidden", "hide", "quiet", "autorun", "auto_run", "autostart", "auto_start", "startup",
                  "schedule", "background", "minimi", "stealth", "on_insert", "usb", "logon", "login", "invisible",
                  "no_report", "noreport", "no_splash", "nosplash", "no_plan", "skip_plan")
HUNT_ANY_WORDS = ("no", "none", "any", "all", "anything", "nothing", "n", "na", "n/a", "nope", "skip", "every",
                  "everything", "-")             # 1.16.5: answers meaning "no limit" on a hunt question
HUNT_YES_WORDS = ("y", "yes", "ok", "okay", "yep", "sure", "default")   # "the suggestion"
HUNT_TYPE_WORDS = {"pdf": "pdf", "word": "word", "excel": "excel", "ppt": "ppt", "powerpoint": "ppt", "text": "text",
                   "document": "document", "documents": "document", "docs": "document", "image": "image",
                   "images": "image", "photo": "image", "photos": "image", "picture": "image", "pictures": "image",
                   "video": "video", "videos": "video", "audio": "audio", "music": "audio", "archive": "archive",
                   "archives": "archive", "program": "program", "programs": "program"}
HUNT_TEMPLATE = collections.OrderedDict([
    ("name", "Tax papers 2023"),
    ("search", ["%USERPROFILE%\\Documents", "%USERPROFILE%\\Desktop", "%USERPROFILE%\\Downloads"]),
    ("name_contains", ["tax", "invoice"]),
    ("text_contains", []),
    ("types", ["pdf", "excel", "word"]),
    ("size", {"min": "1KB", "max": "50MB"}),
    ("modified", {"after": "2023-01-01", "before": ""}),
    ("exclude", ["node_modules", "Temp"]),
    ("include_system", False),
    ("action", "copy"),
    ("destination", "hunts\\results"),
    ("layout", "tree"),
    ("notes", "Copies matches to the destination; the originals are not touched. Edit any value, then: hunt <name>"),
])


def app_dir():
    return os.path.dirname(os.path.abspath(__file__))


def hunt_dirs():
    """Where hunt profiles live: <dsize folder>\\hunts (portable zip), and the data folder's hunts."""
    out = [os.path.join(app_dir(), "hunts"), os.path.join(data_dir(), "hunts")]
    return [d for i, d in enumerate(out) if d not in out[:i]]


def hunt_slug(name):
    s = re.sub(r"[^\w\-]+", "-", (name or "").strip().lower(), flags=re.U).strip("-")
    return s[:60] or "hunt"


def hunt_profiles():
    """{slug: path} of every profile found (the dsize folder wins over the data folder)."""
    out = collections.OrderedDict()
    for d in hunt_dirs():
        for p in sorted(glob.glob(os.path.join(d, "*.json"))):
            out.setdefault(os.path.splitext(os.path.basename(p))[0].lower(), p)
    return out


def hunt_find(word):
    """Profile path for a name, a slug or a path, or None."""
    w = (word or "").strip().strip('"')
    if not w:
        return None
    if os.path.isfile(w):
        return os.path.abspath(w)
    profs = hunt_profiles()
    for key in (w.lower(), hunt_slug(w), os.path.splitext(w)[0].lower()):
        if key in profs:
            return profs[key]
    return None



def hunt_save(path, prof):
    """Write a profile as plain JSON (json.dump doubles the backslashes, so it always reads back)."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(prof, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)

def _expand(p):
    p = os.path.expandvars(os.path.expanduser(p.strip()))
    if IS_WIN and re.match(r"^[A-Za-z]:$", p):
        p += "\\"
    return p


def _hunt_date(text, field):
    t = str(text or "").strip()
    if not t:
        return None
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})$", t)
    if m:
        try:
            return time.mktime((int(m.group(1)), int(m.group(2)), int(m.group(3)), 0, 0, 0, 0, 0, -1))
        except (OverflowError, ValueError):
            raise ValueError("%s: %s is not a date" % (field, t))
    sec = parse_age(t)
    if sec is None:
        raise ValueError("%s: use a date like 2023-01-31, or an age like 6m or 2y (got %s)" % (field, t))
    return time.time() - sec


_JSON_SIMPLE_ESC = {'"': '"', "\\": "\\", "/": "/"}
_JSON_HINTS = (
    ("Expecting ',' delimiter", "a comma is missing between two entries (look at the end of this line or the one"
                                " before)"),
    ("Expecting property name", "a field name must be in \"double quotes\""),
    ("Expecting ':' delimiter", "a colon : is missing after the field name"),
    ("Expecting value", "a value is missing or is not in quotes (text and folders go in \"double quotes\")"),
    ("Extra data", "there is more text after the closing }"),
    ("Unterminated string", "a quote \" is missing at the end of this text"),
)


def lenient_json(text, name="the file"):
    r"""1.16.1: read a hand-edited JSON file the way a person writes it in Notepad. Accepts single backslashes in
    Windows paths (D:\dsize-test\Hunt), 'single quotes', // and # comments, trailing commas, a BOM, and
    True/False/None. Inside quotes only \\ and \" are escapes (plus \uXXXX); any other backslash is kept as it is.
    Raises ValueError with the line, the column, the line itself and a plain-language reason."""
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    out, where = [], []           # cleaned text and, per character, its position in the original text
    i, n = 0, len(text)

    def fail(pos, why):
        line = text.count("\n", 0, pos) + 1
        col = pos - (text.rfind("\n", 0, pos) + 1) + 1
        src = text.split("\n")[line - 1] if text else ""
        raise ValueError("%s line %d, column %d: %s\n      %s\n      %s^" % (name, line, col, why, src.rstrip(),
                                                                          " " * (col - 1)))
    while i < n:
        ch = text[i]
        if ch in "\"'":
            q, start, j, buf = ch, i, i + 1, []
            while True:
                if j >= n or text[j] == "\n":
                    fail(start, "a quote %s is missing at the end of this text" % q)
                c = text[j]
                if c == q:
                    break
                if c == "\\" and j + 1 < n:
                    nx = text[j + 1]
                    if nx == q and re.match(r"[ \t]*([,\]}:]|$)", text[j + 2:].split("\n", 1)[0]):
                        buf.append(c)               # D:\Folder\" - a path's last backslash, then the closing quote
                        j += 1
                        continue
                    if nx == q or nx in _JSON_SIMPLE_ESC:
                        buf.append(nx)
                        j += 2
                        continue
                    if nx == "u" and re.match(r"[0-9a-fA-F]{4}$", text[j + 2:j + 6]):
                        buf.append(chr(int(text[j + 2:j + 6], 16)))
                        j += 6
                        continue
                buf.append(c)
                j += 1
            enc = json.dumps("".join(buf), ensure_ascii=False)
            out.extend(enc)
            where.extend([start] * len(enc))
            i = j + 1
            continue
        if ch == "#" or (ch == "/" and text[i + 1:i + 2] == "/"):
            while i < n and text[i] != "\n":
                i += 1
            continue
        if ch == "/" and text[i + 1:i + 2] == "*":
            e = text.find("*/", i + 2)
            if e < 0:
                fail(i, "a /* comment is never closed with */")
            out.extend(" \n"[c == "\n"] for c in text[i:e + 2])
            where.extend(range(i, e + 2))
            i = e + 2
            continue
        if ch == ",":
            k = i + 1
            while k < n:                        # skip blanks and comments to see what follows the comma
                if text[k].isspace():
                    k += 1
                elif text[k] == "#" or text[k:k + 2] == "//":
                    while k < n and text[k] != "\n":
                        k += 1
                else:
                    break
            if k < n and text[k] in "}]":
                i += 1                          # trailing comma: drop it
                continue
        m = re.match(r"(True|False|None)\b", text[i:i + 5]) if ch in "TFN" else None
        if m:
            w = {"True": "true", "False": "false", "None": "null"}[m.group(1)]
            out.extend(w)
            where.extend([i] * len(w))
            i += len(m.group(1))
            continue
        out.append(ch)
        where.append(i)
        i += 1
    clean = "".join(out)
    if not clean.strip():
        fail(0, "the file is empty")
    try:
        return json.loads(clean, object_pairs_hook=collections.OrderedDict)
    except ValueError as ex:
        pos = getattr(ex, "pos", None)
        msg = getattr(ex, "msg", str(ex))
        why = next((h for k, h in _JSON_HINTS if msg.startswith(k)), msg)
        if pos is None:
            raise ValueError("%s: %s" % (name, why))
        fail(where[pos] if pos < len(where) else n - 1 if n else 0, why)


def hunt_load(path):
    """Read and check a profile. Returns (profile dict with parsed values, [notes]); ValueError when it can't run."""
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            text = f.read()
    except OSError as ex:
        raise ValueError("can't read %s: %s" % (path, ex.strerror or ex))
    raw = lenient_json(text, os.path.basename(path))
    if not isinstance(raw, dict):
        raise ValueError("a hunt profile is a JSON object { ... }")
    bad = [k for k in raw if any(w in k.lower().replace("-", "_") for w in HUNT_FORBIDDEN)]
    if bad:
        raise ValueError("this profile has %s. Hunter only runs visibly, with the PC's owner watching, and always"
                         " shows its plan and report - remove %s to use it" % (
                             ", ".join('"%s"' % k for k in bad), "that field" if len(bad) == 1 else "those fields"))
    notes = ["unknown field \"%s\" is ignored" % k for k in raw if k not in HUNT_KEYS]

    def words(key):
        v = raw.get(key) or []
        if isinstance(v, str):
            v = [v]
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            raise ValueError("%s must be a list of words, e.g. [\"tax\", \"invoice\"]" % key)
        v = [x.strip() for x in v if x.strip()]
        if key in ("name_contains", "text_contains", "types") and v and \
                all(x.lower().lstrip(".") in HUNT_ANY_WORDS for x in v):
            notes.append("%s \"%s\" is read as any (an answer, not a word to look for)" % (key, " ".join(v)))
            return []
        return v
    prof = {"name": str(raw.get("name") or os.path.splitext(os.path.basename(path))[0]), "path": path}
    prof["search_raw"] = words("search")
    if not prof["search_raw"]:
        raise ValueError("search is empty - list the folders to look in, e.g. [\"%USERPROFILE%\\\\Documents\"]")
    prof["search"] = [_expand(p) for p in prof["search_raw"]]
    prof["name_contains"] = [w.lower() for w in words("name_contains")]
    prof["text_contains"] = [w.lower() for w in words("text_contains")]
    prof["exclude"] = [w.lower() for w in words("exclude")]
    kinds, exts = set(), set()
    for t in words("types"):
        low = t.lower()
        if low in HUNT_TYPE_WORDS:
            kinds.add(HUNT_TYPE_WORDS[low])
        elif re.match(r"^\.?[\w\-]{1,12}$", low):
            exts.add("." + low.lstrip("."))
        else:
            raise ValueError("types: %s is not a type or extension (pdf, word, excel, image, video, ..., or jpg)" % t)
    prof["kinds"], prof["exts"] = kinds, exts
    size = raw.get("size") or {}
    if not isinstance(size, dict):
        raise ValueError('size is {"min": "10KB", "max": "50MB"}')
    prof["min"] = prof["max"] = None
    for k in ("min", "max"):
        v = size.get(k)
        if v not in (None, "", 0):
            b = parse_size(str(v)) if not isinstance(v, (int, float)) else int(v)
            if b is None:
                raise ValueError("size %s: %s is not a size (10KB, 5MB, 2GB)" % (k, v))
            prof[k] = b
    mod = raw.get("modified") or {}
    if not isinstance(mod, dict):
        raise ValueError('modified is {"after": "2023-01-01", "before": "2y"}')
    prof["after"] = _hunt_date(mod.get("after"), "modified after")
    prof["before"] = _hunt_date(mod.get("before"), "modified before")
    prof["after_raw"], prof["before_raw"] = str(mod.get("after") or ""), str(mod.get("before") or "")
    if prof["after"] and prof["before"] and prof["before"] - prof["after"] < 86400:
        raise ValueError("modified: changed after %s and before %s leaves no dates in between, so nothing could match"
                         " - change one of them (hunt edit)" % (fd(prof["after"]), fd(prof["before"])))
    prof["include_system"] = bool(raw.get("include_system"))
    act = str(raw.get("action") or "copy").lower()
    if act not in ("copy", "move"):
        raise ValueError("action is \"copy\" (the default) or \"move\"")
    prof["action"] = act
    lay = str(raw.get("layout") or "tree").lower()
    if lay not in ("tree", "flat"):
        raise ValueError("layout is \"tree\" (keep the folder structure, the default) or \"flat\"")
    prof["layout"] = lay
    prof["verify"] = raw.get("verify", True) is not False
    dest = str(raw.get("destination") or "hunts\\results")
    dest = _expand(dest.replace("/", os.sep).replace("\\", os.sep))
    prof["destination"] = os.path.normpath(dest if os.path.isabs(dest) else os.path.join(app_dir(), dest))
    if not (prof["name_contains"] or prof["text_contains"] or kinds or exts or prof["min"] or prof["max"]
            or prof["after"] or prof["before"]):
        raise ValueError("this profile has no filter at all, so it would copy every file - add name_contains,"
                         " types, size or modified")
    return prof, notes


def hunt_filters_text(prof):
    out = []
    if prof["name_contains"]:
        out.append("name has %s" % " or ".join(prof["name_contains"]))
    else:
        out.append("any name")
    if prof["text_contains"]:
        out.append("text has %s" % " and ".join(prof["text_contains"]))
    kinds = sorted(prof["kinds"]) + sorted(prof["exts"])
    out.append(", ".join(kinds) if kinds else "any type")
    if prof["min"] and prof["max"]:
        out.append("%s to %s" % (hs(prof["min"]), hs(prof["max"])))
    elif prof["min"]:
        out.append("over %s" % hs(prof["min"]))
    elif prof["max"]:
        out.append("under %s" % hs(prof["max"]))
    else:
        out.append("any size")
    if prof["after"]:
        out.append("changed after %s" % fd(prof["after"]))
    if prof["before"]:
        out.append("changed before %s" % fd(prof["before"]))
    if not (prof["after"] or prof["before"]):
        out.append("any date")
    if prof["exclude"]:
        out.append("not in folders named %s" % ", ".join(prof["exclude"]))
    return out


def hunt_type_ok(prof, path):
    if not prof["kinds"] and not prof["exts"]:
        return True
    ext = os.path.splitext(path)[1].lower()
    if ext in prof["exts"]:
        return True
    k = doc_kind(path)
    if k and (k in prof["kinds"] or "document" in prof["kinds"]):
        return True
    g = file_group(path)
    return g in prof["kinds"]


def hunt_name_ok(prof, name):
    if not prof["name_contains"]:
        return True
    low = name.lower()
    for w in prof["name_contains"]:
        if any(c in w for c in "*?"):
            if fnmatch.fnmatch(low, w):
                return True
        elif w in low:
            return True
    return False


def hunt_text_ok(prof, path, size):
    """True / False, or None when the file can't be read inside (not a document, protected...)."""
    if not prof["text_contains"]:
        return True
    if not doc_kind(path):
        return False
    text, why = doc_text(path, size)
    if text is None:
        return None
    low = text.lower()
    if all(t in low for t in prof["text_contains"]):
        return True
    if path.lower().endswith(".pdf"):
        sq = re.sub(r"\s+", "", low)
        return all(re.sub(r"\s+", "", t) in sq for t in prof["text_contains"])
    return False


def hunt_search(prof, skip=(), on_progress=None):
    """Walk the profile's folders on disk. Returns (matches [(size, mtime, path, root)], stats dict).
    Links and junctions are not followed; system/app folders are left out unless include_system;
    the destination and dsize's data folder are never searched. Ctrl+C stops (stats['stopped'])."""
    stats = {"files": 0, "folders": 0, "unreadable": 0, "system": 0, "unread_text": 0, "online": 0, "stopped": False,
             "missing": []}
    skip = [os.path.normcase(os.path.abspath(s)).rstrip("\\/") for s in skip if s]
    matches, seen = [], set()

    def skipped(p):
        np = os.path.normcase(p).rstrip("\\/")
        return any(np == s or np.startswith(s + os.sep) for s in skip)
    try:
        for root in prof["search"]:
            if not os.path.isdir(lp(root)):
                stats["missing"].append(root)
                continue
            stack = [root]
            while stack:
                d = stack.pop()
                if skipped(d):
                    continue
                stats["folders"] += 1
                try:
                    it = os.scandir(lp(d))
                except OSError:
                    stats["unreadable"] += 1
                    continue
                with it:
                    for e in it:
                        p = os.path.join(d, e.name)
                        try:
                            if e.is_symlink() or is_link(p):
                                continue
                            if e.is_dir(follow_symlinks=False):
                                if e.name.lower() in prof["exclude"]:
                                    continue
                                if not prof["include_system"] and system_reason(p, is_file=False, deep=False):
                                    stats["system"] += 1
                                    continue
                                stack.append(p)
                                continue
                            if not e.is_file(follow_symlinks=False):
                                continue
                            stats["files"] += 1
                            if on_progress and stats["files"] % 200 == 0:
                                on_progress(stats, len(matches), d)
                            if not hunt_name_ok(prof, e.name) or not hunt_type_ok(prof, e.name):
                                continue
                            st = e.stat(follow_symlinks=False)
                            sz, mt = st.st_size, st.st_mtime
                            if (prof["min"] and sz < prof["min"]) or (prof["max"] and sz > prof["max"]):
                                continue
                            if (prof["after"] and mt < prof["after"]) or (prof["before"] and mt >= prof["before"]):
                                continue
                            if not prof["include_system"] and system_reason(p, is_file=True, deep=False):
                                stats["system"] += 1
                                continue
                            if getattr(st, "st_file_attributes", 0) & CLOUD_ATTRS:
                                stats["online"] += 1          # online-only cloud file: copying would download it
                                continue
                            ok = hunt_text_ok(prof, p, sz)
                            if ok is None:
                                stats["unread_text"] += 1
                                continue
                            if not ok:
                                continue
                            key = os.path.normcase(os.path.abspath(p))
                            if key in seen:
                                continue
                            seen.add(key)
                            matches.append((sz, mt, disp(p), root))
                            if on_progress:
                                on_progress(stats, len(matches), d)
                        except OSError:
                            stats["unreadable"] += 1
    except KeyboardInterrupt:
        stats["stopped"] = True
    return matches, stats


def hunt_target(run_dir, path, root, layout):
    """Where one match goes: tree = <run>\\<drive>\\<folders>\\name (the original structure), flat = side by side."""
    if layout == "flat":
        return run_dir, os.path.basename(path)
    drive, rest = os.path.splitdrive(os.path.dirname(disp(path)))
    parts = [drive.rstrip(":").strip("\\/") or "root"] if drive else []
    parts += [_safe_part(x) for x in re.split(r"[\\/]", rest) if x]
    return os.path.join(run_dir, *parts), os.path.basename(path)


def hunt_report_html(prof, info, rows, stats):
    """hunt_report.html: when, which PC and user, the profile, folders searched, filters, and every file."""
    head = [("When", _esc(time.strftime("%Y-%m-%d %H:%M", time.localtime(info["started"])))),
            ("Computer", _esc(platform.node() or "-")),
            ("User", _esc(os.environ.get("USERNAME") or os.environ.get("USER") or "-")),
            ("Profile", "%s <span class=\"meta\">(%s)</span>" % (_esc(prof["name"]), _esc(prof["path"]))),
            ("Folders searched", "<br>".join(_esc(p) for p in prof["search"])),
            ("Looking for", _esc(" · ".join(hunt_filters_text(prof)))),
            ("Action", "<span class=\"%s\">%s</span>" % ("warn" if prof["action"] == "move" else "ok",
                                                         "MOVE" if prof["action"] == "move" else
                                                         "COPY (the originals were not touched)")),
            ("Destination", _esc(info["run_dir"])),
            ("Checked", "%s files in %s folders" % ("{:,}".format(stats["files"]), "{:,}".format(stats["folders"]))),
            ("Duration", _esc(hms(info["ended"] - info["started"])))]
    if stats.get("stopped"):
        head.append(("Stopped", "<span class=\"warn\">the search was stopped with Ctrl+C before the end</span>"))
    done = [r for r in rows if r[4] in ("copied", "moved", "renamed")]
    body = [h_cards([("Matched", "{:,}".format(len(rows))), ("Done", "{:,}".format(len(done))),
                     ("Size", hs(sum(r[0] for r in done))), ("Failed", "{:,}".format(sum(1 for r in rows if r[4] == "FAILED")))]),
            "<h2>The hunt</h2>", h_kv(head), "<h2>Files</h2>"]
    trs = []
    for i, (sz, mt, src, dst, res, note) in enumerate(rows, 1):
        cls = "err" if res == "FAILED" else "warn" if res in ("not copied", "skipped") else "ok"
        trs.append([i, hs(sz), fd(mt), ("html", "<span class=\"%s\">%s</span>%s" % (
            cls, _esc(res), (" <span class=\"meta\">(%s)</span>" % _esc(note)) if note else "")), src,
            ("html", "&rarr; %s" % _esc(dst)) if dst else ""])
    body.append(h_table(["#", "Size", "Modified", "Result", "Found at", "Copied to"], trs,
                        ["n", "sz", "dt", "", "p", "p"]))
    extra = []
    if stats.get("missing"):
        extra.append("Folders not found: %s" % ", ".join(stats["missing"]))
    for k, what in (("system", "system/app files or folders left out"), ("unreadable", "items could not be read"),
                    ("online", "online-only cloud files skipped (not downloaded)"),
                    ("unread_text", "documents could not be read inside (protected or damaged)")):
        if stats.get(k):
            extra.append("%s %s" % ("{:,}".format(stats[k]), what))
    if extra:
        body.append("<h2>Notes</h2><ul>%s</ul>" % "".join("<li>%s</li>" % _esc(x) for x in extra))
    sub = "%s &middot; %s &middot; run in a visible window with the owner present" % (
        _esc(prof["name"]), _esc(time.strftime("%Y-%m-%d %H:%M", time.localtime(info["started"]))))
    return html_page("Hunt report - %s" % prof["name"], "Hunt: %s" % prof["name"], sub, "".join(body))

# ---------- 1.15: Hunter run and unseal flows (shared by the commands inside dsize and by --hunt / --unseal) ----------
def interactive():
    """Is someone at the keyboard of a visible console? Hunter refuses to run otherwise. Tests replace this."""
    try:
        return sys.stdin.isatty() and sys.stdout.isatty()
    except (AttributeError, ValueError):
        return False


def _outside_profile(p):
    home = os.path.normcase(os.path.abspath(os.path.expanduser("~"))).rstrip("\\/")
    a = os.path.normcase(os.path.abspath(p)).rstrip("\\/")
    return not (a == home or a.startswith(home + os.sep))


def hunt_plan_lines(prof):
    """The plan screen: every folder, every filter, the action and the destination with its free space."""
    lab = lambda t: T.c("meta", "%-10s" % t)
    lines = []
    for i, p in enumerate(prof["search"]):
        tag = ""
        if not os.path.isdir(lp(p)):
            tag = T.c("warn", "  (not found - skipped)")
        elif _outside_profile(p):
            tag = T.c("warn", "  (outside your user folder)")
        lines.append("%s %s%s" % (lab("Searching" if i == 0 else ""), T.c("warn" if tag else "eyes", p), tag))
    filt = hunt_filters_text(prof)
    for i, f in enumerate(filt):
        lines.append("%s %s" % (lab("For" if i == 0 else ""), T.c("eyes", f)))
    if prof["text_contains"]:
        lines.append("%s %s" % (lab(""), T.c("meta", "(reading inside documents makes the search slower)")))
    if prof["action"] == "move":
        lines.append("%s %s" % (lab("Action"), T.c("warn", "MOVE (the originals leave their folders; typed MOVE phrase)")))
    else:
        lines.append("%s %s" % (lab("Action"), T.c("ok", "COPY (the originals are not touched)")))
    free = free_space(prof["destination"])
    lines.append("%s %s%s" % (lab("To"), T.c("eyes", prof["destination"]),
                              T.c("meta", "  (%s free)" % hs(free)) if free is not None else ""))
    lines.append("%s %s" % (lab("Layout"), T.c("meta", "same folders as the originals (tree)" if prof["layout"] == "tree"
                                                else "all side by side (flat)")))
    if not prof["include_system"]:
        lines.append("%s %s" % (lab(""), T.c("meta", "system and program folders are left out")))
    return lines


def show_hunt_plan(prof, notes=()):
    lines = hunt_plan_lines(prof)
    title = "Hunt: %s" % prof["name"]
    if T.unicode and T.color != "none":
        width = min(max([vis_len(l) for l in lines] + [len(title) + 4]) + 2, term_cols() - 4)
        fr = lambda s: T.c("brand.3", s)
        top = fr("┌─ ") + T.c("eyes", title) + fr(" " + "─" * max(width - len(title) - 3, 1) + "┐")
        print("  " + top)
        for l in lines:
            print("  %s %s%s %s" % (fr("│"), fit(l, width - 2), " " * max(width - 2 - vis_len(fit(l, width - 2)), 0), fr("│")))
        print("  " + fr("└" + "─" * width + "┘"))
    else:
        print(title)
        for l in lines:
            print("  " + l)
    for n in notes:
        print("  " + T.c("meta", "Note: " + n))
    print("  " + T.c("meta", "Profile: %s" % prof["path"]))


def hunt_wait(auto=False, seconds=5):
    """The owner says go. Enter starts; anything else (or Esc) cancels. auto: a visible countdown, any key cancels."""
    if auto:
        _drain_keys()
        for left in range(seconds, 0, -1):
            sys.stdout.write("\r  %s Starting in %d%s press any key to cancel. " % (
                T.face("thinking", None, left) or "", left, T.g("ell")))
            sys.stdout.flush()
            t_end = time.time() + 1.0
            while time.time() < t_end:
                if _key_pressed():
                    _drain_keys()
                    print("\n  Cancelled - nothing was searched or copied.")
                    return False
                time.sleep(0.05)
        print()
        return True
    try:
        ans = input("  Press Enter to start, or type n (or Esc) to cancel: ")
    except (EOFError, KeyboardInterrupt):
        ans = "n"
    if ans.strip():
        print("  Cancelled - nothing was searched or copied.")
        return False
    return True


def hunt_run(prof, notes=(), auto=False):
    """Plan screen, the owner's go, search, copy (or move after the typed phrase), report. Returns the result
    rows [(size, mtime, source, destination, result, note)] or None when it did not run."""
    if not interactive():
        print("Hunter runs only in a visible window with someone at the keyboard (the PC's owner, agreeing)."
              " Start it from dsize or dsize-hunt.cmd in a normal window.")
        return None
    show_hunt_plan(prof, notes)
    why = protected_reason(prof["destination"])
    if why and why != "drive root":
        print("%s The destination %s is protected (%s). Choose another destination in the profile."
              % (T.mark("warn"), prof["destination"], why))
        return None
    if not hunt_wait(auto):
        return None
    info = {"started": time.time()}
    stamp = new_stamp("hunt", "moves")
    run_dir = os.path.join(prof["destination"], "%s_%s" % (hunt_slug(prof["name"]), stamp))
    info["run_dir"] = run_dir
    job = Job("searching")
    job.start()

    def prog(stats, nmatch, folder):
        job.set(stats["files"], disp(folder), "%s match%s" % ("{:,}".format(nmatch), "" if nmatch == 1 else "es"))
    try:
        matches, stats = hunt_search(prof, skip=(prof["destination"], data_dir()), on_progress=prog)
    finally:
        job.close()
    total = sum(m[0] for m in matches)
    print("%s %s file%s checked in %s folder%s %s %s match%s (%s)%s" % (
        T.mark("warn" if stats["stopped"] else "done"), "{:,}".format(stats["files"]), "" if stats["files"] == 1 else "s",
        "{:,}".format(stats["folders"]), "" if stats["folders"] == 1 else "s",
        T.g("dot"), "{:,}".format(len(matches)), "" if len(matches) == 1 else "es", hs(total),
        "  - stopped with Ctrl+C" if stats["stopped"] else ""))
    for k, what in (("missing", "folder(s) not found"), ("system", "system/app items left out"),
                    ("unreadable", "items unreadable"), ("online", "online-only cloud files skipped"),
                    ("unread_text", "documents unreadable inside")):
        v = len(stats[k]) if k == "missing" else stats[k]
        if v:
            print("  %s" % T.c("meta", "%s %s" % ("{:,}".format(v), what)))
    rows = []
    move = prof["action"] == "move"
    matches.sort(key=lambda m: m[2].lower())
    if matches and move:
        rows = _hunt_move_confirm(prof, matches)
        if rows is None:
            rows = [(sz, mt, p, "", "not copied", "move cancelled") for sz, mt, p, _ in matches]
            matches = []
    free = free_space(prof["destination"])
    if matches and free is not None and total * 1.01 > free and not move:
        print("%s Not enough free space at %s: needs %s, %s free. Nothing was copied."
              % (T.mark("warn"), prof["destination"], hs(total * 1.01), hs(free)))
        rows = [(sz, mt, p, "", "not copied", "not enough free space") for sz, mt, p, _ in matches]
        matches = []
    try:
        os.makedirs(lp(run_dir), exist_ok=True)
    except OSError as ex:
        print("%s Could not make %s: %s" % (T.mark("error"), run_dir, ex))
        return None
    if matches:
        rows += _hunt_copy(prof, matches, run_dir, stamp, move)
    info["ended"] = time.time()
    manifest = os.path.join(data_dir(), "hunt_%s.csv" % stamp)
    with open(manifest, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["source", "destination", "size_bytes", "result", "note"])
        for sz, mt, src, dst, res, note in rows:
            w.writerow([src, dst, sz, res, note])
    rep = os.path.join(run_dir, "hunt_report.html")
    with open(lp(rep), "w", encoding="utf-8") as f:
        f.write(hunt_report_html(prof, info, rows, stats))
    log_action("hunt", sum(r[0] for r in rows if r[4] in ("copied", "moved", "renamed")), prof["path"],
               "%d matched, report %s" % (len(rows), rep))
    done = [r for r in rows if r[4] in ("copied", "moved", "renamed")]
    failed = sum(1 for r in rows if r[4] == "FAILED")
    state = "warn" if failed or stats["stopped"] or len(done) < len(rows) else "done"
    print("%s %d file%s %s %s %s%s" % (T.mark(state), len(done), "" if len(done) == 1 else "s",
                                        "moved" if move else "copied", T.g("dot"), hs(sum(r[0] for r in done)),
                                        ("  (%d failed)" % failed) if failed else ""))
    err = open_report(rep)
    print("  %s %s" % ("Report:" if err else "Report opened in your browser:", rep))
    print("  " + T.c("meta", "List: %s" % manifest))
    return rows


def _hunt_move_confirm(prof, matches):
    """Move needs the typed MOVE phrase, also with --auto. Returns [] to go ahead, None when cancelled."""
    print("%sMove %d file%s (%s) out of their folders into %s:%s" % (
        C["danger"], len(matches), "" if len(matches) == 1 else "s", hs(sum(m[0] for m in matches)),
        prof["destination"], C["x"]))
    for i, (sz, mt, p, _) in enumerate(matches[:30], 1):
        print("  %s  %s %s" % (T.num(i), T.size(hs(sz)), p))
    if len(matches) > 30:
        print("  ... and %d more (all of them are in the report afterwards)" % (len(matches) - 30))
    phrase = "MOVE %d" % len(matches)
    try:
        ans = input("%sType  %s  to go ahead (anything else cancels): %s" % (C["danger"], phrase, C["x"]))
    except (EOFError, KeyboardInterrupt):
        ans = ""
    if ans.strip() != phrase:
        print("Cancelled - nothing was moved.")
        return None
    return []


def _hunt_copy(prof, matches, run_dir, stamp, move):
    rows, moved = [], []
    total = sum(m[0] for m in matches)
    job = Carry("moving" if move else "copying", len(matches), total)
    job.start()
    stopped = False
    try:
        for i, (sz, mt, p, root) in enumerate(matches, 1):
            job.item(i, os.path.basename(p))
            folder, name = hunt_target(run_dir, p, root, prof["layout"])
            res, note, final = "FAILED", "", ""
            try:
                os.makedirs(lp(folder), exist_ok=True)
                final = unique_path(folder, name)
                if move:
                    why = protected_reason(p)
                    st = os.lstat(lp(p))
                    if why:
                        res, note, final = "skipped", "protected (%s)" % why, ""
                    elif is_read_only(st):
                        res, note, final = "skipped", "read-only - left where it is", ""
                    elif same_volume(p, folder):
                        os.rename(lp(p), lp(final))
                        job.add_bytes(sz)
                        res = "moved"
                    else:
                        copy_verified(p, final, fast=not prof["verify"], on_bytes=job.add_bytes)
                        os.remove(lp(p))
                        res = "moved"
                    if res == "moved":
                        moved.append((p, final, sz))
                else:
                    copy_verified(p, final, fast=not prof["verify"], on_bytes=job.add_bytes)
                    res = "copied"
                if res in ("copied", "moved") and os.path.basename(final) != name:
                    note = "arrived as %s" % os.path.basename(final)
            except KeyboardInterrupt:
                stopped = True
                rows.append((sz, mt, p, "", "not copied", "stopped with Ctrl+C"))
                break
            except (OSError, CopyFailed) as ex:
                res, note, final = "FAILED", str(ex) + busy_note(ex, p), ""
            rows.append((sz, mt, p, final, res, note))
            if res == "moved":
                hist_add("move", p, final, "file", sz)
            elif res == "copied":
                hist_add("copy", p, final, "file", sz, mt=hist_mtime(final))
            log_action("hunt-move" if move else "hunt-copy", sz, p, "%s -> %s%s" % (res, final or "-",
                                                                                    " (%s)" % note if note else ""))
            job.say("  %s  %s" % (T.c("error" if res == "FAILED" else "warn" if res == "skipped" else "ok", "%-8s" % res),
                                  p + (T.c("meta", "  (%s)" % note) if note else "")))
    finally:
        job.close()
    if stopped:
        done = set(r[2] for r in rows)
        rows += [(sz, mt, p, "", "not copied", "stopped with Ctrl+C") for sz, mt, p, _ in matches if p not in done]
        print("  Stopped with Ctrl+C: the half-written copy was removed; everything listed above is complete.")
    if moved:
        with open(os.path.join(data_dir(), "moves_%s.csv" % stamp), "w", newline="", encoding="utf-8-sig") as f:
            mw = csv.writer(f)
            mw.writerow(["original", "moved_to", "size_bytes", "type"])
            for p, final, sz in moved:
                mw.writerow([p, final, sz, "file"])
        print("  " + T.hint("Undo the move with:  restore %s" % stamp))
    return rows


def hunt_cli(word, auto=False):
    """dsize --hunt <profile> [--auto] (dsize-hunt.cmd). No profile: list them and ask."""
    hist_begin("hunt %s" % (word or ""))
    profs = hunt_profiles()
    path = hunt_find(word) if word else None
    if not path:
        if word:
            print("No hunt profile called %s." % word)
        if not profs:
            print("No hunt profiles yet. Inside dsize:  hunt new profile <name>  makes one by asking a few questions (saved in %s)." % hunt_dirs()[0])
            return
        print("Hunt profiles:")
        keys = list(profs)
        for i, k in enumerate(keys, 1):
            print("  %s  %s" % (T.num(i), k))
        try:
            ans = input("Run which?  number or name (Enter = cancel): ").strip()
        except (EOFError, KeyboardInterrupt):
            return
        if not ans:
            return
        path = profs[keys[int(ans) - 1]] if ans.isdigit() and 0 < int(ans) <= len(keys) else hunt_find(ans)
        if not path:
            print("No hunt profile called %s." % ans)
            return
    try:
        prof, notes = hunt_load(path)
    except ValueError as ex:
        print("%s %s" % (T.mark("warn"), ex))
        return
    hunt_run(prof, notes, auto=auto)


def unseal_flow(path, dest_parent=None, list_only=False, mode=None):
    """Ask the passphrase (3 tries), then list or unpack with the cracking-seal animation. Returns the result dict
    or None. Used by unseal inside dsize and by a .dee double-click (--unseal)."""
    try:
        with open(lp(path), "rb") as f:
            info, _ = read_dee_header(f)
    except OSError as ex:
        print("Can't open %s: %s" % (path, ex))
        return None
    except DeeError as ex:
        print("%s %s: %s." % (T.mark("warn"), path, ex))
        return None
    size = os.path.getsize(lp(path))
    if not list_only:
        dest_parent = dest_parent or os.path.dirname(os.path.abspath(path))
        why = protected_reason(dest_parent)
        if why and why != "drive root":
            print("Refusing: %s is protected (%s). Add  to <folder>." % (dest_parent, why))
            return None
        try:
            os.makedirs(lp(dest_parent), exist_ok=True)
        except OSError as ex:
            print("Could not make %s: %s" % (dest_parent, ex))
            return None
    print("%s %s  (%s, sealed with dsize format %d)" % (T.c("error", T.g("seal")), path, hs(size), info["version"]))

    def space(nbytes):
        free = free_space(dest_parent)
        if free is not None and nbytes * 1.01 > free:
            raise DeeError("not enough free space at %s: needs %s, %s free" % (dest_parent, hs(nbytes * 1.01), hs(free)))
    for attempt in range(3):
        try:
            pw = ask_secret("Passphrase (hidden while you type; Enter on its own cancels): ")
        except (EOFError, KeyboardInterrupt):
            pw = ""
        if not pw:
            print("Cancelled - nothing was written.")
            return None
        job = Stamp("list" if list_only else (mode or "unseal"), size)
        job.start()
        try:
            res = unseal_read(path, pw, dest_parent, list_only=list_only, on_bytes=job.add,
                              on_file=lambda n: job.item(n.split("/")[-1]), check_space=None if list_only else space)
        except DeeWrongPass:
            job.close()
            print("%s Wrong passphrase, or this file was changed. Nothing was written.%s" % (
                T.mark("warn"), "" if attempt == 2 else " Try again."))
            continue
        except DeeDamaged as ex:
            job.close()
            where = (" at %.0f%%" % (ex.frac * 100)) if ex.frac is not None else ""
            print("%s %s is damaged%s: %s. Nothing was written." % (T.mark("error"), os.path.basename(path), where, ex))
            log_action("unseal", size, path, "damaged: %s" % ex)
            return None
        except DeeError as ex:
            job.close()
            print("%s %s. Nothing was written." % (T.mark("warn"), str(ex)[:1].upper() + str(ex)[1:]))
            return None
        except KeyboardInterrupt:
            job.close()
            print("\n(cancelled - nothing was written)")
            return None
        except OSError as ex:
            job.close()
            print("%s %s. Nothing was written." % (T.mark("error"), ex))
            return None
        job.close()
        n = len(res["files"])
        if list_only:
            print("%s %s holds %s file%s in %s folder%s, %s  %s every piece checks out" % (
                T.mark("done"), os.path.basename(path), "{:,}".format(n), "" if n == 1 else "s",
                "{:,}".format(res["folders"]), "" if res["folders"] == 1 else "s", hs(res["bytes"]), T.g("dot")))
        elif mode != "unlock":
            print("%s unsealed %s %s file%s (%s) to %s" % (T.mark("done"), T.c("meta", T.g("cracked")), "{:,}".format(n),
                                                           "" if n == 1 else "s", hs(res["bytes"]), res["dest"]))
            log_action("unseal", res["bytes"], path, "ok -> %s" % res["dest"])
            if res.get("dest"):
                hist_add("make", path, res["dest"], "folder", res["bytes"], what="unsealed folder")
        if res["refused"]:
            print("  %s" % T.c("warn", "%d entr%s refused for safety (links, devices or names pointing outside):"
                               % (len(res["refused"]), "y" if len(res["refused"]) == 1 else "ies")))
            for name, why in res["refused"][:10]:
                print("    %s - %s" % (name, why))
        if res["renamed"]:
            print("  %s" % T.c("meta", "%d file%s arrived as 'name (2)' because Windows sees the names as the same."
                               % (res["renamed"], "" if res["renamed"] == 1 else "s")))
        return res
    return None


def cli_unseal(path):
    """A .dee double-click (registered with  seal register): unseal next to the file, show it, wait for Enter."""
    path = os.path.abspath(path)
    hist_begin("unseal %s" % path)
    print("dsize %s %s unseal" % (VERSION, T.g("dot")))
    if not os.path.isfile(lp(path)):
        print("%s is not there." % path)
    else:
        res = unseal_flow(path)
        if res and res.get("dest"):
            explorer_select(res["dest"])
    try:
        input("\nPress Enter to close. ")
    except (EOFError, KeyboardInterrupt):
        pass


# ---------------------------------------------------------------------------------------------------------------
# 1.17 "tidy" (Chokepoint Labs, 2026-12-12): one history of every file operation with undo, rename for many items with
# rules, tweak (dates and attributes), safepoint (Windows restore points, opt-in), lock / unlock (a folder that
# keeps its name, its contents sealed in one .dee) and longpaths.

HIST_STATE = {"batch": None, "cmd": "", "undo_of": None}
HIST_MAX = 4 << 20                      # history.jsonl is trimmed to its newer half past 4 MB
UNDO_OPS = ("rename", "move", "copy", "make", "recycle", "mkdir", "rmdir", "link", "binrestore", "attr")
HIST_WORDS = {"rename": "renamed", "move": "moved", "copy": "copied", "make": "made", "recycle": "to the Recycle Bin",
              "perma": "deleted permanently", "mkdir": "new folder", "rmdir": "empty folder removed",
              "link": "link made", "unlink": "link removed", "binrestore": "back from the Recycle Bin",
              "binperma": "deleted from the Recycle Bin", "attr": "changed", "lock": "locked", "unlock": "unlocked"}
NO_UNDO = {"perma": "deleted permanently", "binperma": "deleted from the Recycle Bin for good",
           "unlink": "bridge it again to make the link", "lock": "use  unlock  with the passphrase",
           "unlock": "use  lock  to lock it again"}


def hist_file():
    return os.path.join(data_dir(), "history.jsonl")


def hist_begin(line):
    """A new command line: its file operations become one batch (made when the first one is written)."""
    HIST_STATE.update(batch=None, cmd=(line or "").strip()[:300], undo_of=None)


def hist_mtime(p):
    try:
        return round(os.lstat(lp(p)).st_mtime, 3)
    except OSError:
        return None


def hist_add(op, src="", dst="", t="", size=0, **extra):
    """1.17: one step of a file operation, written at once (a crash or Ctrl+C keeps what was done)."""
    if HIST_STATE["batch"] is None:
        HIST_STATE["batch"] = "%s_%s" % (time.strftime("%Y%m%d_%H%M%S"),
                                         base64.b32encode(os.urandom(5)).decode().lower()[:4])
    rec = {"b": HIST_STATE["batch"], "t": round(time.time(), 3), "cmd": HIST_STATE["cmd"], "op": op,
           "src": src or "", "dst": dst or "", "type": t or "", "size": int(size or 0)}
    if HIST_STATE.get("undo_of"):
        rec["undo_of"] = HIST_STATE["undo_of"]
    rec.update(dict((k, v) for k, v in extra.items() if v is not None))
    try:
        fn = hist_file()
        with open(fn, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        if os.path.getsize(fn) > HIST_MAX:
            hist_trim(fn)
    except (OSError, TypeError, ValueError):
        pass


def hist_trim(fn):
    """Keep the newer half of the history, cut where a batch starts."""
    with open(fn, encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()
    i = len(lines) // 2
    def bid(line):
        m = re.match(r'^\{"b": "([^"]+)"', line)
        return m.group(1) if m else None
    while 0 < i < len(lines) and bid(lines[i]) == bid(lines[i - 1]):
        i += 1
    tmp = fn + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(lines[i:]) + "\n")
    os.replace(tmp, fn)


def hist_mark(batch, how, by):
    """A batch was undone ('all' or 'partly') by the batch `by`."""
    try:
        with open(hist_file(), "a", encoding="utf-8") as f:
            f.write(json.dumps({"b": batch, "t": round(time.time(), 3), "op": "undone", "how": how, "by": by}) + "\n")
    except OSError:
        pass


def hist_load():
    """Every batch, oldest first: {id, t, cmd, ops, undo_of, undone ('all'/'partly'/None)}."""
    batches, marks = collections.OrderedDict(), {}
    try:
        with open(hist_file(), encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    for line in lines:
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if not isinstance(r, dict) or not r.get("b") or not r.get("op"):
            continue
        if r["op"] == "undone":
            marks[r["b"]] = r.get("how") or "all"
            continue
        b = batches.get(r["b"])
        if b is None:
            b = batches[r["b"]] = {"id": r["b"], "t": r.get("t") or 0, "cmd": r.get("cmd") or "", "ops": [],
                                   "undo_of": r.get("undo_of")}
        b["ops"].append(r)
    out = list(batches.values())
    for b in out:
        b["undone"] = marks.get(b["id"])
    return out


def hist_can_undo(b):
    return any(o["op"] in UNDO_OPS for o in b["ops"])


def hist_summary(b):
    """'3 renamed, 1 to the Recycle Bin' for a batch."""
    n = collections.Counter(o["op"] for o in b["ops"])
    return ", ".join("%d %s" % (k, HIST_WORDS.get(op, op)) for op, k in n.most_common())


# ---------- rename: many items, rules, two passes ----------
RENAME_RULES = ("replace", "remove", "regex", "prefix", "suffix", "number", "upper", "lower", "title", "ext", "tidy")
RENAME_FIELDS = ("name", "n", "date", "taken", "exif_date", "year", "artist", "title", "album", "folder", "ext")


def rename_tokens(text):
    """[(text, quoted)]: words, or "quoted text" (may be empty, may hold spaces)."""
    return [(m.group(1), True) if m.group(1) is not None else (m.group(2), False)
            for m in re.finditer(r'"([^"]*)"|(\S+)', text)]


def parse_rename_rules(toks):
    """[(text, quoted)] -> (rules, error). Rules: (kind, args...). A word with { } (and the words after it up to
    the next rule word) is a template; plain words that are not rules make a literal name ('lit')."""
    rules, i = [], 0

    def arg(k):
        if i + k >= len(toks):
            return None
        return toks[i + k][0]
    while i < len(toks):
        w, q = toks[i]
        kw = w.lower() if not q else ""
        if kw in ("replace", "regex"):
            a, b = arg(1), arg(2)
            if a is None or b is None:
                return None, '%s needs two parts:  %s "old" "new"   (use "" for nothing)' % (kw, kw)
            if kw == "regex":
                try:
                    re.compile(a)
                except re.error as ex:
                    return None, "the regex %s doesn't work: %s" % (a, ex)
            rules.append((kw, a, b))
            i += 3
        elif kw in ("remove", "prefix", "suffix"):
            a = arg(1)
            if a is None or a == "":
                return None, '%s needs the text:  %s "text"' % (kw, kw)
            rules.append((kw, a))
            i += 2
        elif kw == "number":
            start, step, front, width, j = 1, 1, False, 0, i + 1
            while j < len(toks) and not toks[j][1]:
                x = toks[j][0].lower()
                if re.match(r"^\d+$", x) and j == i + 1:
                    start, width = int(x), len(x) if x.startswith("0") and len(x) > 1 else 0
                elif x == "step" and j + 1 < len(toks) and re.match(r"^\d+$", toks[j + 1][0]):
                    step = max(1, int(toks[j + 1][0]))
                    j += 1
                elif x in ("front", "first", "before"):
                    front = True
                else:
                    break
                j += 1
            rules.append(("number", start, step, front, width))
            i = j
        elif kw in ("upper", "lower", "title", "tidy"):
            rules.append((kw,))
            i += 1
        elif kw == "ext":
            a = arg(1)
            if a is None:
                return None, "ext needs:  ext lower | ext upper | ext .jpg | ext none"
            rules.append(("ext", a))
            i += 2
        else:
            j, words = i, []
            while j < len(toks) and (toks[j][1] or toks[j][0].lower() not in RENAME_RULES):
                words.append(toks[j][0])
                j += 1
            text = " ".join(words)
            if "{" in text:
                bad = [f for f in re.findall(r"\{(\w+)(?::[^}]*)?\}", text) if f.lower() not in RENAME_FIELDS]
                if bad:
                    return None, "unknown field {%s} - use %s" % (bad[0], " ".join("{%s}" % f for f in RENAME_FIELDS))
                rules.append(("template", text))
            else:
                rules.append(("lit", text))
            i = j
    return rules, None


def _date_fmt(t, spec):
    spec = spec or "yyyy-mm-dd"
    tm = time.localtime(t)
    vals = {"yyyy": "%04d" % tm.tm_year, "yy": "%02d" % (tm.tm_year % 100), "mm": "%02d" % tm.tm_mon,
            "dd": "%02d" % tm.tm_mday, "hh": "%02d" % tm.tm_hour, "nn": "%02d" % tm.tm_min, "ss": "%02d" % tm.tm_sec}
    return re.sub(r"yyyy|yy|mm|dd|hh|nn|ss", lambda m: vals[m.group(0)], spec)


def taken_time(text):
    """'2019-07-14 10:22' (meta date_taken) -> epoch seconds, or None."""
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})(?: (\d{2}):(\d{2}))?", str(text or ""))
    if not m:
        return None
    y, mo, d, h, mi = [int(x) if x else 0 for x in m.groups()]
    try:
        return time.mktime((y, mo, d, h, mi, 0, 0, 0, -1))
    except (OverflowError, ValueError):
        return None


DATE_IN_NAME = re.compile(r"(?<!\d)((?:19|20)\d{2})[-_.]?(0[1-9]|1[0-2])[-_.]?(0[1-9]|[12]\d|3[01])"
                          r"(?:[ _T-]?([01]\d|2[0-3])[-_.:h]?([0-5]\d)(?:[-_.:m]?([0-5]\d))?)?(?!\d)")


def date_from_name(name):
    """IMG_20231225_143000.jpg, 2023-12-25 party.mp4 ... -> epoch seconds (local time), or None."""
    m = DATE_IN_NAME.search(name)
    if not m:
        return None
    y, mo, d, h, mi, s = [int(x) if x else 0 for x in m.groups()]
    try:
        return time.mktime((y, mo, d, h, mi, s, 0, 0, -1))
    except (OverflowError, ValueError):
        return None


TIDY_RES = (re.compile(r"\s+-\s+copy(\s*\(\d+\))?$", re.I), re.compile(r"\s*\(\d+\)$"), re.compile(r"^copy of\s+", re.I),
            re.compile(r"\s+copy$", re.I))


def tidy_stem(stem):
    s = "".join(ch for ch in stem if ch not in BAD_NAME_CHARS and ord(ch) >= 32)
    for _ in range(3):
        for rx in TIDY_RES:
            s = rx.sub("", s)
    s = re.sub(r"\s{2,}", " ", s).strip().rstrip(". ")
    return s or stem


def _title_case(s):
    return re.sub(r"(^|[\s_\-(\[])([a-z])", lambda m: m.group(1) + m.group(2).upper(), s.lower())


def rename_apply(rules, t, name, i, count, look):
    """New name for one item. look(field) -> value or None (metadata, dates). Returns (new name, notes, problem)."""
    if t == "file":
        stem, ext = os.path.splitext(name)
    else:
        stem, ext = name, ""
    notes = []
    nums = [r for r in rules if r[0] == "number"]
    start, step, width = (nums[0][1], nums[0][2], nums[0][4]) if nums else (1, 1, 0)
    last = start + step * (count - 1)
    n = start + step * i
    width = width or len(str(last))
    for r in rules:
        k = r[0]
        if k == "replace":
            stem = re.sub(re.escape(r[1]), lambda m: r[2], stem, flags=re.I) if r[1] else stem
        elif k == "remove":
            stem = re.sub(re.escape(r[1]), "", stem, flags=re.I)
        elif k == "regex":
            try:
                whole = re.fullmatch(r[1], stem)          # ".*" means the whole name once, not twice
                stem = whole.expand(r[2]) if whole else re.sub(r[1], r[2], stem)
            except (re.error, IndexError) as ex:
                return None, notes, "the regex replacement doesn't work: %s" % ex
        elif k == "prefix":
            stem = r[1] + stem
        elif k == "suffix":
            stem = stem + r[1]
        elif k == "number":
            num = str(n).zfill(width)
            stem = (num + " " + stem) if r[3] else (stem + " " + num)
        elif k == "upper":
            stem = stem.upper()
        elif k == "lower":
            stem = stem.lower()
        elif k == "title":
            stem = _title_case(stem)
        elif k == "tidy":
            stem = tidy_stem(stem)
        elif k == "ext":
            if t != "file":
                continue
            v = r[1].lower()
            ext = ext.lower() if v == "lower" else ext.upper() if v == "upper" else "" if v in ("none", "") else \
                ("." + r[1].lstrip("."))
        elif k in ("template", "lit"):
            text = r[1]
            if k == "lit":
                if count == 1:
                    if t == "file" and os.path.splitext(text)[1] and len(rules) == 1:
                        return text, notes, None          # a whole new name, extension included
                    stem = text
                    continue
                text = text + " {n}"                      # many items, one name: numbered so the names differ
            problem = []

            def field(m):
                f, spec = m.group(1).lower(), m.group(2)
                if f == "name":
                    return stem
                if f == "n":
                    return str(n).zfill(int(spec)) if spec and spec.isdigit() else str(n).zfill(width)
                if f == "ext":
                    return ext.lstrip(".")
                if f == "folder":
                    return look("folder") or ""
                if f == "date":
                    return _date_fmt(look("mtime"), spec)
                if f in ("taken", "exif_date"):
                    tt = taken_time(look("date_taken"))
                    if tt is None:
                        notes.append("no taken date: modified date used")
                        tt = look("mtime")
                    return _date_fmt(tt, spec)
                if f == "year":
                    tt = taken_time(look("date_taken"))
                    y = look("year")
                    if tt is not None:
                        return time.strftime("%Y", time.localtime(tt))
                    if y:
                        return str(y)[:4]
                    notes.append("no year tag: modified year used")
                    return time.strftime("%Y", time.localtime(look("mtime")))
                v = look(f)
                if not v:
                    problem.append("no %s tag" % f)
                    return ""
                return "".join("_" if ch in BAD_NAME_CHARS or ord(ch) < 32 else ch for ch in str(v)).strip()
            stem = re.sub(r"\{(\w+)(?::([^}]*))?\}", field, text)
            if problem:
                return None, notes, problem[0]
    return stem + ext, notes, None


def rename_pairs(pairs):
    """Rename [(old path, new path)] in two passes through temporary names in the same folder, so swaps
    (a -> b, b -> a) and case-only changes work. Nothing is overwritten. Returns (done [(old, new)],
    failed [(old, error)])."""
    tag = base64.b32encode(os.urandom(5)).decode().lower()[:6]
    staged, failed, done = [], [], []
    for k, (old, new) in enumerate(pairs):
        tmp = os.path.join(os.path.dirname(old.rstrip("\\/")), ".dsize-ren-%s-%d.tmp" % (tag, k))
        try:
            os.rename(lp(old), lp(tmp))
            staged.append((old, new, tmp))
        except OSError as ex:
            failed.append((old, str(ex)))
    for old, new, tmp in staged:
        try:
            if os.path.lexists(lp(new)):
                raise OSError("something called %s is there now - nothing is overwritten" % os.path.basename(new))
            os.rename(lp(tmp), lp(new))
            done.append((old, new))
        except OSError as ex:
            back = ""
            try:
                if os.path.lexists(lp(old)):
                    raise OSError("the old name is taken too")
                os.rename(lp(tmp), lp(old))
            except OSError as ex2:
                back = "; it is now called %s (%s)" % (os.path.basename(tmp), ex2)
            failed.append((old, str(ex) + back))
    return done, failed


_lp_on = None


def longpaths_enabled():
    """Windows' long path support (LongPathsEnabled). Other systems have no 260-character limit."""
    global _lp_on
    if not IS_WIN:
        return True
    if _lp_on is None:
        _lp_on = False
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\FileSystem") as k:
                _lp_on = winreg.QueryValueEx(k, "LongPathsEnabled")[0] == 1
        except OSError:
            pass
    return _lp_on


LONG_PATH = 259


def path_trouble(path, name):
    """Why a path or name breaks other programs (long path, trailing space/dot, reserved or bad name), or None."""
    full = disp(path)
    if len(full) > LONG_PATH:
        return "path is %d characters (over 260)" % len(full)
    why = name_problem(name)
    if why:
        return why.replace("Windows does not allow a name that ends in a space or a dot", "name ends in a space or a dot")
    return None


# ---------- tweak: dates and attributes ----------
ATTR_HIDDEN = 0x2


def get_attrs(p):
    st = os.lstat(lp(p))
    fa = getattr(st, "st_file_attributes", None)
    ro = bool(fa & ATTR_READONLY) if fa is not None else not (st.st_mode & stat.S_IWUSR)
    hidden = bool(fa & ATTR_HIDDEN) if fa is not None else os.path.basename(p.rstrip("\\/")).startswith(".")
    return {"mtime": st.st_mtime, "ro": ro, "hidden": hidden}


def _win_attr(p, bit, on):
    import ctypes
    k = ctypes.windll.kernel32
    k.GetFileAttributesW.restype = ctypes.c_uint32
    a = k.GetFileAttributesW(lp(p))
    if a == 0xFFFFFFFF:
        raise OSError("can't read the attributes of %s" % p)
    a = (a | bit) if on else (a & ~bit)
    if a == 0:
        a = 0x80                                   # FILE_ATTRIBUTE_NORMAL
    if not k.SetFileAttributesW(lp(p), a & 0xFFFFFFFF):
        raise OSError("Windows refused to change the attributes of %s" % p)


def set_attrs(p, want):
    """Apply {'mtime', 'ro', 'hidden'} (only the keys given). Read-only is lifted first so the date can change."""
    now = get_attrs(p)
    if want.get("ro") is False or ("mtime" in want and now["ro"]):
        if IS_WIN:
            _win_attr(p, ATTR_READONLY, False)
        else:
            os.chmod(lp(p), os.lstat(lp(p)).st_mode | stat.S_IWUSR)
    if "mtime" in want:
        st = os.stat(lp(p))
        os.utime(lp(p), (st.st_atime, want["mtime"]))
    ro = want.get("ro", now["ro"])
    if ro:
        if IS_WIN:
            _win_attr(p, ATTR_READONLY, True)
        else:
            os.chmod(lp(p), os.lstat(lp(p)).st_mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))
    if "hidden" in want and want["hidden"] != now["hidden"]:
        if not IS_WIN:
            raise OSError("hidden is a Windows attribute")
        _win_attr(p, ATTR_HIDDEN, want["hidden"])


# ---------- safepoint: Windows System Restore points (opt-in, never changes Windows settings) ----------
SR_BEGIN, SR_END, SR_MODIFY_SETTINGS = 100, 101, 12


def sr_create(description):
    """Ask Windows for a restore point. Returns (ok, status code, sequence number)."""
    import ctypes
    from ctypes import wintypes

    class RESTOREPOINTINFOW(ctypes.Structure):
        _pack_ = 1
        _fields_ = [("dwEventType", wintypes.DWORD), ("dwRestorePtType", wintypes.DWORD),
                    ("llSequenceNumber", ctypes.c_int64), ("szDescription", ctypes.c_wchar * 256)]

    class STATEMGRSTATUS(ctypes.Structure):
        _pack_ = 1
        _fields_ = [("nStatus", wintypes.DWORD), ("llSequenceNumber", ctypes.c_int64)]
    try:                                             # System Restore calls back into the caller over COM
        ole = ctypes.windll.ole32
        ole.CoInitializeEx(None, 0)
        ole.CoInitializeSecurity(None, -1, None, None, 6, 2, None, 0, None)
    except Exception:
        pass
    fn = ctypes.WinDLL("srclient.dll").SRSetRestorePointW
    fn.argtypes = [ctypes.POINTER(RESTOREPOINTINFOW), ctypes.POINTER(STATEMGRSTATUS)]
    fn.restype = wintypes.BOOL
    info, st = RESTOREPOINTINFOW(), STATEMGRSTATUS()
    info.dwEventType, info.dwRestorePtType, info.llSequenceNumber = SR_BEGIN, SR_MODIFY_SETTINGS, 0
    info.szDescription = description[:255]
    if not fn(ctypes.byref(info), ctypes.byref(st)):
        return False, st.nStatus, 0
    seq = st.llSequenceNumber
    info.dwEventType, info.llSequenceNumber = SR_END, seq
    fn(ctypes.byref(info), ctypes.byref(st))
    return True, 0, seq


def sr_list():
    """[(sequence, description, epoch seconds)] oldest first from Windows' own list, or None when it can't be read
    (needs Administrator rights)."""
    if not IS_WIN:
        return None
    import calendar
    import subprocess
    ps = ("Get-ComputerRestorePoint | ForEach-Object { '{0}|{1}|{2}' -f $_.SequenceNumber, $_.CreationTime,"
          " $_.Description }")
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True,
                             text=True, timeout=60, creationflags=0x08000000).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    got = []
    for line in (out or "").splitlines():
        parts = line.strip().split("|", 2)
        if len(parts) != 3 or not parts[0].isdigit():
            continue
        m = re.match(r"^(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})", parts[1])
        when = None
        if m:
            try:
                when = calendar.timegm(tuple(int(x) for x in m.groups()) + (0, 0, 0))
            except (OverflowError, ValueError):
                when = None
        got.append((int(parts[0]), parts[2], when))
    return sorted(got)


SR_STATUS = {1058: "System Restore is turned off on this PC",
             5: "Windows refused: dsize needs to run as Administrator",
             1060: "the System Restore service is not installed (Windows Server or a trimmed Windows)",
             112: "the drive has too little free space for a restore point",
             1450: "Windows is short of resources - try again in a minute"}


def safepoint_make(description):
    """Make (or find Windows' reuse of) a restore point. Returns (ok, message lines)."""
    if not IS_WIN:
        return False, ["Restore points are a Windows feature."]
    if not is_elevated():
        return False, ["safepoint needs Administrator rights: type  admin  to open dsize as Administrator, then"
                       " safepoint there."]
    before = sr_list()
    try:
        ok, status, seq = sr_create(description)
    except (OSError, AttributeError) as ex:
        return False, ["Windows could not make a restore point: %s" % ex]
    if not ok:
        why = SR_STATUS.get(status, "Windows error %d" % status)
        lines = ["No restore point: %s." % why]
        if status == 1058:
            lines.append("dsize does not switch it on. To do that yourself:  safepoint settings  (System Protection,"
                         " pick C:, Configure, Turn on).")
        return False, lines
    old = dict((s, (d, w)) for s, d, w in (before or []))
    if seq in old:
        d, w = old[seq]
        hrs = (time.time() - w) / 3600.0 if w else None
        ago = "" if hrs is None else " from %s ago" % ("%d hour%s" % (round(hrs), "" if round(hrs) == 1 else "s")
                                                      if hrs < 48 else age_words(hrs * 3600))
        return True, ["Windows used the restore point%s (%s) instead of making a new one: it makes at most one a day."
                      % (ago, d or "no description"), "That point still covers this change. Number %d." % seq]
    if before is None:
        return True, ["Windows reported restore point number %d." % seq,
                      "dsize could not read the list of restore points to check whether Windows reused one from the"
                      " last 24 hours (it makes at most one a day)."]
    return True, ["Restore point made: number %d, \"%s\"." % (seq, description)]


# ---------- lock / unlock: a folder that keeps its name, its contents sealed in one .dee ----------
LOCK_NAME = "LOCKED by dsize.dee"
LOCK_TXT = "HOW TO UNLOCK.txt"
LOCK_VERB = "dsize.unlock"


def lock_file(folder):
    p = os.path.join(folder, LOCK_NAME)
    return p if os.path.isfile(lp(p)) else None


def lock_text(folder, hint):
    return "\r\n".join([
        "This folder is locked by dsize (Chokepoint Labs).",
        "",
        "Its files are sealed in \"%s\" with a passphrase." % LOCK_NAME,
        "Hint: %s" % (hint or "(no hint)"),
        "",
        "To unlock: right-click the folder and choose  Unlock with dsize,",
        "or in dsize type:  unlock \"%s\"" % folder,
        "Without the passphrase the files can't be opened, not even by dsize.",
        "",
        "Locked on %s with dsize %s." % (time.strftime("%Y-%m-%d %H:%M"), VERSION), ""])


def lock_hint(folder):
    try:
        with open(lp(os.path.join(folder, LOCK_TXT)), encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith("Hint: "):
                    return line[6:].strip()
    except OSError:
        pass
    return None


def lock_open_command():
    """What 'Unlock with dsize' runs: the unlock-only launcher of the portable package when it is there."""
    here = os.path.dirname(os.path.abspath(__file__))
    launcher = os.path.join(here, "dsize-unlock.cmd")
    if os.path.isfile(launcher):
        return '"%s" "%%1"' % launcher
    return '"%s" "%s" --unlock "%%1"' % (sys.executable, os.path.abspath(__file__))


def lock_registered():
    if not IS_WIN:
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\Directory\shell\%s\command" % LOCK_VERB) as k:
            return winreg.QueryValue(k, None) or None
    except OSError:
        return None


def lock_register(on=True):
    """'Unlock with dsize' on the right-click menu of every folder, for this Windows account (HKCU, no admin)."""
    if not IS_WIN:
        return "the right-click entry is for Windows"
    import winreg
    base = r"Software\Classes\Directory\shell\%s" % LOCK_VERB
    try:
        if on:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base) as k:
                winreg.SetValueEx(k, "MUIVerb", 0, winreg.REG_SZ, "Unlock with dsize")
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + r"\command") as k:
                winreg.SetValue(k, "", winreg.REG_SZ, lock_open_command())
        else:
            for sub in (r"\command", ""):
                try:
                    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, base + sub)
                except OSError:
                    pass
        return None
    except OSError as ex:
        return str(ex)


def lock_refusal(folder):
    """Why a folder must not be locked, or None."""
    if not os.path.isdir(lp(folder)):
        return "it is not a folder"
    if is_link(folder):
        return "it is a link - lock the folder it points to"
    why = protected_reason(folder)
    if why:
        return why
    why = system_reason(folder, is_file=False)
    if why:
        return "a system or program folder (%s)" % why
    if lock_file(folder):
        return "it is already locked"
    return None


def unlock_into(folder, unsealed):
    """Move what unseal put in `unsealed` (inside folder) up into folder. Returns how many arrived renamed."""
    renamed = 0
    for name in sorted(os.listdir(lp(unsealed))):
        target = os.path.join(folder, name)
        if os.path.lexists(lp(target)):
            target = unique_path(folder, name)
            renamed += 1
        os.rename(lp(os.path.join(unsealed, name)), lp(target))
    os.rmdir(lp(unsealed))
    return renamed


def unlock_flow(folder):
    """Ask the passphrase, unpack the folder's locked file back into it, remove the .dee and the note.
    Returns the result dict of unseal, or None. Used by unlock and by the right-click launcher."""
    dee = lock_file(folder)
    if not dee:
        print("%s is not locked by dsize - nothing to unlock." % folder)
        return None
    hint = lock_hint(folder)
    if hint:
        print("Hint: %s" % hint)
    res = unseal_flow(dee, folder, mode="unlock")
    if not res or not res.get("dest"):
        return None
    try:
        res["renamed_up"] = unlock_into(folder, res["dest"])
    except OSError as ex:
        print("%s The files were unpacked into %s but could not all be moved up into the folder: %s. The locked"
              " file was kept." % (T.mark("warn"), res["dest"], ex))
        return None
    left = remove_path(dee)
    for extra in (LOCK_TXT,):
        try:
            os.remove(lp(os.path.join(folder, extra)))
        except OSError:
            pass
    n = len(res["files"])
    print("%s unlocked %s %s file%s (%s) back into %s" % (T.mark("done"), T.c("ok", T.g("unlocked")), "{:,}".format(n),
                                                         "" if n == 1 else "s", hs(res["bytes"]), folder))
    if res.get("renamed_up"):
        print("  %s" % T.c("meta", "%d item%s arrived as 'name (2)': something with that name was added while it was"
                           " locked." % (res["renamed_up"], "" if res["renamed_up"] == 1 else "s")))
    if left:
        print("  %s" % T.c("warn", "The locked file could not be removed (%s) - delete %s yourself." % (left, LOCK_NAME)))
    log_action("unlock", res["bytes"], folder, "ok")
    hist_add("unlock", folder, "", "folder", res["bytes"])
    return res


def cli_unlock(folder):
    """'Unlock with dsize' (right-click on a folder): unlock it here, show it, wait for Enter."""
    folder = os.path.abspath(folder.strip().strip('"'))
    if folder.lower().endswith(".dee") and os.path.isfile(lp(folder)):
        folder = os.path.dirname(folder)
    hist_begin("unlock %s" % folder)
    print("dsize %s %s unlock" % (VERSION, T.g("dot")))
    if not os.path.isdir(lp(folder)):
        print("%s is not there." % folder)
    elif not lock_file(folder):
        print("Not locked: %s is not a folder locked by dsize." % folder)
    else:
        if unlock_flow(folder):
            launch(folder)
    try:
        input("\nPress Enter to close. ")
    except (EOFError, KeyboardInterrupt):
        pass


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
    return hash_file(path, ("sha256",))["sha256"]


HASH_ALGOS = ("md5", "sha1", "sha256")
HASH_NAMES = {"md5": "MD5", "sha1": "SHA-1", "sha256": "SHA-256"}
HASH_BY_LEN = {32: "md5", 40: "sha1", 64: "sha256"}
HASH_BAR_MIN = 64 * 1024 * 1024          # files from this size get Dee's progress bar
HEX_RE = re.compile(r"^[0-9a-fA-F]+$")


def hash_file(path, algos=("sha256",), progress=None):
    """{algo: hex} for one or more algorithms in a single read. progress(done_bytes) after each MB."""
    hs_ = {a: hashlib.new(a) for a in algos}
    done = 0
    with open(lp(path), "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            for h in hs_.values():
                h.update(chunk)
            done += len(chunk)
            if progress:
                progress(done)
    return {a: h.hexdigest() for a, h in hs_.items()}


SUM_FILES = ("SHA256SUMS", "SHA256SUMS.txt", "sha256sums.txt", "sha256sum.txt", "SHA1SUMS", "SHA1SUMS.txt",
             "sha1sums.txt", "MD5SUMS", "MD5SUMS.txt", "md5sums.txt", "md5sum.txt", "CHECKSUMS", "CHECKSUMS.txt",
             "checksums.txt")
_SUM_LINE = re.compile(r"^\s*([0-9a-fA-F]{32,64})\s+[* ]?(.+?)\s*$")
_SUM_BSD = re.compile(r"^\s*(MD5|SHA1|SHA256|SHA-256|SHA-1)\s*\((.+)\)\s*=\s*([0-9a-fA-F]{32,64})\s*$", re.I)


def _sum_lookup(text, name):
    """Expected hex for file name in checksum-file text ('<hex>  name', '<hex> *name', 'SHA256 (name) = <hex>',
    or a bare '<hex>' when the file holds a single value), else None."""
    same = (lambda a, b: a.lower() == b.lower()) if IS_WIN else (lambda a, b: a == b)
    lines = [l for l in text.splitlines() if l.strip() and not l.lstrip().startswith(("#", ";"))]
    for line in lines:
        m = _SUM_BSD.match(line)
        if m and same(os.path.basename(m.group(2).replace("\\", "/")), name):
            return m.group(3).lower()
        m = _SUM_LINE.match(line)
        if m and len(m.group(1)) in HASH_BY_LEN and same(os.path.basename(m.group(2).replace("\\", "/")), name):
            return m.group(1).lower()
    if len(lines) == 1:
        tok = lines[0].split()[0] if lines[0].split() else ""
        if len(tok) in HASH_BY_LEN and HEX_RE.match(tok):
            return tok.lower()
    return None


def sibling_checksum(path):
    """(expected hex, checksum file) from file.iso.sha256 / .sha1 / .md5 (and .sha256sum etc.) or a SHA256SUMS-style
    file in the same folder; (None, None) when there is none."""
    folder, name = os.path.split(path)
    cands = [path + ext for ext in (".sha256", ".sha256sum", ".sha256.txt", ".sha1", ".sha1sum", ".md5", ".md5sum")]
    cands += [os.path.join(folder, x) for x in SUM_FILES]
    seen = set()
    for c in cands:
        key = os.path.normcase(c)
        if key in seen or not os.path.isfile(lp(c)):
            continue
        seen.add(key)
        try:
            if os.path.getsize(lp(c)) > 4 * 1024 * 1024:
                continue
            with open(lp(c), encoding="utf-8", errors="replace") as f:
                hit = _sum_lookup(f.read(), name)
        except OSError:
            continue
        if hit:
            return hit, c
    return None, None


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


# ---------- PDF text (stdlib only) ----------
# A small PDF reader for keyword search: object index (direct objects + object streams), filters
# (Flate, ASCII85, ASCIIHex, LZW, RunLength), the standard security handler (RC4, AES-128, AES-256 -
# only PDFs that open without a password), fonts with ToUnicode maps or simple encodings, and the
# text operators of page content streams and form XObjects. Not a renderer: text order follows the file.
class PdfLocked(Exception):
    """The PDF can't be read without a password, or uses an unsupported protection."""


class _PdfName(str):
    pass


class _PdfRef(tuple):
    pass


class _PdfKw(bytes):
    pass


_PDF_END_DICT, _PDF_END_ARR = object(), object()
_PDF_TOK = re.compile(rb"(?P<ws>[\x00\t\n\f\r ]+|%[^\r\n]*)"
                      rb"|(?P<name>/[^\x00\t\n\f\r ()<>\[\]{}/%]*)"
                      rb"|(?P<dict><<|>>)"
                      rb"|(?P<arr>[\[\]])"
                      rb"|(?P<hex><[0-9A-Fa-f\x00\t\n\f\r ]*>)"
                      rb"|(?P<lit>\()"
                      rb"|(?P<num>[+-]?(?:\d+\.?\d*|\.\d+))"
                      rb"|(?P<kw>[^\x00\t\n\f\r ()<>\[\]{}/%]+)"
                      rb"|(?P<other>.)", re.S)
_PDF_REF = re.compile(rb"[\x00\t\n\f\r ]+(\d+)[\x00\t\n\f\r ]+R(?![^\x00\t\n\f\r ()<>\[\]{}/%])")
_PDF_LIT = re.compile(rb"\((?:[^\\()]|\\.)*\)", re.S)
_PDF_ESC = re.compile(rb"\\(\r\n|[\r\n]|[0-7]{1,3}|.)", re.S)
_PDF_ESC_MAP = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f"}
_PDF_OBJ = re.compile(rb"(?<![0-9])(\d{1,10})[\x00\t\n\f\r ]+(\d{1,5})[\x00\t\n\f\r ]+obj(?![^\x00\t\n\f\r ()<>\[\]{}/%])")
_PDF_STREAM = re.compile(rb"[\x00\t\n\f\r ]*stream(?:\r\n|\n|\r)")
_PDF_PAD = bytes.fromhex("28BF4E5E4E758A4164004E56FFFA01082E2E00B6D0683E802F0CA9FE6453697A")
PDF_STREAM_MAX = 64 * 1024 * 1024      # never inflate one stream beyond this
PDF_CONTENT_MAX = 64 * 1024 * 1024     # stop reading page content after this much
PDF_TIME_MAX = 30                      # seconds per PDF


def _pdf_unescape(s):
    def sub(m):
        c = m.group(1)
        if c in (b"\r\n", b"\r", b"\n"):
            return b""
        if c[:1].isdigit():
            return bytes([int(c, 8) & 255])
        return _PDF_ESC_MAP.get(c, c)
    return _PDF_ESC.sub(sub, s) if b"\\" in s else s


def _pdf_literal(data, pos):
    """Literal string starting at '(' -> (bytes, end)."""
    m = _PDF_LIT.match(data, pos)
    if m:
        return _pdf_unescape(m.group()[1:-1]), m.end()
    depth, i, n = 0, pos, len(data)          # nested parentheses
    while i < n:
        c = data[i]
        if c == 0x5C:
            i += 2
            continue
        if c == 0x28:
            depth += 1
        elif c == 0x29:
            depth -= 1
            if depth == 0:
                return _pdf_unescape(data[pos + 1:i]), i + 1
        i += 1
    return _pdf_unescape(data[pos + 1:]), n


def _pdf_name(raw):
    s = raw[1:]
    if b"#" in s:
        s = re.sub(rb"#([0-9A-Fa-f]{2})", lambda m: bytes([int(m.group(1), 16)]), s)
    return _PdfName(s.decode("latin-1"))


def _pdf_obj(data, pos, depth=0):
    """Parse one PDF value at pos -> (value, end). Strings are bytes, names _PdfName, refs _PdfRef."""
    if depth > 100:
        raise ValueError("nested too deep")
    n = len(data)
    while pos < n:
        m = _PDF_TOK.match(data, pos)
        k, pos = m.lastgroup, m.end()
        if k == "ws":
            continue
        g = m.group()
        if k == "name":
            return _pdf_name(g), pos
        if k == "num":
            if b"." in g:
                return float(g), pos
            r = _PDF_REF.match(data, pos)
            if r:
                return _PdfRef((int(g), int(r.group(1)))), r.end()
            return int(g), pos
        if k == "lit":
            return _pdf_literal(data, m.start())
        if k == "hex":
            h = re.sub(rb"[^0-9A-Fa-f]", b"", g)
            return bytes.fromhex((h + b"0" if len(h) % 2 else h).decode()), pos
        if k == "dict":
            if g == b">>":
                return _PDF_END_DICT, pos
            d = {}
            while True:
                key, pos = _pdf_obj(data, pos, depth + 1)
                if key is _PDF_END_DICT or key is None:
                    return d, pos
                val, pos = _pdf_obj(data, pos, depth + 1)
                if val is _PDF_END_DICT or val is None:
                    return d, pos
                if isinstance(key, str):
                    d[_PdfName(key)] = val
        if k == "arr":
            if g == b"]":
                return _PDF_END_ARR, pos
            out = []
            while True:
                v, pos = _pdf_obj(data, pos, depth + 1)
                if v is _PDF_END_ARR or v is None:
                    return out, pos
                if v is not _PDF_END_DICT:
                    out.append(v)
        if k == "kw":
            return {b"true": True, b"false": False, b"null": None}.get(g, _PdfKw(g)), pos
        # stray character: skip it
    return None, pos


# --- ciphers (pure Python; only used for PDFs protected without a user password) ---
def _rc4(key, data):
    s = list(range(256))
    j = 0
    klen = len(key)
    for i in range(256):
        j = (j + s[i] + key[i % klen]) & 255
        s[i], s[j] = s[j], s[i]
    out = bytearray(len(data))
    i = j = 0
    for n, c in enumerate(data):
        i = (i + 1) & 255
        j = (j + s[i]) & 255
        s[i], s[j] = s[j], s[i]
        out[n] = c ^ s[(s[i] + s[j]) & 255]
    return bytes(out)


_AES = None


def _aes_tables():
    global _AES
    if _AES:
        return _AES

    def xt(a):
        return ((a << 1) ^ (0x1B if a & 0x80 else 0)) & 0xFF

    def mul(a, b):
        r = 0
        while b:
            if b & 1:
                r ^= a
            a, b = xt(a), b >> 1
        return r
    sbox, inv = [0] * 256, [0] * 256
    p = q = 1
    while True:
        p = p ^ xt(p)
        q ^= (q << 1) & 0xFF
        q ^= (q << 2) & 0xFF
        q ^= (q << 4) & 0xFF
        if q & 0x80:
            q ^= 0x09
        x = q
        for r in (1, 2, 3, 4):
            x ^= ((q << r) | (q >> (8 - r))) & 0xFF
        sbox[p] = x ^ 0x63
        if p == 1:
            break
    sbox[0] = 0x63
    for i, v in enumerate(sbox):
        inv[v] = i

    def rot(w):
        return ((w >> 8) | (w << 24)) & 0xFFFFFFFF
    te0 = [(mul(s, 2) << 24) | (s << 16) | (s << 8) | mul(s, 3) for s in sbox]
    td0 = [(mul(s, 14) << 24) | (mul(s, 9) << 16) | (mul(s, 13) << 8) | mul(s, 11) for s in inv]
    te = [te0]
    td = [td0]
    for _ in range(3):
        te.append([rot(w) for w in te[-1]])
        td.append([rot(w) for w in td[-1]])
    _AES = (sbox, inv, te, td)
    return _AES


class _Aes(object):
    def __init__(self, key):
        sbox, inv, te, td = _aes_tables()
        nk = len(key) // 4
        self.nr = nk + 6
        w = list(_st.unpack(">%dI" % nk, key))
        rcon = 1
        for i in range(nk, 4 * (self.nr + 1)):
            t = w[i - 1]
            if i % nk == 0:
                t = ((t << 8) | (t >> 24)) & 0xFFFFFFFF
                t = (sbox[t >> 24] << 24 | sbox[(t >> 16) & 255] << 16 | sbox[(t >> 8) & 255] << 8 | sbox[t & 255])
                t ^= rcon << 24
                rcon = ((rcon << 1) ^ (0x1B if rcon & 0x80 else 0)) & 0xFF
            elif nk > 6 and i % nk == 4:
                t = (sbox[t >> 24] << 24 | sbox[(t >> 16) & 255] << 16 | sbox[(t >> 8) & 255] << 8 | sbox[t & 255])
            w.append(w[i - nk] ^ t)
        self.ek = w
        dk = []
        for r in range(self.nr, -1, -1):
            for c in range(4):
                v = w[4 * r + c]
                if 0 < r < self.nr:
                    v = (td[0][sbox[v >> 24]] ^ td[1][sbox[(v >> 16) & 255]] ^ td[2][sbox[(v >> 8) & 255]]
                         ^ td[3][sbox[v & 255]])
                dk.append(v)
        self.dk = dk

    def encrypt(self, block):
        sbox, _, (t0, t1, t2, t3), _ = _AES
        k = self.ek
        s0, s1, s2, s3 = _st.unpack(">4I", block)
        s0 ^= k[0]
        s1 ^= k[1]
        s2 ^= k[2]
        s3 ^= k[3]
        for r in range(1, self.nr):
            i = 4 * r
            s0, s1, s2, s3 = (t0[s0 >> 24] ^ t1[(s1 >> 16) & 255] ^ t2[(s2 >> 8) & 255] ^ t3[s3 & 255] ^ k[i],
                              t0[s1 >> 24] ^ t1[(s2 >> 16) & 255] ^ t2[(s3 >> 8) & 255] ^ t3[s0 & 255] ^ k[i + 1],
                              t0[s2 >> 24] ^ t1[(s3 >> 16) & 255] ^ t2[(s0 >> 8) & 255] ^ t3[s1 & 255] ^ k[i + 2],
                              t0[s3 >> 24] ^ t1[(s0 >> 16) & 255] ^ t2[(s1 >> 8) & 255] ^ t3[s2 & 255] ^ k[i + 3])
        i = 4 * self.nr
        S = sbox
        return _st.pack(">4I",
                        (S[s0 >> 24] << 24 | S[(s1 >> 16) & 255] << 16 | S[(s2 >> 8) & 255] << 8 | S[s3 & 255]) ^ k[i],
                        (S[s1 >> 24] << 24 | S[(s2 >> 16) & 255] << 16 | S[(s3 >> 8) & 255] << 8 | S[s0 & 255]) ^ k[i + 1],
                        (S[s2 >> 24] << 24 | S[(s3 >> 16) & 255] << 16 | S[(s0 >> 8) & 255] << 8 | S[s1 & 255]) ^ k[i + 2],
                        (S[s3 >> 24] << 24 | S[(s0 >> 16) & 255] << 16 | S[(s1 >> 8) & 255] << 8 | S[s2 & 255]) ^ k[i + 3])

    def decrypt(self, block):
        _, S, _, (t0, t1, t2, t3) = _AES
        k = self.dk
        s0, s1, s2, s3 = _st.unpack(">4I", block)
        s0 ^= k[0]
        s1 ^= k[1]
        s2 ^= k[2]
        s3 ^= k[3]
        for r in range(1, self.nr):
            i = 4 * r
            s0, s1, s2, s3 = (t0[s0 >> 24] ^ t1[(s3 >> 16) & 255] ^ t2[(s2 >> 8) & 255] ^ t3[s1 & 255] ^ k[i],
                              t0[s1 >> 24] ^ t1[(s0 >> 16) & 255] ^ t2[(s3 >> 8) & 255] ^ t3[s2 & 255] ^ k[i + 1],
                              t0[s2 >> 24] ^ t1[(s1 >> 16) & 255] ^ t2[(s0 >> 8) & 255] ^ t3[s3 & 255] ^ k[i + 2],
                              t0[s3 >> 24] ^ t1[(s2 >> 16) & 255] ^ t2[(s1 >> 8) & 255] ^ t3[s0 & 255] ^ k[i + 3])
        i = 4 * self.nr
        return _st.pack(">4I",
                        (S[s0 >> 24] << 24 | S[(s3 >> 16) & 255] << 16 | S[(s2 >> 8) & 255] << 8 | S[s1 & 255]) ^ k[i],
                        (S[s1 >> 24] << 24 | S[(s0 >> 16) & 255] << 16 | S[(s3 >> 8) & 255] << 8 | S[s2 & 255]) ^ k[i + 1],
                        (S[s2 >> 24] << 24 | S[(s1 >> 16) & 255] << 16 | S[(s0 >> 8) & 255] << 8 | S[s3 & 255]) ^ k[i + 2],
                        (S[s3 >> 24] << 24 | S[(s2 >> 16) & 255] << 16 | S[(s1 >> 8) & 255] << 8 | S[s0 & 255]) ^ k[i + 3])

    def cbc_decrypt(self, iv, data):
        out, prev = [], iv
        for i in range(0, len(data) - 15, 16):
            blk = data[i:i + 16]
            out.append(bytes(a ^ b for a, b in zip(self.decrypt(blk), prev)))
            prev = blk
        return b"".join(out)

    def cbc_encrypt(self, iv, data):
        out, prev = [], iv
        for i in range(0, len(data) - 15, 16):
            prev = self.encrypt(bytes(a ^ b for a, b in zip(data[i:i + 16], prev)))
            out.append(prev)
        return b"".join(out)


def _pdf_r6_hash(pw, salt, udata):
    """PDF 2.0 (revision 6) password hash, ISO 32000-2 algorithm 2.B."""
    k = hashlib.sha256(pw + salt + udata).digest()
    i = 0
    while True:
        e = _Aes(k[:16]).cbc_encrypt(k[16:32], (pw + k + udata) * 64)
        k = (hashlib.sha256, hashlib.sha384, hashlib.sha512)[sum(e[:16]) % 3](e).digest()
        i += 1
        if i >= 64 and e[-1] <= i - 32:
            return k[:32]


# --- filters ---
def _pdf_png_unpredict(data, cols, colors=1, bpc=8):
    bpp = max(1, colors * bpc // 8)
    row = (cols * colors * bpc + 7) // 8
    out, prev = bytearray(), bytearray(row)
    for i in range(0, len(data), row + 1):
        ft, line = data[i], bytearray(data[i + 1:i + 1 + row].ljust(row, b"\0"))
        for x in range(row):
            a = line[x - bpp] if x >= bpp else 0
            b = prev[x]
            if ft == 1:
                line[x] = (line[x] + a) & 255
            elif ft == 2:
                line[x] = (line[x] + b) & 255
            elif ft == 3:
                line[x] = (line[x] + ((a + b) >> 1)) & 255
            elif ft == 4:
                c = prev[x - bpp] if x >= bpp else 0
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        out += line
        prev = line
    return bytes(out)


def _pdf_lzw(data, early=1):
    out, table, prev = bytearray(), [bytes([i]) for i in range(256)] + [b"", b""], b""
    buf, nbits, width = 0, 0, 9
    for byte in data:
        buf = (buf << 8) | byte
        nbits += 8
        while nbits >= width:
            nbits -= width
            code = (buf >> nbits) & ((1 << width) - 1)
            if code == 256:
                table, width, prev = table[:258], 9, b""
                continue
            if code == 257:
                return bytes(out)
            if code < len(table):
                entry = table[code]
                if prev:
                    table.append(prev + entry[:1])
            elif prev:
                entry = prev + prev[:1]
                table.append(entry)
            else:
                continue
            out += entry
            prev = entry
            if len(out) > PDF_STREAM_MAX:
                return bytes(out)
            if len(table) + early >= (1 << width) and width < 12:
                width += 1
    return bytes(out)


def _pdf_runlength(data):
    out, i, n = bytearray(), 0, len(data)
    while i < n:
        L = data[i]
        if L == 128:
            break
        if L < 128:
            out += data[i + 1:i + 2 + L]
            i += L + 2
        else:
            out += data[i + 1:i + 2] * (257 - L)
            i += 2
    return bytes(out)


def _pdf_inflate(data):
    for wbits in (15, -15):
        try:
            d = zlib.decompressobj(wbits)
            out = d.decompress(data, PDF_STREAM_MAX)
            if out:
                return out
        except zlib.error:
            continue
    return None


def _pdf_decode(data, filters, parms):
    """Apply the stream filters. Returns bytes, or None for images/unsupported filters."""
    if not isinstance(filters, list):
        filters = [filters] if filters else []
    if not isinstance(parms, list):
        parms = [parms] * len(filters)
    for i, f in enumerate(filters):
        p = parms[i] if i < len(parms) and isinstance(parms[i], dict) else {}
        if f in ("FlateDecode", "Fl"):
            data = _pdf_inflate(data)
        elif f in ("ASCII85Decode", "A85"):
            s = re.sub(rb"\s", b"", data)
            if s.startswith(b"<~"):
                s = s[2:]
            s = s.split(b"~>")[0]
            try:
                data = base64.a85decode(s)
            except ValueError:
                data = None
        elif f in ("ASCIIHexDecode", "AHx"):
            h = re.sub(rb"[^0-9A-Fa-f]", b"", data.split(b">")[0])
            data = bytes.fromhex((h + b"0" if len(h) % 2 else h).decode())
        elif f in ("LZWDecode", "LZW"):
            data = _pdf_lzw(data, p.get("EarlyChange", 1))
        elif f in ("RunLengthDecode", "RL"):
            data = _pdf_runlength(data)
        elif f == "Crypt":
            continue
        else:
            return None                          # DCT/JPX/CCITT/JBIG2 = image data
        if data is None:
            return None
        pred = p.get("Predictor", 1)
        if isinstance(pred, int) and pred >= 10:
            data = _pdf_png_unpredict(data, p.get("Columns", 1), p.get("Colors", 1), p.get("BitsPerComponent", 8))
    return data


# --- glyph names -> characters (fonts without a ToUnicode map) ---
_PDF_GLYPHS = {
    "space": " ", "exclam": "!", "quotedbl": '"', "numbersign": "#", "dollar": "$", "percent": "%",
    "ampersand": "&", "quotesingle": "'", "parenleft": "(", "parenright": ")", "asterisk": "*", "plus": "+",
    "comma": ",", "hyphen": "-", "period": ".", "slash": "/", "colon": ":", "semicolon": ";", "less": "<",
    "equal": "=", "greater": ">", "question": "?", "at": "@", "bracketleft": "[", "backslash": "\\",
    "bracketright": "]", "asciicircum": "^", "underscore": "_", "grave": "`", "braceleft": "{", "bar": "|",
    "braceright": "}", "asciitilde": "~", "quoteleft": "\u2018", "quoteright": "\u2019",
    "quotedblleft": "\u201c", "quotedblright": "\u201d", "quotesinglbase": "\u201a", "quotedblbase": "\u201e",
    "endash": "\u2013", "emdash": "\u2014", "bullet": "\u2022", "ellipsis": "\u2026", "fi": "fi", "fl": "fl",
    "ff": "ff", "ffi": "ffi", "ffl": "ffl", "minus": "-", "nbspace": " ", "sfthyphen": "-", "degree": "\u00b0",
    "copyright": "\u00a9", "registered": "\u00ae", "trademark": "\u2122", "section": "\u00a7",
    "paragraph": "\u00b6", "germandbls": "\u00df", "ae": "\u00e6", "AE": "\u00c6", "oe": "\u0153", "OE": "\u0152",
    "oslash": "\u00f8", "Oslash": "\u00d8", "euro": "\u20ac", "sterling": "\u00a3", "yen": "\u00a5",
    "cent": "\u00a2", "dotlessi": "\u0131", "multiply": "\u00d7", "divide": "\u00f7",
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
    "eight": "8", "nine": "9"}
_PDF_ACCENTS = {"acute": "ACUTE", "grave": "GRAVE", "circumflex": "CIRCUMFLEX", "dieresis": "DIAERESIS",
                "tilde": "TILDE", "ring": "RING ABOVE", "cedilla": "CEDILLA", "caron": "CARON"}


def _pdf_glyph(name):
    if name in _PDF_GLYPHS:
        return _PDF_GLYPHS[name]
    if len(name) == 1:
        return name
    m = re.match(r"uni([0-9A-Fa-f]{4})+$", name)
    if m:
        try:
            return bytes.fromhex(name[3:]).decode("utf-16-be")
        except ValueError:
            return None
    m = re.match(r"u([0-9A-Fa-f]{4,6})$", name)
    if m:
        return chr(int(m.group(1), 16))
    if name[:1].isalpha() and name[1:] in _PDF_ACCENTS:
        try:
            return unicodedata.lookup("LATIN %s LETTER %s WITH %s" % (
                "SMALL" if name[0].islower() else "CAPITAL", name[0].upper(), _PDF_ACCENTS[name[1:]]))
        except KeyError:
            return None
    return None


def _pdf_cmap(data):
    """ToUnicode CMap -> (code -> text, [(nbytes, lo, hi)] code space)."""
    m, space = {}, []

    def text(h):
        h = re.sub(rb"[^0-9A-Fa-f]", b"", h)
        if len(h) % 4:
            h = h.rjust(len(h) + 4 - len(h) % 4, b"0")
        return bytes.fromhex(h.decode()).decode("utf-16-be", "replace").replace("\0", "")
    for blk in re.findall(rb"begincodespacerange(.*?)endcodespacerange", data, re.S):
        hx = re.findall(rb"<([0-9A-Fa-f]+)>", blk)
        for lo, hi in zip(hx[0::2], hx[1::2]):
            space.append(((len(lo) + 1) // 2, int(lo, 16), int(hi, 16)))
    for blk in re.findall(rb"beginbfchar(.*?)endbfchar", data, re.S):
        for src, dst in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f\s]*)>", blk):
            m[int(src, 16)] = text(dst)
    for blk in re.findall(rb"beginbfrange(.*?)endbfrange", data, re.S):
        for lo, hi, dst in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(<[0-9A-Fa-f\s]*>|\[[^\]]*\])", blk):
            lo, hi = int(lo, 16), int(hi, 16)
            if hi < lo or hi - lo > 65535:
                continue
            if dst.startswith(b"["):
                for i, h in enumerate(re.findall(rb"<([0-9A-Fa-f\s]*)>", dst)):
                    m[lo + i] = text(h)
            else:
                h = re.sub(rb"[^0-9A-Fa-f]", b"", dst[1:-1]) or b"0000"
                base, width = int(h, 16), len(h)
                for i in range(hi - lo + 1):
                    m[lo + i] = text(b"%0*x" % (width, base + i))
    return m, space


class _PdfFont(object):
    def __init__(self, pdf, fd):
        fd = fd if isinstance(fd, dict) else {}
        self.type0 = fd.get("Subtype") == "Type0"
        self.map, self.space = {}, []
        tu = fd.get("ToUnicode")
        if isinstance(tu, _PdfRef):
            data = pdf.stream(tu)
            if data:
                self.map, self.space = _pdf_cmap(data)
        self.table = None
        if not self.type0:
            enc = pdf.get(fd.get("Encoding"))
            base, diffs = enc, None
            if isinstance(enc, dict):
                base, diffs = enc.get("BaseEncoding"), enc.get("Differences")
            codec = {"WinAnsiEncoding": "cp1252", "MacRomanEncoding": "mac_roman"}.get(base, "cp1252")
            self.table = [bytes([i]).decode(codec, "replace") for i in range(256)]
            if isinstance(diffs, list):
                code = 0
                for d in diffs:
                    if isinstance(d, int):
                        code = d
                    elif isinstance(d, str) and 0 <= code < 256:
                        self.table[code] = _pdf_glyph(d) or "\ufffd"
                        code += 1
            name = str(pdf.get(fd.get("BaseFont")) or "")
            if ("Symbol" in name or "Dingbat" in name) and not self.map:
                self.table = None             # pictures, not letters

    def decode(self, s):
        """bytes -> (text, number of codes, codes that could not be mapped)."""
        if self.type0 or (self.map and self.space and max(sp[0] for sp in self.space) > 1):
            codes, i, n = [], 0, len(s)
            while i < n:
                w = 2
                for nb, lo, hi in self.space:
                    if i + nb <= n and lo <= int.from_bytes(s[i:i + nb], "big") <= hi:
                        w = nb
                        break
                codes.append(int.from_bytes(s[i:i + w], "big"))
                i += w
        else:
            codes = list(s)
        out, bad = [], 0
        for c in codes:
            t = self.map.get(c)
            if t is None and self.table is not None and c < 256:
                t = self.table[c]
            if t is None or t == "\ufffd":
                bad += 1
                continue
            out.append(t)
        return "".join(out), len(codes), bad


class PdfReader(object):
    """Just enough of a PDF reader to pull out the searchable text."""

    def __init__(self, raw):
        self.raw = raw
        self.objs = {}                # num -> (gen, value, (start, end) of stream data or None)
        self.fonts = {}
        self.key = None
        self.deadline = time.time() + PDF_TIME_MAX
        trailers = []
        pos = 0
        while True:
            m = _PDF_OBJ.search(raw, pos)
            if not m:
                break
            try:
                val, p = _pdf_obj(raw, m.end())
            except (ValueError, IndexError, RecursionError):
                pos = m.end()
                continue
            span = None
            sm = _PDF_STREAM.match(raw, p)
            if sm and isinstance(val, dict):
                start = sm.end()
                L = val.get("Length")
                end = -1
                if isinstance(L, int) and 0 <= L <= len(raw) - start and \
                        raw[start + L:start + L + 40].lstrip(b"\r\n \t\0").startswith(b"endstream"):
                    end = start + L
                if end < 0:
                    end = raw.find(b"endstream", start)
                    end = len(raw) if end < 0 else end
                    if raw[end - 2:end] == b"\r\n":
                        end -= 2
                    elif raw[end - 1:end] in (b"\n", b"\r"):
                        end -= 1
                span = (start, end)
                p = end
                if val.get("Type") == "XRef":
                    trailers.append((m.start(), val))
            self.objs[int(m.group(1))] = (int(m.group(2)), val, span)
            pos = max(p, m.end())
        for m in re.finditer(rb"trailer[\x00\t\n\f\r ]*<<", raw):
            try:
                d, _ = _pdf_obj(raw, m.end() - 2)
                if isinstance(d, dict):
                    trailers.append((m.start(), d))
            except (ValueError, IndexError, RecursionError):
                pass
        self.trailer = {}
        for _, d in sorted(trailers, key=lambda t: t[0]):
            self.trailer.update(d)
        if self.trailer.get("Encrypt") is not None:
            self._setup_crypt()
        for num, (gen, val, span) in list(self.objs.items()):
            if span and isinstance(val, dict) and val.get("Type") == "ObjStm":
                self._load_objstm(num)

    # --- objects ---
    def get(self, v, depth=0):
        while isinstance(v, _PdfRef) and depth < 32:
            o = self.objs.get(v[0])
            v = o[1] if o else None
            depth += 1
        return v

    def stream(self, ref):
        """Decoded data of a stream object (by reference), or None."""
        if not isinstance(ref, _PdfRef):
            return None
        o = self.objs.get(ref[0])
        if not o or not o[2]:
            return None
        gen, d, (start, end) = o
        data = self.raw[start:end]
        if self.key is not None and d.get("Type") != "XRef":
            data = self._decrypt(ref[0], gen, data, d)
            if data is None:
                return None
        return _pdf_decode(data, self.get(d.get("Filter")), self.get(d.get("DecodeParms")))

    def _load_objstm(self, num):
        o = self.objs[num]
        try:
            data = self.stream(_PdfRef((num, o[0])))
            n, first = int(self.get(o[1].get("N")) or 0), int(self.get(o[1].get("First")) or 0)
        except (TypeError, ValueError):
            return
        if not data:
            return
        head = re.findall(rb"\d+", data[:first])
        for i in range(0, min(len(head), 2 * n) - 1, 2):
            onum, off = int(head[i]), int(head[i + 1])
            if onum in self.objs:
                continue                       # a direct object wins
            try:
                val, _ = _pdf_obj(data, first + off)
            except (ValueError, IndexError, RecursionError):
                continue
            self.objs[onum] = (0, val, None)

    # --- encryption (standard security handler, empty user password) ---
    def _setup_crypt(self):
        enc = self.get(self.trailer.get("Encrypt"))
        if not isinstance(enc, dict) or enc.get("Filter") != "Standard":
            raise PdfLocked("encrypted PDF (protection type not supported)")
        v, r = int(enc.get("V") or 0), int(enc.get("R") or 0)
        o, u = enc.get("O") or b"", enc.get("U") or b""
        ids = self.get(self.trailer.get("ID"))
        id0 = ids[0] if isinstance(ids, list) and ids and isinstance(ids[0], bytes) else b""
        self.aes = False
        if v == 4:
            cf = self.get(enc.get("CF")) or {}
            stmf = enc.get("StmF", "Identity")
            if stmf == "Identity":
                return                          # streams are not encrypted
            cfm = (self.get(cf.get(stmf)) or {}).get("CFM")
            if cfm == "AESV2":
                self.aes = True
            elif cfm not in ("V2", None):
                raise PdfLocked("encrypted PDF (protection type not supported)")
        if r <= 4:
            n = 5 if r == 2 else int(enc.get("Length") or 40) // 8
            h = hashlib.md5(_PDF_PAD + o[:32] + _st.pack("<I", int(enc.get("P") or 0) & 0xFFFFFFFF) + id0)
            if r >= 4 and enc.get("EncryptMetadata") is False:
                h.update(b"\xff\xff\xff\xff")
            key = h.digest()
            if r >= 3:
                for _ in range(50):
                    key = hashlib.md5(key[:n]).digest()
            key = key[:n]
            if r == 2:
                ok = _rc4(key, _PDF_PAD) == u[:32]
            else:
                x = _rc4(key, hashlib.md5(_PDF_PAD + id0).digest())
                for i in range(1, 20):
                    x = _rc4(bytes(b ^ i for b in key), x)
                ok = x[:16] == u[:16]
            self.key, self.v5 = key, False
        elif r in (5, 6) and len(u) >= 48:
            hsh = (lambda salt: _pdf_r6_hash(b"", salt, b"")) if r == 6 else \
                (lambda salt: hashlib.sha256(salt).digest())
            ok = hsh(u[32:40]) == u[:32]
            if ok:
                ue = enc.get("UE") or b""
                self.key = _Aes(hsh(u[40:48])).cbc_decrypt(b"\0" * 16, ue[:32])
            self.v5 = self.aes = True
        else:
            raise PdfLocked("encrypted PDF (protection type not supported)")
        if not ok:
            raise PdfLocked("password-protected PDF (can't be opened without its password)")

    def _decrypt(self, num, gen, data, d):
        if self.v5:
            key = self.key
        else:
            key = hashlib.md5(self.key + num.to_bytes(4, "little")[:3] + gen.to_bytes(2, "little")
                              + (b"sAlT" if self.aes else b"")).digest()[:min(len(self.key) + 5, 16)]
        if not self.aes:
            return _rc4(key, data)
        if len(data) < 32:
            return None
        data = data[:16 + (len(data) - 16) // 16 * 16]
        out = _Aes(key).cbc_decrypt(data[:16], data[16:])
        if out and 1 <= out[-1] <= 16:
            out = out[:-out[-1]]
        return out

    # --- text ---
    def _font(self, fonts, name):
        ref = fonts.get(name) if isinstance(fonts, dict) else None
        key = ref if isinstance(ref, _PdfRef) else id(ref)
        f = self.fonts.get(key)
        if f is None:
            f = self.fonts[key] = _PdfFont(self, self.get(ref))
        return f

    def _run(self, data, res, out, stats, depth=0, seen=None):
        res = self.get(res) if isinstance(self.get(res), dict) else {}
        fonts, xobjs = self.get(res.get("Font")), self.get(res.get("XObject"))
        font, ops, pos, n = None, [], 0, len(data)
        seen = seen or set()
        while pos < n:
            m = _PDF_TOK.match(data, pos)
            k = m.lastgroup
            if k == "ws" or k == "other":
                pos = m.end()
                continue
            if k != "kw":
                try:
                    v, pos = _pdf_obj(data, m.start())
                except (ValueError, IndexError, RecursionError):
                    pos = m.end()
                    continue
                ops.append(v)
                if len(ops) > 64:
                    del ops[:-8]
                continue
            op, pos = m.group(), m.end()
            if op == b"Tf" and len(ops) >= 2:
                font = self._font(fonts, ops[-2])
            elif op in (b"Tj", b"'", b'"', b"TJ") and ops:
                if op != b"Tj" and op != b"TJ":
                    out.append("\n")
                seq = ops[-1] if isinstance(ops[-1], list) else [ops[-1]]
                for el in seq:
                    if isinstance(el, bytes):
                        if font is None:
                            t, c, b = el.decode("latin-1"), len(el), 0
                        else:
                            t, c, b = font.decode(el)
                        out.append(t)
                        stats[0] += c
                        stats[1] += b
                    elif isinstance(el, (int, float)) and el < -180:
                        out.append(" ")
            elif op in (b"Td", b"TD") and ops and ops[-1]:
                out.append("\n")             # sideways moves often split a word: no space for those
            elif op in (b"T*", b"Tm", b"ET"):
                out.append("\n" if op == b"T*" else " ")
            elif op == b"Do" and ops and isinstance(xobjs, dict):
                ref = xobjs.get(ops[-1])
                xo = self.get(ref)
                if isinstance(xo, dict):
                    if xo.get("Subtype") == "Image":
                        stats[2] += 1
                    elif xo.get("Subtype") == "Form" and depth < 8 and isinstance(ref, _PdfRef) and ref not in seen:
                        sub = self.stream(ref)
                        if sub:
                            self._run(sub, xo.get("Resources") or res, out, stats, depth + 1, seen | {ref})
            elif op == b"BI":
                i = data.find(b"ID", pos)
                e = re.compile(rb"[\x00\t\n\f\r ]EI(?![^\x00\t\n\f\r ()<>\[\]{}/%])").search(data, i + 3) if i >= 0 else None
                pos = e.end() if e else n
                stats[2] += 1
            ops = []

    def _pages(self):
        """Yield (page dict, resources) in page order; falls back to every /Page object."""
        found = []
        root = self.get(self.trailer.get("Root"))

        def walk(node, res, depth, seen):
            node = self.get(node)
            if not isinstance(node, dict) or depth > 64:
                return
            res = node.get("Resources", res)
            kids = self.get(node.get("Kids"))
            if isinstance(kids, list):
                for k in kids:
                    if isinstance(k, _PdfRef):
                        if k in seen:
                            continue
                        seen.add(k)
                    walk(k, res, depth + 1, seen)
            elif node.get("Type") == "Page" or "Contents" in node:
                found.append((node, res))
        if isinstance(root, dict):
            walk(root.get("Pages"), None, 0, set())
        if not found:
            for num in sorted(self.objs):
                v = self.objs[num][1]
                if isinstance(v, dict) and v.get("Type") == "Page":
                    res, p, hops = v.get("Resources"), v, 0
                    while res is None and isinstance(p, dict) and hops < 32:
                        p = self.get(p.get("Parent"))
                        res = p.get("Resources") if isinstance(p, dict) else None
                        hops += 1
                    found.append((v, res))
        return found

    def text(self):
        """-> (text, [codes shown, codes not mappable, images], pages)."""
        out, stats, budget = [], [0, 0, 0], PDF_CONTENT_MAX
        pages = self._pages()
        for page, res in pages:
            if time.time() > self.deadline or budget <= 0:
                break
            c = page.get("Contents")
            refs = self.get(c) if not isinstance(self.get(c), dict) else c
            refs = refs if isinstance(refs, list) else [c]
            data = b"\n".join(d for d in (self.stream(r) for r in refs) if d)
            budget -= len(data)
            self._run(data, res, out, stats)
            out.append("\n")
        return "".join(out), stats, len(pages)


def _pdf_text_simple(raw):
    """1.7-1.9 fallback: literal strings from inflated content streams (used for damaged files)."""
    parts = []
    for m in re.finditer(rb"stream\r?\n", raw):
        end = raw.find(b"endstream", m.end())
        if end < 0:
            break
        chunk = _pdf_inflate(raw[m.end():end]) or raw[m.end():end]
        if b"Tj" in chunk or b"TJ" in chunk:
            for s in re.findall(rb"\((?:\\.|[^\\)])*\)", chunk):
                parts.append(_pdf_unescape(s[1:-1]).decode("latin-1"))
            parts.append(" ")
    return "".join(parts)


def _readable(text):
    """Share of letters/digits/spaces - tells real words from decoded binary noise."""
    if not text:
        return 0.0
    good = sum(1 for ch in text if ch.isalnum() or ch.isspace() or ch in ".,;:-'\"()")
    return good / float(len(text))


def pdf_text(raw):
    """(text, None) or (None, reason) for keyword search inside a PDF."""
    if not raw.lstrip()[:1024].count(b"%PDF"):
        return None, "not a PDF (damaged or misnamed)"
    try:
        rd = PdfReader(raw)
        text, (shown, unmapped, images), pages = rd.text()
    except PdfLocked as ex:
        return None, str(ex)
    except Exception:                    # best effort: a broken PDF must never break a listing
        text, shown, unmapped, images, pages = "", 0, 0, 0, 0
    text = unicodedata.normalize("NFKC", text)
    if shown and unmapped > shown * 0.5:
        return None, "PDF with encoded fonts (its text can't be read - try copy/paste in a PDF viewer)"
    if text.strip() and _readable(text) > 0.6:
        return text, None
    if shown == 0 and images:
        return None, "scanned PDF (only page images, no text layer - needs OCR)"
    if pages and shown == 0:
        return None, "PDF with no text"
    old = _pdf_text_simple(raw)
    if old.strip() and _readable(old) > 0.8:
        return old, None
    return None, "PDF could not be read (damaged or unusual format)"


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
            return pdf_text(raw)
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



# ---------- 1.12.1: view codes (Chokepoint Labs) ----------
# Every list or view gets a 3-character code for this run, shown in the prompt: goto <code> brings it back.
CODE_ALPHABET = "0123456789abcdefghjkmnpqrtuvwxy"      # 31 characters: no i l o s z (they look like 1 1 0 5 2)
CODE_LOOKALIKE = {"o": "0", "i": "1", "l": "1", "s": "5", "z": "2"}
VIEWS_KEPT = 200                                       # the newest 200 views can be recalled; codes are never reused
_MOTION_RE = re.compile(r"\033\[(\?25[hl]|\d*[A-HJKF])")


def norm_code(text):
    """'F7B' -> 'f7b'; look-alike letters that codes never use become their digit ('o' -> '0')."""
    t = text.strip().lower()
    return "".join(CODE_LOOKALIKE.get(ch, ch) for ch in t)


# ---------- 1.12.5: one 'limit' switch for every list (Chokepoint Labs) ----------
LIMIT_SIDE = {"t": "top", "top": "top", "first": "top", "b": "bottom", "bottom": "bottom", "bot": "bottom",
              "last": "bottom"}
LIMIT_KEY = {"s": "size", "size": "size", "big": "size", "a": "age", "age": "age", "old": "age", "oldest": "age",
             "d": "date", "date": "date", "new": "date", "newest": "date", "n": "name", "name": "name",
             "f": "files", "files": "files", "count": "files", "p": "path", "path": "path"}
LIMIT_WORDS = ("limit", "lim", "--limit")


def parse_limit(line):
    """'inactive 2y limit t s 15' -> ('inactive 2y', {'side': 'top', 'key': 'size', 'n': 15}, None).
    The limit word and the words after it that belong to it (t/b, a sort key, a number) come out, in any order;
    everything else stays for the command. No limit -> (line, None, None); a bad one -> (line, None, message)."""
    words = line.split()
    idx = [i for i, w in enumerate(words) if w.lower() in LIMIT_WORDS]
    if not idx or words[0].lower() in ("help", "?"):
        return line, None, None
    i = idx[0]
    spec, j = {}, i + 1
    while j < len(words) and len(spec) < 3:
        w = words[j].lower()
        if w.isdigit() and "n" not in spec:
            spec["n"] = max(1, int(w))
        elif w in LIMIT_SIDE and "side" not in spec:
            spec["side"] = LIMIT_SIDE[w]
        elif w in LIMIT_KEY and "key" not in spec:
            spec["key"] = LIMIT_KEY[w]
        else:
            break
        j += 1
    if not spec:
        return line, None, ("limit needs how many and/or an order, e.g.  limit 15   limit t s 15   limit b a 10"
                            "   (help limit)")
    spec.setdefault("side", "top")
    rest = words[:i] + words[j:]
    return " ".join(rest), spec, None


def limit_words(spec):
    """{'side': 'top', 'key': 'size', 'n': 15} -> 'top 15 by size' (plain words for the screen)."""
    what = {"size": "by size (biggest)", "age": "by age (oldest)", "date": "by date (newest)", "name": "by name (A-Z)",
            "files": "by file count (most)", "path": "by path (A-Z)"}
    rev = {"size": "by size (smallest)", "age": "by age (newest)", "date": "by date (oldest)", "name": "by name (Z-A)",
           "files": "by file count (fewest)", "path": "by path (Z-A)"}
    n = spec.get("n")
    head = "%s%s" % (spec["side"], " %d" % n if n else "")
    if spec.get("key"):
        return "%s %s" % (head, (what if spec["side"] == "top" else rev)[spec["key"]])
    return "%s in the list's own order" % head


# ---------- 1.16.2: review ratings (Chokepoint Labs) ----------
# A rating sits next to a file or folder in dsize's own data folder, never in the file itself: review.gz, gzip
# text, one line per item, grouped by drive so each path is stored once and short:
#     dsize-review 1
#     @C:\
#     3<TAB>Users\me\Videos\a.mp4<TAB>123456<TAB>1702000000<TAB>9f2c4e1a0b3d5c7e
#     D<TAB>Users\me\Old stuff<TAB>9912<TAB>1702000000<TAB>/14
# fields: rating (0-5, K, D), path below the drive, size, modified time, and the fingerprint: the first 16 hex
# digits of quick_hash (files; empty when it could not be read, e.g. an online-only cloud file) or '/' and the
# file count (folders). The fingerprint is how a rating finds its file again after it moved outside dsize.
RATINGS = ("5", "4", "3", "2", "1", "0", "K", "D")          # also the order lists and the status use
RATING_SAY = {"5": "must keep", "0": "worst, no reason to keep", "K": "keep", "D": "delete"}
RATING_WORDS = {"KEEP": "K", "DEL": "D", "DELETE": "D"}
RATING_TOKEN = re.compile(r"^\*[0-5kd]$", re.I)
REVIEW_FILE = "review.gz"


def norm_rating(word):
    """'*3', '3', 'k', '*D', 'keep' -> '3' / 'K' / 'D'; anything else -> None."""
    w = (word or "").strip().lstrip("*").upper()
    return w if w in RATINGS else RATING_WORDS.get(w)


def _rv_key(p):
    return os.path.normcase(os.path.normpath(disp(p))).rstrip("\\/")


def _rv_split(p):
    """'C:\\Users\\a.mp4' -> ('C:\\', 'Users\\a.mp4'); '/home/a' -> ('/', 'home/a'); UNC keeps \\\\server\\share\\."""
    p = os.path.normpath(disp(p))
    drive, rest = os.path.splitdrive(p)
    return (drive.rstrip("\\/") + os.sep if drive else os.sep), rest.strip("\\/")


RV_BIN_DIRS = ("$recycle.bin", "recycler", "$recycle")


def in_recycle_bin(p):
    """Is p inside a Recycle Bin folder? A rated file there was deleted: it counts as missing, never as found."""
    parts = os.path.normcase(os.path.normpath(disp(p))).replace("/", "\\").split("\\")
    return any(x.lower() in RV_BIN_DIRS for x in parts)


class ReviewStore(object):
    """The ratings, loaded from review.gz (again only when the file changed on disk, e.g. by another dsize window)."""

    def __init__(self, fn):
        self.fn = fn
        self.items = collections.OrderedDict()     # _rv_key(path) -> entry dict
        self.stamp = None
        self.checked = 0.0

    def load(self, force=False):
        now = time.time()
        if not force and now - self.checked < 1.0:
            return self
        self.checked = now
        try:
            st = os.stat(self.fn)
        except OSError:
            if self.stamp is not None:
                self.items, self.stamp = collections.OrderedDict(), None
            return self
        if not force and self.stamp == (st.st_mtime, st.st_size):
            return self
        import gzip
        items = collections.OrderedDict()
        try:
            with gzip.open(self.fn, "rt", encoding="utf-8", newline="\n") as f:
                anchor = ""
                for line in f:
                    line = line.rstrip("\n")
                    if not line or line.startswith("dsize-review"):
                        continue
                    if line.startswith("@"):
                        anchor = line[1:]
                        continue
                    parts = line.split("\t")
                    if len(parts) < 5 or parts[0] not in RATINGS:
                        continue
                    p = anchor + parts[1]
                    fp = parts[4]
                    e = {"path": p, "r": parts[0], "size": int(parts[2] or 0), "mtime": int(parts[3] or 0),
                         "type": "folder" if fp.startswith("/") else "file"}
                    if e["type"] == "folder":
                        e["files"] = int(fp[1:] or 0)
                    else:
                        e["fp"] = fp
                    items[_rv_key(p)] = e
        except (OSError, ValueError, EOFError):
            pass                     # a damaged file: keep what could be read (the next save writes it clean)
        self.items, self.stamp = items, (st.st_mtime, st.st_size)
        return self

    def save(self):
        import gzip
        groups = collections.OrderedDict()
        for e in sorted(self.items.values(), key=lambda e: e["path"].lower()):
            a, rel = _rv_split(e["path"])
            groups.setdefault(a, []).append((rel, e))
        lines = ["dsize-review 1"]
        for a, rows in groups.items():
            lines.append("@" + a)
            for rel, e in rows:
                fp = "/%d" % e.get("files", 0) if e["type"] == "folder" else e.get("fp", "")
                lines.append("%s\t%s\t%d\t%d\t%s" % (e["r"], rel, e.get("size") or 0, int(e.get("mtime") or 0), fp))
        data = ("\n".join(lines) + "\n").encode("utf-8")
        os.makedirs(os.path.dirname(self.fn), exist_ok=True)
        tmp = self.fn + ".tmp"
        with open(tmp, "wb") as raw:
            with gzip.GzipFile(filename="", mode="wb", fileobj=raw, compresslevel=9, mtime=0) as f:
                f.write(data)
        os.replace(tmp, self.fn)
        st = os.stat(self.fn)
        self.stamp, self.checked = (st.st_mtime, st.st_size), time.time()

    def size_on_disk(self):
        try:
            return os.path.getsize(self.fn)
        except OSError:
            return 0

    def rating(self, p):
        e = self.items.get(_rv_key(p))
        return e["r"] if e else None

    def get(self, p):
        return self.items.get(_rv_key(p))

    def put(self, e):
        self.items[_rv_key(e["path"])] = e

    def forget(self, p):
        return self.items.pop(_rv_key(p), None)

    def follow(self, old, new):
        """Something moved/renamed from old to new: ratings at or under old move along. Returns how many."""
        o = _rv_key(old)
        moved = []
        for k, e in list(self.items.items()):
            if k == o or k.startswith(o + os.sep):
                rest = os.path.normpath(disp(e["path"]))[len(o):].lstrip("\\/")
                del self.items[k]
                e["path"] = os.path.join(new, rest) if rest else new
                moved.append(e)
        for e in moved:
            self.put(e)
        return len(moved)

    def drop(self, paths):
        """Items deleted through dsize: their ratings (and any under a deleted folder) go. Returns how many."""
        keys = [_rv_key(p) for p in paths]
        gone = [k for k in self.items if any(k == d or k.startswith(d + os.sep) for d in keys)]
        for k in gone:
            del self.items[k]
        return len(gone)


_REVIEW_STORES = {}


def review_store():
    """The ratings of this data folder (one store per data folder, loaded again when the file changed)."""
    fn = os.path.join(data_dir(), REVIEW_FILE)
    s = _REVIEW_STORES.get(fn)
    if s is None:
        s = _REVIEW_STORES[fn] = ReviewStore(fn)
    return s.load()


def file_fingerprint(p, st=None):
    """First 16 hex digits of quick_hash, or '' for files that can't or shouldn't be read (online-only cloud
    files would be downloaded by reading them)."""
    try:
        st = st or os.stat(lp(p))
        if getattr(st, "st_file_attributes", 0) & CLOUD_ATTRS:
            return ""
        return quick_hash(p, st.st_size)[:16]
    except OSError:
        return ""


class _Quiet(object):
    """sys.stdout while a limited command runs: its list is kept back (dsize prints the limited one instead),
    but progress lines (\\r, cursor moves, side threads) still reach the screen."""
    def __init__(self, real):
        self.real = real
        self.parts = []

    def write(self, text):
        if text and ("\r" in text or _MOTION_RE.search(text) or
                     threading.current_thread() is not threading.main_thread()):
            return self.real.write(text)
        self.parts.append(text)
        return len(text)

    def flush(self):
        return self.real.flush()

    def __getattr__(self, name):
        return getattr(self.real, name)

    def text(self):
        return "".join(self.parts)


class _Capture(object):
    """sys.stdout while a command runs: passes everything through and keeps a copy of the plain printed lines
    (not the live progress lines, which redraw with \\r and cursor moves), so goto can show a list again."""
    MAX = 400000

    def __init__(self, real):
        self.real = real
        self.parts = []
        self.size = 0
        self.cut = False

    def write(self, text):
        if text and "\r" not in text and not _MOTION_RE.search(text) and \
                threading.current_thread() is threading.main_thread():
            if self.size + len(text) <= self.MAX:
                self.parts.append(text)
                self.size += len(text)
            else:
                self.cut = True
        return self.real.write(text)

    def __getattr__(self, name):
        return getattr(self.real, name)

    def lines(self):
        return "".join(self.parts).splitlines()


class TidyMixin(object):
    """1.17 commands for the browser: history, undo, rename (many), tweak, safepoint, lock, unlock, longpaths."""

    # --- history / undo ---
    def do_history(self, arg):
        """history [all] | history <#>   what dsize did to files, newest last (numbered for  undo <#>)
                 Every rename, move, copy, paste, collect, keep, delete, restore, bin restore, mkdir, bridge, seal,
                 lock and tweak is written to one history (history.jsonl in the data folder), one entry per command.
                 history 3   shows every step of entry 3.  undo  takes back the newest entry that can be undone."""
        a = arg.strip().lower()
        batches = hist_load()
        if not batches:
            print("Nothing in the history yet - it starts with dsize 1.17.")
            return
        if a.isdigit() and getattr(self, "hist_list", None):
            n = int(a)
            if not 1 <= n <= len(self.hist_list):
                print("There is no entry %d in the history list (1-%d)." % (n, len(self.hist_list)))
                return
            want = self.hist_list[n - 1]
            b = [x for x in batches if x["id"] == want]
            if not b:
                print("That entry is no longer in the history.")
                return
            return self._hist_detail(n, b[0])
        shown = batches if a == "all" else batches[-20:]
        self.hist_list = [b["id"] for b in shown]
        print("%sHistory of file operations (newest last)%s" % (C["b"], C["x"]))
        for i, b in enumerate(shown, 1):
            state = ""
            if b["undone"]:
                state = T.c("meta", "  [undone%s]" % ("" if b["undone"] == "all" else ", partly"))
            elif not hist_can_undo(b):
                state = T.c("meta", "  [can't be undone]")
            elif b.get("undo_of"):
                state = T.c("meta", "  [an undo]")
            print("%s  %s  %s%s" % (T.num(i), T.date(time.strftime("%Y-%m-%d %H:%M", time.localtime(b["t"]))),
                                    hist_summary(b), state))
            if b["cmd"]:
                print("       %s" % T.c("meta", b["cmd"][:100]))
        if len(batches) > len(shown):
            print(T.c("meta", "  %d older entries: history all" % (len(batches) - len(shown))))
        print(T.hint("Use: history 3 (every step) | undo (the newest) | undo 3"))

    def _hist_detail(self, n, b):
        print("%sEntry %d: %s%s" % (C["b"], n, b["cmd"] or "(no command line)", C["x"]))
        for o in b["ops"][:self._cap(200)]:
            src, dst = o.get("src") or "", o.get("dst") or ""
            word = HIST_WORDS.get(o["op"], o["op"])
            if o["op"] == "attr":
                word = "changed %s" % ", ".join(sorted((o.get("new") or {}).keys()))
            where = ("%s %s %s" % (src, T.g("arrow"), dst)) if src and dst else (src or dst)
            print("  %-26s %s" % (word, where))
        if len(b["ops"]) > 200:
            print(T.c("meta", "  ... and %d more" % (len(b["ops"]) - 200)))
        if b["undone"]:
            print(T.c("meta", "Already undone%s." % ("" if b["undone"] == "all" else " (partly)")))
        elif hist_can_undo(b):
            print(T.hint("Take it back:  undo %d" % n))

    def do_undo(self, arg):
        """undo | undo <#>   take back the newest file operation (or entry # of  history)
                 Renames go back, moves go back, Recycle Bin items come back, copies and new files go to the Recycle
                 Bin, new empty folders go, changed dates and attributes go back. You see every step and type
                 UNDO n first. Steps that can't be undone are shown and left alone: a permanent delete, an emptied
                 Recycle Bin, a locked folder (use unlock). Nothing is ever overwritten."""
        a = arg.strip()
        batches = hist_load()
        if a:
            if not a.isdigit() or not getattr(self, "hist_list", None):
                print(T.hint("Use:  undo   (the newest)  or  history  first, then  undo 3"))
                return
            n = int(a)
            if not 1 <= n <= len(self.hist_list):
                print("There is no entry %d in the history list (1-%d)." % (n, len(self.hist_list)))
                return
            got = [b for b in batches if b["id"] == self.hist_list[n - 1]]
            if not got:
                print("That entry is no longer in the history.")
                return
            b = got[0]
            if b["undone"] == "all":
                print("Entry %d was undone already." % n)
                return
        else:
            cand = [x for x in batches if not x["undone"] and not x.get("undo_of")]
            if not cand:
                print("Nothing to undo.")
                return
            b = cand[-1]
            if not hist_can_undo(b):
                print("The newest file operation can't be undone: %s  (%s)." % (hist_summary(b), b["cmd"] or "?"))
                why = sorted(set(NO_UNDO.get(o["op"], "") for o in b["ops"]) - {""})
                if why:
                    print("  " + T.c("meta", "; ".join(why)))
                print(T.hint("history  lists older entries:  undo 3"))
                return
        self._undo_batch(b)

    def _bin_find(self, path, after):
        items = getattr(self, "_bin_cache", None)
        if items is None:
            try:
                items = read_bin()[0]
            except Exception:
                items = []
            self._bin_cache = items
        for it in items:
            if same_path(it.orig, path) and (it.deleted or 0) >= after - 120:
                return it
        return None

    def _undo_plan(self, b):
        """[(op, label, problem or None)] in the order they run (newest step first)."""
        steps = []
        made = set(os.path.normcase(o.get("dst") or "") for o in b["ops"] if o["op"] == "mkdir")
        for o in reversed(b["ops"]):
            k, src, dst, t = o["op"], o.get("src") or "", o.get("dst") or "", o.get("type") or ""
            why, label = None, ""
            if k in NO_UNDO:
                why, label = "can't be undone: %s" % NO_UNDO[k], "%s %s" % (HIST_WORDS[k], src or dst)
            elif k in ("rename", "move"):
                label = "%s %s %s %s" % ("rename back" if k == "rename" else "move back", dst, T.g("arrow"),
                                         os.path.basename(src) if k == "rename" else src)
                if not os.path.lexists(lp(dst)):
                    why = "not at %s any more" % dst
                elif os.path.lexists(lp(src)) and os.path.normcase(src) != os.path.normcase(dst):
                    why = "something is at %s now - nothing is overwritten" % src
            elif k in ("copy", "make", "binrestore"):
                nobin = (not IS_WIN) or bool(no_recycle_bin(dst))
                label = "%s %s" % ("delete PERMANENTLY (no Recycle Bin there)" if nobin else "to the Recycle Bin", dst)
                if not os.path.lexists(lp(dst)):
                    why = "already gone"
                elif k == "copy" and src and not os.path.lexists(lp(src)):
                    why = "the original is gone, so this copy is the only one - left alone"
                elif o.get("mt") and t == "file" and abs((hist_mtime(dst) or 0) - o["mt"]) > 2:
                    why = "changed since - left alone"
                elif protected_reason(dst):
                    why = "protected (%s)" % protected_reason(dst)
            elif k == "recycle":
                label = "back from the Recycle Bin %s %s" % (T.g("arrow"), src)
                if os.path.lexists(lp(src)):
                    why = "something is at %s now - nothing is overwritten" % src
                elif not IS_WIN:
                    why = "the Recycle Bin is only on Windows"
                elif self._bin_find(src, o.get("t") or 0) is None:
                    why = "not in the Recycle Bin any more"
            elif k == "mkdir":
                label = "remove the new folder %s" % dst
                if not os.path.isdir(lp(dst)):
                    why = "already gone"
                elif [x for x in os.listdir(lp(dst)) if os.path.normcase(os.path.join(dst, x)) not in made]:
                    why = "not empty any more - left alone"
            elif k == "rmdir":
                label = "make the folder again %s" % dst
                if os.path.lexists(lp(dst)):
                    why = "already there"
            elif k == "link":
                label = "remove the link %s" % dst
                if not is_link(dst) and not (dst.lower().endswith(".lnk") and os.path.isfile(lp(dst))) and \
                        o.get("kind") != "hardlink":
                    why = "not a link any more"
                elif not os.path.lexists(lp(dst)):
                    why = "already gone"
            elif k == "attr":
                label = "put back %s on %s" % (", ".join(sorted((o.get("old") or {}).keys())), src)
                if not os.path.lexists(lp(src)):
                    why = "not there any more"
            else:
                why, label = "can't be undone", "%s %s" % (k, src or dst)
            steps.append((o, label, why))
        return steps

    def _undo_batch(self, b):
        self._bin_cache = None
        steps = self._undo_plan(b)
        ok = [s for s in steps if not s[2]]
        print("%sUndo: %s%s" % (C["b"], b["cmd"] or hist_summary(b), C["x"]))
        print(T.c("meta", "  from %s" % time.strftime("%Y-%m-%d %H:%M", time.localtime(b["t"]))))
        for i, (o, label, why) in enumerate(steps[:self._cap(200)], 1):
            if why:
                print("  %s  %s  %s" % (T.num(i), label, T.c("warn", "- " + why)))
            else:
                print("  %s  %s" % (T.num(i), label))
        if len(steps) > 200:
            print(T.c("meta", "  ... and %d more steps" % (len(steps) - 200)))
        if not ok:
            print("Nothing here can be undone now.")
            return
        if len(ok) < len(steps):
            print(T.c("warn", "%d of %d steps can't be undone and are left alone." % (len(steps) - len(ok), len(steps))))
        phrase = "UNDO %d" % len(ok)
        if any(o["op"] in ("copy", "make", "binrestore") and "PERMANENTLY" in label for o, label, why in ok):
            phrase += " PERMANENTLY"
        try:
            ans = input("%sType  %s  to go ahead (anything else cancels): %s" % (C["danger"], phrase, C["x"]))
        except (EOFError, KeyboardInterrupt):
            ans = ""
        if ans.strip() != phrase:
            print("Cancelled - nothing was changed.")
            return
        HIST_STATE["undo_of"] = b["id"]
        done = failed = 0
        renames = [(o["dst"], o["src"], o.get("type") or "") for o, label, why in ok if o["op"] == "rename"]
        if renames:
            d, f = rename_pairs([(x, y) for x, y, t in renames])
            types = dict((x, t) for x, y, t in renames)
            for old, new in d:
                log_action("undo-rename", 0, old, "-> %s" % new)
                hist_add("rename", old, new, types.get(old, ""))
                print("  %s  %s %s %s" % (T.c("ok", "done"), old, T.g("arrow"), os.path.basename(new)))
            for old, err in f:
                print("  %sFAILED%s %s - %s" % (C["r"], C["x"], old, err))
            self._renamed_tree(d, types)
            done, failed = done + len(d), failed + len(f)
        for o, label, why in ok:
            if o["op"] == "rename":
                continue
            err = self._undo_one(o)
            if err:
                failed += 1
                print("  %sFAILED%s %s - %s" % (C["r"], C["x"], label, err))
            else:
                done += 1
                print("  %s  %s" % (T.c("ok", "done"), label))
        HIST_STATE["undo_of"] = None
        self._bin_cache = None
        by = HIST_STATE["batch"] or ""
        if done:
            hist_mark(b["id"], "all" if done == len(steps) else "partly", by)
        print("%d of %d step%s undone." % (done, len(ok), "" if len(ok) == 1 else "s"))
        self.gen += 1
        if self.cache_file:
            save_cache(self.cache_file, self.top_node, self.sc, rotate=False)
        self.set_prompt()

    def _undo_one(self, o):
        """Run one undo step. Returns None or an error text; keeps the open scan and mem in step."""
        k, src, dst, t, sz = o["op"], o.get("src") or "", o.get("dst") or "", o.get("type") or "", o.get("size") or 0
        try:
            if k == "move":
                os.makedirs(lp(os.path.dirname(src.rstrip("\\/"))), exist_ok=True)
                if os.path.lexists(lp(src)):
                    return "something is at %s now" % src
                if same_volume(dst, os.path.dirname(src.rstrip("\\/"))):
                    os.rename(lp(dst), lp(src))
                else:
                    shutil.move(lp(dst), lp(src))
                prune_holding([dst])
                log_action("undo-move", sz, dst, "-> %s" % src)
                hist_add("move", dst, src, t, sz)
                if inside(dst, self.top_node.path()):
                    self._forget(dst, "undo", sz)
                self._tree_add(t or ("folder" if os.path.isdir(lp(src)) else "file"), src)
                self._mem_follow(dst, src)
            elif k in ("copy", "make", "binrestore"):
                nobin = (not IS_WIN) or bool(no_recycle_bin(dst))
                err = remove_path(dst) if nobin else recycle(dst)
                if err:
                    return err
                log_action("undo-" + k, sz, dst, "deleted permanently" if nobin else "to the Recycle Bin")
                hist_add("perma" if nobin else "recycle", dst, "", t, sz)
                if inside(dst, self.top_node.path()):
                    self._forget(dst, "undo", sz)
            elif k == "recycle":
                self._bin_cache = None
                it = self._bin_find(src, o.get("t") or 0)
                if it is None:
                    return "not in the Recycle Bin any more"
                os.makedirs(lp(os.path.dirname(src.rstrip("\\/"))), exist_ok=True)
                if os.path.lexists(lp(src)):
                    return "something is at %s now" % src
                if same_volume(it.data, os.path.dirname(src.rstrip("\\/"))):
                    os.rename(lp(it.data), lp(src))
                else:
                    shutil.move(lp(it.data), lp(src))
                try:
                    os.remove(lp(it.info))
                except OSError:
                    pass
                log_action("undo-recycle", it.size, src, "back from the Recycle Bin")
                hist_add("binrestore", src, src, "folder" if it.is_dir else "file", it.size, mt=hist_mtime(src))
                self._tree_add("folder" if it.is_dir else "file", src)
            elif k == "mkdir":
                os.rmdir(lp(dst))
                log_action("undo-mkdir", 0, dst, "removed")
                hist_add("rmdir", "", dst, "folder")
                node = find_node(self.top_node, dst)
                if node is not None and node.parent is not None:
                    node.parent.children.pop(node.name, None)
            elif k == "rmdir":
                os.makedirs(lp(dst))
                hist_add("mkdir", "", dst, "folder")
                self._tree_node_for(dst)
            elif k == "link":
                err = remove_path(dst)
                if err:
                    return err
                log_action("undo-bridge", 0, dst, "link removed")
                hist_add("unlink", src, dst, "", 0, kind=o.get("kind"))
            elif k == "attr":
                old, new = o.get("old") or {}, o.get("new") or {}
                set_attrs(src, old)
                log_action("undo-tweak", 0, src, json.dumps(old))
                hist_add("attr", src, "", t, 0, old=new, new=old)
                self._mtime_follow(src)
            else:
                return "can't be undone"
        except (OSError, shutil.Error) as ex:
            return str(ex) + busy_note(ex, src or dst)
        return None

    # --- rename: one or many ---
    REN_SEL = re.compile(r"^(all|\d+(-\d+)?(,(\d+(-\d+)?)?)*)$", re.I)

    def do_rename(self, arg):
        r"""rename <#> <new name>          one item from the last list (ls, top, find, mem ...)
                 rename <#s|all|mem [#s|@word]|review ...> <rules> [dry] [system]   many at once
                 Rules (stack them, they run left to right on the name without its extension):
                   replace "IMG_" "Holiday "    remove " - Copy"     regex "(\d+)" "#\1"
                   prefix "2024 "  suffix " old"  number [1|001] [step 2] [front]   upper | lower | title | tidy
                   ext lower | ext upper | ext .jpg | ext none      (the extension)
                   a template: "{date} {name}"  "Trip {n:03}"  "{taken:yyyy-mm-dd} {n}"  "{artist} - {title}"
                   fields: {name} {n} {date} {taken} {year} {artist} {title} {album} {folder} {ext}
                   dates: yyyy yy mm dd hh nn (minutes) ss, e.g. {date:yyyymmdd}
                 rename 1-20 Holiday            the same name for many: Holiday 01, Holiday 02 ...
                 tidy takes away (1), - Copy, Copy of, double spaces and characters Windows refuses.
                 Numbers follow the order of the list (sort date first to number by date).
                 You always see old -> new first. Problems are marked and nothing is renamed while there are any:
                 two items with one name, a name already taken, a name Windows refuses, a path over 260 characters
                 (when long paths are off), protected items. dry = preview only. Type RENAME n to go ahead.
                 Two passes through temporary names, so swapping names works. undo puts every name back.
                 System and program files need the word system."""
        toks = rename_tokens(arg)
        flags = set()
        while toks and not toks[-1][1] and toks[-1][0].lower() in ("dry", "system", "preview"):
            flags.add("dry" if toks[-1][0].lower() == "preview" else toks[-1][0].lower())
            toks.pop()
        if not toks:
            print(T.hint('Use:  rename 3 Holiday 2024 | rename 1-10 replace "IMG_" "Trip " | rename all "{date} {name}"'
                         ' | help rename'))
            return
        i, sel = 0, []
        w0 = toks[0][0].lower() if not toks[0][1] else ""
        if w0 == "mem":
            sel, i = ["mem"], 1
            while i < len(toks) and not toks[i][1] and (self.REN_SEL.match(toks[i][0]) or toks[i][0].startswith("@")):
                sel.append(toks[i][0])
                i += 1
        elif w0 == "review":
            sel, i = ["review"], 1
            while i < len(toks) and not toks[i][1] and re.match(r"^(\*?[0-5kd-]|here|all|files|folders)$", toks[i][0], re.I):
                sel.append(toks[i][0])
                i += 1
        elif w0 == "last":
            sel, i = ["last"], 1
        else:
            while i < len(toks) and not toks[i][1] and self.REN_SEL.match(toks[i][0]):
                sel.append(toks[i][0])
                i += 1
        rest = toks[i:]
        if not sel or not rest:
            print(T.hint('Say which items and the new name:  rename 3 Holiday 2024   or   rename 1-10 replace "IMG_" "Trip "'))
            return
        try:
            rows = self._pick(" ".join(sel), "rename")
        except ValueError as ex:
            print("%s." % str(ex).capitalize())
            return
        if not rows:
            return
        rules, err = parse_rename_rules(rest)
        braces = any("{" in x for x, q in rest)
        if len(rows) == 1 and not flags and ((err and not braces) or (rules and rules[0][0] == "lit" and len(rules) == 1)):
            m = re.match(r"^\s*(?:mem\s+)?\S+\s+(.+?)\s*$", arg, re.I)       # the old one-item rename, as before
            return self._rename_one(rows[0], m.group(1).strip().strip('"') if m else rest[0][0], sel)
        if err:
            print("Can't read the rules: %s." % err)
            print(T.hint("help rename  shows them all with examples"))
            return
        self._rename_many(rows, rules, "dry" in flags, "system" in flags)

    do_ren = do_rename
    do_renames = do_rename

    def _rename_one(self, row, new, sel):
        num = sel[-1] if sel and sel[-1].isdigit() else "1"
        p = row[3].rstrip("\\/")
        if not os.path.lexists(lp(p)):
            self._gone(int(num) if num.isdigit() else 1, p)
            return
        t = "folder" if os.path.isdir(lp(p)) and not is_link(p) else "file"
        why = name_problem(new)
        if why:
            print("Can't use the name '%s': %s." % (new, why))
            return
        why = protected_reason(p)
        if why:
            print("Refusing to rename %s (%s)." % (p, why))
            return
        if same_path(p, self.top_node.path()):
            print("That is the folder this scan starts at - rename it in Explorer, then scan it again.")
            return
        target = os.path.join(os.path.dirname(p), new)
        if os.path.basename(p) == new:
            print("It is already called %s." % new)
            return
        if os.path.lexists(lp(target)) and not same_path(target, p):
            print("Refusing: something called %s is already in %s - nothing is overwritten. Pick another name."
                  % (new, os.path.dirname(p)))
            return
        if not longpaths_enabled() and len(disp(target)) > LONG_PATH:
            print("Refusing: the new path would be %d characters, and long paths are off in Windows, so many programs"
                  " could not open it. Pick a shorter name (help longpaths)." % len(disp(target)))
            return
        print("%sRename %s:%s" % (C["b"], t, C["x"]))
        print("  %s" % p)
        print("  %s %s" % (T.g("arrow"), target))
        if t == "file":
            a, b = os.path.splitext(p)[1].lower(), os.path.splitext(new)[1].lower()
            if a != b:
                print("%s  ! The extension changes from %s to %s: Windows may open it with another app, or not at"
                      " all.%s" % (C["y"], a or "(none)", b or "(none)", C["x"]))
        else:
            print("  %s" % T.c("meta", "Shortcuts, playlists and recent-file lists that point inside it will not find"
                                       " those files any more."))
        if cloud_service(p):
            print("  %s" % T.c("meta", "It is in %s: the name changes in the cloud too." % cloud_service(p)))
        try:
            ans = input("Rename it? [y/N] ")
        except (EOFError, KeyboardInterrupt):
            ans = ""
        if ans.strip().lower() not in ("y", "yes"):
            print("Cancelled - nothing was changed.")
            return
        try:
            if os.path.normcase(p) == os.path.normcase(target):
                done, failed = rename_pairs([(p, target)])       # only the case changes: via a temporary name
                if failed:
                    raise OSError(failed[0][1])
            else:
                os.rename(lp(p), lp(target))
        except OSError as ex:
            log_action("rename", 0, p, str(ex))
            print("%s Could not rename it: %s%s" % (T.mark("error"), ex, busy_note(ex, p) or
                                                   ("  (is it open in a program?  whouses shows which)" if IS_WIN else "")))
            return
        log_action("rename", row[1], p, "-> %s" % target)
        hist_add("rename", p, target, t, row[1])
        self._renamed_tree([(p, target)], {p: t}, quiet=False)
        print("%s renamed to %s" % (T.mark("done"), new) + T.c("meta", "   (undo puts the old name back)"))

    def _rename_many(self, rows, rules, dry, system):
        count = len(rows)
        plan, problems, same = [], 0, 0
        seen, srcs = {}, set(os.path.normcase(r[3].rstrip("\\/")) for r in rows)
        folders = [os.path.normcase(r[3].rstrip("\\/")) for r in rows if r[0] == "folder"]
        long_ok = longpaths_enabled()
        for i, (t, sz, mt, p) in enumerate(rows):
            p = p.rstrip("\\/")
            name = os.path.basename(p)
            why, notes, new = None, [], name
            if not os.path.lexists(lp(p)):
                why = "no longer there"
            else:
                t = "folder" if os.path.isdir(lp(p)) and not is_link(p) else "file"
                cache = {}

                def look(f, p=p, cache=cache, t=t):
                    if f == "mtime":
                        try:
                            return os.lstat(lp(p)).st_mtime
                        except OSError:
                            return time.time()
                    if f == "folder":
                        return os.path.basename(os.path.dirname(p))
                    if t != "file":
                        return None
                    if "m" not in cache:
                        cache["m"] = self._meta_for(p)
                    return cache["m"].get(f)
                new, notes, why = rename_apply(rules, t, name, i, count, look)
                np = os.path.normcase(p)
                if why:
                    pass
                elif protected_reason(p):
                    why = "protected (%s)" % protected_reason(p)
                elif same_path(p, self.top_node.path()):
                    why = "the folder this scan starts at - rename it in Explorer"
                elif not system and system_reason(p, is_file=(t == "file")):
                    why = "system or program file (%s) - add  system  to include it" % system_reason(p, is_file=(t == "file"))
                elif any(np != f and np.startswith(f + os.sep) for f in folders):
                    why = "inside a selected folder - rename the folder and its contents separately"
                elif new == name:
                    same += 1
                else:
                    why = name_problem(new)
                    target = os.path.join(os.path.dirname(p), new)
                    key = os.path.normcase(target)
                    if why is None and key in seen:
                        why = "would have the same name as #%d" % (seen[key] + 1)
                    elif why is None and os.path.lexists(lp(target)) and key not in srcs:
                        why = "%s already exists - nothing is overwritten" % new
                    elif why is None and not long_ok and len(disp(target)) > LONG_PATH:
                        why = "the path would be %d characters (long paths are off: help longpaths)" % len(disp(target))
                    seen.setdefault(key, i)
            if why:
                problems += 1
            plan.append((t, sz, p, new, notes, why))
        changing = [x for x in plan if not x[5] and x[3] != os.path.basename(x[2])]
        dirs = set(os.path.dirname(x[2]) for x in plan)
        print("%sRename %d item%s%s%s" % (C["b"], count, "" if count == 1 else "s",
                                         (" in %s" % list(dirs)[0]) if len(dirs) == 1 else "", C["x"]))
        cap = self._cap(200)
        for i, (t, sz, p, new, notes, why) in enumerate(plan, 1):
            if i > cap and not why:
                continue
            name = os.path.basename(p) + (os.sep if t == "folder" else "")
            where = "" if len(dirs) == 1 else T.c("meta", "  in %s" % os.path.dirname(p))
            if why:
                print("  %s  %s  %s%s" % (T.num(i), name, T.c("error", "! " + why), where))
            elif new == os.path.basename(p):
                print("  %s  %s  %s%s" % (T.num(i), name, T.c("meta", "(no change)"), where))
            else:
                print("  %s  %s  %s  %s%s%s" % (T.num(i), name, T.g("arrow"), new, where,
                                                T.c("meta", "  (%s)" % "; ".join(sorted(set(notes)))) if notes else ""))
        if count > cap:
            print(T.c("meta", "  ... %d more not shown (problems are always shown)" % (count - cap)))
        print("%s%d to rename, %d unchanged, %d problem%s%s" % (C["b"], len(changing), same, problems,
                                                               "" if problems == 1 else "s", C["x"]))
        if problems:
            print("Nothing was renamed: fix the problems above, or leave those items out (e.g. rename 1-4,6 ...).")
            return
        if not changing:
            print("Nothing to rename - every name stays the same.")
            return
        if dry:
            print(T.hint("Preview only (dry) - nothing was renamed. Run it again without  dry  to rename."))
            return
        phrase = "RENAME %d" % len(changing)
        if any(cloud_service(x[2]) for x in changing):
            print("  %s" % T.c("meta", "Some are in a cloud-synced folder: the names change in the cloud too."))
        try:
            ans = input("%sType  %s  to go ahead (anything else cancels): %s" % (C["danger"], phrase, C["x"]))
        except (EOFError, KeyboardInterrupt):
            ans = ""
        if ans.strip() != phrase:
            print("Cancelled - nothing was changed.")
            return
        if not self._safepoint_before([(t, sz, None, p) for t, sz, p, new, notes, why in changing]):
            return
        pairs = [(p, os.path.join(os.path.dirname(p), new)) for t, sz, p, new, notes, why in changing]
        types = dict((p, t) for t, sz, p, new, notes, why in changing)
        sizes = dict((p, sz) for t, sz, p, new, notes, why in changing)
        done, failed = rename_pairs(pairs)
        for old, new in done:
            log_action("rename", sizes.get(old, 0), old, "-> %s" % new)
            hist_add("rename", old, new, types.get(old, ""), sizes.get(old, 0))
        for old, err in failed:
            log_action("rename", 0, old, err)
            print("  %sFAILED%s %s - %s" % (C["r"], C["x"], old, err + busy_note(err, old)))
        self._renamed_tree(done, types, quiet=False)
        print("%s %d of %d renamed.%s" % (T.mark("done" if not failed else "warn"), len(done), len(pairs),
                                          T.c("meta", "   undo puts every name back.") if done else ""))

    def _renamed_tree(self, done, types, quiet=True):
        """Renames happened: the open scan, the lists, mem and review ratings follow the new names."""
        if not done:
            return
        for old, new in done:
            node = find_node(self.top_node, old) if types.get(old) != "file" else None
            if node is not None and node.parent is not None and node is not self.top_node:
                node.parent.children.pop(node.name, None)
                node.name = os.path.basename(new)
                node.parent.children[node.name] = node
        olds = dict((os.path.normcase(os.path.normpath(o)), n) for o, n in done)
        dirs = [(os.path.normcase(os.path.normpath(o)), n) for o, n in done if types.get(o) != "file"]

        def fix(p):
            k = os.path.normcase(os.path.normpath(p))
            if k in olds:
                return olds[k]
            for o, n in dirs:
                if k.startswith(o + os.sep):
                    return os.path.join(n, os.path.normpath(p)[len(o) + 1:])
            return p
        for attr in ("big", "media", "docs"):
            lst = getattr(self.sc, attr, None)
            if lst:
                setattr(self.sc, attr, [tuple(b[:2]) + (fix(b[2]),) + tuple(b[3:]) for b in lst])
        desc, rows = self.last_rows
        if rows:
            self.last_rows = (desc, [(t, sz, mt, fix(p)) for t, sz, mt, p in rows])
        s = review_store()
        rv = 0
        if s.items:
            rv = sum(s.follow(o, n) for o, n in done)
            if rv:
                s.save()
        items = self._mem_load()
        mn = 0
        for it in items:
            np = fix(it["path"])
            if np != it["path"]:
                it.setdefault("origin", os.path.dirname(it["path"].rstrip("\\/")))
                it["path"] = np
                mn += 1
        if mn:
            self._mem_save(items)
        if not quiet and (rv or mn):
            print("  %s" % T.c("meta", "followed: %s" % ", ".join(x for x in (
                "%d mem item%s" % (mn, "" if mn == 1 else "s") if mn else "",
                "%d review rating%s" % (rv, "" if rv == 1 else "s") if rv else "") if x)))
        self.gen += 1
        if self.cache_file:
            save_cache(self.cache_file, self.top_node, self.sc, rotate=False)
        self.set_prompt()

    # --- tweak: dates and attributes ---
    def do_tweak(self, arg):
        r"""tweak <#s|all|mem ...> date from name | date from taken | date 2024-06-01 [14:30]   set the modified date
                 tweak <#s> readonly on|off | hidden on|off    the Windows attributes
                 ... dry   preview only.  Same preview and typed TWEAK n as rename; undo puts the old values back.
                 date from name reads 20240601, 2024-06-01, IMG_20240601_143000 ... in the file name;
                 date from taken uses the photo's taken date (EXIF)."""
        toks = arg.split()
        dry = bool(toks) and toks[-1].lower() in ("dry", "preview")
        if dry:
            toks.pop()
        low = [x.lower() for x in toks]
        k = next((j for j, x in enumerate(low) if x in ("date", "readonly", "read-only", "hidden")), None)
        if k is None or k == 0 or k + 1 >= len(toks):
            print(T.hint("Use:  tweak 1-5 date from name | tweak 3 date from taken | tweak all date 2024-06-01"
                         " | tweak 2 readonly off | tweak 2 hidden on"))
            return
        what, val = low[k], " ".join(toks[k + 1:])
        what = "readonly" if what == "read-only" else what
        try:
            rows = self._pick(" ".join(toks[:k]), "tweak")
        except ValueError as ex:
            print("%s." % str(ex).capitalize())
            return
        if not rows:
            return
        if what in ("readonly", "hidden"):
            if val.lower() not in ("on", "off", "yes", "no"):
                print(T.hint("Use:  tweak <#s> %s on   or   tweak <#s> %s off" % (what, what)))
                return
            if what == "hidden" and not IS_WIN:
                print("hidden is a Windows attribute.")
                return
            setv = val.lower() in ("on", "yes")
            key = "ro" if what == "readonly" else "hidden"
        else:
            key = "mtime"
            src = val.lower()
            fixed = None
            if src not in ("from name", "from taken", "from exif"):
                m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})(?:[ T](\d{1,2}):(\d{2}))?$", val.strip())
                if not m:
                    print(T.hint("Use:  tweak <#s> date from name | date from taken | date 2024-06-01 [14:30]"))
                    return
                y, mo, d, h, mi = [int(x) if x else 0 for x in m.groups()]
                try:
                    fixed = time.mktime((y, mo, d, h if m.group(4) else 12, mi, 0, 0, 0, -1))
                except (OverflowError, ValueError):
                    print("That date doesn't work.")
                    return
        plan, problems = [], 0
        for t, sz, mt, p in rows:
            p = p.rstrip("\\/")
            why, old, new = None, None, None
            try:
                old = get_attrs(p)
            except OSError:
                why = "no longer there"
            if why is None:
                why = protected_reason(p) and "protected (%s)" % protected_reason(p)
            if why is None and key == "mtime":
                if fixed is not None:
                    new = fixed
                elif src == "from name":
                    new = date_from_name(os.path.basename(p))
                    why = None if new else "no date in the name"
                else:
                    new = taken_time(self._meta_for(p).get("date_taken")) if t == "file" else None
                    why = None if new else "no taken date"
                if new and abs(new - old["mtime"]) < 1:
                    new = None
            elif why is None:
                new = setv if old[key] != setv else None
            if why:
                problems += 1
            plan.append((t, sz, p, old, new, why))
        label = {"mtime": "modified date", "ro": "read-only", "hidden": "hidden"}[key]

        def show(v):
            if key == "mtime":
                return time.strftime("%Y-%m-%d %H:%M", time.localtime(v))
            return "on" if v else "off"
        print("%sTweak %s of %d item%s%s" % (C["b"], label, len(plan), "" if len(plan) == 1 else "s", C["x"]))
        for i, (t, sz, p, old, new, why) in enumerate(plan[:self._cap(200)], 1):
            if why:
                print("  %s  %s  %s" % (T.num(i), p, T.c("error", "! " + why)))
            elif new is None:
                print("  %s  %s  %s" % (T.num(i), p, T.c("meta", "(no change)")))
            else:
                print("  %s  %s  %s %s %s" % (T.num(i), p, show(old[key]), T.g("arrow"), show(new)))
        go = [x for x in plan if not x[5] and x[4] is not None]
        print("%s%d to change, %d problem%s%s" % (C["b"], len(go), problems, "" if problems == 1 else "s", C["x"]))
        if problems:
            print("Nothing was changed: leave the problem items out (e.g. tweak 1-4,6 ...).")
            return
        if not go:
            print("Nothing to change.")
            return
        if dry:
            print(T.hint("Preview only (dry) - nothing was changed."))
            return
        phrase = "TWEAK %d" % len(go)
        try:
            ans = input("%sType  %s  to go ahead (anything else cancels): %s" % (C["danger"], phrase, C["x"]))
        except (EOFError, KeyboardInterrupt):
            ans = ""
        if ans.strip() != phrase:
            print("Cancelled - nothing was changed.")
            return
        done = 0
        for t, sz, p, old, new, why in go:
            try:
                set_attrs(p, {key: new})
            except OSError as ex:
                print("  %sFAILED%s %s - %s" % (C["r"], C["x"], p, ex))
                continue
            done += 1
            log_action("tweak", 0, p, "%s %s -> %s" % (label, show(old[key]), show(new)))
            hist_add("attr", p, "", t, 0, old={key: old[key]}, new={key: new})
            self._mtime_follow(p)
        print("%s %d of %d changed.%s" % (T.mark("done"), done, len(go), T.c("meta", "   undo puts them back.")))

    def _mtime_follow(self, p):
        """A file's date changed through dsize: the lists and the scan know it, so delete/move don't refuse it."""
        mt = hist_mtime(p)
        if mt is None:
            return
        k = os.path.normcase(p)
        desc, rows = self.last_rows
        if rows:
            self.last_rows = (desc, [(t, sz, mt if os.path.normcase(q) == k else m, q) for t, sz, m, q in rows])
        if getattr(self.sc, "big", None):
            self.sc.big = [(b[0], mt) + tuple(b[2:]) if os.path.normcase(b[2]) == k else b for b in self.sc.big]

    # --- safepoint ---
    def do_safepoint(self, arg):
        r"""safepoint [note]        make a Windows restore point now (needs admin: type  admin  first)
                 safepoint list | safepoint auto on|off | safepoint open | safepoint settings
                 A restore point covers Windows itself: system files, settings, programs and drivers. It does NOT
                 bring back your documents or photos, or anything on other drives - for those dsize has the Recycle
                 Bin, the holding folder and undo.
                 auto on (off by default): one is made before a delete, move or rename that touches system or program
                 files (the ones that need the word  system). Windows makes at most one restore point a day: when it
                 reuses a recent one, dsize says so. dsize never turns System Restore on and never changes its
                 settings; safepoint settings opens System Protection, safepoint open Windows' restore wizard.
                 dsize never restores by itself."""
        a = arg.strip()
        low = a.lower()
        if low in ("list", "ls"):
            if not IS_WIN:
                print("Restore points are a Windows feature.")
                return
            got = sr_list()
            if got is None or (not got and not is_elevated()):
                print("Windows shows the list of restore points to administrators only: type  admin, then"
                      " safepoint list there (or  safepoint open).")
                return
            if not got:
                print("No restore points on this PC.  safepoint  makes one; if System Restore is off, safepoint settings.")
                return
            for i, (seq, desc, when) in enumerate(got, 1):
                print("%s  %s  %s  %s" % (T.num(i), T.date(time.strftime("%Y-%m-%d %H:%M", time.localtime(when)) if when
                                                           else "?"), T.c("meta", "#%d" % seq), desc))
            print(T.hint("safepoint open  starts Windows' own restore wizard"))
            return
        if low.startswith("auto"):
            v = low[4:].strip()
            if v in ("on", "off"):
                save_setting("safepoint_auto", v == "on")
            on = bool(load_settings().get("safepoint_auto"))
            print("safepoint auto is %s%s" % ("ON" if on else "off", ": a restore point before delete/move/rename of"
                                              " system or program files" if on else " (the default)"))
            if on and not is_elevated():
                print(T.c("warn", "  dsize is not running as Administrator: it will ask before going on without one."))
            if v not in ("on", "off"):
                print(T.hint("Use:  safepoint auto on | safepoint auto off"))
            return
        if low in ("open", "settings"):
            if not IS_WIN:
                print("Restore points are a Windows feature.")
                return
            exe = "rstrui.exe" if low == "open" else "SystemPropertiesProtection.exe"
            try:
                import subprocess
                subprocess.Popen([os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", exe)])
                print("%s Opened %s." % (T.mark("done"), "Windows' System Restore wizard" if low == "open" else
                                         "System Protection (pick C:, then Configure)"))
            except OSError as ex:
                print("Could not open %s: %s" % (exe, ex))
            return
        ok, lines = safepoint_make("dsize: %s" % (a or "safepoint"))
        print("%s %s" % (T.mark("done" if ok else "warn"), lines[0]))
        for line in lines[1:]:
            print("  " + line)
        if ok:
            log_action("safepoint", 0, a or "safepoint", lines[0])

    def _safepoint_before(self, items):
        """safepoint auto: a restore point before a change that touches system/program files. False = cancel."""
        if not IS_WIN or not load_settings().get("safepoint_auto"):
            return True
        hits = [p for t, sz, mt, p in items if p and system_reason(p, is_file=(t == "file"), deep=False)]
        if not hits:
            return True
        print("safepoint auto: making a restore point first (system or program files are involved) ...")
        ok, lines = safepoint_make("dsize: before changing %s" % os.path.basename(hits[0].rstrip("\\/")))
        for line in lines:
            print("  " + line)
        if ok:
            return True
        try:
            ans = input("Go on without a restore point? [y/N] ")
        except (EOFError, KeyboardInterrupt):
            ans = ""
        if ans.strip().lower() in ("y", "yes"):
            return True
        print("Cancelled - nothing was changed.")
        return False

    # --- lock / unlock ---
    def _folder_arg(self, text):
        """'here', '#' from the last list or a path -> a folder path, or None (message printed)."""
        t = text.strip().strip('"')
        if not t or t.lower() == "here":
            return self.cur.path()
        if t.isdigit():
            desc, rows = self.last_rows
            if not rows:
                print("No list yet - ls first, then  lock 3")
                return None
            n = int(t)
            if not 1 <= n <= len(rows):
                print("There is no item %d in the last list (1-%d)." % (n, len(rows)))
                return None
            p = rows[n - 1][3].rstrip("\\/")
        else:
            p = norm_root(t if os.path.isabs(t) or t[1:2] == ":" else os.path.join(self.cur.path(), t))
        if p.lower().endswith(".dee") and os.path.isfile(lp(p)):
            p = os.path.dirname(p)
        if not os.path.isdir(lp(p)):
            print("%s is not a folder." % p)
            return None
        return p

    def do_lock(self, arg):
        r"""lock <#|folder|here>      lock a folder with a passphrase: it keeps its name, but everything inside is
                                   sealed into one file (LOCKED by dsize.dee) next to HOW TO UNLOCK.txt (your hint)
                 unlock <#|folder|here>    put everything back (asks the passphrase)
                 lock register | lock unregister   "Unlock with dsize" on the right-click menu of every folder
                                   (your Windows account only, no admin; on a folder that isn't locked it says so)
                 How it works: the .dee is written and read back in full first; only then are the originals deleted
                 PERMANENTLY (the Recycle Bin would keep readable copies), after you type LOCK n FILES.
                 Honest limits: a lost passphrase means the files are gone (no recovery, not even by dsize); the hint
                 is readable by anyone, so it must not give the passphrase away; on an SSD the deleted originals may
                 stay recoverable with special tools until the space is reused. It needs free space for one extra
                 copy while it works. System and program folders, drive roots, dsize's folder and folders with files
                 in use are refused."""
        a = arg.strip()
        low = a.lower()
        if low in ("register", "unregister"):
            if not IS_WIN:
                print("The right-click entry is for Windows.")
                return
            err = lock_register(low == "register")
            if err:
                print("%s Could not change it: %s" % (T.mark("warn"), err))
            elif low == "register":
                save_setting("lock_offer", None)
                print("%s Right-click any folder: Unlock with dsize (your Windows account only)." % T.mark("done"))
                print(T.c("meta", "  Runs: %s" % lock_open_command()))
            else:
                print("%s Unlock with dsize removed from the right-click menu." % T.mark("done"))
            return
        if not a:
            print(T.hint("Use:  lock <#|folder|here> | unlock <#|folder|here> | lock register   (help lock)"))
            if IS_WIN:
                print("Right-click Unlock with dsize: %s" % ("on (lock unregister removes it)" if lock_registered() else
                                                           "off (lock register)"))
            return
        folder = self._folder_arg(a)
        if folder is None:
            return
        why = lock_refusal(folder)
        if why:
            print("Refusing to lock %s: %s." % (folder, why))
            return
        kids = []
        for e in sorted(os.listdir(lp(folder)), key=str.lower):
            fp = os.path.join(folder, e)
            if is_link(fp):
                print("Refusing: %s holds a link (%s) - links can't be sealed. Move or remove it first." % (folder, e))
                return
            kids.append(("folder" if os.path.isdir(lp(fp)) else "file", fp))
        if not kids:
            print("%s is empty - nothing to lock." % folder)
            return
        entries, links, unread = seal_plan(kids)
        if links:
            print("Refusing: %s holds %d link%s inside - links can't be sealed." % (folder, links, "" if links == 1 else "s"))
            return
        if unread:
            print("Refusing: %d item%s can't be read (first: %s - %s)." % (len(unread), "" if len(unread) == 1 else "s",
                                                                          unread[0][0], unread[0][1]))
            return
        files = [e for e in entries if not e[2]]
        total = sum(e[3] for e in files)
        if IS_WIN:
            busy = find_users([e[1] for e in files][:2000])
            if busy:
                print("Refusing: %s %s files in this folder open - close %s first (whouses here shows them)."
                      % (", ".join(sorted(set(u["name"] for u in busy))[:3]), "has" if len(busy) == 1 else "have",
                         "it" if len(busy) == 1 else "them"))
                return
        free = free_space(folder)
        need = total * 1.01 + len(files) * 2048 + (1 << 20)
        if free is not None and need > free:
            print("%s Not enough free space: locking needs room for one extra copy, up to %s, and %s is free."
                  % (T.mark("warn"), hs(need), hs(free)))
            return
        fs = (fs_name(folder) or "").upper()
        if fs.startswith("FAT") and total > FAT_MAX:
            print("%s %s is on a %s drive, which can't hold one file over 4 GB." % (T.mark("warn"), folder, fs))
            return
        print("%sLock %s%s" % (C["danger"], folder, C["x"]))
        print("  %s file%s in %s folder%s, %s  %s" % (
            T.count(len(files)), "" if len(files) == 1 else "s", T.count(sum(1 for e in entries if e[2])),
            "" if sum(1 for e in entries if e[2]) == 1 else "s", T.size(hs(total), 0),
            T.c("meta", "(about %s)" % hms(total * 2 / 80e6)) if total > 4 * 1024 ** 3 else ""))
        print("  The folder keeps its name. Inside, only %s and %s stay." % (LOCK_NAME, LOCK_TXT))
        print(T.c("warn", "  ! The originals are deleted PERMANENTLY once the locked file checks out."))
        print(T.c("warn", "  ! There is NO recovery without the passphrase."))
        print(T.c("meta", "  (help lock: SSDs, hints, limits)"))
        phrase = "LOCK %d FILES" % len(files)
        try:
            ans = input("%sType  %s  to go ahead (anything else cancels): %s" % (C["danger"], phrase, C["x"]))
        except (EOFError, KeyboardInterrupt):
            ans = ""
        if ans.strip() != phrase:
            print("Cancelled - nothing was changed.")
            return
        pw = self._new_passphrase()
        if pw is None:
            return
        try:
            hint = input("Hint for HOW TO UNLOCK.txt (anyone can read it; Enter for none): ").strip()
        except (EOFError, KeyboardInterrupt):
            hint = ""
        if hint and (pw.lower() in hint.lower() or hint.lower() == pw.lower()):
            print("The hint contains the passphrase - left out.")
            hint = ""
        out = os.path.join(folder, LOCK_NAME)
        packed = mostly_packed(entries)
        job = Stamp("lock", total)
        job.start()
        try:
            shas = seal_write(out, entries, pw, compress=not packed, on_bytes=job.add,
                              on_file=lambda n: job.item(n.split("/")[-1]))
            size = os.path.getsize(lp(out))
            job.phase("check", size)
            job.item(LOCK_NAME)
            problem = seal_check(out, pw, shas, on_bytes=job.add)
        except KeyboardInterrupt:
            job.close()
            print("\n(cancelled - the half-written locked file was removed; nothing else changed)")
            return
        except (OSError, DeeError) as ex:
            job.close()
            print("%s Locking failed: %s. Nothing was deleted." % (T.mark("error"), ex))
            log_action("lock", total, folder, "FAILED: %s" % ex)
            return
        job.close()
        if problem:
            _drop_copy(out)
            print("%s The locked file did not check out (%s). It was removed; nothing was deleted." % (T.mark("error"),
                                                                                                     problem))
            log_action("lock", total, folder, "check failed: %s" % problem)
            return
        left = []
        for t, p in kids:
            err = remove_path(p)
            if err:
                left.append((p, err))
        try:
            with open(lp(os.path.join(folder, LOCK_TXT)), "w", encoding="utf-8", newline="") as f:
                f.write(lock_text(folder, hint))
        except OSError as ex:
            print("  %s" % T.c("warn", "%s could not be written: %s" % (LOCK_TXT, ex)))
        log_action("lock", total, folder, "ok -> %s" % out)
        hist_add("lock", folder, out, "folder", total)
        self._recount(folder)
        print("%s locked %s %s (%s file%s, %s)" % (T.mark("done" if not left else "warn"), T.c("error", T.g("locked")),
                                                   folder, "{:,}".format(len(files)), "" if len(files) == 1 else "s",
                                                   hs(total)))
        if left:
            print(T.c("warn", "  %d item%s could not be deleted (in use?): %s - %s. They are safe in the locked file;"
                              " delete them yourself." % (len(left), "" if len(left) == 1 else "s", left[0][0], left[0][1])))
        print(T.hint("Open it again:  unlock \"%s\"%s" % (folder, "   or right-click the folder: Unlock with dsize"
                                                             if IS_WIN else "")))
        self.last_rows = (None, [])
        self.last_list = []
        self._offer_lock_register()

    def _recount(self, folder):
        """lock / unlock changed everything inside folder: measure it again and fix the totals above it."""
        node = find_node(self.top_node, folder)
        if node is None:
            return
        k = os.path.normcase(os.path.normpath(folder))
        keep = lambda b: not os.path.normcase(b[2]).startswith(k + os.sep)
        for attr in ("big", "media", "docs"):
            lst = getattr(self.sc, attr, None)
            if lst:
                setattr(self.sc, attr, [b for b in lst if keep(b)])
        fsc, now = folder_now(folder)
        dsz, dfiles = now.size - node.size, now.files - node.files
        for c in now.children.values():
            c.parent = node
        node.children, node.own, node.size, node.files = now.children, now.own, now.size, now.files
        node.newest = max(node.newest or 0, now.newest or 0)
        n = node.parent
        while n is not None:
            n.size += dsz
            n.files += dfiles
            n = n.parent
        self.sc.scanned_bytes += dsz
        self.sc.scanned_files += dfiles
        if self.cur is not node and inside(self.cur.path(), folder):
            self.cur = find_node(self.top_node, self.cur.path()) or node
        if self.cache_file:
            save_cache(self.cache_file, self.top_node, self.sc, rotate=False)
        self.gen += 1
        self.set_prompt()

    def _offer_lock_register(self):
        if not IS_WIN or lock_registered() or load_settings().get("lock_offer") == "no":
            return
        try:
            ans = input("Add 'Unlock with dsize' to the right-click menu of folders? (your Windows account only)"
                        " [y/N] ")
        except (EOFError, KeyboardInterrupt):
            ans = ""
        if ans.strip().lower() in ("y", "yes"):
            err = lock_register(True)
            print("  %s" % ("Done: right-click a locked folder, Unlock with dsize." if not err else
                            "Could not add it: %s" % err))
        else:
            save_setting("lock_offer", "no")
            print("  " + T.hint("Not asked again. Later:  lock register"))

    def do_unlock(self, arg):
        """unlock <#|folder|here>   open a folder locked with  lock  (asks the passphrase; help lock)"""
        a = arg.strip()
        if not a:
            print(T.hint("Use:  unlock <#|folder|here>   e.g.  unlock 3   (numbers from the last list)"))
            return
        folder = self._folder_arg(a)
        if folder is None:
            return
        if not lock_file(folder):
            print("Not locked: %s has no %s." % (folder, LOCK_NAME))
            return
        res = unlock_flow(folder)
        if not res:
            return
        self._recount(folder)
        self.last_rows = (None, [])
        self.last_list = []
        print(T.hint("ls  shows it | lock \"%s\"  locks it again" % folder))

    # --- longpaths ---
    def do_longpaths(self, arg):
        r"""longpaths [here|#|folder]   paths over 260 characters and names other programs trip on (a space or dot at
                 the end, CON/NUL/COM1..., characters Windows refuses), as a numbered list: rename them from there.
                 It also says whether Windows' long path support (LongPathsEnabled) is on. dsize itself reads and
                 changes long paths either way, but many programs (and Explorer in places) can't open them while it is
                 off. Turning it on is a Windows setting (Group Policy or the registry, as Administrator) - dsize
                 doesn't change it. With it off, rename refuses new names that would pass 260 characters."""
        a = arg.strip()
        folder = self._folder_arg(a) if a else self.cur.path()
        if folder is None:
            return
        on = longpaths_enabled()
        if IS_WIN:
            print("Windows long path support: %s" % ("on" if on else "off (many programs can't open paths over 260"
                                                     " characters)"))
        print("Looking in %s ..." % folder)
        rows, why = [], {}
        job = Job("checking", total=None).start()
        n = 0
        try:
            for d, dirs, files in os.walk(lp(folder)):
                dd = disp(d)
                dirs[:] = [x for x in dirs if not is_link(os.path.join(d, x))]
                for name in list(dirs) + files:
                    n += 1
                    if n % 500 == 0:
                        job.set(n, name, "%d found" % len(rows))
                    p = os.path.join(dd, name)
                    w = path_trouble(p, name)
                    if w:
                        isdir = name in dirs
                        try:
                            st = os.lstat(lp(p))
                            sz, mt = (0 if isdir else st.st_size), st.st_mtime
                        except OSError:
                            sz, mt = 0, None
                        rows.append(("folder" if isdir else "file", sz, mt, p))
                        why[p] = w
                        if isdir and w.startswith("path is"):
                            dirs.remove(name)          # everything inside is longer still: the folder stands for it
        except KeyboardInterrupt:
            print("  (stopped - results are partial)")
        finally:
            job.close()
        if not rows:
            print("%s Nothing found: no path over 260 characters, no name other programs trip on (%s items checked)."
                  % (T.mark("done"), "{:,}".format(n)))
            return
        rows.sort(key=lambda r: (-len(r[3]), r[3].lower()))
        self.remember("longpaths %s" % folder, rows)
        print("%s%d item%s with long paths or awkward names (%s checked):%s" % (
            C["b"], len(rows), "" if len(rows) == 1 else "s", "{:,}".format(n), C["x"]))
        for i, (t, sz, mt, p) in enumerate(rows[:self._cap(200)], 1):
            print("  %s  %s%s  %s" % (self._rn(i, p), p, os.sep if t == "folder" else "", T.c("warn", "- " + why[p])))
        if len(rows) > 200:
            print(T.c("meta", "  ... and %d more" % (len(rows) - 200)))
        print(T.hint("Fix: rename 3 <shorter name> | rename 1-5 tidy | move <#s> to <a shorter folder>"))


class Browser(TidyMixin, cmd.Cmd):
    intro = None

    def __init__(self, root, sc, cache_file=None, min_mb=None):
        cmd.Cmd.__init__(self, completekey="tab" if T.tab else None)
        self.min_mb = min_mb
        self.scans = {}               # this session's scans: normcase(root) -> (root, sc, cache_file)
        self.drive_list = None
        self.views = collections.OrderedDict()   # 1.12.1: code -> saved view (newest VIEWS_KEPT)
        self.codes_used = set()                  # every code given out in this run (never reused)
        self.view_code = None                    # the code of the list the numbers refer to now
        self.gen = 0                             # goes up after delete/move/rescan: saved views may be out of date
        self._view_render = None
        self._in_goto = False
        self.hist, self.hpos, self._in_hist = [], -1, False   # 1.15.3: view codes in the order you saw them (prev/next)
        self._limit = None                       # 1.12.5: the limit spec while a limited command runs
        self._switch(root, sc, cache_file)

    def _switch(self, root, sc, cache_file):
        self.scans[os.path.normcase(sc.root)] = (root, sc, cache_file)
        self.top_node = self.cur = root
        self.sc = sc
        self.cache_file = cache_file
        self.prev = None
        self.last_list = []
        self.last_rows = (None, [])   # (description, [(type, size, mtime, path)])
        self.nav_desc = None          # 1.12: last_rows description while last_list is a folder list (bare numbers)
        self.dupes = None             # 1.12: the last dupes result (groups, keepers)
        self.view_code = None
        if not hasattr(self, "view"):
            self.view = "ls"          # 1.12: what cd/up/numbers show afterwards: "ls" or "tree"
        self.set_prompt()
        try:                          # 1.16.2: rated items that moved inside this scan get their rating back
            if review_store().items:
                self._rv_fix(quiet=True)
        except Exception:
            pass

    def _show_new(self):
        print()
        self.do_info("")
        print()
        self._show_here()

    # --- drives ---
    def do_drives(self, arg):
        """drives       list connected drives with size, free space and saved scans"""
        self.drive_list = list_drives()
        show_drives(self.drive_list, self.sc.root)
        print(T.hint("Switch with:  drive <#|letter|path>   e.g.  drive 2   drive D   drive E:\\Photos   (add --rescan to"
                     " rescan)"))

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
        """rescan       1.12: scan the folder you are in again, with everything under it, and update the totals
                 above it (quick when you only changed one folder). At the top of the scan: the whole scan.
rescan all     the whole scan again (what rescan did before 1.12)
rescan drive   the whole drive this folder is on
rescan changes 1.16: list again only the folders Windows' change journal says changed since the scan
               (seconds instead of a full scan; NTFS drives, Windows 10+). Done by itself when a saved
               scan is loaded; rescan changes off / on turns that automatic part off or on.
               refresh is the same as rescan. diff keeps comparing with the last full scan."""
        a = arg.strip().lower()
        self.gen += 1
        words = a.split()
        if words and words[0] in ("changes", "changed", "journal", "catchup", "catch-up", "quick"):
            if len(words) > 1 and words[1] in ("on", "off"):
                save_setting("catchup", words[1])
                print("  Catch-up when a saved scan is loaded: %s" % words[1])
                return
            if len(words) > 1 and words[1] in ("check", "verify", "test"):
                if catch_up_saved(self.top_node, self.sc, self.cache_file):
                    self._check_against_full_scan()
                    self.cur = find_node(self.top_node, self.cur.path()) or self.top_node
                return
            if catch_up_saved(self.top_node, self.sc, self.cache_file):
                self.cur = find_node(self.top_node, self.cur.path()) or self.top_node    # the folder may be gone now
                self.last_rows = (None, [])
                self.last_list = []
                self.dupes = None
                self.set_prompt()
                self._show_here()
            return
        if a in ("all", "full", "root", "scan", "everything", "whole") or (not a and self.cur is self.top_node):
            self._switch(*open_scan(self.sc.root, False, self.min_mb))
            return self._show_new()
        if a in ("drive", "disk", "volume"):
            if IS_WIN:
                drive = os.path.splitdrive(self.sc.root)[0]
                drive = drive + "\\" if drive.endswith(":") else drive
            else:
                drive = "/"
            if not drive or os.path.normcase(norm_root(drive)) == os.path.normcase(self.sc.root):
                self._switch(*open_scan(self.sc.root, False, self.min_mb))
                return self._show_new()
            return self.do_drive(drive + " --rescan")
        if a in ("here", "this", "."):
            a = ""
        if a:
            print(T.hint("rescan  (this folder and everything under it)  |  rescan all  (the whole scan)  |  rescan drive"
                         "  |  rescan changes"))
            return
        self._refresh()

    do_refresh = do_rescan

    def _refresh(self):
        """Rescan only the current folder's subtree and graft it into the tree (plan spec 12)."""
        node, sc = self.cur, self.sc
        here = node.path()
        if not os.path.isdir(lp(here)):
            print(T.hint("  %s %s is no longer there. Type  up , then  rescan ." % (T.mark("warn"), here)))
            return
        threads, how = pick_threads(here, SCAN_THREADS)
        sub = Scanner(here, getattr(sc, "min_mb", 10), threads=threads)
        sub.target = 0
        sub.stop_msg = "refresh stopped - the old figures for %s are kept" % (node.name or here)
        old_size, old_files = node.size, node.files
        sub._render = self._refresh_render(sub, node.name or here, old_size)
        new = sub.scan()                  # Ctrl+C: Scanner says so and the old subtree stays as it was
        # graft the fresh subtree into the tree
        old_dirs = self._count_dirs(node)
        node.children = new.children
        for k in node.children.values():
            k.parent = node
        old_newest = node.newest
        node.own, node.size, node.files, node.newest = new.own, new.size, new.files, new.newest
        d_size, d_files = node.size - old_size, node.files - old_files
        p = node.parent
        while p is not None:
            p.size += d_size
            p.files += d_files
            if node.newest >= old_newest:
                p.newest = max(p.newest, node.newest)
            else:                         # the newest file went away: work the date out again on the way up
                p.newest = max([k.newest for k in p.children.values()] + [self._own_newest(p)])
            p = p.parent
        sc.scanned_bytes += d_size
        sc.scanned_files += d_files
        sc.scanned_dirs += self._count_dirs(node) - old_dirs
        base = os.path.normcase(here.rstrip("\\/") + os.sep)
        keep = lambda b: not os.path.normcase(b[2]).startswith(base)
        for k in ("big", "media", "docs"):
            setattr(sc, k, [b for b in getattr(sc, k, []) if keep(b)] + list(getattr(sub, k, [])))
        first = not getattr(sc, "refreshes", None)
        sc.refreshes = list(getattr(sc, "refreshes", None) or []) + [(time.time(), here, sub.errors)]
        self.last_rows = (None, [])
        self.last_list = []
        self.dupes = None
        if self.cache_file:
            # the first refresh after a full scan keeps that full scan as the 'previous' one, so diff
            # shows what changed since the last full scan; later refreshes don't rotate again
            save_cache(self.cache_file, self.top_node, sc, rotate=first)
            if first:
                self.prev = None
        self.set_prompt()
        dot = " %s " % T.g("dot")
        change = "%s %s %s" % (hs(old_size), T.g("arrow"), hs(node.size))
        delta = node.size - old_size
        if delta:
            change += " (%s)" % T.c("ok" if delta < 0 else "error", hsd(delta))
        took = "%.1f s" % sub.elapsed
        name = T.c("eyes", node.name or here)
        if sub.errors:
            print("  %s %s %s refreshed with %s unreadable%s%s%s%s" % (
                T.c("brand.1", T.g("refresh")), T.mark("warn"), name, "{:,}".format(sub.errors), dot, change, dot, took))
        else:
            print("  %s %s %s refreshed%s%s%s%s files%s%s" % (
                T.c("brand.1", T.g("refresh")), T.mark("done"), name, dot, change, dot, "{:,}".format(node.files), dot,
                took))
        print("%s  (diff compares with the full scan of %s; ext and age stay as of that scan; rescan all redoes"
              " everything)%s" % (C["d"], fd(getattr(sc, "scanned_at", 0)), C["x"]))
        self._show_here()

    def _check_against_full_scan(self):
        """1.16 (rescan changes check): scan the whole thing again quietly and compare every folder's size and
        file count with the caught-up tree. Proves the catch-up on a real drive; changes nothing."""
        print("  checking: full scan of %s for comparison (nothing is saved)..." % self.sc.root)
        sc2 = Scanner(self.sc.root, getattr(self.sc, "min_mb", 10), quiet=True, threads=getattr(self.sc, "threads", 1))
        top2 = sc2.scan()

        def sizes(top):
            out, stack = {}, [top]
            while stack:
                n = stack.pop()
                out[os.path.normcase(n.path())] = (n.size, n.files)
                stack.extend(n.children.values())
            return out
        a, b = sizes(self.top_node), sizes(top2)
        diff = sorted((p for p in set(a) | set(b) if a.get(p) != b.get(p)), key=lambda p: (-p.count(os.sep), p))
        if not diff:
            print("  %s check passed: all %s folders match a full scan" % (T.mark("done"), "{:,}".format(len(a))))
            return
        print("  %s %s folder%s differ from a full scan (programs writing files right now cause some of this):"
              % (T.mark("warn"), "{:,}".format(len(diff)), "" if len(diff) == 1 else "s"))
        for p in diff[:8]:
            x, y = a.get(p), b.get(p)
            print("     %s  caught up: %s  full scan: %s" % (p, "%s/%s files" % (hs(x[0]), x[1]) if x else "missing",
                                                            "%s/%s files" % (hs(y[0]), y[1]) if y else "missing"))

    @staticmethod
    def _count_dirs(node):
        n, stack = 0, [node]
        while stack:
            x = stack.pop()
            n += 1
            stack.extend(x.children.values())
        return n

    @staticmethod
    def _own_newest(node):
        """Newest date of the files directly in one folder, read from disk (used after a refresh)."""
        newest = 0
        try:
            with os.scandir(lp(node.path())) as it:
                for e in it:
                    try:
                        st = e.stat(follow_symlinks=False)
                        attrs = getattr(st, "st_file_attributes", 0)
                        if e.is_dir(follow_symlinks=False) or attrs & CLOUD_ATTRS or \
                                Scanner.is_link(e, attrs, getattr(st, "st_reparse_tag", None)):
                            continue
                        newest = max(newest, st.st_mtime)
                    except OSError:
                        pass
        except OSError:
            pass
        return newest

    @staticmethod
    def _refresh_render(sub, name, old_size):
        """Dee's re-sweep (plan, Dee visual spec): one line, a 12-cell track, Dee going right to left over
        ground already cleaned, eyes spinning; held at 99% until done. Nothing for the first 0.3 s."""
        def render(tick):
            el = time.time() - sub.started
            if el < 0.3:
                return []
            done_b, done_f = sub._totals()
            frac = min(done_b / float(old_size), 0.99) if old_size else None
            pct = ("%3.0f%%" % (frac * 100)) if frac is not None else ""
            dot = " %s " % T.g("dot")
            if not T.animate:
                return ["  refreshing %s%s%s%s files%s%s" % (name, dot + pct if pct else "", dot, "{:,}".format(done_f), dot,
                                                         clock(sub.started, frac))]
            w = 12
            if frac is not None:
                pos = int(round((1 - frac) * w))
            else:
                pos = w - (tick // 2) % (w + 1)
            ahead = T.c("dust", T.g("stale") * pos)
            behind = "".join(T.brand(i, w, T.g("clean")) for i in range(w - pos))
            face = T.face("working", None, tick)
            return ["  %s %s  %s%s%s  %s  %s" % (T.c("brand.1", T.g("refresh")), T.c("eyes", name), ahead, face, behind,
                                                 T.c("meta", pct), T.c("meta", clock(sub.started, frac)))]
        return render

    def set_prompt(self):
        try:
            with open(os.path.join(data_dir(), "memory.json"), encoding="utf-8") as f:
                nmem = len(json.load(f))
        except (OSError, ValueError):
            nmem = 0
        pc, gc, xc = C["c"], C["g"], C["x"]
        cc = T.code("code") if xc else ""
        if IS_WIN and self.completekey and "readline" in sys.modules and xc:
            # pyreadline3 draws the prompt itself and only understands the 8 basic colours (it would read the
            # numbers in 256/24-bit codes as background colours)
            pc, gc = "\033[36m", "\033[32m"           # cc: the badge already uses only basic codes
        mem = " %s[mem %d]%s" % (gc, nmem, xc) if nmem else ""
        code = getattr(self, "view_code", None)
        mem += " (%s%s%s)" % (cc, code, xc if cc else "") if code else ""
        self.prompt = "%s%s%s [%s]%s > " % (pc, self.cur.path(), xc, hs(self.cur.size), mem)
        if not IS_WIN and self.completekey and "readline" in sys.modules:
            self.prompt = _ANSI_RE.sub(lambda m: "\001" + m.group(0) + "\002", self.prompt)   # GNU readline widths

    # --- Tab completion (pyreadline3 in the portable zip on Windows; GNU readline elsewhere) ---
    def preloop(self):
        if not self.completekey:
            return
        try:
            import readline
            readline.set_completer_delims(" \t\n")      # backslashes, colons and dots stay part of a path
            self.set_prompt()
        except Exception:
            self.completekey = None                    # no readline (plain Windows Python): no Tab, no message

    @staticmethod
    def _complete_tail(cands, line, text, endidx):
        """cands are whole arguments ('Program Files'). readline only replaces the last word, so return the part
        of each candidate from where that word starts (works for names with spaces)."""
        arg = line[line.find(" ") + 1:endidx].lstrip() if " " in line[:endidx] else ""
        off = len(arg) - len(text)
        low = arg.lower()
        out = sorted(set(c[off:] for c in cands if c.lower().startswith(low)), key=str.lower)
        return out[:200]

    def _path_cands(self, arg, dirs_only=True):
        base, _ = os.path.split(arg)
        try:
            names = os.listdir(lp(base or "."))
        except OSError:
            return []
        out = []
        for n in names:
            full = os.path.join(base, n) if base else n
            try:
                if os.path.isdir(lp(full)):
                    out.append(full + os.sep)
                elif not dirs_only:
                    out.append(full)
            except OSError:
                pass
        return out

    def complete_cd(self, text, line, begidx, endidx):
        try:
            arg = line[line.find(" ") + 1:endidx].lstrip()
            if any(ch in arg for ch in ("\\", "/", ":")):
                cands = self._path_cands(arg)
            else:
                cands = [k for k in self.cur.children] + ["..", "home"]
            return self._complete_tail(cands, line, text, endidx)
        except Exception:
            return []

    complete_tree = complete_cd

    def complete_drive(self, text, line, begidx, endidx):
        try:
            arg = line[line.find(" ") + 1:endidx].lstrip()
            if any(ch in arg for ch in ("\\", "/")) or len(arg) > 2:
                return self._complete_tail(self._path_cands(arg), line, text, endidx)
            cands = [d[0] for d in (self.drive_list or list_drives())] + ["--rescan"]
            return self._complete_tail(cands, line, text, endidx)
        except Exception:
            return []

    def complete_help(self, text, *args):
        return [n for n in self.completenames(text) if n not in ("EOF",)]

    def do_anim(self, arg):
        """anim [on|off]    turn Dee's animation on or off (no argument: switch it). Remembered for next time."""
        a = arg.strip().lower()
        if a in ("on", "yes", "1"):
            want = True
        elif a in ("off", "no", "0"):
            want = False
        elif not a:
            want = not T.animate
        else:
            print(T.hint("Use:  anim on   or   anim off"))
            return
        if T.plain and want:
            print("Plain mode is on. Type  plain off  first.")
            return
        got = T.set_animate(want, "anim %s" % ("on" if want else "off"))
        save_setting("anim", want)
        if want and not got:
            print("Animation can't run here (%s)." % T.why.get("animate", ""))
            return
        if got:
            print("  %s Animation on: Dee moves during scans and searches." % T.face("idle"))
        else:
            print("  Animation off: progress is one plain line, results still show Dee's verdict.")

    def do_glyphs(self, arg):
        """glyphs [unicode|ascii|auto]   Dee's look: round eyes (◕‿◕) or ASCII (o_o). Remembered for next time.
                 auto: let dsize choose (ASCII only in a classic console whose font lacks the round eyes)."""
        a = arg.strip().lower()
        if a not in ("unicode", "ascii", "auto"):
            print(T.hint("Now: %s (%s).  Use:  glyphs unicode   glyphs ascii   or   glyphs auto"
                  % ("unicode" if T.unicode else "ascii", T.why.get("glyphs", ""))))
            return
        if T.plain:
            print("Plain mode is on. Type  plain off  first.")
            return
        if a == "auto":
            save_setting("glyphs", None)
            T.setup(glyphs=None, anim=T.animate, tab=T.tab, splash=False, stream=getattr(T, "stream", None))
            self.set_prompt()
            print("  %s Automatic: %s look (%s)." % (T.face("done"), "Unicode" if T.unicode else "ASCII",
                                                     T.why.get("glyphs", "")))
            return
        T.unicode = a == "unicode"
        T.why["glyphs"] = "glyphs %s" % a
        save_setting("glyphs", a)
        if T.unicode and T.font and not T.font[1]:
            print("  %s Unicode look, as you asked. This window's font (%s) has no round eyes, so they may show as"
                  " boxes: Windows Terminal shows them, or type  glyphs ascii" % (T.face("done"), T.font[0]))
        elif T.unicode:
            print("  %s %s" % (T.face("done"), T.hint("Unicode look. If you see boxes instead of ◔ ◑ ◕, type  glyphs ascii")))
        else:
            print("  %s ASCII look.  glyphs unicode  brings the round eyes back." % T.face("done"))

    def do_plain(self, arg):
        """plain [on|off]   plain text: no colour, no animation, ASCII, results start with Done:/Warning:
                 (no argument: switch it). Remembered for next time; plain off brings back your look."""
        a = arg.strip().lower()
        want = True if a in ("on", "yes", "1") else False if a in ("off", "no", "0") else (not T.plain) if not a else None
        if want is None:
            print(T.hint("Use:  plain on   or   plain off"))
            return
        st = load_settings()
        save_setting("plain", want)
        T.setup(plain=want, glyphs=st.get("glyphs"), anim=st.get("anim"), tab=T.tab, splash=False,
                stream=getattr(T, "stream", None))
        self.set_prompt()
        if want:
            print("Plain mode on: no colour, no animation, plain ASCII text.  plain off  brings the look back.")
        else:
            print("  %s Plain mode off: colours%s are back." % (T.face("done"), " and animation" if T.animate else ""))

    def do_admin(self, arg):
        """admin        open dsize again as Administrator (asks Windows for permission) and scan this drive/folder,
                 for a complete scan. This window stays open: type quit to close it."""
        if is_elevated():
            print("  %s This window already runs as Administrator." % T.face("done"))
            return
        if elevation_type() == "standard":
            print("  This Windows account is not an administrator. Windows will ask for the name and password of an"
                  " administrator account. If you have none, choose No: dsize keeps running as now.")
        ok, msg = run_as_admin([self.sc.root])
        print("  %s %s" % (T.mark("done" if ok else "warn"), msg))
        if ok:
            print("  This window stays open. Type  quit  here when you have switched.")

    def do_wt(self, arg):
        """wt [on|off|test|now]   double-click starts (dsize.cmd, dsize-admin.cmd) open in Windows Terminal when it
                 is installed (on), or stay in the classic console window (off). Remembered for next time.
                 wt test  shows what dsize found (wt.exe, this start, the setting) and why a double-click stays.
                 wt now   opens dsize on this folder in a new Windows Terminal window (this one stays open)."""
        a = arg.strip().lower()
        if a in ("test", "check", "diag"):
            return self._wt_test()
        if a in ("now", "open"):
            return self._wt_now()
        if a in ("on", "yes", "1"):
            want = True
        elif a in ("off", "no", "0"):
            want = False
        else:
            now = load_settings().get("wt", True)
            print(T.hint("Windows Terminal for double-click starts: %s. This window: %s.  Use:  wt on   wt off   wt test"
                  % ("on" if now else "off", "Windows Terminal" if T.wt else "classic console" if IS_WIN else "terminal")))
            return
        save_setting("wt", want)
        if want:
            print("  Double-click starts open in Windows Terminal when it is installed (from the next start).")
        else:
            print("  Double-click starts stay in the classic console window (from the next start).")

    def _wt_test(self):
        """1.12.7: every check the double-click hand-off makes, in one block to copy into a message."""
        yn = lambda b: "yes" if b else "no"
        wt, how = find_wt()
        st = load_settings().get("wt")
        rows = [
            ("dsize", "%s, Python %s" % (VERSION, platform.python_version())),
            ("wt.exe", "%s  (%s)" % (wt, how) if wt else "not found"),
            ("setting", "%s  (%s)" % ("off" if st is False else "on", os.path.join(data_dir(), "settings.json"))),
            ("this window", "Windows Terminal" if T.wt else "classic console" if IS_WIN else "terminal"),
            ("WT_SESSION", yn(os.environ.get("WT_SESSION"))),
            ("conpty host", yn(Theme._conpty())),
            ("double-click", yn(os.environ.get("DSIZE_CLICK") == "1")),
            ("cmd line", os.environ.get("DSIZE_CMDLINE", "") or "-"),
            ("programs", str(console_processes())),
            ("Administrator", yn(is_elevated())),
        ]
        if WT_START.get("reason"):
            rows.append(("this start", ("moved to Windows Terminal" if WT_START.get("tried") and not
                                         WT_START.get("error") else "stayed here: " + WT_START["reason"])))
        if WT_START.get("error"):
            rows.append(("error", WT_START["error"]))
        print("Windows Terminal check  (copy these lines into a message if double-click still opens cmd)")
        for k, v in rows:
            print("  %-14s %s" % (k, v))
        if not wt and IS_WIN:
            print("  " + T.mark("warn") + " " + WT_ALIAS_HINT)
        print("  Try it now:  wt now   (opens dsize here in a new Windows Terminal window)")

    def _wt_now(self):
        if not IS_WIN:
            print("Windows Terminal is a Windows program.")
            return
        wt, how = find_wt()
        here = self.cur.path() if getattr(self, "cur", None) is not None else os.getcwd()
        err = _start_wt(wt or "wt.exe", [here])
        if err:
            print("  %s Windows Terminal did not start: %s" % (T.mark("warn"), err))
            if not wt:
                print("  " + WT_ALIAS_HINT)
        else:
            print("  %s A Windows Terminal window is opening on %s. This window stays open." % (T.mark("done"), here))

    def do_console(self, arg):
        """console [preset|off|reset|font NAME [size]|size N|fonttest [auto]]   font, size and colours of the classic
                 cmd/PowerShell window, for this window only while dsize runs (nothing saved to Windows; quit or
                 console reset puts the old look back). Presets: dark, reader, campbell, large.
                 console dark   applies it now and at every start (console off stops that).
                 console fonttest   shows each fixed-width font on this PC and which draw Dee's eyes and boxes.
                 Does nothing in Windows Terminal (its own Settings do this)."""
        w = arg.split()
        a = w[0].lower() if w else ""
        saved = load_settings().get("console") or "off"
        why = Console.usable()
        if not a:
            print("Console look for the classic window: %s at start.  This window: %s" % (
                saved, why or self._console_now()))
            for n, p in CONSOLE_PRESETS.items():
                print("  %-9s %s" % (n, p["what"]))
            print(T.hint("  Use:  console dark   console off   console reset   console font Consolas 20   console fonttest"))
            return
        if a == "off":
            save_setting("console", None)
            back = Console.reset()
            print("  %s Start-up console look off%s." % (T.mark("done"),
                                                         ", this window is back to its own look" if back else ""))
            self._retheme()
            return
        if why:
            print("  " + why + ". Nothing changed.")
            return
        if a == "reset":
            print("  %s %s" % (T.mark("done"), "Font, size and colours are back to what this window had."
                               if Console.reset() else "Nothing to put back: dsize has not changed this window."))
            self._retheme()
            return
        if a in ("fonttest", "fonts", "font-test"):
            return self._fonttest(auto=len(w) > 1 and w[1].lower() in ("auto", "a"))
        if a in ("font", "size"):
            size = next((int(x) for x in w[1:] if x.isdigit()), None)
            face = " ".join(x for x in w[1:] if not x.isdigit()) if a == "font" else None
            if (a == "font" and not face) or (a == "size" and not size) or (size and not 5 <= size <= 72):
                print(T.hint("  Use:  console font Consolas 20   or   console size 20   (size 5 to 72)"))
                return
            if face:
                face = next((f for f in fixed_width_fonts() if f.lower() == face.lower()), face)
                if font_missing(face) is None:
                    print("  %s %s is not installed on this PC (console fonttest lists the ones that are)."
                          % (T.mark("warn"), face))
                    return
            Console._remember()
            got = Console.set_font(face, size)
            if face and got.lower() != face.lower():
                print("  %s The console did not take %s (it kept %s)." % (T.mark("warn"), face, got))
            else:
                print("  %s This window now: %s. Only this window, until quit or  console reset." %
                      (T.mark("done"), self._console_now()))
            self._retheme()
            return
        if a in CONSOLE_PRESETS:
            ok, msg = Console.apply(a)
            if ok:
                save_setting("console", a)
                msg += "; also at every start (console off stops that)"
            print("  %s %s." % (T.mark("done" if ok else "warn"), msg))
            self._retheme()
            return
        print("  Unknown: console %s   (presets: %s; or off, reset, font, size, fonttest)" % (
            a, ", ".join(CONSOLE_PRESETS)))

    def _console_now(self):
        r = Console.read()
        if not r:
            return "font unknown"
        return "%s %s%s" % (r["face"] or "raster font", T.c("count", str(r["size"])),
                            ", preset " + Console.preset if Console.preset else "")

    def _retheme(self):
        """Fonts changed: decide again whether Dee's round eyes can be drawn."""
        try:
            T.setup(plain=T.plain, glyphs=load_settings().get("glyphs"), anim=T.animate, tab=T.tab, splash=False,
                    stream=getattr(T, "stream", None))
        except Exception:
            pass

    def _fonttest(self, auto=False):
        fonts = fixed_width_fonts()
        if not fonts:
            print("  Windows did not list any fixed-width fonts.")
            return
        Console._remember()
        before = Console.read() or {}
        good, part, refused = [], [], []
        print("Font test: each fixed-width font on this PC in turn. The whole window switches to it: look at the")
        print("sample line. %s" % ("1.5 seconds each." if auto else "Enter = next font, q = stop."))
        try:
            for i, f in enumerate(fonts, 1):
                got = Console.set_font(f, before.get("size"))
                miss = font_missing(f)
                if not got or got.lower() != f.lower():
                    refused.append(f)
                    verdict = "the console refused this font"
                elif miss:
                    part.append(f)
                    verdict = "missing " + " ".join(miss)
                elif miss == []:
                    good.append(f)
                    verdict = "draws them all"
                else:
                    verdict = "could not check"
                print("  %s %-22s %s   %s" % (T.num(i, 2), f, FONT_TEST, verdict))
                if auto:
                    time.sleep(1.5)
                elif input("    ").strip().lower() in ("q", "quit", "stop"):
                    break
        finally:
            if before:
                Console.set_font(before.get("face"), before.get("size"))
        print("Result (Windows' own glyph check; your eyes on the sample line are the final word):")
        print("  draws every Dee and box character: %s" % (", ".join(good) or "none"))
        if part:
            print("  missing some (boxes): %s" % ", ".join(part))
        if refused:
            print("  the classic console won't use: %s" % ", ".join(refused))
        print("  Font is back to %s. To use one:  console font <name> [size]" % (before.get("face") or "the old one"))
        self._retheme()

    def do_theme(self, arg):
        """theme        show the colours, glyphs and Dee faces this console gets (same as dsize --theme-test)"""
        T.test_screen()

    def emptyline(self):
        pass

    def _help_dee(self):
        if not (T.animate and T.faces and T.motion_ok and sys.stdout.isatty() and sys.stdin.isatty()):
            print("%s Dee is safe and dry. (He only falls in when things are moving.)" % (T.mark("done") or "Dee:"))
            return
        with _GameKeys():
            dee_rescue()

    def default(self, line):
        if " ".join(line.lower().split()) in ("whois dee", "who is dee", "whois dee?", "who is dee?"):
            return whois_dee()
        w = norm_code(line.split()[0]) if line.split() else ""
        if w in self.views:
            print("%s is a view code - type  goto %s  to go back to it." % (T.c("code", w), T.c("code", w)))
            return
        print("Unknown command: %s   (help lists the commands; a folder path or a list number works on its own)"
              % line.split()[0] if line.split() else line)

    def do_version(self, arg):
        """version      show the dsize version and which copy of dsize.py is running"""
        print(version_text())

    def onecmd(self, line):
        # one bad command must not end the session
        if line.strip().lower() in VERSION_WORDS:
            return self.do_version("")
        before = self.last_rows
        self._view_render = None
        self.pick_mem = False             # 1.13: set by _pick when a command takes mem as its input
        hist_begin(line)                  # 1.17: every file operation of this line is one history batch
        real, real_input = sys.stdout, builtins.input
        cap = _Capture(real)

        def plain_input(prompt=""):       # questions (confirmations...) talk to the real console, not the copy
            prev = sys.stdout
            sys.stdout = real
            try:
                return real_input(prompt)
            finally:
                sys.stdout = prev
        sys.stdout, builtins.input = cap, plain_input
        orig = line
        try:
            line, spec, err = parse_limit(line)
            if err:
                print(err)
                return None
            if spec:
                return self._limited(line, spec, cap)
            if line.strip() and self._bare(line.strip()):     # 1.12: 3, .., f:\ or a path on its own
                return None
            return cmd.Cmd.onecmd(self, line)
        except KeyboardInterrupt:
            print("\n(cancelled)")
        except Exception as ex:
            print("%sError: %s%s" % (C["r"], ex, C["x"]))
        finally:
            sys.stdout, builtins.input = real, real_input
            try:
                self._after_cmd(orig, before, cap)
            except Exception:
                pass

    # --- 1.12.5: limit for every list (Chokepoint Labs) ---
    LIMIT_REFUSE = ("delete", "perma", "move", "restore", "goto", "print", "ticked", "open", "show", "play", "hash", "match",
                    "quit", "exit", "admin", "anim", "glyphs", "plain", "wt", "threads", "bench", "theme", "console",
                    "collect", "bridge", "unbridge", "mkdir", "md", "rename", "ren", "keep", "layout",
                    "sort", "lookup", "whouses", "whouse", "whousing", "close", "end", "seal", "unseal", "hunt", "snap", "export", "copy",
                    "cut", "paste", "undo", "history", "tweak", "lock", "unlock", "safepoint", "renames")

    def _cap(self, n):
        """A command's own row count, or all rows while a limit is in force (the limit then picks them)."""
        return 10 ** 9 if self._limit else n

    def _limited(self, line, spec, cap):
        words = line.split()
        verb = words[0].lower() if words else ""
        sub = words[1].lower() if len(words) > 1 else ""
        if not verb or verb in self.LIMIT_REFUSE or (verb == "mem" and sub in ("add", "remove", "rm", "clear", "cd")) \
                or (verb == "dupes" and sub in ("keep", "clean", "move", "delete")):
            print("limit works on lists (ls, top, old, find, scour, empty, inactive, offenders, dupes, media, docs, mem,"
                  " ls files, diff ...), not on  %s." % (line.strip() or "an empty line"))
            return None
        if verb == "tree":
            print(T.hint("tree shows the folder structure, so it isn't cut by limit. Use  tree levels 1-6  or  tree all, or"
                  "  ls limit %s  for a flat list." % " ".join(self._spec_words(spec))))
            return None
        before = self.last_rows
        self._limit = spec
        if verb == "dupes":                     # groups are kept whole: the limit picks and orders groups
            try:
                return cmd.Cmd.onecmd(self, line)
            finally:
                self._limit = None
        quiet = _Quiet(cap)
        sys.stdout = quiet
        try:
            cmd.Cmd.onecmd(self, line)
        finally:
            sys.stdout = cap
            self._limit = None
        out = quiet.text()
        desc, rows = self.last_rows
        if self.last_rows is before or not rows:
            sys.stdout.write(out)
            if self.last_rows is before:
                print(T.c("meta", "(limit: %s made no numbered list)" % (verb or line)))
            return None
        self._limit_render(spec, out, desc, rows)
        return None

    @staticmethod
    def _spec_words(spec):
        w = ["t" if spec["side"] == "top" else "b"]
        if spec.get("key"):
            w.append(spec["key"][0])
        if spec.get("n"):
            w.append(str(spec["n"]))
        return w

    def _limit_render(self, spec, out, desc, rows):
        """Print the command's header, then the rows the limit picked as one numbered list."""
        nav = self.nav_desc == desc and bool(self.last_list)
        nodes = {}
        for k in (self.last_list or []):
            nodes[os.path.normcase(k.path())] = k
        now = time.time()

        def node_of(r):
            n = nodes.get(os.path.normcase(r[3]))
            if n is None and r[0] == "folder":
                n = find_node(self.top_node, r[3])
            return n

        def files_of(r):
            n = node_of(r)
            return n.files if n is not None else (1 if r[0] == "file" else 0)
        key = spec.get("key")
        items = list(rows)
        if key:
            kf = {"size": lambda r: r[1] or 0, "age": lambda r: now - (r[2] or now),
                  "date": lambda r: r[2] or 0, "files": files_of,
                  "name": lambda r: os.path.basename(r[3].rstrip("\\/")).lower(), "path": lambda r: r[3].lower()}[key]
            big_first = key in ("size", "age", "date", "files")
            items.sort(key=kf, reverse=big_first == (spec["side"] == "top"))
        elif spec["side"] == "bottom":
            items = items[::-1]
        n = spec.get("n") or len(items)
        picked = items[:n]
        # the command's own header (its summary line; not its rows, column titles or section titles)
        head = []
        for ln in out.splitlines():
            plain = _ANSI_RE.sub("", ln)
            if re.match(r"^\s*\d+\s", plain) or re.match(r"^\s*#\s", plain):
                break
            if plain.strip() and not plain.strip().startswith(("Next:", "...")):
                head.append(ln)
        for ln in head[:1] if len(head) > 2 else head:
            print(ln)
        any_folder = any(r[0] == "folder" for r in picked)
        print("%s  #   %s%-10s %-10s  %s%s%s" % (C["b"], self._rvh(), "Size", "Date", "%10s  " % "Files" if any_folder else "",
                                               "Path", C["x"]))
        for i, r in enumerate(picked, 1):
            cnt = T.count(files_of(r), 10) + "  " if any_folder else ""
            print("%s  %s %s  %s%s%s" % (self._rn(i, r[3], 4), T.size(hs(r[1] or 0)), T.date(fd(r[2], "-"), -10), cnt, r[3],
                                         (os.sep if r[0] == "folder" and not r[3].endswith(os.sep) else "")))
        cut = len(rows) - len(picked)
        print(T.c("meta", "  showing %s of %s %s %s%s" % (
            "{:,}".format(len(picked)), "{:,}".format(len(rows)), T.g("dot"), limit_words(spec),
            (" %s %s left out (print saves the whole list: run it without limit)" % (T.g("dot"), "{:,}".format(cut)))
            if cut else "")))
        new_desc = "%s %s limit %s" % (desc, T.g("dot"), " ".join(self._spec_words(spec)))
        if nav:
            got = [node_of(r) for r in picked]
            self._set_nav([g for g in got if g is not None] if all(g is not None for g in got) else got, new_desc, picked)
            print(T.hint("Next: 3 or cd 3 goes there | show 3 | print | move/delete"))
        else:
            self.remember(new_desc, picked)
            if desc.startswith(self.MEM_DESC):
                print(T.hint("Next: 1 or cd 1 goes to its folder | open 1 | show 1 | hash 1"))
            elif desc.startswith(self.BIN_DESC):
                print(T.hint("Next: bin restore 1 | bin delete 1 | bin flush"))
            else:
                print(T.hint("Next: open 1 | show 1 | print | mem add 1 | move/delete"))
        self._view_render = None

    # --- 1.14.7 (Chokepoint Labs): which programs hold a file or folder; close or end them behind confirmations ---
    def do_whouses(self, arg):
        r"""whouses <#|path|mem #>   which programs are using a file, or any file inside a folder, right now
                 whouses 3              item 3 of the list on screen (a file or a folder)
                 (whouse and whousing do the same)
                 whouses "D:\x\a.docx"  a path;   whouses here  the folder you are in;  whouses mem 2
                 Shows each program's name, its process number (PID), what kind it is (app window, service,
                 console, Explorer) and which of your files it has open. Then:
                 close <#>   ask it to close, like clicking its X (it may ask you to save)
                 end <#>     force it to stop - unsaved work in it is lost (typed END phrase)
                 Windows' own core processes are never closed or ended. A folder is checked through its files
                 (up to 2,000). Not seen: other computers using your files over a network share, and a folder
                 that is only 'in use' because a window (Explorer, cmd) is open inside it."""
        a = arg.strip()
        if not a:
            print(T.hint("Say what to check:  whouses 3  |  whouses \"D:\\x\\report.docx\"  |  whouses here  |  whouses mem 2"))
            return
        if a.lower() in ("here", "."):
            targets = [(None, "folder", self.cur.path())]
        else:
            targets = self._targets(a, "whouses")
            if not targets:
                return
        files, notes = [], []
        for _, t, p in targets:
            if not os.path.exists(lp(p)):
                print("  skipped - %s" % self._why_missing(p))
                continue
            if os.path.isdir(lp(p)):
                got = [f for f, _ in tree_files(p)]
                if len(got) > USERS_FILE_CAP:
                    notes.append("%s holds %s files - checked the first %s" % (
                        p, "{:,}".format(len(got)), "{:,}".format(USERS_FILE_CAP)))
                    got = got[:USERS_FILE_CAP]
                if not got:
                    notes.append("%s has no files inside to check" % p)
                files += got
            else:
                files.append(p)
        if not files:
            for n in notes:
                print("  %s" % T.c("meta", n))
            return
        what = targets[0][2] if len(targets) == 1 else "%d items" % len(targets)
        live = sys.stdout.isatty()
        if live:
            sys.stdout.write("  %s checking %s file%s ...\r" % (T.face("thinking") or "", "{:,}".format(len(files)),
                                                               "" if len(files) == 1 else "s"))
            sys.stdout.flush()
        try:
            users = find_users(files)
        except OSError as ex:
            print("  %s %s" % (T.mark("error"), ex))
            return
        if live:
            sys.stdout.write("\033[K")
        for u in users:
            u["exe"], start, u["denied"] = _proc_exe(u["pid"])
            if u.get("start") is None:
                u["start"] = start
        users.sort(key=lambda u: (u["kind"] == "service", (u["name"] or "").lower()))
        self.users = users
        for n in notes:
            print("  %s" % T.c("meta", n))
        if not users:
            print("  %s No program has %s open%s." % (T.mark("done"), what,
                                                      " (checked %s files)" % "{:,}".format(len(files)) if len(files) > 1
                                                      else ""))
            if any(t == "folder" for _, t, _ in targets):
                print(T.hint("Still can't change it? An Explorer or cmd window open inside the folder can hold it -"
                             " close those, then try again.", "meta"))
            return
        print("%sPrograms using %s%s%s" % (C["b"], what, " (%s files checked)" % "{:,}".format(len(files))
                                           if len(files) > 1 else "", C["x"]))
        base = os.path.commonpath([os.path.dirname(f) for f in files]) if files else ""
        for i, u in enumerate(users, 1):
            name = os.path.basename(u["exe"]) if u.get("exe") else u["name"] or "?"
            title = u["name"] if u["name"] and u["name"].lower() != name.lower() else ""
            held = [os.path.relpath(f, base) if base else f for f in u.get("files", [])]
            shown = ", ".join(held[:3]) + (" and %d more" % (len(held) - 3) if len(held) > 3 else "") if held else \
                "one or more files in it"
            why = end_refusal(dict(u, exe=u.get("exe")))
            tag = "  %s" % T.c("meta", "(%s - left alone)" % why) if why else \
                "  %s" % T.c("meta", "(runs as admin or another user - use  admin  to close it)") if u.get("denied") else ""
            print("%s  %-24s %s %s  %-11s %s%s" % (
                T.num(i, 4), T.c("value", name[:24]), T.c("meta", "pid"), T.c("count", "%-7d" % u["pid"]), u["kind"]
                + (" " + u["service"] if u.get("service") else ""), shown, tag))
            if title:
                print("        %s" % T.c("meta", title))
        print(T.hint("Next: close 1 (ask it to close, it may ask to save) | end 1 (force, unsaved work is lost)"))

    def _user_pick(self, arg, verb):
        users = getattr(self, "users", None)
        if not users:
            print(T.hint("Run  whouses <#|path>  first, then  %s <#>  from its list." % verb))
            return None
        a = arg.strip()
        if not a.isdigit() or not 1 <= int(a) <= len(users):
            print(T.hint("Say which program from the whouses list (1-%d), e.g.  %s 1" % (len(users), verb)))
            return None
        u = users[int(a) - 1]
        why = end_refusal(u)
        if why:
            print("%s Refusing: %s." % (T.mark("warn"), why))
            return None
        if not proc_alive(u["pid"], u.get("start")):
            print("  %s It is no longer running - nothing to do. (whouses again shows what holds the files now.)"
                  % T.mark("done"))
            return None
        return u

    def _say_proc(self, u):
        name = os.path.basename(u["exe"]) if u.get("exe") else u["name"]
        print("  %s  %s %s  %s%s" % (T.c("value", name), T.c("meta", "pid"), T.c("count", str(u["pid"])), u["kind"],
                                     " (service %s)" % u["service"] if u.get("service") else ""))
        if u["name"] and u["name"] != name:
            print("  %s" % T.c("meta", u["name"]))
        for f in u.get("files", [])[:5]:
            print("  %s %s" % (T.c("meta", "has open:"), f))
        return name

    def do_close(self, arg):
        """close <#>    ask a program from the whouses list to close, like clicking its X (1.14.7)
                 It gets the chance to ask you to save. A service is stopped the proper way (sc stop, needs admin).
                 dsize waits up to 10 seconds and tells you whether it closed."""
        u = self._user_pick(arg, "close")
        if u is None:
            return
        print("%sAsk this program to close:%s" % (C["b"], C["x"]))
        name = self._say_proc(u)
        if u["kind"] == "Explorer":
            print("%s  ! Explorer runs your taskbar and desktop as well; they disappear while it restarts.%s"
                  % (C["danger"], C["x"]))
        if u.get("service"):
            print("%s  ! This is a Windows service: stopping it stops what it does for every program until it"
                  " starts again.%s" % (C["danger"], C["x"]))
        try:
            ans = input("Ask %s to close? [y/N] " % name)
        except (EOFError, KeyboardInterrupt):
            ans = ""
        if ans.strip().lower() not in ("y", "yes"):
            print("Cancelled - nothing was changed.")
            return
        err = ask_close(u)
        log_action("close-program", 0, "%s pid %d" % (name, u["pid"]), err or "asked")
        if err:
            print("  %s Could not ask it: %s" % (T.mark("warn"), err))
            return
        for _ in range(int(getattr(self, "close_wait", 10.0) / 0.25)):
            if not proc_alive(u["pid"], u.get("start")):
                print("  %s %s closed." % (T.mark("done"), name))
                return
            time.sleep(0.25)
        print("  %s %s is still running - it may be waiting for you to answer a 'save?' question in its window."
              % (T.mark("warn"), name))
        print(T.hint("If it really has to stop:  end %s   (unsaved work in it is lost)" % arg.strip()))

    def do_end(self, arg):
        """end <#>      force a program from the whouses list to stop (1.14.7). Unsaved work in it is LOST.
                 Try  close <#>  first. You must type the phrase shown, e.g.  END WINWORD 4120.
                 Windows' core processes and services are never ended (close stops a service properly)."""
        u = self._user_pick(arg, "end")
        if u is None:
            return
        if u.get("service") or u["kind"] == "service":
            print(T.hint("That is a Windows service - it is not forced. Use  close %s  to stop it properly." % arg.strip()))
            return
        print("%sFORCE this program to stop:%s" % (C["danger"], C["x"]))
        name = self._say_proc(u)
        print("%s  ! Anything not saved in %s is lost. Try  close %s  first if you haven't.%s"
              % (C["danger"], name, arg.strip(), C["x"]))
        if u["kind"] == "Explorer":
            print("%s  ! Explorer runs your taskbar and desktop as well; they disappear until it restarts"
                  " (Ctrl+Shift+Esc, Run new task: explorer).%s" % (C["danger"], C["x"]))
        phrase = "END %s %d" % (os.path.splitext(name)[0].upper().replace(" ", "_"), u["pid"])
        try:
            ans = input("%sType  %s  to go ahead (anything else cancels): %s" % (C["danger"], phrase, C["x"]))
        except (EOFError, KeyboardInterrupt):
            ans = ""
        if ans.strip() != phrase:
            print("Cancelled - nothing was changed.")
            return
        err = force_end(u)
        log_action("end-program", 0, "%s pid %d" % (name, u["pid"]), err or "ended")
        if err:
            print("  %s Not ended: %s" % (T.mark("warn"), err))
            return
        for _ in range(20):
            if not proc_alive(u["pid"], u.get("start")):
                break
            time.sleep(0.1)
        print("  %s %s was ended. whouses again shows whether anything still holds your files." % (T.mark("done"), name))

    # --- 1.14.6 (Chokepoint Labs): sort and lookup work on the list on screen ---
    SORT_KEYS = collections.OrderedDict([
        ("size", ("size", True)), ("big", ("size", True)), ("s", ("size", True)),
        ("date", ("date", True)), ("new", ("date", True)), ("newest", ("date", True)), ("d", ("date", True)),
        ("age", ("date", False)), ("old", ("date", False)), ("oldest", ("date", False)), ("a", ("date", False)),
        ("name", ("name", False)), ("n", ("name", False)), ("path", ("path", False)), ("p", ("path", False)),
        ("ext", ("ext", False)), ("type", ("type", False)), ("e", ("ext", False)),
        ("files", ("files", True)), ("count", ("files", True)), ("f", ("files", True)),
        ("rating", ("rating", False)), ("stars", ("rating", False)), ("r", ("rating", False)),
    ])
    SORT_SAY = {"size": ("smallest first", "biggest first"), "date": ("oldest first", "newest first"),
                "name": ("name A-Z", "name Z-A"), "path": ("path A-Z", "path Z-A"),
                "ext": ("extension A-Z", "extension Z-A"), "type": ("folders first", "files first"),
                "files": ("fewest files first", "most files first"),
                "rating": ("best rated first (*5 ... *0, *K, *D, not rated)", "not rated first, then *D, *K, *0 ... *5")}

    def _row_files(self, r):
        if r[0] != "folder":
            return 1
        n = find_node(self.top_node, r[3])
        return n.files if n is not None else 0

    def _row_key(self, key):
        name = lambda r: os.path.basename(r[3].rstrip("\\/")).lower()
        return {"size": lambda r: r[1] or 0, "date": lambda r: r[2] or 0, "name": name,
                "path": lambda r: r[3].lower(), "files": self._row_files,
                "ext": lambda r: ("" if r[0] == "folder" else os.path.splitext(r[3])[1].lower(), name(r)),
                "type": lambda r: (0 if r[0] == "folder" else 1, name(r)),
                "rating": lambda r: (RATINGS.index(review_store().rating(r[3]) or "x") if review_store().rating(r[3])
                                     else len(RATINGS), name(r))}[key]

    def _rows_table(self, rows, nums):
        """One numbered table (size, date, files for folders, path) - shared by sort and lookup."""
        any_folder = any(r[0] == "folder" for r in rows)
        print("%s  #   %s%-10s %-10s  %s%s%s" % (C["b"], self._rvh(), "Size", "Date", "%10s  " % "Files" if any_folder else "",
                                               "Path", C["x"]))
        for i, r in zip(nums, rows):
            cnt = T.count(self._row_files(r), 10) + "  " if any_folder else ""
            print("%s  %s %s  %s%s%s" % (self._rn(i, r[3], 4), T.size(hs(r[1] or 0)), T.date(fd(r[2], "-"), -10), cnt, r[3],
                                         (os.sep if r[0] == "folder" and not r[3].endswith(os.sep) else "")))

    def do_sort(self, arg):
        """sort <size|date|age|name|path|ext|type|files> [asc|desc]   re-sort the list on screen (1.14.6)
                 sort size   biggest first      sort date   newest first     sort age    oldest first
                 sort name   A-Z                sort ext    by extension     sort path   A-Z by full path
                 sort type   folders first      sort files  most files first (folder lists)
                 sort rating best rated first (*5 down to *0, then *K, *D, then not rated; 1.16.2)
                 asc / desc (or rev) turns the order round:  sort size asc   sort name desc
                 Works on any numbered list (ls, ls files deep, top, find, scour, mem, media, bin ...). The rows
                 are numbered again in the new order, so  open 1  is the new first row; nothing is read from disk.
                 dupes: whole groups are sorted (size = space you'd get back). goto brings back the list as it was.
                 limit sorts too, but also cuts the list and runs the command again; sort keeps every row."""
        flips = {"asc": False, "ascending": False, "up": False, "desc": True, "descending": True, "down": True,
                 "rev": True, "reverse": True}
        all_words = arg.lower().split()
        flip = [w for w in all_words if w in flips]
        words = [w for w in all_words if w not in flips]
        if len(words) != 1 or words[0] not in self.SORT_KEYS or len(flip) > 1:
            print(T.hint("Use:  sort size | sort date | sort age | sort name | sort path | sort ext | sort type"
                         " | sort files | sort rating   (add asc or desc)"))
            return
        key, reverse = self.SORT_KEYS[words[0]]
        if flip:
            reverse = flips[flip[0]]
        flip = flip[0] if flip else None
        say = self.SORT_SAY[key][1 if reverse else 0]
        desc, rows = self.last_rows
        if (desc or "").startswith("tree") and self.nav_desc == desc:
            print(T.hint("tree keeps the folder structure, so it isn't sorted. Use  ls  and then  sort %s" % words[0]))
            return
        if not rows:
            print("Nothing to sort yet - list something first (ls, ls files deep, top, find, mem ...).")
            return
        d = self.dupes if self.dupes and desc == self.dupes.get("desc") else None
        if d:
            now = time.time()
            gk = {"size": lambda g: g["size"] * (len(g["files"]) - 1), "date": lambda g: max(f[2] for f in g["files"]),
                  "files": lambda g: len(g["files"]), "name": lambda g: os.path.basename(g["files"][0][0]).lower(),
                  "path": lambda g: g["files"][0][0].lower(),
                  "ext": lambda g: os.path.splitext(g["files"][0][0])[1].lower(), "type": lambda g: 0,
                  "rating": lambda g: 0}[key]
            d["groups"].sort(key=gk, reverse=reverse)
            print(T.c("meta", "Groups sorted: %s" % say))
            self._dupes_print()
            return
        rows = sorted(rows, key=self._row_key(key), reverse=reverse)
        base = desc.split(" %s sort " % T.g("dot"))[0]
        new_desc = "%s %s sort %s" % (base, T.g("dot"), words[0] + (" " + flip if flip else ""))
        self._rows_table(rows, range(1, len(rows) + 1))
        print(T.c("meta", "  %s rows %s %s" % ("{:,}".format(len(rows)), T.g("dot"), say)))
        if self.nav_desc == desc and self.last_list:
            nodes = [find_node(self.top_node, r[3]) for r in rows]
            self._set_nav(nodes, new_desc, rows)
            print(T.hint("Next: 3 or cd 3 goes there | show 3 | lookup <words> | print"))
        else:
            self.remember(new_desc, rows)
            print(T.hint("Next: open 1 | show 1 | lookup <words> | mem add 1 | print"))
        self._view_render = None

    def do_lookup(self, arg):
        """lookup <words | "part\\of\\a path">   show only the rows of the list on screen that match (1.14.6)
                 lookup trip           rows whose path contains 'trip' (any case)
                 lookup trip 2024      rows containing both words
                 lookup "test\\Trip\\a"  a piece of a path (\\ or / both work; quotes keep spaces)
                 lookup .jpg           by extension
                 The rows keep their numbers, so  open 7  or  mem add 3 12  act on the same items you see.
                 The list itself doesn't change: lookup again searches the whole list. Nothing is read from disk."""
        terms = [t.strip('"').lower().replace("/", "\\") for t in re.findall(r'"[^"]*"|\S+', arg)]
        terms = [t for t in terms if t]
        if not terms:
            print(T.hint('Say what to look for:  lookup trip  |  lookup trip 2024  |  lookup "test\\Trip\\a"  |  lookup .jpg'))
            return
        desc, rows = self.last_rows
        if not rows:
            print("No list on screen yet - lookup searches the numbered list you are looking at (ls, ls files deep,"
                  " top, mem ...).")
            return
        hits = [(i, r) for i, r in enumerate(rows, 1)
                if all(t in r[3].lower().replace("/", "\\") for t in terms)]
        what = " and ".join('"%s"' % t for t in terms)
        if not hits:
            print("  No row of the list on screen (%s) contains %s." % (desc, what))
            print(T.hint("lookup only searches the list you are looking at - for the whole scan use  find  (files)"
                         " or  scour  (folders)", "meta"))
            return
        self._rows_table([r for _, r in hits], [i for i, _ in hits])
        print(T.c("meta", "  %s of %s rows contain %s %s the numbers are the list's own" % (
            "{:,}".format(len(hits)), "{:,}".format(len(rows)), what, T.g("dot"))))
        print(T.hint("Next: open %d | show %d | mem add %s | sort size | lookup <other words>"
                     % (hits[0][0], hits[0][0], " ".join(str(i) for i, _ in hits[:3]))))

    # --- 1.12.1: view codes and goto (Chokepoint Labs) ---
    CHANGE_WORDS = ("delete", "perma", "move", "restore", "keep", "copy", "paste")

    def _after_cmd(self, line, before, cap):
        """A command that put a new list on screen gets a new code for this run (shown in the prompt)."""
        if self._in_goto or self.last_rows is before:
            return
        words = line.strip().lower().split()
        if words[:1] and words[0] in ("goto", "prev", "next", "back", "fwd", "forward"):
            return                         # goto (and prev/next) set the code themselves
        if not words or words[0] in self.CHANGE_WORDS or (words[0] == "dupes" and words[1:2] and
                                                          words[1] in ("clean", "move", "delete")):
            self.view_code = None          # a confirmation changed the selection: no saved view for it
            self.set_prompt()
            return
        desc, rows = self.last_rows
        if desc is None:
            self.view_code = None
            self.set_prompt()
            return
        code = self._new_code()
        d = self.dupes if self.dupes and desc == self.dupes.get("desc") else None
        self.views[code] = {
            "code": code, "line": line.strip(), "time": time.time(), "sc": self.sc, "cur": self.cur,
            "path": self.cur.path(), "view": getattr(self, "view", "ls"), "last_list": list(self.last_list),
            "last_rows": self.last_rows, "nav_desc": self.nav_desc, "render": self._view_render, "gen": self.gen,
            "dupes": dict(d, groups=[dict(g) for g in d["groups"]]) if d else None,
            "lines": cap.lines(), "cut": cap.cut}
        while len(self.views) > VIEWS_KEPT:
            self.views.popitem(last=False)
        self.view_code = code
        self._hist_push(code)
        self.set_prompt()

    def _new_code(self):
        if len(self.codes_used) >= len(CODE_ALPHABET) ** 3:
            self.codes_used = set(self.views)      # 29,791 views in one run: start over, keeping the live ones
        while True:
            code = "".join(random.choice(CODE_ALPHABET) for _ in range(3))
            if code not in self.codes_used:
                self.codes_used.add(code)
                return code

    def _alive(self, node):
        """Is this folder still part of a scan that is open (not deleted, moved, or replaced by a rescan)?"""
        n = node
        while n.parent is not None:
            if n.parent.children.get(n.name) is not n:
                return False
            n = n.parent
        return any(n is e[0] for e in self.scans.values())

    def do_goto(self, arg):
        """goto <code>   go back to a list or view from earlier in this run: the same folder and the same
                 numbered list, so  3,  open 3,  delete 3 ... work on it again. The code is in the prompt:
                 C:\\dsize-test [113.6 MB] (f7b) >      Codes last until dsize closes; the last 200 views are kept.
                 ls and tree views are drawn again from the scan as it is now; other lists are shown as they were.
goto            the most recent codes, newest first"""
        a = norm_code(arg)
        if not a or a in ("list", "?", "all"):
            return self._goto_list(30 if a == "all" else 12)
        if not re.match(r"^[%s]{3}$" % CODE_ALPHABET, a):
            print(T.hint("A view code has 3 characters, e.g.  goto f7b  (it is in the prompt in brackets). goto on its"
                         " own lists the recent ones."))
            return
        snap = self.views.get(a)
        if snap is None:
            if a in self.codes_used:
                print("View %s is too old: only the last %d views are kept. goto lists the recent ones." % (a, VIEWS_KEPT))
            else:
                print("No view %s in this run. Codes only last until dsize closes. goto lists the recent ones." % a)
            return
        self._in_goto = True
        try:
            self._goto(snap)
        finally:
            self._in_goto = False
        if self.view_code == a:
            self._hist_push(a)            # goto is a step forward in the history, like following a link

    # --- 1.15.3: prev / next through the views of this session, like Back / Forward in a browser (Chokepoint Labs) ---
    def _hist_push(self, code):
        if self._in_hist:                 # prev/next landed on a view whose folder is gone: the new view replaces it
            if 0 <= self.hpos < len(self.hist):
                self.hist[self.hpos] = code
            return
        if 0 <= self.hpos < len(self.hist) and self.hist[self.hpos] == code:
            return
        del self.hist[self.hpos + 1:]     # a new view after going back drops the forward views
        self.hist.append(code)
        if len(self.hist) > VIEWS_KEPT:
            del self.hist[:len(self.hist) - VIEWS_KEPT]
        self.hpos = len(self.hist) - 1

    def _hist_step(self, step, n=1):
        other = "next" if step < 0 else "prev"
        if not self.hist:
            print(T.hint("No views yet. Every list (ls, tree, top, find ...) is remembered; then  prev  goes back"
                         " and  next  forward again."))
            return
        i, j, left = self.hpos, self.hpos + step, n
        while left and 0 <= j < len(self.hist):
            if self.hist[j] in self.views:  # too old to keep: skipped
                i, left = j, left - 1
            j += step
        if i == self.hpos:
            print("%s Already at the %s view of this session%s." % (
                T.mark("warn"), "first" if step < 0 else "newest",
                " (%s)" % T.c("code", self.hist[self.hpos]) if 0 <= self.hpos < len(self.hist) else ""))
            if len(self.hist) > 1:
                print(T.hint("%s goes the other way | goto lists the views" % other))
            return
        self.hpos = i
        self._in_goto = self._in_hist = True
        try:
            self._goto(self.views[self.hist[i]])
        finally:
            self._in_goto = self._in_hist = False
        print(T.c("meta", "  %s %d of %d in this session's history %s prev | next" % (
            T.g("dot"), self.hpos + 1, len(self.hist), T.g("dot"))))

    def do_prev(self, arg):
        """prev         back to the view you saw before this one (like Back in a browser); also  back
                 Steps through every list and folder you looked at in this run, in order: ls, cd, tree,
                 top, find, dupes ... The numbers then point at that list again.
next             forward again after prev (also  fwd). Opening a new view after going back drops
                 the views you went back over, as a browser does. History lasts until dsize closes.
prev 3 | next 2  several steps at once.   goto <code>  jumps straight to one view."""
        self._hist_n(arg, -1)

    def do_next(self, arg):
        """next         forward again after prev (like Forward in a browser); also  fwd   (help prev for more)"""
        self._hist_n(arg, 1)

    def _hist_n(self, arg, step):
        a = arg.strip()
        word = "prev" if step < 0 else "next"
        if a and not a.isdigit():
            print(T.hint("%s [n]   e.g.  %s  or  %s 3" % (word, word, word)))
            return
        self._hist_step(step, int(a) if a and int(a) > 0 else 1)

    do_back = do_prev
    do_whouse = do_whousing = do_whouses       # 1.16.1: Chokepoint Labs asked about these names; whouses stays the main one
    do_fwd = do_forward = do_next

    def _goto_list(self, n):
        if not self.views:
            print(T.hint("No views yet. Every list (ls, tree, top, scour, dupes ...) gets a code in the prompt, e.g. (f7b)."))
            return
        print("%sRecent views (goto <code>):%s" % (C["b"], C["x"]))
        for code, v in list(reversed(self.views.items()))[:n]:
            here = "  %s" % T.c("eyes", "< now") if code == self.view_code else ""
            print("  %s  %s  %-28s %s%s" % (T.c("code", code), time.strftime("%H:%M", time.localtime(v["time"])),
                                            fit(v["line"], 28), T.c("meta", v["path"]), here))

    def _goto(self, snap):
        sc, stale = snap["sc"], snap["gen"] != self.gen
        if sc is not self.sc:
            entry = next((e for e in self.scans.values() if e[1] is sc), None)
            if entry is None:
                entry = self.scans.get(os.path.normcase(sc.root))
                stale = True
            if entry is None:
                print("That view was on a scan that is no longer open (%s). Type the path to open it again." % sc.root)
                return
            self._switch(*entry)
        node = snap["cur"] if self._alive(snap["cur"]) else find_node(self.top_node, snap["path"])
        note = None
        if node is None:
            p = snap["path"]
            while node is None and os.path.dirname(p.rstrip("\\/")) not in ("", p):
                p = os.path.dirname(p.rstrip("\\/"))
                node = find_node(self.top_node, p)
            node = node or self.top_node
            note = "%s is gone since then - showing %s instead." % (snap["path"], node.path())
        self.cur = node
        print("%s %s %s" % (T.c("meta", T.g("arrow")), T.c("code", snap["code"]), T.c("meta", "%s %s %s %s" % (
            T.g("dot"), snap["line"] or "(view)", T.g("dot"), time.strftime("%H:%M", time.localtime(snap["time"]))))))
        if note:
            print("  %s %s" % (T.mark("warn"), note))
        render = snap["render"]
        if render and not note:
            self.view = render[0]
            if render[0] == "tree":
                self._tree_view(render[1], render[2])
            else:
                self._ls_view(render[1])
        elif snap["dupes"] is not None and not note:
            self.view = snap["view"]
            self.dupes = dict(snap["dupes"], groups=[dict(g) for g in snap["dupes"]["groups"]])
            if stale:
                self._goto_stale()
            self._dupes_print()
        elif note:
            self._show_here()
        else:
            self.view = snap["view"]
            for ln in snap["lines"]:
                print(ln)
            if snap["cut"]:
                print(T.c("meta", "  (the rest was too long to keep - run %s again to see all of it)" % snap["line"]))
            self.last_list = [k if self._alive(k) else (find_node(self.top_node, k.path()) or k)
                              for k in snap["last_list"]]
            self.last_rows = snap["last_rows"]
            self.nav_desc = snap["nav_desc"]
            if stale:
                self._goto_stale()
        if note:                           # the folder is gone: the view shown is a new one, with its own code
            self._in_goto = False
            self._after_cmd(self.view, None, _Capture(sys.stdout))
            return
        snap.update(cur=self.cur, path=self.cur.path(), sc=self.sc, gen=self.gen, last_list=list(self.last_list),
                    last_rows=self.last_rows, nav_desc=self.nav_desc)
        self.views.move_to_end(snap["code"])
        self.view_code = snap["code"]
        self.set_prompt()

    def _goto_stale(self):
        print("  %s %s" % (T.mark("warn"), "Files were deleted, moved or rescanned since this view was made. The numbers"
                           " point at the same items; delete and move check each one again and leave out anything"
                           " that changed or is gone."))

    # --- navigation ---
    def _set_nav(self, nodes, desc, rows):
        """A folder list on screen: cd <#>, tree <#> and a bare number go into its folders."""
        self.last_list = nodes
        self.remember(desc, rows)
        self.nav_desc = desc

    def _show_here(self):
        """After moving to another folder: the view you used last (ls list or tree)."""
        if getattr(self, "view", "ls") == "tree":
            self._tree_view()
        else:
            self._ls_view("")

    def do_ls(self, arg):
        """ls [n]        list subfolders of current folder by size (default 25)
ls files [n] [name|new|old]   1.12: the files directly in this folder, numbered for open / show / hash
                 (sorted by size; name = A to Z, new / old = by date; default 50, print saves all)
ls files deep [n] [name|new|old] [system]   1.14.3: every file in this folder AND all its sub-folders, one
                 numbered list (path shown from here). System/app files are left out unless you add  system.
                 Works with limit, e.g.  ls files deep limit t s 20  (the 20 biggest)"""
        a = arg.split()
        if a and a[0].lower() in ("files", "file", "f"):
            return self._ls_files(a[1:])
        self.view = "ls"
        self._ls_view(arg)

    def _ls_view(self, arg):
        n = self._cap(int(arg) if arg.strip().isdigit() else 25)
        self._view_render = ("ls", arg)
        kids = sorted(self.cur.children.values(), key=lambda k: k.size, reverse=True)
        self._set_nav(kids[:n], 'ls %s' % self.cur.path(), [('folder', k.size, k.newest, k.path()) for k in kids[:n]])
        total = self.cur.size or 1
        print("%s  #   %s%-10s %6s  %-20s %10s  %-10s  %s%s" % (C["b"], self._rvh(), "Size", "%", "", "Files", "Newest", "Name", C["x"]))
        for i, k in enumerate(self.last_list, 1):
            frac = k.size / float(total)
            col = C["r"] if frac > 0.25 else C["y"] if frac > 0.05 else ""
            print("%s  %s %s%5.1f%%  %s %s  %s  %s%s%s" % (self._rn(i, k.path()), T.size(hs(k.size)), col, frac * 100, bar(frac, col=col),
                                                         T.count(k.files, 10), T.date(fd(k.newest, "-"), -10), col,
                                                         k.name, C["x"]))
        if self.cur.own:
            print("%s     %-10s %5.1f%%  (files directly in this folder - ls files lists them)%s"
                  % (C["d"], hs(self.cur.own), self.cur.own * 100.0 / total, C["x"]))
        if len(kids) > n:
            print("%s     ... %d more folders (ls %d to see all)%s" % (C["d"], len(kids) - n, len(kids), C["x"]))

    def _ls_files(self, args):
        """1.12 (Chokepoint Labs): file names directly in the current folder, read from disk now (the scan keeps
        only totals for small files). Read-only."""
        n, order, deep, system = 50, "size", False, False
        for t in args:
            t = t.lower()
            if t.isdigit():
                n = max(1, int(t))
            elif t == "all":
                n = 10 ** 9
            elif t in ("name", "new", "old", "size"):
                order = t
            elif t in ("deep", "sub", "subfolders", "-r"):
                deep = True              # 1.14.3 (Chokepoint Labs): this folder and every sub-folder
            elif t in ("system", "apps"):
                system = True
            else:
                print(T.hint("ls files takes a number and name, new, old or size, e.g.  ls files 100 name"
                             "  |  ls files deep  (all sub-folders too)"))
                return
        n = self._cap(n)
        here = self.cur.path()
        rows, links, unread, skipped, stopped = [], 0, 0, 0, False
        stack = [lp(here)]
        job = Job("listing files").start() if deep else None
        try:
            while stack:
                folder = stack.pop()
                try:
                    it = os.scandir(folder)
                except OSError as ex:
                    if folder == lp(here):
                        print("  %s can't read %s (%s)" % (T.mark("warn"), here, ex.strerror or ex))
                        return
                    unread += 1
                    continue
                with it:
                    for e in it:
                        try:
                            st = e.stat(follow_symlinks=False)
                            attrs = getattr(st, "st_file_attributes", 0)
                            if Scanner.is_link(e, attrs, getattr(st, "st_reparse_tag", None)):
                                links += 1
                                continue
                            if e.is_dir(follow_symlinks=False):
                                if deep:
                                    if not system and system_reason(disp(e.path), is_file=False, deep=False):
                                        skipped += 1
                                    else:
                                        stack.append(e.path)
                                continue
                            if deep and not system and system_reason(disp(e.path), is_file=True, deep=False):
                                skipped += 1
                                continue
                            rows.append((st.st_size, st.st_mtime, disp(e.path), bool(attrs & CLOUD_ATTRS)))
                            if job and len(rows) % 500 == 0:
                                job.set(len(rows), os.path.basename(e.path))
                        except OSError:
                            unread += 1
        except KeyboardInterrupt:
            stopped = True
        finally:
            if job:
                job.close()
        key = {"size": lambda r: (-r[0], r[2].lower()), "name": lambda r: os.path.basename(r[2]).lower(),
               "new": lambda r: -r[1], "old": lambda r: r[1]}[order]
        rows.sort(key=key)
        total = sum(r[0] for r in rows if not r[3])
        self.remember("ls files %sin %s" % ("deep " if deep else "", here), [("file", sz, mt, p) for sz, mt, p, _ in rows])
        base = len(here.rstrip("\\/")) + 1
        print("%s%s file%s %s %s, %s%s" % (C["b"], T.count(len(rows)), "" if len(rows) == 1 else "s",
                                           "in and below" if deep else "directly in", here, T.size(hs(total)), C["x"]))
        if stopped:
            print("  %s" % T.c("warn", "Stopped with Ctrl+C - the list has the files found so far."))
        if not rows:
            if deep:
                print("  No files here or in any sub-folder.")
            elif self.cur.children:
                print(T.hint("  No files directly here - only folders. ls lists them;  ls files deep  lists every file"
                             " in them."))
            else:
                print("  No files directly here.")
        for i, (sz, mt, p, online) in enumerate(rows[:n], 1):
            name = p[base:] if deep else os.path.basename(p)
            print("%s  %s %s  %s%s" % (self._rn(i, p, 4), T.size(hs(sz)), T.date(fd(mt)), name,
                                          "  %s(online-only, not on this PC)%s" % (C["d"], C["x"]) if online else ""))
        if len(rows) > n:
            print(T.hint("  ... %d more (ls files %sall, limit, or print saves the whole list)"
                         % (len(rows) - n, "deep " if deep else ""), "meta"))
        extra = []
        if skipped:
            extra.append(skip_note(skipped, "system/app files/folders"))
        if links:
            extra.append("%d link%s skipped" % (links, "" if links == 1 else "s"))
        if unread:
            extra.append("%d unreadable" % unread)
        if extra:
            print("%s  (%s)%s" % (C["d"], ", ".join(extra), C["x"]))
        if rows:
            print(T.hint("Next: open 1 | show 1 | hash 1 | mem add 1 | print | move/delete"))
        if not deep and rows and self.cur.children:
            print(T.hint("All sub-folders too:  ls files deep", "meta"))

    def _go(self, arg):
        """Where cd/tree <arg> leads: a Node, or None (the reason is printed)."""
        arg = arg.strip().strip('"')
        if arg in ("..", "up"):
            return self.cur.parent or self.cur
        if arg.lower() in ("/", "\\", "~", "root", "home", "top"):
            return self.top_node
        if arg.isdigit() and 0 < int(arg) <= len(self.last_list):
            k = self.last_list[int(arg) - 1]
            if not self._alive(k):
                now = find_node(self.top_node, k.path())
                if now is None:
                    print("Folder %s is gone since this list was made (deleted, moved or rescanned)." % k.path())
                return now
            return k
        if os.path.isabs(arg) or (len(arg) > 1 and arg[1] == ":"):
            target = find_node(self.top_node, arg)
            if target is None:
                print("'%s' is not inside this scan (%s). Type the path on its own to switch to it." % (
                    arg, self.top_node.path()))
            return target
        target = self.cur
        for part in [p for p in arg.replace("/", "\\").split("\\") if p]:
            match = target.parent if part == ".." else child_ci(target, part)
            if match is None:
                print("No folder '%s' here. Use 'ls' and 'cd <#>'." % part)
                return None
            target = match
        return target

    def do_cd(self, arg):
        """cd <#|#,#,#|name|path|..|home>   enter a folder by list number, name or full path
                 cd 1,1,3   dive several levels: #1 here, then #1 inside it, then #3 (ls numbering)
                 cd ..,2    up one level, then into #2;   '..' up;  home (or / ~) = scan root
                 1.12: a number or a path typed on its own works too:  3   ..   D:\\Photos"""
        a = arg.strip().strip('"')
        if a.isdigit() and (self.last_rows[0] or "").startswith(self.MEM_DESC) and child_ci(self.cur, a) is None:
            return self._mem_row_cd(a)
        if DIVE_RE.match(a) and child_ci(self.cur, a) is None and ("," in a or " " in a):
            return self._dive(a)
        target = self._go(a)
        if target is None:
            return
        self.cur = target
        self.set_prompt()
        self._show_here()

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
        self._show_here()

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
        self._show_here()

    def _bare(self, s):
        """1.12: a number, '..' or a path typed on its own. Returns True when handled."""
        if s in ("..", "...") or re.match(r"^\.\.([\\/]\.\.)*[\\/]?$", s):
            levels = max(1, s.count(".."))
            return self.do_up(str(levels)) or True
        if s.isdigit():
            if (self.last_rows[0] or "").startswith(self.MEM_DESC):
                return self._mem_row_cd(s) or True
            if (self.last_rows[0] or "").startswith(self.BIN_DESC):
                print(T.hint("That list is the Recycle Bin:  bin restore %s  puts item %s back." % (s, s)))
                return True
            if self.last_list and self.nav_desc and self.last_rows[0] == self.nav_desc:
                if not 1 <= int(s) <= len(self.last_list):
                    print("There is no folder %s in the list on screen (1-%d)." % (s, len(self.last_list)))
                    return True
                self.do_cd(s)
            else:
                print(T.hint("The last list is not a folder list. Use  open %s  /  show %s  for its items, or ls / tree first."
                      % (s, s)))
            return True
        p = s.strip('"')
        if IS_WIN:
            pathlike = bool(re.match(r"^[A-Za-z]:([\\/].*)?$", p)) or p.startswith("\\\\")
        else:
            pathlike = p.startswith("/") or p.startswith("~/")
            p = os.path.expanduser(p)
        if not pathlike:
            return False
        self._jump(p)
        return True

    def _jump(self, p):
        """1.12 fix (Chokepoint Labs): 'f:\\', 'f:' or any folder path typed at the prompt goes there."""
        full = norm_root(p)
        if not os.path.isdir(lp(full)):
            if os.path.isfile(lp(full)):
                print(T.hint("That is a file. Use  open \"%s\"  or  show \"%s\"." % (full, full)))
            else:
                print("%s is not a folder that exists here (drives lists the drives)." % full)
            return
        node = find_node(self.top_node, full)
        if node is None:
            for key, (root, sc, cp) in list(self.scans.items()):
                if sc is not self.sc and find_node(root, full) is not None:
                    self._switch(root, sc, cp)
                    print("%s(switched to this session's scan of %s)%s" % (C["d"], sc.root, C["x"]))
                    node = find_node(root, full)
                    break
        if node is None:
            return self.do_drive(full)
        self.cur = node
        self.set_prompt()
        self._show_here()

    # --- 1.12: tree view (Chokepoint Labs' sketch): the branch you are in, numbered; 1.12.1: 3 levels deep ---
    TREE_DEPTH = 3
    TREE_PER_LEVEL = (25, 5, 3, 3, 3)     # folders shown under one folder at level 1, 2, 3... (tree all: every one)
    TREE_MAX_ROWS = 200

    def do_tree(self, arg):
        """tree [#|name|path|..]   the folder you are in as a tree, 3 levels deep (1.12.1), every folder numbered
                 top to bottom. Level 1 shows up to 25 folders, level 2 the 5 biggest in each, level 3 the 3 biggest.
                 Folders with more below than is shown end in \\...
                 3 or tree 3 goes into #3 (opens that branch), .. goes up, xtree (or ls) leaves the tree view.
                 While the tree view is on, cd / up / home and numbers show the tree.
tree all        every subfolder on every level (still 3 levels)
tree levels <1-6>   how many levels to show (remembered until you quit), e.g.  tree levels 1  = 1.12's one level
tree deep [depth] [minGB]   the older unnumbered many-level view (default 3 levels, folders >= 1 GB)"""
        a = arg.split()
        if a and a[0].lower() == "deep":
            return self._tree_deep(a[1:])
        if a and a[0].lower() in ("levels", "level", "depth") and len(a) > 1 and a[1].isdigit():
            self.tree_depth = max(1, min(6, int(a[1])))
            print(T.c("meta", "  tree shows %d level%s" % (self.tree_depth, "" if self.tree_depth == 1 else "s")))
            a = a[2:]
        elif a and a[0].lower() in ("levels", "level", "depth"):
            print(T.hint("tree levels takes a number from 1 to 6, e.g.  tree levels 2"))
            return
        limit = None
        if a and a[0].lower() in ("all", "full", "more"):
            limit, a = "all", a[1:]
        if a:
            target = self._go(" ".join(a))
            if target is None:
                return
            self.cur = target
            self.set_prompt()
        self.view = "tree"
        self._tree_view(limit)

    def tree_head(self, node):
        """'C:\\…\\…\\Sam\\Downloads\\': the scan root, one … per hidden level, the parent and this folder."""
        chain, n = [], node
        while n is not None:
            chain.append(n)
            n = n.parent
        chain.reverse()
        sep = os.sep
        root = chain[0].path()
        root = root if root.endswith(("\\", "/")) else root + sep
        if len(chain) == 1:
            return root
        named = [c.name for c in chain[-2:]] if len(chain) > 2 else [chain[-1].name]
        hidden = len(chain) - 1 - len(named)
        ell = T.g("ell")
        dots = [ell] * hidden if hidden <= 8 else [ell, "(%d levels)" % hidden, ell]
        return root + sep.join(dots + named) + sep

    COLOUR_LEGEND = (
        ("row", "  7", "list row numbers", "the numbers you type: 7, open 7, delete 1-5 (also in Next: hints and help)"),
        ("group", "Group 2", "group numbers", "dupes and similar groups: dupes clean 2, dupes keep new 2-4"),
        ("code", "ngq", "view codes", "in the prompt and the goto list: goto ngq"),
        ("value", "1.4 GB", "sizes", "every size column"),
        ("count", "7,753", "file and folder counts", "how many files a folder holds"),
        ("date", "2026-12-06", "dates", "newest file / last changed"),
        ("rating", "*5", "review ratings", "your own ratings, after the row number: rate 3 5, review *D"),
    )

    def do_colours(self, arg):
        """colours [set|preview|load|save|reset|families]   see and change dsize's colours (1.12.8)
                 colours                       every element with its colour, 256 / 16-colour forms and contrast
                 colours set <element> <#hex|name>   e.g. colours set row violet, colours set value #22D3EE
                                               (shows before / after first; y keeps it). colours set row default
                 colours set code <purple|blue|green|red|cyan|yellow|white>   the view-code badge
                 colours families on|off       help section names in the 5 command-family colours
                 colours preview <default|classic|bright>   try a built-in palette, y keeps it
                 colours load <file>           a palette file, or the text dsize-colours.html copies (preview first)
                 colours save [file]           write your colours to a file to keep or share
                 colours reset                 back to the dsize defaults
                 Kept in settings.json. --plain, plain on and NO_COLOR still turn every colour off. Delete / move
                 confirmations always stay bold red."""
        w = arg.split()
        a = w[0].lower() if w else ""
        if a in ("", "list", "show", "table"):
            return self._colours_table()
        if a == "set":
            return self._colours_set(w[1:])
        if a in ("families", "family"):
            on = w[1].lower() in ("on", "yes", "1") if len(w) > 1 else None
            if on is None:
                print(T.hint("Command-family colours in help: %s.  Use:  colours families on   or   off"
                             % ("on" if T.families else "off")))
                return
            over = dict(T.custom)
            over["families"] = on
            return self._colours_try(over, "command families %s" % ("on" if on else "off"))
        if a == "preview":
            name = w[1].lower() if len(w) > 1 else ""
            if name not in COLOUR_PALETTES:
                print("Palettes: " + " | ".join("%s (%s)" % (n, d) for n, (_, d) in COLOUR_PALETTES.items()))
                print(T.hint("Use:  colours preview classic"))
                return
            return self._colours_try(dict(COLOUR_PALETTES[name][0]), "palette " + name)
        if a == "load":
            path = arg.split(None, 1)[1].strip().strip('"') if len(w) > 1 else ""
            if not path:
                print(T.hint("Use:  colours load <file>   (a file from colours save, or the text dsize-colours.html copies)"))
                return
            if not os.path.isfile(path) and os.path.isfile(os.path.join(reports_dir(), path)):
                path = os.path.join(reports_dir(), path)
            try:
                with open(path, encoding="utf-8-sig") as f:
                    text = f.read(200000)
            except (OSError, UnicodeError) as ex:
                print("  %s Could not read %s (%s)" % (T.mark("warn"), path, ex))
                return
            over, notes = parse_colour_file(text)
            for n in notes:
                print("  %s %s" % (T.mark("warn"), n))
            if not over and "no colour lines found" in notes:
                return
            return self._colours_try(over, os.path.basename(path))
        if a == "save":
            path = arg.split(None, 1)[1].strip().strip('"') if len(w) > 1 else "dsize-colours.txt"
            if not os.path.isabs(path) and not os.path.dirname(path):
                path = os.path.join(reports_dir(), path)
            try:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(colour_file_text(T.custom))
            except OSError as ex:
                print("  %s Could not write %s (%s)" % (T.mark("warn"), path, ex))
                return
            print("  %s Saved to %s   (colours load %s reads it back)" % (T.mark("done"), path, path))
            return
        if a in ("reset", "default", "defaults"):
            if not T.custom:
                print("  Already the dsize default colours.")
                return
            if input("  Back to the dsize default colours (yours are forgotten; colours save keeps a copy)? y/n: "
                     ).strip().lower() not in ("y", "yes"):
                print("  Kept your colours.")
                return
            T.apply_colours({})
            save_setting("colours", None)
            print("  %s Default colours." % T.mark("done"))
            return
        print("Unknown: colours %s   (help colours)" % a)

    def _colours_table(self):
        if T.color == "none":
            print("Colour is off now (plain, NO_COLOR or output to a file): everything is plain text. Your choices are"
                  " kept for when colour is on.")
        print("%sColours%s (the same everywhere in dsize; * = your own, changed with  colours set)" % (C["b"], C["x"]))
        for k, (what, sample) in COLOUR_ELEMENTS.items():
            mark = "*" if k in T.custom else " "
            if k == "code":
                bg = T.custom.get("code", "45")
                name = next(n for n, v in BADGE_COLOURS.items() if v == bg)
                print(" %s %-9s %s  %-30s %s" % (mark, k, T.c("code", " f7b "), what,
                                                 T.c("meta", "badge on %s (16-colour codes everywhere)" % name)))
                continue
            spec = token_spec(T.tokens[k])
            h, n, s = spec.split("/")
            warn = colour_warnings(spec)
            print(" %s %-9s %-14s %-30s %s%s" % (mark, k, T.c(k, sample.strip()[:14].ljust(14)), what,
                                                 T.c("meta", "#%s 256:%s 16:%s %4.1f:1" % (h, n, s, contrast_on_black(h))),
                                                 "  " + T.c("warn", "! " + warn[0]) if warn else ""))
        print("   danger    %s  delete / move confirmations: always bold red" % (C["danger"] + "DELETE 3" + C["x"]))
        print(T.c("meta", "  Command-family colours in help: %s." % ("on" if T.families else "off")))
        print(T.hint("  Hints, usage lines and help (1.13.1): commands like  mem cd  take their family colour, numbers"
                     " like 1 the row colour, and the other words the explain colour."))
        print(T.c("meta", "  Folders in ls: share, bar and name turn ") + T.c("warn", "warn colour above 5%") +
              T.c("meta", " and ") + T.c("error", "error colour above 25%") + T.c("meta", " of the folder they are in."))
        print(T.c("meta", "  Drives: the whole line turns ") + T.c("warn", "warn colour at 75% full") +
              T.c("meta", " and ") + T.c("error", "error colour at 90% full") + T.c("meta", "."))
        print(T.hint("Next: colours set row violet | colours preview classic | colours load <file> | colours save"))

    def _colours_set(self, w):
        if len(w) < 2:
            print(T.hint("Use:  colours set <element> <#hex|name|default>   elements: " + ", ".join(COLOUR_ELEMENTS)))
            print("Names: " + ", ".join(COLOUR_NAMES))
            return
        k, val = w[0].lower(), " ".join(w[1:])
        if k == "danger":
            print("  Delete / move confirmations always stay bold red. Nothing changed.")
            return
        if k not in COLOUR_ELEMENTS:
            print("  No element called %s. Elements: %s" % (k, ", ".join(COLOUR_ELEMENTS)))
            return
        over = dict(T.custom)
        if val.lower() in ("default", "reset"):
            over.pop(k, None)
        elif k == "code":
            bg = BADGE_COLOURS.get(val.lower())
            if not bg:
                print("  The view-code badge can be: %s" % ", ".join(BADGE_COLOURS))
                return
            over["code"] = bg
        else:
            h = colour_value(val)
            if not h:
                print("  Not a colour: %s   (use #RRGGBB, e.g. #C084FC, or a name: %s ...)"
                      % (val, ", ".join(list(COLOUR_NAMES)[:8])))
                return
            over[k] = colour_spec(h)
            for wmsg in colour_warnings(over[k]):
                print("  %s %s: %s" % (T.mark("warn"), k, wmsg))
        return self._colours_try(over, "%s %s" % (k, val), focus=k)

    def _colours_preview_lines(self, focus=None):
        """A few dsize lines in the colours in force now."""
        L = []
        if focus and focus in COLOUR_ELEMENTS:
            what, sample = COLOUR_ELEMENTS[focus]
            L.append("  %s  %s" % (T.c(focus, sample.strip()), T.c("meta", what)))
        L.append("%s  #   %-10s %6s  %-20s %10s  %-10s  %s%s" % (C["b"], "Size", "%", "", "Files", "Newest", "Name", C["x"]))
        for i, (sz, frac, files, date, name) in enumerate(((98.6, .316, 402118, "2026-12-06", "Users"),
                                                            (61.0, .195, 189004, "2026-12-05", "Windows"),
                                                            (9.8, .031, 1920, "2025-06-02", "Games")), 1):
            col = C["r"] if frac > 0.25 else C["y"] if frac > 0.05 else ""
            L.append("%s  %s %s%5.1f%%%s  %s %s  %s  %s%s%s" % (
                T.num(i), T.size("%.1f GB" % sz), col, frac * 100, C["x"], bar(frac, col=col), T.count(files, 10),
                T.date(date, -10), col, name, C["x"]))
        L.append("%s  %s copies of %s %s %s to free" % (T.c("group", "Group 2"), T.count(3), T.c("value", "1.4 GB"),
                                                          T.g("dot"), T.c("value", "2.8 GB")))
        L.append(T.hint("Next: 3 or cd 3 goes there | show 3 | dupes keep 2"))
        L.append("%s [312.4 GB] %s[mem 1]%s (%s) > %s%s%s" % (T.c("dee", "C:\\"), C["g"], C["x"], T.c("code", "f7b"),
                                                               C["danger"], "DELETE 3", C["x"]))
        L.append("  ".join(T.c(f if T.families else "head", n) for f, n in zip(
            FAMILIES, ("Navigate", "Clean", "Change", "Hash", "Settings"))) + T.c("meta", "   (help section names)"))
        return L

    def _colours_try(self, over, what, focus=None):
        """Show the colours `over` on sample lines next to the ones in force, then keep them on y."""
        before = dict(T.custom)
        if T.color == "none":
            print("  Colour is off now (plain / NO_COLOR), so there is nothing to preview; keeping it for when colour "
                  "is on.")
        else:
            print(T.c("meta", "Now:"))
            for ln in self._colours_preview_lines(focus):
                print("  " + ln)
        T.apply_colours(over)
        if T.color != "none":
            print(T.c("meta", "With %s:" % what))
            for ln in self._colours_preview_lines(focus):
                print("  " + ln)
        if input("  Keep it? y/n: ").strip().lower() in ("y", "yes"):
            save_setting("colours", dict(T.custom) or None)
            print("  %s Kept (saved for next time).%s" % (T.mark("done"), "  colours reset goes back to the defaults."
                                                          if T.custom else ""))
            self._after_colour_change()
        else:
            T.apply_colours(before)
            print("  Not kept: colours as before.")

    def _after_colour_change(self):
        try:
            self.set_prompt()
        except Exception:
            pass


    do_colors = do_colours

    def help_limit(self):
        for line in """limit [t|b] [s|a|d|n|f|p] [number]   on ANY list command, anywhere on the line (1.12.5)
   t = top (default)   b = bottom
   s = size            a = age (top = oldest)   d = date (top = newest)
   n = name (A-Z)      f = file count            p = path
   number = how many rows (leave it out for all of them, re-sorted)
 Examples:
   inactive 2y limit t s 15    the 15 biggest folders untouched for 2 years
   inactive 2y limit b s 10    the 10 smallest
   inactive 2y limit t a 5     the 5 that have been untouched longest
   inactive 6m limit b a 10    the 10 most recently touched of them
   ls limit 5                  the first 5 of ls (its own order)
   scour backup limit t f 10   the 10 matches holding the most files
   dupes all limit t s 3       the 3 groups that free the most space (whole groups)
   mem limit t d 5             the 5 newest remembered files
 The words can be in any order (limit 15 s t), and limit can be anywhere: inactive limit t s 15 2y.
 Long words work too: top, bottom, size, age, date, name, files, path.
 The picked rows are numbered 1, 2, 3 ... so 3, open 3, delete 1-5 use the new numbers.
 The line under the list says what was cut: showing 15 of 212. tree is not cut (use tree levels).""".splitlines():
            print(T.hint(line))

    def do_xtree(self, arg):
        """xtree        leave the tree view: back to the normal size list (ls) for this folder; cd, up, home and
                 numbers show the size list again (1.12.2, Chokepoint Labs). Same as ls."""
        self.view = "ls"
        self._ls_view(arg)

    def _tree_rows(self, node, depth, every):
        """[(prefix, node or None, hidden count)]: the folders below node, depth levels, biggest first.
        None = a '... n more folders' line."""
        rows = []
        cap = None if every else self.TREE_MAX_ROWS
        pipe = "\u2502  " if T.unicode else "|  "

        def walk(n, level, pre):
            kids = sorted(n.children.values(), key=lambda k: k.size, reverse=True)
            per = len(kids) if every else self.TREE_PER_LEVEL[min(level, len(self.TREE_PER_LEVEL)) - 1]
            shown = kids[:per]
            more = len(kids) - len(shown)
            own = level == 1 and n.own > 0          # 'files directly here' closes level 1 only
            for i, k in enumerate(shown):
                if cap is not None and sum(1 for r in rows if r[1] is not None) >= cap:
                    rows.append((pre, None, -1))
                    return False
                last = i == len(shown) - 1 and not more and not own
                rows.append((pre + T.g("elbow" if last else "tee") + " ", k, 0))
                if level < depth and k.children:
                    if walk(k, level + 1, pre + ("   " if last else pipe)) is False:
                        return False
            if more:
                rows.append((pre + T.g("tee" if own else "elbow") + " ", None, more))
            return True
        walk(node, 1, "")
        return rows

    def _tree_view(self, limit=None, depth=None):
        node = self.cur
        depth = depth or getattr(self, "tree_depth", self.TREE_DEPTH)
        every = limit == "all"
        rows = self._tree_rows(node, depth, every)
        nodes = [r[1] for r in rows if r[1] is not None]
        self._set_nav(nodes, "tree %s" % node.path(), [("folder", k.size, k.newest, k.path()) for k in nodes])
        self._view_render = ("tree", limit, depth)
        nf = len(node.children)
        print("%s%s%s  %s  %s" % (C["b"], self.tree_head(node), C["x"], T.c("value", hs(node.size)),
                                  T.c("meta", "%d folder%s, %s file%s" % (nf, "" if nf == 1 else "s",
                                                                        "{:,}".format(node.files), "" if node.files == 1 else "s"))))
        ell = T.g("ell")

        shown_ids = set(id(k) for k in nodes)

        def label(pre, k):
            if k is None:
                return pre
            if not k.children:
                tail = ""
            elif all(id(c) in shown_ids for c in k.children.values()):
                tail = os.sep
            else:
                tail = os.sep + ell        # has subfolders that are not shown here
            return pre + k.name + tail
        texts = [label(pre, k) for pre, k, _ in rows]
        own_line = node.own > 0
        width = min(64, max([len(t) for t in texts] + [len(T.g("elbow")) + 1 + len("files directly here")]))
        num = 0
        for (pre, k, hidden), text in zip(rows, texts):
            if k is None:
                what = ("%s more folder%s (tree all)" % (hidden, "" if hidden == 1 else "s")) if hidden > 0 else \
                    "%s stopped at %d folders (tree all shows every one)" % (ell, self.TREE_MAX_ROWS)
                print("      %s%s" % (T.c("dee", pre), T.c("meta", "%s %s" % (ell, what) if hidden > 0 else what)))
                continue
            num += 1
            print("%s  %s%s  %s" % (self._rn(num, k.path(), 4), T.c("dee", pre), fit(text[len(pre):], max(10, width - len(pre))).ljust(
                width - len(pre)), T.c("value", "%10s" % hs(k.size))))
        if own_line:
            pre = T.g("elbow") + " "
            print("      %s%s  %s" % (T.c("dee", pre), T.c("meta", "files directly here".ljust(width - len(pre))),
                                       T.c("value", "%10s" % hs(node.own))))
        if not node.children:
            print("      %s" % T.c("meta", "(no subfolders here%s)" % (" - ls files lists the files" if node.own else "")))
        hints = []
        if nodes:
            hints.append("type a number to go in")
        if node.parent is not None:
            hints.append(".. goes up to %s" % (node.parent.name if node.parent.parent else node.parent.path()))
        hints.append("xtree leaves the tree (back to the size list)")
        print(T.c("meta", "      " + (" %s " % T.g("dot")).join(hints)))

    def _tree_deep(self, a):
        """The many-level tree of 1.11 and before (now  tree deep [depth] [minGB])."""
        depth = int(a[0]) if a and a[0].isdigit() else 3
        min_b = float(a[1]) * 1024 ** 3 if len(a) > 1 else 1024 ** 3

        def walk(n, d, pre):
            kids = [k for k in sorted(n.children.values(), key=lambda k: k.size, reverse=True) if k.size >= min_b]
            for i, k in enumerate(kids):
                last = i == len(kids) - 1
                print("%s%s %s%-9s%s %s" % (pre, T.g("elbow") if last else T.g("tee"), C["y"], hs(k.size), C["x"],
                                            k.name))
                if d > 1:
                    walk(k, d - 1, pre + ("   " if last else ("│  " if T.unicode else "|  ")))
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
        n = self._cap(int(arg) if arg.strip().isdigit() else 30)
        rows = heapq.nlargest(n, self._big_here())
        self.remember('top %d in %s' % (n, self.cur.path()), [('file', a, b, c) for a, b, c in rows])
        if not rows:
            print("No files >= %s here (change with --min on startup)." % hs(self.sc.min_bytes))
        for i, (sz, mt, p) in enumerate(rows, 1):
            print("%s  %s %s  %s" % (self._rn(i, p), T.size(hs(sz)), T.date(fd(mt)), p))

    def do_old(self, arg):
        """old [age] [n] [system]   largest files not modified for that long under current folder (default 2 years)
                 1.12.6: program, settings and app-data files are left out; add  system  to include them.
                 age: 2 or 2y (years), 6m or 18mo (months), 90d.   e.g.  old 6m   old 1y 50
old folders <age>  folders where no file changed for that long (same as: inactive <age>)"""
        a = arg.split()
        if a and a[0].lower() in ("folders", "folder", "dirs"):
            return self.do_inactive(" ".join(a[1:]) or "2y")
        with_sys = any(w.lower() in ("system", "sys", "apps") for w in a)
        a = [w for w in a if w.lower() not in ("system", "sys", "apps")]
        secs = parse_age(a[0]) if a else 2 * YEAR
        if secs is None:
            print(T.hint("old takes an age: 2 (years), 18m (months), 90d - e.g.  old 6m"))
            return
        n = self._cap(int(a[1]) if len(a) > 1 and a[1].isdigit() else 30)
        cutoff = time.time() - secs
        old = [b for b in self._big_here() if b[1] < cutoff]
        skipped = 0
        if not with_sys:                  # 1.12.6: program, settings and app-data files left out
            keep = [b for b in old if system_reason(b[2], is_file=True) is None]
            skipped, old = len(old) - len(keep), keep
        rows = heapq.nlargest(n, old)
        self.remember('old %s in %s' % (age_words(secs), self.cur.path()), [('file', a, b, c) for a, b, c in rows])
        print("%sFiles >= %s untouched for %s or more: %s total%s" % (C["b"], hs(self.sc.min_bytes), age_words(secs),
                                                                     hs(sum(b[0] for b in old)), C["x"]))
        self._say_skipped(skipped)
        for i, (sz, mt, p) in enumerate(rows, 1):
            print("%s  %s %s  %s" % (self._rn(i, p), T.size(hs(sz)), T.date(fd(mt)), p))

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
            print("%s  %s %s  %s" % (self._rn(i, p), T.size(hs(sz)), T.date(fd(mt)), p))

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

    def _hogs_found(self):
        """[(size, relative path, advice, Node)] for the well-known space hogs over 50 MB in this scan."""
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
        self._hogs_users = users is not None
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
                found.append((n.size, rel, why, n))
        found.sort(key=lambda f: f[0], reverse=True)
        return found

    def do_hogs(self, arg):
        """hogs         check well-known space hogs (temp, caches, installers, updates)"""
        found = self._hogs_found()
        rows = []
        for i, (sz, rel, why, n) in enumerate(found, 1):
            rows.append(("folder", sz, n.newest, n.path()))
            print("%s  %s %-60s %s%s%s" % (self._rn(i, n.path()), T.size(hs(sz)), rel, C["d"], why, C["x"]))
        self.remember("hogs in %s" % self.top_node.path(), rows)
        if found:
            print(T.hint("  show <#> opens Explorer there. Follow the advice next to each one before deleting anything."))
        if not found:
            print("  Nothing over 50 MB in the usual places%s." % ("" if self._hogs_users else
                                                                   " (scan a whole drive for this check)"))

    def do_info(self, arg):
        """info         scan summary"""
        sc = self.sc
        if sc.disk:
            print("  Drive: %s total, %s used, %s free (%.0f%% full)" % (hs(sc.disk.total), hs(sc.disk.used), hs(sc.disk.free),
                                                                       sc.disk.used * 100.0 / sc.disk.total))
        whole = sc.disk.total if sc.disk else 0          # 1.14.2 (Chokepoint Labs): % of the drive next to the sizes
        of = lambda n: " (%s of the drive)" % T.c("value", pct_text(n, whole)) if whole else ""
        print("  Scanned: %s%s in %s files, %s folders, %.0fs" % (hs(sc.scanned_bytes), of(sc.scanned_bytes),
                                                                  "{:,}".format(sc.scanned_files),
                                                                  "{:,}".format(sc.scanned_dirs), getattr(sc, "elapsed", 0)))
        if sc.target and sc.target > sc.scanned_bytes:
            miss = sc.target - sc.scanned_bytes
            share = " (%s of the drive)" % pct_text(miss, whole) if whole else \
                " (%s of the used space)" % pct_text(miss, sc.target)
            print("  %sUnaccounted: %s%s - hidden system files, restore points, or folders we couldn't read;"
                  " run as Administrator to reduce%s" % (C["y"], hs(miss), share, C["x"]))
        print("  Unreadable items: %s, junctions/links skipped: %s" % ("{:,}".format(sc.errors), "{:,}".format(sc.skipped_links)))
        n = getattr(sc, "threads", 1)
        print("  Read with %d thread%s%s" % (n, "" if n == 1 else "s", {"auto": " (auto for this drive type)",
                                                                       "chosen": " (your choice)"}.get(
                                                                           getattr(sc, "threads_how", ""), "")))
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
        n = self._cap(int(arg) if arg.strip().isdigit() else 20)
        if self.prev is None:
            pp = prev_path(self.cache_file) if self.cache_file else None
            if not pp or not os.path.exists(pp):
                print("No previous scan saved yet. It is kept automatically each time you rescan this path.")
                return
            with Busy("loading the previous scan"), open(pp, "rb") as f:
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

    # --- 1.15: reports (export html), snapshots and compare ---
    def do_export(self, arg):
        """export [file.csv] | export csv [file] | export html [file]   save this folder as a report (in dsize_reports)
                 export / export csv   folder sizes (from here, 4 levels) + big files as CSV (opens in Excel)
                 export html           one self-contained web page: summary, a treemap you can click into
                                       (colour by type or by age), biggest folders and files, types and ages.
                                       No internet needed; it opens in your browser."""
        words = arg.split()
        kind = "csv"
        if words and words[0].lower() in ("html", "htm", "csv", "web"):
            kind = "csv" if words[0].lower() == "csv" else "html"
            words = words[1:]
        name = " ".join(words).strip().strip('"')
        if kind == "csv" and name.lower().endswith((".html", ".htm")):
            kind = "html"
        if kind == "html":
            return self._export_html(name)
        fn = name or "export_%s.csv" % time.strftime("%Y%m%d_%H%M%S")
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
        print(T.hint("A web page with a treemap instead:  export html"))

    def _export_html(self, name):
        if T.faces:
            print("  %s building the report for %s" % (T.face("thinking", None, 1), self.cur.path()))
        page = scan_report_html(self.cur, self.sc, self._big_here())
        fn = name or "report_%s_%s.html" % (_safe_part(os.path.basename(self.cur.path().rstrip("\\/")) or
                                                        os.path.splitdrive(self.cur.path())[0].rstrip(":") or "root"),
                                             time.strftime("%Y%m%d_%H%M%S"))
        p = write_report(page, fn)
        err = open_report(p)
        print("%s report saved %s %s%s" % (T.mark("done"), T.g("dot"), p, "" if err else "  (opened in your browser)"))

    def do_snap(self, arg):
        """snap | snap save [name] | snap delete <name|#> | snap auto [on|off]   snapshots of this scan, for compare
                 snap save before-cleanup   keep the whole scan as it is now, under a name
                 snap / snap list [all]     the snapshots of this drive (all: every drive), numbered
                 snap delete 2              remove one (asks first)
                 snap auto off              stop the automatic daily snapshot (one per drive per day, the
                                            first full scan of the day; the last 10 days are kept)
                 Then:  compare before-cleanup   (or compare 2) shows what grew, shrank, appeared or vanished."""
        words = arg.split()
        sub = words[0].lower() if words else "list"
        rest = " ".join(words[1:]).strip().strip('"')
        if sub in ("list", "ls", "all"):
            return self._snap_list(all_drives=(sub == "all" or rest.lower() == "all"))
        if sub in ("save", "take", "new"):
            name = rest or time.strftime("%Y-%m-%d_%H%M")
            if not SNAP_NAME_RE.match(name) or name.lower().startswith("auto-") or name.strip(" .") != name:
                print(T.hint("A snapshot name uses letters, numbers, spaces, - _ . (up to 40), not starting with auto-:"
                             "  snap save before-cleanup"))
                return
            if os.path.exists(snap_files(snap_tag(self.sc.root), name)[0]):
                print(T.hint("There is already a snapshot called %s. Pick another name, or  snap delete %s  first."
                             % (name, name)))
                return
            if T.faces:
                print("  %s saving snapshot \"%s\" of %s" % (T.face("thinking", None, 2), name, self.sc.root))
            info = snap_save(self.top_node, self.sc, name)
            print("%s snapshot \"%s\" saved: %s, %s files %s %s on disk" % (
                T.mark("done"), name, hs(info["size"]), "{:,}".format(info["files"]), T.g("dot"), hs(info["bytes"])))
            print(T.hint("Later, after a change:  compare %s" % (name if " " not in name else '"%s"' % name)))
            return
        if sub in ("delete", "del", "remove", "rm"):
            info = self._snap_pick(rest)
            if info is None:
                return
            try:
                ans = input("Delete snapshot \"%s\" of %s (%s)? [y/N] " % (info["name"], info["root"], fd(info["created"])))
            except (EOFError, KeyboardInterrupt):
                ans = ""
            if ans.strip().lower() not in ("y", "yes"):
                print("Cancelled - nothing was changed.")
                return
            snap_delete(info)
            print("Snapshot \"%s\" deleted." % info["name"])
            return
        if sub == "auto":
            if rest.lower() in ("on", "off"):
                save_setting("snap_auto", None if rest.lower() == "on" else "off")
            state = "off" if load_settings().get("snap_auto") == "off" else "on"
            print("Automatic daily snapshot: %s." % state)
            print(T.hint("snap auto on | snap auto off"))
            return
        print(T.hint("snap | snap save [name] | snap delete <name|#> | snap auto on|off   (help snap)"))

    def _snap_list(self, all_drives=False):
        snaps = snap_all(None if all_drives else self.sc.root)
        self.snap_list = snaps
        if not snaps:
            print("No snapshots of %s yet. Save one with  snap save <name>  (an automatic one is kept for each day you"
                  " scan, unless  snap auto off)." % self.sc.root)
            return
        print("%sSnapshots of %s (newest first)%s" % (C["b"], "every drive" if all_drives else self.sc.root, C["x"]))
        for i, s in enumerate(snaps, 1):
            print("  %s  %-24s %s  %s  %s files  %s%s" % (
                T.num(i), s["name"], T.date(fd(s["created"]) + time.strftime(" %H:%M", time.localtime(s["created"]))),
                T.size(hs(s["size"])), T.count(s["files"]), T.c("meta", "%s on disk" % hs(s.get("bytes", 0))),
                (" " + T.c("meta", s["root"])) if all_drives else (" " + T.c("meta", "auto") if s.get("auto") else "")))
        print(T.hint("compare <name|#>  (with the scan now) | compare <#> <#>  (two snapshots) | add  html  for a"
                     " web page", "meta"))

    def _snap_pick(self, word, quiet=False):
        w = (word or "").strip().strip('"')
        if not w:
            if not quiet:
                print(T.hint("Say which snapshot: a name or its number in  snap list"))
            return None
        snaps = getattr(self, "snap_list", None) or snap_all(self.sc.root)
        if w.isdigit():
            i = int(w)
            if 1 <= i <= len(snaps):
                return snaps[i - 1]
            if not quiet:
                print("No snapshot number %s (snap list shows %d)." % (w, len(snaps)))
            return None
        for s in snap_all(self.sc.root) + snap_all():
            if s["name"].lower() == w.lower():
                return s
        if not quiet:
            print(T.hint("No snapshot called %s. snap list shows them." % w))
        return None

    def do_compare(self, arg):
        """compare <snapshot|#|prev> [<snapshot|#>] [html]   what grew, shrank, appeared or vanished here
                 compare before-cleanup     that snapshot against the scan you are looking at, in this folder
                 compare 3 1                two snapshots (older first)
                 compare prev               the previous scan of this drive (the same as diff)
                 ... html                   also write it as a web page and open it
                 Numbers in the list go into folders that grew:  cd 2,  open 2,  print ..."""
        words = re.findall(r'"[^"]*"|\S+', arg)
        html_out = any(w.lower() in ("html", "--html", "web") for w in words)
        words = [w.strip('"') for w in words if w.lower() not in ("html", "--html", "web")]
        if not words:
            print(T.hint("compare <snapshot|#|prev> [<snapshot|#>] [html]   e.g.  compare before-cleanup  (snap list"
                         " shows them)"))
            self._snap_list()
            return
        if len(words) > 2:
            print(T.hint("Put a name with spaces in quotes:  compare \"before clean up\""))
            return
        olds = []
        for w in words:
            if w.lower() in ("prev", "previous", "last"):
                pp = prev_path(self.cache_file) if self.cache_file else None
                if not pp or not os.path.exists(pp):
                    print("No previous scan saved yet. It is kept automatically each time you rescan this path.")
                    return
                with Busy("loading the previous scan"), open(pp, "rb") as f:
                    r, s = pickle.load(f)
                olds.append(("previous scan (%s)" % fd(getattr(s, "scanned_at", 0) or os.path.getmtime(pp)), r, s))
                continue
            info = self._snap_pick(w)
            if info is None:
                return
            if T.faces:
                print("  %s comparing with snapshot \"%s\" (%s)" % (T.face("thinking", None, 3), info["name"],
                                                                    fd(info["created"])))
            try:
                r, s = snap_load(info)
            except Exception as ex:
                print("%s Could not read snapshot \"%s\": %s" % (T.mark("error"), info["name"], ex))
                return
            olds.append(("snapshot \"%s\" (%s)" % (info["name"], fd(info["created"])), r, s))
        here = self.cur.path()
        if len(olds) == 1:
            (old_label, oroot, osc), new_label, nroot, nsc = olds[0], "the scan now (%s)" % (
                fd(getattr(self.sc, "scanned_at", 0)) or "this session"), self.top_node, self.sc
            new_node = self.cur
        else:
            (old_label, oroot, osc), (new_label, nroot, nsc) = olds
            new_node = find_node(nroot, here)
        old_node = find_node(oroot, here)
        if old_node is None and new_node is None:
            print("%s is not part of %s." % (here, "these snapshots" if len(olds) > 1 else old_label))
            return
        res = compare_trees(old_node, osc, new_node, nsc)
        self._show_compare(here, res, old_label, new_label, live=len(olds) == 1)
        if html_out:
            p = write_report(compare_report_html(here, res, old_label, new_label),
                             "compare_%s.html" % time.strftime("%Y%m%d_%H%M%S"))
            err = open_report(p)
            print("%s report saved %s %s%s" % (T.mark("done"), T.g("dot"), p, "" if err else "  (opened in your browser)"))
        elif res["rows"] or res["new_big"]:
            print(T.hint("As a web page:  compare %s html" % " ".join('"%s"' % w if " " in w else w for w in words), "meta"))

    def _show_compare(self, here, res, old_label, new_label, live=True, n=25):
        d = res["new_size"] - res["old_size"]
        print("%sCompared %s with %s:%s" % (C["b"], old_label, new_label, C["x"]))
        print("  %s %s %s %s (%s)" % (here, T.size(hs(res["old_size"]), 0), T.g("arrow"), T.size(hs(res["new_size"]), 0),
                                      T.c("error" if d > 0 else "ok", hsd(d))))
        rows = res["rows"][:self._cap(n)]
        keep, nav = [], []
        for d2, name, now_n, was_n in rows:
            tag = "" if now_n and was_n else " (new)" if now_n else " (gone)"
            i = len(nav) + 1 if (now_n is not None and live) else None
            if i:
                nav.append(now_n)
                keep.append(("folder", now_n.size, now_n.newest, now_n.path()))
            print("  %s %s %s  %s%s" % (T.num(i) if i else "   ", T.c("error" if d2 > 0 else "ok", "%-11s" % hsd(d2)),
                                        T.size(hs(now_n.size if now_n else 0)), name, tag))
        if not res["rows"]:
            print("  No change in the sub-folders here.")
        elif len(res["rows"]) > len(rows):
            print("  " + T.c("meta", "... %d more changed folders (the html page lists up to 300)" % (len(res["rows"]) - len(rows))))
        if res["own"]:
            print("  %-11s files directly in this folder" % hsd(res["own"]))
        nb = res["new_big"]
        if nb:
            print("%sNew big files (%d, %s):%s" % (C["b"], len(nb), hs(sum(b[0] for b in nb)), C["x"]))
            for sz, mt, p in nb[:10]:
                i = len(keep) + 1 if live else None
                if live:
                    keep.append(("file", sz, mt, p))
                print("  %s %s %s  %s" % (T.num(i) if i else "   ", T.size(hs(sz)), T.date(fd(mt)), p))
        gb = res["gone_big"]
        if gb:
            print("%sBig files that are gone (%d, %s):%s" % (C["b"], len(gb), hs(sum(b[0] for b in gb)), C["x"]))
            for sz, mt, p in gb[:5]:
                print("      %s %s  %s" % (T.size(hs(sz)), T.date(fd(mt)), T.c("meta", p)))
        print("%s %s shrank %s %s grew %s %d new big file%s" % (
            T.mark("done"), T.c("ok", hs(res["shrank"])), T.g("dot"), T.c("error", hs(res["grew"])), T.g("dot"),
            len(nb), "" if len(nb) == 1 else "s"))
        if live and keep:
            self.last_list = nav
            self.remember("compare in %s" % here, keep)
            print(T.hint("cd <#> goes into a folder that changed; open/show/print use these numbers", "meta"))

    # --- 1.15: Hunter ---
    def do_hunt(self, arg):
        r"""hunt | hunt <name> | hunt new profile <name> | hunt edit profile <name> | hunt show profile <name> | hunt folder   run saved hunts
                 A hunt profile (a small .json file in dsize's hunts folder) says where to look, what to look for
                 (name words, types, size, dates, words inside documents) and where to COPY what it finds.
                 hunt new profile "Tax papers"   make a profile by answering a few questions (folders, name
                                       words, types, size, dates, copy or move, where to put them)
                                       (hunt new Tax papers works too)
                 hunt edit profile <name>   the same questions, Enter keeps each answer
                 hunt notepad profile <name>   change the file itself in Notepad (... <name> notepad = template);
                                       single backslashes, comments and trailing commas are fine there
                 hunt Tax papers       show the plan; Enter starts it, n cancels. Matches are copied (the
                                       originals are not touched) into <destination>\<name>_<date_time>\ with
                                       hunt_report.html, which opens in your browser.
                 hunt show profile <name>      the plan only;  hunt  lists the profiles
                 Hunter always runs in this visible window with you at the keyboard: it shows its plan, waits for
                 you, and writes the report. "action": "move" in a profile still needs the typed MOVE phrase.
                 Outside dsize: dsize-hunt.cmd (double-click), or  dsize --hunt <name> [--auto]  (5 s countdown)."""
        words = arg.split()
        sub = words[0].lower() if words else ""
        if len(words) > 2 and words[1].lower() in ("profile", "profiles") and sub not in ("list", "ls", "folder"):
            words = words[:1] + words[2:]          # 1.16.6 (Chokepoint Labs): hunt new profile "Tax papers" = hunt new Tax papers
        rest = " ".join(words[1:]).strip().strip('"')
        if not sub or sub in ("list", "ls"):
            return self._hunt_list()
        if sub == "folder":
            d = self._hunt_home()
            err = launch(d)
            print("Hunt profiles: %s%s" % (d, "" if err else "  (opened)"))
            return
        if sub in ("new", "make", "create"):
            return self._hunt_new(rest)
        if sub in ("notepad", "open", "text"):
            path = self._hunt_path(rest)
            if path:
                self._edit(path)
            return
        if sub in ("edit", "change"):
            path = self._hunt_path(rest)
            if not path:
                return
            if not interactive():
                self._edit(path)
                return
            try:
                cur = lenient_json(open(path, encoding="utf-8-sig", errors="replace").read(), os.path.basename(path))
            except ValueError as ex:
                print("%s %s" % (T.mark("warn"), ex))
                print(T.hint("Fix that line:  hunt notepad profile %s   or start again:  hunt new profile <other name>"
                             % os.path.splitext(os.path.basename(path))[0]))
                return
            if not isinstance(cur, dict):
                cur = {}
            bad = [k for k in cur if any(w in k.lower().replace("-", "_") for w in HUNT_FORBIDDEN)]
            for k in bad:
                cur.pop(k)
                print("  %s" % T.c("warn", "Removed \"%s\": Hunter only runs visibly." % k))
            prof = self._hunt_ask(str(cur.get("name") or os.path.splitext(os.path.basename(path))[0]), cur)
            if prof is not None:
                hunt_save(path, prof)
                self._hunt_saved(path)
            return
        if sub in ("show", "plan", "check"):
            path = self._hunt_path(rest)
            if not path:
                return
            try:
                prof, notes = hunt_load(path)
            except ValueError as ex:
                print("%s %s" % (T.mark("warn"), ex))
                slug = os.path.splitext(os.path.basename(path))[0]
                print(T.hint("Fix it:  hunt edit profile %s  (answers questions)  or  hunt notepad profile %s" % (slug, slug)))
                return
            show_hunt_plan(prof, notes)
            print(T.hint("Run it:  hunt %s" % prof["name"]))
            return
        if sub == "run":
            words = words[1:]
        path = self._hunt_path(" ".join(words).strip('"'))
        if not path:
            return
        try:
            prof, notes = hunt_load(path)
        except ValueError as ex:
            print("%s %s" % (T.mark("warn"), ex))
            slug = os.path.splitext(os.path.basename(path))[0]
            print(T.hint("Fix it:  hunt edit profile %s  (answers questions)  or  hunt notepad profile %s" % (slug, slug)))
            return
        rows = hunt_run(prof, notes)
        if rows:
            got = [("file", r[0], r[1], r[3]) for r in rows if r[4] in ("copied", "moved", "renamed") and r[3]]
            if prof["action"] == "move":
                self._after()
            if got:
                self.remember("hunt %s results" % prof["name"], got)
                print(T.hint("The copies are a numbered list now: open 1 | show 1 | mem add 1-3 | sort date", "meta"))

    def _hunt_home(self):
        for d in hunt_dirs():
            try:
                os.makedirs(d, exist_ok=True)
                probe = os.path.join(d, ".dsize_write_test")
                with open(probe, "w") as f:
                    f.write("x")
                os.remove(probe)
                return d
            except OSError:
                continue
        return hunt_dirs()[-1]

    def _hunt_path(self, word):
        if not word:
            print(T.hint("Say which hunt:  hunt <name>   (hunt lists them,  hunt new profile <name>  makes one)"))
            return None
        profs = hunt_profiles()
        if word.isdigit() and getattr(self, "hunt_list", None) and 0 < int(word) <= len(self.hunt_list):
            return self.hunt_list[int(word) - 1]
        path = hunt_find(word)
        if not path:
            print(T.hint("No hunt profile called %s. %s" % (word, "hunt lists them." if profs else
                                                                "Make one:  hunt new profile %s" % word)))
        return path

    def _hunt_list(self):
        profs = hunt_profiles()
        self.hunt_list = list(profs.values())
        if not profs:
            print("No hunt profiles yet. %s" % T.hint("Make one:  hunt new profile \"Tax papers\"   (it opens in Notepad to edit)"))
            print(T.c("meta", "Profiles live in %s" % self._hunt_home()))
            return
        print("%sHunt profiles%s" % (C["b"], C["x"]))
        for i, p in enumerate(self.hunt_list, 1):
            try:
                prof, notes = hunt_load(p)
                desc = "%s %s %s folder%s %s %s" % (prof["action"].upper(), T.g("dot"), len(prof["search"]),
                                                    "" if len(prof["search"]) == 1 else "s", T.g("dot"),
                                                    "; ".join(hunt_filters_text(prof))[:60])
                name = prof["name"]
            except ValueError as ex:
                name, desc = os.path.splitext(os.path.basename(p))[0], T.c("warn", "can't run: %s" % str(ex).split("\n")[0][:70])
            print("  %s  %-24s %s" % (T.num(i), name, T.c("meta", desc)))
        print(T.hint("hunt <#|name> runs one (plan first) | hunt show profile <#> | hunt edit profile <#> | hunt new profile <name>", "meta"))

    @staticmethod
    def hunt_clean_name(name):
        """Chokepoint Labs (1.16.2 test): 'hunt new [iphone]', 'hunt new <Tax papers>', 'hunt new hunt new Tax papers', 'hunt new profile "x"' and
        quotes all mean the name inside."""
        name = name.strip()
        while re.match(r"^(hunt\s+(new|make|create)\s+(profile\s+)?|profile\s+)\S", name, re.I):
            name = re.sub(r"^(hunt\s+(new|make|create)\s+(profile\s+)?|profile\s+)", "", name, flags=re.I).strip()
        while len(name) >= 2 and name[0] + name[-1] in ("[]", "<>", '""', "''", "()", "{}"):
            name = name[1:-1].strip()
        return name

    def _hunt_new(self, name):
        name = self.hunt_clean_name(name)
        words = name.split()
        notepad = bool(words) and words[-1].lower() in ("notepad", "blank", "template")
        if notepad:
            name = " ".join(words[:-1])
        if not name:
            print(T.hint("Give it a name:  hunt new profile \"Tax papers\""))
            return
        d = self._hunt_home()
        path = os.path.join(d, hunt_slug(name) + ".json")
        if os.path.exists(path):
            print(T.hint("%s already exists. Change it:  hunt edit profile %s" % (path, hunt_slug(name))))
            return
        if notepad or not interactive():
            prof = collections.OrderedDict(HUNT_TEMPLATE)
            prof["name"] = name
            if not IS_WIN:
                prof["search"] = ["~/Documents", "~/Desktop", "~/Downloads"]
                prof["destination"] = "hunts/results"
            hunt_save(path, prof)
            print("%s made %s" % (T.mark("done"), path))
            print("  It looks in Documents, Desktop and Downloads for PDF, Excel and Word files with tax or invoice"
                  " in the name, and COPIES them to %s." % os.path.join(app_dir(), "hunts", "results"))
            print(T.hint("Change it and save (single backslashes in folders are fine), then:  hunt show %s"
                         % hunt_slug(name)))
            self._edit(path)
            return
        prof = self._hunt_ask(name, None)
        if prof is None:
            return
        hunt_save(path, prof)
        self._hunt_saved(path)

    def _hunt_saved(self, path):
        print("%s saved %s" % (T.mark("done"), path))
        try:
            p, notes = hunt_load(path)
        except ValueError as ex:
            print("%s %s" % (T.mark("warn"), ex))
            return
        show_hunt_plan(p, notes)
        slug = os.path.splitext(os.path.basename(path))[0]
        print(T.hint("Run it:  hunt %s   |  change it:  hunt edit profile %s   (or  hunt notepad profile %s)" % (slug, slug, slug)))

    def _hunt_ask(self, name, old):
        """The questions, with any unexpected error turned into a plain message (1.16.2 test: a raw Error: 'meta')."""
        try:
            return self._hunt_questions(name, old)
        except Exception as ex:          # never a raw KeyError: say what happened and that nothing was saved
            print()
            print("%s The questions stopped because of a problem in dsize (%s: %s). Nothing was saved."
                  % (T.mark("error"), type(ex).__name__, ex))
            print(T.hint("You can still make the profile in Notepad:  hunt new profile %s notepad" % name))
            return None

    def _hunt_questions(self, name, old):
        """1.16.1: make or change a profile by answering questions, so nobody has to edit JSON by hand.
        old: the current profile dict (hunt edit) - Enter keeps each value, a single - clears it."""
        old = old or {}
        here = self.cur.path() if getattr(self, "cur", None) is not None else os.getcwd()
        print("%sHunt: %s%s   %s" % (C["b"], name, C["x"], T.c("meta", "Enter or y = %s, no or any = no limit, q = stop"
                                                                     " without saving" % (
            "keep what is there" if old else "the suggestion in [ ]"))))

        def show(v):
            if isinstance(v, list):
                return "; ".join(v) if v else "any"
            return v or "any"

        def ask(question, cur, check, example="", kind="filter"):
            """kind: filter (no/any = no limit), pick (no/any = the suggestion too: copy or move, Put them in) or
            folders (needs folders: no/any are asked again)."""
            for _ in range(3):
                try:
                    ans = input("  %s%s %s[%s]%s: " % (question, T.c("meta", "  e.g. " + example) if example else "",
                                                       T.code("meta"), show(cur), C["x"])).strip()
                except (EOFError, KeyboardInterrupt):
                    print()
                    return None, False
                low = ans.lower().strip(".!")
                if low in ("q", "quit", "stop", "cancel"):
                    return None, False
                if not ans or low in HUNT_YES_WORDS:
                    if ans:
                        print("    %s" % T.c("meta", "= %s" % show(cur)))
                    return cur, True
                if low in HUNT_ANY_WORDS or ans == "-":
                    if kind == "pick":
                        print("    %s" % T.c("meta", "= %s" % show(cur)))
                        return cur, True
                    if kind == "folders":
                        print("    %s %s is an answer, not a folder: Enter = the suggestion, or type folders"
                              % (T.mark("warn"), ans))
                        continue
                    print("    %s" % T.c("meta", "= any (no limit)"))
                    return ([] if isinstance(cur, list) else ""), True
                try:
                    return check(ans), True
                except ValueError as ex:
                    print("    %s %s%s" % (T.mark("warn"), ex, ("  e.g. " + example) if example else ""))
            print("    Kept %s." % show(cur))
            return cur, True

        def split_words(a):
            ws = [w for w in re.split(r"[,;]\s*|\s+", a.strip().strip('"')) if w]
            odd = [w for w in ws if w.lower() in HUNT_ANY_WORDS + HUNT_YES_WORDS]
            if odd:
                print("    %s" % T.c("warn", "%s will be looked for as %s too (to mean any, answer just  no)"
                                     % (", ".join(odd), "a word" if len(odd) == 1 else "words")))
            return ws

        def folders(a):
            out = []
            for p in re.split(r"[;\n]", a):
                p = p.strip().strip('"').strip()
                if not p:
                    continue
                if p.lower() in ("here", "."):
                    p = here
                if not os.path.isabs(_expand(p)):
                    raise ValueError("%s is not a full folder path (start with a drive, like D:\\)" % p)
                if not os.path.isdir(lp(_expand(p))):
                    print("    %s" % T.c("warn", "%s is not there now; it will be skipped until it is" % p))
                out.append(p)
            if not out:
                raise ValueError("give at least one folder")
            return out

        def types(a):
            ws = split_words(a.lower())
            for t in ws:
                if t not in HUNT_TYPE_WORDS and not re.match(r"^\.?[\w\-]{1,12}$", t):
                    raise ValueError("%s is not a type or an extension" % t)
            return ws

        def size(a):
            t = a.lower().replace(" ", "")
            lo = hi = ""
            m = re.match(r"^(.+?)(?:-|to|\.\.)(.+)$", t)
            if m and parse_size(m.group(1)) is not None:
                lo, hi = m.group(1), m.group(2)
            elif t.startswith(("over", ">", "min", "atleast", "from")) or t.endswith("+"):
                lo = re.sub(r"^(over|>=?|min|atleast|from)", "", t).rstrip("+")
            elif t.startswith(("under", "<", "max", "upto", "below")):
                hi = re.sub(r"^(under|<=?|max|upto|below)", "", t)
            else:
                lo = t
            for v in (lo, hi):
                if v and parse_size(v) is None:
                    raise ValueError("%s is not a size (1KB, 5MB, 2GB)" % v)
            return {"min": lo.upper(), "max": hi.upper()}

        def date(field):
            def check(a):
                t = _hunt_date(a, field)
                if field == "changed before":       # 1.16.6: after 6m + before 6m = an empty range
                    m2 = prof.get("modified") if isinstance(prof.get("modified"), dict) else {}
                    try:
                        t0 = _hunt_date(m2.get("after"), "changed after")
                    except ValueError:
                        t0 = None
                    if t and t0 and t - t0 < 86400:
                        raise ValueError("changed after is %s, so before must be later than that (nothing could"
                                         " match)" % fd(t0))
                return a
            return check

        def action(a):
            a = a.lower()
            if a not in ("copy", "move"):
                raise ValueError("type copy or move")
            return a

        def dest(a):
            a = a.strip().strip('"')
            full = os.path.normpath(_expand(a) if os.path.isabs(_expand(a)) else os.path.join(app_dir(), _expand(a)))
            if not os.path.isabs(_expand(a)):
                print("    %s" % T.c("meta", "= %s (inside the dsize folder)" % full))
            return a
        default_search = old.get("search") or (["%USERPROFILE%\\Documents", "%USERPROFILE%\\Desktop",
                                                 "%USERPROFILE%\\Downloads"] if IS_WIN else
                                                ["~/Documents", "~/Desktop", "~/Downloads"])
        if isinstance(default_search, str):
            default_search = [default_search]
        sz = old.get("size") if isinstance(old.get("size"), dict) else {}
        size_now = "-".join(x for x in (str(sz.get("min") or ""), str(sz.get("max") or "")) if x)
        if sz.get("max") and not sz.get("min"):
            size_now = "under %s" % sz["max"]
        elif sz.get("min") and not sz.get("max"):
            size_now = "over %s" % sz["min"]
        mod = old.get("modified") if isinstance(old.get("modified"), dict) else {}
        aslist = lambda v: [v] if isinstance(v, str) and v else (v if isinstance(v, list) else [])
        prof = collections.OrderedDict(old)
        prof["name"] = name
        steps = (
            ("search", "Folders to look in (; between, here = this folder)", default_search, folders,
             "D:\\Photos; E:\\Papers"),
            ("name_contains", "Name has any of these words (* ? allowed)", aslist(old.get("name_contains")),
             split_words, "iphone invoice"),
            ("types", "Types (pdf word excel ppt text image video audio archive, or an extension)",
             aslist(old.get("types")), types, "image video  or  jpg"),
            ("text_contains", "Words inside documents, all must be there (slower)", aslist(old.get("text_contains")),
             split_words, "receipt 2023"),
            ("size", "Size", size_now, size, "over 10MB  or  1KB-50MB  or  under 2GB"),
            ("after", "Changed after", str(mod.get("after") or ""), date("changed after"), "2023-01-31  or  6m  or  2y"),
            ("before", "Changed before", str(mod.get("before") or ""), date("changed before"), "2024-01-01  or  1m"),
            ("action", "copy or move", str(old.get("action") or "copy"), action, ""),
            ("destination", "Put them in", str(old.get("destination") or ("hunts\\results" if IS_WIN else
                                                                         "hunts/results")), dest, "D:\\Found"),
        )
        for key, q, cur, check, ex in steps:
            if key == "size":
                v, go = ask(q, cur, lambda a: size(a), ex)
                if go:
                    prof["size"] = v if isinstance(v, dict) else (size(v) if v else {"min": "", "max": ""})
            elif key in ("search", "action", "destination"):
                v, go = ask(q, cur, check, ex, "folders" if key == "search" else "pick")
                if go:
                    prof[key] = v
            elif key in ("after", "before"):
                v, go = ask(q, cur, check, ex)
                if go:
                    m2 = prof.get("modified") if isinstance(prof.get("modified"), dict) else {}
                    m2 = collections.OrderedDict(m2)
                    m2[key] = v
                    prof["modified"] = m2
            else:
                v, go = ask(q, cur, check, ex)
                if go:
                    prof[key] = v
            if not go:
                print("Stopped - nothing was saved.")
                return None
            if key == "before":
                p2 = dict(prof)
                if not (p2.get("name_contains") or p2.get("types") or p2.get("text_contains")
                        or any((p2.get("size") or {}).values()) or any((p2.get("modified") or {}).values())):
                    print("    %s" % T.c("warn", "No filter yet, so this would copy every file. Give at least a"
                                                 " name word, a type, a size or a date."))
                    v, go = ask("Name has any of these words", [], split_words, "tax invoice")
                    if not go or not v:
                        print("Stopped - nothing was saved (a hunt needs at least one filter).")
                        return None
                    prof["name_contains"] = v
        for k in ("exclude", "include_system", "layout", "notes"):
            prof.setdefault(k, HUNT_TEMPLATE[k] if k != "notes" else
                            "Made with hunt new. Change it with: hunt edit profile %s" % hunt_slug(name))
        order = [k for k in HUNT_KEYS if k in prof] + [k for k in prof if k not in HUNT_KEYS]
        return collections.OrderedDict((k, prof[k]) for k in order)

    def _edit(self, path):
        if IS_WIN:
            try:
                import subprocess
                subprocess.Popen(["notepad.exe", path])
                print("Opened in Notepad: %s" % path)
                return
            except OSError:
                pass
        print("Edit it with any text editor: %s" % path)

    # --- 1.15: seal / unseal (.dee passphrase lock) ---
    SEAL_NOTES = (
        "There is NO passphrase recovery. Forget it and the files are gone for good - nobody, including"
        " Chokepoint Labs, can open them.",
        "Protects against: a lost USB stick or laptop, a file sent by email or cloud, someone browsing a shared PC.",
        "Does not protect against: a weak passphrase, malware or a keylogger, the originals left behind, or"
        " anyone seeing the file's size. For high stakes use VeraCrypt or 7-Zip AES-256.",
        "dsize's .dee format is built from standard parts (scrypt, SHAKE-256, BLAKE2b) but the way they are"
        " combined has not been reviewed by a cryptographer.")

    def do_seal(self, arg):
        r"""seal <mem [#s|@word] | #s | path> [to <file.dee|folder>] [remove]   lock files in one .dee with a passphrase
                 seal mem to D:\Out\trip     every file in the basket into D:\Out\trip.dee
                 seal 1-3 to D:\Out\trip     items (files or folders) from the last list
                 seal 4                      one item: <name>.dee next to it
                 ... remove                  after the .dee is checked, offer the normal delete for the originals
                 seal info <file.dee|#>      the unlocked header only (format, settings), no names
                 seal register | seal unregister   double-click opens .dee files in dsize (your account only)
                 The passphrase is typed twice at a hidden prompt (10+ characters; 4 or more random words are
                 best). It is never saved or logged. There is NO recovery: a forgotten passphrase means the files
                 are gone for good. Open with  unseal  in dsize on any computer (Windows, Mac or Linux).
                 After sealing, dsize reads the whole .dee back and checks every file before saying it is done."""
        words = arg.split()
        sub = words[0].lower() if words else ""
        if not sub:
            print(T.hint("seal <mem|#s|path> [to <file.dee>] [remove] | seal info <file> | seal register   (help seal)"))
            reg = dee_registered()
            if IS_WIN:
                print("Double-click on .dee files: %s" % ("opens dsize (seal unregister turns it off)" if reg else
                                                          "not set up (seal register)"))
            return
        if sub == "info":
            return self._seal_info(" ".join(words[1:]))
        if sub in ("register", "unregister"):
            if not IS_WIN:
                print("Double-click registration is for Windows.")
                return
            err = dee_register(sub == "register")
            if err:
                print("%s Could not change the registration: %s" % (T.mark("warn"), err))
            elif sub == "register":
                save_setting("dee_offer", None)
                print("%s .dee files now open in dsize with a double-click (for your Windows account only, no admin)."
                      % T.mark("done"))
                print(T.c("meta", "  Runs: %s" % dee_open_command()))
            else:
                print("%s .dee files no longer open in dsize with a double-click." % T.mark("done"))
            return
        text = " %s " % arg.strip()
        low = text.lower()
        dest = None
        opts = set()
        if " to " in low:
            i = low.index(" to ")
            src, rest = text[:i], text[i + 4:].strip()
            toks = re.findall(r'"[^"]*"|\S+', rest)
            while toks and toks[-1].lower() in ("remove",):
                opts.add(toks.pop().lower())
            dest = " ".join(t.strip('"') for t in toks).strip()
            if not dest:
                print(T.hint("Say where to:  seal mem to D:\\Out\\trip"))
                return
        else:
            src = text
        toks = re.findall(r'"[^"]*"|\S+', src)
        opts |= set(t.lower() for t in toks if t.lower() in ("remove",))
        src = " ".join(t for t in toks if t.lower() not in ("remove",)).strip()
        rows = self._seal_source(src)
        if not rows:
            return
        rows, bad = self._seal_ready(rows)
        out = self._seal_out(rows, dest)
        if out is None:
            return
        self._seal(rows, bad, out, "remove" in opts)

    def _seal_source(self, src):
        if not src:
            print(T.hint("Say what: seal mem (the basket), numbers from the last list (seal 1-3), or a path"))
            return None
        if self._mem_word(src) is not None or re.match(r"^(all|\d+(-\d+)?)([ ,]+(\d+(-\d+)?))*$", src.strip(), re.I):
            return self._pick(src, "seal")
        p = src.strip('"')
        p = norm_root(p if os.path.isabs(p) or p[1:2] == ":" else os.path.join(self.cur.path(), p))
        if not os.path.exists(lp(p)):
            print("%s is not there." % p)
            return None
        try:
            st = os.stat(lp(p))
        except OSError as ex:
            print("Can't read %s: %s" % (p, ex))
            return None
        if os.path.isdir(lp(p)):
            return [("folder", sum(s for _, s in tree_files(p)), st.st_mtime, p)]
        return [("file", st.st_size, st.st_mtime, p)]

    def _seal_ready(self, rows):
        ok, bad, seen = [], [], []
        for t, sz, mt, p in sorted(rows, key=lambda r: len(r[3])):
            np = os.path.normcase(p).rstrip("\\/")
            if not os.path.exists(lp(p)):
                bad.append((p, "no longer there"))
            elif any(np == s or np.startswith(s + os.sep) for s in seen):
                bad.append((p, "already included in a selected folder"))
            elif t == "folder" and is_link(p):
                bad.append((p, "a link - seal the folder it points to instead"))
            elif t == "file" and p.lower().endswith(".dee"):
                bad.append((p, "already sealed"))
            else:
                if t == "folder":
                    sz = sum(s for _, s in tree_files(p))
                ok.append((t, sz, mt, p))
                seen.append(np)
        return ok, bad

    def _seal_out(self, rows, dest):
        if not rows:
            print("Nothing to seal.")
            return None
        if dest:
            d = dest.strip('"')
            d = norm_root(d if os.path.isabs(d) or d[1:2] == ":" else os.path.join(self.cur.path(), d))
            out = os.path.join(d, os.path.basename(rows[0][3].rstrip("\\/")) + ".dee") if os.path.isdir(lp(d)) else \
                (d if d.lower().endswith(".dee") else d + ".dee")
        elif len(rows) == 1:
            out = rows[0][3].rstrip("\\/") + ".dee"
        else:
            out = os.path.join(os.path.dirname(rows[0][3].rstrip("\\/")), "sealed_%s.dee" % time.strftime("%Y%m%d_%H%M"))
        folder, name = os.path.dirname(out), os.path.basename(out)
        bad = name_problem(name)
        if bad:
            print("Refusing: %s - %s." % (name, bad))
            return None
        why = protected_reason(folder)
        if why and why != "drive root":
            print("Refusing: %s is protected (%s). Name another place with  to <folder>." % (folder, why))
            return None
        for t, sz, mt, p in rows:
            if t == "folder" and inside(out, p):
                print("Refusing: the .dee would land inside %s, which is being sealed. Add  to <another folder>." % p)
                return None
        if os.path.exists(lp(out)):
            out = unique_path(folder, name)
        return out

    def _seal(self, rows, bad, out, remove):
        entries, links, unread = seal_plan([(t, p) for t, sz, mt, p in rows])
        bad = bad + unread
        total = sum(e[3] for e in entries)
        nfiles = sum(1 for e in entries if not e[2])
        folder = os.path.dirname(out)
        free = free_space(folder)
        need = total * 1.01 + nfiles * 2048 + (1 << 20)
        if free is not None and need > free:
            print("%s Not enough free space at %s: the .dee needs up to %s, %s free. Nothing was sealed."
                  % (T.mark("warn"), folder, hs(need), hs(free)))
            return
        fs = (fs_name(folder) or "").upper()
        if fs.startswith("FAT") and total > FAT_MAX:
            print("%s %s is a %s drive, which can't hold a file over 4 GB, and this .dee would be about %s. Seal to"
                  " an NTFS or exFAT drive, or seal fewer items." % (T.mark("warn"), folder, fs, hs(total)))
            return
        packed = mostly_packed(entries)
        notes = ["Into: %s  (%s files%s%s)" % (out, "{:,}".format(nfiles), ", not compressed: mostly photos, video or"
                                                " archives already" if packed else ", compressed",
                                                ", %d link%s left out" % (links, "" if links == 1 else "s") if links else "")]
        if folder and not os.path.isdir(lp(folder)):
            notes[0] += "  - %s is a new folder" % folder        # 1.15.5: made just before writing
        if total > 4 * 1024 ** 3:
            notes.append("About %s to seal and check (around 80 MB/s on a fast drive)." % hms(total * 2 / 80e6))
        notes.append("After sealing, every byte is read back and each file checked (SHA-256) before it says done.")
        if remove:
            notes.append("Then the normal delete confirmation is offered for the originals (Recycle Bin).")
        for n in self.SEAL_NOTES:
            notes.append(T.c("warn", n) if n.startswith("There is NO") else n)
        q = "Seal %d item%s (%s) into %s?" % (len(rows), "" if len(rows) == 1 else "s", hs(total), os.path.basename(out))
        source = self.MEM_DESC if getattr(self, "pick_mem", False) else getattr(self, "pick_desc", None)
        if not self._confirm("Seal with a passphrase:", rows, bad, None, notes, source, question=q):
            return
        pw = self._new_passphrase()
        if pw is None:
            return
        job = Stamp("seal", total)
        job.start()
        try:
            shas = seal_write(out, entries, pw, compress=not packed, on_bytes=job.add,
                              on_file=lambda n: job.item(n.split("/")[-1]))
            size = os.path.getsize(lp(out))
            job.phase("check", size)
            job.item(os.path.basename(out))
            problem = seal_check(out, pw, shas, on_bytes=job.add)
        except KeyboardInterrupt:
            job.close()
            print("\n(cancelled - the half-written .dee was removed; the originals are untouched)")
            return
        except (OSError, DeeError) as ex:
            job.close()
            print("%s Sealing failed: %s. The half-written .dee was removed; the originals are untouched."
                  % (T.mark("error"), ex))
            log_action("seal", total, out, "FAILED: %s" % ex)
            return
        job.close()
        if problem:
            print("%s The new .dee did not check out (%s). It was removed; the originals are untouched. The disk"
                  " may be failing - try another place." % (T.mark("error"), problem))
            _drop_copy(out)
            log_action("seal", total, out, "check failed: %s" % problem)
            return
        for t, sz, mt, p in rows:
            log_action("seal", sz, p, "sealed into %s" % out)
        hist_add("make", "", out, "file", size, mt=hist_mtime(out), what="sealed file")
        print("%s sealed and checked %s %s (%s, %s file%s)" % (
            T.mark("done"), T.c("error", T.g("seal")), out, hs(size), "{:,}".format(nfiles), "" if nfiles == 1 else "s"))
        print(T.hint("Open it on any computer with dsize:  unseal \"%s\"   (unseal ... list shows what is inside)" % out))
        added = self._tree_add("file", out)
        if added and self.cache_file:
            save_cache(self.cache_file, self.top_node, self.sc, rotate=False)
        self._offer_dee_register()
        if remove:
            print("%sThe originals are still there.%s Deleted files can often be recovered (Recycle Bin, and on SSDs"
                  " even after a permanent delete); dsize does not claim a secure wipe." % (C["b"], C["x"]))
            self.last_rows = ("sealed into %s" % out, list(rows))
            self.pick_mem = False
            self.do_delete("all" if IS_WIN else "all --permanent")

    def _new_passphrase(self):
        print("Choose a passphrase: 10 or more characters; 4 or more random words are best. It is hidden while you"
              " type and never saved.")
        for _ in range(3):
            try:
                a = ask_secret("Passphrase: ")
                if not a:
                    print("Cancelled - nothing was sealed.")
                    return None
                why = pass_problem(a)
                if why:
                    print("  %s" % why)
                    continue
                b = ask_secret("Same again: ")
            except (EOFError, KeyboardInterrupt):
                print("\nCancelled - nothing was sealed.")
                return None
            if a != b and unicodedata.normalize("NFC", a) != unicodedata.normalize("NFC", b):
                print("  The two do not match. Try again.")
                continue
            return a
        print("Cancelled - nothing was sealed.")
        return None

    def _offer_dee_register(self):
        if not IS_WIN or dee_registered() or load_settings().get("dee_offer") == "no":
            return
        try:
            ans = input("Open .dee files in dsize with a double-click? (your Windows account only, no admin) [y/N] ")
        except (EOFError, KeyboardInterrupt):
            ans = ""
        if ans.strip().lower() in ("y", "yes"):
            err = dee_register(True)
            print("  %s" % ("Done: a double-click on a .dee now opens dsize at unseal." if not err else
                            "Could not register: %s" % err))
        else:
            save_setting("dee_offer", "no")
            print("  " + T.hint("Not asked again. Later:  seal register"))

    def _dee_arg(self, text):
        text = text.strip().strip('"')
        if not text:
            return None
        got = self._file_arg(text)
        if not got:
            return None
        p = got[0]
        if not os.path.isfile(lp(p)) and os.path.isfile(lp(p + ".dee")):
            p += ".dee"
        if not os.path.isfile(lp(p)):
            print("%s is not there." % p)
            return None
        return p

    def _seal_info(self, text):
        p = self._dee_arg(text)
        if p is None:
            print(T.hint("seal info <file.dee|#>"))
            return
        try:
            with open(lp(p), "rb") as f:
                info, _ = read_dee_header(f)
        except (OSError, DeeError) as ex:
            print("%s %s: %s" % (T.mark("warn"), p, ex))
            return
        mem = 128 * info["r"] * (1 << info["logn"])
        print("%s %s  %s" % (T.c("error", T.g("seal")), p, T.size(hs(os.path.getsize(lp(p))), 0)))
        for k, v in (("format", "dsize .dee version %d" % info["version"]),
                     ("passphrase key", "scrypt N=2^%d r=%d p=%d (%s of memory per try)" % (info["logn"], info["r"],
                                                                                          info["p"], hs(mem))),
                     ("lock", "SHAKE-256 keystream + keyed BLAKE2b check per %s piece" % hs(info["chunk"])),
                     ("compressed", "yes" if info["flags"] & DEE_FLAG_DEFLATE else "no")):
            print("  %s %s" % (T.c("meta", "%-15s" % k), v))
        print(T.c("meta", "  Names, sizes and dates are inside the sealed part:  unseal %s list" % os.path.basename(p)))

    def do_unseal(self, arg):
        r"""unseal <file.dee|#> [to <folder>] [list]   open a .dee made with seal (asks the passphrase)
                 unseal trip.dee            unpack into trip_unsealed next to the file
                 unseal trip.dee to D:\Work unpack into D:\Work\trip_unsealed
                 unseal trip.dee list       names and sizes inside, nothing written
                 Every piece is checked as it is read. A wrong passphrase, a changed or damaged file stops it, and
                 nothing is written: dsize unpacks into a hidden folder and moves it into place only when every
                 file matches its fingerprint. Names that would point outside the folder, links and devices are
                 refused; nothing is ever overwritten (a second copy arrives as  name (2))."""
        text = " %s " % arg.strip()
        low = text.lower()
        dest = None
        if " to " in low:
            i = low.index(" to ")
            text, d = text[:i], text[i + 4:].strip().strip('"')
            dest = norm_root(d if os.path.isabs(d) or d[1:2] == ":" else os.path.join(self.cur.path(), d))
        toks = re.findall(r'"[^"]*"|\S+', text)
        list_only = any(t.lower() in ("list", "ls") for t in toks)
        toks = [t for t in toks if t.lower() not in ("list", "ls")]
        p = self._dee_arg(" ".join(toks))
        if p is None:
            if not toks:
                print(T.hint("unseal <file.dee|#> [to <folder>] [list]"))
            return
        res = unseal_flow(p, dest, list_only=list_only)
        if not res:
            return
        if list_only:
            rows = sorted(res["files"], key=lambda r: r[0].lower())
            for i, (name, sz, mt) in enumerate(rows[:self._cap(200)], 1):
                print("  %s  %s %s  %s" % (T.num(i), T.size(hs(sz)), T.date(fd(mt)), name))
            if len(rows) > 200:
                print("  " + T.c("meta", "... and %d more" % (len(rows) - 200)))
            print(T.hint("Unpack:  unseal %s   or  unseal %s to <folder>" % (os.path.basename(p), os.path.basename(p))))
            return
        dest_dir = res["dest"]
        got = []
        for name, sz, mt in res["files"]:
            parts = dee_safe_name(name)
            if parts:
                got.append(("file", sz, mt, os.path.join(dest_dir, *parts)))
        if self._tree_add("folder", dest_dir) and self.cache_file:
            save_cache(self.cache_file, self.top_node, self.sc, rotate=False)
        if got:
            self.remember("unsealed into %s" % dest_dir, sorted(got, key=lambda r: r[3].lower()))
            print(T.hint("show 1 opens Explorer there | open 1 | the files are the numbered list now", "meta"))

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
            print("%s  %s %-6s %s" % (self._rn(i, p), T.size(hs(sz)), t, p))
        self.remember("ticked %s" % os.path.basename(fn), rows)
        print(T.hint("Now: delete all  (Recycle Bin)   or   move all  (holding folder)"))

    # --- changes (the only commands that touch files) ---
    def _pick(self, arg, verb):
        self.pick_mem = False
        if arg.strip().lower() == "last":    # 1.15.2: what the last copy / move / paste / keep left where it went
            rows = self._last_rows(quiet=False)
            if not rows:
                return None
            self.pick_desc = "last: %s" % self.last_desc
            return rows
        m = self._mem_word(arg)
        if m is not None:            # 1.13: "delete mem 2", "move mem", "collect mem 1-3" act on remembered files
            rows = self._mem_rows(m)
            if rows is None:
                return None
            self.pick_desc, self.pick_mem = self.MEM_DESC, True
            return rows
        rv = self._rv_word(arg)
        if rv is not None:           # 1.16.2: "delete review *D here", "move review *0 to D:\Old"
            got = self._rv_rows(rv)
            if got is None:
                return None
            rows, missing = got
            if missing:
                print(T.hint("  %s %d rated item%s left out: not where %s (review missing)" % (
                    T.mark("warn"), len(missing), "" if len(missing) == 1 else "s", "it was" if len(missing) == 1 else "they were")))
            if not rows:
                print("No rated items match  review %s." % rv.strip())
                return None
            self.pick_desc = "review %s" % rv.strip()
            return rows
        desc, rows = self.last_rows
        if (desc or "").startswith(self.BIN_DESC):
            print(T.hint("That list is the Recycle Bin: use  bin restore <#s>  or  bin delete <#s>  for its items."))
            return None
        if not rows:
            print("Nothing selected. List items first with ls, top, old, find, diff or ticked,"
                  " then e.g.  %s 1 3 5-7  or  %s all" % (verb, verb))
            return None
        if not arg.strip():
            print(T.hint("Say which items from the last list (%s): e.g.  %s 1 3 5-7  or  %s all" % (desc, verb, verb)))
            return None
        self.pick_desc = desc
        return [rows[i] for i in parse_sel(arg, len(rows))]

    def _check(self, items):
        """Safety + freshness checks. Returns (ok_items, problems). Also fills self.cloud ([(path, service)])
        and self.check_notes (extra lines for the confirmation)."""
        ok, bad, seen = [], [], []
        self.cloud, self.check_notes, self.readonly = [], [], []    # readonly: [(path, read-only files)]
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
                        elif is_read_only(st):
                            self.readonly.append((p, 1))
                    elif t == "folder" and is_link(p):
                        sz = 0                   # 1.13: a folder link: only the link goes, its target stays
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
        kept = set(r[3] for r in ok)
        self.readonly = [(p, n) for p, n in self.readonly if p in kept]
        if getattr(self, "pick_mem", False):     # 1.13: mem dates are from when the file was added, not a scan
            bad = [(p, why.replace("changed since the scan", "changed since it was added to mem")
                    .replace("- rescan first", "- mem remove it and mem add it again")
                    .replace("no longer exists", "no longer there - mem trace looks for it")) for p, why in bad]
        return ok, bad

    def _system_warning(self, items, verb):
        """1.12.6: a red line when any selected item is a system/app file (shown only when  system  let one in,
        or the item came from a list that doesn't filter, like top or find)."""
        hits = [(p, system_reason(p, is_file=(t == "file"))) for t, sz, mt, p in items]
        hits = [(p, why) for p, why in hits if why]
        if not hits:
            return None
        first = "%s: %s" % (hits[0][0], hits[0][1])
        more = "" if len(hits) == 1 else " (and %d more)" % (len(hits) - 1)
        return ("SYSTEM/APP FILE%s: %s%s. %s %s can break Windows or a program; only go ahead if you know it is"
                " not needed." % ("" if len(hits) == 1 else "S", first, more, verb, "it" if len(hits) == 1 else "them"))

    def _readonly_warning(self, total, verb):
        """Red warning for read-only files among the selected items (from _check), or None."""
        if not self.readonly:
            return None
        files = sum(n for _, n in self.readonly)
        nfiles = "%s read-only file%s" % ("{:,}".format(files), "" if files == 1 else "s")
        if len(self.readonly) == 1 and total == 1:
            p, n = self.readonly[0]
            what = ("This file is marked read-only" if os.path.isfile(lp(p))
                    else "This folder contains %s" % nfiles)
            them = "it"
        else:
            what = "%d of the %d items are read-only or contain read-only files (%s in total)" % (
                len(self.readonly), total, nfiles)
            them = "they"
        return ("READ-ONLY: %s. Read-only usually means someone protected %s on purpose. %s will be %s anyway."
                % (what, "it" if them == "it" else "them", them.capitalize(), verb))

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
        if getattr(fsc, "readonly_files", 0):
            self.readonly.append((p, fsc.readonly_files))
        if fsc.errors:
            self.check_notes.append("%s: %d items inside could not be read, so the size may be higher." % (p, fsc.errors))
        return None, now.size, ((fsc.cloud_files, fsc.cloud_bytes) if fsc.cloud_files else 0)

    def _confirm(self, title, items, bad, phrase, notes=(), source=None, warnings=(), question=None, tags=None):
        if source:
            print("%sFrom the list: %s%s" % (C["d"], source, C["x"]))
        print("%s%s%s" % (C["danger"] if title.startswith("PERMANENTLY") else C["b"], title, C["x"]))
        ro = dict(getattr(self, "readonly", None) or [])
        for i, (t, sz, mt, p) in enumerate(items, 1):
            tag = ""
            if p in ro:
                tag = "  %s[READ-ONLY%s]%s" % (C["danger"], "" if t == "file" else ": %s file%s" % (
                    "{:,}".format(ro[p]), "" if ro[p] == 1 else "s"), C["x"])
            if is_link(p):                  # 1.13: a link (e.g. made by bridge) - only the link is affected
                tag += "  %s[LINK %s %s]%s" % (C["y"], T.g("arrow"), link_target(p) or "?", C["x"])
            if tags and tags.get(p):
                tag += "  " + tags[p]
            size = hs(sz)
            if t == "folder" and sz == 0:
                size = "empty"            # 1.12.1: an empty folder says so (it was "0 B")
            print("  %s  %s %-6s %s%s" % (self._rn(i, p), T.size(size), t, p, tag))
        if bad:
            print("%sLeft out for safety (%d):%s" % (C["y"], len(bad), C["x"]))
            for p, why in bad:
                print("       %s  %s- %s%s" % (p, C["d"], why, C["x"]))
        if not items:
            print("Nothing left to do.")
            return False
        print("%sTotal: %d item%s, %s%s" % (C["b"], len(items), "" if len(items) == 1 else "s",
                                           hs(sum(r[1] for r in items)), C["x"]))
        for n in notes:
            print("  %s" % n)
        for w in warnings:
            print("%s  ! %s%s" % (C["danger"], w, C["x"]))
        if question:                     # 1.13: nothing is destroyed (copy, link, rename): a plain y/N question
            try:
                ans = input("%s [y/N] " % question)
            except (EOFError, KeyboardInterrupt):
                ans = ""
            if ans.strip().lower() not in ("y", "yes"):
                print("Cancelled - nothing was changed.")
                return False
            return True
        try:
            ans = input("%sType  %s  to go ahead (anything else cancels): %s" % (C["danger"], phrase, C["x"]))
        except (EOFError, KeyboardInterrupt):
            ans = ""
        if ans.strip() != phrase:
            print("Cancelled - nothing was changed.")
            return False
        return self._safepoint_before(items)      # 1.17: safepoint auto (off unless you turned it on)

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
        self.gen += 1
        self.dupes = None
        self.last_rows = (None, [])
        self.last_list = []
        if self.cache_file:
            save_cache(self.cache_file, self.top_node, self.sc, rotate=False)
        self.set_prompt()
        print("%sList cleared so numbers can't point at the wrong items - run ls/top/find again.%s" % (C["d"], C["x"]))

    def do_perma(self, arg):
        """perma <#s|all|mem>   delete PERMANENTLY, skipping the Recycle Bin (cannot be undone), e.g.  perma 1-3
                 The same list, checks and red  PERMANENTLY DELETE n  phrase (plus READ-ONLY / EVERYWHERE
                 where needed) as before. Same as  delete <#s> perma  (or the old  delete <#s> --permanent)."""
        if not arg.strip():
            print(T.hint("Say which items:  perma 1-3   (numbers from the last list; skips the Recycle Bin)"))
            return
        return self.do_delete(arg + " perma")

    def do_delete(self, arg):
        """delete <#s|all> [perma]   delete items from the last list (e.g. delete 1 3 5-7)
                 Default: to the Recycle Bin (restore from there).  perma <#s>  (or  delete <#s> perma)
                 skips the Bin; the old  --permanent  still works.
                 You see the full list and must type the confirmation shown. System
                 folders, Program Files, user profile folders etc. are always refused.
                 Files and folders that changed since the scan are left out (rescan first).
                 USB sticks and network drives have no Recycle Bin: you must type the
                 PERMANENTLY DELETE phrase. In OneDrive/Dropbox/Google Drive folders the
                 phrase ends in EVERYWHERE, because the cloud copy is deleted too.
                 Read-only files (or folders holding them) get a red warning and the
                 phrase includes READ-ONLY, e.g.  DELETE 1 READ-ONLY."""
        permanent, arg = perma_switch(arg)
        if not permanent and not IS_WIN:
            print(T.hint("The Recycle Bin is only available on Windows. Use  perma <#s>  here."))
            return
        items = self._pick(arg, "delete")
        if items is None:
            return
        items = self._dupes_guard(items)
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
        ro = self._readonly_warning(len(items), "deleted")
        if ro:
            warnings.append(ro)
            phrase += " READ-ONLY"
        sw = self._system_warning(items, "Deleting")
        if sw:
            warnings.append(sw)
        if self.cloud:
            svcs = sorted(set(svc for _, svc in self.cloud))
            warnings.append("%s in a cloud-synced folder (%s). Deleting here also deletes it in the cloud and on every"
                            " device that syncs it." % (_n_items(len(self.cloud), len(items)), ", ".join(svcs)))
            phrase += " EVERYWHERE"
        if not self._confirm(title, items, bad, phrase, self.check_notes, getattr(self, "pick_desc", None), warnings):
            return
        done, gone = 0, []
        for t, sz, mt, p in items:
            perm = permanent or p in no_bin
            err = remove_path(p) if perm else recycle(p)
            action = "delete-permanent" if perm else "recycle"
            log_action(action, sz, p, err or "ok")
            if not err:
                hist_add("perma" if perm else "recycle", p, "", t, sz)
            if err:
                print("  %sFAILED%s %s - %s" % (C["r"], C["x"], p, str(err) + busy_note(err, p)))
            else:
                done += 1
                gone.append(p)
                print("  %sdone%s   %s" % (C["g"], C["x"], p))
                self._forget(p, action, sz)
        rv = self._rv_drop(gone)
        if rv:
            print("  %d review rating%s removed with %s." % (rv, "" if rv == 1 else "s", "it" if len(gone) == 1 else "them"))
        if gone and getattr(self, "pick_mem", False):
            n = self._mem_drop(gone)
            if n:
                print("  %d deleted file%s taken out of mem too." % (n, "" if n == 1 else "s"))
        print("%d of %d done. Log: %s" % (done, len(items), os.path.join(data_dir(), "actions.log")))
        self._after()

    def do_move(self, arg):
        """move <#s|all|mem> [to] <folder>   move items from the last list into that folder (one line)
                 move 1-3 D:\\New folder        the folder may have spaces, quotes are optional, made if missing
                 move 1-3 to "D:\\New folder\\"  the same with  to  and quotes
                 move 2 here | move mem D:\\Sorted   here = the folder you are looking at; mem = the basket
                 ... tree     keep each item's original folder path under it (default: side by side)
                 Nothing there is ever overwritten (a different file with the same name arrives as 'name (2)').
                 Typed MOVE phrase first; 'restore' undoes it (help space: what it costs). Moving out of a cloud-synced folder removes the
                 items from the cloud too: the phrase then ends in OUT OF THE CLOUD.
move <#s|all>    no folder: to a holding folder <drive>\\_dsize_moved\\<date_time>\\ (original paths kept)
                 Finish it later in one line:  move last D:\\Final folder   (last  lists them first)
                 Same confirmation and safety rules as delete. Also: cut <#s>, then  paste  in another folder."""
        sel, dest = self._split_dest(arg)
        if dest:
            return self._one_line("move", sel, dest)
        dest = None
        items = self._pick(arg, "move")
        if items is None:
            return
        items = self._dupes_guard(items)
        items, bad = self._check(items)
        stamp = new_stamp("moves", "collect")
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
        drives = set(os.path.splitdrive(os.path.normcase(x[3]))[0] for x in items)
        if IS_WIN and drives and drives != {os.path.splitdrive(os.path.normcase(dest))[0]}:
            notes.append("%sOther drive: files are copied then removed - slower, and needs free space there.%s" % (C["y"], C["x"]))
        notes.append("Undo later with:  restore %s" % stamp)
        notes += self.check_notes
        phrase, warnings = "MOVE %d" % len(items), []
        ro = self._readonly_warning(len(items), "moved")
        if ro:
            warnings.append(ro)
            phrase += " READ-ONLY"
        sw = self._system_warning(items, "Moving")
        if sw:
            warnings.append(sw)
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
                    try:
                        shutil.move(lp(p), lp(target))
                    except PermissionError:
                        # other drive: copied, but a read-only original can't be removed - finish the move
                        if not (os.path.exists(lp(target)) and os.path.exists(lp(p))):
                            raise
                        copied = (os.path.getsize(lp(target)) if t == "file" else folder_now(target)[1].size)
                        if copied != sz:
                            raise OSError("the copy at %s looks incomplete (%s of %s) - check both places before deleting anything"
                                          % (target, hs(copied), hs(sz)))
                        left = remove_path(p)
                        if left:
                            raise OSError("copied to %s, but the original could not be removed: %s" % (target, left))
                    err = None
                except (OSError, shutil.Error) as ex:
                    err = str(ex)
                log_action("move", sz, p, err or "-> %s" % target)
                if not err:
                    hist_add("move", p, target, t, sz)
                if err:
                    print("  %sFAILED%s %s - %s" % (C["r"], C["x"], p, str(err) + busy_note(err, p)))
                else:
                    done += 1
                    w.writerow([p, target, sz, t])
                    mf.flush()
                    print("  %sdone%s   %s" % (C["g"], C["x"], p))
                    self._forget(p, "move", sz)
                    self._mem_follow(p, target, quiet=False)
        print("%d of %d moved to %s\n" % (done, len(items), dest) + T.hint(
            "Finish the move later:  move last D:\\Final folder   (last  lists them first) | undo:  restore %s" % stamp))
        self._after()

    # --- 1.15.1: one-line copy / move / cut + paste (Chokepoint Labs) ---
    SEL_TOKEN = re.compile(r"^(all|mem|last|@[\w\-]+|\d+(-\d+)?(,(\d+(-\d+)?)?)*)$", re.I)

    def _split_dest(self, arg):
        """'1-3 D:\\New folder\\' / '1-3 to "D:\\New folder"' / 'mem 2 here' -> (selection, destination or None).
        The selection is the leading numbers, ranges, all, mem, @labels; everything after it (or after 'to') is
        the destination, spaces included."""
        text = arg.strip()
        if not text:
            return "", None
        if self._rv_word(text) is not None:      # 1.16.2: review [*D ...] [here] [files|folders] [to] <folder>
            toks = re.findall(r'"[^"]*"|\S+', text)
            n = 1
            while n < len(toks) and (norm_rating(toks[n]) and (toks[n].startswith("*") or len(toks[n]) == 1)
                                     or toks[n].lower() in ("all", "everywhere", "files", "folders", "file", "folder",
                                                            "here")):
                n += 1
            rest = text
            for t in toks[:n]:
                rest = rest[rest.index(t) + len(t):]
            rest = rest.strip()
            if rest.lower().startswith("to "):
                rest = rest[3:].strip()
            return " ".join(toks[:n]), rest or None
        low = " %s " % text.lower()
        i = low.find(" to ")
        while i >= 0:                            # 'to' counts only right after the selection (not "D:\\Back to school")
            if all(self.SEL_TOKEN.match(t) for t in text[:max(i - 1, 0)].split()):
                return text[:max(i - 1, 0)].strip(), text[i + 3:].strip() or None
            i = low.find(" to ", i + 1)
        toks = re.findall(r'"[^"]*"|\S+', text)
        n = 0
        while n < len(toks) and (self.SEL_TOKEN.match(toks[n]) or (n and toks[n - 1].endswith(",")
                                                                   and re.match(r"^\d", toks[n]))):
            n += 1
        if n == 0 or n == len(toks):
            return text, None
        rest = text
        for t in toks[:n]:                       # cut the selection off the original text (keeps spaces in the path)
            rest = rest[rest.index(t) + len(t):]
        return " ".join(toks[:n]), rest.strip() or None

    def _dest_path(self, dest):
        d = dest.strip().strip('"').strip()
        if d.lower() in ("here", "."):
            return self.cur.path()
        if d.lower() == "..":
            return (self.cur.parent or self.cur).path()
        if IS_WIN and re.match(r"^[\\/][^\\/]", d):        # \folder = on the drive you are looking at
            d = os.path.splitdrive(self.top_node.path())[0] + d
        return norm_root(d if os.path.isabs(d) or d[1:2] == ":" else os.path.join(self.cur.path(), d))

    def _one_line(self, verb, sel, dest):
        """copy/move <sel> [to] <dest>: through collect's checked copy / move (flat unless 'tree' or 'by ...')."""
        got = self._layout_opt(dest)
        if got is None:
            return
        dest, tpl = got
        words = re.findall(r'"[^"]*"|\S+', dest)
        opts = set()
        while len(words) > 1 and words[-1].lower() in ("tree", "flat", "fast"):
            opts.add(words.pop().lower())
        dest = self._dest_path(" ".join(words))
        if not sel.strip():
            print(T.hint("Say which items:  %s 1-3 D:\\New folder   (numbers from the last list, or mem)" % verb))
            return
        self.mem_sha = {}
        rows = self._pick(sel, verb)
        if rows is None:
            return
        shas = dict(self.mem_sha) if self.pick_mem else {}
        why = self._dest_problem(dest)
        if why:
            print("Refusing: %s." % why)
            return
        self.gather_layout = tpl
        if tpl is None and not opts & {"tree", "flat"}:
            tpl = ""                                # one-line copy/move: side by side unless asked
        else:
            tpl = self._layout_pick(opts)
        self._collect(rows, shas, dest, verb, "fast" in opts, tpl, new_stamp("collect", "moves"), self.pick_mem)

    def do_copy(self, arg):
        """copy <#s|all|mem> [to] <folder>   copy items from the last list into that folder (one line)
                 copy 1-3 D:\\New folder   copy 4 here   copy mem to "E:\\Backup 2026"
                 Every copy is read back and checked (SHA-256); nothing there is ever overwritten. Asks y/N.
                 ... tree | fast   keep original paths | check sizes only
copy <#s>        no folder: remember them for  paste  (go to another folder, type  paste)"""
        sel, dest = self._split_dest(arg)
        if dest:
            return self._one_line("copy", sel, dest)
        return self._clip("copy", arg)

    def do_cut(self, arg):
        """cut <#s|all|mem>   mark items to move; go to another folder and type  paste  (typed MOVE phrase there)
                 Nothing moves until you paste. cut on its own shows what is marked."""
        sel, dest = self._split_dest(arg)
        if dest:
            print(T.hint("cut takes no folder: cut %s, then go there and type  paste   (or in one go:  move %s %s)"
                         % (sel, sel, dest)))
            return
        return self._clip("cut", arg)

    def _clip(self, mode, arg):
        if not arg.strip():
            clip = getattr(self, "clip", None)
            if not clip:
                print(T.hint("Nothing marked. %s <#s> marks items from the last list, then  paste  in another folder."
                             % mode))
                return
            m, rows = clip
            print("%d item%s marked to %s (%s):" % (len(rows), "" if len(rows) == 1 else "s",
                                                   "move" if m == "cut" else "copy", hs(sum(r[1] for r in rows))))
            for i, r in enumerate(rows, 1):
                print("  %s  %s %s" % (self._rn(i, r[3]), T.size(hs(r[1])), r[3]))
            print(T.hint("paste  puts them in the folder you are in | paste <folder> | %s clear" % mode))
            return
        if arg.strip().lower() == "clear":
            self.clip = None
            print("Nothing is marked now.")
            return
        rows = self._pick(arg, mode)
        if rows is None:
            return
        self.clip = (mode, list(rows))
        self.clip_mem = self.pick_mem
        print("%s %d item%s (%s) marked to %s:" % (T.mark("done"), len(rows), "" if len(rows) == 1 else "s",
                                                   hs(sum(r[1] for r in rows)), "move" if mode == "cut" else "copy"))
        for r in rows[:10]:
            print("  %s" % r[3])
        if len(rows) > 10:
            print("  ... and %d more" % (len(rows) - 10))
        print(T.hint("Now go to the folder (cd ...) and type  paste   (or  paste D:\\Other folder)"))

    def do_paste(self, arg):
        """paste [<folder>]   put the items marked with cut or copy into the folder you are in (or that folder)
                 After cut: a move (typed MOVE phrase, restore undoes it). After copy: a checked copy (y/N).
                 Nothing marked: copies the mem basket here, as  mem paste  does.
                 Nothing there is ever overwritten (a different file with the same name arrives as 'name (2)')."""
        clip = getattr(self, "clip", None)
        dest = self._dest_path(arg) if arg.strip() else self.cur.path()
        if not clip:
            if not arg.strip():
                return self.do_mem("paste")          # nothing marked: the basket, as before (mem paste)
            print(T.hint("Nothing marked to paste. cut <#s> or copy <#s> first, or in one go:  copy 1-3 %s" % arg.strip()))
            return
        mode, rows = clip
        why = self._dest_problem(dest)
        if why:
            print("Refusing: %s." % why)
            return
        from_mem = getattr(self, "clip_mem", False)
        self.pick_mem = from_mem
        self.pick_desc = "marked with %s" % mode
        verb = "move" if mode == "cut" else "copy"
        before = self.gen
        self._collect(list(rows), {}, dest, verb, False, "", new_stamp("collect", "moves"), from_mem)
        if mode == "cut" and self.gen != before:
            self.clip = None                     # moved: the marks are used up (copy marks can be pasted again)

    def _complete_onel(self, text, line, begidx, endidx):
        """Tab for copy / move / cut / paste: numbers of the list on screen, mem, all, to; then folders (names with
        spaces too; a drive letter or \\ starts a path, otherwise folders in the one you are in)."""
        try:
            words = line[:endidx].split(" ", 1)
            verb, arg = words[0].lower(), (words[1].lstrip() if len(words) > 1 else "")
            prev = arg[:len(arg) - len(text)]
            ptoks = prev.split()
            in_sel = verb != "paste" and "to" not in [t.lower() for t in ptoks] and \
                all(self.SEL_TOKEN.match(t) for t in ptoks)
            sel_like = not text or re.match(r"^[\d,\-]+$", text) or text.startswith("@") or \
                "mem".startswith(text.lower()) or "all".startswith(text.lower())
            if in_sel and (not ptoks or (text and sel_like)):
                n = len(self.last_rows[1] or [])
                cands = ["mem", "all", "last"] + [str(i) for i in range(1, min(n, 99) + 1)]
                return [c + " " for c in cands if c.startswith(text.lower())]
            if verb == "cut":
                return []
            if verb == "paste":
                dest = arg
            else:
                sel, dest = self._split_dest(arg)
                if dest is None or (in_sel and not text):
                    dest = text
            d = dest.lstrip('"')
            if in_sel and not text:
                extra = ["to "]
            else:
                extra = []
            if any(ch in d for ch in ("\\", "/", ":")):
                cands = self._path_cands(d)
            else:
                cands = [k + os.sep for k in self.cur.children] + ["here"]
            off = len(d) - len(text)
            if off < 0:
                return []
            return extra + sorted(set(c[off:] for c in cands if c.lower().startswith(d.lower())), key=str.lower)[:200]
        except Exception:
            return []

    complete_copy = complete_move = complete_cut = complete_paste = _complete_onel

    # --- 1.15.2: last = where the last copy / move / paste / keep put things (Chokepoint Labs: finish a staged move) ---
    def _last_rows(self, batch=None, quiet=True):
        """Rows (type, size, mtime, path) for the items of a batch that are still where it put them.
        Sets self.last_desc / self.last_gone. None (with a message unless quiet) when there is nothing."""
        b = last_batches()
        if batch:
            b = [x for x in b if x[0] == batch]
        if not b:
            if batch:
                print("No batch '%s'.  last list  shows the batches." % batch)
            elif not quiet:
                print("Nothing copied or moved yet. After  copy / move / paste / keep,  last  lists where it all went.")
            return None
        stamp, kind, places = b[-1]
        rows, gone = [], 0
        for p, t in places:
            try:
                st = os.lstat(lp(p))
            except OSError:
                gone += 1
                continue
            if stat.S_ISDIR(st.st_mode):
                now = folder_now(p)[1]
                rows.append(("folder", now.size, now.newest, p))
            else:
                rows.append(("file", st.st_size, st.st_mtime, p))
        self.last_desc = "%s %s" % (kind, stamp)
        self.last_gone = gone
        if not rows and not quiet:
            print("None of the %d items of the last %s (%s) is where it was put any more." % (len(places), kind, stamp))
            return None
        return rows

    def do_last(self, arg):
        """last          list what the last copy / move / paste / keep put where (numbered: act on it right away)
                 move last D:\\Final folder   finish a move: everything from the last batch goes there
                 move 1-3 D:\\Final            after  last : only those
last list        the recent batches  |  last <batch>  one of them (e.g. last 20261208_010500)
                 Items moved on or deleted since are left out. A move from the holding folder
                 (move <#s> with no folder) tidies the emptied holding folders away."""
        a = arg.strip()
        if a.lower() == "list":
            b = last_batches()
            if not b:
                print("Nothing copied or moved yet.")
                return
            for stamp, kind, places in b[-15:]:
                here = sum(1 for p, t in places if os.path.lexists(lp(p)))
                print("  %s  %-6s %s of %s items still there" % (T.c("meta", stamp), kind, T.count(here),
                                                                 T.count(len(places))))
            print(T.hint("Use:  last <batch>   e.g.  last %s" % b[-1][0]))
            return
        rows = self._last_rows(a or None, quiet=False)
        if not rows:
            return
        rows.sort(key=lambda r: r[3].lower())
        self.remember("last: %s" % self.last_desc, rows)
        print("%s%s from the last %s:%s" % (C["b"], T.count(len(rows)), self.last_desc, C["x"]))
        for i, (t, sz, mt, p) in enumerate(rows[:self._cap(200)], 1):
            print("  %s  %s %s  %s%s" % (self._rn(i, p), T.size(hs(sz)), T.date(fd(mt)), p, os.sep if t == "folder" else ""))
        if len(rows) > 200:
            print("  " + T.c("meta", "... and %d more" % (len(rows) - 200)))
        if self.last_gone:
            print("  " + T.c("meta", "%d more moved on or deleted since - left out." % self.last_gone))
        print(T.hint("Next: move all D:\\Final folder | move 1-3 <folder> | copy all <folder> | show 1 | restore"))

    def _restore_list(self, batches):
        """1.16.3 (Chokepoint Labs): each move batch numbered, with when, what (the first names), from where and to where,
        so batches can be told apart without reading time stamps."""
        if not batches:
            print("No moves recorded.")
            self.restore_list = None
            return
        shown = batches[-15:]
        self.restore_list = [os.path.basename(b)[6:-4] for b in shown]
        print("%sMoves that restore can undo (newest last)%s" % (C["b"], C["x"]))
        for i, b in enumerate(shown, 1):
            stamp = os.path.basename(b)[6:-4]
            try:
                with open(b, newline="", encoding="utf-8-sig") as f:
                    rows = list(csv.DictReader(f))
            except (OSError, csv.Error):
                rows = []
            left = [r for r in rows if r.get("moved_to") and os.path.exists(lp(r["moved_to"]))]
            m = re.match(r"^(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})", stamp)
            when = "%s-%s-%s %s:%s" % m.groups() if m else stamp
            names = [os.path.basename((r.get("original") or "").rstrip("\\/")) + (os.sep if r.get("type") == "folder" else "")
                     for r in rows]
            sample = ", ".join(names[:3]) + (" (+%d more)" % (len(names) - 3) if len(names) > 3 else "")

            def folder(key):
                ps = [os.path.dirname((r.get(key) or "").rstrip("\\/")) for r in rows if r.get(key)]
                try:
                    return os.path.commonpath(ps) if ps else "?"
                except ValueError:
                    return "several drives"
            print("%s  %s  %s item%s, %s%s" % (
                T.num(i), T.date(when), T.count(len(rows)), "" if len(rows) == 1 else "s",
                T.size(hs(sum(int(r.get("size_bytes") or 0) for r in rows)), 0),
                "" if len(left) == len(rows) else T.c("meta", "  (%d still in the holding folder)" % len(left))))
            print("       %s" % (sample or T.c("meta", "(empty)")))
            print("       %s" % T.c("meta", "from %s %s %s   batch %s" % (folder("original"), T.g("arrow"),
                                                                         folder("moved_to"), stamp)))
        print(T.hint("Use: restore 2   (number from this list) | restore last | restore <batch>"))

    def do_restore(self, arg):
        """restore [#|batch|last]   put back items from a 'move' (no argument lists the batches, numbered, with
                 the first names of what moved and from where to where; then  restore 2).
                 Deleted to the Recycle Bin?  bin  lists it and  bin restore <#s>  puts items back."""
        if (self.last_rows[0] or "").startswith(self.BIN_DESC) and self.SEL_RE.match(
                re.split(r"\s+to\s+", " %s " % arg, flags=re.I)[0].strip() or "x"):
            return self._bin_restore(arg)          # 1.14: restore 2 right after the bin list means bin restore 2
        batches = sorted(glob.glob(os.path.join(data_dir(), "moves_*.csv")))
        if not arg.strip():
            return self._restore_list(batches)
        name = arg.strip()
        shown = getattr(self, "restore_list", None)
        if name.isdigit() and shown and 1 <= int(name) <= len(shown):     # 1.16.3: restore 2 = batch 2 of the list
            name = shown[int(name) - 1]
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
                self._rv_follow(src, p)
                log_action("restore", sz, p, "ok")
                hist_add("move", src, p, t, sz)
                print("  %sdone%s   %s" % (C["g"], C["x"], p))
            except (OSError, shutil.Error) as ex:
                log_action("restore", sz, p, str(ex))
                print("  %sFAILED%s %s - %s" % (C["r"], C["x"], p, str(ex) + busy_note(ex, p)))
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
            print(T.hint("This scan was made by an older dsize. Type  rescan  to build the media list."))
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
        shown = rows[:self._cap(n)]
        for i, (sz, mt, p) in enumerate(shown, 1):
            k = media_kind(p)
            col = C["c"] if k == "video" else C["g"] if k == "audio" else C["y"]
            print("%s  %s%-5s%s %s %s  %s" % (self._rn(i, p, 4), col, k, C["x"], T.size(hs(sz)), T.date(fd(mt)), p))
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
            print(T.hint("Next: play 1  |  play 1-5  |  open 3  |  show 3 (in Explorer)  |  print  |  move/delete"))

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
        m = self._mem_word(text)
        if m is not None:                # 1.13: hash mem, hash mem 2, match mem 1
            rows = self._mem_rows(m)
            if rows is None:
                return None
            if any(r[0] != "file" for r in rows):
                print("Left out %d remembered folder(s) - this works on files." % sum(1 for r in rows if r[0] != "file"))
            return [r[3] for r in rows if r[0] == "file"]
        desc, rows = self.last_rows
        if text and all(re.match(r"^(\d+(-\d+)?|all)$", t, re.I) for t in text.replace(",", " ").split()) \
                and not os.path.exists(text) and (desc or "").startswith(self.BIN_DESC):
            print(T.hint("Items in the Recycle Bin can't be used from there - put them back first:  bin restore %s" % text))
            return None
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
        out, stack = {}, [lp(scope.path())]
        job = Job("checking files").start()
        try:
            self._walk_sizes(stack, sizes, exclude, out, job)
        finally:
            job.close()
        return out, "disk walk"

    @staticmethod
    def _walk_sizes(stack, sizes, exclude, out, job):
        seen = 0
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
            job.set(seen, disp(path), "%d same size" % len(out))

    def _find_copies(self, targets, scope):
        """targets: [{'path','size','quick','sha256'(may be None)}] -> {target index: [copy paths]}."""
        exclude = set(os.path.normcase(t["path"]) for t in targets)
        cands, how = self._same_size_files(scope, set(t["size"] for t in targets), exclude)
        print("  %d other file(s) with a matching size in %s (%s)" % (len(cands), scope.path(), how))
        found = {}
        qcache, fcache = {}, {}
        job = Job("comparing", total=len(cands)).start()
        try:
            for n, (p, sz) in enumerate(sorted(cands.items()), 1):
                job.set(n, os.path.basename(p))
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
                                job.say("  (%s is the same file via a hard link - left out)" % p)
                                continue
                        except OSError:
                            pass
                        found.setdefault(ti, []).append(p)
                    except OSError as ex:
                        job.say("  could not read %s (%s)" % (p, ex))
                        break
        finally:
            job.close()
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
            print(T.hint("Say which file: match <#> (from the last list) or match <full path>."))
            return
        files = self._file_arg(text)
        if not files:
            return
        if len(files) > 1:
            print(T.hint("match takes one file. For several:  mem add %s  then  mem check" % text))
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
            print("%s  %s %s  %s" % (self._rn(i, p, 4), T.size(hs(sz)), T.date(fd(mt)), p))
        print(T.hint("The source is not in this list. Next: show 1 | open 1 | print | move 1 | delete 1"))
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
    # --- 1.16.2: review ratings (Chokepoint Labs): kept in review.gz, never in the files ---
    def _rn(self, i, p, width=3):
        """A list row number with the item's rating badge after it (*3, *K, *D; blank when not rated). While
        nothing is rated at all the lists look exactly as before."""
        s = review_store()
        if not s.items:
            return T.num(i, width)
        r = s.rating(p) if p else None
        return T.num(i, width) + " " + (T.c("rating", "*" + r) if r else "  ")

    @staticmethod
    def _rvh():
        """Header padding for the rating column (empty while nothing is rated)."""
        return "   " if review_store().items else ""

    @staticmethod
    def _rv_word(text):
        """'review *D here' -> '*D here', 'review' -> '' (every rated item), anything else -> None."""
        w = (text or "").strip().split(None, 1)
        if w and w[0].lower() in ("review", "rated"):
            return w[1] if len(w) > 1 else ""
        return None

    def _rv_filter(self, text):
        """'*D *0 here files' -> (ratings wanted or None = all, folder scope or None, 'file'/'folder'/None, unknown)."""
        want, scope, kind, left = set(), None, None, []
        for w in text.split():
            lw = w.lower()
            r = norm_rating(w) if (w.startswith("*") or len(w) == 1 or lw in ("keep", "delete")) else None
            if r:
                want.add(r)
            elif lw in ("here", "."):
                scope = self.cur.path()
            elif lw in ("all", "everywhere"):
                pass
            elif lw in ("files", "file"):
                kind = "file"
            elif lw in ("folders", "folder"):
                kind = "folder"
            else:
                left.append(w)
        return (want or None), scope, kind, left

    def _rv_live(self, e):
        """A rated entry as a list row (type, size, mtime, path) with today's size and date, or None if it is not
        there any more (or a file is now a folder, or the other way round)."""
        if in_recycle_bin(e["path"]):
            return None
        try:
            st = os.stat(lp(e["path"]))
        except OSError:
            return None
        isdir = stat.S_ISDIR(st.st_mode)
        if isdir != (e["type"] == "folder"):
            return None
        if not isdir:
            return ("file", st.st_size, st.st_mtime, e["path"])
        node = find_node(self.top_node, e["path"])
        if node is not None:
            return ("folder", node.size, node.newest, e["path"])
        return ("folder", e.get("size", 0), None, e["path"])

    def _rv_rows(self, text, quiet=False):
        """(rows of the matching rated items that are there now, matching entries that are missing), or None after
        a message."""
        want, scope, kind, left = self._rv_filter(text)
        if left:
            print(T.hint("Not understood: %s. Use e.g.  review *D | review *0 *1 here | review all | review folders"
                         % " ".join(left)))
            return None
        s = review_store()
        if not s.items:
            print(T.hint("Nothing is rated yet. Rate items from any list:  rate 3 5 | rate 1-4 d | rate 2 k   (help rate)"))
            return None
        order = dict((r, i) for i, r in enumerate(RATINGS))
        rows, missing = [], []
        for e in sorted(s.items.values(), key=lambda e: (order[e["r"]], e["path"].lower())):
            if (want and e["r"] not in want) or (kind and e["type"] != kind) or (scope and not inside(e["path"], scope)):
                continue
            row = self._rv_live(e)
            if row is None:
                missing.append(e)
            else:
                rows.append(row)
        return rows, missing

    def _rv_targets(self, sel):
        """What to rate: numbers from the list on screen, all, mem [..], review [..], last, here, or a path."""
        low = sel.strip().lower()
        if low in ("here", "."):
            sel = self.cur.path()
        elif self._mem_word(sel) is not None or self._rv_word(sel) is not None or low == "last" or \
                all(self.SEL_TOKEN.match(t) for t in sel.split()):
            try:
                return self._pick(sel, "rate")
            except ValueError as ex:
                print("%s (the list on screen has %d items)." % (str(ex).capitalize(), len(self.last_rows[1])))
                return None
        p = self._abs_path(sel)
        try:
            st = os.stat(lp(p))
        except OSError:
            print("%s is not there." % p)
            return None
        isdir = stat.S_ISDIR(st.st_mode)
        return [("folder" if isdir else "file", 0 if isdir else st.st_size, st.st_mtime, p)]

    def do_rate(self, arg):
        r"""rate <#s|all|mem [#s|@word]|here|path> <0-5|k|d|->   give items a review rating (1.16.2)
                 rate 3 5        item 3 of the list on screen gets *5 (must keep)
                 rate 1-4,9 d    *D (delete)     rate 2 k   *K (keep)     rate 7 0   *0 (worst, no reason to keep)
                 rate mem @trip 4 | rate here k (the folder you are in) | rate "D:\Photos\a.jpg" 3
                 rate 3 -        take the rating off again (also  rate 3 clear)
                 The rating comes last; the star is optional (rate 3 *5 works too). One rating per item: a new one
                 replaces the old one. Folders can be rated too (the folder itself, not the files inside it).
                 Ratings are kept in review.gz in dsize's data folder, never in the files themselves, and show
                 after the row number in every list, e.g.   12 *5   1.4 GB ...
                 See also:  review (status and lists) | delete review *D here (act on them)"""
        text = arg.strip()
        words = re.findall(r'"[^"]*"|\S+', text)
        if len(words) < 2:
            print(T.hint("Use:  rate <#s> <0-5|k|d>   e.g.  rate 3 5 | rate 1-4 d | rate mem k | rate 3 -   (help rate)"))
            return
        last = words[-1]
        clear = last.lower() in ("-", "clear", "none", "off", "x", "unrate")
        r = None if clear else norm_rating(last)
        if not clear and r is None:
            print(T.hint("The rating comes last: 0-5, k (keep), d (delete) or - (take it off), e.g.  rate 3 5 | rate 1-4 d"))
            return
        sel = text[:text.rfind(last)].strip()
        rows = self._rv_targets(sel)
        if not rows:
            return
        s = review_store()
        done, notes = [], []
        job = Job("fingerprinting", total=len(rows)).start() if len(rows) > 50 and not clear else None
        try:
            for n, (t, sz, mt, p) in enumerate(rows, 1):
                if job:
                    job.set(n, os.path.basename(p))
                old = s.rating(p)
                if clear:
                    if old:
                        s.forget(p)
                        done.append((p, old))
                    continue
                if "\t" in p or "\n" in p:
                    notes.append("%s: dsize can't keep a rating for a name with a tab or line break in it" % p)
                    continue
                try:
                    st = os.stat(lp(p))
                except OSError:
                    notes.append("%s is not there any more" % p)
                    continue
                if stat.S_ISDIR(st.st_mode):
                    node = find_node(self.top_node, p)
                    e = {"path": p, "r": r, "type": "folder", "mtime": int(st.st_mtime),
                         "size": node.size if node is not None else (sz or 0),
                         "files": node.files if node is not None else 0}
                else:
                    prev = s.get(p)
                    same = prev and prev.get("fp") and prev.get("size") == st.st_size and \
                        int(prev.get("mtime") or 0) == int(st.st_mtime)
                    e = {"path": p, "r": r, "type": "file", "size": st.st_size, "mtime": int(st.st_mtime),
                         "fp": prev["fp"] if same else file_fingerprint(p, st)}
                s.put(e)
                done.append((p, old))
        except KeyboardInterrupt:
            notes.append("stopped with Ctrl+C - the items before that are rated")
        finally:
            if job:
                job.close()
        if done:
            s.save()
        if clear:
            print("%s rating%s taken off." % (T.count(len(done)), "" if len(done) == 1 else "s") if done else
                  "None of those items had a rating.")
        elif not done:
            print("%s Nothing was rated." % T.mark("warn"))
        else:
            say = RATING_SAY.get(r)
            print("%s %s item%s rated %s%s." % (T.rating_face(r), T.count(len(done)), "" if len(done) == 1 else "s",
                                               T.c("rating", "*" + r), " (%s)" % say if say else ""))
        if len(done) <= 10:
            for p, old in done:
                was = "" if clear or not old or old == r else T.c("meta", "  (was *%s)" % old)
                print("  %s  %s%s" % (T.c("rating", "*" + (old if clear else r)), p, was))
        for line in notes:
            print("  %s %s" % (T.mark("warn"), line))
        if done and not clear:
            print(T.hint("Next: review *%s | review (status) | rate <#s> - takes a rating off" % r))

    def do_review(self, arg):
        r"""review [*0-*5|*K|*D ...] [here] [files|folders]   your rated items as one numbered list (1.16.2)
                 review          status: how many items have each rating, how many here, missing, file size
                 review *D       every item rated *D, on every drive        review *0 *1   both ratings
                 review *D here  only this folder and the folders inside it  review all   everything rated
                 review here     everything rated in this folder and below   review files | review folders
                 The list works like any numbered list: delete all | move 1-5 D:\Old | copy all E:\Best
                 | collect all to <folder> | open 2 | show 2 | rate 3 k | sort name | print
                 In one line:  delete review *D here | move review *0 to D:\Old | copy review *5 to E:\Best
                 (the same list, checks and typed confirmation as always)
                 review fix      look for rated items moved or renamed outside dsize (name, size and fingerprint
                                 in the open scan; files also by content) and point their ratings there
                 review missing  rated items that are not where they were (numbered)
                 review forget missing | review forget <#s>   drop the ratings of missing items (asks first)
                 Moving or renaming with dsize takes the rating along; deleting with dsize removes it. When a scan
                 opens, rated files that moved inside it are looked for by name, size and fingerprint."""
        words = arg.split()
        sub = words[0].lower() if words else ""
        if not words or sub in ("status", "info"):
            return self._rv_status()
        if sub in ("fix", "heal", "relink"):
            self._rv_fix()
            return None
        if sub in ("missing", "lost"):
            return self._rv_missing()
        if sub in ("forget", "drop"):
            return self._rv_forget(" ".join(words[1:]))
        got = self._rv_rows(arg)
        if got is None:
            return
        rows, missing = got
        desc = "review %s" % " ".join(words)
        if not rows:
            print("No rated items match  %s%s." % (desc, "" if not missing else
                                                    " that are still there (%d not found where they were)" % len(missing)))
            if missing:
                print(T.hint("review missing lists them | review fix looks for them"))
            return
        shown = rows[:self._cap(200)]
        print("%s  #   %s%-10s %-10s  %s%s" % (C["b"], self._rvh(), "Size", "Date", "Path", C["x"]))
        for i, (t, sz, mt, p) in enumerate(shown, 1):
            print("%s  %s %s  %s%s" % (self._rn(i, p, 4), T.size(hs(sz or 0)), T.date(fd(mt, "-"), -10), p,
                                       os.sep if t == "folder" and not p.endswith(os.sep) else ""))
        if len(rows) > len(shown):
            print(T.c("meta", "  ... %s more (print saves all; delete all / move all act on every one)"
                      % "{:,}".format(len(rows) - len(shown))))
        print("%s%s item%s, %s%s" % (C["b"], "{:,}".format(len(rows)), "" if len(rows) == 1 else "s",
                                     hs(sum(r[1] or 0 for r in rows)), C["x"]))
        if missing:
            print(T.hint("  %s %d more rated item%s not found where %s:  review missing | review fix"
                         % (T.mark("warn"), len(missing), "" if len(missing) == 1 else "s",
                            "it was" if len(missing) == 1 else "they were")))
        self.remember(desc, rows)
        print(T.hint("Next: delete all | move 1-3 D:\\Old | copy all E:\\Best | open 1 | show 1 | rate 2 k | print"))

    def _rv_status(self):
        s = review_store()
        where = os.path.join(data_dir(), REVIEW_FILE)
        if not s.items:
            print("Nothing is rated yet. Ratings are kept in %s, never in the files." % where)
            print(T.hint("Rate items from any list:  rate 3 5 | rate 1-4 d | rate 2 k | rate mem @trip 4   (help rate)"))
            return
        nfold = sum(1 for e in s.items.values() if e["type"] == "folder")
        nfile = len(s.items) - nfold
        parts = [("%s file%s" % ("{:,}".format(nfile), "" if nfile == 1 else "s")) if nfile else "",
                 ("%s folder%s" % ("{:,}".format(nfold), "" if nfold == 1 else "s")) if nfold else ""]
        print("%sReview ratings: %s item%s (%s)%s" % (C["b"], "{:,}".format(len(s.items)), "" if len(s.items) == 1 else "s",
                                                     ", ".join(x for x in parts if x), C["x"]))
        here, missing = 0, 0
        counts = collections.Counter()
        sizes = collections.Counter()
        for e in s.items.values():
            counts[e["r"]] += 1
            sizes[e["r"]] += e.get("size") or 0
            if inside(e["path"], self.cur.path()):
                here += 1
            if self._rv_live(e) is None:          # the same test as review missing (1.16.4 test: they disagreed)
                missing += 1
        for r in RATINGS:
            if counts[r]:
                print("  %s  %-26s %s item%s, %s" % (T.c("rating", "*" + r), RATING_SAY.get(r, ""),
                                                     T.count(counts[r]), "" if counts[r] == 1 else "s",
                                                     T.size(hs(sizes[r]), 0)))
        print("  In this folder and below (%s): %s" % (self.cur.path(), T.count(here)))
        if missing:
            print(T.hint("  %s Not where %s: %s   review missing lists them | review fix looks for them"
                         % (T.mark("warn"), "it was" if missing == 1 else "they were", T.count(missing))))
        print("  %s" % T.c("meta", "Kept in %s, %s (the files themselves are never changed)"
                           % (where, hs(s.size_on_disk()))))
        print(T.hint("Next: review *D | review *D here | review all | rate <#s> <0-5|k|d>"))

    def _rv_bin_map(self, entries):
        """{_rv_key(path): (where it was deleted from or None, deletion time)} for rated entries that are in the
        Recycle Bin: either their path points inside the bin (an older dsize relinked them there), or they were
        deleted from that path (or from a folder above it)."""
        out = {}
        if not entries:
            return out
        try:
            items, _ = self._bin_items()
        except Exception:
            return out
        nc = lambda p: os.path.normcase(os.path.normpath(disp(p)))
        for e in entries:
            p = nc(e["path"])
            for it in items:
                data, orig = nc(it.data), nc(it.orig)
                if p == data or p.startswith(data.rstrip(os.sep) + os.sep):
                    rest = os.path.normpath(disp(e["path"]))[len(data):].lstrip("\\/")
                    out[_rv_key(e["path"])] = (os.path.join(it.orig, rest) if rest else it.orig, it.deleted)
                    break
                if p == orig or p.startswith(orig.rstrip(os.sep) + os.sep):
                    out[_rv_key(e["path"])] = (None, it.deleted)
                    break
        return out

    def _rv_unbin(self, quiet=False):
        """Ratings that point inside the Recycle Bin go back to where the file was deleted from (so a restore in
        Explorer finds them again); they stay missing until then. Returns how many."""
        s = review_store()
        inbin = [e for e in s.items.values() if in_recycle_bin(e["path"])]
        if not inbin:
            return 0
        where = self._rv_bin_map(inbin)
        n = 0
        for e in inbin:
            orig = (where.get(_rv_key(e["path"])) or (None, 0))[0]
            if not orig:
                continue
            if _rv_key(orig) in s.items:
                if not quiet:
                    print("  %s %s %s is in the Recycle Bin; %s already has its own rating, so this one stays as it is"
                          % (T.mark("warn"), T.c("rating", "*" + e["r"]), e["path"], orig))
                continue
            old = e["path"]
            s.forget(old)
            e["path"] = orig
            s.put(e)
            n += 1
            if not quiet:
                print("  %s %s %s is in the Recycle Bin (deleted); the rating points back to where it was: %s" % (
                    T.mark("warn"), T.c("rating", "*" + e["r"]), old, orig))
        if n:
            s.save()
        return n

    def _rv_missing_entries(self):
        return [e for e in review_store().items.values() if self._rv_live(e) is None]

    def _rv_missing(self):
        miss = self._rv_missing_entries()
        self.rv_missing = [e["path"] for e in miss]
        if not miss:
            print("%s Every rated item is where it was." % T.mark("done"))
            return
        print("%s%d rated item%s not found where %s:%s" % (C["b"], len(miss), "" if len(miss) == 1 else "s",
                                                               "it was" if len(miss) == 1 else "they were", C["x"]))
        top = self.top_node.path()
        inbin = self._rv_bin_map(miss)
        for i, e in enumerate(miss, 1):
            other = "" if inside(e["path"], top) else T.c("meta", "  (not in the open scan: open that drive, then review fix)")
            b = inbin.get(_rv_key(e["path"]))
            if b is not None or in_recycle_bin(e["path"]):
                other = T.c("meta", "  (in the Recycle Bin%s%s)" % (
                    ", deleted %s" % fd(b[1]) if b and b[1] else "", " from %s" % b[0] if b and b[0] else ""))
            print("%s  %s  %s %s%s%s" % (T.num(i, 4), T.c("rating", "*" + e["r"]), T.size(hs(e.get("size") or 0)),
                                         e["path"], os.sep if e["type"] == "folder" else "", other))
        print(T.hint("Next: review fix (look for them) | review forget missing | review forget 1-3"))

    def _rv_forget(self, text):
        t = text.strip().lower()
        miss = self._rv_missing_entries()
        if not t:
            print(T.hint("Use:  review forget missing   or   review forget <#s>   (numbers from  review missing)"))
            return
        if t in ("missing", "all"):
            paths = [e["path"] for e in miss]
        else:
            known = getattr(self, "rv_missing", None)
            if not known:
                print(T.hint("List them first:  review missing   then  review forget 1-3"))
                return
            try:
                paths = [known[i] for i in parse_sel(text, len(known))]
            except ValueError as ex:
                print(T.hint("%s (review missing listed %d)." % (str(ex).capitalize(), len(known))))
                return
            alive = set(_rv_key(e["path"]) for e in miss)
            paths = [p for p in paths if _rv_key(p) in alive]
        if not paths:
            print("Nothing to forget: every one of those is where it was.")
            return
        for p in paths[:10]:
            print("  %s" % p)
        if len(paths) > 10:
            print("  ... and %d more" % (len(paths) - 10))
        try:
            ans = input("Forget the rating%s of %d missing item%s? [y/N] " % ("" if len(paths) == 1 else "s", len(paths),
                                                                             "" if len(paths) == 1 else "s"))
        except (EOFError, KeyboardInterrupt):
            ans = ""
        if ans.strip().lower() not in ("y", "yes"):
            print("Cancelled - nothing was changed.")
            return
        s = review_store()
        for p in paths:
            s.forget(p)
        s.save()
        self.rv_missing = None
        print("%s %d rating%s forgotten." % (T.mark("done"), len(paths), "" if len(paths) == 1 else "s"))

    RV_WALK_MAX_DIRS = 30000      # opening a scan walks the disk for moved rated files only up to this many folders

    RV_SKIP_DIRS = ("$recycle.bin", "system volume information", "recycler")

    def _rv_walk(self, top, sizes, names):
        """Every file under top whose size is in sizes or whose name (lower case) is in names, as {path: size}.
        The Recycle Bin and System Volume Information are left out (deleted copies there are not 'moved'); links
        are not followed. The size is the real one (os.stat), because a folder listing can show an old size."""
        out, stack = {}, [lp(top)]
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
                            if e.name.lower() not in self.RV_SKIP_DIRS:
                                stack.append(e.path)
                            continue
                        if attrs & CLOUD_ATTRS:
                            continue
                        if st.st_size in sizes or e.name.lower() in names:
                            p = disp(e.path)
                            out[p] = os.stat(lp(p)).st_size
                    except OSError:
                        pass
        return out

    def _rv_fix(self, quiet=False):
        """Find rated items that moved inside the open scan's folder. 1) the scan's file index: same name and size,
        checked by fingerprint; folders by name and file count in the tree. 2) the disk itself (the saved scan may
        be older than the move): same size or same name, checked by size and fingerprint, same name first, so renamed
        files are found too. On opening a scan step 2 runs only for scans up to RV_WALK_MAX_DIRS folders; review fix
        always runs it. One match = relinked. Several (a copy elsewhere): the one with the rated file's date wins if
        only one has it; otherwise review fix asks which one, and opening a scan says how many are unsure.
        Returns None (a do_ command's return value must stay None, or cmd ends the session)."""
        s = review_store()
        top = self.top_node.path()
        self._rv_unbin(quiet)
        miss = [e for e in s.items.values() if inside(e["path"], top) and self._rv_live(e) is None]
        # 1.16.6 (Chokepoint Labs' 1.16.5 test): a rated file that is in the Recycle Bin was deleted. It is never searched
        # for (its identical copies elsewhere are other files): it stays missing until restored or forgotten.
        inbin = self._rv_bin_map(miss)
        binned = [e for e in miss if _rv_key(e["path"]) in inbin or in_recycle_bin(e["path"])]
        if binned:
            ids = set(id(e) for e in binned)
            miss = [e for e in miss if id(e) not in ids]
            if not quiet:
                for e in binned:
                    when = (inbin.get(_rv_key(e["path"])) or (None, 0))[1]
                    print(T.hint("  %s %s %s: in the Recycle Bin%s - not searched for. Restore it in the Bin to keep"
                                 " the rating, or  review forget missing" % (
                                     T.mark("warn"), T.c("rating", "*" + e["r"]), e["path"],
                                     " (deleted %s)" % fd(when) if when else "")))
            if not miss:
                if not quiet:
                    print(T.hint("%d rated item%s in the Recycle Bin; nothing else to look for." % (
                        len(binned), "" if len(binned) == 1 else "s")))
                return None
        other = sum(1 for e in s.items.values() if not inside(e["path"], top) and self._rv_live(e) is None)
        if not miss:
            if not quiet:
                print(T.hint("%s Every rated item in %s is where it was.%s" % (
                    T.mark("done"), top, "" if not other else " %d on other drives are not there either: open that"
                    " drive, then  review fix." % other)))
            return None
        fixed, unsure, lines = [], [], []
        taken = set(s.items)

        def relink(e, new):
            s.forget(e["path"])
            old = e["path"]
            e["path"] = new
            try:
                e["mtime"] = int(os.stat(lp(new)).st_mtime)
            except OSError:
                pass
            s.put(e)
            taken.add(_rv_key(new))
            fixed.append(e)
            lines.append("  %s %s  %s %s %s" % (T.mark("done"), T.c("rating", "*" + e["r"]), old, T.g("arrow"), new))

        def same(e, p):
            """Is p the rated file e: same size now, and the same fingerprint when e has one."""
            try:
                st = os.stat(lp(p))
                if st.st_size != e.get("size"):
                    return False
                return not e.get("fp") or quick_hash(p, st.st_size)[:16] == e["fp"]
            except OSError:
                return False

        def tail(a, b):
            """How many path parts match from the end (b.mp4 = 1, Trip\\b.mp4 = 2 ...)."""
            pa = os.path.normcase(os.path.normpath(a)).split(os.sep)
            pb = os.path.normcase(os.path.normpath(b)).split(os.sep)
            n = 0
            while n < min(len(pa), len(pb)) and pa[-1 - n] == pb[-1 - n]:
                n += 1
            return n

        def narrow(e, hits):
            """Several identical files (copies): keep the one still carrying the rated file's date if only one does,
            else the one whose folder names match the old path furthest back (Trip\\b.mp4 beats x\\b.mp4) if only
            one does. Otherwise all of them stay, best first, and review fix asks."""
            if len(hits) < 2:
                return hits
            if e.get("mtime"):
                dated = []
                for p in hits:
                    try:
                        if abs(os.stat(lp(p)).st_mtime - e["mtime"]) <= 2:
                            dated.append(p)
                    except OSError:
                        pass
                if len(dated) == 1:
                    return dated
                hits = dated or hits
            score = dict((p, tail(e["path"], p)) for p in hits)
            best = max(score.values())
            top_hits = [p for p in hits if score[p] == best]
            if best >= 2 and len(top_hits) == 1:
                return top_hits
            return sorted(hits, key=lambda p: (-score[p], p.lower()))

        def pick(e, cands):
            """One file for entry e: same name first, then any name (only with a fingerprint)."""
            cands = sorted(set(p for p in cands if _rv_key(p) not in taken and not in_recycle_bin(p)), key=str.lower)
            name = os.path.basename(e["path"]).lower()
            hits = narrow(e, [p for p in cands if os.path.basename(p).lower() == name and same(e, p)])
            if not hits and e.get("fp"):
                hits = narrow(e, [p for p in cands if os.path.basename(p).lower() != name and same(e, p)])
            if len(hits) == 1:
                relink(e, hits[0])
                return True
            if hits:
                unsure.append((e, hits))
                return True
            return False
        # 1) the scan's index (no disk reads except fingerprints)
        index = collections.defaultdict(list)
        for b in list(self.sc.big) + list(getattr(self.sc, "media", [])) + list(getattr(self.sc, "docs", [])):
            if not in_recycle_bin(b[2]):          # a deleted copy in the Recycle Bin is never "found again"
                index[os.path.basename(b[2]).lower()].append(b[2])
        files = [e for e in miss if e["type"] == "file"]
        folders = [e for e in miss if e["type"] == "folder"]
        rest = []
        for e in files:
            cands = [p for p in index.get(os.path.basename(e["path"]).lower(), []) if os.path.isfile(lp(p))]
            if not (cands and pick(e, cands)):
                rest.append(e)
        if folders:
            byname = collections.defaultdict(list)
            for n in self._walk_nodes(self.top_node):
                byname[n.name.lower()].append(n)
            for e in folders:
                cands = [n.path() for n in byname.get(os.path.basename(e["path"].rstrip("\\/")).lower(), [])
                         if n.files == e.get("files", 0) and _rv_key(n.path()) not in taken
                         and not in_recycle_bin(n.path())]
                if len(cands) == 1:
                    relink(e, cands[0])
                elif len(cands) > 1:
                    unsure.append((e, cands))
        # 2) the disk itself
        rest = [e for e in rest if e.get("size")]
        walk = rest and (not quiet or (getattr(self.sc, "scanned_dirs", 0) or 0) <= self.RV_WALK_MAX_DIRS)
        stopped = False
        if walk:
            sizes = set(e["size"] for e in rest)
            names = set(os.path.basename(e["path"]).lower() for e in rest)
            if not quiet:
                print("%sLooking for %d rated file%s on the disk in %s ...%s" % (
                    C["b"], len(rest), "" if len(rest) == 1 else "s", top, C["x"]))
            found = {}
            try:
                with Busy("looking for moved rated files" if quiet else "looking on the disk"):
                    found = self._rv_walk(top, sizes, names)
            except KeyboardInterrupt:
                stopped = True
            for e in rest:
                name = os.path.basename(e["path"]).lower()
                pick(e, [p for p, sz in found.items() if sz == e["size"] or os.path.basename(p).lower() == name])
        # several possible matches: ask (review fix in a console), else say so
        if unsure and not quiet:
            for e, hits in list(unsure):
                hits = [p for p in hits if _rv_key(p) not in taken]
                if not hits:
                    continue
                print("%s %s %s: %d identical copies found, dsize can't tell which one was rated:" % (
                    T.mark("warn"), T.c("rating", "*" + e["r"]), e["path"], len(hits)))
                for i, p in enumerate(hits, 1):
                    print("  %s  %s" % (T.num(i), p))
                try:
                    ans = input("Which one gets the rating? number, Enter = leave it missing: ").strip()
                except (EOFError, KeyboardInterrupt):
                    ans = ""
                if ans.isdigit() and 1 <= int(ans) <= len(hits):
                    unsure = [u for u in unsure if u[0] is not e]
                    relink(e, hits[int(ans) - 1])
        if fixed:
            s.save()
        left = len(miss) - len(fixed)
        were = lambda n: "it was" if n == 1 else "they were"
        if quiet:
            said = getattr(self, "_rv_said", {})          # the same "not found" line only once per scan per run
            if not fixed and said.get(_rv_key(top)) == left:
                return None
            said[_rv_key(top)] = left
            self._rv_said = said
            if fixed or left:
                amb = (" - %d of them %s identical copies in several places; review fix asks which one" % (
                    len(unsure), "has" if len(unsure) == 1 else "have")) if unsure else ""
                print(T.hint("%s Review: %s%s" % (T.mark("warn" if left else "done"),
                                          "%d rated item%s moved and %s found again. " % (
                                              len(fixed), "" if len(fixed) == 1 else "s",
                                              "was" if len(fixed) == 1 else "were") if fixed else "",
                                          "%d not found where %s%s (review missing | review fix)." % (
                                              left, were(left), amb) if left else "")))
            return None
        for line in lines:
            print(line)
        for e, hits in unsure:
            print("  %s %s %s: %d identical copies found (duplicates), so dsize did not pick one" % (
                T.mark("warn"), T.c("rating", "*" + e["r"]), e["path"], len(hits)))
        if stopped:
            print("  %s stopped with Ctrl+C - the search did not finish" % T.mark("warn"))
        print("%s%d of %d missing rated item%s found again.%s" % (
            C["b"], len(fixed), len(miss), "" if len(miss) == 1 else "s", C["x"]))
        if left:
            print(T.hint("Still missing: %d (deleted outside dsize, renamed folders, or changed since rated). review"
                         " missing lists them | review forget missing" % left))
        if other:
            print(T.hint("  %d more on other drives: open that drive, then  review fix." % other))
        return None

    def _rv_follow(self, old, new):
        """Moved/renamed through dsize: the rating goes along. Returns how many ratings moved."""
        s = review_store()
        if not s.items:
            return 0
        n = s.follow(old, new)
        if n:
            s.save()
        return n

    def _rv_drop(self, paths):
        """Deleted through dsize: the ratings go too. Returns how many."""
        s = review_store()
        if not s.items or not paths:
            return 0
        n = s.drop(paths)
        if n:
            s.save()
        return n

    RV_SUBS = ("fix", "missing", "forget", "here", "all", "files", "folders", "*0", "*1", "*2", "*3", "*4", "*5",
               "*K", "*D")

    def complete_review(self, text, line, begidx, endidx):
        return [w + " " for w in self.RV_SUBS if w.lower().startswith(text.lower())]

    def complete_hunt(self, text, line, begidx, endidx):
        """1.16.6: hunt <Tab> = new / edit / show / notepad / folder and the profiles; after those, profile + names."""
        words = line[:begidx].split()[1:]
        subs = ("new", "edit", "show", "notepad", "folder")
        try:
            names = list(hunt_profiles())
        except Exception:
            names = []
        if not words:
            opts = list(subs) + names
        elif words[0].lower() in subs[:4] and len(words) == 1:
            opts = ["profile"] + ([] if words[0].lower() == "new" else names)
        elif words[0].lower() in subs[1:4] and len(words) == 2 and words[1].lower() == "profile":
            opts = names
        else:
            opts = []
        return [w + " " for w in opts if w.lower().startswith(text.lower())]

    def complete_rate(self, text, line, begidx, endidx):
        opts = ("mem", "here", "all", "0", "1", "2", "3", "4", "5", "k", "d", "-")
        return [w + " " for w in opts if w.startswith(text.lower())]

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
                 mem cd <#>   go to the folder that holds remembered file # (1.12.3); after the mem
                              list,  cd 1  or just  1  does the same.  mem 1  too.
                 The mem list is a normal numbered list: open 1, show 1, hash 1, print work on it.
                 Each file is fingerprinted (SHA-256) when added, so it can still be found later
                 even if the original is moved, renamed or deleted.
             1.13 - mem is a basket kept on disk until you clear it:
                 mem paste [#s] [fast|tree]       copy the files into the folder you are in (checked copy)
                 mem copy [#s] to <folder>        the same, into another folder
                 mem move [#s] [to <folder>]      move them here (typed MOVE phrase; restore undoes it)
                 mem delete [#s] [perma]      delete the originals (typed DELETE phrase), then forget them
                 mem trace [#s]                   where each file came from, where it is now, and whether it
                                                  changed; a missing file is looked for by content in the scan
                 Any command takes mem as its input:  hash mem | open mem 2 | show mem 1 | collect mem to D:\x
                 | bridge mem | delete mem 3 | move mem | rename mem 2 <new name> | match mem 1
             1.14.1 - review, then keep:
                 mem add <#s|path>   folders can be remembered too (whole folder, with its size and file count)
                 mem label <#s> <word>   put a label on items (keep, maybe, trip...);  mem label 3 -   takes it off
                 mem @keep           show only items labelled keep;  @keep works wherever mem takes numbers:
                                     mem keep @keep to D:\Managed | collect mem @maybe | mem remove @junk
                 mem keep [#s|@lbl] [to <folder>] [by <rule>|flat]   copy, check, then send the originals to the
                                     Recycle Bin (typed KEEP phrase); mem then points at the kept copies"""
        words = arg.split(None, 1)
        sub = words[0].lower() if words else "list"
        rest = words[1] if len(words) > 1 else ""
        if sub in ("list", "ls", "show"):
            return self._mem_list(rest)
        if sub.startswith("@"):
            return self._mem_list(arg)
        if sub in ("label", "tag", "note"):
            return self._mem_label(rest)
        if sub == "keep":
            return self.do_keep("mem " + rest)
        if sub in ("cd", "go", "goto", "folder") or sub.isdigit():
            return self._mem_cd(arg if sub.isdigit() else rest)
        if sub == "add":
            return self._mem_add(rest)
        if sub in ("remove", "rm", "forget"):
            return self._mem_remove(rest)
        if sub == "clear":
            return self._mem_remove("all")
        if sub in ("check", "find", "match", "search"):
            return self._mem_check(rest)
        if sub == "in" or sub.startswith(("here", "all")):
            return self._mem_check(arg)
        # 1.13: the basket
        if sub in ("paste", "copy", "cp", "move", "mv"):
            to = "" if " to " in " %s " % rest.lower() else " to here"
            # 1.14.1: pasting into the folder you are in stays flat unless a layout is asked for
            flat = "" if re.search(r"(^|\s)(by|layout|tree|flat)(\s|$)", rest.lower()) or to == "" else " flat"
            return self.do_collect("%smem %s%s%s" % ("move " if sub in ("move", "mv") else "", rest, to, flat))
        if sub == "delete":
            return self.do_delete("mem " + rest)
        if sub in ("trace", "where", "origin", "status"):
            return self._mem_trace(rest)
        print(T.hint("Use:  mem | mem add <#s|path> | mem cd <#> | mem check [in <folder>] | mem remove <#s> | mem clear"))
        print(T.hint("      mem paste | mem copy <#s> to <folder> | mem move | mem delete <#s> | mem trace"))
        print(T.hint("      mem label <#s> <word> | mem @<word> | mem keep [#s|@word] to <folder>"))


    def _mem_list(self, text=""):
        items = self._mem_load()
        if not items:
            print(T.hint("Memory is empty. Add files or folders from any list:  mem add 1 3   or by path:  mem add \"D:\\x\\file.mp4\""))
            return
        want = [w for w in text.split() if w.startswith("@")]
        try:
            show = set(self._mem_sel(" ".join(want), items)) if want else set(range(len(items)))
        except ValueError as ex:
            print(str(ex).capitalize())
            return
        nf = sum(1 for it in items if it.get("type") == "folder")
        what = "%d item%s" % (len(items), "" if len(items) == 1 else "s") if nf else \
            "%d file%s" % (len(items), "" if len(items) == 1 else "s")
        print("%s%s in memory, %s%s%s" % (C["b"], what, hs(sum(i["size"] for i in items)),
                                          "  (%d folder%s)" % (nf, "" if nf == 1 else "s") if nf else "", C["x"]))
        if want:
            print("  %s" % T.c("meta", "only those labelled %s (%d) - the numbers stay the mem numbers"
                               % (" or ".join(want), len(show))))
        for n, it in enumerate(items, 1):
            if n - 1 not in show:
                continue
            gone = "" if os.path.exists(lp(it["path"])) else "  %s(original no longer there)%s" % (C["d"], C["x"])
            if it.get("type") == "folder":
                ident = "%-12s" % ("folder %s" % "{:,}".format(it.get("files", 0)))
            else:
                ident = (it.get("sha256") or "")[:12]
            lbl = "  %s@%s%s" % (C["y"], it["label"], C["x"]) if it.get("label") else ""
            print("%s  %s %s  %s%s%s  %s%s%s" % (self._rn(n, it["path"], 4), T.size(hs(it["size"])), T.date(fd(it.get("mtime"))),
                                                C["d"], ident, C["x"], it["path"], lbl, gone))
        # 1.12.3 (Chokepoint Labs): the mem list is the current numbered list, so open/show/hash/cd/1 act on mem items
        self.remember(self.MEM_DESC, [self._mem_row(it) for it in items])
        print(T.hint("Next: 1 or cd 1 goes to its folder | open 1 | show 1 | hash 1 | mem remove 1"))
        print(T.hint("Review: mem label 1-3 keep | mem @keep | mem keep @keep to <folder> | mem trace"))
        print(T.hint("Basket: mem paste (copy here) | mem move | collect mem to <folder> | bridge mem | mem check"))

    @staticmethod
    def _mem_row(it):
        """A mem entry as a list row (type, size, mtime, path)."""
        return (it.get("type", "file"), it["size"], it.get("mtime"), it["path"])

    @staticmethod
    def _mem_sel(sel, items):
        """'1-3 @keep 7' -> sorted 0-based indexes (numbers and @labels together). Raises ValueError."""
        nums, out = [], set()
        for tok in sel.replace(",", " ").split():
            if tok.startswith("@"):
                want = tok[1:].lower()
                hit = [i for i, it in enumerate(items) if (it.get("label") or "").lower() == want
                       or (want in ("none", "-", "") and not it.get("label"))]
                if not hit:
                    have = sorted(set("@" + it["label"] for it in items if it.get("label")))
                    raise ValueError("nothing in mem is labelled %s (labels now: %s)" % (tok, ", ".join(have) or "none"))
                out.update(hit)
            else:
                nums.append(tok)
        if nums or not out:
            out.update(parse_sel(" ".join(nums) or "all", len(items)))
        return sorted(out)

    def _mem_label(self, text):
        """1.14.1: mem label <#s|@lbl> <word>  (word '-' takes the label off)."""
        items = self._mem_load()
        words = text.split()
        if not items:
            print(T.hint("Memory is empty - add files or folders first:  mem add 1 3"))
            return
        if len(words) < 2:
            print(T.hint("Say which and the label:  mem label 1-3 keep  |  mem label 4 maybe  |  mem label 2 -  (takes it off)"))
            return
        word = words[-1].lstrip("@")
        if word != "-" and not re.match(r"^[\w.+-]{1,24}$", word, re.U):
            print("A label is one word (letters, digits, - _ . +), up to 24 characters: e.g. keep, maybe, trip-2024.")
            return
        try:
            idx = self._mem_sel(" ".join(words[:-1]), items)
        except ValueError as ex:
            print("%s (mem holds %d items - mem lists them)." % (str(ex).capitalize(), len(items)))
            return
        for i in idx:
            if word == "-":
                items[i].pop("label", None)
            else:
                items[i]["label"] = word
        self._mem_save(items)
        if word == "-":
            print("Label taken off %d item%s." % (len(idx), "" if len(idx) == 1 else "s"))
        else:
            print(T.hint("%d item%s labelled @%s. Next: mem @%s | mem keep @%s to <folder> | collect mem @%s"
                         % (len(idx), "" if len(idx) == 1 else "s", word, word, word, word)))

    MEM_DESC = "mem (remembered items)"

    def _mem_row_cd(self, text):
        """A number on the mem list on screen (also a limited one): the folder of that row's file."""
        rows = self.last_rows[1]
        if not 1 <= int(text) <= len(rows):
            print("There is no row %s in the mem list on screen (1-%d)." % (text, len(rows)))
            return
        items = self._mem_load()
        p = rows[int(text) - 1][3]
        for i, it in enumerate(items, 1):
            if os.path.normcase(it["path"]) == os.path.normcase(p):
                return self._mem_cd(str(i))
        print("That file is no longer in memory (mem lists what is).")


    def _mem_cd(self, text):
        """1.12.3 (Chokepoint Labs): go inside dsize to the folder holding a remembered file (1.14.1: or into a remembered
        folder)."""
        items = self._mem_load()
        t = text.strip()
        if not items:
            print("Memory is empty.")
            return
        if not t.isdigit() or not 1 <= int(t) <= len(items):
            print(T.hint("Say which remembered item, e.g.  mem cd 1  (mem lists them, 1-%d)" % len(items)))
            return
        it = items[int(t) - 1]
        p = it["path"]
        if it.get("type") == "folder":
            if not os.path.isdir(lp(p)):
                print("The remembered folder mem %s is gone: %s  (mem trace)" % (t, p))
                return
            self._jump(p)
            print("  %s" % T.c("meta", "inside remembered folder mem %s" % t))
            return
        folder = os.path.dirname(p.rstrip("\\/"))
        if not os.path.isdir(lp(folder)):
            print("The folder of mem %s is gone: %s  (mem check finds copies by content)" % (t, folder))
            return
        if not os.path.exists(lp(p)):
            print("  %s" % T.c("meta", "(the file itself is no longer there: %s)" % os.path.basename(p)))
        self._jump(folder)
        print("  %s" % T.c("meta", "mem %s is in this folder: %s   (ls files lists the files here)" % (t, os.path.basename(p))))


    def _mem_add(self, text):
        """Files and (1.14.1) folders: numbers from the last list, 'here' (the folder you are in) or a path."""
        if not text.strip():
            print(T.hint("Say which: mem add 1 3 5-7 (from the last list), mem add all, mem add here, or mem add <path>"))
            return
        t = text.strip().strip('"')
        full = self._abs_path
        if self._mem_word(t) is not None:
            print("Those are already in mem.")
            return
        if t.lower() not in ("here", ".") and os.path.exists(lp(full(t))):
            tokens = [t]                      # one path (spaces and all)
        else:                                 # 1.14.4: several numbers and/or paths in one go
            tokens = [w.strip('"') for w in re.findall(r'"[^"]*"|[^\s,]+', text)]
        nums = [w for w in tokens if re.match(r"^(\d+(-\d+)?|all)$", w, re.I) and not os.path.exists(lp(full(w)))]
        paths = []
        if nums:
            desc, rows = self.last_rows
            if (desc or "").startswith(self.BIN_DESC):
                print(T.hint("Items in the Recycle Bin can't be remembered - put them back first:  bin restore %s"
                             % " ".join(nums)))
                return
            if not rows:
                print("No list yet - list files or folders first (ls, top, find, media...) or give a full path.")
                return
            try:
                paths = [("folder" if rows[i][0] == "folder" else "file", rows[i][3])
                         for i in parse_sel(" ".join(nums), len(rows))]
            except ValueError as ex:
                print("%s." % str(ex).capitalize())
                return
        for w in tokens:
            if w in nums:
                continue
            if w.lower() in ("here", "."):
                paths.append(("folder", self.cur.path()))
                continue
            p = full(w)
            if not os.path.exists(lp(p)):
                spaced = any(os.path.exists(lp(full(" ".join(tokens[i:j]))))
                             for i in range(len(tokens)) for j in range(i + 2, min(len(tokens), i + 6) + 1))
                print("  skipped - %s%s" % (self._why_missing(p), "  (a path with spaces needs quotes when you add"
                                            " several:  mem add \"D:\\My Trip\\a.jpg\" ...)" if spaced else ""))
                continue
            paths.append(("folder" if os.path.isdir(lp(p)) else "file", p))
        items = self._mem_load()
        have = set(i.get("sha256") for i in items if i.get("sha256"))
        folders = set(os.path.normcase(os.path.normpath(i["path"])) for i in items if i.get("type") == "folder")
        added = 0
        for kind, p in paths:
            stamp = time.strftime("%Y-%m-%d %H:%M")
            origin = os.path.dirname(p.rstrip("\\/"))
            if kind == "folder" or os.path.isdir(lp(p)):
                if not os.path.isdir(lp(p)):
                    print("  skipped (no longer there): %s" % p)
                    continue
                if os.path.normcase(os.path.normpath(p)) in folders:
                    print("  already in memory: %s" % p)
                    continue
                if protected_reason(p) == "drive root":
                    print("  skipped (a whole drive): %s" % p)
                    continue
                sys.stdout.write("  measuring folder %s ..." % os.path.basename(p.rstrip("\\/")))
                sys.stdout.flush()
                fsc, now = folder_now(p)
                items.append({"type": "folder", "path": p, "size": now.size, "mtime": now.newest or None,
                              "files": now.files, "sha256": None, "quick": None, "added": stamp, "origin": origin})
                folders.add(os.path.normcase(os.path.normpath(p)))
                added += 1
                print(" %s, %s files" % (hs(now.size), "{:,}".format(now.files)))
                continue
            if not os.path.isfile(lp(p)):
                print("  skipped (not there): %s" % p)
                continue
            st = os.stat(lp(p))
            sys.stdout.write("  fingerprinting %s (%s)..." % (os.path.basename(p), hs(st.st_size)))
            sys.stdout.flush()
            try:
                digest = full_hash(p)
            except OSError as ex:
                print(" could not read it (%s)" % ex)
                continue
            if digest in have and st.st_size:      # 1.14.4: empty files are kept apart by path (all look the same)
                print(" already in memory (same content)")
                continue
            if not st.st_size and any(same_path(i["path"], p) for i in items):
                print(" already in memory")
                continue
            items.append({"type": "file", "path": p, "size": st.st_size, "mtime": st.st_mtime,
                          "quick": quick_hash(p, st.st_size), "sha256": digest, "added": stamp,
                          "origin": origin})     # 1.13: where it came from (mem trace)
            have.add(digest)
            added += 1
            print(" done")
        self._mem_save(items)
        print(T.hint("%d added - %d item%s in memory. Next: mem | mem label 1 keep | mem check"
                     % (added, len(items), "" if len(items) == 1 else "s")))


    def _abs_path(self, x):
        """A typed path made absolute: relative = from the folder you are in; 1.14.5: \\x (no drive letter) = on
        the drive you are looking at, not the drive dsize was started from."""
        x = x.strip().strip('"')
        if IS_WIN and x[:1] in ("\\", "/") and x[1:2] not in ("\\", "/"):
            return norm_root(os.path.splitdrive(self.cur.path())[0] + x)
        return norm_root(x if os.path.isabs(x) or x[1:2] == ":" else os.path.join(self.cur.path(), x))

    @staticmethod
    def _why_missing(p):
        """1.14.5: 'not found: <path>' plus what IS there: the nearest folder that exists, and names in it that look
        like the one typed (Windows Explorer hides extensions, so 'a.jpg' may really be 'a.jpg.jpg')."""
        folder, name = os.path.split(p.rstrip("\\/"))
        if not os.path.isdir(lp(folder)):
            par = existing_parent(folder)
            return "not found: %s  (there is no folder %s; %s exists)" % (p, folder, par)
        try:
            names = sorted(os.listdir(lp(folder)), key=str.lower)
        except OSError:
            names = []
        stem = os.path.splitext(name)[0].lower()
        alike = [n for n in names if n.lower().startswith(name.lower()) or os.path.splitext(n)[0].lower() == stem
                 or os.path.splitext(os.path.splitext(n)[0])[0].lower() == stem]
        msg = "not found: %s" % p
        if alike:
            msg += "  - %s has: %s" % (os.path.basename(folder) or folder, ", ".join(alike[:5]))
            if any(n.lower().startswith(name.lower() + ".") for n in alike):
                msg += "  (Explorer hides extensions, so a file shown as %s can really be %s)" % (
                    name, next(n for n in alike if n.lower().startswith(name.lower() + ".")))
        else:
            files = [n for n in names if os.path.isfile(lp(os.path.join(folder, n)))]
            msg += "  - %s holds %d file%s%s" % (os.path.basename(folder) or folder, len(files),
                                                "" if len(files) == 1 else "s",
                                                ": " + ", ".join(files[:5]) + (" ..." if len(files) > 5 else "")
                                                if files else "")
        return msg

    def _mem_remove(self, text):
        items = self._mem_load()
        if not items:
            print("Memory is already empty.")
            return
        if not text.strip():
            print(T.hint("Say which: mem remove 2  |  mem remove 1-3  |  mem remove @maybe  |  mem clear"))
            return
        try:
            drop = set(self._mem_sel(text, items))
        except ValueError as ex:
            print("%s (mem holds %d items)." % (str(ex).capitalize(), len(items)))
            return
        keep = [it for i, it in enumerate(items) if i not in drop]
        self._mem_save(keep)
        print("Removed %d - %d item(s) left in memory. (The files themselves are not touched.)"
              % (len(items) - len(keep), len(keep)))

    def _mem_check(self, text):
        items = self._mem_load()
        if not items:
            print(T.hint("Memory is empty - add files first:  mem add 1 3"))
            return
        _, scope_txt = self._split_in(text if " in " in " %s " % text.lower() else "x in " + (text or "here"), "here")
        scope = self._scope(scope_txt)
        if scope is None:
            return
        nums = [n for n, it in enumerate(items, 1) if it.get("type", "file") == "file" and it["size"]]
        if len(nums) < len(items):              # 1.14.1: remembered folders are not looked for by content
            print("  %s" % T.c("meta", "%d remembered folder(s) or empty file(s) left out - mem check looks for copies"
                               " of files with content"
                               % (len(items) - len(nums))))
        items = [items[n - 1] for n in nums]
        if not items:
            return
        print("%sLooking for %d remembered file(s) in %s%s" % (C["b"], len(items), scope.path(), C["x"]))
        targets = [dict(it) for it in items]
        found = self._find_copies(targets, scope)
        rows, total = [], 0
        for ti, it in enumerate(items):
            copies = self._copy_rows(found.get(ti, []), it["size"])
            head = "%s#%d %s%s (%s)" % (C["b"], nums[ti], os.path.basename(it["path"]), C["x"], hs(it["size"]))
            if not copies:
                print("%s - %sno copies%s" % (head, C["g"], C["x"]))
                continue
            print("%s - %d cop%s:" % (head, len(copies), "y" if len(copies) == 1 else "ies"))
            for c in copies:
                rows.append(c)
                total += c[1]
                print("%s  %s %s  %s" % (self._rn(len(rows), c[3], 4), T.size(hs(c[1])), T.date(fd(c[2])), c[3]))
        if rows:
            print("%s%d cop%s found, %s. The remembered originals are never in this list.%s"
                  % (C["b"], len(rows), "y" if len(rows) == 1 else "ies", hs(total), C["x"]))
            print(T.hint("Next: show 1 | open 1 | print | move 1-3 | delete 2"))
            self.remember("mem check in %s" % scope.path(), rows)
        else:
            print("No copies of any remembered file in %s." % scope.path())

    # --- 1.13: mem as input for any command; the basket follows its files ---
    @staticmethod
    def _mem_word(text):
        """'mem 1-3' -> '1-3', 'mem' -> '' (all), anything else -> None."""
        w = (text or "").strip().split(None, 1)
        if w and w[0].lower() in ("mem", "memory", "basket"):
            return w[1] if len(w) > 1 else ""
        return None


    def _mem_rows(self, sel=""):
        """Rows (type, size, mtime, path) of remembered items; sel picks some (1-3, all, @label). Their mem numbers
        go in self.mem_idx, file fingerprints in self.mem_sha and labels in self.mem_label. None = message printed."""
        items = self._mem_load()
        self.mem_idx, self.mem_sha, self.mem_label = [], {}, {}
        if not items:
            print(T.hint("Memory is empty. Add files or folders first:  mem add 1 3   (or a path:  mem add \"D:\\x\\a.mp4\")"))
            return None
        try:
            idx = self._mem_sel(sel.strip() or "all", items)
        except ValueError as ex:
            print("%s (mem holds %d item%s - mem lists them)." % (str(ex).capitalize(), len(items),
                                                              "" if len(items) == 1 else "s"))
            return None
        self.mem_idx = [i + 1 for i in idx]
        self.mem_sha = dict((items[i]["path"], items[i].get("sha256")) for i in idx if items[i].get("sha256"))
        self.mem_label = dict((items[i]["path"], items[i].get("label")) for i in idx if items[i].get("label"))
        return [self._mem_row(items[i]) for i in idx]

    def _mem_follow(self, old, new, quiet=True):
        """A file or folder moved/renamed: remembered files at (or under) old now live under new. Returns how many.
        1.16.2: review ratings follow too."""
        rv = self._rv_follow(old, new)
        if rv and not quiet:
            print("  %s" % T.c("meta", "review: %d rating%s moved along" % (rv, "" if rv == 1 else "s")))
        items = self._mem_load()
        n = 0
        for it in items:
            if inside(it["path"], old):
                rest = os.path.normpath(it["path"])[len(os.path.normpath(old).rstrip("\\/")):].lstrip("\\/")
                it["path"] = os.path.join(new, rest) if rest else new
                it.setdefault("origin", os.path.dirname(old.rstrip("\\/")))
                n += 1
        if n:
            self._mem_save(items)
            if not quiet:
                print("  %s" % T.c("meta", "mem follows it: %d remembered file%s now point%s at the new place"
                                   % (n, "" if n == 1 else "s", "s" if n == 1 else "")))
        return n

    def _mem_drop(self, paths):
        items = self._mem_load()
        keep = [it for it in items if not any(inside(it["path"], p) for p in paths)]
        if len(keep) != len(items):
            self._mem_save(keep)
        return len(items) - len(keep)

    def _mem_trace(self, text):
        """1.13: where each remembered file came from, where it is now, and whether it changed. Missing files are
        looked for by content (size, then SHA-256) in the open scan; one exact match updates the entry."""
        items = self._mem_load()
        if not items:
            print(T.hint("Memory is empty - add files first:  mem add 1 3"))
            return
        try:
            idx = self._mem_sel(text.strip() or "all", items)
        except ValueError as ex:
            print("%s (mem holds %d items)." % (str(ex).capitalize(), len(items)))
            return
        print("%sWhere the remembered items are%s" % (C["b"], C["x"]))
        lost = []
        for i in idx:
            it = items[i]
            p = it["path"]
            try:
                st = os.stat(lp(p))
            except OSError:
                st = None
            if it.get("type") == "folder":      # 1.14.1: a folder is in place or missing (no content search)
                state = T.c("ok", "folder in place") if st is not None and os.path.isdir(lp(p)) \
                    else T.c("warn", "folder missing (moved outside dsize, or deleted)")
            elif st is None:
                state = T.c("warn", "missing")
                if it["size"]:                  # an empty file can't be found by content
                    lost.append(i)
            elif st.st_size != it["size"] or abs(st.st_mtime - (it.get("mtime") or st.st_mtime)) > 2:
                state = T.c("warn", "changed since added (%s)" % fd(st.st_mtime))
            else:
                state = T.c("ok", "in place")
            print("%s  %s  %s  %s" % (self._rn(i + 1, p, 4), T.size(hs(it["size"])), p, state))
            origin = it.get("origin")
            if origin and not same_path(origin, os.path.dirname(p.rstrip("\\/"))):
                print("        %s" % T.c("meta", "came from %s" % origin))
            print("        %s" % T.c("meta", "added %s" % it.get("added", "?")))
        self.remember(self.MEM_DESC, [self._mem_row(it) for it in items])
        if not lost:
            print(T.hint("Next: mem cd 1 goes to its folder | show mem 1 | mem paste copies them here"))
            return
        print("%sLooking for %d missing file%s by content in %s ...%s" % (
            C["b"], len(lost), "" if len(lost) == 1 else "s", self.top_node.path(), C["x"]))
        targets = [dict(items[i]) for i in lost]
        found = self._find_copies(targets, self.top_node)
        changed = 0
        for k, i in enumerate(lost):
            hits = found.get(k, [])
            name = "mem %d (%s)" % (i + 1, os.path.basename(items[i]["path"]))
            if len(hits) == 1:
                items[i].setdefault("origin", os.path.dirname(items[i]["path"].rstrip("\\/")))
                items[i]["path"] = hits[0]
                try:
                    items[i]["mtime"] = os.stat(lp(hits[0])).st_mtime
                except OSError:
                    pass
                changed += 1
                print("  %s %s found at %s - mem now points there" % (T.mark("done"), name, hits[0]))
            elif hits:
                print("  %s %s: %d identical copies found, so dsize did not pick one - mem check lists them"
                      % (T.mark("warn"), name, len(hits)))
            else:
                print("  %s %s is not anywhere in this scan (deleted, or on another drive: open that drive and"
                      " mem trace again)" % (T.mark("warn"), name))
        if changed:
            self._mem_save(items)
            self.remember(self.MEM_DESC, [self._mem_row(it) for it in items])

    # --- 1.13: collect (copy/move into one folder) and bridge (links into one folder) ---
    GATHER_OPTS = ("fast", "tree", "flat", "move", "copy", "auto") + LINK_KINDS

    def _gather_args(self, arg, verb):
        """'[move] <mem [#s] | #s> [to <folder>] [options]' -> (options, source text, destination or None).
        None = message printed. 1.14.1: 'by <rule>' / 'layout <template>' go in self.gather_layout (None = not given)."""
        got = self._layout_opt(arg)
        if got is None:
            return None
        arg, self.gather_layout = got
        text = " %s " % arg.strip()
        low = text.lower()
        dest, tail = None, []
        if " to " in low:
            i = low.index(" to ")
            src, rest = text[:i], text[i + 4:].strip()
            if rest.startswith('"'):
                j = rest.find('"', 1)
                dest, tail = (rest[1:j], rest[j + 1:].split()) if j > 0 else (rest[1:], [])
            else:
                words = rest.split()
                while len(words) > 1 and words[-1].lower() in self.GATHER_OPTS:
                    tail.insert(0, words.pop())
                dest = " ".join(words)
            if not dest.strip():
                print(T.hint("Say where to:  %s mem to D:\\Trip" % verb))
                return None
            d = dest.strip().strip('"')
            if d.lower() in ("here", "."):
                dest = self.cur.path()
            else:
                dest = norm_root(d if os.path.isabs(d) or d[1:2] == ":" else os.path.join(self.cur.path(), d))
        else:
            src = text
        unknown = [w for w in tail if w.lower() not in self.GATHER_OPTS]
        if unknown:
            print("Not understood: %s  (put a folder name with spaces in quotes: to \"D:\\My Trip\")" % " ".join(unknown))
            return None
        opts = set(w.lower() for w in src.split() + tail if w.lower() in self.GATHER_OPTS)
        src = " ".join(w for w in src.split() if w.lower() not in self.GATHER_OPTS)
        return opts, src, dest

    @staticmethod
    def _layout_opt(arg):
        """Take 'by <rule>' or 'layout <template>' out of a command line. Returns (rest, template or None), or None
        after a message when the rule is not known."""
        toks = re.findall(r'"[^"]*"|\S+', arg)
        out, tpl, i = [], None, 0
        while i < len(toks):
            w = toks[i].lower()
            if w in ("by", "layout") and i + 1 < len(toks):
                got = layout_template(toks[i + 1])
                if got is None:
                    print(T.hint("Not a layout: %s. Use  by source | by type | by date | by year | by day | by drive"
                                 " | by label | by ext | flat | tree,  or a template such as  by {type}/{yyyy}"
                                 % toks[i + 1]))
                    print(T.hint("Template fields: %s" % " ".join("{%s}" % f for f in LAYOUT_FIELDS), "meta"))
                    return None
                tpl = got
                i += 2
                continue
            out.append(toks[i])
            i += 1
        return " ".join(out), tpl

    @staticmethod
    def _layout_default():
        """The remembered default layout (layout command), else by source folder."""
        got = layout_template(load_settings().get("layout") or "")
        return LAYOUT_DEFAULT if got is None else got

    def _layout_pick(self, opts):
        if "flat" in opts:
            return ""
        if "tree" in opts:
            return "{path}"
        tpl = getattr(self, "gather_layout", None)
        return self._layout_default() if tpl is None else tpl

    def do_layout(self, arg):
        r"""layout                 show how collect and keep arrange items in the destination folder
                 layout type | source | date | year | day | drive | label | ext | tree | flat   set the default
                 layout {type}/{yyyy}   your own template; fields: {source} {type} {yyyy} {mm} {dd} {drive}
                                        {label} {ext} {path}  ( / makes sub-folders)
                 layout reset           back to the default (flat: all side by side)
                 Any single collect/keep can still say  by <rule>  or  flat  for just that run.
                 1.14.7 (Chokepoint Labs): the default is flat;  layout source  makes sub-folders by source the default."""
        a = arg.strip().strip('"')
        if a.lower().startswith("by "):
            a = a[3:].strip()
        if not a:
            tpl = self._layout_default()
            print("Collect and keep put items %s." % ("all side by side (flat)" if tpl == "" else
                                                     "into sub-folders %s" % layout_name(tpl)))
            print(T.hint("Change: layout source | layout type | layout date | layout {type}/{yyyy} | layout flat | layout reset"))
            print(T.hint("Examples: by source  Holiday\\a.jpg   by type  Images\\a.jpg   by date  2024-07\\a.jpg", "meta"))
            return
        if a.lower() in ("reset", "default", "auto"):
            save_setting("layout", None)
            print("Layout back to the default: %s." % layout_name(LAYOUT_DEFAULT))
            return
        tpl = layout_template(a)
        if tpl is None:
            self._layout_opt("by " + a)          # prints what is allowed
            return
        save_setting("layout", a if "{" in a else a.lower())
        print(T.hint("Default layout is now %s. One run can still say  by <rule>  or  flat." % layout_name(tpl)))

    def _default_base(self):
        top = self.top_node.path()
        return os.path.splitdrive(top)[0] + os.sep if IS_WIN else top

    def _dest_problem(self, dest):
        if os.path.exists(lp(dest)) and not os.path.isdir(lp(dest)):
            return "%s is a file, not a folder" % dest
        why = protected_reason(dest)
        if why == "drive root":
            return "%s is a drive root - name a folder, e.g. %s" % (dest, os.path.join(dest, "Collected"))
        if why:
            return "%s is protected (%s)" % (dest, why)
        par = existing_parent(dest)
        for part in os.path.relpath(dest, par).split(os.sep) if not same_path(par, dest) else []:
            bad = name_problem(part)
            if bad:
                return "the folder name '%s' can't be used: %s" % (part, bad)
        return None

    def _tree_node_for(self, folder):
        """The tree Node for a folder inside the scan, made (empty) if new. None when outside the scan."""
        top = self.top_node
        if not inside(folder, top.path()):
            return None
        rel = os.path.normpath(disp(folder))[len(os.path.normpath(top.path()).rstrip("\\/")):].strip("\\/")
        n = top
        for part in [x for x in rel.split(os.sep) if x]:
            c = child_ci(n, part)
            if c is None:
                c = Node(part, n)
                n.children[part] = c
            n = c
        return n

    def _tree_add_file(self, path, size, mtime):
        node = self._tree_node_for(os.path.dirname(path.rstrip("\\/")))
        if node is None:
            return False
        node.own += size
        n = node
        while n is not None:
            n.size += size
            n.files += 1
            n.newest = max(n.newest or 0, mtime or 0)
            n = n.parent
        if size >= self.sc.min_bytes:
            self.sc.big.append((size, mtime, path))
        self.sc.scanned_bytes += size
        self.sc.scanned_files += 1
        return True

    def _tree_add(self, t, target):
        """A copied or moved item arrived at target: count it in the open scan when it is inside it."""
        if not inside(target, self.top_node.path()):
            return False
        files = tree_files(target) if t == "folder" else [(target, os.path.getsize(lp(target)))]
        if t == "folder":
            self._tree_node_for(target)
        for f, sz in files:
            try:
                mt = os.stat(lp(f)).st_mtime
            except OSError:
                mt = 0
            self._tree_add_file(f, sz, mt)
        return True

    def _gather_source(self, src, verb):
        if not src.strip():
            print(T.hint("Say what: %s mem (the basket), or numbers from the last list:  %s 1-5,8 to D:\\Trip" % (verb, verb)))
            return None
        self.mem_sha = {}
        rows = self._pick(src, verb)
        if rows is None:
            return None
        return rows, (dict(self.mem_sha) if self.pick_mem else {})

    def _batches(self, kind):
        files = sorted(glob.glob(os.path.join(data_dir(), "%s_*.csv" % kind)))
        if not files:
            print("No %s batches yet." % kind)
            return
        print("%s%s batches (newest last)%s" % (C["b"], kind, C["x"]))
        for b in files[-15:]:
            with open(b, newline="", encoding="utf-8-sig") as f:
                rows = list(csv.DictReader(f))
            stamp = os.path.basename(b)[len(kind) + 1:-4]
            if kind == "bridges":
                ok = sum(1 for r in rows if self._link_state(r)[0] == "ok")
                where = os.path.dirname(rows[0]["link"]) if rows else "-"
                print("  %s  %s links, %s still work   %s" % (stamp, T.count(len(rows)), T.count(ok), where))
            else:
                done = [r for r in rows if r["result"] in ("copied", "moved", "renamed", "already there", "kept")]
                where = os.path.dirname(rows[0]["destination"]) if rows else "-"
                print("  %s  %s items, %s   %s" % (stamp, T.count(len(done)), T.size(hs(sum(int(r["size_bytes"])
                                                                                          for r in done)), 0), where))
        if kind == "bridges":
            print(T.hint("Undo one:  unbridge %s   (removes only the links, never the originals)"
                         % os.path.basename(files[-1])[8:-4], "meta"))

    def do_collect(self, arg):
        r"""collect <mem [#s] | #s> [to <folder>] [move] [tree] [fast]   gather files and folders into one folder
                 collect mem to D:\Trip      copy every file in the basket (mem) into D:\Trip (made if missing)
                 collect 1-5,8 to D:\Trip    copy items (files or folders) from the last list
                 collect move mem to D:\Trip   move instead: typed MOVE phrase, 'restore' undoes it
                 collect mem                 no folder given: <drive>\_dsize_collected\<date_time>
                 tree   keep each item's original folder path under the destination (default: flat, side by side)
                 fast   check sizes only after copying (default: every copy is read back and its SHA-256 compared;
                        files from mem are also checked against the fingerprint taken when they were added)
                 collect                      list past batches
                 Nothing in the destination is ever overwritten: the same content already there is skipped
                 ("already there"), a different file with the same name arrives as 'name (2).ext'.
                 Checked first: free space, FAT32's 4 GB file limit, protected folders, a folder into itself."""
        if not arg.strip():
            return self._batches("collect")
        parsed = self._gather_args(arg, "collect")
        if parsed is None:
            return
        opts, src, dest = parsed
        if opts & set(LINK_KINDS):
            print(T.hint("Link types are for bridge, e.g.  bridge mem to D:\\View symlink"))
            return
        got = self._gather_source(src, "collect")
        if got is None:
            return
        rows, shas = got
        from_mem = self.pick_mem
        stamp = new_stamp("collect", "moves")
        if dest is None:
            dest = os.path.join(self._default_base(), "_dsize_collected", stamp)
        why = self._dest_problem(dest)
        if why:
            print("Refusing: %s." % why)
            return
        self._collect(rows, shas, dest, "move" if "move" in opts else "copy", "fast" in opts, self._layout_pick(opts),
                      stamp, from_mem)

    def _collect(self, rows, shas, dest, mode, fast, tpl, stamp, from_mem):
        """mode: copy | move | keep (1.14.1: copy, check, then the originals go to the Recycle Bin).
        tpl: layout template for the sub-folders under dest ('' = flat)."""
        move, keep = mode == "move", mode == "keep"
        verb = "Move" if move else "Keep" if keep else "Copy"
        labels = dict(getattr(self, "mem_label", {}) or {}) if from_mem else {}
        if move or keep:
            rows, bad = self._check(rows)
        else:
            bad, ok = [], []
            for r in rows:
                if not os.path.exists(lp(r[3])):
                    bad.append((r[3], "no longer there" + (" - mem trace looks for it" if from_mem else "")))
                else:
                    ok.append(r)
            rows = ok
        plan = []
        for t, sz, mt, p in rows:
            if t == "folder" and inside(dest, p):
                bad.append((p, "the destination is inside this folder - it would %s into itself" % verb.lower()))
                continue
            sub = layout_subfolder(tpl, t, p, mt, labels.get(p))
            target = os.path.join(dest, sub, os.path.basename(p.rstrip("\\/"))) if sub else \
                os.path.join(dest, os.path.basename(p.rstrip("\\/")))
            if same_path(target, p):
                bad.append((p, "already in %s" % dest))
                continue
            plan.append((t, sz, mt, p, target))
        fs = fs_name(dest) or ""
        if fs.upper().startswith("FAT"):
            keep = []
            for x in plan:
                if x[0] == "file" and x[1] > FAT_MAX:
                    bad.append((x[3], "%s - a %s drive can't hold a file over 4 GB" % (hs(x[1]), fs)))
                else:
                    keep.append(x)
            plan = keep
        total = sum(x[1] for x in plan)
        need = sum(x[1] for x in plan if not (move and same_volume(x[3], dest)))
        free = free_space(dest)
        if plan and free is not None and need * 1.01 > free:
            print("%s Not enough free space at %s: needs %s, %s free (%s short). Nothing was copied."
                  % (T.mark("warn"), dest, hs(need * 1.01), hs(free), hs(need * 1.01 - free)))
            return
        notes = ["Destination: %s%s" % (dest, "" if os.path.isdir(lp(dest)) else "  (new folder)"),
                 T.hint("Layout: %s   (this run: by type | by date | by source | flat | tree;  default: layout)"
                        % ("flat - everything side by side" if tpl == "" else layout_name(tpl)))]
        tags = {}
        if tpl:
            for t, sz, mt, p, target in plan:
                tags[p] = T.c("meta", "%s %s" % (T.g("arrow"), os.path.relpath(target, dest)))
        if fast:
            notes.append("fast: copies are checked by size only.")
        else:
            notes.append("Every copy is read back and checked against the original (SHA-256)%s."
                         % (", and mem files against their fingerprint" if from_mem else ""))
            if need > 10 * 1024 ** 3:
                notes.append("%sThat reads %s twice and can take a while; add  fast  to check sizes only.%s"
                             % (C["y"], hs(need), C["x"]))
        if fs.upper().startswith("FAT") and any(x[0] == "folder" for x in plan):
            notes.append("%s drive: a file over 4 GB inside a folder will fail and be reported." % fs)
        notes.append("Nothing at the destination is overwritten: same content is skipped, other files get 'name (2)'.")
        notes += getattr(self, "check_notes", []) if move or keep else []
        source = self.MEM_DESC if from_mem else getattr(self, "pick_desc", None)
        shown = [x[:4] for x in plan]
        self.keep_bin = set()
        if keep:
            phrase, warnings = "KEEP %d" % len(plan), []
            notes.append("Then each original whose copy checked out goes to the Recycle Bin (bin restore brings it"
                         " back). A failed copy leaves its original where it is.")
            notes.append("Space: twice until the Recycle Bin is emptied.")
            if from_mem:
                notes.append("mem then points at the kept copies (mem trace still shows where they came from).")
            nobin = []
            for x in plan:
                why = "this system has no Recycle Bin" if not IS_WIN else no_recycle_bin(x[3])
                if why:
                    nobin.append(x[3])
                    self.keep_bin.add(x[3])
            if nobin:
                warnings.append("%s on a drive without a Recycle Bin (%s): the original%s will be deleted PERMANENTLY"
                                " once %s copy is checked." % (_n_items(len(nobin), len(plan)),
                                                              "this system has no Recycle Bin" if not IS_WIN else
                                                              no_recycle_bin(nobin[0]), "" if len(nobin) == 1 else "s",
                                                              "its" if len(nobin) == 1 else "their"))
                phrase += " PERMANENTLY"
            ro = self._readonly_warning(len(plan), "removed after copying")
            if ro:
                warnings.append(ro)
                phrase += " READ-ONLY"
            sw = self._system_warning(shown, "Removing")
            if sw:
                warnings.append(sw)
            if self.cloud:
                warnings.append("%s in a cloud-synced folder (%s). Removing the original also removes it from the cloud"
                                " and from every device that syncs it." % (
                                    _n_items(len(self.cloud), len(plan)), ", ".join(sorted(set(s for _, s in self.cloud)))))
                phrase += " EVERYWHERE"
            if not self._confirm("Keep in %s (copy, check, then remove the originals):" % dest, shown, bad, phrase,
                                 notes, source, warnings, tags=tags):
                return
        elif move:
            notes.append("Undo later with:  restore %s" % stamp)
            phrase, warnings = "MOVE %d" % len(plan), []
            ro = self._readonly_warning(len(plan), "moved")
            if ro:
                warnings.append(ro)
                phrase += " READ-ONLY"
            sw = self._system_warning(shown, "Moving")
            if sw:
                warnings.append(sw)
            leaving = [(p, svc) for p, svc in self.cloud if cloud_service(dest) != svc]
            if leaving:
                warnings.append("%s in a cloud-synced folder (%s). Moving out removes it from the cloud and from"
                                " every device that syncs it." % (_n_items(len(leaving), len(plan)),
                                                                    ", ".join(sorted(set(s for _, s in leaving)))))
                phrase += " OUT OF THE CLOUD"
            if not self._confirm("Move into %s:" % dest, shown, bad, phrase, notes, source, warnings, tags=tags):
                return
        else:
            q = "Copy %d item%s (%s) to %s?" % (len(plan), "" if len(plan) == 1 else "s", hs(total), dest)
            if not self._confirm("Copy into %s:" % dest, shown, bad, None, notes, source, question=q, tags=tags):
                return
        try:
            os.makedirs(lp(dest), exist_ok=True)
        except OSError as ex:
            print("%s Could not make %s: %s" % (T.mark("error"), dest, ex))
            return
        self._collect_run(plan, shas, dest, move, fast, stamp, total, keep)

    def do_keep(self, arg):
        r"""keep <mem [#s|@label] | #s> [to <folder>] [by <rule> | flat]   keep the chosen items in one managed folder
                 Copies each item into the folder, reads every copy back and checks it (SHA-256), and only then sends
                 the original to the Recycle Bin. Type  KEEP n  to go ahead. A copy that fails leaves its original
                 where it is. mem then points at the kept copies; mem trace still shows where they came from.
                 keep mem @keep to D:\Managed     keep everything you labelled keep
                 keep 1-4 to D:\Managed by type   items from the last list, sorted into Images, Videos, Documents...
                 keep mem                         to the folder you kept into last time
                 flat (default) | by source | by type | by date | by year | by drive | by label | by {type}/{yyyy} | flat
                 Same safety as move and delete: protected folders refused, changed items left out, READ-ONLY and
                 cloud (EVERYWHERE) warnings, and PERMANENTLY where a drive has no Recycle Bin.
                 To move the originals instead of copy-then-remove:  collect move mem to <folder>"""
        if not arg.strip():
            last = load_settings().get("keep_to")
            print(T.hint("Say what to keep:  keep mem @keep to D:\\Managed  |  keep 1-4 to D:\\Managed by type"))
            if last:
                print(T.hint("Without  to  it goes to the folder used last time: %s" % last, "meta"))
            return
        parsed = self._gather_args(arg, "keep")
        if parsed is None:
            return
        opts, src, dest = parsed
        if opts & (set(LINK_KINDS) | {"move", "fast", "copy"}):
            print(T.hint("keep always copies and checks every byte before it removes an original. To move instead:"
                         "  collect move mem to <folder>"))
            return
        if dest is None:
            dest = load_settings().get("keep_to")
            if not dest:
                print(T.hint("Say where to keep them the first time:  keep %s to D:\\Managed   (remembered after that)"
                             % (src.strip() or "mem")))
                return
        got = self._gather_source(src, "keep")
        if got is None:
            return
        rows, shas = got
        from_mem = self.pick_mem
        why = self._dest_problem(dest)
        if why:
            print("Refusing: %s." % why)
            return
        stamp = new_stamp("collect", "moves")
        save_setting("keep_to", dest)
        self._collect(rows, shas, dest, "keep", False, self._layout_pick(opts), stamp, from_mem)

    def _collect_one(self, t, p, target, move, fast, expect, job):
        """Copy or move one item. Returns (result, final path, sha256 or '', note)."""
        os.makedirs(lp(os.path.dirname(target)), exist_ok=True)
        renamed = False
        if os.path.lexists(lp(target)):
            if t == "file" and os.path.isfile(lp(target)) and not is_link(target) and \
                    os.path.getsize(lp(target)) == os.path.getsize(lp(p)):
                digest = expect or full_hash(p)
                if full_hash(target) == digest:
                    job.add_bytes(os.path.getsize(lp(p)))
                    return "already there", target, digest, ("the original was left in place" if move else "")
            target = unique_path(os.path.dirname(target), os.path.basename(target))
            renamed = True
        if move and same_volume(p, os.path.dirname(target)):
            os.rename(lp(p), lp(target))
            job.add_bytes(os.path.getsize(lp(target)) if t == "file" else 0)
            return ("renamed" if renamed else "moved"), target, "", ""
        if t == "file":
            digest = copy_verified(p, target, fast, expect, job.add_bytes)
            note = ""
        else:
            done, failed, links = copy_folder_verified(p, target, fast, job.add_bytes,
                                                       lambda f: setattr(job, "name", os.path.basename(f)))
            digest = ""
            note = "%d file%s" % (len(done), "" if len(done) == 1 else "s") + (", %d links inside not copied" % links if links else "")
            if failed:
                raise CopyFailed("%d of %d files failed (first: %s - %s); what was copied is in %s%s"
                                 % (len(failed), len(failed) + len(done), failed[0][0], failed[0][1], target,
                                    "; the original was left in place" if move else ""))
        if move:
            left = remove_path(p)
            if left:
                return "copied", target, digest or "", "copied and checked, but the original could not be removed: %s" % left
            return ("renamed" if renamed else "moved"), target, digest or "", note
        return ("renamed" if renamed else "copied"), target, digest or "", note

    def _keep_original(self, t, p, sz, final, note):
        """1.14.1 keep: the copy at final checked out - remove the original. Returns (result, note)."""
        if "links inside not copied" in note:
            return "copied", note + "; the original was left in place because its links were not copied"
        perm = p in getattr(self, "keep_bin", ())
        hist_add("copy", p, final, t, sz, mt=hist_mtime(final))
        err = remove_path(p) if perm else recycle(p)
        log_action("keep-delete-permanent" if perm else "keep-recycle", sz, p, err or "ok (kept at %s)" % final)
        if not err:
            hist_add("perma" if perm else "recycle", p, "", t, sz)
        if err:
            return "copied", "copied and checked, but the original could not be removed: %s" % err
        self._forget(p, "keep", sz)
        self._mem_follow(p, final)
        return "kept", ("original deleted" if perm else "original in the Recycle Bin") + ("; " + note if note else "")

    def _collect_run(self, plan, shas, dest, move, fast, stamp, total, keep=False):
        manifest = os.path.join(data_dir(), "collect_%s.csv" % stamp)
        counts = collections.Counter()
        moved_rows, stopped, added = [], False, False
        job = Carry("moving" if move else "keeping" if keep else "collecting", len(plan), total)
        with open(manifest, "w", newline="", encoding="utf-8-sig") as mf:
            w = csv.writer(mf)
            w.writerow(["source", "destination", "size_bytes", "sha256", "result", "note"])
            job.start()
            try:
                for i, (t, sz, mt, p, target) in enumerate(plan, 1):
                    job.item(i, os.path.basename(p.rstrip("\\/")))
                    try:
                        res, final, digest, note = self._collect_one(t, p, target, move, fast, shas.get(p), job)
                    except (OSError, shutil.Error) as ex:
                        res, final, digest, note = "FAILED", target, "", str(ex) + busy_note(ex, p)
                    copied_res = res
                    if keep and res in ("copied", "renamed", "already there"):
                        res, note = self._keep_original(t, p, sz, final, note)
                    counts[res] += 1
                    if move and res in ("moved", "renamed"):
                        hist_add("move", p, final, t, sz)
                    elif move and res == "copied":
                        hist_add("copy", p, final, t, sz, mt=hist_mtime(final))
                    elif not move and not keep and res in ("copied", "renamed"):
                        hist_add("copy", p, final, t, sz, mt=hist_mtime(final))
                    w.writerow([p, final, sz, digest, res, note])
                    mf.flush()
                    log_action("collect-move" if move else "keep" if keep else "collect", sz, p, "%s -> %s%s" % (res, final,
                                                                                         " (%s)" % note if note else ""))
                    line = "  %s  %s %s %s%s" % (T.c("error" if res == "FAILED" else "ok", "%-13s" % res), p,
                                                 T.g("arrow"), final, T.c("meta", "  (%s)" % note) if note else "")
                    job.say(line)
                    if move and res in ("moved", "renamed"):       # the original is gone from its old place
                        moved_rows.append((p, final, sz, t))
                        self._forget(p, "move", sz)
                        self._mem_follow(p, final)
                    if (copied_res if keep else res) in ("copied", "moved", "renamed") and self._tree_add(t, final):
                        added = True
            except KeyboardInterrupt:
                stopped = True
            finally:
                job.close()
        if moved_rows:
            with open(os.path.join(data_dir(), "moves_%s.csv" % stamp), "w", newline="", encoding="utf-8-sig") as f:
                mw = csv.writer(f)
                mw.writerow(["original", "moved_to", "size_bytes", "type"])
                for p, final, sz, t in moved_rows:
                    mw.writerow([p, final, sz, t])
            prune_holding([p for p, final, sz, t in moved_rows])
        ok = counts["copied"] + counts["moved"] + counts["renamed"] + counts["already there"] + counts["kept"]
        parts = []
        if counts["kept"]:
            parts.append("%d kept (copied, checked, original removed)" % counts["kept"])
        if counts["copied"]:
            parts.append("%d copied%s" % (counts["copied"], "" if fast else " and verified"))
        if counts["moved"]:
            parts.append("%d moved" % counts["moved"])
        if counts["renamed"]:
            parts.append("%d arrived with a new name (2)" % counts["renamed"])
        if counts["already there"]:
            parts.append("%d already there" % counts["already there"])
        if counts["FAILED"]:
            parts.append("%d failed" % counts["FAILED"])
        state = "warn" if counts["FAILED"] or stopped else "done"
        if keep and counts["copied"]:
            state = "warn"
        print("%s %d of %d %s to %s   (%s)" % (T.mark(state), ok, len(plan), "moved" if move else "kept" if keep
                                             else "collected", dest,
                                             ", ".join(parts) or "nothing done"))
        if stopped:
            print("  Stopped with Ctrl+C: the half-written copy was removed; everything listed above is complete.")
        print("  %s" % T.c("meta", "List: %s" % manifest))
        if moved_rows:
            print("  " + T.hint("Undo the move with:  restore %s" % stamp))
        if keep and counts["kept"] and len(getattr(self, "keep_bin", ())) < len(plan):
            print("  " + T.hint("Changed your mind about one? bin lists the Recycle Bin;  bin restore <#>  puts it back."))
        if move or (keep and counts["kept"]):
            self._after()
        elif added and self.cache_file:
            save_cache(self.cache_file, self.top_node, self.sc, rotate=False)
            self.set_prompt()

    def complete_collect(self, text, line, begidx, endidx):
        """Tab after 'to': folders (a path, or names in the folder you are in); before it: mem and the options."""
        try:
            low = line[:endidx].lower()
            if " to " not in low:
                return [w + " " for w in ("mem", "to") + self.GATHER_OPTS if w.startswith(text.lower())]
            arg = line[low.rindex(" to ") + 4:endidx].lstrip().lstrip('"')
            if any(ch in arg for ch in ("\\", "/", ":")):
                cands = self._path_cands(arg)
            else:
                cands = [k + os.sep for k in self.cur.children]
            off = len(arg) - len(text)
            return sorted(set(c[off:] for c in cands if c.lower().startswith(arg.lower())), key=str.lower)[:200]
        except Exception:
            return []

    complete_bridge = complete_collect

    def _link_plan(self, t, p, forced, sym_ok, dest, dest_fs, dest_net):
        """(link kind or None, why the better kinds were not used)."""
        is_dir = t == "folder"
        fat = dest_fs.upper().startswith("FAT") or dest_fs.lower() == "exfat"
        order = [forced] if forced else (["symlink", "junction", "shortcut"] if is_dir else ["symlink", "hardlink", "shortcut"])
        why = []
        for k in order:
            if k == "symlink":
                if fat:
                    why.append("a %s drive can't hold symbolic links" % dest_fs)
                elif dest_net:
                    why.append("symbolic links on a network folder usually don't open")
                elif not sym_ok:
                    why.append("symbolic links need Developer Mode or admin")
                else:
                    return k, why
            elif k == "hardlink":
                if is_dir:
                    why.append("hard links are for files only")
                elif fat or dest_net or not same_volume(p, dest):
                    why.append("a hard link needs the same NTFS drive")
                else:
                    return k, why
            elif k == "junction":
                if not is_dir:
                    why.append("junctions are for folders only")
                elif not IS_WIN:
                    why.append("junctions exist only on Windows")
                elif fat or dest_net or on_network(p):
                    why.append("a junction needs local NTFS drives")
                else:
                    return k, why
            elif k == "shortcut":
                if not IS_WIN:
                    why.append("shortcuts (.lnk) exist only on Windows")
                else:
                    return k, why
        return None, why

    def do_bridge(self, arg):
        r"""bridge <mem [#s] | #s> [to <folder>] [symlink|hardlink|junction|shortcut]
                 make links in one folder that point at the originals - they show up there without using
                 more disk space. The originals are never opened for writing, renamed or deleted.
                 bridge mem to D:\View     link every basket file into D:\View (made if missing)
                 bridge 1-5 to D:\View     link items (files or folders) from the last list
                 bridge mem                no folder given: <drive>\_dsize_bridges\<date_time>
                 Auto order - files: symbolic link, then hard link (same NTFS drive), then shortcut (.lnk);
                 folders: symbolic link, then junction, then shortcut. Symbolic links need Developer Mode
                 (Settings > System > For developers) or 'admin'. Name a type to use only that one.
                 bridge                    list batches and how many links still work
                 unbridge <batch|last>     remove a batch's links again (never the originals)"""
        if not arg.strip():
            return self._batches("bridges")
        parsed = self._gather_args(arg, "bridge")
        if parsed is None:
            return
        if self.gather_layout is not None:
            print(T.hint("by / layout are for collect and keep - bridge puts its links side by side."))
            return
        opts, src, dest = parsed
        if opts & {"fast", "tree", "move"}:
            print("bridge only makes links; fast/tree/move are for collect.")
            return
        forced = [k for k in LINK_KINDS if k in opts]
        if len(forced) > 1:
            print("Pick one link type (or none for auto).")
            return
        forced = forced[0] if forced else None
        got = self._gather_source(src, "bridge")
        if got is None:
            return
        rows, _ = got
        from_mem = self.pick_mem
        stamp = new_stamp("bridges")
        if dest is None:
            dest = os.path.join(self._default_base(), "_dsize_bridges", stamp)
        why = self._dest_problem(dest)
        if why:
            print("Refusing: %s." % why)
            return
        bad, ok = [], []
        for t, sz, mt, p in rows:
            if not os.path.lexists(lp(p)):
                bad.append((p, "no longer there" + (" - mem trace looks for it" if from_mem else "")))
            elif t == "folder" and inside(dest, p):
                bad.append((p, "the destination is inside this folder - the link would loop"))
            elif same_path(os.path.dirname(p.rstrip("\\/")), dest):
                bad.append((p, "already in %s" % dest))
            else:
                ok.append(("folder" if os.path.isdir(lp(p)) else "file", sz, mt, p))
        made_dest = not os.path.isdir(lp(dest))
        try:
            os.makedirs(lp(dest), exist_ok=True)
        except OSError as ex:
            print("%s Could not make %s: %s" % (T.mark("error"), dest, ex))
            return
        dest_fs, dest_net = fs_name(dest) or "", on_network(dest)
        sym_ok = can_symlink(dest)
        plan, tags, taken, kinds, reasons = [], {}, set(), collections.Counter(), []
        for t, sz, mt, p in ok:
            kind, why = self._link_plan(t, p, forced, sym_ok, dest, dest_fs, dest_net)
            if kind is None:
                bad.append((p, "; ".join(why)))
                continue
            name = os.path.basename(p.rstrip("\\/")) + (".lnk" if kind == "shortcut" else "")
            link = unique_path(dest, name)
            n = 2
            while os.path.normcase(link) in taken:            # two items with the same name in one batch
                stem, ext = os.path.splitext(name)
                link = unique_path(dest, "%s (%d)%s" % (stem, n, ext))
                n += 1
            taken.add(os.path.normcase(link))
            plan.append((t, sz, mt, p, kind, link))
            kinds[kind] += 1
            tags[p] = T.c("meta", "%s %s %s" % (LINK_WORDS[kind], T.g("arrow"), os.path.basename(link)))
            reasons += why
        notes = ["Destination: %s" % dest,
                 "%d link%s: %s" % (len(plan), "" if len(plan) == 1 else "s", ", ".join(
                     "%d %s%s" % (kinds[k], LINK_WORDS[k], "" if kinds[k] == 1 else "s") for k in LINK_KINDS if kinds[k]))]
        if not sym_ok and not forced and plan and IS_WIN:
            notes.append("%sSymbolic links need Developer Mode (Settings > System > For developers) or admin. Using %s"
                         " instead.%s" % (C["y"], " and ".join(LINK_WORDS[k] + "s" for k in ("hardlink", "junction",
                                                                                           "shortcut") if kinds[k]),
                                          C["x"]))
        if dest_fs.upper().startswith("FAT") or dest_fs.lower() == "exfat" or dest_net:
            notes.append("%s allows shortcuts only." % ("A network folder" if dest_net else "A %s drive" % dest_fs))
        warnings = []
        if kinds["hardlink"]:
            warnings.append("Hard links are the same file under a second name, not a pointer: editing one edits both,"
                            " deleting the link frees nothing, and an app that saves by replacing the file leaves the"
                            " link on the old version. A scan counts each hard link at full size.")
        if not plan:
            self._confirm("Link into %s:" % dest, [], bad, None, notes)
            if made_dest:
                _rmdir_quiet(dest)
            return
        q = "Make %d link%s in %s?" % (len(plan), "" if len(plan) == 1 else "s", dest)
        shown = [x[:4] for x in plan]
        if not self._confirm("Link into %s:" % dest, shown, bad, None, notes,
                             self.MEM_DESC if from_mem else getattr(self, "pick_desc", None), warnings, question=q,
                             tags=tags):
            if made_dest:
                _rmdir_quiet(dest)
            return
        fallback = ""
        if not sym_ok and not forced and IS_WIN and any(k != "symlink" for k in kinds):
            fallback = "Not as symbolic links: they need Developer Mode (Settings > System > For developers) or admin."
        self._bridge_run(plan, dest, stamp, fallback)

    def _bridge_run(self, plan, dest, stamp, fallback=""):
        manifest = os.path.join(data_dir(), "bridges_%s.csv" % stamp)
        done, failed, counts = [], [], collections.Counter()
        src = os.path.dirname(plan[0][3].rstrip("\\/"))
        job = Planks(len(plan), src, dest).start()
        lnk = []
        try:
            for i, (t, sz, mt, p, kind, link) in enumerate(plan, 1):
                if kind == "shortcut":
                    lnk.append((t, sz, p, link))
                    continue
                try:
                    make_link(kind, p, link, t == "folder")
                    done.append((link, p, kind, sz))
                except (OSError, NotImplementedError) as ex:
                    failed.append((p, str(ex)))
                job.step(i - len(lnk))
            if lnk:
                job.say("  %s" % T.c("meta", "making %d shortcut%s ..." % (len(lnk), "" if len(lnk) == 1 else "s")))
                res = make_shortcuts([(p, link) for t, sz, p, link in lnk])
                for t, sz, p, link in lnk:
                    if res.get(link):
                        failed.append((p, res[link]))
                    else:
                        done.append((link, p, "shortcut", sz))
                job.step(len(plan))
        except KeyboardInterrupt:
            job.say("  (stopped with Ctrl+C - the links made so far are listed)")
        finally:
            job.close()
        with open(manifest, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["link", "target", "type", "file_id", "size_bytes"])
            for link, p, kind, sz in done:
                fid = ""
                if kind == "hardlink":
                    try:
                        fid = os.stat(lp(link)).st_ino
                    except OSError:
                        pass
                w.writerow([link, p, kind, fid, sz])
                counts[kind] += 1
                log_action("bridge", 0, link, "%s -> %s" % (kind, p))
                hist_add("link", p, link, "", 0, kind=kind)
        for p, err in failed:
            log_action("bridge", 0, p, "FAILED %s" % err)
            print("  %sFAILED%s %s - %s" % (C["r"], C["x"], p, err))
        kinds = ", ".join("%d %s" % (counts[k], LINK_WORDS[k].split()[0] if k in ("symlink", "hardlink") else
                                     LINK_WORDS[k] + ("s" if counts[k] != 1 else "")) for k in LINK_KINDS if counts[k])
        print("%s %d link%s built to %s   (%s)" % (T.mark("warn" if failed or fallback else "done"), len(done),
                                                 "" if len(done) == 1 else "s", dest, kinds or "none"))
        if fallback and done:
            print("  %s" % fallback)
        if failed:
            print("  %d could not be made (listed above)." % len(failed))
        print("  %s   %s" % (T.c("meta", "List: %s" % manifest), T.hint("Undo:  unbridge %s" % stamp)))

    def _link_state(self, r):
        """('ok' | 'broken' | 'gone' | 'other', why) for one row of a bridges csv."""
        link, target, kind = r["link"], r["target"], r["type"]
        if not os.path.lexists(lp(link)):
            return "gone", "the link is not there any more"
        if kind in ("symlink", "junction"):
            if not is_link(link):
                return "other", "something else has this name now - left alone"
            if not same_path(link_target(link) or "", target):
                return "other", "this link now points somewhere else - left alone"
            return ("ok" if os.path.exists(lp(target)) else "broken"), "the original is gone"
        if kind == "hardlink":
            try:
                st = os.stat(lp(link))
            except OSError as ex:
                return "other", str(ex)
            if is_link(link) or str(st.st_ino) != str(r.get("file_id") or ""):
                return "other", "a different file has this name now - left alone"
            if st.st_nlink <= 1:
                return "only", "the original was deleted, so this hard link is now the only copy - left alone"
            return "ok", ""
        if kind == "shortcut":
            if not link.lower().endswith(".lnk") or not os.path.isfile(lp(link)):
                return "other", "not a shortcut file - left alone"
            return ("ok" if os.path.exists(lp(target)) else "broken"), "the original is gone"
        return "other", "unknown link type"

    def do_unbridge(self, arg):
        """unbridge <batch|last>   remove the links a bridge made (bridge lists the batches). Only entries that are
                 still the link dsize made are removed; originals are never touched. A hard link whose original
                 was deleted since is now the only copy, so it stays."""
        name = arg.strip()
        files = sorted(glob.glob(os.path.join(data_dir(), "bridges_*.csv")))
        if not name:
            return self._batches("bridges")
        fn = files[-1] if name == "last" and files else os.path.join(data_dir(), "bridges_%s.csv" % name)
        if not os.path.exists(fn):
            print("No bridge batch '%s'. Type bridge to list them." % name)
            return
        with open(fn, newline="", encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        items, bad, rmap = [], [], {}
        for r in rows:
            state, why = self._link_state(r)
            if state in ("ok", "broken"):
                items.append(("link", 0, None, r["link"]))
                rmap[r["link"]] = r
            elif state != "gone":
                bad.append((r["link"], why))
        tags = dict((p, T.c("meta", "%s %s %s" % (LINK_WORDS.get(rmap[p]["type"], "?"), T.g("arrow"), rmap[p]["target"])))
                    for _, _, _, p in items)
        q = "Remove %d link%s? (the originals stay)" % (len(items), "" if len(items) == 1 else "s")
        if not self._confirm("Remove these links:", items, bad, None, question=q, tags=tags):
            return
        done = 0
        for _, _, _, p in items:
            err = remove_path(p)
            log_action("unbridge", 0, p, err or "ok")
            if not err:
                hist_add("unlink", rmap.get(p, {}).get("target", ""), p, "", 0, kind=rmap.get(p, {}).get("type", ""))
            if err:
                print("  %sFAILED%s %s - %s" % (C["r"], C["x"], p, str(err) + busy_note(err, p)))
            else:
                done += 1
        folders = set(os.path.dirname(p) for _, _, _, p in items)
        for d in folders:
            if os.path.basename(os.path.dirname(d)) == "_dsize_bridges":
                _rmdir_quiet(d)
        print("%s %d of %d links removed. The originals were not touched." % (T.mark("done"), done, len(items)))

    # --- 1.14: Recycle Bin viewer ---
    BIN_DESC = "bin (Recycle Bin)"

    def do_bin(self, arg):
        r"""bin [C:] [words] [n|all]   the Recycle Bin: every item you deleted, newest first, numbered
                 with its size, when it was deleted and where it came from (default: the 50 newest;
                 C: only that drive; words: only items whose original path contains them)
                 bin restore <#s|all> [to <folder>]   put items back. Nothing is overwritten: if something
                         now has that name, the item comes back as 'name (2)'. A missing folder is made again.
                 bin delete <#s|all>    delete those items for good (typed PERMANENTLY DELETE phrase)
                 bin flush [C:]         empty the Recycle Bin (all drives, or one): shows how many items and how
                                        much space first, then needs the typed EMPTY BIN phrase
                 Works with limit, goto and print like every list. Only your own Recycle Bin is shown."""
        words = arg.split()
        sub = words[0].lower() if words else ""
        if not IS_WIN and not getattr(self, "_bin_test", False):
            print("The Recycle Bin viewer is for Windows (dsize reads Windows' own Recycle Bin records).")
            return
        if sub in ("restore", "undelete", "back", "flush", "empty", "clear", "delete", "purge", "del") and self._limit:
            print("limit only works on lists; run  bin  (with limit if you like), then  bin %s <#s>." % sub)
            return
        if sub in ("restore", "undelete", "back"):
            return self._bin_restore(" ".join(words[1:]))
        if sub in ("delete", "purge", "del"):
            return self._bin_delete(" ".join(words[1:]))
        if sub in ("flush", "empty", "clear"):
            return self._bin_flush(" ".join(words[1:]))
        return self._bin_list(words)

    def _bin_items(self, drive=None):
        items, odd = read_bin(self._bin_folders())
        if drive:
            items = [it for it in items if os.path.normcase(it.drive).startswith(os.path.normcase(drive))]
        return items, odd

    def _bin_folders(self):
        return bin_folders()

    @staticmethod
    def _bin_drive(words):
        """Pull a drive (C: / C:\\) out of the words. Returns (drive root or None, other words)."""
        drive, rest = None, []
        for w in words:
            if re.match(r"^[A-Za-z]:\\?$", w):
                drive = w[0].upper() + ":\\"
            else:
                rest.append(w)
        return drive, rest

    def _bin_list(self, words):
        drive, words = self._bin_drive(words)
        n, terms = 50, []
        for w in words:
            if w.isdigit():
                n = int(w)
            elif w.lower() == "all":
                n = 10 ** 9
            else:
                terms.append(w.lower())
        items, odd = self._bin_items(drive)
        if terms:
            items = [it for it in items if all(t in it.orig.lower() for t in terms)]
        where = drive or "all drives"
        if not items:
            print("%s The Recycle Bin is empty%s (%s)." % (T.mark("done"), " for those words" if terms else "", where))
            self.bin_map = {}
            return
        total = sum(it.size for it in items)
        print("%sRecycle Bin%s  %s  %s in %s item%s  (%s, newest first)" % (
            C["b"], C["x"], T.g("dot"), T.c("value", hs(total)), T.count(len(items)), "" if len(items) == 1 else "s",
            where))
        print("%s   #  %-10s  %-16s  %-6s  Original place%s" % (C["b"], "Size", "Deleted", "Type", C["x"]))
        rows, self.bin_map = [], {}
        shown = items[:self._cap(n)]
        for it in items:
            row = ("folder" if it.is_dir else "file", it.size, it.deleted, it.orig)
            rows.append(row)
            self.bin_map[(os.path.normcase(it.orig), round(it.deleted or 0, 3))] = it
        for i, it in enumerate(shown, 1):
            when = time.strftime("%Y-%m-%d %H:%M", time.localtime(it.deleted)) if it.deleted else "?"
            gone = "" if os.path.isdir(lp(os.path.dirname(it.orig))) else "  " + T.c("meta", "(its folder is gone too)")
            print("%s  %s  %s  %-6s  %s%s" % (T.num(i, 4), T.size(hs(it.size)), T.date(when), rows[i - 1][0],
                                             it.orig, gone))
        if len(shown) < len(items):
            print(T.hint("  ... %d more (bin all shows them all, or bin <words> to narrow it down)" % (len(items) - len(shown))))
        if odd:
            print("  %s" % T.c("meta", "%d entr%s without a readable record or data left out." % (odd, "y" if odd == 1 else "ies")))
        self.remember(self.BIN_DESC, rows)
        print(T.hint("Next: bin restore 1 | bin restore 1-3 to D:\\Restored | bin delete 2 | bin flush"))

    def _bin_pick(self, text, verb):
        """Bin items from the bin list on screen. None = message printed."""
        desc, rows = self.last_rows
        if not (desc or "").startswith(self.BIN_DESC) or not rows:
            print(T.hint("List the Recycle Bin first with  bin , then e.g.  bin %s 1 3 5-7" % verb))
            return None
        if not text.strip():
            print(T.hint("Say which: e.g.  bin %s 1  or  bin %s 2-5  or  bin %s all" % (verb, verb, verb)))
            return None
        out, fresh = [], None
        for i in parse_sel(text, len(rows)):
            r = rows[i]
            key = (os.path.normcase(r[3]), round(r[2] or 0, 3))
            it = getattr(self, "bin_map", {}).get(key)
            if it is None:                 # e.g. an older bin list brought back with goto: read the bin again
                if fresh is None:
                    fresh = dict((x.key(), x) for x in self._bin_items()[0])
                it = fresh.get(key)
            if it is None:
                print("  %s %s is no longer in the Recycle Bin (restored or emptied since)." % (T.mark("warn"), r[3]))
            else:
                out.append(it)
        return out

    def _bin_forget(self, it):
        if inside(it.data, self.top_node.path()):
            self._forget(it.data, "bin", it.size)

    def _bin_changed(self):
        """After a restore, delete or flush: the list on screen is out of date; the tree follows where it can."""
        self.gen += 1
        self.last_rows = (None, [])
        self.last_list = []
        self.bin_map = {}
        if self.cache_file:
            save_cache(self.cache_file, self.top_node, self.sc, rotate=False)
        self.set_prompt()

    def _bin_restore(self, text):
        dest = None
        low = " %s " % text.lower()
        if " to " in low:
            i = low.index(" to ")
            full = " %s " % text
            text, dest = full[:i].strip(), full[i + 4:].strip().strip('"')
            if not dest:
                print(T.hint("Say where to:  bin restore 1 to D:\\Restored"))
                return
            dest = norm_root(dest if os.path.isabs(dest) or dest[1:2] == ":" else os.path.join(self.cur.path(), dest))
            why = self._dest_problem(dest)
            if why:
                print("Refusing: %s." % why)
                return
        items = self._bin_pick(text, "restore")
        if items is None:
            return
        plan, bad, tags, taken = [], [], {}, set()
        for it in items:
            if not os.path.lexists(lp(it.data)):
                bad.append((it.orig, "no longer in the Recycle Bin"))
                continue
            folder = dest or os.path.dirname(it.orig)
            name = os.path.basename(it.orig.rstrip("\\/"))
            target = os.path.join(folder, name)
            note = []
            if os.path.lexists(lp(target)) or os.path.normcase(target) in taken:
                target = unique_path(folder, name)
                while os.path.normcase(target) in taken:
                    stem, ext = os.path.splitext(name)
                    target = unique_path(folder, "%s (%d)%s" % (stem, len(taken) + 2, ext))
                note.append("comes back as %s (something has that name now)" % os.path.basename(target))
            if not os.path.isdir(lp(folder)):
                note.append("its folder is made again")
            if dest:
                note.append("into %s" % folder)
            taken.add(os.path.normcase(target))
            plan.append((it, target))
            if note:
                tags[it.orig] = T.c("meta", "- " + "; ".join(note))
        shown = [("folder" if it.is_dir else "file", it.size, it.deleted, it.orig) for it, _ in plan]
        q = "Restore %d item%s (%s)?" % (len(plan), "" if len(plan) == 1 else "s", hs(sum(it.size for it, _ in plan)))
        if not self._confirm("Put back from the Recycle Bin:", shown, bad, None, ["Nothing is overwritten."],
                             self.BIN_DESC, question=q, tags=tags):
            return
        done = 0
        for it, target in plan:
            try:
                os.makedirs(lp(os.path.dirname(target)), exist_ok=True)
                if os.path.lexists(lp(target)):
                    raise OSError("something appeared at %s - left in the Recycle Bin" % target)
                if same_volume(it.data, os.path.dirname(target)):
                    os.rename(lp(it.data), lp(target))
                else:
                    shutil.move(lp(it.data), lp(target))
                try:
                    os.remove(lp(it.info))
                except OSError:
                    pass
                err = None
            except (OSError, shutil.Error) as ex:
                err = str(ex)
            log_action("bin-restore", it.size, it.orig, err or "-> %s" % target)
            if not err:
                hist_add("binrestore", it.orig, target, "folder" if it.is_dir else "file", it.size, mt=hist_mtime(target))
            if err:
                print("  %sFAILED%s %s - %s" % (C["r"], C["x"], it.orig, err))
                continue
            done += 1
            print("  %s  %s" % (T.c("ok", "restored"), target))
            self._bin_forget(it)
            self._tree_add("folder" if it.is_dir else "file", target)
        print("%s %d of %d restored." % (T.mark("done" if done == len(plan) else "warn"), done, len(plan)))
        self._bin_changed()

    def _bin_remove(self, items):
        done = 0
        for it in items:
            err = remove_path(it.data)
            if not err:
                try:
                    os.remove(lp(it.info))
                except OSError:
                    pass
            log_action("bin-delete", it.size, it.orig, err or "ok")
            if not err:
                hist_add("binperma", it.orig, "", "folder" if it.is_dir else "file", it.size)
            if err:
                print("  %sFAILED%s %s - %s" % (C["r"], C["x"], it.orig, err))
            else:
                done += 1
                self._bin_forget(it)
        return done

    def _bin_delete(self, text):
        items = self._bin_pick(text, "delete")
        if items is None:
            return
        items = [it for it in items if os.path.lexists(lp(it.data))]
        shown = [("folder" if it.is_dir else "file", it.size, it.deleted, it.orig) for it in items]
        if not self._confirm("Delete for good (out of the Recycle Bin, cannot be undone):", shown, [],
                             "PERMANENTLY DELETE %d" % len(items), source=self.BIN_DESC):
            return
        done = self._bin_remove(items)
        print("%s %d of %d deleted for good, %s freed." % (T.mark("done" if done == len(items) else "warn"), done,
                                                         len(items), hs(sum(it.size for it in items))))
        self._bin_changed()

    def _bin_flush(self, text):
        drive, rest = self._bin_drive(text.split())
        if rest:
            print(T.hint("Use:  bin flush  (every drive)  or  bin flush C:"))
            return
        items, odd = self._bin_items(drive)
        if not items:
            print("%s The Recycle Bin is already empty (%s)." % (T.mark("done"), drive or "all drives"))
            return
        print("%sEmpty the Recycle Bin%s (%s):" % (C["b"], C["x"], drive or "all drives"))
        per = collections.OrderedDict()
        for it in items:
            c = per.setdefault(it.drive, [0, 0])
            c[0] += 1
            c[1] += it.size
        for d, (n, sz) in per.items():
            print("  %s  %s in %s item%s" % (d, T.size(hs(sz)), T.count(n), "" if n == 1 else "s"))
        total = sum(it.size for it in items)
        print("%sTotal: %s items, %s%s - deleted for good, they cannot be restored afterwards."
              % (C["b"], "{:,}".format(len(items)), hs(total), C["x"]))
        phrase = "EMPTY BIN %d" % len(items)
        try:
            ans = input("%sType  %s  to go ahead (anything else cancels): %s" % (C["danger"], phrase, C["x"]))
        except (EOFError, KeyboardInterrupt):
            ans = ""
        if ans.strip() != phrase:
            print("Cancelled - nothing was changed.")
            return
        done = 0
        for d in per:
            err = empty_bin_drive(d) if IS_WIN else "not Windows"
            left = [it for it in items if it.drive == d and os.path.lexists(lp(it.data))]
            if err or left:                    # Windows' own call failed or left items: remove them one by one
                done += self._bin_remove(left)
            for it in items:
                if it.drive == d and not os.path.lexists(lp(it.data)):
                    self._bin_forget(it)
            log_action("bin-flush", sum(it.size for it in items if it.drive == d), d, err or "ok")
            hist_add("binperma", d, "", "", sum(it.size for it in items if it.drive == d), what="Recycle Bin emptied")
        still = [it for it in items if os.path.lexists(lp(it.data))]
        print("%s Recycle Bin emptied: %s items, %s freed.%s" % (
            T.mark("warn" if still else "done"), "{:,}".format(len(items) - len(still)),
            hs(sum(it.size for it in items if it not in still)),
            "  %d could not be removed (in use?)." % len(still) if still else ""))
        self._bin_changed()

    # --- 1.13: mkdir and rename ---
    def do_mkdir(self, arg):
        r"""mkdir <name|path>   make a new folder in the folder you are in (or at a full path; missing folders on
                 the way are made too). Refuses names Windows can't use and protected places."""
        text = arg.strip().strip('"')
        if not text:
            print(T.hint("Say the name:  mkdir Trip 2024   or   mkdir \"D:\\Sorted\\Trip\""))
            return
        p = norm_root(text if os.path.isabs(text) or text[1:2] == ":" else os.path.join(self.cur.path(), text))
        if os.path.lexists(lp(p)):
            print("%s already exists." % p)
            return
        par = existing_parent(p)
        for part in os.path.relpath(p, par).split(os.sep):
            why = name_problem(part)
            if why:
                print("Can't use the name '%s': %s." % (part, why))
                return
        why = protected_reason(p)
        if why and why != "drive root":
            print("Refusing to make a folder in a protected place (%s)." % why)
            return
        made, d = [], p
        while d and not os.path.lexists(lp(d)) and os.path.dirname(d) != d:
            made.insert(0, d)
            d = os.path.dirname(d)
        try:
            os.makedirs(lp(p))
        except OSError as ex:
            print("%s Could not make %s: %s" % (T.mark("error"), p, ex))
            return
        log_action("mkdir", 0, p, "ok")
        for d in made:
            hist_add("mkdir", "", d, "folder")
        self._tree_node_for(p)
        print("%s made folder %s" % (T.mark("done"), p))
        here = same_path(os.path.dirname(p), self.cur.path())
        print(T.hint("Next: %s | mem paste copies the basket into it | collect mem to \"%s\""
                     % ("cd %s" % os.path.basename(p) if here else "cd \"%s\"" % p, p)))
        if self.cache_file:
            save_cache(self.cache_file, self.top_node, self.sc, rotate=False)

    do_md = do_mkdir

    def _repath(self, old, new):
        """After a rename: every remembered path at or under old now starts with new (lists, file index, mem)."""
        o = os.path.normpath(old).rstrip("\\/")

        def fix(p):
            if not inside(p, old):
                return p
            rest = os.path.normpath(p)[len(o):].lstrip("\\/")
            return os.path.join(new, rest) if rest else new
        for attr in ("big", "media", "docs"):
            lst = getattr(self.sc, attr, None)
            if lst:
                setattr(self.sc, attr, [tuple(b[:2]) + (fix(b[2]),) + tuple(b[3:]) for b in lst])
        desc, rows = self.last_rows
        if rows:
            self.last_rows = (desc, [(t, sz, mt, fix(p)) for t, sz, mt, p in rows])
        self._mem_follow(old, new, quiet=False)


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
        kept = []
        job = Job("reading", total=len(rows)).start()
        try:
            for i, b in enumerate(rows, 1):
                job.set(i, os.path.basename(b[2]), "%d match" % len(kept))
                if meta_matches(self._meta_for(b[2]), filters):
                    kept.append(b)
        except KeyboardInterrupt:
            job.close()
            print("  %s %sStopped early - results are partial.%s" % (T.mark("warn"), C["y"], C["x"]))
        finally:
            job.close()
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
                 text files fully, old .doc/.xls/.ppt mostly, and PDFs with a text layer (also protected PDFs
                 that open without a password). Scanned PDFs are only pictures of text: dsize names them
                 under the results, together with any other file it could not search inside.
                 Then: open <#>, show <#>, print, mem add, move, delete."""
        sc = self.sc
        if not hasattr(sc, "docs"):
            print(T.hint("This scan was made by an older dsize. Type  rescan  to build the document list."))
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
            hits = []
            job = Job("searching", total=len(rows)).start()
            try:
                for i, b in enumerate(rows, 1):
                    job.set(i, os.path.basename(b[2]), "%d found" % len(hits))
                    text, why = doc_text(b[2], b[0])
                    if text is None:
                        unread.append((b[2], why))
                        continue
                    low, first = text.lower(), terms[0]
                    found = all(t in low for t in terms)
                    if not found and b[2].lower().endswith(".pdf"):
                        # PDFs often split words into pieces ("Tues day"): also try with all spaces removed
                        squashed = re.sub(r"\s+", "", low)
                        if all(re.sub(r"\s+", "", t) in squashed for t in terms):
                            found, text, low = True, re.sub(r"\s+", "", text), squashed
                            first = re.sub(r"\s+", "", first)
                    if found:
                        hits.append(b)
                        j = max(low.find(first), 0)
                        snip = text[max(0, j - 50): j + len(first) + 60]
                        snippets[b[2]] = re.sub(r"\s+", " ", "".join(c if c.isprintable() else " " for c in snip)).strip()
            except KeyboardInterrupt:
                stopped = True
            finally:
                job.close()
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
        shown = rows[:self._cap(n)]
        for i, (sz, mt, p) in enumerate(shown, 1):
            print("%s  %s%-5s%s %s %s  %s" % (self._rn(i, p, 4), C["c"], doc_kind(p), C["x"], T.size(hs(sz)), T.date(fd(mt)), p))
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
            print("%s      Could not search inside %d file(s), so a match there would be missed:%s"
                  % (C["y"], len(unread), C["x"]))
            if len(unread) <= 15:
                for p, why in unread:
                    print("%s        %s  %s- %s%s" % (C["y"], p, C["d"], why, C["x"]))
            else:
                kinds_u = {}
                for p, why in unread:
                    kinds_u[why] = kinds_u.get(why, 0) + 1
                for w, c in sorted(kinds_u.items(), key=lambda kv: -kv[1]):
                    print("%s        %d x %s%s" % (C["y"], c, w, C["x"]))
                print("%s        (docs pdf contains ... with fewer files lists them by name)%s" % (C["d"], C["x"]))
        if not rows and not hidden:
            print("  No documents %s here." % ("contain %s" % " + ".join('"%s"' % t for t in terms) if terms else "match"))
        if shown:
            self.remember("docs %s in %s" % (arg.strip() or "all", self.cur.path()), [("file", a, b, c) for a, b, c in shown])
            print(T.hint("Next: open 1  |  show 1  |  print  |  mem add 1  |  move/delete"))

    def _items(self, arg, verb):
        rows = self._pick(arg, verb)
        if rows is None:
            return None
        missing = [r for r in rows if not os.path.exists(lp(r[3]))]
        for r in missing:
            print("  %s no longer exists" % r[3])
        return [r for r in rows if r not in missing]

    # --- open / show (1.11: any numbered list, or a path) ---
    SEL_RE = re.compile(r"^(\d+(-\d+)?|all)([\s,]+(\d+(-\d+)?|all))*$", re.I)

    def _targets(self, arg, verb):
        """[(number or None, type, path)] from numbers in the last list, or one path typed in. None = nothing."""
        text = arg.strip().strip('"')
        m = self._mem_word(text)
        if m is not None:                # 1.13: open mem 2, show mem
            rows = self._mem_rows(m)
            if rows is None:
                return None
            return [(i + 1, r[0], r[3]) for i, r in zip(self.mem_idx, rows)]
        if self._rv_word(text) is not None:      # 1.16.2: open review *5 (up to the usual limits)
            rows = self._pick(text, verb)
            return [(i, r[0], r[3]) for i, r in enumerate(rows, 1)] if rows else None
        if self.SEL_RE.match(text) and not os.path.exists(text):
            desc, rows = self.last_rows
            if (desc or "").startswith(self.BIN_DESC):
                print(T.hint("Items in the Recycle Bin can't be opened there - put them back first:  bin restore %s"
                             % text))
                return None
            if not rows:
                print("No list yet. List items first (ls, top, old, find, hogs, media, docs, match, diff...),"
                      " then e.g.  %s 3   - or give a path:  %s \"D:\\x\\file.pdf\"" % (verb, verb))
                return None
            try:
                idx = parse_sel(text, len(rows))
            except ValueError as ex:
                print("%s (the last list is %s, %d items)." % (str(ex).capitalize(), desc, len(rows)))
                return None
            return [(i + 1, rows[i][0], rows[i][3]) for i in idx]
        p = self._abs_path(text)
        return [(None, "folder" if os.path.isdir(lp(p)) else "file", p)]

    @staticmethod
    def _gone(num, p):
        if num:
            print("  %s item %d is no longer there: %s%s  (moved or deleted since the list was made)%s"
                  % (T.mark("warn"), num, p, C["d"], C["x"]))
        else:
            print("  %s not found: %s" % (T.mark("warn"), p))

    def do_open(self, arg):
        """open [#s|path]  open item # from the last list (top, find, old, hogs, media, docs, match, ls...):
                 a file opens in its default app, a folder opens in Explorer.
                 No number: open the current folder in Explorer.  See also: show"""
        if not arg.strip():
            print("  opening %s in Explorer" % self.cur.path())
            err = launch(self.cur.path())
            if err:
                print("  " + err)
            return
        items = self._targets(arg, "open")
        if not items:
            return
        if len(items) > 5:
            print("That would open %d windows - pick up to 5, or use 'play' for a playlist." % len(items))
            return
        for num, t, p in items:
            if not os.path.exists(lp(p)):
                self._gone(num, p)
                parent = os.path.dirname(p.rstrip("\\/"))
                if num and parent and os.path.isdir(lp(parent)):
                    print(T.hint("     Its folder is still there:  show %d  opens it." % num))
                continue
            if os.path.isdir(lp(p)):
                print("  opening folder %s in Explorer" % p)
                err = launch(p)
                if err:
                    print("  " + err)
                continue
            if os.path.splitext(p)[1].lower() in RUNNABLE:
                print(T.hint("  Not opening %s - it would run a program. Use  show %s  to see it in Explorer."
                      % (p, num or '"%s"' % p)))
                continue
            self._launch(p)

    def do_show(self, arg):
        """show [#s|path]  open Explorer on the folder of item # from the last list, with the item selected.
                 Works for files and folders from any numbered list. No number: the current folder."""
        if not arg.strip():
            return self.do_open("")
        items = self._targets(arg, "show")
        if not items:
            return
        if len(items) > 5:
            print("That would open %d Explorer windows - pick up to 5." % len(items))
            return
        for num, t, p in items:
            if not os.path.exists(lp(p)):
                self._gone(num, p)
                parent = os.path.dirname(p.rstrip("\\/"))
                if parent and os.path.isdir(lp(parent)):
                    print("     opening the folder it was in: %s" % parent)
                    err = launch(parent)
                    if err:
                        print("  " + err)
                else:
                    print("     Its folder is gone too.")
                continue
            if os.path.isdir(lp(p)):
                print("  showing folder %s (selected in the folder above it; open %s goes inside)"
                      % (p, num or '"%s"' % p))
            else:
                print("  showing %s" % p)
            err = explorer_select(p)
            if err:
                print("  " + err)

    # --- 1.12: find and clean ---
    def _scope_words(self, words, default="here"):
        """Split 'in' words off: returns (scope Node or None, remaining words). Scope words: here, all, a list
        number after 'in', or a folder path after 'in'."""
        rest, scope_txt = list(words), default
        low = [w.lower() for w in rest]
        if "in" in low:
            i = len(low) - 1 - low[::-1].index("in")
            scope_txt = " ".join(rest[i + 1:]) or default
            rest = rest[:i]
        else:
            for w in ("here", "all", "everything", "scan"):
                if w in low:
                    scope_txt = w
                    rest = [x for x in rest if x.lower() != w]
                    break
        node = self._scope(scope_txt)
        if node is None and (os.path.isabs(scope_txt.strip('"')) or scope_txt[1:2] == ":"):
            print(T.hint("  To search there, scan it first: type the path on its own (or  drive <path>)."))
        return node, rest

    @staticmethod
    def _walk_nodes(top):
        """Every folder under top (not top itself), parents before children."""
        stack = list(top.children.values())
        while stack:
            n = stack.pop()
            yield n
            stack.extend(n.children.values())

    def do_scour(self, arg):
        """scour <words> [exact] [n] [by name|by path] [in here|<#>|<folder>]   find FOLDERS by name (1.12)
                 scour tax          folder names containing "tax" (any case), across the whole scan
                 scour tax 2023     names containing both words, any order
                 scour "old photos" that exact phrase       scour *backup*  /  scour proj?   wildcards
                 scour tax exact    the whole name is "tax"        scour tax 200   show up to 200 (default 50)
                 scour tax in here  only under the folder you are in (also: in 3, in D:\\Work)
                 Results are numbered: cd 3 (or just 3) goes there, show 3, open 3, print, move/delete."""
        phrases = [p.lower() for p in re.findall(r'"([^"]+)"', arg)]
        rest = re.sub(r'"[^"]*"', " ", arg).split()
        scope, rest = self._scope_words(rest, "all")
        if scope is None:
            return
        exact, limit, order, words = False, 50, "size", []
        i = 0
        while i < len(rest):
            w, wl = rest[i], rest[i].lower()
            if wl == "exact":
                exact = True
            elif wl == "by" and i + 1 < len(rest) and rest[i + 1].lower() in ("name", "path", "size"):
                order = rest[i + 1].lower()
                i += 1
            elif w.isdigit() and len(w) <= 3 and words and i == len(rest) - 1:
                limit = max(1, int(w))          # scour tax 200: how many to show (4 digits, like 2023, is a word)
            else:
                words.append(wl)
            i += 1
        terms = words + phrases
        if not terms:
            print(T.hint('Say what to look for, e.g.  scour tax   scour "old photos"   scour *backup*'))
            return
        whole = " ".join(terms)

        def hit(name):
            nl = name.lower()
            if exact:
                return nl == whole
            for t in terms:
                if any(ch in t for ch in "*?["):
                    if not fnmatch.fnmatch(nl, t):
                        return False
                elif t not in nl:
                    return False
            return True
        checked, found = 0, []
        for n in self._walk_nodes(scope):
            checked += 1
            if hit(n.name):
                found.append(n)
        key = {"size": lambda n: (-n.size, n.path().lower()), "name": lambda n: (n.name.lower(), n.path().lower()),
               "path": lambda n: n.path().lower()}[order]
        found.sort(key=key)
        what = '"%s"%s' % (whole, " (whole name)" if exact else "")
        dot = " %s " % T.g("dot")
        if not found:
            print("  %s no folder names match %s in %s%s%s folders checked" % (
                T.mark("warn"), what, scope.path(), dot, "{:,}".format(checked)))
            return
        print("  %s %s folder%s %s in %s%s%s folders checked" % (
            T.mark("done"), "{:,}".format(len(found)), " matches" if len(found) == 1 else "s match", what, scope.path(), dot,
            "{:,}".format(checked)))
        self._set_nav(found, "scour %s in %s" % (whole, scope.path()),
                      [("folder", n.size, n.newest, n.path()) for n in found])
        bold, off = ("\033[1m", "\033[22m") if T.color != "none" else ("", "")
        plain_terms = [t for t in terms if not any(ch in t for ch in "*?[")]
        for i, n in enumerate(found[:limit], 1):
            p = n.path()
            cut = len(p) - len(n.name)
            name = n.name
            for t in sorted(plain_terms, key=len, reverse=True):
                j = name.lower().find(t)
                if j >= 0 and bold:
                    name = name[:j] + bold + name[j:j + len(t)] + off + name[j + len(t):]
                    break
            print("%s  %s %s files  %s  %s%s" % (self._rn(i, n.path(), 4), T.size(hs(n.size)), T.count(n.files, 9),
                                                T.date(fd(n.newest, "-"), -10),
                                                         p[:cut], name))
        if len(found) > limit:
            print("%s  ... %d more (scour %s %d, or print saves them all)%s" % (C["d"], len(found) - limit, whole,
                                                                               len(found), C["x"]))
        print(T.hint("Next: 3 or cd 3 goes there | tree 3 | show 3 | print | move/delete"))

    # empty and inactive folders
    JUNK_NAMES = {"desktop.ini", "thumbs.db", ".ds_store", "ehthumbs.db", "ehthumbs_vista.db", "._.ds_store",
                  "icon\r", ".localized", "folder.jpg"}

    @classmethod
    def _empty_check(cls, path):
        """Look on disk now: (kind, files, bytes, subfolders, folder mtime). kind is 'empty' (no files at all),
        'junk' (only desktop.ini, Thumbs.db, empty files... or under 4 KB) or None (real files, links,
        online-only files or something unreadable - never offered)."""
        files = size = dirs = 0
        junk = True
        try:
            mt = os.stat(lp(path)).st_mtime
        except OSError:
            return None, 0, 0, 0, 0
        stack = [lp(path)]
        while stack:
            try:
                it = os.scandir(stack.pop())
            except OSError:
                return None, files, size, dirs, mt
            with it:
                for e in it:
                    try:
                        st = e.stat(follow_symlinks=False)
                    except OSError:
                        return None, files, size, dirs, mt
                    attrs = getattr(st, "st_file_attributes", 0)
                    if Scanner.is_link(e, attrs, getattr(st, "st_reparse_tag", None)) or attrs & CLOUD_ATTRS:
                        return None, files, size, dirs, mt
                    if e.is_dir(follow_symlinks=False):
                        dirs += 1
                        stack.append(e.path)
                        continue
                    files += 1
                    size += st.st_size
                    if st.st_size and e.name.lower() not in cls.JUNK_NAMES:
                        junk = False
        if not files:
            return "empty", 0, 0, dirs, mt
        return ("junk" if junk or size < 4096 else None), files, size, dirs, mt

    @staticmethod
    def _app_folder(node):
        """AppData, ProgramData, Windows... - left out of 'empty' unless asked (apps expect their empty folders)."""
        nl = node.name.lower()
        if nl == "appdata":
            return True
        top = node.parent is not None and node.parent.parent is None and \
            os.path.splitdrive(node.parent.path())[1] in ("\\", "/")
        if top and nl in APP_TOP:
            return True
        return system_reason(node.path(), is_file=False, deep=False) is not None   # 1.12.6: the shared rule

    def do_empty(self, arg):
        """empty [here|all|in <#|folder>] [near] [system] [n]   folders with no files in them (1.12)
                 Also folders that hold only empty folders. Listed are the top-most ones; each is checked on disk
                 first, so a folder with online-only cloud files, links or unreadable parts is never listed.
                 near   also folders holding only junk (desktop.ini, Thumbs.db, .DS_Store, empty files)
                        or less than 4 KB in all
                 system also look inside Windows, program, ProgramData and AppData folders and programs' own
                        folders (apps may expect their empty folders to exist - left out by default; apps = same)
                 Default: the folder you are in. Clean up with  delete 1-5  or  delete all  (Recycle Bin,
                 the usual typed confirmation and safety checks)."""
        words = arg.split()
        scope, rest = self._scope_words(words, "here")
        if scope is None:
            return
        near = apps = False
        limit = 100
        for w in rest:
            wl = w.lower()
            if wl in ("near", "almost", "junk"):
                near = True
            elif wl in ("apps", "appdata", "system"):
                apps = True
            elif wl.isdigit():
                limit = max(1, int(wl))
            else:
                print(T.hint("empty takes: here, all, in <#|folder>, near, apps and a number - e.g.  empty all near"))
                return
        cands, stack, skipped_apps = [], list(scope.children.values()), 0
        while stack:
            n = stack.pop()
            if not apps and self._app_folder(n):
                skipped_apps += 1
                continue
            if n.files == 0 or (near and (n.size < 4096 or n.files <= 3)):
                cands.append(n)
                if n.files == 0:
                    continue              # the top-most empty folder is listed; its empty subfolders go with it
            stack.extend(n.children.values())
        cands.sort(key=lambda n: n.path().lower())
        job = Job("checking on disk", total=len(cands)).start() if len(cands) > 200 else None
        found, protected, notempty = [], 0, 0
        try:
            for i, n in enumerate(cands, 1):
                if job:
                    job.set(i, n.path())
                p = n.path()
                if any(os.path.normcase(p).startswith(os.path.normcase(f[0].path().rstrip("\\/") + os.sep))
                       for f in found[-50:]):
                    continue               # inside a folder already listed
                if protected_reason(p):
                    protected += 1
                    continue
                if not apps and system_reason(p, is_file=False):
                    skipped_apps += 1     # 1.12.6: inside a program's own folder
                    continue
                kind, files, size, dirs, mt = self._empty_check(p)
                if kind is None or (kind == "junk" and not near):
                    if n.files == 0:
                        notempty += 1     # the scan saw no files, the disk now says otherwise
                    continue
                found.append((n, kind, files, size, dirs, mt))
        except KeyboardInterrupt:
            print("  (stopped - showing what was checked so far)")
        finally:
            if job:
                job.close()
        dot = " %s " % T.g("dot")
        what = "empty or nearly empty folders" if near else "empty folders"
        notes = []
        if skipped_apps:
            notes.append(skip_note(skipped_apps, "system/app folders"))
        if protected:
            notes.append("%d protected left out" % protected)
        if notempty:
            notes.append("%d not empty on disk now (online-only files, links or changed since the scan)" % notempty)
        if not found:
            print("  %s no %s in %s%s" % (T.mark("done"), what, scope.path(),
                                         (dot + "; ".join(notes)) if notes else ""))
            return
        if len(found) == 1:
            what = what.replace("folders", "folder")
        print("  %s %d %s in %s%s" % (T.mark("idle") or "", len(found), what, scope.path(),
                                      T.c("meta", "  (checked on disk just now)")))
        rows = []
        for i, (n, kind, files, size, dirs, mt) in enumerate(found, 1):
            if kind == "empty":
                desc = "empty" + (", %d empty subfolder%s" % (dirs, "" if dirs == 1 else "s") if dirs else "")
            else:
                desc = "near-empty: %d file%s, %s" % (files, "" if files == 1 else "s", hs(size))
            rows.append(("folder", size, n.newest, n.path()))
            if i <= limit:
                print("%s  %-34s changed %s  %s" % (self._rn(i, n.path(), 4), desc, T.date(fd(mt)), n.path()))
        if len(found) > limit:
            print("%s  ... %d more (empty ... %d, or print saves them all)%s" % (C["d"], len(found) - limit,
                                                                                len(found), C["x"]))
        if notes:
            print("%s  %s%s" % (C["d"], "; ".join(notes), C["x"]))
        self._set_nav([f[0] for f in found], "empty in %s" % scope.path(), rows)
        print(T.hint("Next: show 1 | delete 1-5 or delete all (Recycle Bin, typed confirmation) | print"))

    def do_inactive(self, arg):
        """inactive <age> [here|all|in <#|folder>] [system] [n]   folders where no file changed for that long (1.12)
                 1.12.6: Windows, program and app-data folders are left out; add  system  to include them.
                 age: 6m or 18mo (months), 1y, 2y, 90d; a plain number means years.   e.g.  inactive 12m
                 Lists the top-most such folders, biggest first. Default: the folder you are in.
                 Uses the newest file date from the scan. Same as  old folders <age>."""
        scope, rest = self._scope_words(arg.split(), "here")
        if scope is None:
            return
        secs, limit, with_sys = None, 50, False
        for w in rest:
            a = parse_age(w)
            if a is not None and secs is None:
                secs = a
            elif w.lower() in ("system", "sys", "apps"):
                with_sys = True
            elif w.isdigit():
                limit = max(1, int(w))
            else:
                print("inactive takes an age (6m, 12m, 2y, 90d), here/all/in <#|folder> and a number,"
                      " e.g.  inactive 12m all")
                return
        if secs is None:
            print(T.hint("Say how long, e.g.  inactive 12m   inactive 2y   inactive 18m all"))
            return
        cutoff = time.time() - secs
        found, stack, skipped = [], list(scope.children.values()), 0
        while stack:
            n = stack.pop()
            if n.files == 0:
                continue                  # empty: see 'empty'
            if not with_sys and system_reason(n.path(), is_file=False, deep=False):
                skipped += 1              # 1.12.6: Windows, program and app-data folders left out
                continue
            if 0 < n.newest < cutoff:
                if not with_sys and system_reason(n.path(), is_file=False):
                    skipped += 1          # inside a program's own folder
                    continue
                found.append(n)
                continue
            stack.extend(n.children.values())
        found.sort(key=lambda n: (-n.size, n.path().lower()))
        self._skipped_sys = skipped
        dot = " %s " % T.g("dot")
        if not found:
            print("  %s every folder in %s has a file changed in the last %s" % (T.mark("done"), scope.path(),
                                                                               age_words(secs)))
            self._say_skipped(what="system/app folders")
            return
        total = sum(n.size for n in found)
        print("  %s folders where nothing changed for %s or more, in %s%s%s in %d folder%s" % (
            T.mark("idle") or "", age_words(secs), scope.path(), dot, T.c("value", hs(total)), len(found), "" if len(found) == 1 else "s"))
        self._say_skipped(what="system/app folders")
        print("%s  #   %s%-10s %10s  %-10s  %s%s" % (C["b"], self._rvh(), "Size", "Files", "Newest", "Folder", C["x"]))
        for i, n in enumerate(found[:limit], 1):
            print("%s  %s %s  %s  %s" % (self._rn(i, n.path(), 4), T.size(hs(n.size)), T.count(n.files, 10), T.date(fd(n.newest), -10),
                                        n.path()))
        if len(found) > limit:
            print("%s  ... %d more (print saves them all)%s" % (C["d"], len(found) - limit, C["x"]))
        self._set_nav(found, "inactive %s in %s" % (age_words(secs), scope.path()),
                      [("folder", n.size, n.newest, n.path()) for n in found])
        print(T.hint("Next: 3 or cd 3 goes there | show 3 | print | move 1-5 (holding folder) | delete"))

    # offenders: one screen of the biggest things
    def do_offenders(self, arg):
        """offenders     one screen: the 10 biggest files, the 10 folders holding the most in their own files,
                 the known space hogs and the Recycle Bin (1.12). Instant: it only uses the scan.  (also: big)"""
        node = self.cur
        rows = []
        dot = " %s " % T.g("dot")
        print("  %s offenders in %s%s%s" % (T.mark("idle") or "", node.path(), dot, T.c("value", hs(node.size))))
        files = heapq.nlargest(10, self._big_here())
        print("%sBiggest files%s" % (C["b"], C["x"]))
        if not files:
            print("  (none of %s or more here)" % hs(self.sc.min_bytes))
        for sz, mt, p in files:
            rows.append(("file", sz, mt, p))
            print("%s  %s %s  %s" % (self._rn(len(rows), p, 4), T.size(hs(sz)), T.date(fd(mt)), p))
        folders = heapq.nlargest(10, (n for n in [node] + list(self._walk_nodes(node)) if n.own),
                                 key=lambda n: n.own)
        print("%sFolders with the most in their own files (not counting subfolders)%s" % (C["b"], C["x"]))
        for n in folders:
            rows.append(("folder", n.size, n.newest, n.path()))
            print("%s  %s %s  %s  %s" % (self._rn(len(rows), n.path(), 4), T.size(hs(n.own)), T.date(fd(n.newest)), n.path(),
                                             T.c("meta", "(%s with subfolders)" % hs(n.size)) if n.size > n.own else ""))
        hogs = self._hogs_found()
        if hogs:
            print("%sKnown space hogs (follow the advice before deleting)%s" % (C["b"], C["x"]))
            for sz, rel, why, n in hogs:
                rows.append(("folder", sz, n.newest, n.path()))
                print("%s  %s %s  %s" % (self._rn(len(rows), n.path(), 4), T.size(hs(sz)), n.path(), T.c("meta", why)))
        rb = recycle_bin_size(node.path())
        if rb is not None:
            print("%sRecycle Bin%s  %s in %s item%s%s" % (C["b"], C["x"], hs(rb[0]), "{:,}".format(rb[1]),
                                                       "" if rb[1] == 1 else "s",
                                                       T.hint("  - bin lists it, bin flush empties it") if rb[0] else ""))
        self.remember("offenders in %s" % node.path(), rows)
        print(T.hint("Next: show 3 | open 3 | print | move/delete (typed confirmation)"))

    do_big = do_offenders

    # duplicates and near-matches
    def _files_in(self, scope, min_b, label):
        """[(path, size, mtime)] for files of at least min_b under scope: from the scan's file index when it
        covers that size, else a read-only walk on disk (online-only files and links left out)."""
        if min_b >= self.sc.min_bytes:
            base = os.path.normcase(scope.path().rstrip("\\/") + os.sep)
            seen, out = set(), []
            for sz, mt, p in self.sc.big + list(getattr(self.sc, "media", [])) + list(getattr(self.sc, "docs", [])):
                np = os.path.normcase(p)
                if sz >= min_b and np not in seen and (scope is self.top_node or np.startswith(base)):
                    seen.add(np)
                    out.append((p, sz, mt))
            return out
        out, stack, seen = [], [lp(scope.path())], 0
        job = Job(label).start()
        try:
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
                            if st.st_size >= min_b and not attrs & CLOUD_ATTRS:
                                out.append((disp(e.path), st.st_size, st.st_mtime))
                        except OSError:
                            pass
                job.set(seen, disp(path), "%s files of %s or more" % ("{:,}".format(len(out)), hs(min_b)))
        finally:
            job.close()
        return out

    def _say_skipped(self, n=None, what="system/app files"):
        n = getattr(self, "_skipped_sys", 0) if n is None else n
        self._skipped_sys = 0
        if n:
            print("  %s" % T.c("meta", "(%s)" % skip_note(n, what)))

    def _drop_system(self, files):
        """(kept, skipped count): files [(path, size, mtime)] without system/app files, unless  system  was given."""
        if getattr(self, "_with_system", False):
            return files, 0
        kept = [f for f in files if system_reason(f[0], is_file=True) is None]
        return kept, len(files) - len(kept)

    def _dupes_args(self, arg, default_min=1024 * 1024):
        self._with_system = False
        words = arg.split()
        scope, rest = self._scope_words(words, "here")
        min_b, limit = default_min, None
        i = 0
        while i < len(rest):
            w = rest[i].lower()
            if w in ("min", "size", ">") and i + 1 < len(rest):
                v = parse_size(rest[i + 1])
                if v is None and rest[i + 1].isdigit():
                    v = float(rest[i + 1]) * 1024 * 1024
                if v is None:
                    print(T.hint("min takes a size, e.g.  min 50MB"))
                    return None
                min_b = max(1, int(v))
                i += 1
            elif parse_size(w) is not None:
                min_b = max(1, int(parse_size(w)))
            elif w.isdigit():
                limit = max(1, int(w))
            elif w in ("system", "sys", "apps"):
                self._with_system = True          # 1.12.6: include system/app files
            else:
                print(T.hint("Unknown word '%s'. Use: here, all, in <#|folder>, min <size>, system, and a number." % rest[i]))
                return None
            i += 1
        if scope is None:
            return None
        return scope, min_b, limit

    @staticmethod
    def _hash_pool(files, label, workers, stage):
        """Hash [(path, size, mtime)] with a few threads. stage 'quick' = 3 samples of 64 KB, 'full' = SHA-256.
        Returns {path: digest}; unreadable files are left out. Ctrl+C stops every worker."""
        import concurrent.futures as cf
        stop = threading.Event()
        total = sum(f[1] for f in files) if stage == "full" else 0
        done = {"b": 0, "n": 0}
        lock = threading.Lock()

        def one(f):
            p, sz = f[0], f[1]
            if stop.is_set():
                return p, None
            try:
                if stage == "quick":
                    return p, quick_hash(p, sz)
                h = hashlib.sha256()
                with open(lp(p), "rb") as fh:
                    while True:
                        if stop.is_set():
                            return p, None
                        b = fh.read(1 << 20)
                        if not b:
                            break
                        h.update(b)
                        with lock:
                            done["b"] += len(b)
                return p, h.hexdigest()
            except OSError:
                return p, None
        out = {}
        job = Job(label, total=len(files)).start()
        ex = cf.ThreadPoolExecutor(max_workers=max(1, workers))
        try:
            futs = [ex.submit(one, f) for f in files]
            pending = set(futs)
            while pending:
                fin, pending = cf.wait(pending, timeout=0.2)
                for fu in fin:
                    p, d = fu.result()
                    done["n"] += 1
                    if d is not None:
                        out[p] = d
                job.set(done["n"], None, "%s of %s" % (hs(done["b"]), hs(total)) if total else "")
        except KeyboardInterrupt:
            stop.set()
            raise
        finally:
            stop.set()
            ex.shutdown(wait=True)
            job.close()
        return out

    def do_dupes(self, arg):
        """dupes [here|all|in <#|folder>] [min <size>] [n]   identical files, grouped (1.12)
                 Compared by content (size, then a quick sample, then SHA-256), never by name.
                 Default: the folder you are in, files of 1 MB or more. Biggest saving first; n = groups shown.
                 In each group one copy is kept: the newest, marked with a star. Nothing is selected for you.
                 1.12.6: system and app files (Windows, Program Files, ProgramData, AppData, programs' own folders,
                 .dll .exe .sys .msi .ini .config .dat ...) are left out; add  system  to include them.
dupes keep <#>              keep row # instead (its group's star moves there)
dupes keep group 2 copy 3   copy 3 of group 2 (also: group 2 row 7 = row 7 on screen, or 2.3)
dupes keep old|new [groups]     the oldest / newest copy in every group (or groups 2-4)
dupes keep short|long [groups]  the copy with the shortest / longest path (short = usually the original name)
dupes keep in <folder or text> [group ...]   the copy whose path contains it, e.g.  dupes keep in D:\\Photos
dupes clean [groups]        every copy except the starred ones goes to the delete confirmation
                            (Recycle Bin, typed phrase); e.g.  dupes clean   or   dupes clean 1-3
dupes move [groups] [to <folder>]   the same, but moved to a holding folder (restore undoes it)"""
        words = arg.split()
        if words and words[0].lower() in ("keep", "clean", "move", "delete"):
            return self._dupes_action(words[0].lower(), " ".join(words[1:]))
        parsed = self._dupes_args(arg)
        if parsed is None:
            return
        scope, min_b, limit = parsed
        limit = limit or 20
        t0 = time.time()
        try:
            files = self._files_in(scope, min_b, "listing files")
            files, skipped_sys = self._drop_system(files)
            self._skipped_sys = skipped_sys
            by_size = {}
            for f in files:
                if f[1] > 0:
                    by_size.setdefault(f[1], []).append(f)
            cands = []
            for sz, fs in by_size.items():
                if len(fs) < 2:
                    continue
                ids, keep = set(), []
                for f in fs:            # the same file twice (hard links) is one file
                    try:
                        st = os.stat(lp(f[0]))
                    except OSError:
                        continue
                    if st.st_size != sz:
                        continue
                    key = (st.st_dev, st.st_ino)
                    if st.st_ino and key in ids:
                        continue
                    ids.add(key)
                    keep.append((f[0], sz, st.st_mtime))
                if len(keep) > 1:
                    cands.extend(keep)
            kind = disk_info(scope.path()).get("kind", "unknown")
            workers = 4 if kind in ("ssd", "network") else 1
            quick = self._hash_pool(cands, "sampling", workers, "quick") if cands else {}
            by_q = {}
            for f in cands:
                if f[0] in quick:
                    by_q.setdefault((f[1], quick[f[0]]), []).append(f)
            second = [f for fs in by_q.values() if len(fs) > 1 for f in fs]
            full = self._hash_pool(second, "comparing", workers, "full") if second else {}
        except KeyboardInterrupt:
            print("  %s dupes stopped - nothing was changed" % T.mark("warn"))
            return
        by_h = {}
        for f in second:
            if f[0] in full:
                by_h.setdefault((f[1], full[f[0]]), []).append(f)
        groups = []
        for (sz, h), fs in by_h.items():
            if len(fs) < 2:
                continue
            fs.sort(key=lambda f: (-f[2], f[0].lower()))
            groups.append({"size": sz, "sha256": h, "files": fs, "keep": 0})
        groups.sort(key=lambda g: (-g["size"] * (len(g["files"]) - 1), g["files"][0][0].lower()))
        dot = " %s " % T.g("dot")
        took = "%.1f s" % (time.time() - t0)
        where = "%s, files of %s or more" % (scope.path(), hs(min_b))
        if not groups:
            print("  %s no identical files in %s%s%s files compared%s%s" % (
                T.mark("done"), where, dot, "{:,}".format(len(cands)), dot, took))
            self._say_skipped()
            return
        back = sum(g["size"] * (len(g["files"]) - 1) for g in groups)
        print("  %s %d group%s of identical files in %s%s%s could be freed%s%s" % (
            T.mark("done"), len(groups), "" if len(groups) == 1 else "s", where, dot, T.c("value", hs(back)), dot, took))
        self._say_skipped()
        found_groups = len(groups)
        spec = self._limit
        if spec and groups:                  # 1.12.5: limit picks whole groups
            key = spec.get("key")
            now = time.time()
            kf = {"size": lambda g: g["size"] * (len(g["files"]) - 1), "age": lambda g: now - max(f[2] for f in g["files"]),
                  "date": lambda g: max(f[2] for f in g["files"]), "files": lambda g: len(g["files"]),
                  "name": lambda g: os.path.basename(g["files"][0][0]).lower(),
                  "path": lambda g: g["files"][0][0].lower()}.get(key)
            if kf:
                groups.sort(key=kf, reverse=(key in ("size", "age", "date", "files")) == (spec["side"] == "top"))
            elif spec["side"] == "bottom":
                groups.reverse()
            groups = groups[:spec.get("n") or len(groups)]
            limit = len(groups)
        self.dupes = {"groups": groups, "desc": "dupes in %s" % scope.path(), "shown": limit}
        self._dupes_print()
        if spec:
            print(T.c("meta", "  showing %d of %d groups %s %s (space you'd get back = size)" % (
                len(groups), found_groups, T.g("dot"), limit_words(spec))))

    def _dupes_print(self, only=None):
        d = self.dupes
        rows, star = [], T.g("star")
        for gi, g in enumerate(d["groups"], 1):
            show = gi <= d["shown"] if only is None else gi == only
            if show:
                n = len(g["files"])
                print("%s  %d copies of %s %s %s back %s %s" % (
                    T.c("group", "Group %d" % gi), n, hs(g["size"]), T.g("dot"), T.c("value", hs(g["size"] * (n - 1))),
                    T.g("dot"), "rows %s" % T.c("row", "%d-%d" % (len(rows) + 1, len(rows) + n))))
            for ci, (p, sz, mt) in enumerate(g["files"]):
                rows.append(("file", sz, mt, p))
                if show:
                    mark = T.c("brand.1", star) if ci == g["keep"] else " " * len(star)
                    print("%s %s %s  %s%s" % (self._rn(len(rows), p, 5), mark, T.date(fd(mt)), p,
                                              T.c("meta", "  (kept)") if ci == g["keep"] else ""))
        if len(d["groups"]) > d["shown"] and only is None:
            print("%s  ... %d more groups (dupes ... %d shows more; print saves every row)%s" % (
                C["d"], len(d["groups"]) - d["shown"], len(d["groups"]), C["x"]))
        self.remember(d["desc"], rows)
        m = lambda t: T.c("meta", t)
        print(m("%s = kept (%s). Numbers: " % (star, d.get("rule", "the newest copy"))) + T.c("group", "group") + m(", ")
              + T.c("row", "row") + m("."))
        g = lambda t: T.c("group", t)
        print(T.hint("Change it: dupes keep 3 (row) | dupes keep group " + g("2") + " copy 3 | dupes keep old | dupes keep new "
                     + g("2-4") + " (groups) | dupes keep in <folder>"))
        print(T.hint("Then: dupes clean [" + g("groups") + "] | dupes move [" + g("groups") + "] | show 2 (row)"))

    def _dupes_action(self, verb, arg):
        d = self.dupes
        if not d:
            print(T.hint("Run dupes first (e.g.  dupes  or  dupes all), then  dupes %s." % verb))
            return
        groups = d["groups"]
        if verb == "keep":
            return self._dupes_keep(arg)
        perm, arg = perma_switch(arg)
        dest = ""
        if verb == "move" and " to " in " %s " % arg.lower():
            i = (" %s " % arg).lower().index(" to ")
            dest = (" %s " % arg)[i:].strip()
            arg = (" %s " % arg)[:i].strip()
        try:
            pick = parse_sel(arg, len(groups)) if arg.strip() else list(range(len(groups)))
        except ValueError as ex:
            print("%s (there are %d groups)." % (str(ex).capitalize(), len(groups)))
            return
        rows, dropped = [], []
        for gi in pick:
            g = groups[gi]
            kp, ksz, kmt = g["files"][g["keep"]]
            try:
                st = os.stat(lp(kp))
                ok = st.st_size == ksz and abs(st.st_mtime - kmt) <= 2
            except OSError:
                ok = False
            if not ok:
                dropped.append((gi + 1, kp))
                continue
            rows += [("file", sz, mt, p) for ci, (p, sz, mt) in enumerate(g["files"]) if ci != g["keep"]]
        for gi, kp in dropped:
            print("  %s group %d left out: the copy to keep changed or is gone (%s) - run dupes again"
                  % (T.mark("warn"), gi, kp))
        if not rows:
            print("Nothing to do.")
            return
        self.last_rows = ("dupes: copies other than the kept one (%d group%s)" % (
            len(pick) - len(dropped), "" if len(pick) - len(dropped) == 1 else "s"), rows)
        self.nav_desc = None
        if verb == "move":
            return self.do_move("all" + (" " + dest if dest else ""))
        return self.do_delete("all" + (" --permanent" if perm else ""))

    KEEP_RULES = {
        "new": ("newest", lambda f: (-f[2], f[0].lower())), "newest": ("newest", None),
        "old": ("oldest", lambda f: (f[2], f[0].lower())), "oldest": ("oldest", None),
        "short": ("shortest path", lambda f: (len(f[0]), f[0].lower())), "shortest": ("shortest path", None),
        "long": ("longest path", lambda f: (-len(f[0]), f[0].lower())), "longest": ("longest path", None),
    }

    def _dupes_keep(self, arg):
        """1.12.1 (Chokepoint Labs): dupes keep <row> | <group>.<copy> | group G row R | new/old/short/long [groups]
        | in <folder or text> [groups]. Moves the star; deletes nothing."""
        groups = self.dupes["groups"]
        a = arg.strip()
        low = a.lower()
        sizes = [len(g["files"]) for g in groups]

        def where(r):                      # row number on screen -> (group, copy)
            k = 0
            for gi, n in enumerate(sizes):
                if r <= k + n:
                    return gi, r - k - 1
                k += n
            return None, None

        def groups_of(text):
            text = re.sub(r"^(groups?|g)\s*", "", text.strip(), flags=re.I)
            if not text or text.lower() == "all":
                return list(range(len(groups)))
            return parse_sel(text, len(groups))

        def moved(changes, rule):
            n = sum(1 for gi, ci in changes if groups[gi]["keep"] != ci)
            for gi, ci in changes:
                groups[gi]["keep"] = ci
            self.dupes["rule"] = rule
            return n
        w = low.split()
        rule = self.KEEP_RULES.get(w[0]) if w else None
        if rule:
            name, key = rule
            key = key or self.KEEP_RULES[{"newest": "new", "oldest": "old", "shortest": "short",
                                          "longest": "long"}[w[0]]][1]
            try:
                pick = groups_of(" ".join(w[1:]))
            except ValueError as ex:
                print("%s (there are %d groups)." % (str(ex).capitalize(), len(groups)))
                return
            changes = []
            for gi in pick:
                fs = groups[gi]["files"]
                changes.append((gi, min(range(len(fs)), key=lambda ci: key(fs[ci]))))
            n = moved(changes, "the %s copy" % name)
            print("  The %s copy is now kept in %s%s (the star moved in %d)." % (
                name, "every group" if len(pick) == len(groups) else "group%s %s" % (
                    "" if len(pick) == 1 else "s", ", ".join(str(g + 1) for g in pick)), "", n))
            return self._dupes_print(only=pick[0] + 1 if len(pick) == 1 else None)
        if w and w[0] in ("in", "path", "where", "under"):
            m = re.match(r"^(?:in|path|where|under)\s+(.+?)(?:\s+(?:groups?|g)\s*([\d,\s-]+|all))?$", a, re.I)
            text = (m.group(1) if m else "").strip().strip('"')
            if not text:
                print(T.hint("Say which folder or name to prefer, e.g.  dupes keep in D:\\Photos   or   dupes keep in originals"))
                return
            try:
                pick = groups_of(m.group(2) or "")
            except ValueError as ex:
                print("%s (there are %d groups)." % (str(ex).capitalize(), len(groups)))
                return
            needle = os.path.normcase(text)
            changes, missing = [], []
            for gi in pick:
                fs = groups[gi]["files"]
                hits = [ci for ci, f in enumerate(fs) if needle in os.path.normcase(f[0])]
                if hits:
                    changes.append((gi, min(hits, key=lambda ci: (-fs[ci][2], fs[ci][0].lower()))))
                else:
                    missing.append(gi + 1)
            if not changes:
                print("No copy in %s has '%s' in its path. Nothing changed." % (
                    "these groups" if len(pick) > 1 else "group %d" % (pick[0] + 1), text))
                return
            n = moved(changes, "the copy in '%s'" % text)
            print("  Kept the copy whose path has '%s' in %d group%s (the star moved in %d)." % (
                text, len(changes), "" if len(changes) == 1 else "s", n))
            if missing:
                print(T.c("meta", "  No copy matched in group%s %s - those keep their star." % (
                    "" if len(missing) == 1 else "s", ", ".join(map(str, missing[:20])) + (" ..." if len(missing) > 20 else ""))))
            return self._dupes_print(only=changes[0][0] + 1 if len(changes) == 1 else None)
        m = re.match(r"^(?:group|g)\s*(\d+)\s*[,.]?\s*(?:(row|copy|file|c|r|#)\s*)?(\d+)$", low) or \
            re.match(r"^(\d+)\s*\.\s*(?:()(\d+))$", low)
        if m:
            gi, word, r = int(m.group(1)) - 1, (m.group(2) or "copy"), int(m.group(3))
            if not 0 <= gi < len(groups):
                print("There is no group %d (there are %d)." % (gi + 1, len(groups)))
                return
            n = sizes[gi]
            rg, rc = where(r)
            if word in ("row", "r", "#") and rg == gi:
                ci = rc                                   # the row number on screen, inside that group
            elif 1 <= r <= n:
                ci = r - 1                                # copy r of the group
            else:
                print("Group %d has %d copies (copy 1-%d, or its rows on screen). Nothing changed." % (gi + 1, n, n))
                return
        elif re.match(r"^\d+$", low):
            gi, ci = where(int(low))
            if gi is None:
                print("There is no row %s in the dupes list." % low)
                return
        else:
            print("dupes keep takes: a row (dupes keep 5), a group and copy (dupes keep group 2 copy 3, or 2.3),\n"
                  "  new / old / short / long [groups] (dupes keep old, dupes keep new 2-4),\n"
                  "  or in <folder or text> [group ...] (dupes keep in D:\\Photos)")
            return
        moved([(gi, ci)], "your choice")
        print("  %s now keeps %s" % (T.c("group", "Group %d" % (gi + 1)), groups[gi]["files"][ci][0]))
        self._dupes_print(only=gi + 1)

    def _dupes_guard(self, items):
        """delete/move picked rows straight from a dupes list: never every copy of a group."""
        d = self.dupes
        if not d or self.last_rows[0] != d["desc"]:
            return items
        chosen = set(os.path.normcase(r[3]) for r in items)
        drop = set()
        for gi, g in enumerate(d["groups"], 1):
            paths = [os.path.normcase(f[0]) for f in g["files"]]
            if all(p in chosen for p in paths):
                kp = paths[g["keep"]]
                drop.add(kp)
                print("  %s group %d: every copy was picked, so the kept one stays: %s" % (
                    T.mark("warn"), gi, g["files"][g["keep"]][0]))
        return [r for r in items if os.path.normcase(r[3]) not in drop]

    SIM_PATTERNS = [re.compile(p, re.I) for p in (
        r"^copy\s*(\(\d+\)\s*)?of\s+", r"\s*-\s*copy(\s*\(\d+\))?$", r"\s*\(\d+\)$", r"\s*\[\d+\]$",
        r"[\s_-]+copy\s*\d*$", r"\s*-\s*kopie(\s*\(\d+\))?$", r"\s*-\s*copie(\s*\(\d+\))?$", r"[\s_]+\d{1}$",
        r"[\s_-]+(final|new|old|edited|backup|bak)$")]

    @classmethod
    def sim_key(cls, name):
        """'Copy of Report (2).PDF' -> ('report', '.pdf'): the name with copy marks and counters taken off."""
        stem, ext = os.path.splitext(name.lower())
        while os.path.splitext(stem)[1] == ext and ext:
            stem = os.path.splitext(stem)[0]          # 'clip.mp4.mp4'
        prev = None
        while prev != stem:
            prev = stem
            for rx in cls.SIM_PATTERNS:
                stem = rx.sub("", stem)
        stem = re.sub(r"[\s_.-]+", " ", stem).strip()
        return stem, ext

    def do_similar(self, arg):
        """similar [here|all|in <#|folder>] [min <size>] [n]   files that are probably the same thing under
                 different names (1.12): Report (1).pdf, Copy of Report.pdf, report - Copy.pdf, clip.mp4.mp4...
                 Same type, the name without copy marks, and sizes within 5%. Only "possible" matches:
                 nothing is selected. match <#> checks whether one is an exact copy. Default: here, 1 MB+."""
        parsed = self._dupes_args(arg)
        if parsed is None:
            return
        scope, min_b, limit = parsed
        limit = self._cap(limit or 30)
        try:
            files = self._files_in(scope, min_b, "listing files")
            files, skipped_sys = self._drop_system(files)
            self._skipped_sys = skipped_sys
        except KeyboardInterrupt:
            print("  %s similar stopped" % T.mark("warn"))
            return
        by_key = {}
        for f in files:
            k = self.sim_key(os.path.basename(f[0]))
            if len(k[0]) >= 2:
                by_key.setdefault(k, []).append(f)
        groups = []
        for k, fs in by_key.items():
            if len(fs) < 2:
                continue
            fs.sort(key=lambda f: f[1])
            cluster = [fs[0]]
            for f in fs[1:]:
                if f[1] <= cluster[-1][1] * 1.05:
                    cluster.append(f)
                else:
                    if len(cluster) > 1:
                        groups.append(cluster)
                    cluster = [f]
            if len(cluster) > 1:
                groups.append(cluster)
        groups = [g for g in groups if len(set(os.path.normcase(f[0]) for f in g)) > 1]
        groups.sort(key=lambda g: (-sum(f[1] for f in g), g[0][0].lower()))
        dot = " %s " % T.g("dot")
        where = "%s, files of %s or more" % (scope.path(), hs(min_b))
        if not groups:
            print("  %s no similar names in %s%s%s files looked at" % (T.mark("done"), where, dot,
                                                                     "{:,}".format(len(files))))
            self._say_skipped()
            return
        print("  %s %d possible group%s in %s%s%s files looked at" % (
            T.mark("idle") or "", len(groups), "" if len(groups) == 1 else "s", where, dot, "{:,}".format(len(files))))
        self._say_skipped()
        rows = []
        for gi, g in enumerate(groups, 1):
            show = gi <= limit
            if show:
                names = set(os.path.basename(f[0]).lower() for f in g)
                print("%s  %d files%s%s" % (T.c("group", "Possible group %d" % gi), len(g),
                                                             "  (same name, different folders)" if len(names) == 1 else "",
                                                             ""))
            for p, sz, mt in sorted(g, key=lambda f: -f[2]):
                rows.append(("file", sz, mt, p))
                if show:
                    print("%s  %s %s  %s" % (self._rn(len(rows), p, 5), T.size(hs(sz)), T.date(fd(mt)), p))
        if len(groups) > limit:
            print("%s  ... %d more groups (similar ... %d; print saves every row)%s" % (
                C["d"], len(groups) - limit, len(groups), C["x"]))
        self.remember("similar in %s" % scope.path(), rows)
        print(T.hint("Nothing is selected. match 2 checks for an exact copy | show 2 | open 2 | delete 2 (typed confirmation)"))

    # --- 1.11: threads, hash, diskinfo, bench ---
    def do_threads(self, arg):
        """threads [n|auto]  how many folders a scan reads at once. auto = by drive type
                 (network shares 8, local drives 1 for now); 1 = the one-at-a-time scan of 1.10.
                 Used from the next scan (rescan, drive); remembered between sessions."""
        global SCAN_THREADS
        a = arg.strip().lower()
        if a in ("auto", "default", "reset"):
            SCAN_THREADS = None
            saved = save_setting("threads", None)
        elif a.isdigit() and 1 <= int(a) <= 64:
            SCAN_THREADS = int(a)
            saved = save_setting("threads", SCAN_THREADS)
        elif a:
            print("Use  threads 1  to  threads 64, or  threads auto.")
            return
        else:
            saved = None
        n, how = pick_threads(self.cur.path(), SCAN_THREADS)
        last = getattr(self.sc, "threads", 1)
        print("  threads: %s  %s  here that means %d %s; the scan you are looking at used %d."
              % ("auto" if SCAN_THREADS is None else SCAN_THREADS, T.g("dot"), n,
                 "(%s)" % media_label(disk_info(self.cur.path())) if how == "auto" else "(your choice)", last))
        if a:
            print("  Applies from the next scan (rescan, drive)%s." % ("" if saved else " - could not save the setting"))

    def do_hash(self, arg):
        """hash <#s|file> [md5|sha1|sha256|all]   show a file's hash (SHA-256 by default)
hash <#|file> <expected>   check the file against a value you have: MD5, SHA-1 or SHA-256 (picked by length)
       With no expected value, dsize also checks a .sha256 / .sha1 / .md5 or SHA256SUMS file next to it."""
        text = arg.strip()
        algos, expected = [], None
        while True:
            m = re.search(r"(?:^|\s)(\S+)\s*$", text)
            if not m:
                break
            tok = m.group(1).lower().replace("-", "")
            if tok in HASH_ALGOS or tok == "all":
                algos = list(HASH_ALGOS) if tok == "all" else [tok] + algos
            elif len(tok) in HASH_BY_LEN and HEX_RE.match(tok) and expected is None and m.start(1) > 0:
                expected = tok
            elif len(tok) >= 20 and HEX_RE.match(tok) and m.start(1) > 0:
                # 1.12: a value of the wrong length was read as list numbers ("number 0 is outside 1-30")
                print("The expected value has %d characters, but MD5 has 32, SHA-1 40 and SHA-256 64."
                      " Check that it was copied whole." % len(tok))
                return
            else:
                break
            text = text[:m.start(1)].rstrip()
        if not text:
            print(T.hint("Say which file: e.g.  hash 3   hash 3 sha1   hash 3 <expected hash>   hash \"D:\\x\\win.iso\""))
            return
        paths = self._file_arg(text)
        if not paths:
            return
        if expected and len(paths) > 1:
            print("Check one file at a time against an expected value.")
            return
        for p in paths[:20]:
            if not self._hash_one(p, algos, expected) and len(paths) > 1:
                continue
        if len(paths) > 20:
            print("  (hashed the first 20 of %d)" % len(paths))

    def _hash_one(self, p, algos, expected):
        dot = " %s " % T.g("dot")
        if os.path.isdir(lp(p)):
            print("  %s is a folder - hash works on files." % p)
            return False
        try:
            st = os.lstat(lp(p))
        except OSError:
            print("  %s not found: %s" % (T.mark("warn"), p))
            return False
        if getattr(st, "st_file_attributes", 0) & CLOUD_ATTRS:
            print("  %s %s is online-only (cloud) - reading it would download it. Make it 'Always keep on this"
                  " device' first." % (T.mark("warn"), p))
            return False
        source = None
        if expected:
            check_algo = HASH_BY_LEN[len(expected)]
        else:
            expected, source = sibling_checksum(p)
            check_algo = HASH_BY_LEN.get(len(expected or ""))
        want = list(dict.fromkeys(algos or ["sha256"]))
        if check_algo and check_algo not in want:
            want.append(check_algo)
        size = st.st_size
        print("  %s  %s" % (T.c("eyes", p), T.c("meta", hs(size))))
        live = None
        if size >= HASH_BAR_MIN:
            state = {"n": 0}
            name = os.path.basename(p)

            def render(tick):
                frac = state["n"] / float(size or 1)
                return ["  %s  %s  %s  %s  %s" % (
                    T.dee_bar(frac, 24, tick), T.c("eyes", "%3.0f%%" % (frac * 100)),
                    T.c("value", "%s / %s" % (hs(state["n"]), hs(size))), T.c("meta", clock(live.t0, frac)),
                    T.c("meta", name))]
            live = Live(render)
            live.start()

            def progress(n):
                state["n"] = n
                live.poke()
        else:
            progress = None
        try:
            got = hash_file(p, want, progress)
        except KeyboardInterrupt:
            if live:
                live.close()
            print("  %s hash stopped" % T.mark("warn"))
            return False
        except OSError as ex:
            if live:
                live.close()
            print("  %s can't read it%s%s" % (T.mark("error"), dot, ex))
            return False
        if live:
            live.close()
        for a in want:
            print("  %-8s %s" % (HASH_NAMES[a], T.c("eyes", got[a])))
        if expected:
            where = os.path.basename(source) if source else "the expected value"
            if got[check_algo] == expected.lower():
                print("  %s matches %s (%s)" % (T.mark("done"), where, HASH_NAMES[check_algo]))
            else:
                print("  %s does NOT match %s" % (T.mark("warn"), where))
                print("  %-8s %s" % ("expected", T.c("warn", expected.lower())))
        return True

    def do_diskinfo(self, arg):
        """diskinfo [folder]   drive details for the current folder (or one you name): model, bus, SSD or HDD,
                 TRIM, file system, cluster and sector size, space, temperature when Windows reports it.
                 Only reads. Serial numbers are left out."""
        p = arg.strip().strip('"') or self.cur.path()
        if arg.strip() and not (os.path.isabs(p) or p[1:2] == ":"):
            p = os.path.join(self.cur.path(), p)
        if not os.path.exists(lp(p)):
            print("  %s not found: %s" % (T.mark("warn"), p))
            return
        info = disk_info(p, fresh=True)
        dot = " %s " % T.g("dot")

        def row(label, *vals):
            vals = [v for v in vals if v]
            print("  %s %s" % (T.c("meta", "%-11s" % label), T.c("eyes", dot.join(vals) if vals else "unknown")))
        print("  %sdiskinfo %s" % (T.mark("idle") + " " if T.mark("idle") else "", T.c("eyes", p)))
        row("Device", info.get("model"), "firmware %s" % info["firmware"] if info.get("firmware") else "")
        kind = info.get("kind")
        media = {"ssd": "SSD (no seek penalty)", "hdd": "HDD (seek penalty)", "network": "network share",
                 "removable": "removable (USB stick or card)"}.get(kind, "type unknown")
        trim = "TRIM on" if info.get("trim") else "TRIM off" if info.get("trim") is False and kind == "ssd" else ""
        row("Bus, media", info.get("bus"), media, trim)
        ls_, ps_ = info.get("logical_sector"), info.get("physical_sector")
        sectors = ("%s / %s sectors" % (_bsize(ls_), _bsize(ps_)) if ps_ and ps_ != ls_ else
                   "%s sectors" % _bsize(ls_) if ls_ else "")
        row("Volume", '"%s"' % info["label"] if info.get("label") else "", info.get("fs"),
            "%s clusters" % _bsize(info["cluster"]) if info.get("cluster") else "", sectors)
        row("Space", hs(info["total"]) if "total" in info else "", "%s free" % hs(info["free"]) if "free" in info else "")
        if info.get("temp") is not None:
            row("Temperature", u"%d °C" % info["temp"] if T.unicode else "%d C" % info["temp"])
        elif IS_WIN and kind in ("ssd", "hdd"):
            print("  %s %s" % (T.c("meta", "%-11s" % "Temperature"),
                               T.c("meta", "not reported (this drive or Windows doesn't share it%s)"
                                   % ("" if is_elevated() else " - try as Administrator"))))
        n, how = pick_threads(p, SCAN_THREADS)
        row("Scan", "%d threads (%s)" % (n, "auto for this drive type" if how == "auto" else "your choice"))
        if info.get("root"):
            row("Volume root", info["root"])

    def do_bench(self, arg):
        """bench [quick|full]   disk speed test where you are: sequential write and read, random 4 KB read and write.
                 quick = 256 MB test file (default), full = 1 GB. Asks first; never touches your files: it writes
                 only a new _dsize_bench_<random>.tmp and deletes it. bench history = past results side by side."""
        a = arg.strip().lower()
        if a in ("history", "hist", "list"):
            return self._bench_history()
        if a and a not in BENCH_SIZES:
            print("Use  bench  (quick, 256 MB),  bench full  (1 GB)  or  bench history.")
            return
        mode = a or "quick"
        size = BENCH_SIZES[mode]
        dot = " %s " % T.g("dot")
        folder = self.cur.path()
        if not os.path.isdir(lp(folder)):
            print("  %s this folder is no longer there: %s" % (T.mark("error"), folder))
            return
        place, why = bench_place(folder)
        if why:
            print("  %s %s" % (T.mark("error"), why))
            return
        info = disk_info(folder, fresh=True)
        free = info.get("free")
        if free is not None and free < size * 1.1 + BENCH_SPARE:
            print("  %s not enough free space here: the test needs %s plus %s spare, %s is free. Try  bench quick  or"
                  " another drive." % (T.mark("error"), hs(size * 1.1), hs(BENCH_SPARE), hs(free)))
            return
        dev = dot.join(x for x in (info.get("model"), media_label(info), info.get("fs")) if x)
        print("%s %s %s%s" % (T.c("brand.1", T.g("bullet")), "bench", T.c("eyes", folder), T.c("meta", dot + dev)))
        if os.path.normcase(place) != os.path.normcase(folder):
            print("  %s" % T.c("meta", "This is a system folder, so the test file goes in %s (removed afterwards)."
                                % place))
        if info.get("kind") == "network":
            print("  %s" % T.c("meta", "Network share: the result depends on the network as much as on the disk."))
        if mode == "full" and info.get("kind") == "removable":
            print("  %s" % T.c("meta", "Note: 1 GB of writes is a little wear on SD cards and cheap USB sticks."))
        try:
            ans = input("  Writes a %s temporary file here and deletes it afterwards. Start? [y/N] " % hs(size))
        except (EOFError, KeyboardInterrupt):
            print()
            ans = ""
        if ans.strip().lower() not in ("y", "yes"):
            print("  Not started.")
            return
        made_dir = False
        bf = None
        try:
            if not os.path.isdir(lp(place)):
                os.makedirs(lp(place))
                made_dir = True
            try:
                bf = _BenchFile(place)
            except PermissionError:
                if os.path.normcase(place) != os.path.normcase(folder):
                    raise
                alt = os.path.join(os.path.splitdrive(folder)[0] + os.sep, "_dsize_bench")
                print("  %s" % T.c("meta", "Can't write in this folder - using %s instead." % alt))
                place = alt
                if not os.path.isdir(lp(place)):
                    os.makedirs(lp(place))
                    made_dir = True
                bf = _BenchFile(place)
        except OSError as ex:
            print("  %s can't create the test file in %s%s%s" % (T.mark("error"), place, dot, ex))
            if made_dir:
                _rmdir_quiet(place)
            return
        names = dict(BENCH_TESTS)
        state = {"test": "seq_write", "frac": 0.0, "mbs": 0.0}

        def render(tick):
            return ["  %-10s %s  %s  %s  %s" % (names[state["test"]], T.speed_bar(state["frac"], 24, tick),
                                                T.c("meta", "%3.0f%%" % (state["frac"] * 100)),
                                                T.c("eyes", "%7s MB/s" % "{:,.0f}".format(state["mbs"])),
                                                T.c("meta", clock(live.t0)))]

        def progress(test, frac, mbs):
            state.update(test=test, frac=min(frac, 1.0), mbs=mbs)
            live.poke()
        live = Live(render).start()
        res, err, stopped = None, None, False
        try:
            res = run_bench(bf, size, BENCH_RANDOM_SECONDS[mode], progress)
        except KeyboardInterrupt:
            stopped = True
        except OSError as ex:
            err = ex
        finally:
            live.close()
            gone = bf.close()
            if made_dir:
                _rmdir_quiet(place)
        if not gone:
            print("  %s couldn't remove %s%sdelete it by hand" % (T.mark("error"), bf.path, dot))
        if stopped:
            print("  %s bench stopped%s%s" % (T.mark("warn"), dot, "temporary file removed" if gone else ""))
            return
        if err is not None:
            print("  %s the test failed%s%s" % (T.mark("error"), dot, err))
            return
        if gone:
            print("  %s bench done%stemporary file removed" % (T.mark("done"), dot))
        top = max(r["mbs"] for r in res.values()) or 1.0
        for key, label in BENCH_TESTS:
            r = res[key]
            w = max(1, int(round(22 * r["mbs"] / top)))
            barcells = "".join(T.brand(i, 22, T.g("full")) for i in range(w)) if T.color != "none" else T.g("full") * w
            extra = ("  %s  %s" % ("{:>7,.0f} IOPS".format(r["iops"]), "%.2f ms" % r["ms"])) if "iops" in r else ""
            print("  %-10s %s%s  %s%s" % (label, barcells, " " * (22 - w), T.c("eyes", "%7s MB/s" % _mbs(r["mbs"])),
                                          T.c("meta", extra)))
        notes = ["4K tests at queue depth 1, %g s each" % BENCH_RANDOM_SECONDS[mode], "%s test file" % hs(size)]
        print("  %s" % T.c("meta", dot.join(notes)))
        if bf.cached:
            print("  %s" % T.c("warn", "cached, may read high: this drive refused unbuffered access, so Windows' memory"
                                       " cache may have helped"))
        save_bench_result({"date": time.strftime("%Y-%m-%d %H:%M"), "location": folder, "mode": mode,
                           "device": " ".join(x for x in (media_label(info), info.get("model")) if x),
                           "kind": info.get("kind"), "cached": bf.cached,
                           "seq_write": round(res["seq_write"]["mbs"], 1), "seq_read": round(res["seq_read"]["mbs"], 1),
                           "rnd_read": round(res["rnd_read"]["mbs"], 2), "rnd_write": round(res["rnd_write"]["mbs"], 2),
                           "rnd_read_iops": round(res["rnd_read"]["iops"]), "rnd_write_iops": round(res["rnd_write"]["iops"])})
        print("  " + T.hint("Saved. Compare drives with:  bench history"))

    def _bench_history(self):
        hist = load_bench_history()
        if not hist:
            print(T.hint("No speed tests yet. cd to a drive or folder and type  bench."))
            return
        cols = (("seq_read", "seq read"), ("seq_write", "seq write"), ("rnd_read", "4K read"), ("rnd_write", "4K write"))
        best = {k: max((h.get(k) or 0) for h in hist) for k, _ in cols}
        print("%s   #  %-16s  %-18s  %-24s %9s %9s %8s %8s%s" % (C["b"], "date", "location", "device",
                                                               *[c[1] for c in cols], C["x"]))
        for i, h in enumerate(hist[-30:], max(1, len(hist) - 29)):
            vals = []
            for k, _ in cols:
                v = h.get(k)
                w = 9 if k.startswith("seq") else 8
                txt = ("%" + str(w) + "s") % (_mbs(v) if v is not None else "-")
                vals.append(T.c("ok", txt) if v and v == best[k] and len(hist) > 1 else txt)
            loc = h.get("location", "")
            loc = loc if len(loc) <= 18 else "..." + loc[-15:]
            print("  %s  %-16s  %-18s  %-24s %s%s" % (T.num(i, 2), h.get("date", ""), loc, (h.get("device") or "")[:24],
                                                     " ".join(vals), T.c("warn", "  cached") if h.get("cached") else ""))
        print("  %s" % T.c("meta", "All speeds in MB/s. Fastest in each column in green. Kept in %s"
                            % bench_history_path()))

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
            print("  %sCould not open it: %s%s  %s" % (C["y"], err, C["x"], T.hint("(Is an app set for this file type? Try:  show)")))

    def do_quit(self, arg):
        """quit         exit"""
        return True

    def do_EOF(self, arg):
        """End of input (Ctrl+Z then Enter, or the end of piped commands): quit instead of repeating forever."""
        print()
        return True

    do_exit = do_q = do_quit

    HELP_ADV = ("adv", "advanced", "all", "full", "more")

    def help_space(self):
        """1.16.6 (Chokepoint Labs: the space notes on the move screens were too much; explained here, on request)."""
        for line in (
                "%sWhat copy, move, keep and restore cost in disk space%s" % (C["b"], C["x"]),
                "  copy      always two copies: the original and the new one.",
                "  move      never a second copy. On the same drive (the holding folder too) each item is just renamed:",
                "            no extra space, and none freed until the holding folder is emptied (delete, or  move last <folder>",
                "            to another drive). To another drive: copied, checked, then removed here - once only when done.",
                "  restore   needs only the small list of what went where, so a restorable move costs no extra space.",
                "  keep      copy, check, then the original goes to the Recycle Bin: twice until the Bin is emptied (bin flush).",
                "  delete    to the Recycle Bin: the space comes back only when the Bin is emptied.  perma frees it at once."):
            builtins.print(T.hint(line))

    def do_help(self, arg):
        """help | help adv | help <command>   the common commands | every command in detail | one command"""
        adv = arg.strip().lower() in self.HELP_ADV
        if arg and not adv:
            # 1.13.1: help <command> follows the same colour rule as every hint (T.hint)
            name = arg.strip().split()[0].lower()
            if name == "dee":
                return self._help_dee()
            fn = getattr(self, "help_" + name, None)
            if fn is not None:
                return fn()
            doc = getattr(getattr(self, "do_" + name, None), "__doc__", None)
            if not doc:
                return cmd.Cmd.do_help(self, arg)
            for line in str(doc).splitlines():
                builtins.print(T.hint(line))
            return
        fam = {"Drives": "look", "Rescan": "look", "Navigate": "look", "Tree": "look", "Analyse": "look",
               "Find": "clean", "Clean": "clean", "Compare": "tools", "Memory": "look", "Reports": "tools",
               "Meta": "look", "Docs": "look", "Media": "look", "Open": "look", "Hash": "tools", "Disk": "tools",
               "Change": "change", "Gather": "change", "Tidy": "change", "Lock": "change", "Restore": "tools", "Snap": "tools", "Review": "tools", "Hunt": "change", "Seal": "change", "Bin": "change", "Limit": "look", "Sort": "look", "In": "tools", "Go": "look", "Colours": "settings", "Settings": "settings"}

        def print(line):                   # 1.12.2: numbers in the guide have the list-number colour
            if T.families and C["b"] and line.startswith(C["b"]):     # 1.12.8: command-family colours
                rest = _ANSI_RE.sub("", line[len(C["b"]):]).split()
                word = rest[0] if rest else ""
                if word in fam:
                    line = T.code(fam[word]) + line[len(C["b"]):]
            builtins.print(T.hint(line))
        if not adv:
            return self._help_basic(print)
        builtins.print("dsize %s - disk space auditor - every command (help for the short list)" % VERSION)
        print("%sDrives  %s  drives | drive <#|letter|path> [--rescan] | or type a path on its own:  f:\\   D:\\Photos"
              % (C["b"], C["x"]))
        print("%sRescan  %s  rescan (this folder and below; same as refresh) | rescan all | rescan drive | rescan changes"
              % (C["b"], C["x"]))
        print("%sNavigate%s  ls [n] | ls files [deep] | cd <#|#,#,#|name|path|..> | 3 or .. on its own | up [n] | home"
              % (C["b"], C["x"]))
        print("%sTree    %s  tree (3 levels, numbered; 3 goes in, .. goes up) | xtree (back to ls) | tree all | tree levels"
              " <1-6> | tree deep"
              % (C["b"], C["x"]))
        print("%sGo back %s  goto <code> (the code in the prompt, e.g. %s: that list again, numbers working) | goto"
              % (C["b"], C["x"], T.c("code", "(f7b)")))
        print("          prev [n] | next [n]   back / forward through the views of this run, like a browser (also back, fwd)")
        print("%sAnalyse %s  top [n] | old [6m|2y] [n] | find <pattern> | ext | age | hogs | offenders | info | diff [n]"
              % (C["b"], C["x"]))
        print("%sFind    %s  scour <name words> [exact] [in here|#|folder] (folders by name) | inactive <12m|2y> [all]"
              % (C["b"], C["x"]))
        print("%sClean   %s  empty [all] [near] [system] | dupes [all] [min 1MB] [system] | dupes keep <#|old|new|in ..> | dupes"
              " clean/move | similar [all]"
              % (C["b"], C["x"]))
        print("%sCompare %s  match <#|file> [in <#|folder|here|all>]   (exact copies by SHA-256)" % (C["b"], C["x"]))
        print("%sMemory  %s  mem | mem add <#s|path> | mem cd <#> | mem check [in <#|folder|here|all>] | mem remove <#s> | mem clear"
              % (C["b"], C["x"]))
        print("          basket (kept until cleared): mem paste | mem copy <#s> to <folder> | mem move | mem delete <#s>"
              " | mem trace   - and  mem  works as input anywhere: hash mem, open mem 2, collect mem")
        print("          review: mem add <folder> too | mem label <#s> <word> | mem @<word> | mem keep @<word> to <folder>")
        print("%sReview  %s  rate <#s|mem|here|path> <0-5|k|d|-> (kept outside the files, shown as *3 in every list)"
              " | review (status) | review *D [here] | review all | review fix | review missing | review forget missing"
              % (C["b"], C["x"]))
        print("          act on them: delete review *D here | move review *0 to <folder> | copy review *5 to <folder>"
              " | sort rating")
        print("%sReports %s  print [name] (save last result as checklist) | ticked [file] | export [csv] [file]"
              " | export html (web page with a treemap)" % (C["b"], C["x"]))
        print("%sSnap    %s  snap save [name] | snap [all] | snap delete <name|#> | snap auto on|off | compare <name|#|prev>"
              " [<name|#>] [html]" % (C["b"], C["x"]))
        print("%sHunt    %s  hunt | hunt new profile <name> | hunt edit profile <name> | hunt show profile <name> | hunt <name>   (copies what a"
              " saved profile finds; plan first)" % (C["b"], C["x"]))
        print("%sSeal    %s  seal <mem|#s|path> [to <file>] [remove] | unseal <file|#> [to <folder>] [list] | seal info"
              " <file> | seal register" % (C["b"], C["x"]))
        print("%sMeta    %s  meta <#s> | media/docs ... with artist=x camera=y author=z year>=2019 duration>10m | details"
              % (C["b"], C["x"]))
        print("%sDocs    %s  docs [pdf|word|excel|ppt|text] [n] [size] [name] [Ny] [new|old|name] [all] [contains <keywords>]"
              % (C["b"], C["x"]))
        print("%sMedia   %s  media [video|audio|image] [n] [size] [*name*] [Ny] [new|old|name] [all] | play <#s>"
              % (C["b"], C["x"]))
        print("%sOpen    %s  open <#|path> (default app / folder) | show <#|path> (Explorer, item selected)"
              "   - from any numbered list" % (C["b"], C["x"]))
        print("%sHash    %s  hash <#|file> [md5|sha1|sha256|all] | hash <#|file> <expected>   (.sha256 next to it is checked)"
              % (C["b"], C["x"]))
        print("%sDisk    %s  diskinfo [folder] | bench [quick|full] | bench history | threads [n|auto]"
              % (C["b"], C["x"]))
        print("%sChange  %s  delete <#s|all> | perma <#s> (no Bin) | move <#s|all|mem> [to] <folder> | copy <#s|all|mem> [to] <folder>"
              " | restore [batch]" % (C["b"], C["x"]))
        print("          cut <#s> | copy <#s>, then  paste [folder]  (in another folder) | move <#s> alone = holding folder")
        print("          last | last list | last <batch>  (where the last copy/move/paste/keep put things, numbered)"
              " | move last <folder>")
        print("          mkdir <name> | rename <#> <new name>")
        print("%sTidy    %s  rename <#s|all|mem> <rules> [dry] [system]   many at once, e.g. rename 1-20 replace \"IMG_\" \"Trip \""
              " | rename all \"{date} {name}\" | number | upper/lower/title | ext lower | tidy   (help rename)" % (C["b"], C["x"]))
        print("          undo [#] (take back the last file operation) | history [all|#] | tweak <#s> date from name|taken"
              " | tweak <#s> readonly on|off | hidden on|off")
        print("          longpaths [here|#|folder] (paths over 260 characters, names other programs trip on)")
        print("%sLock    %s  lock <#|folder|here> | unlock <#|folder|here> | lock register (right-click: Unlock with dsize)"
              "   (help lock)" % (C["b"], C["x"]))
        print("%sRestore %s  safepoint [note] (Windows restore point, admin) | safepoint list | safepoint auto on|off (off by"
              " default) | safepoint open | safepoint settings   (help safepoint)" % (C["b"], C["x"]))
        print("%sBin     %s  bin [C:] [words] [n|all] | bin restore <#s|all> [to <folder>] | bin delete <#s> | bin flush [C:]"
              % (C["b"], C["x"]))
        print("%sGather  %s  collect <mem|#s> [to <folder>] [move] [by <rule>|flat|tree] [fast] | bridge <mem|#s> [to <folder>]"
              " [symlink|hardlink|junction|shortcut] | unbridge <batch>" % (C["b"], C["x"]))
        print("          keep <mem [#s|@word]|#s> [to <folder>] [by <rule>|flat]   (copy, check, originals to the Bin)")
        print("          layout [source|type|date|year|day|drive|label|ext|flat|{type}/{yyyy}|reset]   (default flat)")
        print("%sIn use  %s  whouses <#|path|here|mem #> (programs using a file or folder) | close <#> (ask it to close)"
              " | end <#> (force; typed END phrase)" % (C["b"], C["x"]))
        print("%sSort    %s  sort <size|date|age|name|path|ext|type|files|rating> [asc|desc] (re-sort the list on screen)"
              " | lookup <words|\"part\\of\\path\"> (show matching rows, numbers kept)" % (C["b"], C["x"]))
        print("%sLimit   %s  add  limit [t|b] [s|a|d|n|f] [n]  to any list: ls limit t s 10 | inactive 2y limit b a 5"
              " (help limit)" % (C["b"], C["x"]))
        print("%sColours %s  colours | colours set <element> <#hex|name> | colours preview <palette> | colours load/save <file>"
              % (C["b"], C["x"]))
        print("%sSettings%s  anim [on|off] | glyphs [unicode|ascii|auto] | plain [on|off] | theme   (remembered between sessions)"
              % (C["b"], C["x"]))
        print("          wt [on|off|test|now] (double-click opens Windows Terminal) | admin (reopen as Administrator)")
        print("          console [dark|reader|campbell|large|off|reset|fonttest] (classic cmd window font + colours)")
        print("          version | quit       (help <command> for details%s)"
              % (", Tab completes commands, folders and drives" if T.tab else ""))
        print("Scanning is read-only. delete/move always show the list and need a typed confirmation.")

    def _help_basic(self, print):
        """Chokepoint Labs: plain help shows only the everyday commands and controls; help adv shows them all."""
        b, x = C["b"], C["x"]
        builtins.print("dsize %s - disk space auditor - the common commands" % VERSION)
        print("%sDrives  %s  drives | drive <#|letter> | or type a path on its own:  D:\\Photos" % (b, x))
        print("%sNavigate%s  ls | cd <#|name> | 3 or .. on its own | up | home | tree | rescan" % (b, x))
        print("%sAnalyse %s  top [n] | old [2y] | find <pattern>" % (b, x))
        print("%sClean   %s  dupes | empty | inactive <12m|2y>" % (b, x))
        print("%sOpen    %s  open <#> | show <#>   (from any numbered list)" % (b, x))
        print("%sSort    %s  sort size|date|name|ext [asc|desc] | lookup <words>   (the list on screen)" % (b, x))
        print("%sMemory  %s  mem | mem add <#s> | mem label <#s> <word> | mem paste | mem trace" % (b, x))
        print("%sKeep    %s  keep mem @<word> to <folder> [by type|by date|flat]   (copy, check, originals to the Bin)" % (b, x))
        print("%sReview  %s  rate <#s> <0-5|k|d> | review *D [here] | delete review *D here | review fix" % (b, x))
        print("%sBin     %s  bin (Recycle Bin) | bin restore <#s> | bin flush" % (b, x))
        print("%sChange  %s  copy <#s> <folder> | move <#s> <folder> | cut <#s> / paste | delete <#s> | perma <#s> | restore" % (b, x))
        print("          last  (what the last copy/move put where) | move last <folder>  (finish a move)")
        print("          rename <#s> <new name|rules> | mkdir <name> | undo  (the last file operation) | history")
        print("%sLock    %s  lock <#|folder> | unlock <#|folder>   (passphrase; help lock) | safepoint  (restore point)" % (b, x))
        print("%sReports %s  export html (web page with a treemap) | snap save <name> | compare <name>" % (b, x))
        print("%sSeal    %s  seal <#s|mem> to <file> | unseal <file>   (passphrase lock) | hunt <name>" % (b, x))
        print("%sGo back %s  prev | next  (back / forward through what you looked at) | goto <code>   (the code in the prompt)"
              % (b, x))
        print("%sSettings%s  anim [on|off] | plain [on|off] | colours | quit" % (b, x))
        print("More: help adv  (every command, with all options) | help <command>  (one command in detail, e.g.  help collect)")


VERSION_WORDS = ("version", "--version", "-v", "dsize --version", "dsize -v", "dsize version",
                 ".\\dsize --version", "dsize.cmd --version")


def version_text():
    """'dsize 1.9.1' plus which Python and which copy of dsize.py is running."""
    return "dsize %s\n  Python %s (%d-bit), %s\n  running %s\n  Chokepoint Labs. Dee can't swim, and won't say who he is." % (
        VERSION, platform.python_version(), 64 if sys.maxsize > 2 ** 32 else 32, platform.system() or "unknown OS",
        os.path.abspath(__file__))


def cache_path(root):
    tag = "".join(ch if ch.isalnum() else "_" for ch in norm_root(root)).strip("_") or "root"
    return os.path.join(data_dir(), "scan_%s.pkl" % tag)


def prev_path(cp):
    return cp[:-4] + ".prev.pkl"


def save_cache(cp, root, sc, rotate=True):
    with Busy("saving the scan"):          # 1.16.2: a big drive takes a few seconds here; show it isn't stuck
        saved = False
        try:
            if rotate and os.path.exists(cp):
                os.replace(cp, prev_path(cp))     # keep the previous scan for 'diff'
            tmp = cp + ".tmp"
            with open(tmp, "wb") as f:
                pickle.dump((root, sc), f, protocol=pickle.HIGHEST_PROTOCOL)
            os.replace(tmp, cp)
            saved = True
        except Exception as ex:
            print("(could not save scan cache: %s)" % ex)
        if rotate and not os.environ.get("DSIZE_NO_SNAP"):
            tag = snap_tag(sc.root)
            today = "auto-%s" % time.strftime("%Y-%m-%d")
            if not os.path.exists(snap_files(tag, today)[0]):     # 1.15: the first full scan of the day
                # 1.16.2: the snapshot is the same pickle, gzipped from the file just written (not pickled again)
                snap_auto(root, sc, from_file=cp if saved else None)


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
        out.append([root, DRIVE_KINDS.get(t, "drive"), "", None])

    def ask(row):
        # label and size; a sleeping network server or a dead mapped drive can take 20 s or more to say no
        label = ctypes.create_unicode_buffer(261)
        if k.GetVolumeInformationW(row[0], label, 261, None, None, None, None, 0):
            row[2] = label.value
        try:
            row[3] = DiskUsage(*shutil.disk_usage(row[0]))
        except OSError:
            row[3] = None
        row.append(True)                                   # answered
    # 1.16 (idea from rustyfiles' netprobe): all drives are asked at once, and one that doesn't answer within
    # 2.5 s is listed as not answering instead of holding up the list
    ths = [threading.Thread(target=ask, args=(row,), daemon=True) for row in out]
    for th in ths:
        th.start()
    deadline = time.time() + 2.5
    for th in ths:
        th.join(max(0.0, deadline - time.time()))
    rows = []
    for row in out:
        if len(row) < 5:
            rows.append((row[0], row[1], "(not answering)", None))
        else:
            rows.append(tuple(row[:4]))
    return rows


def show_drives(drives, current=None):
    print("%s    #  Drive  %-20s %-13s %9s %9s %9s  %-20s %s%s" % (C["b"], "Label", "Type", "Size", "Used", "Free",
                                                                   "", "Saved scan", C["x"]))
    for i, (root, kind, label, du) in enumerate(drives, 1):
        cp = cache_path(root)
        saved = time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(cp))) if os.path.exists(cp) else "-"
        mark = "*" if current and os.path.normcase(root) == os.path.normcase(current) else " "
        if du:
            frac = du.used / float(du.total or 1)
            col = drive_colour(frac)
            if col:         # 1.12.9 (Chokepoint Labs): the ENTIRE line amber at 75% full, red at 90%
                text = "  %s%2d  %-5s  %-20s %-13s %9s %9s %9s  %s %3.0f%%  %s" % (
                    mark, i, root, label[:20], kind, hs(du.total), hs(du.used), hs(du.free),
                    T.g("full") * int(max(0.0, min(1.0, frac)) * 15) + T.g("empty") * (15 - int(max(0.0, min(1.0, frac)) * 15)),
                    frac * 100, saved)
                print("%s%s%s" % (col, text, C["x"]))
            else:
                print("  %s%s  %-5s  %-20s %-13s %s %s %s  %s %3.0f%%  %s" % (
                    mark, T.num(i, 2), root, label[:20], kind, T.size(hs(du.total), 9), T.size(hs(du.used), 9),
                    T.size(hs(du.free), 9), bar(frac, 15), frac * 100, T.date(saved)))
        else:
            if label == "(not answering)":      # 1.16: didn't answer in 2.5 s (sleeping server, dead mapped drive)
                print("  %s%s  %s%-5s  %-20s %-13s  (not answering - server asleep or drive gone; skipped)%s" % (
                    mark, T.num(i, 2), C["d"], root, "", kind, C["x"]))
                continue
            print("  %s%s  %s%-5s  %-20s %-13s  (not ready - no disk inserted or no access)%s" % (
                mark, T.num(i, 2), C["d"], root, label[:20], kind, C["x"]))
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
        if ans.strip().lower() in VERSION_WORDS:
            print(version_text())
            continue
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
        with Busy("loading the saved scan"), open(cp, "rb") as f:
            root, sc = pickle.load(f)
        print("Loaded scan of %s from %s" % (sc.root, time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(cp)))))
        if getattr(sc, "usn", None) and load_settings().get("catchup") != "off":
            try:
                catch_up_saved(root, sc, cp, quiet=True)     # 1.16: only the folders Windows says changed
            except KeyboardInterrupt:
                print("  %s catch-up stopped - showing the saved scan as it was" % T.mark("warn"))
        if min_mb is not None and min_mb * 1024 * 1024 != sc.min_bytes:
            print("%sNote: this scan indexed files >= %s; --min only applies to a new scan.%s"
                  % (C["y"], hs(sc.min_bytes), C["x"]))
        return root, sc, cp
    if load:
        print("No saved scan of %s yet - scanning now." % norm_root(path))
    threads, how = pick_threads(path, SCAN_THREADS)
    sc = Scanner(path, 10 if min_mb is None else min_mb, threads=threads)
    sc.threads_how = how
    print(scan_header(sc))
    root = sc.scan()
    print(sc.done_line())
    save_cache(cp, root, sc)
    return root, sc, cp


def drive_kind(path):
    """'local disk', 'USB/removable', 'network'... for the drive holding path ('' when unknown)."""
    if not IS_WIN:
        return ""
    try:
        import ctypes
        d = os.path.splitdrive(os.path.abspath(path))[0]
        if d.startswith("\\\\"):
            return "network"
        return DRIVE_KINDS.get(ctypes.windll.kernel32.GetDriveTypeW(d + "\\"), "")
    except Exception:
        return ""


# ---------- drive details, thread choice, disk speed test (1.11) ----------
BUS_TYPES = {1: "SCSI", 2: "ATAPI", 3: "ATA", 4: "FireWire", 5: "SSA", 6: "Fibre Channel", 7: "USB", 8: "RAID",
             9: "iSCSI", 10: "SAS", 11: "SATA", 12: "SD", 13: "MMC", 14: "virtual", 15: "virtual disk file",
             16: "Storage Spaces", 17: "NVMe", 18: "SCM", 19: "UFS"}
# Threads per drive type when the user hasn't chosen. Measured 2026-12-05 (tools/bench_scan.py, Linux): with a
# folder listing that waits on the network (2 ms per folder) 8 threads were 3.7x faster; on a local disk whose
# listings come back at once, 4+ threads were up to 5x SLOWER (the workers queue for Python's interpreter lock).
# So local drives stay at 1 until Windows measurements say otherwise; 'threads 8' or --threads 8 tries more.
# Windows, Chokepoint Labs' PC (1.11 test, 2026-12-05): NVMe SSD C:\Users best with 4 threads at only 1.44x (8: 1.42x,
# 16: 1.39x); Storage Spaces SSD E: 2+ threads about 2x SLOWER (0.5x); USB stick no difference. A gain on one drive
# and a loss on another did not justify a new default, so local drives stay at 1 (decided for 1.12).
AUTO_THREADS = {"ssd": 1, "hdd": 1, "network": 8, "removable": 1, "unknown": 1}
NETWORK_FS = {"nfs", "nfs4", "cifs", "smb3", "smbfs", "sshfs", "fuse.sshfs", "9p", "afs", "ceph", "glusterfs",
              "fuse.rclone", "davfs", "fuse.s3fs"}
IOCTL_STORAGE_QUERY_PROPERTY = 0x2D1400
IOCTL_STORAGE_GET_DEVICE_NUMBER = 0x2D1080
_media_cache = {}


def _cstr(raw, off):
    """Zero-terminated ASCII text at off in a descriptor ('' for offset 0)."""
    if not off or off >= len(raw):
        return ""
    end = raw.find(b"\0", off)
    return raw[off:end if end >= 0 else len(raw)].decode("ascii", "replace").strip()


def parse_device_descriptor(raw):
    """STORAGE_DEVICE_DESCRIPTOR -> {'model', 'firmware', 'bus', 'removable'}; the serial number is left out."""
    if len(raw) < 36:
        return {}
    removable = raw[10]
    vend, prod, rev, _serial, bus = _st.unpack_from("<5I", raw, 12)
    model = " ".join(x for x in (_cstr(raw, vend), _cstr(raw, prod)) if x)
    return {"model": " ".join(model.split()), "firmware": _cstr(raw, rev), "bus": BUS_TYPES.get(bus, ""),
            "removable": bool(removable)}


def parse_temperature(raw):
    """STORAGE_TEMPERATURE_DATA_DESCRIPTOR -> degrees C of the first sensor, or None."""
    if len(raw) < 28:
        return None
    count = _st.unpack_from("<H", raw, 12)[0]
    if not count:
        return None
    t = _st.unpack_from("<h", raw, 26)[0]
    return t if -40 < t < 150 else None


def _win_query(h, prop, size=1024):
    """IOCTL_STORAGE_QUERY_PROPERTY (standard query) on an open handle -> raw bytes or None."""
    import ctypes
    from ctypes import wintypes
    k = ctypes.windll.kernel32
    k.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                  ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    k.DeviceIoControl.restype = wintypes.BOOL
    q = (ctypes.c_ubyte * 12)()
    _st.pack_into("<II", q, 0, prop, 0)         # PropertyId, PropertyStandardQuery
    out = (ctypes.c_ubyte * size)()
    got = wintypes.DWORD(0)
    if not k.DeviceIoControl(h, IOCTL_STORAGE_QUERY_PROPERTY, q, 12, out, size, ctypes.byref(got), None):
        return None
    return bytes(out[:got.value])


def _win_open_device(name):
    """Handle with no access rights (enough for property queries, no Administrator needed), or None."""
    import ctypes
    from ctypes import wintypes
    k = ctypes.windll.kernel32
    k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                              wintypes.DWORD, wintypes.HANDLE]
    k.CreateFileW.restype = wintypes.HANDLE
    h = k.CreateFileW(name, 0, 3, None, 3, 0, None)          # share read+write, OPEN_EXISTING
    if not h or h == wintypes.HANDLE(-1).value:
        return None
    return h


def _win_close(h):
    import ctypes
    from ctypes import wintypes
    ctypes.windll.kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    ctypes.windll.kernel32.CloseHandle(h)


def _win_volume(path):
    """(volume root like 'D:\\' or '\\\\server\\share\\', device name for CreateFileW or None)."""
    import ctypes
    k = ctypes.windll.kernel32
    buf = ctypes.create_unicode_buffer(1024)
    p = disp(os.path.abspath(disp(path)))
    if not k.GetVolumePathNameW(p, buf, 1024):
        d = os.path.splitdrive(p)[0]
        return (d + "\\" if d else p), None
    root = buf.value if buf.value.endswith("\\") else buf.value + "\\"
    if root.startswith("\\\\") and not root.startswith("\\\\?\\"):
        return root, None                                        # UNC share
    if len(root) == 3 and root[1] == ":":
        return root, "\\\\.\\" + root[:2]
    vol = ctypes.create_unicode_buffer(100)
    if k.GetVolumeNameForVolumeMountPointW(root, vol, 100):
        return root, vol.value.rstrip("\\")                     # folder mount point
    return root, None


def _disk_info_windows(path, info):
    import ctypes
    from ctypes import wintypes
    k = ctypes.windll.kernel32
    k.SetErrorMode(1)
    root, dev = _win_volume(path)
    info["root"] = root
    t = k.GetDriveTypeW(root)
    info["drive_type"] = DRIVE_KINDS.get(t, "")
    label, fs = ctypes.create_unicode_buffer(261), ctypes.create_unicode_buffer(261)
    if k.GetVolumeInformationW(root, label, 261, None, None, None, fs, 261):
        info["label"], info["fs"] = label.value, fs.value
    spc, bps, fr, tot = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
    if k.GetDiskFreeSpaceW(root, ctypes.byref(spc), ctypes.byref(bps), ctypes.byref(fr), ctypes.byref(tot)):
        info["cluster"] = spc.value * bps.value
        info["logical_sector"] = bps.value
    if t == 4 or root.startswith("\\\\") and not root.startswith("\\\\?\\"):
        info["kind"] = "network"
        return info
    if t == 5:
        info["kind"] = "unknown"
        info["bus"] = "CD/DVD"
        return info
    if t == 6:
        info["kind"] = "ssd"
        info["bus"] = "RAM disk"
        return info
    if dev is None:
        return info
    h = _win_open_device(dev)
    if h is None:
        return info
    try:
        raw = _win_query(h, 0)                       # StorageDeviceProperty
        if raw:
            info.update(parse_device_descriptor(raw))
        raw = _win_query(h, 7)                       # StorageDeviceSeekPenaltyProperty
        if raw and len(raw) >= 9:
            info["seek_penalty"] = bool(raw[8])
        raw = _win_query(h, 8)                       # StorageDeviceTrimProperty
        if raw and len(raw) >= 9:
            info["trim"] = bool(raw[8])
        raw = _win_query(h, 6)                       # StorageAccessAlignmentProperty
        if raw and len(raw) >= 24:
            info["logical_sector"], info["physical_sector"] = _st.unpack_from("<II", raw, 16)
        raw = _win_query(h, 52)                      # StorageDeviceTemperatureProperty (Windows 10+)
        temp = parse_temperature(raw) if raw else None
        if temp is None:
            # the volume may not pass it on: ask the physical disk the volume lives on
            num = (ctypes.c_ubyte * 12)()
            got = wintypes.DWORD(0)
            if k.DeviceIoControl(h, IOCTL_STORAGE_GET_DEVICE_NUMBER, None, 0, num, 12, ctypes.byref(got), None):
                h2 = _win_open_device("\\\\.\\PhysicalDrive%d" % _st.unpack_from("<I", num, 4)[0])
                if h2 is not None:
                    try:
                        raw = _win_query(h2, 52)
                        temp = parse_temperature(raw) if raw else None
                    finally:
                        _win_close(h2)
        if temp is not None:
            info["temp"] = temp
    finally:
        _win_close(h)
    if t == 2 and info.get("seek_penalty") is None:
        info["kind"] = "removable"
    elif info.get("seek_penalty") is True:
        info["kind"] = "hdd"
    elif info.get("seek_penalty") is False:
        info["kind"] = "ssd"
    elif t == 2:
        info["kind"] = "removable"
    if t == 2 and info.get("bus") in ("USB", "SD", "MMC") and info["kind"] == "ssd":
        info["kind"] = "removable"        # USB sticks and SD cards have no seek penalty but are slow
    return info


def _disk_info_linux(path, info):
    p = os.path.realpath(path)
    best = ("", "")
    try:
        with open("/proc/mounts") as f:
            for line in f:
                bits = line.split()
                if len(bits) < 3:
                    continue
                mnt = bits[1].replace("\\040", " ")
                if (p == mnt or p.startswith(mnt.rstrip("/") + "/")) and len(mnt) >= len(best[0]):
                    best = (mnt, bits[2])
    except OSError:
        pass
    info["root"], info["fs"] = best[0] or "/", best[1]
    try:
        sv = os.statvfs(p)
        info["cluster"] = sv.f_bsize
    except (OSError, AttributeError):
        pass
    if best[1] in NETWORK_FS:
        info["kind"] = "network"
        return info
    try:
        st = os.stat(p)
        sys_dev = os.path.realpath("/sys/dev/block/%d:%d" % (os.major(st.st_dev), os.minor(st.st_dev)))
        if not os.path.isdir(sys_dev):
            return info
        if os.path.exists(os.path.join(sys_dev, "partition")):
            sys_dev = os.path.dirname(sys_dev)

        def rd(*rel):
            try:
                with open(os.path.join(sys_dev, *rel)) as f:
                    return f.read().strip()
            except OSError:
                return ""
        rot = rd("queue", "rotational")
        name = os.path.basename(sys_dev)
        info["model"] = " ".join(x for x in (rd("device", "vendor"), rd("device", "model")) if x and not x.startswith("0x"))
        info["firmware"] = rd("device", "rev") or rd("device", "firmware_rev")
        info["bus"] = "NVMe" if name.startswith("nvme") else "USB" if "/usb" in sys_dev else \
            "SD/MMC" if name.startswith("mmcblk") else "virtual" if name.startswith(("vd", "xvd", "loop")) else ""
        info["removable"] = rd("removable") == "1"
        if rd("queue", "logical_block_size"):
            info["logical_sector"] = int(rd("queue", "logical_block_size"))
            info["physical_sector"] = int(rd("queue", "physical_block_size") or 0) or None
        dg = rd("queue", "discard_granularity")
        info["trim"] = bool(dg and dg != "0")
        if rot in ("0", "1"):
            info["seek_penalty"] = rot == "1"
            info["kind"] = "hdd" if rot == "1" else "ssd"
        if info["removable"] or info["bus"] in ("USB", "SD/MMC") and info.get("kind") == "ssd":
            info["kind"] = "removable"
    except (OSError, ValueError, AttributeError):
        pass
    return info


def disk_info(path, fresh=False):
    """What dsize can tell about the drive holding path, without Administrator rights. Keys (all optional):
    kind ssd|hdd|network|removable|unknown, bus, model, firmware, removable, seek_penalty, trim, root, label,
    fs, cluster, logical_sector, physical_sector, temp, total, free. Never raises."""
    key = os.path.normcase(os.path.abspath(disp(path)))
    if not fresh and key in _media_cache:
        return dict(_media_cache[key])
    info = {"kind": "unknown"}
    try:
        if IS_WIN:
            _disk_info_windows(path, info)
        elif sys.platform.startswith("linux"):
            _disk_info_linux(path, info)
    except Exception:
        pass
    try:
        du = shutil.disk_usage(disp(path))
        info["total"], info["free"] = du.total, du.free
    except OSError:
        pass
    _media_cache[key] = dict(info)
    return info


def media_label(info):
    """'SSD (NVMe)', 'HDD (SATA)', 'network', 'USB/removable', 'drive type unknown'."""
    kind, bus = info.get("kind", "unknown"), info.get("bus", "")
    if kind in ("ssd", "hdd"):
        return "%s (%s)" % (kind.upper(), bus) if bus else kind.upper()
    if kind == "network":
        return "network"
    if kind == "removable":
        return "%s removable" % bus if bus else "USB/removable"
    return "drive type unknown"


def pick_threads(path, wanted=None):
    """(threads, how): a number the user chose, else the default for the drive type
    (AUTO_THREADS: network shares 8, local drives 1 until Windows measurements say otherwise)."""
    if wanted:
        return max(1, min(64, int(wanted))), "chosen"
    return AUTO_THREADS.get(disk_info(path).get("kind", "unknown"), 1), "auto"


# --- disk speed test (bench) ---
BENCH_SIZES = {"quick": 256 * 1024 * 1024, "full": 1024 * 1024 * 1024}
BENCH_RANDOM_SECONDS = {"quick": 3.0, "full": 8.0}
BENCH_SPARE = 2 * 1024 * 1024 * 1024        # always leave this much free on top of the test file
BENCH_TESTS = (("seq_write", "seq write"), ("seq_read", "seq read"), ("rnd_read", "4K read"), ("rnd_write", "4K write"))
BENCH_OK_REASONS = ("drive root", "user profile folder", "a main user folder - pick items inside it instead",
                    "dsize's own folder")


def bench_place(folder):
    """Where the test file may go: (folder, None) or (None, why not). The current folder, unless it is a system
    folder (then <drive>:\\_dsize_bench\\). Cloud-synced folders are refused: the file would be uploaded."""
    folder = os.path.abspath(disp(folder))
    svc = cloud_service(folder)
    if svc:
        return None, "%s is synced by %s - the test file would be uploaded. cd to a folder outside it." % (folder, svc)
    p = folder
    while True:
        why = protected_reason(p)
        if why == "system or home folder" and os.path.normcase(p).split(os.sep)[1:2] == ["home"]:
            why = None                       # Linux/macOS home folders are fine for a test file
        if why and why not in BENCH_OK_REASONS:
            drive = os.path.splitdrive(folder)[0]
            return os.path.join(drive + os.sep if drive else os.sep, "_dsize_bench"), None
        up = os.path.dirname(p)
        if up == p:
            break
        p = up
    return folder, None


class _BenchFile(object):
    """The speed-test file. Created new (never replaces anything) and deleted when closed.
    Windows: CreateFileW with CREATE_NEW, FILE_FLAG_NO_BUFFERING | WRITE_THROUGH (disk speed, not memory speed)
    and DELETE_ON_CLOSE (Windows removes it even after a crash); page-aligned buffers from VirtualAlloc.
    Elsewhere, or where unbuffered I/O is refused (some network shares): normal I/O with fsync, and on Linux the
    cache is dropped with posix_fadvise before reading; otherwise results are marked 'cached'."""
    def __init__(self, folder, block=1 << 20, small=4096):
        self.path = os.path.join(folder, "_dsize_bench_%s.tmp" % os.urandom(4).hex())
        self.block, self.small = block, small
        self.cached = False
        self.h = self.fd = None
        self.win = False
        if IS_WIN:
            try:
                self._open_win()
                self.win = True
            except OSError as ex:
                if getattr(ex, "winerror", None) in (5, 80, 183):     # access denied / file exists: not a cache issue
                    raise
                self.h = None
        if not self.win:
            flags = os.O_RDWR | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0) | getattr(os, "O_TEMPORARY", 0)
            self.fd = os.open(self.path, flags, 0o600)
            self.cached = not hasattr(os, "posix_fadvise")
            self.data = os.urandom(block)
            self.sdata = os.urandom(small)

    def _open_win(self):
        import ctypes
        from ctypes import wintypes
        k = ctypes.windll.kernel32
        k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                  wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        k.CreateFileW.restype = wintypes.HANDLE
        k.VirtualAlloc.argtypes = [ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD, wintypes.DWORD]
        k.VirtualAlloc.restype = ctypes.c_void_p
        k.VirtualFree.argtypes = [ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD]
        k.ReadFile.argtypes = k.WriteFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                                                      ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
        k.SetFilePointerEx.argtypes = [wintypes.HANDLE, ctypes.c_longlong, ctypes.c_void_p, wintypes.DWORD]
        k.FlushFileBuffers.argtypes = k.CloseHandle.argtypes = [wintypes.HANDLE]
        GENERIC_RW = 0x80000000 | 0x40000000
        CREATE_NEW = 1
        flags = 0x20000000 | 0x80000000 | 0x04000000 | 0x80    # NO_BUFFERING, WRITE_THROUGH, DELETE_ON_CLOSE, NORMAL
        h = k.CreateFileW(lp(self.path), GENERIC_RW, 0, None, CREATE_NEW, flags, None)
        if not h or h == wintypes.HANDLE(-1).value:
            raise ctypes.WinError()
        self.h, self.k = h, k
        self.buf = k.VirtualAlloc(None, self.block, 0x3000, 4)    # MEM_COMMIT|MEM_RESERVE, PAGE_READWRITE
        self.sbuf = k.VirtualAlloc(None, max(self.small, 4096), 0x3000, 4)
        if not self.buf or not self.sbuf:
            self.close()
            raise MemoryError("no memory for the test buffers")
        ctypes.memmove(self.buf, os.urandom(self.block), self.block)
        ctypes.memmove(self.sbuf, os.urandom(self.small), self.small)
        self._n = wintypes.DWORD(0)

    def seek(self, off):
        if self.win:
            if not self.k.SetFilePointerEx(self.h, off, None, 0):
                import ctypes
                raise ctypes.WinError()
        else:
            os.lseek(self.fd, off, 0)

    def _io(self, fn, buf, n):
        import ctypes
        if not fn(self.h, buf, n, ctypes.byref(self._n), None) or self._n.value != n:
            raise ctypes.WinError()

    def write(self, small=False):
        if self.win:
            self._io(self.k.WriteFile, self.sbuf if small else self.buf, self.small if small else self.block)
        else:
            os.write(self.fd, self.sdata if small else self.data)
            if small:
                os.fsync(self.fd)       # each 4K write must reach the disk, as with WRITE_THROUGH

    def read(self, small=False):
        if self.win:
            self._io(self.k.ReadFile, self.sbuf if small else self.buf, self.small if small else self.block)
        else:
            os.read(self.fd, self.small if small else self.block)

    def sync(self):
        if self.win:
            self.k.FlushFileBuffers(self.h)
        else:
            os.fsync(self.fd)

    def drop_cache(self, size):
        """Make the next reads come from the disk (unbuffered handles never cache)."""
        if not self.win and hasattr(os, "posix_fadvise"):
            try:
                os.fsync(self.fd)
                os.posix_fadvise(self.fd, 0, size, os.POSIX_FADV_DONTNEED)
            except OSError:
                self.cached = True

    def close(self):
        """Close and delete. Returns True when the file is gone."""
        if self.win and self.h is not None:
            self.k.CloseHandle(self.h)              # DELETE_ON_CLOSE removes it here
            self.h = None
            for b in ("buf", "sbuf"):
                if getattr(self, b, None):
                    self.k.VirtualFree(getattr(self, b), 0, 0x8000)
                    setattr(self, b, None)
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = None
        for _ in range(5):
            if not os.path.exists(lp(self.path)):
                return True
            try:
                os.remove(lp(self.path))
            except OSError:
                time.sleep(0.2)
        return not os.path.exists(lp(self.path))


def run_bench(bf, size, rnd_seconds, on_progress=None, stop=None):
    """Run the four tests on an open _BenchFile. Returns {test: {'mbs', 'iops', 'ms'}}.
    on_progress(test, frac, mbs) is called often; KeyboardInterrupt passes through (the caller closes bf)."""
    import random
    res = {}
    blocks = max(1, size // bf.block)
    size = blocks * bf.block

    def seq(test, op):
        bf.seek(0)
        t0 = last = time.perf_counter()
        for i in range(blocks):
            op()
            now = time.perf_counter()
            if on_progress and now - last > 0.05:
                last = now
                on_progress(test, (i + 1) / float(blocks), (i + 1) * bf.block / max(now - t0, 1e-6) / 1e6)
        if test == "seq_write":
            bf.sync()
        el = max(time.perf_counter() - t0, 1e-6)
        res[test] = {"mbs": size / el / 1e6, "secs": el}

    def rnd(test, op):
        slots = size // bf.small
        rng = random.Random(1)
        n = 0
        t0 = last = time.perf_counter()
        while True:
            bf.seek(rng.randrange(slots) * bf.small)
            op()
            n += 1
            now = time.perf_counter()
            el = now - t0
            if el >= rnd_seconds or n >= slots:
                break
            if on_progress and now - last > 0.05:
                last = now
                on_progress(test, el / rnd_seconds, n * bf.small / el / 1e6)
        el = max(time.perf_counter() - t0, 1e-6)
        res[test] = {"mbs": n * bf.small / el / 1e6, "iops": n / el, "ms": el * 1000.0 / n}

    seq("seq_write", lambda: bf.write())
    bf.drop_cache(size)
    seq("seq_read", lambda: bf.read())
    bf.drop_cache(size)
    rnd("rnd_read", lambda: bf.read(True))
    rnd("rnd_write", lambda: bf.write(True))
    return res


def bench_history_path():
    return os.path.join(data_dir(), "bench.json")


def load_bench_history():
    try:
        with open(bench_history_path(), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def save_bench_result(rec):
    hist = load_bench_history()
    hist.append(rec)
    try:
        p = bench_history_path()
        with open(p + ".tmp", "w", encoding="utf-8") as f:
            json.dump(hist[-200:], f, indent=1)
        os.replace(p + ".tmp", p)
    except OSError:
        pass


SCAN_THREADS = None       # 1.11: threads the user chose (--threads, or 'threads' inside dsize); None = by drive type


def scan_header(sc):
    """Header line: ▸ C:\\  local disk · SSD (NVMe) · 8 threads · 238.4 GB used  (read-only, Ctrl+C to stop)"""
    dot = " %s " % T.g("dot")
    n = getattr(sc, "threads", 1)
    thr = "1 thread" if n == 1 else "%d threads" % n
    head = [x for x in (drive_kind(sc.root),) if x]
    tail = [thr] + (["%s used" % hs(sc.target)] if sc.target else [])
    return "%s %s  %s%s%s  %s" % (T.c("brand.1", T.g("bullet")), T.c("eyes", sc.root),
                                  T.c("meta", dot.join(head) + dot) if head else "",
                                  T.c("eyes", media_label(disk_info(sc.root))), T.c("meta", dot + dot.join(tail)),
                                  T.c("meta", "(read-only, Ctrl+C to stop)"))


def main():
    ap = argparse.ArgumentParser(description="Lightweight disk space auditor.")
    ap.add_argument("path", nargs="*", help="drive(s) or folder(s) to scan; leave out to pick from a list")
    ap.add_argument("--load", action="store_true", help="reuse the last saved scan instead of rescanning")
    ap.add_argument("--min", type=float, default=None, help="index files >= this many MB (default 10)")
    ap.add_argument("--version", "-v", "-V", action="store_true", help="show the version and exit")
    ap.add_argument("--threads", metavar="N|auto", default=None,
                    help="folders read at once while scanning: 1 = one at a time (as in 1.10), "
                         "auto = by drive type: network share 8, local drive 1 (default; inside: threads)")
    look = ap.add_argument_group("look and feel")
    look.add_argument("--plain", action="store_true", help="no colour, no animation, no splash, plain ASCII text")
    look.add_argument("--no-splash", action="store_true", help="skip the start-up animation")
    look.add_argument("--glyphs", choices=("unicode", "ascii", "auto"), help="force Dee's Unicode or ASCII look")
    look.add_argument("--anim", dest="anim", action="store_true", default=None,
                      help="animate Dee and the splash (the default in a console)")
    look.add_argument("--no-anim", dest="anim", action="store_false",
                      help="no animation (results and colours stay); inside dsize: anim off")
    look.add_argument("--fancy", action="store_true", help=argparse.SUPPRESS)     # 1.10 name for --anim
    look.add_argument("--tab", dest="tab", action="store_true", default=None, help="turn Tab completion on")
    look.add_argument("--no-tab", dest="tab", action="store_false", help="turn Tab completion off")
    look.add_argument("--no-wt", action="store_true",
                      help="double-click starts stay in this window instead of Windows Terminal (inside: wt off)")
    look.add_argument("--console", choices=tuple(CONSOLE_PRESETS) + ("off",),
                      help="classic cmd window only: font/colour preset while dsize runs (inside: console)")
    ap.add_argument("--from-admin", action="store_true", help=argparse.SUPPRESS)   # started by the admin command
    ap.add_argument("--hunt", nargs="?", const="", metavar="PROFILE",
                    help="run a saved hunt profile (hunts folder) in this visible window: plan, Enter, report")
    ap.add_argument("--auto", action="store_true",
                    help="with --hunt: a visible 5-second countdown instead of pressing Enter (any key cancels)")
    ap.add_argument("--unseal", metavar="FILE.dee", help="open a sealed .dee file (what a double-click runs)")
    ap.add_argument("--unlock", metavar="FOLDER", help="unlock a folder locked by dsize (what 'Unlock with dsize' runs)")
    look.add_argument("--theme-test", action="store_true", help="show colours, glyphs and every Dee state, then exit")
    # DSIZE_OPTIONS keeps look-and-feel flags for double-click starts, e.g.  setx DSIZE_OPTIONS "--plain"
    extra = os.environ.get("DSIZE_OPTIONS", "").split()
    a = ap.parse_args(extra + sys.argv[1:])
    if open_in_terminal(sys.argv[1:], a.no_wt):
        return
    saved = load_settings()
    start_console(a.console or saved.get("console"))   # 1.12.7: classic window only, put back on quit        # anim / glyphs / plain chosen inside dsize earlier; flags on the command line win
    anim = a.anim if a.anim is not None else True if a.fancy else saved.get("anim")
    T.setup(plain=a.plain or bool(saved.get("plain")),
            glyphs=None if a.glyphs == "auto" else a.glyphs or saved.get("glyphs"),
            splash=not a.no_splash, tab=a.tab, anim=anim)
    T.apply_colours(saved.get("colours"))         # 1.12.8: your own colours (colours set / load / preview)
    if a.version:
        print(version_text())
        return
    global SCAN_THREADS
    th = (a.threads or "").strip().lower()
    if th and th != "auto":
        if not th.isdigit() or not 1 <= int(th) <= 64:
            print("--threads takes 1 to 64, or auto.")
            return
        SCAN_THREADS = int(th)
    elif not th and isinstance(saved.get("threads"), int) and 1 <= saved["threads"] <= 64:
        SCAN_THREADS = saved["threads"]
    if a.theme_test:
        T.test_screen()
        return
    if a.unseal:
        cli_unseal(a.unseal)
        return
    if a.unlock:
        cli_unlock(a.unlock)
        return
    if a.hunt is not None:
        T.splash = True
        T.show_splash()                  # Hunter always shows the splash, its plan and its report (spec 11)
        hunt_cli(a.hunt, auto=a.auto)
        if interactive():                # the window stays open until the owner has read the result
            try:
                input("\nPress Enter to close. ")
            except (EOFError, KeyboardInterrupt):
                pass
        return

    sys.setrecursionlimit(10000)
    T.show_splash()
    if IS_WIN:
        try:
            import ctypes
            if not ctypes.windll.shell32.IsUserAnAdmin() and a.from_admin:
                print("%sWindows started this window WITHOUT Administrator rights (this account can't get them, or"
                      " UAC is off). Folders it can't read are counted as unreadable.%s" % (C["y"], C["x"]))
            elif not ctypes.windll.shell32.IsUserAnAdmin():
                print(T.hint("Tip: run as Administrator for a complete scan: type  admin  inside dsize, or use"
                             " dsize-admin.cmd."))
        except Exception:
            pass
    picks = [(p, a.load) for p in a.path] if a.path else pick_start(a.load)
    opened = []
    for p, load in picks:
        try:
            opened.append(open_scan(p, load, a.min))
        except KeyboardInterrupt:
            break
    if not opened:
        return
    b = Browser(*opened[0], min_mb=a.min)
    for root, sc, cp in opened[1:]:
        b.scans[os.path.normcase(sc.root)] = (root, sc, cp)
    print()
    b.do_info("")
    if len(opened) > 1:
        print("\n%sScanned: %s. Showing %s%s - %s" % (C["g"], ", ".join(o[1].root for o in opened), opened[0][1].root,
                                                 C["x"], T.hint("switch with:  drive <letter>   (drives lists them all)")))
    print("\n" + T.hint("Type  help  for commands.") + "\n")
    b.onecmd("ls")                 # 1.12.1: through onecmd, so the first list gets its view code
    try:
        b.cmdloop()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
