# dsize 1.12 Windows test

About 20 minutes. Mark each line OK or X, and paste what you saw for anything marked X.

Setup: unzip `dsize-portable-1.12.zip` to a new folder, for example `C:\myscripts\dsize-portable-1.12`. Start `dsize C:\` (use the saved scan or rescan, either is fine). Type `version`: it says dsize 1.12.

## 1. Typing a drive or folder on its own

- [ ] With a USB stick in, type `f:\` (its letter). It switches to that drive, like `drive f:\` did. Also try `f:` without the backslash.
- [ ] Type `C:\Users` on its own: you are back on C: inside Users, no "Unknown" message.
- [ ] Type `ls`, then just `2` (a number on its own): you go into folder 2. Type `..` on its own: back up.
- [ ] Type `top`, then `1` on its own: it says the last list is not a folder list and suggests `open 1`. Nothing moves.

## 2. Rescan the folder you are in

- [ ] In `C:\dsize-test`, copy a file of a few MB into it with Explorer. Type `rescan`. One short line appears with the turning arrow and Dee, ending in `refreshed`, the old and new size, and the time. The prompt size goes up. It is quick, because only that folder is read.
- [ ] Type `home`: the drive total went up by the same amount.
- [ ] Type `diff` at the top: the change shows under the folder you rescanned.
- [ ] Type `refresh` in any folder: the same as `rescan`.
- [ ] Optional: `rescan all` scans the whole drive again, like rescan did in 1.11.

## 3. Tree view

- [ ] `cd C:\Users`, then `tree`. Numbered lines, the same order as `ls`. Folders that have subfolders end in a backslash and three dots. The top line names the drive, Users, and the sizes.
- [ ] Type a number on its own: the tree opens that folder. Go two or three levels deep: the top line shortens the higher levels to dots and names only the folder above and the one you are in. Type `..` to go back up.
- [ ] With your screen reader, read a few tree lines. Tell me how the branch marks and the three dots sound, and whether `glyphs ascii` reads better.
- [ ] Type `ls`: back to the size list.

## 4. Files, folders by name, empty and inactive

- [ ] `cd C:\dsize-test`, then `ls files`: numbered file names. `open 1` opens it, `hash 1` hashes it.
- [ ] `scour download` (or any folder name you know): numbered matches from the whole drive with sizes. Type a number on its own: you go there.
- [ ] Make an empty folder `C:\dsize-test\empty1`, and `C:\dsize-test\empty2\inside`. Type `rescan`, then `empty`. Both are listed, empty2 with "1 empty subfolder".
- [ ] `delete 1`: the usual red confirmation. Type the phrase: empty1 goes to the Recycle Bin.
- [ ] `home`, then `inactive 12m`: folders where nothing changed for a year, biggest first. `inactive 2y all` covers the whole drive.

## 5. Duplicates

- [ ] In `C:\dsize-test`, copy one file of 2 MB or more twice (Explorer makes "- Copy" names). `rescan`, then `dupes`. One group with 3 copies, the newest marked with a star.
- [ ] `dupes keep 2`: the star moves to row 2.
- [ ] `dupes clean`: the red delete confirmation lists the two copies without the star. Type the phrase. The starred copy is still there afterwards.
- [ ] `similar` in a folder with "Report (1).pdf" style names: possible groups, nothing selected.

## 6. The rest

- [ ] `offenders`: biggest files, fullest folders, space hogs, and the Recycle Bin size. Paste the Recycle Bin line.
- [ ] `hash 1` followed by a space and 70 zeros: it says the value has the wrong length.
- [ ] Quit. In the dsize folder: `python\python.exe tools\bench_scan.py --selfcheck`. It builds a test folder, ends with "self-check passed", and "test folder removed". Paste the result.
- [ ] Optional: `python\python.exe tools\bench_scan.py C:\Users` again. If the totals differ, it now says the folder changed while the test ran, instead of "please report".
- [ ] `anim off`, then `rescan` in a folder: one plain "refreshing" line, nothing moves. Then `anim on`.

## Notes

- Changed on purpose: `rescan` now means this folder and below. `rescan all` is the old whole-drive rescan. The old many-level tree is now `tree deep`.
- Thread default stays at 1 for local drives: your C: was 1.44 times faster with 4 threads, but E: was twice as slow with more threads.
- Not tested before this sheet: drive letters at the prompt, the Recycle Bin size, sending empty folders and duplicates to the Recycle Bin, and the tree with a screen reader.
