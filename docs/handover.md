# dsize – project handover

**What it is:** a lightweight, read-only TreeSize-style disk auditor for Windows. It's one Python file that uses only the standard library (no pip installs). It targets Python 3.11 and stays compatible with 3.9.

**Location on PC:** `C:\myscripts\dsize.py` (the source file is attached to this chat as well)

## Usage
```
python dsize.py C:\              scan, then open the interactive browser
python dsize.py C:\ --load       reopen the last saved scan without rescanning
python dsize.py C:\ --min 5      index files >= 5 MB (default 10)
```
- Run the terminal as Administrator for a complete scan.
- Scan cache: `%LOCALAPPDATA%\dsize\scan_<path>.pkl`
- Print reports go to: `Documents\dsize_reports\<name>_<timestamp>.csv/.txt`

## Commands
| Command | Purpose |
|---|---|
| `ls [n]` | Subfolders by size, with % bars, file counts, newest date |
| `cd <#/name/../>`, `up` | Navigate |
| `tree [depth] [minGB]` | Folder tree |
| `top [n]` | Largest files under the current folder |
| `old [years] [n]` | Large files not modified for N years |
| `find <pattern>` | Wildcard search of indexed files |
| `ext`, `age` | Space by file type, space by age |
| `hogs` | Known space hogs (temp, caches, update leftovers, crash dumps) |
| `info` | Drive summary, unaccounted space, errors |
| `print [name]` | Save the last ls/top/old/find result as a .csv and a .txt checklist, and open it |
| `export [file]` | CSV of folders (4 levels) plus big files |
| `open` | Open the current folder in Explorer |

## Design notes
- Iterative `os.scandir` walk. Skips symlinks and junctions (reparse points) so nothing is double counted.
- Progress bar uses scanned bytes against the drive's used bytes, with an ETA.
- The tree is stored as Node objects (size, files, own, newest). A file index is kept for files at or above `--min`. Totals are tracked by extension and by age bucket.
- It never deletes anything (this is deliberate).

## Status
- Written and tested in the Linux sandbox. It hasn't been run on Windows yet.

## Ideas / backlog
- Duplicate-file finder (size, then partial hash, then full hash)
- Compare two scans (what grew since last time)
- Optional "move to _to_delete folder" staging from a print list
- Scan multiple drives (C:, E:)

## Context from the first audit (2026-11-26, C: 476 GB, 49 GB free)
The biggest reclaimable items found:
- iPhone .ipsw firmware file (8.7 GB)
- Nox .npbk backups (10.4 GB)
- Norton installer leftovers (6.1 GB)
- bitmonero (5.4 GB)
- Defender quarantine (3.4 GB)
- WinSxS cleanup
- hiberfil (12.8 GB)
- Search index (9 GB)
- StarCraft II (25 GB)
- `Downloads\old_download_reviewbeforedelete` (11.4 GB)
