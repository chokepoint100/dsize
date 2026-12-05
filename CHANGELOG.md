# Changelog

All notable changes to dsize are recorded here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions follow `MAJOR.MINOR`; fix-only releases after a Windows test add a third number (`1.9.1`).
Each entry lists what changed, why, and how it was tested.

## [Unreleased]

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

[Unreleased]: ../../compare/v1.8...HEAD
[1.8]: ../../compare/v1.7...v1.8
[1.7]: ../../compare/v1.6...v1.7
[1.6]: ../../compare/v1.5...v1.6
[1.5]: ../../compare/v1.4...v1.5
[1.4]: ../../compare/v1.3...v1.4
[1.3]: ../../compare/v1.2...v1.3
[1.2]: ../../compare/v1.1...v1.2
[1.1]: ../../compare/v1.0...v1.1
[1.0]: ../../releases/tag/v1.0
