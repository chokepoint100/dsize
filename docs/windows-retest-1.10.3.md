# dsize 1.10.3 Windows retest

About 10 minutes. Mark each line `[OK]` or `[X]`, and paste what you saw for anything that fails.

**Setup.** Unzip `dsize-portable-1.10.3.zip` to a new folder, for example `C:\myscripts\dsize-portable-1.10.3`. Your remembered look from 1.10.2 (for example anim off, glyphs ascii) carries over, so the steps below set each one on purpose.

## 1. Animation off means nothing moves (the fix)

- [ ] Open a cmd window in the new folder, type `dsize C:\`, then `version`: it says `dsize 1.10.3`.
- [ ] Type `anim off`, then `rescan`. Progress is one line of words and numbers, starting with `scanning`, then the percent, sizes and ETA. No Dee, no bar, no turning eyes. The scan still ends with Dee's verdict, for example `(o_o)! done ... unreadable` or `(^_^) ok spotless`.
- [ ] Type `quit` and start `dsize C:\` again: no splash, and the scan line is still plain.
- [ ] Type `anim on`, then `rescan`: Dee moves along the bar again.
- [ ] Type `quit`, then `dsize --no-anim C:\`: the plain line for this run only. Type `quit`, then `dsize C:\`: Dee moves again.

## 2. Round eyes or boxes in the classic cmd window

Do this in the same classic cmd window, not in Windows Terminal.

- [ ] Type `glyphs auto`. dsize says it chose the ASCII look and names your console font (for example Consolas). No boxes anywhere.
- [ ] Type `theme`. The glyphs line says `ascii` and gives the font as the reason.
- [ ] Type `glyphs unicode`. dsize warns that this font may show boxes, and uses the round eyes anyway, because you asked for them. Boxes here are expected.
- [ ] Type `glyphs auto` again to go back to automatic.

## 3. Double-click opens Windows Terminal

- [ ] Double-click `dsize.cmd`. A Windows Terminal window titled `dsize` opens and the drive list appears there. The old black window closes by itself. Dee has round eyes. Paste what happens if Windows Terminal is not on this PC.
- [ ] Your screen reader reads the drive list, the prompt and what you type at least as well as in cmd. If not, say what is worse, then type `wt off` (double-clicks stay in the classic window from now on).
- [ ] Type `wt`. It says Windows Terminal is on for double-click starts and that this window is Windows Terminal.
- [ ] Type `admin` and choose Yes. A second Windows Terminal window opens as Administrator and scans the same drive. The first window stays open.
- [ ] Close both. Double-click `dsize-admin.cmd` and choose Yes: dsize opens in Windows Terminal as Administrator. Type `admin`: it says it already runs as Administrator.
- [ ] In PowerShell, in the dsize folder, type `.\dsize`. dsize stays in that PowerShell window (no new window).
- [ ] Optional: type `wt off`, quit, double-click `dsize.cmd`: it opens in the classic window. Then `wt on` if you want Windows Terminal back.

## 4. Admin without permission

- [ ] Start `dsize.cmd`, type `admin`, and choose No. dsize says Windows did not give Administrator permission, nothing changed, the window keeps running without Administrator rights, and unreadable folders stay counted as unreadable.
- [ ] Optional, only if this PC has a standard (non-administrator) Windows account: sign in with it and type `admin`. dsize first says the account is not an administrator and that Windows will ask for an administrator's name and password. Choose No: same message as above.

## 5. Still the same

- [ ] `top`, then `delete 1` in `C:\dsize-test`: plain bold red confirmation, no motion. Type `no`: "Cancelled - nothing was changed".
