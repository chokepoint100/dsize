# dsize 1.16.5 Windows retest

Unzip `dsize-portable-1.16.5.zip` to its own folder, for example `C:\myscripts\dsize-1.16.5`. Check that `version` says dsize 1.16.5. Only the fixes from your 1.16.4 sheet are here; everything you marked OK before stays OK. Mark each line OK or X, and for any X note what you saw. About 15 minutes.

## 1. Hunt questions take plain answers (your 1.16.4 note)
- [ ] `hunt new iphone2`. The first line says `Enter or y = the suggestion in [ ], no or any = no limit`. Every question shows an example after `e.g.`.
- [ ] Folders: type `any`. It says `any is an answer, not a folder` and asks again. Type `D:\dsize-test`.
- [ ] Name words `iphone`. Types `any`, words inside `no`, size `any`, changed after `any`, changed before `none`: each answers `= any (no limit)`, none is refused.
- [ ] `copy or move`: `yes` (= copy). `Put them in`: `yes` (= hunts\results). No folder called `yes` appears in the dsize folder.
- [ ] The plan box reads `any name` / `iphone`, `any type`, `any size`, `any date` (no `name has no`, no `.any`).
- [ ] `hunt edit iphone2`: size `over 12MB`. The plan box says `over 12.0 MB` (not `12.0 MB to any`).
- [ ] Optional: delete the `yes` folder that 1.16.4 made in the old dsize folder. `hunt show iphone` (your 1.16.4 profile) now shows `any name` and a note that `"no"` is read as any; fix its destination with `hunt edit iphone`.

## 2. Ratings and the Recycle Bin (your 1.16.4 finding)
- [ ] Open D:\ with the saved scan. `review missing`: the old `*4 ...\$RECYCLE.BIN\...\$REWLKKJ\Trip\b.mp4` is listed as missing, marked `(in the Recycle Bin ...)`.
- [ ] `review fix`: it says that item `is in the Recycle Bin (deleted); the rating points back to where it was: D:\...\Trip\b.mp4`. It is still missing (not "found").
- [ ] Rate a test file `*3`, delete it in Explorer (Recycle Bin), start dsize again on D:\ (`y` for the saved scan, then also try `rescan`): the rating is never "found again" inside `$RECYCLE.BIN`; `review missing` shows `(in the Recycle Bin, deleted <date>)`.
- [ ] Restore that file in Explorer, then `review missing`: `Every rated item is where it was.`, and `review *3` shows it at its old place.

## 3. review and review missing agree (your 1.16.4 note)
- [ ] With one rated file deleted in Explorer: `review` says `Not where it was: 1`, and `review missing` right after lists exactly that one. Then `review forget missing`, `y`: `review` shows no "Not where" line and `review missing` says every rated item is where it was.
- [ ] (What happened on your sheet: `review missing` said all was fine because VC_redist.x64_X.exe was still there at that moment; it was gone a moment later for `review`. Both now use exactly the same check, so if you see them disagree again, note what you did in Explorer in between.)
- [ ] Colours: in `review` the line `Not where it was: 1   review missing lists them | review fix looks for them` shows `review missing` and `review fix` in the command colour.

## 4. Moves say what they cost in space (your question)
- [ ] `ls files`, `move 1` (no folder): before the MOVE phrase a line says `Space: same drive, so each item is just renamed - no extra space is used, and none is freed until the holding folder is emptied ...`. Type the phrase.
- [ ] `restore`: under the list a line says a move keeps no second copy and a restorable move never takes more space than the files themselves. `restore last` puts it back.
- [ ] If you have a second drive (USB stick is fine): `move 1 E:\dsize-test` says `Space: other drive - each item is copied, checked, then removed here, so it is never kept twice once done`. Then `restore last`.
- [ ] `keep 1 to D:\dsize-test\Kept`: the notes say the files take space twice until the Recycle Bin is emptied. Answer anything but the phrase to cancel.
