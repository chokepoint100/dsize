# dsize 2.2.7 Windows test

Unzip `dsize-portable-2.2.7.zip` into a NEW folder. About 20 minutes. Use copies for everything that deletes.
Mark OK or X, and for X note what you saw.

## 1. Capitals
- [ ] `version` says dsize 2.2.7.
- [ ] `UNDO`, `LS FILES`, `Top 5` and `HELP Copy` work like the small ones.

## 2. find
- [ ] Go to the folder that holds `old_download_reviewbeforedelete`. Type `find .mp4 exc \old` and press Tab: the name is completed. Enter: the files in that folder are left out.
- [ ] `find .jpg` in a photo folder with small photos: it says how many smaller files match and how to list them.
- [ ] `find .jpg min 500KB` lists them. Check one or two sizes in Explorer (`show 1`).
- [ ] `find .mp4 min 1MB max 50MB exc \old_download_reviewbeforedelete\` lists only those sizes, without that folder.

## 3. sidecars
Use a copy of a folder with photos and .xmp files. Delete one photo in Explorer, so that its .xmp file is left.
- [ ] `sidecars` lists every .xmp file with its photo, and marks the one without as orphan.
- [ ] `sidecars orphans` lists only that one. `sidecar orphan` and `orphans` do the same.
- [ ] `sidecars clear` deletes nothing and names the right command.
- [ ] `sidecars orphans clear` asks for DELETE 1 and sends only that file to the Recycle Bin.
- [ ] `hogs xmp` and `hogs xmp orphans` do the same for the whole scan.

## 4. copy ... fast
- [ ] The same slow copy as last time, without `fast`: if Dee's tip comes, it names a share of the time ("about 40% of the time here"). If the check costs little on your PC, no tip comes. What happened: ____
- [ ] The same copy with `fast`. Note both times: ____ and ____. Does the difference fit what Dee said?

## 5. Ultra mode
- [ ] `help` doesn't name it. The last lines of `help adv` name `help ultra`.
- [ ] `ultra on`, then y. `ux li` lists every short form, `ux li cp` the option words of copy.
- [ ] `help asst on`, then type slowly, without Enter: `cp 1-3 D:\tiptest2 f`. The second window shows `copy 1-3 D:\tiptest2 fast` while you type, with the help of copy below.
- [ ] Your screen reader reads your typing in the main window as before.
- [ ] `ls fi`, then `cp 1-3 D:\tiptest2 f` and y: it copies.
- [ ] `un`: it asks for U and a number, for example U1. Type it in small letters: it works.
- [ ] `t`, then `dl 1` on a copy: it asks for D1. Type D2 first: cancelled. Again with D1: it goes to the Recycle Bin.
- [ ] `f .mp4 x \old` and Tab completes the folder.
- [ ] `cp 1 "Plan f"` offers to copy into a folder called Plan f. Answer n.
- [ ] Full commands still work, and `ultra off` brings the normal phrases back.

Notes:
