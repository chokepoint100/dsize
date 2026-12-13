dsize 1.16.6 - portable disk space auditor for Windows
====================================================

NEW IN 1.16.3
  restore                          numbered move batches with the first names and from where to where; restore 2
  saving the scan ...              blinking dots while a big scan is saved or loaded
  review fix                       now also searches the disk (moved or renamed after the saved scan)

REVIEW RATINGS (1.16.2)
  rate 3 5 | rate 1-4 d | rate 2 k | rate 3 -   rate items of any list *0 (worst) to *5 (must keep), *K keep, *D delete;
                                   - takes a rating off. Folders too; mem, here and paths work as well
  review                           status: how many of each rating, how many here, missing, size of review.gz
  review *D | review *0 *1 here | review all    rated items as a numbered list (delete all, move 1-3 ..., copy ...)
  delete review *D here | move review *0 to D:\Old | copy review *5 to E:\Best   the same in one line
  review fix | review missing | review forget missing   find ratings of files moved outside dsize again
  The rating shows after the row number in every list (12 *5  1.4 GB ...). Kept in review.gz in the dsize data
  folder, never in your files. dsize move/rename/restore take the rating along; dsize delete removes it.

HUNTER WITHOUT HAND-EDITING (1.16.1)
  hunt new profile "Test hunt"     asks a few questions (folders, name words, types, size, dates, copy or move)
                                   and saves the profile; Enter takes the suggestion, q stops
  hunt edit profile test-hunt      the same questions with your answers; Enter keeps each one
  hunt notepad test-hunt           the file itself; single backslashes, comments and trailing commas are fine,
                                   and a mistake is reported with its line and column
  whouse / whousing                other names for whouses

FASTER (1.16)
  Scans spend less time per file (same results as before, about 1.1-1.3x in tests).
  Loading a saved scan now brings it up to date by itself: Windows keeps a change journal on NTFS
  drives, and dsize lists again only the folders it names (seconds instead of a full scan).
  rescan changes                   do that now;  rescan changes check  also compares with a full scan
  rescan changes off / on          turn the automatic catch-up off or on
  A network drive that doesn't answer in 2.5 s is shown as "not answering" instead of holding up the list.
  python\python.exe tools\bench_scan.py C:\Users\you --versus <old dsize.py>   time 1.16 against an older version

SEAL INTO A NEW FOLDER (1.15.5)
  seal 3 to D:\Sealed\trip         D:\Sealed is made if it is not there yet

PERMANENT DELETE IN SHORT (1.15.4)
  perma 1-3                        delete for good, no Recycle Bin (same red PERMANENTLY DELETE n phrase)

BACK AND FORWARD (1.15.3)
  prev  (or back)                  the view you saw before this one, like Back in a browser
  next  (or fwd)                   forward again;   prev 3 / next 2  several steps

FINISH A MOVE LATER (1.15.2)
  last                             what the last copy / move / paste put where, numbered
  move last D:\Final folder        moves all of it on (MOVE phrase); after  last :  move 1-3 <folder>
                                   Emptied holding folders (_dsize_moved\<date_time>) are tidied away.

COPY, MOVE, CUT AND PASTE IN ONE LINE (1.15.1)
  move 1-3 D:\New folder           straight into that folder (MOVE phrase; restore undoes it)
  copy 2 to "E:\Backup 2026"       checked copy (y/N);  copy mem D:\Sorted  copies the basket
  cut 1-3   then  cd ...  paste     like Explorer: mark, go to the folder, paste (copy 4 + paste copies)
  Tab completes list numbers and folder names, also with spaces. Nothing is ever overwritten.

REPORTS AND SNAPSHOTS (1.15)
  export html                      this folder as a web page: summary, a treemap you can click into
                                   (colour by type or by age), biggest folders and files. Opens in your browser.
  snap save before-cleanup         keep the scan as it is now;  snap  lists them;  snap delete 2
  export tree                      the whole scan as a web page: a tree you open and close, sizes, ratings
                                   and a tick box on every file and folder (1.18). Ticks stay in the browser;
                                   "Save page with ticks" keeps a copy; "Export marks for dsize" then
  import marks                     loads what you ticked as a numbered list:  delete all, move all D:\Old ...
                                   (1.18.2) "Save CSV" in the page: the list shown, the ticked items or
                                   everything, for Excel; type yes in its ticked column, then "Load ticks
                                   from CSV" in the page or  import marks  here
  compare before-cleanup           what grew, shrank, appeared or vanished since then (compare ... html)
                                   One automatic snapshot per drive per day is kept for 10 days (snap auto off).

HUNTER (1.15)
  hunt new Tax papers              make a hunt profile by answering questions: where to look, what to look for
  hunt show tax-papers             the plan only;   hunt tax-papers   runs it: Enter starts, n cancels
                                   Matches are COPIED (originals untouched) to the destination with
                                   hunt_report.html. dsize-hunt.cmd runs a profile from a double-click.
                                   Hunter always runs in a visible window with you there.

SEAL AND UNSEAL (1.15)
  seal 3  |  seal mem to D:\Out\trip   lock files and folders in one .dee file with a passphrase
  unseal D:\Out\trip.dee          open it (any computer with dsize);  unseal trip.dee list  shows what is in it
  seal register                    double-click on .dee files opens dsize (your Windows account only)
  There is NO passphrase recovery: a forgotten passphrase means the files are gone for good.

TIDY (1.17)
  rename 1-20 replace "IMG_" "Trip "   rename many at once; also: number, upper/lower/title, ext lower, tidy,
  rename all "{date} {name}"          templates ({n} {date} {taken} {artist} {title} ...). Preview first, RENAME n.
  undo                             take back the last file operation (rename, move, copy, delete to the Bin ...)
  history                          every file operation, numbered;  undo 3  takes back entry 3
  tweak 1-5 date from name         set modified dates from the name (or: from taken, a date); readonly/hidden on|off
  longpaths                        paths over 260 characters and names other programs trip on
  lock 3  |  unlock 3              lock a folder with a passphrase: it keeps its name, the files are sealed inside
  lock register                    right-click: Unlock with DSIZE on locked folders, Relock with DSIZE on
                                   unlocked ones from the lock log (dsize-unlock.cmd / dsize-relock.cmd)
  lock list | relock 2 | lock remove 2   (1.18.1) your locked folders, lock again, take a lock away for good
  props 1-5                        (1.18.1) modified, created, taken dates, read-only, hidden, type and
                                   the app it opens with (then tweak)
  safepoint                        Windows restore point (run as admin); safepoint auto on = before system changes


  whouses 3 | whouses "D:\x\a.docx"  (1.14.7) which programs have it open;  close 1 | end 1
  sort size | sort date | sort ext | sort name desc   (1.14.6) re-sort the list on screen
  lookup trip | lookup "test\Trip\a"                (1.14.6) only the matching rows, numbers kept

  ls files deep                    (1.14.3) every file in this folder and all sub-folders, one numbered list

REVIEW AND KEEP (1.14.1)
  mem add 4  |  mem add D:\Old\Trip  folders can go in mem too
  mem label 1-3 keep               label what you want (keep, maybe, ...);  mem label 2 -  takes it off
  mem @keep                        show only those;  @keep works wherever mem takes numbers
  mem keep @keep to D:\Managed     copy + check every byte, then originals to the Recycle Bin (KEEP n)
                                   mem then points at the kept copies; next time 'to' can be left out
  ... by source | by type | by date | by {type}/{yyyy}   sub-folders at the destination (1.14.7: flat by default)
  layout type                      remember a default layout (layout reset = by source)
  collect move mem to D:\Managed   move the originals instead (MOVE phrase, restore undoes)

RECYCLE BIN AND HELP (1.14)
  bin                              the Recycle Bin: newest first, size, when deleted, where from
  bin restore 2  |  bin restore 1-3 to D:\Back   put back (never overwrites: name (2))
  bin delete 3                     delete for good (PERMANENTLY DELETE phrase)
  bin flush  |  bin flush C:       empty it (shows totals first, EMPTY BIN n phrase)
  help = the common commands,  help adv = every command,  help <command> = one in detail

No install needed. Python 3.11 is included in the "python" folder.
Unzip anywhere (C:\myscripts\dsize, a USB stick, ...) and keep the folder together.

GATHER FILES, MEM BASKET, MKDIR, RENAME (1.13)
  mem add 1 3 5                    put files in the basket (kept until mem clear)
  mem paste                        copy them into the folder you are in (every copy checked by SHA-256)
  mem move   /  mem delete 2       move them here (MOVE phrase, restore undoes) / delete originals
  mem trace                        where each one came from and is now; finds moved files by content
  hash mem | open mem 2 | show mem 1   mem works as the input of any command
  collect mem to D:\Trip           copy into one folder (move, tree, fast options); nothing is overwritten
  bridge mem to D:\View            links to the originals (symbolic link, hard link, junction or
                                   shortcut); symbolic links need Developer Mode or admin.  unbridge last
  mkdir Trip 2024  |  rename 3 New name

COLOURS (1.12.8)
  Hints and help (1.13.1): commands in their family colour, numbers in the row colour, other words in
  the 'explain' colour (colours set explain <colour> changes it).
  colours                          every colour dsize uses, with its values and readability on black
  colours set row violet           change one (#RRGGBB or a name); shows a preview, y keeps it
  colours preview classic          try a built-in palette (default, classic = the 1.12.7 look, bright)
  colours load my-colours.txt      a palette file, or the text dsize-colours.html (in this folder) copies
  colours save                     write your colours to Documents\dsize_reports\dsize-colours.txt
  colours reset                    back to the defaults.   --plain / NO_COLOR still turn colour off.
  Folders in ls: share, bar and name amber above 5% of their folder, red above 25%.
  Drives: the whole line amber at 75% full or more, red at 90% or more (1.12.9).

CMD WINDOW LOOK AND WINDOWS TERMINAL (1.12.7)
  console dark | reader | campbell | large   font, size and colours of the classic cmd window, for that
                                   window only while dsize runs (nothing saved to Windows). Remembered for
                                   the next starts; console off stops it, console reset puts the window back.
  console fonttest                 shows every fixed-width font on this PC with Dee's eyes and box lines,
                                   and says which draw them all.
  wt test                          why a double-click stayed in cmd instead of Windows Terminal.
  wt now                           open dsize here in Windows Terminal (this window stays).

SYSTEM AND APP FILES ARE LEFT OUT (1.12.6)
  dupes, similar, empty, inactive and old skip files that could break
  Windows or a program if a copy were removed:
    folders  Windows, Program Files, ProgramData, AppData, Recycle Bin,
             System Volume Information, Recovery, Boot, WinSxS, System32,
             node_modules, site-packages, .git ...; any folder holding a
             program (an .exe next to a .dll, dsize's own folder too)
    files    .dll .sys .exe .msi .msp .msu .cab .inf .cat .mui .ocx .drv
             .ini .config .manifest .reg .pol .dat (NTUSER.DAT) .jar .so ...
  The summary says how many were skipped. Add the word  system  to include
  them:  dupes all system   empty all system   inactive 2y system
  Deleting or moving one still needs the typed phrase, and the
  confirmation shows a red SYSTEM/APP FILE warning.

LIMIT ANY LIST (1.12.5, type  help limit)
  Add  limit [t|b] [s|a|d|n|f|p] [number]  to any list command:
    t = top (default)  b = bottom
    s = size  a = age (top = oldest)  d = date (top = newest)
    n = name  f = file count  p = path
    inactive 2y limit t s 15   the 15 biggest folders untouched for 2 years
    inactive 6m limit b a 10   the 10 most recently touched of them
    ls limit 5                 the first 5 of ls
    dupes all limit t s 3      the 3 groups that free the most (whole groups)
  Any order, anywhere on the line. The picked rows are numbered 1, 2, 3 ...
  and the line under them says  showing 15 of 212.

COLOURS FOR NUMBERS (type  colours  inside dsize to see them)
  Each kind of number has one colour, everywhere in dsize:
    list row numbers   sky blue      the numbers you type: 7, open 7, delete 1-5
    group numbers      yellow        dupes/similar groups: dupes clean 2
    view codes         white on purple badge   list title line and goto list: goto ngq
    sizes              mint          every size column
    file counts        orange        how many files a folder holds
    dates              periwinkle    newest file / last changed
  The "Next:" hints and help show their numbers in the same colours.
  In ls, big folders also get a yellow (over 5%) or red (over 25%) share,
  bar and name. plain on (or --plain) turns all colour off; NO_COLOR and
  output to a file are plain too.

START
  Double-click dsize-admin.cmd   run as Administrator (most complete scan)
  Double-click dsize.cmd         run without admin rights
  Both open in Windows Terminal when it is installed (otherwise in a normal
  console window). Type  wt off  inside dsize to keep the normal window.
  No administrator rights on this PC? Windows asks for an administrator's
  name and password. Without one, choose No and use dsize.cmd: it works the
  same, but folders it can't read are counted as unreadable.
  Both show every connected drive (size, used, free, last scan) and ask which to scan:
    1         drive number 1
    C E       drives C: and E: (letters or numbers, several allowed)
    all       every drive that is ready
    D:\Photos a single folder
    Enter     C:
  If a drive was scanned before, you can reuse that scan instead of waiting.

  From a terminal in this folder you can skip the list
  In PowerShell, start with a dot and a backslash:  .\dsize --version
  (dot, backslash, dsize). Without the dot PowerShell says "not recognized".
  Command Prompt (cmd) needs no dot:  dsize --version
    dsize D:\                    scan one drive or folder
    dsize C:\ E:\                scan several
    dsize C:\ --load             reopen the last scan without rescanning
    dsize C:\ --min 5            index files >= 5 MB (default 10)
    dsize --version              show the version (or type  version  inside dsize)
    dsize --theme-test           check colours, glyphs and Dee in this window

LOOK AND FEEL (new in 1.10)
  dsize starts with a short DSIZE animation (any key skips it), and Dee the
  robot vacuum cleans the progress bar while a scan runs. It adapts itself:
    Default: full colour, Unicode Dee (◕‿◕), animation.
    In a classic console window whose font has no round eyes (Consolas,
    Lucida Console), Dee looks like (o_o) instead of showing boxes.
  Inside dsize (remembered for next time):
    anim off / anim on / anim        animation off (nothing moves, one plain
                                     progress line), on, or switch
    glyphs ascii / glyphs unicode    Dee as (o_o) or (◕‿◕)
    glyphs auto                      let dsize choose again
    plain on / plain off / plain     plain text: no colour, no animation
    wt off / wt on                   double-click opens the normal window /
                                     Windows Terminal
  Options (add after dsize, or keep them in DSIZE_OPTIONS, see below):
    --plain        no colour, no animation, plain text
    --no-splash    skip the start-up animation
    --glyphs ascii / --glyphs unicode
    --no-anim      no animation (anim on inside dsize brings it back)
    --no-wt        stay in the normal console window (no Windows Terminal)
    --console dark use a console preset (dark, reader, campbell, large, off)
    --tab / --no-tab   Tab completion on/off
  To keep an option for double-click starts, run once in Command Prompt:
    setx DSIZE_OPTIONS "--no-splash"       (setx DSIZE_OPTIONS "" to clear)
  Tab completes commands, folder names (cd Prog<Tab>), paths and drive letters.
  Inside dsize, type  theme  to see what this window supports.

Inside dsize type  help . Main commands:
  drives        list connected drives again
  drive E       switch to drive E (or: drive 3, drive E:\Photos); add --rescan to rescan
  f:\  or  D:\Photos   a drive or folder typed on its own goes there (like drive)
  rescan        scan the folder you are in again, with everything under it
                (1.12; same as refresh). rescan all = the whole scan again,
                rescan drive = the whole drive. rescan changes = only what
                Windows' change journal says changed (1.16). diff compares
                with the last full scan.
  admin         open dsize again as Administrator on this drive (complete scan)
  media                  list video, audio and photo files here, biggest first
    media video            only videos (also: music, photos)
    media video 1GB        videos of 1 GB and up
    media photos *2019*    photos with 2019 in the name
    media music new 100    newest 100 music files
    media 3y               media not touched for 3+ years
    media all              also include Program Files, Windows and AppData
  docs                   list documents here (pdf, word, excel, ppt, text), biggest first
    docs pdf               only PDFs (also: word, excel, ppt, text - several allowed)
    docs invoice           file NAME contains "invoice"
    docs contains budget   search INSIDE the documents (all words must appear)
    docs word contains "annual report"    exact phrase, Word files only
    docs excel 3y new      spreadsheets untouched for 3+ years, newest first
  meta 3                 show file #3's metadata (camera, date taken, artist, length, author, pages...)
  media details          media list with a metadata line under each file (also: docs details)
  media photos with camera=canon year=2019     search by metadata (all conditions must match)
  media music with artist="pink floyd"         media video with duration>10m width>=1920
  docs with author=chokepoint pages>10            media with holiday   (word in any field)
  play 1      play/open item 1 from the last list in its default app
  play 1-10   several audio/video files play as a playlist (play all = whole list)
  open 3      open item 3 of ANY numbered list (top, find, old, hogs, media, docs,
              match, ls...): a file opens in its default app, a folder in Explorer
  show 3      open Explorer where item 3 is, with it selected (files and folders)
  open "D:\x\report.pdf"    show "D:\x\report.pdf"    also work with a path
  match 2                find exact copies of file #2 from the last list (by content, SHA-256)
  match 2 in here        ... only in the current folder (or: in 3, in D:\Backup)
  match "C:\x\a.mp4"     ... any file by path
  mem add 1 3 5-7        remember files (from any list, or by path) - kept between sessions
  mem                    show remembered files       mem remove 2  /  mem clear
  mem cd 1               go to the folder of remembered file 1 (after mem:
                         1 or cd 1 does the same; open 1 / show 1 / hash 1 work)
  mem check              look for copies of ALL remembered files in the folder you are in
  mem check in all       ... in the whole scan (or: in 3, in D:\Backup)
  cd 1,1,3               dive several levels at once (#1, then #1 inside it, then #3)
  up 2                   go up two levels
  home                   back to the root of the scan (also: cd home, cd /)
  ls, cd <#>, up, top, old, find *.iso, ext, age, hogs, info
  3  or  ..              a list number on its own goes into that folder; .. goes up
  ls files               the files directly in this folder, numbered (open 3,
                         show 3, hash 3 work on them); ls files name = A to Z
  tree                   the folder you are in as a tree, 3 levels deep, every
                         folder numbered top to bottom; folders with more below
                         end in \... ; type a number to go in, .. to go up, ls to
                         go back to the size list. tree levels 2 = 2 levels,
                         tree all = every folder, tree deep = the old view
  xtree                  leave the tree view: back to the normal size list
  goto f7b               every list gets a 3-character code for this run, shown
                         at the end of the list's first line (1.18.2; before: in the prompt)
                         goto f7b brings that list back with its numbers working.
                         goto on its own lists the recent codes. Codes are
                         a white-on-purple badge so they stand out.

FIND AND CLEAN (new in 1.12)
  scour tax              folders whose NAME contains "tax", in the whole scan
    scour tax 2023         both words      scour "old photos"   exact phrase
    scour tax exact        name is exactly "tax"      scour tax in here
  inactive 12m           folders where no file changed for 12 months (2y, 18m, 90d)
  old 6m                 big files untouched for 6 months (old 2 = 2 years)
  empty                  empty folders here (empty all = whole scan); folders
                         holding only empty folders count too. Checked on disk
                         first. empty all near = also only desktop.ini/Thumbs.db
  dupes                  identical files here (1 MB and up), by content.
                         The newest copy in each group is kept (star).
    dupes all min 50MB     whole scan, 50 MB and up
    In the dupes list group numbers are yellow and row numbers sky blue.
    dupes keep 3           keep row 3 instead
    dupes keep group 2 copy 3    copy 3 of group 2 (or: dupes keep 2.3)
    dupes keep old         keep the oldest copy in every group (new = newest,
                           short = shortest path, long = longest path)
    dupes keep new 2-4     ... only in groups 2 to 4
    dupes keep in D:\Photos   keep the copy in that folder (any part of the path)
    dupes clean            send the other copies to the delete confirmation
  similar                files that look like copies by name: Report (1).pdf,
                         Copy of Report.pdf ... nothing is selected for you
  offenders              one screen: biggest files, fullest folders, space
                         hogs and the Recycle Bin
  diff          what grew or shrank since the previous scan of the same drive
  print [name]  save the last list as a .csv + a .txt checklist (Documents\dsize_reports)
  ticked        load the lines you marked [x] in the newest checklist
  delete 1 3 5-7         send items from the last list to the Recycle Bin
  perma 2                delete without the Recycle Bin (old: delete 2 --permanent)
  move all               move items to <drive>:\_dsize_moved\<date_time>\
  restore                list / undo moves

SPEED, HASH AND DISK TESTS (new in 1.11)
  hash 3                 SHA-256 of file #3 (also: hash 3 md5 / sha1 / all, or a path)
  hash 3 <expected>      check it against a value from a website: matches or NOT
                         (MD5, SHA-1 or SHA-256, picked by length). A .sha256 / .md5
                         or SHA256SUMS file next to the file is checked by itself.
  diskinfo               drive details where you are: model, NVMe/SATA/USB, SSD or
                         HDD, TRIM, file system, cluster size, space, temperature
  bench                  disk speed test here (256 MB test file, asks first);
                         bench full = 1 GB. Writes ONLY its own temporary file
                         _dsize_bench_<random>.tmp and deletes it afterwards.
  bench history          past speed tests side by side, to compare drives
  threads 8 / threads auto   how many folders a scan reads at once (next scan).
                         auto: network drives 8, local drives 1. --threads 8
                         does the same for one run.

SAFETY
  - Scanning never changes anything. bench writes only its own new temporary
    file (never in OneDrive/Dropbox folders, never over an existing file) and
    removes it, also after Ctrl+C.
  - delete/move show the full list and only run after you type the exact
    phrase shown (e.g. DELETE 3, PERMANENTLY DELETE 3, MOVE 3).
  - Always refused: drive roots, Windows, Program Files, ProgramData\Microsoft,
    Windows.old, Recycle Bin, pagefile/hiberfil, user profile and main user
    folders (Desktop, Documents, Downloads... - items inside them are fine),
    files marked System, and files or folders changed since the scan
    (folders are measured again before each delete or move).
  - OneDrive, Dropbox, Google Drive, iCloud Drive, Box: deleting there also
    deletes the cloud copy on every device. dsize warns and the phrase ends
    in EVERYWHERE (e.g. DELETE 3 EVERYWHERE).
  - USB sticks and network drives have no Recycle Bin: the phrase is
    PERMANENTLY DELETE n.
  - Read-only files (or folders holding them) get a red warning and the
    phrase includes READ-ONLY (e.g. DELETE 1 READ-ONLY).
  - The confirmation shows which list the numbers came from.
  - Every action is logged in %LOCALAPPDATA%\dsize\actions.log
  - Use Disk Cleanup / DISM / Settings > Apps for the system items dsize refuses.

Scan data lives in %LOCALAPPDATA%\dsize (delete that folder to reset).
