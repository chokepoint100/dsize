# dsize 1.14.3 Windows test

This takes about 3 minutes. Use `dsize-portable-1.14.3.zip`; `version` says dsize 1.14.3. This zip includes 1.14.1 and 1.14.2, so their sheets can be run with it as well.

- [ ] Go to `D:\dsize-test` and type `ls files`. Because there are only sub-folders here, it says so and suggests `ls files deep`.
- [ ] `ls files deep` lists every file in the sub-folders as one numbered list, biggest first, with paths like `Trip\a.jpg`. The header says "N files in and below D:\dsize-test".
- [ ] `show 1` opens Explorer at that file. `mem add 2` remembers the second file.
- [ ] `ls files deep name` sorts the list A to Z, and `ls files deep new` puts the newest first.
- [ ] `ls files deep limit t s 5` shows the 5 biggest files and adds a view code.
- [ ] On a folder that has a program in it (for example, the dsize folder itself), `ls files deep` says how many system/app files were skipped. `ls files deep system` includes them.
- [ ] On a big folder (for example `C:\Users\<you>`), a progress line runs while it walks. Ctrl+C stops it and keeps the files found so far.
- [ ] Plain `ls files` in a folder that has files lists only the files directly in it, as before.
