# dsize 2.0 Windows test (public release polish)

Unzip `dsize-portable-2.0.zip` into a NEW folder (not over 1.18.2). Your settings, scans and locks carry over, because they live in `%LOCALAPPDATA%\dsize`. About 15 minutes. Mark OK or X, and for X note what you saw.

2.0 adds no new features. It changes what a new user sees first, and adds the drive note to old locks.

## 1. First run
- [ ] Double-click `dsize.cmd`. The splash says `v2.0`. Pick a drive or a small folder (e.g. `D:\dsize-test`).
- [ ] After the scan, before the folder list, a 5-line **Welcome to dsize** appears: what dsize does, "Scanning only reads ...", four things to try, numbers and `..`, where your data is kept, and `(shown once - type welcome to see it again)`.
- [ ] `quit`, start dsize again: no welcome this time.
- [ ] Type `welcome`: the same text, without the "shown once" line.
- [ ] `version` says dsize 2.0.

## 2. Help
- [ ] `help`: about 12 lines in this order: Look, Find, Reports, Open, Change, Basket, Undo, Go back, Settings, then a line about numbers and the typed phrase, then "More: help adv ...". Check that it reads well with your screen reader.
- [ ] `help adv`: every command, under 7 headings: Look around, Find clutter, Act on it, Undo and safety, Reports, Protect and hunt, Settings. The last lines are "Other names: ..." (big, colors, ren, renames, whouse, exit, q, welcome) and "Scanning is read-only ...".
- [ ] `help dupes`, `help lock`, `help welcome`: each shows its own help as before.

## 3. Old locks get their drive note
Use a folder you locked with 1.17, 1.18 or 1.18.1 (before 1.18.2), if you still have one. Skip this part if not.
- [ ] With that folder's drive plugged in, `lock list`. Then open `%LOCALAPPDATA%\dsize\locks.json` in Notepad: that folder's entry now has a `"vol"` part (guid, serial, label, rel). Close Notepad without saving.
- [ ] If the folder is on a USB stick: eject it, `lock list` shows `on the drive <label> - plug it in (any letter)` under it (before 2.0 it showed nothing).
- [ ] If an old lock's drive is NOT plugged in: `lock list` says `locked before dsize knew drives by ID: plug the drive in under E: once ...` (with its letter).
- [ ] If any entry says `no drive note: ...`, copy that line here (it tells me why Windows gave no ID).

## 4. Read the new README files
- [ ] Open `README.txt` in the dsize folder: it starts with `dsize 2.0`, then START, YOUR FIRST FIVE MINUTES, SAFETY, LOOK AND FEEL, YOUR DATA, IN THIS FOLDER. Nothing personal in it, and nothing that looks wrong for your PC.
- [ ] `CHANGELOG.md` is now in the dsize folder too.
- [ ] (Optional) `README.md` in the GitHub repo zip: the same story for GitHub visitors.

## 5. Quick check that nothing else moved
- [ ] `top`, `old 2y`, `dupes`, `export html` work as in 1.18.2.
- [ ] `delete 1` on a test file: the list and the typed phrase as always (answer anything else to cancel).
