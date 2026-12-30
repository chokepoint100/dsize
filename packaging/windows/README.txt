dsize 2.2.5 - portable disk space auditor for Windows
===================================================
By Chokepoint Labs. Free software under the MIT License (LICENSE.txt).

dsize shows what fills your disk, finds clutter (big and old files,
duplicates, empty folders) and helps you clear it safely.
Scanning only reads. Nothing is moved or deleted until you have seen the
full list and typed a confirmation phrase.
Everything stays on your PC: dsize sends nothing anywhere.


START
  No install needed. Python is included in the "python" folder. Unzip
  anywhere (C:\Tools\dsize, a USB stick, ...) and keep the folder together.

  Double-click dsize.cmd         start dsize (no admin prompt)
  Double-click dsize-admin.cmd   start as Administrator (most complete scan)

  dsize lists your drives (size, used, free, last scan) and asks which
  to scan:  Enter = C:,  1 = drive number 1,  C E = two drives,
  all = every drive,  D:\Photos = one folder.
  A drive scanned before can be reopened from its saved scan.

  No administrator rights on this PC? Windows asks for an administrator's
  name and password. Choose No: dsize keeps working, and folders it can't
  read are counted as unreadable.

  Both launchers open dsize's own window: a terminal that comes with dsize,
  with its own colours, header and icon (64-bit Windows 10 2004 or newer).
  If it can't start, dsize uses this PC's Windows Terminal, or else the
  classic window. Nothing is installed, and this PC's own terminal is not
  changed. To choose:  terminal own  |  terminal pc  |  terminal classic

  From a terminal in this folder:
    dsize D:\              scan one drive or folder (PowerShell: .\dsize D:\)
    dsize C:\ E:\          scan several
    dsize C:\ --load       reopen the last scan without rescanning
    dsize --version        show the version
    dsize --help           every start-up option


YOUR FIRST FIVE MINUTES
  3   or   ..            go into folder 3 of the list, or back up
  top                    the biggest files under this folder
  old 2y                 files nobody has changed for two years
  dupes                  exact copies, grouped, biggest waste first
  empty                  empty folders
  export html            a web page of this folder with a clickable treemap
  open 4  /  show 4      open item 4, or show it in Explorer
  delete 2,5             items 2 and 5 to the Recycle Bin (list + typed phrase)
  undo                   take back the last file operation
  help                   the common commands
  help adv               every command, grouped
  help dupes             one command in detail
  welcome                the first-run welcome again

  Numbers work the same in every list:  3   1-5   1,4,7   1-3,8   all


SAFETY
  - delete sends items to the Recycle Bin. perma deletes for good (stronger
    phrase). move keeps a record; restore or undo puts things back.
  - Every delete or move shows the full list and runs only after you type
    the exact phrase shown, e.g. DELETE 3, MOVE 3, PERMANENTLY DELETE 3.
  - Always refused: drive roots, Windows, Program Files,
    ProgramData\Microsoft, Windows.old, the Recycle Bin folder,
    pagefile/hiberfil, user profile and main user folders (items inside
    them are fine), files marked System, and anything changed since the
    scan.
  - OneDrive, Dropbox, Google Drive, iCloud Drive, Box: deleting there also
    deletes the cloud copy. dsize warns and the phrase ends in EVERYWHERE.
  - USB sticks and network drives have no Recycle Bin: the phrase is
    PERMANENTLY DELETE n.
  - Copies are checked by SHA-256 before an original is removed. Nothing at
    a destination is ever overwritten: a second file arrives as "name (2)".
  - history lists every file operation; undo takes one back.
  - seal and lock (passphrase protection) have NO passphrase recovery.
  - For system items dsize refuses, use Disk Cleanup or Settings > Apps.


LOOK AND FEEL
  Dee, the small robot vacuum, cleans the progress bar while a scan runs.
  Inside dsize (remembered for next time):
    anim off | anim on         nothing moves / animation back
    plain on | plain off       plain text, no colour (good for screen readers)
    glyphs ascii | unicode     Dee as (o_o) or with round eyes
    colours                    every colour dsize uses, and how to change them
    zebra on | light | off     faint shading on every other row of a list
    terminal look <name>       own window: deepsea, ink, plum or contrast
    terminal size <8-36>       own window: text size (or bigger / smaller)
    help asst on | off         a second window with help for the command in use
    apps                       optional helper apps (7-Zip for .7z / .rar)
    theme                      what this window supports
  Options after dsize, or kept for double-clicks with
    setx DSIZE_OPTIONS "--no-splash"
  --plain  --no-splash  --no-anim  --no-wt  --glyphs ascii  --no-tab


LABS (EXPERIMENTAL, OFF UNTIL YOU SWITCH THEM ON)
  settings labs    features still being tried out, and whether each is on
  Darkroom (sift): rate photos, RAW, videos and music with one key, split
  keepers from rejects, check if FLAC files are really lossless.
  Library (tags, cover, shelve): see and change tags and covers in music and
  films, sort them into Album Artist\Album (Year) or Show\Season 01.
  Free helper apps (optional): mpv, ExifTool, FFmpeg, MKVToolNix. dsize opens
  their official page; you install them, then  apps  pairs them.


YOUR DATA
  Saved scans, settings, history, move records, snapshots, ratings, the
  mem basket and the lock log (never a passphrase) are kept in
  %LOCALAPPDATA%\dsize. Reports go to Documents\dsize_reports.
  To remove dsize, delete this folder and those two.
  Only on request does dsize change Windows settings, for your account only:
  lock register / seal register (right-click and double-click entries;
  undo with lock unregister / seal unregister) and safepoint (restore points).


IN THIS FOLDER
  dsize.cmd, dsize-admin.cmd   start dsize
  dsize-hunt.cmd               run a saved Hunter profile (visible, with you there)
  dsize-unlock.cmd, dsize-relock.cmd   what the right-click entries run
  dsize.py                     dsize itself (one Python file)
  dsize-colours.html           colour chart for  colours load
  tools\bench_scan.py          scan speed test with different thread counts
  terminal\                    dsize's own window: Microsoft's Windows Terminal,
                               unchanged (MIT License, see LICENSE.txt there)
  python\                      the bundled Python 3.11 (PSF License)
  CHANGELOG.md                 what changed in each version
