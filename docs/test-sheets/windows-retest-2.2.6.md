# dsize 2.2.6 Windows test (Dee's speed tips)

Unzip `dsize-portable-2.2.6.zip` into a NEW folder. About 10 minutes. It also holds 2.2.2 to 2.2.5; their sheets are separate.
A tip appears only when the work takes longer than 10 seconds, so use big files. Mark OK or X, and for X note what you saw.

Start dsize and scan a whole drive.

- [ ] `version` says dsize 2.2.6.
- [ ] `rescan all` (the scan must take over 10 seconds): after 10 seconds Dee's speech bubble names `rescan changes` and says "But: ...". The progress line goes on below it.
- [ ] `rescan changes` is much quicker. Note both times: ____
- [ ] Go to a folder with a few files of several GB, `ls files`, then `copy 1-3 D:\tiptest`. After 10 seconds the bubble shows the same line with `fast` at the end.
- [ ] Type the line from the bubble with another folder, for example `copy 1-3 D:\tiptest2 fast`. It is quicker, and there is no bubble. Note both times: ____
- [ ] `dupes all` on a big folder or drive: if a bubble comes, it names `min 10mb` or `min 100mb` and how many files that leaves.
- [ ] Do the same slow copy once more, with another folder: the bubble comes again. It comes every time until `tips off`.
- [ ] Quick commands get no bubble.
- [ ] The bubble's frame is closed and straight, also in a narrow window.
- [ ] `anim off`, then a slow copy again: the tip comes as plain text lines, starting with "Tip from Dee". Then `anim on`.
- [ ] `tips off`, then a slow copy: no tip. `tips on` turns them on again.
- [ ] `help tips` is clear.

Notes:
