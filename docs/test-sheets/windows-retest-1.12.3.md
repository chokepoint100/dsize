# dsize 1.12.3 Windows test (do it together with the 1.12.2 sheet)

About 5 minutes. Use `dsize-portable-1.12.3.zip` for both sheets; `version` says dsize 1.12.3. Mark each line OK or X.

- [ ] `mem add` a file from somewhere else on C: (for example from `ls files` in Downloads). Go to another folder and run `ls files` there, so another list is on screen.
- [ ] `mem`: the remembered files are listed, the prompt gets a new view code, and a "Next:" line says 1 or cd 1 goes to its folder.
- [ ] `show 1`: Explorer shows the remembered file (not a file from the list before). `open 1` opens it.
- [ ] `1` on its own: dsize goes to the folder that holds that file and says which file it is. `ls files` lists it.
- [ ] `goto` with the mem list's code, then `cd 1`: the same folder again.
- [ ] `home`, then `mem cd 1` (or `mem 1`): the same folder again.
- [ ] `mem cd 9`: it says which numbers exist.
