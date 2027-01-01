# dsize

A small, portable disk space auditor for Windows. dsize shows what fills your disk, finds clutter (old files, duplicates, empty folders, forgotten downloads) and helps you clear it, safely and in plain view.

- One Python file (`dsize.py`), standard library only, Python 3.9 or later.
- The portable build needs no installing: it brings its own Python. Unzip and double-click.
- Scanning only reads. Nothing is moved or deleted until you have seen the full list and typed a confirmation phrase.
- Everything stays on your PC. dsize has no network code and sends nothing anywhere.

By Chokepoint Labs. MIT License.

## Get started

**Portable (Windows 10 and 11):**

1. Download `dsize-portable-<version>.zip` from Releases and unzip it anywhere, for example `C:\Tools\dsize` or a USB stick.
2. Double-click `dsize.cmd`. dsize lists your drives; press Enter to scan C:, or type a number, a letter or a folder.
3. When the scan is done you see the biggest folders, numbered. Type a number to go in, `..` to go back.

For a complete scan of system folders, use `dsize-admin.cmd` instead (or type `admin` inside dsize). Without administrator rights everything still works; folders dsize can't read are counted as unreadable.

**From source:**

```
python dsize.py                  pick drive(s) from a list
python dsize.py D:\              scan one drive or folder
python dsize.py C:\ E:\          scan several (switch with: drive E)
python dsize.py C:\ --load       reopen the last saved scan
python dsize.py --version        show the version
python dsize.py --help           every start-up option
```

## Your first five minutes

| Type | What you get |
|---|---|
| `3` or `..` | go into folder 3, or back up |
| `top` | the biggest files under this folder |
| `old 2y` | files nobody has changed for two years |
| `dupes` | exact copies, grouped, biggest waste first |
| `empty` | empty folders |
| `export html` | a web page of the folder with a clickable treemap |
| `open 4` / `show 4` | open item 4, or show it in Explorer |
| `delete 2,5` | send items 2 and 5 to the Recycle Bin (after the list and a typed phrase) |
| `undo` | take back the last file operation |
| `help` / `help adv` | the common commands / every command |

Numbers work the same everywhere: `3`, `1-5`, `1,4,7`, `1-3,8` or `all`.

## Commands

`help adv` inside dsize lists every command, and `help <command>` explains one. In short:

**Look around**

