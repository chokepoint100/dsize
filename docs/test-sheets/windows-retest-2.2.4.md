# dsize 2.2.4 Windows test (fast delete)

Unzip `dsize-portable-2.2.4.zip` into a NEW folder. About 15 minutes. It also holds everything from 2.2.2 and 2.2.3; their sheets are separate.
These steps delete files, so use copies: copy a folder with a few hundred small files twice, to `D:\fasttest\one` and `D:\fasttest\two` (or another drive with a Recycle Bin). Put one folder with files in it inside each. Mark OK or X, and for X note what you saw.

Start dsize and scan the whole drive.

- [ ] `version` says dsize 2.2.4.
- [ ] Normal delete: go into `D:\fasttest\one`, type `ls files all`, then `delete all`. With 100 files or more, a line mentions `delete fast`. Type the phrase shown. It should be clearly quicker than in 2.2.2. Note the time: ____
- [ ] `undo` brings the files back (type the phrase shown).
- [ ] Fast delete: go into `D:\fasttest\two`, type `ls files all`, then `delete fast all`. It names the first 20 files, how many more there are, and a red line that starts with FAST.
- [ ] Type something else than the phrase: nothing is deleted.
- [ ] `ls files all` and `delete fast all` again, now with the phrase shown. A progress line runs, then it says how many are done and in how many seconds. Note the time: ____
- [ ] The files are in the Windows Recycle Bin. `undo` brings them back.
- [ ] Open one of the files in Word or another program that locks it, then `rescan`, `ls files all`, `delete fast all`. The open file is named as FAILED, and all others are gone.
- [ ] A folder: go to `D:\fasttest`, `ls`, then `delete fast` and the number of `one`. The whole folder goes to the Recycle Bin.
- [ ] `perma fast` and the number of `two` asks for PERMANENTLY DELETE 1, and the folder is gone, also from the Recycle Bin list.
- [ ] `bin` lists the Recycle Bin. With many items a line says it is reading.
- [ ] `bin flush`, only if nothing in the Recycle Bin is still needed: a line counts the items while it works, and the last line says how long it took. Note the time: ____
- [ ] A command that takes longer than a second without printing anything shows a line with "working" and the elapsed time, and the line goes away afterwards. Seen in: ____
- [ ] No leftover pieces of a "working" line in any list or question during the whole test.
- [ ] `help delete` explains the fast way clearly.

Notes:
