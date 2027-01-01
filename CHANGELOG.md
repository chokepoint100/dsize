# Changelog

All notable changes to dsize are recorded here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions follow `MAJOR.MINOR`; fix-only releases after a Windows test add a third number (`1.9.1`).
Each entry lists what changed, why, and how it was tested.

## [2.2.7] - 2027-01-01

### Added
- **`find` by size**: `find .jpg min 500KB`, `find .mp4 min 1MB max 50MB`, also together with `exc`. Below the 10 MB that the scan lists, dsize reads the folder on the disk. Like `ls files deep`, it then leaves system and app files out.
- When `find` has no big match but smaller files have that name, it says how many, and the line that lists them. That look takes 3 seconds at most.
- Tab and `exc` take a folder with a backslash in front as the one in the current folder: `find .mp4 exc \old_download`. Only when there is none is it the folder at the top of the drive. Tab also reads relative paths from the folder on screen.
- An expert mode with short commands, off by default: `help ultra`.

### Changed
- **`sidecars` lists every `.xmp` file** here and below, each with the photo it belongs to. The ones whose photo is gone are now `sidecars orphans`, and `sidecars orphans clear` deletes them (list, typed phrase, Recycle Bin). `hogs xmp` and `hogs xmp orphans [clear]` do the same for the whole scan. `sidecar`, `orphan` and `orphans` work as well. `sidecars clear` and `hogs xmp clear` no longer delete anything: they name the new command.
- **Dee's tip about `fast` for copies** promised "up to 3 times as fast", which was not true on every PC: Windows often still has the new copy in memory, and then the check costs little. dsize now measures the check in the running copy. The tip comes only when `fast` would save at least a quarter of the time, and it names the measured share.

### Fixed
- **Commands work in capitals**: `UNDO` was "Unknown command". Typed phrases must still be exact.
- `ticked` without a file no longer picks the page that `print help` wrote.

### Tested
- 15 new tests (567 in all). `tools/bench_copy.py` times the checked and the fast copy. Windows retest: windows-retest-2.2.7.md.

## [2.2.6] - 2026-12-30

### Added
- **Dee's speed tips.** When something takes longer than 10 seconds and dsize knows a faster way, Dee says so in a speech bubble above the progress line: what to type, and what it costs. This happens every time it applies, until `tips off`, which dsize remembers. Nothing changes by itself. With `anim off` or in plain mode it is ordinary text.
- Only ways that were measured to be faster get a tip:
  - `delete` and `perma`: the same line with `fast`. For the Recycle Bin only when the checks take a good part of the time.
  - `copy`, `collect` and moves to another drive, with files of 1 MB or more on average: `fast` at the end.
  - `keep` on the same drive: `collect move`.
  - `dupes`: a higher minimum size, when that saves at least half of the reading. The tip says how much.
  - `rescan` and `rescan all`: `rescan changes`, when the drive's change journal can be used.
  - A scan of an NVMe SSD: `threads 4`.

### Tested
- 13 new tests (550 in all). Windows retest: windows-retest-2.2.6.md.

## [2.2.5] - 2026-12-30

### Added
- **`sidecars`** lists the `.xmp` files left behind by photos that are gone, in the current folder and below (`sidecars all` for the whole scan, `sidecars in <folder>`). Sidecars of photos that are still there are never listed. A JPEG's own `IMG_1.JPG.xmp` and the RAW file's `IMG_1.xmp` are told apart, and so are darktable's extra versions (`IMG_1_01.JPG.xmp`). `delete all` then clears the list as usual.
- **`hogs xmp`** does the same for the whole scan, and **`hogs xmp clear`** goes straight on to the delete: full list, typed phrase, Recycle Bin. `sidecars clear` does it for the current folder; `perma` at the end skips the Bin.
- Rows marked `edits?` were written by another program (Lightroom, darktable) and may hold edits, not only a rating.
- Left out and counted: Lightroom and Camera Raw presets, `.xmp` files that are something else, online-only or unreadable ones, and whole folders that can't be read.
- `delete` and `perma` say so when `.xmp` files of the deleted photos are still there. They don't delete them on their own.

### Tested
- 6 new tests (537 in all). Windows retest: windows-retest-2.2.5.md.

## [2.2.4] - 2026-12-30

### Added
- **`delete fast <#s>` and `perma fast <#s>`** for long lists. dsize doesn't look at the items before or after: whatever changed since the list was made is deleted too, folders aren't measured again, and read-only files get no warning. Files go to the Recycle Bin 100 at a time instead of one by one. The confirmation names the first 20 items and the total, a progress line replaces the line per file, and failures are named at the end.
- What stays in a fast delete: the typed phrase, the refusal of system and user profile folders, the warnings for cloud folders and drives without a Recycle Bin, at least one copy of every `dupes` group, the log, and `undo` from the Recycle Bin.
- From 100 items on, `delete` mentions the fast way.
- **No command is silent for long.** When any command prints nothing for a second, dsize shows a "working" line with the elapsed time. It goes away with the next output. With `anim off` it is one still line, and nothing is drawn during a question or when the output goes to a file.
- `bin flush` counts the items while they go, and says how long it took. dsize now deletes them itself, which is much quicker than the Windows call it used; Windows only tidies up afterwards. `bin`, `bin delete` and `bin flush` also say that they are reading the bin.

### Fixed
- **Deleting a long list was slow, and slower the bigger the scan.** After every single item, dsize went through all file lists of the scan again. It now does that once at the end of the command; `move`, `keep`, `undo`, `bin restore`, `bin delete` and `bin flush` had the same problem. The check for items inside another selected folder no longer slows down with the length of the list either. The normal `delete` keeps all its checks, and sends files to the Recycle Bin 25 at a time, each still looked at right before.
- `undo` of a delete read the whole Recycle Bin again for every file. It now reads it once. Listing the Recycle Bin needs fewer looks at the disk.
- Ctrl+C during a delete now says what was deleted, and the lists and ratings are updated for it.

### Tested
- 25 new tests (531 in all). `tools/bench_delete.py` times the normal and the fast delete on its own test files. Windows retest: windows-retest-2.2.4.md.

## [2.2.3] - 2026-12-30

### Added
- **`find` can leave folders out**: `find .mp4 exc old_videos` lists every match except the ones in that folder and below it. Several folders go one after another, with spaces or commas between them: `find .mp4 exc old_videos, D:\Backup\Phone`. A folder is a name in the current folder or a full path; names with spaces need no quotes. `except` and `exclude` work too, and Tab completes the folders. A line below the total says how many matches were left out, and where.
- If one of the folders can't be found, nothing is listed and dsize names it, so a typing mistake can't bring files into a list that is then moved or deleted.

### Changed
- A pattern in quotes is now searched without the quotes: `find "my exc file"`. Before, the quotes counted as part of the name and nothing was found.

### Tested
- 7 new tests (506 in all). Windows retest: windows-retest-2.2.3.md.

## [2.2.2] - 2026-12-30

The Windows retest of 2.2.1 was all OK. This release takes in its three notes, all about the assistant window (`help asst on`). An independent test of 2.2.1 then found ways to lose files when something changes while dsize is working; the most serious ones are fixed here. No confirmation changed.

### Fixed
- **`lock` could permanently delete files that were never locked.** A file saved into a sub-folder while the passphrase was being asked, or an edit made after a file was sealed, was deleted with the originals. Now only the files that were sealed are deleted, each only if its size and date are still the same, and folders only when they are empty. Whatever else is there stays, and dsize names it. `unlock` puts the files back into a folder that stayed, instead of next to it as `name (2)`.
- **Moving a folder to another drive could lose files**: one saved into it during the move, and links inside it. Now only what was copied and checked is removed. If anything stays, the item is reported as "partly moved", and `restore` brings back exactly the files that moved. This also covers undo, `restore` and Hunter profiles that move. `keep` also leaves the original in place when it changed meanwhile.
- **A sub-folder that can't be read was skipped without a word** by `lock`, `seal`, `zip` and moves to another drive, and the originals could then be deleted. Now nothing is locked, sealed, zipped or removed, and dsize names the folder. `seal` and `zip` also no longer offer an original for delete when it holds a link, or a file saved or changed since.
- **`delete` and `perma` look again right before each delete.** An item that changed while the phrase was being asked is left alone. In a `dupes` list, a copy is deleted only while a copy that stays is still unchanged.
- **`move` and `copy` to a FAT32 drive (many USB sticks) were treated as `keep`.** `move` asked for KEEP instead of MOVE and announced the Recycle Bin, although the originals were moved. `copy` failed, or asked for KEEP and would then have removed the originals. Both now do what they say. In every version since 1.14.1.
- **`undo` of a copied, unpacked, unsealed or restored folder deleted files added to it since.** dsize now keeps a list of what it put there, and leaves the folder alone when anything in it is new or changed, naming what differs. It looks again after the phrase is typed. Folders from before this version have no such list, so undo leaves them alone.
- **Ctrl+C while originals are being removed** is now told and recorded. A move to another drive, or `keep`, says how many files went, and `undo` and `restore` bring back exactly those. `lock` says that the folder is locked and which originals can still be read, and writes the HOW TO UNLOCK note. Ctrl+C while a new `.dee` is being checked removes it, as the message says. `unlock` makes no second copy of an original that is still there.
- **Windows programs are started by their full path** (Explorer, PowerShell, Notepad, sc, and in `dsize-admin.cmd` also net). Before, a program with the same name in the current folder could have been started instead. Windows Terminal, winget and the helper apps are no longer picked up from the current folder either, unless it is on PATH.

### Changed
- **Its own page colour**: dark green, unlike any of the looks of the main window, so the two are easy to tell apart.
- **The complete help of a command.** For `tags find`, the entries about `tags find` still come first, and everything else about `tags` now follows below them. Other names of a command are listed too.
- **Command forms stand out from the explanations.** Each form is on a line of its own in bold yellow, with the parts to fill in or leave out in blue. What it does follows below, indented, in one calm colour. In plain mode the layout is the same, without colours.
- `help` for `top`, `find`, `ext`, `age`, `hogs`, `info`, `diff`, `drives` and `up` was one line each. It now says what the list covers and what to do next.

### Tested
- 30 new tests (501 in all), 27 of them for the fixes: files are saved or changed while a question waits, a folder can't be read, a move goes to another drive. For the assistant, every command's whole help arrives in the assistant, forms and explanations are told apart, and every colour has enough contrast. GitHub's Windows machine checks the colour of the real window. Windows retest: windows-retest-2.2.2.md.

## [2.2.1] - 2026-12-29

The Windows test of 2.2 passed, apart from one step whose instructions weren't clear. This release takes in the notes from that test. Everything under Library is still experimental and off until you switch it on.

### Added
- **Album codes.** `tags` gives every album a code, A01, A02 and so on, that means all its songs in every `tags`, `cover` and `shelve` command: `tags set A01 year=1959`, `cover set A02 auto`, `shelve music A01-A03 to D:\Music`. An album keeps its code until dsize closes, also after its name was changed. Two disc folders of one album share a code.
- **`tags find`** searches all tags and file names from the current folder down (`tags find miles blue`), or only certain tags (`tags find artist="miles" year=1950-1959`, `genre=` for the ones without a genre, `cover=no`). Capitals and accents don't matter. The results are a numbered list, so `tags set all ...` changes them together. **`tags replace artist "old" "new"`** changes words inside a tag.
- **`cover images`** finds every picture in the folder and below, whatever its name, shows them on a page and gives each a code: `cover set A01 P03`.
- **`cover mem`** keeps covers with a comment, also after dsize closes: `cover mem add P03 "comment"`, then `cover set A01 M01` or `tags set A01 year=1959 cover=M01`. dsize keeps its own copy in its data folder.
- **`psterm`** opens a PowerShell window in the current folder, and `psterm run <command>` runs a command in it, for example `psterm run winget install MoritzBunkus.MKVToolNix`. dsize runs only what was typed, and repeats the note about other people's downloads before an install. This is a normal command, not a Labs one.
- **`help asst on`** opens the assistant: a second, small window that shows only the help of the command in use in the main window, down to the part that fits (`tags find` shows the entry about `tags find`). It changes when another command is entered. It only shows help and can't control dsize. `help asst off` closes it, and so does quitting dsize. This is a normal feature, not a Labs one. Windows only.
- **`sift raw apart`** (Darkroom) rates a RAW file and its JPEG separately: two items, the JPEG first, then the RAW. RAW files are then marked: a yellow RAW badge and frame on the page (a screen reader hears "RAW file"), `[RAW]` in mpv and at the dsize prompt. `sift split` sorts each file by its own rating. `sift raw together`, the default, makes them one item again; pairs with two different ratings stay two items, so no rating is lost. It also works while a session is open.
- **`help mkv`** explains what MKV files are and when MKVToolNix is worth installing.

### Changed
- `tags from name` says what it does before the preview, and its help has examples.
- `cover mem` now means the cover memory. The covers of the files in the mem basket: `cover show mem`.

- `.xmp` sidecars when RAW and JPEG are rated separately: `IMG_1.xmp` belongs to the RAW file, and the JPEG gets `IMG_1.JPG.xmp`. `sift rejects` and `sift split` leave the RAW's sidecar with the RAW.

### Tested
- 13 new tests (472 in all). GitHub's Windows machine also opens the real assistant window, checks that it follows two commands, and that it closes with dsize. Windows retest: windows-retest-2.2.1.md.

## [2.2] - 2026-12-27

Library: the second Labs feature. It shows and changes the tags and covers inside music and films, and sorts the files into folders by them. **It is experimental and off until you switch it on** (`labs on library`, then type `ENABLE LIBRARY`); while it is off, its commands don't exist and nothing about dsize changes.

### Added
- **`tags`**: a numbered list of the music and films in a folder, album by album, with track, title, artist, cover size and format, and what is missing. `tags 3` shows every tag of one file.
  - `tags set 1-12 album="..." year=2001` changes one file or many; `tags set album 3 ...` a whole album. An empty value takes a tag off.
  - `tags number`, `tags from name "%n - %t"` (without a pattern: films get title and year, episodes show, season and episode, songs only what is empty), `tags from cue album.cue`, and `tags rename "%n %t"` (the existing rename, with its preview and `RENAME n`).
  - `tags save` writes a table for Excel; `tags load` reads it back, matched by file name. This is how tags you looked up yourself get in: dsize never goes online.
