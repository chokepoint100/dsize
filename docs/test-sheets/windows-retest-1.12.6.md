# dsize 1.12.6 Windows test

About 5 minutes. Unzip `dsize-portable-1.12.6.zip`; `version` says dsize 1.12.6. Start on C:\. Mark each line OK or X.

- [ ] `dupes all` on C: (it can take a while): the summary is followed by a line like `(412 system/app files skipped - add  system  to include them)`. No group lists files under Windows, Program Files, ProgramData, AppData, or .dll/.exe/.ini/.dat files.
- [ ] `dupes all system`: more groups, including such files. Pick a group with a .dll (if any) and type `dupes clean <group>`: the confirmation has a red `SYSTEM/APP FILE` line and still asks for the typed phrase. Type anything else to cancel.
- [ ] `similar all`: the same kind of skipped line.
- [ ] `inactive 2y all`: no AppData or Program Files folders; a "system/app folders skipped" note. `inactive 2y all system`: they can appear.
- [ ] `empty all`: nothing inside Windows, Program Files, AppData or a program's folder. `empty all system`: more.
- [ ] `old 2y`: no .dll/.exe/.dat files; a skipped note. `old 2y system`: they can appear.
- [ ] Copy the portable dsize folder somewhere else on C: and run `dupes all` again: the two dsize folders are not listed as duplicates (it is a program folder: python.exe next to .dll files).
- [ ] `help dupes` mentions the `system` switch.
