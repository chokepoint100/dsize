# dsize 2.2.2 Windows retest (your assistant notes and the safety fixes)

Unzip `dsize-portable-2.2.2.zip` into a NEW folder. About 25 minutes. This zip replaces every earlier 2.2.2 zip. Mark OK or X, and for X note what you saw.

## 1. The window
- [ ] `version` says dsize 2.2.2. `help asst on`: the assistant opens with a dark green page. The main window looks as before.
- [ ] `terminal look plum`: the main window changes, the assistant stays green. `terminal look deepsea` goes back.

## 2. Complete help
- [ ] `top`: the assistant shows what top lists, which files it covers, and what to do with the numbers.
- [ ] `tags find blue` (Library on): the lines about  tags find  come first. Below them, under "Everything about tags", stands
      all the rest: tags set, tags number, tags from name and so on. PgDn and PgUp move through it.
- [ ] `dupes`: every form is there, from  dupes keep  to  dupes move.

## 3. Colours
- [ ] In the help of `dupes`, each command form is on its own line in bold yellow, and the parts you fill in or can leave out,
      such as [groups], are blue. The explanation stands below it, indented, in pale green-white.
- [ ] Is that clear enough, and are the colours comfortable to read? If not, note which one to change.
- [ ] Your screen reader reads the command form first, then its explanation.

## 4. Get the test files ready
Everything happens in `C:\dsize-test`, with small made-up files. Paste this into a PowerShell window and leave that window open:

    New-Item -ItemType Directory -Force C:\dsize-test\priv\sub, C:\dsize-test\note, C:\dsize-test\trip, C:\dsize-test\zipme\secret | Out-Null
    cd C:\dsize-test
    "one" > priv\a.txt; "two" > priv\sub\b.txt; "note" > note\note.txt; "trip" > trip\t.txt; "plain" > zipme\plain.txt; "hidden" > zipme\secret\hidden.txt
    New-Item -ItemType Junction -Path trip\link -Target C:\dsize-test\note | Out-Null

Then start dsize and scan `C:\dsize-test`. Below, "PowerShell" means that other window.

## 5. Lock keeps a file saved meanwhile
- [ ] In dsize type `lock C:\dsize-test\priv`, then the phrase `LOCK 2 FILES`. Stop when it asks for the passphrase.
- [ ] In PowerShell type `"late" > C:\dsize-test\priv\sub\late.txt`
- [ ] Back in dsize, finish the lock. It says 1 item was kept and NOT locked, and names `late.txt`.
- [ ] `unlock C:\dsize-test\priv`. In PowerShell, `dir priv -Recurse` shows a.txt, sub\b.txt and sub\late.txt, and nothing else.

## 6. Perma leaves an edited file alone
- [ ] In dsize: `cd C:\dsize-test\note`, then `ls files`, then `perma 1`. Stop when it asks for the phrase.
- [ ] In PowerShell type `"edited" >> C:\dsize-test\note\note.txt`
- [ ] Back in dsize type `PERMANENTLY DELETE 1`. It says LEFT ALONE and "it changed after the list was shown". The file is still there.
- [ ] Now `rescan`, `ls files`, `perma 1` and the phrase, without editing: the file is deleted as usual.

## 7. Zip stops at a folder it can't read
- [ ] In PowerShell type `icacls C:\dsize-test\zipme\secret /deny "${env:USERNAME}:(RX)"`
- [ ] In dsize (normal, not Administrator): `zip C:\dsize-test\zipme`. It says "Nothing was zipped" and names the folder `secret`.
- [ ] In PowerShell type `icacls C:\dsize-test\zipme\secret /remove:d $env:USERNAME`. The same zip command now asks "Make it?". Answer `n`.

## 8. Move to another drive
Use a USB stick or a second drive. Replace `E:` with its letter.
- [ ] In dsize: `cd C:\dsize-test`, `rescan`, `ls`. Find the number of `trip` and type `move <number> E:\dsize-move`, then `MOVE 1`.
- [ ] It says "partly moved" and that the link stayed. `t.txt` is now in `E:\dsize-move\trip`, and `C:\dsize-test\trip\link` is still there.
- [ ] `restore last`, then `RESTORE 1`: `t.txt` is back in `C:\dsize-test\trip`.
- [ ] Do the same with the folder `priv`, which has no link: it says "1 of 1 moved", and the folder is gone from C:.

- [ ] If your second drive is FAT32 (dsize shows a line "FAT32 drive"): `ls`, then `copy <number of zipme> E:\dsize-move`. It asks y/N, not for a phrase. After `y`, `zipme` is on both drives.

## 9. The right programs start
- [ ] In PowerShell type `copy C:\Windows\System32\calc.exe C:\dsize-test\explorer.exe` (a harmless stand-in: the calculator, called explorer.exe).
- [ ] Still in PowerShell, in `C:\dsize-test`, start dsize by its full path, for example `& "C:\Tools\dsize-2.2.2\dsize.cmd" C:\dsize-test`
- [ ] `ls files`, then `show 1`: Explorer opens with the file selected. The calculator must NOT open.

## 10. Undo keeps what you added
- [ ] In dsize: `cd C:\dsize-test`, `rescan`, `ls`. Find the number of `zipme` and type `copy <number> C:\dsize-test\copies`, then `y`.
- [ ] In PowerShell type `"mine" > C:\dsize-test\copies\zipme\mine.txt`
- [ ] In dsize type `undo`. It names `mine.txt`, says "left alone" and deletes nothing.
- [ ] In PowerShell type `del C:\dsize-test\copies\zipme\mine.txt`. Now `undo` asks for its phrase, and the copy goes.

When you are done, close dsize and type `cd C:\; Remove-Item C:\dsize-test -Recurse -Force` in PowerShell, and delete `E:\dsize-move`.

Notes:
