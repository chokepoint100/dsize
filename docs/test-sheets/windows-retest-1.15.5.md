# dsize 1.15.5 Windows test (also covers 1.15.4, 1.15.3, 1.15.2, 1.15.1, 1.15, 1.14.6 and 1.14.7)

One package, one sheet. Unzip `dsize-portable-1.15.5.zip` (for example to `C:\myscripts\dsize`) and check that `version` says dsize 1.15.5. This sheet is the 1.15.4 sheet with two changes: part 9 no longer needs the `Sealed` folder made first (the 1.15.5 fix), and part 10 switches folders by typing the path on its own. **Lines you already marked OK on the 1.15 sheet stay OK; only parts 10 to 13 are new.** Mark each line OK or X, and for any X, note what you saw. A screenshot of an X helps a lot. Parts 1 to 5 are the 1.14.6 and 1.14.7 lines you have not run yet; parts 6 to 9 are 1.15, part 10 is 1.15.1, part 11 is 1.15.2, part 12 is 1.15.3, part 13 is 1.15.4. About 35 minutes in all; parts can be done on different days.

**Prepare:** use `D:\dsize-test` with a few files in sub-folders, as before. Also have:
- a `.docx` or `.xlsx` file there that you can open in Word or Excel, called `doc` below
- a `.txt` file there that you can open in Notepad
- a USB stick or a second PC for part 9 (optional)

## 1. Collect default is flat again (1.14.7)
- [ ] `layout reset`, then `layout`. It says items go all side by side (flat).
- [ ] `collect mem to D:\dsize-test\Flat`, then y. The files land straight in `Flat`, not in sub-folders. `collect mem to D:\dsize-test\Src by source` still makes sub-folders.

## 2. sort (1.14.6)
- [ ] `ls files deep`, then `sort name`. The rows are A to Z and numbered 1, 2, 3 again. The prompt has a new view code.
- [ ] `sort size asc` puts the smallest first. `sort size` puts the biggest first. `sort ext` groups by extension.
- [ ] After `sort date`, `show 1` opens Explorer at the newest file.
- [ ] `ls`, then `sort name desc`, then `cd 1` goes into the folder now listed as 1.
- [ ] `goto <the code before the sort>` brings back the unsorted list.
- [ ] `tree`, then `sort size`, says tree isn't sorted. `sort colour` shows the usage line.
- [ ] Optional: `dupes`, then `sort size asc`. The groups reorder, and each group's copies stay together.

## 3. lookup (1.14.6)
- [ ] `ls files deep`, then `lookup trip`. Only rows with "trip" in the path show, and **they keep their numbers** (not 1, 2, 3).
- [ ] `show <one of those numbers>` opens that same file.
- [ ] `lookup "test\Trip\a"` and `lookup .jpg` both work. `lookup zzz` says no row matches and points to find and scour.
- [ ] A second `lookup` searches the whole list again, not just the last lookup's rows.

## 4. whouses (1.14.7)
- [ ] Open `doc` in Word or Excel. `whouses "D:\dsize-test\<path of doc>"` lists WINWORD.EXE or EXCEL.EXE with a pid, "app window" and the file name.
- [ ] `whouses D:\dsize-test` (the whole folder) finds the same program and says how many files it checked.
- [ ] With the file closed, `whouses <doc>` says no program has it open.
- [ ] Open the `.txt` in Notepad, then `whouses <txt>`. Notepad often does **not** keep a file open, so "no program" is a correct answer here.
- [ ] With `doc` open, `delete <# of doc>` fails, and the error line ends with `whouses "..." shows which`.

## 5. close and end (1.14.7)
- [ ] Type a few words in `doc` without saving. `whouses <doc>`, then `close 1`. It asks y/N, and `n` cancels.
- [ ] `close 1` and `y`: Word asks whether to save. dsize waits up to 10 s, then says it is still running and points to `end`. Choose "Don't save" in Word. A new `whouses <doc>` shows nothing.
- [ ] Open `doc` again, `whouses <doc>`, then `end 1`. A red warning says unsaved work is lost, and the phrase is like `END WINWORD 4120`. Typing `y` cancels. Typing the phrase ends Word.
- [ ] Optional: `whouses C:\Windows\System32\config\SYSTEM` (Windows may not report this one; if it lists programs), any core process (System, svchost ...) is marked "left alone" and `end` on it is refused.
- [ ] Optional: in a cmd window, `cd /d D:\dsize-test\Trip`. `whouses D:\dsize-test\Trip` finds nothing and says an Explorer or cmd window inside the folder can hold it.

## 6. Reports: export html (1.15)
- [ ] In `D:\dsize-test`, type `export html`. Dee says it is building the report, then "report saved" with a path in `Documents\dsize_reports`, and the page opens in your browser.
- [ ] The page shows the DSIZE header, the summary boxes, a treemap, and tables of the biggest folders and files.
- [ ] Click a folder in the treemap: it opens that folder. Click the path above the treemap to go back.
- [ ] "Colour by age" recolours the treemap green (new) to red (old). "Colour by type" brings back the type colours.
- [ ] `cd` to the top of C: and `export html` again: the page still opens quickly and the treemap works.
- [ ] Plain `export` still makes the CSV file, and its last line suggests `export html`.
- [ ] Optional, with your screen reader: the tables below the treemap read as normal tables.

## 7. Snapshots and compare (1.15)
- [ ] In `D:\dsize-test`, `snap save before`. It says the snapshot is saved, with its size.
- [ ] `snap` lists it, numbered. `snap save before` again says that name is taken.
- [ ] Copy a big file (over 10 MB) into `D:\dsize-test\Work`, and delete another file there in Explorer. Then `rescan`.
- [ ] `compare before`: Work shows as grown, "New big files (1" lists the copied file, the deleted one is under "Big files that are gone" if it was over 10 MB, and the last line says how much shrank and grew.
- [ ] `cd 1` goes into the first folder of that list.
- [ ] `compare before html` writes a compare page and opens it.
- [ ] `snap delete before`, then `y`. `snap` no longer lists it.
- [ ] `snap all` shows an automatic snapshot named `auto-<today>` for each drive you scanned today. `snap auto off`, then `snap auto` says off. Turn it back on with `snap auto on`.

## 8. Hunter (1.15)
- [ ] Make three files in `D:\dsize-test\Hunt`: `tax 2023.pdf` (any small PDF renamed is fine), `invoice-7.txt` with the word 2023 inside, and `holiday.txt`.
- [ ] `hunt new Test hunt`. It says where it made the profile and opens it in Notepad.
- [ ] In Notepad change `"search"` to `["D:\\dsize-test\\Hunt"]` (two backslashes each), `"types"` to `["pdf", "text"]`, `"size"` min to `""`, save and close.
- [ ] `hunt show test-hunt` draws the plan box: the folder, the filters, COPY in green, the destination with its free space.
- [ ] `hunt test-hunt`, then type `n`. It says cancelled and nothing is copied.
- [ ] `hunt test-hunt`, then Enter. Dee searches, then copies 2 files (tax 2023.pdf and invoice-7.txt, not holiday.txt). The report opens in your browser and lists both, with "COPY (the originals were not touched)".
- [ ] The copies are in `<dsize folder>\hunts\results\test-hunt_<date_time>\D\dsize-test\Hunt\`. The originals are still in `D:\dsize-test\Hunt`.
- [ ] After the run, `open 1` opens the first copy.
- [ ] Add `"silent": true,` to the profile and save. `hunt test-hunt` refuses and says Hunter only runs visibly. Take the line out again.
- [ ] Double-click `dsize-hunt.cmd` in the dsize folder. The splash shows, it lists your profiles, you pick one, the plan waits for Enter, and the window stays open at the end until you press Enter.
- [ ] Optional: in a cmd window in the dsize folder, `dsize-hunt test-hunt --auto` shows a 5-second countdown; pressing any key cancels it.

## 9. Seal and unseal (1.15)
- [ ] `cd` into `D:\dsize-test`, `ls`, then `seal <# of a folder> to D:\dsize-test\Sealed\trip` (make sure `Sealed` does **not** exist yet: 1.15.5 fix). The Into line says `Sealed` is a new folder. The list, the "NO passphrase recovery" warning and the other notes show, then `[y/N]`. Type `y`.
- [ ] The passphrase prompt shows nothing while you type. A short one (under 10 characters) is refused; two different ones say they do not match.
- [ ] With a good passphrase typed twice, the wax-seal animation runs (sealing, then checking), and it ends "sealed and checked" with the path `D:\dsize-test\Sealed\trip.dee`.
- [ ] Open `trip.dee` in Notepad: it is unreadable bytes; no file names are visible.
- [ ] `seal info D:\dsize-test\Sealed\trip.dee` shows the format and settings, no names.
- [ ] `unseal D:\dsize-test\Sealed\trip.dee list` with a wrong passphrase says "Wrong passphrase ... Nothing was written" and lets you try again; the right one lists the names and sizes.
- [ ] `unseal D:\dsize-test\Sealed\trip.dee` makes `trip_unsealed` next to it with the same files. Doing it again makes `trip_unsealed (2)`; nothing is overwritten.
- [ ] After the first seal, dsize asked whether .dee files should open in dsize with a double-click. Say `y` (or later type `seal register`). Double-click `trip.dee` in Explorer: dsize opens, asks the passphrase, unseals next to the file, shows it in Explorer, and waits for Enter.
- [ ] `seal unregister` turns the double-click off again (Explorer may need a moment to forget the icon).
- [ ] Damage test: copy `trip.dee` to `broken.dee`, open `broken.dee` in Notepad, change one character in the middle, save. `unseal broken.dee` says it is damaged (with a percentage) and nothing was written.
- [ ] Time a bigger one: seal a folder of about 1 GB and write down how long sealing and checking took: ________
- [ ] Optional: copy `trip.dee` to a USB stick or another PC with dsize and `unseal` it there.
- [ ] Optional: `seal <#> remove` on a test file: after "sealed and checked" the normal delete confirmation (DELETE 1) appears for the original.

