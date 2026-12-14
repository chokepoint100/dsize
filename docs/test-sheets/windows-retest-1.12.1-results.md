# dsize 1.12.1 Windows test

About 15 minutes. Mark each line OK or X, and paste what you saw for anything marked X.

Setup: unzip `dsize-portable-1.12.1.zip` to a new folder, for example `C:\myscripts\dsize-portable-1.12.1`. Start `dsize C:\` (the saved scan is fine). Type `version`: it says dsize 1.12.1.

## 1. View codes and goto

- [OK] The first list after the start has a code in the prompt, for example `C:\ [212.4 GB] (f7b) >`. It is 3 characters, digits and small letters, never i, l, o, s or z.
- [OK] Type `scour download`. The prompt shows a new code. Write it down (call it A).
- [OK] `cd C:\dsize-test`, then `ls files`. Another new code (B). Type `info`: the code stays the same (info is not a list).
- [OK] Type `goto A` (with A's real letters). The scour list is shown again, the prompt is back at the scour folder and shows code A. Type `2` on its own: you go into match 2, as before.
- [OK] Type `goto B`. You are back in `C:\dsize-test` with the file list. `open 1` opens the same file as before.
- [OK] Type `goto` on its own: the recent codes, newest first, with the time, the command and the
 folder. The current one says `< now`.
- [OK] Type `goto 777` (or any code that was not shown): it says there is no such view in this run. Type a real code on its own, without goto: it tells you to use `goto`.
- [OK] Type `goto` with a code in CAPITALS: it works the same.
- [OK] With Tab completion on, type `got` and press Tab: it completes to `goto`. The coloured prompt with the code still lines up (no stray characters).
> minor improvement, define unique color for goto codes i.e (ngq) for easy visibility

## 2. Tree, 3 levels

- [OK] `cd C:\Users`, then `tree`. Three levels below Users are shown, indented with branch lines. Every folder line has a number, counting from the top down.
- [OK] Type the number of a folder on the second or third level: you go straight into it, and the tree opens from there.
- [OK] Folders that have more below than is shown end in a backslash and three dots; a line like "… 4 more folders" shows what was left out.
- [OK] `tree levels 1`: back to one level, like 1.12. `tree levels 3` to return. `tree all`: every folder on the 3 levels.
- [OK] With your screen reader, read a few lines on the second and third level. Tell me whether the branch lines (│ ├─ └─) get in the way, and whether `glyphs ascii` reads better.
- [OK] Type `goto` with the code of the tree: you are back in the same tree.
> there's no apparent way to exit tree view to default view , suggest to have xtree command to revert view

## 3. Duplicates: which copy to keep

Setup: in `C:\dsize-test`, make two different files of 2 MB or more and copy each of them twice with Explorer (6 files, two groups). `rescan`, then `dupes`.

- [OK] Two groups. Each group header shows its rows, for example `rows 4-6`. The newest copy has the star.
- [OK] `dupes keep old`: in both groups the star moves to the oldest copy. The line under the list says "kept (the oldest copy)".
- [OK] `dupes keep new 2`: only group 2 goes back to the newest copy.
- [OK] `dupes keep group 1 copy 2`: the star in group 1 moves to its second line. `dupes keep 1.3` moves it to the third.
- [OK] `dupes keep short`: in each group the copy with the shortest path (the one without "- Copy") gets the star.
- [OK] `dupes keep in Copy (2)` (or any part of one path): the copy whose path contains it is kept; a group without one says so.
- [OK] `dupes clean 1`: the red confirmation lists only the group-1 copies without the star. Type the phrase. The starred one is still there.
> need unique coloring for 'group (#) ' and file '#' , and the color coding to be followed in quick guide given, for easier differentiation of which numbers it is referring

## 4. Elapsed time

- [OK] `rescan all` on C:. The progress line shows `elapsed 00:12 · ETA 03:40` style times, both counting.
- [OK] `anim off`, then `rescan` in `C:\Users`: the plain line shows `elapsed` too, and nothing moves. `anim on`.
- [OK] `dupes all min 500MB` (or `hash` of a file of 1 GB or more): the progress line shows `elapsed`.

## 5. Empty-folder delete (from your 1.12 note)

- [OK] Make `C:\dsize-test\empty1` and, separately, `C:\dsize-test\empty2\inside` (empty2 directly in dsize-test, not inside empty1). `rescan`, then `empty`. Both are listed; empty2 says "1 empty subfolder".
- [OK] `delete 1`. The confirmation lists the folder with `empty` in the size column, "Total: 1 item", and the red line `Type  DELETE 1  to go ahead`. Type `DELETE 1`. It goes to the Recycle Bin.
- [NA_SKIP] In 1.12 you wrote "<< no phrase!" next to this step, but your paste showed `Type DELETE 1` and it worked. What did you mean? Should deleting only empty folders work without a typed phrase, or was it something else?

## Notes

- Changed on purpose: tree numbers now count from the top of the tree down, so they are no longer the same as `ls` numbers. `ls` numbers are unchanged.
- Codes last only until you quit dsize. The last 200 views are kept.
- After a delete or move, the prompt shows no code until the next list, as the list is cleared. An older code still works; it warns that files changed, and delete/move check every item again.
