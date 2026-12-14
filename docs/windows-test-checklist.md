# dsize Windows test checklist (1.4 to 1.9)

> Written for 1.9. Each later release has its own, shorter Windows test sheet in `docs/test-sheets/`; the checks below still apply to the basics.

Versions 1.4 to 1.9 have only been tested on Linux. This checklist covers what needs a real Windows PC. It takes about 30 to 40 minutes.

**Setup.** Unzip `dsize-portable-1.9.zip` to `C:\myscripts\dsize`. Make a test folder `C:\dsize-test` with a few copies of a large file (an `.iso` or video of 10 MB or more), some photos, a song, a Word file and a PDF. Make a second test folder inside your OneDrive folder, for example `OneDrive\dsize-test`, with one small file you don't mind losing.

Note which steps fail and paste the error text, or a screenshot of the window, back into the project.

## 1. Start-up (1.9)

- [ ] Double-click `dsize-admin.cmd`. Windows asks for permission, then the drive list appears.
- [ ] In a terminal in the dsize folder, `dsize --version` prints `dsize 1.9`.
- [ ] Type `C:\dsize-test` at the drive prompt. The scan finishes and shows the folder list.

## 2. Open, play, show as Administrator (1.3 and 1.4)

- [ ] `media`, then `open <#>` on a photo. It opens in Photos (this failed in 1.3).
- [ ] `play <#>` on a video or song. It opens in the default player.
- [ ] `play 1-3` with several songs or videos. A playlist opens.
- [ ] `show <#>`. Explorer opens with the file selected.

## 3. Copies and file memory (1.4 and 1.5)

- [ ] `top`, then `match <#>` on one of the copied large files. The other copies are listed.
- [ ] `mem add <#>`, quit dsize, start it again. The prompt shows `[mem 1]` and `mem` lists the file.
- [ ] `mem check in all` finds the copies. `mem clear` empties it.

## 4. Navigation (1.6)

- [ ] Scan `C:\` (as admin). `cd 1,1` dives two levels and prints the route. `up 2` and `home` work.

## 5. Documents (1.7)

- [ ] `docs` lists the Word file and the PDF.
- [ ] `docs contains <a word in the Word file>` finds it and shows a snippet.
- [ ] Try the same with a word from the PDF. Some PDFs have no searchable text: note if this one doesn't work.

## 6. Metadata (1.8)

- [ ] `media photos details` shows camera and date taken for a phone or camera photo.
- [ ] `meta <#>` on a song shows artist, album and length.
- [ ] `meta <#>` on a phone video shows length and size (width x height).
- [ ] `docs with author=<your name>` finds a Word file you wrote.

## 7. Delete and move safety (1.1, fixed in 1.9)

Use only files in `C:\dsize-test` and `OneDrive\dsize-test`.

- [ ] `top`, then `delete <#>`. The confirmation shows "From the list: top ...". Typing `DELETE 1` sends the file to the Recycle Bin. Check it is there.
- [ ] Changed file: `top`, then edit or re-save one listed file in another program, then `delete <#>`. It is left out as "changed since the scan".
- [ ] Changed folder: `cd` into `C:\dsize-test`'s parent, `ls`, copy a new file into `dsize-test` in Explorer, then `delete <# of dsize-test>`. It is left out as "changed since the scan".
- [ ] Ticked checklist: `top`, `print t`. In the .txt that opens, change one `[ ]` to `[x]` and save. Edit that file, then `ticked` and `delete all`. It is left out as "changed since the scan" (this was not checked before 1.9).
- [ ] OneDrive: `drive` to your OneDrive test folder (or `cd` to it), list the file, `delete <#>`. A red warning names OneDrive and the phrase is `DELETE 1 EVERYWHERE`. Typing only `DELETE 1` cancels.
- [ ] USB stick (if you have one): scan a folder on it and `delete <#>` a test file. A warning says there is no Recycle Bin and the phrase is `PERMANENTLY DELETE 1`.
- [ ] Read-only: mark a test file read-only (Properties > Read-only), then `delete <#> --permanent`. It is deleted.
- [ ] `move <#>`, then `restore last`. The file goes to `C:\_dsize_moved\...` and comes back.
- [ ] `info` and `diff` still work after `rescan`.

## 8. Long paths and odd names (1.1)

- [ ] Make a folder path longer than 260 characters in the test folder. The scan counts it and `top` lists the file.
- [ ] A folder or file name with spaces, an apostrophe or non-English letters lists, opens and moves correctly.

## Optional: automated tests on Windows

If Python is installed, run `python -m unittest discover -s tests -v` in the repo folder. This includes two Windows-only tests (Recycle Bin, and drives without a Recycle Bin).
