# dsize 2.2 Windows test (Labs: Library)

Unzip `dsize-portable-2.2.zip` into a NEW folder. About 25 minutes. Mark OK or X, and for X note what you saw.
Use COPIES in one test folder: one or two albums (MP3, FLAC or M4A, ideally one with a `cover.jpg` next to it), two or
three films (MP4 and MKV, one with a `.srt` file) and one or two TV episodes with S01E02 in the name.

## 1. Off by default, switch on
- [ ] `version` says dsize 2.2. `tags` is an unknown command, and `help adv` doesn't mention shelve.
- [ ] `labs` lists Library as [off]. `labs on library` explains it and asks for ENABLE LIBRARY; anything else cancels.
- [ ] Type ENABLE LIBRARY: "Library is on". `help` now has a Library line. After closing and reopening it is still on.

- [ ] With Darkroom also on, `help` shows Labs with only its own commands, then Darkroom and Library each on their own line
      under it. `help adv` has a section for each.
- [ ] `lib` and `help lib` show the Library help. `labs off lib` and `labs on lib` work.

## 2. See tags
- [ ] `cd` to the test folder, `tags`: files grouped by album, numbered, with track, title, cover size and format. The
      last lines say what is missing. Check it with your screen reader: is a row easy to follow?
- [ ] `tags 1`: every tag of that file.

## 3. Change tags
- [ ] `tags set 1 title="Test title"`: shows old and new. Type something else than TAG 1: "nothing was changed".
- [ ] Again with TAG 1: done. The file plays in your usual player, and the new title shows there and in Explorer (Properties, Details).
- [ ] `tags set album 1 genre=Test year=2001`: the whole album changes (TAG n).
- [ ] `undo` (UNDO n): the old tags are back. `history` lists both.
- [ ] A song that is playing right now: dsize says it is in use or changes it cleanly; the file is never damaged.
- [ ] `tags from name` on the films: title and year, or show, season and episode, are filled from the file names.
- [ ] `tags save here list.csv`, open it in Excel, change a title, save as CSV, `tags load list.csv`: only that title changes.

## 4. Covers
- [ ] `tags`, then `cover 1`: a page with the cover and its size opens.
- [ ] `cover set album 1 auto` (album with a cover.jpg), or `cover set album 1 <a picture you downloaded>`: the cover shows
      in your player. If you have a portable player, check it there too.
- [ ] `cover check`: lists albums with no cover, mixed or very large covers. `cover save 1`: folder.jpg appears next to the songs.

## 5. MKV (optional)
- [ ] `apps get mkvtoolnix`: orange warning, which download fits this PC, and the official page opens only after y.
- [ ] After installing: `apps test mkvtoolnix` pairs it. `tags set <mkv #> title="Test"` works and the film still plays.

## 6. Sort into folders
- [ ] `shelve music C:\Temp\Music`: every file with its new place, e.g. `Artist\Album (Year)\01 Title.mp3`. Nothing moves without MOVE n.
- [ ] Type it: the folders look right in Explorer, and the cover went along. dsize offers to remove folders that are now empty.
- [ ] `undo`: everything is back.
- [ ] `shelve movies C:\Temp\Films`: films in `Title (Year)`, episodes in `Show\Season 01`, subtitles along. Films without a year stay, with the reason.

## 7. Switch off
- [ ] `labs off library`: tags is unknown again. The files keep their tags and places.

Notes:
