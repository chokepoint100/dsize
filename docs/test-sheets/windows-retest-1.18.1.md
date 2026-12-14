# dsize 1.18.1 Windows test (lock fixes, lock log, relock, props + 1.18 export tree)

Unzip `dsize-portable-1.18.1.zip` to its own folder (a new folder, so the right-click entries point at it). `version` says dsize 1.18.1. Parts 1-4 are new or fixed in 1.18.1, part 5 is the untested 1.18 part (export tree / import marks). Use `D:\dsize-test\Tidy` with its photos and the `Private` sub-folder from the 1.17 test. About 40 minutes. Mark OK or X, and for X note what you saw.

## 1. Right-click entries and the 1.17 leftover
- [ ] Start dsize once (this rewrites the 1.17 right-click entry). In Explorer, right-click any ordinary folder (Windows 11: Show more options): **no** "Unlock with dsize" and no "Relock with dsize".
- [ ] `cd D:\dsize-test\Tidy`, `ls`, `lock <# of Private>`: refused, `holds LOCKED by dsize_unsealed, left over by an earlier unlock`, with a `lock tidy` hint.
- [ ] `lock tidy Private`: lists the leftover folder(s), files and size, `all exact copies of the files in the folder` (or names a file that differs and keeps that folder). `y`: the copies go to the Recycle Bin. `ls` in Private: only your own files, no `_unsealed` folder.

## 2. Lock, unlock, log
- [ ] Before locking: `cd Private`, `ls files`, `tweak 1 readonly on`, `TWEAK 1`, then `props all` and note the Created dates. `cd ..`.
- [ ] `lock <# of Private>`, `LOCK n FILES`, passphrase twice, hint. **Dee's bar runs through "locking" and "checking" up to 100%**, then the status lines disappear and `locked [x] ...` shows (no "43% checking" line left behind, the cursor blinks again).
- [ ] If asked `Add 'Unlock with dsize' / 'Relock with dsize' ...`: `y` (or type `lock register`). Right-click `Private`: **Unlock with dsize** only. Right-click `Tidy` or any other folder: neither entry.
- [ ] `lock list` (or `locks`): `1  [x] locked  <date>  n files  size  hint: <your hint>` and the path below.
- [ ] With an Explorer window **open on Private** (thumbnails view), right-click `Private`, `Unlock with dsize`: hint shown, passphrase, `unlocked [ ] n files ... back into ...`, the folder opens. In Private: exactly the original files and sub-folders, **no `LOCKED by dsize_unsealed`**, no `(2)` copies. `cd Private`, `ls files`, `props all`: the same Created dates and file 1 still read-only (`tweak 1 readonly off` after).
- [ ] Right-click `Private` now: **Relock with dsize** only (no Unlock). `lock list`: `[ ] unlocked`.

## 3. Relock and remove
- [ ] Right-click `Private`, `Relock with dsize`: a window with the lock screen, `LOCK n FILES`, a new passphrase twice, `Hint ... Enter keeps "<old hint>"`: Enter. `relocked [x] ...`, Enter closes. HOW TO UNLOCK.txt has the old hint. Right-click: Unlock only again.
- [ ] In dsize: `lock list`, `unlock 1` (by number), then `relock 1` (same flow in dsize). `relock D:\dsize-test\Tidy`: `isn't in the lock log - use lock`.
- [ ] `lock list`, `lock remove 1`: asks the passphrase, files back as they were, `Lock removed ... no longer in lock list`. `lock list`: empty. Right-click `Private`: neither entry.
- [ ] Optional: lock a folder on a USB stick, pull it out, `lock list` shows `? not found`; `lock remove <#>`, `y`: gone from the log.
- [ ] `lock unregister`: both entries gone from every folder. `lock register` puts them back where they fit.

## 4. props
- [ ] `cd D:\dsize-test\Tidy`, `ls files`, `props all`: one row per file with Modified, Created, Taken (photos), Read-only and Hidden (`on` in colour, `off` dimmed); the numbers are the same as in `ls files`. Photos whose taken date differs from modified show the taken date in amber with a `tweak <#s> date from taken` hint.
- [ ] `props 2`: just row 2, still numbered 2. `tweak 2 readonly on`, `TWEAK 1`, `props 2`: Read-only `on`. `undo`.
- [ ] `mem add 1-2`, `props mem`: the two files numbered 1-2. `help props` explains it; `help` shows a `props` line, `help adv` too; `props` is in the Look colour.

## 5. export tree + import marks (new in 1.18, not tested yet)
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
