# dsize 1.14.5 Windows test (also covers 1.14.2 to 1.14.4)

This takes about 8 minutes. Unzip `dsize-portable-1.14.5.zip` and check that `version` says dsize 1.14.5. 1.14.1 passed already; this one sheet covers everything after it. Mark each line OK or X, and for any X, note what you saw.

Use the same `D:\dsize-test` as before. Make sure it has a few files in sub-folders (for example `Trip\a.jpg`, `Trip\b.mp4`, `Work\report.pdf` and `Old\notes.txt`). Also make one **new, empty** text file in Explorer: `Old\empty.txt`.

## 1. mem add with several paths (the 1.14.1 X)
- [ ] First, `ls files` inside `D:\dsize-test\Trip` to see the real file names. If Explorer hides extensions, the real name may be `a.jpg.jpg`.
- [ ] `mem add D:\dsize-test\Trip\a.jpg` on a name that isn't there: it says "not found" and lists what Trip has. If a file is really `a.jpg.jpg`, it says Explorer hides extensions.
- [ ] `mem add \dsize-test\Trip\<a real file name>` (no drive letter) finds it on D:, not on C:.
- [ ] `mem clear`, then `mem add D:\dsize-test\Trip\a.jpg D:\dsize-test\Trip\b.mp4 D:\dsize-test\Work\report.pdf`. All 3 are fingerprinted, and the result says "3 added".
- [ ] One at a time works as before: `mem add D:\dsize-test\Old\notes.txt` says "1 added".
- [ ] `mem add D:\dsize-test\Old\empty.txt` is added (empty files used to be refused). Adding it again says "already in memory".
- [ ] `mem add D:\dsize-test\nope.txt D:\dsize-test\Old\notes.txt` says "skipped (not found)" for nope.txt, and notes.txt says "already in memory".
- [ ] `ls`, then `mem add 1, D:\dsize-test\Work`: the folder listed as 1 and Work are both added. If 1 is Work itself, the second one says "already in memory".
- [ ] `mem check in all` runs. It says how many folders or empty files it left out.

## 2. Percentages in the scan summary (1.14.2)
- [ ] When a scan of C: opens, the summary shows `Scanned: ... (NN% of the drive)`.
- [ ] The Unaccounted line shows its share too, for example `Unaccounted: 677.0 MB (0.1% of the drive) - hidden system files, ...`. Anything under 0.1% shows as `<0.1%`.
- [ ] `info` shows the same lines.

## 3. ls files deep (1.14.3)
- [ ] In `D:\dsize-test`, type `ls files`. Because there are only sub-folders here, it says so and suggests `ls files deep`.
- [ ] `ls files deep` lists every file in the sub-folders as one numbered list, biggest first, with paths like `Trip\a.jpg`. The header says "N files in and below D:\dsize-test".
- [ ] `show 1` opens Explorer at that file. `mem add 2` remembers the second file.
- [ ] `ls files deep name` sorts the list A to Z, and `ls files deep new` puts the newest first.
- [ ] `ls files deep limit t s 5` shows the 5 biggest files and adds a view code.
- [ ] Try `ls files deep` on the dsize folder itself. It says how many system/app files it skipped; `ls files deep system` includes them.
- [ ] On a big folder (for example `C:\Users\<you>`), a progress line runs while it walks. Ctrl+C stops it and keeps the files found so far.
- [ ] Plain `ls files` in a folder that has files lists only the files directly in it, as before.
