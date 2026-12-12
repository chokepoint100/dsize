# dsize 1.16.4 Windows test (only what is new or failed on the 1.16.2 sheet)

Unzip `dsize-portable-1.16.4.zip` to its own folder, for example `C:\myscripts\dsize-1.16.4`. Check that `version` says dsize 1.16.4. This is the 1.16.3 sheet with part 1 changed (1.16.4 only changes how review handles identical copies); lines you already marked OK on the 1.16.3 sheet stay OK. Everything you marked OK on the 1.16.2 sheet stays OK. Mark each line OK or X, and for any X note what you saw. About 20 minutes.

## 1. Review self-heal (failed on 1.16.2)
Use a file that has NO copies anywhere on the drive (not b.mp4 from the Trip tests: D:\dsize-test holds many identical copies of it, so its content can't tell which copy was rated). Any one-off file over 10 MB works, for example an installer or a video you have only once.
- [ ] Start dsize on `D:\` and scan. `rate "<full path of that file>" 4` (or rate it from `top`). Type `q`.
- [ ] In Explorer, move that file into another folder on the same drive (same name). Start dsize again and answer `y` to use the saved scan. Under the scan lines it says `Review: 1 rated item moved and was found again.` `review *4` shows the new place.
- [ ] Paste the change-journal line under "Loaded scan of ..." (`caught up ...` or `up to date ...`).
- [ ] Quit. In Explorer rename that file (add "x" to its name). Start dsize again with the saved scan: found again the same way.
- [ ] `review fix`: dsize does NOT close. It says `Every rated item in D:\ is where it was.` Then `review missing`, `review` and `version` still work.
- [ ] Your three old b.mp4 ratings (Copy1\Trip, Trip_unsealed (2)\Trip, view): on opening D:\ the review line now ends with `... identical copies in several places; review fix asks which one`. `review fix` lists the copies for each (best folder match first) and asks `Which one gets the rating?`. Pick a number for the first one, press Enter for the others. The first is relinked; the others stay missing and the line says "identical copies found (duplicates)". Then `review forget missing`, `y`, to clear the rest.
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
