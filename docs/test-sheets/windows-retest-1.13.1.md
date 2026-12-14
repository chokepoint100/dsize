# dsize 1.13.1 Windows test

About 3 minutes. Unzip `dsize-portable-1.13.1.zip`; `version` says dsize 1.13.1. If you haven't run the 1.13 sheet yet (`windows-retest-1.13.md`), run it with this zip too. Mark each line OK or X.

- [ ] `mem trace` (with something in mem): the "Next:" line shows `mem cd` and `show mem` in the Look blue, `mem paste` in the Change pink, the numbers in the row violet, and the plain words ("goes to its folder", "copies them here") in one light grey.
- [ ] `mem`: the Next:, Basket: and "Check them all" lines follow the same rule.
- [ ] `help`: on every line, the commands are in their section's colour, and the words in brackets and between them are the light grey. The Navigate, Go back and Settings names are coloured like the other section names.
- [ ] `help mem` and `help collect`: in the commands column each command is coloured; the description after the gap is light grey.
- [ ] `glyphs` (no word after it) and `dupes clean` before any dupes run: the usage line colours `glyphs unicode` / `dupes` the same way.
- [ ] `colours`: there is an `explain` row, and the legend line about hints is coloured by the rule itself. `colours set explain white`, then y, makes the words white; `colours set explain default` puts it back.
- [ ] Optional: `plain on`, then `help`: no colour at all. `plain off` afterwards.
- [ ] Optional, in a classic cmd window: the light grey words and the violet numbers are easy to tell apart.
