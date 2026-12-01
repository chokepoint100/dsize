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
import os
import shutil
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


def age(path, seconds):
    """Make a file look older, so a later change is clearly newer than the scan."""
    t = time.time() - seconds
    os.utime(path, (t, t))


class Base(unittest.TestCase):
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
        shutil.rmtree(self.tmp, onerror=onerr)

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


if __name__ == "__main__":
    unittest.main()
