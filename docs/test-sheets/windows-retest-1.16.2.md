# dsize 1.16.2 Windows test (only what is not tested yet)

Unzip `dsize-portable-1.16.2.zip` to its own folder, for example `C:\myscripts\dsize-1.16.2`, and keep your 1.15.5 folder for part 1. Check that `version` says dsize 1.16.2. This package replaces 1.16.1 (which you have not run): it is 1.16.1 plus the new review ratings. Everything you marked OK on the 1.15.5 sheet stays OK and is not repeated here.

What is in this sheet: parts 1 to 5 are the 1.16 speed lines (you have not run 1.16 yet), part 6 is Hunter again with the new question-and-answer `hunt new` (the 1.16.1 fix for your "JSON error"), and part 7 is the small 1.16.1 changes plus the one optional line you skipped, and part 8 is the new review ratings. Mark each line OK or X, and for any X note what you saw (a screenshot helps). About 50 minutes, plus part 2's whole-drive check whenever it suits you.

For the `python\python.exe` lines, first `cd C:\myscripts\dsize-1.16.2` in a Command Prompt.

## 1. Scan speed, 1.15.5 against 1.16.2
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

## 8. Review ratings (new in 1.16.2)
Use `D:\dsize-test`. Ratings are kept in `review.gz` in the dsize data folder, never inside your files.
- [ ] Start dsize on `D:\dsize-test`, type `top`. The list looks as before: no rating column yet.
- [ ] `rate 1 5`. It says `1 item rated *5 (must keep)` and names the file. `rate 2-3 d`: 2 items rated *D. `rate 4 k`: *K.
- [ ] `top` again. Rows 1 to 4 show `*5`, `*D`, `*D`, `*K` right after the number; the other rows have a blank there. Check with your screen reader that it reads the badge as "star 5" (or similar) and that it is not confusing.
- [ ] `ls`, `ls files`, `find *.txt`, `mem` (if you have items in mem) and `tree`: rated items show their badge, the rest a blank. The badge has its own colour, different from the row number, size and date colours.
- [ ] `rate 4 2`: it says rated *2 and `(was *K)`. `rate 4 -`: `1 rating taken off`. `rate 1 9`: it says the rating comes last, 0-5, k, d or -.
- [ ] `review`: a short status, one line per rating (*5, *D ...) with the number of items and their size, how many are in this folder and below, and `Kept in ...\dsize\review.gz, N B`. Note the size.
- [ ] `review *D`: a numbered list with only the two *D files. `review all`: every rated item. Then `cd` into a sub-folder that holds one of them and `review here`: only the rated items in that folder and below.
- [ ] Folder rating: `cd ..`, `ls`, then `rate <# of a folder> 3`. `ls` shows `*3` next to that folder. `review folders` lists it.
- [ ] One-line action: `delete review *D here`. The confirmation lists the two *D files with their `*D` badge, and asks for `DELETE 2`. Type it. They go to the Recycle Bin and it says `2 review ratings removed with them`. `review` no longer counts any *D.
- [ ] Move keeps the rating: `ls files`, `rate 1 0`, then `move review *0 to D:\dsize-test\Old` and type the MOVE phrase. `review *0` shows the file at its new place in `D:\dsize-test\Old`. `restore last` (RESTORE phrase) puts it back, and `review *0` shows the old place again.
- [ ] Rename keeps the rating: `rename <#> <new name>` on a rated file (y). `review all` shows the new name with the same rating.
- [ ] Copy: `copy review *5 to D:\dsize-test\Best` (y). The *5 file is copied there; the original keeps its rating (the copy has none).
- [ ] Self-heal: rate a file of more than 10 MB `rate <#> 4`, type `q`. In Explorer, move that file into another folder of `D:\dsize-test` (same name). Start dsize on `D:\dsize-test` and scan (or use the saved scan). Under the scan lines it says `Review: 1 rated item moved and was found again.` and `review *4` shows the new place.
- [ ] Renamed outside dsize: quit, and in Explorer rename that same file (for example add "x" to its name). Start dsize again: it says 1 not found where it was. `review missing` lists it. `review fix` says `1 of 1 missing rated item found again` and shows old -> new. `review missing` then says every rated item is where it was.
- [ ] Gone for good: quit, delete a rated file in Explorer, start dsize. `review forget missing` lists it and asks y/N; `n` cancels, then `y` forgets it.
- [ ] `sort rating` after `top`: rated items first (*5 down to *0, then *K, *D), then the rest. `sort rating desc` turns it round.
- [ ] Tab completion: `review *` then Tab offers *0 to *5, *K, *D. `rate 1 ` then Tab offers the ratings.
- [ ] `help` shows a Review line, `help adv` a Review section, `help rate` and `help review` the details.
- [ ] Your files were not changed by rating: right-click a rated file > Properties: the modified date is the same as before you rated it.

