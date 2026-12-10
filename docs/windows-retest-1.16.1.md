# dsize 1.16.1 Windows test (only what is not tested yet)

Unzip `dsize-portable-1.16.1.zip` to its own folder, for example `C:\myscripts\dsize-1.16.1`, and keep your 1.15.5 folder for part 1. Check that `version` says dsize 1.16.1. Everything you marked OK on the 1.15.5 sheet stays OK and is not repeated here.

What is in this sheet: parts 1 to 5 are the 1.16 speed lines (you have not run 1.16 yet), part 6 is Hunter again with the new question-and-answer `hunt new` (the 1.16.1 fix for your "JSON error"), and part 7 is the small 1.16.1 changes plus the one optional line you skipped. Mark each line OK or X, and for any X note what you saw (a screenshot helps). About 35 minutes, plus part 2's whole-drive check whenever it suits you.

For the `python\python.exe` lines, first `cd C:\myscripts\dsize-1.16.1` in a Command Prompt.

## 1. Scan speed, 1.15.5 against 1.16.1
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

## 6. Hunter, redone (1.16.1: no more hand-editing)
`hunt new` now asks a few questions instead of opening Notepad. Enter takes the suggestion in `[ ]`, `q` stops without saving. Folders can be typed with single backslashes.
- [ ] Make three files in `D:\dsize-test\Hunt`: `tax 2023.pdf` (any small PDF renamed is fine), `invoice-7.txt` with the word 2023 inside, and `holiday.txt`.
- [ ] `hunt new Test hunt` and answer: folders `D:\dsize-test\Hunt` · name words `tax invoice` · types `pdf text` · then Enter for every other question (words inside, size, changed after, changed before, copy or move, put them in). It says `saved ...\hunts\test-hunt.json` and draws the plan box: the folder, the filters, COPY in green, the destination with its free space.
- [ ] Wrong answer test: `hunt edit test-hunt`, press Enter on the first three questions, then at Size type `big`. It says that is not a size and asks again; type `-` (clears it) and Enter through the rest. The plan box shows again, unchanged.
- [ ] `hunt test-hunt`, then type `n`. It says cancelled and nothing is copied.
- [ ] `hunt test-hunt`, then Enter. Dee searches, then copies 2 files (tax 2023.pdf and invoice-7.txt, not holiday.txt). The report opens in your browser and lists both, with "COPY (the originals were not touched)".
- [ ] The copies are in `<dsize folder>\hunts\results\test-hunt_<date_time>\D\dsize-test\Hunt\`. The originals are still in `D:\dsize-test\Hunt`.
- [ ] After the run, `open 1` opens the first copy.
- [ ] Notepad still works and forgives: `hunt notepad test-hunt` opens the file. Change the folder line to `"search": ["D:\dsize-test\Hunt"],` (single backslashes) and add `// my test` as a new first line. Save, then `hunt show test-hunt`: the plan box shows, no error.
- [ ] Plain error message: in Notepad delete the comma at the end of the `"name": "Test hunt",` line and save. `hunt show test-hunt` says `test-hunt.json line N, column N: a comma is missing ...`, shows that line with a ^ under the spot, and suggests `hunt edit` or `hunt notepad`. Put the comma back.
- [ ] Boundary: add `"silent": true,` to the profile and save. `hunt test-hunt` refuses and says Hunter only runs visibly. (`hunt edit test-hunt` also removes that line for you and says so.)
- [ ] Double-click `dsize-hunt.cmd` in the dsize folder. The splash shows, it lists your profiles, you pick one, the plan waits for Enter, and the window stays open at the end until you press Enter.
- [ ] Optional: in a cmd window in the dsize folder, `dsize-hunt test-hunt --auto` shows a 5-second countdown; pressing any key cancels it.

## 7. Small 1.16.1 changes and the skipped line
- [ ] `whouse <doc>` and `whousing <doc>` do the same as `whouses <doc>` (your question on the last sheet: `whouses` stays the main name, the other two now work too).
- [ ] `ls files`, then `perma 1`: the title "PERMANENTLY DELETE (no Recycle Bin, cannot be undone):" is now red like the phrase line below it. Type `x` to cancel.
- [ ] In a folder with no sub-folders, `tree`, then `sort size`: it says tree isn't sorted (it used to say "Nothing to sort yet").
- [ ] Optional (skipped last time): in a cmd window, `cd /d D:\dsize-test\Trip`. In dsize, `whouses D:\dsize-test\Trip` finds nothing and says an Explorer or cmd window inside the folder can hold it.
