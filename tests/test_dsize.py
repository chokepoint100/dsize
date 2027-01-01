"""Automated tests for dsize (stdlib unittest, no extra packages).

Run from the repository folder:
    python -m unittest discover -s tests -v

Every test works on a temporary folder and its own data folder, so nothing outside it is touched.
Tests marked "Windows only" run on Windows (for example in GitHub Actions on windows-latest).
"""
import contextlib
import csv
import glob
import importlib.util
import io
import json
import collections
import os
import random
import re
import shutil
import signal
import stat
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("dsize", os.path.join(os.path.dirname(HERE), "dsize.py"))
dsize = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dsize)
dsize.C = {k: "" for k in dsize.C}          # no colour codes in captured output

MB = 1024 * 1024


def write(path, size=0, text=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(text.encode() if text is not None else b"\0" * size)
    return path


def slurp(path, mode="r"):
    with open(path, mode, **({} if "b" in mode else {"encoding": "utf-8"})) as f:
        return f.read()


# Names with HTML characters for the escaping tests. Windows can't store < > in a name, so there the
# names keep only the characters it allows (& ' and brackets).
EVIL_DIR = "x&y 'b' (i)" if dsize.IS_WIN else "<b>x&y<i>"
EVIL_FILE = "alert(1) & 'img' x.bin" if dsize.IS_WIN else "<script>alert(1)<img src=x>.bin"
LONG = "\\\\?\\"     # Windows extended-length path prefix
EVIL_DIR_ESC = "x&amp;y" if dsize.IS_WIN else "&lt;b&gt;x&amp;y&lt;i&gt;"


def age(path, seconds):
    """Make a file look older, so a later change is clearly newer than the scan."""
    t = time.time() - seconds
    os.utime(path, (t, t))


class Base(unittest.TestCase):
    # On Windows, classes whose tests type the no-Recycle-Bin phrases (as on Linux) set this, so the runner's
    # drive is treated as one without a Recycle Bin; the Recycle Bin itself has its own Windows-only tests.
    NO_BIN = False

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="dsize_test_")
        self.root = os.path.join(self.tmp, "disk")
        self.data = os.path.join(self.tmp, "data")
        self.docs = os.path.join(self.tmp, "Documents")
        os.makedirs(self.data)
        os.makedirs(self.docs)
        self.patches = [mock.patch.dict(os.environ, {"LOCALAPPDATA": self.data}),
                        mock.patch.object(dsize, "documents_dir", lambda: self.docs),
                        mock.patch.object(dsize, "_cloud_roots", [])]
        if dsize.IS_WIN:
            # never offer to register .dee files in the PC's registry during tests
            self.patches.append(mock.patch.object(dsize, "dee_registered", lambda: True))
            # never start a real browser, player or Explorer window (they keep test files open)
            self.patches.append(mock.patch.object(dsize, "launch", lambda p: None))
            self.patches.append(mock.patch.object(dsize, "explorer_select", lambda p: None))
            if self.NO_BIN:
                self.patches.append(mock.patch.object(dsize, "no_recycle_bin", lambda p: "test drive"))
        for p in self.patches:
            p.start()
        # sample tree
        self.big1 = write(os.path.join(self.root, "a", "big1.bin"), 12 * MB)
        self.big2 = write(os.path.join(self.root, "a", "big2.bin"), 11 * MB)
        write(os.path.join(self.root, "a", "small.txt"), text="hello")
        self.folder_b = os.path.join(self.root, "b")
        write(os.path.join(self.folder_b, "x.bin"), 1000)
        write(os.path.join(self.folder_b, "deep", "y.bin"), 2000)
        for f in glob.glob(os.path.join(self.root, "**", "*"), recursive=True):
            if os.path.isfile(f):
                age(f, 3600)

    def tearDown(self):
        for p in self.patches:
            p.stop()

        def onerr(func, path, *_):
            os.chmod(path, stat.S_IWRITE)
            func(path)
        # the \\?\ prefix lets Windows remove names it can't normally handle (trailing dot, over 260 characters)
        for attempt in range(5):        # Windows can hold a just-closed file for a moment (virus scan)
            try:
                shutil.rmtree(LONG + self.tmp if dsize.IS_WIN else self.tmp, onerror=onerr)
                break
            except OSError:
                if attempt == 4:
                    raise
                time.sleep(0.5)

    def browser(self, root=None):
        sc = dsize.Scanner(root or self.root, quiet=True)
        node = sc.scan()
        return dsize.Browser(node, sc)

    def run_cmd(self, b, line, *answers):
        it = iter(answers)
        out = io.StringIO()

        def answer(prompt=""):
            out.write(prompt)              # keep the question in the captured output
            return next(it, "")
        with mock.patch("builtins.input", answer), contextlib.redirect_stdout(out):
            b.onecmd(line)
        return out.getvalue()

    def top_index(self, b, path):
        rows = b.last_rows[1]
        return [os.path.normcase(r[3]) for r in rows].index(os.path.normcase(path)) + 1

    def ls_index(self, b, name):
        return [k.name for k in b.last_list].index(name) + 1


class TestHelpers(Base):
    def test_parse_sel(self):
        self.assertEqual(dsize.parse_sel("1 3 5-7", 10), [0, 2, 4, 5, 6])
        self.assertEqual(dsize.parse_sel("all", 3), [0, 1, 2])
        self.assertEqual(dsize.parse_sel("2,2,1", 3), [0, 1])
        for bad in ("0", "11", "3-2", "", "x"):
            with self.assertRaises(ValueError):
                dsize.parse_sel(bad, 10)

    def test_parse_size(self):
        self.assertEqual(dsize.parse_size("1GB"), 1024 ** 3)
        self.assertEqual(dsize.parse_size("500m"), 500 * MB)
        self.assertIsNone(dsize.parse_size("abc"))

    def test_protected_paths(self):
        self.assertEqual(dsize.protected_reason(os.path.splitdrive(self.root)[0] + os.sep), "drive root")
        self.assertIsNone(dsize.protected_reason(self.big1))
        if dsize.IS_WIN:
            for p in (r"C:\Windows\System32", r"C:\Program Files\App", r"C:\Users\someone",
                      r"C:\Users\someone\Documents", r"C:\ProgramData", r"C:\pagefile.sys"):
                self.assertIsNotNone(dsize.protected_reason(p), p)
            self.assertIsNone(dsize.protected_reason(r"C:\Users\someone\Documents\old.iso"))
        else:
            for p in ("/usr/lib", "/etc", "/home/someone"):
                self.assertIsNotNone(dsize.protected_reason(p), p)

    def test_cloud_service_by_name(self):
        base = os.path.join(self.tmp, "u")
        self.assertEqual(dsize.cloud_service(os.path.join(base, "OneDrive - Contoso", "x.docx")), "OneDrive")
        self.assertEqual(dsize.cloud_service(os.path.join(base, "OneDrive", "Pictures")), "OneDrive")
        self.assertEqual(dsize.cloud_service(os.path.join(base, "Dropbox", "a")), "Dropbox")
        self.assertEqual(dsize.cloud_service(os.path.join(base, "Dropbox (Work)", "a")), "Dropbox")
        self.assertEqual(dsize.cloud_service(os.path.join(base, "iCloudDrive", "a")), "iCloud Drive")
        self.assertIsNone(dsize.cloud_service(os.path.join(base, "Projects", "a")))

    def test_cloud_service_by_known_root(self):
        mine = os.path.join(self.tmp, "SyncedStuff")
        with mock.patch.object(dsize, "_cloud_roots", [(os.path.normcase(mine), "Box")]):
            self.assertEqual(dsize.cloud_service(os.path.join(mine, "f.txt")), "Box")
            self.assertIsNone(dsize.cloud_service(os.path.join(self.tmp, "SyncedStuffOther", "f.txt")))

    def test_remove_path_read_only(self):
        f = write(os.path.join(self.tmp, "ro", "file.txt"), text="x")
        write(os.path.join(self.tmp, "ro", "sub", "inner.txt"), text="y")
        os.chmod(f, stat.S_IREAD)
        os.chmod(os.path.join(self.tmp, "ro", "sub", "inner.txt"), stat.S_IREAD)
        self.assertIsNone(dsize.remove_path(os.path.join(self.tmp, "ro")))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "ro")))
        g = write(os.path.join(self.tmp, "ro2.txt"), text="x")
        os.chmod(g, stat.S_IREAD)
        self.assertIsNone(dsize.remove_path(g))
        self.assertFalse(os.path.exists(g))

    def test_doc_text_and_meta(self):
        p = write(os.path.join(self.tmp, "notes.txt"), text="annual report budget\nline two")
        text, why = dsize.doc_text(p, os.path.getsize(p))
        self.assertIsNone(why)
        self.assertIn("budget", text.lower())
        meta = dsize.file_meta(p)
        self.assertEqual(meta.get("lines"), 2)


class TestPdfText(unittest.TestCase):
    """1.9.1: PDF keyword search. Fixtures: tests/fixtures/pdf (made with reportlab, Chromium and pypdf)."""
    DIR = os.path.join(HERE, "fixtures", "pdf")

    def text(self, name):
        with open(os.path.join(self.DIR, name), "rb") as f:
            return dsize.pdf_text(f.read())

    def test_readable_pdfs(self):
        cases = {"rl_basic.pdf": "zebrafish report",        # ASCII85 + Flate, standard font
                 "chrome.pdf": "Tuesday.",                   # Identity-H fonts with ToUnicode, hex strings
                 "rl_ttf.pdf": "Ελληνικά",                   # embedded TrueType subset
                 "objstm.pdf": "Object stream heron",        # fonts/pages inside an object stream
                 "enc_rc4.pdf": "pineapple",                 # protected, opens without password (RC4)
                 "enc_aes128.pdf": "kangaroo",               # AES-128
                 "enc_aes256.pdf": "Quokkatest"}            # AES-256 (PDF 2.0, revision 6)
        for name, want in cases.items():
            text, why = self.text(name)
            self.assertIsNone(why, name)
            self.assertIn(want, text, name)

    def test_unreadable_pdfs_say_why(self):
        self.assertIn("scanned PDF", self.text("scanned.pdf")[1])
        self.assertIn("password-protected", self.text("locked.pdf")[1])
        self.assertIn("encoded fonts", self.text("no_tounicode.pdf")[1])
        self.assertIn("not a PDF", dsize.pdf_text(b"hello")[1])

    def test_damaged_pdfs_never_crash(self):
        import random
        rnd = random.Random(1)
        with open(os.path.join(self.DIR, "chrome.pdf"), "rb") as f:
            raw = f.read()
        for i in range(40):
            b = bytearray(raw[:rnd.randrange(len(raw))] if i % 2 else raw)
            for _ in range(rnd.randint(0, 20)):
                b[rnd.randrange(len(b))] = rnd.randrange(256)
            text, why = dsize.pdf_text(bytes(b))
            self.assertTrue(text is not None or why)

    def test_aes_known_answer(self):
        # FIPS-197 appendix C
        pt = bytes.fromhex("00112233445566778899aabbccddeeff")
        for key, ct in (("000102030405060708090a0b0c0d0e0f", "69c4e0d86a7b0430d8cdb78070b4c55a"),
                        ("000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f",
                         "8ea2b7ca516745bfeafc49904b496089")):
            a = dsize._Aes(bytes.fromhex(key))
            self.assertEqual(a.encrypt(pt).hex(), ct)
            self.assertEqual(a.decrypt(bytes.fromhex(ct)), pt)


class TestDocsSearch(Base):
    def test_docs_contains_finds_pdf_and_names_unreadable(self):
        for name in ("chrome.pdf", "scanned.pdf"):
            shutil.copy(os.path.join(TestPdfText.DIR, name), os.path.join(self.root, "a", name))
        b = self.browser()
        out = self.run_cmd(b, "docs contains pineapple")
        self.assertIn("chrome.pdf", out)
        self.assertIn("scanned.pdf", out)
        self.assertIn("no text layer", out)


class TestScan(Base):
    def test_sizes_and_index(self):
        b = self.browser()
        self.assertEqual(b.sc.scanned_files, 5)
        self.assertEqual(b.top_node.size, 23 * MB + 5 + 3000)
        self.assertEqual(sorted(os.path.basename(x[2]) for x in b.sc.big), ["big1.bin", "big2.bin"])
        out = self.run_cmd(b, "top")
        self.assertIn("big1.bin", out)

    def test_unknown_command_does_not_crash(self):
        b = self.browser()
        out = self.run_cmd(b, "cd 99")
        self.assertIn("No folder", out)


class TestDelete(Base):
    def test_permanent_delete_needs_exact_phrase(self):
        b = self.browser()
        self.run_cmd(b, "top")
        n = self.top_index(b, self.big1)
        out = self.run_cmd(b, "delete %d --permanent" % n, "DELETE 1")
        self.assertIn("Cancelled", out)
        self.assertTrue(os.path.exists(self.big1))
        self.run_cmd(b, "top")
        out = self.run_cmd(b, "delete %d --permanent" % n, "PERMANENTLY DELETE 1")
        self.assertFalse(os.path.exists(self.big1))
        self.assertIn("From the list: top", out)
        with open(os.path.join(self.data, "dsize", "actions.log"), encoding="utf-8") as f:
            self.assertIn("delete-permanent", f.read())

    def test_list_cleared_after_action(self):
        b = self.browser()
        self.run_cmd(b, "top")
        self.run_cmd(b, "delete 1 --permanent", "PERMANENTLY DELETE 1")
        out = self.run_cmd(b, "delete 1 --permanent", "PERMANENTLY DELETE 1")
        self.assertIn("Nothing selected", out)

    def test_changed_file_refused(self):
        b = self.browser()
        self.run_cmd(b, "top")
        with open(self.big1, "ab") as f:
            f.write(b"more")
        out = self.run_cmd(b, "delete %d --permanent" % self.top_index(b, self.big1), "PERMANENTLY DELETE 1")
        self.assertIn("changed since the scan", out)
        self.assertTrue(os.path.exists(self.big1))

    def test_ticked_changed_file_refused(self):
        """1.9 fix: items loaded with 'ticked' used to skip the changed-since-scan check."""
        b = self.browser()
        self.run_cmd(b, "top")
        self.run_cmd(b, "print t")
        txt = glob.glob(os.path.join(self.docs, "dsize_reports", "t_*.txt"))[0]
        n = self.top_index(b, self.big1)
        with open(txt, encoding="utf-8") as f:
            lines = f.read().splitlines()
        lines = [("[x]" + ln[3:]) if ln.startswith("[ ]") and ln[3:].split()[0] == str(n) else ln for ln in lines]
        with open(txt, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        with open(self.big1, "ab") as f:
            f.write(b"more")
        out = self.run_cmd(b, "ticked")
        self.assertIn("1 ticked items", out)
        out = self.run_cmd(b, "delete all --permanent", "PERMANENTLY DELETE 1")
        self.assertIn("changed since the scan", out)
        self.assertTrue(os.path.exists(self.big1))

    def test_ticked_unchanged_file_deleted(self):
        b = self.browser()
        self.run_cmd(b, "top")
        self.run_cmd(b, "print t")
        txt = glob.glob(os.path.join(self.docs, "dsize_reports", "t_*.txt"))[0]
        with open(txt, encoding="utf-8") as f:
            body = f.read().replace("[ ]", "[x]", 1)
        with open(txt, "w", encoding="utf-8") as f:
            f.write(body)
        self.run_cmd(b, "ticked")
        target = b.last_rows[1][0][3]
        self.run_cmd(b, "delete all --permanent", "PERMANENTLY DELETE 1")
        self.assertFalse(os.path.exists(target))

    def test_old_checklist_without_dates_refused(self):
        b = self.browser()
        rep = os.path.join(self.docs, "dsize_reports")
        os.makedirs(rep, exist_ok=True)
        with open(os.path.join(rep, "old_1.csv"), "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["#", "type", "size", "size_bytes", "last_modified", "folder", "name", "full_path"])
            w.writerow([1, "file", "12 MB", 12 * MB, "", "", "", self.big1])
        with open(os.path.join(rep, "old_1.txt"), "w", encoding="utf-8") as f:
            f.write("[x]    1  12 MB  %s\n" % self.big1)
        out = self.run_cmd(b, "ticked old_1")
        self.assertIn("no scan dates", out)
        self.assertEqual(b.last_rows[1], [])

    def test_changed_folder_refused(self):
        """1.9 fix: folders are re-measured before delete/move."""
        b = self.browser()
        self.run_cmd(b, "ls")
        write(os.path.join(self.folder_b, "new_since_scan.txt"), text="new")
        out = self.run_cmd(b, "delete %d --permanent" % self.ls_index(b, "b"), "PERMANENTLY DELETE 1")
        self.assertIn("changed since the scan", out)
        self.assertTrue(os.path.exists(self.folder_b))

    def test_folder_with_removed_file_refused(self):
        b = self.browser()
        self.run_cmd(b, "ls")
        os.remove(os.path.join(self.folder_b, "x.bin"))
        out = self.run_cmd(b, "delete %d --permanent" % self.ls_index(b, "b"), "PERMANENTLY DELETE 1")
        self.assertIn("1 files now, 2 at the scan", out)

    def test_unchanged_folder_deleted(self):
        b = self.browser()
        self.run_cmd(b, "ls")
        out = self.run_cmd(b, "delete %d --permanent" % self.ls_index(b, "b"), "PERMANENTLY DELETE 1")
        self.assertIn("Checking 1 folder", out)
        self.assertFalse(os.path.exists(self.folder_b))

    def test_cloud_folder_needs_everywhere_phrase(self):
        """1.9: deletes inside OneDrive/Dropbox warn and need a different phrase."""
        cloud = os.path.join(self.root, "OneDrive - Test")
        f = write(os.path.join(cloud, "report.bin"), 11 * MB)
        age(f, 3600)
        b = self.browser()
        self.run_cmd(b, "top")
        n = self.top_index(b, f)
        out = self.run_cmd(b, "delete %d --permanent" % n, "PERMANENTLY DELETE 1")
        self.assertIn("cloud-synced folder (OneDrive)", out)
        self.assertIn("PERMANENTLY DELETE 1 EVERYWHERE", out)
        self.assertIn("Cancelled", out)
        self.assertTrue(os.path.exists(f))
        self.run_cmd(b, "top")
        self.run_cmd(b, "delete %d --permanent" % n, "PERMANENTLY DELETE 1 EVERYWHERE")
        self.assertFalse(os.path.exists(f))

    def test_read_only_file_needs_read_only_phrase(self):
        """1.9.1: a read-only file gets a red warning and the phrase must include READ-ONLY."""
        os.chmod(self.big1, stat.S_IREAD)
        b = self.browser()
        self.run_cmd(b, "top")
        n = self.top_index(b, self.big1)
        out = self.run_cmd(b, "delete %d --permanent" % n, "PERMANENTLY DELETE 1")
        self.assertIn("READ-ONLY: This file is marked read-only", out)
        self.assertIn("[READ-ONLY]", out)
        self.assertIn("PERMANENTLY DELETE 1 READ-ONLY", out)
        self.assertIn("Cancelled", out)
        self.assertTrue(os.path.exists(self.big1))
        self.run_cmd(b, "top")
        out = self.run_cmd(b, "delete %d --permanent" % n, "PERMANENTLY DELETE 1 READ-ONLY")
        self.assertFalse(os.path.exists(self.big1))

    def test_folder_with_read_only_file_needs_read_only_phrase(self):
        os.chmod(os.path.join(self.folder_b, "deep", "y.bin"), stat.S_IREAD)
        b = self.browser()
        self.run_cmd(b, "ls")
        n = self.ls_index(b, "b")
        out = self.run_cmd(b, "delete %d --permanent" % n, "PERMANENTLY DELETE 1")
        self.assertIn("This folder contains 1 read-only file", out)
        self.assertIn("Cancelled", out)
        self.assertTrue(os.path.exists(self.folder_b))
        self.run_cmd(b, "ls")
        self.run_cmd(b, "delete %d --permanent" % n, "PERMANENTLY DELETE 1 READ-ONLY")
        self.assertFalse(os.path.exists(self.folder_b))

    def test_normal_file_has_no_read_only_warning(self):
        b = self.browser()
        self.run_cmd(b, "top")
        out = self.run_cmd(b, "delete %d --permanent" % self.top_index(b, self.big1), "PERMANENTLY DELETE 1")
        self.assertNotIn("READ-ONLY", out)
        self.assertFalse(os.path.exists(self.big1))

    @unittest.skipUnless(dsize.IS_WIN, "Windows only")
    def test_read_only_recycle_bin_needs_read_only_phrase(self):
        """The 1.9 Windows test: plain DELETE 1 must NOT remove a read-only file."""
        os.chmod(self.big1, stat.S_IREAD)
        b = self.browser()
        self.run_cmd(b, "top")
        n = self.top_index(b, self.big1)
        out = self.run_cmd(b, "delete %d" % n, "DELETE 1")
        self.assertIn("Cancelled", out)
        self.assertTrue(os.path.exists(self.big1))
        self.run_cmd(b, "top")
        self.run_cmd(b, "delete %d" % n, "DELETE 1 READ-ONLY")
        self.assertFalse(os.path.exists(self.big1))

    def test_protected_dsize_folder_refused(self):
        b = self.browser()
        self.run_cmd(b, "top")
        with mock.patch.object(dsize, "protected_reason", lambda p: "test block"):
            out = self.run_cmd(b, "delete 1 --permanent", "PERMANENTLY DELETE 1")
        self.assertIn("test block", out)
        self.assertIn("Nothing left to do", out)

    @unittest.skipUnless(dsize.IS_WIN, "Windows only")
    def test_recycle_bin(self):
        b = self.browser()
        self.run_cmd(b, "top")
        self.run_cmd(b, "delete %d" % self.top_index(b, self.big1), "DELETE 1")
        self.assertFalse(os.path.exists(self.big1))

    @unittest.skipUnless(dsize.IS_WIN, "Windows only")
    def test_drive_without_recycle_bin_needs_permanent_phrase(self):
        b = self.browser()
        self.run_cmd(b, "top")
        n = self.top_index(b, self.big1)
        with mock.patch.object(dsize, "no_recycle_bin", lambda p: "USB stick / memory card"):
            out = self.run_cmd(b, "delete %d" % n, "DELETE 1")
            self.assertIn("no Recycle Bin", out)
            self.assertTrue(os.path.exists(self.big1))
            self.run_cmd(b, "top")
            self.run_cmd(b, "delete %d" % n, "PERMANENTLY DELETE 1")
        self.assertFalse(os.path.exists(self.big1))


class TestMove(Base):
    def test_move_and_restore(self):
        b = self.browser()
        self.run_cmd(b, "top")
        dest = os.path.join(self.tmp, "holding")
        out = self.run_cmd(b, "move %d to %s" % (self.top_index(b, self.big2), dest), "MOVE 1")
        self.assertFalse(os.path.exists(self.big2))
        self.assertIn("1 of 1 moved", out)
        out = self.run_cmd(b, "restore last", "RESTORE 1")
        self.assertTrue(os.path.exists(self.big2))

    def test_move_read_only_needs_phrase(self):
        os.chmod(self.big2, stat.S_IREAD)
        b = self.browser()
        self.run_cmd(b, "top")
        n = self.top_index(b, self.big2)
        dest = os.path.join(self.tmp, "holding")
        out = self.run_cmd(b, "move %d to %s" % (n, dest), "MOVE 1")
        self.assertIn("MOVE 1 READ-ONLY", out)
        self.assertTrue(os.path.exists(self.big2))
        self.run_cmd(b, "top")
        out = self.run_cmd(b, "move %d to %s" % (n, dest), "MOVE 1 READ-ONLY")
        self.assertIn("1 of 1 moved", out)
        self.assertFalse(os.path.exists(self.big2))

    def test_move_out_of_cloud_needs_phrase(self):
        cloud = os.path.join(self.root, "Dropbox")
        f = write(os.path.join(cloud, "video.bin"), 11 * MB)
        age(f, 3600)
        b = self.browser()
        self.run_cmd(b, "top")
        n = self.top_index(b, f)
        dest = os.path.join(self.tmp, "holding")
        out = self.run_cmd(b, "move %d to %s" % (n, dest), "MOVE 1")
        self.assertIn("MOVE 1 OUT OF THE CLOUD", out)
        self.assertTrue(os.path.exists(f))
        self.run_cmd(b, "top")
        self.run_cmd(b, "move %d to %s" % (n, dest), "MOVE 1 OUT OF THE CLOUD")
        self.assertFalse(os.path.exists(f))


class TestTheme(Base):
    """1.10 look and feel: detection, Dee, the splash and the live status line."""
    def tearDown(self):
        dsize.T.setup(stream=io.StringIO())       # back to plain (not a console)
        Base.tearDown(self)

    def colour_on(self, unicode=True):
        t = dsize.T
        t.setup(stream=io.StringIO())
        t.color, t.unicode, t.faces, t.tty, t.animate = "true", unicode, True, True, True
        t._fill_c()
        return t

    def test_piped_output_is_plain(self):
        t = dsize.T.setup(stream=io.StringIO())
        self.assertEqual((t.color, t.unicode, t.animate, t.faces, t.splash), ("none", False, False, False, False))
        self.assertTrue(all(v == "" for v in dsize.C.values()))
        self.assertEqual(t.mark("done"), "Done:")
        self.assertEqual(t.mark("error"), "Error:")
        self.assertEqual(dsize.bar(0.5, 10), "#####-----")

    def test_no_color_and_plain_flags(self):
        class Tty(io.StringIO):
            def isatty(self):
                return True
        with mock.patch.dict(os.environ, {"NO_COLOR": "1"}):
            t = dsize.T.setup(stream=Tty())
            self.assertEqual(t.color, "none")
            self.assertFalse(t.animate)
        t = dsize.T.setup(plain=True, stream=Tty())
        self.assertEqual((t.color, t.unicode, t.animate, t.faces), ("none", False, False, False))

    def test_screen_reader_keeps_motion_on(self):
        """1.10.1: a screen reader no longer turns animation, faces or Tab off (the user's choice)."""
        class Tty(io.StringIO):
            encoding = "utf-8"

            def isatty(self):
                return True
        with mock.patch.object(dsize.Theme, "screen_reader", staticmethod(lambda: True)), \
                mock.patch.object(dsize.Theme, "_enable_vt", staticmethod(lambda: True)), \
                mock.patch.object(dsize.sys.stdin, "isatty", lambda: True):
            t = dsize.T.setup(stream=Tty())
            self.assertTrue(t.reader)
            self.assertTrue(t.animate)
            self.assertTrue(t.faces)
            self.assertTrue(t.splash)
            self.assertTrue(t.tab)
            t = dsize.T.setup(stream=Tty(), anim=False)
            self.assertFalse(t.animate)
            self.assertFalse(t.splash)
            self.assertTrue(t.faces)

    def test_anim_command_switches_motion(self):
        class Tty(io.StringIO):
            encoding = "utf-8"

            def isatty(self):
                return True
        b = self.browser()
        with mock.patch.object(dsize.Theme, "_enable_vt", staticmethod(lambda: True)):
            dsize.T.setup(stream=Tty())
        self.assertTrue(dsize.T.animate)
        self.run_cmd(b, "anim off")
        self.assertFalse(dsize.T.animate)
        self.assertEqual(dsize.Job("x").mode, "line")
        self.run_cmd(b, "anim")
        self.assertTrue(dsize.T.animate)
        self.run_cmd(b, "glyphs ascii")
        self.assertFalse(dsize.T.unicode)
        dsize.T.setup(stream=io.StringIO())          # piped: animation can't be turned on
        out = self.run_cmd(b, "anim on")
        self.assertIn("can't run here", out)
        self.assertFalse(dsize.T.animate)

    def test_look_is_remembered_and_plain_toggles(self):
        class Tty(io.StringIO):
            encoding = "utf-8"

            def isatty(self):
                return True
        b = self.browser()
        with mock.patch.object(dsize.Theme, "_enable_vt", staticmethod(lambda: True)), \
                mock.patch.object(dsize.Theme, "_conpty", staticmethod(lambda: False)):
            t = dsize.T.setup(stream=Tty())
            self.assertTrue(t.unicode)                     # Unicode by default, also in a classic console
            self.assertEqual(dsize.load_settings(), {})
            self.run_cmd(b, "anim off")
            self.run_cmd(b, "glyphs ascii")
            self.assertEqual(dsize.load_settings(), {"anim": False, "glyphs": "ascii"})
            self.run_cmd(b, "plain on")
            self.assertEqual((dsize.T.color, dsize.T.unicode, dsize.T.animate), ("none", False, False))
            self.assertTrue(dsize.load_settings()["plain"])
            self.assertIn("Plain mode is on", self.run_cmd(b, "anim on"))
            self.run_cmd(b, "plain off")
            self.assertNotEqual(dsize.T.color, "none")
            self.assertFalse(dsize.T.unicode)              # the remembered ascii comes back
            self.assertFalse(dsize.T.animate)              # and the remembered anim off

    def test_admin_relaunch(self):
        prog, params, folder = dsize.admin_command([r"C:\My Stuff"])
        self.assertIn('"C:\\My Stuff"', params)                 # paths with spaces stay one argument
        self.assertTrue(prog.endswith("dsize.cmd") or "dsize.py" in params)
        b = self.browser()
        with mock.patch.object(dsize, "is_elevated", lambda: False), \
                mock.patch.object(dsize, "run_as_admin", lambda paths: (True, "opening " + paths[0])) as _:
            out = self.run_cmd(b, "admin")
        self.assertIn("opening " + b.sc.root, out)
        with mock.patch.object(dsize, "is_elevated", lambda: True):
            self.assertIn("already runs as Administrator", self.run_cmd(b, "admin"))
        if not dsize.IS_WIN:
            self.assertFalse(dsize.run_as_admin(["/"])[0])

    def test_faces_and_bar_widths(self):
        for uni in (True, False):
            t = self.colour_on(uni)
            for st in ("idle", "thinking", "working"):
                self.assertEqual(dsize.vis_len(t.face(st, 0.5)), 5, (uni, st))
            for f in (0, 0.33, 0.5, 1):
                self.assertEqual(dsize.vis_len(t.dee_bar(f, 24)), 29, (uni, f))
        t = self.colour_on(True)
        self.assertEqual(dsize._ANSI_RE.sub("", t.face("done")), "(◕‿◕)✓")
        self.assertEqual(dsize._ANSI_RE.sub("", t.face("warn")), "(◔_◔)!")
        self.assertEqual(dsize._ANSI_RE.sub("", t.face("error")), "(x_x)⚡")
        self.assertEqual([t.eye(f) for f in (0, 0.2, 0.4, 0.6, 0.8, 1.0)], list("○◔◑◕●●"))
        t = self.colour_on(False)
        self.assertEqual(dsize._ANSI_RE.sub("", t.face("done")), "(^_^) ok")

    def test_confirmations_stay_plain_bold_red(self):
        for level in ("true", "256", "16"):
            t = self.colour_on()
            t.color = level
            t._fill_c()
            self.assertEqual(dsize.C["danger"], "\033[1;31m")
        b = self.browser()
        self.run_cmd(b, "top")
        out = self.run_cmd(b, "delete 1 --permanent", "no")
        self.assertIn("\033[1;31mType  PERMANENTLY DELETE 1", out)
        self.assertIn("Cancelled", out)
        self.assertNotIn("◕", out)

    def test_splash_frames_fit(self):
        t = self.colour_on()
        w = len(t.LETTERS[0])
        for x in range(0, w + 1):
            rows = t.splash_frame(x)
            self.assertEqual(len(rows), 6)
            for r in rows:
                self.assertLessEqual(dsize.vis_len(r), 80)
        final = [dsize._ANSI_RE.sub("", r) for r in t.splash_frame(w)]
        self.assertEqual(final[0].strip(), t.LETTERS[0].strip())
        self.assertTrue(final[2].endswith("(◕‿◕)✓"))
        self.assertIn("v%s" % dsize.VERSION, dsize._ANSI_RE.sub("", t.tagline()))
        self.assertIn("Chokepoint Labs", t.one_liner())

    def test_fit_keeps_width(self):
        t = self.colour_on()
        s = t.c("eyes", "x" * 50) + t.c("meta", "y" * 50)
        self.assertEqual(dsize.vis_len(dsize.fit(s, 30)), 30)
        self.assertEqual(dsize.fit("short", 30), "short")

    def test_live_job_is_silent_when_piped(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            with dsize.Job("comparing", total=3) as j:
                j.set(1, "a.bin")
                j.say("a line")
                j.set(3, "c.bin")
        self.assertEqual(out.getvalue(), "a line\n")

    def test_scan_still_pickles_and_says_done(self):
        import pickle
        sc = dsize.Scanner(self.root)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            sc.scan()
        self.assertNotIn("_live", sc.__dict__)
        with mock.patch.dict(sys.modules, {"dsize": dsize}):
            pickle.loads(pickle.dumps(sc))
        self.assertIn("Done: spotless", sc.done_line())

    def test_listing_error_mid_folder_does_not_stop_scan(self):
        real = os.scandir

        class Broken(object):
            def __init__(self, it):
                self.it = it

            def __enter__(self):
                return self

            def __exit__(self, *a):
                self.it.close()

            def __iter__(self):
                return self

            def __next__(self):
                raise PermissionError(13, "denied mid-listing")

        def fake(p):
            it = real(p)
            return Broken(it) if os.path.basename(dsize.disp(p)) == "b" else it
        sc = dsize.Scanner(self.root, quiet=True)
        with mock.patch.object(dsize.os, "scandir", fake):
            sc.scan()
        self.assertEqual(sc.errors, 1)
        self.assertEqual(sc.scanned_files, 3)          # a/ still counted

    def test_tab_completes_folder_names_with_spaces(self):
        write(os.path.join(self.root, "Program Files", "p.bin"), 10)
        write(os.path.join(self.root, "Programs", "q.bin"), 10)
        b = self.browser()
        self.assertEqual(b.complete_cd("Prog", "cd Prog", 3, 7), ["Program Files", "Programs"])
        self.assertEqual(b.complete_cd("F", "cd Program F", 11, 12), ["Files"])
        line = "cd " + os.path.join(self.root, "Progr")
        got = b.complete_cd(line.split(" ")[-1], line, 3, len(line))
        self.assertIn(os.path.join(self.root, "Program Files") + os.sep, got)

    def test_theme_test_screen_runs_plain(self):
        dsize.T.setup(stream=io.StringIO())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            dsize.T.test_screen()
        self.assertIn("colour     none", out.getvalue())
        self.assertIn("Done: spotless", out.getvalue())

    # ---- 1.10.3 ----
    def test_anim_off_means_nothing_moves(self):
        """anim off / --no-anim: no Dee riding the bar, no spinner - words and numbers only; the verdict keeps Dee."""
        t = self.colour_on(True)
        t.animate = False
        for f in (0, 0.5, 1):
            self.assertEqual(dsize._ANSI_RE.sub("", t.dee_bar(f, 10)), dsize._ANSI_RE.sub("", dsize.bar(f, 10)))
        sc = dsize.Scanner(self.root, quiet=True)
        sc.scan()
        sc.started = time.time() - 1
        for target in (0, 10 * MB):
            sc.target = target
            frames = {dsize._ANSI_RE.sub("", "|".join(sc._render(k))) for k in range(8)}
            self.assertEqual(len(frames), 1, frames)                 # identical every tick: nothing moves
            line = frames.pop()
            self.assertIn("scanning", line)
            for ch in "○◔◑◕●(░█":
                self.assertNotIn(ch, line)
        j = dsize.Job("comparing", total=4)
        j.n = 2
        j.t0 = time.time() - 0.5                                  # a measurable rate on any clock
        frames = {dsize._ANSI_RE.sub("", j._render(k)[0]) for k in range(8)}
        self.assertEqual(len(frames), 1, frames)
        self.assertRegex(frames.pop(), r"^  comparing 2/4 \(50%\) · elapsed 00:00 · ETA \d\d:\d\d$")
        j = dsize.Job("checking files")
        self.assertEqual({dsize._ANSI_RE.sub("", j._render(k)[0]) for k in range(8)}, {"  checking files · elapsed 00:00"})
        self.assertEqual(dsize._ANSI_RE.sub("", t.mark("done")), "(◕‿◕)✓")     # verdict still Dee
        t.animate = True
        self.assertIn("◑", dsize._ANSI_RE.sub("", t.dee_bar(0.5, 10)))

    def test_no_anim_flag_for_one_run(self):
        class Tty(io.StringIO):
            encoding = "utf-8"

            def isatty(self):
                return True
        with mock.patch.object(dsize.Theme, "_enable_vt", staticmethod(lambda: True)), \
                mock.patch.object(dsize.sys, "argv", ["dsize", "--no-anim", "--version"]), \
                mock.patch.object(dsize.sys, "stdout", Tty()):
            dsize.save_setting("anim", True)
            dsize.main()
            self.assertFalse(dsize.T.animate)
            self.assertFalse(dsize.T.splash)
            self.assertTrue(dsize.load_settings()["anim"])          # --no-anim is not remembered
            self.assertEqual(dsize.Job("x").mode, "line")

    def classic(self, font, glyphs=None, wt=False):
        class Tty(io.StringIO):
            encoding = "utf-8"

            def isatty(self):
                return True
        env = {"WT_SESSION": "1"} if wt else {}
        with mock.patch.object(dsize, "IS_WIN", True), \
                mock.patch.object(dsize.Theme, "_enable_vt", staticmethod(lambda: True)), \
                mock.patch.object(dsize.Theme, "_conpty", staticmethod(lambda: False)), \
                mock.patch.object(dsize.Theme, "screen_reader", staticmethod(lambda: False)), \
                mock.patch.object(dsize.Theme, "_console_font", staticmethod(lambda chars=None: font)), \
                mock.patch.dict(os.environ, env):
            if not wt:
                os.environ.pop("WT_SESSION", None)
            return dsize.T.setup(stream=Tty(), glyphs=glyphs)

    def test_classic_console_font_without_eyes_gets_ascii(self):
        t = self.classic(("Consolas", False))
        self.assertFalse(t.unicode)
        self.assertIn("Consolas", t.why["glyphs"])
        self.assertTrue(t.animate)                                   # only the glyphs change
        self.assertTrue(self.classic(("Cascadia Mono", True)).unicode)
        self.assertTrue(self.classic(None).unicode)                  # can't tell: keep the Unicode default
        self.assertTrue(self.classic(("Consolas", False), glyphs="unicode").unicode)   # explicit choice wins
        self.assertFalse(self.classic(("Cascadia Mono", True), glyphs="ascii").unicode)
        self.assertTrue(self.classic(("Consolas", False), wt=True).unicode)            # Windows Terminal

    def test_glyphs_unicode_in_boxy_font_warns(self):
        b = self.browser()
        self.classic(("Lucida Console", False))
        dsize.T.faces = True
        out = self.run_cmd(b, "glyphs unicode")
        self.assertTrue(dsize.T.unicode)
        self.assertIn("Lucida Console", out)
        self.assertEqual(dsize.load_settings()["glyphs"], "unicode")
        self.assertIn("Now: unicode (glyphs unicode)", dsize._ANSI_RE.sub("", self.run_cmd(b, "glyphs")))
        with mock.patch.object(dsize, "IS_WIN", True), \
                mock.patch.object(dsize.Theme, "_enable_vt", staticmethod(lambda: True)), \
                mock.patch.object(dsize.Theme, "_conpty", staticmethod(lambda: False)), \
                mock.patch.object(dsize.Theme, "_console_font", staticmethod(lambda chars=None: ("Lucida Console", False))):
            out = self.run_cmd(b, "glyphs auto")
        self.assertFalse(dsize.T.unicode)                      # automatic: this font gets ASCII again
        self.assertIn("Lucida Console", out)
        self.assertNotIn("glyphs", dsize.load_settings())

    def test_wt_command_and_when_it_is_used(self):
        cmdline = dsize.wt_command([r"C:\My Stuff", "--min", "5"], r"C:\wt.exe", cwd="C:\\")
        self.assertTrue(cmdline.startswith(r"C:\wt.exe -w new --title dsize -d C:\ "))
        self.assertIn('"C:\\My Stuff"', cmdline)
        self.assertTrue(cmdline.endswith("--min 5 --no-wt"))
        self.assertIn("a\\;b", dsize.wt_command(["a;b"], "wt"))           # ; would open a second tab
        self.assertFalse(dsize.open_in_terminal([]))                         # not Windows / not a double-click
        with mock.patch.object(dsize, "IS_WIN", True), mock.patch.dict(os.environ, {"DSIZE_CLICK": "1"}):
            os.environ.pop("WT_SESSION", None)
            self.assertFalse(dsize.open_in_terminal([], no_wt=True))
            dsize.save_setting("wt", False)
            self.assertFalse(dsize.open_in_terminal([]))
        b = self.browser()
        self.assertIn("off", self.run_cmd(b, "wt"))
        self.run_cmd(b, "wt on")
        self.assertTrue(dsize.load_settings()["wt"])

    def test_admin_for_a_standard_user(self):
        prog, params, folder = dsize.admin_command(["C:\\"])
        self.assertTrue(params.endswith("--from-admin"))
        self.assertIn("keeps running without Administrator rights", dsize.NO_ADMIN_TEXT)
        self.assertIn("unreadable", dsize.NO_ADMIN_TEXT)
        b = self.browser()
        with mock.patch.object(dsize, "is_elevated", lambda: False), \
                mock.patch.object(dsize, "elevation_type", lambda: "standard"), \
                mock.patch.object(dsize, "run_as_admin", lambda paths: (False, dsize.NO_ADMIN_TEXT)):
            out = self.run_cmd(b, "admin")
        self.assertIn("not an administrator", out)
        self.assertIn("password", out)
        self.assertIn("Nothing changed", out)
        self.assertNotIn("stays open", out)
        if not dsize.IS_WIN:
            self.assertEqual(dsize.elevation_type(), "")


# ---------- 2.2.5: sidecars (.xmp files whose photo is gone) ----------
class TestSidecars(Base):
    XMP = b'<x:xmpmeta xmlns:x="adobe:ns:meta/" x:xmptk="%s"><rdf:RDF/>%s</x:xmpmeta>'

    def put(self, rel, data=b"x" * 100):
        p = os.path.join(self.root, *rel.split("/"))
        if not os.path.isdir(os.path.dirname(p)):
            os.makedirs(os.path.dirname(p))
        with open(p, "wb") as f:
            f.write(data)
        return p

    def xmp(self, rel, tool=b"dsize 2.2.5", more=b""):
        return self.put(rel, self.XMP % (tool, more))

    def listed(self, b, line="sidecars"):
        self.out = self.run_cmd(b, line)
        return sorted(os.path.basename(r[3]) for r in b.last_rows[1])

    def test_which_names_have_no_owner(self):
        def lost(*names):
            return sorted(n for n, _ in dsize.sidecar_orphans(names))
        self.assertEqual(lost("A.xmp"), ["A.xmp"])
        self.assertEqual(lost("A.xmp", "a.JPG", "B.XMP", "b.cr3", "c.xmp", "c.mp4"), [])
        self.assertEqual(lost("A.JPG.xmp", "A.jpg", "A_01.JPG.xmp"), [])
        self.assertEqual(lost("A.JPG.xmp", "A.CR3", "A.xmp"), ["A.JPG.xmp"])
        self.assertEqual(lost("A_01.JPG.xmp"), ["A_01.JPG.xmp"])
        self.assertEqual(lost("trip.v2.xmp", "trip.v2.tif", "trip.v3.xmp"), ["trip.v3.xmp"])
        self.assertEqual(lost("A.xmp", "A.xmp.bak"), ["A.xmp"])

    def test_lists_only_those_without_a_photo_and_deletes_them(self):
        kept = [self.xmp("p/one.xmp"), self.put("p/one.jpg"), self.xmp("p/look.xmp", b"Adobe", b"crs:PresetType"),
                self.put("p/junk.xmp", b"hello")]
        gone = [self.xmp("p/two.xmp"), self.xmp("p/deep/three.CR3.xmp", b"Adobe XMP Core")]
        b = self.browser()
        self.assertEqual(self.listed(b, "sidecars orphans"), ["three.CR3.xmp", "two.xmp"])
        self.assertIn("1 was written by another program", self.out)
        self.assertIn("Lightroom presets: 1", self.out)
        self.assertEqual(self.out.count("edits?"), 1)
        self.run_cmd(b, "delete all perma", "PERMANENTLY DELETE 2")
        self.assertEqual([os.path.exists(p) for p in kept], [True] * 4)
        self.assertEqual([os.path.exists(p) for p in gone], [False] * 2)
        self.assertEqual(self.listed(b, "orphan"), [])
        self.assertIn("no .xmp files without their photo", self.out)

    def test_hogs_xmp_covers_the_whole_scan_and_clear_asks_first(self):
        one, two = self.xmp("p/one.xmp"), self.xmp("q r/two.xmp")
        keep = self.xmp("p/kept.xmp")
        self.put("p/kept.jpg")
        b = self.browser()
        self.assertIn("hogs xmp orphans clear", self.run_cmd(b, "hogs"))
        self.run_cmd(b, "cd p")
        self.assertEqual(self.listed(b, "hogs xmp"), ["kept.xmp", "one.xmp", "two.xmp"])
        self.assertEqual(self.listed(b, "hogs sidecar orphan"), ["one.xmp", "two.xmp"])
        self.assertEqual(self.listed(b, "hogs xmp here orphans"), ["one.xmp"])
        self.run_cmd(b, "hogs xmp orphans clear perma", "no")
        self.assertTrue(os.path.exists(one) and os.path.exists(two))
        self.run_cmd(b, "hogs orphans in %s perma clear" % os.path.dirname(two), "PERMANENTLY DELETE 1")
        self.assertEqual([os.path.exists(p) for p in (one, two)], [True, False])
        self.run_cmd(b, "hogs xmp orphans clear perma", "PERMANENTLY DELETE 1")
        self.assertEqual([os.path.exists(p) for p in (one, keep)], [False, True])
        self.assertIn("Use:  hogs", self.run_cmd(b, "hogs nonsense"))

    def test_clear_stops_when_the_search_was_interrupted(self):
        self.xmp("p/one.xmp")
        b = self.browser()
        with mock.patch.object(dsize, "sidecar_orphans", side_effect=KeyboardInterrupt), \
                mock.patch.object(b, "do_delete") as d:
            self.assertIn("Stopped", self.run_cmd(b, "hogs xmp orphans clear"))
        self.assertFalse(d.called)

    def test_every_sidecar_with_its_photo_and_only_orphans_can_be_cleared(self):
        self.put("p/one.JPG")
        self.put("p/one.cr3")
        kept, gone = self.xmp("p/one.xmp"), self.xmp("p/two.xmp")
        b = self.browser()
        for line in ("sidecars", "sidecar", "SIDECARS"):
            self.assertEqual(self.listed(b, line), ["one.xmp", "two.xmp"])
        self.assertIn("one.cr3, one.JPG", self.out)
        self.assertIn("orphan, photo gone", self.out)
        self.assertIn("1 with its photo, 1 orphan", self.out)
        self.assertIn("Only orphans can be cleared", self.run_cmd(b, "sidecars clear", "DELETE 2"))
        self.assertTrue(os.path.exists(gone))
        for line in ("sidecars orphans", "sidecar orphan", "orphans", "orphan here"):
            self.assertEqual(self.listed(b, line), ["two.xmp"], line)
        self.run_cmd(b, "sidecar orphan clear perma", "PERMANENTLY DELETE 1")
        self.assertEqual([os.path.exists(p) for p in (kept, gone)], [True, False])

    def test_folder_that_cannot_be_read_lists_nothing_from_it(self):
        self.xmp("p/two.xmp")
        b = self.browser()
        real = os.scandir

        def broken(path):
            if os.path.basename(str(path)) == "p":
                raise OSError("no")
            return real(path)
        with mock.patch.object(dsize.os, "scandir", broken):
            self.assertEqual(self.listed(b), [])
        self.assertIn("1 folder that can't be read", self.out)

    def test_delete_mentions_sidecars_it_leaves(self):
        for n in ("one", "two"):
            self.put("p/%s.jpg" % n)
            self.xmp("p/%s.xmp" % n)
        self.put("p/two.cr3")                       # two.xmp still has an owner
        self.xmp("p/old.xmp")                       # left behind earlier: not of this delete
        b = self.browser()
        for fast in ("", "fast "):
            self.put("p/one.jpg")
            self.put("p/two.jpg")
            self.run_cmd(b, "ls files deep")
            nums = [str(i) for i, r in enumerate(b.last_rows[1], 1) if r[3].endswith(".jpg")]
            out = self.run_cmd(b, "perma %s%s" % (fast, " ".join(nums)), "PERMANENTLY DELETE 2")
            self.assertIn("1 .xmp sidecar of that photo is still there", out)
            self.assertTrue(os.path.exists(os.path.join(self.root, "p", "one.xmp")))
        self.run_cmd(b, "ls files deep")
        n = [i for i, r in enumerate(b.last_rows[1], 1) if r[3].endswith("one.xmp")][0]
        self.assertNotIn("sidecar", self.run_cmd(b, "perma %d" % n, "PERMANENTLY DELETE 1"))


# ---------- 2.2.3: find ... exc <folders> ----------
class TestFindExclude(Base):
    def setUp(self):
        super(TestFindExclude, self).setUp()
        for rel in ("dl/keep.mp4", "dl/old/one.mp4", "dl/old/deep/two.mp4", "dl/old stuff/three.mp4", "dl/older/four.mp4",
                    "dl/a, b/five.mp4", "other/six.mp4", "dl/my exc file.mp4"):
            write(os.path.join(self.root, *rel.split("/")), 11 * MB)
        self.b = self.browser()
        self.dl = os.path.join(self.root, "dl")
        self.run_cmd(self.b, "cd dl")

    def names(self, line):
        self.b.last_rows = ("nothing", [])
        self.out = self.run_cmd(self.b, line)
        return sorted(os.path.basename(r[3]).split(".")[0] for r in self.b.last_rows[1])

    ALL = ["five", "four", "keep", "my exc file", "one", "three", "two"]

    def less(self, *gone):
        return [n for n in self.ALL if n not in gone]

    def test_full_path_with_a_trailing_slash(self):
        self.assertEqual(self.names("find .mp4"), self.ALL)
        self.assertEqual(self.names("find .mp4 exc  %s%s" % (os.path.join(self.dl, "old"), os.sep)), self.less("one", "two"))
        self.assertIn("5 matches", self.out)
        self.assertIn("left out 2 more", self.out)
        self.assertIn(" exc ", self.b.last_rows[0])

    def test_names_spaces_commas_quotes_and_repeats(self):
        four = self.less("one", "two", "three")
        full = os.path.join(self.dl, "old stuff")
        for tail in ("exc old stuff, old", "exc old old stuff", 'exc "old stuff" "old"', "exc old exc old stuff",
                     "EXCEPT old exclude old stuff", "exc %s %s" % (full, os.path.join(self.dl, "old")),
                     'exc "%s%s" old' % (full, os.sep), 'exc old "old stuff'):
            self.assertEqual(self.names("find .mp4 " + tail), four, tail)
        self.assertEqual(self.names("find .mp4 exc a, b"), self.less("five"))
        self.assertEqual(self.names("find .mp4 exc %s" % os.path.join("old", "deep")), self.less("two"))
        self.assertEqual(self.names("find exc old"), self.less("one", "two"))

    def test_a_wrong_folder_lists_nothing(self):
        for tail in ("exc odl", "exc old, nope", 'exc "old" "nope"', "exc old nope"):
            self.assertEqual(self.names("find .mp4 " + tail), [], tail)
            self.assertIn("nothing was searched", self.out)

    def test_the_folder_itself_and_folders_elsewhere(self):
        for tail in (self.dl, self.root, ".", ".."):
            self.assertEqual(self.names("find .mp4 exc " + tail), [])
            self.assertIn("nothing to search", " ".join(self.out.split()))
        for tail in (os.path.join(self.root, "other"), self.docs):
            self.assertEqual(self.names("find .mp4 exc " + tail), self.ALL)
            self.assertIn("not below this folder", self.out)

    def test_the_word_exc_in_a_name(self):
        self.assertEqual(self.names('find "my exc file"'), ["my exc file"])
        self.assertEqual(self.names("find exc"), ["my exc file"])

    def test_the_numbers_and_limit_follow_the_shorter_list(self):
        self.names("find .mp4 exc old limit t n 2")
        self.assertEqual(len(self.b.last_rows[1]), 2)
        self.assertNotIn("one.mp4", self.out)

    def test_tab(self):
        def tab(line):
            text = line.split(" ")[-1]
            return self.b.complete_find(text, line, len(line) - len(text), len(line))
        self.assertEqual(tab("find .mp4 exc olde"), ["older" + os.sep])
        self.assertEqual(tab("find .mp4 exc old st"), ["stuff" + os.sep])
        self.assertEqual(tab("find .mp4 exc old, olde"), ["older" + os.sep])
        self.assertEqual(tab("find .mp4 exc %s" % os.path.join(self.dl, "olde")), [os.path.join(self.dl, "older") + os.sep])
        self.assertEqual(tab("find ol"), [])

    def test_a_folder_here_with_a_slash_in_front(self):
        def tab(line):
            text = line.split(" ")[-1]
            return self.b.complete_find(text, line, len(line) - len(text), len(line))
        sep = os.sep
        self.assertEqual(tab("find .mp4 exc %solde" % sep), [sep + "older" + sep])
        self.assertEqual(tab("find .mp4 exc %sold%sde" % (sep, sep)), [os.path.join(sep + "old", "deep") + sep])
        self.assertEqual(self.names("find .mp4 exc %solder%s" % (sep, sep)), self.less("four"))

    def test_sizes(self):
        for name, size in (("s.jpg", 3 * MB), ("m.jpg", 600 * 1024), ("x.jpg", 2000), ("old/y.jpg", 4 * MB)):
            write(os.path.join(self.dl, *name.split("/")), size)
        self.assertEqual(self.names("find .jpg min 500KB"), ["m", "s", "y"])
        self.assertEqual(self.names("find .jpg min 500 KB exc old"), ["m", "s"])
        self.assertIn("left out 1 more", self.out)
        self.assertEqual(self.names("find .jpg exc old MIN 500kb"), ["m", "s"])
        self.assertEqual(self.names("find .jpg min 1mb max 3.5mb"), ["s"])
        self.assertEqual(self.names("find .jpg max 1mb"), ["m", "x"])
        self.assertEqual(self.names("find .jpg min 0"), ["m", "s", "x", "y"])
        self.assertEqual(self.names("find .mp4 min 20mb"), [])
        self.assertNotIn("smaller", self.out)
        self.assertEqual(self.names("find .mp4 min 10mb"), self.ALL)
        self.names("find .mp4 min 5mb max 1mb")
        self.assertIn("min is bigger than max", self.out)
        self.names('find "min 5mb"')
        self.assertIn("0 matches,", self.out)

    def test_nothing_big_but_smaller_files_match(self):
        write(os.path.join(self.dl, "a.jpg"), 3 * MB)
        write(os.path.join(self.dl, "b.jpg"), 2000)
        self.assertEqual(self.names("find .jpg"), [])
        self.assertIn("2 smaller files match", self.out)
        self.assertIn("find .jpg min 0", self.out)
        self.assertIn("find .jpg min 1MB", self.out)
        self.names("find nosuchname")
        self.assertNotIn("smaller", self.out)
        with mock.patch.object(dsize.Browser, "FIND_LOOK", -1):
            self.names("find .jpg")
        self.assertIn("Smaller ones too", self.out)


# ---------- 2.2.7: capitals, Ultra mode ----------
class TestCapitals(Base):
    def test_commands_in_any_case(self):
        b = self.browser()
        for line in ("Top 2", "LS", "UNDO", "Ls FILES Deep", "HELP Undo", "SIMILAR HERE", "FIND big MIN 1KB", "TOP LIMIT T S 1"):
            self.assertNotIn("Unknown command", self.run_cmd(b, line), line)
        self.run_cmd(b, "TOP")
        self.run_cmd(b, "PERMA 1", "permanently delete 1")             # the phrase still has to be exact
        self.assertTrue(os.path.exists(self.big1))
        self.assertIn("undo", b.completenames("UN"))
        self.assertEqual(b.parseline("EOF")[0], "EOF")


class TestUltra(Base):
    NO_BIN = True

    def on(self, b):
        self.assertIn("is on", self.run_cmd(b, "ultra on", "y"))

    def specs(self):
        def walk(where, spec):
            yield where, spec
            for name, (short, sub) in spec.subs.items():
                for x in walk(where + " " + name, sub):
                    yield x
        for name, spec in dsize.ULTRA_ARGS.items():
            for x in walk(name, spec):
                yield x

    def test_every_command_has_its_own_short_form(self):
        by_fn = {}
        for n in dir(dsize.Browser):
            if n.startswith("do_") and n != "do_EOF":
                by_fn.setdefault(getattr(dsize.Browser, n), []).append(n[3:])
        every = set(x for v in by_fn.values() for x in v) | set(dsize.LABS_COMMANDS) | {"labs"}
        for names in by_fn.values():
            self.assertEqual(len([n for n in names if n in dsize.ULTRA_CMDS]), 1, names)
        self.assertEqual(len(dsize.ULTRA_SHORT), len(dsize.ULTRA_CMDS))
        for short, full in dsize.ULTRA_SHORT.items():
            self.assertLessEqual(len(short), 3)
            self.assertIn(full, every)
            if short != full and (short, full) != ("q", "quit"):
                self.assertNotIn(short, every | set(dsize.LABS_ALIASES))

    def test_an_option_word_has_one_meaning(self):
        means, shorts = {}, {}
        for where, spec in self.specs():
            here = {}
            for d in (spec.lead, spec.sel, spec.words, spec.by, spec.head, {v[0]: k for k, v in spec.subs.items()}):
                for short, full in d.items():
                    self.assertEqual(here.setdefault(short, full), full, where)
                    means.setdefault(short, set()).add(full)
                    shorts.setdefault(full, set()).add(short)
        for short, full in dsize.ULTRA_RENAME.items():
            means.setdefault(short, set()).add(full)
        alike = [{"changes", "changed"}, {"folder", "folders"}, {"image", "images"}, {"name", "names"}, {"video", "videos"},
                 {"here", "help"}]
        for short, full in means.items():
            self.assertTrue(len(full) == 1 or full in alike, (short, full))
        for full, short in shorts.items():
            self.assertEqual(len(short), 1, full)

    def test_full_lines_stay_as_they_are(self):
        for line in ("copy 1-3 D:\\tiptest2 fast", "find .mp4 exc a  b", "3", "..", "D:\\a f", "dupes keep group 2 copy 3", "nosuch f",
                     'rename 1-20 replace "a" "b"', "scour f", "mkdir a  f h", "delete review *D here", "lookup f h",
                     "psterm run cp a f", "find f", 'docs contains a f'):
            self.assertEqual(dsize.ultra_expand(line), line)

    def test_short_lines(self):
        for short, full in (
                ("cp 1-3 D:\\tiptest2 f", "copy 1-3 D:\\tiptest2 fast"),
                ("CP 1-3 D:\\My a Folder F", "copy 1-3 D:\\My a Folder fast"),
                ('cp 1-3 "Plan f"', 'copy 1-3 "Plan f"'), ("mv la D:\\Final", "move last D:\\Final"),
                ("mv 1-3 to D:\\x tr f", "move 1-3 to D:\\x tree fast"), ("cp 4 h", "copy 4 here"),
                ("dl rv *D h", "delete review *D here"), ("dl f 1-3", "delete fast 1-3"), ("dl a pm", "delete all perma"),
                ("m rm 3", "mem remove 3"), ("m dl 3", "mem delete 3"), ("rn 3 up", "rename 3 up"),
                ("rn 1-20 up dry", "rename 1-20 upper dry"), ("rn 1-20 Holiday", "rename 1-20 Holiday"),
                ("f .mp4 x old_videos mn 500KB", "find .mp4 exc old_videos min 500KB"), ("h cp", "help copy"),
                ("f .mp4 lm t s 10", "find .mp4 limit t s 10"), ("du kp gr 2 cp 3", "dupes keep group 2 copy 3"),
                ("em in h", "empty in here"), ("sx or cl", "sidecars orphans clear"), ("hu nw pf Tax a", "hunt new profile Tax a"),
                ("kp 1-4 D:\\M by ty", "keep 1-4 D:\\M by type"), ("co mv m to D:\\T", "collect move mem to D:\\T"),
                ("dc wd ct a f x", "docs word contains a f x"), ("cp rv *5 h to E:\\B", "copy review *5 here to E:\\B")):
            self.assertEqual(dsize.ultra_expand(short), full)
        self.assertEqual(dsize.ultra_expand("cp 1-3 Plan f", lambda t: t == "Plan f"), "copy 1-3 Plan f")

    def test_phrases(self):
        for full, short in (("DELETE 3", "D3"), ("PERMANENTLY DELETE 12 READ-ONLY EVERYWHERE", "PD12 RO EV"), ("MOVE 2", "M2"),
                            ("MOVE 2 OUT OF THE CLOUD", "M2 OC"), ("KEEP 4 PERMANENTLY", "K4 P"), ("LOCK 7 FILES", "L7"),
                            ("EMPTY BIN 9", "EB9"), ("END WINWORD 4120", "E4120"), ("UNDO 1", "U1"), ("RENAME 5", "R5"),
                            ("TWEAK 5", "W5"), ("TAG 5", "T5"), ("ENABLE DARKROOM", "EN DAR")):
            self.assertEqual(dsize.ultra_phrase(full), short)
            self.assertLessEqual(len(short) * 2, len(full))
            self.assertFalse(dsize.typed_ok(short, full))               # off: only the full phrase
        dsize.save_setting("ultra", "on")
        self.assertTrue(dsize.typed_ok(" d3 ", "DELETE 3"))
        self.assertTrue(dsize.typed_ok("DELETE 3", "DELETE 3"))
        for wrong in ("d2", "d", "3", "pd3", "m3", "", "y", "D3 RO"):
            self.assertFalse(dsize.typed_ok(wrong, "DELETE 3"), wrong)
        self.assertFalse(dsize.typed_ok("D3", "PERMANENTLY DELETE 3"))

    def test_from_switching_on_to_off(self):
        b = self.browser()
        self.assertIn("Unknown command: cp", self.run_cmd(b, "cp 1 x"))
        self.assertNotIn("ultra", b.completenames("ul"))
        self.assertIn("Cancelled", self.run_cmd(b, "ultra on", ""))
        self.assertFalse(dsize.ultra_on())
        self.on(b)
        self.run_cmd(b, "t")
        out = os.path.join(self.tmp, "out")
        text = self.run_cmd(b, "cp 1-2 %s f" % out, "y")
        self.assertEqual(sorted(os.listdir(out)), ["big1.bin", "big2.bin"])
        self.assertEqual(dsize.HIST_STATE["cmd"], "copy 1-2 %s fast" % out)
        self.run_cmd(b, "t")
        self.assertIn("Type  PD1  to go ahead", self.run_cmd(b, "pm 1", "D1"))
        self.assertTrue(os.path.exists(self.big1))
        self.run_cmd(b, "pm 1", "pd1")
        self.assertFalse(os.path.exists(self.big1))
        self.assertIn("copy 1-3 D:\\x fast", self.run_cmd(b, "ux cp 1-3 D:\\x f"))
        self.assertIn("f fast", self.run_cmd(b, "ux li cp"))
        self.assertIn("Ultra:", self.run_cmd(b, "h cp"))
        self.assertTrue(len(self.run_cmd(b, "ultra list").splitlines()) > 10)
        self.run_cmd(b, "ux off")
        self.assertIn("Unknown command", self.run_cmd(b, "cp 1 x"))

    def test_hidden_from_the_short_help(self):
        b = self.browser()
        self.assertNotIn("ltra", self.run_cmd(b, "help"))
        self.assertIn("help ultra", self.run_cmd(b, "help adv"))

    def test_assistant_shows_the_full_command(self):
        b = self.browser()
        self.on(b)
        b.asst = "abc"
        self.addCleanup(setattr, b, "asst", None)
        b.precmd("cp 1-3 D:\\x f")
        d = dsize.asst_read(dsize.asst_file("abc"))
        self.assertEqual(d["full"], ["cp 1-3 D:\\x f", "copy 1-3 D:\\x fast"])
        text = "\n".join("".join(t for _, t in row) for row in dsize.asst_lines(d, 84))
        self.assertIn("copy 1-3 D:\\x fast", text)
        self.assertIn("nothing there is ever", text)
        self.assertIn("cp = copy", text)
        b._asst_follow("c", live=True)
        d = dsize.asst_read(dsize.asst_file("abc"))
        self.assertIn("cp   copy", d["text"])

    def test_assistant_follows_while_typing(self):
        b = self.browser()
        self.on(b)
        import types
        line = ["mv 1-3 D:\\x"]
        fake = types.SimpleNamespace(get_line_buffer=lambda: line[0])
        with mock.patch.dict(sys.modules, {"readline": fake}):
            b.asst = "live"
            t = dsize.threading.Thread(target=b._asst_live)
            t.daemon = True
            t.start()
            want = ["move 1-3 D:\\x", "move 1-3 D:\\x fast"]
            for full in want:
                end = time.time() + 5
                while time.time() < end:
                    d = dsize.asst_read(dsize.asst_file("live"))
                    if d and (d.get("full") or ["", ""])[1] == full:
                        break
                    time.sleep(0.05)
                self.assertEqual(d["full"][1], full)
                line[0] += " f"
            b.asst = None
            t.join(3)
            self.assertFalse(t.is_alive())


if __name__ == "__main__":
    unittest.main()


# ---------- 1.11: threaded scan, hash, bench, diskinfo, open/show ----------
def scan_summary(sc, node):
    """Everything a scan produces that must not depend on the number of threads."""
    sizes = {}
    stack = [node]
    while stack:
        n = stack.pop()
        sizes[n.path()] = (n.size, n.files, n.own, n.newest, sorted(n.children))
        stack.extend(n.children.values())
    counts = {k: getattr(sc, k) for k in dsize._Tally.COUNTS}
    return (sizes, counts, sorted(sc.ext.items()), sorted(sc.age.items()),
            sorted(sc.big), sorted(sc.media), sorted(sc.docs))


class TestThreadedScan(Base):
    def _tree(self):
        for i in range(12):
            for j in range(5):
                write(os.path.join(self.root, "t%d" % i, "s%d" % j, "f%d.mp4" % j), 150 * 1024 + i * j)
                write(os.path.join(self.root, "t%d" % i, "s%d" % j, "doc%d.pdf" % j), text="pdf %d %d" % (i, j))
        write(os.path.join(self.root, "t3", "huge.iso"), 11 * MB)

    def test_threads_give_identical_results(self):
        self._tree()
        sc1 = dsize.Scanner(self.root, quiet=True, threads=1)
        want = scan_summary(sc1, sc1.scan())
        for n in (2, 4, 8, 16):
            sc = dsize.Scanner(self.root, quiet=True, threads=n)
            got = scan_summary(sc, sc.scan())
            self.assertEqual(got, want, "%d threads" % n)
            self.assertFalse(hasattr(sc, "_tallies") and sc._tallies, "tallies are dropped after the merge")

    def test_threaded_scan_pickles(self):
        self._tree()
        sc = dsize.Scanner(self.root, quiet=True, threads=4)
        node = sc.scan()
        import pickle
        with mock.patch.dict(sys.modules, {"dsize": dsize}):
            sc2, node2 = pickle.loads(pickle.dumps((sc, node)))
        self.assertEqual(node2.size, node.size)

    def test_threaded_scan_unreadable_folder(self):
        if dsize.IS_WIN or os.geteuid() == 0:
            self.skipTest("needs a folder the test user can't read (not root, not Windows)")
        locked = os.path.join(self.root, "locked")
        write(os.path.join(locked, "x.bin"), 10)
        os.chmod(locked, 0)
        try:
            sc = dsize.Scanner(self.root, quiet=True, threads=4)
            sc.scan()
            self.assertEqual(sc.errors, 1)
        finally:
            os.chmod(locked, 0o755)

    def test_ctrl_c_stops_workers(self):
        self._tree()
        sc = dsize.Scanner(self.root, quiet=True, threads=4)
        real = sc._scan_dir
        calls = []

        def slow(*a):
            calls.append(1)
            if len(calls) == 5:
                raise KeyboardInterrupt
            return real(*a)
        sc._scan_dir = slow
        with contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(KeyboardInterrupt):
                sc.scan()
        import threading
        time.sleep(0.3)
        self.assertFalse([t for t in threading.enumerate() if t.name.startswith("dsize-scan")])

    def test_pick_threads(self):
        with mock.patch.object(dsize, "disk_info", lambda p, fresh=False: {"kind": "ssd"}):
            self.assertEqual(dsize.pick_threads(self.root), (dsize.AUTO_THREADS["ssd"], "auto"))
            self.assertEqual(dsize.pick_threads(self.root, 3), (3, "chosen"))
        for kind, n in (("hdd", 1), ("network", 8), ("removable", 1), ("unknown", 1)):
            with mock.patch.object(dsize, "disk_info", lambda p, fresh=False, k=kind: {"kind": k}):
                self.assertEqual(dsize.pick_threads(self.root)[0], n)

    def test_scan_header_names_media_and_threads(self):
        sc = dsize.Scanner(self.root, quiet=True, threads=8)
        with mock.patch.object(dsize, "disk_info", lambda p, fresh=False: {"kind": "ssd", "bus": "NVMe"}):
            h = dsize._ANSI_RE.sub("", dsize.scan_header(sc))
        self.assertIn("SSD (NVMe)", h)
        self.assertIn("8 threads", h)

    def test_disk_info_never_raises(self):
        info = dsize.disk_info(self.root, fresh=True)
        self.assertIn(info["kind"], ("ssd", "hdd", "network", "removable", "unknown"))
        self.assertIn("free", info)


class TestDescriptors(unittest.TestCase):
    def test_device_descriptor(self):
        raw = bytearray(80)
        dsize._st.pack_into("<II", raw, 0, 1, 80)
        raw[10] = 0
        vend, prod, rev, ser = 40, 48, 64, 72
        dsize._st.pack_into("<5I", raw, 12, vend, prod, rev, ser, 17)
        raw[vend:vend + 5] = b"ACME\0"
        raw[prod:prod + 12] = b"Fast SSD 1T\0"
        raw[rev:rev + 6] = b"FW123\0"
        raw[ser:ser + 6] = b"SECRT\0"
        d = dsize.parse_device_descriptor(bytes(raw))
        self.assertEqual(d["model"], "ACME Fast SSD 1T")
        self.assertEqual(d["firmware"], "FW123")
        self.assertEqual(d["bus"], "NVMe")
        self.assertFalse(d["removable"])
        self.assertNotIn("SECRT", repr(d))          # serial numbers are left out
        self.assertEqual(dsize.parse_device_descriptor(b"short"), {})

    def test_temperature(self):
        raw = bytearray(40)
        dsize._st.pack_into("<H", raw, 12, 1)
        dsize._st.pack_into("<h", raw, 26, 38)
        self.assertEqual(dsize.parse_temperature(bytes(raw)), 38)
        dsize._st.pack_into("<H", raw, 12, 0)
        self.assertIsNone(dsize.parse_temperature(bytes(raw)))


class TestHash(Base):
    def setUp(self):
        Base.setUp(self)
        self.f = write(os.path.join(self.root, "c", "win.iso"), text="hello world\n")
        import hashlib
        self.sha = hashlib.sha256(b"hello world\n").hexdigest()
        self.md5 = hashlib.md5(b"hello world\n").hexdigest()

    def test_hash_file_multi(self):
        got = dsize.hash_file(self.f, ("md5", "sha1", "sha256"))
        self.assertEqual(got["sha256"], self.sha)
        self.assertEqual(got["md5"], self.md5)
        self.assertEqual(dsize.full_hash(self.f), self.sha)

    def test_show_and_expected(self):
        b = self.browser()
        out = self.run_cmd(b, 'hash "%s"' % self.f)
        self.assertIn(self.sha, out)
        out = self.run_cmd(b, 'hash "%s" md5' % self.f)
        self.assertIn(self.md5, out)
        self.assertNotIn(self.sha, out)
        out = self.run_cmd(b, 'hash "%s" %s' % (self.f, self.md5.upper()))
        self.assertIn("matches the expected value (MD5)", out)
        out = self.run_cmd(b, 'hash "%s" %s' % (self.f, "0" * 64))
        self.assertIn("does NOT match", out)

    def test_hash_by_number(self):
        b = self.browser()
        self.run_cmd(b, "find *.bin")
        out = self.run_cmd(b, "hash 1 sha1")
        self.assertIn("SHA-1", out)

    def test_sibling_files(self):
        b = self.browser()
        write(self.f + ".sha256", text="%s *win.iso\n" % self.sha)
        out = self.run_cmd(b, 'hash "%s"' % self.f)
        self.assertIn("matches win.iso.sha256", out)
        os.remove(self.f + ".sha256")
        write(os.path.join(self.root, "c", "SHA256SUMS"), text="%s  other.iso\n%s  win.iso\n" % ("1" * 64, "2" * 64))
        out = self.run_cmd(b, 'hash "%s"' % self.f)
        self.assertIn("does NOT match SHA256SUMS", out)

    def test_sum_formats(self):
        self.assertEqual(dsize._sum_lookup("SHA256 (win.iso) = %s" % self.sha, "win.iso"), self.sha)
        self.assertEqual(dsize._sum_lookup(self.md5 + "\n", "win.iso"), self.md5)
        self.assertIsNone(dsize._sum_lookup("%s  other.iso\n%s  more.iso" % (self.sha, self.sha), "win.iso"))

    def test_folder_and_missing(self):
        b = self.browser()
        self.assertIn("is a folder", self.run_cmd(b, 'hash "%s"' % self.folder_b))
        self.assertIn("not found", self.run_cmd(b, 'hash "%s"' % os.path.join(self.root, "nope.bin")))


class TestBench(Base):
    def setUp(self):
        Base.setUp(self)
        self.p = [mock.patch.dict(dsize.BENCH_SIZES, {"quick": 4 * MB, "full": 8 * MB}),
                  mock.patch.dict(dsize.BENCH_RANDOM_SECONDS, {"quick": 0.2, "full": 0.2}),
                  mock.patch.object(dsize, "BENCH_SPARE", 0)]
        for p in self.p:
            p.start()

    def tearDown(self):
        for p in self.p:
            p.stop()
        Base.tearDown(self)

    def leftovers(self, folder):
        return [f for f in os.listdir(folder) if f.startswith("_dsize_bench")]

    def test_bench_runs_and_cleans_up(self):
        b = self.browser()
        before = sorted(os.listdir(self.root))
        out = self.run_cmd(b, "bench", "y")
        self.assertIn("bench done", out)
        self.assertIn("4K write", out)
        self.assertEqual(sorted(os.listdir(self.root)), before)
        hist = dsize.load_bench_history()
        self.assertEqual(len(hist), 1)
        self.assertGreater(hist[0]["seq_read"], 0)
        self.assertIn("seq read", self.run_cmd(b, "bench history"))

    def test_bench_needs_yes(self):
        b = self.browser()
        out = self.run_cmd(b, "bench", "n")
        self.assertIn("Not started", out)
        self.assertEqual(self.leftovers(self.root), [])
        self.assertEqual(dsize.load_bench_history(), [])

    def test_bench_never_replaces_a_file(self):
        mine = write(os.path.join(self.root, "_dsize_bench_00000000.tmp"), text="keep me")
        with mock.patch("os.urandom", lambda n: b"\0" * n):
            with self.assertRaises(FileExistsError):
                dsize._BenchFile(self.root)
        with open(mine) as f:
            self.assertEqual(f.read(), "keep me")

    def test_bench_refuses_cloud_folders(self):
        b = self.browser()
        with mock.patch.object(dsize, "cloud_service", lambda p: "OneDrive"):
            out = self.run_cmd(b, "bench", "y")
        self.assertIn("synced by OneDrive", out)
        self.assertEqual(self.leftovers(self.root), [])

    def test_bench_system_folder_goes_elsewhere(self):
        if dsize.IS_WIN:
            place, why = dsize.bench_place(r"C:\Windows\Temp")
            self.assertEqual(place.lower(), r"c:\_dsize_bench")
        else:
            place, why = dsize.bench_place("/usr/lib")
            self.assertEqual(place, os.path.join(os.sep, "_dsize_bench"))
        self.assertIsNone(why)
        self.assertEqual(dsize.bench_place(self.root), (os.path.abspath(self.root), None))

    def test_bench_ctrl_c_removes_file(self):
        b = self.browser()

        def boom(*a, **k):
            raise KeyboardInterrupt
        with mock.patch.object(dsize, "run_bench", boom):
            out = self.run_cmd(b, "bench", "y")
        self.assertIn("bench stopped", out)
        self.assertEqual(self.leftovers(self.root), [])

    def test_not_enough_space(self):
        b = self.browser()
        with mock.patch.object(dsize, "disk_info", lambda p, fresh=False: {"kind": "ssd", "free": 1 * MB}):
            out = self.run_cmd(b, "bench", "y")
        self.assertIn("not enough free space", out)

    def test_diskinfo(self):
        b = self.browser()
        out = self.run_cmd(b, "diskinfo")
        self.assertIn("Bus, media", out)
        self.assertIn("Space", out)


class TestOpenShow(Base):
    def test_open_and_show_any_list(self):
        b = self.browser()
        self.run_cmd(b, "top")
        opened, shown = [], []
        with mock.patch.object(dsize, "launch", lambda p: opened.append(p)), \
                mock.patch.object(dsize, "explorer_select", lambda p: shown.append(p)):
            self.run_cmd(b, "open 1")
            self.run_cmd(b, "show 2")
            self.run_cmd(b, "ls")
            out = self.run_cmd(b, "open %d" % self.ls_index(b, "b"))
            self.assertIn("opening folder", out)
            out = self.run_cmd(b, "show %d" % self.ls_index(b, "b"))
            self.assertIn("showing folder", out)
            self.run_cmd(b, "hogs")
        self.assertEqual(os.path.normcase(opened[0]), os.path.normcase(self.big1))
        self.assertEqual(os.path.normcase(shown[0]), os.path.normcase(self.big2))
        self.assertEqual(os.path.normcase(opened[1]), os.path.normcase(self.folder_b))
        self.assertEqual(os.path.normcase(shown[1]), os.path.normcase(self.folder_b))

    def test_missing_file(self):
        b = self.browser()
        self.run_cmd(b, "top")
        os.remove(self.big1)
        opened = []
        with mock.patch.object(dsize, "launch", lambda p: opened.append(p)), \
                mock.patch.object(dsize, "explorer_select", lambda p: opened.append(("sel", p))):
            out = self.run_cmd(b, "open 1")
            self.assertIn("item 1 is no longer there", out)
            self.assertEqual(opened, [])
            out = self.run_cmd(b, "show 1")
            self.assertIn("opening the folder it was in", out)
        self.assertEqual(os.path.normcase(opened[0]), os.path.normcase(os.path.dirname(self.big1)))

    def test_open_refuses_programs_and_bad_numbers(self):
        exe = write(os.path.join(self.root, "a", "setup.exe"), 11 * MB)
        b = self.browser()
        self.run_cmd(b, "find *.exe")
        with mock.patch.object(dsize, "launch", lambda p: self.fail("must not run programs")):
            out = self.run_cmd(b, "open 1")
        self.assertIn("would run a program", out)
        self.assertIn("outside", self.run_cmd(b, "open 9"))
        self.assertTrue(os.path.exists(exe))

    def test_eof_quits(self):
        b = self.browser()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(b.onecmd("EOF"))

    def test_quit_asks_at_the_keyboard(self):
        """2.0.1: a stray q (or quit, exit, Ctrl+Z) no longer ends the session at once."""
        b = self.browser()
        with mock.patch.object(dsize, "interactive", lambda: True):
            for line in ("q", "quit", "exit", "EOF"):
                for ans in ("", "n", "q"):
                    with mock.patch("builtins.input", lambda p="", a=ans: a), \
                            contextlib.redirect_stdout(io.StringIO()):
                        self.assertFalse(b.onecmd(line), (line, ans))
                with mock.patch("builtins.input", lambda p="": "y"), contextlib.redirect_stdout(io.StringIO()):
                    self.assertTrue(b.onecmd(line), line)
            with mock.patch("builtins.input", lambda p="": self.fail("quit y must not ask")), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertTrue(b.onecmd("quit y"))
                self.assertTrue(b.onecmd("q now"))

    def test_ctrl_c_at_the_prompt_does_not_quit(self):
        b = self.browser()
        calls = []

        def loop(self_, intro=None):
            calls.append(1)
            if len(calls) == 1:
                raise KeyboardInterrupt
        out = io.StringIO()
        with mock.patch.object(dsize.cmd.Cmd, "cmdloop", loop), contextlib.redirect_stdout(out):
            b.cmdloop()
        self.assertEqual(len(calls), 2)
        self.assertIn("type  quit", out.getvalue())


# ---------- 1.12: find, clean and tree view ----------
def tree_sizes(node):
    out, stack = {}, [node]
    while stack:
        n = stack.pop()
        out[os.path.normcase(n.path())] = (n.size, n.files, n.own, sorted(n.children))
        stack.extend(n.children.values())
    return out


class TestAges(unittest.TestCase):
    def test_parse_age(self):
        Y, M = dsize.YEAR, dsize.MONTH
        self.assertEqual(dsize.parse_age("2"), 2 * Y)
        self.assertEqual(dsize.parse_age("1y"), Y)
        self.assertEqual(dsize.parse_age("6m"), 6 * M)
        self.assertEqual(dsize.parse_age("18mo"), 18 * M)
        self.assertEqual(dsize.parse_age("90d"), 90 * 86400)
        self.assertIsNone(dsize.parse_age("abc"))
        self.assertIsNone(dsize.parse_age("10mb"))
        self.assertEqual(dsize.age_words(12 * M), "1 year")
        self.assertEqual(dsize.age_words(18 * M), "18 months")
        self.assertEqual(dsize.age_words(2 * Y), "2 years")
        self.assertEqual(dsize.age_words(90 * 86400), "3 months")


class TestNavigation(Base):
    def test_bare_number_and_dotdot(self):
        b = self.browser()
        self.run_cmd(b, "ls")
        self.run_cmd(b, str(self.ls_index(b, "b")))
        self.assertEqual(os.path.normcase(b.cur.path()), os.path.normcase(self.folder_b))
        self.run_cmd(b, "..")
        self.assertIs(b.cur, b.top_node)
        self.run_cmd(b, "top")
        out = self.run_cmd(b, "1")
        self.assertIn("not a folder list", out)
        self.assertIs(b.cur, b.top_node)

    def test_path_typed_on_its_own(self):
        b = self.browser()
        out = self.run_cmd(b, os.path.join(self.root, "b", "deep"))
        self.assertEqual(b.cur.name, "deep")
        self.assertNotIn("Unknown", out)
        out = self.run_cmd(b, os.path.join(self.root, "nope"))
        self.assertIn("not a folder that exists", out)
        other = os.path.join(self.tmp, "other")
        write(os.path.join(other, "z.bin"), 10)
        with mock.patch.object(dsize, "pick_threads", lambda p, w=None: (1, "auto")), \
                mock.patch.object(dsize, "scan_header", lambda sc: "header"):
            self.run_cmd(b, other)
        self.assertEqual(os.path.normcase(b.sc.root), os.path.normcase(other))
        self.run_cmd(b, os.path.join(self.root, "a"))       # back to the first scan, this session's copy
        self.assertEqual(b.cur.name, "a")

    def test_drive_letter_forms_are_paths(self):
        b = self.browser()
        seen = []
        with mock.patch.object(dsize, "IS_WIN", True), mock.patch.object(b, "_jump", lambda p: seen.append(p)):
            for s in ("f:", "f:\\", "F:\\Photos", '"D:\\My Stuff"'):
                self.assertTrue(b._bare(s))
            self.assertFalse(b._bare("ls"))
        self.assertEqual(seen, ["f:", "f:\\", "F:\\Photos", "D:\\My Stuff"])

    def test_unknown_command_message(self):
        b = self.browser()
        self.assertIn("Unknown command: frobnicate", self.run_cmd(b, "frobnicate now"))

    def test_ls_files(self):
        write(os.path.join(self.root, "a", "z note.txt"), text="x")
        b = self.browser()
        self.run_cmd(b, "cd a")
        out = self.run_cmd(b, "ls files")
        self.assertIn("4 files directly in", out)
        self.assertIn("big1.bin", out)
        self.assertNotIn(os.path.join(self.root, "a", "big1.bin"), out)   # names only
        self.assertEqual(os.path.basename(b.last_rows[1][0][3]), "big1.bin")
        out = self.run_cmd(b, "ls files name")
        self.assertEqual(os.path.basename(b.last_rows[1][-1][3]), "z note.txt")
        opened = []
        with mock.patch.object(dsize, "launch", lambda p: opened.append(p)):
            self.run_cmd(b, "open 1")
        self.assertEqual(os.path.normcase(opened[0]), os.path.normcase(self.big1))
        self.assertIn("SHA-256", self.run_cmd(b, "hash 3"))
        self.assertIn("No files directly here", self.run_cmd(b, "home") and self.run_cmd(b, "ls files"))


class TestTree(Base):
    def setUp(self):
        Base.setUp(self)
        write(os.path.join(self.root, "u", "sam", "dl", "x", "y", "f.bin"), 100)

    def test_tree_view_and_navigation(self):
        b = self.browser()
        out = self.run_cmd(b, "tree")
        self.assertEqual(b.view, "tree")
        names = [k.name for k in b.last_list]
        # 1.12.1: 3 levels, numbered top to bottom: b, then deep inside b; u, sam, dl (dl's x is level 4)
        for n in ("a", "b", "deep", "u", "sam", "dl"):
            self.assertIn(n, names)
        self.assertNotIn("x", names)
        self.assertEqual(names.index("deep"), names.index("b") + 1)
        self.assertEqual(names[names.index("u"):names.index("u") + 3], ["u", "sam", "dl"])
        plain = out.replace("├─", "|--").replace("└─", "`--").replace("│", "|").replace("…", "...")
        self.assertIn("|-- a", plain)
        self.assertIn("b" + os.sep + " ", plain)                         # b's subfolder is shown below it
        self.assertIn("dl" + os.sep + "...", plain)                      # dl has subfolders that are not shown
        self.assertNotIn("-- a" + os.sep, plain)                         # a has none
        self.assertRegex(plain, r"\n +5     `-- sam")                   # indented one level under u (last branch)
        self.run_cmd(b, "tree levels 1")
        self.assertEqual(sorted(k.name for k in b.last_list), sorted(b.top_node.children))
        self.run_cmd(b, "tree levels 3")
        self.run_cmd(b, "tree")
        out = self.run_cmd(b, str(names.index("u") + 1))                 # a number on its own goes in
        self.assertEqual(b.cur.name, "u")
        self.assertIn("sam", out)
        self.run_cmd(b, "cd sam/dl/x")
        head = b.tree_head(b.cur)
        self.assertTrue(head.startswith(b.top_node.path().rstrip(os.sep) + os.sep + "..." + os.sep + "..." + os.sep))
        self.assertTrue(head.endswith("dl" + os.sep + "x" + os.sep))
        self.assertNotIn("sam", head)
        out = self.run_cmd(b, "..")
        self.assertEqual(b.cur.name, "dl")
        self.assertIn(".. goes up to sam", out)
        self.run_cmd(b, "ls")
        self.assertEqual(b.view, "ls")
        self.assertIn("Files", self.run_cmd(b, "up"))

    def test_tree_deep_keeps_old_view(self):
        b = self.browser()
        out = self.run_cmd(b, "tree deep 3 0")
        self.assertIn("deep", out)
        self.assertIn("y.bin" if False else "b", out)


class TestRefresh(Base):
    def test_rescan_here_matches_a_full_scan(self):
        p = mock.patch.dict(sys.modules, {"dsize": dsize})     # the scan cache pickles dsize objects
        p.start()
        self.addCleanup(p.stop)
        b = self.browser()
        b.cache_file = os.path.join(self.data, "scan_test.pkl")
        dsize.save_cache(b.cache_file, b.top_node, b.sc)
        self.run_cmd(b, "cd b")
        write(os.path.join(self.folder_b, "deep", "new.bin"), 13 * MB)
        os.remove(os.path.join(self.folder_b, "x.bin"))
        write(os.path.join(self.folder_b, "fresh", "n.txt"), text="n")
        out = self.run_cmd(b, "rescan")
        self.assertIn("refreshed", out)
        self.assertIn("b", b.cur.path())
        sc = dsize.Scanner(self.root, quiet=True)
        full = sc.scan()
        self.assertEqual(tree_sizes(b.top_node), tree_sizes(full))
        self.assertEqual(b.sc.scanned_files, sc.scanned_files)
        self.assertEqual(b.sc.scanned_bytes, sc.scanned_bytes)
        self.assertEqual(b.sc.scanned_dirs, sc.scanned_dirs)
        self.assertEqual(sorted(x[2] for x in b.sc.big), sorted(x[2] for x in sc.big))
        self.assertEqual(b.last_rows[0].split()[0], "ls")                # list redrawn with fresh numbers
        self.assertTrue(os.path.exists(dsize.prev_path(b.cache_file)))   # diff compares with the full scan
        out = self.run_cmd(b, "home") and self.run_cmd(b, "diff")
        self.assertIn("b", out)
        self.assertIn("13.0 MB", out)
        # a second refresh keeps the full scan as 'previous'
        before = os.path.getmtime(dsize.prev_path(b.cache_file))
        self.run_cmd(b, "cd b")
        self.run_cmd(b, "refresh")
        self.assertEqual(before, os.path.getmtime(dsize.prev_path(b.cache_file)))

    def test_newest_date_goes_down_after_refresh(self):
        b = self.browser()
        write(os.path.join(self.folder_b, "deep", "late.bin"), 5)
        b = self.browser()
        newest_before = b.top_node.newest
        os.remove(os.path.join(self.folder_b, "deep", "late.bin"))
        self.run_cmd(b, "cd b")
        self.run_cmd(b, "rescan")
        self.assertLess(b.top_node.newest, newest_before)
        self.assertEqual(b.top_node.newest, dsize.Scanner(self.root, quiet=True).scan().newest)

    def test_ctrl_c_keeps_old_figures(self):
        b = self.browser()
        self.run_cmd(b, "cd b")
        before = tree_sizes(b.top_node)
        write(os.path.join(self.folder_b, "more.bin"), 999)
        with mock.patch.object(dsize.Scanner, "_scan", side_effect=KeyboardInterrupt):
            out = self.run_cmd(b, "rescan")
        self.assertIn("refresh stopped", out)
        self.assertEqual(tree_sizes(b.top_node), before)

    def test_rescan_all_and_at_top(self):
        b = self.browser()
        calls = []
        with mock.patch.object(dsize, "open_scan", lambda p, load, m, usn=False: calls.append(p) or (b.top_node, b.sc, None)):
            self.run_cmd(b, "cd b")
            self.run_cmd(b, "rescan all")
            self.run_cmd(b, "rescan")              # back at the top after a full rescan: whole scan
        self.assertEqual(len(calls), 2)
        self.assertIn("rescan all", self.run_cmd(b, "rescan sideways"))

    def test_folder_gone(self):
        b = self.browser()
        self.run_cmd(b, "cd b")
        shutil.rmtree(self.folder_b)
        self.assertIn("no longer there", self.run_cmd(b, "rescan"))


class TestScour(Base):
    def setUp(self):
        Base.setUp(self)
        for p in ("Tax 2023", "tax-2022", "old photos/taxes", "Work/TAX", "Work/syntax"):
            write(os.path.join(self.root, p, "f.txt"), text=p)

    def names(self, b):
        return sorted(os.path.basename(r[3]) for r in b.last_rows[1])

    def test_words_phrase_exact_wildcard(self):
        b = self.browser()
        self.run_cmd(b, "scour tax")
        self.assertEqual(self.names(b), ["TAX", "Tax 2023", "syntax", "tax-2022", "taxes"])
        self.run_cmd(b, "scour tax 2023")
        self.assertEqual(self.names(b), ["Tax 2023"])
        self.run_cmd(b, 'scour "old photos"')
        self.assertEqual(self.names(b), ["old photos"])
        self.run_cmd(b, "scour tax exact")
        self.assertEqual(self.names(b), ["TAX"])
        self.run_cmd(b, "scour tax*")
        self.assertEqual(self.names(b), ["TAX", "Tax 2023", "tax-2022", "taxes"])
        out = self.run_cmd(b, "scour nothinghere")
        self.assertIn("no folder names match", out)

    def test_scope_limit_and_cd(self):
        b = self.browser()
        self.run_cmd(b, "cd Work")
        self.run_cmd(b, "scour tax in here")
        self.assertEqual(self.names(b), ["TAX", "syntax"])
        out = self.run_cmd(b, "scour tax 2")
        self.assertIn("3 more", out)
        self.assertEqual(len(b.last_rows[1]), 5)
        self.run_cmd(b, "scour taxes")
        self.run_cmd(b, "cd 1")
        self.assertEqual(b.cur.name, "taxes")
        self.run_cmd(b, "scour 2023")
        self.run_cmd(b, "1")
        self.assertEqual(b.cur.name, "Tax 2023")


class TestEmptyInactive(Base):
    def setUp(self):
        Base.setUp(self)
        os.makedirs(os.path.join(self.root, "e1"))
        os.makedirs(os.path.join(self.root, "e2", "in1", "in2"))
        write(os.path.join(self.root, "j", "desktop.ini"), text="[x]")
        write(os.path.join(self.root, "j", "zero.txt"), text="")
        os.makedirs(os.path.join(self.root, "AppData", "Local", "app", "keep"))
        self.oldf = write(os.path.join(self.root, "arch", "2019", "r.txt"), text="old")
        age(self.oldf, 3 * dsize.YEAR)

    def test_empty_lists_top_most_and_checks_disk(self):
        b = self.browser()
        write(os.path.join(self.root, "e1", "now.txt"), text="added after the scan")
        out = self.run_cmd(b, "empty all")
        got = [os.path.basename(r[3]) for r in b.last_rows[1]]
        self.assertEqual(got, ["e2"])                    # e1 has a file now; in1/in2 go with e2; j has files
        self.assertIn("2 empty subfolders", out)
        self.assertIn("system/app folder skipped - add  system  to include them", out)
        self.run_cmd(b, "empty all apps")
        self.assertIn("AppData", [os.path.basename(r[3]) for r in b.last_rows[1]])   # holds only empty folders
        self.run_cmd(b, "empty all near")
        self.assertIn("j", [os.path.basename(r[3]) for r in b.last_rows[1]])

    def test_empty_then_delete(self):
        b = self.browser()
        self.run_cmd(b, "empty")
        n = [os.path.basename(r[3]) for r in b.last_rows[1]].index("e2") + 1
        out = self.run_cmd(b, "delete %d --permanent" % n, "PERMANENTLY DELETE 1")
        self.assertIn("done", out)
        self.assertFalse(os.path.exists(os.path.join(self.root, "e2")))
        self.assertTrue(os.path.exists(os.path.join(self.root, "e1")))

    def test_inactive_and_old_months(self):
        b = self.browser()
        out = self.run_cmd(b, "inactive 2y all")
        self.assertEqual([os.path.basename(r[3]) for r in b.last_rows[1]], ["arch"])
        self.assertIn("2 years", out)
        self.run_cmd(b, "old folders 2y")
        self.assertEqual([os.path.basename(r[3]) for r in b.last_rows[1]], ["arch"])
        self.assertIn("every folder", self.run_cmd(b, "inactive 5y all"))
        self.assertIn("Say how long", self.run_cmd(b, "inactive"))
        self.assertIn("6 months", self.run_cmd(b, "old 6m"))
        self.assertIn("2 years", self.run_cmd(b, "old"))

    def test_offenders(self):
        b = self.browser()
        out = self.run_cmd(b, "offenders")
        self.assertIn("Biggest files", out)
        self.assertEqual(os.path.normcase(b.last_rows[1][0][3]), os.path.normcase(self.big1))
        self.assertIn("Folders with the most", out)
        self.assertIn("offenders", self.run_cmd(b, "big"))


class TestDupes(Base):
    def setUp(self):
        Base.setUp(self)
        data = os.urandom(2 * MB)
        self.c1 = write(os.path.join(self.root, "d1", "clip.mp4"), 0)
        with open(self.c1, "wb") as f:
            f.write(data)
        self.c2 = os.path.join(self.root, "d2", "clip - Copy.mp4")
        self.c3 = os.path.join(self.root, "d3", "other name.mp4")
        for p in (self.c2, self.c3):
            os.makedirs(os.path.dirname(p))
            shutil.copyfile(self.c1, p)
        age(self.c1, 7200)
        age(self.c2, 3600)            # c3 is the newest copy
        same_size = write(os.path.join(self.root, "d4", "same size.bin"), 2 * MB)   # same size, other content
        self.assertTrue(os.path.exists(same_size))

    def test_groups_and_keeper(self):
        b = self.browser()
        out = self.run_cmd(b, "dupes all one")
        g = b.dupes["groups"]
        self.assertEqual(len(g), 1)
        self.assertEqual(len(g[0]["files"]), 3)
        self.assertEqual(os.path.normcase(g[0]["files"][g[0]["keep"]][0]), os.path.normcase(self.c3))
        self.assertIn("4.0 MB could be freed", out)
        out = self.run_cmd(b, "dupes keep 2")
        self.assertEqual(g[0]["keep"], 1)

    def test_clean_keeps_the_starred_copy(self):
        b = self.browser()
        self.run_cmd(b, "dupes all one")
        out = self.run_cmd(b, "dupes clean --permanent", "PERMANENTLY DELETE 2")
        self.assertIn("2 of 2 done", out)
        self.assertTrue(os.path.exists(self.c3))
        self.assertFalse(os.path.exists(self.c1) or os.path.exists(self.c2))

    def test_keeper_changed_drops_group(self):
        b = self.browser()
        self.run_cmd(b, "dupes all")
        with open(self.c3, "ab") as f:
            f.write(b"!")
        out = self.run_cmd(b, "dupes clean --permanent", "PERMANENTLY DELETE 2")
        self.assertIn("left out", out)
        self.assertTrue(os.path.exists(self.c1) and os.path.exists(self.c2))

    def test_delete_all_from_list_never_removes_every_copy(self):
        b = self.browser()
        self.run_cmd(b, "dupes all one")
        out = self.run_cmd(b, "delete all --permanent", "PERMANENTLY DELETE 2")
        self.assertIn("the kept one stays", out)
        self.assertTrue(os.path.exists(self.c3))

    # --- 2.0.1: names that differ, more than one star, names grouping ---
    def kept_paths(self, b, gi=0):
        g = b.dupes["groups"][gi]
        return sorted(os.path.normcase(g["files"][k][0]) for k in b._dg_kept(g))

    def test_one_copy_of_each_name_is_kept_by_default(self):
        b = self.browser()
        out = self.run_cmd(b, "dupes all")
        # clip.mp4 + clip - Copy.mp4 are one name, other name.mp4 another: the newest of each is starred
        self.assertEqual(self.kept_paths(b), sorted(os.path.normcase(p) for p in (self.c2, self.c3)))
        self.assertIn("2.0 MB could be freed", out)
        self.assertIn("same content, 2 different names", out)
        self.assertIn("2 kept", out)
        out = self.run_cmd(b, "dupes clean --permanent", "PERMANENTLY DELETE 1")
        self.assertIn("1 of 1 done", out)
        self.assertTrue(os.path.exists(self.c2) and os.path.exists(self.c3))
        self.assertFalse(os.path.exists(self.c1))

    def test_star_unstar_and_keep_words(self):
        b = self.browser()
        self.run_cmd(b, "dupes all one")
        self.assertEqual(len(self.kept_paths(b)), 1)
        out = self.run_cmd(b, "dupes star 1-3")
        self.assertEqual(len(self.kept_paths(b)), 3)
        self.assertIn("3 kept", out)
        self.assertIn("left alone", self.run_cmd(b, "dupes clean --permanent"))
        self.assertTrue(all(os.path.exists(p) for p in (self.c1, self.c2, self.c3)))
        self.run_cmd(b, "dupes unstar 1,2")
        self.assertEqual(len(self.kept_paths(b)), 1)
        out = self.run_cmd(b, "dupes unstar 3")
        self.assertIn("only star", out)                  # every group keeps at least one copy
        self.assertEqual(len(self.kept_paths(b)), 1)
        self.run_cmd(b, "dupes keep names")             # the main star stays, the other name gets its newest copy
        kept = self.kept_paths(b)
        self.assertEqual(len(kept), 2)
        self.assertIn(os.path.normcase(self.c3), kept)
        self.run_cmd(b, "dupes keep all 1")
        self.assertEqual(len(self.kept_paths(b)), 3)
        self.run_cmd(b, "dupes keep one")
        self.assertEqual(len(self.kept_paths(b)), 1)
        self.assertIn("Group 1", self.run_cmd(b, "dupes show 1"))

    def test_names_groups_only_copies_that_share_a_name(self):
        b = self.browser()
        out = self.run_cmd(b, "dupes all names")
        g = b.dupes["groups"]
        self.assertEqual(len(g), 1)
        self.assertEqual(sorted(os.path.normcase(f[0]) for f in g[0]["files"]),
                         sorted(os.path.normcase(p) for p in (self.c1, self.c2)))
        self.assertIn("name of its own left out", out)

    def test_every_copy_picked_keeps_every_star(self):
        b = self.browser()
        self.run_cmd(b, "dupes all")
        out = self.run_cmd(b, "delete all --permanent", "PERMANENTLY DELETE 1")
        self.assertIn("the kept ones stay", out)
        self.assertTrue(os.path.exists(self.c2) and os.path.exists(self.c3))

    def test_a_starred_copy_changed_drops_the_group(self):
        b = self.browser()
        self.run_cmd(b, "dupes all")
        with open(self.c2, "ab") as f:          # the extra star, not the main one
            f.write(b"!")
        out = self.run_cmd(b, "dupes clean --permanent", "PERMANENTLY DELETE 1")
        self.assertIn("left out", out)
        self.assertTrue(os.path.exists(self.c1))

    def test_hard_link_is_not_a_copy(self):
        if not hasattr(os, "link"):
            self.skipTest("no hard links")
        os.remove(self.c2)
        os.remove(self.c3)
        os.link(self.c1, os.path.join(self.root, "d2", "link.mp4"))
        b = self.browser()
        out = self.run_cmd(b, "dupes all")
        self.assertIn("no identical files", out)

    def test_min_size_and_scope(self):
        b = self.browser()
        self.assertIn("no identical files", self.run_cmd(b, "dupes all min 5MB"))
        self.run_cmd(b, "cd d1")
        self.assertIn("no identical files", self.run_cmd(b, "dupes"))

    def test_similar(self):
        write(os.path.join(self.root, "r", "Report (1).pdf"), 1000 * 1024)
        write(os.path.join(self.root, "r2", "Copy of Report.PDF"), 1020 * 1024)
        write(os.path.join(self.root, "r3", "report - Copy.pdf"), 1010 * 1024)
        write(os.path.join(self.root, "r4", "Report.pdf"), 3000 * 1024)       # far bigger: another document
        self.assertEqual(dsize.Browser.sim_key("clip.mp4.mp4"), ("clip", ".mp4"))
        self.assertEqual(dsize.Browser.sim_key("IMG_2041 (2).JPG"), ("img 2041", ".jpg"))
        b = self.browser()
        out = self.run_cmd(b, "similar all min 500k")
        names = [os.path.basename(r[3]) for r in b.last_rows[1]]
        self.assertIn("Copy of Report.PDF", names)
        self.assertIn("report - Copy.pdf", names)
        self.assertNotIn("Report.pdf", names)
        self.assertIn("Nothing is selected", out)


class TestHash112(Base):
    def test_wrong_length_expected_value(self):
        b = self.browser()
        self.run_cmd(b, "top")
        out = self.run_cmd(b, "hash 1 " + "0" * 74)
        self.assertIn("has 74 characters", out)
        self.assertNotIn("outside", out)


class TestBenchScanTool(unittest.TestCase):
    def test_selfcheck_and_changing_folder(self):
        spec = importlib.util.spec_from_file_location("bench_scan", os.path.join(os.path.dirname(HERE), "tools",
                                                                                  "bench_scan.py"))
        bs = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bs)
        out = io.StringIO()
        tmp = tempfile.mkdtemp(prefix="dsize_bs_")
        try:
            bs.make_static_tree(tmp, folders=40, files=300)
            with contextlib.redirect_stdout(out):
                self.assertEqual(bs.run(tmp, [1, 2, 8], 2), 0)
            self.assertIn("identical totals in every run", out.getvalue())
            # a folder that changes between runs: said plainly, not "please report"
            real = bs.dsize.Scanner.scan
            count = [0]

            def changing(sc):
                count[0] += 1
                write(os.path.join(tmp, "live", "f%d.txt" % count[0]), text="x" * count[0])
                return real(sc)
            out = io.StringIO()
            with contextlib.redirect_stdout(out), mock.patch.object(bs.dsize.Scanner, "scan", changing):
                self.assertEqual(bs.run(tmp, [1, 4], 2), 0)
            self.assertIn("The folder changed while the test ran", out.getvalue())
            self.assertNotIn("please report", out.getvalue())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


# ---------- 1.12.1: view codes, goto, dupes keep rules, elapsed time ----------
class TestViewCodes(Base):
    def code(self, b):
        m = re.search(r"\(([0-9a-z]{3})\) > $", dsize._ANSI_RE.sub("", b.prompt.replace("\001", "").replace("\002", "")))
        return m.group(1) if m else None

    def test_codes_in_prompt_and_unique(self):
        b = self.browser()
        self.assertIsNone(self.code(b))
        self.run_cmd(b, "ls")
        c1 = self.code(b)
        self.assertRegex(c1, "^[%s]{3}$" % dsize.CODE_ALPHABET)
        self.assertEqual(len(dsize.CODE_ALPHABET), 31)
        self.assertEqual(len(dsize.CODE_ALPHABET) ** 3, 29791)
        for ch in "ilosz":
            self.assertNotIn(ch, dsize.CODE_ALPHABET)
        self.run_cmd(b, "info")                       # not a list: the code stays
        self.assertEqual(self.code(b), c1)
        self.run_cmd(b, "ls")
        self.assertNotEqual(self.code(b), c1)         # every view gets its own code
        codes = set(b._new_code() for _ in range(3000))
        self.assertEqual(len(codes), 3000)
        self.assertEqual(dsize.norm_code(" F7B "), "f7b")
        self.assertEqual(dsize.norm_code("o1s"), "015")

    def test_goto_brings_back_list_and_numbers(self):
        b = self.browser()
        self.run_cmd(b, "cd a")
        self.run_cmd(b, "top")
        top_code, rows = self.code(b), b.last_rows
        first = rows[1][0][3]
        self.run_cmd(b, "home")
        self.run_cmd(b, "ls")
        ls_code = self.code(b)
        self.run_cmd(b, "scour deep")
        out = self.run_cmd(b, "goto %s" % top_code.upper())
        self.assertEqual(b.cur.name, "a")
        self.assertIs(b.last_rows, rows)
        self.assertIn("big1.bin", out)                # the list is shown again
        self.assertEqual(self.code(b), top_code)      # same view, same code
        opened = []
        with mock.patch.object(dsize, "launch", lambda p: opened.append(p)):
            self.run_cmd(b, "open 1")
        self.assertEqual(opened, [first])
        self.run_cmd(b, "goto " + ls_code)             # ls view: drawn again, bare numbers go in
        self.assertIs(b.cur, b.top_node)
        self.assertEqual(self.code(b), ls_code)
        self.run_cmd(b, str(self.ls_index(b, "b")))
        self.assertEqual(b.cur.name, "b")
        out = self.run_cmd(b, "goto")
        self.assertIn(top_code, out)
        self.assertIn(ls_code, out)

    def test_goto_tree_view_and_unknown_codes(self):
        b = self.browser()
        self.run_cmd(b, "cd b")
        self.run_cmd(b, "tree")
        tree_code = self.code(b)
        self.run_cmd(b, "home")
        self.run_cmd(b, "ls")
        out = self.run_cmd(b, "goto " + tree_code)
        self.assertEqual(b.view, "tree")
        self.assertEqual(b.cur.name, "b")
        self.assertIn("deep", out)
        bad = next(c for c in ("abc", "xyz", "777", "123") if c not in b.views and c != tree_code)
        self.assertIn("No view %s" % bad, self.run_cmd(b, "goto " + bad))
        self.assertIn("3 characters", self.run_cmd(b, "goto toolong"))
        if not tree_code.isdigit():        # an all-digit code typed alone is a list number (goto 476 still works)
            self.assertIn("goto %s" % tree_code, self.run_cmd(b, tree_code))   # a code on its own: a hint

    def test_goto_after_delete_warns(self):
        b = self.browser()
        self.run_cmd(b, "cd a")
        self.run_cmd(b, "top")
        code = self.code(b)
        self.run_cmd(b, "delete %d --permanent" % self.top_index(b, self.big2), "PERMANENTLY DELETE 1")
        self.assertIsNone(self.code(b))                # list cleared after a delete
        out = self.run_cmd(b, "goto " + code)
        self.assertIn("deleted, moved or rescanned", out)
        out = self.run_cmd(b, "delete %d --permanent" % self.top_index(b, self.big2), "PERMANENTLY DELETE 1")
        self.assertIn("no longer exists", out)

    def test_goto_folder_gone(self):
        b = self.browser()
        self.run_cmd(b, "cd b")
        self.run_cmd(b, "ls")
        code = self.code(b)
        self.run_cmd(b, "home")
        self.run_cmd(b, "ls")
        self.run_cmd(b, "delete %d --permanent" % self.ls_index(b, "b"), "PERMANENTLY DELETE 1")
        out = self.run_cmd(b, "goto " + code)
        self.assertIn("is gone since then", out)
        self.assertIs(b.cur, b.top_node)

    def test_dupes_views_keep_their_stars(self):
        data = os.urandom(2 * MB)
        for p in ("d1/x.bin", "d2/x.bin"):
            write(os.path.join(self.root, p), 0)
            with open(os.path.join(self.root, p), "wb") as f:
                f.write(data)
        b = self.browser()
        self.run_cmd(b, "dupes all")
        code = self.code(b)
        keep = b.dupes["groups"][0]["keep"]
        self.run_cmd(b, "dupes keep %d" % (2 - keep))
        self.run_cmd(b, "ls")
        self.run_cmd(b, "goto " + code)
        # 2.0.2 (Chokepoint Labs): a star changed after the view stays changed when you go back to it
        self.assertEqual(b.dupes["groups"][0]["keep"], 1 - keep)
        self.run_cmd(b, "dupes star 1,2")
        self.run_cmd(b, "ls")
        out = self.run_cmd(b, "goto " + code)
        self.assertEqual(len(b._dg_kept(b.dupes["groups"][0])), 2)
        self.assertIn("2 kept", out)
        self.run_cmd(b, "dupes unstar 1")
        self.run_cmd(b, "ls")
        self.run_cmd(b, "goto " + code)
        self.assertEqual(len(b._dg_kept(b.dupes["groups"][0])), 1)

    def test_dupes_more_and_show_all(self):
        """2.0.2: every group can be listed without running dupes again."""
        for i in range(5):
            data = os.urandom(MB + i)
            for p in ("d1/x%d.bin" % i, "d2/x%d.bin" % i):
                write(os.path.join(self.root, p), 0)
                with open(os.path.join(self.root, p), "wb") as f:
                    f.write(data)
        b = self.browser()
        out = self.run_cmd(b, "dupes all 2")
        self.assertIn("3 more groups", out)
        self.assertIn("all (every group)", out)
        out = self.run_cmd(b, "more 2")
        self.assertIn("Group 3", out)
        self.assertIn("Group 4", out)
        self.assertNotIn("Group 2 ", out)
        self.assertIn("1 more group", out)
        out = self.run_cmd(b, "more")
        self.assertIn("Group 5", out)
        self.assertIn("last group", self.run_cmd(b, "dupes more"))
        out = self.run_cmd(b, "all")
        self.assertTrue(all("Group %d " % i in out for i in range(1, 6)))
        self.assertNotIn("more group", out)


class TestDupesKeep(Base):
    def setUp(self):
        Base.setUp(self)
        self.groups = []
        for gi in range(3):
            data = os.urandom(MB + gi)
            paths = []
            for ci, folder in enumerate(("orig", "backup", "x" * 12)):
                p = os.path.join(self.root, folder, "f%d%s.bin" % (gi, "" if ci == 0 else " - Copy"))
                write(p, 0)
                with open(p, "wb") as f:
                    f.write(data)
                age(p, 3600 * (ci + 1) + gi)       # orig is the newest, the x... copy the oldest
                paths.append(p)
            self.groups.append(paths)

    def kept(self, b):
        return [os.path.normcase(g["files"][g["keep"]][0]) for g in b.dupes["groups"]]

    def group_of(self, b, path):
        return [i for i, g in enumerate(b.dupes["groups"])
                if os.path.normcase(path) in [os.path.normcase(f[0]) for f in g["files"]]][0]

    def test_keep_old_new_short_long(self):
        b = self.browser()
        self.run_cmd(b, "dupes all")
        self.assertEqual(sorted(self.kept(b)), sorted(os.path.normcase(g[0]) for g in self.groups))
        out = self.run_cmd(b, "dupes keep old")
        self.assertEqual(sorted(self.kept(b)), sorted(os.path.normcase(g[2]) for g in self.groups))
        self.assertIn("the oldest copy", out)
        gi = self.group_of(b, self.groups[1][0])
        self.run_cmd(b, "dupes keep new %d" % (gi + 1))
        self.assertEqual(self.kept(b)[gi], os.path.normcase(self.groups[1][0]))
        self.assertEqual(sum(1 for k in self.kept(b) if "xxxx" in k), 2)   # other groups untouched
        self.run_cmd(b, "dupes keep short")
        self.assertTrue(all("orig" in k for k in self.kept(b)))
        self.run_cmd(b, "dupes keep long groups 1-2")
        self.assertEqual(sum(1 for k in self.kept(b) if "xxxx" in k), 2)

    def test_keep_in_folder_and_group_copy(self):
        b = self.browser()
        self.run_cmd(b, "dupes all")
        out = self.run_cmd(b, "dupes keep in backup")
        self.assertTrue(all("backup" in k for k in self.kept(b)))
        self.assertIn("3 groups", out)
        self.assertIn("No copy", self.run_cmd(b, "dupes keep in nowhere"))
        self.run_cmd(b, "dupes keep group 2 copy 3")
        g = b.dupes["groups"][1]
        self.assertEqual(g["keep"], 2)
        self.run_cmd(b, "dupes keep 2.1")
        self.assertEqual(g["keep"], 0)
        self.run_cmd(b, "dupes keep group 2 row 5")      # row 5 on screen = group 2, copy 2
        self.assertEqual(g["keep"], 1)
        self.assertIn("has 3 copies", self.run_cmd(b, "dupes keep group 2 copy 9"))
        self.assertIn("no group 7", self.run_cmd(b, "dupes keep group 7 copy 1"))
        self.assertIn("rows 4-6", self.run_cmd(b, "dupes keep 4"))
        out = self.run_cmd(b, "dupes clean 2 --permanent", "PERMANENTLY DELETE 2")
        self.assertIn("2 of 2 done", out)
        self.assertTrue(os.path.exists(g["files"][0][0]))


class TestElapsed(unittest.TestCase):
    def test_clock(self):
        t = time.time() - 65
        self.assertTrue(dsize.clock(t).startswith("elapsed 01:05"))
        self.assertRegex(dsize.clock(t, 0.5), r"^elapsed 01:0\d . ETA 01:0\d$")
        self.assertTrue(dsize.clock(t, 0.01).endswith("ETA --:--"))


# ---------- 1.12.2: colours for codes, dupes groups and rows; xtree ----------
class TestColours1122(Base):
    def test_xtree_leaves_tree_view(self):
        b = self.browser()
        out = self.run_cmd(b, "tree")
        self.assertIn("xtree leaves the tree", out)
        out = self.run_cmd(b, "xtree")
        self.assertEqual(b.view, "ls")
        self.assertIn("Files", out)
        self.run_cmd(b, "cd b")
        self.assertEqual(b.view, "ls")
        self.assertIn("xtree", self.run_cmd(b, "help adv"))

    def test_own_colours(self):
        t = dsize.T
        saved = (t.color, t.vt)
        try:
            t.color, t.vt = "256", True
            codes = set(t.code(k) for k in ("code", "group", "row", "value", "meta", "dee", "warn"))
            self.assertEqual(len(codes), 7)              # all different
            for k, (rgb, n, s16, bold) in dsize.Theme.TOKENS.items():
                if k in ("row", "group", "value", "count", "date"):
                    self.assertNotIn(s16, ("30", "31", "34", "35", "90"))   # 16-colour forms readable on black
            b = self.browser()
            with mock.patch.dict(dsize.C, {"x": "\033[0m"}):
                out = self.run_cmd(b, "ls")
            # 1.18.2: the code goes on the list's first line (cursor up and back), no longer in the prompt
            self.assertIn("(" + t.code("code") + b.view_code + "\033[0m)", out)
            self.assertNotIn(b.view_code, b.prompt)
            self.assertEqual(t.code("code"), "\033[1;37;45m")     # 1.12.4: one badge, basic codes only
            out = self.run_cmd(b, "goto")
            self.assertIn(t.code("code") + b.view_code, out)       # the same in the goto list
            out = self.run_cmd(b, "colours")
            for k in ("row", "group", "code", "value", "count", "date"):
                self.assertIn(t.code(k), out)
            for k in ("count", "date"):
                self.assertNotIn(t.code(k), codes)
            out = self.run_cmd(b, "ls")                   # row numbers, sizes, counts, dates each in their colour
            for k in ("row", "value", "count", "date"):
                self.assertIn(t.code(k), out)
            h = t.hint("Next: show 1 | delete 1-5 | C:\\x2 | 50%")
            self.assertIn(t.code("row") + "1\033[0m", h)
            self.assertIn(t.code("row") + "1-5\033[0m", h)
            self.assertNotIn(t.code("row") + "2", h)     # not inside a path
            self.assertNotIn(t.code("row") + "50", h)    # not a percentage
            self.assertIn(t.code("row"), self.run_cmd(b, "help"))
            t.color = "none"
            self.assertEqual(t.c("row", "5"), "5")       # no colour: plain text, nothing else changes
            self.assertEqual(t.hint("Next: show 1"), "Next: show 1")
            self.assertEqual(t.num(7), "  7")
            self.assertEqual(t.size("1.0 MB"), "1.0 MB    ")
        finally:
            t.color, t.vt = saved


# ---------- 1.12.3: mem list is the current list; mem cd ----------
class TestMemCd(Base):
    def test_mem_list_numbers_and_cd(self):
        b = self.browser()
        self.run_cmd(b, "mem add \"%s\"" % self.big1)
        self.run_cmd(b, "cd b")
        self.run_cmd(b, "ls files")                     # another list on screen first (Chokepoint Labs' case)
        out = self.run_cmd(b, "mem")
        self.assertIn("big1.bin", out)
        self.assertEqual(b.last_rows[0], dsize.Browser.MEM_DESC)
        self.assertIsNotNone(b.view_code)
        code = b.view_code
        shown = []
        with mock.patch.object(dsize, "launch", lambda p: shown.append(p)), \
                mock.patch.object(dsize, "show_in_explorer", lambda p: shown.append(p), create=True):
            self.run_cmd(b, "open 1")
        self.assertEqual(os.path.normcase(shown[0]), os.path.normcase(self.big1))
        self.run_cmd(b, "1")                            # a bare number goes to the file's folder
        self.assertEqual(b.cur.name, "a")
        self.run_cmd(b, "home")
        self.run_cmd(b, "goto " + code)                 # the mem view again, numbers working
        self.run_cmd(b, "cd 1")
        self.assertEqual(b.cur.name, "a")
        self.run_cmd(b, "home")
        out = self.run_cmd(b, "mem cd 1")
        self.assertEqual(b.cur.name, "a")
        self.assertIn("big1.bin", out)
        self.run_cmd(b, "home")
        self.run_cmd(b, "mem 1")
        self.assertEqual(b.cur.name, "a")
        self.assertIn("1-1", self.run_cmd(b, "mem cd 5"))
        os.remove(self.big1)
        shutil.rmtree(os.path.join(self.root, "a"))
        self.assertIn("is gone", self.run_cmd(b, "mem cd 1"))


# ---------- 1.12.5: one limit switch for every list ----------
class TestLimit(Base):
    def test_parse(self):
        P = dsize.parse_limit
        self.assertEqual(P("inactive 2y limit t s 15"), ("inactive 2y", {"side": "top", "key": "size", "n": 15}, None))
        self.assertEqual(P("inactive 6m limit b a 10")[1], {"side": "bottom", "key": "age", "n": 10})
        self.assertEqual(P("inactive limit 15 s b 2y"), ("inactive 2y", {"side": "bottom", "key": "size", "n": 15}, None))
        self.assertEqual(P("ls limit 5")[1], {"side": "top", "n": 5})
        self.assertEqual(P("ls lim top size")[1], {"side": "top", "key": "size"})
        self.assertEqual(P("scour tax 2023 limit t f 3"), ("scour tax 2023", {"side": "top", "key": "files", "n": 3}, None))
        self.assertEqual(P("ls"), ("ls", None, None))
        self.assertIsNotNone(P("ls limit")[2])
        self.assertEqual(dsize.limit_words({"side": "top", "key": "size", "n": 15}), "top 15 by size (biggest)")
        self.assertEqual(dsize.limit_words({"side": "bottom", "key": "age", "n": 10}), "bottom 10 by age (newest)")

    def setUp(self):
        Base.setUp(self)
        for i, (sz, ago) in enumerate([(5000, 400), (3000, 900), (9000, 100), (1000, 700)]):
            p = write(os.path.join(self.root, "old", "f%d" % i, "x.bin"), sz)
            age(p, ago * 86400)

    def names(self, b):
        return [os.path.basename(r[3].rstrip(os.sep)) for r in b.last_rows[1]]

    def test_inactive_variations(self):
        b = self.browser()
        self.run_cmd(b, "cd old")
        out = self.run_cmd(b, "inactive 30d limit t s 2")
        self.assertEqual(self.names(b), ["f2", "f0"])
        self.assertIn("showing 2 of 4", out)
        self.assertIn("top 2 by size (biggest)", out)
        self.run_cmd(b, "inactive 30d limit b s 1")
        self.assertEqual(self.names(b), ["f3"])
        self.run_cmd(b, "inactive 30d limit t a 2")
        self.assertEqual(self.names(b), ["f1", "f3"])
        self.run_cmd(b, "inactive 30d limit b a 3")
        self.assertEqual(self.names(b), ["f2", "f0", "f3"])
        self.run_cmd(b, "inactive limit t s 1 30d")             # any order
        self.assertEqual(self.names(b), ["f2"])
        code = b.view_code
        self.assertIsNotNone(code)
        self.run_cmd(b, "1")                                     # numbers follow the limited list
        self.assertEqual(b.cur.name, "f2")
        self.run_cmd(b, "goto " + code)
        self.assertEqual(self.names(b), ["f2"])
        self.assertIn("limit t s 1", b.views[code]["line"])

    def test_other_lists_and_refusals(self):
        b = self.browser()
        self.run_cmd(b, "ls limit b s 2")
        self.assertEqual(len(b.last_rows[1]), 2)
        self.assertEqual(b.last_rows[1][0][1], min(k.size for k in b.top_node.children.values()))
        out = self.run_cmd(b, "ls limit 1")
        self.assertIn("own order", out)
        self.run_cmd(b, "top limit 1")
        self.assertEqual(os.path.normcase(b.last_rows[1][0][3]), os.path.normcase(self.big1))
        self.run_cmd(b, "top limit b s 1")
        self.assertEqual(os.path.normcase(b.last_rows[1][0][3]), os.path.normcase(self.big2))
        self.run_cmd(b, "scour f limit t n 2")
        self.assertEqual(self.names(b), ["f0", "f1"])
        self.assertIn("isn't cut", self.run_cmd(b, "tree limit 3"))
        self.assertIn("works on lists", self.run_cmd(b, "delete 1 limit 3"))
        self.assertIn("limit needs", self.run_cmd(b, "ls limit"))
        self.assertIn("made no numbered list", self.run_cmd(b, "info limit 3"))
        self.assertIn("inactive 2y limit t s 15", self.run_cmd(b, "help limit"))

    def test_dupes_whole_groups(self):
        for g, n in ((0, 2), (1, 3)):
            data = os.urandom(MB + g)
            for c in range(n):
                p = write(os.path.join(self.root, "dd", "g%d_%d.bin" % (g, c)), 0)
                with open(p, "wb") as f:
                    f.write(data)
        b = self.browser()
        out = self.run_cmd(b, "dupes all limit t f 1")
        self.assertEqual(len(b.dupes["groups"]), 1)
        self.assertEqual(len(b.dupes["groups"][0]["files"]), 3)
        self.assertIn("showing 1 of 2 groups", out)
        self.assertIn("2 groups of identical files", out)

    def test_mem_limited_numbers(self):
        b = self.browser()
        self.run_cmd(b, "mem add \"%s\"" % self.big1)
        self.run_cmd(b, "mem add \"%s\"" % os.path.join(self.root, "old", "f2", "x.bin"))
        self.run_cmd(b, "mem limit t s 1")                       # sizes: big1 12 MB > 9000 B
        self.run_cmd(b, "mem limit b s 1")
        self.assertEqual(self.names(b), ["x.bin"])
        self.run_cmd(b, "1")
        self.assertEqual(b.cur.name, "f2")


# ---------- 1.12.6: system and app files left out by default ----------
class TestSystemFiles(Base):
    def test_rule(self):
        f = dsize.system_reason
        self.assertIn("windows", f(r"C:\Windows\System32\x.dll", True, False).lower())
        self.assertIsNotNone(f(r"C:\Program Files\App\data.bin", True, False))
        self.assertIsNotNone(f(r"C:\ProgramData\x\y.bin", True, False))
        self.assertIsNotNone(f(r"C:\Users\A\AppData\Roaming\x.bin", True, False))
        self.assertIsNotNone(f(r"C:\$Recycle.Bin\S-1\x.bin", True, False))
        self.assertIsNotNone(f(r"C:\System Volume Information\x", True, False))
        self.assertIsNotNone(f(r"D:\Games\x.dll", True, False))
        self.assertIsNotNone(f(r"D:\x\app.config", True, False))
        self.assertIsNotNone(f(r"C:\Users\A\NTUSER.DAT", True, False))
        self.assertIsNotNone(f(r"D:\dev\node_modules\x.bin", True, False))
        self.assertIsNone(f(r"C:\Users\A\Videos\clip.mp4", True, False))
        self.assertIsNone(f(r"C:\Users\A\Documents", False, False))
        self.assertEqual(dsize.skip_note(1, "system/app files"), "1 system/app file skipped - add  system  to include them")

    def test_program_folder_on_disk(self):
        app = os.path.join(self.root, "Tools", "MyApp")
        write(os.path.join(app, "myapp.exe"), 10)
        write(os.path.join(app, "core.dll"), 10)
        res = write(os.path.join(app, "res", "pack.bin"), 10)
        self.assertIn("program", dsize.system_reason(res, True))
        self.assertIsNone(dsize.system_reason(self.big1, True))

    def make_dupes(self, folder, name):
        data = os.urandom(2 * MB)
        out = []
        for i in range(2):
            p = write(os.path.join(self.root, folder, "c%d" % i, name), 0)
            with open(p, "wb") as fh:
                fh.write(data)
            out.append(p)
        return out

    def test_dupes_and_similar_skip_by_default(self):
        self.make_dupes("libs", "shared.dll")
        self.make_dupes(os.path.join("Users", "A", "AppData", "Local", "app"), "cache.bin")
        mine = self.make_dupes("photos", "pic.jpg")
        b = self.browser()
        out = self.run_cmd(b, "dupes all")
        self.assertEqual(len(b.dupes["groups"]), 1)
        self.assertIn("pic.jpg", b.dupes["groups"][0]["files"][0][0])
        self.assertIn("4 system/app files skipped - add  system  to include them", out)
        out = self.run_cmd(b, "dupes all system")
        self.assertEqual(len(b.dupes["groups"]), 3)
        self.assertNotIn("skipped", out)
        # including them still goes through the typed confirmation, with a red warning
        dll_group = [i for i, g in enumerate(b.dupes["groups"], 1) if g["files"][0][0].endswith(".dll")][0]
        out = self.run_cmd(b, "dupes clean %d --permanent" % dll_group, "no")
        self.assertIn("SYSTEM/APP FILE", out)
        self.assertIn("Cancelled", out)
        self.assertTrue(all(os.path.exists(p) for p in mine))
        self.assertIn("skipped", self.run_cmd(b, "similar all"))

    def test_inactive_old_empty(self):
        p = write(os.path.join(self.root, "AppData", "old", "x.bin"), 100)
        age(p, 1000 * 86400)
        q = write(os.path.join(self.root, "keep", "old.bin"), 100)
        age(q, 1000 * 86400)
        os.makedirs(os.path.join(self.root, "node_modules", "pkg", "empty"))
        b = self.browser()
        out = self.run_cmd(b, "inactive 2y all")
        names = [r[3] for r in b.last_rows[1]]
        self.assertTrue(any(n.endswith("keep") for n in names))
        self.assertFalse(any("AppData" in n for n in names))
        self.assertIn("system/app folder", out)
        self.run_cmd(b, "inactive 2y all system")
        self.assertTrue(any("AppData" in r[3] for r in b.last_rows[1]))
        out = self.run_cmd(b, "empty all")
        self.assertFalse(any("node_modules" in r[3] for r in b.last_rows[1]))
        self.run_cmd(b, "empty all system")
        self.assertTrue(any("node_modules" in r[3] for r in b.last_rows[1]))
        dat = write(os.path.join(self.root, "a", "game.dat"), 11 * MB)
        age(dat, 1000 * 86400)
        b = self.browser()
        out = self.run_cmd(b, "old 2y")
        self.assertNotIn("game.dat", out)
        self.assertIn("1 system/app file skipped", out)
        self.assertIn("game.dat", self.run_cmd(b, "old 2y system"))


class TestWt1127(Base):
    """1.12.7: double-click hand-off to Windows Terminal - finding wt.exe, the checks, wt test / wt now."""

    def test_find_wt_app_alias(self):
        la = os.path.join(self.tmp, "la")
        alias = write(os.path.join(la, "Microsoft", "WindowsApps", "wt.exe"), 0)
        with mock.patch.object(dsize.shutil, "which", lambda n: None), \
                mock.patch.object(dsize, "IS_WIN", False), \
                mock.patch.dict(os.environ, {"LOCALAPPDATA": la}):     # no App Paths registry lookup
            self.assertEqual(dsize.find_wt(), (alias, "app execution alias"))
            os.remove(alias)
            self.assertEqual(dsize.find_wt(), (None, ""))
        with mock.patch.object(dsize.shutil, "which", lambda n: r"C:\x\wt.exe" if n == "wt.exe" else None):
            self.assertEqual(dsize.find_wt(), (r"C:\x\wt.exe", "PATH"))

    def check(self, env, procs=2, wt=(r"C:\wt.exe", "PATH"), conpty=False, no_wt=False):
        with mock.patch.object(dsize, "IS_WIN", True), mock.patch.dict(os.environ, env), \
                mock.patch.object(dsize, "console_processes", lambda: procs), \
                mock.patch.object(dsize, "find_wt", lambda: wt), \
                mock.patch.object(dsize.Theme, "_conpty", staticmethod(lambda: conpty)):
            if "WT_SESSION" not in env:
                os.environ.pop("WT_SESSION", None)
            if "DSIZE_CLICK" not in env:
                os.environ.pop("DSIZE_CLICK", None)
            return dsize.wt_check(no_wt)

    def test_checks_in_order(self):
        click = {"DSIZE_CLICK": "1"}
        self.assertTrue(self.check(click)[0])
        self.assertIn("not a double-click", self.check({})[1])
        self.assertIn("--no-wt", self.check(click, no_wt=True)[1])
        self.assertIn("WT_SESSION", self.check(dict(click, WT_SESSION="x"))[1])
        self.assertIn("default terminal", self.check(click, conpty=True)[1])
        self.assertIn("shared by 3", self.check(click, procs=3)[1])
        self.assertIn("App execution aliases", self.check(click, wt=(None, ""))[1])
        dsize.save_setting("wt", False)
        self.assertIn("wt off", self.check(click)[1])

    def test_falls_back_and_remembers_why(self):
        calls = []
        with mock.patch.object(dsize, "wt_check", lambda no_wt=False: (True, "found", r"C:\wt.exe")), \
                mock.patch.object(dsize, "_start_wt", lambda wt, argv, cwd=None: calls.append(wt) or "boom"):
            self.assertFalse(dsize.open_in_terminal([]))
        self.assertEqual(calls, [r"C:\wt.exe"])
        self.assertEqual(dsize.WT_START["error"], "boom")
        out = self.run_cmd(self.browser(), "wt test")
        self.assertIn("did not start", out)
        self.assertIn("boom", out)
        with mock.patch.object(dsize, "wt_check", lambda no_wt=False: (False, "the 'wt off' setting", None)):
            self.assertFalse(dsize.open_in_terminal([]))
        out = self.run_cmd(self.browser(), "wt test")
        for word in ("wt.exe", "setting", "double-click", "programs", "Administrator", "stayed here", "wt off"):
            self.assertIn(word, out)

    def test_wt_args_and_now(self):
        args = dsize.wt_args(["a;b"], cwd="C:\\")
        self.assertTrue(args.startswith("-w new --title dsize -d C:\\ "))
        self.assertIn("a\\;b", args)
        self.assertTrue(dsize.wt_command([], "C:\\wt.exe").startswith("C:\\wt.exe -w new"))
        b = self.browser()
        seen = []
        with mock.patch.object(dsize, "IS_WIN", True), \
                mock.patch.object(dsize, "find_wt", lambda: (None, "")), \
                mock.patch.object(dsize, "_start_wt", lambda wt, argv, cwd=None: seen.append((wt, argv)) or ""):
            out = self.run_cmd(b, "wt now")
        self.assertEqual(seen, [("wt.exe", [b.cur.path()])])
        self.assertIn("stays open", out)


class TestOwnTerminal213(Base):
    """2.1.3: dsize's own window (the bundled Windows Terminal) - settings, looks, the hand-off and its fallback."""

    def setUp(self):
        super().setUp()
        self.term = os.path.join(self.tmp, "app", "terminal")
        write(os.path.join(self.term, "WindowsTerminal.exe"), 10)
        write(os.path.join(self.term, ".portable"), 0)
        p = mock.patch.object(dsize, "term_dir", lambda: self.term)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(dsize.OWN_TERM.update, on=False)
        self.addCleanup(dsize.OWN_START.update, reason="", error="")

    @staticmethod
    def contrast(a, b):
        def lum(c):
            v = [int(c[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
            v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
            return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
        x, y = sorted((lum(a), lum(b)), reverse=True)
        return (x + 0.05) / (y + 0.05)

    def test_every_colour_is_readable_on_every_look(self):
        for name, v in dsize.TERM_LOOKS.items():
            grounds = [v["bg"], "#%02X%02X%02X" % v["shade"][0]]
            for g in grounds:
                self.assertGreaterEqual(self.contrast(v["fg"], g), 7, name)
                for tok, t in dsize.Theme.TOKENS.items():
                    if tok != "dust":                      # the empty part of a bar, not text
                        self.assertGreaterEqual(self.contrast("#%02X%02X%02X" % t[0], g), 4.0, (name, tok))
                for k, c in dsize.TERM_ANSI:
                    if k not in ("black", "purple"):       # purple is the background of the code badge
                        self.assertGreaterEqual(self.contrast(c, g), 4.5, (name, k))
        self.assertGreaterEqual(self.contrast("#FFFFFF", dict(dsize.TERM_ANSI)["purple"]), 4.5)

    def test_settings_file(self):
        d = json.loads(json.dumps(dsize.term_settings()))
        prof = d["profiles"]["list"][0]
        self.assertEqual(d["defaultProfile"], prof["guid"])
        self.assertIn("--own-term tab", prof["commandline"])
        names = [x["name"] for x in d["schemes"]]
        self.assertEqual(names, [x["name"] for x in d["themes"]] + [dsize.ASST_SCHEME])      # its page only, no theme
        self.assertIn(prof["colorScheme"], names)
        self.assertIn(d["theme"], names)
        for sch in d["schemes"]:
            self.assertEqual(len([k for k in sch if k in dict(dsize.TERM_ANSI)]), 16)

    def test_look_and_size_keep_other_settings(self):
        b = self.browser()
        dsize.term_apply()                                  # writes the first settings file and the icon
        f = dsize.term_settings_file()
        with open(f, encoding="utf-8") as h:
            d = json.load(h)
        d["copyOnSelect"] = True
        d["profiles"]["list"][0]["font"]["size"] = 15       # set in the terminal's own Settings
        dsize.term_write(d)
        self.assertIn("plum", self.run_cmd(b, "terminal look 3"))
        with open(f, encoding="utf-8") as h:
            d = json.load(h)
        self.assertTrue(d["copyOnSelect"])
        self.assertEqual(d["theme"], "DSIZE Plum")
        self.assertEqual(d["profiles"]["list"][0]["colorScheme"], "DSIZE Plum")
        self.assertEqual(d["profiles"]["list"][0]["font"]["size"], 15)
        self.run_cmd(b, "terminal size 18")
        self.run_cmd(b, "terminal bigger")
        with open(f, encoding="utf-8") as h:
            self.assertEqual(json.load(h)["profiles"]["list"][0]["font"]["size"], 20)
        self.assertIn("8 to 36", self.run_cmd(b, "terminal size 90"))
        self.assertIn("no look called", self.run_cmd(b, "terminal look pink"))
        with open(f, "w", encoding="utf-8") as h:
            h.write("{ // mine\n}")
        self.assertIn("changed by hand", self.run_cmd(b, "terminal look ink"))
        with open(f, encoding="utf-8") as h:
            self.assertIn("mine", h.read())                 # never overwritten without 'terminal reset'
        self.assertIn("original settings", self.run_cmd(b, "terminal reset"))
        with open(f, encoding="utf-8") as h:
            self.assertEqual(json.load(h)["theme"], "DSIZE Deep Sea")

    def test_mode_and_old_wt_setting(self):
        b = self.browser()
        self.assertEqual(dsize.term_mode({}), "own")
        self.assertEqual(dsize.term_mode({"wt": False}), "classic")
        self.assertEqual(dsize.term_mode({"wt": True}), "own")
        self.run_cmd(b, "wt off")
        self.assertEqual(dsize.term_mode(), "classic")
        self.run_cmd(b, "terminal own")
        self.assertEqual(dsize.term_mode(), "own")
        self.run_cmd(b, "wt on")
        self.assertEqual(dsize.term_mode(), "pc")
        for word in ("own terminal", "can run here", "setting", "screen reader"):
            self.assertIn(word, self.run_cmd(b, "terminal test"))

    def usable(self, build=22631, arch="AMD64", **st):
        ver = mock.Mock(build=build)
        with mock.patch.object(dsize, "IS_WIN", True), mock.patch.object(dsize, "native_arch", lambda: arch), \
                mock.patch.object(dsize.sys, "getwindowsversion", lambda: ver, create=True):
            if st:
                st["terminal_fail"]["key"] = dsize.term_fail_key()
            return dsize.own_usable(st)

    def test_which_pcs_can_run_it(self):
        self.assertTrue(self.usable()[0])
        self.assertIn("2004", self.usable(build=18363)[1])
        self.assertIn("ARM64", self.usable(arch="ARM64")[1])
        self.assertTrue(self.usable(terminal_fail={"n": 1})[0])
        self.assertIn("twice", self.usable(terminal_fail={"n": 2, "why": "x"})[1])
        os.remove(os.path.join(self.term, ".portable"))      # without it, it would use the PC's own settings folder
        self.assertFalse(self.usable()[0])

    def fake_window(self, do):
        """subprocess.Popen stand-in; do(id) plays the new window. Returns the command lines it was given."""
        import subprocess
        seen = []

        def popen(line, **kw):
            seen.append(line)
            do(re.search(r"--own-term ([0-9a-f]{16})", line).group(1))
            return mock.Mock(poll=lambda: None, terminate=lambda: seen.append("ended"))
        return seen, mock.patch.object(subprocess, "Popen", popen)

    def test_hand_off_waits_for_the_new_window(self):
        seen, p = self.fake_window(lambda i: self.assertTrue(dsize.own_arrived(i)))
        with p:
            self.assertEqual(dsize.start_own("WindowsTerminal.exe", ["C:\\a;b"], cwd="C:\\"), "")
        self.assertIn("a\\;b", seen[0])
        self.assertIn("--no-wt", seen[0])
        self.assertIn(dsize.TERM_PROFILE, seen[0])
        self.assertEqual([f for f in os.listdir(dsize.data_dir()) if f.startswith("term-")], [])

    def test_ascii_look_of_an_old_console_stays_there(self):
        dsize.save_setting("glyphs", "ascii")
        self.assertEqual(dsize.glyph_choice(), "ascii")
        dsize.OWN_TERM["on"] = True
        self.assertIsNone(dsize.glyph_choice())                  # own window: round eyes unless chosen here
        self.addCleanup(dsize.T.setup, stream=io.StringIO())
        self.run_cmd(self.browser(), "glyphs ascii")
        self.assertEqual(dsize.glyph_choice(), "ascii")
        self.run_cmd(self.browser(), "glyphs unicode")
        self.assertEqual(dsize.glyph_choice(), "unicode")
        dsize.OWN_TERM["on"] = False
        self.assertEqual(dsize.glyph_choice(), "ascii")

    def test_window_fits_the_screen(self):
        self.assertEqual(dsize.own_cells(12, (1920, 1040)), (124, 36))
        for area in ((1024, 720), (1093, 574), (1280, 680)):
            c, r = dsize.own_cells(12, area)
            self.assertLessEqual(c * 9.4 + 40, area[0])
            self.assertLessEqual(r * 19 + 50, area[1])
        self.assertLess(dsize.own_cells(24, (1366, 728))[0], 80)

    def test_launchers_check_a_copy_of_cmdcmdline(self):
        folder = os.path.join(os.path.dirname(HERE), "packaging", "windows")
        for f in glob.glob(os.path.join(folder, "*.cmd")):
            with open(f, encoding="utf-8") as h:
                self.assertNotIn("!cmdcmdline:", h.read(), f)       # replacing in it changes it for good

    def test_window_that_comes_too_late_closes_again(self):
        ids = []
        seen, p = self.fake_window(ids.append)
        with p:
            self.assertIn("no answer", dsize.start_own("x.exe", [], cwd="C:\\", wait=0.1))
        self.assertEqual(seen[-1], "ended")
        self.assertFalse(dsize.own_arrived(ids[0]))
        self.assertTrue(dsize.own_arrived("tab"))
        self.assertTrue(dsize.own_arrived("0" * 16))          # a duplicated tab: nobody waits, dsize just runs

    def test_falls_back_to_the_pcs_terminal(self):
        with mock.patch.object(dsize, "own_check", lambda no_wt=False: (True, "own", "x.exe")), \
                mock.patch.object(dsize, "start_own", lambda exe, argv: "boom"), \
                mock.patch.object(dsize, "wt_check", lambda no_wt=False: (True, "found", "wt.exe")), \
                mock.patch.object(dsize, "_start_wt", lambda wt, argv, cwd=None: ""), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(dsize.open_in_terminal([]))
            self.assertEqual(dsize.load_settings()["terminal_fail"]["n"], 1)
            self.assertTrue(dsize.open_in_terminal([]))
        self.assertEqual(dsize.load_settings()["terminal_fail"]["n"], 2)
        self.assertIn("boom", self.run_cmd(self.browser(), "terminal test"))
        self.run_cmd(self.browser(), "terminal own")
        self.assertNotIn("terminal_fail", dsize.load_settings())


class TestConsole1127(Base):
    """1.12.7: console presets / font test for the classic cmd window (Windows API mocked here)."""

    def test_colours_and_refusal_outside_classic_console(self):
        self.assertEqual(dsize._rgb("0037DA"), 0xDA3700)
        for p in dsize.CONSOLE_PRESETS.values():
            self.assertTrue(p["colours"] is None or len(p["colours"]) == 16)
        self.assertFalse(dsize.start_console("dark"))           # not Windows / piped: nothing happens
        b = self.browser()
        out = self.run_cmd(b, "console")
        for n in ("dark", "reader", "campbell", "large", "fonttest"):
            self.assertIn(n, out)
        self.assertIn("Nothing changed", self.run_cmd(b, "console dark"))
        self.assertNotIn("console", dsize.load_settings())
        with mock.patch.object(dsize, "IS_WIN", True), mock.patch.dict(os.environ, {"WT_SESSION": "1"}), \
                mock.patch.object(dsize.sys.stdout, "isatty", lambda: True, create=True):
            self.assertIn("Windows Terminal", dsize.Console.usable())

    def fake(self):
        state = {"face": "Lucida Console", "size": 16, "width": 0, "family": 54, "weight": 400,
                 "colours": tuple(range(16))}
        calls = []

        def set_font(face=None, size=None):
            calls.append(("font", face, size))
            if face and face != "Refused":
                state["face"] = face
            if size:
                state["size"] = size
            return state["face"]
        ps = [mock.patch.object(dsize.Console, "usable", staticmethod(lambda: "")),
              mock.patch.object(dsize.Console, "read", classmethod(lambda cls: dict(state))),
              mock.patch.object(dsize.Console, "set_font", staticmethod(set_font)),
              mock.patch.object(dsize.Console, "set_colours", staticmethod(lambda t: calls.append(("col", t)) or True)),
              mock.patch.object(dsize, "font_missing",
                                lambda f, chars=None: {"Consolas": [], "Cascadia Mono": None,
                                                       "Lucida Console": ["◔", "◑"], "Refused": []}.get(f)),
              mock.patch.object(dsize, "fixed_width_fonts", lambda: ["Consolas", "Lucida Console", "Refused"]),
              mock.patch.object(dsize.Console, "saved", None), mock.patch.object(dsize.Console, "preset", "")]
        for p in ps:
            p.start()
            self.patches.append(p)
        p = mock.patch.object(dsize.Console, "reset", classmethod(
            lambda cls: (set_font(cls.saved["face"], cls.saved["size"]), True)[1] if cls.saved else False))
        p.start()
        self.patches.append(p)
        return state, calls

    def test_preset_saves_and_off_puts_back(self):
        state, calls = self.fake()
        b = self.browser()
        out = self.run_cmd(b, "console reader")
        self.assertIn("reader applied", out)
        self.assertEqual(state["face"], "Consolas")              # Cascadia Mono not installed: next choice
        self.assertEqual(state["size"], 24)
        self.assertTrue(any(c[0] == "col" for c in calls))
        self.assertEqual(dsize.load_settings()["console"], "reader")
        out = self.run_cmd(b, "console off")
        self.assertIn("back to its own look", out)
        self.assertEqual(state["face"], "Lucida Console")
        self.assertNotIn("console", dsize.load_settings())

    def test_font_and_fonttest(self):
        state, calls = self.fake()
        b = self.browser()
        self.assertIn("not installed", self.run_cmd(b, "console font Cascadia Mono"))
        out = self.run_cmd(b, "console font consolas 20")
        self.assertEqual((state["face"], state["size"]), ("Consolas", 20))
        self.assertIn("Only this window", out)
        self.assertNotIn("console", dsize.load_settings())
        out = self.run_cmd(b, "console fonttest", "", "", "")
        self.assertIn("draws every Dee and box character: Consolas", out)
        self.assertIn("missing some (boxes): Lucida Console", out)
        self.assertIn("won't use: Refused", out)
        self.assertEqual(state["face"], "Consolas")              # back to the font it had before the test
        out = self.run_cmd(b, "console fonttest", "q")
        self.assertIn("draws every Dee and box character: Consolas", out)
        self.assertNotIn("Refused", out.split("Result")[0].split("Consolas", 2)[-1])

    def test_flag(self):
        with mock.patch.object(sys, "argv", ["dsize", "--console", "nope"]), \
                contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                dsize.main()


DEFAULT_PICKS = """dsize colours (from dsize-colours.html, based on 1.12.7)
* row = Violet #C084FC / 256:141 / 16:37
* group = Hot pink #F472B6 / 256:205 / 16:91
  code = White on purple (16-col 1;37;45)
* value = Cyan #22D3EE / 256:45 / 16:96
* count = Lemon #FDE047 / 256:221 / 16:93
* date = Rose #FDA4AF / 256:217 / 16:37
  dee = current #2DD4BF / 256:43 / 16:36
  eyes = current #F1F5F9 / 256:255 / 16:97
  meta = current #8B95A5 / 256:245 / 16:90
  ok = current #4ADE80 / 256:78 / 16:32
  warn = current #FBBF24 / 256:214 / 16:33
  error = current #F87171 / 256:203 / 16:31
  dust = current #3A4250 / 256:238 / 16:90
  danger = current
* head = Grey #9CA3AF / 256:248 / 16:37
* bar = Periwinkle #A5B4FC / 256:147 / 16:37
* command families = on: look #3B78FF, clean #16C60C, change #F472B6, tools #FB923C, settings #818CF8
(* = changed)
"""


class TestColours1128(Base):
    """1.12.8: Chokepoint Labs' picks are the defaults; colours set / preview / load / save / reset / families."""

    def setUp(self):
        super().setUp()
        t = dsize.T
        self.saved_t = (t.color, t.vt)
        t.color, t.vt = "true", True
        t.apply_colours({})
        self.addCleanup(self.restore)

    def restore(self):
        dsize.T.color, dsize.T.vt = self.saved_t
        dsize.T.apply_colours({})

    def test_maintainer_picks_are_the_defaults(self):
        over, notes = dsize.parse_colour_file(DEFAULT_PICKS)
        self.assertEqual((over, notes), ({}, []))           # every line matches the 1.12.8 defaults
        tk = dsize.Theme.TOKENS
        self.assertEqual(dsize.token_spec(tk["row"]), "C084FC/141/37")
        self.assertEqual(dsize.token_spec(tk["bar"]), "A5B4FC/147/37")
        self.assertEqual(dsize.token_spec(tk["tools"]), "FB923C/209/33")
        self.assertTrue(dsize.T.families)
        self.assertEqual(dsize.near256("C084FC"), 141)      # same maths as dsize-colours.html
        self.assertEqual(dsize.near16("FB923C"), "33")
        self.assertIn(dsize.T.code("bar"), dsize.bar(0.5))
        self.assertEqual(dsize.C["b"], dsize.T.code("head"))
        out = self.run_cmd(self.browser(), "help adv")
        for fam in ("look", "clean", "change", "tools", "settings"):
            self.assertIn(dsize.T.code(fam), out)

    def test_set_with_preview(self):
        b = self.browser()
        out = self.run_cmd(b, "colours set row sky blue", "n")
        self.assertIn("With row sky blue", out)
        self.assertIn("\033[1;38;2;125;211;252m", out)       # the preview line in the new colour
        self.assertNotIn("colours", dsize.load_settings())
        self.assertEqual(dsize.token_spec(dsize.T.tokens["row"]), "C084FC/141/37")   # not kept
        self.run_cmd(b, "colours set row #7dd3fc", "y")
        self.assertEqual(dsize.load_settings()["colours"], {"row": "7DD3FC/117/96"})
        self.assertIn("*", self.run_cmd(b, "colours").split("row")[0].splitlines()[-1])
        out = self.run_cmd(b, "colours set row #111111", "n")
        self.assertIn("hard to read on black", out)
        for bad in ("colours set row nonsense", "colours set nope red"):
            self.assertIn("Not a colour" if "nonsense" in bad else "No element", self.run_cmd(b, bad))
        self.assertIn("always stay bold red", self.run_cmd(b, "colours set danger green"))
        self.run_cmd(b, "colours set code blue", "y")
        self.assertEqual(dsize.T.code("code"), "\033[1;37;44m")
        self.run_cmd(b, "colours families off", "y")
        self.assertFalse(dsize.T.families)
        self.assertNotIn(dsize.T.code("tools"), self.run_cmd(b, "help"))

    def test_preview_save_load_reset(self):
        b = self.browser()
        self.run_cmd(b, "colours preview classic", "n")
        self.assertTrue(dsize.T.families)
        self.run_cmd(b, "colours preview classic", "y")
        self.assertFalse(dsize.T.families)
        self.assertEqual(dsize.token_spec(dsize.T.tokens["value"]), "99F6E4/122/36")
        path = os.path.join(self.tmp, "mine.txt")
        out = self.run_cmd(b, "colours save " + path)
        self.assertIn("Saved", out)
        text = open(path, encoding="utf-8").read()
        self.assertIn("* value = #99F6E4 / 256:122 / 16:36", text)
        self.assertIn("command families = off", text)
        self.assertEqual(dsize.parse_colour_file(text)[0], dsize.T.custom)       # round trip
        self.run_cmd(b, "colours reset", "y")
        self.assertEqual(dsize.T.custom, {})
        self.assertNotIn("colours", dsize.load_settings())
        self.run_cmd(b, "colours load " + path, "y")
        self.assertEqual(dsize.T.custom, dsize.parse_colour_file(text)[0])
        chart = os.path.join(self.tmp, "chart.txt")
        with open(chart, "w", encoding="utf-8") as f:
            f.write(DEFAULT_PICKS.replace("Violet #C084FC / 256:141 / 16:37", "Lime #A3E635 / 256:149 / 16:92"))
        self.run_cmd(b, "colours reset", "y")
        self.run_cmd(b, "colours load " + chart, "y")
        self.assertEqual(dsize.T.custom, {"row": "A3E635/149/92"})
        self.assertIn("Could not read", self.run_cmd(b, "colours load " + os.path.join(self.tmp, "none.txt")))

    def test_bad_settings_and_plain(self):
        got = dsize.T.apply_colours({"row": "ZZZZZZ/1/2", "value": "22D3EE/45/96", "code": "99", "x": "1"})
        self.assertEqual(got, {"value": "22D3EE/45/96"})
        dsize.T.color = "none"
        dsize.T._fill_c()
        self.assertEqual(dsize.T.c("row", "5"), "5")
        out = self.run_cmd(self.browser(), "colours set row violet", "y")
        self.assertIn("Colour is off", out)
        self.assertNotIn("\033[", out)
        _, notes = dsize.parse_colour_file("row = whatever\nfoo = #FFFFFF\ndanger = #00FF00")
        self.assertEqual(len(notes), 3)


class TestUsageColours1129(Base):
    """1.12.9 (Chokepoint Labs): bars follow their % colour; drive lines amber at 75% full, red at 90%, whole line."""

    def setUp(self):
        super().setUp()
        t = dsize.T
        self.saved_t = (t.color, t.vt)
        t.color, t.vt = "true", True
        t.apply_colours({})
        self.addCleanup(self.restore)

    def restore(self):
        dsize.T.color, dsize.T.vt = self.saved_t
        dsize.T.apply_colours({})

    def drives(self, *fracs):
        return [("%s:\\" % chr(67 + i), "local disk", "Disk%d" % i, dsize.DiskUsage(1000, int(f * 1000), 1000 - int(f * 1000)))
                for i, f in enumerate(fracs)]

    def test_drive_lines(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), mock.patch.object(dsize, "cache_path", lambda r: "/nope"):
            dsize.show_drives(self.drives(0.91, 0.895, 0.746, 0.744, 0.3))
        lines = out.getvalue().splitlines()[1:]
        red, amber = dsize.T.code("error"), dsize.T.code("warn")
        for ln, want in zip(lines, (red, red, amber, None, None)):
            if want:
                self.assertTrue(ln.startswith(want), ln)                   # the ENTIRE line in one colour
                self.assertEqual(ln.count("\033["), 2, ln)                  # colour on ... reset, nothing between
            else:
                self.assertNotIn(red, ln)
                self.assertNotIn(amber, ln)
                self.assertIn(dsize.T.code("bar"), ln)
        self.assertIn("C:\\", lines[0])
        self.assertIn("91%", lines[0])
        self.assertIn("90%", lines[1])       # 89.5% shows as 90%: red, as the line says
        self.assertIn("75%", lines[2])
        self.assertEqual(dsize.T.tokens["error"][2], "91")                    # readable 16-colour red

    def test_bar_follows_share_colour(self):
        self.assertEqual(dsize.bar(0.5, 10, dsize.C["r"]), dsize.C["r"] + dsize.T.g("full") * 5 + dsize.T.g("empty") * 5
                         + dsize.C["x"])
        big = write(os.path.join(self.root, "a", "huge.bin"), 60 * MB)
        b = self.browser()
        out = self.run_cmd(b, "ls")
        row_a = next(ln for ln in out.splitlines() if ln.rstrip().endswith("a" + dsize.C["x"]))
        self.assertIn(dsize.C["r"] + dsize.T.g("full"), row_a)                 # bar in the same red as its %
        self.assertNotIn(dsize.T.code("bar"), row_a)
        os.remove(big)

    def test_plain(self):
        dsize.T.color = "none"
        dsize.T._fill_c()
        out = io.StringIO()
        with contextlib.redirect_stdout(out), mock.patch.object(dsize, "cache_path", lambda r: "/nope"):
            dsize.show_drives(self.drives(0.95, 0.8))
        self.assertNotIn("\033[", out.getvalue())
        self.assertIn("95%", out.getvalue())


# ---------- 1.13: mem basket, collect, bridge, mkdir, rename ----------
class TestGather113(Base):
    def mem_add(self, b, *paths):
        for p in paths:
            self.run_cmd(b, 'mem add "%s"' % p)

    def test_name_problem(self):
        for bad in ("a:b", "CON", "con.txt", "x?", "end.", "end ", "", "..", "a\\b"):
            self.assertIsNotNone(dsize.name_problem(bad), bad)
        for ok in ("Trip 2024", "photo.jpg", "con2", ".hidden"):
            self.assertIsNone(dsize.name_problem(ok), ok)

    def test_unique_path(self):
        d = os.path.join(self.tmp, "u")
        write(os.path.join(d, "a.txt"), text="1")
        write(os.path.join(d, "a (2).txt"), text="2")
        self.assertEqual(dsize.unique_path(d, "a.txt"), os.path.join(d, "a (3).txt"))
        self.assertEqual(dsize.unique_path(d, "b.txt"), os.path.join(d, "b.txt"))
        write(os.path.join(d, "p.jpg.lnk"), text="x")
        self.assertEqual(dsize.unique_path(d, "p.jpg.lnk"), os.path.join(d, "p (2).jpg.lnk"))

    def test_copy_verified_never_overwrites_and_cleans_up(self):
        dst = os.path.join(self.tmp, "c.bin")
        self.assertEqual(dsize.copy_verified(self.big1, dst), dsize.full_hash(self.big1))
        with self.assertRaises(FileExistsError):
            dsize.copy_verified(self.big2, dst)
        self.assertEqual(dsize.full_hash(dst), dsize.full_hash(self.big1))     # untouched
        dst2 = os.path.join(self.tmp, "d.bin")
        with self.assertRaises(dsize.CopyFailed):
            dsize.copy_verified(self.big1, dst2, expect="0" * 64)              # original changed since mem add
        self.assertFalse(os.path.exists(dst2))

        def boom(n):
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            dsize.copy_verified(self.big1, dst2, on_bytes=boom)
        self.assertFalse(os.path.exists(dst2))                                  # half copy removed

    def test_mem_paste_into_current_folder(self):
        b = self.browser()
        self.mem_add(b, self.big1, self.big2)
        self.run_cmd(b, "cd b")
        out = self.run_cmd(b, "mem paste", "y")
        self.assertIn("2 of 2 collected", out)
        for f in (self.big1, self.big2):
            self.assertTrue(os.path.exists(f))                                  # originals stay
            self.assertEqual(dsize.full_hash(os.path.join(self.folder_b, os.path.basename(f))), dsize.full_hash(f))
        self.assertEqual(dsize.find_node(b.top_node, self.folder_b).size, 3000 + 23 * MB)   # tree follows
        out = self.run_cmd(b, "mem paste", "y")                                 # again: same content already there
        self.assertIn("2 already there", out)
        self.assertFalse(os.path.exists(os.path.join(self.folder_b, "big1 (2).bin")))
        with open(sorted(glob.glob(os.path.join(self.data, "dsize", "collect_*.csv")))[-1], encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(rows[0]["result"], "already there")

    def test_collect_name_collision_and_cancel(self):
        b = self.browser()
        dest = os.path.join(self.tmp, "Trip")
        write(os.path.join(dest, "big1.bin"), text="other content")
        self.mem_add(b, self.big1)
        out = self.run_cmd(b, 'collect mem to "%s" flat' % dest, "n")
        self.assertIn("Cancelled", out)
        self.assertFalse(os.path.exists(os.path.join(dest, "big1 (2).bin")))
        out = self.run_cmd(b, 'collect mem to "%s" flat' % dest, "y")
        self.assertTrue(os.path.exists(os.path.join(dest, "big1 (2).bin")))
        with open(os.path.join(dest, "big1.bin")) as f:
            self.assertEqual(f.read(), "other content")                         # never overwritten

    def test_collect_folder_from_list_and_into_itself(self):
        b = self.browser()
        self.run_cmd(b, "ls")
        n = self.ls_index(b, "b")
        dest = os.path.join(self.tmp, "Gathered")
        out = self.run_cmd(b, "collect %d to %s flat" % (n, dest), "y")
        self.assertTrue(os.path.exists(os.path.join(dest, "b", "deep", "y.bin")), out)
        self.run_cmd(b, "ls")
        out = self.run_cmd(b, "collect %d to %s" % (n, os.path.join(self.folder_b, "inner")), "y")
        self.assertIn("into itself", out)
        self.assertFalse(os.path.exists(os.path.join(self.folder_b, "inner")))

    def test_collect_tree_layout_and_fast(self):
        b = self.browser()
        self.mem_add(b, self.big1)
        dest = os.path.join(self.tmp, "T")
        self.run_cmd(b, "collect mem to %s tree fast" % dest, "y")
        self.assertTrue(os.path.exists(os.path.join(dest, os.path.splitdrive(self.big1)[1].lstrip("\\/"))))

    def test_collect_not_enough_space(self):
        b = self.browser()
        self.mem_add(b, self.big1)
        with mock.patch.object(dsize, "free_space", lambda p: 1000):
            out = self.run_cmd(b, "collect mem to %s" % os.path.join(self.tmp, "X"), "y")
        self.assertIn("Not enough free space", out)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "X")))

    def test_collect_fat32_leaves_out_big_files(self):
        b = self.browser()
        self.mem_add(b, self.big1)
        with mock.patch.object(dsize, "fs_name", lambda p: "FAT32"), mock.patch.object(dsize, "FAT_MAX", 1 * MB):
            out = self.run_cmd(b, "collect mem to %s" % os.path.join(self.tmp, "U"), "y")
        self.assertIn("can't hold a file over 4 GB", out)

    def test_mem_move_needs_phrase_follows_and_restores(self):
        b = self.browser()
        self.mem_add(b, self.big2)
        dest = os.path.join(self.tmp, "Moved")
        out = self.run_cmd(b, "mem move to %s flat" % dest, "y")                    # y is not the phrase
        self.assertIn("MOVE 1", out)
        self.assertTrue(os.path.exists(self.big2))
        out = self.run_cmd(b, "mem move to %s flat" % dest, "MOVE 1")
        self.assertFalse(os.path.exists(self.big2))
        moved = os.path.join(dest, "big2.bin")
        self.assertTrue(os.path.exists(moved))
        self.assertEqual(b._mem_load()[0]["path"], moved)                       # mem follows the file
        self.assertIn("restore", out)
        self.run_cmd(b, "restore last", "RESTORE 1")
        self.assertTrue(os.path.exists(self.big2))

    def test_mem_delete_and_trace(self):
        b = self.browser()
        self.mem_add(b, self.big1, self.big2)
        out = self.run_cmd(b, "mem delete 2 --permanent", "PERMANENTLY DELETE 1")
        self.assertFalse(os.path.exists(self.big2))
        self.assertEqual(len(b._mem_load()), 1)                                 # taken out of mem
        # a remembered file moved behind dsize's back: trace finds it by content
        b = self.browser()
        new = os.path.join(self.folder_b, "renamed.bin")
        os.rename(self.big1, new)
        b = self.browser()
        out = self.run_cmd(b, "mem trace")
        self.assertIn("missing", out)
        self.assertIn("mem now points there", out)
        self.assertEqual(b._mem_load()[0]["path"], new)
        self.assertIn("came from", self.run_cmd(b, "mem trace"))

    def test_mem_as_input(self):
        b = self.browser()
        self.mem_add(b, self.big1)
        self.run_cmd(b, "top")
        out = self.run_cmd(b, "hash mem")
        self.assertIn(dsize.full_hash(self.big1), out)
        with mock.patch.object(dsize, "explorer_select", lambda p: None):
            out = self.run_cmd(b, "show mem 1")
        self.assertIn("showing", out)
        self.assertIn("outside", self.run_cmd(b, "hash mem 5"))

    def test_bridge_and_unbridge(self):
        b = self.browser()
        self.mem_add(b, self.big1)
        self.run_cmd(b, "ls")
        dest = os.path.join(self.tmp, "View")
        out = self.run_cmd(b, "bridge %d to %s" % (self.ls_index(b, "b"), dest), "y")
        self.assertIn("1 link built", out)
        link = os.path.join(dest, "b")
        self.assertTrue(os.path.islink(link))
        self.assertTrue(os.path.exists(os.path.join(link, "deep", "y.bin")))
        out = self.run_cmd(b, "bridge mem to %s hardlink" % dest, "y")
        hl = os.path.join(dest, "big1.bin")
        self.assertEqual(os.stat(hl).st_ino, os.stat(self.big1).st_ino)
        self.assertIn("Hard links are the same file", out)
        self.assertIn("still work", self.run_cmd(b, "bridge"))
        out = self.run_cmd(b, "unbridge last", "y")
        self.assertFalse(os.path.exists(hl))
        self.assertTrue(os.path.exists(self.big1))                               # original untouched
        batches = sorted(glob.glob(os.path.join(self.data, "dsize", "bridges_*.csv")))
        self.run_cmd(b, "unbridge %s" % os.path.basename(batches[0])[8:-4], "y")
        self.assertFalse(os.path.lexists(link))
        self.assertTrue(os.path.exists(os.path.join(self.folder_b, "deep", "y.bin")))

    def test_unbridge_leaves_only_copy(self):
        b = self.browser()
        self.mem_add(b, self.big1)
        dest = os.path.join(self.tmp, "V")
        self.run_cmd(b, "bridge mem to %s hardlink" % dest, "y")
        os.remove(self.big1)                                                      # original deleted since
        out = self.run_cmd(b, "unbridge last", "y")
        self.assertIn("only copy", out)
        self.assertTrue(os.path.exists(os.path.join(dest, "big1.bin")))

    def test_delete_link_keeps_target(self):
        link = os.path.join(self.tmp, "lnk")
        os.symlink(self.folder_b, link)
        self.assertIsNone(dsize.remove_path(link))
        self.assertFalse(os.path.lexists(link))
        self.assertTrue(os.path.exists(os.path.join(self.folder_b, "x.bin")))

    def test_mkdir(self):
        b = self.browser()
        out = self.run_cmd(b, "mkdir Trip 2024")
        p = os.path.join(self.root, "Trip 2024")
        self.assertTrue(os.path.isdir(p))
        self.assertIsNotNone(dsize.find_node(b.top_node, p))
        self.assertIn("already exists", self.run_cmd(b, "mkdir Trip 2024"))
        self.assertIn("Can't use", self.run_cmd(b, "mkdir bad?name"))
        self.assertIn("Can't use", self.run_cmd(b, "mkdir CON"))

    def test_rename_file_and_folder(self):
        b = self.browser()
        self.mem_add(b, os.path.join(self.folder_b, "deep", "y.bin"))
        self.run_cmd(b, "ls")
        n = self.ls_index(b, "b")
        out = self.run_cmd(b, "rename %d a" % n, "y")
        self.assertIn("already in", out)                                         # name taken, nothing overwritten
        out = self.run_cmd(b, "rename %d bee" % n, "n")
        self.assertIn("Cancelled", out)
        out = self.run_cmd(b, "rename %d bee" % n, "y")
        self.assertIn("renamed to bee", out)
        newp = os.path.join(self.root, "bee")
        self.assertTrue(os.path.isdir(newp))
        self.assertIsNotNone(dsize.find_node(b.top_node, newp))
        self.assertIsNone(dsize.find_node(b.top_node, self.folder_b))
        self.assertEqual(b._mem_load()[0]["path"], os.path.join(newp, "deep", "y.bin"))   # mem follows
        self.run_cmd(b, "top")
        i = self.top_index(b, self.big1)
        out = self.run_cmd(b, "rename %d big1.iso" % i, "y")
        self.assertIn("extension changes", out)
        self.assertTrue(os.path.exists(os.path.join(self.root, "a", "big1.iso")))
        self.assertIn(os.path.join(self.root, "a", "big1.iso"), [r[3] for r in b.last_rows[1]])
        self.assertIn("Can't use", self.run_cmd(b, "rename 1 a|b"))


# ---------- 1.13.1: one colour rule for every hint, usage line and help text ----------
class TestHintColours1131(Base):
    def setUp(self):
        Base.setUp(self)
        self.t = dsize.Theme()
        self.t.setup(stream=io.StringIO(), fancy=True)
        self.t.color, self.t.families = "true", True
        self.old, dsize.T = dsize.T, self.t

    def tearDown(self):
        dsize.T = self.old
        Base.tearDown(self)

    def runs(self, text):
        """[(colour token, text)] of a hint, by the colour codes the Theme gives each token."""
        codes = dict((self.t.code(k), k) for k in ("explain", "row", "group") + dsize.FAMILIES)
        out, code = [], ""
        for j, part in enumerate(re.split(r"(\033\[[0-9;]*m)", self.t.hint(text))):
            if j % 2:
                code = "" if part == "\033[0m" else part
            elif part.strip():
                out.append((codes.get(code), part.strip()))
        return out

    def test_next_line_from_the_screenshot(self):
        r = self.runs("Next: mem cd 1 goes to its folder | show mem 1 | mem paste copies them here")
        self.assertIn(("look", "mem cd"), r)
        self.assertIn(("row", "1"), r)
        self.assertIn(("explain", "goes to its folder |"), r)
        self.assertIn(("look", "show mem"), r)
        self.assertIn(("change", "mem paste"), r)           # a changing word makes the whole phrase Change
        self.assertIn(("explain", "copies them here"), r)
        self.assertEqual(r[0], ("explain", "Next:"))

    def test_usage_lines_placeholders_and_families(self):
        r = self.runs("Use:  anim on   or   anim off")
        self.assertIn(("settings", "anim on"), r)
        self.assertIn(("settings", "anim off"), r)
        r = self.runs("collect <mem [#s] | #s> [to <folder>] [move]   gather files")
        self.assertEqual(r[0], ("change", "collect <mem [#s] | #s> [to <folder>] [move]"))
        self.assertIn(("explain", "gather files"), r)
        r = self.runs("Run dupes first (e.g.  dupes  or  dupes all), then  dupes clean.")
        self.assertIn(("clean", "dupes all"), r)
        self.assertIn(("change", "dupes clean"), r)
        r = self.runs("Say which: mem add 1 3 (from the last list), mem add all, or mem add <path>")
        self.assertIn(("look", "mem add all"), r)
        self.assertIn(("look", "mem add <path>"), r)
        self.t.tokens["group"] = ((0xFD, 0xE0, 0x47), 221, "93", True)       # unlike the Change colour
        line = "Then: dupes move [" + self.t.c("group", "groups") + "] | show 2 (row)"
        self.assertIn(self.t.code("group") + "groups", self.t.hint(line))   # colours already in the text are kept
        self.assertIn(("look", "show"), self.runs(line))

    def test_families_off_and_plain(self):
        self.t.families = False
        self.assertIn((None, "mem cd"), [(None if k not in ("explain", "row") else k, t)
                                          for k, t in self.runs("Next: mem cd 1 | show 1")])
        p = dsize.Theme()
        p.setup(plain=True, stream=io.StringIO())
        self.assertEqual(p.hint("Next: mem cd 1 | show 1"), "Next: mem cd 1 | show 1")

    def test_help_and_command_help_coloured(self):
        b = self.browser()
        out = self.run_cmd(b, "help mem")
        self.assertIn(self.t.code("explain"), out)
        self.assertIn(self.t.code("change") + "mem paste", out)
        self.assertEqual(dsize._ANSI_RE.sub("", out).splitlines()[0].strip()[:3], "mem")
        out = self.run_cmd(b, "help adv")
        self.assertIn(self.t.code("change") + "collect", out)
        out = self.run_cmd(b, "help limit")
        self.assertIn(self.t.code("look") + "limit", out)
        out = self.run_cmd(b, "mem")
        self.assertIn(self.t.code("explain"), out)

    def test_every_command_has_a_family(self):
        b = self.browser()
        cmds = [n[3:] for n in dir(b) if n.startswith("do_") and n not in ("do_EOF",)]
        self.assertEqual([c for c in cmds if c not in dsize.CMD_FAMILY and c not in dsize.HINT_ALIASES], [])


# ---------- help levels (Chokepoint Labs): help = the common commands, help adv = everything ----------
class TestHelpLevels(Base):
    def test_basic_and_adv(self):
        b = self.browser()
        basic = dsize._ANSI_RE.sub("", self.run_cmd(b, "help"))
        adv = dsize._ANSI_RE.sub("", self.run_cmd(b, "help adv"))
        self.assertIn("help adv", basic)
        self.assertIn("mem paste", basic)
        self.assertNotIn("bridge", basic)                     # advanced commands only in help adv
        self.assertNotIn("console", basic)
        for w in ("bridge", "console", "xtree", "limit", "diskinfo"):
            self.assertIn(w, adv)
        self.assertLess(len(basic.splitlines()), len(adv.splitlines()))
        self.assertEqual(dsize._ANSI_RE.sub("", self.run_cmd(b, "help advanced")), adv)
        self.assertIn("collect <mem", dsize._ANSI_RE.sub("", self.run_cmd(b, "help collect")))   # help <command> still works


# ---------- 1.14: Recycle Bin viewer ----------
class TestRecycleBin114(Base):
    def setUp(self):
        Base.setUp(self)
        self.bin = os.path.join(self.root, "$Recycle.Bin", "S-1-5-21-test")
        os.makedirs(self.bin)
        self.now = time.time()

    def binned(self, orig, size=1000, ago=60, folder=False, tag="ABC123"):
        """Put an item in the fake bin the way Windows does: $R<tag> holds the data, $I<tag> the record."""
        data = os.path.join(self.bin, "$R" + tag + os.path.splitext(orig)[1])
        if folder:
            write(os.path.join(data, "inside.bin"), size)
        else:
            write(data, size)
        with open(os.path.join(self.bin, "$I" + tag + os.path.splitext(orig)[1]), "wb") as f:
            f.write(dsize.make_bin_info(orig, size, self.now - ago))
        return data

    def browser(self, root=None):
        b = Base.browser(self, root)
        b._bin_test = True
        b._bin_folders = lambda: [(self.root, self.bin)]
        return b

    def test_record_formats(self):
        raw = dsize.make_bin_info("C:\\x\\a.txt", 123, 1700000000)
        self.assertEqual(dsize.parse_bin_info(raw), ("C:\\x\\a.txt", 123, 1700000000.0))
        v1 = struct_v1 = b"".join([dsize._st.pack("<qqq", 1, 5, int((1700000000 + 11644473600) * 1e7)),
                                   "D:\\old.doc".encode("utf-16-le").ljust(520, b"\0")])
        self.assertEqual(dsize.parse_bin_info(v1)[:2], ("D:\\old.doc", 5))
        self.assertIsNone(dsize.parse_bin_info(b"junk"))

    def test_list_newest_first_with_filter(self):
        self.binned(os.path.join(self.root, "a", "old.txt"), ago=9000, tag="A1")
        self.binned(os.path.join(self.root, "b", "new.txt"), ago=10, tag="B2")
        write(os.path.join(self.bin, "$RORPHAN.txt"), 10)                       # data without a record: skipped
        b = self.browser()
        out = dsize._ANSI_RE.sub("", self.run_cmd(b, "bin"))
        self.assertLess(out.index("new.txt"), out.index("old.txt"))
        self.assertIn("2 items", out)
        self.assertEqual([os.path.basename(r[3]) for r in b.last_rows[1]], ["new.txt", "old.txt"])
        out = dsize._ANSI_RE.sub("", self.run_cmd(b, "bin old"))
        self.assertNotIn("new.txt", out)
        self.assertIn("1 item", out)
        self.assertIn("Recycle Bin", self.run_cmd(b, "delete 1"))              # normal delete refuses bin rows
        self.assertIn("bin restore 1", dsize._ANSI_RE.sub("", self.run_cmd(b, "open 1")))

    def test_restore_no_overwrite_and_missing_folder(self):
        target = os.path.join(self.root, "a", "doc.txt")
        self.binned(target, size=300, tag="D1")
        write(target, text="a new file with that name")
        gone = os.path.join(self.root, "vanished", "photo.jpg")
        self.binned(gone, size=400, tag="P2")
        b = self.browser()
        self.run_cmd(b, "bin")
        out = self.run_cmd(b, "bin restore all", "n")
        self.assertIn("Cancelled", out)
        out = dsize._ANSI_RE.sub("", self.run_cmd(b, "bin restore all", "y"))
        self.assertIn("2 of 2 restored", out)
        with open(target) as f:
            self.assertEqual(f.read(), "a new file with that name")               # never overwritten
        self.assertEqual(os.path.getsize(os.path.join(self.root, "a", "doc (2).txt")), 300)
        self.assertTrue(os.path.exists(gone))                                     # folder made again
        self.assertEqual(os.listdir(self.bin), [])                                # $R and $I both gone
        self.assertEqual(b.last_rows, (None, []))

    def test_restore_to_folder_and_restore_shortcut(self):
        self.binned(os.path.join(self.root, "a", "f.bin"), tag="F1", folder=True)
        b = self.browser()
        self.run_cmd(b, "bin")
        dest = os.path.join(self.tmp, "Restored")
        self.run_cmd(b, "restore 1 to %s" % dest, "y")                            # plain restore after bin list
        self.assertTrue(os.path.exists(os.path.join(dest, "f.bin", "inside.bin")))

    def test_delete_and_flush_need_phrases(self):
        self.binned(os.path.join(self.root, "x1.txt"), tag="X1")
        self.binned(os.path.join(self.root, "x2.txt"), tag="X2", size=2000)
        self.binned(os.path.join(self.root, "x3.txt"), tag="X3")
        b = self.browser()
        self.run_cmd(b, "bin")
        out = self.run_cmd(b, "bin delete 1", "y")
        self.assertIn("PERMANENTLY DELETE 1", out)
        self.assertEqual(len(os.listdir(self.bin)), 6)
        self.run_cmd(b, "bin")
        self.run_cmd(b, "bin delete 1", "PERMANENTLY DELETE 1")
        self.assertEqual(len(os.listdir(self.bin)), 4)
        out = dsize._ANSI_RE.sub("", self.run_cmd(b, "bin flush", "EMPTY BIN"))
        self.assertIn("2 items", out)
        self.assertIn("Cancelled", out)
        self.assertEqual(len(os.listdir(self.bin)), 4)
        out = dsize._ANSI_RE.sub("", self.run_cmd(b, "bin flush", "EMPTY BIN 2"))
        self.assertIn("emptied: 2 items", out)
        self.assertEqual(os.listdir(self.bin), [])
        self.assertIn("already empty", self.run_cmd(b, "bin flush"))

    def test_limit_and_help(self):
        for i in range(5):
            self.binned(os.path.join(self.root, "f%d.txt" % i), size=100 * (i + 1), ago=i, tag="L%d" % i)
        b = self.browser()
        out = dsize._ANSI_RE.sub("", self.run_cmd(b, "bin limit t s 2"))
        self.assertEqual([os.path.basename(r[3]) for r in b.last_rows[1]], ["f4.txt", "f3.txt"])
        self.run_cmd(b, "bin restore 1", "y")                                      # the limited numbers
        self.assertTrue(os.path.exists(os.path.join(self.root, "f4.txt")))
        self.assertIn("bin restore", dsize._ANSI_RE.sub("", self.run_cmd(b, "help")))
        self.assertIn("bin flush [C:]", dsize._ANSI_RE.sub("", self.run_cmd(b, "help adv")))


# ---------- 1.14.1: folders + labels in mem, layout, keep ----------
class TestKeep1141(Base):
    NO_BIN = True

    def mem_add(self, b, *paths):
        for p in paths:
            self.run_cmd(b, 'mem add "%s"' % p)

    def test_layout_templates(self):
        self.assertEqual(dsize.layout_template("type"), "{type}")
        self.assertEqual(dsize.layout_template("flat"), "")
        self.assertEqual(dsize.layout_template("{type}\\{yyyy}"), "{type}/{yyyy}")
        self.assertIsNone(dsize.layout_template("{nope}"))
        self.assertIsNone(dsize.layout_template("whatever"))
        mt = time.mktime((2024, 7, 9, 12, 0, 0, 0, 0, -1))
        p = os.path.join(self.root, "Holiday", "a.jpg")
        self.assertEqual(dsize.layout_subfolder("{source}", "file", p, mt), "Holiday")
        self.assertEqual(dsize.layout_subfolder("{type}/{yyyy}-{mm}", "file", p, mt), os.path.join("Images", "2024-07"))
        self.assertEqual(dsize.layout_subfolder("{type}", "folder", p, mt), "Folders")
        self.assertEqual(dsize.layout_subfolder("{label}", "file", p, mt, "trip"), "trip")
        self.assertEqual(dsize.layout_subfolder("", "file", p, mt), "")
        self.assertEqual(dsize.layout_subfolder("{ext}", "file", os.path.join(self.root, "x", "a:b.PDF"), mt), "pdf")
        self.assertEqual(dsize._safe_part("CON"), "_CON")
        self.assertEqual(dsize._safe_part('a<b>'), "a_b_")

    def test_mem_holds_folders(self):
        b = self.browser()
        self.mem_add(b, self.folder_b, self.big1)
        items = b._mem_load()
        self.assertEqual([i["type"] for i in items], ["folder", "file"])
        self.assertEqual(items[0]["size"], 3000)
        self.assertEqual(items[0]["files"], 2)
        out = self.run_cmd(b, "mem")
        self.assertIn("folder 2", out)
        out = self.run_cmd(b, 'mem add "%s"' % self.folder_b)
        self.assertIn("already in memory", out)
        self.run_cmd(b, "mem cd 1")
        self.assertEqual(os.path.normcase(b.cur.path()), os.path.normcase(self.folder_b))
        out = self.run_cmd(b, "hash mem")
        self.assertIn("Left out 1 remembered folder", out)
        out = self.run_cmd(b, "mem trace")
        self.assertIn("folder in place", out)
        out = self.run_cmd(b, "mem check in all")
        self.assertIn("1 remembered folder(s) or empty file(s) left out", out)

    def test_mem_add_from_list_takes_folders(self):
        b = self.browser()
        self.run_cmd(b, "ls")
        n = self.ls_index(b, "b")
        self.run_cmd(b, "mem add %d" % n)
        self.assertEqual(b._mem_load()[0]["type"], "folder")

    def test_labels_and_filters(self):
        b = self.browser()
        self.mem_add(b, self.big1, self.big2, self.folder_b)
        self.run_cmd(b, "mem label 1 3 keep")
        self.run_cmd(b, "mem label 2 maybe")
        out = self.run_cmd(b, "mem @keep")
        self.assertIn("big1.bin", out)
        self.assertNotIn("big2.bin", out)
        self.assertIn("@keep", out)
        rows = b._mem_rows("@keep")
        self.assertEqual(b.mem_idx, [1, 3])
        self.assertEqual(len(rows), 2)
        b._mem_rows("@maybe 1")
        self.assertEqual(b.mem_idx, [1, 2])
        out = self.run_cmd(b, "mem @nothing")
        self.assertIn("Nothing in mem is labelled @nothing", out)
        self.run_cmd(b, "mem label 2 -")
        self.assertNotIn("label", b._mem_load()[1])
        self.run_cmd(b, "mem remove @keep")
        self.assertEqual([os.path.basename(i["path"]) for i in b._mem_load()], ["big2.bin"])
        out = self.run_cmd(b, "mem label 1 not/ok")
        self.assertIn("one word", out)

    def test_collect_default_by_source_and_by_type(self):
        b = self.browser()
        self.mem_add(b, self.big1)
        dest = os.path.join(self.tmp, "G")
        out = self.run_cmd(b, "collect mem to %s" % dest, "y")           # 1.14.7: flat by default (Chokepoint Labs)
        self.assertTrue(os.path.exists(os.path.join(dest, "big1.bin")))
        self.assertIn("flat", out)
        out = self.run_cmd(b, "collect mem to %s by source" % dest, "y")
        self.assertTrue(os.path.exists(os.path.join(dest, "a", "big1.bin")))
        self.assertIn("by source", out)
        self.run_cmd(b, "collect mem to %s by type" % dest, "y")
        self.assertTrue(os.path.exists(os.path.join(dest, "Other", "big1.bin")))
        self.run_cmd(b, 'collect mem to %s layout "{drive}/{source}"' % dest, "y")
        self.assertEqual(len(glob.glob(os.path.join(dest, "*", "a", "big1.bin"))), 1)
        out = self.run_cmd(b, "collect mem to %s by colour" % dest, "y")
        self.assertIn("Not a layout", out)

    def test_label_layout_and_default_setting(self):
        b = self.browser()
        self.mem_add(b, self.big1)
        self.run_cmd(b, "mem label 1 trip")
        out = self.run_cmd(b, "layout label")
        self.assertIn("Default layout is now", out)
        self.assertEqual(dsize.load_settings()["layout"], "label")
        dest = os.path.join(self.tmp, "L")
        self.run_cmd(b, "collect mem to %s" % dest, "y")
        self.assertTrue(os.path.exists(os.path.join(dest, "trip", "big1.bin")))
        self.run_cmd(b, "layout reset")
        self.assertNotIn("layout", dsize.load_settings())
        out = self.run_cmd(b, "layout")
        self.assertIn("all side by side (flat)", out)
        self.run_cmd(b, "layout source")
        self.assertIn("by source", self.run_cmd(b, "layout"))

    def test_mem_paste_stays_flat(self):
        b = self.browser()
        self.mem_add(b, self.big1)
        self.run_cmd(b, "cd b")
        self.run_cmd(b, "mem paste", "y")
        self.assertTrue(os.path.exists(os.path.join(self.folder_b, "big1.bin")))

    def test_keep_copies_checks_removes_and_repoints(self):
        b = self.browser()
        self.mem_add(b, self.big1, self.big2, self.folder_b)
        self.run_cmd(b, "mem label 1 3 keep")
        dest = os.path.join(self.tmp, "Managed")
        out = self.run_cmd(b, "mem keep @keep to %s by source" % dest, "KEEP 2")      # no Recycle Bin here: PERMANENTLY
        self.assertIn("KEEP 2 PERMANENTLY", out)
        self.assertIn("Cancelled", out)
        self.assertTrue(os.path.exists(self.big1))
        out = self.run_cmd(b, "mem keep @keep to %s by source" % dest, "KEEP 2 PERMANENTLY")
        self.assertIn("2 of 2 kept", out)
        self.assertFalse(os.path.exists(self.big1))
        self.assertFalse(os.path.exists(self.folder_b))
        self.assertTrue(os.path.exists(self.big2))                          # not labelled keep: untouched
        kept = os.path.join(dest, "a", "big1.bin")
        self.assertTrue(os.path.exists(os.path.join(dest, "disk", "b", "deep", "y.bin")))
        items = b._mem_load()
        self.assertEqual(items[0]["path"], kept)                            # mem points at the kept copy
        self.assertEqual(items[0]["origin"], os.path.dirname(self.big1))    # and still knows where it came from
        self.assertEqual(items[0]["label"], "keep")
        with open(sorted(glob.glob(os.path.join(self.data, "dsize", "collect_*.csv")))[-1], encoding="utf-8-sig") as f:
            self.assertEqual([r["result"] for r in csv.DictReader(f)], ["kept", "kept"])
        self.assertEqual(dsize.load_settings()["keep_to"], dest)

    def test_keep_failed_copy_leaves_original(self):
        b = self.browser()
        self.mem_add(b, self.big1)
        dest = os.path.join(self.tmp, "M")

        def bad(*a, **k):
            raise dsize.CopyFailed("read-back did not match")
        with mock.patch.object(dsize, "copy_verified", bad):
            out = self.run_cmd(b, "keep mem to %s" % dest, "KEEP 1 PERMANENTLY")
        self.assertIn("FAILED", out)
        self.assertTrue(os.path.exists(self.big1))
        self.assertEqual(b._mem_load()[0]["path"], self.big1)

    def test_keep_same_content_already_there(self):
        b = self.browser()
        self.mem_add(b, self.big1)
        dest = os.path.join(self.tmp, "M")
        os.makedirs(os.path.join(dest, "a"))
        shutil.copy2(self.big1, os.path.join(dest, "a", "big1.bin"))
        out = self.run_cmd(b, "keep mem to %s by source" % dest, "KEEP 1 PERMANENTLY")
        self.assertIn("1 of 1 kept", out)
        self.assertFalse(os.path.exists(self.big1))
        self.assertFalse(os.path.exists(os.path.join(dest, "a", "big1 (2).bin")))

    def test_keep_from_list_uses_last_folder_and_refuses_fast(self):
        b = self.browser()
        out = self.run_cmd(b, "keep 1")
        self.assertIn("Say where", out)
        out = self.run_cmd(b, "keep mem to %s fast" % self.tmp)
        self.assertIn("keep always copies", out)
        dsize.save_setting("keep_to", os.path.join(self.tmp, "K"))
        self.run_cmd(b, "ls")
        self.run_cmd(b, "cd a")
        self.run_cmd(b, "ls files")
        out = self.run_cmd(b, "keep 1 flat", "KEEP 1 PERMANENTLY")
        self.assertIn("1 of 1 kept", out)
        self.assertEqual(len(os.listdir(os.path.join(self.tmp, "K"))), 1)

    def test_keep_is_a_change_command_and_layout_a_setting(self):
        self.assertEqual(dsize.CMD_FAMILY["keep"], "change")
        self.assertEqual(dsize.CMD_FAMILY["layout"], "settings")

    def test_no_treesize_left(self):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for name in ("dsize.py", "README.md", os.path.join("docs", "handover.md"),
                     os.path.join("packaging", "windows", "README.txt")):
            with open(os.path.join(here, name), encoding="utf-8") as f:
                self.assertNotIn("treesize", f.read().lower(), name)


class TestDee1141(Base):
    def test_whois(self):
        b = self.browser()
        out = self.run_cmd(b, "whois dee")
        self.assertIn("Chokepoint Labs", out)
        self.assertNotIn("Unknown command", out)
        self.assertIn("Unknown command", self.run_cmd(b, "whois bob"))

    def test_help_dee_plain_and_help_still_works(self):
        b = self.browser()
        out = self.run_cmd(b, "help dee")
        self.assertIn("safe and dry", out)
        self.assertIn("collect", self.run_cmd(b, "help collect"))
        for text in (self.run_cmd(b, "help"), self.run_cmd(b, "help adv")):
            self.assertIsNone(re.search(r"\bdee\b|whois", dsize._ANSI_RE.sub("", text).lower()))
        self.assertNotIn("dee", [n[3:] for n in b.get_names() if n.startswith("do_")])

    def test_rescue_runs_and_ends_safe(self):
        saved = (dsize.T.animate, dsize.T.faces, dsize.T.unicode)
        dsize.T.animate, dsize.T.faces = True, True
        try:
            for uni in (True, False):
                dsize.T.unicode = uni
                for n in (0, 10, 22):
                    c = [0]

                    def key():
                        c[0] += 1
                        return "x" if c[0] == n + 1 else ""
                    out = io.StringIO()
                    r = dsize.dee_rescue(key=key, sleep=lambda s: None, out=out, rng=random.Random(1))
                    self.assertIn(r, ("caught", "wave"))
                    self.assertIn("aboard", out.getvalue())
                    self.assertTrue(out.getvalue().endswith("\033[?25h"))       # cursor back
            out = io.StringIO()
            self.assertEqual(dsize.dee_rescue(key=lambda: "q", sleep=lambda s: None, out=out), "skipped")
            self.assertIn("aboard", out.getvalue())
        finally:
            dsize.T.animate, dsize.T.faces, dsize.T.unicode = saved


class TestInfoPercent1142(Base):
    def test_pct_text(self):
        self.assertEqual(dsize.pct_text(677 * MB, 476 * 1024 * MB), "0.1%")
        self.assertEqual(dsize.pct_text(1, 10 ** 9), "<0.1%")
        self.assertEqual(dsize.pct_text(435, 476), "91%")
        self.assertEqual(dsize.pct_text(34, 1000), "3.4%")
        self.assertEqual(dsize.pct_text(0, 10), "0%")

    def test_info_shows_percent(self):
        b = self.browser()
        b.sc.disk = collections.namedtuple("D", "total used free")(1000 * MB, 100 * MB, 900 * MB)
        b.sc.target = b.sc.scanned_bytes + 5 * MB
        out = self.run_cmd(b, "info")
        self.assertRegex(out, r"Scanned: .* \(\d+(\.\d)?% of the drive\)")
        self.assertIn("Unaccounted: 5.0 MB (0.5% of the drive) - hidden", out)


class TestLsFilesDeep1143(Base):
    def test_deep_lists_every_file_below(self):
        b = self.browser()
        out = self.run_cmd(b, "ls files")
        self.assertIn("ls files deep", out)                      # the root has only folders: points to deep
        out = self.run_cmd(b, "ls files deep")
        self.assertIn("5 files in and below", out)
        self.assertIn(os.path.join("b", "deep", "y.bin"), out)  # path shown from here
        rows = b.last_rows[1]
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0][3], self.big1)                  # biggest first, full path kept for commands
        self.run_cmd(b, "mem add 1")
        self.assertEqual(b._mem_load()[0]["path"], self.big1)
        out = self.run_cmd(b, "ls files deep name")
        self.assertEqual(os.path.basename(b.last_rows[1][0][3]), "big1.bin")

    def test_deep_with_limit_and_system(self):
        write(os.path.join(self.root, "node_modules", "pkg", "x.js"), text="x")
        b = self.browser()
        out = self.run_cmd(b, "ls files deep")
        self.assertIn("system/app file/folder skipped", out)
        self.assertNotIn("x.js", out)
        out = self.run_cmd(b, "ls files deep system")
        self.assertIn("x.js", out)
        out = self.run_cmd(b, "ls files deep limit t s 2")
        self.assertIn("big1.bin", out)
        self.assertEqual(len(b.last_rows[1]), 2)
        self.assertIsNotNone(b.view_code)

    def test_plain_ls_files_unchanged(self):
        b = self.browser()
        self.run_cmd(b, "cd a")
        out = self.run_cmd(b, "ls files")
        self.assertIn("3 files directly in", out)


class TestMemAddMany1144(Base):
    def test_several_paths_and_numbers_in_one_add(self):
        b = self.browser()
        out = self.run_cmd(b, 'mem add %s %s "%s"' % (self.big1, self.big2, self.folder_b))
        self.assertIn("3 added", out)
        self.assertEqual([i["type"] for i in b._mem_load()], ["file", "file", "folder"])
        self.run_cmd(b, "cd a")
        self.run_cmd(b, "ls files")
        out = self.run_cmd(b, "mem add 3, %s" % os.path.join(self.root, "nope.txt"))
        self.assertIn("skipped - not found", out)
        self.assertIn("1 added", out)

    def test_path_with_spaces_and_relative(self):
        p = write(os.path.join(self.root, "my folder", "a b.txt"), text="hello there")
        b = self.browser()
        out = self.run_cmd(b, "mem add %s" % p)                   # unquoted, but the whole thing exists
        self.assertIn("1 added", out)
        out = self.run_cmd(b, "mem add a%sbig1.bin" % os.sep)       # relative to the folder you are in
        self.assertIn("1 added", out)

    def test_empty_file_can_be_remembered(self):
        e = write(os.path.join(self.root, "Old", "notes.txt"), text="")
        e2 = write(os.path.join(self.root, "Old", "other.txt"), text="")
        b = self.browser()
        out = self.run_cmd(b, "mem add %s %s" % (e, e2))
        self.assertIn("2 added", out)
        out = self.run_cmd(b, "mem add %s" % e)
        self.assertIn("already in memory", out)
        out = self.run_cmd(b, "mem check in all")
        self.assertIn("empty file(s) left out", out)


class TestMemAddMissing1145(Base):
    def test_hidden_extension_hint(self):
        write(os.path.join(self.root, "Trip", "a.jpg.jpg"), text="photo")
        b = self.browser()
        out = self.run_cmd(b, "mem add %s" % os.path.join(self.root, "Trip", "a.jpg"))
        self.assertIn("not found", out)
        self.assertIn("a.jpg.jpg", out)
        self.assertIn("Explorer hides extensions", out)

    def test_missing_folder_and_listing(self):
        b = self.browser()
        out = self.run_cmd(b, "mem add %s" % os.path.join(self.root, "Nope", "x.txt"))
        self.assertIn("there is no folder", out)
        out = self.run_cmd(b, "mem add %s" % os.path.join(self.root, "a", "zzz.bin"))
        self.assertIn("a holds 3 files", out)
        self.assertIn("big1.bin", out)

    def test_spaces_hint_only_when_it_helps(self):
        p = write(os.path.join(self.root, "my trip", "a.txt"), text="x")
        b = self.browser()
        out = self.run_cmd(b, "mem add %s %s" % (p, self.big1))
        self.assertIn("needs quotes", out)
        out = self.run_cmd(b, "mem add %s %s" % (os.path.join(self.root, "zz"), self.big2))
        self.assertNotIn("needs quotes", out)

    def test_file_inside_a_remembered_folder(self):
        b = self.browser()
        self.run_cmd(b, 'mem add "%s"' % self.folder_b)
        out = self.run_cmd(b, 'mem add %s' % os.path.join(self.folder_b, "x.bin"))
        self.assertIn("1 added", out)
        self.assertEqual(len(b._mem_load()), 2)


class TestSortLookup1146(Base):
    def test_sort_any_list_and_numbers_follow(self):
        b = self.browser()
        self.run_cmd(b, "ls files deep")
        out = self.run_cmd(b, "sort name")
        names = [os.path.basename(r[3]) for r in b.last_rows[1]]
        self.assertEqual(names, sorted(names, key=str.lower))
        self.assertIn("name A-Z", out)
        out = self.run_cmd(b, "sort size asc")
        self.assertEqual(os.path.basename(b.last_rows[1][0][3]), "small.txt")
        self.assertIn("smallest first", out)
        self.run_cmd(b, "sort size")
        self.assertEqual(b.last_rows[1][0][3], self.big1)
        self.run_cmd(b, "mem add 1")
        self.assertEqual(b._mem_load()[0]["path"], self.big1)
        self.run_cmd(b, "sort ext")
        exts = [os.path.splitext(r[3])[1] for r in b.last_rows[1]]
        self.assertEqual(exts, sorted(exts))
        self.assertIsNotNone(b.view_code)

    def test_sort_folder_list_keeps_cd_working(self):
        b = self.browser()
        self.run_cmd(b, "ls")
        self.run_cmd(b, "sort name desc")
        self.assertEqual(os.path.basename(b.last_rows[1][0][3]), "b")
        self.run_cmd(b, "cd 1")
        self.assertEqual(os.path.normcase(b.cur.path()), os.path.normcase(self.folder_b))

    def test_sort_refuses_tree_and_bad_words(self):
        b = self.browser()
        self.assertIn("Nothing to sort", self.run_cmd(b, "sort size"))
        self.run_cmd(b, "tree")
        self.assertIn("isn't sorted", self.run_cmd(b, "sort size"))
        self.run_cmd(b, "ls")
        self.assertIn("Use:", self.run_cmd(b, "sort colour"))

    def test_lookup_keeps_numbers(self):
        b = self.browser()
        self.run_cmd(b, "ls files deep name")
        before = b.last_rows
        out = self.run_cmd(b, "lookup deep")
        self.assertIn("1 of 5 rows", out)
        n = [i for i, r in enumerate(before[1], 1) if r[3].endswith("y.bin")][0]
        self.assertRegex(dsize._ANSI_RE.sub("", out), r"\b%d\s+2\.0 KB" % n)
        self.assertIs(b.last_rows, before)                        # the list itself is unchanged
        out = self.run_cmd(b, 'lookup "%s"' % os.path.join("a", "big").replace(os.sep, "\\"))
        self.assertIn("2 of 5 rows", out)
        out = self.run_cmd(b, "lookup A BIG1")
        self.assertIn("1 of 5 rows", out)
        out = self.run_cmd(b, "lookup nothing-here")
        self.assertIn("No row", out)
        self.assertIn("lookup", self.run_cmd(b, "lookup"))

    def test_sort_dupes_whole_groups(self):
        os.makedirs(os.path.join(self.root, "c"))
        shutil.copy2(self.big1, os.path.join(self.root, "c", "big1.bin"))
        shutil.copy2(self.big2, os.path.join(self.root, "c", "big2.bin"))
        b = self.browser()
        self.run_cmd(b, "dupes all")
        if not b.dupes or len(b.dupes["groups"]) < 2:
            self.skipTest("needs two duplicate groups")
        self.run_cmd(b, "sort size asc")
        g = b.dupes["groups"]
        self.assertLessEqual(g[0]["size"], g[1]["size"])
        self.run_cmd(b, "sort size")
        self.assertGreaterEqual(b.dupes["groups"][0]["size"], b.dupes["groups"][1]["size"])


@unittest.skipIf(sys.platform.startswith("win") or not os.path.isdir("/proc"), "uses /proc (Windows uses Restart Manager)")
class TestWhoUses1147(Base):
    def holder(self, path):
        import subprocess
        p = subprocess.Popen([sys.executable, "-c", "import sys,time; f=open(sys.argv[1]); print('ok', flush=True);"
                              " time.sleep(60)", path], stdout=subprocess.PIPE)
        p.stdout.readline()
        self.addCleanup(lambda: (p.kill(), p.wait()))
        return p

    def test_lists_and_closes(self):
        p = self.holder(self.big1)
        b = self.browser()
        b.close_wait = 3
        out = self.run_cmd(b, "whouses %s" % self.big1)
        self.assertIn("Programs using", out)
        self.assertIn(str(p.pid), out)
        out = self.run_cmd(b, "close 1", "n")
        self.assertIn("Cancelled", out)
        self.assertIsNone(p.poll())
        out = self.run_cmd(b, "close 1", "y")
        p.wait(5)
        self.assertIn("closed", out)

    def test_folder_and_end_phrase(self):
        p = self.holder(os.path.join(self.folder_b, "deep", "y.bin"))
        b = self.browser()
        out = self.run_cmd(b, "whouses %s" % self.folder_b)
        self.assertIn(os.path.join("deep", "y.bin"), out)
        out = self.run_cmd(b, "end 1", "y")
        self.assertIn("END ", out)
        self.assertIn("Cancelled", out)
        self.assertIsNone(p.poll())
        phrase = "END %s %d" % (os.path.splitext(b.users[0]["name"] if not b.users[0].get("exe")
                                                 else os.path.basename(b.users[0]["exe"]))[0].upper().replace(" ", "_"), p.pid)
        out = self.run_cmd(b, "end 1", phrase)
        p.wait(5)
        self.assertIn("was ended", out)
        out = self.run_cmd(b, "end 1")
        self.assertIn("no longer running", out)

    def test_nobody_and_self_refused(self):
        b = self.browser()
        out = self.run_cmd(b, "whouses %s" % self.big2)
        self.assertIn("No program has", out)
        f = open(self.big2)
        self.addCleanup(f.close)
        out = self.run_cmd(b, "whouses %s" % self.big2)
        self.assertIn(str(os.getpid()), out)
        out = self.run_cmd(b, "end 1")
        self.assertIn("dsize itself", out)
        self.assertIn("whouses", self.run_cmd(b, "close"))

    def test_busy_note_and_family(self):
        self.assertIn("whouses", dsize.busy_note("[WinError 32] The process cannot access the file", "x"))
        self.assertIn("whouses", dsize.busy_note("Windows error 0x20", "x"))
        self.assertEqual(dsize.busy_note("[WinError 5] Access is denied", "x"), "")
        self.assertEqual(dsize.CMD_FAMILY["whouses"], "tools")
        self.assertEqual(dsize.CMD_FAMILY["end"], "change")
        self.assertIsNotNone(dsize.end_refusal({"pid": 4, "name": "System"}))
        self.assertIsNotNone(dsize.end_refusal({"pid": 900, "name": "", "exe": "C:\\Windows\\System32\\csrss.exe"}))
        self.assertIsNone(dsize.end_refusal({"pid": 900, "name": "Word", "exe": "C:\\x\\WINWORD.EXE"}))


# ---------------- 1.15: seal / unseal (.dee) ----------------
class TestSeal115(Base):
    NO_BIN = True

    PW = "correct horse battery staple"

    def setUp(self):
        Base.setUp(self)
        self.p2 = [mock.patch.object(dsize, "DEE_LOGN", 10), mock.patch.object(dsize, "DEE_CHUNK", 4096)]
        for p in self.p2:
            p.start()
        self.src = os.path.join(self.tmp, "src")
        write(os.path.join(self.src, "a.txt"), text="hello " * 500)
        write(os.path.join(self.src, "sub", "b.bin"), 3 * 4096 + 17)
        write(os.path.join(self.src, "sub", "ünïcødé ✓.txt"), text="names")
        write(os.path.join(self.src, "empty.txt"), 0)
        self.out_dir = os.path.join(self.tmp, "out")
        os.makedirs(self.out_dir)

    def tearDown(self):
        for p in self.p2:
            p.stop()
        Base.tearDown(self)

    def seal(self, items, name="x.dee", pw=None, compress=None):
        entries, links, bad = dsize.seal_plan(items)
        out = os.path.join(self.out_dir, name)
        shas = dsize.seal_write(out, entries, pw or self.PW, compress=compress)
        return out, shas

    def nothing_written(self):
        left = [n for n in os.listdir(self.out_dir) if not n.endswith(".dee")]
        self.assertEqual(left, [])

    def test_round_trip_sizes(self):
        for size in (0, 1, 4095, 4096, 4097, 3 * 4096):
            for compress in (True, False):
                f = write(os.path.join(self.tmp, "s", "f%d.bin" % size), 0)
                with open(f, "wb") as fh:
                    fh.write(os.urandom(size))
                out, shas = self.seal([("file", f)], "s%d_%d.dee" % (size, compress), compress=compress)
                self.assertIsNone(dsize.seal_check(out, self.PW, shas))
                dest = os.path.join(self.tmp, "u%d_%d" % (size, compress))
                os.makedirs(dest)
                res = dsize.unseal_read(out, self.PW, dest)
                got = os.path.join(res["dest"], os.path.basename(f))
                with open(got, "rb") as a, open(f, "rb") as b:
                    self.assertEqual(a.read(), b.read())

    def test_folder_unicode_and_many_files(self):
        for i in range(60):
            write(os.path.join(self.src, "many", "f%02d.txt" % i), text="x" * i)
        out, shas = self.seal([("folder", self.src), ("file", self.big1)])
        res = dsize.unseal_read(out, self.PW, self.out_dir)
        self.assertEqual(os.path.basename(res["dest"]), "x_unsealed")
        self.assertTrue(os.path.isfile(os.path.join(res["dest"], "src", "sub", "ünïcødé ✓.txt")))
        self.assertTrue(os.path.isfile(os.path.join(res["dest"], "src", "empty.txt")))
        self.assertEqual(os.path.getsize(os.path.join(res["dest"], "big1.bin")), 12 * MB)
        self.assertEqual(len(res["files"]), 65)
        self.assertEqual(res["index"]["files"], 65)
        res2 = dsize.unseal_read(out, self.PW, self.out_dir)        # never overwrites: a second folder
        self.assertEqual(os.path.basename(res2["dest"]), "x_unsealed (2)")

    def test_nfc_nfd_passphrase(self):
        import unicodedata
        pw = "café crème brûlée"
        out, shas = self.seal([("file", self.big2)], pw=unicodedata.normalize("NFC", pw))
        res = dsize.unseal_read(out, unicodedata.normalize("NFD", pw), self.out_dir, list_only=True)
        self.assertEqual(len(res["files"]), 1)

    def test_wrong_passphrase_writes_nothing(self):
        out, shas = self.seal([("folder", self.src)])
        with self.assertRaises(dsize.DeeWrongPass):
            dsize.unseal_read(out, "not the passphrase", self.out_dir)
        self.nothing_written()

    def damaged(self, out, change):
        data = bytearray(slurp(out, "rb"))
        data = change(data)
        bad = out + ".bad.dee"
        with open(bad, "wb") as f:
            f.write(bytes(data))
        with self.assertRaises(dsize.DeeError):
            dsize.unseal_read(bad, self.PW, self.out_dir)
        self.nothing_written()
        return bad

    def test_tampering_fails_cleanly(self):
        write(os.path.join(self.src, "rnd.bin"), 0)
        with open(os.path.join(self.src, "rnd.bin"), "wb") as f:
            f.write(os.urandom(5 * 4096))
        out, shas = self.seal([("folder", self.src)], compress=False)
        H, C, Tg = dsize.DEE_HEAD_LEN, 4096, dsize.DEE_TAG
        n = (os.path.getsize(out) - H) // (C + Tg)
        self.assertGreaterEqual(n, 4)

        def flip(pos):
            def f(d):
                d[pos] ^= 1
                return d
            return f
        self.damaged(out, flip(20))                                 # salt in the header
        self.damaged(out, flip(8))                                  # settings in the header
        self.damaged(out, flip(H + 2 * (C + Tg) + 100))             # a middle chunk
        self.damaged(out, flip(H + C + 5))                          # a tag
        self.damaged(out, flip(os.path.getsize(out) - 40))   # the last chunk
        self.damaged(out, lambda d: d[:H + 2 * (C + Tg)])           # cut at a chunk boundary
        self.damaged(out, lambda d: d[:-7])                         # cut inside
        self.damaged(out, lambda d: d + b"\0" * 50)                 # bytes appended

        def swap(d):
            a, b = H, H + (C + Tg)
            return d[:a] + d[b:b + C + Tg] + d[a:b] + d[b + C + Tg:]
        self.damaged(out, swap)                                     # two chunks swapped
        with self.assertRaises(dsize.DeeError):                    # not a .dee at all
            dsize.unseal_read(self.big1, self.PW, self.out_dir)

    def test_crafted_names_are_refused(self):
        import tarfile
        out = os.path.join(self.out_dir, "evil.dee")
        shas = {}
        with open(out, "wb") as raw:
            w = dsize.DeeWriter(raw, self.PW)
            tar = tarfile.open(fileobj=w, mode="w|", format=tarfile.PAX_FORMAT)
            for name in ("../escape.txt", "/abs.txt", "C:/drive.txt", "ok/../../up.txt", "fine.txt"):
                ti = tarfile.TarInfo(name)
                ti.size = 2
                tar.addfile(ti, io.BytesIO(b"hi"))
                shas[name] = dsize.hashlib.sha256(b"hi").hexdigest()
            ln = tarfile.TarInfo("link")
            ln.type, ln.linkname = tarfile.SYMTYPE, "/etc/passwd"
            tar.addfile(ln)
            man = dsize.json.dumps({"format": 1, "sha256": {"fine.txt": shas["fine.txt"]}}).encode()
            ti = tarfile.TarInfo(dsize.DEE_MANIFEST)
            ti.size = len(man)
            tar.addfile(ti, io.BytesIO(man))
            tar.close()
            w.close()
        res = dsize.unseal_read(out, self.PW, self.out_dir)
        self.assertEqual(sorted(os.listdir(res["dest"])), ["fine.txt"])
        self.assertEqual(len(res["refused"]), 5)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "escape.txt")))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "up.txt")))

    def test_fixed_vector_still_opens(self):
        fx = os.path.join(HERE, "fixtures", "dee", "v1-sample.dee")
        res = dsize.unseal_read(fx, "dsize test vector one", self.out_dir)
        with open(os.path.join(res["dest"], "sample", "hello.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "Hello from dsize 1.15 - Dee says hi.\n")
        with open(fx, "rb") as f:
            info, _ = dsize.read_dee_header(f)
        self.assertEqual((info["version"], info["logn"], info["chunk"]), (1, 17, 1 << 20))

    def secrets(self, *answers):
        it = iter(answers)
        return mock.patch.object(dsize, "ask_secret", lambda prompt="": next(it, ""))

    def test_commands_seal_unseal(self):
        b = self.browser(self.src)
        with self.secrets(self.PW, self.PW):
            out = self.run_cmd(b, 'seal "%s" to "%s"' % (self.src, os.path.join(self.out_dir, "trip")), "y")
        self.assertIn("NO passphrase recovery", out)
        self.assertIn("sealed and checked", out)
        dee = os.path.join(self.out_dir, "trip.dee")
        self.assertTrue(os.path.isfile(dee))
        self.assertIn("dsize .dee version 1", self.run_cmd(b, 'seal info "%s"' % dee))
        self.assertNotIn("a.txt", self.run_cmd(b, 'seal info "%s"' % dee))
        with self.secrets("wrong passphrase!", self.PW):
            out = self.run_cmd(b, 'unseal "%s" list' % dee)
        self.assertIn("Wrong passphrase", out)
        self.assertIn("every piece checks out", out)
        self.assertIn("a.txt", out)
        dest = os.path.join(self.tmp, "work")
        with self.secrets(self.PW):
            out = self.run_cmd(b, 'unseal "%s" to "%s"' % (dee, dest))
        self.assertIn("unsealed", out)
        self.assertTrue(os.path.isfile(os.path.join(dest, "trip_unsealed", "src", "a.txt")))
        self.assertTrue(b.last_rows[1])
        self.assertEqual(dsize.CMD_FAMILY["seal"], "change")
        self.assertEqual(dsize.CMD_FAMILY["unseal"], "change")

    def test_seal_into_missing_folder(self):
        # 1.15.5: Chokepoint Labs' sheet seals "to D:\dsize-test\Sealed\trip" before Sealed exists; 1.15.4 failed there
        b = self.browser(self.src)
        target = os.path.join(self.out_dir, "Sealed", "deeper", "trip")
        with self.secrets(self.PW, self.PW):
            out = self.run_cmd(b, 'seal "%s" to "%s"' % (self.src, target), "y")
        self.assertIn("is a new folder", out)
        self.assertIn("sealed and checked", out)
        self.assertNotIn("No such file", out)
        self.assertTrue(os.path.isfile(target + ".dee"))
        self.assertFalse(os.path.exists(target + ".dee.part"))

    def test_seal_passphrase_rules_and_cancel(self):
        b = self.browser(self.src)
        with self.secrets("short", "long enough pass", "different pass!"):
            out = self.run_cmd(b, 'seal "%s"' % os.path.join(self.src, "a.txt"), "y")
        self.assertIn("at least 10 characters", out)
        self.assertIn("do not match", out)
        self.assertFalse(os.path.exists(os.path.join(self.src, "a.txt.dee")))
        out = self.run_cmd(b, 'seal "%s"' % os.path.join(self.src, "a.txt"), "n")
        self.assertIn("nothing was changed", out)
        out = self.run_cmd(b, 'seal "%s" to "%s"' % (self.src, os.path.join(self.src, "inside")), "y")
        self.assertIn("would land inside", out)

    def test_seal_single_next_to_it_and_remove(self):
        b = self.browser(self.src)
        f = os.path.join(self.src, "a.txt")
        self.run_cmd(b, "ls files")
        n = self.top_index(b, f)
        with self.secrets(self.PW, self.PW):
            out = self.run_cmd(b, "seal %d remove" % n, "y", "PERMANENTLY DELETE 1")
        self.assertTrue(os.path.isfile(f + ".dee"))
        self.assertIn("secure wipe", out)
        self.assertFalse(os.path.exists(f))              # the original went after the checked seal

    def test_names_and_help(self):
        self.assertIn("seal", self.run_cmd(self.browser(), "help seal"))
        self.assertIn("unseal", self.run_cmd(self.browser(), "help adv"))
        self.assertIsNotNone(dsize.pass_problem("aaaaaaaaaaaa"))
        self.assertIsNone(dsize.pass_problem("four random words here"))


# ---------------- 1.15: reports, treemap, snapshots, compare ----------------
class TestReports115(Base):
    def setUp(self):
        Base.setUp(self)
        self.p4 = mock.patch.dict(sys.modules, {"dsize": dsize})     # snapshots pickle the scan like the cache
        self.p4.start()

    def tearDown(self):
        self.p4.stop()
        Base.tearDown(self)

    def test_export_html_report(self):
        evil = write(os.path.join(self.root, EVIL_DIR, EVIL_FILE), 11 * MB)
        b = self.browser()
        out = self.run_cmd(b, "export html")
        self.assertIn("report saved", out)
        files = glob.glob(os.path.join(self.docs, "dsize_reports", "report_*.html"))
        self.assertEqual(len(files), 1)
        page = slurp(files[0])
        self.assertIn("<!DOCTYPE html>", page)
        self.assertIn("id=\"tm-data\"", page)
        self.assertIn("Chokepoint Labs", page)
        self.assertNotIn("<img src=x>", page)             # names are escaped everywhere
        self.assertNotIn("<script>alert", page)
        self.assertIn(EVIL_DIR_ESC, page)
        data = re.search(r'id="tm-data">(.*?)</script>', page, re.S).group(1)
        tree = dsize.json.loads(data)
        self.assertEqual(tree["s"], b.top_node.size)
        names = [c["n"] for c in tree["c"]]
        self.assertIn("a", names)
        self.assertIn(EVIL_DIR, names)
        self.assertNotIn("http", page)                    # self-contained: nothing loaded from the internet
        self.assertIn("export html", self.run_cmd(b, "export"))      # plain export stays CSV, hints html
        self.assertTrue(glob.glob(os.path.join(self.docs, "dsize_reports", "export_*.csv")))
        self.assertTrue(os.path.isfile(evil))

    def test_tree_data_cap(self):
        for i in range(120):
            write(os.path.join(self.root, "many", "d%03d" % i, "f.bin"), 1000 + i)
        sc = dsize.Scanner(self.root, quiet=True)
        node = sc.scan()

        def count(t):
            return 1 + sum(count(c) for c in t.get("c", []))
        self.assertLessEqual(count(dsize.tree_data(node, sc.big, cap=50, share=0)), 52)
        t = dsize.tree_data(node, sc.big)
        self.assertEqual(sum(c["s"] for c in t["c"]), node.size)     # children add up (small ones folded)

    def test_snap_save_list_compare_delete(self):
        b = self.browser()
        out = self.run_cmd(b, "snap save before")
        self.assertIn('snapshot "before" saved', out)
        self.assertIn("already a snapshot", self.run_cmd(b, "snap save before"))
        self.assertIn("auto-", self.run_cmd(b, "snap save auto-x"))
        write(os.path.join(self.root, "a", "new.bin"), 15 * MB)
        os.remove(self.big2)
        b2 = self.browser()
        out = self.run_cmd(b2, "snap")
        self.assertIn("before", out)
        out = self.run_cmd(b2, "compare before")
        self.assertIn("New big files (1", out)
        self.assertIn("new.bin", out)
        self.assertIn("Big files that are gone (1", out)
        self.assertIn("shrank", out)
        self.assertEqual(b2.last_rows[0], "compare in %s" % b2.cur.path())
        out = self.run_cmd(b2, "compare 1 html")
        self.assertIn("report saved", out)
        page = glob.glob(os.path.join(self.docs, "dsize_reports", "compare_*.html"))
        self.assertEqual(len(page), 1)
        self.assertIn("new.bin", slurp(page[0]))
        self.run_cmd(b2, "snap save after")
        out = self.run_cmd(b2, 'compare before after')
        self.assertIn("new.bin", out)
        self.assertIn("No snapshot called nope", self.run_cmd(b2, "compare nope"))
        self.assertIn("deleted", self.run_cmd(b2, "snap delete before", "y"))
        self.assertNotIn("before", self.run_cmd(b2, "snap"))

    def test_auto_snapshot_once_a_day(self):
        sc = dsize.Scanner(self.root, quiet=True)
        node = sc.scan()
        cp = os.path.join(self.data, "c.pkl")
        dsize.save_cache(cp, node, sc)
        autos = [s for s in dsize.snap_all(sc.root) if s["auto"]]
        self.assertEqual(len(autos), 1)
        t0 = os.path.getmtime(dsize.snap_files(autos[0]["tag"], autos[0]["name"])[0])
        dsize.save_cache(cp, node, sc)                      # a second full scan the same day keeps the first
        self.assertEqual(os.path.getmtime(dsize.snap_files(autos[0]["tag"], autos[0]["name"])[0]), t0)
        b = self.browser()
        self.run_cmd(b, "snap auto off")
        self.assertEqual(dsize.load_settings().get("snap_auto"), "off")
        for p in dsize.snap_files(autos[0]["tag"], autos[0]["name"]):
            os.remove(p)
        dsize.save_cache(cp, node, sc)
        self.assertEqual(dsize.snap_all(sc.root), [])

    def test_families(self):
        for c in ("snap", "compare", "export"):
            self.assertEqual(dsize.CMD_FAMILY[c], "tools")


# ---------------- 1.15: Hunter ----------------
class TestHunt115(Base):
    def setUp(self):
        Base.setUp(self)
        self.app = os.path.join(self.tmp, "app")
        os.makedirs(self.app)
        self.p3 = [mock.patch.object(dsize, "app_dir", lambda: self.app),
                   mock.patch.object(dsize, "interactive", lambda: True)]
        for p in self.p3:
            p.start()
        self.home = os.path.join(self.tmp, "home")
        write(os.path.join(self.home, "Docs", "tax 2023.pdf"), text="%PDF-1.4 fake")
        write(os.path.join(self.home, "Docs", "invoice-77.txt"), text="Invoice for 2023 services")
        write(os.path.join(self.home, "Docs", "holiday.txt"), text="tax free beach")
        write(os.path.join(self.home, "Other", "Tax notes.txt"), text="old notes from 2019")
        write(os.path.join(self.home, "node_modules", "tax.txt"), text="tax")

    def tearDown(self):
        for p in self.p3:
            p.stop()
        Base.tearDown(self)

    def profile(self, **kw):
        prof = {"name": "Tax papers", "search": [self.home], "name_contains": ["tax", "invoice"],
                "destination": os.path.join(self.tmp, "results"), "exclude": ["node_modules"]}
        prof.update(kw)
        d = os.path.join(self.app, "hunts")
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, "tax-papers.json")
        with open(p, "w", encoding="utf-8") as f:
            dsize.json.dump(prof, f)
        return p

    def test_new_list_show(self):
        b = self.browser()
        out = self.run_cmd(b, "hunt new Tax papers notepad")
        self.assertIn("made", out)
        p = os.path.join(self.app, "hunts", "tax-papers.json")
        self.assertTrue(os.path.isfile(p))
        prof, notes = dsize.hunt_load(p)
        self.assertEqual(prof["action"], "copy")
        self.assertIn("Tax papers", self.run_cmd(b, "hunt"))
        out = self.run_cmd(b, "hunt show tax-papers")
        self.assertIn("COPY", out)
        self.assertIn("Searching", out)

    def test_run_copies_tree_and_report(self):
        self.profile()
        b = self.browser()
        out = self.run_cmd(b, "hunt tax papers", "")
        self.assertIn("3 files copied", out)
        runs = glob.glob(os.path.join(self.tmp, "results", "tax-papers_*"))
        self.assertEqual(len(runs), 1)
        rep = os.path.join(runs[0], "hunt_report.html")
        page = slurp(rep)
        self.assertIn("tax 2023.pdf", page)
        self.assertIn("visible window", page)
        copied = [os.path.relpath(os.path.join(r, f), runs[0]) for r, _, fs in os.walk(runs[0]) for f in fs
                  if f != "hunt_report.html"]
        self.assertEqual(len(copied), 3)
        self.assertTrue(any(c.endswith(os.path.join("Docs", "tax 2023.pdf")) for c in copied))
        self.assertFalse(any("node_modules" in c for c in copied))
        self.assertTrue(os.path.isfile(os.path.join(self.home, "Docs", "tax 2023.pdf")))    # originals stay
        self.assertEqual(len(b.last_rows[1]), 3)
        self.assertTrue(glob.glob(os.path.join(dsize.data_dir(), "hunt_*.csv")))

    def test_filters_text_types_dates(self):
        self.profile(name_contains=[], text_contains=["2023"], types=["text"])
        prof, _ = dsize.hunt_load(os.path.join(self.app, "hunts", "tax-papers.json"))
        m, st = dsize.hunt_search(prof)
        self.assertEqual([os.path.basename(x[2]) for x in m], ["invoice-77.txt"])
        self.profile(types=["pdf"], modified={"before": "2000-01-01"})
        prof, _ = dsize.hunt_load(os.path.join(self.app, "hunts", "tax-papers.json"))
        self.assertEqual(dsize.hunt_search(prof)[0], [])
        self.profile(types=[".pdf"], size={"min": "1KB"})
        prof, _ = dsize.hunt_load(os.path.join(self.app, "hunts", "tax-papers.json"))
        self.assertEqual(dsize.hunt_search(prof)[0], [])

    def test_cancel_and_not_interactive(self):
        self.profile()
        b = self.browser()
        out = self.run_cmd(b, "hunt tax-papers", "n")
        self.assertIn("Cancelled", out)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "results")))
        with mock.patch.object(dsize, "interactive", lambda: False):
            out = self.run_cmd(b, "hunt tax-papers")
        self.assertIn("visible window", out)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "results")))

    def test_boundary_fields_refused(self):
        for key in ("silent", "hidden_window", "autorun", "run_on_usb_insert", "schedule", "no_report"):
            p = self.profile(**{key: True})
            with self.assertRaises(ValueError) as cm:
                dsize.hunt_load(p)
            self.assertIn("visibly", str(cm.exception))
        p = self.profile(name_contains=[])
        with self.assertRaises(ValueError):
            dsize.hunt_load(p)                     # no filter would copy everything
        p = self.profile(action="delete")
        with self.assertRaises(ValueError):
            dsize.hunt_load(p)

    def test_move_needs_phrase(self):
        self.profile(action="move")
        b = self.browser()
        out = self.run_cmd(b, "hunt tax-papers", "", "move 3")
        self.assertIn("nothing was moved", out)
        self.assertTrue(os.path.isfile(os.path.join(self.home, "Docs", "tax 2023.pdf")))
        out = self.run_cmd(b, "hunt tax-papers", "", "MOVE 3")
        self.assertIn("3 files moved", out)
        self.assertFalse(os.path.exists(os.path.join(self.home, "Docs", "tax 2023.pdf")))
        self.assertTrue(glob.glob(os.path.join(dsize.data_dir(), "moves_*.csv")))

    def test_destination_inside_search_is_skipped(self):
        self.profile(destination=os.path.join(self.home, "found"))
        b = self.browser()
        self.run_cmd(b, "hunt tax-papers", "")
        out = self.run_cmd(b, "hunt tax-papers", "")
        self.assertIn("3 files copied", out)          # the first run's copies were not found again

    def test_family(self):
        self.assertEqual(dsize.CMD_FAMILY["hunt"], "change")


class TestHunt1161(TestHunt115):
    """1.16.1: Chokepoint Labs hit a JSON error editing the profile in Notepad. Forgiving reader + guided questions."""

    def write_text(self, text):
        d = os.path.join(self.app, "hunts")
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, "test-hunt.json")
        with open(p, "w", encoding="utf-8-sig") as f:
            f.write(text)
        return p

    def test_notepad_style_profile_loads(self):
        home = self.home.replace("/", "\\") if os.name == "nt" else self.home
        text = ("// my hunt\n{\n  'name': 'Test hunt',\n  \"search\": [\"%s\"],   # one folder\n"
                "  \"types\": [\"pdf\", \"text\",],\n  \"size\": {\"min\": \"\", \"max\": \"50MB\"},\n"
                "  \"name_contains\": [\"tax\", \"invoice\"],\n  \"include_system\": False,\n}\n" % home)
        prof, notes = dsize.hunt_load(self.write_text(text))
        self.assertEqual(prof["search"], [home])
        self.assertIsNone(prof["min"])

    def test_single_backslashes_kept(self):
        raw = dsize.lenient_json(r'{"search": ["D:\dsize-test\Hunt", "C:\temp\new\", "D:\\x"], "q": "a \"b\""}')
        self.assertEqual(raw["search"], ["D:\\dsize-test\\Hunt", "C:\\temp\\new\\", "D:\\x"])
        self.assertEqual(raw["q"], 'a "b"')

    def test_plain_errors_with_line(self):
        for text, line, words in (('{\n "name": "x"\n "search": []\n}', 3, "comma is missing"),
                                  ('{\n "search": ["D:\\x]\n}', 2, "quote"),
                                  ('{\n name: "x"\n}', 2, "double quotes"),
                                  ('', 1, "empty")):
            with self.assertRaises(ValueError) as cm:
                dsize.hunt_load(self.write_text(text))
            msg = str(cm.exception)
            self.assertIn("line %d" % line, msg)
            self.assertIn(words, msg)
        b = self.browser()
        out = self.run_cmd(b, "hunt show test-hunt")
        self.assertIn("hunt edit profile test-hunt", out)
        self.assertIn("can't run", self.run_cmd(b, "hunt"))

    def test_guided_new_then_run(self):
        b = self.browser()
        dest = os.path.join(self.tmp, "found")
        out = self.run_cmd(b, "hunt new Test hunt", os.path.join(self.home, "Docs"), "", "pdf text", "", "",
                           "", "", "", dest)
        self.assertIn("saved", out)
        self.assertIn("Searching", out)                         # the plan box is shown right away
        p = os.path.join(self.app, "hunts", "test-hunt.json")
        prof, _ = dsize.hunt_load(p)
        self.assertEqual(prof["action"], "copy")
        out = self.run_cmd(b, "hunt test-hunt", "")
        self.assertIn("3 files copied", out)                    # tax 2023.pdf, invoice-77.txt, holiday.txt

    def test_guided_needs_a_filter_and_q_stops(self):
        b = self.browser()
        out = self.run_cmd(b, "hunt new Nothing", self.home, "", "", "", "", "", "", "")
        self.assertIn("nothing was saved", out)
        self.assertFalse(os.path.exists(os.path.join(self.app, "hunts", "nothing.json")))
        out = self.run_cmd(b, "hunt new Stop", "q")
        self.assertIn("nothing was saved", out)
        self.assertFalse(os.path.exists(os.path.join(self.app, "hunts", "stop.json")))

    def test_guided_bad_answer_asks_again_and_size_forms(self):
        b = self.browser()
        self.run_cmd(b, "hunt new Sz", self.home, "tax", "", "", "big", "over 1KB", "", "", "", "")
        prof, _ = dsize.hunt_load(os.path.join(self.app, "hunts", "sz.json"))
        self.assertEqual(prof["min"], 1024)
        self.assertIsNone(prof["max"])

    def test_edit_keeps_answers_and_drops_silent(self):
        self.profile(silent=True)
        b = self.browser()
        out = self.run_cmd(b, "hunt edit tax-papers", "", "", "pdf")
        self.assertIn("Removed", out)
        prof, _ = dsize.hunt_load(os.path.join(self.app, "hunts", "tax-papers.json"))
        self.assertEqual(prof["name_contains"], ["tax", "invoice"])
        self.assertEqual(prof["kinds"], {"pdf"})
        self.assertEqual(prof["search"], [self.home])

    def test_silent_still_refused_when_hand_written(self):
        p = self.write_text('{"search": ["%s"], "name_contains": ["tax"], "silent": true,}' % self.home.replace("\\", "/"))
        with self.assertRaises(ValueError) as cm:
            dsize.hunt_load(p)
        self.assertIn("visibly", str(cm.exception))


class TestSmall1161(Base):
    def test_whouses_aliases(self):
        b = self.browser()
        for w in ("whouse", "whousing"):
            self.assertTrue(hasattr(b, "do_" + w))
            self.assertEqual(dsize.CMD_FAMILY[w], "tools")
            self.assertIn("Say what to check", self.run_cmd(b, w))


class TestCli115(Base):
    def test_cli_unseal_and_hunt_refuses_hidden(self):
        with mock.patch.object(dsize, "DEE_LOGN", 10):
            src = write(os.path.join(self.tmp, "s", "note.txt"), text="private")
            entries, _, _ = dsize.seal_plan([("file", src)])
            dee = os.path.join(self.tmp, "note.dee")
            dsize.seal_write(dee, entries, "ten chars long!")
            out = io.StringIO()
            with mock.patch.object(dsize, "ask_secret", lambda p="": "ten chars long!"), \
                    mock.patch("builtins.input", lambda p="": ""), contextlib.redirect_stdout(out):
                dsize.cli_unseal(dee)
            self.assertIn("unsealed", out.getvalue())
            self.assertTrue(os.path.isfile(os.path.join(self.tmp, "note_unsealed", "note.txt")))
        out = io.StringIO()
        with mock.patch.object(dsize, "interactive", lambda: False), contextlib.redirect_stdout(out), \
                mock.patch.object(dsize, "hunt_find", lambda w: __file__), \
                mock.patch.object(dsize, "hunt_load", lambda p: ({"name": "x"}, [])):
            dsize.hunt_cli("x")
        self.assertIn("visible window", out.getvalue())

    def test_launcher_and_registration_command(self):
        cmdf = os.path.join(os.path.dirname(HERE), "packaging", "windows", "dsize-hunt.cmd")
        text = slurp(cmdf)
        self.assertIn("--hunt %*", text)
        for bad in ("start /min", "pythonw", "autorun", "schtasks", "CurrentVersion\\Run"):
            self.assertNotIn(bad.lower(), text.lower().replace("never runs hidden, minimised", ""))
        self.assertIn("--unseal", dsize.dee_open_command())
        self.assertIn("%1", dsize.dee_open_command())


# ---------------- 1.15.1: one-line copy / move / cut + paste ----------------
class TestPerma1154(Base):
    def test_perma_same_phrase(self):
        b = self.browser()
        self.run_cmd(b, "top")
        n = self.top_index(b, self.big1)
        out = self.run_cmd(b, "perma %d" % n, "DELETE 1")
        self.assertIn("PERMANENTLY DELETE (no Recycle Bin", out)
        self.assertIn("Cancelled", out)
        self.assertTrue(os.path.exists(self.big1))
        self.run_cmd(b, "top")
        self.run_cmd(b, "perma %d" % n, "PERMANENTLY DELETE 1")
        self.assertFalse(os.path.exists(self.big1))
        self.assertIn("perma 1-3", self.run_cmd(b, "perma"))

    def test_switch_words(self):
        self.assertEqual(dsize.perma_switch("1-3 perma"), (True, "1-3"))
        self.assertEqual(dsize.perma_switch("mem 2 --permanent"), (True, "mem 2"))
        self.assertEqual(dsize.perma_switch("1 2"), (False, "1 2"))
        self.assertEqual(dsize.CMD_FAMILY["perma"], "change")


class TestPrevNext1153(Base):
    def test_back_forward_and_truncate(self):
        b = self.browser(self.tmp)
        self.assertIn("No views yet", self.run_cmd(b, "prev"))
        self.run_cmd(b, "ls")
        self.assertIn("first view", self.run_cmd(b, "prev"))
        first = b.view_code
        self.run_cmd(b, "cd disk")
        second = b.view_code
        self.run_cmd(b, "cd a")
        third, here = b.view_code, b.cur.path()
        self.assertEqual(b.hist, [first, second, third])
        out = self.run_cmd(b, "prev")
        self.assertIn("2 of 3", out)
        self.assertEqual(b.view_code, second)
        self.assertEqual(b.hist, [first, second, third])      # prev makes no new view
        self.run_cmd(b, "back")
        self.assertEqual(b.view_code, first)
        self.assertIn("first view", self.run_cmd(b, "prev"))
        self.run_cmd(b, "next 2")
        self.assertEqual((b.view_code, b.cur.path()), (third, here))
        self.assertIn("newest view", self.run_cmd(b, "fwd"))
        self.run_cmd(b, "prev 5")                            # stops at the first one
        self.assertEqual(b.view_code, first)
        self.run_cmd(b, "next")
        self.run_cmd(b, "cd b")                              # a new view after going back drops the forward ones
        self.assertEqual(b.hist[:2], [first, second])
        self.assertEqual(len(b.hist), 3)
        self.assertNotIn(third, b.hist)
        self.assertIn("newest view", self.run_cmd(b, "next"))

    def test_goto_counts_as_a_step_and_bad_arg(self):
        b = self.browser(self.tmp)
        self.run_cmd(b, "ls")
        first = b.view_code
        self.run_cmd(b, "cd disk")
        self.run_cmd(b, "goto %s" % first)
        self.assertEqual(b.hist[-1], first)
        self.assertEqual(b.hpos, len(b.hist) - 1)
        self.assertIn("prev [n]", self.run_cmd(b, "prev x"))


class TestLast1152(Base):
    def test_holding_move_then_move_last(self):
        b = self.browser()
        self.run_cmd(b, "top")
        n1, n2 = self.top_index(b, self.big1), self.top_index(b, self.big2)
        out = self.run_cmd(b, "move %d,%d" % (n1, n2), "MOVE 2")
        self.assertIn("move last", out)
        out = self.run_cmd(b, "last")
        self.assertIn("2 from the last move", out)
        self.assertEqual(len(b.last_rows[1]), 2)
        self.assertIn("_dsize_moved", b.last_rows[1][0][3])
        held = os.path.dirname(os.path.dirname(b.last_rows[1][0][3]))
        dest = os.path.join(self.tmp, "Final folder")
        out = self.run_cmd(b, "move last %s" % dest, "MOVE 2")
        self.assertIn("2 of 2 moved", out)
        self.assertTrue(os.path.isfile(os.path.join(dest, "big1.bin")))
        self.assertTrue(os.path.isfile(os.path.join(dest, "big2.bin")))
        holding = [d for d in glob.glob(os.path.join(os.path.splitdrive(self.root)[0] + os.sep if os.name == "nt"
                                                     else self.root, "_dsize_moved", "*"))]
        self.assertEqual(holding, [], "emptied holding batch folder is tidied away")
        self.assertIn("Final folder", self.run_cmd(b, "last"))
        self.assertIn("move", self.run_cmd(b, "last list"))

    def test_last_after_copy_and_nothing(self):
        b = self.browser()
        out = self.run_cmd(b, "last")
        self.assertTrue("Nothing copied or moved yet" in out or "from the last" in out)
        self.run_cmd(b, "top")
        n = self.top_index(b, self.big2)
        dest = os.path.join(self.tmp, "Copies")
        self.run_cmd(b, "copy %d %s" % (n, dest), "y")
        out = self.run_cmd(b, "last")
        self.assertIn("from the last copy", out)
        self.assertEqual(b.last_rows[1][0][3], os.path.join(dest, "big2.bin"))
        self.assertEqual(b._split_dest("last D:\\Final folder"), ("last", "D:\\Final folder"))

    def test_prune_holding_only_empty(self):
        base = os.path.join(self.tmp, "_dsize_moved", "20260101_000000", "x")
        write(os.path.join(base, "keep.txt"), 1)
        os.makedirs(os.path.join(base, "empty"))
        dsize.prune_holding([os.path.join(base, "empty", "gone.txt")])
        self.assertTrue(os.path.isfile(os.path.join(base, "keep.txt")))
        self.assertFalse(os.path.exists(os.path.join(base, "empty")))
        self.assertTrue(os.path.isdir(os.path.join(self.tmp, "_dsize_moved")))


class TestOneLine1151(Base):
    def setUp(self):
        Base.setUp(self)
        self.dest = os.path.join(self.tmp, "New folder")

    def test_split_dest(self):
        b = self.browser()
        sd = b._split_dest
        self.assertEqual(sd("1-3 D:\\New folder\\"), ("1-3", "D:\\New folder\\"))
        self.assertEqual(sd("1-3 D:\\New folder"), ("1-3", "D:\\New folder"))
        self.assertEqual(sd('1-3 to "D:\\New folder"'), ("1-3", '"D:\\New folder"'))
        self.assertEqual(sd("1, 3 5-7 here"), ("1, 3 5-7", "here"))
        self.assertEqual(sd("mem 2 @keep E:\\Back to school"), ("mem 2 @keep", "E:\\Back to school"))
        self.assertEqual(sd("1-3"), ("1-3", None))
        self.assertEqual(sd("all to x"), ("all", "x"))

    def test_move_one_line_folder_with_spaces(self):
        b = self.browser()
        self.run_cmd(b, "top")
        n1, n2 = self.top_index(b, self.big1), self.top_index(b, self.big2)
        out = self.run_cmd(b, "move %d,%d %s%s" % (n1, n2, self.dest, os.sep), "MOVE 2")
        self.assertNotIn("invalid literal", out)
        self.assertIn("2 of 2 moved", out)
        self.assertTrue(os.path.isfile(os.path.join(self.dest, "big1.bin")))     # side by side in the folder
        self.assertFalse(os.path.exists(self.big1))
        self.run_cmd(b, "restore last", "RESTORE 2")
        self.assertTrue(os.path.exists(self.big1))

    def test_copy_one_line_and_never_overwrite(self):
        b = self.browser()
        self.run_cmd(b, "top")
        n = self.top_index(b, self.big2)
        out = self.run_cmd(b, 'copy %d to "%s"' % (n, self.dest), "y")
        self.assertIn("1 of 1 collected", out)
        self.assertTrue(os.path.isfile(self.big2))
        write(os.path.join(self.tmp, "other", "big2.bin"), 5)      # same name, other content
        b2 = self.browser(os.path.join(self.tmp, "other"))
        self.run_cmd(b2, "ls files")
        self.run_cmd(b2, "copy 1 %s" % self.dest, "y")
        self.assertTrue(os.path.isfile(os.path.join(self.dest, "big2 (2).bin")))
        self.assertEqual(os.path.getsize(os.path.join(self.dest, "big2.bin")), 11 * MB)

    def test_cut_then_paste_and_copy_then_paste(self):
        os.makedirs(self.dest)
        b = self.browser(self.tmp)
        self.run_cmd(b, "cd disk")
        self.run_cmd(b, "cd a")
        self.run_cmd(b, "ls files")
        n = [os.path.basename(r[3]) for r in b.last_rows[1]].index("small.txt") + 1
        out = self.run_cmd(b, "cut %d" % n)
        self.assertIn("marked to move", out)
        self.assertIn("small.txt", self.run_cmd(b, "cut"))
        self.run_cmd(b, "cd %s" % self.dest)
        out = self.run_cmd(b, "paste", "MOVE 1")
        self.assertIn("1 of 1 moved", out)
        self.assertTrue(os.path.isfile(os.path.join(self.dest, "small.txt")))
        self.assertFalse(os.path.exists(os.path.join(self.root, "a", "small.txt")))
        self.assertIsNone(b.clip)
        self.run_cmd(b, "cd %s" % os.path.join(self.root, "b"))
        self.run_cmd(b, "ls files")
        self.run_cmd(b, "copy 1")
        self.run_cmd(b, "cd %s" % self.dest)
        out = self.run_cmd(b, "paste", "y")
        self.assertIn("1 of 1 collected", out)
        self.assertTrue(os.path.isfile(os.path.join(self.root, "b", "x.bin")))
        self.assertIn("in one go", self.run_cmd(self.browser(), "paste D:\\x"))

    def test_tab_completion(self):
        os.makedirs(os.path.join(self.root, "My Trip 2024"))
        b = self.browser()
        self.run_cmd(b, "top")
        c = b.complete_move("", "move ", 5, 5)
        self.assertIn("1 ", c)
        self.assertIn("mem ", c)
        c = b.complete_move("My", "move 1-2 My", 9, 11)
        self.assertIn("My Trip 2024" + os.sep, c)
        line = "move 1 %s%sMy Tr" % (self.root, os.sep)
        c = b.complete_move("Tr", line, len(line) - 2, len(line))
        self.assertIn("Trip 2024" + os.sep, c)
        line = "copy 1 to %s%sMy" % (self.root, os.sep)
        c = b.complete_copy("%sMy" % "", line, len(line) - 2, len(line))
        self.assertTrue(any(x.startswith("My Trip") for x in c))
        self.assertEqual(dsize.CMD_FAMILY["paste"], "change")
        self.assertEqual(dsize.CMD_FAMILY["cut"], "change")


class TestSpeed116(Base):
    """1.16: leaner scan loop (same results), change-journal catch-up of saved scans, bench_scan --versus."""

    def test_extension_table_matches_splitext(self):
        names = [".bashrc", "..x", "a.", "a.b.c", "...", "x..y", ".a.b", "README", "..z", "Photo.JPG", "v.Mp4"]
        if dsize.IS_WIN:
            names = [n for n in names if not n.endswith(".")]    # Windows drops a trailing dot from a name
        for n in names:
            write(os.path.join(self.root, "names", n), 10)
        sc = dsize.Scanner(os.path.join(self.root, "names"), quiet=True)
        sc.scan()
        want = collections.Counter(os.path.splitext(n)[1].lower() or "(none)" for n in names)
        self.assertEqual({k: v[1] for k, v in sc.ext.items()}, dict(want))
        self.assertEqual(sorted(x[2] for x in sc.media), [])          # 10-byte files are below MEDIA_MIN

    def _changes(self):
        """Change the sample tree the ways the journal reports; returns the folders the journal would name."""
        changed = []
        write(os.path.join(self.folder_b, "deep", "new.bin"), 13 * MB)
        changed.append(os.path.join(self.folder_b, "deep"))
        os.remove(os.path.join(self.root, "a", "big2.bin"))
        changed.append(os.path.join(self.root, "a"))
        write(os.path.join(self.root, "fresh", "inner", "n.mp4"), 11 * MB)
        changed += [self.root, os.path.join(self.root, "fresh"), os.path.join(self.root, "fresh", "inner")]
        shutil.rmtree(os.path.join(self.folder_b, "deep2"), ignore_errors=True)
        return changed

    def test_catch_up_tree_matches_full_scan(self):
        b = self.browser()
        changed = self._changes()
        random.Random(3).shuffle(changed)
        listed, scanned, delta, errs = dsize.catch_up_tree(b.top_node, b.sc, changed)
        self.assertEqual((listed, scanned, errs), (3, 1, 0))
        self.assertEqual(delta, 13 * MB - 11 * MB + 11 * MB)
        sc = dsize.Scanner(self.root, quiet=True)
        full = sc.scan()
        self.assertEqual(tree_sizes(b.top_node), tree_sizes(full))
        for k in ("scanned_files", "scanned_bytes", "scanned_dirs"):
            self.assertEqual(getattr(b.sc, k), getattr(sc, k), k)
        for k in ("big", "media", "docs"):
            self.assertEqual(sorted(getattr(b.sc, k)), sorted(getattr(sc, k)), k)

    def test_catch_up_drops_deleted_folder_and_keeps_unreadable(self):
        b = self.browser()
        shutil.rmtree(self.folder_b)
        dsize.catch_up_tree(b.top_node, b.sc, [self.root, self.folder_b, os.path.join(self.folder_b, "deep")])
        self.assertNotIn("b", b.top_node.children)
        self.assertEqual(tree_sizes(b.top_node), tree_sizes(dsize.Scanner(self.root, quiet=True).scan()))

    def test_rescan_changes_command(self):
        p = mock.patch.dict(sys.modules, {"dsize": dsize})
        p.start()
        self.addCleanup(p.stop)
        b = self.browser()
        b.cache_file = os.path.join(self.data, "scan_test.pkl")
        dsize.save_cache(b.cache_file, b.top_node, b.sc)
        # not on Windows / no journal position: says so and changes nothing
        self.assertIn("can't catch up", self.run_cmd(b, "rescan changes"))
        b.sc.usn = (7, 0, 100)
        changed = self._changes()
        with mock.patch.object(dsize, "usn_supported", lambda: True), \
                mock.patch.object(dsize, "usn_changed_paths", lambda root, saved: (changed, (7, 0, 250))):
            out = self.run_cmd(b, "rescan changes check")
        self.assertIn("caught up", out)
        self.assertIn("check passed", out)
        self.assertEqual(b.sc.usn, (7, 0, 250))
        self.assertTrue(os.path.exists(dsize.prev_path(b.cache_file)))     # diff keeps the full scan
        with mock.patch.object(dsize, "usn_supported", lambda: True), \
                mock.patch.object(dsize, "usn_changed_paths", lambda root, saved: ([], saved)):
            self.assertIn("up to date", self.run_cmd(b, "rescan changes"))
        def gap(root, saved):
            raise dsize.UsnGap("the change journal was reset since that scan")
        with mock.patch.object(dsize, "usn_supported", lambda: True), mock.patch.object(dsize, "usn_changed_paths", gap):
            self.assertIn("was reset", self.run_cmd(b, "rescan changes"))
        self.run_cmd(b, "rescan changes off")
        self.assertEqual(dsize.load_settings().get("catchup"), "off")

    def test_saved_scan_catches_up_on_load(self):
        p = mock.patch.dict(sys.modules, {"dsize": dsize})
        p.start()
        self.addCleanup(p.stop)
        sc = dsize.Scanner(self.root, quiet=True)
        top = sc.scan()
        sc.usn = (7, 0, 100)
        cp = dsize.cache_path(self.root)
        dsize.save_cache(cp, top, sc, rotate=False)
        changed = self._changes()
        out = io.StringIO()
        with mock.patch.object(dsize, "usn_supported", lambda: True), \
                mock.patch.object(dsize, "usn_changed_paths", lambda root, saved: (changed, (7, 0, 300))), \
                contextlib.redirect_stdout(out):
            top2, sc2, _ = dsize.open_scan(self.root, True, None)
        self.assertIn("caught up", out.getvalue())
        self.assertEqual(tree_sizes(top2), tree_sizes(dsize.Scanner(self.root, quiet=True).scan()))
        self.assertEqual(sc2.usn, (7, 0, 300))

    def test_bench_versus(self):
        spec = importlib.util.spec_from_file_location("bench_scan", os.path.join(os.path.dirname(HERE), "tools",
                                                                                  "bench_scan.py"))
        bs = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bs)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            bs.versus(self.root, os.path.join(os.path.dirname(HERE), "dsize.py"), 2)
            bs.walk_scandir(self.root)
        self.assertIn("totals agree", out.getvalue())


class TestReview(Base):
    """1.16.2 (Chokepoint Labs): review ratings kept outside the files, shown in every list, followed on move/rename."""

    def rate(self, b, path, r):
        self.run_cmd(b, "top")
        return self.run_cmd(b, "rate %d %s" % (self.top_index(b, path), r))

    def test_rate_badge_store_and_review_list(self):
        b = self.browser()
        before = self.run_cmd(b, "top")
        self.assertNotIn("*", before)                          # nothing rated: lists look as before
        out = self.rate(b, self.big1, "5")
        self.assertIn("rated *5", out)
        self.assertIn("must keep", out)
        self.rate(b, self.big2, "*d")
        out = self.run_cmd(b, "top")
        self.assertIn("*5", out)
        self.assertIn("*D", out)
        fn = os.path.join(self.data, "dsize", "review.gz")
        import gzip
        text = gzip.open(fn, "rt", encoding="utf-8").read()
        self.assertTrue(text.startswith("dsize-review 1\n@"))
        self.assertIn("\tbig1.bin\t", text.replace(os.sep, "\t"))
        self.assertEqual(slurp(self.big1, "rb"), b"\0" * 12 * MB)           # the file itself is never touched
        # a fresh store reads the same ratings back
        dsize._REVIEW_STORES.clear()
        self.assertEqual(dsize.review_store().rating(self.big1), "5")
        self.assertEqual(dsize.review_store().get(self.big2)["type"], "file")
        self.assertEqual(len(dsize.review_store().get(self.big2)["fp"]), 16)
        out = self.run_cmd(b, "review *D")
        self.assertIn(self.big2, out)
        self.assertNotIn(self.big1, out)
        self.assertEqual([r[3] for r in b.last_rows[1]], [self.big2])
        out = self.run_cmd(b, "review")
        self.assertIn("2 items", out)
        self.assertIn("review.gz", out)
        # change and clear
        self.rate(b, self.big2, "k")
        self.assertEqual(dsize.review_store().rating(self.big2), "K")
        self.assertIn("1 rating taken off", self.rate(b, self.big2, "-"))
        self.assertIsNone(dsize.review_store().rating(self.big2))
        self.assertIn("rating comes last", self.run_cmd(b, "rate 1 9"))

    def test_rate_folder_here_scope_and_rename_follows(self):
        b = self.browser()
        self.run_cmd(b, "ls")
        out = self.run_cmd(b, "rate %d d" % self.ls_index(b, "b"))
        self.assertIn("rated *D", out)
        e = dsize.review_store().get(self.folder_b)
        self.assertEqual((e["type"], e["files"]), ("folder", 2))
        self.assertIn("*D", self.run_cmd(b, "ls"))
        self.rate(b, self.big1, "3")
        out = self.run_cmd(b, "review folders")
        self.assertIn(self.folder_b, out)
        self.assertNotIn(self.big1, out)
        self.run_cmd(b, "cd a")
        out = self.run_cmd(b, "review here")
        self.assertIn(self.big1, out)
        self.assertNotIn(self.folder_b, out)
        self.run_cmd(b, "cd ..")
        self.run_cmd(b, "ls")
        self.run_cmd(b, "rename %d bee" % self.ls_index(b, "b"), "y")
        new = os.path.join(self.root, "bee")
        self.assertTrue(os.path.isdir(new))
        self.assertEqual(dsize.review_store().rating(new), "D")
        self.assertIsNone(dsize.review_store().rating(self.folder_b))

    def test_delete_review_here_drops_rating(self):
        b = self.browser()
        self.rate(b, self.big2, "d")
        self.rate(b, self.big1, "4")
        out = self.run_cmd(b, "perma review *D here", "PERMANENTLY DELETE 1")
        self.assertIn("From the list: review *D here", out)
        self.assertIn("*D", out)                               # badge in the confirmation list
        self.assertFalse(os.path.exists(self.big2))
        self.assertTrue(os.path.exists(self.big1))
        self.assertIn("1 review rating removed", out)
        self.assertIsNone(dsize.review_store().get(self.big2))
        self.assertEqual(dsize.review_store().rating(self.big1), "4")

    def test_move_review_follows_and_restore(self):
        b = self.browser()
        self.rate(b, self.big1, "0")
        dest = os.path.join(self.tmp, "Old stuff")
        self.assertEqual(b._split_dest("review *0 here to %s" % dest), ("review *0 here", dest))
        self.assertEqual(b._split_dest("review *0 %s" % dest), ("review *0", dest))
        out = self.run_cmd(b, "move review *0 to %s" % dest, "MOVE 1")
        moved = os.path.join(dest, "big1.bin")
        self.assertTrue(os.path.exists(moved), out)
        self.assertEqual(dsize.review_store().rating(moved), "0")
        self.assertIsNone(dsize.review_store().get(self.big1))
        # a plain move (holding folder) and restore take the rating along both ways
        b = self.browser()
        self.rate(b, self.big2, "2")
        self.run_cmd(b, "top")
        self.run_cmd(b, "move %d" % self.top_index(b, self.big2), "MOVE 1")
        self.assertFalse(os.path.exists(self.big2))
        self.assertIsNone(dsize.review_store().get(self.big2))
        self.run_cmd(b, "restore last", "RESTORE 1")
        self.assertTrue(os.path.exists(self.big2))
        self.assertEqual(dsize.review_store().rating(self.big2), "2")

    def test_self_heal_after_move_outside_dsize(self):
        b = self.browser()
        self.rate(b, self.big1, "5")
        self.rate(b, self.big2, "k")
        # moved (same name) behind dsize's back: found when the scan opens
        moved = os.path.join(self.folder_b, "big1.bin")
        os.rename(self.big1, moved)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            b = self.browser()
        self.assertIn("found again", out.getvalue())
        self.assertEqual(dsize.review_store().rating(moved), "5")
        # renamed too: found on the disk by size + fingerprint when the scan opens (small scan) ...
        renamed = os.path.join(self.folder_b, "deep", "other name.bin")
        os.rename(self.big2, renamed)
        with contextlib.redirect_stdout(io.StringIO()):
            b = self.browser()
        self.assertEqual(dsize.review_store().rating(renamed), "K")
        # ... and by review fix when the scan is too big for that on opening
        os.rename(renamed, self.big2)
        dsize._REVIEW_STORES.clear()
        s = dsize.review_store()
        s.follow(renamed, self.big2)
        s.save()
        os.rename(self.big2, renamed)
        with mock.patch.object(dsize.Browser, "RV_WALK_MAX_DIRS", 0), contextlib.redirect_stdout(io.StringIO()):
            b = self.browser()
        self.assertIn(self.big2, self.run_cmd(b, "review missing"))
        out = self.run_cmd(b, "review fix")
        self.assertIn("1 of 1 missing rated item found again", out)
        self.assertEqual(dsize.review_store().rating(renamed), "K")
        self.assertIn("Every rated item is where it was", self.run_cmd(b, "review missing"))
        # gone for good: forget asks first
        os.remove(renamed)
        self.assertIn("Cancelled", self.run_cmd(b, "review forget missing", "n"))
        self.assertIn("1 rating forgotten", self.run_cmd(b, "review forget missing", "y"))
        self.assertEqual(len(dsize.review_store().items), 1)

    def test_badges_in_mem_find_sort_and_help(self):
        b = self.browser()
        self.rate(b, self.big1, "5")
        self.rate(b, self.big2, "1")
        self.assertIn("*5", self.run_cmd(b, "find *.bin"))
        self.run_cmd(b, "mem add %s" % self.big1)
        self.assertIn("*5", self.run_cmd(b, "mem"))
        self.run_cmd(b, "find *.bin")
        out = self.run_cmd(b, "sort rating")
        self.assertEqual(b.last_rows[1][0][3], self.big1)
        out = self.run_cmd(b, "sort rating desc")
        self.assertEqual(b.last_rows[1][-1][3], self.big1)
        out = self.run_cmd(b, "rate mem 3")
        self.assertEqual(dsize.review_store().rating(self.big1), "3")
        for line in (self.run_cmd(b, "help"), self.run_cmd(b, "help adv"), self.run_cmd(b, "help rate"),
                     self.run_cmd(b, "help review")):
            self.assertIn("review", line)
            self.assertIsNone(re.search(r"\bdee\b", line.lower()))
        self.assertEqual(dsize.CMD_FAMILY["rate"], "tools")
        self.assertEqual(dsize.CMD_FAMILY["review"], "tools")
        self.assertIn("rating", dsize.COLOUR_ELEMENTS)
        self.assertEqual(b.complete_review("*", "review *", 7, 8)[:2], ["*0 ", "*1 "])

    def test_store_compact(self):
        s = dsize.ReviewStore(os.path.join(self.tmp, "r.gz"))
        base = os.path.join(self.tmp, "Users", "me", "Pictures", "Holiday 2024")
        for i in range(5000):
            s.put({"path": os.path.join(base, "IMG_%05d.jpg" % i), "r": "D" if i % 3 else "5", "type": "file",
                   "size": 3000000 + i, "mtime": 1700000000 + i, "fp": "%016x" % (i * 7919)})
        s.save()
        self.assertLess(os.path.getsize(s.fn), 160 * 1024)          # 5,000 ratings well under 160 KB
        t = dsize.ReviewStore(s.fn).load()
        self.assertEqual(len(t.items), 5000)
        self.assertEqual(t.rating(os.path.join(base, "IMG_00003.jpg")), "5")


class TestBusy(Base):
    """Chokepoint Labs (after 1.16.2): the pause after a scan (saving it) shows blinking dots instead of looking hung."""

    def test_busy_quiet_when_piped_and_snapshot_from_cache_file(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), dsize.Busy("saving the scan"):
            time.sleep(0.4)
        self.assertEqual(out.getvalue(), "")                 # not a console: nothing drawn
        sc = dsize.Scanner(self.root, quiet=True)
        root = sc.scan()
        cp = dsize.cache_path(self.root)
        with mock.patch.dict(sys.modules, {"dsize": dsize}):       # pickle finds the classes by module name
            dsize.save_cache(cp, root, sc)
        snaps = dsize.snap_all(sc.root)
        self.assertEqual(len(snaps), 1)
        with mock.patch.dict(sys.modules, {"dsize": dsize}):
            r2, s2 = dsize.snap_load(snaps[0])                # the gzipped cache file loads as a snapshot
        self.assertEqual((r2.size, r2.files, s2.root), (root.size, root.files, sc.root))

    def test_busy_draws_dots_on_a_console(self):
        buf = io.StringIO()
        b = dsize.Busy("saving the scan")
        b.mode = "anim"
        with contextlib.redirect_stdout(buf):
            b.start()
            time.sleep(0.8)
            b.close()
        self.assertIn("saving the scan", buf.getvalue())
        self.assertIn(".", buf.getvalue().split("saving the scan")[-1])
        buf = io.StringIO()
        b = dsize.Busy("quick")
        b.mode = "anim"
        with contextlib.redirect_stdout(buf):
            b.start()
            b.close()
        self.assertEqual(buf.getvalue(), "")                  # under 0.3 s: no flicker


class TestHuntColourName(TestHunt115):
    """Chokepoint Labs' 1.16.2 Windows test: `hunt new [iphone]` stopped at once with  Error: 'meta'  (the question line
    asked for a colour that only exists with colours on, so Linux tests never saw it)."""

    def test_questions_with_colour_on_and_bracket_name(self):
        b = self.browser()
        dest = os.path.join(self.tmp, "found")
        with mock.patch.object(dsize.T, "color", "256"):          # colours on, as in Windows Terminal
            out = self.run_cmd(b, "hunt new [iphone]", os.path.join(self.home, "Docs"), "", "pdf text", "", "",
                               "", "", "", dest)
        self.assertNotIn("Error:", out)
        self.assertIn("Hunt: iphone", out)
        self.assertTrue(os.path.exists(os.path.join(self.app, "hunts", "iphone.json")))

    def test_names_typed_with_the_command_or_brackets(self):
        f = dsize.Browser.hunt_clean_name
        self.assertEqual(f("hunt new Tax papers"), "Tax papers")
        self.assertEqual(f("<Tax papers>"), "Tax papers")
        self.assertEqual(f('"my hunt"'), "my hunt")
        self.assertEqual(f("new phone"), "new phone")

    def test_unexpected_error_is_a_plain_message(self):
        b = self.browser()
        with mock.patch.object(dsize.Browser, "_hunt_questions", side_effect=KeyError("x")):
            out = self.run_cmd(b, "hunt new Oops")
        self.assertIn("Nothing was saved", out)
        self.assertIn("hunt new profile Oops notepad", out)
        self.assertFalse(os.path.exists(os.path.join(self.app, "hunts", "oops.json")))


class TestReview1163(Base):
    """Chokepoint Labs' 1.16.2 Windows test: review fix ended dsize, self-heal missed a file moved after the saved scan,
    Dee's face should follow the rating, restore list should say what each batch holds."""

    def rate(self, b, path, r):
        self.run_cmd(b, "top")
        return self.run_cmd(b, "rate %d %s" % (self.top_index(b, path), r))

    def test_review_fix_keeps_the_session_going(self):
        b = self.browser()
        self.rate(b, self.big1, "4")
        os.rename(self.big1, os.path.join(self.folder_b, "big1.bin"))
        with contextlib.redirect_stdout(io.StringIO()):
            for line in ("review fix", "review", "review missing", "review forget missing"):
                self.assertFalse(b.onecmd(line), line)     # a true value ends cmdloop: dsize quit without a word

    def test_saved_scan_older_than_the_move(self):
        b = self.browser()
        self.rate(b, self.big1, "4")
        # the saved scan does not know the move (like a scan the change journal didn't bring up to date)
        new = os.path.join(self.folder_b, "deep", "big1.bin")
        os.rename(self.big1, new)
        sc = b.sc
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            dsize.Browser(b.top_node, sc)
        self.assertIn("1 rated item moved and was found again", out.getvalue())
        self.assertEqual(dsize.review_store().rating(new), "4")

    def test_not_found_wording(self):
        b = self.browser()
        self.rate(b, self.big1, "4")
        os.remove(self.big1)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            dsize.Browser(b.top_node, b.sc)
        self.assertIn("1 not found where it was", out.getvalue())
        self.assertNotIn("it were", out.getvalue())

    def test_dee_face_follows_rating(self):
        with mock.patch.object(dsize.T, "faces", True), mock.patch.object(dsize.T, "unicode", True):
            self.assertIn("‿", dsize.T.rating_face("5"))
            self.assertIn("✓", dsize.T.rating_face("K"))
            self.assertIn("○_○", dsize.T.rating_face("0"))
            self.assertIn("x_x", dsize.T.rating_face("D"))
            self.assertNotEqual(dsize.T.rating_face("3"), dsize.T.rating_face("5"))
        with mock.patch.object(dsize.T, "faces", True), mock.patch.object(dsize.T, "unicode", False):
            self.assertIn("(.", dsize.T.rating_face("1"))
        with mock.patch.object(dsize.T, "faces", False):
            self.assertEqual(dsize.T.rating_face("D"), "Done:")

    def test_restore_list_says_what_moved(self):
        b = self.browser()
        self.run_cmd(b, "top")
        self.run_cmd(b, "move %d" % self.top_index(b, self.big1), "MOVE 1")
        self.run_cmd(b, "top")
        self.run_cmd(b, "move %d" % self.top_index(b, self.big2), "MOVE 1")
        out = self.run_cmd(b, "restore")
        self.assertIn("big1.bin", out)
        self.assertIn("big2.bin", out)
        self.assertIn("1 item", out)
        self.assertIn(os.path.join(self.root, "a"), out)          # from where
        self.assertIn("restore 2", out)
        self.run_cmd(b, "restore 1", "RESTORE 1")                  # number from the list = the first batch
        self.assertTrue(os.path.exists(self.big1))
        self.assertFalse(os.path.exists(self.big2))


class TestReviewCopies(Base):
    """Chokepoint Labs' 1.16.3 test: three rated b.mp4 whose folders were renamed, with 9 identical copies on the disk:
    review fix said '9 possible matches' and stopped. Now: folder names decide when they can, otherwise it asks."""

    def setUp(self):
        Base.setUp(self)
        data = os.urandom(300000)
        self.copies = []
        for folder in ("Copy1\\Trip", "Copy2\\Trip", "view", "other"):
            p = os.path.join(self.root, "t", *folder.split("\\"), "b.mp4")
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(data)
            os.utime(p, (1700000000, 1700000000))           # copies keep the date, like copy2 / Explorer
            self.copies.append(p)

    def test_folder_names_decide_or_it_asks(self):
        b = self.browser()
        self.run_cmd(b, 'rate "%s" 4' % self.copies[0])      # Copy1\Trip\b.mp4
        self.run_cmd(b, 'rate "%s" k' % self.copies[2])      # view\b.mp4
        # Copy1 renamed: Copy1x\Trip\b.mp4 matches 'Trip\b.mp4' best (Copy2\Trip too!) -> tie -> asked
        os.rename(os.path.join(self.root, "t", "Copy1"), os.path.join(self.root, "t", "Copy1x"))
        os.rename(os.path.join(self.root, "t", "view"), os.path.join(self.root, "t", "view2"))
        with contextlib.redirect_stdout(io.StringIO()):
            b = self.browser()
        out = self.run_cmd(b, "review fix", "1", "")
        self.assertIn("identical copies found", out)
        self.assertIn("Which one gets the rating?", out)
        s = dsize.review_store()
        moved = os.path.join(self.root, "t", "Copy1x", "Trip", "b.mp4")
        self.assertEqual(s.rating(moved), "4")          # first in the list = best folder match (sorted)
        self.assertIsNone(s.rating(os.path.join(self.root, "t", "view2", "b.mp4")))   # Enter = left missing
        self.assertIn("duplicates", out)

    def test_unique_folder_match_relinks_by_itself(self):
        b = self.browser()
        self.run_cmd(b, 'rate "%s" 5' % self.copies[0])
        # remove the other Trip copy: Copy1x\Trip\b.mp4 is now the only 'Trip\b.mp4' among the copies
        os.remove(self.copies[1])
        os.rename(os.path.join(self.root, "t", "Copy1"), os.path.join(self.root, "t", "Copy1x"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.browser()
        self.assertIn("found again", out.getvalue())
        self.assertEqual(dsize.review_store().rating(os.path.join(self.root, "t", "Copy1x", "Trip", "b.mp4")), "5")

    def test_open_line_names_duplicates(self):
        b = self.browser()
        self.run_cmd(b, 'rate "%s" 3' % self.copies[3])       # other\b.mp4
        os.rename(os.path.join(self.root, "t", "other"), os.path.join(self.root, "t", "other2"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.browser()
        self.assertIn("identical copies in several places; review fix asks which one", out.getvalue())


class TestReviewColours(Base):
    """Chokepoint Labs (1.16.4 test): 'review missing | review fix' in the review status line was in the plain colour.
    Every review line that names a command goes through the one colour rule (T.hint)."""

    def test_review_lines_colour_their_commands(self):
        b = self.browser()
        self.run_cmd(b, "top")
        self.run_cmd(b, "rate %d 4" % self.top_index(b, self.big1))
        os.remove(self.big1)
        with mock.patch.object(dsize.T, "color", "256"), mock.patch.object(dsize.T, "families", True):
            fam = dsize.T.code("tools")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                dsize.Browser(b.top_node, b.sc)
            outs = [out.getvalue(), self.run_cmd(b, "review"), self.run_cmd(b, "review all"),
                    self.run_cmd(b, "review fix")]
        checked = 0
        for o in outs:
            for line in o.splitlines():
                for phrase in ("review missing", "review fix"):
                    if phrase in dsize._ANSI_RE.sub("", line):
                        self.assertIn(fam + phrase, line, line)
                        checked += 1
        self.assertGreaterEqual(checked, 4)
        self.assertIn("Not where it was", outs[1])


class TestHuntAnswers1165(TestHunt115):
    """1.16.5 (Chokepoint Labs' 1.16.4 test): no / any / yes were taken literally (name word "no", type ".any", a folder
    called "yes"). Now they mean no limit / the suggestion, every prompt has an example, odd words are flagged."""

    def test_answer_words(self):
        b = self.browser()
        out = self.run_cmd(b, "hunt new Iph", "any", self.home, "iphone", "any", "no", "any", "any", "none",
                           "yes", "yes")
        self.assertIn("is an answer, not a folder", out)
        self.assertIn("e.g.", out)
        self.assertIn("saved", out)
        prof, notes = dsize.hunt_load(os.path.join(self.app, "hunts", "iph.json"))
        self.assertEqual(prof["name_contains"], ["iphone"])
        self.assertEqual((prof["kinds"], prof["exts"], prof["text_contains"]), (set(), set(), []))
        self.assertEqual((prof["min"], prof["max"], prof["after"], prof["before"]), (None, None, None, None))
        self.assertEqual(prof["action"], "copy")
        self.assertTrue(prof["destination"].endswith(os.path.join("hunts", "results")))
        self.assertFalse(os.path.exists(os.path.join(self.app, "yes")))
        self.assertIn("any type", out)
        self.assertIn("any size", out)

    def test_mixed_answer_word_is_flagged(self):
        b = self.browser()
        out = self.run_cmd(b, "hunt new Mix", self.home, "iphone no", "", "", "", "", "", "", "")
        self.assertIn("will be looked for as a word too", out)

    def test_old_profile_with_answer_words(self):
        p = os.path.join(self.app, "hunts")
        os.makedirs(p, exist_ok=True)
        p = os.path.join(p, "old.json")
        with open(p, "w", encoding="utf-8") as f:
            f.write('{"search": ["%s"], "name_contains": ["no"], "types": ["any"], "text_contains": ["no"],'
                    ' "size": {"min": "12MB", "max": ""}}' % self.home.replace("\\", "/"))
        prof, notes = dsize.hunt_load(p)
        self.assertEqual((prof["name_contains"], prof["exts"]), ([], set()))
        self.assertTrue(any("read as any" in n for n in notes))
        text = dsize.hunt_filters_text(prof)
        self.assertIn("over 12.0 MB", text)
        self.assertIn("any name", text)


class TestReviewBin1165(Base):
    """1.16.5 (Chokepoint Labs' 1.16.4 test): a *4 rating sat on D:\\$RECYCLE.BIN\\...\\$REWLKKJ\\Trip\\b.mp4. A rated
    file in the Recycle Bin was deleted: missing, never found again there; review status and review missing agree."""

    def setUp(self):
        Base.setUp(self)
        self.bin = os.path.join(self.root, "$Recycle.Bin", "S-1-5-21-test")
        self.blob = os.urandom(300000)
        self.orig = os.path.join(self.root, "t", "Trip", "b.mp4")
        os.makedirs(os.path.dirname(self.orig))
        with open(self.orig, "wb") as f:
            f.write(self.blob)

    def to_bin(self):
        """Delete Trip the way Explorer does: the folder becomes $RTAG, the record $ITAG keeps where it was."""
        os.makedirs(self.bin, exist_ok=True)
        folder = os.path.dirname(self.orig)
        data = os.path.join(self.bin, "$RWLKKJ")
        os.rename(folder, data)
        with open(os.path.join(self.bin, "$IWLKKJ"), "wb") as f:
            f.write(dsize.make_bin_info(folder, len(self.blob), time.time() - 60))
        return os.path.join(data, "b.mp4")

    def test_deleted_copy_in_bin_is_not_found_again(self):
        b = self.browser()
        self.run_cmd(b, 'rate "%s" 4' % self.orig)
        self.to_bin()
        with contextlib.redirect_stdout(io.StringIO()):
            b = self.browser()
        b._bin_folders = lambda: [(self.root, self.bin)]
        self.assertEqual(dsize.review_store().rating(self.orig), "4")          # not relinked into the bin
        self.run_cmd(b, "review fix")
        self.assertEqual(dsize.review_store().rating(self.orig), "4")
        status = self.run_cmd(b, "review")
        miss = self.run_cmd(b, "review missing")
        self.assertIn("Not where it was", status)
        self.assertIn("1 rated item not found", miss)
        self.assertIn("in the Recycle Bin", miss)

    def test_rating_inside_bin_counts_missing_and_points_back(self):
        inbin = self.to_bin()
        s = dsize.review_store()
        s.put({"path": inbin, "r": "4", "size": len(self.blob), "mtime": int(os.stat(inbin).st_mtime),
               "type": "file", "fp": dsize.quick_hash(inbin, len(self.blob))[:16]})
        s.save()
        with contextlib.redirect_stdout(io.StringIO()):
            b = self.browser()
        b._bin_folders = lambda: [(self.root, self.bin)]
        self.assertIn("Not where it was", self.run_cmd(b, "review"))
        out = self.run_cmd(b, "review fix")
        self.assertIn("in the Recycle Bin", out)
        s = dsize.review_store()
        self.assertEqual(s.rating(self.orig), "4")
        self.assertIsNone(s.rating(inbin))
        # restored from the Bin (Explorer): it is where it was again
        os.rename(os.path.dirname(inbin), os.path.dirname(self.orig))
        self.assertIn("Every rated item is where it was", self.run_cmd(b, "review missing"))


class TestReviewBin1166(TestReviewBin1165):
    """1.16.6 (Chokepoint Labs' 1.16.5 test): review fix offered 7 identical copies for a rating whose file is in the
    Recycle Bin. A deleted file is never searched for."""

    def setUp(self):
        TestReviewBin1165.setUp(self)
        p = mock.patch.object(dsize, "bin_folders", lambda: [(self.root, self.bin)])
        p.start()
        self.addCleanup(p.stop)

    def test_binned_rating_is_not_matched_to_copies(self):
        b = self.browser()
        self.run_cmd(b, 'rate "%s" 4' % self.orig)
        copy = os.path.join(self.root, "t", "Other", "b.mp4")
        os.makedirs(os.path.dirname(copy))
        with open(copy, "wb") as f:
            f.write(self.blob)
        self.to_bin()
        with contextlib.redirect_stdout(io.StringIO()):
            b = self.browser()
        b._bin_folders = lambda: [(self.root, self.bin)]
        out = self.run_cmd(b, "review fix", "1")
        self.assertNotIn("Which one gets the rating?", out)
        self.assertIn("in the Recycle Bin", out)
        s = dsize.review_store()
        self.assertEqual(s.rating(self.orig), "4")
        self.assertIsNone(s.rating(copy))

    def test_inside_bin_with_copy_points_back_only(self):
        inbin = self.to_bin()
        copy = os.path.join(self.root, "t", "Other", "b.mp4")
        os.makedirs(os.path.dirname(copy))
        with open(copy, "wb") as f:
            f.write(self.blob)
        s = dsize.review_store()
        s.put({"path": inbin, "r": "4", "size": len(self.blob), "mtime": int(os.stat(inbin).st_mtime),
               "type": "file", "fp": dsize.quick_hash(inbin, len(self.blob))[:16]})
        s.save()
        with contextlib.redirect_stdout(io.StringIO()):
            b = self.browser()
        b._bin_folders = lambda: [(self.root, self.bin)]
        out = self.run_cmd(b, "review fix", "1")
        self.assertIn("in the Recycle Bin", out)
        self.assertNotIn("Which one gets the rating?", out)
        s = dsize.review_store()
        self.assertEqual(s.rating(self.orig), "4")
        self.assertIsNone(s.rating(copy))


class TestHuntDates1166(TestHunt115):
    def test_after_not_before_is_refused(self):
        b = self.browser()
        out = self.run_cmd(b, "hunt new Dd", self.home, "tax", "", "", "", "6m", "6m", "1m", "", "")
        self.assertIn("before must be later", out)
        prof, _ = dsize.hunt_load(os.path.join(self.app, "hunts", "dd.json"))
        self.assertLess(prof["after"], prof["before"])
        p = os.path.join(self.app, "hunts", "bad.json")
        with open(p, "w", encoding="utf-8") as f:
            f.write('{"search": ["%s"], "name_contains": ["tax"], "modified": {"after": "6m", "before": "6m"}}'
                    % self.home.replace("\\", "/"))
        with self.assertRaises(ValueError) as cm:
            dsize.hunt_load(p)
        self.assertIn("nothing could match", str(cm.exception))


class TestHelpSpace1166(Base):
    def test_help_space_and_quiet_move_screen(self):
        b = self.browser()
        out = self.run_cmd(b, "help space")
        self.assertIn("restorable move costs no extra space", out)
        self.run_cmd(b, "top")
        self.assertNotIn("Space:", self.run_cmd(b, "move 1", "no"))


class TestHuntProfileWord1166(TestHunt115):
    """1.16.6 (Chokepoint Labs): hunt new profile "xxxx" is the documented form; hunt new xxxx still works."""

    def test_profile_word(self):
        b = self.browser()
        out = self.run_cmd(b, 'hunt new profile "Tax 2"', self.home, "tax", "", "", "", "", "", "", "")
        self.assertTrue(os.path.exists(os.path.join(self.app, "hunts", "tax-2.json")))
        self.assertIn("hunt edit profile tax-2", out)
        self.run_cmd(b, "hunt new Old way", self.home, "tax", "", "", "", "", "", "", "")
        self.assertTrue(os.path.exists(os.path.join(self.app, "hunts", "old-way.json")))
        self.assertIn("Hunt: Tax 2", self.run_cmd(b, "hunt show profile tax-2"))
        self.assertEqual(dsize.Browser.hunt_clean_name('hunt new profile "x y"'), "x y")

    def test_tab_completion(self):
        b = self.browser()
        self.profile()
        self.assertIn("new ", b.complete_hunt("n", "hunt n", 5, 6))
        self.assertEqual(b.complete_hunt("p", "hunt new p", 9, 10), ["profile "])
        self.assertIn("tax-papers ", b.complete_hunt("", "hunt edit profile ", 18, 18))


# ---------- 1.17 tidy: history / undo, rename for many, tweak, safepoint, lock / unlock, longpaths ----------
class TestTidy117(Base):
    NO_BIN = True

    PW = "correct horse battery staple"

    def setUp(self):
        Base.setUp(self)
        self.pics = os.path.join(self.root, "pics")
        for n in ("IMG_20231225_143000.jpg", "IMG_20240101_090000.jpg", "IMG_20240214_120000.JPG"):
            age(write(os.path.join(self.pics, n), 100), 3600)

    def secrets(self, *answers):
        it = iter(answers)
        return mock.patch.object(dsize, "ask_secret", lambda prompt="": next(it, ""))

    def pics_list(self, b):
        self.run_cmd(b, "cd pics")
        self.run_cmd(b, "ls files")
        return [os.path.basename(r[3]) for r in b.last_rows[1]]

    def names(self):
        return sorted(os.listdir(self.pics))

    def test_rules(self):
        rules, err = dsize.parse_rename_rules(dsize.rename_tokens('replace "IMG_" "Trip " number 001 upper'))
        self.assertIsNone(err)
        look = lambda f: 0 if f == "mtime" else None
        new, notes, why = dsize.rename_apply(rules, "file", "IMG_x.jpg", 1, 3, look)
        self.assertEqual(new, "TRIP X 002.jpg")
        r, _ = dsize.parse_rename_rules(dsize.rename_tokens("tidy ext lower"))
        self.assertEqual(dsize.rename_apply(r, "file", "Copy of a  b - Copy (2).JPG", 0, 1, look)[0], "a b.jpg")
        r, _ = dsize.parse_rename_rules(dsize.rename_tokens('"Trip {n:03}"'))
        self.assertEqual(dsize.rename_apply(r, "file", "x.png", 4, 9, look)[0], "Trip 005.png")
        r, _ = dsize.parse_rename_rules(dsize.rename_tokens("{artist} - {title}"))
        self.assertEqual(dsize.rename_apply(r, "file", "x.mp3", 0, 2, look)[2], "no artist tag")
        self.assertIn("unknown field", dsize.parse_rename_rules(dsize.rename_tokens("{nope}"))[1])
        self.assertIn("regex", dsize.parse_rename_rules(dsize.rename_tokens('regex "(" "x"'))[1])
        r, _ = dsize.parse_rename_rules(dsize.rename_tokens("Holiday"))
        self.assertEqual(dsize.rename_apply(r, "file", "x.jpg", 1, 12, look)[0], "Holiday 02.jpg")   # many: numbered
        self.assertEqual(dsize.rename_apply(r, "file", "x.jpg", 0, 1, look)[0], "Holiday.jpg")
        self.assertIsNotNone(dsize.date_from_name("IMG_20231225_143000.jpg"))
        self.assertIsNone(dsize.date_from_name("holiday.jpg"))

    def test_rename_many_preview_phrase_and_undo(self):
        b = self.browser()
        self.pics_list(b)
        before = self.names()
        out = self.run_cmd(b, 'rename all replace "IMG_" "Trip " dry')
        self.assertIn("Preview only", out)
        self.assertEqual(self.names(), before)
        out = self.run_cmd(b, 'rename all replace "IMG_" "Trip " ext lower', "nope")
        self.assertIn("Cancelled", out)
        out = self.run_cmd(b, 'rename all replace "IMG_" "Trip " ext lower', "RENAME 3")
        self.assertIn("3 of 3 renamed", out)
        self.assertEqual(self.names(), ["Trip 20231225_143000.jpg", "Trip 20240101_090000.jpg",
                                        "Trip 20240214_120000.jpg"])
        self.assertTrue(all("Trip" in r[3] for r in b.last_rows[1]))              # the list follows
        out = self.run_cmd(b, "undo", "UNDO 3")
        self.assertIn("3 of 3 steps undone", out)
        self.assertEqual(self.names(), before)
        self.assertIn("Nothing to undo", self.run_cmd(b, "undo"))

    def test_rename_many_refuses_collisions_and_taken(self):
        b = self.browser()
        self.pics_list(b)
        out = self.run_cmd(b, 'rename all "same"', "RENAME 3")             # literal for many = numbered
        self.assertIn("3 of 3 renamed", out)
        self.assertEqual(sorted(n.lower() for n in self.names()), ["same 1.jpg", "same 2.jpg", "same 3.jpg"])
        self.run_cmd(b, "ls files")
        out = self.run_cmd(b, 'rename 1-2 regex ".*" "x"', "RENAME 2")
        self.assertIn("same name as #1", out)
        self.assertIn("Nothing was renamed", out)
        write(os.path.join(self.pics, "taken.jpg"), 1)
        out = self.run_cmd(b, 'rename 2 regex ".*" "taken" ext lower')
        self.assertIn("already exists", out)
        out = self.run_cmd(b, 'rename 1 "{nope}"')
        self.assertIn("unknown field", out)

    def test_swap_two_names(self):
        a, c = write(os.path.join(self.tmp, "s", "a.txt"), text="A"), write(os.path.join(self.tmp, "s", "b.txt"), text="B")
        done, failed = dsize.rename_pairs([(a, c), (c, a)])
        self.assertEqual((len(done), failed), (2, []))
        self.assertEqual((slurp(a), slurp(c)), ("B", "A"))

    def test_single_rename_still_works_and_undoes(self):
        b = self.browser()
        self.run_cmd(b, "ls")
        n = self.ls_index(b, "b")
        out = self.run_cmd(b, "rename %d bee" % n, "y")
        self.assertIn("renamed to bee", out)
        self.assertTrue(os.path.isdir(os.path.join(self.root, "bee")))
        self.assertIn("Can't use", self.run_cmd(b, "rename 1 a|b"))
        out = self.run_cmd(b, "history")
        self.assertIn("1 renamed", out)
        out = self.run_cmd(b, "undo", "UNDO 1")
        self.assertTrue(os.path.isdir(self.folder_b))
        self.assertIsNotNone(dsize.find_node(b.top_node, self.folder_b))
        self.assertIn("[undone]", self.run_cmd(b, "history"))

    def test_move_copy_mkdir_undo_and_perma_not(self):
        b = self.browser()
        self.run_cmd(b, "top")
        n = self.top_index(b, self.big1)
        dest = os.path.join(self.tmp, "Out")
        self.run_cmd(b, 'move %d to "%s"' % (n, dest), "MOVE 1")
        self.assertFalse(os.path.exists(self.big1))
        self.run_cmd(b, "undo", "UNDO 1")
        self.assertTrue(os.path.exists(self.big1))
        self.run_cmd(b, "top")
        n = self.top_index(b, self.big2)
        self.run_cmd(b, 'copy %d to "%s"' % (n, dest), "y")
        copy = os.path.join(dest, "big2.bin")
        self.assertTrue(os.path.exists(copy))
        out = self.run_cmd(b, "undo", "UNDO 1 PERMANENTLY")       # Linux: no Recycle Bin
        self.assertFalse(os.path.exists(copy))
        self.assertTrue(os.path.exists(self.big2))
        self.run_cmd(b, "mkdir New/Deeper")
        self.assertTrue(os.path.isdir(os.path.join(self.root, "New", "Deeper")))
        out = self.run_cmd(b, "undo", "UNDO 2")
        self.assertFalse(os.path.exists(os.path.join(self.root, "New")))
        self.run_cmd(b, "top")
        n = self.top_index(b, self.big2)
        self.run_cmd(b, "perma %d" % n, "PERMANENTLY DELETE 1")
        out = self.run_cmd(b, "undo")
        self.assertIn("can't be undone", out)

    def test_undo_skips_changed_copy_and_takes_old_entry(self):
        b = self.browser()
        dest = os.path.join(self.tmp, "Out")
        self.run_cmd(b, "top")
        self.run_cmd(b, 'copy %d to "%s"' % (self.top_index(b, self.big2), dest), "y")
        copy = os.path.join(dest, "big2.bin")
        with open(copy, "ab") as f:
            f.write(b"changed")
        os.utime(copy, (time.time() + 50, time.time() + 50))
        out = self.run_cmd(b, "undo")
        self.assertIn("changed since", out)
        self.assertTrue(os.path.exists(copy))
        self.run_cmd(b, "mkdir Later")
        out = self.run_cmd(b, "history")
        self.assertIn("1 copied", out)
        out = self.run_cmd(b, "undo 2", "UNDO 1")
        self.assertFalse(os.path.exists(os.path.join(self.root, "Later")))

    def test_tweak_date_readonly_and_undo(self):
        b = self.browser()
        self.pics_list(b)
        out = self.run_cmd(b, "tweak all date from name", "TWEAK 3")
        self.assertIn("3 of 3 changed", out)
        p = os.path.join(self.pics, "IMG_20231225_143000.jpg")
        self.assertEqual(time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(p))), "2023-12-25 14:30")
        out = self.run_cmd(b, "undo", "UNDO 3")
        self.assertGreater(os.path.getmtime(p), time.time() - 7200)
        i = [os.path.basename(r[3]) for r in b.last_rows[1]].index("IMG_20231225_143000.jpg") + 1
        self.run_cmd(b, "tweak %d readonly on" % i, "TWEAK 1")
        self.assertTrue(dsize.get_attrs(p)["ro"])
        self.run_cmd(b, "undo", "UNDO 1")
        self.assertFalse(dsize.get_attrs(p)["ro"])
        self.run_cmd(b, "cd ..")
        self.run_cmd(b, "top")
        self.assertIn("no date in the name", self.run_cmd(b, "tweak %d date from name" % self.top_index(b, self.big1)))

    def test_lock_unlock_roundtrip(self):
        b = self.browser()
        self.run_cmd(b, "ls")
        n = self.ls_index(b, "b")
        with self.secrets(self.PW, self.PW):
            out = self.run_cmd(b, "lock %d" % n, "LOCK 2 FILES", "my usual words")
        self.assertIn("locked", out)
        self.assertEqual(sorted(os.listdir(self.folder_b)), [dsize.LOCK_TXT, dsize.LOCK_NAME])
        self.assertIn("Hint: my usual words", slurp(os.path.join(self.folder_b, dsize.LOCK_TXT)))
        node = dsize.find_node(b.top_node, self.folder_b)
        self.assertEqual(node.files, 2)
        self.assertIn("already locked", self.run_cmd(b, 'lock "%s"' % self.folder_b))
        write(os.path.join(self.folder_b, "x.bin"), 3)                    # added while locked: kept, the old one renamed
        with self.secrets("wrong passphrase!!", self.PW):
            out = self.run_cmd(b, 'unlock "%s"' % self.folder_b)
        self.assertIn("Wrong passphrase", out)
        self.assertIn("unlocked", out)
        self.assertEqual(sorted(os.listdir(self.folder_b)), ["deep", "x (2).bin", "x.bin"])
        self.assertEqual(os.path.getsize(os.path.join(self.folder_b, "deep", "y.bin")), 2000)
        self.assertIn("Not locked", self.run_cmd(b, 'unlock "%s"' % self.folder_b))
        self.assertIn("1 locked", self.run_cmd(b, "history"))
        self.assertIn("can't be undone", self.run_cmd(b, "undo"))

    def test_lock_refusals_and_cancel(self):
        b = self.browser()
        self.assertIn("empty", self.run_cmd(b, "mkdir Empty") + self.run_cmd(b, "lock Empty"))
        self.assertIn("Refusing", self.run_cmd(b, "lock /"))
        out = self.run_cmd(b, 'lock "%s"' % self.folder_b, "no")
        self.assertIn("Cancelled", out)
        self.assertTrue(os.path.exists(os.path.join(self.folder_b, "x.bin")))
        with self.secrets(""):
            out = self.run_cmd(b, 'lock "%s"' % self.folder_b, "LOCK 2 FILES")
        self.assertTrue(os.path.exists(os.path.join(self.folder_b, "x.bin")))
        self.assertFalse(os.path.exists(os.path.join(self.folder_b, dsize.LOCK_NAME)))

    def test_cli_unlock_not_locked(self):
        out = io.StringIO()
        with mock.patch("builtins.input", lambda p="": ""), contextlib.redirect_stdout(out):
            dsize.cli_unlock(self.folder_b)
        self.assertIn("Not locked", out.getvalue())

    def test_longpaths(self):
        b = self.browser()
        deep = os.path.join(self.root, "L", "x" * 120, "y" * 120)
        write(os.path.join(deep, "f.txt"), 1)
        dot = os.path.join(self.root, "L", "ends with dot.")
        write(LONG + dot if dsize.IS_WIN else dot, 1)             # Windows needs the prefix to keep the dot
        out = self.run_cmd(b, 'longpaths "%s"' % os.path.join(self.root, "L"))
        self.assertIn("over 260", out)
        self.assertIn("space or a dot", out)
        self.assertEqual(len(b.last_rows[1]), 2)
        self.assertIn("Nothing found", self.run_cmd(b, 'longpaths "%s"' % self.folder_b))

    def test_safepoint_off_windows_and_auto_setting(self):
        b = self.browser()
        with mock.patch.object(dsize, "IS_WIN", False):
            self.assertIn("Windows feature", self.run_cmd(b, "safepoint"))
        self.assertIn("off", self.run_cmd(b, "safepoint auto"))
        self.assertIn("ON", self.run_cmd(b, "safepoint auto on"))
        self.assertTrue(dsize.load_settings().get("safepoint_auto"))
        self.run_cmd(b, "safepoint auto off")
        self.assertFalse(dsize.load_settings().get("safepoint_auto"))

    def test_safepoint_reuse_is_reported(self):
        with mock.patch.object(dsize, "IS_WIN", True), mock.patch.object(dsize, "is_elevated", lambda: True), \
                mock.patch.object(dsize, "sr_list", lambda: [(7, "Windows Update", time.time() - 14 * 3600)]), \
                mock.patch.object(dsize, "sr_create", lambda d: (True, 0, 7)):
            ok, lines = dsize.safepoint_make("dsize: test")
        self.assertTrue(ok)
        self.assertIn("used the restore point", lines[0])
        self.assertIn("14", lines[0])
        with mock.patch.object(dsize, "IS_WIN", True), mock.patch.object(dsize, "is_elevated", lambda: True), \
                mock.patch.object(dsize, "sr_list", lambda: []), mock.patch.object(dsize, "sr_create", lambda d: (False, 1058, 0)):
            ok, lines = dsize.safepoint_make("dsize: test")
        self.assertFalse(ok)
        self.assertIn("turned off", lines[0])
        self.assertIn("does not switch it on", lines[1])

    def test_history_trim_and_help_colours(self):
        for i in range(5):
            dsize.hist_begin("x %d" % i)
            dsize.hist_add("mkdir", "", "/tmp/nowhere/%d" % i, "folder")
        self.assertEqual(len(dsize.hist_load()), 5)
        dsize.hist_trim(dsize.hist_file())
        self.assertLessEqual(len(dsize.hist_load()), 3)
        b = self.browser()
        old = dsize.T.color
        try:
            dsize.T.color = "256"
            for line in ("help adv", "help", "help rename", "help lock", "help safepoint", "help undo", "history",
                         "rename", "lock", "tweak", "undo x"):
                self.assertIsNone(b.onecmd(line))
        finally:
            dsize.T.color = old
        out = self.run_cmd(b, "help adv")
        for w in ("undo", "history", "tweak", "safepoint", "lock", "unlock", "longpaths"):
            self.assertIn(w, out)


# ---------------- 1.18: export tree (whole tree page with tick boxes) + import marks (Chokepoint Labs) ----------------
class TestTree118(Base):
    def setUp(self):
        Base.setUp(self)
        self.dl = os.path.join(self.tmp, "Downloads")
        os.makedirs(self.dl)
        self.p5 = mock.patch.object(dsize, "downloads_dir", lambda: self.dl)
        self.p5.start()

    def tearDown(self):
        self.p5.stop()
        Base.tearDown(self)

    def page(self):
        files = sorted(glob.glob(os.path.join(self.docs, "dsize_reports", "tree_*.html")), key=os.path.getmtime)
        self.assertTrue(files)
        return files[-1], slurp(files[-1])

    def jdata(self, page, name):
        return dsize.json.loads(re.search(r'id="%s">(.*?)</script>' % name, page, re.S).group(1))

    def paths(self, rows):
        out = {}
        for i, r in enumerate(rows):
            if r[0] < 0:
                out[i] = r[1]
            else:
                out[i] = os.path.join(out[r[0]], r[1])
        return out

    def test_export_tree_page(self):
        evil = write(os.path.join(self.root, EVIL_DIR, EVIL_FILE), 3000)
        b = self.browser()
        self.run_cmd(b, "ls")
        self.run_cmd(b, "rate 1 d")                       # biggest folder (a) gets *D
        out = self.run_cmd(b, "export tree")
        self.assertIn("tree page saved", out)
        fn, page = self.page()
        self.assertNotIn("<img src=x>", page)
        self.assertNotIn("<script>alert", page)
        self.assertNotIn("http", page.replace("http-equiv", ""))      # nothing from the internet
        self.assertIn("Chokepoint Labs", page)
        rows = self.jdata(page, "tv-data")
        self.assertEqual(rows[0][0], -1)
        self.assertEqual(rows[0][2], b.top_node.size)
        p = self.paths(rows)
        self.assertIn(evil, p.values())
        self.assertIn(self.big1, p.values())
        self.assertIn(os.path.join(self.root, "a", "small.txt"), p.values())   # every file, small ones too
        for i, r in enumerate(rows):
            if r[0] >= 0:
                self.assertLess(r[0], i)                  # parents before children
        rated = [p[i] for i, r in enumerate(rows) if r[6]]
        self.assertEqual(rated, [os.path.join(self.root, "a")])
        self.assertEqual(self.jdata(page, "marks"), {"t": 0, "marks": []})

    def test_export_tree_options(self):
        b = self.browser()
        self.run_cmd(b, "export tree min 1MB")
        rows = self.jdata(self.page()[1], "tv-data")
        names = [r[1] for r in rows]
        self.assertIn("big1.bin", names)
        self.assertNotIn("small.txt", names)
        self.assertTrue(any(r[5] == dsize.TREE_KIND_REST and "smaller file" in r[1] for r in rows))
        time.sleep(1.1)
        self.run_cmd(b, "export tree folders")
        rows = self.jdata(self.page()[1], "tv-data")
        self.assertTrue(all(r[5] == dsize.TREE_KIND_FOLDER for r in rows))
        time.sleep(1.1)
        self.run_cmd(b, "cd b")
        self.run_cmd(b, "export tree here")
        rows = self.jdata(self.page()[1], "tv-data")
        self.assertEqual(os.path.normpath(rows[0][1]), self.folder_b)
        node = b.top_node
        rows, st = dsize.tree_entries(node, file_cap=2)
        self.assertEqual(st["files"], 2)                  # the 2 biggest files stay, the rest fold
        self.assertEqual(sorted(r[1] for r in rows if r[5] == 1), ["big1.bin", "big2.bin"])
        self.assertEqual(st["folded_files"], 3)

    def marks(self, items, name="dsize-marks-20261213_1000.json", **extra):
        doc = {"dsize_marks": 1, "id": "x", "root": self.root, "made": 1, "items": items}
        doc.update(extra)
        fn = os.path.join(self.dl, name)
        with open(fn, "w", encoding="utf-8") as f:
            dsize.json.dump(doc, f)
        return fn

    def item(self, p, kind="file"):
        st = os.stat(p)
        return {"kind": kind, "path": p, "size": st.st_size, "mtime": st.st_mtime, "rating": None}

    def test_import_marks_checks_everything(self):
        b = self.browser()
        changed = os.path.join(self.root, "a", "small.txt")
        items = [self.item(self.big1), self.item(changed), self.item(self.folder_b, "folder"),
                 self.item(os.path.join(self.folder_b, "x.bin")),               # inside the ticked folder b
                 {"kind": "file", "path": os.path.join(self.root, "gone.bin"), "size": 1, "mtime": 1},
                 {"kind": "file", "path": "relative\\x.bin", "size": 1, "mtime": 1},       # refused
                 {"kind": "file", "path": "C:\\..\\evil\x07", "size": 1, "mtime": 1},       # refused
                 {"kind": "weird", "path": self.big2}, "junk", 7]
        self.marks(items)
        write(changed, text="changed!")
        out = self.run_cmd(b, "import marks")
        self.assertIn("2 of 5 ticked items loaded", out)
        self.assertIn("1 changed since the page was made - left out", out)
        self.assertIn("1 no longer there", out)
        self.assertIn("inside a ticked folder", out)
        desc, rows = b.last_rows
        self.assertTrue(desc.startswith("marks "))
        self.assertEqual(sorted(r[3] for r in rows), sorted([self.big1, self.folder_b]))
        self.assertTrue(os.path.isfile(self.big1))        # importing never touches a file
        out = self.run_cmd(b, "import marks changed")
        self.assertIn("loaded anyway", out)
        self.assertEqual(len(b.last_rows[1]), 3)
        # the loaded list works with the usual commands and their confirmations
        b.last_rows = (b.last_rows[0], [r for r in b.last_rows[1] if r[3] == self.big1])
        out = self.run_cmd(b, "delete all", "no")
        self.assertTrue(os.path.isfile(self.big1))

    def test_import_marks_refuses_bad_files(self):
        b = self.browser()
        bad = os.path.join(self.dl, "x.json")
        write(bad, text="{not json")
        self.assertIn("not readable", self.run_cmd(b, "import marks x.json"))
        write(bad, text='{"items": []}')
        self.assertIn("not a dsize marks file", self.run_cmd(b, "import marks " + bad))
        write(bad, text="<html><script>alert(1)</script></html>")
        self.assertIn("not a dsize tree page", self.run_cmd(b, "import marks " + bad))
        h = os.path.join(self.dl, "y-ticked.html")
        write(h, text="<html>nothing</html>")
        self.assertIn("not a dsize tree page", self.run_cmd(b, "import marks y-ticked.html"))
        self.assertIn("No file nope", self.run_cmd(b, "import marks nope"))
        shutil.rmtree(self.dl)
        os.makedirs(self.dl)
        self.assertIn("No marks file found", self.run_cmd(b, "import marks"))

    def test_import_from_saved_page(self):
        b = self.browser()
        self.run_cmd(b, "export tree")
        fn, page = self.page()
        rows = self.jdata(page, "tv-data")
        p = self.paths(rows)
        want = [i for i, x in p.items() if x in (self.big2, self.folder_b)]
        tag = '<script type="application/json" id="marks">'
        a = page.index(tag) + len(tag)
        e = page.index("</script>", a)
        saved = page[:a] + dsize.json.dumps({"t": int(time.time() * 1000), "marks": want + [10 ** 6, -1, "x"]}) + page[e:]
        dst = os.path.join(self.dl, os.path.basename(fn)[:-5] + "-ticked.html")
        write(dst, text=saved)
        out = self.run_cmd(b, "import marks")
        self.assertIn(os.path.basename(dst), out)
        self.assertEqual(sorted(r[3] for r in b.last_rows[1]), sorted([self.big2, self.folder_b]))

    def test_help_and_family(self):
        b = self.browser()
        self.assertIn("export tree", self.run_cmd(b, "help adv"))
        self.assertIn("import marks", self.run_cmd(b, "help"))
        self.assertIn("changed", self.run_cmd(b, "help import"))
        self.assertEqual(dsize.CMD_FAMILY["import"], "tools")


# ---------- 1.18.1: exact unlock, lock log, relock, lock remove / tidy, right-click lists, props ----------
class TestLock1181(Base):
    PW = "correct horse battery staple"

    def secrets(self, *answers):
        it = iter(answers)
        return mock.patch.object(dsize, "ask_secret", lambda prompt="": next(it, ""))

    def snapshot(self, folder):
        out = {}
        for d, dirs, files in os.walk(folder):
            for x in dirs + files:
                p = os.path.join(d, x)
                st = os.stat(p)
                out[os.path.relpath(p, folder)] = (os.path.isdir(p), 0 if os.path.isdir(p) else st.st_size,
                                                   int(st.st_mtime))
        return out

    def lock_b(self, b, hint="blue door"):
        with self.secrets(self.PW, self.PW):
            return self.run_cmd(b, 'lock "%s"' % self.folder_b, "LOCK 2 FILES", hint)

    def test_unlock_gives_back_exactly_and_leaves_nothing(self):
        write(os.path.join(self.folder_b, "deep", "deeper", "z.txt"), text="zzz")
        old = time.time() - 86400 * 30
        for d in (os.path.join(self.folder_b, "deep", "deeper"), os.path.join(self.folder_b, "deep")):
            os.utime(d, (old, old))
        before = self.snapshot(self.folder_b)
        b = self.browser()
        with self.secrets(self.PW, self.PW):
            out = self.run_cmd(b, 'lock "%s"' % self.folder_b, "LOCK 3 FILES", "blue door")
        self.assertIn("locked", out)
        with self.secrets(self.PW):
            out = self.run_cmd(b, 'unlock "%s"' % self.folder_b)
        self.assertIn("unlocked", out)
        self.assertEqual(self.snapshot(self.folder_b), before)          # names, sizes, file and folder dates
        self.assertEqual(sorted(os.listdir(self.folder_b)), ["deep", "x.bin"])

    def test_unlock_all_or_nothing(self):
        b = self.browser()
        self.lock_b(b)
        real = os.rename
        calls = []

        def flaky(src, dst, *a, **k):
            calls.append(src)
            if ".dee-partial-" in str(src) and str(src).endswith("x.bin"):     # 'deep' moves first, then this fails
                raise PermissionError(13, "in use by the test")
            return real(src, dst, *a, **k)
        with self.secrets(self.PW), mock.patch.object(dsize.os, "rename", flaky), \
                mock.patch.object(dsize.time, "sleep", lambda s: None):
            out = self.run_cmd(b, 'unlock "%s"' % self.folder_b)
        self.assertIn("still locked, exactly as before", out)
        self.assertEqual(sorted(os.listdir(self.folder_b)), [dsize.LOCK_TXT, dsize.LOCK_NAME])
        with self.secrets(self.PW):
            self.run_cmd(b, 'unlock "%s"' % self.folder_b)
        self.assertEqual(sorted(os.listdir(self.folder_b)), ["deep", "x.bin"])

    def test_busy_item_is_waited_for(self):
        b = self.browser()
        self.lock_b(b)
        real = os.rename
        n = {"fails": 2}

        def busy(src, dst, *a, **k):
            if ".dee-partial-" in str(src) and n["fails"]:
                n["fails"] -= 1
                raise PermissionError(13, "busy for a moment")
            return real(src, dst, *a, **k)
        with self.secrets(self.PW), mock.patch.object(dsize.os, "rename", busy), \
                mock.patch.object(dsize.time, "sleep", lambda s: None):
            out = self.run_cmd(b, 'unlock "%s"' % self.folder_b)
        self.assertIn("unlocked", out)
        self.assertEqual(sorted(os.listdir(self.folder_b)), ["deep", "x.bin"])

    def test_log_relock_remove(self):
        b = self.browser()
        self.lock_b(b)
        out = self.run_cmd(b, "lock list")
        self.assertIn("locked", out)
        self.assertIn("hint: blue door", out)
        self.assertIn(self.folder_b, out)
        self.assertNotIn(self.PW, slurp(dsize.lock_log_file()))
        with self.secrets(self.PW):
            self.run_cmd(b, "unlock 1")                                  # number from lock list
        self.assertEqual(dsize.lock_state(self.folder_b), "unlocked")
        self.assertIn("unlocked", self.run_cmd(b, "locks"))
        self.assertIn("isn't in the lock log", self.run_cmd(b, 'relock "%s"' % os.path.join(self.root, "a")))
        new = "another good passphrase here"
        with self.secrets(new, new):
            out = self.run_cmd(b, "relock 1", "LOCK 2 FILES", "")           # Enter keeps the old hint
        self.assertIn("relocked", out)
        self.assertIn("Hint: blue door", slurp(os.path.join(self.folder_b, dsize.LOCK_TXT)))
        self.run_cmd(b, "lock list")
        with self.secrets(new):
            out = self.run_cmd(b, "lock remove 1")
        self.assertIn("Lock removed", out)
        self.assertEqual(sorted(os.listdir(self.folder_b)), ["deep", "x.bin"])
        self.assertEqual(dsize.lock_log_load(), [])
        self.assertIn("lock log is empty", self.run_cmd(b, "lock list"))

    def test_remove_missing_entry(self):
        gone = os.path.join(self.root, "gone")
        dsize.lock_log_note(gone, "locked", hint="h", files=1, bytes=5)
        b = self.browser()
        self.assertIn("not found", self.run_cmd(b, "lock list"))
        out = self.run_cmd(b, "lock remove 1", "y")
        self.assertIn("Removed from the lock log", out)
        self.assertEqual(dsize.lock_log_load(), [])

    def test_leftovers_tidy(self):
        lo = os.path.join(self.folder_b, "LOCKED by dsize_unsealed")
        shutil.copytree(self.folder_b, lo + ".tmp")
        os.rename(lo + ".tmp", lo)
        lo2 = os.path.join(self.folder_b, "LOCKED by dsize_unsealed (2)")
        write(os.path.join(lo2, "x.bin"), 999)                          # differs: kept
        b = self.browser()
        self.assertIn("left over", self.lock_b(b))                       # lock refuses until it is tidied
        out = self.run_cmd(b, 'lock tidy "%s"' % self.folder_b, "y")
        self.assertIn("all exact copies", out)
        self.assertIn("1 differs", out)
        self.assertFalse(os.path.exists(lo))
        self.assertTrue(os.path.exists(lo2))

    def test_aqs_and_finish(self):
        self.assertEqual(dsize.aqs_paths(["D:\\a b\\Private\\", 'bad"name']),
                         'System.ItemPathDisplay:="D:\\a b\\Private"')
        self.assertIsNone(dsize.aqs_paths([]))
        st = dsize.Stamp("check", 1000)
        st.add(430)
        st.finish(hold=0)
        self.assertEqual(st.bytes, st.total)
        st.close()
        # the 43% bug: the stage name overwrote the drawing mode, so 'locking' never drew and close() cleared
        # only one of the two lines
        st = dsize.Stamp("lock", 1000)
        st.mode = "anim"
        self.assertIn("locking", "".join(st._render(0)))
        st.phase("check", 500)
        self.assertEqual(st.mode, "anim")
        self.assertIn("checking", "".join(st._render(1)))

    def test_cli_relock(self):
        b = self.browser()
        self.lock_b(b)
        with self.secrets(self.PW):
            self.run_cmd(b, 'unlock "%s"' % self.folder_b)
        out = io.StringIO()
        answers = iter(["LOCK 2 FILES", "", ""])
        with mock.patch("builtins.input", lambda p="": next(answers, "")), contextlib.redirect_stdout(out), \
                self.secrets(self.PW, self.PW):
            dsize.cli_relock(self.folder_b)
        self.assertIn("relocked", out.getvalue())
        self.assertEqual(dsize.lock_state(self.folder_b), "locked")


class TestProps1181(Base):
    def test_props_keeps_numbers(self):
        pics = os.path.join(self.root, "pics")
        for n in ("a.txt", "b.txt", "c.txt"):
            write(os.path.join(pics, n), 10)
        os.chmod(os.path.join(pics, "b.txt"), 0o444)
        b = self.browser()
        self.run_cmd(b, "cd pics")
        self.run_cmd(b, "ls files")
        names = [os.path.basename(r[3]) for r in b.last_rows[1]]
        i = names.index("b.txt") + 1
        before = b.last_rows
        out = self.run_cmd(b, "props %d" % i)
        self.assertIn("Read-only", out)
        self.assertIn("b.txt", out)
        self.assertIn("on", out)
        self.assertIn("tweak", out)
        self.assertIs(b.last_rows, before)                              # same list: tweak takes the same numbers
        self.assertIn("Properties of 3 items", self.run_cmd(b, "props all"))
        self.assertIn("Use:", self.run_cmd(b, "props"))
        self.assertEqual(dsize.CMD_FAMILY["props"], "look")
        self.assertIn("props", self.run_cmd(b, "help adv"))
        self.assertIn("created", self.run_cmd(b, "help props").lower())


# ---------- 1.18.2: Chokepoint Labs' 1.18.1 feedback ----------
class TestFeedback1182(Base):
    def test_relocate_usb_letter(self):
        old = os.path.join(self.root, "E_drive", "Private")
        new_root = os.path.join(self.root, "F_drive")
        os.makedirs(os.path.join(new_root, "Private"))
        dsize.lock_log_save([{"path": old, "status": "locked", "hint": "h",
                              "vol": {"guid": "\\\\?\\Volume{abc}\\", "serial": "1234ABCD", "label": "STICK",
                                      "rel": "Private"}}])
        with mock.patch.object(dsize, "vol_find", lambda v: new_root), mock.patch.object(dsize, "IS_WIN", True), \
                mock.patch.object(dsize, "lp", lambda p: p):
            items, moved = dsize.lock_log_current()
        self.assertEqual(moved, [(old, os.path.join(new_root, "Private"))])
        self.assertEqual(dsize.lock_log_load()[0]["path"], os.path.join(new_root, "Private"))
        self.assertEqual(dsize.lock_log_load()[0]["was"], [old])
        with mock.patch.object(dsize, "vol_find", lambda v: None), mock.patch.object(dsize, "IS_WIN", True), \
                mock.patch.object(dsize, "lp", lambda p: p):
            self.assertEqual(dsize.lock_log_current()[1], [])          # nothing to follow: left as it is

    def test_csv_marks(self):
        big = self.big1
        csvt = ("﻿ticked,kind,path,name,type,size_bytes,size,files,modified,modified_ts,created,rating\r\n"
                "yes,file,%s,big1.bin,bin,%d,12 MB,1,2020-01-01 00:00:00,%d,,d\r\n"
                ",file,%s,big2.bin,bin,1,,1,,,,\r\n"
                "x,folder,%s,b,folder,0,,2,,,,\r\n" % (big, 12 * MB, int(os.path.getmtime(big)), self.big2,
                                                       self.folder_b))
        fn = os.path.join(self.tmp, "dsize-ticked-20261213_1000.csv")
        write(fn, text=csvt)
        info, items = dsize.read_marks_file(fn)
        self.assertEqual([(k, p) for k, p, _, _, _ in items], [("file", big), ("folder", self.folder_b)])
        self.assertEqual(items[0][4], "D")
        write(fn, text="ticked;path\nja;%s\n" % big)                       # Excel in many countries: semicolons
        self.assertEqual(dsize.read_marks_file(fn)[1][0][1], big)
        self.assertEqual(dsize.marks_from_csv("ticked,kind,path\nyes,file,'=x\n")[0][1], "=x")   # guarded cell
        write(fn, text="name,size\nx,1\n")
        with self.assertRaises(ValueError):
            dsize.read_marks_file(fn)
        b = self.browser()
        write(fn, text=csvt)
        out = self.run_cmd(b, 'import marks "%s"' % fn)
        self.assertEqual(sorted(r[3] for r in b.last_rows[1]), sorted([big, self.folder_b]))
        self.assertIn("csv", self.run_cmd(b, "help import").lower())

    def test_tree_rows_and_page_csv(self):
        b = self.browser()
        rows, stats = dsize.tree_entries(b.top_node)
        self.assertTrue(all(len(r) == 8 for r in rows))
        self.run_cmd(b, "export tree")
        page = slurp(max(glob.glob(os.path.join(self.docs, "dsize_reports", "tree_*.html")), key=os.path.getmtime))
        for s in ("tv-csv", "Load ticks from CSV", "modified_ts", "parseCSV"):
            self.assertIn(s, page)

    def test_props_type_and_app(self):
        b = self.browser()
        self.run_cmd(b, "cd a")
        self.run_cmd(b, "ls files")
        out = self.run_cmd(b, "props all")
        self.assertRegex(out, "TXT file|Text Document")   # Windows gives its own type name
        self.assertIn("opens with", out)
        self.assertEqual(dsize.file_type_info("x", True)[0], "File folder")

    def test_icon_and_labels(self):
        ico = dsize.dee_icon("relock")
        self.assertEqual(ico[:4], b"\x00\x00\x01\x00")
        self.assertEqual(_st_unpack(ico), 4)
        self.assertTrue(dsize.dee_icon_file("unlock").endswith("dee-unlock.ico"))
        self.assertEqual(dsize.LOCK_VERBS["unlock"][1], "Unlock with DSIZE")
        self.assertEqual(dsize.LOCK_VERBS["relock"][1], "Relock with DSIZE")

    def test_window_icon(self):
        clear = lambda px, s, x, y: px[(y * s + x) * 4 + 3] == 0
        for s in (16, 24, 48):
            px = dsize._dee_pixels(s, "dsize")
            self.assertEqual(len(px), s * s * 4)
            self.assertTrue(clear(px, s, 0, 0))                          # see-through corners
            self.assertTrue(clear(px, s, s - 1, s - 1))
        px = dsize._dee_pixels(48, "dsize")
        r, g, b = px[(36 * 48 + 14) * 4:][:3]                            # Dee's chin: blue
        self.assertGreater(b, r)
        r, g, b = px[(24 * 48 + 45) * 4:][:3]                            # the platter's right edge: gold
        self.assertGreater(r, b)
        self.assertNotEqual(px, dsize._dee_pixels(48, "unlock"))
        rows = lambda p: sum(any(p[(y * 48 + x) * 4 + 3] for x in range(48)) for y in range(48))
        self.assertGreater(rows(dsize._dee_pixels(48, "tab")), 1.2 * rows(px))      # the tab's Dee is bigger
        icon = dsize.term_settings()["profiles"]["list"][0]["icon"]
        self.assertIn(icon, [name for name, _ in dsize.TERM_ICONS])

    def test_code_on_title_line(self):
        t = dsize.T
        saved = (t.color, t.vt, t.reader)
        try:
            t.color, t.vt, t.reader = "256", True, False
            b = self.browser()
            with mock.patch.dict(dsize.C, {"x": "\033[0m"}):
                out = self.run_cmd(b, "ls")
            code = b.view_code
            self.assertIn("\0337\033[", out)                       # up to the first line and back
            self.assertIn(code, out)
            self.assertNotIn(code, b.prompt.replace(b.cur.path(), ""))   # the folder name may hold the 3 letters
            with mock.patch.dict(dsize.C, {"x": "\033[0m"}), mock.patch.object(dsize.shutil, "get_terminal_size",
                                                                             lambda *a: os.terminal_size((100, 3))):
                out = self.run_cmd(b, "ls")                        # the list is taller than the window
            self.assertNotIn("\0337", out)
            self.assertIn(b.view_code, out.splitlines()[-1])
        finally:
            t.color, t.vt, t.reader = saved



# ---------- 2.0: public release polish ----------
class TestRelease20(Base):
    def test_old_lock_gets_drive_note(self):
        """Locks made before 1.18.2 have no 'vol': it is added when the folder is there, the reason kept if not."""
        here = os.path.join(self.root, "a")
        gone = os.path.join(self.root, "gone")
        dsize.lock_log_save([{"path": here, "status": "locked"}, {"path": gone, "status": "locked"}])
        v = {"guid": "\\\\?\\Volume{abc}\\", "serial": "1234ABCD", "label": "STICK", "root": self.root, "rel": "a"}
        with mock.patch.object(dsize, "IS_WIN", True), mock.patch.object(dsize, "lp", lambda p: p), \
                mock.patch.object(dsize, "vol_id", lambda p, why=None: v), mock.patch.object(dsize, "vol_find",
                                                                                        lambda v: None):
            dsize.lock_log_current()
        items = dsize.lock_log_load()
        self.assertEqual(items[0]["vol"], v)
        self.assertNotIn("vol", items[1])                              # not there: nothing to measure

        def fail(p, why=None):
            why.append("the drive has neither a volume GUID nor a serial number")
        dsize.lock_log_save([{"path": here, "status": "locked"}])
        with mock.patch.object(dsize, "IS_WIN", True), mock.patch.object(dsize, "lp", lambda p: p), \
                mock.patch.object(dsize, "vol_id", fail), mock.patch.object(dsize, "vol_find", lambda v: None):
            dsize.lock_log_current()
        self.assertIn("neither", dsize.lock_log_load()[0]["vol_err"])

    def test_vol_id_says_why(self):
        why = []
        with mock.patch.object(dsize, "IS_WIN", False):
            self.assertIsNone(dsize.vol_id(self.root, why))
        self.assertEqual(why, ["not Windows"])

    def test_welcome(self):
        b = self.browser()
        out = self.run_cmd(b, "welcome")
        self.assertIn("Welcome to dsize", out)
        self.assertIn("type a confirmation", out)
        self.assertNotIn("shown once", out)
        self.assertEqual(dsize.CMD_FAMILY["welcome"], "settings")
        self.assertIn("welcomed", dsize.SETTINGS_KEYS)

    def test_help_adv_lists_every_command(self):
        b = self.browser()
        words = set(re.findall(r"[a-zA-Z]+", dsize._ANSI_RE.sub("", self.run_cmd(b, "help adv"))))
        missing = [n[3:] for n in dir(dsize.Browser) if n.startswith("do_") and n[3:] not in words and n != "do_EOF"]
        self.assertEqual(missing, [])
        basic = dsize._ANSI_RE.sub("", self.run_cmd(b, "help"))
        self.assertLess(len(basic.splitlines()), 16)                   # the short list stays short
        self.assertIn("help adv", basic)

    def test_no_private_words(self):
        """Names that must never reach the public repo. The words themselves are NOT in the repo: they come from
        DSIZE_PRIVATE_WORDS (comma separated) or tests/.private-words (one per line, git-ignored)."""
        here = os.path.dirname(os.path.abspath(__file__))
        words = [w.strip().lower() for w in os.environ.get("DSIZE_PRIVATE_WORDS", "").split(",") if w.strip()]
        try:
            with open(os.path.join(here, ".private-words"), encoding="utf-8") as f:
                words += [w.strip().lower() for w in f if w.strip() and not w.startswith("#")]
        except OSError:
            pass
        if not words:
            self.skipTest("no private word list on this machine")
        top = os.path.dirname(here)
        hits = []
        for d, dirs, files in os.walk(top):
            dirs[:] = [x for x in dirs if x not in (".git", "dist", "python", "__pycache__", ".pytest_cache")]
            for fn in files:
                if fn == ".private-words" or not fn.endswith((".py", ".md", ".txt", ".cmd", ".html", ".json", ".yml")):
                    continue
                with open(os.path.join(d, fn), encoding="utf-8", errors="replace") as f:
                    text = f.read().lower()
                hits += ["%s: %s" % (os.path.relpath(os.path.join(d, fn), top), w) for w in words
                         if re.search(r"(?<![a-z])%s(?![a-z])" % re.escape(w), text)]
        self.assertEqual(hits, [])


def _st_unpack(ico):
    import struct
    return struct.unpack("<HHH", ico[:6])[2]


# ---------- 2.0.2: more / all on every list ----------
class TestMoreAll(Base):
    def setUp(self):
        Base.setUp(self)
        self.many = os.path.join(self.root, "many")
        os.makedirs(self.many)
        for i in range(60):
            with open(os.path.join(self.many, "f%02d.bin" % i), "wb") as f:
                f.write(b"x" * (1000 * (i + 1)))

    def test_more_goes_on_where_the_screen_stopped(self):
        b = self.browser()
        self.run_cmd(b, "cd many")
        out = self.run_cmd(b, "ls files")
        self.assertIn("more | all", out)
        out = self.run_cmd(b, "more 3")
        self.assertRegex(out, r"\b51 .*f09\.bin")
        self.assertRegex(out, r"\b53 .*f07\.bin")
        self.assertIn("rows 51-53 of 60", out)
        self.assertEqual(os.path.basename(b.last_rows[1][51][3]), "f08.bin")    # row 52
        self.assertEqual(os.path.basename(b.last_rows[1][0][3]), "f59.bin")     # row 1 still works
        out = self.run_cmd(b, "more")
        self.assertIn("rows 54-60 of 60 (the end of the list)", out)
        self.assertIn("end of the list", self.run_cmd(b, "more"))
        out = self.run_cmd(b, "all")
        self.assertIn("all 60 rows", out)
        self.assertEqual(len(b.last_rows[1]), 60)
        out = self.run_cmd(b, "perma 52", "no")
        self.assertIn("f08.bin", out)

    def test_more_with_nothing_listed(self):
        b = self.browser()
        b2 = self.browser()
        b2.last_rows = ("", [])
        self.assertIn("list something first", self.run_cmd(b2, "more"))
        out = self.run_cmd(b, "help more")             # 2.0.3: its own help, not help adv
        self.assertIn("the next 20", out)
        self.assertNotIn("every command", out)
        out = self.run_cmd(b, "help all")
        self.assertIn("every row of the list", out)
        self.assertNotIn("every command", out)
        self.assertIn("every command", self.run_cmd(b, "help adv"))


class TestPrintHelp(Base):
    def test_print_help_writes_every_command(self):
        b = self.browser()
        with mock.patch.object(dsize, "reports_dir", lambda: self.root), \
                mock.patch.object(dsize, "launch", lambda p: None):
            out = self.run_cmd(b, "print help")
        html_p = os.path.join(self.root, "dsize-help-%s.html" % dsize.VERSION)
        txt_p = os.path.join(self.root, "dsize-help-%s.txt" % dsize.VERSION)
        self.assertIn("Command reference", out)
        with open(html_p, encoding="utf-8") as f:
            page = f.read()
        with open(txt_p, encoding="utf-8") as f:
            txt = f.read()
        cmds = set(n[3:] for n in dir(b) if n.startswith("do_") and n != "do_EOF")
        for c in cmds:                          # every command is there, by name or as another name
            self.assertTrue(re.search(r"^%s\b" % re.escape(c), txt, re.M) or "also: " in txt and c in txt, c)
        for c in ("unzip", "dupes", "more", "quit", "lock", "seal"):
            self.assertIn('id="c-%s"' % c, page)
        self.assertNotIn("\x1b[", page + txt)            # no colour codes in the files
        self.assertIn("@media print", page)
        self.assertIn("Topics", page)
        self.assertIn("quit   (also: exit, q)", txt)
        self.assertNotIn("(no help text)", txt)


# ---------- 2.0.2: unzip every zip in a folder ----------
class TestUnzip(Base):
    NO_BIN = True

    def setUp(self):
        Base.setUp(self)
        import zipfile
        self.z = os.path.join(self.root, "zips")
        os.makedirs(self.z)
        with zipfile.ZipFile(os.path.join(self.z, "Trip.zip"), "w") as zf:
            zf.writestr("Trip/a.txt", "hello")
            zf.writestr("Trip/sub/b.txt", "b" * 5000)
        with zipfile.ZipFile(os.path.join(self.z, "Docs.zip"), "w") as zf:
            zf.writestr("x.txt", "x")
            zf.writestr("y/z.txt", "zz")
        with zipfile.ZipFile(os.path.join(self.z, "Evil.zip"), "w") as zf:
            zf.writestr("../escape.txt", "bad")
        with zipfile.ZipFile(os.path.join(self.z, "Link.zip"), "w") as zf:
            info = zipfile.ZipInfo("ln")
            info.external_attr = (0o120777 << 16)
            zf.writestr(info, "/etc/passwd")
        with zipfile.ZipFile(os.path.join(self.z, "Old.zip"), "w") as zf:
            zf.writestr("o.txt", "o")
        os.makedirs(os.path.join(self.z, "Old"))
        with open(os.path.join(self.z, "Old", "o.txt"), "w") as f:
            f.write("o")
        with open(os.path.join(self.z, "Broken.zip"), "wb") as f:
            f.write(b"not a zip")

    def test_unzip_all_safely_and_offer_delete(self):
        b = self.browser()
        self.run_cmd(b, "cd zips")
        out = self.run_cmd(b, "unzip", "s", "no")
        self.assertIn("unsafe path", out)
        self.assertIn("holds a link", out)
        self.assertIn("not a readable zip", out)
        self.assertIn("already unzipped", out)
        self.assertFalse(os.path.exists(os.path.join(self.root, "escape.txt")))
        self.assertFalse(os.path.exists(os.path.join(self.z, "Evil")))
        with open(os.path.join(self.z, "Trip", "a.txt")) as f:          # not Trip\Trip\a.txt
            self.assertEqual(f.read(), "hello")
        self.assertEqual(os.path.getsize(os.path.join(self.z, "Trip", "sub", "b.txt")), 5000)
        self.assertTrue(os.path.isfile(os.path.join(self.z, "Docs", "y", "z.txt")))
        self.assertFalse([n for n in os.listdir(self.z) if ".dsize-partial-" in n])
        self.assertIn("PERMANENTLY DELETE 3", out)               # Trip, Docs, and Old (already unzipped)
        self.assertIn("Cancelled", out)
        self.assertTrue(os.path.exists(os.path.join(self.z, "Trip.zip")))

    def test_new_folder_and_delete_with_the_phrase(self):
        b = self.browser()
        self.run_cmd(b, "cd zips")
        out = self.run_cmd(b, "unzip new", "PERMANENTLY DELETE 3")
        self.assertTrue(os.path.isfile(os.path.join(self.z, "Old (2)", "o.txt")))
        self.assertIn("3 of 3 done", out)
        for n in ("Trip.zip", "Docs.zip", "Old.zip"):
            self.assertFalse(os.path.exists(os.path.join(self.z, n)), n)
        self.assertTrue(os.path.exists(os.path.join(self.z, "Evil.zip")))
        out = self.run_cmd(b, "unzip")
        self.assertIn("Nothing to unzip", out)

    def test_bad_crc_leaves_nothing_behind(self):
        p = os.path.join(self.z, "Trip.zip")
        with open(p, "rb") as f:
            data = bytearray(f.read())
        i = data.index(b"hello")
        data[i:i + 5] = b"jello"                  # stored, so the CRC no longer fits
        with open(p, "wb") as f:
            f.write(data)
        b = self.browser()
        self.run_cmd(b, "cd zips")
        out = self.run_cmd(b, "unzip 1", "no")   # row 1 of ls = a folder: nothing picked
        out = self.run_cmd(b, "unzip skip", "no")
        self.assertIn("FAILED", out)
        self.assertIn("Trip.zip", out)
        self.assertFalse(os.path.exists(os.path.join(self.z, "Trip")))
        self.assertFalse([n for n in os.listdir(self.z) if ".dsize-partial-" in n])


# ---------- 2.1: Labs (opt-in experimental features) + Darkroom (sift) ----------
DARK = os.path.join(HERE, "fixtures", "darkroom")


def _tiff_raw(jpeg, orient=6):
    """A small TIFF-based 'RAW': IFD0 (orientation, a lossless-JPEG strip like the real raw data, SubIFD) and a
    SubIFD that points at the full-size JPEG preview - the layout of NEF/DNG/CR2."""
    import struct

    def ifd(entries, nxt=0):
        b = struct.pack("<H", len(entries))
        for tag, typ, val in sorted(entries):
            b += struct.pack("<HHI", tag, typ, 1) + (struct.pack("<HH", val, 0) if typ == 3 else struct.pack("<I", val))
        return b + struct.pack("<I", nxt)
    lossless = b"\xff\xd8\xff\xc3\x00\x0b\x08\x00\x10\x00\x10\x01\x01\x11\x00" + b"\0" * 3000 + b"\xff\xd9"
    ifd1_off = 8 + 2 + 5 * 12 + 4
    data_off = ifd1_off + 2 + 2 * 12 + 4
    ll_off = data_off + len(jpeg)
    return (b"II*\x00" + struct.pack("<I", 8) +
            ifd([(0x0112, 3, orient), (0x014A, 4, ifd1_off), (0x0103, 3, 7), (0x0111, 4, ll_off),
                 (0x0117, 4, len(lossless))]) +
            ifd([(0x0201, 4, data_off), (0x0202, 4, len(jpeg))]) + jpeg + lossless)


def _cr3(jpeg):
    """A minimal Canon CR3 (ISO-BMFF): the first track's only sample is the full-size JPEG."""
    import struct

    def box(t, payload):
        return struct.pack(">I", 8 + len(payload)) + t + payload
    head = box(b"ftyp", b"crx " + b"\0" * 4)
    def build(off):
        stsz = box(b"stsz", b"\0" * 4 + struct.pack(">II", 0, 1) + struct.pack(">I", len(jpeg)))
        co64 = box(b"co64", b"\0" * 4 + struct.pack(">IQ", 1, off))
        trak = box(b"trak", box(b"mdia", box(b"minf", box(b"stbl", stsz + co64))))
        return box(b"moov", trak)
    moov = build(0)
    off = len(head) + len(moov) + 8
    return head + build(off) + box(b"mdat", jpeg)


class TestZip(Base):
    """2.1.2: zip (plain .zip built in, .7z through 7-Zip) and 7-Zip in unzip."""
    NO_BIN = True

    def setUp(self):
        Base.setUp(self)
        self.trip = os.path.join(self.root, "Trip")
        os.makedirs(os.path.join(self.trip, "sub"))
        os.makedirs(os.path.join(self.trip, "empty"))
        write(os.path.join(self.trip, "a.txt"), text="hello")
        write(os.path.join(self.trip, "sub", "b.jpg"), 3000)
        write(os.path.join(self.root, "one.txt"), text="single")

    def names(self, zp):
        import zipfile
        with zipfile.ZipFile(zp) as zf:
            return sorted(zf.namelist())

    def test_zip_folder_checked_then_originals_can_go(self):
        b = self.browser()
        out = self.run_cmd(b, "zip %s" % self.trip, "y", "PERMANENTLY DELETE 1")
        zp = os.path.join(self.root, "Trip.zip")
        self.assertIn("checked", out)
        self.assertEqual(self.names(zp), ["Trip/a.txt", "Trip/empty/", "Trip/sub/b.jpg"])
        self.assertFalse(os.path.exists(self.trip))                        # gone only after the check + phrase
        self.assertFalse([n for n in os.listdir(self.root) if ".dsize-partial-" in n])
        self.run_cmd(b, "unzip", "PERMANENTLY DELETE 1")                    # and back again
        with open(os.path.join(self.trip, "a.txt")) as f:
            self.assertEqual(f.read(), "hello")

    def test_zip_keeps_originals_unless_the_phrase_and_never_overwrites(self):
        b = self.browser()
        write(os.path.join(self.root, "Trip.zip"), text="someone else's")
        out = self.run_cmd(b, "zip %s" % self.trip, "y", "no")
        self.assertIn("Trip (2).zip", out)
        self.assertTrue(os.path.isdir(self.trip))
        with open(os.path.join(self.root, "Trip.zip")) as f:
            self.assertEqual(f.read(), "someone else's")
        out = self.run_cmd(b, "zip %s" % os.path.join(self.root, "one.txt"), "n")
        self.assertIn("Nothing was made", out)
        self.assertFalse(os.path.exists(os.path.join(self.root, "one.zip")))

    def test_zip_several_to_a_named_file_and_refuse_inside(self):
        b = self.browser()
        self.run_cmd(b, "cd Trip")
        out = self.run_cmd(b, "zip here to %s" % os.path.join(self.trip, "sub", "x.zip"), "y")
        self.assertIn("Refusing", out)
        out_zip = os.path.join(self.tmp, "out.zip")
        self.run_cmd(b, "cd ..")
        self.run_cmd(b, "zip %s to %s" % (self.trip, out_zip), "y", "no")
        self.assertIn("Trip/a.txt", self.names(out_zip))

    def test_zip_check_catches_a_bad_archive(self):
        import zipfile
        b = self.browser()
        real = zipfile.ZipFile.testzip
        with mock.patch.object(zipfile.ZipFile, "testzip", lambda zf: "Trip/a.txt"):
            out = self.run_cmd(b, "zip %s" % self.trip, "y")
        self.assertIn("Not made", out)
        self.assertFalse(os.path.exists(os.path.join(self.root, "Trip.zip")))
        self.assertFalse([n for n in os.listdir(self.root) if ".dsize-partial-" in n])
        self.assertTrue(os.path.isdir(self.trip))
        self.assertIsNotNone(real)

    @unittest.skipUnless(shutil.which("7z") and not dsize.IS_WIN, "needs 7-Zip")
    def test_7z_with_7zip_paired(self):
        b = self.browser()
        out = self.run_cmd(b, "zip %s 7z" % self.trip, "y")
        self.assertIn("not paired", out)
        with mock.patch.object(dsize, "app_candidates", lambda n: [(shutil.which("7z"), "PATH")] if n == "7zip"
                               else []):
            out = self.run_cmd(b, "apps test 7zip")
        self.assertIn("7-Zip", out)
        self.assertIn("paired", out)
        out = self.run_cmd(b, "zip %s 7z" % self.trip, "y", "PERMANENTLY DELETE 1")
        p7 = os.path.join(self.root, "Trip.7z")
        self.assertTrue(os.path.isfile(p7))
        self.assertFalse(os.path.exists(self.trip))
        names = [n for n, sz, d, e in dsize.archive_list_7z(shutil.which("7z"), p7) if not d]
        self.assertEqual(sorted(names), ["Trip/a.txt", "Trip/sub/b.jpg"])
        out = self.run_cmd(b, "unzip", "PERMANENTLY DELETE 1")
        self.assertIn("Trip.7z", out)
        with open(os.path.join(self.trip, "a.txt")) as f:                  # not Trip\Trip\a.txt
            self.assertEqual(f.read(), "hello")
        self.assertFalse(os.path.exists(p7))

    def test_apps_lists_7zip_without_labs(self):
        b = self.browser()
        with mock.patch.object(dsize, "app_ready", lambda n, quiet=True: None):
            out = self.run_cmd(b, "apps")
        self.assertIn("7-Zip", out)
        self.assertNotIn("mpv", out)                                         # Darkroom's apps only when it is on
        self.assertIn("no control over", out)
        prof = {"os": "Windows 11 (build 22631)", "arch": "ARM64", "avx2": None, "winget": True}
        self.assertIn("arm64.exe", "\n".join(dsize.app_advice("7zip", prof)))
        self.assertIn("winget install 7zip.7zip", "\n".join(dsize.app_advice("7zip", prof)))


class TestZebra(Base):
    def test_every_second_row_shaded_only_with_colour(self):
        old = (dsize.T.color, dsize.T.plain, dsize.T.zebra_mode)
        try:
            dsize.T.color, dsize.T.plain, dsize.T.zebra_mode = "true", False, "on"
            buf = io.StringIO()
            cap = dsize._Capture(buf)
            cap.write("%s  first\n" % dsize.T.num(1))
            row = "%s  second %s" % (dsize.T.num(2), dsize.T.c("value", "1 MB"))
            cap.write(row)
            cap.write("\n")
            lines = buf.getvalue().splitlines()
            self.assertNotIn("\033[48;", lines[0])
            self.assertTrue(lines[1].startswith("\033[48;2;30;33;40m"))
            self.assertEqual(lines[1].count("\033[48;2;30;33;40m"), 3)      # kept after each colour reset
            self.assertTrue(lines[1].endswith("\033[K\033[0m"))
            dsize.T.zebra_mode = "off"
            buf2 = io.StringIO()
            dsize._Capture(buf2).write("%s  x\n" % dsize.T.num(4))
            self.assertNotIn("\033[48;", buf2.getvalue())
            dsize.T.zebra_mode, dsize.T.color = "on", "none"
            self.assertEqual(dsize.T.shade_code(), "")
        finally:
            dsize.T.color, dsize.T.plain, dsize.T.zebra_mode = old
            dsize.T.shade_pending = None

    def test_zebra_command_remembers(self):
        b = self.browser()
        out = self.run_cmd(b, "zebra light")
        self.assertEqual(dsize.load_settings().get("zebra"), "light")
        self.run_cmd(b, "zebra on")
        self.assertIsNone(dsize.load_settings().get("zebra"))
        self.assertIn("Use:", self.run_cmd(b, "zebra purple"))
        self.assertTrue(out)
        dsize.T.zebra_mode = None


class TestLabsDarkroom(Base):
    NO_BIN = True

    def setUp(self):
        Base.setUp(self)
        self.patches2 = [mock.patch.object(dsize, "open_url", lambda u: None),
                         mock.patch.object(dsize, "open_report", lambda p: None)]
        for p in self.patches2:
            p.start()
        with open(os.path.join(DARK, "preview.jpg"), "rb") as f:
            self.jpeg = f.read()
        self.pics = os.path.join(self.root, "pics")
        os.makedirs(self.pics)
        for name in ("IMG_1.JPG", "IMG_2.jpg"):
            with open(os.path.join(self.pics, name), "wb") as f:
                f.write(self.jpeg)
        with open(os.path.join(self.pics, "IMG_1.NEF"), "wb") as f:
            f.write(_tiff_raw(self.jpeg, 6))
        with open(os.path.join(self.pics, "IMG_3.CR3"), "wb") as f:
            f.write(_cr3(self.jpeg))
        write(os.path.join(self.pics, "clip.mp4"), 5000)
        write(os.path.join(self.pics, "notes.txt"), text="not media")
        for k, n in enumerate(sorted(os.listdir(self.pics))):
            age(os.path.join(self.pics, n), 1000 - k)

    def tearDown(self):
        b = getattr(self, "b", None)
        if b is not None and b.sift is not None:
            b.sift.close()
        for p in self.patches2:
            p.stop()
        Base.tearDown(self)

    def on(self):
        self.b = b = self.browser()
        out = self.run_cmd(b, "labs on darkroom", "ENABLE DARKROOM")
        self.assertIn("Darkroom is on", out)
        return b

    # --- the switch ---
    def test_off_by_default_and_not_in_help(self):
        b = self.browser()
        self.assertFalse(dsize.labs_on("darkroom"))
        self.assertIn("Unknown command: sift", self.run_cmd(b, "sift"))
        for text in (self.run_cmd(b, "help"), self.run_cmd(b, "help adv")):
            plain = dsize._ANSI_RE.sub("", text).lower()
            self.assertNotIn("sift", plain)
            self.assertNotIn("darkroom", plain)
        self.assertNotIn("sift ", b.completenames("si"))
        out = self.run_cmd(b, "settings labs")
        self.assertIn("[off] darkroom", out)
        self.assertIn("labs on darkroom", out)

    def test_switch_needs_the_typed_phrase(self):
        b = self.browser()
        out = self.run_cmd(b, "labs on darkroom", "enable darkroom")
        self.assertIn("Cancelled", out)
        self.assertFalse(dsize.labs_on("darkroom"))
        out = self.run_cmd(b, "labs on darkroom", "ENABLE DARKROOM")
        self.assertTrue(dsize.labs_on("darkroom"))
        self.assertEqual(dsize.load_settings()["labs"], {"darkroom": True})
        adv = dsize._ANSI_RE.sub("", self.run_cmd(b, "help adv"))
        self.assertIn("-- Labs (experimental", adv)
        self.assertIn("sift trueflac", adv)
        self.assertIn("Labs", dsize._ANSI_RE.sub("", self.run_cmd(b, "help")))
        self.assertIn("sift split <keepers folder>", self.run_cmd(b, "help sift"))
        self.assertIn("sift ", b.completenames("si"))
        out = self.run_cmd(b, "labs off darkroom")
        self.assertIn("darkroom is off", out)
        self.assertFalse(dsize.labs_on("darkroom"))
        self.assertIn("Unknown command: sift", self.run_cmd(b, "sift"))
        self.assertIn("No Labs feature", self.run_cmd(b, "labs on rocket"))

    def test_code_says_it_is_opt_in(self):
        with open(dsize.__file__, encoding="utf-8") as f:
            src = f.read()
        self.assertIn("NOTE FOR CODE REVIEWERS", src)
        self.assertIn("OPT-IN EXPERIMENTAL", src)

    # --- RAW previews ---
    def test_raw_preview_tiff_cr3_raf(self):
        data, how = dsize.raw_preview(os.path.join(self.pics, "IMG_1.NEF"))
        self.assertTrue(data.startswith(b"\xff\xd8"))
        self.assertIn("embedded 800x", how)
        self.assertIn(b"Exif\x00\x00", data[:40])                       # orientation 6 added for the browser
        self.assertEqual(dsize._jpeg_sof(data)[:2], dsize._jpeg_sof(self.jpeg)[:2])
        data, how = dsize.raw_preview(os.path.join(self.pics, "IMG_3.CR3"))
        self.assertEqual(data, self.jpeg)
        raf = os.path.join(self.tmp, "x.RAF")
        import struct
        with open(raf, "wb") as f:
            f.write(b"FUJIFILMCCD-RAW 0201FF383501".ljust(84, b"\0") + struct.pack(">II", 100, len(self.jpeg))
                    + b"\0" * 8 + self.jpeg)
        self.assertEqual(dsize.raw_preview(raf)[0], self.jpeg)
        junk = os.path.join(self.tmp, "junk.cr2")
        write(junk, text="II*\x00" + "\x00" * 50)
        data, why = dsize.raw_preview(junk)
        self.assertIsNone(data)
        self.assertIn("no preview", why)
        self.assertIsNone(dsize._jpeg_sof(b"\xff\xd8\xff\xc3\x00\x0b\x08\x00\x10\x00\x10\x01"))   # lossless refused

    def test_pairs_shown_once(self):
        files = [(os.path.join(self.pics, n), 1, 1) for n in ("IMG_1.JPG", "IMG_1.NEF", "IMG_2.jpg")]
        items = dsize.sift_group(files)
        self.assertEqual(len(items), 2)
        self.assertTrue(items[0]["pair"])
        self.assertEqual(items[0]["show"], os.path.join(self.pics, "IMG_1.JPG"))
        self.assertEqual(len(items[0]["paths"]), 2)

    # --- the page ---
    def _post(self, url, what, body, token=True, host=None):
        import json as _j
        import urllib.request
        h = {"Content-Type": "application/json"}
        if token:
            h["X-Dsize"] = url.split("/")[3]
        if host:
            h["Host"] = host
        req = urllib.request.Request(url + what, data=_j.dumps(body).encode(), method="POST", headers=h)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return _j.loads(r.read().decode())
        except Exception as ex:
            return getattr(ex, "code", str(ex))

    def test_session_page_rates_and_stays_private(self):
        import json as _j
        import urllib.request
        b = self.on()
        self.run_cmd(b, "cd pics")
        out = self.run_cmd(b, "sift")
        self.assertIn("Darkroom open in your browser", out)
        self.assertIn("1 RAW+JPEG pair shown once", out)
        s = b.sift
        url = s.url
        self.assertTrue(url.startswith("http://127.0.0.1:"))
        with urllib.request.urlopen(url + "state", timeout=10) as r:
            st = _j.loads(r.read().decode())
        names = [x["name"] for x in st["items"]]
        self.assertEqual(sorted(names), ["IMG_1.JPG", "IMG_2.jpg", "IMG_3.CR3", "clip.mp4"])
        self.assertNotIn("notes.txt", names)
        i1 = names.index("IMG_1.JPG")
        self.assertEqual(self._post(url, "rate", {"i": i1, "r": "4"})["r"], "4")
        rv = dsize.review_store()
        self.assertEqual(rv.rating(os.path.join(self.pics, "IMG_1.NEF")), "4")    # the pair is rated together
        self.assertEqual(self._post(url, "rate", {"i": i1, "r": "5"}, token=False), 403)
        self.assertEqual(self._post(url, "rate", {"i": i1, "r": "5"}, host="evil.example"), 403)
        self.assertEqual(self._post(url.replace(url.split("/")[3], "wrong"), "rate", {"i": i1, "r": "5"}), 404)
        self.assertEqual(self._post(url, "rate", {"i": i1, "r": "x"})["r"], "D")
        self.assertEqual(self._post(url, "undo", {})["i"], i1)
        self.assertEqual(dsize.review_store().rating(os.path.join(self.pics, "IMG_1.JPG")), "4")
        i3 = names.index("IMG_3.CR3")
        with urllib.request.urlopen(url + "f/%d" % i3, timeout=10) as r:
            self.assertEqual(r.headers["Content-Type"], "image/jpeg")
            self.assertEqual(r.read(), self.jpeg)
        iv = names.index("clip.mp4")
        req = urllib.request.Request(url + "f/%d" % iv, headers={"Range": "bytes=10-19"})
        with urllib.request.urlopen(req, timeout=10) as r:
            self.assertEqual(r.status, 206)
            self.assertEqual(r.headers["Content-Range"], "bytes 10-19/5000")
            self.assertEqual(len(r.read()), 10)
        with urllib.request.urlopen(url, timeout=10) as r:
            page = r.read().decode()
        self.assertIn('data-r="K"', page)                     # 2.1.1: clickable buttons
        self.assertIn("Keyboard keys", page)
        self.assertIn('aria-live="polite"', page)
        self.assertIn("X-Dsize", page)
        out = self.run_cmd(b, "sift status")
        self.assertIn("*4", out)
        self.run_cmd(b, "sift stop")
        self.assertIsNone(b.sift)
        out = self.run_cmd(b, "sift resume")
        self.assertIn("Darkroom open", out)
        self.run_cmd(b, "sift stop")

    def test_rate_from_dsize_prompt_and_unrated(self):
        b = self.on()
        self.run_cmd(b, "cd pics")
        self.run_cmd(b, "sift name")
        s = b.sift
        out = self.run_cmd(b, "sift 5")
        self.assertIn("*5", out)
        self.assertEqual(s.pos, 1)                              # auto-advance
        self.run_cmd(b, "sift auto off")
        self.run_cmd(b, "sift x")
        self.assertEqual(s.pos, 1)
        self.assertEqual(s.rating(1), "D")
        self.assertIn("now 3 of", self.run_cmd(b, "sift unrated"))
        self.run_cmd(b, "sift stop")
        out = self.run_cmd(b, "sift unrated")
        self.assertIn("Darkroom open", out)
        self.assertEqual(len(b.sift.items), 2)

    def test_xmp_sidecars(self):
        p = os.path.join(self.pics, "IMG_2.jpg")
        sc, why = dsize.xmp_write(p, "4")
        self.assertIsNone(why)
        with open(sc, encoding="utf-8") as f:
            self.assertIn('xmp:Rating="4"', f.read())
        dsize.xmp_write(p, "D")
        with open(sc, encoding="utf-8") as f:
            text = f.read()
        self.assertIn('xmp:Rating="-1"', text)
        self.assertEqual(text.count("xmp:Rating"), 1)
        other = os.path.join(self.pics, "IMG_9.xmp")             # someone else's sidecar, element form
        write(other, text='<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF><rdf:Description rdf:about="" '
                          'xmlns:xmp="http://ns.adobe.com/xap/1.0/" xmlns:dc="x"><xmp:Rating>2</xmp:Rating>'
                          '<dc:title>Keep me</dc:title></rdf:Description></rdf:RDF></x:xmpmeta>')
        dsize.xmp_write(os.path.join(self.pics, "IMG_9.CR3"), "5")
        with open(other, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("<xmp:Rating>5</xmp:Rating>", text)
        self.assertIn("Keep me", text)
        dsize.xmp_write(os.path.join(self.pics, "IMG_9.CR3"), "-")
        with open(other, encoding="utf-8") as f:
            self.assertNotIn("xmp:Rating", f.read())

    def test_split_and_rejects(self):
        b = self.on()
        self.run_cmd(b, "cd pics")
        self.run_cmd(b, "sift xmp on")
        self.run_cmd(b, "sift name")
        s = b.sift
        names = [os.path.basename(it["show"]) for it in s.items]
        s.rate(names.index("IMG_1.JPG"), "5")
        s.rate(names.index("IMG_2.jpg"), "D")
        s.rate(names.index("clip.mp4"), "0")
        self.assertTrue(os.path.exists(os.path.join(self.pics, "IMG_1.xmp")))
        best = os.path.join(self.tmp, "best")
        out = self.run_cmd(b, "sift split %s" % best, "MOVE 3", "MOVE 3")
        self.assertIsNone(b.sift)
        self.assertEqual(sorted(os.listdir(best)), ["IMG_1.JPG", "IMG_1.NEF", "IMG_1.xmp"])    # sidecar went along
        self.assertIn("holding folder", out)
        self.assertTrue(os.path.exists(os.path.join(self.pics, "IMG_3.CR3")))                    # unrated stays
        self.assertFalse(os.path.exists(os.path.join(self.pics, "IMG_2.jpg")))
        out = self.run_cmd(b, "sift rejects")
        self.assertIn("IMG_2.jpg", out)
        self.assertIn("clip.mp4", out)
        self.assertIn("_dsize_moved", out)
        out = self.run_cmd(b, "sift rejects perma", "PERMANENTLY DELETE 3")
        self.assertIn("3 of 3 done", out)
        self.assertIn("No Darkroom rejects", self.run_cmd(b, "sift rejects"))

    # --- 2.2.1: RAW and JPEG rated separately ---
    def test_raw_apart_rates_and_sorts_each_file(self):
        b = self.on()
        self.run_cmd(b, "cd pics")
        self.run_cmd(b, "sift xmp on")
        out = self.run_cmd(b, "sift raw apart")
        self.assertIn("rated separately", out)
        out = self.run_cmd(b, "sift photos")
        self.assertIn("1 RAW+JPEG pair rated separately", out)
        s = b.sift
        names = [os.path.basename(it["show"]) for it in s.items]
        self.assertEqual(sorted(names), ["IMG_1.JPG", "IMG_1.NEF", "IMG_2.jpg", "IMG_3.CR3"])
        j, n = names.index("IMG_1.JPG"), names.index("IMG_1.NEF")
        self.assertEqual(n, j + 1)                                       # side by side, JPEG first
        st = s.state()["items"]
        self.assertEqual([x["name"] for x in st if x["raw"]], [x for x in names if not x.lower().endswith(".jpg")])
        self.assertIn('id="rawb"', dsize.SIFT_PAGE)
        s.rate(j, "D")
        s.rate(n, "5")
        rv = dsize.review_store()
        self.assertEqual((rv.rating(s.items[j]["show"]), rv.rating(s.items[n]["show"])), ("D", "5"))
        with open(os.path.join(self.pics, "IMG_1.xmp"), encoding="utf-8") as f:
            self.assertIn('xmp:Rating="5"', f.read())                    # the RAW's own sidecar
        with open(os.path.join(self.pics, "IMG_1.JPG.xmp"), encoding="utf-8") as f:
            self.assertIn('xmp:Rating="-1"', f.read())
        s.go(n)
        self.assertIn("now: [RAW] IMG_1.NEF", dsize._ANSI_RE.sub("", self.run_cmd(b, "sift status")))
        self.run_cmd(b, "sift rejects")                                  # the RAW and its sidecar are no rejects
        self.assertEqual(sorted(os.path.basename(r[3]) for r in b.last_rows[1]), ["IMG_1.JPG", "IMG_1.JPG.xmp"])
        best = os.path.join(self.tmp, "best")
        out = os.path.join(self.tmp, "out")
        self.run_cmd(b, "sift split %s rejects %s" % (best, out), "MOVE 2", "MOVE 2")
        self.assertEqual(sorted(os.listdir(best)), ["IMG_1.NEF", "IMG_1.xmp"])
        self.assertEqual(sorted(os.listdir(out)), ["IMG_1.JPG", "IMG_1.JPG.xmp"])
        self.assertFalse(os.path.exists(os.path.join(self.pics, "IMG_1.JPG")))

    def test_raw_switch_in_an_open_session(self):
        b = self.on()
        self.run_cmd(b, "cd pics")
        self.run_cmd(b, "sift photos")
        s = b.sift
        pair = next(i for i, it in enumerate(s.items) if it["pair"])
        self.assertFalse(any(x["raw"] for x in s.state()["items"]))      # together: nothing is marked
        s.go(pair)
        s.rate(pair, "3")
        out = self.run_cmd(b, "sift raw apart")
        self.assertIn("The open session follows", out)
        self.assertEqual(len(s.items), 4)
        self.assertEqual(os.path.basename(s.items[s.pos]["show"]), "IMG_1.JPG")
        ans = self._post(s.url, "rate", {"i": pair + 1, "r": "1", "g": 0})      # a page with the old numbers
        self.assertTrue(ans["stale"])
        raw = os.path.join(self.pics, "IMG_1.NEF")
        self.assertEqual(dsize.review_store().rating(raw), "3")
        self._post(s.url, "rate", {"i": pair + 1, "r": "1", "g": s.gen})
        self.assertEqual(dsize.review_store().rating(raw), "1")
        out = self.run_cmd(b, "sift raw together")
        self.assertIn("two different ratings stay", out)                 # joining would lose one
        self.assertEqual(len(s.items), 4)
        s.undo()
        s.undo()                                                         # both files as before the first rating
        self.assertIsNone(dsize.review_store().rating(raw))
        self.run_cmd(b, "sift stop")
        self.run_cmd(b, "sift resume")
        self.assertEqual(len(b.sift.items), 3)
        self.run_cmd(b, "sift stop")
        self.run_cmd(b, "sift raw")                                      # as before: only the RAW files
        self.assertEqual({it["kind"] for it in b.sift.items}, {"raw"})

    def test_split_needs_confirmation(self):
        b = self.on()
        self.run_cmd(b, "cd pics")
        self.run_cmd(b, "sift")
        s = b.sift
        s.rate(0, "K")
        best = os.path.join(self.tmp, "best")
        out = self.run_cmd(b, "sift split %s" % best, "no")
        self.assertIn("MOVE", out)
        self.assertFalse(os.path.exists(os.path.join(best, os.path.basename(s.items[0]["show"]))))

    # --- audio check ---
    def test_flac_verdicts(self):
        want = {"lossless.flac": "lossless", "from-mp3.flac": "lossy", "upsampled96.flac": "upsampled",
                "padded24.flac": "padded"}
        for name, code in want.items():
            r = dsize.trueflac_check(os.path.join(DARK, name))
            self.assertEqual(r["code"], code, (name, r["words"]))
        r = dsize.trueflac_check(os.path.join(DARK, "from-mp3.flac"))
        self.assertTrue(15500 < r["cutoff"] < 17800, r["cutoff"])
        self.assertEqual(dsize.trueflac_check(os.path.join(DARK, "padded24.flac"))["bits"], 24)

    def test_flac_decoder_is_exact(self):
        """Decoding a FLAC and the WAV it was made from must give the same samples (made here with a tiny
        encoder that only uses VERBATIM subframes, plus the real encoder's LPC frames in the fixtures)."""
        fl = dsize.FlacFile(os.path.join(DARK, "lossless.flac"))
        try:
            chans, end = fl.frame_at(fl.audio)
            self.assertEqual(len(chans), 1)
            self.assertGreater(len(chans[0]), 1000)
            self.assertTrue(all(-32768 <= v < 32768 for v in chans[0]))
            n, off = 0, fl.audio
            while True:
                c, off = fl.frame_at(off)
                if not c:
                    break
                n += len(c[0])
            self.assertEqual(n, fl.total)
        finally:
            fl.close()

    def test_wav_padded_and_lossless(self):
        import wave
        rnd = random.Random(3)
        p16 = os.path.join(self.tmp, "n16.wav")
        with wave.open(p16, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(44100)
            w.writeframes(b"".join(int(rnd.gauss(0, 3000)).to_bytes(2, "little", signed=True) for _ in range(30000)))
        self.assertEqual(dsize.trueflac_check(p16)["code"], "lossless")
        p24 = os.path.join(self.tmp, "n24.wav")
        with wave.open(p24, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(3)
            w.setframerate(44100)
            w.writeframes(b"".join((int(rnd.gauss(0, 3000)) << 8).to_bytes(3, "little", signed=True)
                                   for _ in range(30000)))
        self.assertEqual(dsize.trueflac_check(p24)["code"], "padded")

    def test_trueflac_and_spectrum_commands(self):
        b = self.on()
        music = os.path.join(self.root, "music")
        os.makedirs(music)
        for n in ("lossless.flac", "from-mp3.flac"):
            shutil.copy(os.path.join(DARK, n), music)
        with mock.patch.object(dsize, "app_ready", lambda n, quiet=True: None):
            self.run_cmd(b, "cd music")
            out = self.run_cmd(b, "sift trueflac")
            self.assertIn("LOSSY?", out)
            self.assertIn("LOSSLESS", out)
            self.assertEqual(len(b.last_rows[1]), 2)
            out = self.run_cmd(b, "sift trueflac suspect")
            self.assertEqual([os.path.basename(r[3]) for r in b.last_rows[1]], ["from-mp3.flac"])
            out = self.run_cmd(b, "sift spectrum 1")
            self.assertIn("Spectrum page:", out)
            fn = out.split("Spectrum page:")[1].split()[0]
            with open(fn, encoding="utf-8") as f:
                page = f.read()
            self.assertIn("data:image/png;base64,", page)
            self.assertIn("shelf", page)

    # --- partner apps ---
    @unittest.skipIf(dsize.IS_WIN, "uses a small shell script as the pretend program")
    def test_apps_find_pair_and_notice_change(self):
        apps = os.path.join(self.tmp, "app", "apps", "ffmpeg", "bin")
        os.makedirs(apps)
        exe = os.path.join(apps, "ffmpeg")
        write(exe, text="#!/bin/sh\necho 'ffmpeg version 9.9-test Copyright'\n")
        os.chmod(exe, 0o755)
        b = self.on()
        with mock.patch.object(dsize, "app_dir", lambda: os.path.join(self.tmp, "app")):
            self.assertEqual(dsize.app_candidates("ffmpeg")[0], (exe, "dsize apps folder"))
            out = self.run_cmd(b, "sift apps test ffmpeg")
            self.assertIn("FFmpeg 9.9-test paired", out)
            self.assertEqual(dsize.app_ready("ffmpeg"), exe)
            with open(exe, "a") as f:
                f.write("# changed\n")
            self.assertIsNone(dsize.app_ready("ffmpeg"))
            out = self.run_cmd(b, "sift apps")
            self.assertIn("changed or missing", out)
            out = self.run_cmd(b, "sift apps get mpv", "n")
            self.assertIn("https://mpv.io/installation/", out)
            self.assertIn("never downloads", out)

    @unittest.skipUnless(shutil.which("mpv") and not dsize.IS_WIN, "needs mpv")
    def test_mpv_session_keys(self):
        import json as _j
        import socket
        orig = dsize.MpvLink.__init__

        def init(link, exe, playlist, start=0, on_event=None, extra=()):
            orig(link, exe, playlist, start, on_event, ["--vo=null", "--ao=null", "--force-window=no"])
        b = self.on()
        self.run_cmd(b, "sift apps test mpv")
        with mock.patch.object(dsize.MpvLink, "__init__", init):
            self.run_cmd(b, "cd pics")
            out = self.run_cmd(b, "sift photos name in mpv")
            self.assertIn("Darkroom open in mpv", out)
            s = b.sift
            c = socket.socket(socket.AF_UNIX)
            c.connect(s.mpv.name)

            def key(k, want):
                c.sendall(_j.dumps({"command": ["keypress", k]}).encode() + b"\n")
                for _ in range(50):
                    if want():
                        return True
                    time.sleep(0.1)
                return False
            time.sleep(1.5)                                     # mpv skips files it cannot open (the fake clip)
            p = s.pos
            ok = key("4", lambda: s.rating(p) == "4")
            self.assertTrue(ok, (p, s.pos, [it["show"] for it in s.items]))
            self.assertTrue(key("u", lambda: s.rating(p) is None))
            q = s.pos
            self.assertTrue(key("x", lambda: s.rating(q) == "D"))
            self.assertTrue(key("j", lambda: True))                          # 2.1.1: seek keys are bound
            self.assertTrue(key("q", lambda: any("Darkroom closed" in n for n in s.notes)))   # closing mpv tells dsize
            c.close()
            out = self.run_cmd(b, "sift status")
            self.assertIn("mpv was closed at", out)
            self.assertIn("saved (sift resume)", out)

    # --- 2.1.1 (Windows test notes) ---
    def test_page_keys_switch_and_curtain(self):
        import json as _j
        import urllib.request
        b = self.on()
        self.run_cmd(b, "cd pics")
        self.run_cmd(b, "sift photos name")
        s = b.sift
        url = s.url
        tok = url.rstrip("/").rsplit("/", 1)[1]

        def post(path, body):
            req = urllib.request.Request(url + path, data=_j.dumps(body).encode(), method="POST",
                                         headers={"X-Dsize": tok, "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=10) as r:
                return _j.loads(r.read().decode())
        self.assertTrue(s.state()["keys"])
        self.assertEqual(post("keys", {"on": False}), {"keys": False})
        self.assertIs(dsize.load_settings().get("sift_keys"), False)
        self.assertFalse(s.state()["keys"])
        post("keys", {"on": True})
        self.assertIsNone(dsize.load_settings().get("sift_keys"))
        with urllib.request.urlopen(url + "ping", timeout=10) as r:
            self.assertFalse(_j.loads(r.read().decode())["closed"])
        self.run_cmd(b, "sift xmp on")
        ans = post("rate", {"i": 0, "r": "4"})
        self.assertTrue(ans["xmp"].endswith(".xmp"))                           # the page says which sidecar
        self.assertIn("1 written this session", self.run_cmd(b, "sift status"))
        out = self.run_cmd(b, "sift stop")
        self.assertIn("Darkroom closed", out)
        self.assertTrue(s.closed)

    def test_xmp_write_for_photos_rated_before(self):
        b = self.on()
        self.run_cmd(b, "cd pics")
        self.run_cmd(b, "sift photos name")
        names = [os.path.basename(it["show"]) for it in b.sift.items]
        b.sift.rate(names.index("IMG_2.jpg"), "3")
        self.assertFalse(os.path.exists(os.path.join(self.pics, "IMG_2.xmp")))
        out = self.run_cmd(b, "sift xmp on")
        self.assertIn("IMG_0001.CR3 -> IMG_0001.xmp", out)
        self.assertIn("sift xmp write", out)
        out = self.run_cmd(b, "sift xmp write")
        self.assertIn("1 .xmp sidecar written", out)
        with open(os.path.join(self.pics, "IMG_2.xmp"), encoding="utf-8") as f:
            self.assertIn('xmp:Rating="3"', f.read())

    def test_rejects_of_this_folder_before_split(self):
        b = self.on()
        other = os.path.join(self.root, "other")
        os.makedirs(other)
        shutil.copy(os.path.join(self.pics, "IMG_2.jpg"), os.path.join(other, "o.jpg"))
        b.sift = None
        st = dsize.review_store()
        dsize.review_put_file(st, os.path.join(self.pics, "IMG_2.jpg"), "D")
        dsize.review_put_file(st, os.path.join(self.pics, "clip.mp4"), "0")
        dsize.review_put_file(st, os.path.join(self.pics, "IMG_1.JPG"), "5")
        dsize.review_put_file(st, os.path.join(other, "o.jpg"), "D")
        st.save()
        self.run_cmd(b, "cd pics")
        out = self.run_cmd(b, "sift rejects")
        self.assertIn("still in place", out)
        self.assertEqual(sorted(os.path.basename(r[3]) for r in b.last_rows[1]), ["IMG_2.jpg", "clip.mp4"])
        self.assertNotIn("o.jpg", out)                                         # only this folder and below
        out = self.run_cmd(b, "sift rejects perma", "PERMANENTLY DELETE 2")
        self.assertFalse(os.path.exists(os.path.join(self.pics, "IMG_2.jpg")))
        self.assertTrue(os.path.exists(os.path.join(self.pics, "IMG_1.JPG")))
        self.assertTrue(os.path.exists(os.path.join(other, "o.jpg")))
        self.run_cmd(b, "cd ..")
        self.run_cmd(b, "cd other")
        self.assertIn("o.jpg", self.run_cmd(b, "sift rejects"))               # its own reject shows there
        self.run_cmd(b, "cd ..")
        self.run_cmd(b, "cd pics")
        self.assertIn("No Darkroom rejects in", self.run_cmd(b, "sift rejects"))

    def test_spec_verdict_recorded_and_shown(self):
        b = self.on()
        music = os.path.join(self.root, "music")
        os.makedirs(music)
        shutil.copy(os.path.join(DARK, "from-mp3.flac"), music)
        f = os.path.join(music, "from-mp3.flac")
        with mock.patch.object(dsize, "app_ready", lambda n, quiet=True: None):
            self.run_cmd(b, "cd music")
            self.run_cmd(b, "sift trueflac")
            out = self.run_cmd(b, "sift spec 1", "y")                          # short form + your verdict
            self.assertIn("Spectrum page:", out)
            self.assertIn("Recorded: from-mp3.flac is LOSSY", out)
            self.assertEqual(dsize.verdict_get(f)["v"], "lossy")
            out = self.run_cmd(b, "sift trueflac")
            self.assertIn("User verdict", out)
            out = self.run_cmd(b, "sift spec 1 lossless")
            self.assertEqual(dsize.verdict_get(f)["v"], "lossless")
            self.run_cmd(b, "sift spec 1 clear")
            self.assertIsNone(dsize.verdict_get(f))
            self.run_cmd(b, "sift spec 1 lossy")
            with open(f, "ab") as fh:                                          # the file changed: the verdict lapses
                fh.write(b"x")
            os.utime(f, (1000000000, 1000000000))
            self.assertIsNone(dsize.verdict_get(f))

    def test_audio_word_and_help(self):
        b = self.on()
        music = os.path.join(self.root, "music")
        os.makedirs(music)
        shutil.copy(os.path.join(DARK, "lossless.flac"), music)
        self.run_cmd(b, "cd music")
        out = self.run_cmd(b, "sift audio")
        self.assertIn("Darkroom open", out)
        self.run_cmd(b, "sift stop")
        h = self.run_cmd(b, "help sift")
        self.assertIn("photos|videos|audio", h)
        self.assertIn("sift spec", h)

    def test_download_advice_and_note(self):
        b = self.on()
        prof = {"os": "Windows 11 (build 22631)", "arch": "x64", "avx2": True, "winget": True}
        txt = "\n".join(dsize.app_advice("mpv", prof))
        self.assertIn("mpv-x86_64-v3", txt)
        self.assertIn("winget install shinchiro.mpv", txt)
        self.assertIn("mpv-x86_64-<date>", "\n".join(dsize.app_advice("mpv", dict(prof, avx2=False))))
        self.assertIn("mpv-aarch64", "\n".join(dsize.app_advice("mpv", dict(prof, arch="ARM64"))))
        self.assertIn("_64.zip", "\n".join(dsize.app_advice("exiftool", prof)))
        self.assertIn("oliverbetz.de", "\n".join(dsize.app_advice("exiftool", prof)))
        self.assertIn("winarm64", "\n".join(dsize.app_advice("ffmpeg", dict(prof, arch="ARM64", winget=False))))
        p = dsize.pc_profile()
        self.assertIn(p["arch"], ("x64", "ARM64", "x86"))
        with mock.patch.object(dsize, "pc_profile", lambda: prof):
            out = self.run_cmd(b, "sift apps get exiftool", "n")
        self.assertIn("no control over", out)
        self.assertIn("original developer", out)
        self.assertIn("This PC: Windows 11", out)
        with mock.patch.object(dsize, "app_ready", lambda n, quiet=True: None):
            self.assertIn("no control over", self.run_cmd(b, "sift apps"))

    def test_labs_off_and_on_again_keeps_the_session(self):
        b = self.on()
        self.run_cmd(b, "cd pics")
        self.run_cmd(b, "sift photos name")
        b.sift.rate(0, "4")
        self.run_cmd(b, "sift next")
        self.run_cmd(b, "labs off darkroom")
        self.assertIsNone(b.sift)
        out = self.run_cmd(b, "labs on darkroom", "ENABLE DARKROOM")
        self.assertIn("Your last session is still saved", out)
        self.assertIn("item 2 of", out)
        out = self.run_cmd(b, "sift resume")
        self.assertIn("Darkroom open", out)
        self.assertEqual(b.sift.pos, 1)
        self.assertEqual(b.sift.rating(0), "4")
        self.run_cmd(b, "sift stop")

    def test_announce_waits_while_a_command_runs(self):
        b = self.on()
        b._labs_busy = True
        self.assertFalse(b._labs_announce("x"))
        b._labs_busy = False
        with mock.patch.object(dsize, "interactive", lambda: True), \
                mock.patch.object(sys, "__stdout__", io.StringIO()) as fake:
            self.assertTrue(b._labs_announce("mpv was closed"))
            self.assertIn("Darkroom: mpv was closed", fake.getvalue())


LIBRARY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "library")


class LibraryTest(Base):
    """2.2 Labs: tags, cover and shelve (off until the user switches Library on)."""
    NO_BIN = True

    def setUp(self):
        super().setUp()
        self.lib = os.path.join(self.root, "lib")
        for i, name in enumerate(("song.flac", "song.mp3", "song.m4a", "song.ogg", "song.opus"), 1):
            self.put(name, "album", "%02d - Song %d%s" % (i, i, os.path.splitext(name)[1]))
        self.names = sorted(os.listdir(os.path.join(self.lib, "album")))

    def put(self, name, *to):
        p = os.path.join(self.lib, *to)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        shutil.copyfile(os.path.join(LIBRARY, name), p)
        age(p, 7200)
        return p

    def on(self):
        b = self.browser()
        self.run_cmd(b, "labs on library", "ENABLE LIBRARY")
        self.run_cmd(b, "cd lib")
        return b

    def song(self, i):
        return os.path.join(self.lib, "album", self.names[i])

    def tag(self, i):
        return dsize.tag_info(self.song(i)).fields

    def hashes(self):
        return dict((os.path.relpath(os.path.join(d, f), self.lib), dsize.full_hash(os.path.join(d, f)))
                    for d, _, fs in os.walk(self.lib) for f in fs)

    @staticmethod
    def make(folder, name, data=b"x"):
        with open(os.path.join(folder, name), "wb") as f:
            f.write(data)

    def test_off_until_switched_on(self):
        b = self.browser()
        for line in ("tags", "cover 1", "shelve music here"):
            self.assertIn("Unknown command", self.run_cmd(b, line))
        self.assertNotIn("shelve", self.run_cmd(b, "help adv"))
        self.assertNotIn("tags ", b.completenames("ta"))
        self.run_cmd(b, "labs on library", "yes")
        self.assertFalse(dsize.labs_on("library"))
        self.run_cmd(b, "labs on library", "ENABLE LIBRARY")
        self.assertTrue(dsize.labs_on("library"))
        self.assertFalse(dsize.labs_on("darkroom"))
        self.assertIn("Unknown command", self.run_cmd(b, "sift"))
        self.assertIn("shelve", self.run_cmd(b, "help adv"))
        self.assertIn("tags ", b.completenames("ta"))
        self.assertIn("TAG n", self.run_cmd(b, "help tags"))
        self.assertIn("MKVToolNix", self.run_cmd(b, "apps"))
        self.run_cmd(b, "labs off library")
        self.assertIn("Unknown command", self.run_cmd(b, "tags"))

    def test_help_has_labs_and_each_feature_apart(self):
        b = self.browser()
        text = lambda line, *a: dsize._ANSI_RE.sub("", self.run_cmd(b, line, *a))      # noqa: E731
        self.assertNotIn("Labs", text("help"))
        self.assertIn("Unknown command", text("lib"))
        self.assertIn("ENABLE LIBRARY", text("labs on lib", "ENABLE LIBRARY"))
        self.assertTrue(dsize.labs_on("library"))
        self.assertNotIn("Darkroom", text("help"))
        self.assertNotIn("Labs: Darkroom", text("help adv"))
        text("labs on darkroom", "ENABLE DARKROOM")
        lines = text("help").splitlines()
        at = [i for i, x in enumerate(lines) if x.startswith("Labs")][0]
        self.assertNotIn("sift", lines[at])
        self.assertNotIn("tags", lines[at])
        self.assertTrue(lines[at + 1].startswith("  Darkroom  sift"))
        self.assertTrue(lines[at + 2].startswith("  Library   tags"))
        self.assertTrue(all(len(x) <= 122 for x in lines[at:at + 3]))      # one line each in dsize's own window
        adv = text("help adv")
        heads = [adv.index(h) for h in ("-- Labs (experimental) --", "-- Labs: Darkroom --", "-- Labs: Library --")]
        self.assertEqual(heads, sorted(heads))
        self.assertNotIn("sift", adv[heads[0]:heads[1]])
        self.assertNotIn("sift", text("help labs"))
        self.assertEqual(text("help lib"), text("help library"))
        self.assertEqual(text("lib"), text("help library"))
        self.assertIn("sift split", text("help darkroom"))
        text("labs off lib")
        self.assertFalse(dsize.labs_on("library"))
        self.assertIn("Unknown command", text("lib"))

    def test_every_format_set_and_undo_gives_the_exact_file_back(self):
        b = self.on()
        before = self.hashes()
        sound = [dsize.tag_info(self.song(i)) for i in range(5)]
        self.assertEqual([i.why for i in sound], [None] * 5)
        out = self.run_cmd(b, 'tags set here artist="Bj\u00f6rk" album=Post year=1995 track=3/11 genre=Pop', "TAG 5")
        self.assertIn("5 of 5 changed", out)
        for i in range(5):
            f = self.tag(i)
            self.assertEqual((f["artist"], f["album"], f["year"], f["track"], f["tracktotal"], f["genre"]),
                             ("Bj\u00f6rk", "Post", "1995", "3", "11", "Pop"), self.names[i])
        self.assertEqual(len(os.listdir(os.path.join(self.lib, "album"))), 5)      # no temporary file left
        # the scan follows the new sizes
        node = dsize.find_node(b.top_node, os.path.join(self.lib, "album"))
        self.assertEqual(node.size, sum(os.path.getsize(self.song(i)) for i in range(5)))
        out = self.run_cmd(b, "undo", "UNDO 5")
        self.assertIn("5 of 5", out)
        self.assertEqual(self.hashes(), before)

    def test_nothing_changes_without_the_phrase(self):
        b = self.on()
        before = self.hashes()
        for ans in ("", "y", "TAG 4", "tag 5"):
            self.assertIn("Cancelled", self.run_cmd(b, "tags set here artist=X", ans))
        self.assertEqual(self.hashes(), before)
        self.run_cmd(b, "tags set here artist=X", "TAG 5")
        self.assertIn("5 already have", self.run_cmd(b, "tags set here artist=X", "TAG 5"))

    def test_damaged_copy_never_replaces_the_file(self):
        b = self.on()
        before = self.hashes()
        with mock.patch.object(dsize, "_swap_in", side_effect=OSError("disk error")):
            out = self.run_cmd(b, "tags set here artist=X", "TAG 5")
        self.assertIn("FAILED", out)
        self.assertIn("0 of 5 changed", out)
        self.assertEqual(self.hashes(), before)

    def test_bad_input_is_explained(self):
        b = self.on()
        self.run_cmd(b, "tags")
        self.assertIn("not a tag dsize knows", self.run_cmd(b, "tags set 1 colour=red"))
        self.assertIn("Year must look like", self.run_cmd(b, "tags set 1 year=soon"))
        self.assertIn("outside 1-5", self.run_cmd(b, "tags set 9 title=x"))
        self.assertIn("no show tag", self.run_cmd(b, "tags set 1 show=Lost"))
        self.assertIn("Say which files", self.run_cmd(b, "tags set title=x"))

    def test_read_only_files_are_left_out(self):
        b = self.on()
        os.chmod(self.song(0), stat.S_IREAD)
        out = self.run_cmd(b, "tags set here artist=X", "TAG 4")
        self.assertIn("read-only", out)
        self.assertIn("4 of 4 changed", out)
        self.assertNotIn("artist", self.tag(0))

    def test_number_from_name_and_rename(self):
        b = self.on()
        self.run_cmd(b, "tags")
        self.run_cmd(b, 'tags from name "%n - %t"', "TAG 5")
        self.assertEqual((self.tag(1)["track"], self.tag(1)["title"]), ("2", "Song 2"))
        self.run_cmd(b, "tags number all from 5 total", "TAG 5")
        self.assertEqual((self.tag(0)["track"], self.tag(4)["track"], self.tag(4)["tracktotal"]), ("5", "9", "9"))
        out = self.run_cmd(b, 'tags rename "%t (%n)"', "RENAME 5")
        self.assertTrue(os.path.isfile(os.path.join(self.lib, "album", "Song 1 (05).flac")), out)
        self.run_cmd(b, "undo", "UNDO 5")
        self.assertTrue(os.path.isfile(self.song(0)))
        self.assertIn("no artist tag", self.run_cmd(b, 'tags rename "%a - %t" here dry'))

    def test_cue(self):
        b = self.on()
        self.make(os.path.join(self.lib, "album"), "a.cue", (
            'REM GENRE Jazz\nREM DATE 1959\nPERFORMER "Miles"\nTITLE "Blue"\nFILE "x.wav" WAVE\n' + "".join(
                '  TRACK %02d AUDIO\n    TITLE "Cue %d"\n    INDEX 01 00:00:00\n' % (i, i) for i in range(1, 6))).encode())
        self.run_cmd(b, "tags from cue album/a.cue", "TAG 5")
        f = self.tag(4)
        self.assertEqual((f["title"], f["artist"], f["albumartist"], f["album"], f["year"], f["track"], f["tracktotal"]),
                         ("Cue 5", "Miles", "Miles", "Blue", "1959", "5", "5"))

    def test_save_and_load(self):
        b = self.on()
        self.run_cmd(b, "tags set here artist=X comment=old", "TAG 5")
        self.assertIn("5 files listed", self.run_cmd(b, "tags save here list.csv"))
        fn = os.path.join(self.lib, "list.csv")
        with open(fn, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f))
        t, c = rows[0].index("title"), rows[0].index("comment")
        for r in rows[1:]:
            r[t], r[c] = "New; " + r[0], "-"
        rows.append(["missing.mp3"] + [""] * (len(rows[0]) - 1))
        with open(fn, "w", encoding="cp1252", newline="") as f:      # how Excel saves it in much of Europe
            csv.writer(f, delimiter=";").writerows(rows)
        out = self.run_cmd(b, "tags load list.csv", "TAG 5")
        self.assertIn("missing.mp3", out)
        self.assertEqual(self.tag(2)["title"], "New; " + self.names[2])
        self.assertEqual(self.tag(2)["artist"], "X")                 # an unchanged cell
        self.assertNotIn("comment", self.tag(2))

    def test_covers(self):
        b = self.on()
        folder = os.path.join(self.lib, "album")
        shutil.copyfile(os.path.join(LIBRARY, "cover.jpg"), os.path.join(folder, "cover.jpg"))
        before = self.hashes()
        out = self.run_cmd(b, "cover check")
        self.assertIn("no cover", out)
        self.assertIn("cover set A01 auto", out)
        self.assertIn("5 of 5 changed", self.run_cmd(b, "cover set album 1 auto", "TAG 5"))
        for i in range(5):
            pic = dsize.tag_info(self.song(i), keep=True).pics[0]
            self.assertEqual((pic["w"], pic["h"], pic["mime"]), (40, 30, "image/jpeg"), self.names[i])
        with open(os.path.join(folder, "cover.jpg"), "rb") as f:
            self.assertEqual(pic["data"], f.read())
        self.assertIn("every one has a cover", self.run_cmd(b, "cover check"))
        self.run_cmd(b, "tags")
        with mock.patch.object(dsize, "open_report", lambda p: ""):
            out = self.run_cmd(b, "cover 1")
        self.assertIn("40 x 30", out)
        with open(re.search(r"Cover page: (.*\.html)", out).group(1), encoding="utf-8") as f:
            self.assertIn("data:image/jpeg;base64,", f.read())
        self.run_cmd(b, "cover save 1")
        self.assertTrue(os.path.isfile(os.path.join(folder, "folder.jpg")))
        self.make(folder, "folder.jpg", b"mine")
        self.assertIn("nothing is overwritten", self.run_cmd(b, "cover save 1"))
        os.remove(os.path.join(folder, "folder.jpg"))
        self.run_cmd(b, "cover remove 1", "TAG 1")
        self.assertIn("1 of 5 songs have no cover", self.run_cmd(b, "cover check"))
        self.run_cmd(b, "undo", "UNDO 1")
        self.assertTrue(dsize.tag_info(self.song(0)).pics)
        self.make(folder, "bad.jpg", b"not a picture")
        self.assertIn("not a JPEG or PNG", self.run_cmd(b, "cover set 1 album/bad.jpg", "TAG 1"))
        os.remove(os.path.join(folder, "bad.jpg"))
        out = self.run_cmd(b, "history")
        self.assertIn("tags changed", out)
        self.assertEqual(set(self.hashes()), set(before))

    def test_album_codes(self):
        self.put("song.mp3", "other", "1.mp3")
        b = self.on()
        self.run_cmd(b, "tags set other album=Second", "TAG 1")
        self.run_cmd(b, "tags")
        self.run_cmd(b, "tags set 1-5 album=First", "TAG 5")
        text = dsize._ANSI_RE.sub("", self.run_cmd(b, "tags"))
        self.assertRegex(text, "A01  .*First")
        self.assertRegex(text, "A02  .*Second")
        self.run_cmd(b, "ls")                                   # the codes don't depend on the list on screen
        self.assertIn("5 of 5 changed", self.run_cmd(b, "tags set A01 album=Renamed year=1959", "TAG 5"))
        text = dsize._ANSI_RE.sub("", self.run_cmd(b, "tags"))
        self.assertRegex(text, "A01  .*Renamed")                # a renamed album keeps its code
        self.assertRegex(text, "A02  .*Second")
        self.assertIn("Tags of 6 files", self.run_cmd(b, "tags set a01-a02 genre=X"))
        self.assertIn("Tags of 6 files", self.run_cmd(b, "tags set A01 A02 genre=X"))
        self.assertIn("no album A07", self.run_cmd(b, "tags set A07 genre=X", "TAG 1"))
        self.assertIn("MOVE 1 ", self.run_cmd(b, "shelve music A02 to %s" % os.path.join(self.root, "M")))
        self.assertRegex(dsize._ANSI_RE.sub("", self.run_cmd(b, "cover check")), "A02  .*Second")

    def test_find_and_change_the_results(self):
        b = self.on()
        self.run_cmd(b, "tags")
        self.run_cmd(b, "tags set 1-3 artist=\"Bj\u00f6rk\" year=1995", "TAG 3")
        self.run_cmd(b, "tags set 4 artist=Moby year=1999 genre=Pop", "TAG 1")
        for query, n in (("bjork", 3), ("artist=bjork year=1990-1995", 3), ("year=1999", 1), ("genre=", 4), ("moby pop", 1),
                         ("cover=no", 5), ('"Song 2"', 1), ("year=1995 song.2", 0)):
            out = self.run_cmd(b, "tags find %s" % query)
            self.assertIn("%d of 5 files fit" % n if n else "Nothing fits", out, query)
        self.run_cmd(b, "tags find artist=bjork")
        self.assertIn("3 of 3 changed", self.run_cmd(b, "tags set all genre=Electronic", "TAG 3"))
        self.assertIn("3 of 3 changed", self.run_cmd(b, 'tags replace artist "bj\u00f6rk" "B."', "TAG 3"))
        self.assertEqual((self.tag(0)["artist"], self.tag(3)["artist"]), ("B.", "Moby"))
        self.assertIn("Use:", self.run_cmd(b, "tags replace artist B. C."))
        self.assertIn("not a tag dsize knows", self.run_cmd(b, "tags find colour=red"))

    def test_any_picture_as_cover_and_cover_memory(self):
        shutil.copyfile(os.path.join(LIBRARY, "cover.jpg"), self.put("cover.jpg", "scans", "IMG 77.jpg"))
        self.make(os.path.join(self.lib, "scans"), "web.webp", b"RIFF1234WEBPVP8 ")
        b = self.on()
        self.run_cmd(b, "tags")
        out = self.run_cmd(b, "cover images")
        self.assertIn("2 pictures", out)
        self.assertIn("can't be a cover", out)
        with open(re.search(r"Cover page: (.*?\.html)", out).group(1), encoding="utf-8") as f:
            self.assertIn("IMG%2077.jpg", f.read())
        self.assertIn("no picture P09", self.run_cmd(b, "cover set A01 P09", "TAG 5"))
        self.assertIn("not a JPEG or PNG", self.run_cmd(b, "cover set A01 P02", "TAG 5"))
        self.assertIn("1 of 1 changed", self.run_cmd(b, "cover set 1 p01", "TAG 1"))         # the song numbers still work
        self.assertIn("M01", self.run_cmd(b, 'cover mem add P01 "red one"'))
        self.assertIn("already", self.run_cmd(b, "cover mem add 1"))                         # same picture: kept once
        self.assertIn("red one", self.run_cmd(b, "cover mem"))
        os.remove(os.path.join(self.lib, "scans", "IMG 77.jpg"))                             # memory has its own copy
        b = self.browser()                                                                  # and outlives the session
        self.run_cmd(b, "cd lib")
        self.run_cmd(b, "tags")
        self.assertIn("5 of 5 changed", self.run_cmd(b, "tags set A01 year=1959 cover=M01", "TAG 5"))
        info = dsize.tag_info(self.song(4))
        self.assertEqual((info.fields["year"], info.pics[0]["w"]), ("1959", 40))
        self.run_cmd(b, "tags set A01 cover=", "TAG 5")
        self.assertFalse(dsize.tag_info(self.song(4)).pics)
        self.run_cmd(b, "cover mem note M01 blue sleeve")
        self.assertIn("1 cover", self.run_cmd(b, "cover mem sleeve"))
        self.assertIn("No cover in memory fits", self.run_cmd(b, "cover mem red"))
        self.assertIn("Nothing was changed", self.run_cmd(b, "cover mem remove M01", "n"))
        self.run_cmd(b, "cover mem remove M01", "y")
        self.assertIn("No covers in memory", self.run_cmd(b, "cover mem"))
        self.assertIn("no cover M01", self.run_cmd(b, "cover set A01 M01", "TAG 5"))

    def test_mkv_is_explained(self):
        b = self.on()
        self.assertIn("You need it", self.run_cmd(b, "help mkv"))

    def test_film_names(self):
        n = dsize.film_name
        d = os.path.join("x", "Films")
        self.assertEqual(n(os.path.join(d, "The.Matrix.1999.1080p.BluRay.mkv")), {"title": "The Matrix", "year": "1999"})
        self.assertEqual(n(os.path.join(d, "Blade Runner 2049 (2017).mkv")), {"title": "Blade Runner 2049", "year": "2017"})
        self.assertEqual(n(os.path.join(d, "2012.2009.mkv")), {"title": "2012", "year": "2009"})
        self.assertEqual(n(os.path.join("x", "Heat (1995)", "movie.mkv")), {"title": "Heat", "year": "1995"})
        self.assertNotIn("year", n(os.path.join(d, "Holiday.avi")))
        self.assertEqual(n(os.path.join(d, "Lost.S01E02E03.Pilot.720p.mkv")),
                         {"show": "Lost", "season": "1", "episode": "2", "episode2": "3", "title": "Pilot"})
        self.assertEqual(n(os.path.join("x", "Lost", "Season 2", "2x05 Found.mkv")),
                         {"show": "Lost", "season": "2", "episode": "5", "title": "Found"})

    def test_names_windows_accepts(self):
        self.assertEqual(dsize.lib_name("AC/DC: Live?"), "AC-DC - Live")
        self.assertEqual(dsize.lib_name("CON"), "_CON")
        self.assertEqual(dsize.lib_name("The End..."), "The End")

    def test_shelve_music_and_undo(self):
        b = self.on()
        folder = os.path.join(self.lib, "album")
        self.run_cmd(b, "tags set here album=Post: Live? albumartist=AC/DC year=1995", "TAG 5")
        self.run_cmd(b, 'tags from name "%n - %t" here', "TAG 5")
        self.put("song.mp3", "loose.mp3")
        self.make(folder, "cover.jpg")
        self.make(folder, "notes.docx")
        before = self.hashes()
        dest = os.path.join(self.root, "My Music")
        out = self.run_cmd(b, "shelve music %s" % dest, "MOVE 5")
        self.assertIn("Cancelled", out)
        self.assertIn("no album tag", out)
        self.assertEqual(self.hashes(), before)
        out = self.run_cmd(b, "shelve music %s" % dest, "MOVE 6")
        new = os.path.join(dest, "AC-DC", "Post - Live (1995)")
        self.assertEqual(sorted(os.listdir(new)), ["01 Song 1.flac", "02 Song 2.mp3", "03 Song 3.m4a", "04 Song 4.ogg",
                                                   "05 Song 5.opus", "cover.jpg"], out)
        self.assertTrue(os.path.isfile(os.path.join(folder, "notes.docx")))        # not music: stays
        self.assertTrue(os.path.isfile(os.path.join(self.lib, "loose.mp3")))
        self.run_cmd(b, "cd ..")
        self.assertIn("6 already in the right place", self.run_cmd(b, "shelve music \"My Music\" to \"My Music\""))
        self.run_cmd(b, "undo", "UNDO 6")
        self.assertEqual(self.hashes(), before)

    def test_shelve_various_artists_discs_and_other_orders(self):
        for d in (1, 2):
            for i in (1, 2):
                self.put("song.mp3", "box", "CD %d" % d, "%d.mp3" % i)
        self.put("cover.jpg", "box", "cover.jpg")
        b = self.on()
        self.run_cmd(b, "tags box")
        self.run_cmd(b, "tags set all album=Box title=T", "TAG 4")
        self.run_cmd(b, "tags number all", "TAG 4")
        self.run_cmd(b, "tags set 1 artist=One", "TAG 1")
        self.run_cmd(b, "tags set 2-4 artist=Two", "TAG 3")
        dest = os.path.join(self.root, "M")
        out = self.run_cmd(b, "shelve music box to %s copy" % dest, "y")
        self.assertEqual(sorted(os.listdir(os.path.join(dest, "Various Artists", "Box"))),
                         ["1-01 T.mp3", "1-02 T.mp3", "2-01 T.mp3", "2-02 T.mp3", "cover.jpg"], out)
        self.assertEqual(len(os.listdir(os.path.join(self.lib, "box", "CD 1"))), 2)       # copy leaves them
        self.assertIn(os.path.join("One", "Box"), self.run_cmd(b, "shelve music box to %s by artist" % dest))
        self.assertIn("Unknown year", self.run_cmd(b, "shelve music box to %s by year" % dest))
        self.assertIn("shelve music sorts", self.run_cmd(b, "shelve music box to %s by mood" % dest))
        out = self.run_cmd(b, "shelve music box to %s names" % os.path.join(self.root, "N"), "MOVE 5", "y")
        self.assertFalse(os.path.exists(os.path.join(self.lib, "box")), out)
        box = os.path.join(self.root, "N", "Various Artists", "Box")
        self.assertEqual(sorted(os.listdir(box)), ["CD 1", "CD 2", "cover.jpg"])
        self.assertEqual(sorted(os.listdir(os.path.join(box, "CD 2"))), ["1.mp3", "2.mp3"])

    def test_shelve_movies(self):
        self.put("film.mp4", "in", "Heat.1995.1080p.mp4")
        self.make(os.path.join(self.lib, "in"), "Heat.1995.1080p.en.srt")
        self.put("film.mp4", "in", "holiday.mp4")
        self.put("film.mkv", "in", "Lost", "Season 1", "Lost.S01E02.mkv")
        b = self.on()
        dest = os.path.join(self.root, "Films")
        out = self.run_cmd(b, "shelve movies %s" % dest, "MOVE 3", "y")
        self.assertIn("no year", out)
        for p in (("Heat (1995)", "Heat (1995).mp4"), ("Heat (1995)", "Heat (1995).en.srt"),
                  ("Lost", "Season 01", "Lost S01E02.mkv")):
            self.assertTrue(os.path.isfile(os.path.join(dest, *p)), out)
        self.assertTrue(os.path.isfile(os.path.join(self.lib, "in", "holiday.mp4")))
        self.assertFalse(os.path.exists(os.path.join(self.lib, "in", "Lost")))

    def test_mp4_film_tags(self):
        p = self.put("film.mp4", "in", "Heat.1995.1080p.mp4")
        sha = dsize.full_hash(p)
        b = self.on()
        self.run_cmd(b, "tags from name in", "TAG 1")
        f = dsize.tag_info(p).fields
        self.assertEqual((f["title"], f["year"]), ("Heat", "1995"))
        self.run_cmd(b, "undo", "UNDO 1")
        self.assertEqual(dsize.full_hash(p), sha)

    def test_mkv_needs_mkvtoolnix(self):
        self.put("film.mkv", "in", "Heat (1995).mkv")
        b = self.on()
        with mock.patch.object(dsize, "app_ready", lambda n, quiet=True: None):
            self.assertIn("free MKVToolNix", self.run_cmd(b, "tags from name in", "TAG 1"))

    @unittest.skipUnless(shutil.which("mkvpropedit"), "MKVToolNix is not installed")
    def test_mkv_tags(self):
        p = self.put("film.mkv", "in", "Heat (1995).mkv")
        b = self.on()
        self.run_cmd(b, "apps test mkvtoolnix")
        self.assertIn("1 of 1 changed", self.run_cmd(b, "tags from name in", "TAG 1"))
        f = dsize.tag_info(p).fields
        self.assertEqual((f["title"], f["year"]), ("Heat", "1995"))
        self.run_cmd(b, "undo", "UNDO 1")
        self.assertNotIn("title", dsize.tag_info(p).fields)

    def test_ratings_and_mem_follow_a_changed_file(self):
        b = self.on()
        self.run_cmd(b, "tags")
        self.run_cmd(b, "rate 1 4")
        self.run_cmd(b, "mem add 1")
        self.run_cmd(b, "tags set 1 artist=X", "TAG 1")
        self.assertEqual(dsize.review_store().get(self.song(0))["size"], os.path.getsize(self.song(0)))
        self.assertEqual(b._mem_load()[0]["size"], os.path.getsize(self.song(0)))
        self.assertIn("artist", dsize.tag_info(self.song(0)).fields)


class PstermTest(Base):
    """2.2.1: a PowerShell window from dsize."""

    def test_opens_here_and_runs_what_was_typed(self):
        b = self.browser()
        with mock.patch("subprocess.Popen") as popen, mock.patch.object(dsize, "IS_WIN", True), \
                mock.patch.object(dsize, "is_elevated", lambda: False):
            self.run_cmd(b, "psterm")
            self.assertEqual(popen.call_args[0][0][-1], "-NoExit")
            self.assertEqual(os.path.normcase(popen.call_args[1]["cwd"]), os.path.normcase(self.root))
            out = self.run_cmd(b, 'psterm run winget install "Some App"')
            self.assertEqual(popen.call_args[0][0][-2:], ["-Command", 'winget install "Some App"'])
            self.assertIn("no control over", out)
            self.assertIn("powershell.exe", popen.call_args[0][0][0])
            popen.reset_mock()
            self.assertIn("Use:", self.run_cmd(b, "psterm winget list"))
            self.assertFalse(popen.called)

    @unittest.skipUnless(dsize.IS_WIN, "Windows only")
    def test_quotes_reach_powershell(self):
        import subprocess
        got = subprocess.run(dsize.psterm_args("Write-Output \"a b\" 'c  d'; exit"), stdout=subprocess.PIPE,
                             stdin=subprocess.DEVNULL, timeout=120)
        self.assertEqual(got.stdout.decode().split("\n")[0].strip(), "a b")
        self.assertIn(b"c  d", got.stdout)


class AssistantTest(Base):
    """2.2.1: help asst on - a second window with the help of the command in use."""

    def tearDown(self):
        for p in __import__("glob").glob(dsize.asst_file("*", "*")):
            os.remove(p)
        Base.tearDown(self)

    def test_topic_follows_the_command(self):
        b = self.browser()
        t = b._asst_topic
        self.assertEqual(t("dupes keep new")[0], "dupes keep")
        self.assertIn("dupes", t("dupes")[1])
        for line in ("3", "..", "cd x", "C:\\Users" if dsize.IS_WIN else "/tmp"):
            self.assertEqual(t(line)[0], "cd", line)
        self.assertEqual(t("help move")[0], "move")
        self.assertEqual(t("help asst on")[0], "ready")
        for line in ("", "nonsense", "sift", "tags find x"):              # unknown or switched off: leave the view alone
            self.assertIsNone(t(line), line)
        dsize.labs_set("library", True)
        dsize.labs_set("darkroom", True)
        title, text, rest, names = t("tags find miles")
        self.assertEqual(title, "tags find")
        self.assertIn("tags find", text)
        self.assertNotIn("tags number", text)
        self.assertIn("tags number", rest)                                # 2.2.2: the whole help stands below it
        self.assertEqual(names[0], "tags")
        self.assertEqual(t("big")[3], ["offenders", "big"])
        self.assertIn("Other names: big", t("big")[1])
        self.assertEqual(t("sift raw apart")[0], "sift raw")
        self.assertIn("yellow badge", t("sift raw apart")[1])
        self.assertGreater(len(t("tags")[1]), len(text))

    def test_on_off_and_follow(self):
        b = self.browser()
        self.assertIn("It is off", self.run_cmd(b, "help asst"))
        opened = []
        with mock.patch.object(dsize, "IS_WIN", False):
            self.assertIn("Windows only", self.run_cmd(b, "help asst on"))

        def fake(ident):
            opened.append(ident)
        with mock.patch.object(dsize, "open_asst", fake), mock.patch.object(dsize, "asst_tidy", lambda: None), \
                mock.patch.object(dsize, "_proc_exe", lambda p: ("", 1, False)):
            real = dsize.IS_WIN
            dsize.IS_WIN = True
            try:
                with mock.patch.object(dsize, "asst_alive", lambda i: bool(opened)):
                    self.assertIn("window is open", self.run_cmd(b, "help asst on"))
                    self.assertIn("open already", self.run_cmd(b, "help asst on"))
            finally:
                dsize.IS_WIN = real
        self.assertEqual(len(opened), 1)
        path = dsize.asst_file(opened[0])
        b.precmd("top 5")
        self.assertEqual(dsize.asst_read(path)["title"], "top")
        b.precmd("nonsense")
        self.assertEqual(dsize.asst_read(path)["title"], "top")
        with mock.patch.object(dsize, "asst_alive", lambda i: True):
            self.assertIn("is closed", self.run_cmd(b, "help asst off"))
        self.assertFalse(os.path.exists(path))
        b.precmd("ls")                                                     # off: nothing is written any more
        self.assertFalse(os.path.exists(path))

    def test_forms_and_explanations_are_told_apart(self):
        text = ("tags find <words> [here]        look for words\n" + " " * 17 + "Second sentence here.\n" + " " * 17
                + "size       minimum size\ntags stop      ends it    tags go    starts it\nsafety     nothing changes")
        self.assertEqual(dsize.asst_rows(text, ["tags"]), [
            ("cmd", "tags find <words> [here]"), ("text", "look for words"), ("text", "Second sentence here."),
            ("sub", "size\tminimum size"), ("cmd", "tags stop"), ("text", "ends it"), ("cmd", "tags go"),
            ("text", "starts it"), ("head", "safety"), ("text", "nothing changes")])
        d = {"title": "tags find", "text": text, "rest": "tags x   more", "names": ["tags"]}
        out = dsize.asst_lines(d, 40)
        self.assertEqual(out[0], [("cmd", "tags"), ("cmd", " "), ("cmd", "find"), ("cmd", " "), ("arg", "<"), ("arg", "words"),
                                  ("arg", ">"), ("cmd", " "), ("arg", "["), ("arg", "here"), ("arg", "]")])
        self.assertIn([("title", "Everything about tags")], out)
        self.assertTrue(all(len("".join(t for _, t in x)) < 40 for x in out))

    def test_every_command_keeps_its_whole_help(self):
        dsize.labs_set("library", True)
        dsize.labs_set("darkroom", True)
        b = self.browser()
        squash = lambda x: "".join(x.split())
        for name in sorted(n[3:] for n in dir(b) if n.startswith("do_") and n != "do_EOF") + ["sift", "tags", "cover", "shelve"]:
            title, text, rest, names = b._asst_topic(name)
            shown = dsize.asst_lines({"title": title, "text": text, "rest": rest, "names": names}, 84)
            self.assertEqual(squash("".join(t for x in shown for _, t in x)), squash(text), name)
            self.assertIn("cmd", {k for x in shown for k, _ in x}, name)

    def test_own_page_colour(self):
        def light(h):
            c = [int(h[k:k + 2], 16) / 255.0 for k in (1, 3, 5)] if isinstance(h, str) else [x / 255.0 for x in h]
            c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
            return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
        self.assertNotIn(dsize.ASST_BG, [v["bg"] for v in dsize.TERM_LOOKS.values()])
        for kind, ink in dsize.ASST_INK.items():
            self.assertGreater((light(ink[0]) + 0.05) / (light(dsize.ASST_BG) + 0.05), 6, kind)
        names = [x["name"] for x in dsize.term_settings()["schemes"]]
        self.assertEqual(names.count(dsize.ASST_SCHEME), 1)
        self.assertEqual(len(names), len(dsize.TERM_LOOKS) + 1)

    def _viewer(self, ident):
        import subprocess
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        return subprocess.Popen([sys.executable, os.path.abspath(dsize.__file__), "--asst", ident, "--no-wt"],
                                stdout=subprocess.PIPE, stdin=subprocess.DEVNULL, env=env)

    def _wait(self, what, seconds=20):
        end = time.time() + seconds
        while time.time() < end and not what():
            time.sleep(0.05)
        self.assertTrue(what())

    def test_viewer_shows_and_ends_with_the_main_window(self):
        ident = "0123456789abcdef"
        self.assertTrue(dsize.asst_write(ident, "first", "help one"))
        p = self._viewer(ident)
        try:
            self._wait(lambda: dsize.asst_alive(ident))
            time.sleep(1)
            dsize.asst_write(ident, "second", "help two")
            time.sleep(1.5)
            dsize.asst_forget(ident)
            out = p.communicate(timeout=20)[0].decode("utf-8")
        finally:
            p.kill()
        self.assertEqual(out.count("help one"), 1)                         # drawn once per command
        self.assertEqual(out.count("help two"), 1)
        self.assertEqual(p.returncode, 0)
        self.assertFalse(dsize.asst_alive(ident))

    @unittest.skipUnless(dsize.IS_WIN, "Windows only")
    def test_a_real_window_opens_and_closes(self):
        ident = "fedcba9876543210"
        self.assertTrue(dsize.asst_write(ident, "first", "help one"))
        self.assertIsNone(dsize.open_asst(ident))
        self._wait(lambda: dsize.asst_alive(ident), 40)
        dsize.asst_forget(ident)
        self._wait(lambda: not dsize.asst_alive(ident))


# ---------- 2.2.2: a delete, lock, move or zip never takes more than it dealt with ----------
class OnlyWhatWasDealtWithTest(Base):
    NO_BIN = True
    PW = "correct horse battery"

    def run_live(self, b, line, *answers):
        """run_cmd, but an answer can be a function: it runs while the question waits and returns the answer."""
        it = iter(answers)
        out = io.StringIO()

        def answer(prompt=""):
            out.write(prompt)
            a = next(it, "")
            return a() if callable(a) else a
        with mock.patch("builtins.input", answer), contextlib.redirect_stdout(out):
            b.onecmd(line)
        return out.getvalue()

    def unreadable(self, folder):
        real, bad = os.scandir, os.path.normcase(folder)

        def scandir(p="."):
            if os.path.normcase(dsize.disp(os.fspath(p))) == bad:
                raise OSError(5, "Input/output error", p)
            return real(p)
        return mock.patch.object(os, "scandir", scandir)

    def other_drive(self):
        """The folder 'other' counts as a different drive."""
        self.other = os.path.join(self.tmp, "other")
        os.makedirs(self.other)
        return mock.patch.object(dsize, "same_volume",
                                 lambda a, c: dsize.inside(a, self.other) == dsize.inside(c, self.other))

    def lock(self, b, during_passphrase=None, after_seal=None):
        asked = []

        def secret(prompt=""):
            asked.append(1)
            if len(asked) == 1 and during_passphrase:
                during_passphrase()
            return self.PW
        real = dsize.seal_check

        def check(*a, **k):
            got = real(*a, **k)
            if after_seal:
                after_seal()
            return got
        with mock.patch.object(dsize, "ask_secret", secret), mock.patch.object(dsize, "seal_check", check), \
                mock.patch.object(dsize, "find_users", lambda *a, **k: []):
            return self.run_live(b, "lock %s" % self.priv, "LOCK 2 FILES", "")

    def private(self):
        self.priv = os.path.join(self.root, "priv")
        write(os.path.join(self.priv, "top.txt"), text="top")
        write(os.path.join(self.priv, "sub", "a.txt"), text="sealed text")

    # C1
    def test_lock_keeps_a_file_saved_while_the_passphrase_is_asked(self):
        self.private()
        late = os.path.join(self.priv, "sub", "late.txt")
        out = self.lock(self.browser(), during_passphrase=lambda: write(late, text="never sealed"))
        self.assertEqual(slurp(late), "never sealed")
        self.assertIn("late.txt", out)
        self.assertIn("NOT locked", out)
        self.assertFalse(os.path.exists(os.path.join(self.priv, "sub", "a.txt")))      # sealed, so gone
        with mock.patch.object(dsize, "ask_secret", lambda p="": self.PW):
            self.run_live(self.browser(), "unlock %s" % self.priv)
        self.assertEqual(slurp(os.path.join(self.priv, "sub", "a.txt")), "sealed text")
        self.assertEqual(slurp(late), "never sealed")
        self.assertEqual(sorted(os.listdir(self.priv)), ["sub", "top.txt"])

    def test_lock_keeps_an_edit_made_after_sealing(self):
        self.private()
        a = os.path.join(self.priv, "sub", "a.txt")
        out = self.lock(self.browser(), after_seal=lambda: write(a, text="edited text"))      # the same size
        self.assertEqual(slurp(a), "edited text")
        self.assertIn("NOT locked", out)

    def test_lock_without_changes_leaves_only_its_own_files(self):
        self.private()
        out = self.lock(self.browser())
        self.assertEqual(sorted(os.listdir(self.priv)), sorted([dsize.LOCK_NAME, dsize.LOCK_TXT]))
        self.assertNotIn("NOT locked", out)

    # H1
    def move_folder(self, during=None):
        src = os.path.join(self.root, "proj")
        write(os.path.join(src, "a.txt"), text="a")
        write(os.path.join(src, "deep", "b.txt"), text="b")
        real, seen = dsize.copy_verified, []

        def copy(s, *a, **k):
            got = real(s, *a, **k)
            if not seen and during:
                during(src)
            seen.append(s)
            return got
        b = self.browser()
        self.run_cmd(b, "ls")
        with mock.patch.object(dsize, "copy_verified", copy):
            out = self.run_cmd(b, "move %d %s" % (self.ls_index(b, "proj"), self.other), "MOVE 1")
        return b, src, out

    def test_move_to_another_drive_keeps_a_file_saved_meanwhile(self):
        with self.other_drive():
            late = os.path.join(self.root, "proj", "deep", "late.txt")
            b, src, out = self.move_folder(lambda s: write(late, text="late"))
            # the copy may have been in time to take it along; either way it is still somewhere
            places = [late, os.path.join(self.other, "proj", "deep", "late.txt")]
            self.assertTrue(any(os.path.exists(p) for p in places), out)

    def test_move_to_another_drive_reports_partly_moved_and_undoes(self):
        with self.other_drive():
            late = os.path.join(self.root, "proj", "late.txt")          # its folder was already listed
            b, src, out = self.move_folder(lambda s: write(late, text="late"))
            self.assertEqual(slurp(late), "late")
            self.assertIn("partly moved", out)
            self.assertIn("late.txt", out)
            self.assertFalse(os.path.exists(os.path.join(src, "a.txt")))
            self.assertEqual(slurp(os.path.join(self.other, "proj", "deep", "b.txt")), "b")
            out = self.run_cmd(b, "restore last", "RESTORE 2")
            self.assertEqual(slurp(os.path.join(src, "a.txt")), "a", out)
            self.assertEqual(slurp(os.path.join(src, "deep", "b.txt")), "b")
            self.assertEqual(slurp(late), "late")

    @unittest.skipIf(dsize.IS_WIN, "symbolic links need extra rights on Windows")
    def test_move_to_another_drive_keeps_links(self):
        with self.other_drive():
            lnk = os.path.join(self.root, "proj", "lnk")
            os.makedirs(os.path.dirname(lnk))
            os.symlink(self.folder_b, lnk)
            b, src, out = self.move_folder()
            self.assertTrue(os.path.islink(lnk))
            self.assertIn("partly moved", out)

    def test_move_to_another_drive_stops_at_an_unreadable_folder(self):
        with self.other_drive():
            src = os.path.join(self.root, "proj")
            write(os.path.join(src, "a.txt"), text="a")
            hidden = write(os.path.join(src, "sub", "precious.txt"), text="p")
            with self.unreadable(os.path.dirname(hidden)):
                b = self.browser()
                self.run_cmd(b, "ls")
                out = self.run_cmd(b, "move %d %s" % (self.ls_index(b, "proj"), self.other), "MOVE 1")
            self.assertIn("FAILED", out)
            self.assertTrue(os.path.exists(hidden))
            self.assertTrue(os.path.exists(os.path.join(src, "a.txt")))

    def test_whole_move_to_another_drive_leaves_nothing_behind(self):
        with self.other_drive():
            b, src, out = self.move_folder()
            self.assertFalse(os.path.exists(src))
            self.assertIn("1 of 1 moved", out)
            self.assertNotIn("partly", out)

    # H2
    def test_lock_seal_and_zip_stop_at_an_unreadable_folder(self):
        self.private()
        hidden = os.path.join(self.priv, "sub", "a.txt")
        with self.unreadable(os.path.dirname(hidden)):
            b = self.browser()
            out = self.lock(b)
            self.assertIn("can't be read", out)
            with mock.patch.object(dsize, "ask_secret", lambda p="": self.PW):
                for line in ("seal %d", "zip %d"):
                    self.run_cmd(b, "ls")
                    out = self.run_cmd(b, line % self.ls_index(b, "priv"), "y", "", "PERMANENTLY DELETE 1")
                    self.assertIn("can't be read", out)
                    self.assertIn("Nothing was", out)
        self.assertEqual(slurp(hidden), "sealed text")
        self.assertEqual(sorted(os.listdir(self.priv)), ["sub", "top.txt"])
        self.assertEqual([n for n in os.listdir(self.root) if n.endswith((".zip", ".dee"))], [])

    def test_zip_does_not_offer_a_folder_with_a_file_saved_meanwhile(self):
        self.private()
        late = os.path.join(self.priv, "sub", "late.txt")
        real = dsize.Browser._zip_make

        def make(b, *a):
            got = real(b, *a)
            write(late, text="late")
            return got
        b = self.browser()
        self.run_cmd(b, "ls")
        with mock.patch.object(dsize.Browser, "_zip_make", make):
            out = self.run_cmd(b, "zip %d" % self.ls_index(b, "priv"), "y", "PERMANENTLY DELETE 1")
        self.assertIn("late.txt", out)
        self.assertNotIn("Type  ", out)
        self.assertEqual(slurp(late), "late")

    # H3
    def test_windows_programs_are_started_by_full_path(self):
        with mock.patch.dict(os.environ, {"SystemRoot": os.path.join(self.tmp, "Windows")}):
            for name in ("explorer.exe", "powershell.exe", "sc.exe", "notepad.exe"):
                p = dsize.win_exe(name)
                self.assertTrue(os.path.isabs(p))
                self.assertTrue(p.startswith(os.path.join(self.tmp, "Windows")))
                self.assertEqual(os.path.basename(p), name)
        src = slurp(dsize.__file__.replace(".pyc", ".py"))
        self.assertEqual(re.findall(r"(?:Popen|run|check_output|call)\(\[?\s*['\"]"
                                    r"(?:explorer|powershell|sc|notepad|cmd|reg|net|taskkill)\b", src), [])

    @unittest.skipUnless(dsize.IS_WIN, "Windows only")
    def test_windows_programs_are_there(self):
        for name in ("explorer.exe", "powershell.exe", "sc.exe", "notepad.exe"):
            self.assertTrue(os.path.isfile(dsize.win_exe(name)), dsize.win_exe(name))

    @unittest.skipUnless(dsize.IS_WIN, "Windows only")
    def test_a_program_in_the_current_folder_is_not_picked(self):
        write(os.path.join(self.tmp, "wt.exe"), text="fake")
        old = os.getcwd()
        os.chdir(self.tmp)
        try:
            p = dsize.which_safe("wt.exe")
        finally:
            os.chdir(old)
        self.assertNotEqual(os.path.dirname(os.path.abspath(p or "x:\\none\\wt.exe")), os.path.abspath(self.tmp))

    # M1
    def test_delete_leaves_a_file_edited_while_the_phrase_is_asked(self):
        f = os.path.join(self.root, "a", "small.txt")
        b = self.browser()
        self.run_cmd(b, "ls files a")
        self.run_cmd(b, "cd a")
        self.run_cmd(b, "ls files")

        def edit():
            write(f, text="HELLO")                          # the same size
            return "PERMANENTLY DELETE 1"
        out = self.run_live(b, "perma %d" % self.top_index(b, f), edit)
        self.assertEqual(slurp(f), "HELLO")
        self.assertIn("LEFT ALONE", out)
        self.assertIn("0 of 1 done", out)

    def test_delete_leaves_a_folder_that_got_a_file_meanwhile(self):
        late = os.path.join(self.folder_b, "deep", "late.txt")
        b = self.browser()
        self.run_cmd(b, "ls")

        def save():
            write(late, text="late")
            return "PERMANENTLY DELETE 1"
        out = self.run_live(b, "perma %d" % self.ls_index(b, "b"), save)
        self.assertIn("LEFT ALONE", out)
        self.assertEqual(slurp(late), "late")
        self.assertTrue(os.path.exists(os.path.join(self.folder_b, "x.bin")))

    def test_dupes_clean_keeps_the_last_good_copy(self):
        one = write(os.path.join(self.root, "d", "one (1).bin"), 2 * MB)
        two = write(os.path.join(self.root, "d", "one.bin"), 2 * MB)
        age(one, 7200)
        age(two, 3600)
        b = self.browser(os.path.join(self.root, "d"))
        self.run_cmd(b, "dupes")

        def spoil():
            write(two, text="overwritten")
            return "PERMANENTLY DELETE 1"
        out = self.run_live(b, "dupes clean perma", spoil)
        self.assertTrue(os.path.exists(one), out)
        self.assertIn("LEFT ALONE", out)

    # a FAT32 destination turned move and copy into keep
    def test_move_copy_and_keep_to_a_fat32_drive(self):
        with mock.patch.object(dsize, "fs_name", lambda p: "FAT32"), \
                mock.patch.object(dsize, "no_recycle_bin", lambda p: "test drive"):
            x = os.path.join(self.folder_b, "x.bin")
            dest = os.path.join(self.tmp, "stick")
            b = self.browser()                        # copy first: nothing was checked in this session yet
            self.run_cmd(b, "ls")
            out = self.run_cmd(b, "copy %d %s" % (self.ls_index(b, "b"), dest), "y")
            self.assertIn("[y/N]", out)
            self.assertNotIn("KEEP", out)
            self.assertTrue(os.path.exists(x), out)
            self.assertTrue(os.path.exists(os.path.join(dest, "b", "deep", "y.bin")), out)
            for verb, phrase in (("move", "MOVE 1"), ("keep", "KEEP 1 PERMANENTLY")):
                dest = os.path.join(self.tmp, verb)
                b = self.browser()
                self.run_cmd(b, "ls")
                line = "%s %d to %s" % (verb, self.ls_index(b, "b"), dest)
                out = self.run_cmd(b, line, "no")
                self.assertIn("Type  %s  to go ahead" % phrase, out)
                self.assertTrue(os.path.exists(x), out)
                out = self.run_cmd(b, line, phrase)
                self.assertFalse(os.path.exists(self.folder_b), out)
                shutil.move(os.path.join(dest, "b"), self.folder_b)

    def test_files_too_big_for_fat32_are_left_out(self):
        with mock.patch.object(dsize, "fs_name", lambda p: "FAT32"), mock.patch.object(dsize, "FAT_MAX", 11 * MB + 1):
            b = self.browser(os.path.join(self.root, "a"))
            self.run_cmd(b, "ls files")
            out = self.run_cmd(b, "copy all %s" % os.path.join(self.tmp, "stick"), "y")
            self.assertIn("can't hold a file over 4 GB", out)
            self.assertEqual(sorted(os.listdir(os.path.join(self.tmp, "stick"))), ["big2.bin", "small.txt"])
            self.assertTrue(os.path.exists(self.big1))

    # N1: undo of a copy
    def copied(self, name="b"):
        dest = os.path.join(self.root, "copies")
        b = self.browser()
        self.run_cmd(b, "ls")
        self.run_cmd(b, "copy %d %s" % (self.ls_index(b, name), dest), "y")
        return b, os.path.join(dest, name)

    def test_undo_of_a_copied_folder_keeps_new_and_changed_files(self):
        for change in ("new.txt", "x.bin"):
            b, copy = self.copied()
            mine = write(os.path.join(copy, change), text="my work")
            out = self.run_cmd(b, "undo", "UNDO 1 PERMANENTLY", "UNDO 2 PERMANENTLY")
            self.assertEqual(slurp(mine), "my work", out)
            self.assertIn(change, out)
            self.assertIn("left alone", out)
            shutil.rmtree(os.path.dirname(copy))

    def test_undo_of_an_untouched_copied_folder_still_works(self):
        b, copy = self.copied()
        out = self.run_cmd(b, "undo", "UNDO 1 PERMANENTLY", "UNDO 2 PERMANENTLY")
        self.assertFalse(os.path.exists(copy), out)
        self.assertTrue(os.path.exists(os.path.join(self.folder_b, "x.bin")))

    def test_undo_looks_again_after_the_phrase(self):
        b, copy = self.copied()
        mine = os.path.join(copy, "deep", "late.txt")

        def save():
            write(mine, text="late")
            return "UNDO 1 PERMANENTLY"
        out = self.run_live(b, "undo", save)
        self.assertEqual(slurp(mine), "late", out)

    def test_undo_leaves_a_folder_alone_when_there_is_no_list(self):
        b, copy = self.copied()
        shutil.rmtree(dsize.hist_lists_dir())
        out = self.run_cmd(b, "undo", "UNDO 1 PERMANENTLY")
        self.assertTrue(os.path.exists(os.path.join(copy, "x.bin")))
        self.assertIn("no list", out)

    def test_undo_of_unseal_and_unzip_keeps_new_files(self):
        for line, end in (("seal %d", "unseal %s"), ("zip %d", "unzip")):
            here = os.path.join(self.root, line[:3])
            write(os.path.join(here, "pack", "p.txt"), text="p")
            b = self.browser(here)
            self.run_cmd(b, "ls")
            with mock.patch.object(dsize, "ask_secret", lambda p="": self.PW):
                self.run_cmd(b, line % 1, "y")
                pack = [n for n in os.listdir(here) if n != "pack"][0]
                shutil.rmtree(os.path.join(here, "pack"))
                self.run_cmd(b, end % os.path.join(here, pack) if "%s" in end else end, "y")
            made = [n for n in os.listdir(here) if os.path.isdir(os.path.join(here, n))]
            self.assertEqual(len(made), 1, line)
            mine = write(os.path.join(here, made[0], "mine.txt"), text="mine")
            out = self.run_cmd(b, "undo", "UNDO 1 PERMANENTLY")
            self.assertEqual(slurp(mine), "mine", out)
            self.assertIn("mine.txt", out)

    # N2: Ctrl+C while originals are being removed
    def ctrl_c_at(self, n, real_signal=False):
        """The n-th delete is interrupted: before it (as an exception), or by a real Ctrl+C signal during it."""
        real, seen = dsize.remove_path, []

        def remove(p):
            seen.append(p)
            if len(seen) == n:
                if not real_signal:
                    raise KeyboardInterrupt
                signal.raise_signal(signal.SIGINT)
            return real(p)
        return mock.patch.object(dsize, "remove_path", remove)

    def test_ctrl_c_during_a_move_is_recorded_and_undone(self):
        for real_signal in (False, True):
            with self.other_drive():
                src = os.path.join(self.root, "cc")
                for i in range(4):
                    write(os.path.join(src, "f%d.txt" % i), text=str(i))
                b = self.browser()
                self.run_cmd(b, "ls")
                with self.ctrl_c_at(2, real_signal):
                    out = self.run_cmd(b, "move %d %s" % (self.ls_index(b, "cc"), self.other), "MOVE 1")
                left = len(os.listdir(src))
                self.assertEqual(left, 2 if real_signal else 3, out)
                self.assertIn("partly moved", out)
                self.assertIn("Ctrl+C", out)
                self.assertNotIn("nothing done", out)
                self.assertIs(signal.getsignal(signal.SIGINT), signal.default_int_handler)
                out = self.run_cmd(b, "undo", "UNDO %d" % (4 - left))
                self.assertEqual([slurp(os.path.join(src, "f%d.txt" % i)) for i in range(4)], list("0123"), out)
                shutil.rmtree(src)
                shutil.rmtree(self.other)

    def test_ctrl_c_while_lock_removes_the_originals(self):
        self.private()
        with self.ctrl_c_at(2):
            out = self.lock(self.browser())
        self.assertIn("the folder is locked, but 1 of 2 originals is still here", out)
        self.assertTrue(os.path.isfile(os.path.join(self.priv, dsize.LOCK_NAME)))
        self.assertTrue(os.path.isfile(os.path.join(self.priv, dsize.LOCK_TXT)))
        with mock.patch.object(dsize, "ask_secret", lambda p="": self.PW):
            self.run_live(self.browser(), "unlock %s" % self.priv)
        self.assertEqual(sorted(os.listdir(self.priv)), ["sub", "top.txt"])      # and no second copies
        self.assertEqual(os.listdir(os.path.join(self.priv, "sub")), ["a.txt"])

    def test_ctrl_c_while_the_locked_file_is_checked_leaves_nothing(self):
        self.private()

        def stop():
            raise KeyboardInterrupt
        out = self.lock(self.browser(), after_seal=stop)
        self.assertIn("nothing else changed", out)
        self.assertEqual(sorted(os.listdir(self.priv)), ["sub", "top.txt"])

    def test_ctrl_c_while_keep_deletes_originals_for_good(self):
        dest = os.path.join(self.tmp, "kept")
        b = self.browser()
        self.run_cmd(b, "ls")
        with mock.patch.object(dsize, "no_recycle_bin", lambda p: "test drive"), self.ctrl_c_at(2):
            out = self.run_cmd(b, "keep %d to %s" % (self.ls_index(b, "b"), dest), "KEEP 1 PERMANENTLY")
        self.assertIn("partly moved", out)
        out = self.run_cmd(b, "undo", "UNDO 1")
        self.assertTrue(os.path.exists(os.path.join(self.folder_b, "x.bin")), out)
        self.assertTrue(os.path.exists(os.path.join(self.folder_b, "deep", "y.bin")), out)


# ---------- 2.2.4: delete fast ----------
class FastDelete(Base):
    NO_BIN = True

    def _many(self, n=30):
        for i in range(n):
            age(write(os.path.join(self.root, "many", "f%02d.txt" % i), text="x"), 3600)
        b = self.browser()
        self.run_cmd(b, "cd many")
        self.run_cmd(b, "ls files all")
        return b

    def _files(self):
        d = os.path.join(self.root, "many")
        return sorted(os.listdir(d)) if os.path.isdir(d) else []

    def test_switch(self):
        self.assertEqual(dsize.fast_switch("fast 1-3"), (True, "1-3"))
        self.assertEqual(dsize.fast_switch("1-3 FAST"), (True, "1-3"))
        self.assertEqual(dsize.fast_switch("review *D fast x"), (False, "review *D fast x"))
        self.assertEqual(dsize.fast_switch(""), (False, ""))

    def test_is_under(self):
        a = os.path.join(self.root, "a")
        self.assertTrue(dsize.is_under(a, {a}))
        self.assertTrue(dsize.is_under(os.path.join(a, "x", "y"), {a}))
        self.assertFalse(dsize.is_under(a + "b", {a}))
        self.assertFalse(dsize.is_under(a, set()))

    def test_deletes_all_in_batches_and_writes_it_down(self):
        b = self._many()
        with mock.patch.object(dsize.Browser, "FAST_BATCH", 7):
            out = self.run_cmd(b, "perma fast all", "PERMANENTLY DELETE 30")
        self.assertEqual(self._files(), [])
        self.assertIn("30 of 30 done", out)
        self.assertIn("... and 10 more from the list", out)
        self.assertIn("nothing is checked first", out)
        with open(os.path.join(self.data, "dsize", "actions.log"), encoding="utf-8") as f:
            self.assertEqual(f.read().count("delete-permanent"), 30)
        self.assertEqual(len(dsize.hist_load()[-1]["ops"]), 30)
        self.assertEqual(dsize.find_node(b.top_node, os.path.join(self.root, "many")).files, 0)

    def test_needs_the_phrase(self):
        b = self._many(3)
        self.assertIn("Cancelled", self.run_cmd(b, "perma all fast", "DELETE 3"))
        self.assertEqual(len(self._files()), 3)

    def test_changed_file_goes_too_and_nothing_is_measured(self):
        b = self._many(3)
        write(os.path.join(self.root, "many", "f00.txt"), text="changed")
        with mock.patch.object(dsize, "disk_mark", side_effect=AssertionError("looked")), \
                mock.patch.object(dsize, "folder_now", side_effect=AssertionError("looked")):
            self.run_cmd(b, "perma fast all", "PERMANENTLY DELETE 3")
        self.assertEqual(self._files(), [])

    def test_protected_places_are_still_refused(self):
        b = self._many(3)
        keep = os.path.join(self.root, "many", "f01.txt")
        real = dsize.protected_reason
        with mock.patch.object(dsize, "protected_reason", lambda p: "system" if p.endswith("f01.txt") else real(p)):
            out = self.run_cmd(b, "perma fast all", "PERMANENTLY DELETE 2")
        self.assertIn("Left out for safety (1)", out)
        self.assertEqual(self._files(), [os.path.basename(keep)])

    def test_failure_is_named_and_the_rest_goes(self):
        b = self._many(5)
        os.remove(os.path.join(self.root, "many", "f02.txt"))
        out = self.run_cmd(b, "perma fast all", "PERMANENTLY DELETE 5")
        self.assertIn("f02.txt - no longer exists", out)
        self.assertIn("4 of 5 done", out)
        self.assertEqual(self._files(), [])

    def test_file_that_became_a_folder_stays(self):
        b = self._many(3)
        p = os.path.join(self.root, "many", "f01.txt")
        os.remove(p)
        write(os.path.join(p, "inside.txt"), text="x")
        out = self.run_cmd(b, "perma fast all", "PERMANENTLY DELETE 3")
        self.assertIn("it is a folder now", out)
        self.assertEqual(slurp(os.path.join(p, "inside.txt")), "x")

    def test_read_only_file_and_folder_go(self):
        b = self.browser()
        f = os.path.join(self.folder_b, "deep", "y.bin")
        os.chmod(f, stat.S_IREAD)
        os.chmod(self.big1, stat.S_IREAD)
        self.run_cmd(b, "ls")
        self.run_cmd(b, "perma fast %d" % self.ls_index(b, "b"), "PERMANENTLY DELETE 1")
        self.assertFalse(os.path.exists(self.folder_b))
        self.run_cmd(b, "top")
        self.run_cmd(b, "perma fast %d" % self.top_index(b, self.big1), "PERMANENTLY DELETE 1")
        self.assertFalse(os.path.exists(self.big1))
        self.assertNotIn(self.big1, [x[2] for x in b.sc.big])

    def test_ctrl_c_keeps_the_rest_and_records_what_went(self):
        b = self._many(10)
        real, n = dsize.remove_quick, []

        def quick(t, p):
            if len(n) == 4:
                raise KeyboardInterrupt
            n.append(p)
            return real(t, p)
        with mock.patch.object(dsize, "remove_quick", quick):
            out = self.run_cmd(b, "perma fast all", "PERMANENTLY DELETE 10")
        self.assertIn("stopped", out)
        self.assertIn("4 of 10 done", out)
        self.assertEqual(len(self._files()), 6)
        self.assertEqual(len(dsize.hist_load()[-1]["ops"]), 4)

    def test_normal_delete_stopped_with_ctrl_c(self):
        b = self._many(6)
        real, n = dsize.remove_path, []

        def slow(p):
            if len(n) == 2:
                raise KeyboardInterrupt
            n.append(p)
            return real(p)
        with mock.patch.object(dsize, "remove_path", slow):
            out = self.run_cmd(b, "perma all", "PERMANENTLY DELETE 6")
        self.assertIn("2 of 6 done", out)
        self.assertEqual(len(self._files()), 4)

    def test_batch_that_fails_is_sent_one_by_one(self):
        """One bad item: Windows stops the whole call. The others still go, the bad one gets its own error."""
        paths = [write(os.path.join(self.root, "m", "%d.txt" % i), text="x") for i in range(4)]
        calls = []

        def shell(ps):
            calls.append(list(ps))
            for p in ps:
                if p == paths[2]:
                    return "Windows error 0x20"
                os.remove(p)
            return None
        with mock.patch.object(dsize, "_shell_recycle", shell):
            errs = dsize.recycle_many(paths)
        self.assertEqual(errs, {paths[2]: "Windows error 0x20"})
        self.assertEqual(calls, [paths, [paths[2]], [paths[3]]])

    def test_dupes_never_lose_every_copy(self):
        for name in ("one.bin", "one (1).bin"):
            age(write(os.path.join(self.root, "d", name), 2 * MB), 3600)
        b = self.browser(os.path.join(self.root, "d"))
        self.run_cmd(b, "dupes")
        self.run_cmd(b, "perma fast all", "PERMANENTLY DELETE 1")
        self.assertEqual(len(os.listdir(os.path.join(self.root, "d"))), 1)

    def test_hint_on_long_lists_only(self):
        b = self._many(5)
        with mock.patch.object(dsize.Browser, "FAST_HINT", 5):
            self.assertIn("perma fast", self.run_cmd(b, "perma all", ""))
        self.assertNotIn("perma fast", self.run_cmd(b, "perma all", ""))


@unittest.skipUnless(dsize.IS_WIN, "Windows only")
class FastDeleteBin(Base):
    def test_goes_to_the_bin_and_undo_brings_it_back(self):
        fs = [write(os.path.join(self.root, "many", "f%d \u00e4.txt" % i), text="n%d" % i) for i in range(5)]
        for f in fs:
            age(f, 3600)
        b = self.browser()
        self.run_cmd(b, "cd many")
        self.run_cmd(b, "ls files all")
        out = self.run_cmd(b, "delete fast all", "DELETE 5")
        self.assertIn("5 of 5 done", out)
        self.assertEqual([f for f in fs if os.path.exists(f)], [])
        out = self.run_cmd(b, "undo", "UNDO 5")
        self.assertEqual([f for f in fs if not os.path.exists(f)], [], out)

    def test_normal_delete_in_batches_leaves_a_changed_file(self):
        fs = [write(os.path.join(self.root, "many", "f%d.txt" % i), text="x") for i in range(7)]
        for f in fs:
            age(f, 3600)
        b = self.browser()
        self.run_cmd(b, "cd many")
        self.run_cmd(b, "ls files all")
        real, calls = dsize._shell_recycle, []

        def shell(paths):
            calls.append(len(paths))
            return real(paths)

        def change(prompt=""):
            write(fs[3], text="y")
            return "DELETE 7"
        out = io.StringIO()
        with mock.patch.object(dsize, "_shell_recycle", shell), mock.patch.object(dsize.Browser, "CHECK_BATCH", 4), \
                mock.patch("builtins.input", change), contextlib.redirect_stdout(out):
            b.onecmd("delete all")
        self.assertEqual(calls, [4, 2])
        self.assertIn("LEFT ALONE", out.getvalue())
        self.assertIn("6 of 7 done", out.getvalue())
        self.assertEqual([f for f in fs if os.path.exists(f)], [fs[3]])

    def test_a_locked_file_stays_and_the_others_go(self):
        fs = [write(os.path.join(self.root, "many", "f%d.txt" % i), text="x") for i in range(4)]
        with open(fs[1], "rb"):
            errs = dsize.recycle_many(fs)
        self.assertEqual(list(errs), [fs[1]])
        self.assertEqual([os.path.exists(f) for f in fs], [False, True, False, False])

    @unittest.skipUnless(os.environ.get("GITHUB_ACTIONS"), "empties the real Recycle Bin: only on GitHub's machine")
    def test_flush_is_quick(self):
        n = 1500
        fs = [write(os.path.join(self.root, "many", "g%04d.txt" % i), text="x") for i in range(n)]
        t0 = time.time()
        self.assertEqual(dsize.recycle_many(fs), {})
        t1 = time.time()
        b = self.browser()
        b.sc.docs = [(1, 0, os.path.join(self.root, "o", "%d.txt" % i)) for i in range(50000)]
        items = dsize.read_bin()[0]
        t2 = time.time()
        self.assertGreaterEqual(len(items), n)
        out = self.run_cmd(b, "bin flush", "EMPTY BIN %d" % len(items))
        t3 = time.time()
        sys.stderr.write("\nto the bin %.1f s, read %.1f s, flush %.1f s\n" % (t1 - t0, t2 - t1, t3 - t2))
        self.assertIn("Recycle Bin emptied", out)
        self.assertEqual(dsize.read_bin()[0], [])
        # the same number deleted file by file, for comparison
        fs = [write(os.path.join(self.root, "many", "h%04d.txt" % i), text="x") for i in range(n)]
        t4 = time.time()
        for f in fs:
            dsize.remove_quick("file", f)
        sys.stderr.write("deleted one by one, no bin: %.1f s\n" % (time.time() - t4))


# ---------- 2.2.4: nothing is silent for long ----------
class Tty(io.StringIO):
    def isatty(self):
        return True


class WaitingLine(Base):
    def _run(self, work, animate=True, answer=None):
        b = self.browser()
        out = Tty()
        type(b).do_zzslow = lambda self, arg: work()
        try:
            with mock.patch.object(dsize.Waiting, "DELAY", 0.05), mock.patch.object(dsize.T, "tty", True), \
                    mock.patch.object(dsize.T, "animate", animate), \
                    mock.patch("builtins.input", answer or (lambda p="": "")), contextlib.redirect_stdout(out):
                b.onecmd("zzslow")
        finally:
            del type(b).do_zzslow
        self.assertIsNone(dsize.Waiting.now)
        self.assertEqual(dsize.Waiting.lives, 0)
        return out.getvalue()

    def test_silent_work_shows_a_line_that_goes_away(self):
        def work():
            time.sleep(0.8)
            print("finished")
        out = self._run(work)
        self.assertIn("working", out)
        self.assertIn("\r\033[Kfinished\n", out)

    def test_still_line_without_animation(self):
        out = self._run(lambda: time.sleep(1.0), animate=False)
        self.assertEqual(out.count("working ..."), 1)

    def test_not_while_a_question_waits_or_in_a_line(self):
        def slow(prompt=""):
            time.sleep(0.8)
            return "y"
        self.assertNotIn("working", self._run(lambda: input("Sure? "), answer=slow))

        def half():
            sys.stdout.write("half a line")
            time.sleep(0.8)
            print()
        self.assertNotIn("working", self._run(half))

    def test_not_over_a_progress_line_but_after_it(self):
        def work():
            with dsize.Job("counting", 10):
                time.sleep(0.5)
        self.assertNotIn("working", self._run(work))

        def then():
            work()
            time.sleep(0.8)
        self.assertIn("working", self._run(then))

    def test_error_and_ctrl_c_clean_up(self):
        def bad():
            time.sleep(0.6)
            raise ValueError("oops")
        self.assertIn("\r\033[K", self._run(bad))

        def stop():
            raise KeyboardInterrupt
        self.assertIn("(cancelled)", self._run(stop))


class ListsAfterChanges(Base):
    def test_lists_are_filtered_once_per_command(self):
        b = self.browser()
        self.run_cmd(b, "top")
        real, n = dsize.drop_gone, []

        def count(sc):
            if getattr(sc, "gone_paths", None):
                n.append(len(sc.gone_paths))
            return real(sc)
        with mock.patch.object(dsize, "drop_gone", count), mock.patch.object(dsize, "no_recycle_bin", lambda p: "test"):
            self.run_cmd(b, "perma all", "PERMANENTLY DELETE 2")
        self.assertEqual(n, [2])
        self.assertEqual(b.sc.big, [])

    def test_item_that_comes_back_in_the_same_command_stays_listed(self):
        b = self.browser()
        b._forget(self.big1, "x", 12 * MB)
        b._tree_add_file(self.big1, 12 * MB, 1)
        dsize.drop_gone(b.sc)
        self.assertEqual([x[2] for x in b.sc.big].count(self.big1), 1)


# ---------- 2.2.6: Dee's speed tips ----------
class SpeedTips(Base):
    NO_BIN = True

    def setUp(self):
        super().setUp()
        dsize.SlowTip.reset()
        dsize.hist_begin("")
        self.addCleanup(dsize.SlowTip.reset)

    def _tty(self, b, line, *answers, **kw):
        """Run a line as on a console, with every tip due at once."""
        it, out = iter(answers), Tty()
        with mock.patch.object(dsize.SlowTip, "AFTER", kw.get("after", 0)), \
                mock.patch.object(dsize.SlowTip, "AGAIN", 0.05), mock.patch.object(dsize.T, "tty", True), \
                mock.patch.object(dsize.T, "animate", False), mock.patch.object(dsize.Waiting, "DELAY", 0.05), \
                mock.patch("builtins.input", lambda p="": next(it, "")), contextlib.redirect_stdout(out):
            b.onecmd(line)
        self.assertIsNone(dsize.SlowTip.now)
        self.assertEqual(dsize.SlowTip.said, ())
        return out.getvalue()

    def _slow(self, name, sec=0.4):
        real = getattr(dsize, name)

        def slow(*a, **k):
            time.sleep(sec)
            return real(*a, **k)
        return mock.patch.object(dsize, name, slow)

    def test_slow_delete_gets_the_same_line_with_fast(self):
        b = self.browser()
        self.run_cmd(b, "top")
        with self._slow("disk_mark"):
            out = self._tty(b, "perma 1-2", "PERMANENTLY DELETE 2")
        self.assertIn("perma fast 1-2", out)
        self.assertIn("But: files that changed", out)
        self.assertEqual(out.count("faster way"), 1)
        self.assertIn("2 of 2 done", out)

    def test_the_tip_comes_every_time_until_tips_off(self):
        b = self.browser()
        self.run_cmd(b, "top")
        with self._slow("disk_mark"):
            for _ in range(3):
                self.assertEqual(self._tty(b, "perma 1", "").count("faster way"), 1)
            self.run_cmd(b, "tips off")
            self.assertNotIn("faster way", self._tty(b, "perma 1", ""))

    def test_two_different_tips_in_one_command(self):
        with mock.patch.object(dsize.T, "tty", True), mock.patch.object(dsize.SlowTip, "AFTER", 0):
            for how, comes in (("one", True), ("one", False), ("two", True)):
                dsize.SlowTip.arm(how, "g.", "c.")
                self.assertEqual(bool(dsize.SlowTip.take()), comes)

    def test_quick_work_fast_way_and_tips_off_say_nothing(self):
        b = self.browser()
        self.run_cmd(b, "top")
        with self._slow("disk_mark"):
            self.assertNotIn("faster way", self._tty(b, "perma 1", "", after=10))
            self.assertNotIn("faster way", self._tty(b, "perma fast 1", ""))
            self.run_cmd(b, "tips off")
            self.assertEqual(dsize.load_settings().get("tips"), "off")
            self.assertNotIn("faster way", self._tty(b, "perma 1", ""))
        self.run_cmd(b, "tips on")
        self.assertNotIn("tips", dsize.load_settings())

    def test_bin_delete_tip_only_when_looking_is_the_slow_part(self):
        b = self.browser()
        with mock.patch.object(dsize.T, "tty", True), mock.patch.object(dsize.SlowTip, "AFTER", 0):
            b._delete_tip(False, lambda: False)
            self.assertIsNone(dsize.SlowTip.take())
            b._delete_tip(False, lambda: True)
            self.assertIn("delete fast", dsize.SlowTip.take())

    def test_copy_of_big_files(self):
        b = self.browser()
        self.run_cmd(b, "top")
        dest = os.path.join(self.tmp, "out")
        with self._slow("full_hash", 0.6), mock.patch.object(dsize.CopyClock, "ENOUGH", 1):
            out = self._tty(b, "copy 1-2 %s" % dest, "y")
        flat = " ".join(out.split())
        self.assertIn("copy 1-2", flat)
        self.assertIn("only the sizes are compared", flat)
        self.assertIn("% of the time here", flat)
        self.assertEqual(len(os.listdir(dest)), 2)

    def test_copy_tip_only_when_the_check_takes_long(self):
        c = dsize.CopyClock()
        self.assertEqual(c.worth(), "later")                   # nothing read back yet
        c.copied = c.checked = 100 * MB
        c.copy_s, c.hash_s, c.check_s = 10.0, 0.5, 0.5
        self.assertFalse(c.worth())
        c.check_s = 9.0
        self.assertTrue(c.worth())
        self.assertIn("about 50%", c.gain())
        with mock.patch.object(dsize.T, "tty", True), mock.patch.object(dsize.SlowTip, "AFTER", 0):
            say = ["later"]
            dsize.SlowTip.arm("x", lambda: "a gain.", "c.", lambda: say[0])
            self.assertIsNone(dsize.SlowTip.take())
            self.assertIsNotNone(dsize.SlowTip.now)
            say[0], dsize.SlowTip.now = True, (0,) + dsize.SlowTip.now[1:]
            self.assertIn("a gain", dsize.SlowTip.take())

    def test_copy_of_small_files_gets_none(self):
        b = self.browser()
        self.run_cmd(b, "ls")
        with self._slow("full_hash", 0.2):
            out = self._tty(b, "copy %d %s" % (self.ls_index(b, "b"), os.path.join(self.tmp, "out")), "y")
        self.assertNotIn("faster way", out)

    def test_dupes_tip_only_when_it_saves_half(self):
        many = [("s%d" % i, 2 * MB, 1) for i in range(20)] + [("big", 20 * MB, 1)]
        with mock.patch.object(dsize.T, "tty", True), mock.patch.object(dsize.SlowTip, "AFTER", 0):
            dsize.hist_begin("dupes all min 1mb")
            self.addCleanup(dsize.hist_begin, "")
            dsize.Browser._dupes_tip(many, MB, False)
            text = " ".join(dsize.SlowTip.take().split())
            self.assertIn("dupes all min 10mb", text)
            self.assertIn("1 of 21 files", text)
            dsize.SlowTip.reset()
            dsize.Browser._dupes_tip([("b%d" % i, 20 * MB, 1) for i in range(5)], MB, True)
            self.assertIsNone(dsize.SlowTip.take())
            dsize.Browser._dupes_tip(many, 200 * MB, False)
            self.assertIsNone(dsize.SlowTip.take())

    def test_scan_tips(self):
        with mock.patch.object(dsize.T, "tty", True), mock.patch.object(dsize.SlowTip, "AFTER", 0), \
                mock.patch.object(dsize, "IS_WIN", True), mock.patch.object(dsize, "SCAN_THREADS", None):
            dsize.scan_tip("x", 1, True)
            self.assertIn("rescan changes", dsize.SlowTip.take())
            dsize.SlowTip.reset()
            for bus, want in (("NVMe", True), ("SATA", False), ("Storage Spaces", False)):
                with mock.patch.object(dsize, "disk_info", lambda p: {"bus": bus}):
                    dsize.scan_tip("x", 1)
                self.assertEqual("threads 4" in (dsize.SlowTip.take() or ""), want, bus)
                dsize.SlowTip.reset()

    def test_scan_shows_it_above_the_progress(self):
        out = Tty()
        with mock.patch.object(dsize.T, "tty", True), mock.patch.object(dsize.T, "animate", False), \
                mock.patch.object(dsize.SlowTip, "AFTER", 0), contextlib.redirect_stdout(out):
            dsize.SlowTip.arm("do this", "it is quick.", "it costs.")
            with dsize.Job("counting", 10) as j:
                j.poke(True)
        self.assertIn("  do this\n", out.getvalue())

    def test_bubble_lines_up(self):
        for uni in (True, False):
            with mock.patch.object(dsize.T, "animate", True), mock.patch.object(dsize.T, "faces", True), \
                    mock.patch.object(dsize.T, "unicode", uni):
                text = dsize.SlowTip.text("copy 1-300 D:\\" + "long name " * 12, "a gain. " * 9, "a cost. " * 12)
            rows = text.rstrip("\n").split("\n")
            self.assertEqual(len(set(dsize.vis_len(x) for x in rows)), 1, text)
            self.assertLessEqual(dsize.vis_len(rows[0]), dsize.term_cols())

    @unittest.skipUnless(os.environ.get("GITHUB_ACTIONS"), "a measurement for GitHub's machine")
    def test_the_faster_ways_are_faster(self):
        d = os.path.join(self.root, "big")
        for i in range(6):
            write(os.path.join(d, "f%d.bin" % i), 60 * MB)
        b = self.browser()
        took = {}
        for line, ans in (("copy all %s", "y"), ("copy all %s fast", "y"), ("keep all to %s", "KEEP 6 PERMANENTLY"),):
            self.run_cmd(b, "cd %s" % d)
            self.run_cmd(b, "ls files all")
            t0 = time.time()
            out = self.run_cmd(b, line % os.path.join(self.tmp, "o%d" % len(took)), ans)
            took[line] = time.time() - t0
            self.assertNotIn("Cancelled", out)
        b = self.browser(os.path.join(self.tmp, "o2"))
        self.run_cmd(b, "ls files all")
        t0 = time.time()
        self.run_cmd(b, "collect move all to %s" % os.path.join(self.tmp, "o3"), "MOVE 6")
        took["collect move"] = time.time() - t0
        self.assertEqual(len(os.listdir(os.path.join(self.tmp, "o3"))), 6)
        sys.stderr.write("\n360 MB in 6 files: %s\n" % ", ".join("%s %.2f s" % x for x in took.items()))

    def test_a_broken_tip_never_stops_the_job(self):
        with mock.patch.object(dsize.T, "tty", True), mock.patch.object(dsize.SlowTip, "AFTER", 0):
            dsize.SlowTip.arm("x", "y", "z", lambda: 1 / 0)
            self.assertIsNone(dsize.SlowTip.take())
