# dsize – project handover (v1.8, 2026-11-27)

**What it is:** a TreeSize-style disk auditor for Windows. One Python file, stdlib only, Python 3.11 (3.9-compatible).
Scanning is read-only; `delete` / `move` change files only after a typed confirmation.

**Files:** `dsize.py` (source) and `dsize-portable-1.8.zip` (dsize + bundled Python 3.11.9 x64 from the official PSF NuGet package, launchers `dsize.cmd` and `dsize-admin.cmd`, README.txt). Previous copy on PC: `C:\myscripts\dsize.py`.

## New in 1.8
- `file_meta()` + per-format readers (`_meta_jpeg/_tiff_exif/_meta_png/_meta_mp3/_meta_flac/_meta_ogg/_meta_riff/_meta_mp4/_meta_mkv/_meta_office/_meta_pdf/_meta_text`), normalised keys in `META_LABELS`. `meta <#s>` command; `with` filters (`parse_meta_filters`, `meta_matches`, aliases in `META_ALIASES`); `details`. Cache: `meta_cache.pkl`. All readers are wrapped so a bad file never breaks a listing (fuzz-tested).

## New in 1.7
- `docs` command + `sc.docs` index (all non-empty documents). `doc_text()` extracts text: Office OOXML/OpenDocument/EPUB via zipfile + XML strip, old binary Office via 8-bit+UTF-16 decode, PDF best effort (`_pdf_text`: Flate streams, Tj/TJ literal strings), text/RTF. Scanned PDFs and CID-font PDFs are not searchable.

## New in 1.6
- `cd 1,1,3` multi-level dive (`DIVE_RE`, `Browser._dive`); a child folder with that literal name wins. `up [n]`.

## New in 1.5
- File memory (`mem`): `%LOCALAPPDATA%\dsize\memory.json` holds path/size/mtime/quick hash/SHA-256 per file. `mem check` runs all of them through `_find_copies` (shared with `match`) against a scope (default: current folder). The prompt shows `[mem N]`.

## New in 1.4
- `match <#|file> [in <scope>]`: exact copies by size -> quick sample hash -> full SHA-256. Index for files >= --min, disk walk for smaller ones. Hard links excluded.
- `home` / `cd home`.
- `launch()`: when elevated, files are opened via explorer.exe (Store apps refuse to start from an admin process) - fixes .png not opening from dsize-admin.cmd.
- Full change history: CHANGELOG.md. Git repo with tags: dsize-github-repo.zip.

## New in 1.3
- Scan also indexes video/audio/image files from 100 KB up (`sc.media`; other files still from `--min`). Scans from 1.2 need `rescan` for this.
- `media [video|audio|image] [n] [size] [*name*] [Ny] [new|old|name] [all]`: lists media under the current folder with per-type totals. Program Files, Windows, ProgramData and AppData are hidden unless `all`.
- `play <#s|all>` (one file opens in its default app; several audio/video files become `%LOCALAPPDATA%\dsize\playlist.m3u8`), `open <#>` (default app, max 5, refuses .exe/.bat/.lnk etc.), `show <#>` (Explorer with the file selected). `open` with no number still opens the current folder.

## New in 1.2
- No path given (e.g. double-clicking dsize.cmd): lists every connected drive (label, type, size, used, free, last saved scan) and asks which to scan: numbers, letters, `all`, or a folder path; Enter = C:. Offers to reuse saved scans.
- Several paths on the command line (`dsize C:\ E:\`) scan them all.
- Browser: `drives` (list), `drive <#|letter|path> [--rescan]` (switch; reuses this session's scan or asks to reuse the saved one), `rescan`.
- Empty card readers/DVD drives show as "not ready" without Windows pop-ups (SetErrorMode).

## New in 1.1
- Windows fixes: OneDrive/dedup/CompactOS files counted (only symlinks + junctions skipped); online-only cloud files reported separately; safe dates (pre-1970/1601 no longer crash); one bad command no longer ends the session; export goes to the reports folder; WinSxS hard links counted once; compressed/sparse files counted at on-disk size; long paths (\\?\); `"D:\x\"` and `D:` arguments; real Documents folder via registry (OneDrive backup); case-insensitive hogs + works from drive root; `cd` accepts full paths; ETA over 1 hour; no crash on unprintable characters; warning when `--load` ignores `--min`.
- Bug found while testing: the scan cache never saved (shutil's disk-usage tuple can't be pickled), so `--load` never worked. Fixed.
- `diff [n]`: compare with the previous scan of the same path (kept automatically as `scan_<path>.prev.pkl`).
- `ticked [file]`: load items marked [x] in a print checklist.
- `delete <#s|all> [--permanent]` (Recycle Bin by default), `move <#s|all> [to <folder>]` (default `<drive>:\_dsize_moved\<stamp>\`, keeps structure), `restore [batch]`.
  - Confirmation: full list + total, then type the exact phrase (`DELETE 3`, `PERMANENTLY DELETE 3`, `MOVE 3`, `RESTORE 3`).
  - Refused: drive roots, Windows, Program Files, ProgramData itself/\Microsoft/\Package Cache, Windows.old, $Recycle.Bin, System Volume Information, pagefile/hiberfil/swapfile, user profile + main user folders, AppData\Local\Microsoft (top levels), System-attribute items, files modified since the scan, dsize's own folder.
  - Log: `%LOCALAPPDATA%\dsize\actions.log`; move manifests `moves_<stamp>.csv`.
  - After each action the list is cleared so numbers can't point at the wrong items.

## Status
- Tested on Linux sample folders (scan, cache, diff, print/ticked, move/restore, permanent delete, cancel, stale-file and protection rules).
- NOT yet run on Windows: Recycle Bin call, compressed-size call, registry lookup, long-path prefix, launchers.

## Backlog
- Duplicate-file finder (size → partial hash → full hash)
