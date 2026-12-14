# dsize

A lightweight, portable disk space auditor for Windows. It finds what is using your disk space, lists and plays multimedia files, finds documents by name or by text inside them, shows and searches file metadata (EXIF, music tags, video length, document properties), finds exact copies of files, and lets you clean up safely.

- A single Python file (`dsize.py`) that uses only the standard library and runs on Python 3.9 or later.
- A portable build runs without installing anything. It bundles its own Python.
- Scanning is read-only. Files are only moved or deleted after you see the full list and type a confirmation phrase.

## Quick start

**Portable (Windows):** download `dsize-portable-<version>.zip` from Releases, unzip it anywhere, and double-click `dsize-admin.cmd`. It lists your drives and asks which to scan.

**From source:**

```
python dsize.py                  pick drive(s) from a list
python dsize.py D:\              scan one drive or folder
python dsize.py C:\ E:\          scan several (switch with: drive E)
python dsize.py C:\ --load       reopen the last saved scan
python dsize.py C:\ --min 5      index files >= 5 MB (default 10)
python dsize.py --version        show the version (inside dsize: version)
python dsize.py --theme-test     check colours, glyphs and Dee in this console
```

Run as Administrator for a complete scan (`admin` inside dsize, or `dsize-admin.cmd`).

**No administrator rights?** On a standard Windows account, the permission prompt asks for an administrator's user name and password. Without one, choose No: dsize keeps running without admin rights, everything works the same, and folders it can't read (other users' profiles, System Volume Information, parts of Windows) are counted as unreadable.

## Commands

| Area | Commands |
|---|---|
| Drives | `drives`, `drive <#\|letter\|path> [--rescan]`, or a drive or folder typed on its own (`f:\`, `D:\Photos`), `admin` (reopen as Administrator) |
| Rescan | `rescan` (1.12: the folder you are in and everything under it; alias `refresh`), `rescan all` (the whole scan), `rescan drive`, `rescan changes` (1.16: only the folders the Windows change journal says changed; also done by itself when a saved scan is loaded; `rescan changes check` compares with a full scan) |
| Navigate | `ls [n]`, `ls files [n] [name\|new\|old]`, `cd <#\|#,#,#\|name\|path\|..\|home>`, a number or `..` on its own, `up [n]`, `home`, `open` |
| Tree | `tree` (1.12.1: 3 levels below the folder you are in, every folder numbered; a number goes in, `..` goes up), `tree levels <1-6>`, `xtree` (1.12.2: back to the ls view), `tree all`, `tree deep [depth] [minGB]` |
| System files | 1.12.6: `dupes`, `similar`, `empty`, `inactive`, `old` leave out Windows/program/app-data folders, program folders (.exe next to .dll) and .dll/.exe/.sys/.msi/.ini/.config/.dat-type files; add `system` to include them (delete/move then warn in red) |
| Limit | `limit [t\|b] [s\|a\|d\|n\|f\|p] [n]` on any list (1.12.5): `inactive 2y limit t s 15`, `ls limit b s 5`, `dupes all limit t s 3`; `help limit` |
| Colours | `colours` (1.12.4): row numbers sky blue, group numbers yellow, view codes white-on-purple badge, sizes mint, counts orange, dates periwinkle; off with `--plain` / `plain on` (and NO_COLOR, piped) |
| Go back | `goto <code>` (1.12.1: every list gets a 3-character code for the run, shown in the prompt as `(f7b)`; goto brings that list back with its numbers), `goto` lists recent codes |
| Analyse | `top [n]`, `old [6m\|2y] [n]`, `find <pattern>`, `ext`, `age`, `hogs`, `offenders` (alias `big`), `info`, `diff [n]` |
| Find | `scour <words> [exact] [n] [in here\|#\|folder]` (folders by name), `inactive <12m\|2y> [here\|all]` (also `old folders 2y`) |
| Clean | `empty [here\|all] [near] [apps]`, `dupes [here\|all] [min <size>]`, `dupes keep <#>`, `dupes keep group 2 copy 3`, `dupes keep old\|new\|short\|long [groups]`, `dupes keep in <folder>`, `dupes clean [groups]`, `dupes move [groups] [to <folder>]`, `similar [here\|all] [min <size>]` |
| Documents | `docs [pdf\|word\|excel\|ppt\|text] [n] [size] [name] [Ny] [new\|old\|name] [all] [contains <keywords>]` |
| Metadata | `meta <#s>`; `media`/`docs ... with artist=x camera=y author=z year>=2019 duration>10m`; `details` |
| Media | `media [video\|audio\|image] [n] [size] [*name*] [Ny] [new\|old\|name] [all]`, `play <#s\|all>` |
| Open | `open <#\|path>` (file in its default app, folder in Explorer), `show <#\|path>` (Explorer with the item selected), from any numbered list |
| Hash | `hash <#\|file> [md5\|sha1\|sha256\|all]`, `hash <#\|file> <expected>`; a sibling `.sha256`/`.md5`/`SHA256SUMS` is checked automatically |
| Disk | `diskinfo [folder]`, `bench [quick\|full]`, `bench history`, `threads [n\|auto]` (also `--threads N`) |
| Compare | `match <#\|file> [in <#\|folder\|here\|all>]`: exact copies of a file by SHA-256 |
| Memory | `mem`, `mem add <#s\|path>`, `mem cd <#>`, `mem check [in <#\|folder\|here\|all>]`, `mem remove <#s>`, `mem clear`; basket (1.13, kept on disk until cleared): `mem paste` (copy here), `mem copy <#s> to <folder>`, `mem move`, `mem delete <#s>`, `mem trace`; `mem` is also the input of any command: `hash mem`, `open mem 2`, `collect mem`; 1.14.1: folders too, `mem label <#s> <word>`, `mem @<word>` (and `@word` anywhere mem takes numbers), `mem keep` |
| Reports | `print [name]`, `ticked [file]`, `export [csv] [file]`, 1.15: `export html [file]` (one self-contained web page: summary, a clickable treemap coloured by type or age, biggest folders and files, types, ages), 1.18: `export tree [here] [folders] [min 1MB] [all]` (the whole tree as a web page you open and close, with ratings and a tick box per item; ticks kept in the browser, in a saved copy, or exported) and `import marks [file] [changed]` (the ticked items, checked on disk, as a numbered list for delete/move/copy/mem ...) |
| Snapshots | 1.15: `snap save [name]`, `snap [all]`, `snap delete <name\|#>`, `snap auto on\|off` (one automatic snapshot per drive per day, last 10 kept), `compare <name\|#\|prev> [<name\|#>] [html]` (what grew, shrank, appeared or vanished) |
| Review | 1.16.2: `rate <#s\|mem\|here\|path> <0-5\|k\|d\|->` (kept in review.gz outside the files; shown as `*3` after the row number in every list), `review` (status), `review *D [here]`, `review all`, `review files\|folders`, `review fix`, `review missing`, `review forget missing`; `review ...` is also an input: `delete review *D here`, `move review *0 to <folder>`, `copy review *5 to <folder>`; `sort rating` |
| Hunter | 1.15: `hunt`, `hunt new <name>` (1.16.1: asks questions), `hunt edit <name>`, `hunt notepad <name>`, `hunt show <name>`, `hunt <name>`; outside dsize `dsize-hunt.cmd` or `dsize --hunt <name> [--auto]`. Runs a saved profile (hunts\\<name>.json) visibly: plan screen, Enter, search, verified COPY into `<destination>\\<name>_<date_time>\\`, `hunt_report.html`. Never hidden, scheduled or started by a USB stick. |
| Seal | 1.15: `seal <mem\|#s\|path> [to <file>] [remove]`, `unseal <file\|#> [to <folder>] [list]`, `seal info <file>`, `seal register\|unregister` (.dee double-click for your account). Passphrase lock, stdlib only (scrypt + SHAKE-256 + keyed BLAKE2b per 1 MiB piece, tar inside); every seal is read back and checked. No passphrase recovery. |
| Go back | 1.15.3: `prev [n]` / `next [n]` (also `back`, `fwd`): back and forward through the views of this run, like a browser; `goto <code>` |
| Change | `delete <#s\|all>`, 1.15.4: `perma <#s>` (skip the Recycle Bin; old `--permanent` still works), 1.15.1: `copy <#s\|all\|mem> [to] <folder>`, `move <#s\|all\|mem> [to] <folder>` (one line, folder names with spaces, Tab completes), `cut <#s>` / `copy <#s>` then `paste [folder]`, `move <#s\|all>` alone (holding folder), 1.15.2: `last` (where the last copy/move put things) + `move last <folder>` (finish a staged move), `restore [batch]`, `mkdir <name>`, `rename <#> <new name>` (1.13) |
| Tidy | 1.17: `rename <#s\|all\|mem> <rules> [dry] [system]` (many at once: `replace`, `remove`, `regex`, `prefix`, `suffix`, `number`, `upper`/`lower`/`title`, `ext`, `tidy`, templates `{name} {n:03} {date:yyyy-mm-dd} {taken} {year} {artist} {title} {album} {folder} {ext}`; preview, typed `RENAME n`, two passes, alias `renames`), `undo [#]`, `history [all\|#]`, `tweak <#s> date from name\|taken\|<date>` / `readonly on\|off` / `hidden on\|off`, `longpaths [here\|#\|folder]` |
| Lock | 1.17: `lock <#\|folder\|here>` (contents sealed into `LOCKED by dsize.dee` inside the folder, originals deleted permanently after the check, typed `LOCK n FILES`), `unlock <#\|folder\|here>`, `lock register\|unregister` ("Unlock with dsize" on every folder's right-click menu, HKCU, via `dsize-unlock.cmd`) |
| Restore points | 1.17: `safepoint [note]` (admin), `safepoint list`, `safepoint auto on\|off` (off by default), `safepoint open`, `safepoint settings`. Reports honestly when Windows reuses a point from the last 24 hours; never changes System Restore settings |
| Recycle Bin | 1.14: `bin [C:] [words] [n\|all]` (newest first: size, deleted, original place), `bin restore <#s\|all> [to <folder>]` (never overwrites: `name (2)`), `bin delete <#s>` (typed phrase), `bin flush [C:]` (totals first, typed `EMPTY BIN n`) |
| Help | `help` (the common commands), `help adv` (everything), `help <command>` |
| Gather | 1.13: `collect <mem\|#s> [to <folder>] [move] [by <rule>\|flat\|tree] [fast]` (verified copy or move into one folder; flat by default (1.14.7), sub-folders with `by source\|type\|date\|year\|day\|drive\|label\|ext` or a template `by {type}/{yyyy}`, `layout` sets the default), 1.14.1: `keep <mem [@word]\|#s> [to <folder>]` (copy, check, then originals to the Recycle Bin with the typed KEEP phrase; mem follows the copies), `bridge <mem\|#s> [to <folder>] [symlink\|hardlink\|junction\|shortcut]` (links to the originals, no extra space), `unbridge <batch>` |

Type `help <command>` inside dsize for details.

## Look and feel

dsize draws through one theme: a teal-to-blue palette, and Dee, a small robot vacuum that cleans the progress bar while a scan runs and gives a verdict at the end (`(◕‿◕)✓ spotless`, `(◔_◔)! done with problems`, `(x_x)⚡ couldn't read`). It adapts to the console:

| Situation | What you get |
|---|---|
| Windows Terminal (also cmd/PowerShell opened in it by Windows 11) | 24-bit colour, Unicode Dee, start-up animation |
| Classic console (conhost) whose font has Dee's eyes | 256 colours, Unicode Dee, start-up animation |
| Classic console with Consolas, Lucida Console or a raster font | 256 colours, ASCII Dee `(o_o)` (those fonts show boxes); `glyphs unicode` forces the round eyes |
| Piped, `NO_COLOR`, or `--plain` | plain text, no colour, no motion |

Inside dsize, `anim on|off`, `glyphs unicode|ascii|auto` and `plain on|off` change the look, and dsize remembers your choice next time (`%LOCALAPPDATA%\dsize\settings.json`). With `anim off` nothing moves: progress is one plain line of words and numbers, and results still end with Dee's verdict.

Double-clicking `dsize.cmd` or `dsize-admin.cmd` opens dsize in Windows Terminal when it is installed, otherwise in the classic window. Typed in an open window, dsize stays there. `wt off` inside dsize (or `--no-wt`) keeps double-clicks in the classic window.

Options: `--plain`, `--no-splash`, `--anim` / `--no-anim`, `--no-wt`, `--glyphs unicode\|ascii`, `--tab` / `--no-tab`, `--theme-test`. Set `DSIZE_OPTIONS` (for example `setx DSIZE_OPTIONS "--no-splash"`) to keep options for double-click starts. Delete/move confirmations never animate: they stay plain bold red.

Tab completes commands, folder names, paths and drive letters. On Windows it needs `pyreadline3`, which the portable zip includes; dsize.py itself stays standard-library only.

## Safety

- `delete` sends items to the Recycle Bin unless you use `perma <#s>` (or the old `--permanent`). `move` puts them in `<drive>:\_dsize_moved\<date_time>\`, and `restore` puts them back.
- dsize always refuses to touch:
  - drive roots
  - Windows, Program Files and ProgramData\Microsoft
  - Windows.old and the Recycle Bin
  - pagefile and hiberfil
  - user profile folders and the main user folders (items inside them are fine)
  - files marked System
  - files and folders changed since the scan (folders are measured again before each delete or move)
- In OneDrive, Dropbox, Google Drive, iCloud Drive and Box folders, dsize warns that deleting also deletes the cloud copy, and the phrase ends in `EVERYWHERE`.
- USB sticks and network drives have no Recycle Bin, so dsize asks for the `PERMANENTLY DELETE` phrase there.
- `collect` never overwrites anything at the destination (same content is skipped, other files arrive as `name (2)`), checks every copy by SHA-256, and only removes an original after its copy checked out. `bridge` only makes links; `unbridge` only removes links it made.
- `rename` and `mkdir` refuse names Windows can't use and never replace an existing item.
- 1.17: every file operation is written to `history.jsonl` in the data folder; `undo` shows each step and needs `UNDO n`. Permanent deletes, an emptied Recycle Bin and locked folders are listed as not undoable.
- Every action is logged to `%LOCALAPPDATA%\dsize\actions.log`.

## Files

| Path | Purpose |
|---|---|
| `dsize.py` | the tool |
| `packaging/windows/` | launchers (`dsize.cmd`, `dsize-admin.cmd`) and the README shipped in the portable zip |
| `tools/build_portable.py` | builds `dist/dsize-portable-<version>.zip` (downloads and checksum-verifies Python 3.11.9 from NuGet and pyreadline3 from PyPI) |
| `tools/bench_scan.py` | times a scan with 1, 2, 4, 8 and 16 threads and compares the totals; if a folder in use changes between runs it says so instead of reporting a fault. `--selfcheck` builds a test folder nothing else touches, checks every thread count gives identical totals, and removes it (also in the portable zip: `python\python.exe tools\bench_scan.py C:\Users`) |
| `tests/test_dsize.py` | automated tests: `python -m unittest discover -s tests -v` |
| `.github/workflows/tests.yml` | runs the tests on Windows and Linux and builds the portable zip |
| `docs/windows-test-checklist.md` | manual checks to run on a Windows PC before a release |
| `docs/handover.md` | design notes and status for whoever continues the work |
| `CHANGELOG.md` | change history |

Data lives in `%LOCALAPPDATA%\dsize` (scan cache, action log, move manifests), and reports go to `Documents\dsize_reports`.

## Releasing

1. Update `VERSION` in `dsize.py` and add a section to `CHANGELOG.md`.
2. Run `python -m unittest discover -s tests -v`, then `python tools/build_portable.py`.
3. Go through `docs/windows-test-checklist.md` on a Windows PC.
4. Commit, tag (`git tag v1.x`), push, and attach `dist/dsize-portable-1.x.zip` to a GitHub release.

## License

dsize is free software under the [MIT License](LICENSE). Copyright (c) 2026 Chokepoint Labs.
The portable zip also contains Python (PSF License, `python/LICENSE.txt`) and pyreadline3 (BSD License).
