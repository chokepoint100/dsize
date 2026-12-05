# dsize 1.11 Windows test - results (Chokepoint Labs, 2026-12-05)

All sections OK. Notes from the pasted output:

- Scan header on C:\: `local disk · SSD (NVMe) · 1 thread · 435.2 GB used`.
- diskinfo C:\: XPG SPECTRIX S40G, NVMe, SSD, TRIM on, NTFS, 47 °C. F:\: Kingston DataTraveler 3.0, USB removable, FAT32.
- bench C:\dsize-test: seq write 475 MB/s, seq read 585 MB/s, 4K read 23 MB/s (5,592 IOPS). F:\ (USB): write 19 MB/s, read 120 MB/s, 4K write 10 IOPS.
- hash, hash all, hash with 64 zeros: OK. A 74-digit value gave "number 0 is outside 1-30" (fixed in 1.12: says the length is wrong).
- open/show after the file was deleted: "item 1 is no longer there", show opens the folder. OK.
- Typing `f:\` at the prompt: "Unknown syntax" (fixed in 1.12: a drive or folder typed on its own goes there).

## Thread benchmark (tools/bench_scan.py)

| Drive | 1 | 2 | 4 | 8 | 16 | Totals |
|---|---|---|---|---|---|---|
| C:\Users, NVMe SSD (164.5 GB, 522,695 files) | 1.00x | 1.28x | 1.44x | 1.42x | 1.39x | "differ" in every run, also 1 vs 1 thread |
| E:\, Storage Spaces SSD (1.3 TB, 274,327 files) | 1.00x | 0.58x | 0.51x | 0.54x | 0.48x | identical |
| F:\, USB stick (8.0 GB) | 1.00x | 1.17x | 1.05x | 1.02x | 0.89x | identical |

- C:\Users "TOTALS DIFFER": the second 1-thread run already differed from the first, so the profile was changing while the test ran (Temp, browser caches), not a threading fault. 1.12's bench_scan says so, and `--selfcheck` checks the thread counts on a folder nothing else touches.
- Default for local drives stays at 1 thread: 1.44x on one SSD and 0.5x on another did not justify a change.