## 10. Copy, move, cut and paste in one line (1.15.1)
- [ ] In `D:\dsize-test`, `ls files deep`. Then `move 1-2 D:\New folder\` (no `to`). No "invalid literal" error: it lists the 2 items, says the destination is a new folder, and asks for `MOVE 2`. Type it. Both files are now straight in `D:\New folder`.
- [ ] `restore last` (type the RESTORE phrase) puts them back.
- [ ] `ls files deep`, then `move 1 to "D:\New folder"` and `move 1 D:\New folder` also work (cancel with Enter).
- [ ] `copy 2 D:\New folder`, then `y`. The copy is checked, the original stays. `copy 2 D:\New folder` again says "already there".
- [ ] `cut 1`, then `cut` on its own shows it is marked. Type `D:\New folder` on its own (Enter = use a saved scan, r = rescan), then `paste`, then the MOVE phrase. The file moves there.
- [ ] `D:\dsize-test` on its own, `ls files deep`, `copy 3` (no folder), `D:\New folder` on its own, `paste`, `y`: a checked copy arrives. (`cd <path>` only works inside the current scan; outside it dsize says to type the path on its own.)
- [ ] Tab: type `move 1 D:\New fo` and press Tab. It completes to `D:\New folder\`. `move ` + Tab offers the list numbers, mem and all.
- [ ] `move 1-2` with no folder still goes to the holding folder `D:\_dsize_moved\<date_time>` (cancel with Enter).
- [ ] With something in mem: `copy mem D:\New folder` copies the basket there.

## 11. Finish a move later with last (1.15.2)
- [ ] In `D:\dsize-test`, `ls files deep`, then `move 1-2` (no folder) and the MOVE phrase. The last line suggests `move last D:\Final folder`.
- [ ] `last` lists those 2 files, numbered, now inside `D:\_dsize_moved\<date_time>\...`.
- [ ] `move last D:\Final folder`, then the MOVE phrase. Both files are now straight in `D:\Final folder`. The `D:\_dsize_moved\<date_time>` folder is gone (it was left empty).
- [ ] `last` now lists them in `D:\Final folder`. `last list` shows both batches.
- [ ] `copy 1 D:\New folder` then y, then `last`: it lists the copy in `D:\New folder`.
- [ ] Tab: `move ` + Tab offers `last` too.
- [ ] `help` shows the `last` line under Change.

## 12. prev and next (1.15.3)
- [ ] Start dsize on `D:\dsize-test`. `prev` says you are already at the first view.
- [ ] `cd 1`, then `cd 1` again (two folders down), then `top`. Note the code in the prompt each time.
- [ ] `prev` brings back the second folder's list with its code, and says "3 of 4". `prev` again shows the first folder. `back` does the same as `prev`.
- [ ] `next 2` goes forward to the `top` list. Its numbers work again (`show 1`). `next` now says you are already at the newest view.
- [ ] `prev 2`, then open something new (`cd 2` or `find *.txt`). `next` now says newest view: the views you went back over are dropped, as in a browser.
- [ ] `goto <an older code>`, then `prev` goes back to where you were before the goto.
- [ ] `help` shows prev | next on the Go back line.

## 13. perma (1.15.4)
- [ ] In `D:\dsize-test`, `ls files`, then `perma 1`. The red "PERMANENTLY DELETE (no Recycle Bin, cannot be undone)" list shows, asking for `PERMANENTLY DELETE 1`. Type `x`: Cancelled, nothing changed.
- [ ] `perma 1-2` (use test files you don't need) and the phrase: both are gone and `bin` doesn't list them.
- [ ] A read-only test file: `perma <#>` asks for `PERMANENTLY DELETE 1 READ-ONLY`.
- [ ] `delete 1 --permanent` still works the old way (cancel with Enter). `perma` on its own shows a short usage line.
- [ ] `help` shows `perma <#s>` on the Change line.