| Area | Commands |
|---|---|
| Drives | `drives`, `drive <#\|letter\|path>`, or type a drive or folder on its own (`f:\`, `D:\Photos`) |
| Rescan | `rescan` (this folder and below), `rescan all`, `rescan drive`, `rescan changes` (only what the NTFS change journal says changed; a saved scan catches up by itself when loaded) |
| Navigate | `ls`, `ls files`, `cd <#\|name\|path\|..>`, a number or `..` on its own, `up`, `home` |
| Tree | `tree` (3 levels, every folder numbered), `tree levels <1-6>`, `tree all`, `tree deep`, `xtree` (back to ls) |
| Go back | `prev` / `next` (like a browser), `goto <code>` (every list has a short code on its title line) |
| Sort and filter | `sort <size\|date\|name\|ext\|type\|rating> [asc\|desc]`, `lookup <words>`, `limit [t\|b] [s\|a\|d\|n\|f] [n]` on any list, `more [n]` / `all` for the rest of a long list |
| Open | `open <#\|path>` (default app, or Explorer for a folder), `show <#\|path>` (Explorer with the item selected) |
| Analyse | `top [n]`, `old [6m\|2y]`, `find <pattern> [min <size>] [exc <folders>]`, `ext`, `age`, `hogs`, `hogs xmp`, `offenders`, `info`, `diff` |

**Find clutter**

| Area | Commands |
|---|---|
| Find | `scour <words>` (folders by name), `inactive <12m\|2y>` (folders nothing changed in) |
| Clean | `empty`, `sidecars` (`.xmp` files with their photo), `sidecars orphans [clear]` (photo is gone), `dupes [all] [min 1MB] [names\|one]`, `dupes keep <#\|old\|new\|in <folder>\|one\|names\|all>`, `dupes star <#s>` / `dupes unstar <#s>` (keep more than one copy), `dupes clean`, `dupes move`, `similar` |
| Compare | `match <#\|file>` (exact copies by SHA-256) |
| Documents | `docs [pdf\|word\|excel\|ppt\|text] ... [contains <words>]` (searches inside documents too) |
| Media | `media [video\|audio\|image] ...`, `play <#s>`, `meta <#s>`, filters like `artist=x camera=y year>=2019 duration>10m` |
| Hash | `hash <#\|file> [md5\|sha1\|sha256\|all]`, `hash <#\|file> <expected>` |
| Disk | `diskinfo`, `bench [quick\|full]`, `threads [n\|auto]` |
| System files | `dupes`, `similar`, `empty`, `inactive` and `old` leave out Windows and program files; add `system` to include them |

**Act on it**

| Area | Commands |
|---|---|
| Change | `delete <#s>`, `perma <#s>` (no Recycle Bin), `delete fast <#s>` (long lists, without the checks), `move <#s> <folder>`, `copy <#s> <folder>`, `cut` / `copy` then `paste`, `mkdir <name>`, `rename <#> <new name>`, `zip <#s>` (one checked archive, then the originals can go), `unzip` (every zip in the folder into its own folder, then the zips can go; .7z / .rar with 7-Zip, optional) |
| Basket | `mem add <#s\|path>` collects items from anywhere and keeps them until cleared; `mem`, `mem paste`, `mem move`, `mem trace`, `mem label <#s> <word>`; `mem` works as input of any command (`hash mem`, `collect mem`) |
| Gather | `collect <mem\|#s> [to <folder>] [move] [by type\|date\|source]`, `keep <mem\|#s> [to <folder>]` (copy, check, originals to the Bin), `bridge` / `unbridge` (links instead of copies) |
| Tidy | `rename <#s\|all> <rules>` for many items (replace, number, upper/lower, templates like `{date} {name}`; preview first), `tweak <#s>` dates and attributes, `props <#s>`, `longpaths` |
| In use | `whouses <#\|path>` (which program holds a file), `close <#>`, `end <#>` |

**Undo and safety**

| Area | Commands |
|---|---|
| Undo | `undo [#]`, `history`, `restore [batch]` (put moved items back), `last` (where the last copy or move put things) |
| Recycle Bin | `bin [words]`, `bin restore <#s>` (never overwrites), `bin delete <#s>`, `bin flush` |
| Restore points | `safepoint [note]` (a Windows restore point, admin), `safepoint list`, `safepoint auto on\|off` (off by default) |
| Review | `rate <#s> <0-5\|k\|d>` (ratings kept outside your files), `review *D`, then `delete review *D here` |

**Reports**

| Area | Commands |
|---|---|
| Reports | `export html` (one self-contained page with a treemap), `export tree` (the whole scan as a page with tick boxes) and `import marks` (bring the ticks back as a list), `export csv`, `print`, `ticked`, `print help` (every command as a page to print) |
| Snapshots | `snap save <name>`, `snap`, `compare <name>` (what grew, shrank, appeared or vanished); one automatic snapshot per drive per day |

**Protect and hunt**

| Area | Commands |
|---|---|
| Lock | `lock <#\|folder>` (a folder's contents sealed with a passphrase, the folder stays visible), `unlock`, `relock`, `lock list`, `lock register` (right-click "Unlock with DSIZE" on locked folders) |
| Seal | `seal <mem\|#s> [to <file>]` packs files into one passphrase-locked `.dee` file, `unseal <file>` opens it on any PC with dsize |
| Hunter | `hunt new profile <name>` asks a few questions and saves a search profile; `hunt <name>` shows its plan, then copies what it finds and writes an HTML report. Always visible, never hidden or automatic |

**Settings**

`help asst on|off` (a second window with the help of the command you are using), `anim on|off`, `plain on|off`, `glyphs unicode|ascii|auto`, `colours`, `zebra on|light|off` (faint shading on every other row), `tips on|off` (Dee names a faster way when something takes over 10 seconds), `apps` (optional helper apps such as 7-Zip), `psterm` (a PowerShell window in this folder; `psterm run <command>`), `terminal` (dsize's own window: `terminal look <name>`, `terminal size <n>`, `terminal own|pc|classic`), `wt on|off` (the PC's own Windows Terminal instead), `console` (classic window presets), `admin`, `welcome`, `version`, `quit` (asks first; `quit y` doesn't). dsize remembers these between runs.

**Labs (experimental, opt-in)**

`settings labs` lists features that are still being tried out. Each stays off until you switch it on. Darkroom (`sift`): rate photos, RAW files, videos and music with one key, split keepers from rejects, and check whether FLAC files are really lossless. Library (`tags`, `cover`, `shelve`): see and change the tags and covers inside music and films, and sort them into folders by album, film or season. See [docs/labs.md](docs/labs.md).

## Safety

- `delete` sends items to the Recycle Bin. `perma` deletes for good and asks for a stronger phrase. `move` keeps a record, and `restore` or `undo` puts things back.
- Every delete or move shows the full list first and needs a typed phrase such as `DELETE 3`.
- dsize refuses to touch drive roots, Windows, Program Files, ProgramData\Microsoft, Windows.old, the Recycle Bin folder, pagefile and hiberfil, user profile folders themselves, and files marked System.
- Files and folders that changed since the scan are refused; folders are measured again right before a delete or move.
- In OneDrive, Dropbox, Google Drive, iCloud Drive and Box folders, dsize warns that deleting also deletes the cloud copy, and the phrase ends in `EVERYWHERE`.
- USB sticks and network drives have no Recycle Bin, so dsize asks for the `PERMANENTLY DELETE` phrase there.
- Copies are checked by SHA-256 before any original is removed, and nothing at a destination is ever overwritten (`name (2)` instead).
- Every file operation goes into a history that `undo` reads, and into an action log.
- `seal` and `lock` use a home-built, standard-library-only format (scrypt, SHAKE-256, keyed BLAKE2b). There is no passphrase recovery.

## Your data

dsize keeps its own files in `%LOCALAPPDATA%\dsize`: saved scans, settings, the action log and history, move records, snapshots, ratings, the basket and the lock log (never a passphrase). Reports go to `Documents\dsize_reports`. Delete those two folders and the portable folder, and dsize is gone. The only system changes it makes are ones you ask for: the right-click entries from `lock register` and the `.dee` double-click from `seal register` (both for your account only, both removed by `unregister`), and restore points from `safepoint`.

## Look and feel

dsize has one teal-to-blue theme and Dee, a small robot vacuum that cleans the progress bar while a scan runs and gives a verdict at the end: `(◕‿◕)✓` spotless, `(◔_◔)!` done with problems, `(x_x)⚡` couldn't read. It adapts to the console:

| Situation | What you get |
|---|---|
| dsize's own window (portable zip, 64-bit Windows 10 2004 or newer) | 24-bit colour, Unicode Dee, start-up animation, dsize's own header, icon and four looks |
| Windows Terminal | 24-bit colour, Unicode Dee, start-up animation |
| Classic console whose font has Dee's eyes | 256 colours, Unicode Dee |
| Classic console with Consolas, Lucida Console or a raster font | 256 colours, ASCII Dee `(o_o)` |
| Piped, `NO_COLOR`, or `--plain` | plain text, no colour, no motion |

**dsize's own window.** The portable zip brings its own copy of Microsoft's open-source [Windows Terminal](https://github.com/microsoft/terminal) (MIT License, unchanged, in portable mode), set up only for dsize. Double-click `dsize.cmd` and dsize opens there, with the same look on every PC. It doesn't install anything and doesn't touch the PC's own terminal or its settings. If it can't start, dsize opens in the PC's Windows Terminal, or else in the classic console. Typed in a window that is already open, dsize stays in that window.

With a screen reader, `plain on` gives plain text with words instead of faces, and `anim off` stops every moving line.

Tab completes commands, folder names and drive letters. On Windows it needs `pyreadline3`, which the portable zip includes; `dsize.py` itself stays standard-library only.

Start-up options: `--plain`, `--no-splash`, `--no-anim`, `--no-wt`, `--glyphs unicode|ascii`, `--no-tab`, `--theme-test`. Put them in the `DSIZE_OPTIONS` environment variable to keep them for double-click starts, for example `setx DSIZE_OPTIONS "--no-splash"`.

## Files

| Path | Purpose |
|---|---|
| `dsize.py` | the tool |
| `packaging/windows/` | launchers (`dsize.cmd`, `dsize-admin.cmd`, `dsize-hunt.cmd`, `dsize-unlock.cmd`, `dsize-relock.cmd`) and the README.txt shipped in the portable zip |
| `tools/build_portable.py` | builds `dist/dsize-portable-<version>.zip` (downloads and checksum-verifies Python 3.11.9 from NuGet and pyreadline3 from PyPI) |
| `tools/bench_scan.py` | times scans with different thread counts and checks the totals match |
| `tests/test_dsize.py` | automated tests: `python -m unittest discover -s tests -v` |
| `.github/workflows/tests.yml` | runs the tests on Windows and Linux and builds the portable zip |
| `docs/windows-test-checklist.md` | manual checks for a real Windows PC |
| `docs/test-sheets/` | the Windows test sheet of each release, with results |
| `docs/handover.md` | design notes for whoever continues the work |
| `CHANGELOG.md` | change history |

## Building a release

1. Update `VERSION` in `dsize.py` and add a section to `CHANGELOG.md`.
2. Run `python -m unittest discover -s tests -v`, then `python tools/build_portable.py`.
3. Run the release's test sheet on a Windows PC.
4. Commit, tag (`git tag v2.x`), push, and attach `dist/dsize-portable-2.x.zip` to a GitHub release.

## License

dsize is free software under the [MIT License](LICENSE). Copyright (c) 2026 Chokepoint Labs.
The portable zip also contains Python (PSF License, `python/LICENSE.txt`) and pyreadline3 (BSD License).
