# dsize 1.16.3 Windows test (only what is new or failed on the 1.16.2 sheet)

Unzip `dsize-portable-1.16.3.zip` to its own folder, for example `C:\myscripts\dsize-1.16.3`. Check that `version` says dsize 1.16.3. Everything you marked OK on the 1.16.2 sheet stays OK. Mark each line OK or X, and for any X note what you saw. About 20 minutes.

## 1. Review self-heal (failed on 1.16.2)
- [ ] Start dsize on `D:\` (or `D:\dsize-test`) and scan. `top`, then rate a file of more than 10 MB: `rate <#> 4`. Type `q`.
- [ ] In Explorer, move that file into another folder on the same drive (same name). Start dsize again and answer `y` to use the saved scan. Under the scan lines it says `Review: 1 rated item moved and was found again.` (a `looking for moved rated files` line with dots may show for a moment). `review *4` shows the new place.
- [ ] Note the line about the change journal under "Loaded scan of ...": did it say `caught up · N folders changed` or `up to date · nothing changed`? (On 1.16.2 it said "nothing changed" although the file had moved. Paste the line.)
- [ ] Quit. In Explorer rename that file (add "x" to its name). Start dsize again with the saved scan: it is found again the same way (renamed files are found by their fingerprint).
- [ ] `review fix`: dsize does NOT close. It says `Every rated item in D:\ is where it was.` Then `review missing`, `review` and `version` all still work in the same window.
- [ ] Quit. Rename the file once more in Explorer. Start dsize on the saved scan of `C:\` (a big scan, so the search on opening is skipped there) - or skip this line if your rated file is not on C:. `review fix` shows a progress line while it searches the disk, then `1 of 1 missing rated item found again` with old -> new.
- [ ] Wording: delete a rated file in Explorer, start dsize: it says `1 not found where it was` (not "where it were"). `review forget missing`, `y`.

## 2. Dee reacts to the rating (your request)
- [ ] `top`, then `rate 1 5`: a happy face with a tick. `rate 1 3`: a straight face. `rate 1 0`: empty eyes. `rate 1 d`: `(x_x)`. `rate 1 -` takes it off.
- [ ] `plain on`, `rate 1 5`: the line starts with `Done:` (no face, good for the screen reader). `plain off`.

## 3. restore shows what each batch holds (your request)
- [ ] `ls files`, `move 1` (MOVE phrase), then `ls files`, `move 1` again (a second batch).
- [ ] `restore` on its own: a numbered list; each batch shows date and time, items and size, the first names (`+N more` when there are more than three), and `from <folder> -> <folder>`.
- [ ] `restore 2` restores the second batch of that list (RESTORE phrase). `restore last` still works.

## 4. Busy dots after a scan
- [ ] Scan `C:\`. Right after the "Done" line, while dsize saves the scan, `saving the scan` shows with blinking dots, then the info lines and `ls` follow. Is the pause shorter than on 1.16.2?
- [ ] `anim off`, `rescan all`: one still line `saving the scan ...` instead, gone when done. `anim on` again.
- [ ] Start dsize on `C:\` with the saved scan (`y`): `loading the saved scan` with dots while it loads.

## 5. Hunter: hunt new with colours on (1.16.2: Error: 'meta')
- [ ] `hunt new [iphone]`: the questions start as `Hunt: iphone` (no brackets), no `Error: 'meta'`. Answer: folders `D:\dsize-test\Hunt`, name words `iphone`, Enter for the rest. It saves `iphone.json` and shows the plan box.
- [ ] `hunt new hunt new Tax papers 2`: the name is `Tax papers 2`. Type `q` at the first question: nothing is saved.
- [ ] `hunt edit iphone`: the same questions with your answers in [ ]; Enter keeps them; saved again.
