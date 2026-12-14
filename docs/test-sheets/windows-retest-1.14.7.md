# dsize 1.14.7 Windows test (also covers 1.14.6)

This takes about 12 minutes. Unzip `dsize-portable-1.14.7.zip` and check that `version` says dsize 1.14.7. Mark each line OK or X, and for any X, note what you saw. A screenshot of an X helps a lot.

**Prepare:** use `D:\dsize-test` with a few files in sub-folders, as before. Also have:
- a `.docx` or `.xlsx` file there that you can open in Word or Excel, called `doc` below
- a `.txt` file there that you can open in Notepad

## 0. Collect default is flat again
- [ ] `layout reset`, then `layout`. It says items go all side by side (flat).
- [ ] `collect mem to D:\dsize-test\Flat`, then y. The files land straight in `Flat`, not in sub-folders. `collect mem to D:\dsize-test\Src by source` still makes sub-folders.

## 1. sort (1.14.6)
- [ ] `ls files deep`, then `sort name`. The rows are A to Z and numbered 1, 2, 3 again. The prompt has a new view code.
- [ ] `sort size asc` puts the smallest first. `sort size` puts the biggest first. `sort ext` groups by extension.
- [ ] After `sort date`, `show 1` opens Explorer at the newest file.
- [ ] `ls`, then `sort name desc`, then `cd 1` goes into the folder now listed as 1.
- [ ] `goto <the code before the sort>` brings back the unsorted list.
- [ ] `tree`, then `sort size`, says tree isn't sorted. `sort colour` shows the usage line.
- [ ] Optional: `dupes`, then `sort size asc`. The groups reorder, and each group's copies stay together.

## 2. lookup (1.14.6)
- [ ] `ls files deep`, then `lookup trip`. Only rows with "trip" in the path show, and **they keep their numbers** (not 1, 2, 3).
- [ ] `show <one of those numbers>` opens that same file.
- [ ] `lookup "test\Trip\a"` and `lookup .jpg` both work. `lookup zzz` says no row matches and points to find and scour.
- [ ] A second `lookup` searches the whole list again, not just the last lookup's rows.

## 3. whouses (1.14.7)
- [ ] Open `doc` in Word or Excel. `whouses "D:\dsize-test\<path of doc>"` lists WINWORD.EXE or EXCEL.EXE with a pid, "app window" and the file name.
- [ ] `whouses D:\dsize-test` (the whole folder) finds the same program and says how many files it checked.
- [ ] With the file closed, `whouses <doc>` says no program has it open.
- [ ] Open the `.txt` in Notepad, then `whouses <txt>`. Notepad often does **not** keep a file open, so "no program" is a correct answer here.
- [ ] With `doc` open, `delete <# of doc>` fails, and the error line ends with `whouses "..." shows which`.

## 4. close and end (1.14.7)
- [ ] Type a few words in `doc` without saving. `whouses <doc>`, then `close 1`. It asks y/N, and `n` cancels.
- [ ] `close 1` and `y`: Word asks whether to save. dsize waits up to 10 s, then says it is still running and points to `end`. Choose "Don't save" in Word. A new `whouses <doc>` shows nothing.
- [ ] Open `doc` again, `whouses <doc>`, then `end 1`. A red warning says unsaved work is lost, and the phrase is like `END WINWORD 4120`. Typing `y` cancels. Typing the phrase ends Word.
- [ ] Optional: `whouses C:\Windows\System32\config\SYSTEM` (Windows may not report this one; if it lists programs), any core process (System, svchost ...) is marked "left alone" and `end` on it is refused.
- [ ] Optional: in a cmd window, `cd /d D:\dsize-test\Trip`. `whouses D:\dsize-test\Trip` finds nothing and says an Explorer or cmd window inside the folder can hold it.
