# dsize 1.15.4 retest results (run by Claude on Linux, 2026-12-08)

Tested `dsize.py` 1.15.4 (same file as in `dsize-portable-1.15.4.zip`, SHA-256 64e7f916…bd4b) against `windows-retest-1.15.4.md`, parts 1-13.
Where: a Linux cloud machine, Python 3.13, a throwaway test tree in `/tmp/dsize-test` (stands in for `D:\dsize-test`), a separate settings folder, driven through a real pseudo-terminal (pexpect), mostly in `--plain` mode, with one run in full colour/animation. The HTML pages were opened and clicked in headless Chrome.

**Verdict: 1 FAIL (seal into a folder that doesn't exist yet). Everything else that can run on Linux PASSES. Lines marked "needs Windows" still need Chokepoint Labs' run.**

| Part | Result |
|---|---|
| 1 Collect flat default | PASS |
| 2 sort | PASS |
| 3 lookup | PASS |
| 4 whouses | PASS (Linux) / needs Windows for Word, Excel, Notepad and the delete-while-open error |
| 5 close / end | PASS (Linux) / needs Windows for Word's save dialog and core processes |
| 6 export html | PASS / needs Windows for the browser opening by itself and the screen reader check |
| 7 snap / compare | PASS |
| 8 Hunter | PASS / needs Windows for Notepad, `dsize-hunt.cmd` double-click and open 1 |
| 9 seal / unseal | **FAIL** on line 1 (bug below), rest PASS / needs Windows for double-click registration and `remove` |
| 10 copy/move/cut/paste | PASS (one note) |
| 11 last | PASS |
| 12 prev / next | PASS |
| 13 perma | PASS (one note) / needs Windows for the `bin` check |

## The failure

**Part 9, line 1: `seal <#> to D:\dsize-test\Sealed\trip` fails if the `Sealed` folder doesn't exist yet.** You've typed the passphrase twice by the time it fails:

```
Same again: ********
Error: Sealing failed: [Errno 2] No such file or directory: '/tmp/dsize-test/Sealed/trip.dee.part'. The half-written .dee was removed; the originals are untouched.
```

The cause isn't Linux-specific. `seal_write()` (dsize.py ~line 4580) opens `<out>.part` without creating the parent folder, and `_seal_out()` doesn't create it either. On Windows the same step on the sheet will fail the same way unless `D:\dsize-test\Sealed` already exists. Fix: `os.makedirs(lp(os.path.dirname(out_path)), exist_ok=True)` before the open. The confirm screen could also say "(new folder)" like collect/move do. Not fixed here: it needs a 1.15.5 release with CHANGELOG and zips. Once I made the folder by hand, every other part 9 line passed.

## Per line

### 1. Collect flat default (1.14.7): PASS
- `layout reset` then `layout`: "Collect and keep put items all side by side (flat)." PASS
- `collect mem to …\Flat` + y: 3 files straight in `Flat`. `… to …\Src by source` made `Src/Work/…` and `Src/a/…`. PASS

### 2. sort (1.14.6): PASS
- `ls files deep` then `sort name`: A-Z by file name, renumbered 1…, new view code. PASS
- `sort size asc` smallest first, `sort size` biggest first, `sort ext` grouped. PASS
- `sort date`, then `show 1` picked the newest file. Explorer itself needs Windows. PASS
- `ls`, `sort name desc`, `cd 1` went into Work (row 1 of Z-A). PASS
- `goto <old code>` brought back the unsorted list. PASS
- `tree` then `sort size`: "tree keeps the folder structure, so it isn't sorted. Use ls and then sort size". `sort colour` shows the usage line. PASS
- Optional dupes + `sort size asc`: groups reordered, copies stayed together. PASS
- Small note: in a folder with no sub-folders, `tree` then `sort size` says "Nothing to sort yet" instead of the tree message. Harmless.

### 3. lookup (1.14.6): PASS
- `lookup trip`: 4 of 14 rows, original numbers kept (4, 5, 6, 9). PASS
- `show 4` showed that same file. PASS
- `lookup "test\Trip\a"` (backslashes) and `lookup .jpg` work. `lookup zzz`: "No row … contains "zzz" … use find (files) or scour (folders)". PASS
- A second lookup searched the whole list again. PASS

### 4. whouses (1.14.7): PASS on Linux, Office/Notepad lines need Windows
- A test program holding `letter.docx` open: `whouses <file>` listed it with its pid and the file name. PASS. The WINWORD/EXCEL and "app window" wording needs Windows.
- `whouses <folder>`: found the same program, "(14 files checked)". PASS
- File not open: "No program has … open." PASS
- Notepad line: needs Windows.
- `delete` on an open file: needs Windows (Linux lets you delete open files, and `delete` here only offers `perma`).

### 5. close and end (1.14.7): PASS on Linux, Word lines need Windows
- `close 1`: shows the program, asks [y/N], `n` cancels. PASS
- `close 1` + y on a program that ignores the close request: waited 10.1 s, then "still running … it may be waiting for you to answer a 'save?' question … end 1". On a normal program: "closed." PASS. Word's own dialog needs Windows.
- `end 1`: warning "Anything not saved … is lost", phrase `END PYTHON3 741`. `y` cancelled, the phrase ended it, and `whouses` then shows nothing. PASS
- Optional core-process and cmd-window lines: need Windows.

### 6. export html (1.15): PASS
- `export html`: "building the report" (Dee face in colour mode), then "report saved" in `Documents/dsize_reports`. The browser opening by itself needs Windows.
- The page in Chrome: DSIZE header, 6 summary boxes, treemap, tables of biggest folders, files, types and age. No script errors. PASS
- Clicking a folder in the treemap drilled into it (path "… › Work"), and clicking the path went back. PASS
- "Colour by age" recoloured the treemap green and showed the age legend. "Colour by type" switched back. PASS
- Big tree (`/usr`, 4.6 GB, 84k files): a 42 KB page that loaded in under 0.1 s, with drill-down working. PASS
- Plain `export` writes the CSV, and its last line suggests `export html`. PASS
- Screen reader: needs Chokepoint Labs. The tables are real `<table>`s with header rows.

### 7. Snapshots and compare (1.15): PASS
- `snap save before` saved, with its size. `snap` lists it numbered. Saving the same name again says it's taken. PASS
- After adding a 12 MB file to Work, deleting old-video.mp4 (10.5 MB) and running `rescan`, `compare before` showed Work +976.6 KB, "New big files (1, 11.4 MB)", "Big files that are gone (1, 10.5 MB)" and the shrank/grew line. PASS
- `cd 1` went into Work. `compare before html` saved the page. PASS
- `snap delete before` + y: gone from `snap`. `snap all` shows `auto-2026-12-08` for each place scanned today. `snap auto off`, `on` and the status line all work. PASS

### 8. Hunter (1.15): PASS, Windows-only lines noted
- `hunt new Test hunt`: made `hunts/test-hunt.json` and printed its path. Opening Notepad needs Windows. I edited the JSON as the sheet says.
- `hunt show test-hunt`: plan with the folder, filters, COPY, destination and free space. PASS
- `hunt test-hunt` + `n`: "Cancelled - nothing was searched or copied." PASS
- `hunt test-hunt` + Enter: copied exactly `tax 2023.pdf` and `invoice-7.txt`, not `holiday.txt`. The report lists both with "COPY (the originals were not touched)". PASS
- Copies in `hunts/results/test-hunt_<stamp>/<path>/Hunt/`, originals still in place. PASS
- `open 1` picks the first copy. Opening it needs Windows.
- `"silent": true` refused: "Hunter only runs visibly…". PASS
- `--hunt` with no name lists profiles, lets you pick one, waits for Enter, runs, and ends with "Press Enter to close." PASS. The `dsize-hunt.cmd` double-click itself needs Windows.
- `--hunt test-hunt --auto`: 5-4-3-2-1 countdown, and a key press cancels it. PASS. On Linux the key needs Enter after it. On Windows dsize reads the key at once, so the single-key part needs Windows.

### 9. Seal and unseal (1.15): FAIL on line 1, rest PASS
- `seal <#> to …\Sealed\trip` when `Sealed` doesn't exist: **FAIL** (see above). With the folder made by hand, the list, the "NO passphrase recovery" warning and the notes showed, then [y/N]. PASS
- Passphrase hidden while typing. A short one is refused, and two different ones say "do not match". PASS
- Seal and check ran, the animation showed in colour mode, and it ended "sealed and checked … trip.dee". PASS
- The `.dee` contains no file names (searched the raw bytes). PASS
- `seal info`: format and settings, no names. PASS
- `unseal … list`: a wrong passphrase says "Wrong passphrase … Nothing was written. Try again". The right one lists names and sizes. PASS
- `unseal` made `trip_unsealed` with files identical to the originals (diff), and a second run made `trip_unsealed (2)`. PASS
- Double-click registration, `seal register` / `unregister`: need Windows ("Double-click registration is for Windows").
- Damage test: "broken.dee is damaged at 53%… Nothing was written." Small files always say 100%, because they are one 1 MB piece. PASS
- 1 GB timing (4 × 256 MB random files): seal + check took **18.3 s** here (Linux SSD). Windows timing still needed.
- `seal <#> remove`: needs Windows, because it sends the original to the Recycle Bin.

### 10. Copy, move, cut, paste in one line (1.15.1): PASS
- `move 1-2 <New folder>\` (spaces, no `to`): no int error, "(new folder)", `MOVE 2`, both files straight in the folder. PASS
- `restore last` + `RESTORE 2`: both back. PASS
- `move 1 to "<folder>"` and `move 1 <folder with space>`: both accepted, Enter cancels. PASS
- `copy 2 <folder>` + y: copied and verified. Again: "already there". PASS
- `cut 1`, `cut` shows it marked, the path on its own switches there, `paste` + `MOVE 1` moved it. PASS
- `copy 3` then `paste` in the other folder + y: a checked copy arrived. PASS
- Tab: `move 1 /tmp/New fo` + Tab completed to `New folder/`, and `move ` + Tab offered the numbers, `all`, `last` and `mem`. PASS on Linux (readline). Windows uses pyreadline3, so check it there.
- `move 1-2` with no folder goes to the holding folder, Enter cancels. PASS. On Linux it's `<scan folder>/_dsize_moved/<stamp>`, on Windows `D:\_dsize_moved`, as coded.
- `copy mem <folder>` copied the basket. PASS
- Note on the sheet's wording: once a different folder is scanned, `cd D:\dsize-test` says "not inside this scan … Type the path on its own". The path on its own works, so the sheet should say that rather than `cd`.

### 11. last (1.15.2): PASS
- `move 1-2` (holding folder) + phrase: the last line suggests `move last D:\Final folder`. PASS
- `last` lists the 2 files in `_dsize_moved/<stamp>/…`. PASS
- `move last <Final folder>` + phrase: both files straight in, and the stamp folder was removed. PASS
- `last` then lists them in Final folder, and `last list` shows every batch. PASS
- `copy 1 <New folder>` + y, then `last`: shows the copy. PASS
- `move ` + Tab offers `last`. `help` shows the `last` line under Change. PASS

### 12. prev and next (1.15.3): PASS
- `prev` at the start: "Already at the first view". PASS
- Two `cd` steps and `top`: `prev` showed the second folder with "3 of 4", `prev` again showed the first, and `back` works the same. PASS
- `next 2` went back to `top`, its numbers work (`show 1`), and `next` then says newest view. PASS
- `prev 2` then a new view: `next` says newest, so the forward views are dropped. PASS
- `goto <old code>` then `prev` returned to the view before the goto. PASS
- `help` shows `prev | next` on the Go back line. PASS

### 13. perma (1.15.4): PASS
- `perma 1`: "PERMANENTLY DELETE (no Recycle Bin, cannot be undone)" list, asks for `PERMANENTLY DELETE 1`. `x` cancels. PASS
- `perma 1-2` + phrase: both gone from disk. PASS. The `bin` check needs Windows.
- Read-only file: asks for `PERMANENTLY DELETE 1 READ-ONLY`. PASS
- `delete 1 --permanent` and `delete 1 perma` show the same screen, and Enter cancels. `perma` alone gives a usage line. `help` shows `perma <#s>` on the Change line. PASS
- Colour note: the "Type PERMANENTLY DELETE 1" line is bold red, but the list title above it is the grey heading colour. That's the same as the other delete/move screens, not new. The sheet calls the list "red", so Chokepoint Labs may see grey there.

## Not run here (needs Windows)
Word/Excel/Notepad with whouses, close and end, delete failing on an open file, core-process protection, Explorer `show`, `open`, browser auto-open, screen reader, Notepad for hunt profiles, `dsize-hunt.cmd` double-click, the single-key `--auto` cancel, `.dee` double-click registration, `seal … remove`, `bin`, Windows Tab completion (pyreadline3), the USB/other-PC unseal, and the Windows 1 GB seal timing.
