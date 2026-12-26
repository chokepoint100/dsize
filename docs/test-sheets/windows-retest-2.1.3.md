# dsize 2.1.3 Windows retest (dsize's own window)

Unzip `dsize-portable-2.1.3.zip` into a NEW folder (not over an older one). About 15 minutes.
Only what changed since 2.1.2. Everything else is the same as in 2.1.2.
Mark OK or X, and for X note what you saw. If the window doesn't open, type `terminal test` and copy its lines.

## 1. It opens (most important)
- [ ] Double-click `dsize.cmd`. A small window may show for a moment, then dsize's own window opens: teal header, navy page, title "DSIZE - disk space auditor". The small window closes by itself.
- [ ] Dee's face is on the tab, in the window's top corner and on the taskbar button.
- [ ] `version` says dsize 2.1.3. `terminal test` says "this window: dsize's own window" and "window found: yes".
- [ ] Scan a drive as usual: the start-up animation, Dee's round eyes, the bars and the row shading all look right.
- [ ] Dee has round eyes `(◕‿◕)` from the first start, also if you once chose `glyphs ascii` in another window.

## 2. Looks and text size
- [ ] `terminal look` lists four looks. Try `terminal look ink`, `terminal look plum`, `terminal look contrast`, `terminal look deepsea`: the header and page change at once, and all text is easy to read. Which one do you like best as the default?
- [ ] `terminal size 16`, `terminal bigger`, `terminal smaller`: the text changes at once.
- [ ] Type `quit`, then y: the window closes. Double-click again: your look and size are kept.

## 3. Screen reader
- [ ] With your screen reader on, open dsize and type `ls`: it reads the new lines as it does in the PC's own Windows Terminal.
- [ ] The window's title is read as "DSIZE - disk space auditor". Reading back through earlier lines works.

## 4. Other ways to start
- [ ] `dsize-admin.cmd`: Windows asks for permission, then dsize's own window opens. The title ends in (Administrator).
- [ ] In dsize, type `admin`: the same.
- [ ] The + button in the header opens a second dsize in a new tab. The menu next to it lists only DSIZE.
- [ ] In a PowerShell window that is already open, run `.\dsize.cmd D:\` (any folder): dsize stays in that window.
- [ ] Your normal Windows Terminal looks as before: same colours, profiles and settings.

## 5. Your two notes from 2.1.2
- [ ] `sift videos` (Darkroom on): the last Keys line says "Esc or q close mpv". Press Esc in mpv: it closes, and `sift resume` goes on.
- [ ] `sift trueflac` in your audio test folder: the line under your marked file says "User verdict".

## 6. Choosing another window, and the backup
- [ ] `terminal pc`, quit, double-click: dsize opens in the PC's own Windows Terminal.
- [ ] `terminal classic`, quit, double-click: it stays in the window that opens first.
- [ ] `terminal own`, quit. Rename the `terminal` folder to `terminal-off`, double-click `dsize.cmd`: dsize still opens, in the PC's Windows Terminal. Rename the folder back.
