# dsize 2.2.5 Windows test (left-behind .xmp files)

Unzip `dsize-portable-2.2.5.zip` into a NEW folder. About 10 minutes. It also holds everything from 2.2.2, 2.2.3 and 2.2.4; their sheets are separate.
Use copies: make `D:\xmptest` (or another drive with a Recycle Bin) with 6 photos in it. Mark OK or X, and for X note what you saw.

- [ ] `version` says dsize 2.2.5.
- [ ] Scan `D:\xmptest`. Turn sidecars on with `sift xmp on`, then rate all 6 photos with `sift`: three of them 0, the other three 4. Each photo now has an .xmp file.
- [ ] `sidecars` lists nothing and says that 6 still have their photo.
- [ ] `find .jpg`, then `delete` with the numbers of the three photos rated 0. After the delete, a line says 3 .xmp sidecars are still there.
- [ ] `sidecars` lists exactly those 3. The .xmp files of the photos you kept are not in the list.
- [ ] `delete all`, but type something else than the phrase: nothing is deleted.
- [ ] `hogs` ends with a line about `hogs xmp`.
- [ ] `hogs xmp clear` shows the 3 files and asks for DELETE 3. Type it: they are in the Recycle Bin, and the 3 kept photos still have their .xmp files.
- [ ] `undo` brings the 3 files back.
- [ ] Your real photo folder: go there and type `sidecars`. Check a few rows in Explorer (`show 1`): the photo is really gone. Rows marked `edits?` come from another program, such as Lightroom.
- [ ] If the list is right, `sidecars clear` and the phrase clear it.
- [ ] `help sidecars` and `help hogs` are clear.

Notes:
