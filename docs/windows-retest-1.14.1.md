# dsize 1.14.1 Windows test

This takes about 15 minutes. Unzip `dsize-portable-1.14.1.zip` and check that `version` says dsize 1.14.1. Mark each line OK or X. For any X, note what you saw. If you haven't done the 1.14 sheet yet (Recycle Bin), do it with this build too.

**Prepare** a test folder, for example `D:\dsize-test`:
- `Trip\a.jpg` and `Trip\b.mp4`: any photo and any video, copied there.
- `Work\report.pdf`: any PDF.
- `Old\notes.txt`.
- A folder `Box` with 2 small files in it.

Then start dsize on D: and `cd dsize-test`.

## 1. Wording
- [ ] `help`, `help adv` and `dsize --help` (in a cmd window) say "disk space auditor". "TreeSize" appears nowhere.

## 2. Folders and labels in mem
- [ ] `mem clear`, then `ls`, then `mem add <# of Box>`. It says "measuring folder Box ..." with its size and 2 files.
- [ ] `mem add D:\dsize-test\Trip\a.jpg`, `mem add D:\dsize-test\Trip\b.mp4`, `mem add D:\dsize-test\Work\report.pdf` and `mem add D:\dsize-test\Old\notes.txt`.
- [ ] `mem` lists 5 items. Box shows `folder 2` where the files show their fingerprint, and the header says "(1 folder)".
- [ ] `mem cd 1` goes inside Box. `hash mem` hashes the 4 files and says it left out 1 folder.
- [ ] `mem label 1-4 keep` and `mem label 5 maybe`. The mem list shows `@keep` and `@maybe` after the paths, in the group colour.
- [ ] `mem @keep` shows only items 1-4 with their own numbers. `mem @nope` says nothing has that label and lists the labels in use.
- [ ] `mem label 5 -` takes the label off item 5.

## 3. Layout
- [ ] `layout` says collect and keep use sub-folders by source.
- [ ] `collect mem @keep to D:\dsize-test\Copy1`, then y. You get `Copy1\Box`, `Copy1\Trip\a.jpg`, `Copy1\Trip\b.mp4` and `Copy1\Work\report.pdf`. The confirmation shows `-> Trip\a.jpg` and so on beside each item.
- [ ] `collect mem @keep to D:\dsize-test\Copy2 by type`, then y. You get `Images\a.jpg`, `Videos\b.mp4`, `Documents\report.pdf` and `Folders\Box`.
- [ ] `collect mem 2 to D:\dsize-test\Copy3 by {type}/{yyyy}` puts the photo in `Images\<year>\a.jpg`.
- [ ] `collect mem 2 to D:\dsize-test\Copy4 flat` puts `a.jpg` straight into Copy4.
- [ ] `layout type`, then `layout` again: it now says by type. Close and reopen dsize: `layout` still says by type. Then `layout reset`.
- [ ] `collect mem to D:\x by colour` says it is not a layout and lists the rules.

## 4. Keep
- [ ] `mem keep @keep to D:\dsize-test\Managed`. The confirmation:
  - lists the 4 items with `-> Trip\a.jpg` and so on
  - says the originals go to the Recycle Bin after their copy checks out
  - asks for `KEEP 4`
- [ ] Typing `y` cancels, and nothing changes.
- [ ] Run it again and type `KEEP 4`. All 4 arrive in Managed, and the result line says "4 of 4 kept". The originals (Box, a.jpg, b.mp4, report.pdf) are gone from their folders. `notes.txt` is untouched.
- [ ] `bin` shows the 4 originals at the top. `bin restore <# of report.pdf>` puts it back in `Work`.
- [ ] `mem` now shows the Managed paths, still with `@keep`. `mem trace` shows "came from D:\dsize-test\Trip" and so on.
- [ ] `ls` in Managed shows the new folders (the tree counts them).
- [ ] `mem keep 5`, without `to`, goes to Managed again (the folder is remembered), with the phrase `KEEP 1`. `notes.txt` ends up in `Managed\Old`.
- [ ] Put a copy of `Managed\Trip\a.jpg` back into `D:\dsize-test\Trip`, then `rescan`, `ls files` in Trip, and `keep <#> to D:\dsize-test\Managed`. The result says "kept", and Managed has no `a (2).jpg`. Same content counts as already kept.
- [ ] Make a different file and name it `D:\dsize-test\Trip\a.jpg`, then `rescan`, `ls files` and `keep <#> to D:\dsize-test\Managed`. It arrives as `a (2).jpg`. The old `a.jpg` in Managed is unchanged.
- [ ] `keep mem to D:\x fast` is refused, and the message says keep always checks every byte.

## 5. Move variant (optional)
- [ ] `mem add` a file, then `collect move mem to D:\dsize-test\Moved`. It asks for the `MOVE 1` phrase, and the file lands in `Moved\<its folder name>\`. `restore last` puts it back.
