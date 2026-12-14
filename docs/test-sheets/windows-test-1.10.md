# dsize 1.10 Windows test (look and feel)

About 15 minutes. Nothing here deletes anything: only part 6 opens a delete confirmation, and you cancel it.

**Setup.** Unzip `dsize-portable-1.10.zip` to a new folder, for example `C:\myscripts\dsize-1.10` (keep 1.9.1 until this passes). Use the same `C:\dsize-test` folder as last time.

Mark each line `[OK]` or `[X]`, and paste what you saw for anything that fails.

**If you use a screen reader:** dsize 1.10 notices it and switches the animation off, so steps 2 to 4 will look plain. That's expected. Do them once as they are, then, if you want to see the animated version, repeat 2 and 3 with `--fancy` added (for example `dsize --theme-test --fancy`).

## 1. What dsize detected

- [ ] Open Command Prompt in the dsize folder (Explorer address bar, type `cmd`, Enter). Run `dsize --theme-test`. The top lines say which colour level, glyphs (unicode or ascii), animation and Tab it picked, and why. Please copy those 6 lines into your results.
- [ ] Below that: a teal-to-blue colour bar, Dee's six faces, five bars at 0 to 100%, then (if animation is on) a short demo line counting to 40 and the DSIZE splash. Note any boxes or question marks instead of symbols.
- [ ] If the glyphs line says `ascii` and you'd like to try the round eyes: `dsize --theme-test --glyphs unicode`. Say whether ◔ ◑ ◕ show properly or as boxes.

## 2. Start-up splash

- [ ] Double-click `dsize-admin.cmd`. The big DSIZE letters appear as Dee moves across the middle row, then `disk audit · v1.10 · Chokepoint Labs`. It takes about one second, then the drive list.
- [ ] Close it and start again, pressing any key as soon as the window opens. The splash jumps to the end, and the key does not appear in the drive prompt.
- [ ] Make the window narrow (under 50 columns) and start again: one line instead of the big letters.
- [ ] `dsize --no-splash` from Command Prompt: no splash at all.

## 3. Scanning with Dee

- [ ] At the drive prompt pick C:. The header reads like `▸ C:\  local disk · 238.4 GB used  (read-only, Ctrl+C to stop)`. Dee moves along the bar left to right, light behind it and dark ahead, eyes filling, with %, size, ETA, files per second and the current folder underneath.
- [ ] At the end one line gives the verdict: `(◕‿◕)✓ spotless` or `(◔_◔)! done ... unreadable`, with size, files and time. The scan totals match what 1.9.1 showed for C:.
- [ ] Inside dsize: `drive C:\dsize-test --rescan` (a folder, so no known total). Dee shows "thinking" with spinning eyes, then the verdict.
- [ ] `rescan`, and press Ctrl+C half-way. It says `scan stopped - nothing was saved`, the cursor is visible, and dsize is still running.

## 4. Other live lines

- [ ] `cd` into `C:\dsize-test`, `top`, then `match 1 in all`. A live line counts the files being compared, then the result is shown as before.
- [ ] `docs contains <a word in one of your PDFs>`. A live line counts the documents, then the results.

## 5. Tab completion

- [ ] At the dsize prompt type `he` and press Tab: it completes to `help`.
- [ ] `cd ` plus the first letters of a folder you see in `ls`, then Tab: it completes the name. Try a folder with a space in its name (for example `cd Prog` Tab in C:\ gives `Program Files`; press Tab twice if several match).
- [ ] `cd C:\Us` Tab completes to `C:\Users\`.
- [ ] `drive ` Tab lists the drive letters.
- [ ] Typing, Backspace, arrow keys and Enter still work normally. If anything about typing feels broken, start with `dsize --no-tab` and say what happened.
- With a screen reader, Tab is off by default. Only try `dsize --tab` if you want to; say whether your screen reader still reads what you type.

## 6. Confirmations unchanged

- [ ] In `C:\dsize-test`: `top`, then `delete 1`. The list, warnings and `Type  DELETE 1  to go ahead` are plain bold red with no Dee and no animation. Type `no`: "Cancelled - nothing was changed".

## 7. Plain mode

- [ ] `dsize --plain`: no colour, no splash, no animation; progress is one line of plain text, and results start with "Done:" or "Warning:".
- [ ] `dsize C:\dsize-test > out.txt`, then type `quit` and Enter (you won't see the prompt). Open out.txt: plain text, no strange characters, no progress lines.
- [ ] Optional: `setx DSIZE_OPTIONS "--no-splash"`, open a new window, double-click `dsize-admin.cmd`: no splash. Undo with `setx DSIZE_OPTIONS ""`.

## 8. Version

- [ ] `version` inside dsize prints `dsize 1.10`.
