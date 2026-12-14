# dsize 1.18.2 Windows test (your 1.18.1 notes + view code on the title line)

Unzip `dsize-portable-1.18.2.zip` into a new folder. `version` says dsize 1.18.2. Only the new items are on this sheet (1.18.1 was all OK). Use `D:\dsize-test\Tidy` with `Private`, and a USB stick for part 2. About 25 minutes. Mark OK or X, and for X note what you saw.

## 1. Right-click: DSIZE and Dee
- [ ] Start dsize once, `lock Private` (from `D:\dsize-test\Tidy`), or use a folder that's already locked. Right-click it (Windows 11: Show more options): **Unlock with DSIZE** with a teal Dee icon. Other folders: neither entry.
- [ ] Unlock it from the right-click menu, then right-click it again: **Relock with DSIZE** with a violet Dee icon.

## 2. USB drive under another letter
- [ ] Lock a folder on a USB stick (e.g. `E:\Private`). `lock list` shows it on E:.
- [ ] Eject the stick. In Disk Management, give the stick another letter (right-click its volume, Change Drive Letter and Paths, e.g. F:), or plug another stick in first so it gets E:. With the stick out, `lock list` shows `? not found` and, under it, `on the drive <label> - plug it in (any letter)`.
- [ ] Plug it in (it now gets F:). `lock list`: the path is `F:\Private`, with `found on F: now (was E:)` in green, still `[x] locked`.
- [ ] Right-click `F:\Private`: Unlock with DSIZE. (If dsize wasn't running when you plugged it in, the menu catches up the next time dsize starts or you type `lock list`.) Unlock it, then `lock remove` it if you like.

## 3. props: type and opens with
- [ ] `cd D:\dsize-test\Tidy`, `ls files`, `props all`: under each row, e.g. `JPEG image · opens with Photos`; a .txt says `Text Document · opens with Notepad`; an extension with no app says `(no app set)`. `ls`, `props 1` on a folder: `File folder · opens with File Explorer`.

## 4. export tree: CSV
- [ ] `export tree` (any scan). In the page, tick 2-3 files and a folder. Next to **CSV**, pick `ticked items`, click **Save CSV**: `dsize-ticked-<date>.csv` in Downloads. Open it in Excel: columns ticked, kind, path, name, type, size_bytes, size, files, modified, modified_ts, created, rating; the folder row says `yes`.
- [ ] Search `*.jpg` + Enter, pick `the list shown`, **Save CSV**: `dsize-list-...csv` with just those rows. `everything in the page` gives `dsize-all-...csv` (big pages take a moment).
- [ ] In Excel, open the `dsize-all` CSV, type `yes` (or `x`) in the ticked column of 3 rows, and save it as CSV. In the page: **Untick all**, then **Load ticks from CSV** and choose that file: `Ticked 3 from ...`, and those 3 are ticked.
- [ ] In dsize: `import marks` (or `import marks <that csv>`): the 3 rows as a numbered list, with the usual checks (changed / missing). `help import` mentions the CSV.

## 5. View code on the title line
- [ ] `ls`: the code `(abc)` is at the end of the column header line (`#  Size ... Name  (abc)`). The prompt no longer shows a code and keeps the same length.
- [ ] `ls files`, `top`, `find *.jpg`, `tree`, `lock list`, `mem`: each one's first line ends with its own new code. `goto <that code>` brings the list back, as before.
- [ ] A long list (`top 200` in a small window): the first line has scrolled away, so the code is on its own line under the list.
- [ ] `help adv`: the goto line says "the code on the list's title line".
