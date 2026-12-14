# dsize 1.12.9 Windows test

About 2 minutes. Unzip `dsize-portable-1.12.9.zip`; `version` says dsize 1.12.9. Mark each line OK or X.

- [ ] Drive list at start: C: (91%) is red from `1` to the date, the whole line. D: and E: (75%) are amber the whole line. Drives under 75% look as before (violet number, cyan sizes, periwinkle bar).
- [ ] Inside dsize type `drives`: the same colours.
- [ ] `ls` on C:\: Users (over 25%) has its %, bar and name all red; Program Files, ProgramData etc. (5-25%) have %, bar and name all amber; small folders keep the periwinkle bar.
- [ ] `colours`: the legend explains both rules (folders 5% / 25%, drives 75% / 90%).
- [ ] Optional, in a classic cmd window with Tab completion: the red C: line is easy to read.
