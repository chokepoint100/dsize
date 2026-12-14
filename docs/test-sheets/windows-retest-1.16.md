# dsize 1.16 Windows test (speed release)

Unzip `dsize-portable-1.16.zip` next to your 1.15.5 folder, for example to `C:\myscripts\dsize-1.16`, and keep the 1.15.5 folder for part 1. Check that `version` says dsize 1.16. Mark each line OK or X, and for any X note what you saw (a screenshot helps). About 20 minutes, plus part 2's whole-drive check whenever it suits you. The 1.15.5 sheet is still open; both can be done in any order.

In the lines below, `cd C:\myscripts\dsize-1.16` first, in a Command Prompt, for the `python\python.exe` commands.

## 1. Scan speed, 1.15.5 against 1.16
- [ ] `python\python.exe tools\bench_scan.py C:\Users\<you> --versus C:\myscripts\dsize-1.15.5\dsize.py` (use the folder where 1.15.5 is). It runs each version 3 times in turn and ends with `best: X s -> Y s = Z x`. Paste the last 5 lines. "totals differ" is fine here (your profile changes while it runs).
- [ ] The same for `E:\` (Storage Spaces) if you have time. Paste the last 5 lines.

## 2. Saved scan catches up by itself (change journal)
- [ ] Start dsize on `D:\dsize-test` and let it scan (Enter = scan now). Type `q` to quit.
- [ ] In Explorer, in `D:\dsize-test`: copy a file of more than 10 MB into a sub-folder, delete a small file, make a new folder with a file in it, and rename one folder.
- [ ] Start dsize on `D:\dsize-test` again and answer `y` to use the saved scan. Under "Loaded scan of ..." a line says `caught up · N folders changed · +X MB · 0.x s`.
- [ ] `rescan changes check`. It says `up to date` (nothing changed since), then runs a full scan quietly and says `check passed: all N folders match a full scan`.
- [ ] `top` lists the copied file. `diff` shows the new folder and the copied file. The renamed folder shows under its new name.
- [ ] `rescan changes off`, `q`, start again with the saved scan: no catch-up line. `rescan changes on` turns it back on.
- [ ] Whole drive: scan `C:\` (full scan, note the time it took), quit, and use the PC normally for an hour or until the next day. Start dsize on C:\ with the saved scan. Note the "caught up ... N folders changed ... s" line (how many seconds). Then `rescan changes check`. Expected: `check passed`, or a few folders that differ in Temp, browser caches or AppData (programs writing at that moment). Paste both lines.
- [ ] USB stick (FAT32): scan `F:\`, quit, start again with the saved scan: no catch-up line. `rescan changes` says it can't catch up and why (no change-journal position on this drive), and points to `rescan all`.

## 3. Bulk folder read measurement (decides a later change)
- [ ] `python\python.exe tools\bench_scan.py C:\Users\<you> --engines`. Paste the output (3 lines with times, and the `bulk read is X x the speed of os.scandir` line).

## 4. Network drive that doesn't answer (optional)
- [ ] Only if you have a mapped network drive: with its server off or asleep, start dsize (or type `drives`). The list appears within about 3 seconds, and that drive says `not answering - server asleep or drive gone; skipped`.

## 5. Nothing else changed
- [ ] Scan `C:\` and browse a little (`ls`, `top`, `tree`, `cd`, `ext`, `age`). Sizes and counts look the same as 1.15.5 showed.
