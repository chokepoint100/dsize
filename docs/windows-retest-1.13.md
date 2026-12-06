# dsize 1.13 Windows test

About 15 minutes. Unzip `dsize-portable-1.13.zip`; `version` says dsize 1.13. Mark each line OK or X, and note what you saw for any X.

Use a test folder, e.g. `D:\dsize-test` with a few files and one subfolder. If you have a USB stick, keep it handy for step 4.

## 1. mem basket
- [ ] `cd` to your test folder, `ls files`, then `mem add 1 2`. Quit dsize, start it again: `mem` still lists both files.
- [ ] `mkdir Pasted`, then `cd Pasted`, then `mem paste` and answer y. Dee carries the files across (`anim off`: one plain line). It ends with "2 of 2 collected ... (2 copied and verified)". Both files are in Pasted, and the originals are still where they were.
- [ ] `mem paste` again, then y. The result says "2 already there", and no `(2)` copies appear.
- [ ] `mem trace`: both files show "in place", and the "added" date is shown.
- [ ] In Explorer, move one remembered file to another folder inside the scan. Then in dsize run `mem trace`. That file shows "missing", then "found at <new place> - mem now points there".
- [ ] `hash mem`, `show mem 1`, `open mem 1` work on the mem files.

## 2. collect
- [ ] `ls`, then `collect <# of a folder> to D:\dsize-test\Gathered`, then y. The folder arrives with all its files.
- [ ] `collect mem to D:\dsize-test\Gathered`. Put a different file with the same name as a mem file there first: it arrives as `name (2).ext`, and the existing file is unchanged.
- [ ] `collect move mem to D:\dsize-test\Moved`. Typing `y` cancels, because it needs `MOVE 2`. Run it again and type `MOVE 2`: the files are moved, and `mem` now lists them in `Moved`. Then `restore` with the batch it names puts them back.
- [ ] Optional, different drive: `collect mem to E:\dsize-test` (or another drive). Copies are verified, and the originals stay.
- [ ] `collect` alone lists the batches.

## 3. bridge
- [ ] `bridge mem to D:\dsize-test\View`. The confirmation lists the link kind for each file. Without Developer Mode or admin, it says symbolic links need Developer Mode or admin and uses hard links instead (a red line explains hard links). y builds them.
- [ ] `ls` a folder, then `bridge <# of a folder> to D:\dsize-test\View`. You get a junction without Developer Mode, or a symbolic link with it. Opening `View\<folder>` in Explorer shows the real contents.
- [ ] `bridge mem to E:\dsize-test\View` (another drive). Without Developer Mode, the files become shortcuts (`.lnk`), and double-clicking one opens the original.
- [ ] Optional, as admin (`admin`) or with Developer Mode on: `bridge mem to D:\dsize-test\View2`. It uses symbolic links.
- [ ] `bridge` lists the batches with "N still work". `unbridge last` then y removes only the links, and the originals are untouched.

## 4. USB stick (optional)
- [ ] With a FAT32 stick and a file over 4 GB in mem: `collect mem to F:\x` leaves that file out with the 4 GB reason.
- [ ] `bridge mem to F:\x` says a FAT32 drive allows shortcuts only.

## 5. mkdir and rename
- [ ] `mkdir Trip 2024` works. `mkdir bad?name` and `mkdir CON` are refused with a reason.
- [ ] `ls`, then `rename <#> Trip 2025`. It shows old -> new and asks y/N. After y, `ls` shows the new name with the same size.
- [ ] `rename <#> <a name already in that folder>` is refused, and nothing is overwritten.
- [ ] `ls files`, then `rename <#> photo.txt` on a .jpg. The extension warning appears. Answer n.
- [ ] Rename a file that is in mem with `rename mem 1 newname.ext`. `mem` then shows the new name.

## 6. Look
- [ ] `help` has a Gather line in the Change colour, plus mkdir/rename under Change and the basket line under Memory.
- [ ] Tab after `collect mem to D:\ds` completes the folder (Tab-completion window).
