# dsize 1.12.5 Windows test

About 5 minutes. Unzip `dsize-portable-1.12.5.zip`; `version` says dsize 1.12.5. Start on C:\. Mark each line OK or X.

- [ ] `inactive 2y limit t s 15`: the summary line, then 15 numbered folders, biggest first, and under them `showing 15 of ... · top 15 by size (biggest)`.
- [ ] `inactive 2y limit b s 10`: the 10 smallest. `inactive 2y limit t a 5`: the 5 untouched longest (oldest dates). `inactive 6m limit b a 10`: the 10 most recently touched.
- [ ] `inactive limit 5 t s 2y` (words in another order): the same as `inactive 2y limit t s 5`.
- [ ] Type `3` on its own after a limited folder list: you go into row 3 of the limited list. Then `goto` with that list's code: the limited list is back.
- [ ] `ls limit b s 5`, `top limit 5`, `scour download limit t f 5` (most files), `ls files limit t d 5` (newest), `offenders limit t s 5`: each a short numbered list with the "showing" line.
- [ ] In `C:\dsize-test` with your duplicates: `dupes limit t s 1`: only the group that frees the most, whole, and "showing 1 of 2 groups".
- [ ] `mem limit t d 1`, then `1`: you go to that file's folder.
- [ ] `tree limit 3`, `delete 1 limit 3`, `ls limit`: each gives a short explanation and does nothing else. `help limit` shows the syntax.
- [ ] A long one (`dupes all limit t s 5` on C:): the progress line still moves while it works.