- **`cover`**: shows the covers inside files on a page. `cover set <#s|album 3> <picture>` puts in a JPEG or PNG you downloaded, `auto` uses the `cover.jpg` or `folder.jpg` next to the songs. `cover save`, `cover remove`, and `cover check` (albums without a cover, mixed covers, and pictures many portable players can't show).
- **`shelve music <folder>`** sorts by tags into `Album Artist\Album (Year)\01 Title.flac`, or `by artist`, `by albumartist`, `by year`. Covers, cue sheets, logs and lyrics go along. **`shelve movies <folder>`** sorts into `Title (Year)\Title (Year).mkv` and `Show\Season 01\Show S01E02.mkv`; subtitles and posters go along. `names` keeps the file names, `copy` copies.
- Tags are written in MP3, FLAC, M4A/MP4/MOV, Ogg Vorbis and Opus by dsize itself. MKV needs the free MKVToolNix, a new optional helper app (`apps get mkvtoolnix`: dsize says which download fits the PC and opens the official page, you install it). WAV, AIFF, APE, WavPack, WMA, AVI and WebM are shown only.

### Safety
- Every change shows old and new values first and needs a typed `TAG n`; moves need the usual `MOVE n`. `undo` takes both back.
- dsize writes the new tags into a copy, reads it back, checks that the sound and picture are byte for byte the same, and only then lets it take the old file's place. `undo` rebuilds the exact old file and checks it by SHA-256. MKV files are changed in place by MKVToolNix and read again; there `undo` puts the old tags and cover back.
- Read-only, online-only and protected files and links are left out, with the reason.
- Ratings, the mem basket and the FLAC verdicts still recognise a file after its tags changed.

### Changed
- `labs`, `apps` and `help` now handle more than one Labs feature; each shows only what is switched on.
- In `help` and `help adv`, Labs has a section with only its own commands (`labs`, `labs on`, `labs off`), and Darkroom and Library each have their own section under it.
- `lib` is short for `library`: `labs on lib`, `help lib`. `lib` or `library` on its own shows the Library help, `darkroom` the Darkroom help.

### Tested
- 20 new tests (459 in all) with small generated sound and film files: every format there and back, damaged copies, covers, cue sheets, Excel tables, shelving and undo.
- During development each format was also compared with FFmpeg (the decoded sound and picture stay the same) and read back with another tag library.
- Not tested yet: Windows with real players and a real collection. Windows retest: windows-retest-2.2.md.

## [2.1.4] - 2026-12-26

The Windows retest of 2.1.3 was all OK, screen reader included. This release takes in its two notes, both about Dee.

### Changed
- **A new icon for dsize's own window**: two overlapping circles side by side, Dee on the left in front of a gold disk platter with a grey slice for free space. On the tab, where Windows Terminal always draws icons 16 px wide, the circles overlap more, so Dee is about a quarter bigger. At the smallest sizes Dee gets simple dots for eyes, so the face stays clear. The right-click entries (Unlock, Relock) keep their icons.

### Fixed
- **Dee always starts with the full look in dsize's own window.** An ASCII look saved earlier (`glyphs ascii`, for an older console) was used there too. dsize now remembers the look separately for its own window, and `anim on` says so when Dee has the ASCII look.

### Tested
- 439 tests, 1 new (the icon at every size). The right-click icons are byte for byte the same as before.
- Windows retest: windows-retest-2.1.4.md.

## [2.1.3] - 2026-12-26

dsize now brings its own window. Until now it opened in whatever terminal the PC had, so it looked different on every PC.

### Added
- **dsize's own window.** The portable zip includes an unchanged copy of Microsoft's open-source Windows Terminal (1.25.3551.0, MIT License) in the `terminal` folder, set up only for dsize: its own header, title ("DSIZE - disk space auditor"), Dee as the icon, and dsize's own colours. Double-clicking `dsize.cmd`, `dsize-admin.cmd` and the other launchers opens it. It runs in portable mode: nothing is installed, and the PC's own terminal and its settings are not touched.
- **Four looks**: `terminal look deepsea` (default: navy page, teal header), `ink` (near-black, blue header), `plum` (dark aubergine, violet header) and `contrast` (black page, white text, yellow frame). The window changes at once. Every dsize colour is checked for contrast on every look, and row shading has its own shade per look.
- **`terminal`** also has `size <8-36>` (or `bigger` / `smaller`), `own | pc | classic` (which window double-click starts use), `now`, `test` and `reset`. The choices are kept in dsize's settings, so they survive unzipping a newer version.
- **Fallback**: dsize waits until it has really started in its own window. If it hasn't, it says why and opens in the PC's Windows Terminal, or else in the classic console. After two failures in a row it stops trying until you type `terminal own`. It needs 64-bit (x64) Windows 10 version 2004 or newer.
- The + button in the window opens another dsize. The menu next to it offers only dsize.

### Changed
- `wt on` now means "this PC's own Windows Terminal instead of dsize's own window". An earlier `wt off` still counts: dsize stays in the classic console until you type `terminal own`.
- `sift trueflac` and `sift spec` say **User verdict** instead of "Your verdict", so it is clear who gave it.
- The mpv key lines say that **Esc closes the window**, like q (they said "pause"). Space plays and pauses. `sift resume` carries on.
- The window opens at 124 x 36 characters, or smaller when the screen is smaller.
- The portable zip grows from 10 MB to about 21 MB. `tools/build_portable.py --no-terminal` builds the small one.

### Fixed
- **The double-click check in the launchers.** On the Windows Server 2025 test machine `dsize.cmd` never noticed a double-click, so dsize stayed in the window it started in. The launcher searched for "/c" in a way that also removed it from the text it compared with. All four launchers now check a copy.

### Tested
- 11 new tests (438 in all): colour contrast on every look, the settings file, keeping what was set in the terminal's own Settings, which PCs can run it, the hand-off, a window that comes too late, the fallback, small screens.
- On a real Windows desktop (Windows Server 2025, on GitHub's test machine), with every change from now on: `tools/smoke_window.ps1` starts `dsize.cmd` like a double-click, reads the window's text through UI Automation (what screen readers use), switches through all four looks, quits, then breaks the bundled copy and checks that dsize still opens. Screenshots are kept with the run.
- Not tested yet: Windows 10, and listening with NVDA or Narrator. Windows retest: windows-retest-2.1.3.md.

## [2.1.2] - 2026-12-25

The Windows retest of 2.1.1 was mostly OK. This release takes in the retest notes and adds two requested features: `zip` and faint row shading.

### Added
- **`zip <#s|here|path> [to <file or folder>] [7z]`** makes one archive from picked files and folders (plain .zip by default, built in, nothing to install). Before it is given its name, the archive is checked: every file is there with the right size and CRC, and nothing changed while it was written. Only then does dsize offer to delete the originals, with the usual list and typed phrase (Recycle Bin by default). It never overwrites: an existing Trip.zip makes Trip (2).zip. Photos, videos and other compressed files are stored, not squeezed again. It refuses to write the archive inside a folder it zips, and stops before the disk would fill.
- **7-Zip as an optional helper app**, for `.7z` and `.rar`: `zip <#s> 7z` makes a .7z, and `unzip` opens .7z and .rar files the same safe way as .zip (temporary folder, size check against 7-Zip's own list, password-protected or unsafe paths refused). Plain .zip never needs it.
- **`apps`** (outside Labs) lists, pairs and tests helper apps (`apps test 7zip`, `apps get 7zip`). The download step shows the same warning-coloured note as Darkroom's apps (dsize has no control over other people's downloads; use the original developer's site) and which installer fits this PC (x64 / ARM64 / x86, WinGet `7zip.7zip`).
- **Row shading**: every other row of a numbered list gets a very faint background so the number lines up with its name. `zebra on` (default, dark windows), `zebra light` (for a light background) or `zebra off`; the choice is remembered. It is off with `--plain`, with colours off and in 16-colour consoles.

### Changed
- **`sift trueflac`**: a file you judged yourself in `sift spec` now shows **LOSSLESS\*** or **LOSSY\*** instead of UNSURE. The explanation stays (without the "Unsure" words), with a line "Your verdict (date, from the spectrum)" and what dsize said on its own.
- **dsize's Keys lines list every mpv control** when Darkroom opens in mpv: next/previous, ratings, keep/reject/clear/undo, next unrated, J/L and Up/Down seek, Shift+Up/Down, Space, volume (/ and *), M mute, F full screen, Z zoom, ? help, Esc and q. mpv also gets M, F, Space and the volume keys bound the same way.
- **`sift stop` closes the page tab** (as in the test). The covering notice is only a fallback when a browser won't let a page close itself; the message says so.
- **Darkroom sessions are kept per folder.** `sift status`, `sift resume` and bare `sift` use the session of the folder you are in (or the nearest one above it). When there is none, `sift status` shows the last one and says so. `sift status` shows the sidecar count again ("N .xmp written this session, last IMG_0001.xmp").
- **`sift rejects`** says it includes files rated *D or *0 with `rate` (not only in Darkroom). Rated folders are not listed.

### Tested
- 427 tests (Linux, Python 3.13 and 3.9), 5 skipped. New: zip round trip and delete offer, no overwrite, refuse inside, failed check leaves nothing, 7-Zip zip/unzip (with 7-Zip 23.01), apps without Labs, shading codes and settings.
- By hand: zip and unzip of folders with a photo, a .7z made and opened with 7-Zip, shading in a 24-bit terminal, trueflac with a saved verdict, mpv Keys lines.

## [2.1.1] - 2026-12-25

The first Windows test of 2.1 (Darkroom) was mostly OK. This release fixes the four X items and takes in the tester's notes. 2.1 itself was never released, so 2.1.1 is the first Darkroom release.

### Added
- **Clickable buttons on the Darkroom page**: Prev, Next, Next unrated, 1-5, 0, Keep, Reject, Clear, Undo, Zoom 100%, Auto-advance, Open in mpv, Help and Pause. The keys still work, but they can clash with the browser, an extension or a screen reader's own single-letter keys (in the test, K did nothing and X closed the tab). **Keyboard keys: on/off** switches them off; dsize remembers the choice (`sift_keys`). The buttons always work.
- **Screen reader announcements** on the page: after each move or rating it says the name, "3 of 20" and the rating (for example "4 stars saved. IMG_0002.JPG, 3 of 20, not rated").
- **J / L** go back / forward 10 seconds in a video or song, in mpv and on the page. In mpv, Up/Down still do 10 s and Shift+Up/Down 60 s. Ctrl+Left/Right do 10 s too. The keys show in mpv's first message and in `?`.
- **Your own verdict from the spectrum**: after `sift spec <#>` opens the spectrogram, dsize asks "L lossless / Y lossy" and records your answer (`audio-verdicts.json` in the Darkroom data folder). `sift trueflac` shows it under dsize's own verdict. `sift spec <#> lossless|lossy|clear` records it without the page. A verdict lapses when the file changes.
- **`sift spec`**, a short form of `sift spectrum`.
- **Download advice for helper apps**: `sift apps get <app>` now says which download fits this PC (Windows version, x64 / ARM64 / x86, AVX2 for mpv's -v3 build; for ExifTool the Windows executable zip or Oliver Betz's installer; for FFmpeg the right Windows build) and recommends WinGet when it is there. It starts with a warning-coloured note: dsize has no control over other people's downloads, so check the source and download only from the original developer. `sift apps` repeats the note while any helper app is missing.
- **`sift xmp write`** writes sidecars for photos rated before `sift xmp on`.

### Changed
- **`sift rejects`** now covers the folder you are in and everything below it. It lists files rated *D or *0 that are still in place, as well as the files `sift split` moved from here to a holding folder. `sift rejects bin` and `sift rejects perma` act on that list with the usual typed phrase, so rejects can go straight to the Recycle Bin without a split. In the test, rejects that had not been split showed "No Darkroom rejects are waiting".
- **`sift music` is now `sift audio`.** `music` still works.
- **`sift stop` puts a curtain over the page** ("Darkroom was closed in dsize ... sift resume opens a fresh one"), because a page opened by Windows can't be closed by the program. Pausing on the page and dsize ending do the same.
- **`sift xmp on`** explains the sidecar name (IMG_0001.CR3 -> IMG_0001.xmp) and that only new ratings get one. The page message, `sift <rating>` at the prompt and `sift status` say which sidecar was written and how many.
- **Labs off, then on again**: the saved session is kept, and switching Darkroom on says where you were ("item 12 of 80, 11 rated"), so `sift resume` carries on. Files that moved since are left out.

### Fixed
- **Closing mpv with q (or its X button) now tells dsize at once.** "mpv was closed at 5 of 12 (4 rated). Darkroom closed." appears at the prompt. Before, the note waited for the next command, and on Windows the control pipe may not report the close at all; dsize now also watches the mpv process itself.
- The mpv key help showed "100%%".

### Tested
- 8 new tests (page buttons, keys switch, curtain flag, sidecar feedback, `sift xmp write`, rejects of this folder before a split, spectrum verdicts, `sift audio`, download advice for x64 / ARM64 / no AVX2, labs off and on, background news waiting for the prompt) and the mpv test now closes mpv with q. The page was checked in Chrome: buttons rate and move, the screen-reader text, the curtain after `sift stop`. Full suite: 414 passed, 5 skipped (Python 3.13), and all tests OK on Python 3.9. Windows retest: windows-retest-2.1.1.md.

## [2.1] - 2026-12-20

Darkroom, the first **Labs** feature. Labs features are experimental and opt-in: they are off until you switch them on yourself, so they can be tried out before they become normal features. Nothing about them is secret: the code says so where they start, `docs/labs.md` describes them, and once a Labs feature is on, `help` and `help adv` list its commands.

### Added
- **`settings labs`** (also `labs`): lists the Labs features and whether each is on. `labs on darkroom` explains what Darkroom does and asks you to type `ENABLE DARKROOM`; anything else changes nothing. `labs off darkroom` switches it off again (ratings stay). The switch is saved in settings.json (`labs`). While a feature is off, its commands act like any unknown command and are not in help.
- **Darkroom, `sift`**: step through the photos, videos and music in a folder and rate each with one key, then sort keepers from rejects.
  - **Photos** show one at a time in a private page in your browser (local server on 127.0.0.1 only, a random address per session, other hosts and requests without the session key are refused). Keys: Right/Left, 1-5, 0, K keep, X or Del reject, `-` take off, U undo, Shift+Right next unrated, Z zoom 100%, A auto-advance, ? all keys.
  - **RAW files** (CR2, CR3, NEF, NRW, ARW, SR2, DNG, RAF, RW2, ORF, PEF, SRW, ERF, 3FR, IIQ, X3F...) show the full-size JPEG the camera stored inside them, turned the right way up. dsize reads it itself; ExifTool (optional) covers the rest. A RAW and a JPEG with the same name are one item: shown once, rated together, moved together.
  - **Video, music and HEIC** play in **mpv** (free) when it is paired, and you rate inside its window with the same keys. MP4, WebM, MP3, FLAC, WAV and M4A also play in the browser page without mpv.
  - `sift [here|#s|mem|path] [photos|videos|music|all] [unrated] [old|new|name] [in mpv|in browser]`, `sift status`, `sift stop`, `sift resume` (saved per folder), `sift next|prev|unrated|undo|rate <0-5|k|x|->` from the dsize prompt.
  - Ratings go into the review ratings dsize already has (`review`, `delete review *D` ...). Rating never changes a file.
  - **`sift xmp on`** (off by default) also writes the rating to `<photo>.xmp` (`xmp:Rating`, -1 for rejects) for Lightroom, darktable and digiKam, keeping anything else already in the sidecar.
  - **`sift split <keepers folder> [rejects <folder>] [min 3]`**: keepers (*K, *1-*5 or `min` and up) move to the folder you name; rejects (*D, *0) move to a holding folder `<drive>\_dsize_moved\darkroom-rejects-<time>`. Both use the usual move confirmation (typed `MOVE n`, verified copy, `restore` undoes). Sidecars and RAW+JPEG partners go along. Unrated items stay.
  - **`sift rejects`** lists what waits in the holding folders; `sift rejects bin` (Recycle Bin) and `sift rejects perma` empty them, each with its usual typed phrase.
  - **`sift trueflac [here|#s|path] [suspect]`**: is a FLAC really lossless? Reads the spectrum of slices through each file and looks for the shelf lossy encoders leave. Verdicts: LOSSLESS, LOSSY? (with the MP3 bitrate it looks like), UPSAMPLED (fake hi-res), PADDED (24-bit holding 16-bit), UNSURE. dsize decodes FLAC and WAV itself (stdlib, bit-exact against the reference decoder); with FFmpeg paired also ALAC, APE, WavPack, and MP3/AAC/Ogg (RE-ENCODED when the sound stops lower than the bitrate allows). It is a strong hint, not proof: some recordings stop early by nature.
  - **`sift spectrum <#|path>`**: the spectrogram and average spectrum of one file as a page, with the shelf marked.
  - **`sift apps`**: finds mpv, ExifTool and FFmpeg (dsize's own apps folder, App Paths, PATH, WinGet, Scoop, Program Files), shows their versions, and pairs them after a short test (for mpv, a real control-pipe test). `sift apps get <app>` opens the app's official download page and shows the WinGet line; **dsize never downloads anything itself**. `sift apps set <app> <path>`; a paired app that changed is tested again before use.

### Changed
- `help` and `help adv` show a Labs section only while a Labs feature is on.

### Fixed
- **Copying a folder failed on Python 3.9 and 3.10** (running `dsize.py` from source; the portable zip uses Python 3.11 and was not affected): `keep`, `collect`, `copy` and other folder copies stopped with "The filename, directory name, or volume label syntax is incorrect" because the top folder's path ended in `\.`, which older Python leaves in a `\\?\` long path. Found by the first GitHub test run.

### CI
- The automated tests now run on GitHub for Windows and Linux with Python 3.9 and 3.11. They needed Windows-aware fixes: test folders outside AppData (which dsize rightly leaves out), no real browser, Explorer or registry use, names Windows can store, and the no-Recycle-Bin phrases where a test types them.

### Tested
- 16 new tests (Labs switch and help, code comment, RAW previews from TIFF-style, CR3 and RAF files, pairs, the browser page's key and refusals, prompt ratings, xmp, split and rejects, confirmation needed, FLAC/WAV verdicts on real fixtures made from MP3, upsampled and padded audio, decoder exactness, apps pairing, mpv keys over the control pipe). By hand on Linux with real mpv 0.37, ExifTool 12.76 and FFmpeg 6.1: browser session, mpv keys, split, rejects, trueflac on 96-320 kbps MP3 sources. Full suite: 406 passed, 5 skipped (Python 3.13) and 411 run OK on Python 3.9. Windows test pending (windows-retest-2.1.md).

## [2.0.3] - 2026-12-20

Chokepoint Labs' 2.0.2 sheet was all OK except `help more` / `help all`. This release fixes that and adds his `print help` request.

### Added
- **`print help`**: every command's help in one reference to print or keep offline. It writes `dsize-help-<version>.html` (a page made for printing: the short list, every command at a glance, a contents list, then each command's full help grouped as in `help adv`, other names shown as "also: ...", topics like `help limit` and `help space` at the end; each command stays on one page where it fits) and the same as `.txt`, in Documents\dsize_reports, and opens the page. Ctrl+P in the browser prints it. Built from the same help texts the app shows, so it never falls behind.

### Fixed
- `help more` and `help all` showed the whole `help adv` (both words were old names for it). They now show their own help. `help adv`, `help advanced`, `help full` and `help everything` still show every command.

### Tested
- `help more` / `help all` show their own text and not help adv; `print help` writes both files with every command (or its other name), no colour codes, print styles, topics, `quit (also: exit, q)`, no command without text. Full suite: 390 passed, 5 skipped (Python 3.13, Linux).

## [2.0.2] - 2026-12-20

Chokepoint Labs' 2.0.1 sheet was all OK (and `hash` confirmed the kk19 / kk29 copies are the same content). This release covers his two notes on it, his follow-up that "more" should work on every list, and his `unzip` request.

### Added
- **`more [n]` and `all` on every list.** `more` shows the next 20 rows (or n) of the list on screen, numbered on from where the screen stopped, so `delete 52` or `open 52` act on the row you see as 52; type it again for the next ones. `all` shows every row as one numbered list. Works on any list `limit` works on (top, find, old, scour, empty, inactive, ls, ls files, media, docs, mem, review, bin ...): dsize runs the list's command again with a limit that starts where the screen stopped (same order; a list that was limited by size or date keeps that order). On a dupes list they page through groups. The "... N more" lines now name `more | all`. `help more`, `help all`.
- `dupes more [n]` and `dupes show all` (also `dupes show 21-30`) for the groups after the first 20.
- **`unzip`** (Chokepoint Labs' request): every `.zip` in the folder you are in is unpacked into its own folder next to it (`Trip.zip` -> `Trip\`), or only the zips picked from a list (`unzip 3,5`). A zip that holds one folder with its own name isn't doubled (`Trip\Trip\...` becomes `Trip\...`).
  - **Already unzipped?** When a folder with that name is there, dsize says whether it holds every file of the zip with the same size ("already unzipped") or how many of them, and asks: **skip**, **replace** (the old folder goes to the Recycle Bin first, after a y; where there is no Recycle Bin it unzips into a new folder instead) or **new** (`Trip (2)`). `s!` / `r!` / `n!` answers every zip after it; `unzip skip|replace|new` answers them all on the line.
  - **Safe**: stdlib `zipfile` only. A zip is refused whole (and named, with the reason) if a path inside would write outside its folder (`..`, `C:\`, `/`), it holds a link, it has a password, or a name inside is one Windows can't use; unreadable zips are named too. Each zip is unpacked into a temporary `Name.dsize-partial-xxxx` folder, every file is checked (the zip's CRC and the size), and only then renamed to its folder; a failure or Ctrl+C removes the partial folder, so nothing half-done is left. It refuses to start when the unpacked size wouldn't fit on the drive. File dates come from the zip.
  - **Then the zips can go**: the zips that unzipped OK (and skipped ones whose folder already holds every file) go to the normal delete list with its typed phrase (Recycle Bin; anything else keeps them). `undo` takes back the new folders. The new files are added to the scan.

### Fixed
- **A star you change stays changed when you go back with `goto`** (or prev/next). Every view of the same dupes result now shares that result, so `dupes unstar` / `star` / `keep` show up in every earlier view of it. Before, each view kept a copy of the stars as they were when it was made, so going back brought an old star back.

### Changed
- `more` and `all` are never coloured as commands inside hints (everyday words).

### Tested
- New tests: goto after `dupes keep`, `dupes star` and `dupes unstar` shows the current stars; `more` / `all` / `dupes more` / `dupes show all` on a dupes list; `more 3` after `ls files` (60 files, 50 shown) gives rows 51-53, row 52 is the right file and row 1 still works, `more` to the end, `all` = 60 rows, `perma 52` names the right file; `more` with nothing listed; `help more`. The goto star test now expects the current star (it expected the old one). Full suite: 386 passed, 5 skipped (Python 3.13, Linux).
- `TestUnzip` (3): a folder with a good zip, a zip holding its own folder, `..` path, a link, a broken file and one already unzipped: the bad ones named and untouched (no file outside the folder), no doubled folder, no partial folder left, the delete list offers the 3 good / already-unzipped zips and cancels on a wrong phrase; `unzip new` makes `Old (2)` and the typed phrase deletes the zips; a zip with a wrong CRC fails with nothing left behind. Full suite after unzip: 389 passed, 5 skipped.
- In a real terminal (pty, pyte): `unzip` in a folder of 5 zips (2 good, 1 `..`, 1 broken, 1 already unzipped -> n), then a wrong phrase keeps the zips; `ls files` + `more` + `more 5` + `all`; `top` + `more 2`; `find *.mp4` (whole list already shown: `more` says it was the end); `dupes ... 2` + `more 1` shows group 3.

## [2.0.1] - 2026-12-20

Two fixes Chokepoint Labs found while trying 2.0 on real folders, before the public push.

### Fixed
- **A stray `q` no longer ends the session.** `q`, `quit`, `exit` and Ctrl+Z (end of input) now ask `Leave dsize? Type y and Enter to quit - Enter alone stays`. Only `y` / `yes` leaves; Enter, `n`, another `q` or Ctrl+C stay. `quit y` (or `quit now`) leaves without the question. Piped commands and scripts still end at once, as before.
- **Ctrl+C at the prompt no longer closes dsize.** It used to end the whole session when nothing was running; now it says `(Ctrl+C - nothing is running. To leave dsize type quit)` and gives the prompt back. Ctrl+C during a scan or a long job still stops only that job.
- **`dupes` no longer leaves you one star per group when the copies have different names.** A group is still made of files with the same content (size, a quick sample, then every byte by SHA-256; the size alone never puts files together), but when those copies carry different names (`kk19.mp4` and `kk29.mp4` with the same bytes), dsize now stars the newest copy of **each** name, so `dupes clean` never makes a name disappear. The group's header says `same content, 2 different names` and `2 kept`, and "could be freed" counts only the copies that would really go. Copy marks don't make a new name: `clip.mp4`, `clip (1).mp4` and `clip - Copy.mp4` are one name.

### Added
- **More than one star in a group**: `dupes star <rows>` keeps these copies as well (`dupes star 7,9`, ranges work); `dupes unstar <rows>` takes a star off again. Every group keeps at least one star: taking the last one off is refused with a hint. `dupes clean` / `dupes move` leave every starred copy, check each starred copy is still there unchanged (otherwise the group is left out), and leave alone a group where every copy is starred.
- `dupes keep one|names|all [groups]`: one copy only (the old behaviour), one copy of each name, or every copy.
- **A second way to group**: `dupes names` puts copies together only when they have the same content **and** the same name (copy marks left out). Copies with a name of their own are left out of the list and counted on one line. `dupes one` runs the old way (one star per group, whatever the names).
- `dupes show <group>` prints one group (or a few: `dupes show 3-5`) again.
- The key under the list says that "same content" means every byte was compared, not just the size.

### Tested
- New tests (7): one copy of each name kept by default and `dupes clean` deletes only the rest; `star` / `unstar` (incl. the last star refused) and `keep names|all|one`, a group with every copy starred left alone; `dupes names` groups by name and counts the ones left out; picking every copy from the list keeps every star; a changed extra-starred copy drops its group; `q` / `quit` / `exit` / EOF ask at the keyboard and stay on Enter, n or q, leave on y, `quit y` / `q now` don't ask; Ctrl+C at the prompt returns to the prompt. Three older dupes tests now run with `one` (they test one star per group). Full suite: 383 passed, 5 skipped (Python 3.13, Linux). Python 3.9 not run this time.
- In a real terminal (pty, rendered with pyte): 20 groups incl. one group of four copies with two names (two stars, header note), `dupes star`, `dupes unstar`, `dupes keep one`, `dupes names`; `q` then Enter stays, `exit` then n stays, Ctrl+C at the prompt stays, `quit` then y leaves.
- Not reproduced: a group shown with only one of its two rows on the screen (Chokepoint Labs' screenshot, group 14). dsize only builds groups of two or more copies and re-checks every starred copy before cleaning; the screenshot looks like two lines missing from the screen (the next group's header and a row). `dupes show 14` prints that group again to check.

## [2.0] - 2026-12-14

The first public release. Built on 1.18.2 (tested OK on Windows). No new features: this release is about what a new user sees first, plus the drive note promised for locks made before 1.18.2.

### Added
- **First-run welcome**: the first time dsize runs on a PC (and once for everyone upgrading to 2.0), a 5-line welcome appears after the first scan: what dsize does, that scanning only reads and nothing changes without a typed confirmation, four things to try (`top`, `old 2y`, `dupes`, `export html`), how numbers and `..` work, and where dsize keeps its data. Only in an interactive window; remembered in settings (`welcomed`). `welcome` shows it again.
- **Locks made before 1.18.2 get their drive note** (the volume ID that lets dsize find a USB folder under a new letter): added by itself whenever the folder is present (`lock list`, every lock command, start-up). If Windows gives no ID, the reason is kept and `lock list` shows `no drive note: <reason>`. A missing old lock says to plug its drive in once under its old letter.
- A test that fails if a private word turns up anywhere in the repo. The words are not in the repo: they come from `DSIZE_PRIVATE_WORDS` or a git-ignored `tests/.private-words`.

### Changed
- **`help` is ordered by task** for new users: Look, Find, Reports, Open, Change, Basket, Undo, Go back, Settings, then how numbers work and the typed-phrase promise (13 lines). Seal, hunt, review ratings, mem labels and rename rules moved to `help adv`.
- **`help adv` is grouped** under seven headings (Look around, Find clutter, Act on it, Undo and safety, Reports, Protect and hunt, Settings) and ends with the other names of commands (`big`, `colors`, `ren`, `renames`, `whouse`, `whousing`, `exit`, `q`). A test checks that every command is listed.
- **README.md rewritten** for people who have never seen dsize: get started with `dsize.cmd` (no admin prompt on the first try), "your first five minutes", commands in the same groups as `help adv` without version tags, safety, "your data" (what is kept where, nothing sent anywhere, the only Windows changes are the ones you ask for).
- **README.txt in the portable zip rewritten** as a short 2.0 guide (it had grown into a stack of "new in 1.x" notes and still said 1.16.6). The release notes stay in CHANGELOG.md, which the portable zip now includes.
- The Windows test sheets moved from `docs/` to `docs/test-sheets/`. `docs/windows-test-checklist.md` notes it was written for 1.9.
- `vol_id(path, why)` can report why it found no volume ID.

### Tested
- `TestRelease20` (5): an old lock gets its `vol` when its folder is there and not when it isn't, the reason is kept when Windows gives none; `vol_id` reports why; `welcome` text, family and setting; `help adv` lists every command and `help` stays under 16 lines; the private-word scan (also checked that a planted word fails it). Full suite: 377 passed, 4 skipped (Python 3.13); 376 passed, 5 skipped (Python 3.9).
- In a real terminal (pty): a fresh data folder shows the welcome once after the first scan and not on the second start; piped input never shows it.
- Not testable on Linux: the volume ID of a real drive, the screen-reader reading of the new help.

## [1.18.2] - 2026-12-13

Chokepoint Labs' 1.18.1 sheet was all OK, including the 1.18 export tree part. This release covers his notes on it, plus the view-code change he asked for the same day.

### Added
- **Save CSV in the export tree page**: a record of the list shown (the open tree rows, a search, the rated or ticked view), the ticked items, or everything in the page. Columns: `ticked` (yes, or inside for items in a ticked folder), `kind`, `path`, `name`, `type`, `size_bytes`, `size`, `files`, `modified` (folders: the newest file in them), `modified_ts`, `created`, `rating`. UTF-8 with BOM, so Excel opens it correctly. Cells Excel would run as formulas (`=`, `+`, `-`, `@`) get a leading `'`, which is taken off again on import. File names: `dsize-list-`, `dsize-ticked-`, `dsize-all-<stamp>.csv`.
- **Load ticks from CSV** in the page ticks every row with `yes`, `y`, `x`, `1`, `true` or `✓` in the `ticked` column, matched by path (comma, semicolon or tab separated, so a CSV edited and saved in Excel works). It says how many matched and how many aren't in this page. If items are already ticked it asks whether to replace them or add to them.
- **`import marks` reads those CSVs** too: either a named file, or the newest `dsize-ticked/list/all-*.csv` in Downloads alongside the marks .json and saved pages. Rows go through the same checks as any marks file.
- **`props` shows the type and the default app**: a line under each item gives the type name and the app it opens with, as Explorer shows them, from the extension (Windows shell `SHGetFileInfoW` and `AssocQueryStringW`; nothing is opened).
- **Locked folders on a USB drive are found again under a new drive letter**: the lock log now stores the volume's ID (GUID, and the serial number plus label as a second match) with the folder's path on that drive. `lock list`, every lock / unlock / relock and dsize's start look the drive up under whatever letter it has now, update the path, and move the right-click entries with it. `lock list` says `found on F: now (was E:)`. A missing entry names the drive to plug in.

### Changed
- **Right-click entries read "Unlock with DSIZE" / "Relock with DSIZE"** and show Dee as their icon (teal for Unlock, violet for Relock), so they stand out among the other entries. dsize draws the icon itself and writes it to the data folder (`dee-unlock.ico`, `dee-relock.ico`, with 16 to 48 px PNG images).
- **The view code moved from the prompt to the list's title line** (Chokepoint Labs: no more positional shift in the prompt). The code (`(f7b)`) now ends the first line a list prints, either its title or its column header: dsize moves the cursor up to that line and back. If that line has scrolled off the window, or the command asked a question, the code goes on a line of its own under the list instead. On a console that can't move the cursor (plain, no colours, piped, a screen reader) the code stays in the prompt. `goto` is unchanged; help, `help goto` and the colour chart name the new place.
- Export tree rows carry each item's Created date (an 8th field; on Windows it comes free with the folder listing). Older pages and marks files still import.

### Tested
- `TestFeedback1182` (6): the lock log follows a drive to a new letter (mocked volume lookup) and keeps the old path in `was`; CSV marks (yes / x, semicolons, a guarded `'=` cell, missing columns refused, `import marks <csv>` as a numbered list, help); tree rows with 8 fields and the page's CSV controls; props type / opens with; the icon (4 sizes) and the DSIZE labels; the code on the title line (cursor up and back), and on its own line under a list taller than the window. Full suite: 372 passed, 4 skipped (Python 3.13, Linux).
- In Chrome (headless, Playwright): Save CSV for all, ticked and the shown list (guarded and quoted names), then Untick all, then Load ticks from a semicolon CSV marking two rows: `Ticked 2 from mark.csv`, no page errors.
- In a real terminal (pty, rendered with pyte at 130 columns): `ls`, `cd`, `ls files` each show their code at the end of the first line, and the prompt no longer has one.
- Not testable on Linux: the Explorer icon and label, finding a drive by volume GUID or serial, the Windows type and app names.

## [1.18.1] - 2026-12-13

Fixes and requests from Chokepoint Labs' 1.17 Windows test (everything else OK), plus the `props` view he asked for. One release on top of 1.18 (Chokepoint Labs goes from 1.17 straight to 1.18.1, so its sheet also covers 1.18's export tree / import marks).

### Added
- **`props <#s|all|mem ...>`** (name chosen by Chokepoint Labs): a read-only look at each item's Modified, Created and Taken dates (a photo's or video's own date) and Read-only / Hidden (on in colour, off dimmed), to decide before `tweak`. The numbers stay those of the list you picked from, so `props 1-5` then `tweak 1-5 date from taken` act on the same items. A taken date that differs from the modified date shows in the warning colour with a `tweak` hint. Nothing is changed.
- **Lock log** (`lock list`, also `locks`): every folder locked with dsize on this PC, numbered: locked / unlocked / not found (checked on the disk now), the date, files, size, the hint and the path. Kept in `locks.json` in the data folder. The passphrase is never saved anywhere.
- **`relock <#|folder>`** and **"Relock with dsize"** on the right-click menu of a folder from the log that is unlocked: the normal lock screen and typed `LOCK n FILES`, a new passphrase twice, the old hint offered (Enter keeps it, `-` for none). New launcher `dsize-relock.cmd` (`--relock`).
- **`lock remove <#|folder>`**: takes a lock away for good. A locked folder is unlocked with the passphrase (originals back exactly as they were) and leaves the log, so no Relock entry; an unlocked or missing one just leaves the log after y.
- **`lock tidy <#|folder|here>`**: finds folders an earlier unlock left behind (`LOCKED by dsize_unsealed`, `(2)`..., hidden `.dee-partial-...`), compares every file with the folder's own (size + SHA-256) and, after y, sends the ones that only hold exact copies to the Recycle Bin (`undo` brings them back). Anything that differs stays and is named. `lock` refuses a folder holding such leftovers until they are tidied; `unlock` and the right-click window offer the tidy after unlocking.

### Fixed
- **Unlock left a `LOCKED by dsize_unsealed` folder with duplicate copies** (sheet part 4). Unlock unpacked into a visible `_unsealed` folder and then moved each item up; when Windows had an item busy for a moment (Explorer making thumbnails of the new photos, the indexer or antivirus reading them) a move failed halfway, the rest stayed in `_unsealed` and the locked file was kept, so a second unlock added `name (2)` copies. Now unlock unpacks into a hidden folder, checks every file, and moves everything into place all or nothing: a busy item is retried for up to about 6 seconds; if it stays busy, whatever moved goes back, the hidden folder is removed and the folder stays locked exactly as before (with a message to close the Explorer window and try again). No `_unsealed` folder is made by unlock any more.
- **Unlock gives back the exact originals**: the locked file now also keeps each item's Created date and Windows attributes (read-only, hidden, system), and unlock (and unseal) put them back with the sub-folders' own modified dates. Older dsize versions open the new files as before (they skip these fields).
- **"Unlock with dsize" showed on every folder** (sheet part 4). Windows can't look inside a folder, so dsize now gives Explorer the exact list of folders from the lock log (`AppliesTo`, matched on the folder's path): Unlock shows only on folders that are locked now, Relock only on unlocked ones from the log, other folders show neither. The lists are rewritten after every lock, unlock, relock and remove, and when dsize starts (this also fixes the 1.17 entry on your PC). A locked folder brought from another PC isn't in the list: use `unlock` in dsize. `lock register` / `lock unregister` handle both entries.
- **Dee's progress stopped at 43% "checking" and then jumped to done** (sheet part 4). The animation's stage name (`lock`, `check`) was stored in the same field as the drawing mode, so in an animated window the "locking" stage never drew at all, and at the end only the second of the two status lines was cleared, leaving the last "checking" frame on screen (and the cursor hidden). They are separate now; the bar runs through locking and checking, is drawn at 100% for a moment, then the done line replaces it. Same fix for seal, unseal and unlock.

### Changed
- `help lock` explains the log, relock, remove, tidy, the right-click lists and the all-or-nothing unlock; `help` / `help adv` list `props`, `relock`, `lock list`, `lock remove`, `lock tidy`. `props` takes the Look colour, `relock` and `locks` the Change colour; every command word in the new hints goes through `T.hint`.
- The lock code is shared between the browser and the right-click windows (`lock_flow`, `new_passphrase`).

### Tested
- `TestLock1181` (8) + `TestProps1181` (1): lock/unlock gives back names, sizes, file and folder dates exactly with nothing left over; a move that keeps failing rolls everything back and leaves the folder locked as before, then a second unlock works; a briefly busy item is waited for; the log after lock / unlock / relock (old hint kept) / remove, passphrase never in the log; removing a missing entry; tidy removes a leftover of exact copies and keeps one that differs, lock refuses until tidied; the right-click path list; `Stamp.finish` and the stage/mode fix; `--relock`; props keeps the list's numbers, shows read-only on, `props all`, help. Full suite: 366 passed, 4 skipped (Python 3.13, Linux).
- Right-click registry logic run on Linux against a fake `winreg`: the 1.17 key is taken over, Unlock/Relock get `AppliesTo` with only the locked / unlocked folder, keys are removed when their list is empty and on `lock unregister`.
- In a real terminal (pty, animation on, ASCII glyphs): locking 0 -> 94%, checking 0 -> 100%, then both lines cleared and the cursor shown again.
- Not testable on Linux: Explorer's right-click menus, Created dates and attributes being put back, Windows keeping files busy.

## [1.18] - 2026-12-13

Chokepoint Labs asked for a report of the whole file system, end to end, that opens and closes like a tree, scrolls both ways, has a size summary, shows the review ratings and has a tick box on every file and folder, where the ticks can be kept offline or brought back into dsize for batch actions. Built on 1.17 (still waiting for its Windows test, so the 1.18 sheet covers both).

### Added
- **`export tree`**: the whole scan as one self-contained web page (no internet, opens in the browser, saved in `Documents\dsize_reports\tree_<folder>_<stamp>.html`). Summary cards (size, files, folders, newest file, scanned, free space, rated items) and size by file type, then the tree: tick box, rating (`*3`, `*K`, `*D` in the rating colour), size, a share bar and percentage of its parent folder, files, newest date, and the name indented by level. Folders open and close with ▸ / ▾ or a click on the name; `Open 1 / 2 / 3 / 4 / all` and `Collapse`; it scrolls up/down and left/right with the number columns pinned on the left. `Sort` by size, name, date or files. `Show` the ticked items, all rated items or one rating (`*D`, `*0` ... `*5`, `*K`) as one list with full paths. Search (Enter) matches names, plain words or `*` / `?` patterns (`*.mp4`, `IMG_20??*`); a click on a found item shows it in the tree. Only the rows on screen are drawn, so big trees stay quick (400,000 folders: opens in under a second, `all` in about 0.1 s in Chrome).
- **Tick boxes**: ticking a folder covers everything inside it (shown ticked and greyed); folders with ticks inside say `✓ ticked inside`. The line above the tree counts the ticked items, their size and files (Dee's face). Ticks are kept in this browser automatically. `Save page with ticks` downloads a copy of the page with the ticks inside it (`<name>-ticked.html`), to keep or move to another PC. `Export marks for dsize` downloads `dsize-marks-<stamp>.json` (path, file/folder, size, date, rating of each ticked item). `Tick all shown` ticks a whole search or rating list; `Untick all` asks first. Nothing on the page changes any file.
- Options: `export tree here` (this folder only; the default is the whole scan), `export tree folders` (folders only, no file listing), `export tree min 1MB` (smaller files fold into one `(N smaller files)` row per folder), `export tree all` (no file limit), and a file name.
- **`import marks [file] [changed]`**: loads what was ticked as a numbered list. Without a file it takes the newest `dsize-marks-*.json` or `*-ticked.html` from Downloads or `dsize_reports`. Every item is checked on the disk first: still there, still a file/folder, files with the same size and date. Changed items are listed with what changed and left out (`import marks changed` loads them too); missing ones are listed and left out; items inside a ticked folder are dropped (the folder covers them). The list then works with every command and its usual confirmation: `delete all`, `perma`, `move all <folder>`, `copy all <folder>`, `mem add all`, `collect all`, `seal`, `rename`, `rate all d` ... Folders keep the date recorded in the page, so delete/move refuse a folder that changed since (`rescan first`), as for any list.

### Defaults chosen (say if you want them different)
- Whole scan by default (`here` for this folder). Folder totals come from the scan; files are listed from the disk when the page is made (nothing is opened). Page limits: 300,000 files and 300,000 folders; past that the smallest fold into `(N smaller ...)` rows per folder and the page says so. A full C: page is roughly 25-40 MB.
- Import never acts on its own and treats the file as untrusted: only plain data is read (JSON, or the page's data blocks; nothing in it is run), every field is type-checked, only absolute paths with a drive letter or `\\server` are taken (no `..`, no control characters), at most 500,000 items, files over 1 GB refused.

### Changed
- `help` / `help adv` list `export tree` and `import marks`; `help export` and `help import` explain them. `import` takes the Tools colour.
- `html_page` takes extra CSS (used by the tree page; `export html` unchanged).

### Tested
- `TestTree118` (6): the page (names escaped, nothing from the internet, every file incl. small ones, parents before children, a `*D` rating on the right row, empty ticks), options `min 1MB`, `folders`, `here`, the file limit folding the smallest files; import with a file, a folder, a file inside the folder, a changed file, a missing file, a relative path, a path with `..` and a control character, junk entries; `import marks changed`; `delete all` from the imported list still asks; bad files (broken JSON, wrong JSON, HTML that isn't a tree page, missing file, no file in Downloads); import from a page saved with ticks (bad indexes ignored). Full suite: 361 passed, 4 skipped (Python 3.13, Linux); the new tests also with colours forced on.
- In Chrome (headless, Playwright): open/close, levels, ticks and the ticked summary, search with `?` and `*`, show in tree, Export marks (download), Save page with ticks then reopened in a fresh browser with the ticks loaded from the page; 400,000 folders: opens in 0.6 s, `all` 0.1 s, search 0.1 s, no page errors. 200,000 real files listed and the page written in 1.5 s on Linux.

## [1.17] - 2026-12-12

The "tidy" release, built as planned in the 2026-12-12 brainstorm doc (all its 1.17 questions answered by Chokepoint Labs): one history of every file operation with `undo`, `rename` for many items, `tweak`, `safepoint` restore points (opt-in), `lock` / `unlock` for password-locked folders, and `longpaths`. Comes before 2.0.

### Added
- **History and undo for every file operation.** Each command line that changes files becomes one entry in `history.jsonl` (data folder), written step by step as it happens: rename, move (holding folder and to a folder), copy / paste / collect, keep, delete (Recycle Bin or permanent), restore, bin restore / delete / flush, mkdir, bridge / unbridge, seal, unseal, hunt copy/move, tweak, lock, unlock. `history` lists the newest 20 (numbered, `[undone]`, `[can't be undone]`), `history 3` every step of entry 3, `history all`. `undo` takes back the newest entry, `undo 3` entry 3: renames go back (two passes, so swaps work), moves go back (emptied holding folders are tidied), Recycle Bin items come back to where they were, copies and files dsize made go to the Recycle Bin (permanently where a drive has no Bin; the phrase then says `PERMANENTLY`), new empty folders go, dates and attributes go back. Every step is shown first with what can't be done and why (`not at ... any more`, `something is at ... now`, `changed since - left alone`, `the original is gone, so this copy is the only one`), then `UNDO n`. Permanent deletes, an emptied Bin and lock/unlock are listed as not undoable. An undo is itself in the history. The file is trimmed to its newer half past 4 MB. The open scan, lists, mem and review ratings follow.
- **`rename` takes many items** (Chokepoint Labs; `renames` is an alias): `rename <#s|all|mem [#s|@word]|review ...> <rules> [dry] [system]`. Rules stack left to right on the name without its extension: `replace "a" "b"`, `remove "x"`, `regex "pat" "rep"` (a pattern that matches the whole name replaces it once), `prefix`, `suffix`, `number [start|001] [step n] [front]`, `upper`, `lower`, `title`, `tidy` (drops `(1)`, `- Copy`, `Copy of`, double spaces, characters Windows refuses), `ext lower|upper|.jpg|none`, and templates with `{name} {n} {n:03} {date} {date:yyyymmdd} {taken} {year} {artist} {title} {album} {folder} {ext}` (`{taken}` without a photo date uses the modified date, with a note). One plain name for many items numbers them (`Holiday 01`, `Holiday 02`). Numbers follow the list order. The preview shows old -> new for every item; nothing is renamed while any item has a problem (two items with one name, a name already taken, a name Windows refuses, a path over 260 characters while Windows' long paths are off, protected items, the scan's own folder, an item inside another selected folder, system/program files without `system`). `dry` = preview only; otherwise type `RENAME n`. Renames run in two passes through temporary names in the same folder, so `a <-> b` swaps and case-only changes work; nothing is overwritten. The old one-item `rename 3 new name` (and `rename mem 2 x.jpg`) works as before with its y/N question.
- **`tweak`**: `tweak <#s> date from name` (20240601, 2024-06-01, IMG_20240601_143000 ...), `date from taken` (EXIF), `date 2024-06-01 [14:30]`, `readonly on|off`, `hidden on|off` (Windows). Same preview and typed `TWEAK n`; `undo` puts the old values back.
- **`safepoint`** (Windows restore points through `SRSetRestorePointW`, stdlib ctypes): `safepoint [note]` makes one (needs Administrator: says to type `admin` first), `safepoint list`, `safepoint open` (Windows' own restore wizard), `safepoint settings` (System Protection). `safepoint auto on|off`, **off by default**: when on, a restore point is made before a delete, move or rename that involves system or program files (after the typed phrase; if none can be made, dsize asks before going on). When Windows reuses a point from the last 24 hours it reports success with the old number; dsize compares with Windows' list and says `Windows used the restore point from 14 hours ago (...) instead of making a new one`. When System Restore is off, dsize says so and does not switch it on. dsize never changes System Restore settings and never restores by itself.
- **`lock` / `unlock`** (Chokepoint Labs' password-locked folders): `lock <#|folder|here>` seals everything inside the folder into `LOCKED by dsize.dee` in that folder (the 1.15 seal format), reads it back and checks every file, and only then deletes the originals **permanently** (the Recycle Bin would keep readable copies) after the typed `LOCK n FILES`. The folder keeps its name; next to the .dee, `HOW TO UNLOCK.txt` holds your optional hint (refused if it contains the passphrase). `unlock <#|folder|here>` asks the passphrase (3 tries, shows the hint) and puts everything back; files added while it was locked are kept and the returning ones arrive as `name (2)`. Refused: system and program folders, drive roots, dsize's folder, folders holding links, empty folders, folders with files in use, too little free space for one extra copy. `lock register` / `lock unregister` add or remove **"Unlock with dsize" on the right-click menu of every folder** (HKCU, no admin; offered once after the first lock). It runs the new unlock-only launcher `dsize-unlock.cmd` (`dsize.py --unlock <folder>`: no scan, Dee's padlock animation, opens the folder when done; on a folder that isn't locked it says "Not locked"). New Dee frames: locking `[x]`/`⊠`, unlocking `[ ]`/`□`.
- **`longpaths [here|#|folder]`**: paths over 260 characters and names other programs trip on (a space or dot at the end, reserved names like CON, characters Windows refuses), as a numbered list to rename from. A folder already over the limit stands for everything inside it. Says whether Windows' long path support (LongPathsEnabled) is on; dsize doesn't change it.

### Changed
- `help` and `help adv` list the new commands (Tidy, Lock, Restore sections); details are in `help rename`, `help undo`, `help lock`, `help safepoint`, `help longpaths` (Chokepoint Labs' rule: explanations in help, not on action screens). New command words take the Change, Clean and Tools colours.
- The single `rename` now refuses a name that would make a path over 260 characters while long paths are off, and changes case-only names through a temporary name.

### Tested
- `TestTidy117` (15): rename rules and templates; many-item rename with dry, cancel, `RENAME 3`, the list following, `undo`; collisions, a taken name and an unknown field refused; a two-name swap; single rename + history + undo; move / copy / mkdir (two levels) undone, perma not undoable; a changed copy left alone, `undo 2` from the history list; tweak dates from names and read-only, both undone; lock / unlock round trip with hint, wrong passphrase, a file added while locked; lock refusals and cancel; `--unlock` on a folder that isn't locked; longpaths; safepoint off Windows, `safepoint auto`, Windows' 24-hour reuse and "System Restore is off" reported (mocked); history trimming; help and the new commands with colours forced on. Full suite: 351 passed, 4 skipped, colours off; the new tests also with colours forced on (Python 3.13, Linux). Not testable on Linux: the Recycle Bin parts of undo, restore points, the right-click entry, hidden.

## [1.16.6] - 2026-12-12

Fixes from Chokepoint Labs' 1.16.5 sheet (everything else OK) and his request for `hunt new profile`.

### Changed
- **`hunt new profile "Tax papers"`** is now the documented form (Chokepoint Labs), likewise `hunt edit profile <name>`, `hunt show profile <name>`, `hunt notepad profile <name>`, in help, hints, the "Run it / change it" line and the README. The old `hunt new Tax papers` still works. Tab completion for hunt: `new edit show notepad folder`, then `profile`, then the profile names.
- **Space notes moved off the move screens** (Chokepoint Labs: "too much information without real need"). The move confirmation and the restore list are back to their 1.16.4 lines; the full explanation is in `help space` (copy, move, restore, keep, delete), pointed to from `help move`. `keep` keeps four words: "Space: twice until the Recycle Bin is emptied."

### Fixed
- **`review fix` offered 7 identical copies for a rating whose file is in the Recycle Bin** (sheet part 2: `*4 D:\$RECYCLE.BIN\...\$REWLKKJ\Trip\b.mp4`, deleted from `D:\dsize-test\Trip_unsealed\Trip\b.mp4`). A rated item that is in the Recycle Bin (its path is inside the Bin, or the Bin's record says it was deleted from that path) is now set aside before any search: never matched to copies elsewhere, listed as `in the Recycle Bin (deleted <date>) - not searched for. Restore it in the Bin to keep the rating, or review forget missing`. When the deleted-from path already has its own rating, dsize says so instead of moving the rating silently.
- **Hunt: impossible date range** (sheet part 1: changed after `6m` and before `6m` both gave 2026-06-13). The "Changed before" question now refuses a date that is not at least a day after "Changed after" and asks again; a profile with such a range says "nothing could match - change one of them".

### Tested
- `TestReviewBin1166` (2, with a fake Recycle Bin record and an identical copy elsewhere: no question, no relink to the copy), `TestHuntDates1166`, `TestHelpSpace1166` (help space; move screen has no Space line), `TestHuntProfileWord1166` (profile word, old form, completion). Full suite: 336 passed, 4 skipped, colours off and forced on (Python 3.13, Linux).

## [1.16.5] - 2026-12-12

Fixes from Chokepoint Labs' 1.16.4 sheet (everything else OK), his question about moves and space, and the colour fix held back from 1.16.4.

### Changed
- **Hunt questions understand plain answers** (Chokepoint Labs: `no`, `any` and `yes` were taken literally: name word "no", type ".any", text "no", a destination folder called `yes` inside the dsize folder, and `any` refused for size and dates). Now on every filter question `no`, `none`, `any`, `all`, `skip` or `-` mean no limit (dsize answers `= any (no limit)`); `y`, `yes`, `ok` or Enter take the suggestion in `[ ]` (on `Put them in` too); on `copy or move` and `Put them in`, `no`/`any` keep the suggestion; for the folders to look in, `no`/`any` are asked again ("is an answer, not a folder"). Every question shows a short example (`e.g. over 10MB  or  1KB-50MB  or  under 2GB`). A name or text word that looks like an answer (`iphone no`) is flagged; a destination without a drive says where it will be (`= ...\dsize\Found (inside the dsize folder)`).
- The plan box always shows every filter: `any name`, `any type`, `any size`, `any date` when there is no limit, and sizes read `over 12.0 MB` / `under 2.0 GB` (was `12.0 MB to any`). Profiles saved by 1.16.4 with `"no"` / `"any"` as words are read as no limit, with a note.
- **Moves say what they cost in space** (Chokepoint Labs: "does a restorable move eat up more storage than a copy?"). The move confirmation now says: same drive = each item is renamed, no extra space used, and none freed until the holding folder is emptied (or the items are moved on); other drive = copied, checked, removed here, never kept twice once done. `keep` says the files take space twice until the Recycle Bin is emptied. The `restore` list ends with: a move keeps no second copy; restore only needs the small list of what went where.

### Fixed
- **A rating could point into the Recycle Bin** (`*4 D:\$RECYCLE.BIN\S-1-5-...\$REWLKKJ\Trip\b.mp4`). A file deleted in Explorer stays in the scan's file index inside `$RECYCLE.BIN`, and the self-heal took it as the moved file. Files in a Recycle Bin are now never candidates (index, folder and disk passes), a rated path inside the Bin counts as missing, and `review fix` points such a rating back to where the file was deleted from (read from the Bin's own record), so a restore in Explorer finds it again. `review missing` marks items that are in the Recycle Bin: `(in the Recycle Bin, deleted <date> ...)`.
- **`review` and `review missing` disagreed** (sheet part 1). `review` counted with "does the path exist", `review missing` with the full check (exists, same kind, not in the Bin). Both use the same check now. In the sheet the file (`VC_redist.x64_X.exe`) was there for `review *4` and `review missing` and gone for the next `review`: most likely it was deleted in Explorer between the two commands (the sheet's "delete a rated file" line).
- **Review lines that name commands now follow the one colour rule** (Chokepoint Labs, 1.16.4 test: "some command triggers still listed in normal colour"). The `review` status line `Not where ...:  review missing lists them | review fix looks for them`, the line under a review list, the line printed when a scan opens (`Review: ... (review missing | review fix)`), `review fix`'s closing lines, the left-out line of `delete review ...` and the `review forget` error now go through `T.hint`, so `review missing` / `review fix` take the Tools colour like every other hint. "Not where they were: 1" now reads "Not where it was: 1".

### Tested
- `TestHuntAnswers1165` (3): no/any/none/yes answers give an empty filter, the default destination and no `yes` folder; folders question asks again; a mixed answer word is flagged; a 1.16.4 profile with `"no"`/`"any"` loads as no limit and shows `over 12.0 MB`, `any name`. `TestReviewBin1165` (2): a deleted folder in a fake Recycle Bin is not relinked, status and review missing agree and name the Bin; a rating inside the Bin counts missing, `review fix` points it back, a restore makes it "where it was". `TestMoveSpace1165`. `TestReviewColours` (colours forced on). Full suite: 313 passed, 4 skipped, colours off and forced on (Python 3.13, Linux).

## [1.16.4] - 2026-12-12

Fix after Chokepoint Labs' 1.16.3 sheet, part 1: on opening D:\ three rated `b.mp4` files (in folders renamed or removed during earlier tests) were "not found", and `review fix` said "9 possible matches, so dsize did not pick one" for each. The search worked; the test folder holds identical copies of b.mp4 (same size and fingerprint), so the file alone can't say which copy was rated.

### Changed
- **Identical copies:** when several files match, dsize now prefers (1) the only one still carrying the rated file's date, then (2) the only one whose folder names match the old path furthest back (`Copy1x\Trip\b.mp4` for a rated `Copy1\Trip\b.mp4` when no other copy sits in a `Trip` folder). If it still can't tell, `review fix` lists the copies (best folder match first) and asks `Which one gets the rating? number, Enter = leave it missing`. The lines now say why: "identical copies found (duplicates)"; on opening a scan: "... have identical copies in several places; review fix asks which one".
- The disk search leaves out the Recycle Bin and System Volume Information (deleted copies there are not "moved"), finds files by name as well as size, and checks the real size with `os.stat` (a folder listing can show an older size).

### Tested
- `TestReviewCopies` (3): four identical b.mp4 copies; a tie between two `Trip` folders is asked and answered, Enter leaves the other missing; a unique folder match relinks by itself on opening; the opening line names the duplicates. Full suite: 302 passed, 4 skipped, colours off and forced on (Python 3.13, Linux).

## [1.16.3] - 2026-12-11

Fixes and small requests from Chokepoint Labs' 1.16.2 Windows test (everything OK except two review self-heal lines), plus two things he asked for during the test. Bench results from that test: scan 1.10x and 0.95x against 1.15.5 (no clear gain on his drives), and the bulk folder read was 0.76x the speed of `os.scandir`, so dsize keeps `os.scandir`.

### Added
- **Dee reacts to the rating** (Chokepoint Labs): `(◕‿◕)✓` for *5 and *K, `(◕‿◕)` *4, `(◕_◕)` *3, `(◑_◑)` *2, `(◔_◔)` *1, `(○_○)` *0, `(x_x)` *D (ASCII forms in ascii mode; `Done:` in plain mode). Rating nothing now says "Nothing was rated." instead of "0 items rated".
- **`restore` says what each move batch holds** (Chokepoint Labs: the list showed only time stamps). Each batch is numbered, with its date and time, item count and size, the first three names (`+N more`), and from where to where; `restore 2` restores batch 2 of the list (the batch name and `restore last` still work).
- **Busy dots while dsize saves or loads a scan** (Chokepoint Labs, during the 1.16.2 test: "it waits 3-4 seconds after the scan before showing the ls output... a blinking dot or asterisk to show it did not hang"). The pause was `save_cache`: the whole scan tree is pickled to the scan file, and on the first scan of the day pickled a second time for the automatic snapshot. A new `Busy` live line (`  saving the scan ...`, dots blinking about 3 times a second) shows while that runs, and also for `loading the saved scan`, `loading the previous scan` (diff, compare) and `loading the snapshot`. It appears only after 0.3 s (no flicker on small scans). With the animation off it is one still line, cleared when done; piped output gets nothing.

### Fixed
- **`review fix` ended dsize without a word** (sheet part 8). `do_review` passed on the result of the search (a pair of counts); Python's command loop treats any true value returned by a command as "quit". It now returns nothing, and a check over every command found no other command that could do this.
- **A rated file moved in Explorer was not found when a saved scan was opened** (sheet part 8). The search only looked in the scan's own file index, and the saved scan did not know the move. Now, when the index has no match, dsize looks on the disk itself: every file of the same size under the scanned folder, same name first, confirmed by the fingerprint, so renamed files are found too. On opening a scan this runs for scans up to 30,000 folders (D:\ with 10,924 qualifies; it shows `looking for moved rated files` with dots); `review fix` always runs it, with a progress line, Ctrl+C stops it.
- "1 not found where it were" now reads "where it was".
- **`hunt new <name>` stopped at once with `Error: 'meta'`** (Chokepoint Labs' 1.16.2 Windows test, `hunt new [iphone]`). The question line asked for a colour code under a name that only the theme knows, so it failed whenever colours are on (always on Windows) and never in the Linux tests, which run without colour. Now uses the theme's code. The whole automated suite was also run with colours forced on: no other such failure.
- `hunt new` and `hunt edit` never show a raw error any more: an unexpected problem says what happened, that nothing was saved, and offers `hunt new <name> notepad`.
- Names typed with brackets or quotes (`hunt new [iphone]`, `<Tax papers>`, `"my hunt"`) or with the command repeated (`hunt new hunt new Tax papers`) now mean the name inside.

### Changed
- **Faster save after a scan.** The automatic daily snapshot is now the scan file just written, gzipped as it is, instead of a second pickling of the whole tree. On a 271,000-folder test tree the save went from about 1.9 s to about 0.95 s (pickling 0.9 s, gzip copy 0.05 s); the snapshot file loads exactly as before.

### Tested
- `TestBusy` (2): nothing drawn when piped, dots drawn on a console, nothing for work under 0.3 s, snapshot made from the cache file loads with the same tree. Hand-run in a pseudo-terminal.
- `TestHuntColourName` (3, plus inherited Hunter tests): guided `hunt new [iphone]` with colours on (fails on 1.16.2, passes now), name cleaning, a plain message instead of a raw error.
- `TestReview1163` (5): review fix/missing/forget never end the session; a saved scan older than the move still finds the file on opening; "where it was" wording; Dee's faces per rating; numbered restore list with names and from-where, `restore 1`. `TestReview` self-heal test now covers the disk search on opening and `review fix` for big scans. Reproduced both part 8 failures first (session ended after `review fix`; "not found" with a saved scan). Full suite: 299 passed, 4 skipped, with colours off and again forced on (Python 3.13, Linux); a run that watched every command's return value found none that would end the session.

## [1.16.2] - 2026-12-10

Chokepoint Labs asked for one more feature before testing 1.16.1: a universal review function. Built on 1.16.1 (not Windows-tested yet), so this package replaces 1.16.1 and the sheet `windows-retest-1.16.2.md` holds the 1.16.1 lines plus a review part.

### Added
- **Review ratings.** `rate <#s|all|mem [#s|@word]|here|path> <rating>` gives items a rating: `0` (worst, no reason to keep) to `5` (must keep), `K` (keep) or `D` (delete); the star is optional (`rate 3 *5`). One rating per item; a new one replaces the old one; `rate 3 -` (or `clear`) takes it off. Folders can be rated too (the folder itself, not the files inside).
- **Badges in every list.** The rating shows right after the row number (`12 *5  1.4 GB ...`) in ls, ls files, tree, top, old, find, hogs, media, docs, match, mem, scour, empty, inactive, offenders, dupes, similar, ticked, last, sort/lookup/limit and the delete/move/copy confirmation lists. Own colour (`rating`, lime; `colours set rating <colour>`). A screen reader reads it as "star 5". While nothing is rated the lists look exactly as before.
- **`review`**: status (how many items per rating with their size, how many in this folder and below, how many are missing, where review.gz is and its size). `review *D` (everywhere), `review *0 *1 here` (this folder and below), `review all`, `review here`, `review files` / `review folders`: one numbered list, so `delete all`, `move 1-3 <folder>`, `copy all <folder>`, `collect all to <folder>`, `open`, `show`, `rate`, `sort`, `print` work on it.
- **`review ...` as an input** like `mem`: `delete review *D here`, `perma review *D`, `move review *0 to D:\Old`, `copy review *5 to E:\Best`, `collect review *K to <folder>`, `open review *5`. Same checks and typed confirmations as always.
- **Self-healing.** Moving or renaming through dsize (move, one-line move, cut/paste, collect move, keep, rename, mem move) takes the rating along, and so does `restore`; deleting through dsize removes it after the delete went through. Files moved outside dsize are looked for whenever a scan opens (same name and size in the scan's file index, confirmed by the fingerprint; folders by name and file count) and relinked when there is exactly one match. `review fix` also searches by size and fingerprint, so renamed files are found too. `review missing` lists what can't be found; `review forget missing` drops them after a y/N question.
- **`sort rating`** (best rated first; `desc` turns it round).

### Storage
- `review.gz` in the dsize data folder (next to memory.json and settings.json). gzip text, paths stored per drive (`@C:\` then the rest of each path), plus size, date and a 16-digit fingerprint (from the quick hash: first, middle and last 64 KB). Nothing is written into the rated files. 10,000 ratings with random fingerprints, sizes and dates measured about 260 KB (about 26 bytes each). Online-only cloud files are rated without a fingerprint (reading them would download them).

### Tested
- New tests `TestReview` (7): rating, badge, gzip format, file untouched, reload, change/clear, bad rating; folder rating, `review here/folders`, rename follows; `perma review *D here` drops the rating and keeps the others; `move review *0 to <folder>` follows, plain move + restore follow both ways; moved outside dsize found on scan open, renamed found by `review fix`, `review forget missing` asks first; badges in find/mem, `sort rating`, `rate mem`, help has no stray words, Tab completion; 5,000-entry store size. Full suite: 281 passed, 4 skipped (Python 3.13, Linux). Hand-run session with copy/collect review, rate here, ls/tree badges.

## [1.16.1] - 2026-12-10

Fixes after Chokepoint Labs' 1.15.5 Windows test (everything OK except Hunter, which he couldn't get past a "JSON error" and skipped). Built on 1.16, which is not Windows-tested yet; the new sheet `windows-retest-1.16.1.md` has only the untested lines.

### Fixed
- **Hunter profiles hand-edited in Notepad failed with a JSON error.** The likely cause: the sheet asked for doubled backslashes (`D:\\dsize-test\\Hunt`); a single backslash (`D:\dsize-test\Hunt`) is not valid JSON (`\d` is an invalid escape, and `\t` or `\n` silently turn into a tab or a new line). Profiles are now read by a forgiving reader, `lenient_json`: single backslashes in paths are kept as typed (only `\\`, `\"` and `\uXXXX` are escapes), a path's last backslash before the closing quote works (`"D:\x\"`), `// ...`, `# ...` and `/* ... */` comments, trailing commas, 'single quotes', a BOM, and Python-style True/False/None are all accepted.
- **Plain error messages** for what still can't be read: `test-hunt.json line 3, column 2: a comma is missing between two entries`, then the line itself with a ^ under the spot, and the hint `Fix it: hunt edit <name> (answers questions) or hunt notepad <name>`. `hunt` (the list) shows the first line of the reason.

### Changed
- **`hunt new <name>` asks questions instead of opening Notepad**: folders (`;` between them, `here` = the folder you are in, single backslashes fine), name words, types, words inside documents, size (`1KB-50MB`, `over 10MB`, `under 2GB`), changed after/before, copy or move, where to put them. Enter takes the suggestion, `-` clears, `q` stops without saving, a wrong answer is asked again (3 tries). A hunt with no filter at all is not saved. It then saves the profile and shows the plan box. `hunt new <name> notepad` makes the old template and opens Notepad.
- **`hunt edit <name>`** asks the same questions with the current answers (Enter keeps each one) and removes any silent/hidden-type field, saying so. `hunt notepad <name>` opens the file in Notepad (what `hunt edit` used to do). Outside a visible console, both fall back to the text editor.
- Profiles are written with `json.dump` (so backslashes are always doubled correctly on disk) through a temp file.
- Hunter's boundary is unchanged: visible window only, plan first, report always, silent/hidden/autorun/schedule/usb fields refused.

### Added
- `whouse` and `whousing` as other names for `whouses` (Chokepoint Labs asked whether to rename it; the main name stays `whouses`, which matches the help and earlier sheets).

### Fixed (small, from a Linux run of the 1.15.4 sheet)
- The "PERMANENTLY DELETE (no Recycle Bin, cannot be undone):" title above the list is now bold red like the phrase line (it was the grey heading colour).
- `tree` in a folder with no sub-folders, then `sort size`, now says tree isn't sorted instead of "Nothing to sort yet".

### Tested
- New tests `TestHunt1161` (8 plus the inherited Hunter tests): a Notepad-style profile with comments, single quotes, single backslashes, trailing commas and False loads; `D:\dsize-test\Hunt`, `C:\temp\new\` and `D:\\x` read as typed; error messages carry the right line and reason (missing comma, missing quote, unquoted name, empty file); guided `hunt new` then a run copies the right files; no-filter hunt and `q` save nothing; a bad size is asked again and `over 1KB` gives min 1 KB; `hunt edit` keeps answers, changes types and drops `silent`; a hand-written `silent` still refuses. `TestSmall1161`: whouse/whousing. Full suite: 270 passed, 4 skipped (Python 3.13, Linux). Hand-run of the question flow and the tree/sort message.

## [1.16] - 2026-12-09

Speed release. Chokepoint Labs found rustyfiles (an open-source Rust file manager that promises speed) and asked whether dsize could get the same kind of improvement. Analysis of its code (listing, folder sizes, disk usage, MFT and change-journal modules) in `speed-1.16/rustyfiles-speed-analysis.md` in the project files. Most of its speed is compiled Rust with 8 threads, which a stdlib Python file can't copy; the ideas that carry over are below. Its MFT reader (admin only, wins only on spinning disks) was not taken.

### Added
- **Change-journal catch-up** (rustyfiles' `usn.rs` idea). A full scan notes where the drive's NTFS change journal stands. When that scan is loaded again (start-up "use saved scan", `drive`), dsize reads only the journal records since then (`FSCTL_READ_UNPRIVILEGED_USN_JOURNAL`, no administrator rights, Windows 10 1709+), turns the changed folders' ids into paths (`OpenFileById` + `GetFinalPathNameByHandleW`) and lists just those folders again: their own files are re-read, new sub-folders are scanned whole, vanished ones are dropped, totals above them are updated (the same way `refresh` does). Read-only.
  - `rescan changes` does it at any time; `rescan changes check` then also runs a quiet full scan and compares every folder (for the Windows test); `rescan changes off` / `on` turns the automatic catch-up on load off or on (settings.json `catchup`).
  - Falls back with a clear line ("can't catch up: the change journal no longer goes back to that scan. Type rescan all for a full scan") when: not NTFS (USB sticks, network drives), the journal was reset or has wrapped past the saved point, more than 50,000 folders changed, or the scan is from before 1.16.
  - File-type and age tables stay as of the last full scan, like `refresh`. `diff` keeps comparing with the last full scan.
- **`tools/bench_scan.py --versus OLD\dsize.py`**: times this dsize against another dsize.py on the same folder, runs taken in turn, and checks the totals agree (before/after numbers for any speed change).
- **`tools/bench_scan.py --engines`** (Windows): times Python's `os.scandir` against one big buffered read per folder (`GetFileInformationByHandleEx`, FileFullDirectoryInfo, 256 KB). Measurement only; its numbers decide whether a later release switches dsize's scan to the bulk read.

### Changed
- **Leaner scan loop.** Per-file counters stay in local variables and are written once per folder, the extension is found without `os.path.splitext` (same rule: the last dot, unless only dots come before it), the read-only and age checks are inlined, and the per-entry generator is gone. Results are identical to 1.15.5.
- **Drive list doesn't wait on dead network drives** (rustyfiles' `netprobe` idea, done generically). All drives are asked for their label and size at once; one that doesn't answer in 2.5 s (sleeping server, dead mapped drive) is listed as "not answering - server asleep or drive gone; skipped" instead of holding up the list for 20 s or more.

### Tested
- Scan equivalence, 1.15.5 vs 1.16, 1 and 4 threads, on /usr (84,103 files), /etc and a tricky-names tree (`.bashrc`, `..x`, `a.`, `x..y`, `.a.b`, read-only, symlinks, sparse 20 MB file): every folder's size, count, own bytes and newest date, every counter, the type and age tables and the big/media/docs lists identical.
- Speed (Linux, Python 3.13, warm cache, 1 thread, `bench_scan.py --versus`): /usr 0.41 s -> 0.34 s (1.20x) and 0.43 s -> 0.38 s (1.14x) in two sessions; 180,000 small files 0.61 s -> 0.47 s (1.30x). Runs vary by about 10%. On Windows `DirEntry.stat()` costs no disk call, so dsize's own Python work is a bigger share there and the gain should be similar or higher. Cold-cache spinning disks are disk-bound and gain little.
- Catch-up logic (tree grafting) tested without the journal, against a full scan after: new big file deep down, deleted file, grown file, deleted folder tree with a big video, new folder tree, folder moved across, deleted big file at the root, paths given in random order: tree, counters and big/media/docs lists identical to a fresh full scan. The Windows journal calls themselves can only be tested on Windows (retest sheet part 2).
- New tests `TestSpeed116` (6): extension table vs splitext, catch-up vs full scan, deleted folder, `rescan changes` / `check` / `off` / journal reset message, catch-up on load in `open_scan`, `bench_scan --versus`. Full suite: 253 passed, 4 skipped (Python 3.13) and 257 run OK, 4 skipped (Python 3.11 unittest), Linux.

## [1.15.5] - 2026-12-09

Fix-only release after a Linux run of the 1.15.4 retest sheet (results: windows-retest-1.15.4-results.md).

### Fixed
- **`seal ... to <folder>\<name>` when the folder doesn't exist yet** (sheet part 9, `to D:\dsize-test\Sealed\trip`). 1.15.4 asked for the passphrase twice, then failed with "No such file or directory: ...trip.dee.part". `seal_write` now creates the missing folders first. The confirm screen says "<folder> is a new folder", the same as collect and move.

### Changed
- Retest sheet part 10 now says to switch folders by typing the path on its own (`D:\New folder`, `D:\dsize-test`). `cd <path>` only works inside the current scan, and outside it dsize says to type the path on its own. That has always been the behaviour.

### Tested
- New test `test_seal_into_missing_folder` (fails on 1.15.4, passes now). Full suite: 247 passed, 4 skipped (Python 3.13, Linux). Re-ran the part 9 steps end to end in a terminal: the seal into a new `Sealed` folder, wrong and right passphrase, unseal twice.

## [1.15.4] - 2026-12-08

Chokepoint Labs: `delete 3 --permanent` is awkward to type; he wants a short `perma`.

### Added
- **`perma <#s|all|mem>`** deletes permanently, skipping the Recycle Bin, e.g. `perma 1-3`. Nothing else changed: the same list, the same checks, and the same red `PERMANENTLY DELETE n` phrase (plus READ-ONLY / EVERYWHERE where needed).
- `delete <#s> perma` works too, and the old `delete <#s> --permanent` (also in `mem delete` and `dupes delete`) still works.
- `help`, `help adv` and `help delete` show `perma`.

### Tested
- New TestPerma1154. All tests pass on Python 3.9, 3.11, 3.12, 3.13.

## [1.15.3] - 2026-12-08

Chokepoint Labs: besides up and down (cd into a folder, `..`), go back and forward through what you looked at, per session, like a browser.

### Added
- **`prev`** (also `back`) goes to the view you saw before this one; **`next`** (also `fwd`) goes forward again. `prev 3` / `next 2` take several steps. Every list and folder view of the run counts (ls, cd, tree, top, find, dupes, last ...), and the numbers point at that list again, as with `goto`.
- Opening a new view after going back drops the views you went back over, as a browser does. `goto <code>` counts as a step forward. At either end dsize says you're already at the first or newest view. Views too old to keep (over 200) are skipped. The history lasts until dsize closes.
- `help` (Go back line) and `help adv` list prev/next.

### Tested
- New TestPrevNext1153. All tests pass on Python 3.9, 3.11, 3.12, 3.13.

## [1.15.2] - 2026-12-08

Chokepoint Labs: after a move into a dated (holding) folder there was no quick way to pick those files up again and finish the move.

### Added
- **`last`**: lists what the last copy, move, paste, keep or holding-folder move put where, as a numbered list (items moved on or deleted since are left out). `last list` shows the recent batches, `last <batch>` one of them.
- **`last` as a selection** anywhere a list selection goes: `move last D:\Final folder` finishes a staged move in one line; `copy last <folder>`, `cut last` + `paste` work too. Same typed MOVE phrase, nothing overwritten. Tab offers `last`.
- After items leave a holding folder `<drive>\_dsize_moved\<date_time>\`, the folders left empty there are removed (only empty ones; `_dsize_moved` itself stays).
- `move <#s>` to the holding folder now ends with the hint `move last D:\Final folder`. `help` and `help adv` list `last`.

### Tested
- New TestLast1152 (holding move then `move last`, `last` after a copy, empty-folder tidy). All tests pass on Python 3.9, 3.11, 3.12, 3.13.

## [1.15.1] - 2026-12-08

Chokepoint Labs, while testing 1.15: copy, move and cut + paste in one line, with Tab completion. His screenshot also showed a real bug.

### Fixed
- **`move 1-3 D:\New folder` failed with "invalid literal for int() with base 10: 'D:\\New'".** Without the word `to`, the folder was read as more list numbers. Now everything after the numbers is the folder, with or without `to`, quoted or not, spaces and a trailing `\` allowed. A `to` inside a folder name (`D:\Back to school`) is not taken as the separator.

### Added
- **`copy <#s|all|mem> [to] <folder>`**: copies items from the list on screen (or the mem basket) into that folder in one line, made if missing. Every copy is read back and checked (SHA-256). It asks `[y/N]`.
- **`move <#s|all|mem> [to] <folder>`** moves them straight into that folder, side by side. It needs the typed `MOVE n` phrase (plus READ-ONLY / OUT OF THE CLOUD where needed), and `restore` undoes it. `tree` keeps the original paths, `by type` etc. sort into sub-folders. `here` means the folder you are looking at.
- **`cut <#s>` / `copy <#s>`, then `paste`**: mark items, go to another folder (`cd ...`), and `paste` (or `paste <folder>`). After `cut`, paste is a move with the MOVE phrase; after `copy`, a checked copy. `cut` or `copy` on its own shows what is marked; `cut clear` forgets it. With nothing marked, `paste` copies the mem basket here, as `mem paste` does.
- Nothing at the destination is ever overwritten: the same content is skipped ("already there"), a different file with the same name arrives as `name (2)`.
- **Tab completion** for copy, move, cut and paste: the numbers of the list on screen, `mem`, `all`, `to`, then folder names, also with spaces (`move 1-3 D:\New fo` + Tab → `D:\New folder\`). On Windows it uses pyreadline3 from the portable zip; dsize.py still works without it.
- Help: the Change lines of `help` and `help adv` show the one-line forms.

### Changed
- `move <#s> to <folder>` now puts the items straight into that folder (as above). Before, it made `<folder>\<date_time>\<original path>`. `move <#s>` with no folder still uses the holding folder `<drive>\_dsize_moved\<date_time>\` with the original paths.

### Notes
- Tested on Linux with Python 3.9, 3.11, 3.12 and 3.13: 243 tests pass (4 skipped). New tests cover Chokepoint Labs' exact lines (with and without `to`, quotes, trailing `\`), a folder name containing " to ", move + restore, copy that never overwrites, cut/copy then paste in another folder, and Tab completion of numbers and folder names with spaces. Checked by hand in a terminal: Tab completes `New fo` to `New folder/`.

## [1.15] - 2026-12-07

One big release, as Chokepoint Labs asked on 2026-12-07 ("ship more with less"): reports and snapshots, Hunter, and seal/unseal, with one package and one combined Windows sheet (`windows-retest-1.15.md`) that also covers the untested 1.14.6 and 1.14.7. Specs 9, 10, 11 and 17 of the 2.0 plan, with Chokepoint Labs' decisions of 2026-12-07/08.

### Added
- **`export html [file]`**: the folder you are in as one self-contained web page (no internet needed), opened in your browser:
  - a header in dsize's colours, summary boxes (size, files, folders, newest file, scan date, free space)
  - a **treemap** you can click into (and back out of with the path above it), coloured by file type or by age
  - the biggest folders and files, file types and the age of the data as tables (also readable with a screen reader)
  - light or dark to match Windows. Names are escaped, so a file name can never inject anything into the page.
  - Plain `export` stays CSV; `export csv` says so explicitly.
- **Snapshots:** `snap save [name]`, `snap` / `snap all` (numbered), `snap delete <name|#>` (asks first), `snap auto on|off`.
  - A snapshot keeps the whole scan (folder tree and big-file index) in the data folder's `snapshots`.
  - One **automatic snapshot per drive per day** (the first full scan of the day) is kept for the last 10 days; `snap auto off` stops it.
- **`compare <snapshot|#|prev> [<snapshot|#>] [html]`**: what grew, shrank, appeared or vanished, in the folder you are in.
  - Against the scan you are looking at, or between two snapshots. `prev` is the previous scan (as `diff`).
  - The grown folders and new big files are a numbered list (`cd 1`, `open 2`, `print`); `html` writes it as a page.
- **Hunter** (`hunt`): runs a saved hunt profile, a small JSON file in the dsize folder's `hunts`:
  - Where to look (`search`), name words, words inside documents, types or extensions, size, dates, folders to leave out.
  - `hunt new <name>` makes one and opens it in Notepad; `hunt edit`, `hunt show` (the plan only), `hunt` lists them.
  - `hunt <name>` shows the plan box (every folder, every filter, COPY or MOVE, destination with free space) and **waits for Enter**; `n` cancels.
  - It **copies** what matches into `<destination>\<name>_<date_time>\`, keeping the folder structure. Every copy is verified (SHA-256), nothing is overwritten, online-only cloud files are skipped, and free space is checked first.
  - Then `hunt_report.html` (when, which PC and user, the profile, folders searched, every file found → copied to) opens in the browser, with a CSV list in the data folder and lines in actions.log.
  - `"action": "move"` still needs the typed `MOVE n` phrase, and `restore` undoes it.
  - Outside dsize: `dsize-hunt.cmd` (double-click: pick a profile) or `dsize --hunt <name> [--auto]` (a visible 5-second countdown that any key cancels). The splash always shows and the window waits for Enter at the end.
- **Hunter's boundary (agreed with Chokepoint Labs):** it runs only in a visible window with someone at the keyboard. A profile with any field like silent, hidden, autorun, schedule, startup, usb, logon or no_report is refused, and so is one with no filter (which would copy everything). Nothing in dsize starts a hunt hidden, minimised, at log-on, on a schedule or when a USB stick is plugged in.
- **`seal` and `unseal`**, the `.dee` passphrase lock (stdlib only, decided by Chokepoint Labs):
  - `seal <mem [#s|@word] | #s | path> [to <file|folder>] [remove]` packs files and folders into one `.dee`. One item without `to` lands next to it as `<name>.dee`.
  - Before sealing it lists the items and says plainly: **there is no passphrase recovery**, what it protects against and what it doesn't, and that the format is built from standard parts but not reviewed by a cryptographer.
  - The passphrase is typed twice at a hidden prompt (10+ characters) and is never saved, logged or given on the command line.
  - After sealing, dsize **reads the whole .dee back** and checks every file's SHA-256 before it says "sealed and checked". `remove` then offers the normal delete confirmation for the originals (and says deleted files can often be recovered; no "secure wipe" claim).
  - `unseal <file|#> [to <folder>] [list]`: wrong passphrase → "Nothing was written" (3 tries). Everything is unpacked into a hidden folder and only moved into place as `<name>_unsealed` when every piece and every file checks out; a damaged file says where ("damaged at 62%"). Names with `..`, absolute paths, drive letters, links and devices are refused. Nothing is ever overwritten.
  - `seal info <file>` shows only the header (format, settings), no names.
  - `seal register` / `seal unregister`: a double-click on a `.dee` opens dsize at unseal, for your Windows account only (HKCU, no admin). dsize offers this once after the first seal.
  - Dee's wax-seal stamp: `▤▤▤ ─▶ [▣▣▣░░░░░]⊥ (◑‿◑)` while sealing, the seal `◉` while checking, `◉ → ○` cracking open when unsealing (ASCII: `#`, `T`, `(@)`).
- `.dee` format v1: 76-byte header (magic, version, scrypt N=2^17 r=8 p=1, salt, nonce, 1 MiB pieces, flags, key check); each piece is XORed with a SHAKE-256 keystream (key, nonce, piece number, last-piece flag) and followed by a keyed BLAKE2b tag over the header, number, flag and bytes. Inside: a tar stream with an index first and the SHA-256 of every file last; deflate unless the data is mostly photos, video or archives, or doesn't shrink.
- `help adv` has Reports, Snap, Hunt and Seal lines; plain `help` has Reports and Seal. Every new command has a command family (Snap/compare/export: Tools; hunt/seal/unseal: Change).

### Changed
- `help adv` said the collect/keep layout default was sub-folders; it is flat since 1.14.7.

### Notes
- Measured on the Linux build machine: sealing about 85 MB/s plus about 0.4 s for the passphrase key, checking about 100 MB/s. The Windows sheet asks for a 1 GB timing.
- Python 3.9 compatible; tested with 3.9, 3.11, 3.12 and 3.13: 238 tests pass (4 skipped). New tests:
  - seal round trips at 0, 1, piece-1, piece, piece+1 and 3 pieces, compressed and not; folders, many files, Unicode names; the passphrase typed as NFC and NFD; a wrong passphrase; a flipped byte in the header, a middle piece, a tag and the last piece; a file cut at a piece boundary and inside one; bytes appended; two pieces swapped; a crafted .dee with `..`, absolute, drive-letter and link entries. Every case fails cleanly with nothing written.
  - a fixed test vector (`tests/fixtures/dee/v1-sample.dee`, made with the real settings) that every later dsize must still open.
  - the commands: seal, seal info (no names), unseal list with a wrong then right passphrase, unseal to a folder, passphrase rules, cancel, a .dee inside the sealed folder refused, seal next to the file plus `remove`, the .dee double-click path.
  - export html (escaping, no internet links, treemap data adds up, the size cap), snapshots (save, name rules, list, compare with the scan and between snapshots, html, delete, the once-a-day automatic snapshot, `snap auto off`).
  - Hunter: new/list/show, a run that copies with the folder structure and writes the report, filters (words inside documents, types, dates, sizes), cancel, refusing to run without a visible console, the refused boundary fields, move needing the MOVE phrase, the destination inside the search not searched again, the launcher.
- Windows-only parts need the Windows test: the browser opening the reports, Notepad for profiles, the .dee registration and double-click, and the speed on a real disk.

## [1.14.7] - 2026-12-07

Chokepoint Labs' approved use case: check a file or folder for programs that are using it right now, and close or end one only when you really need to. This build also carries 1.14.6 (sort and lookup); one combined Windows sheet covers both.

### Added
- **`whouses <#|path|here|mem #>`** lists every program that has the file, or any file inside the folder, open right now. It is a numbered list showing:
  - the program's name and its process number (PID)
  - what kind it is (app window, service, console or Explorer), plus the window title or service name when Windows gives one
  - which of your files it holds
  - It uses Windows' own Restart Manager, built into Windows, so there is no download. A folder is checked through its files, up to 2,000 at a time. When there are more, it says so.
  - With up to 60 files, each file is checked on its own, so every program says exactly which files it holds.
- **`close <#>`** asks a program from that list to close, like clicking its X, so it can ask you to save. It asks `[y/N]` first.
  - A service is stopped the proper way (`sc stop`, which needs `admin`).
  - Explorer and services get a warning.
  - dsize waits up to 10 seconds and says whether the program closed. If it hasn't, it is probably waiting on a "save?" question, and dsize points to `end`.
- **`end <#>`** forces a program to stop. Unsaved work in it is lost.
  - It shows a red warning and asks for the typed phrase, for example `END WINWORD 4120`.
  - It checks first that it is still the same process (by start time), so a reused process number is never hit.
  - Services are never forced; use `close`.
- **Never touched:** Windows' core processes (System, smss, csrss, wininit, winlogon, services, lsass, svchost, dwm and others), anything Windows marks as critical, and dsize itself. These are listed with "left alone" and refused by `close` and `end`.
- Every close and end is written to the action log.
- When delete, move, collect, keep or rename fails because a file is in use (Windows sharing violation), the error now ends with `whouses "<path>" shows which`.

### Changed
- **collect and keep are flat by default again (Chokepoint Labs, 2026-12-07).** Everything lands side by side in the destination. `by source`, `by type`, `by date` and the other rules still work for one run. To make sub-folders the default, use `layout source` (or `layout type` and so on). If you already set your own default with `layout`, it is kept. `mem paste` was already flat.
- `open`, `show`, `whouses` and the other commands that take a typed path now read `\folder` (no drive letter) as the drive you are looking at, the same as `mem add` since 1.14.5.

### Notes
- What it can't see: someone on another computer using your files over a network share; a folder that is only held because an Explorer or cmd window is open inside it (dsize says so when it finds nothing); and the details of programs running as administrator unless dsize runs as admin too.
- The Windows parts (Restart Manager, closing windows, `sc stop`, ending a process) need the Windows test. On Linux the same commands use /proc and signals, so the whole flow is tested.
- Tested on Linux with Python 3.11, 3.12 and 3.13: 208 tests pass (4 skipped). New tests run a real second process that holds a file open. They check that it is listed (also via its folder), that `close n` cancels and `close y` closes it, that the `end` phrase is enforced and the process ends, that ended processes are not touched again, that the "no program" case works, that dsize refuses itself and Windows core processes, the in-use error note, and the command families.

## [1.14.6] - 2026-12-07

Two requests from Chokepoint Labs for the list on screen. On 2026-12-07 his Windows test of 1.14.5 passed every line; that sheet also covered 1.14.2, 1.14.3 and 1.14.4.

### Added
- **`sort <size|date|age|name|path|ext|type|files> [asc|desc]`** re-sorts the numbered list on screen. Nothing is read from disk and the command isn't run again.
  - The defaults are biggest first, newest first (`age` = oldest first), A to Z for name, path and extension, folders first for type, and most files first. `asc` or `desc` turns the order round.
  - The rows are numbered again in the new order, so `open 1` is the new first row. The sorted list gets its own view code, and `goto` still brings back the list as it was. After sorting a folder list, `cd 3` or a bare `3` goes into the new number 3.
  - It works on any numbered list: ls, ls files deep, top, find, scour, empty, inactive, media, docs, mem, bin and so on. For `dupes` it sorts whole groups, so copies stay together, and `size` means the space you would get back. `tree` is left as it is, because it shows the folder structure.
  - `limit` also sorts, but it cuts the list and runs the command again. `sort` keeps every row.
- **`lookup <words | "part\of\a path">`** shows only the rows of the list on screen that match (Chokepoint Labs chose "the list on screen" over "the whole scan").
  - Matching ignores case, needs every word, and accepts a piece of a path with `\` or `/`. Quotes keep spaces.
  - **The rows keep their numbers**, so `open 7` or `mem add 3 12` act on exactly what you see.
  - The list itself doesn't change, so another `lookup` searches the whole list again. When nothing matches, it points to `find` (files) and `scour` (folders) for the whole scan.
- Help: a Sort line in plain `help`, a Sort/lookup line in `help adv`, plus `help sort` and `help lookup`.

### Notes
- Tested on Linux with Python 3.11, 3.12 and 3.13: 204 tests pass (4 skipped). The new tests cover sorting by name, size (both directions) and extension; numbers and mem following the new order; the view code; `cd` after sorting a folder list; refusing `tree` and unknown keys; dupes groups sorted whole; and lookup keeping numbers, path pieces, several words, case, no match and the empty command.

## [1.14.5] - 2026-12-07

**Windows test 2026-12-07 (Chokepoint Labs): all lines OK, covering 1.14.2 to 1.14.5.**

Follow-up to Chokepoint Labs' screenshot of `mem add D:\dsize-test\Trip\a.jpg` saying "skipped (not there)". In that run the path handling was correct: no file with that exact name was in Trip. 1.14.5 now says why, and fixes one real path bug found while checking. Like 1.14.4, it carries 1.14.2 to 1.14.4 for one combined Windows test.

### Fixed
- **`\folder` without a drive letter now means the drive you are looking at.** `mem add \trip` on a D: scan used to look on C:, the drive dsize was started from.

### Changed
- **`mem add` says why a path was not found, and what is there instead:**
  - If the folder doesn't exist: "there is no folder D:\x\Trip; D:\x exists".
  - If the folder exists, it lists names that look like the one typed. When the real name is longer, for example `a.jpg.jpg`, it explains that Explorer hides extensions, so a file shown as `a.jpg` can really be `a.jpg.jpg`.
  - Otherwise it lists the first files in that folder.
  - A path with spaces gets the "use quotes" tip only when quotes would have found it.

### Notes
- Tested on Linux with Python 3.11, 3.12 and 3.13: 199 tests pass (4 skipped). The new tests cover the hidden-extension hint, a missing folder, the folder listing, when the quotes tip appears, and adding a file that sits inside a remembered folder. With a file that exists, the single-path add was checked again and works; the cause of the 1.14.1 X could not be reproduced.

## [1.14.4] - 2026-12-07

A fix from Chokepoint Labs' 1.14.1 Windows test. Everything else on that sheet passed; the one X was adding four files by path. This build also carries 1.14.2 and 1.14.3, which still need their Windows test (one combined sheet).

### Fixed
- **`mem add` takes several paths at once.** Before, `mem add D:\x\a.jpg D:\x\b.mp4` read the whole line as one path and said "skipped (not there)". Now each path is added, and numbers and paths can be mixed (`mem add 3, D:\x\a.jpg`). Separate them with spaces or commas, and put a path that has spaces in quotes. A single path with spaces still works without quotes. A path that doesn't exist says "skipped (not found)" and the rest are still added.
- **Empty files can go in mem.** A new text file made in Explorer is 0 bytes, and it used to be refused with "skipped (empty file)". It is now remembered by its path. `mem check` and `mem trace` leave empty files out of the content search, because every empty file has the same content.

### Notes
- Tested on Linux with Python 3.11, 3.12 and 3.13: 195 tests pass (4 skipped). The new tests cover several paths in one add, mixed numbers and paths, a missing path, unquoted and relative paths, and empty files.

## [1.14.3] - 2026-12-07

Chokepoint Labs' request during testing: list every file under a folder at once.

### Added
- **`ls files deep`** lists every file in the current folder and all its sub-folders as one numbered list, read from disk now.
  - Each row has the size, date and path from the current folder (for example `Trip\2024\a.jpg`). The numbers carry the full path, so `open`, `show`, `hash`, `mem add`, `delete`, `move`, `collect` and `keep` all work on them.
  - It sorts by size by default; `name`, `new` and `old` sort the other ways. It shows 50 rows by default; add a number or `all` for more.
  - It works with `limit` (`ls files deep limit t s 20` gives the 20 biggest), `print` and `goto`.
  - System and app files and folders (Windows, Program Files, AppData, node_modules, .exe/.dll and so on) are left out and counted; add `system` to include them. Links are skipped, and Ctrl+C stops a long walk and keeps what was found.
- When `ls files` finds no files because the folder holds only sub-folders, it now suggests `ls files deep`. When it does list files and there are sub-folders too, a "(All sub-folders too: ls files deep)" line follows.

### Changed
- `ls files` itself is unchanged: it still lists only the files directly in this folder. `help ls` and `help adv` mention `deep`.

### Notes
- Tested on Linux with Python 3.11, 3.12 and 3.13: 192 tests pass (4 skipped). The new tests cover the deep list, relative paths, numbers into `mem add`, `name` sorting, `limit`, `system`, the view code, the pointer from plain `ls files`, and that plain `ls files` is unchanged.

## [1.14.2] - 2026-12-06

A quick tweak from Chokepoint Labs, on top of 1.14.1 (which is not yet tested on Windows).

### Changed
- **The scan summary shows percentages (Chokepoint Labs).** The `info` summary, also shown when a scan opens, now gives a share of the drive:
  - The Scanned line gets one, for example `Scanned: 435.4 GB (91% of the drive)`.
  - So does the Unaccounted line, for example `Unaccounted: 677.0 MB (0.1% of the drive)`.
  - Values under 0.1% show as `<0.1%` rather than 0.0%. Under 10% they have one decimal.
  - For a folder scan with no drive total, Unaccounted gives its share of the used space instead.

### Notes
- Tested on Linux with Python 3.11, 3.12 and 3.13: 189 tests pass (4 skipped). The new tests are `pct_text` and the info lines.

## [1.14.1] - 2026-12-06

Chokepoint Labs' review-and-keep workflow: gather files and folders into mem over time, review and label them, then keep the chosen ones in one managed folder, organised into sub-folders, and clear the originals away. Also his request to drop the "TreeSize" wording. Built on 1.14 (not yet tested on Windows); the 1.13.1 colour rule applies to all new text.

### Added
- **Folders in mem.** `mem add` now takes folders too: numbers from any list (folders were left out before), a folder path, or `mem add here`. A folder entry keeps its size, newest date and file count; the mem list shows `folder <n files>` where files show their fingerprint. `mem cd` on a folder goes into it. `mem trace` says "folder in place" or "folder missing". `mem check` and `hash mem` work on the files and say how many folders they left out.
- **Labels in mem.** `mem label <#s> <word>` (one word, e.g. keep, maybe, trip-2024); `mem label 3 -` takes it off. Labels show in the mem list as `@keep`.
  - `mem @keep` shows only items with that label. The numbers stay the mem numbers, so `show 3` still means mem 3.
  - `@label` works wherever mem takes numbers, mixed with numbers: `mem keep @keep`, `collect mem @maybe`, `mem remove @junk`, `delete mem @junk 4`, `mem trace @keep`. `@none` picks the items without a label.
- **`keep`: the one-step tidy-up.** `keep <mem [#s|@label] | #s> [to <folder>] [by <rule> | flat]`, also `mem keep ...`.
  - It copies each item into the folder, reads every copy back and compares SHA-256 (mem files also against their fingerprint from `mem add`). Only then does it send the original to the Recycle Bin.
  - If the same content is already at the destination, it counts as kept and the original goes. A different file with the same name arrives as `name (2)`. Nothing is ever overwritten. If a copy fails, the original stays where it is.
  - The confirmation lists every item with where it will land (`-> Images\a.jpg`). Type `KEEP n` to go ahead. The phrase grows the same way as delete and move: `READ-ONLY`, `EVERYWHERE` (cloud-synced) and `PERMANENTLY` (a drive without a Recycle Bin). Protected folders are refused, and items changed since the scan or since `mem add` are left out.
  - mem then points at the kept copies. Labels and the "came from" place are kept, so `mem trace` still shows the origin.
  - The folder is remembered: next time `keep mem @keep` without `to` goes to the same place.
  - `bin restore` brings an original back. The manifest is `collect_<stamp>.csv` with result `kept`.
  - The move variant is still `collect move mem to <folder>` (typed MOVE phrase, `restore` undoes it). It now uses the same layouts.
- **Sub-folder layout for collect and keep.**
  - The default is now **by source folder**: `D:\Managed\Holiday\a.jpg`. Other rules for one run: `by type` (Images, Videos, Audio, Documents, Archives, Programs, Folders, Other), `by date` (yyyy-mm of the file date), `by year`, `by day`, `by drive`, `by label` (the mem label), `by ext`, `tree` (the full original path) and `flat` (everything side by side, as in 1.13).
  - Your own template: `by {type}/{yyyy}` or `layout "{drive}/{source}"`. Fields: `{source} {type} {yyyy} {mm} {dd} {drive} {label} {ext} {path}`, and `/` makes sub-folders. Names are made safe for Windows.
  - **`layout`** shows or sets the remembered default (`layout type`, `layout {type}/{yyyy}`, `layout flat`, `layout reset`).
  - `mem paste` into the folder you are in stays flat unless you give a layout.
- Help: a Keep line in plain `help`; mem label/@/keep, `keep` and `layout` lines in `help adv`; `help keep`, `help layout`.

### Changed
- **No more "TreeSize" anywhere (Chokepoint Labs).** dsize describes itself as a "disk space auditor" in help, `help adv`, `--help`, the source header, the README and the handover notes. The CHANGELOG history below is left as written.
- `collect ... to <folder>` without `flat` now sorts into sub-folders by source folder (was flat). Add `flat` for the 1.13 behaviour.
- The mem list header counts items and folders ("3 items in memory, ... (1 folder)").

### Notes
- Tested on Linux with Python 3.11, 3.12 and 3.13: 188 tests pass (4 skipped). New tests (TestKeep1141) cover:
  - layout templates and safe names
  - folders in mem (add, list, cd, trace, check, hash)
  - labels, @filters and mixing them with numbers
  - collect by source, type, template and label, and the remembered default
  - `mem paste` staying flat
  - keep: wrong phrase cancels; kept items leave unlabelled ones alone; mem repointed with origin and label kept; a failed copy leaves the original; "already there" counts as kept without a `(2)`; the remembered keep folder
  - `fast` refused for keep
  - CMD_FAMILY entries
  - no TreeSize text left
- Five 1.13 tests now say `flat` explicitly, because by-source is the new default.
- The Recycle Bin step of `keep` uses the same `recycle()` call as `delete`. Linux has no Bin, so the tests use the PERMANENTLY phrase. The Windows test sheet covers the Bin path.

## [1.14] - 2026-12-06

The Recycle Bin viewer Chokepoint Labs asked for on 2026-12-06, plus his two help levels. Built on 1.13.1 (its colour rule applies to everything new). Chokepoint Labs' 1.13 Windows test passed on every line.

### Added
- **`bin`: the Recycle Bin as a numbered list**, newest deleted first. Each row has its size, when it was deleted (date and time), whether it is a file or folder, and the place it was deleted from. "(its folder is gone too)" marks items whose original folder no longer exists.
  - `bin` shows the 50 newest. Variations: `bin all`, `bin 200`, `bin C:` (one drive), and `bin tax 2023` (items whose original path contains those words).
  - The header shows the total size and count.
  - It works with `limit` (`bin limit t s 10` gives the 10 biggest), `goto` and `print`, and uses the usual number colours.
  - dsize reads Windows' own Recycle Bin records (`$Recycle.Bin\<your SID>\$I...` for the record, `$R...` for the data) on every local drive. Both the Windows 10/11 and the Vista/7/8 record formats are read. Only your own Recycle Bin is shown, even when dsize runs as Administrator.
- **`bin restore <#s|all> [to <folder>]`** puts items back where they were deleted from.
  - Nothing is overwritten. If something now has that name, the item comes back as `name (2)`, and the confirmation says so per item.
  - A folder that no longer exists is made again.
  - `to <folder>` restores into another folder instead (protected places refused).
  - It asks `[y/N]`, because nothing is destroyed.
  - `restore 2` typed right after the bin list does the same as `bin restore 2`. The move batches of `restore` are unchanged.
- **`bin delete <#s|all>`** deletes the chosen items for good, with the typed `PERMANENTLY DELETE n` phrase.
- **`bin flush [C:]`** empties the Recycle Bin, on all drives or one.
  - It first shows how many items and how much space each drive holds, and the total. Then it needs the typed `EMPTY BIN n` phrase (n = the number of items).
  - It uses Windows' own empty call. Anything left behind is removed item by item and reported.
- After a restore, delete or flush, the list is cleared so numbers can't point at the wrong items. The scan tree follows: the Recycle Bin shrinks and restored items count in their place.
- `offenders` now points to `bin` / `bin flush` next to the Recycle Bin size.
- Generic commands on the bin list are refused with a pointer to `bin restore` / `bin delete`. This covers `delete`, `move`, `collect`, `open`, `show`, `hash` and a bare number. These commands would otherwise act on a path that no longer exists.

### Changed
- **Two help levels (Chokepoint Labs).** Plain `help` now shows only the everyday commands and controls on 10 short lines: drives, navigate, analyse, clean, open, memory, change, go back and settings. The last line points to `help adv`. **`help adv`** (also `help advanced`, `help all`) shows the complete list with every option, which is what `help` showed before. `help <command>` is unchanged. Both levels follow the 1.13.1 colour rule.

### Notes
- Plain `help` gets a Bin line; `help adv` has the full bin syntax in the Change-family colour.

### Notes
- Tested on Linux with Python 3.11, 3.12 and 3.13: 175 tests pass (4 skipped). The tests build a fake Recycle Bin with real `$I`/`$R` pairs:
  - both record formats
  - newest-first order and the word filter
  - normal delete/open refused on bin rows
  - restore never overwrites (`doc (2).txt`) and re-makes a missing folder
  - restore `to` a folder, and `restore 1` after the bin list
  - `bin delete` and `bin flush` cancel on a wrong phrase and work with the right one
  - `limit` numbers used by `bin restore`
  - both help levels
- Windows-only and on the retest sheet:
  - finding your SID and Recycle Bin folders
  - Windows' empty call
  - Explorer's Recycle Bin agreeing with dsize after restore and flush

## [1.13.1] - 2026-12-06

Chokepoint Labs' request during the 1.13 test: "the helping instruction should follow the color coding accordingly between switches/commands and general explanatory words ... this should be standard application throughout the app". His screenshot of `mem trace` showed the "Next:" line almost all grey, with only the numbers coloured. Built on 1.13.

### Changed
- **One colour rule for all guidance text.** It covers every "Next:" line, usage and error hints ("Use: ...", "Say which: ...", "e.g. ..."), the `help` screen, `help <command>`, `help limit`, the `colours` legend and the start-up tips.
  - Commands and their switches take their **command-family colour**: Look, Clean up, Change files, Tools, Settings. For example, `mem cd` and `show` use the Look colour, `dupes` the Clean colour, `collect` and `delete` the Change colour, `hash` the Tools colour, and `anim off` the Settings colour.
  - A phrase with a word that changes files takes the Change colour as a whole: `mem paste`, `mem move`, `mem delete`, `dupes clean`.
  - Numbers keep the row-number colour. Colours already in a line stay as they are, such as group numbers in the dupes hints and the view-code badge.
  - **Every other word uses one fixed colour, the new `explain` element** (#B4BFCF, 256: 250, 16: 37), readable on black. It can be changed with `colours set explain <colour>` and is in the colour chart.
  - `--plain`, `plain on`, NO_COLOR and piped output still turn all colour off, and the text is unchanged.
  - With `colours families off`, commands are shown in the heading colour.
- **How dsize decides what is a command**, done once in `Theme.hint`, so new commands and new hints follow it automatically:
  - A command word starts a command phrase at the start of a line, after `|`, `or`, `then`, a word ending in `:`, a bracket, or a gap of 2 or more spaces.
  - The phrase runs on across single spaces while the words are switches, numbers, `<placeholders>`, `[options]`, paths or other command words.
  - The phrase ends at an ordinary word, a bracketed remark, or a wide gap. In help, the wide gap is where the description column starts, so "mem move [#s]   move them here" colours only the command.
  - Words in capitals (MOVE, DELETE) are never read as commands.
  - The aliases `same` and `big` are left plain, because they are everyday words.
- Command-family section names in `help` (Navigate, Go back, Settings) now take their family colour too. Their names were followed directly by a colour code, so the lookup missed them.
- The `meta` element is now described as "notes" (file lists, skipped notes, times). Hints use `explain`.

### Added
- `CMD_FAMILY` (command -> family), `HINT_SWITCHES`, `CHANGE_WORDS` and `HINT_STARTERS` in dsize.py. **Dev rule:** a new command gets a `CMD_FAMILY` entry (a test fails if one is missing), and any guidance line is printed through `T.hint(...)`. `help <command>` prints the command's docstring through `T.hint` too.
- dsize-colours.html: the `explain` element with a sample "Next:" line in the family colours.

### Notes
- Tested on Linux with Python 3.11, 3.12 and 3.13: 168 tests pass (4 skipped). New tests:
  - Chokepoint Labs' exact `mem trace` "Next:" line: `mem cd` and `show mem` in Look, `mem paste` in Change, numbers in the row colour, words in explain.
  - Usage lines with placeholders across spaces (`collect <mem [#s] | #s> ...`).
  - `dupes` vs `dupes clean`, `anim on` / `anim off`.
  - Colours already in the text (group numbers) are kept.
  - Families off.
  - Plain output is unchanged.
  - `help`, `help mem`, `help limit` and `mem` are coloured.
  - Every command has a family.

## [1.13] - 2026-12-06

The "gather" release from the 2.0 plan (specs 15 and 16 of the 2026-12-05 addendum) plus Chokepoint Labs' 2026-12-06 requests for a real `mem` basket, `mkdir` and `rename`. Built on 1.12.9. The plan's open questions are still unanswered, so the plan's recommended defaults are used (listed under Notes).

### Added
- **`mem` is a basket.** It was already saved to disk (`%LOCALAPPDATA%\dsize\memory.json`) and kept until cleared; now it can act on its files:
  - `mem paste [#s] [fast|tree]` copies the remembered files into the folder you are in (checked copy, see `collect`).
  - `mem copy [#s] to <folder>` copies them into another folder.
  - `mem move [#s] [to <folder>]` moves them here or there. It uses the typed `MOVE n` phrase, and `restore` undoes it.
  - `mem delete [#s] [--permanent]` deletes the originals with the normal delete screen and typed phrase, then takes them out of mem.
  - `mem trace [#s]` shows, for each file, where it came from, where it is now, when it was added, and whether it is in place, changed or missing. A missing file is looked for by content (size, then SHA-256) in the open scan. If exactly one match is found, mem points there; if several are found, `mem check` lists them.
  - New entries remember the folder they came from (`origin`).
  - mem follows its files: after `move`, `collect move`, `mem move` or `rename`, the entries point at the new place.
- **`mem` as the input of any command:** `hash mem`, `hash mem 2`, `open mem 1`, `show mem 1`, `match mem 1`, `delete mem 3`, `move mem`, `collect mem`, `bridge mem`, `rename mem 2 <new name>`. The numbers are mem's own numbers.
- **`collect <mem [#s] | #s> [to <folder>] [move] [tree] [fast]`** gathers files and folders into one folder.
  - The default is copy. The originals are never changed.
  - The destination is made if it is missing. With no destination given: `<drive>\_dsize_collected\<date_time>`.
  - **Verified copy:** dsize copies with its own loop and hashes the source while reading. It then reads the copy back and compares SHA-256. mem files are also checked against the fingerprint taken when they were added, which catches an original that changed since. A bad or half-written copy is removed and the item marked FAILED.
  - `fast` checks sizes only. Dates and the read-only flag are kept.
  - **Nothing in the destination is overwritten.** A file with the same content already there is skipped as "already there". A different file with the same name arrives as `name (2).ext`. A folder with a taken name arrives as `name (2)`.
  - **Checked before anything is copied:**
    - free space (total + 1%, refused with the shortfall)
    - a FAT32 destination leaves out files over 4 GB, with the reason
    - protected folders and drive roots are refused as a destination
    - a folder can't be collected into itself
    - mem files whose original is gone are left out ("mem trace looks for it")
  - Copy asks a plain `[y/N]`, because nothing is destroyed. `collect move` uses the full move screen with `MOVE n` (plus `READ-ONLY`, `OUT OF THE CLOUD` and the system-file warning, as `move`).
  - Moves on the same drive are a rename. On another drive, the copy is verified first, and the original is removed only after the check passes. Moves are logged in `moves_<stamp>.csv`, so `restore <stamp>` puts them back.
  - `tree` keeps each item's original folder path under the destination; the default is flat.
  - Afterwards: `collect_<stamp>.csv` (source, destination, size, sha256, result), one line per item in actions.log, and a summary such as "8 of 8 collected (7 copied and verified, 1 already there)". Ctrl+C stops after removing the half-written copy.
  - Copies and moves into a folder inside the open scan are counted in the tree straight away (sizes, `top`).
  - `collect` alone lists past batches.
- **`bridge <mem [#s] | #s> [to <folder>] [symlink|hardlink|junction|shortcut]`** makes links in one folder that point at the originals, without using more disk space. The originals are never opened for writing, renamed or deleted.
  - Auto order for files: symbolic link, then hard link (same NTFS drive only), then shortcut (.lnk). For folders: symbolic link, then junction (local NTFS), then shortcut.
  - dsize tests once whether it may make a symbolic link in the destination. That needs Developer Mode or admin. If it can't, it says so and uses the next kind.
  - FAT32/exFAT and network destinations get shortcuts only.
  - Shortcuts are made in one PowerShell `WScript.Shell` call per batch. The paths go in a temporary JSON file, not on the command line.
  - The confirmation lists every item with the kind of link it gets and a count such as "24 links: 20 symbolic links, 3 hard links, 1 shortcut". It asks `[y/N]`.
  - When hard links are in the plan, one line warns that a hard link is the same file, not a pointer.
  - Names that are taken get `name (2)`. Nothing is overwritten.
  - `bridge` alone lists batches and how many links still work.
  - **`unbridge <batch|last>`** removes a batch's links. An entry is removed only if it is still the link dsize made: a symbolic link or junction still pointing at the recorded target, a .lnk file, or a hard link with the recorded file ID. If a hard link's original was deleted since, that link is now the only copy, so it stays.
- **`mkdir <name|path>`** (also `md`) makes a folder in the folder you are in, or at a full path. Missing folders on the way are made too. It refuses names Windows can't use (`< > : " / \ | ? *`, names ending in a space or dot, CON/PRN/AUX/NUL/COM1-9/LPT1-9) and protected places. The new folder appears in the scan tree at once.
- **`rename <#> <new name>`** (also `ren`; `rename mem <#> <new name>`) renames a file or folder from the last list.
  - It shows old -> new and asks `[y/N]`.
  - It refuses names Windows can't use, a name already taken in that folder (nothing is overwritten; a case-only change is allowed), protected items and the scan's own root folder.
  - It warns when a file's extension changes, notes that shortcuts into a renamed folder stop working, and that cloud folders rename in the cloud too.
  - Afterwards the scan tree, the file index (`top`, `find`), the list on screen and mem all use the new name.
- New Dee animations, drawn on the side thread at most 10 times a second:
  - collect: Dee carries items from a pile to the destination bin, and the eyes fill with progress, e.g. `▤▤▤▤▤ (◑‿◑)▤ ───────▶ [▤▤▤░░░░░] 3/8 1.4 GB of 4.2 GB`.
  - bridge: Dee lays one plank per link, e.g. `C:\…  ═╤═╤═╤═(◑‿◑)   D:\Project view 9/24`.
  - Both have ASCII forms. With `anim off` or `--plain` they become one plain progress line with elapsed time and ETA.
  - Every result line starts with Dee's face (or "Done:" / "Warning:" when faces are off) followed by a plain sentence, for screen readers.
- Tab completion: after `collect ... to` / `bridge ... to`, Tab completes folders.
- `help` has a **Gather** section (change-family colour), and `mkdir`/`rename` are on the Change line. The mem basket commands are under Memory.

### Changed
- `delete` and `move` on a symbolic link or junction act on the link only, never on what it points at. The confirmation tags it `[LINK -> target]`.
- `mem del` no longer means `mem remove` (forget). Now `mem delete` deletes the originals, with its typed phrase. To forget, use `mem remove` or `mem clear`.
- Batch names (`moves_`, `collect_`, `bridges_`) get `_2`, `_3`... when two batches start in the same second, so one manifest can't overwrite another.
- `limit` refuses `collect`, `bridge`, `unbridge`, `mkdir` and `rename`, as it does for other change commands.

### Notes
- Plan defaults used, because the plan's 6 questions are still open:
  - collect layout is flat, with `tree` as an option (question 5)
  - bridge falls back to hard links for files when symbolic links aren't allowed, with the one-line warning (question 4)
  - the order is collect + bridge as 1.13, the Recycle Bin viewer as 1.14
- Other defaults chosen here:
  - Copy, link and rename confirmations are `[y/N]` (nothing is destroyed). Moves and deletes keep their typed phrases.
  - `mkdir` doesn't ask first (it only adds an empty folder).
  - A file that is already at the destination with the same content stays where it is in `collect move`.
- **Not done (left for later):** the plan's change to count hard-linked files once per file ID in scans. Reading every file's link count would slow the scan, so a hard link made by bridge is still counted at full size if you scan its folder. The bridge confirmation says so.
- Tested on Linux with Python 3.13: 163 tests pass (4 skipped). 17 are new:
  - Windows name rules and `name (2)` naming
  - The verified copy never overwrites, removes a bad copy, removes a half copy on Ctrl+C, and catches an original that changed since mem add
  - `mem paste` (copy, tree counts, "already there" on a second run)
  - collect: name collision and cancel, a folder from `ls`, a folder into itself refused, `tree` + `fast`, not enough space, FAT32 4 GB limit
  - `mem move` (phrase needed, mem follows, `restore` works)
  - `mem delete` (mem drops it), and `mem trace` finding a moved file by content
  - `hash mem` / `show mem 1`
  - bridge folder symlink + file hard link, `bridge` list, and `unbridge` of both, with the originals untouched
  - `unbridge` leaves a hard link that is now the only copy
  - deleting a link keeps its target
  - `mkdir` (name rules, tree)
  - `rename` of a folder and a file (taken name, cancel, tree, list and mem follow, extension warning)
- Windows-only parts not testable here and on the retest sheet: symbolic link permission (Developer Mode / admin), junctions, .lnk shortcuts via PowerShell, hard-link file IDs, FAT32 detection, cross-drive moves, and delete of a bridge link through the Recycle Bin.

## [1.12.9] - 2026-12-06

Chokepoint Labs' 1.12.8 feedback: "for C:/ and users, program files etc.. the bar color should follow their usage/% colors. for drive, anything + or above 75% must be amber, with anything with equals or above 90% disk space usage should be red (the entire line)". Built on 1.12.8.

### Changed
- **Bars follow their % colour.** In `ls`, a folder over 5% of its parent now has its share, bar and name all in the warning colour (amber), and a folder over 25% has all three in the error colour (red). Before, the bar stayed periwinkle while the % and name were coloured. Folders under 5% keep the periwinkle bar.
- **Drive lines are coloured by how full the drive is, across the whole line.** This applies to the drive picker at start and to `drives`.
  - At 75% full or more, the whole line is amber: number, drive, label, type, sizes, bar, % and saved-scan date.
  - At 90% full or more, the whole line is red.
  - Below 75%, the line keeps the normal number, size, bar and date colours.
  - The rule goes by the % printed on the line (rounded), so a drive that says 75% is amber.
  - Before, only the drive letter and label were coloured, and only above 75% / 90%.
- **The error colour's 16-colour form is now bright red** (91, 5.5:1 on black). Plain red (31) was hard to read on black (3.5:1), and whole red lines need to be readable in the classic console and the Tab-completion prompt.
- `colours` explains both rules in its legend: folders by their share of the folder they are in (5% / 25%), drives by how full they are (75% / 90%). The `warn` and `error` lines say where they are used.
- `colours load`: lines the chart marks `current` now mean "keep dsize's own default". Loading an older chart copy therefore doesn't bring back an old value, such as the dim 16-colour red.

### Notes
- How the two rules fit together: they measure different things and use the same two colours. A folder's colour says how much of the folder above it it takes (5% amber, 25% red). A drive line's colour says how full the disk is (75% amber, 90% red). A drive at 80% full shows an amber line in the drive list, while its biggest folder can be red in `ls`. There is no conflict, because no line shows both.
- dsize-colours.html shows the drive picker lines, the matching bars and the new 16-colour red.
- Tested on Linux with Python 3.11, 3.12 and 3.13: 142 tests pass (4 skipped). New tests:
  - Drive lines at 91%, 89.5% (shown as 90%) and 74.6% (shown as 75%) are one colour from start to end, red, red and amber, with nothing else in between.
  - 74.4% and 30% keep the normal colours with the periwinkle bar.
  - With colour off, nothing is coloured.
  - A folder over 25% in `ls` has its bar in the same red as its %.
  - The error colour's 16-colour form is 91.

## [1.12.8] - 2026-12-06

Chokepoint Labs' colour picks from dsize-colours.html become the defaults, and his request: "lets have colours load option in the app, with preview options". Built on 1.12.7.

### Changed
- **New default colours (Chokepoint Labs' picks)**, with the 256- and 16-colour forms he chose:
  - row numbers violet #C084FC (256:141, 16:37)
  - group numbers hot pink #F472B6 (205, 91)
  - sizes cyan #22D3EE (45, 96)
  - counts lemon #FDE047 (221, 93)
  - dates rose #FDA4AF (217, 37)
  - headings and column titles grey bold #9CA3AF (248, 37), where they were plain bold
  - share bars periwinkle #A5B4FC (147, 37), where they were uncoloured
  - The view-code badge stays white on purple, and the rest are unchanged.
- **Command-family colours in `help`, on by default:**
  - Look #3B78FF: drives, rescan, navigate, tree, analyse, memory, meta, docs, media, open, limit
  - Clean up #16C60C: find, clean
  - Change files #F472B6: change
  - Tools #FB923C: compare, reports, hash, disk
  - Settings #818CF8: colours, settings
  - The `Look` section of help (anim, glyphs, plain ...) is now called `Settings`.
- The 1.12.7 colours stay available as the `classic` palette.

### Added
- **`colours` shows every element:**
  - a sample in its colour, what it colours, its hex, 256 and 16-colour forms, and its contrast on black
  - a `*` on the ones you changed
  - a warning when a colour, or its 16-colour form, is hard to read on black (under 4.5:1)
- **`colours set <element> <#hex|name|default>`**, e.g. `colours set row violet` or `colours set value #22D3EE`:
  - Shows a preview of a few dsize lines now and with the new colour (ls rows, a dupes group, a Next: hint, the prompt badge, the help family names), then asks `Keep it? y/n`.
  - Names are the palette of dsize-colours.html.
  - The 256 and 16-colour forms are worked out with the same maths as the chart.
  - `colours set code <purple|blue|green|red|cyan|yellow|white>` sets the view-code badge.
  - `danger` cannot be changed: delete and move confirmations always stay bold red.
- **`colours families on|off`** turns the help section colours on or off (with preview).
- **`colours preview <default|classic|bright>`** tries a built-in palette and asks before keeping it. `bright` uses only the bright console colours, so it looks the same in every console.
- **`colours load <file>`** reads a palette file and shows a preview before asking:
  - The text that dsize-colours.html copies is accepted as it is: paste it into a .txt file and load it.
  - Lines that are not understood are listed, not silently dropped.
  - A file name without a folder is also looked for in Documents\dsize_reports.
- **`colours save [file]`** writes your colours in the same format, by default to Documents\dsize_reports\dsize-colours.txt, to keep or share.
- **`colours reset`** goes back to the defaults (asks first).
- Kept in settings.json (`colours`), only what differs from the defaults. Bad values in the file are skipped.
- `--plain`, `plain on` and NO_COLOR still turn every colour off. Choices made then are kept for when colour is on.

### Notes
- dsize-colours.html (docs/ and project files) now shows the 1.12.8 colours as "current", with the families on. Its Copy output loads into dsize with `colours load`.
- Tested on Linux with Python 3.11, 3.12 and 3.13: 139 tests pass (4 skipped). New tests:
  - Chokepoint Labs' pasted picks load as "same as the defaults", and the defaults match his values.
  - The 256/16 maths matches the chart.
  - Bars, headings and help families use their colours.
  - `colours set` previews in the new colour and keeps nothing on `n`; `y` saves only the change; hex and names are accepted; unreadable colours warn; bad names and elements are refused; `danger` is refused.
  - Badge colour, and families on/off.
  - `preview classic` with `n`/`y`; save, then load, round trip; reset; a chart file with one change loads as just that change; a missing file is refused.
  - Bad settings values are skipped; with colour off nothing is coloured and the choice is still kept; unknown lines in a file are reported.

## [1.12.7] - 2026-12-06

Chokepoint Labs' report: with `wt on`, double-clicking dsize.cmd or dsize-admin.cmd still opens the classic cmd window, not Windows Terminal. Also Chokepoint Labs' request: better fonts for the classic cmd window, set by dsize for that window only. Built on 1.12.6.

### Fixed
- **Double-click hand-off to Windows Terminal finds wt.exe in more places.** Before, it only searched PATH; when the WindowsApps folder was missing from PATH, or the 0-byte App Execution Alias was not seen by the search, dsize quietly stayed in cmd. Now it looks on PATH, then at the alias in `%LOCALAPPDATA%\Microsoft\WindowsApps\wt.exe` directly, then at the App Paths registry entries. If starting wt.exe fails, it tries again through the Windows shell (ShellExecute), which also resolves aliases and works from an Administrator window. Whatever happens, dsize remembers why this start stayed in cmd.
- This could not be reproduced here (no Windows); `wt test` gives the exact reason on Chokepoint Labs' PC.

### Added
- **`wt test`** prints every check in one block to copy into a message: dsize/Python version, where wt.exe was found (or not), the wt on/off setting and its settings.json path, this window (classic/Windows Terminal), WT_SESSION, conpty host, whether this start was a double-click, the cmd line that started it, how many programs share the console, Administrator, and **why this start stayed here** (or the error from starting wt.exe). When wt.exe is not found it says how to turn on the alias (Settings > Apps > Advanced app settings > App execution aliases) or install Windows Terminal.
- **`wt now`** opens dsize on the current folder in a new Windows Terminal window; this window stays open. A direct way to see whether Windows Terminal starts at all.
- dsize.cmd also passes the cmd line that started it (`DSIZE_CMDLINE`, quotes shown as ') for `wt test`.
- **`console`: font, size and colours of the classic cmd/PowerShell window, for that window only while dsize runs.** Uses the Windows console API (SetCurrentConsoleFontEx, SetConsoleScreenBufferInfoEx colour table). Nothing is written to the registry, the shortcut or Windows settings; quitting dsize or `console reset` puts the old font, size and colours back, and closing the window ends it anyway. Does nothing in Windows Terminal (its own Settings do this) or when output is piped.
  - Presets: `console dark` (high-contrast dark: pure black, brighter colours, Cascadia Mono or Consolas), `console reader` (screen-reader / low-vision friendly: size 24, high contrast), `console campbell` (Windows Terminal's default colours and font in the classic window), `console large` (size 22, same font and colours). A preset applies now and at every start from then on (remembered in dsize's settings.json); `console off` stops that and puts the window back.
  - `console font <name> [size]` and `console size <n>`: this window only, not remembered.
  - `console fonttest [auto]`: switches the window to each fixed-width TrueType font installed on the PC in turn (Cascadia Mono/Code, Consolas, Lucida Console, Courier New, MS Gothic, NSimSun ... then the others Windows lists) and prints Dee's eyes and face, the splash block letters and box lines (`◔ ◑ ◕ ● ○ ‿ ✓ ↻ █▓░ ╔═╗║╚╝ ▸`) in each. Enter = next font, q = stop (`auto` = 1.5 s each). Each line says what Windows' own glyph check found: "draws them all", "missing ◔ ◑ ..." or "the console refused this font". The result lists the fonts that draw everything, the ones with boxes, and the ones the console won't use. dsize makes no claim about a font beyond that check; the sample line on screen is the final word. The font goes back to the old one at the end.
  - Start-up flag `--console dark|reader|campbell|large|off` (also through `DSIZE_OPTIONS`).
  - After a font change dsize decides again whether Dee's round eyes can be drawn (classic console fonts without them get the ASCII eyes, as in 1.10.3).

### Notes
- Tested on Linux with Python 3.11, 3.12 and 3.13 (Windows calls mocked): 135 tests pass (4 skipped). New tests: wt.exe found as an app alias when PATH has none, and on PATH; every hand-off check in order with its reason (not a double-click, --no-wt, WT_SESSION, Windows 11 default terminal, shared console, wt.exe missing with the alias hint, wt off); a failed start is remembered and shown by `wt test`; `wt now` starts Windows Terminal on the current folder; console refuses outside the classic window and saves nothing; `console reader` picks the first installed font, size 24, colours, remembered; `console off` puts the window back; `console font` refuses a font that is not installed, applies one that is without remembering it; `console fonttest` sorts fonts into draws-all / missing / refused and puts the font back, `q` stops early; `--console` refuses an unknown preset.
- The real font and colour changes need a Windows test (windows-retest-1.12.7.md).

## [1.12.6] - 2026-12-06

Chokepoint Labs' request: "we need to have a default protection on identifying dupes or anything similar from sys/app config files, that could break the app... a separate additional switch to include such files required". Built on 1.12.5.

### Changed
- **`dupes`, `similar`, `empty`, `inactive` and `old` leave out system and app files by default**, so they never suggest removing a copy that Windows or a program needs. One shared rule decides for every command (`system_reason`):
  - **Folders**: Windows, Program Files, Program Files (x86), ProgramData, $Recycle.Bin, System Volume Information, Windows.old, Recovery, Boot, $WinREAgent, MSOCache, PerfLogs and other top-level Windows folders; anywhere in the path: AppData, WinSxS, System32, SysWOW64, DriverStore, node_modules, site-packages, __pycache__, .git, .venv and similar developer/package folders; dsize's own folder.
  - **Program folders anywhere**: a folder that holds an .exe next to a .dll (an installed or portable program, such as a game in D:\Games or the portable dsize itself), and everything up to 3 levels below it.
  - **Files by type**: .dll .sys .exe .com .drv .ocx .cpl .scr .efi .ax .tlb .mui .msi .msp .msu .cab .cat .inf .pnf .manifest .config .ini .reg .pol .dat (registry hives such as NTUSER.DAT) .blf .etl .evtx .pyd .so .jar .winmd, plus desktop.ini, Thumbs.db and IconCache.db.
  - On Linux/macOS: /bin, /etc, /usr, /var and the other system folders, and ~/.config, ~/.local, ~/.cache.
- The summary line says what was left out: `(412 system/app files skipped - add  system  to include them)`; `inactive` and `empty` count folders.
- **`system` includes them**: `dupes all system`, `similar all system`, `empty all system`, `inactive 2y system`, `old 2y system` (`apps`, the 1.12 word on `empty`, does the same).
- **Deleting or moving one still needs the usual typed phrase**, and the confirmation now adds a red line: `! SYSTEM/APP FILE: D:\Games\x\core.dll: program or settings file (.dll). Deleting it can break Windows or a program; only go ahead if you know it is not needed.` The line also appears when such a file comes from a list that doesn't filter (top, find, ls files). The phrase itself is unchanged. Windows, Program Files, user profile folders and the other `protected` places stay impossible to delete or move, as before.

### Notes
- Test fix (no change to dsize itself): the 1.12.1 view-code test typed a random code on its own and expected a hint; when the code was all digits (about 1 in 30 runs) it is read as a list number, which is the intended order. The test now skips that check for all-digit codes; `goto 476` works for them as for any code.
- Installers you downloaded (setup.exe, .msi in Downloads) count as program files, so duplicate installers now need `dupes ... system`; that is the safe side of the rule.
- `top`, `find`, `ls`, `ls files`, `scour`, `offenders` and `diff` still show everything (they are for seeing where space goes); `media` and `docs` keep their own `all` switch for program folders.
- Tested on Linux with Python 3.9, 3.11, 3.12 and 3.13: 127 tests pass (4 skipped). New tests: the rule for Windows paths (Windows, Program Files, ProgramData, AppData, Recycle Bin, System Volume Information, .dll, .config, NTUSER.DAT, node_modules) and for ordinary user files; a program folder on disk (exe + dll) covers files below it; dupes leaves out .dll copies and AppData copies with "4 system/app files skipped", `system` brings them back; cleaning a .dll group shows the SYSTEM/APP FILE warning and still needs the phrase; similar reports skipped files; inactive leaves out AppData unless `system`; empty leaves out node_modules unless `system`; old leaves out a .dat file unless `system`.

## [1.12.5] - 2026-12-06

Chokepoint Labs' request: "need common limiter for ANY lists", e.g. `inactive 2y limit t s 15`. Built on 1.12.4.

### Added
- **`limit [t|b] [s|a|d|n|f|p] [number]` works on every list command**, in one shared place (the command line is read before the command runs), not per command:
  - `t` = top (the default), `b` = bottom.
  - Sort key: `s` = size, `a` = age (top = oldest), `d` = date (top = newest), `n` = name (A-Z), `f` = file count, `p` = path. Without a key the list keeps its own order and `t`/`b` take its first or last rows.
  - The number = how many rows; without it every row is kept, re-sorted.
  - Chokepoint Labs' examples: `inactive 2y limit t s 15` (15 biggest), `inactive 2y limit b s 10` (10 smallest), `inactive 2y limit t a 5` (5 untouched longest), `inactive 6m limit b a 10` (10 most recently touched). Also `ls limit 5`, `ls limit b s 3`, `top limit b s 5`, `scour backup limit t f 10`, `empty all limit 20`, `offenders limit t s 5`, `ls files limit t d 10`, `mem limit t d 5`, `find *.iso limit t a 3`, `media video limit t s 10`.
  - The words can be in any order (`limit 15 s t`) and the limit can be anywhere on the line (`inactive limit t s 15 2y`). Long words work too: `top`, `bottom`, `size`, `age`, `date`, `name`, `files`, `path`.
  - The command's own summary line stays; then the picked rows are shown as one numbered list (size, date, file count for folders, full path), numbered 1, 2, 3 ..., and the line under it says what happened: `showing 15 of 212 · top 15 by size (biggest) · 197 left out`. Numbers, `3` on its own, `cd 3`, `open 3`, `delete 1-5`, `print` and `mem add` work on the picked rows; the list gets its own view code and `goto` brings it back (the code remembers the limit).
  - `dupes` keeps groups whole: `dupes all limit t s 3` = the 3 groups that free the most space; `f` = groups with the most copies; `a`/`d` use each group's newest copy.
  - Not cut: `tree` (it is a structure: use `tree levels` / `tree all`, or `ls limit ...`). Refused with a short message: delete, move, restore, goto, print, open, show, hash, match, `mem add/remove/cd`, `dupes keep/clean/move` (they act on a list rather than make one), so the typed delete/move confirmations are unchanged.
  - `help limit` explains it; `help` has a Limit line.

### Notes
- Reading of Chokepoint Labs' letters confirmed against what the lists hold: every list row has a size and a date (newest file for folders), so `s` and `a` work everywhere; `t`/`b` = top/bottom. Extras added: `d` (date, the opposite direction of age, for "newest first"), `n` (name), `f` (file count, for folder lists), `p` (path), a plain `limit 15`. A short form `top 15` was not added because `top` is already a command.
- A search word that is itself `limit` (e.g. `scour limit`) is read as the limit switch.
- Tested on Linux with Python 3.9, 3.11, 3.12 and 3.13: 123 tests pass (4 skipped). New tests: parsing (Chokepoint Labs' four examples, any order, anywhere, plain number, long words, missing parts, help limit is not parsed); inactive top/bottom by size and age with the "showing x of y" line, a bare number goes into the picked folder, goto brings back the limited list; ls (bottom by size, own order), top (top and bottom), scour by name; dupes keeps whole groups and the header still counts every group; a limited mem list's numbers go to the right file's folder; tree, delete, a bare `limit` and a non-list command give clear messages. Checked in a pseudo-terminal: inactive, ls, offenders, ls files, empty, dupes, mem, tree with limit; progress lines still show while the list is held back.

## [1.12.4] - 2026-12-06

Chokepoint Labs' 1.12.2/1.12.3 retest note with a screenshot: "goto code on main lines are too dark for black background, goto code list color and main line color differs". Built on 1.12.3.

### Fixed
- **The view code in the prompt was too dark, and a different colour from the `goto` list.** Why: with Tab completion on Windows, pyreadline3 draws the prompt and only understands the 8 basic colours, so the prompt used basic magenta (Campbell #881798, 2.6:1 on black), while the goto list used the full violet (#C084FC). Even bright magenta in 16 colours is only 3.4:1. View codes are now a **badge: bright white on purple** (`ESC[1;37;45m`), made only of basic codes, so pyreadline3 can draw it and it looks identical in the prompt, the goto list, the goto line and help (about 7:1).
- **File/folder counts are orange instead of pink.** Pink's 16-colour form (basic magenta) was too dark on black; orange is 8:1 or better at every colour level.

### Added
- **`colours`** (also `colors`) shows what each number colour means, with a sample of each; `help` has a Colours line, and README.txt lists the scheme:
  | Number | Colour | Why |
  |---|---|---|
  | list row numbers | sky blue | the numbers you type (`7`, `open 7`, `delete 1-5`); also in the Next: hints and help |
  | group numbers | yellow | dupes/similar groups (`dupes clean 2`), so a group number never looks like a row number |
  | view codes | white on purple badge | `goto ngq`; a badge so it reads on black even in the 16 basic colours the Tab-completion prompt allows |
  | sizes | mint | every size column |
  | file/folder counts | orange | how many files a folder holds |
  | dates | periwinkle | newest file / last changed |
  In `ls` the red (over 25%) or yellow (over 5%) warning stays on the share, bar and name of big folders. Off with `--plain` / `plain on`; NO_COLOR and output to a file are plain too.

### Notes
- Contrast on black checked for every number colour at every colour level: true colour and 256 colours 8:1 to 17:1; 16 colours (Windows Campbell palette) row 12:1, group 18:1, size 6.6:1, count 8:1, date 5.3:1, code badge about 7:1.
- Tested on Linux with Python 3.9, 3.11, 3.12 and 3.13: 118 tests pass (4 skipped). Updated test: the code badge is the same in the prompt and the goto list and uses basic codes only; no number colour uses a 16-colour form that is dark on black; `colours` shows every number colour.

## [1.12.3] - 2026-12-06

Two things Chokepoint Labs found while testing 1.12.2. Built on 1.12.2.

### Added
- **`mem cd <#>`** goes, inside dsize, to the folder that holds remembered file # (Chokepoint Labs: "need option to cd (in app) to the location of mem, now it only show or open externally"). After the `mem` list, `cd 1` or just `1` does the same, and so does `mem 1`. The folder is opened like a path typed at the prompt: inside the current scan it is a cd, in another scan of this session it switches to it, otherwise it offers to scan it. dsize then names the file, and `ls files` lists it. If the file is gone it says so (and still goes to the folder); if the folder is gone it says so and suggests `mem check`.

### Fixed
- **The `mem` list was not the current list.** In Chokepoint Labs' paste, `mem` listed one file, then `show 1` showed `dsize.py` from the list before, and `1` said "the last list is not a folder list". The mem list is now the current numbered list: `open 1`, `show 1`, `hash 1`, `print`, `cd 1` and a bare `1` act on the remembered files, it gets a view code in the prompt, and `goto` brings it back. A "Next:" line under it names these. (`move`/`delete` on it work on the original files, with the usual typed confirmation, as from any file list; `mem remove` only forgets.)

### Notes
- The bigger mem basket (copy, move, collect, trace back) stays planned for 1.13.
- Tested on Linux with Python 3.9, 3.11, 3.12 and 3.13: 118 tests pass (4 skipped). New test: after another list, `mem` becomes the current list with a view code; `open 1` opens the remembered file; `1`, `cd 1` (after `goto` back to the mem view), `mem cd 1` and `mem 1` go to its folder; a wrong number and a deleted folder give clear messages.

## [1.12.2] - 2026-12-06

Chokepoint Labs' three notes from the 1.12.1 Windows test, plus his follow-up asking for number colours across the whole app (every 1.12.1 line was OK, results in `docs/windows-retest-1.12.1-results.md`). Built on 1.12.1.

### Added
- **`xtree`** leaves the tree view and shows the normal size list (`ls`) for the folder you are in; after it `cd`, `up`, `home` and numbers show the size list again. ("there's no apparent way to exit tree view": `ls` did this already, but nothing said so.) The tree's hint line now ends in "xtree leaves the tree (back to the size list)", and `help` and `help tree` name it.

### Changed
- **View codes have their own colour** (violet, bold) in the prompt (`C:\dsize-test [113.6 MB] (ngq) >`), in the `goto` list and in the line goto prints. In Windows Terminal with Tab completion (pyreadline3) the prompt uses the basic magenta, because pyreadline3 only understands the 8 basic colours.
- **Dupes: group numbers and row numbers have different colours**: `Group 2` in yellow, row numbers (and `rows 4-6` in the group header) in sky blue. The guide under the list uses the same colours: it starts with "Numbers: group, row" in those colours, and in `dupes keep 3 (row) | keep group 2 copy 3 | keep new 2-4 (groups)` and `dupes clean [groups]` each number has the colour of what it refers to. `dupes keep` messages colour the group too.
- **Every kind of number has its own colour, everywhere in dsize** (Chokepoint Labs: "distinct color profiles for any numbers should remain throughout the app, unless using --plain"). The scheme is one table in the theme (`Theme.TOKENS`, helpers `T.num`, `T.size`, `T.count`, `T.date`, `T.hint`):
  | Number | Colour | Where |
  |---|---|---|
  | list row numbers | sky blue, bold | ls, tree, ls files, top, old, find, hogs, ticked, media, docs, match, mem, mem check, scour, empty, inactive, offenders, dupes, similar, drives, bench history, delete/move confirmations |
  | group numbers | yellow, bold | dupes `Group 2`, similar `Possible group 2` |
  | view codes | violet, bold | prompt `(ngq)`, goto list, goto line, help |
  | sizes | mint | the size column of every list |
  | file/folder counts | pink | ls, scour, inactive |
  | dates | periwinkle | the date column of every list |
- **Guides use the same colours**: every "Next: open 1 \| show 1 \| delete 1-5" line under a list and the `help` screen show their example list numbers in the row-number colour, so you can see that they mean the numbers in the list. The dupes guide also uses the group colour for group numbers.
- In `ls`, the red/yellow warning colour for folders that take more than 25% / 5% now covers the share, the bar and the name; the number, size, count and date keep their own colours.
- Without colour (`--plain` / `plain on`, and also `NO_COLOR` and piped output, so files and screen readers get clean text) everything is plain text exactly as before, with the same columns. The words ("Group 2", "rows 4-6", "(row)", "(groups)") still say which number is which.

### Notes
- The empty-folder delete stays as it is (typed `DELETE n` phrase like every delete); the question from the 1.12.1 sheet was skipped.
- Tested on Linux with Python 3.9, 3.11, 3.12 and 3.13: 117 tests pass (4 skipped: 3 Windows-only, 1 needs a non-root user). New tests: `xtree` returns to the ls view and stays there after `cd`, the tree hint and `help` name it; the code, group, row, count and date colours differ from each other and from the existing colours; the prompt carries the code colour; `ls` shows row, size, count and date colours; guide lines colour list numbers but not digits inside paths or percentages; `help` colours its numbers; no colour means plain text with the same padding. Checked in a pseudo-terminal with 256 colours (prompt, ls, drives, goto list, dupes and its guide, help) and with `NO_COLOR` (no escape codes at all).
- To check on Windows (`docs/windows-retest-1.12.2.md`): the colours in Windows Terminal and the classic console, and the prompt with Tab completion on.

## [1.12.1] - 2026-12-06

Chokepoint Labs' requests from the 1.12 Windows test (every line of that test was OK, results in `docs/windows-retest-1.12-results.md`): view codes with `goto`, a 3-level tree, more control over which duplicate is kept, and the elapsed time on every progress line. Built on 1.12.

### Added
- **View codes and `goto`** (Chokepoint Labs' request). Every list or view (ls, tree, top, find, scour, empty, inactive, offenders, dupes, ls files, media, docs, diff ...) gets a 3-character code for this run, shown in the prompt:
  ```
  C:\dsize-test [113.6 MB] [mem 1] (f7b) > scour download
  ```
  - Codes use the 31 characters `0123456789abcdefghjkmnpqrtuvwxy` (no i, l, o, s, z), so there are 29,791 of them; a code is never given out twice in one run. Typing `o`, `i`, `l`, `s` or `z` in a code is read as `0`, `1`, `1`, `5`, `2`, and capitals are fine.
  - `goto f7b` goes back to that view: the same scan and folder, the same list on screen, and the same numbers working again (`3`, `open 3`, `show 3`, `delete 3` ...). The prompt shows the same code again.
  - ls and tree views are drawn again from the scan as it is now (they are quick and always right); dupes are shown again with the stars as they were; other lists are shown exactly as they were printed.
  - `goto` on its own lists the 12 most recent codes with the time, the command and the folder (`goto all`: 30).
  - The last 200 views are kept. An older code says it is too old; a code that was never given out says "No view f7b in this run" (codes end when dsize closes). A code typed on its own gets a hint to use `goto`.
  - After a delete, move or rescan, an older view shows a warning that files changed since. Its numbers still point at the same items, and delete/move check each one again as always (anything gone or changed is left out). A folder that no longer exists cannot be entered from an old list; if the view's own folder is gone, goto shows the nearest folder above it instead, with a new code.
  - The prompt has no code right after a delete or move, because the list is cleared then.
- **`dupes keep` choices for many groups** (Chokepoint Labs: "dupes keep old/new ... or dupes keep group 2, for enhanced control"):
  - `dupes keep old` / `dupes keep new`: the oldest / newest copy in every group; `dupes keep old 2-4` (or `groups 2-4`) only in those groups.
  - `dupes keep short` / `dupes keep long`: the copy with the shortest / longest path (short is usually the original, without "- Copy").
  - `dupes keep in D:\Photos` (or any part of a path, e.g. `dupes keep in originals`): in each group, the copy whose path contains it; groups without such a copy keep their star and are named.
  - `dupes keep group 2 copy 3` (or `2.3`): copy 3 of group 2. `dupes keep group 2 row 7`: row 7 as numbered on screen, which must be in group 2. `dupes keep 5`: row 5, as before.
  - Group headers show their rows (`rows 4-6`), and the line under the list says which rule is in use ("kept (the oldest copy)").
- **`tree levels <1-6>`** sets how many levels `tree` shows until you quit (`tree levels 1` = the 1.12 view).

### Changed
- **`tree` shows 3 levels below the folder you are in** (Chokepoint Labs' request), indented with branch lines, and every folder shown is numbered from top to bottom, so a number goes straight into a folder two or three levels down:
  ```
  C:\…\Sam\Downloads\  14.2 GB  3 folders, 412 files
     1  ├─ old\                       8.1 GB
     2  │  ├─ 2023\                   5.0 GB
     3  │  │  ├─ isos                 4.0 GB
     4  │  │  └─ misc\…               1.0 GB
     5  │  └─ 2022                    3.1 GB
     6  ├─ Videos\…                   3.0 GB
        └─ files directly here        2.0 GB
  ```
  Level 1 shows up to 25 folders, level 2 the 5 biggest in each, level 3 the 3 biggest; a line "… 4 more folders" says what was left out, and at most 200 numbered rows are shown (`tree all` shows every folder on the 3 levels). A name ends in `\` when all its subfolders are shown below it and in `\…` when some or all are not. **The tree numbers are no longer the same as `ls`** (they follow the tree from top to bottom). ASCII look: `|--`, `` `-- ``, `|`.
- **Every progress line shows the elapsed time next to the ETA** (Chokepoint Labs' request): scans (`elapsed 01:12 · ETA 03:40`), folder scans and `rescan`/`refresh` (`elapsed 00:04`), `dupes`, `empty`, `mem check`, `match`, `docs`/`meta` reading, `hash` of big files and `bench`. With `anim off` the plain line has it too: `scanning · 4.3 GB · 66,840 files · elapsed 00:12 · C:\Users\...`.
- Delete/move confirmation: an empty folder shows `empty` in the size column instead of `0 B`, and the total line says `1 item` instead of `1 items`. `empty` says `1 empty folder` instead of `1 empty folders`. The typed phrases and the red styling are unchanged.

### Notes
- **"<< no phrase!" next to the empty-folder delete (1.12 sheet, section 4).** The pasted output shows the normal phrase, `Type  DELETE 1  to go ahead`, and the code takes empty folders through exactly the same confirmation as every other delete (same list, same checks, same phrase rules: `DELETE n`, `PERMANENTLY DELETE n` on drives without a Recycle Bin, `READ-ONLY`, `EVERYWHERE`). So it was already consistent. The sheet's wording ("type the phrase") did not say which phrase to expect, and a 0 B folder row looked like nothing would happen; the row now says `empty`. If the note meant that empty folders should not need a typed phrase at all, that is a change to the confirmation rules and was not made without asking.
- Also seen in the 1.12 log: `empty` listed `empty1` with "2 empty subfolders" and no separate `empty2`, which happens when `empty2\inside` was made inside `empty1`. The 1.12.1 sheet repeats the step with exact paths.
- How view codes work: while a command runs, dsize keeps a copy of what it prints (the live progress lines are not kept), so a list can be shown again exactly. Questions such as the delete confirmation talk to the console directly, as before. Memory use is small (at most 200 views, 400 KB of text each at the very most).
- Not in this release (planned for 1.13): mem basket, collect, bridge, rename, mkdir, Recycle Bin view.
- Tested on Linux with Python 3.9, 3.11, 3.12 and 3.13: 115 tests pass (4 skipped: 3 Windows-only, 1 needs a non-root user). New tests: code alphabet and count, codes unique over 3,000 views, codes in the prompt (a non-list command keeps the code), `goto` brings back a `top` list (same rows, same code, `open 1` opens the same file), an ls view (bare numbers go in again) and a tree view, `goto` list, unknown and malformed codes, a code typed alone, the warning after a delete and "no longer exists" on the deleted item, a deleted folder falls back to its parent, dupes stars restored by goto; tree 3 levels (numbering top to bottom, level-4 folder not shown, indentation, `\` vs `\…`, `tree levels 1`); dupes keep old/new/short/long with and without groups, `in <folder>` and no match, `group G copy C`, `G.C`, `group G row R`, out-of-range group and copy, `dupes clean 2` after a keep change keeps the starred copy; `clock()` wording; the anim-off job line with elapsed and ETA. Checked in a pseudo-terminal: prompt codes after ls/cd/rescan/top, `goto` list, the animated and anim-off scan lines with elapsed time, `dupes` progress, and the empty-folder delete confirmation with a typed phrase (input still goes through the console's line editing).
- **Not testable on Linux, to check on Windows** (`docs/windows-retest-1.12.1.md`): the prompt code with pyreadline3 Tab completion, confirmations typed while dsize keeps its copy of the screen, how the deeper tree reads with a screen reader, and the elapsed time on a long C: scan.

## [1.12] - 2026-12-05

The "find and clean" release of the 2.0 plan, plus Chokepoint Labs' requests from the 1.11 test: `rescan` works on the folder you are in, a numbered tree view, `ls files`, empty and inactive folders, and typing a drive or path on its own. Built on 1.11, which passed its Windows test on 2026-12-05.

### Changed
- **`rescan` now rescans the folder you are in, and everything under it** (Chokepoint Labs' request). It updates the totals of every folder above it without reading the rest of the drive, so it is quick after you cleaned up one folder. At the top of the scan it rescans everything, as before.
  - `rescan all` is the old behaviour (the whole scan again). `rescan drive` scans the whole drive the scan is on (for a folder scan such as `C:\dsize-test`, that is `C:\`).
  - `refresh` does the same as `rescan` (the plan's name for it).
  - `diff` keeps comparing with the last full scan: the first refresh after a full scan keeps that scan as the "previous" one. `ext`, `age` and the unreadable count stay as of the full scan (a scan doesn't keep per-file types, so a folder can't be subtracted from them); dsize says so after each refresh.
  - Dee's own "re-sweep" line (Dee visual spec): `↻ share  ░░░░(◑‿◑)░░░░░░░░   64%` with Dee going right to left over ground already cleaned, eyes spinning, held at 99% until done; nothing is drawn for refreshes under 0.3 s. Done line: `↻ (◕‿◕)✓ Downloads refreshed · 14.2 GB → 13.9 GB (-300.0 MB) · 1,234 files · 0.4 s`. With `anim off`: `refreshing Downloads · 45% · 1,234 files`. ASCII: `<~` and `.`.
  - Ctrl+C during a refresh keeps the old figures: "refresh stopped - the old figures for Downloads are kept".
- **`tree` is now the numbered branch view** Chokepoint Labs sketched; the old many-level view is `tree deep [depth] [minGB]`. See Added.
- `old` takes months and years: `old 6m`, `old 18m`, `old 1y`, `old 90d` (a bare number is still years). `old folders 2y` = `inactive 2y`.
- `hogs` shares its checks with `offenders` (no change in what it shows).
- Unknown commands say `Unknown command: x (help lists the commands; ...)` instead of Python's `*** Unknown syntax`.

### Added
- **A drive or folder typed on its own goes there** (fix for Chokepoint Labs' `f:\` → "Unknown syntax"): `f:`, `f:\`, `F:\Photos`, `"D:\My Stuff"` or `\\server\share`. Inside the current scan it acts like `cd`; inside another drive scanned this session it switches to that scan; otherwise it works like `drive <path>` (uses the saved scan if you want, or scans it). A file path says to use `open`/`show`.
- **A list number or `..` on its own**: after `ls`, `tree`, `scour`, `empty` or `inactive`, typing `3` goes into folder 3 and `..` goes up (also `..\..`). After a file list (`top`, `find`...) a bare number says to use `open 3` / `show 3` instead, so it never jumps somewhere unexpected.
- **`tree`**: the folder you are in as one branch, numbered in the same order as `ls`:
  ```
  C:\…\Sam\Downloads\  14.2 GB  3 folders, 412 files
     1  ├─ old_download_reviewbeforedelete\…    8.1 GB
     2  ├─ Videos\…                             3.0 GB
     3  ├─ Setups                               1.1 GB
        └─ files directly here                  2.0 GB
        type a number to go in · .. goes up to Sam · ls for the size list
  ```
  The scan root is named, the levels between it and the parent are one `…` each, the parent and the current folder are named. Folders that have subfolders end in `\…`. Only the current branch is open: a number goes into it (opens that branch), `..` goes up (closes it). While the tree view is on, `cd`, `up`, `home` and numbers show the tree; `ls` switches back to the size list. Up to 25 rows (`tree all` for every one). Each row is one plain line: number, branch mark, name, size, so it reads well with a screen reader; ASCII fallback `|--`, `` `-- ``, `\...`.
- **`ls files [n] [name|new|old]`**: the files directly in the current folder (read from disk now, names only), numbered for `open`, `show`, `hash`, `mem add`, `print`, `move`, `delete`. Online-only cloud files are marked; links are skipped and counted.
- **`scour <words>`** (spec 14): finds folders by name in the whole scan, from the tree in memory (no disk access, about a million folders in under a second). Several words = all must appear; `"old photos"` = exact phrase; `*backup*` / `proj?` wildcards; `exact` = whole name; `in here` / `in 3` / `in D:\Work`; a number of up to 3 digits at the end = how many to show (default 50; a 4-digit number like 2023 is a search word); `by name` / `by path`. The matched part of the name is bold. Results are a folder list: `cd 3`, `3`, `tree 3`, `show 3`, `print`, `move`, `delete`.
- **`empty [here|all|in <#|folder>] [near] [apps]`** (Chokepoint Labs' "blank folders", spec 8): folders with no files at all, including folders that hold only empty folders; the top-most one is listed with "3 empty subfolders". Every candidate is checked on disk first: a folder holding online-only cloud files, links, or anything unreadable is never listed (the scan doesn't count those as files). `near` adds folders holding only `desktop.ini`, `Thumbs.db`, `.DS_Store`, empty files, or less than 4 KB. AppData, ProgramData and Windows are left out unless you add `apps` (apps may expect their empty folders). Protected folders (user folders, system folders) are left out and counted. Clean up with `delete 1-5` / `delete all` (Recycle Bin, typed phrase, usual checks).
- **`inactive <age> [here|all|in <#|folder>] [n]`** (Chokepoint Labs' "inactive folders"): folders where no file changed for that long (`12m`, `18m`, `2y`, `90d`; a bare number is years), top-most ones only, biggest first, using the newest-file date from the scan.
- **`offenders`** (alias `big`, spec 8): one screen with the 10 biggest files, the 10 folders holding the most in their own files, the known space hogs, and the Recycle Bin size (Windows, `SHQueryRecycleBinW`). Numbered for `show`/`open`/`print`/`delete`.
- **`dupes [here|all|in <#|folder>] [min <size>] [n]`** (spec 6): identical files by content: same size, then a quick sample (3 × 64 KB), then full SHA-256, with 4 hashing threads on SSDs and network drives (1 on HDD/USB). Hard links to the same file and online-only files are left out. Groups sorted by space you'd get back. One copy per group is kept, the newest by default, marked `★` (`*` in ASCII). Default: current folder, 1 MB and up (plan default). Ctrl+C stops cleanly.
  - `dupes keep 5` (row 5) or `dupes keep 2.1` (group 2, copy 1) moves the star.
  - `dupes clean [groups]` hands every copy except the starred ones to the normal delete confirmation (Recycle Bin, `DELETE n`); `dupes move [groups] [to <folder>]` to the move confirmation. Just before that, each starred copy is checked again (same size and date); if it changed or is gone, its whole group is left out.
  - `delete all` straight from the dupes list never deletes every copy of a group: the starred one is taken out with a note.
- **`similar [here|all|in <#|folder>] [min <size>]`** (spec 7): files that are probably the same thing under different names: `Report (1).pdf`, `Copy of Report.pdf`, `report - Copy.pdf`, `IMG_2041 (2).jpg`, `clip.mp4.mp4`, `x_final.docx`. Same type, same name once copy marks and counters are taken off, sizes within 5%. Labelled "possible"; nothing is selected; `match <#>` checks whether one is an exact copy.

### Fixed
- `hash 1 <value>` with a value of the wrong length (Chokepoint Labs typed 74 zeros) said "number 0 is outside 1-30". It now says the value has 74 characters and that MD5 has 32, SHA-1 40 and SHA-256 64.
- **`tools/bench_scan.py` no longer says "TOTALS DIFFER - please report" when the folder itself changed.** On Chokepoint Labs' `C:\Users` even two 1-thread runs differed, so programs were writing files during the test (E: and F: gave identical totals). The tool now notices when two runs with the same thread count differ, or when a last control run with the first thread count differs, and says: "The folder changed while the test ran ... That is not a threading problem", naming a few folders that changed. "TOTALS DIFFER ... please report" is kept for the case where the folder stayed the same. New `--selfcheck` builds a 400-folder, 4,000-file test folder that nothing else touches, checks that every thread count gives identical totals, and removes it.

### Notes
- **Thread default unchanged** (local drives 1 thread, network 8). Chokepoint Labs' numbers: NVMe SSD `C:\Users` best with 4 threads at 1.44x (8: 1.42x, 16: 1.39x); Storage Spaces SSD `E:\` 2+ threads about twice as slow (0.5x); USB stick no difference. A 1.44x gain on one drive against a 2x loss on another did not justify a new default; `threads 4` remains one command away.
- Plan questions answered with the plan's recommended defaults, since they were never answered (say if you want different): `dupes` default scope is the current folder with a 1 MB minimum; the keeper is the newest copy (decided 2026-12-01); `empty` leaves out AppData/ProgramData/Windows unless `apps`; `scour` searches the whole scan by default and only folders already scanned (a path outside the scan asks you to scan it first, instead of the plan's live disk walk, to keep 1.12 smaller); `similar` never selects anything.
- `rescan drive` on a scan that is already a whole drive is the same as `rescan all`.
- Chokepoint Labs' sketch used `|___` and `\...`; the tree uses `├─`/`└─` and `\…` in the Unicode look and `|--`, `` `-- ``, `\...` in the ASCII look, with the number first on each line so a screen reader says the number before the name.
- Tested on Linux with Python 3.9, 3.11, 3.12 and 3.13: 110 tests pass (4 skipped: 3 Windows-only, 1 needs a non-root user). New tests: ages (`6m`, `18mo`, `1y`, `90d`) and their wording; a number, `..` and a path on their own (inside the scan, another session scan, a new folder, a missing folder, `f:` / `f:\` / quoted paths read as paths); `ls files` (names, sort, open and hash by number); tree numbering equals ls, `\...` only on folders with subfolders, the header shortens hidden levels and names the parent, numbers and `..` keep the tree view, `ls` switches back, `tree deep`; `rescan` in a subfolder gives exactly the same folder sizes, counts, file index and totals as a fresh full scan, the newest date goes down when the newest file is deleted, diff compares with the full scan and a second refresh doesn't rotate it, Ctrl+C keeps the old figures, `rescan all` / at the top = full rescan, folder gone; scour words/phrase/exact/wildcard/scope/limit/`cd`/bare number; empty (top-most, a folder that got a file after the scan is left out, apps, near, delete one); inactive and `old folders`; offenders; dupes (groups, newest kept, `keep`, `clean` deletes only the others, a changed keeper drops its group, `delete all` from the list keeps the starred copy, hard links aren't copies, min size and scope); similar (name rules, size window); hash with a wrong-length value; bench_scan identical on a static tree and "folder changed" (not "please report") when files appear between runs. Reproduced by hand: bench_scan on a folder another process writes into during the run now reports the change. Checked in a pseudo-terminal: the re-sweep line (right to left, spinning eyes, 99% hold), the anim-off refresh line, the tree in Unicode and ASCII.
- **Not testable on Linux, to check on Windows** (`docs/windows-retest-1.12.md`): `f:\` and other drive letters at the prompt, the Recycle Bin size in `offenders`, `empty`/`dupes clean` sending to the Recycle Bin, how the tree's box-drawing characters and `…` read with a screen reader in Windows Terminal, and dupes speed on a real SSD and HDD.

## [1.11] - 2026-12-05

The "speed" release of the 2.0 plan: threaded scanning with drive-type detection, file hashes, drive details and a disk speed test. Also new from Chokepoint Labs: open a file, or show it in Explorer, from any numbered list. Built on 1.10.3, whose Windows retest had not come back yet; nothing in 1.10.3's look, animation or launcher behaviour was changed.

### Added
- **Threaded scan.** `--threads N` (1 to 64) or `threads N` inside dsize (remembered) reads several folders at once with a stdlib thread pool. `--threads 1` is exactly the 1.10.3 loop. Each folder's tree entry is filled only by the worker that reads it, counters go into one tally per worker and are added up at the end, so results are identical to a one-thread scan (a test compares every folder, count, type/age table and file list for 1, 2, 4, 8 and 16 threads). Ctrl+C stops every worker. Safety re-checks before delete/move stay at one thread.
- **Drive-type detection**, shown in the scan header: `▸ C:\  local disk · SSD (NVMe) · 1 thread · 238.4 GB used`. Windows: `GetDriveTypeW` for network/removable, then `IOCTL_STORAGE_QUERY_PROPERTY` on the volume (seek penalty = HDD or SSD, bus type NVMe/SATA/USB/SD), opened with no access rights so no Administrator is needed. Linux: `/sys/block/*/queue/rotational` and `/proc/mounts`.
- `hash <#s|file> [md5|sha1|sha256|all]`: a file's hash, SHA-256 by default, several algorithms in one read. Files from 64 MB get Dee's progress bar; Ctrl+C stops cleanly. Online-only cloud files are refused (reading them would download them).
- `hash <#|file> <expected>`: checks against a value you have (MD5, SHA-1 or SHA-256, picked by length): `(◕‿◕)✓ matches` or `(◔_◔)! does NOT match` with the expected value shown. With no expected value, dsize looks for `file.sha256` / `.sha1` / `.md5` (and `.sha256sum` etc.) or a `SHA256SUMS` / `MD5SUMS` / `CHECKSUMS` file in the same folder (GNU and BSD formats) and checks against it.
- `diskinfo [folder]`: model, firmware, bus, SSD or HDD, TRIM, file system, volume label, cluster size, logical/physical sector size, space, temperature when Windows reports it, and the thread count a scan would use. Read-only; serial numbers are left out.
- `bench [quick|full]`: disk speed test where you are. Sequential write and read (1 MB blocks), random 4 KB read and write at queue depth 1 (MB/s, IOPS, latency). quick = 256 MB test file (default), full = 1 GB. Dee runs "at speed" (`≡≡≡(◑‿◑)░░░  45%  518 MB/s`), then a small bar chart scaled to the fastest test. Results are saved in `%LOCALAPPDATA%\dsize\bench.json`; `bench history` shows them side by side, fastest per column in green.
  - Safety: writes only a new file `_dsize_bench_<random>.tmp`, created with CREATE_NEW (never replaces anything) and FILE_FLAG_DELETE_ON_CLOSE (Windows removes it even after a crash), also deleted in a `finally` and checked gone; if it can't be removed, dsize says so with the exact path. Asks `Start? [y/N]` naming the size first. Refused in OneDrive/Dropbox/Google Drive/iCloud/Box folders (the file would be uploaded). System folders (Windows, Program Files...) use `<drive>:\_dsize_bench\` instead, which dsize creates and removes. Needs room for the file + 10% + 2 GB. Unbuffered, write-through I/O with page-aligned buffers on Windows so the result is the disk, not memory; where a drive refuses that (some network shares) the result is marked "cached, may read high". Test data is random so compressing drives can't inflate it.
- `tools/bench_scan.py`: times a scan with 1, 2, 4, 8 and 16 threads (each twice) and checks every run gives identical totals. Also in the portable zip: `python\python.exe tools\bench_scan.py C:\Users`.
- `info` says how many threads the scan used.

### Changed
- **`open` and `show` work from any numbered list** (top, old, find, hogs, media, docs, match, mem check, diff, ticked, ls) and with a typed path (`open "D:\x\report.pdf"`).
  - `open <#>`: a file opens in its default app (programs and scripts are still refused, as in 1.3); a folder opens in Explorer, and dsize says "opening folder ... in Explorer".
  - `show <#>`: Explorer opens on the item's folder with the item selected; for a folder dsize says it is selected in the folder above it and that `open <#>` goes inside.
  - An item deleted or moved since the list was made: "item 3 is no longer there: ... (moved or deleted since the list was made)". `show` then opens the folder it was in, if that still exists. A bad number names the list and its length.
  - At most 5 at a time for both.
- `hogs` now numbers its rows, so `show 2` / `open 2` / `print` work on them.
- `help` has new Open, Hash and Disk lines.

### Fixed
- End of input (Ctrl+Z then Enter in a Windows console, or the end of piped commands) now quits instead of printing "Unknown syntax: EOF" forever.

### Notes
- **Thread defaults differ from the plan, on purpose.** The plan proposed SSD 8, HDD 2, network 16. Measured on Linux with `tools/bench_scan.py`: when every folder listing waits on the network (simulated 2 ms per folder), 8 threads were 3.7x faster (21.6 s → 5.9 s on 9,548 folders). But on a local disk whose listings come straight back, 4 or more threads were 3 to 5x *slower* (`/usr`: 0.46 s with 1 thread, 5.8 s with 4), because the workers queue for Python's interpreter lock on every file. So `auto` is: network shares 8 threads, local SSD/HDD/USB 1 thread, until Chokepoint Labs' Windows numbers (retest sheet, section 2) show whether Windows behaves differently. `threads 8` or `--threads 8` tries more on any drive.
- Plan questions answered with the plan's own defaults (say if you want different): bench quick 256 MB by default, full 1 GB on request; test file in the current folder, `<drive>:\_dsize_bench\` for system folders; temperature shown when Windows gives it without Administrator, no SMART health. Random 4 KB tests run at queue depth 1 only (depth 4 needs several handles on the same delete-on-close file; left for later).
- Tested on Linux with Python 3.9, 3.11, 3.12 and 3.13: 82 tests pass (4 skipped: 3 Windows-only, 1 needs a non-root user and passed when run as one). New tests: identical results for 1/2/4/8/16 threads; threaded scan pickles; unreadable folder counted once with threads; Ctrl+C leaves no worker running; thread choice per drive type; scan header names media and threads; Windows device and temperature descriptors parsed from hand-made bytes (serial never shown); hash of several algorithms, expected value match and mismatch, by list number, sibling `.sha256` and `SHA256SUMS`, BSD format, folders and missing files; bench runs and leaves the folder exactly as it was, saves history, needs "y", never replaces an existing file, refuses cloud folders, moves out of system folders, removes the file after Ctrl+C, refuses when space is short; diskinfo; open/show from top, ls and hogs, folder messages, missing items, programs refused, bad numbers; EOF quits. Checked in a pseudo-terminal: Dee at speed during bench, hash progress bar, scan header.
- **Not testable on Linux, to check on Windows** (`docs/windows-retest-1.11.md`): the Windows drive queries (seek penalty, bus, model, TRIM, sectors, temperature), unbuffered/write-through bench I/O with delete-on-close, Explorer `/select`, opening files from an Administrator window, and whether threads speed up scans on Windows SSDs/HDDs.

## [1.10.3] - 2026-12-05

Fixes from Chokepoint Labs' Windows retest of 1.10.2 (2026-12-05), plus two approved to-dos.

### Fixed
- **`anim off` now stops all motion, not only the splash.** In 1.10.2 the no-animation line still drew Dee riding the bar with changing eyes, and the folder-scan spinner still turned. With `anim off` (or `--no-anim` for one run) a scan now shows one plain line of words and numbers, rewritten at most 4 times a second: `scanning  45%  12.0 GB / 98.2 GB  ETA 01:10 · 120,331 files · 2,950/s · C:\Users`. `match`, `mem check` and `docs contains` show `comparing 12/40 (30%)`. The scan still ends with Dee's verdict, for example `(◕‿◕)✓ spotless`. `anim off` is remembered in settings.json; `anim on` (or `anim`) brings Dee back.

### Changed
- **Classic console font without Dee's eyes: ASCII look automatically.** The classic console window (cmd or PowerShell not inside Windows Terminal) cannot borrow characters from other fonts, so with Consolas, Lucida Console or a raster font the eyes `◔◑◕` show as boxes. dsize now asks Windows which font the window uses and whether it has those characters. If not, Dee uses the ASCII look `(o_o)`, and `theme` names the font. Windows Terminal, and classic windows whose font has the characters, keep the Unicode default (Chokepoint Labs' decision of 2026-12-04). An explicit `glyphs unicode` (or `--glyphs unicode`) still wins; dsize then warns that this font may show boxes.
- **Double-click launchers open in Windows Terminal** when it is installed. `dsize.cmd`, `dsize-admin.cmd` and the in-app `admin` command start dsize in a new Windows Terminal window (title "dsize", same start folder, same options, Administrator when asked for), and the classic window closes. Without Windows Terminal, dsize runs in the classic window as before. Typed in an open cmd or PowerShell window, dsize stays in that window. To keep the classic window for double-clicks: `wt off` inside dsize (remembered; `wt on` undoes it), or `--no-wt` / `setx DSIZE_OPTIONS "--no-wt"`.

### Added
- `glyphs auto` (and `--glyphs auto`): forget a remembered `glyphs unicode`/`glyphs ascii` and let dsize choose again.
- `wt [on|off]` command (see above). Plain `wt` says the current setting and which kind of window you are in.
- **`admin` on a standard (non-administrator) account.** dsize now checks the Windows account first. On a standard account it says that Windows will ask for the name and password of an administrator account, and that choosing No keeps dsize running as it is. If Windows does not give permission (No, no password, or a policy that refuses), dsize says: "Windows did not give Administrator permission ... this window keeps running without Administrator rights, and folders it can't read stay counted as unreadable." If Windows starts the new window without Administrator rights anyway (UAC switched off), that window says so at the top.

### Notes
- Chokepoint Labs' question: *what if the user has no administrator rights?* Windows' permission prompt then asks for an administrator's user name and password instead of Yes/No. Someone who knows one can type it, and dsize opens as Administrator under that account. Without one, choose No: nothing changes, the first window keeps running without admin rights, and protected folders (other users' profiles, System Volume Information, parts of Windows) are counted as unreadable in the `(◔_◔)! done ... unreadable` line. Scanning, listing and cleaning your own files work the same.
- Tested on Linux with Python 3.9 and 3.13: 55 tests pass (3 Windows-only skipped). New tests: with animation off the scan line, folder-scan line and job line are identical on every redraw and contain no eyes or bar characters, while the verdict keeps Dee; `--no-anim` works for one run and is not saved; ASCII when a classic console font lacks the eyes, Unicode when the font has them, when the font can't be read, or in Windows Terminal, and `glyphs unicode` wins; the Windows Terminal command line (paths with spaces, `;` escaped, `--no-wt` added so it never bounces twice) and the cases where it is not used; the admin messages for a standard account. Checked in a pseudo-terminal: a real scan with `anim off` saved shows only the plain line and ends with `(◕‿◕)✓ spotless`.
- Not testable on Linux, to check on Windows: the font check (GetCurrentConsoleFontEx + GetGlyphIndicesW), the launchers' double-click detection and the hand-over to Windows Terminal (also elevated), the account-type check, and the screen-reader experience in Windows Terminal. `docs/windows-retest-1.10.3.md` covers these.

## [1.10.2] - 2026-12-04

### Added
- `admin` command: opens dsize again as Administrator on the drive or folder you are looking at (Windows asks for permission through UAC), for a complete scan. It uses the portable `dsize.cmd` when present, otherwise the same Python. The current window stays open. If Windows' permission prompt is cancelled, dsize says so and nothing changes. In an Administrator window it says it already is one.
- The start-up tip and the "unreadable" hint after a scan now point to `admin`.

### Notes
- Requested by Chokepoint Labs during the 1.10 Windows test (2026-12-04). That test ran 1.10, not 1.10.1: Tab completion failing there is expected, because 1.10 switched Tab off when a screen reader was detected (`drive` + Tab only looked right because a bare `drive` lists the drives). 1.10.1 turned Tab on; it is still to be confirmed on Windows.
- Tested on Linux with Python 3.9 and 3.13: 49 tests pass (3 Windows-only skipped). New test: the admin command line keeps paths with spaces together, the command reports success/already-elevated, and it refuses on non-Windows. The UAC prompt itself is untested until the Windows retest.

## [1.10.1] - 2026-12-04

Fixes from the first Windows test of 1.10 (Chokepoint Labs, 2026-12-04): no animation showed at all.

### Changed
- **Animation is on by default, also when a screen reader is running.** 1.10 turned animation, the splash, Dee's faces and Tab completion off whenever Windows reported a screen reader, so on Chokepoint Labs' PC nothing moved. They now stay on, as he asked; `--plain` or `--no-anim` still turn them off.
- **Unicode is the default look in every console**, including the classic one (Chokepoint Labs' console shows ◔◑◕ fine). So the full look from `--fancy --glyphs unicode` is now what you get with no options.
- New in-app switches, **remembered between sessions** in `%LOCALAPPDATA%\dsize\settings.json`:
  - `anim on`, `anim off`, or just `anim` to flip it. With animation off, progress is one plain line and results still end with Dee's verdict.
  - `glyphs unicode` / `glyphs ascii` to switch Dee's look without restarting.
  - `plain on` / `plain off` (or `plain` to flip): no colour, no animation, ASCII, results start with "Done:". `plain off` brings back your remembered look.
  - Options typed on the command line win over the remembered ones for that run.
- New start options `--anim` / `--no-anim`. `--fancy` from 1.10 still works and means `--anim`.
- The splash also plays with the ASCII look.

### Fixed
- **Windows Terminal was taken for the classic console** when Windows 11 opens cmd or PowerShell in Windows Terminal as the default terminal (the tab title shows `C:\Windows\System32\cmd.exe`). That window has no `WT_SESSION` variable, so 1.10 chose 256 colours and ASCII Dee. dsize now also checks the console window itself (Windows Terminal's hidden `PseudoConsoleWindow`) and uses 24-bit colour and the round eyes there.

### Notes
- Tested on Linux with Python 3.9 and 3.13: 48 tests pass (3 Windows-only skipped). Changed test: a screen reader keeps motion on. New tests: `anim off/on`, `glyphs ascii`, `anim on` refused when output is piped; Unicode by default in a classic console; settings remembered; `plain on/off` restores the remembered look. Checked in a pseudo-terminal: the ASCII splash, `anim off` / `rescan` / `anim` / `glyphs` / `plain on` / `plain off` in one session, and the saved look on the next start.
- Not yet run on Windows: the Windows Terminal detection. `docs/windows-retest-1.10.2.md` covers it.

## [1.10] - 2026-12-02

The look-and-feel release (step 1.10 of the 2.0 plan). No change to scanning results or to the safety rules.

### Added
- **One central theme.** A `Theme` section in dsize.py owns every colour, glyph, the progress bar and the done/warn/error marks. At start-up it checks once:
  - colour: 24-bit (Windows Terminal, VS Code), 256 colours (other consoles that accept colour codes), or none (piped, `NO_COLOR`, `--plain`, or a console that refuses colour codes);
  - glyphs: Unicode in Windows Terminal, ASCII in the classic console (its fonts show boxes for ◔◑◕). `--glyphs unicode|ascii` overrides;
  - animation: on in an interactive console, off when piped, with `NO_COLOR`, `--plain`, or while a Windows screen reader is running.
- **Dee**, dsize's robot vacuum (an original character). Dee cleans the scan bar from dark `█` to light `░` (brand teal-to-blue gradient), and its pie-chart eyes `○◔◑◕●` fill as the scan progresses. Finished scans end with Dee's verdict:
  - `(◕‿◕)✓ spotless · 238.4 GB in 1,284,551 files · 41 s`
  - `(◔_◔)! done · ... · 1,204 unreadable` (and, when not elevated, a hint to use dsize-admin.cmd)
  - `(x_x)⚡ can't read E:\ · no access, or the drive isn't ready`
  - Ctrl+C: `(◔_◔)! scan stopped - nothing was saved`
  - ASCII look: `(o_o)` with eyes `. o O @`, done `(^_^) ok`, warn `(o_o)!`, error `(x_x)!!`.
- Folder scans (no known total) show Dee "thinking" with spinning eyes. `match`, `mem check`, `docs contains` and metadata filters (`with ...`) show the same live line with a count.
- Scan header: `▸ C:\  local disk · 238.4 GB used  (read-only, Ctrl+C to stop)`.
- **Start-up splash**: the block-letter DSIZE poster in the brand gradient. Dee drives through the middle row and reveals the letters (about 0.9 s), parks with `(◕‿◕)✓`, then `disk audit · v1.10 · Chokepoint Labs`. Any key skips it. Narrow windows, ASCII mode and screen readers get a one-line version; piped output gets plain text.
- **Tab completion** (portable zip): command names, folder names in `cd` (names with spaces work), full paths, and drive letters in `drive`. It needs `pyreadline3`, which the portable zip now carries (BSD licence, in `python\Lib\site-packages`). dsize.py stays stdlib-only; without pyreadline3 there is simply no Tab.
- Options: `--plain`, `--no-splash`, `--glyphs unicode|ascii`, `--fancy` (animate even with a screen reader), `--tab` / `--no-tab`, `--theme-test` (shows the detected colour, glyphs, animation, every Dee face and a short demo). Inside dsize: `theme`.
- `DSIZE_OPTIONS` environment variable keeps options for double-click starts, for example `setx DSIZE_OPTIONS "--plain"`.

### Changed
- The live line is drawn by a background thread at most 10 times a second, so drawing never slows the scan. Without animation it is still one line rewritten at most 4 times a second, as in 1.9. Piped output no longer contains progress lines at all.
- Warnings are amber, done lines green, errors light red, and paths/hints grey (was dim text, which the classic console doesn't show).
- `ls` and drive-list bars use `#` and `-` in ASCII mode.

### Unchanged on purpose
- Delete/move/restore confirmations: no Dee, no motion, no gradient. Their warnings and the "Type ... to go ahead" line are now always plain bold red at every colour level.

### Screen readers
- (Reverted in 1.10.1: animation now stays on.) When Windows reports a screen reader (Narrator, NVDA, JAWS), dsize keeps colour but turns off animation, the splash, Dee's faces (result lines start with "Done:", "Warning:", "Error:") and Tab completion, because live redraws and pyreadline3's own line editing are noisy or unreadable with a screen reader. `--fancy` and `--tab` turn them back on.

### Fixed
- A folder that failed half-way through listing (seen on Linux in `/proc`; possible on a network drive that drops) ended the whole scan with a traceback. It now counts as one unreadable item.

### Notes
- Tested on Linux with Python 3.9, 3.11, 3.12 and 3.13: 46 tests pass (3 Windows-only tests skipped). 12 new tests: plain/piped/NO_COLOR/screen-reader detection, face and bar widths, confirmations stay bold red at every colour level, splash frames fit 80 columns, the live line is silent when piped, scans still pickle, a listing error mid-folder, and Tab completion of names with spaces and paths.
- Checked by hand in a pseudo-terminal (24-bit colour): splash frames, drive scan with Dee on the bar, folder scan spinner, Ctrl+C during a scan (cursor comes back), `--theme-test`, and Tab completion with GNU readline.
- Not yet run on Windows: VT/colour detection in Windows Terminal and the classic console, screen-reader detection, the any-key skip, and pyreadline3 Tab completion. `docs/windows-test-1.10.md` covers these.
- pyreadline3 draws the prompt itself and only knows the 8 basic colours, so with Tab on, the prompt uses basic cyan/green.
- Not in this release (planned later): threaded scan and drive-type detection (1.11), `refresh` (1.12), `bench` (1.11).

## [1.9.1] - 2026-12-01

Fixes from the first Windows test of 1.9 (run by Chokepoint Labs on 2026-12-01). No new features.

### Fixed
- **Read-only files were deleted on a plain `DELETE 1` with no notice.** A read-only file, or a folder holding read-only files, now gets a red `READ-ONLY` warning, is tagged `[READ-ONLY]` in the list, and the phrase must include `READ-ONLY` (`DELETE 1 READ-ONLY`, `PERMANENTLY DELETE 1 READ-ONLY`, `... READ-ONLY EVERYWHERE`). Typing the old phrase cancels. `move` asks for `MOVE n READ-ONLY` the same way.
- Moving a read-only file to another drive copied it but then failed to remove the original. dsize now finishes the move once the copy is complete, and says so if it can't.
- **PDF search found nothing in most PDFs.** 1.7 to 1.9 only read plain-text strings in simply compressed pages, which misses almost every real PDF (Word, browsers, Acrobat, LibreOffice, scanners all write it differently). A new stdlib-only PDF reader now handles:
  - fonts with a character map (`ToUnicode`), including the 2-byte fonts used by Word and browsers, and fonts with standard or custom encodings;
  - all common compression (Flate, ASCII85, ASCIIHex, LZW, RunLength), object streams, incremental saves and form XObjects;
  - protected PDFs that open without a password (RC4, AES-128 and AES-256), which are common for bank and utility statements.
  - Words split across text runs ("Tues day") still match.
- PDFs that can't be searched are now named under the results with the reason, instead of being silently skipped: scanned (only page images, no text layer), password-protected, fonts without a character map, or damaged. Up to 15 are listed by name, more are counted by reason.
- `dsize --version` was reported as not working. It works from Command Prompt; the likely cause is PowerShell, which only runs `.\dsize --version` from the current folder. The README now says so, and `version` also works inside dsize and at the drive prompt (also if you type `dsize --version` there). It also shows the Python version and which copy of dsize.py is running.

### Notes
- Tested on Linux with Python 3.11, 3.12 and 3.13: 34 tests pass (3 Windows-only tests skipped). New tests: read-only delete/move phrases, PDF fixtures in `tests/fixtures/pdf` (reportlab, Chromium, pypdf RC4/AES-128/AES-256/password, object stream, scanned, fonts without map), AES known-answer vectors, and a fuzz test with damaged PDFs.
- Still not searchable (needs OCR or a password, not possible with stdlib only): scanned PDFs and PDFs that need a password to open.
- `docs/windows-retest-1.9.1.md`: a short Windows retest for these fixes.
- **Confirmed on Windows by Chokepoint Labs on 2026-12-02**: version (Command Prompt and inside dsize), folder path at the drive prompt, PDF word search on his PDFs, and every read-only delete/move check passed. The PowerShell check was typed as `\dsize`/`/dsize` instead of `.\dsize` (PowerShell's rule, not a dsize bug); the README now spells out the dot. Not tested (no sample file): the list of unsearchable PDFs. Results: `docs/windows-test-1.9.1-results.md`.
- Multi-threaded scanning (asked for in the same test) is planned for 1.11, not this release.

## [1.9] - 2026-11-29

A safety and testing release with no new search features, from the 2026-11-29 review.

### Fixed
- Items loaded with `ticked` skipped the "changed since the scan" check, so a file edited after the scan could still be deleted or moved. `print` now saves each item's scan date in the .csv, and `ticked` items are checked like any other list.
  - Checklists made by 1.8 or older have no dates. `ticked` refuses them and asks you to print the list again.
- Folders (from `ls`, `diff` or `ticked`) were never checked for changes. Before a delete or move, dsize now measures each selected folder again. A folder is left out if a file inside was added, removed or changed since the scan. The confirmation shows the folder's size now, not the size at the scan.
- `delete --permanent` stopped at the first read-only file and left a half-deleted folder. Read-only files and folders are now deleted too. If a folder still can't be fully removed, dsize says it was partly deleted.

### Added
- Cloud-synced folders: deleting inside OneDrive, Dropbox, Google Drive, iCloud Drive or Box also deletes from the cloud and every synced device. dsize now shows a red warning and the phrase ends in `EVERYWHERE` (`DELETE 3 EVERYWHERE`). Moving out of them needs `MOVE 3 OUT OF THE CLOUD`. A folder holding online-only files says how much is stored only in the cloud.
  - Detected from OneDrive's settings, Dropbox's `info.json`, the Google Drive volume label, folder names (`OneDrive*`, `Dropbox`, `Google Drive`, `iCloudDrive`...) and Windows cloud-file attributes.
- USB sticks, memory cards and network drives have no Recycle Bin. `delete` now says so for each item there, deletes those items permanently, and needs `PERMANENTLY DELETE n` instead of `DELETE n`.
- Confirmations start with the list the numbers came from (`From the list: top 30 in C:\Users\...`).
- `dsize --version`.
- Automated tests: `tests/test_dsize.py` (stdlib `unittest`, 24 tests). Run with `python -m unittest discover -s tests -v`.
- GitHub Actions workflow (`.github/workflows/tests.yml`): runs the tests on Windows and Linux with Python 3.9 and 3.11, builds the portable zip on Windows and smoke-tests it.
- `docs/windows-test-checklist.md`: the manual Windows checks for 1.4 to 1.9.

### Notes
- Requested by the user after the 2026-11-29 review (safety gaps S1 to S5 and S9).
- Tested on Linux with Python 3.9, 3.11 and 3.12: all 24 tests pass (2 Windows-only tests skipped). A manual session checked a changed folder being left out and a OneDrive folder needing the `EVERYWHERE` phrase. Not yet run on Windows: Recycle Bin, drive-type detection, OneDrive registry lookup and cloud attributes.

## [1.8] - 2026-11-27

### Added
- `meta <#s>` shows a file's metadata: size and disk dates, plus whatever the file carries:
  - **Photos.**
    - JPEG and TIFF/camera RAW (EXIF): camera, lens, date taken, pixel size, ISO, exposure, aperture, focal length, GPS, author, software.
    - PNG: size, plus title/author/description text chunks and EXIF.
    - WebP/GIF/BMP: pixel size. WebP and HEIC: EXIF when found near the start of the file.
  - **Music.**
    - MP3 (ID3v2.2-2.4 and ID3v1): title, artist, album, album artist, year, genre, track, comment, plus length, bitrate, sample rate and channels.
    - FLAC and Ogg/Opus: tags and exact length.
    - WAV: length and INFO tags.
    - M4A: iTunes tags and length.
  - **Video.**
    - MP4/MOV/M4V/3GP: length, width x height, title/artist tags, and recording date.
    - iPhone videos also give camera, date and GPS.
    - MKV/WebM: length, width x height, title, date.
    - AVI: length, width x height.
  - **Documents.**
    - Word/Excel/PowerPoint 2007+: title, subject, author, last saved by, company, keywords, created/modified, pages, words, slides, application.
    - OpenDocument: title, author, dates, pages, words.
    - PDF: title, author, subject, keywords, creator/producer, created/modified (Info dictionary or XMP), page count.
    - EPUB: title, author, publisher, language, date.
    - RTF: title, author, company, created.
    - Text: lines and words.
- Metadata search in `media` and `docs` with `with ...`. All conditions must match.
  - `field=value` means the field contains the value. Other operators: `!=`, `>`, `<`, `>=`, `<=`.
  - A bare word or `"phrase"` searches every field.
  - Aliases: author, artist, camera (make/model), date, year, duration (minutes, length), app, tags.
  - Durations can be written as `90s`, `10m`, `1h` or `1:30:00`.
  - Examples: `media photos with camera=canon year=2019`, `media music with artist="pink floyd"`, `media video with duration>10m width>=1920`, `docs with author=chokepoint pages>10`, `docs pdf with title=invoice`.
- `details` in `media`/`docs` shows a one-line metadata summary under each file. It is shown automatically when `with` is used.
- Metadata is cached in `%LOCALAPPDATA%\dsize\meta_cache.pkl` (keyed by path, size and modified time), so repeated searches are fast.

### Notes
- Stdlib only. Formats not listed (WMV/WMA/ASF, MPEG-TS/VOB, old binary .doc/.xls/.ppt properties, HEIC pixel size) show disk size and dates only.
- Requested by the user.
- Tested on Linux with generated files of every format listed, every filter operator and alias, and 3,300 fuzzed or truncated files (no crashes or hangs). Not yet run on real camera, music or video files from Windows.

## [1.7] - 2026-11-27

### Added
- `docs [pdf|word|excel|ppt|text] [n] [size] [name] [Ny] [new|old|name] [all] [contains <keywords>]` lists documents under the current folder, with the same filters as `media`. Totals are shown for each type.
  - Types covered:
    - pdf: .pdf
    - word: .doc .docx .docm .dot(x) .rtf .odt .wpd .pages
    - excel: .xls .xlsx .xlsm .xlsb .xlt(x) .csv .ods .numbers
    - ppt: .ppt .pptx .pptm .pps(x) .pot(x) .odp .key
    - text: .txt .md .rst .tex .epub
  - A plain word or `*pattern*` filters by file name (`docs invoice`, `docs *2023*.pdf`).
  - `contains <keywords>` searches inside the files. It is case-insensitive, every word must appear, and quotes match an exact phrase (`docs word contains "annual report"`). Each hit shows a snippet of the surrounding text. Ctrl+C stops the search and keeps the partial results. Files that couldn't be read are counted by reason (password-protected/damaged, PDF without readable text, too big, unreadable).
  - How well inside-search works by format:
    - Fully read: Word/Excel/PowerPoint 2007+ (.docx/.xlsx/.pptx and macro versions, including headers, footers, comments and slide notes), OpenDocument, EPUB, plain text (UTF-8/UTF-16/ANSI), RTF.
    - Mostly read: old binary .doc/.xls/.ppt (raw 8-bit and UTF-16 text runs).
    - Best effort: PDF (text strings from content streams). Scanned PDFs and PDFs with embedded-font encodings have no searchable text.
- The scan indexes every non-empty document regardless of size. Scans from 1.6 need `rescan`.

### Changed
- `match` and `mem check` also use the document index when looking for same-size files.
- `docs` results work with `open`, `show`, `print`, `mem add`, `move` and `delete`. An empty search keeps the previous list.

### Notes
- Requested by the user.
- Tested on Linux with generated samples of every format, including a Word file whose words were split across XML runs, a UTF-16 text file, a damaged .docx and a PDF with no text. Not yet tested on real-world Windows files.

## [1.6] - 2026-11-27

### Added
- Multi-level `cd`: `cd 1,1,3` goes into folder #1, then #1 inside it, then #3 inside that, and prints the route (`Users > me > Videos`). You can use commas or spaces, and `..` works as a step (`cd ..,2`).
  - The first number refers to the list on screen (`ls` or `diff`). Each later number uses `ls` numbering (biggest first) at that level.
  - If a step doesn't exist, dsize stops at the last valid folder and says which step failed and why (for example `Step 3 (#5): ... has only 2 subfolders`).
  - Folders whose names look like this (`1,2` or `2 1`) are still entered by name first, so existing `cd` uses still work.
- `up [n]` goes up several levels at once (`up 2`).

### Notes
- Requested by the user.
- Tested on Linux sample folders: dives 3 and 4 levels deep, failures at the first and later steps, `..` steps, spaces after commas, and folders named `1,2` and `2 1`.

## [1.5] - 2026-11-27

### Added
- A file memory, kept in `%LOCALAPPDATA%\dsize\memory.json`. It survives restarts and drive switches.
  - `mem add <#s|all|path>` remembers files from any list (`mem add 1 3 5-7`) or by path. Each file gets a SHA-256 fingerprint when it is added.
  - `mem` shows what's in memory: size, date, fingerprint and path. It flags any original that has since been moved or deleted.
  - `mem check [in <#|folder|here|all>]` searches for copies of all remembered files at once. By default it searches the folder you're in. Results are grouped by remembered file and numbered as one list for `show`, `open`, `print`, `move` and `delete`. The remembered originals are never in that list.
  - `mem remove <#s>` and `mem clear` forget some or all of the files.
  - Because the fingerprints are stored, copies are still found after the original is moved, renamed or deleted.
- The prompt shows `[mem N]` while files are in memory.

### Changed
- `match` and `mem check` share one comparison engine. Every candidate is compared once, whatever the number of targets (same size, then a sample hash, then a full SHA-256).
- `match` now tells you to use `mem` when several files are given.

### Notes
- Requested by the user before testing 1.4 on Windows.
- Tested on Linux sample folders: several files of mixed sizes, hard-link exclusion, scopes (`here`, a folder name, `all`), duplicates rejected on add, memory kept across restarts, and the original moved away after it was added.

## [1.4] - 2026-11-27

### Added
- `match <#|file> [in <#|folder|here|all>]` (alias `same`) finds exact copies of one file by content, whatever their names. You pick the source from the last list (`top`, `find`, `media`...) or give a path. You can search the whole scan (the default), the current folder (`in here`), a folder number from `ls`, or any folder path.
  - Only files of exactly the same size are compared. A quick sample hash (start, middle and end) goes first, then a full SHA-256 confirms each copy.
  - Files of `--min` size or larger are found through the scan index, which is instant. Smaller files are found by walking the chosen folder on disk.
  - Hard links to the same file are left out, and the source is never in the results list.
  - The copies found become the list for `show`, `open`, `print`, `move` and `delete`. If nothing matches, the previous list stays usable.
- `home` (and `cd home` / `cd top`) jumps back to the root of the current scan. `cd /` and `cd ~` already did this.

### Fixed
- `open` and `play` did nothing for photos (.png and others) when dsize ran as Administrator. Windows won't start Store apps (Photos, Media Player) from an elevated window. Files are now handed to Explorer, which opens them as the signed-in user. The same fix covers `open` (folder) and the checklist that `print` opens.
- `match`/`open` errors now suggest `show` when no app is set for a file type.

### Notes
- Reported by the user after testing 1.3 on Windows.
- Tested on Linux sample folders: identical big and small files, a same-size file with 1 byte changed, a hard link, renamed copies, and subfolder scopes. The Explorer hand-off has not been tested on Windows yet.

## [1.3] - 2026-11-27

### Added
- `media [video|audio|image] [n] [size] [*name*] [Ny] [new|old|name] [all]`: lists multimedia files under the current folder, biggest first, with totals for each type. Filters cover type, minimum size, name pattern, age and sort order. Program Files, Windows, ProgramData and AppData are hidden unless `all` is given.
- The scan indexes video, audio and image files from 100 KB up (other files are still indexed from `--min`, 10 MB by default).
- `play <#s|all>`: opens one file in its default app. Several audio or video files are played as a playlist (`%LOCALAPPDATA%\dsize\playlist.m3u8`).
- `open <#>`: opens a listed item with its default app (at most 5 at once). It refuses programs, scripts and shortcuts. `open` with no number still opens the current folder.
- `show <#>`: opens Explorer with the file selected.

### Changed
- `delete` and `move` also remove handled items from the media index.

### Notes
- Scans saved by 1.2 have no media index. `media` asks you to `rescan`.
- Tested on Linux sample folders. Playback on Windows has not been tested yet.

## [1.2] - 2026-11-26

### Added
- When started without a path (for example by double-clicking `dsize.cmd`), dsize lists every connected drive with its label, type, size, used and free space, and date of the last saved scan. You pick drives by number, by letter, with `all`, or by typing a folder path. dsize offers to reuse saved scans.
- Several paths on the command line (`dsize C:\ E:\`) are all scanned.
- Browser commands `drives`, `drive <#|letter|path> [--rescan]` and `rescan`.

### Changed
- `dsize.cmd` no longer defaults to `C:\`. Without arguments it shows the drive list.
- Empty card readers and DVD drives show as "not ready" without Windows error pop-ups.

### Notes
- Confirmed working on Windows by the user (2026-11-27).

## [1.1] - 2026-11-26

### Added
- `delete <#s|all> [--permanent]` (Recycle Bin by default), `move <#s|all> [to <folder>]` (default `<drive>:\_dsize_moved\<date_time>\`, keeps the folder structure), and `restore [batch]` to undo moves.
  - Safety checks before any change:
    - The full list and total are shown, and you must type the exact phrase (`DELETE 3`, `PERMANENTLY DELETE 3`, `MOVE 3`, `RESTORE 3`).
    - Protected locations are refused: drive roots, Windows, Program Files, ProgramData\Microsoft, user profile folders, system files and dsize's own folder.
    - Files changed since the scan are skipped.
    - The list is cleared after each action, so the numbers can't point at the wrong items.
  - Every action is logged to `%LOCALAPPDATA%\dsize\actions.log`.
- `diff [n]` compares with the previous scan of the same path. The previous scan is kept automatically.
- `ticked [file]` loads the items marked `[x]` in a `print` checklist.
- Portable Windows package: dsize with its own Python 3.11.9, plus `dsize.cmd` and `dsize-admin.cmd` launchers.

### Fixed (Windows)
- OneDrive Files-On-Demand, dedup and CompactOS files were skipped as "links". Now only symlinks and junctions are skipped, and online-only cloud files are reported separately.
- Files dated before 1970 or after 3000 crashed `top`, `old`, `find`, `print` and `export`.
- Any bad argument or locked file ended the whole session.
- `export` wrote into `C:\Windows\System32` when run from an Administrator terminal. It now writes to `Documents\dsize_reports`.
- WinSxS files hard-linked into System32 were counted twice.
- Compressed and sparse files were counted at their logical size, not their size on disk.
- Paths over 260 characters could not be read.
- `"D:\My Stuff\"` arrived as `D:\My Stuff"`, and `D:` scanned the current folder instead of the drive.
- Reports went to `~\Documents` even when OneDrive had moved Documents.
- `hogs` was case-sensitive. `cd` didn't accept full paths. The ETA wrapped after 60 minutes. Piped output crashed on bar characters. `--load` ignored a new `--min` without saying so.
- The scan cache never saved, because `shutil`'s disk-usage tuple can't be pickled. This means `--load` never worked before.

## [1.0] - 2026-11-26

### Added
- Initial version: a read-only, single-file, stdlib-only TreeSize-style disk auditor with an interactive browser: `ls`, `cd`, `up`, `tree`, `top`, `old`, `find`, `ext`, `age`, `hogs`, `info`, `print`, `export` and `open`.
- Written and tested in a Linux sandbox. It had not been run on Windows.

[Unreleased]: ../../compare/v2.1.2...HEAD
[2.1.2]: ../../compare/v2.1.1...v2.1.2
[1.8]: ../../compare/v1.7...v1.8
[1.7]: ../../compare/v1.6...v1.7
[1.6]: ../../compare/v1.5...v1.6
[1.5]: ../../compare/v1.4...v1.5
[1.4]: ../../compare/v1.3...v1.4
[1.3]: ../../compare/v1.2...v1.3
[1.2]: ../../compare/v1.1...v1.2
[1.1]: ../../compare/v1.0...v1.1
[1.0]: ../../releases/tag/v1.0
