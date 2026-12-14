# dsize 1.12.7 Windows test

About 3 minutes. Unzip `dsize-portable-1.12.7.zip` to a new folder. Mark each line OK or X.

## Windows Terminal on double-click
- [ ] Double-click `dsize.cmd`. Does dsize open in Windows Terminal (tab titled `dsize`) and the black cmd window close?
- [ ] If it still opens in cmd: type `wt test` and paste all its lines here. The `this start` line says why it stayed.
- [ ] In the cmd window type `wt now`. Does a Windows Terminal window open with dsize? (Paste any error line.)
- [ ] Double-click `dsize-admin.cmd`, choose Yes: Windows Terminal as Administrator? If not, `wt test` there too.

## Classic cmd window look (do these in a cmd window, not Windows Terminal: type `wt off` first, quit, double-click `dsize.cmd`, and `wt on` again at the end)
- [ ] `console fonttest`: each font name appears with the sample line `◔ ◑ ◕ ● ○ ‿ ✓ ↻ █▓░ ╔═╗║╚╝ ▸`; press Enter for each (or `q`). Paste the 3 `Result` lines. Does what you saw match them (no boxes in the "draws every" fonts)?
- [ ] `console dark`: black background, brighter colours, new font. `ls`: numbers and sizes still in their colours. Dee's eyes round if the font drew them in the font test.
- [ ] `console reader`: large font. `console reset`: the window looks as before.
- [ ] `console dark`, `quit`: the window goes back to its old font and colours. Double-click `dsize.cmd` again (with `wt off`): starts already in the dark look. `console off` stops that.
