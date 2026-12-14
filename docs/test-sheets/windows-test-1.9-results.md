# dsize Windows test checklist (1.4 to 1.9)

Versions 1.4 to 1.9 have only been tested on Linux. This checklist covers what needs a real Windows PC. It takes about 30 to 40 minutes.

**Setup.** Unzip `dsize-portable-1.9.zip` to `C:\myscripts\dsize`. Make a test folder `C:\dsize-test` with a few copies of a large file (an `.iso` or video of 10 MB or more), some photos, a song, a Word file and a PDF. Make a second test folder inside your OneDrive folder, for example `OneDrive\dsize-test`, with one small file you don't mind losing.

Note which steps fail and paste the error text, or a screenshot of the window, back into the project.

## 1. Start-up (1.9)

- [OK ] Double-click `dsize-admin.cmd`. Windows asks for permission, then the drive list appears.
- [X] In a terminal in the dsize folder, `dsize --version` prints `dsize 1.9`. [not working / available]
- [X] Type `C:\dsize-test` at the drive prompt. The scan finishes and shows the folder list. 

## 2. Open, play, show as Administrator (1.3 and 1.4)

- [OK] `media`, then `open <#>` on a photo. It opens in Photos (this failed in 1.3).
- [OK] `play <#>` on a video or song. It opens in the default player.
- [OK] `play 1-3` with several songs or videos. A playlist opens.
- [OK] `show <#>`. Explorer opens with the file selected.

## 3. Copies and file memory (1.4 and 1.5)

- [OK] `top`, then `match <#>` on one of the copied large files. The other copies are listed.
- [OK] `mem add <#>`, quit dsize, start it again. The prompt shows `[mem 1]` and `mem` lists the file.
- [OK] `mem check in all` finds the copies. `mem clear` empties it.

## 4. Navigation (1.6)

- [OK] Scan `C:\` (as admin). `cd 1,1` dives two levels and prints the route. `up 2` and `home` work.

## 5. Documents (1.7)

- [OK] `docs` lists the Word file and the PDF.
- [OK] `docs contains <a word in the Word file>` finds it and shows a snippet.
- [X] Try the same with a word from the PDF. Some PDFs have no searchable text: note if this one doesn't work. [most PDFs unable to scan for word]

## 6. Metadata (1.8)

- [OK] `media photos details` shows camera and date taken for a phone or camera photo.
- [OK] `meta <#>` on a song shows artist, album and length.
- [OK] `meta <#>` on a phone video shows length and size (width x height).
- [OK] `docs with author=<your name>` finds a Word file you wrote.

## 7. Delete and move safety (1.1, fixed in 1.9)

Use only files in `C:\dsize-test` and `OneDrive\dsize-test`.

- [OK] `top`, then `delete <#>`. The confirmation shows "From the list: top ...". Typing `DELETE 1` sends the file to the Recycle Bin. Check it is there.
- [OK] Changed file: `top`, then edit or re-save one listed file in another program, then `delete <#>`. It is left out as "changed since the scan".
- [OK] Changed folder: `cd` into `C:\dsize-test`'s parent, `ls`, copy a new file into `dsize-test` in Explorer, then `delete <# of dsize-test>`. It is left out as "changed since the scan".
- [OK] Ticked checklist: `top`, `print t`. In the .txt that opens, change one `[ ]` to `[x]` and save. Edit that file, then `ticked` and `delete all`. It is left out as "changed since the scan" (this was not checked before 1.9).
- [OK] OneDrive: `drive` to your OneDrive test folder (or `cd` to it), list the file, `delete <#>`. A red warning names OneDrive and the phrase is `DELETE 1 EVERYWHERE`. Typing only `DELETE 1` cancels.
- [OK] USB stick (if you have one): scan a folder on it and `delete <#>` a test file. A warning says there is no Recycle Bin and the phrase is `PERMANENTLY DELETE 1`.
- [X] Read-only: mark a test file read-only (Properties > Read-only), then `delete <#> --permanent`. It is deleted.  [read-only file simply deleted using DELETE 1 , no notice shown]
- [OK] `move <#>`, then `restore last`. The file goes to `C:\_dsize_moved\...` and comes back.
- [OK] `info` and `diff` still work after `rescan`.

## 8. Long paths and odd names (1.1)

- [OK] Make a folder path longer than 260 characters in the test folder. The scan counts it and `top` lists the file.
- [OK] A folder or file name with spaces, an apostrophe or non-English letters lists, opens and moves correctly.

## Optional: automated tests on Windows 

- Unsure how to do - skipped.

If Python is installed, run `python -m unittest discover -s tests -v` in the repo folder. This includes two Windows-only tests (Recycle Bin, and drives without a Recycle Bin).


IMPROVEMENT NEEDED - Multi-threaded scanning so that all types of scanning completes faster.
