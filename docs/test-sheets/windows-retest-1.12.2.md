# dsize 1.12.2 Windows test

About 10 minutes. Mark each line OK or X, and paste what you saw for anything marked X.

Setup: unzip `dsize-portable-1.12.2.zip` to a new folder, for example `C:\myscripts\dsize-portable-1.12.2`. Start `dsize C:\` (the saved scan is fine). Type `version`: it says dsize 1.12.2.

## 1. Number colours everywhere

- [ ] `ls`: the row numbers are sky blue, sizes mint, file counts pink, dates periwinkle. Big folders still have the red or yellow share, bar and name.
- [ ] The view code in the prompt, for example `(ngq)`, is violet. `goto` on its own: the codes are violet there too.
- [ ] `top`, `ls files`, `scour download`, `empty all`, `inactive 2y`, `offenders`, `drives`: the same colours for row numbers, sizes and dates in each.
- [ ] The "Next: open 1 | show 1 ..." line under a list shows the numbers sky blue, like the list numbers. Numbers inside a path or a percentage stay plain.
- [ ] `help`: example numbers are sky blue, `(f7b)` is violet.
- [ ] Open dsize in the classic console too (not Windows Terminal), if you use it: the colours are readable there.
- [ ] `plain on`: everything is plain again, the columns line up the same. `plain off` to go back.

## 2. Dupes

- [ ] In `C:\dsize-test` with your duplicate files, `dupes`: `Group 1` is yellow, row numbers (and `rows 1-3` in the header) are sky blue.
- [ ] The guide under the list: "Numbers: group, row" with the words in those colours; in `dupes keep 3 (row) | keep group 2 copy 3 | keep new 2-4 (groups)` the 3 is sky blue and the 2 and 2-4 are yellow.
- [ ] `dupes keep group 1 copy 2`: the message names `Group 1` in yellow.

## 3. Leaving the tree

- [ ] `cd C:\Users`, `tree`. The last hint line ends in "xtree leaves the tree (back to the size list)".
- [ ] `xtree`: the normal size list. `cd 1`, then `..`: still the size list, not the tree.
- [ ] `help`: the Tree line names `xtree`.

## 4. Tab completion

- [ ] With Tab completion on, the coloured prompt with the violet code still lines up while you type and press Tab (no stray characters).
