# dsize

A lightweight, portable, TreeSize-style disk auditor for Windows. It finds what is using your disk space, lists and plays multimedia files, finds documents by name or by text inside them, shows and searches file metadata (EXIF, music tags, video length, document properties), finds exact copies of files, and lets you clean up safely.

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
```

Run as Administrator for a complete scan.

## Commands

| Area | Commands |
|---|---|
| Drives | `drives`, `drive <#\|letter\|path> [--rescan]`, `rescan` |
| Navigate | `ls [n]`, `cd <#\|#,#,#\|name\|path\|..\|home>`, `up [n]`, `home`, `tree [depth] [minGB]`, `open` |
| Analyse | `top [n]`, `old [years] [n]`, `find <pattern>`, `ext`, `age`, `hogs`, `info`, `diff [n]` |
| Documents | `docs [pdf\|word\|excel\|ppt\|text] [n] [size] [name] [Ny] [new\|old\|name] [all] [contains <keywords>]` |
| Metadata | `meta <#s>`; `media`/`docs ... with artist=x camera=y author=z year>=2019 duration>10m`; `details` |
| Media | `media [video\|audio\|image] [n] [size] [*name*] [Ny] [new\|old\|name] [all]`, `play <#s\|all>`, `open <#>`, `show <#>` |
| Compare | `match <#\|file> [in <#\|folder\|here\|all>]`: exact copies of a file by SHA-256 |
| Memory | `mem`, `mem add <#s\|path>`, `mem check [in <#\|folder\|here\|all>]`, `mem remove <#s>`, `mem clear` |
| Reports | `print [name]`, `ticked [file]`, `export [file.csv]` |
| Change | `delete <#s\|all> [--permanent]`, `move <#s\|all> [to <folder>]`, `restore [batch]` |

Type `help <command>` inside dsize for details.

## Safety

- `delete` sends items to the Recycle Bin unless you add `--permanent`. `move` puts them in `<drive>:\_dsize_moved\<date_time>\`, and `restore` puts them back.
- dsize always refuses to touch:
  - drive roots
  - Windows, Program Files and ProgramData\Microsoft
  - Windows.old and the Recycle Bin
  - pagefile and hiberfil
  - user profile folders and the main user folders (items inside them are fine)
  - files marked System
  - files changed since the scan
- Every action is logged to `%LOCALAPPDATA%\dsize\actions.log`.

## Files

| Path | Purpose |
|---|---|
| `dsize.py` | the tool |
| `packaging/windows/` | launchers (`dsize.cmd`, `dsize-admin.cmd`) and the README shipped in the portable zip |
| `tools/build_portable.py` | builds `dist/dsize-portable-<version>.zip` (downloads and checksum-verifies Python 3.11.9 from NuGet) |
| `docs/handover.md` | design notes and status for whoever continues the work |
| `CHANGELOG.md` | change history |

Data lives in `%LOCALAPPDATA%\dsize` (scan cache, action log, move manifests), and reports go to `Documents\dsize_reports`.

## Releasing

1. Update `VERSION` in `dsize.py` and add a section to `CHANGELOG.md`.
2. Run `python tools/build_portable.py`.
3. Commit, tag (`git tag v1.x`), push, and attach `dist/dsize-portable-1.x.zip` to a GitHub release.
