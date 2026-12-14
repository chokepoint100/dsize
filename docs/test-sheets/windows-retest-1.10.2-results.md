# dsize 1.10.2 Windows retest (covers 1.10.1)

About 10 minutes. It covers the 1.10.1 fixes, then the parts of the 1.10 test that need animation.

**Setup.** Unzip `dsize-portable-1.10.2.zip` to a new folder, for example `C:\myscripts\dsize-portable-1.10.2`. Start it from that new folder (type `version` first: it must say 1.10.2). If you set `DSIZE_OPTIONS` earlier, clear it first: `setx DSIZE_OPTIONS ""`, then open a new window.

Mark each line `[OK]` or `[X]`, and paste what you saw for anything that fails.

## 1. Detection

- [OK] In the same kind of window as your screenshots, run `dsize --theme-test` with no extra options. It looks like your `--fancy --glyphs unicode` screenshot: glyphs `unicode`, animation `on`, Tab `on`, and colour `true` (or `256`). Screen reader still says `detected`, but nothing is switched off. Paste the 6 lines.
- [OK] Dee's faces show round eyes `(◕‿◕)✓`. The short demo runs and the big DSIZE splash plays at the end.

## 2. Splash and scan (from the 1.10 test, parts 2 and 3)

- [OK] Double-click `dsize-admin.cmd`. The DSIZE letters appear as Dee moves across, then `disk audit · v1.10.2 · Chokepoint Labs`. Pressing a key at once skips to the end.
- [OK] Scan C:. Dee moves along the bar with eyes filling, and the line underneath shows files per second and the current folder. The scan ends with `(◕‿◕)✓ spotless` or `(◔_◔)! done ... unreadable`.
- [OK] `rescan`, then Ctrl+C half-way: `scan stopped - nothing was saved`, the cursor is visible, dsize keeps running.

## 3. Switching inside dsize (new, remembered)

- [X] `anim off`, then `rescan`. Progress is one plain line with no moving Dee, and the scan still ends with Dee's verdict. 
> anim off turns off splash screen , but Dee still moves on scan as before, no changes
- [X] `quit` and start dsize again: no splash, still no animation (it remembered). Then `anim on` (or just `anim`) and `rescan`: Dee moves again.
> no splash, but Dee still moves on anim off
- [OK] `glyphs ascii` changes Dee to `(o_o)`, and `glyphs unicode` changes it back.
> swapping works but only ascii showing properly on cmd ; unicode plays with unknown {?} fonts , remained with ascii
- [OK] `plain on`: the prompt and lists lose their colour, bars become `#`. `quit`, start again: still plain. `plain off`: colours and animation are back.
- [SKIPPED] `dsize --no-anim`: no animation for that run only, even though `anim` is on.

## 4. Tab completion (from the 1.10 test, part 5)

- [OK] `he` + Tab completes to `help`. `cd Prog` + Tab in C:\ gives `Program Files`. `cd C:\Us` + Tab gives `C:\Users\`.
- [OK] Typing, Backspace, arrows and Enter work normally, and your screen reader still reads what you type. If not, say what happened and use `dsize --no-tab` for now.

## 5. Administrator from inside dsize (new)

- [OK] Start with `dsize.cmd` (not admin). The tip says to type `admin`. Scan C:, then type `admin`. Windows asks for permission; say Yes. A new window opens, scans C: as Administrator, and its splash and prompt look the same. The first window stays open.
> works well ; question what if the user using this does not have admin rights to the PC? how would that flow?
- [OK] In the first window type `admin` again and choose No in the permission prompt: dsize says the request was cancelled and nothing changed.
- [OK] In the Administrator window type `admin`: it says it already runs as Administrator.

## 6. Still the same

- [OK] `top`, then `delete 1` in `C:\dsize-test`: plain bold red confirmation, no Dee, no motion. Type `no`: "Cancelled - nothing was changed".
- [OK] `version` prints `dsize 1.10.2`.
