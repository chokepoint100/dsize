# dsize 1.18 Windows test (1.17 tidy release + 1.18 export tree)

Unzip `dsize-portable-1.18.zip` to its own folder. `version` says dsize 1.18. Parts 1-6 are the untested 1.17 sheet, part 7 is new in 1.18. Use a test folder, e.g. `D:\dsize-test\Tidy`, with 4 or 5 photos (IMG_2023... names are best) and a sub-folder `Private` holding a few files. About 40 minutes. Mark OK or X, and for X note what you saw.

## 1. rename many + undo
- [ ] `cd D:\dsize-test\Tidy`, `ls files`, `rename all replace "IMG_" "Trip " dry`: old -> new for each, `Preview only`, nothing renamed.
- [ ] `rename all "{taken:yyyy-mm-dd} {n}"`, type `RENAME n`: files renamed by photo date and number; the list shows the new names.
- [ ] `rename 1-2 same`: the preview numbers them `same 1`, `same 2`. Cancel. `rename 1-2 regex ".*" "x"`: `same name as #1`, nothing renamed.
- [ ] `undo`: every step listed (`rename back ...`), type `UNDO n`: the old names are back. `undo` again takes back the next newest entry.
- [ ] `rename 1 hello.TXT`, y, then `rename 1 hello.txt` (only the case changes): it works.

## 2. history and undo of other operations
- [ ] `ls files`, `copy 1 to D:\dsize-test\Out`, y. `history`: numbered, newest last, `1 copied`. `undo`, `UNDO 1`: the copy goes to the Recycle Bin, the original stays.
- [ ] `delete 1`, `DELETE 1`, then `undo`, `UNDO 1`: the file is back where it was (and gone from the Recycle Bin).
- [ ] `move 1 D:\dsize-test\Out`, `MOVE 1`, `undo`: moved back. `mkdir A\B`, `undo`, `UNDO 2`: both folders gone.
- [ ] `perma 1` on a junk file, then `undo`: `can't be undone: deleted permanently`, nothing asked.
- [ ] `history`, then `undo 3` (an older entry): only that entry's steps are shown; something already undone says so.

## 3. tweak
- [ ] `ls files`, `tweak all date from name dry`: old -> new modified dates read from the names; files without a date in the name say `no date in the name`.
- [ ] `tweak 1 readonly on`, `TWEAK 1`: Explorer Properties shows Read-only. `undo`: cleared. `tweak 1 hidden on`, then `undo`.

## 4. lock / unlock
- [ ] `ls`, `lock <# of Private>`: the screen shows files/size, two red lines (deleted PERMANENTLY, NO recovery). Type `LOCK n FILES`, a passphrase twice, a hint.
- [ ] Explorer: `Private` holds only `LOCKED by dsize.dee` and `HOW TO UNLOCK.txt` (with your hint). dsize offers "Unlock with dsize" on the right-click menu: `y`.
- [ ] `lock C:\Windows`, `lock D:\`, `lock <the dsize folder>`: all refused.
- [ ] Right-click `Private` in Explorer, `Unlock with dsize` (Windows 11: Show more options): a window asks the passphrase (shows the hint). Wrong once, then right: files back, the folder opens.
- [ ] Right-click any other folder, `Unlock with dsize`: `Not locked`, Enter closes.
- [ ] In dsize: `lock Private` again, then `unlock Private`: files back. `lock unregister`: the right-click entry is gone.

## 5. safepoint
- [ ] Normal window: `safepoint`: says to type `admin` first. `safepoint auto`: `off (the default)`.
- [ ] `admin`, in the admin window: `safepoint test`. Either `Restore point made` or `Windows used the restore point from N hours ago` (if one was made in the last 24 h), or `System Restore is turned off` (dsize does not switch it on). Note which.
- [ ] `safepoint list` (admin): your points with dates. `safepoint open` starts Windows' restore wizard (close it). `safepoint settings` opens System Protection.

## 6. longpaths and help
- [ ] `longpaths D:\dsize-test`: first line says whether Windows long path support is on; any long or awkward names are numbered (or `Nothing found`).
- [ ] `help`: Change line shows `rename <#s> <new name|rules> ... undo ... history` and a Lock line. `help adv`: Tidy, Lock and Restore lines, command words in colour. `help rename` and `help lock` give the details.

## 7. export tree + import marks (new in 1.18)
Use a drive scan, e.g. `C:\` or `D:\`. Rate a couple of items first if none are rated (`ls`, `rate 2 d`).
- [ ] `export tree`: the files are listed with a progress line, then `tree page saved ... (opened in your browser)` and a line with folders, files and the page size. Note how long it took and the size.
- [ ] Page top: summary cards (size, files, folders, newest, scanned, free, rated items) and `Size by file type` (click to open).
- [ ] Tree: ▸ opens a folder, ▾ closes it; a click on a folder name does the same. `Open 2`, `3`, `all`, `Collapse` work. Scroll down and right: the number columns stay on the left, the header stays on top.
- [ ] Your rated items show `*D` (etc.) in the rate column. `Show` -> `rated *D`: just those, with full paths.
- [ ] Search `*.mp4` + Enter: every .mp4 with its path and the count/size above. Click one path: the tree opens at it and it flashes.
- [ ] Tick a folder: everything inside shows ticked and greyed; its parents say `✓ ticked inside`; the line above says `1 ticked · <size> · <files> files`. Tick 2-3 files elsewhere.
- [ ] Close the tab and open the page again from `Documents\dsize_reports`: the ticks are still there (`Loaded ticks kept in this browser`).
- [ ] `Save page with ticks`: a `...-ticked.html` lands in Downloads. Open it (also fine in another browser): the ticks are in it.
- [ ] `Export marks for dsize`: `dsize-marks-<date>.json` in Downloads.
- [ ] In dsize: `import marks`: the numbered list of what you ticked, with the total. Rename or change one ticked file in Explorer and `import marks` again: it is listed as changed and left out; `import marks changed` loads it too. Delete a ticked junk file in Explorer: `no longer there`.
- [ ] On the imported list: `delete 1` shows the usual list and asks for `DELETE 1` (answer no). `mem add all` works. `move 2 D:\dsize-test\Out`, `MOVE 1`, then `undo`.
- [ ] `export tree here` (in a sub-folder), `export tree folders` (quick, no files), `export tree min 10MB` (`(N smaller files)` rows).
- [ ] `help`: Reports line shows `export tree` and `import marks`. `help export`, `help import` explain them.
