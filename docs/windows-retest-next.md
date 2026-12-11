# Lines for the next release's Windows sheet (not built yet)

Fold these into the sheet of the release after 1.16.2.

## Busy dots after a scan
- [ ] Scan `C:\`. Right after the "Done" line, while dsize saves the scan, `saving the scan` shows with blinking dots, then the info lines and `ls` follow. The pause is shorter than in 1.16.2 on the first scan of the day.
- [ ] `anim off`, `rescan all`: one still line `saving the scan ...` instead, removed when done. `anim on` again.
- [ ] Start dsize on `C:\` with the saved scan (y): `loading the saved scan` with dots while it loads.

## Hunter: hunt new with colours on (1.16.2 bug: Error: 'meta')
- [ ] `hunt new [iphone]`: it starts the questions as `Hunt: iphone` (no brackets) and asks the first question; no `Error: 'meta'`. Answer the questions (folders `D:\dsize-test\Hunt`, name words `iphone`, Enter for the rest). It saves `iphone.json` and shows the plan box.
- [ ] `hunt new hunt new Tax papers`: the name is `Tax papers` (not "hunt new Tax papers"). Type `q` at the first question: nothing is saved.
- [ ] `hunt edit iphone`: the same questions with the current answers in [ ]; Enter keeps them; saved again.
