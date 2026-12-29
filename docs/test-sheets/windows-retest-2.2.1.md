# dsize 2.2.1 Windows retest (your 2.2 notes)

Unzip `dsize-portable-2.2.1.zip` into a NEW folder. About 15 minutes, only what is new. Mark OK or X, and for X note what you saw.
Use the same copies as last time: one test folder with two albums or more, and a film or two. Library stays on from last time
(if not: `labs on lib`). `cd` to the test folder first.

## 1. Album codes
- [ ] `version` says dsize 2.2.1. `tags`: each album line starts with its code, A01, A02 and so on.
- [ ] `tags set A01 genre=Test`, then TAG n: all songs of that album change, no others.
- [ ] `tags set A01 album="New name"`, then TAG n, then `tags`: the album is still A01. `undo` takes it back.

## 2. Search, then change the results
- [ ] `tags find` and a word from an artist or song: only the files that fit are listed, numbered.
- [ ] `tags find year=1990-2010`, or `tags find artist="..."` with one of your artists: only those.
- [ ] `tags set all comment="found"`, then TAG n: exactly the files found change. `undo`.
- [ ] `tags replace artist "a word in the artist" "another word"`: the list shows old and new. Cancel it, or TAG n and then `undo`.

## 3. Tags from file names (the step that wasn't clear)
This fills in tags from what a file is called. The files keep their names.
- [ ] Rename a copy of a film to `Heat.1995.1080p.mp4` (or .mkv), `rescan`, then `tags from name Heat.1995.1080p.mp4`: dsize
      offers title Heat and year 1995. TAG 1 writes them, and `tags Heat.1995.1080p.mp4` shows them.
- [ ] Optional, for songs called like `02 - Blue.mp3`: `tags from name "%n - %t" A01` offers track 2 and title Blue.

## 4. Any picture as a cover
Put any JPEG or PNG in the test folder or a folder below it, with a name of your choice.
- [ ] `cover images`: a page shows every picture found, each with a code (P01, P02 ...), and dsize lists the same codes.
- [ ] `cover set A01 P01` (use the code of your picture), then TAG n: the cover is in the songs. Check it in your player.

## 5. Cover memory
- [ ] `cover mem add P01 "my comment"`: it becomes M01. `cover mem` lists it with the comment, `cover mem show` shows the picture.
- [ ] Close dsize, open it, `cd` to the test folder, `tags`, then `tags set A02 year=2001 cover=M01`: year and cover change together.
- [ ] `cover mem note M01 "other comment"` changes the comment. `cover mem remove M01` asks first.

## 6. Terminal from dsize
- [ ] `psterm`: a PowerShell window opens in the folder you are in, and dsize stays open.
- [ ] `psterm run winget list`: a new window runs it and stays open so you can read the result.
- [ ] `apps get mkvtoolnix` (answer n) shows the ready-made  psterm run winget install ...  line.

## 7. MKV
- [ ] `help mkv`: is it clear now what MKV is and when you need MKVToolNix?

Notes:
