# dsize 2.0.1 Windows test (quit safety, dupes with different names)

Unzip `dsize-portable-2.0.1.zip` into a NEW folder. Your settings and scans carry over. About 10 minutes. Mark OK or X, and for X note what you saw.

## 1. Quitting needs a yes
- [ ] Start dsize, type `q` and Enter. It asks `Leave dsize? Type y and Enter to quit - Enter alone stays`. Press Enter: `Still here.` and the prompt is back.
- [ ] `q` again, answer `n`: still here. `exit`, answer `q`: still here.
- [ ] Press Ctrl+C at the empty prompt: `(Ctrl+C - nothing is running. To leave dsize type quit)`, dsize stays open.
- [ ] Start a scan of a big folder (`rescan all`) and press Ctrl+C during it: the scan stops, dsize stays open.
- [ ] `quit`, answer `y`: dsize closes. Start again, `quit y`: closes without asking.

## 2. Dupes in the folder from your screenshot
Open the folder where you saw the kk19 / kk29 group (for example `cd D:\Alpha_Files\alphaandroid_share\...`).
- [ ] `dupes`. A group whose copies have different names (like kk29 and kk19) now says `same content, 2 different names · 2 kept` in its header, and has TWO stars: the newest kk29 and the newest kk19.
- [ ] Check it really is the same content: `hash <row of kk29>` and `hash <row of kk19>` show the same SHA-256. (If they differ, that is a bug: send both lines.)
- [ ] `dupes star <a row with no star>`: that row gets a star, the header says `3 kept`. `dupes unstar <that row>`: the star goes.
- [ ] In a group with one star, `dupes unstar <the starred row>`: refused, "only star ... every group keeps at least one copy".
- [ ] `dupes keep one`: one star per group again. `dupes keep names`: back to one per name.
- [ ] `dupes names`: kk29 and kk19 are now in separate groups (only copies that share a name are grouped), and a line counts the copies "with a name of their own" left out.
- [ ] `dupes show 14` (or the group that showed only one row): does it show both rows now? If you again see a group with a single row, take a screenshot and scroll up a little.
- [ ] Optional, on test copies only: `dupes clean 3` lists only the copies without a star. Answer anything but the phrase to cancel.

## 3. Nothing else moved
- [ ] `version` says dsize 2.0.1. `top`, `old 2y`, `export html` work as before.
