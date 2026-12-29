# dsize 2.2.1 Windows retest (your 2.2 notes)

Unzip `dsize-portable-2.2.1.zip` into a NEW folder. About 25 minutes, only what is new. Mark OK or X, and for X note what you saw.
Use the same copies as last time: one test folder with two albums or more, and a film or two. Library stays on from last time
(if not: `labs on lib`). `cd` to the test folder first.
If you unzipped the first 2.2.1 zip already, use this newer one: it has parts 8 and 9 too.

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

## 8. Darkroom: RAW and JPEG rated separately
Use a folder with a few photos where RAW and JPEG have the same name, such as IMG_0001.CR3 and IMG_0001.JPG (copies).
- [ ] `cd` to it and type `sift raw apart`: dsize says RAW and JPEG are now rated separately.
- [ ] `sift photos`: the page shows IMG_0001.JPG first and IMG_0001.CR3 next. Only RAW files have the yellow RAW badge at the
      top left and a yellow frame. Your screen reader says "RAW file" before the name.
- [ ] Reject the JPEG (X) and give the RAW 5. Go back with Prev: each still has its own rating.
- [ ] `sift status` in dsize: when a RAW file is showing, the "now" line has [RAW] in front of its name.
- [ ] `sift split "Best"`, then the MOVE phrases: the RAW is in the folder Best, the JPEG went to the holding folder. `undo` twice.
- [ ] With the page open, `sift raw together`: pairs with the same rating are one item again, without a RAW badge. Pairs with
      two different ratings stay two items, and dsize says so.
- [ ] Only if you use mpv: `sift raw apart`, then `sift photos in mpv`: RAW files show [RAW] in front of the rating.

## 9. Assistant window
- [ ] `help asst on`: a small second window opens, titled "DSIZE assistant". The main dsize window says it is open.
- [ ] Can you go on typing in the main window at once, or did you need Alt+Tab? (please note which)
- [ ] Type `top`, then `dupes`: the second window changes to the help of top, then of dupes, and shows nothing else.
- [ ] Type `tags find blue`: it shows only the part about  tags find , not all of the tags help.
- [ ] Press Enter on an empty line, or type a word dsize doesn't know: the second window stays as it is.
- [ ] In the second window: PgDn and PgUp move through a long help text. Typing `top` there does nothing.
- [ ] Your screen reader reads the new help once when it changes, and stays quiet otherwise.
- [ ] `help asst off` closes it. `help asst on`, then `quit` and y: both windows close.

Notes:
