# dsize 1.11 Windows test

About 15 minutes. Mark each line OK or X, and paste what you saw for anything marked X. If the 1.10.3 sheet is not done yet, do that one first: 1.11 keeps 1.10.3's look unchanged.

Setup: unzip `dsize-portable-1.11.zip` to a new folder, for example `C:\myscripts\dsize-portable-1.11`. Commands below work the same in cmd, PowerShell 5.1 and Windows Terminal. In PowerShell, start dsize with `.\dsize` (dot, backslash). In cmd, type `dsize`.

## 1. Scan header

- [ ] Start `dsize C:\` (not as Administrator). Type `version`: it says dsize 1.11.
- [ ] The line above the scan names the drive type, for example `local disk · SSD (NVMe) · 1 thread`. Paste the line.
- [ ] Type `diskinfo`. Paste all lines. Check that Device, Bus and media (SSD or HDD), Volume and Space look right for your C: drive. Temperature may say "not reported"; that is OK.
- [ ] If you have a USB stick or second drive: `drive E` (its letter), then `diskinfo`. Paste the Bus and media line.

## 2. Are threads faster on your PC?

This decides the default for local drives, which is 1 thread for now (see the notes).

- [ ] Quit dsize. In the dsize folder, type: `python\python.exe tools\bench_scan.py C:\Users`
  It takes a few minutes and only reads. Paste the whole result. The last line should say "identical totals in every run".
- [ ] Optional, on an HDD or USB drive: the same with its letter, for example `python\python.exe tools\bench_scan.py E:\`

## 3. Hash

- [ ] Start `dsize C:\`, type `top`, then `hash 1`. A SHA-256 line appears. For a big file, Dee moves along a bar while it reads.
- [ ] Type `hash 1 all`: MD5, SHA-1 and SHA-256 lines.
- [ ] Type `hash 1` followed by a space and 64 zeros. It says does NOT match, and shows the expected value.
- [ ] Optional: a downloaded file that comes with a `.sha256` file or a SHA256SUMS file next to it. `hash "<path to the file>"` says it matches that file.

## 4. Open and show from any list

- [ ] `top`, then `open 1`: the file opens in its default app. `show 1`: Explorer opens with the file selected.
- [ ] `ls`, then `open 1`: Explorer opens inside that folder, and dsize says "opening folder". `show 1`: Explorer opens with the folder selected.
- [ ] `hogs`: rows now have numbers. `show 1` opens Explorer there.
- [ ] `docs pdf`, then `open 1`: the PDF opens. `media`, then `show 2`: Explorer with it selected.
- [ ] Copy any file of 20 MB or more (a video is fine) into `C:\dsize-test`. Quit, start `dsize C:\dsize-test` (a quick folder scan) and type `top`. Delete that copy in Explorer. Type `open 1`: dsize says item 1 is no longer there. Type `show 1`: Explorer opens on C:\dsize-test.
- [ ] Start `dsize-admin.cmd`, `top`, `open 1` and `show 1`: both still work as Administrator.

## 5. Disk speed test

- [ ] `cd C:\dsize-test`, then `bench`. It names the size (256 MB) and asks Start. Type `y`. Dee runs with speed lines for each test, then four result bars. It ends with "bench done · temporary file removed". Paste the result.
- [ ] In Explorer, C:\dsize-test has no `_dsize_bench` file left.
- [ ] `bench` again, and press Ctrl+C during the test: "bench stopped · temporary file removed", and no file is left.
- [ ] `cd` to a folder inside OneDrive, then `bench`: refused, because the file would be uploaded.
- [ ] Optional: `bench` on a USB stick or second drive, then `bench history`: both runs side by side.

## 6. Still the same

- [ ] `anim off`, then `bench`, `y`: one plain progress line, nothing moves. Then `anim on`.
- [ ] `threads`: it says auto, and what that means here. `threads 8`, then `rescan`: header says 8 threads. `threads auto` to go back.
- [ ] `delete 1` after `top` in C:\dsize-test: the red typed confirmation as before. Type `no`.

## Notes

- Threads: on Linux, 8 threads were 3.7 times faster when folders come from a slow network, but up to 5 times slower on a fast local disk. So for now local drives use 1 thread and network drives 8. Your result in section 2 decides the Windows default.
- Not tested before this sheet: everything that talks to Windows itself (drive details, the unbuffered speed test, Explorer selecting a file, opening files as Administrator).
