# dsize 2.2.3 Windows test (find without certain folders)

Unzip `dsize-portable-2.2.3.zip` into a NEW folder. About 5 minutes. It holds everything from 2.2.2 as well; the 2.2.2 sheet is separate.
Nothing here changes a file. `find` lists files of 10 MB and more, as before. Mark OK or X, and for X note what you saw.

Start dsize, scan your user folder, and go into Downloads. Use your own folder names where these differ.

- [ ] `version` says dsize 2.2.3.
- [ ] `find .mp4`: note the number of matches.
- [ ] `find .mp4 exc <full path of a subfolder>\` (with the backslash at the end): nothing from that folder is in the list. A line below the total says how many were left out.
- [ ] The same with only the name: `find .mp4 exc old_download_reviewbeforedelete` gives the same list.
- [ ] Two folders: `find .mp4 exc <folder 1>, <folder 2>`. Neither is in the list. Also without the comma.
- [ ] A folder with a space in its name, without quotes: it is left out.
- [ ] A misspelled folder: `find .mp4 exc nosuchfolder` says there is no such folder, and lists nothing.
- [ ] `find .mp4 exc ` and the first letters of a folder, then Tab: the name is completed.
- [ ] `show 1` opens the first file of the list on screen.
- [ ] `help find` is clear.

Notes:
