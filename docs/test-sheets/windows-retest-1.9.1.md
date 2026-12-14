# dsize 1.9.1 Windows retest

This only covers what changed since your 1.9 test. It takes about 10 minutes.

**Setup.** Unzip `dsize-portable-1.9.1.zip` to a new folder, for example `C:\myscripts\dsize-1.9.1` (keep 1.9 until this passes). Use the same `C:\dsize-test` folder. Copy in a few of the PDFs that `docs contains` could not search last time, plus one scanned PDF if you have one.

Mark each line `[OK]` or `[X]`, and paste the error text or a screenshot for anything that fails.

## 1. Version

- [ ] Open **Command Prompt** (not PowerShell) in the dsize folder: click the folder's address bar in Explorer, type `cmd`, press Enter. Type `dsize --version`. It prints `dsize 1.9.1`, the Python version and the path of dsize.py.
- [ ] In **PowerShell** in the same folder, type `.\dsize --version` (dot, backslash, dsize: the dot matters, `\dsize` or `/dsize` won't work). It prints the same. (Plain `dsize --version` doesn't work in PowerShell. That's a PowerShell rule, not a dsize bug.)
- [ ] Double-click `dsize-admin.cmd`. At the drive prompt type `version`. It prints the version and asks again. Inside dsize after a scan, `version` works too.

## 2. Folder path at the drive prompt

You marked this `[X]` without a note in the 1.9 test. dsize 1.9.1 has no change here, because it works in my tests.

- [ ] Double-click `dsize-admin.cmd`, type `C:\dsize-test` at the drive prompt and press Enter. The scan runs and the folder list appears.
- If it fails, please note exactly what you typed and what dsize printed (for example "is not a drive number, a drive letter or an existing folder"). If it worked and the `[X]` was a slip, just say so.

## 3. PDF search

- [ ] `cd` to `C:\dsize-test` (or scan it), then `docs pdf` lists your PDFs.
- [ ] `docs contains <a word you can see in one of the PDFs>`. The PDF is found and a snippet with the word is shown. Try two or three different PDFs (from Word, a browser "Save as PDF", a bank or utility statement).
- [ ] Any PDF that can't be searched is listed by name under "Could not search inside ..." with a reason: scanned (no text layer), password-protected, encoded fonts, or damaged. Nothing is skipped silently.
- [ ] If a PDF still isn't found but you can select and copy the word in a PDF viewer, note the file's origin (which program made it). Don't send the file if it's private.

## 4. Read-only delete (the safety fix)

Use only test files in `C:\dsize-test`.

- [ ] Mark a test file read-only (right-click > Properties > Read-only > OK). In dsize, `rescan`, then `top` and `delete <#>`. The list shows `[READ-ONLY]` next to the file, a red line starts with `READ-ONLY:`, and the phrase is `DELETE 1 READ-ONLY`.
- [ ] Type only `DELETE 1`. It says "Cancelled - nothing was changed" and the file is still there.
- [ ] `top`, `delete <#>` again and type `DELETE 1 READ-ONLY`. The file goes to the Recycle Bin.
- [ ] Same with `--permanent`: the phrase is `PERMANENTLY DELETE 1 READ-ONLY`, and `PERMANENTLY DELETE 1` cancels.
- [ ] Folder: put a read-only file inside a test sub-folder, `rescan`, `ls`, `delete <# of that folder>`. The warning says the folder contains 1 read-only file and the phrase includes `READ-ONLY`.
- [ ] Move: `move <# of a read-only file>` asks for `MOVE 1 READ-ONLY`. Then `restore last` brings it back.
- [ ] A normal (not read-only) file still asks for plain `DELETE 1`, with no read-only warning.

## Optional: automated tests

Needs Python installed (not the bundled one). Unzip `dsize-github-repo.zip`, open Command Prompt in the `dsize` folder inside it and run `python -m unittest discover -s tests -v`. It should end with `OK`. Three tests only run on Windows, including "plain DELETE 1 must NOT remove a read-only file".
