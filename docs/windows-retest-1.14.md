# dsize 1.14 Windows test

About 10 minutes. Unzip `dsize-portable-1.14.zip`; `version` says dsize 1.14. Mark each line OK or X, and note what you saw for any X.

Prepare: in `D:\dsize-test` (or any test folder), make 3 small files `a.txt`, `b.txt`, `c.txt` and a folder `Box` with a file in it. Delete all four in Explorer (to the Recycle Bin). Then make a new `a.txt` in the same place.

## 1. Help
- [ ] `help` shows a short list of about 10 lines: Drives, Navigate, Analyse, Clean, Open, Memory, Bin, Change, Go back, Settings. The last line says `help adv`.
- [ ] `help adv` shows the full list, the same as 1.13.1's help.
- [ ] `help bin` shows the bin details. Both help levels follow the colour rule (commands in their family colour, words light grey).

## 2. Viewing the Recycle Bin
- [ ] `bin`: your 4 test items are at the top (newest first), with size, date and time deleted, file/folder, and the original place. The header total roughly matches what Explorer's Recycle Bin shows.
- [ ] `bin D:` shows only items deleted from D:. `bin box` shows only the Box folder.
- [ ] `bin limit t s 5` shows the 5 biggest items.
- [ ] `delete 1` right after `bin` is refused, and it points to `bin restore` / `bin delete`.

## 3. Restore
- [ ] `bin`, then `bin restore <# of a.txt>`. The confirmation says it comes back as `a (2).txt`. After y, `a.txt` (the new one) is unchanged, and `a (2).txt` is the restored file.
- [ ] `bin`, then `restore <# of Box>` (plain restore). The folder comes back with its file.
- [ ] Delete `D:\dsize-test\Sub\x.txt` in Explorer, then delete the `Sub` folder too, so the item's original folder is gone. `bin` marks x.txt "(its folder is gone too)". `bin restore <#>` re-makes `Sub` and puts x.txt in it.
- [ ] `bin restore <# of b.txt> to D:\dsize-test\Back` puts it in Back.
- [ ] Explorer's Recycle Bin no longer shows the restored items (press F5 in it if needed).

## 4. Delete and flush
- [ ] `bin`, then `bin delete <# of c.txt>`. Typing `y` cancels. Typing `PERMANENTLY DELETE 1` removes it from the Recycle Bin.
- [ ] Optional, only if you are happy to empty it: `bin flush D:` lists D: with its count and size, then `EMPTY BIN <n>`. Afterwards `bin D:` says it's empty, and Explorer agrees.
- [ ] `offenders` on C: shows the Recycle Bin line with "bin lists it, bin flush empties it".

## 5. As admin (optional)
- [ ] `admin`, then `bin`: still only your own items, the same as before.
