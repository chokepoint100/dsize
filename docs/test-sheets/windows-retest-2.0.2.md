# dsize 2.0.2 Windows test (stars and goto, more / all, unzip)

Unzip `dsize-portable-2.0.2.zip` into a NEW folder. About 10 minutes. Mark OK or X, and for X note what you saw.

## 1. Stars stay as you set them
- [ ] In the kk folder: `dupes`. Note the view code on the title line (e.g. `(f7b)`).
- [ ] `dupes unstar <a starred row>` in a group with 2 stars, then `ls`, then `goto <that code>`: the star is still gone.
- [ ] `dupes star <that row>` again, `ls`, `prev` (or `goto <code>`): the star is back, because you put it back.

## 2. More and all
- [ ] `dupes` in a folder with more than 20 groups: the last line says `... N more groups - more (next 20 groups) | all (every group) ...`.
- [ ] `more`: groups 21-40 (row numbers go on counting). `more` again until it says it was the last group.
- [ ] `all`: every group in one list.
- [ ] A long list of another kind, e.g. `ls files` in a big folder (50 shown) or `top 10`: `more` shows rows 51-70 (or 11-30), numbered on. `more 5` shows the next 5.
- [ ] `show <one of the new numbers>` opens Explorer on the right file (the one you see with that number).
- [ ] `all`: the whole list, numbered 1 to the end, ending `all N rows`.
- [ ] `help more` and `help all` show what they do.

## 3. Unzip (use a test folder with copies of a few zips)
- [ ] `cd` to the folder, `unzip`: a numbered list of the zips, each with its file count, size and `→ Name\`. A zip that holds a folder with its own name says "its own folder inside is not doubled".
- [ ] Each zip is now a folder next to it with its files (open one in Explorer: `show <#>` after `ls`). No `.dsize-partial-` folder is left.
- [ ] At the end dsize lists the zips that unzipped OK and asks for the typed phrase. Type something else: the zips stay.
- [ ] `unzip` again: every zip says "already unzipped: all N files are in Name with the same size" and asks s / r / n. Answer `n` once: it makes `Name (2)`. Answer `r` once: after a y, the old folder goes to the Recycle Bin and a fresh one is made. Answer `s!`: the rest are skipped.
- [ ] This time type the phrase: the zips go to the Recycle Bin (`undo` would bring them back).
- [ ] (Optional) A zip with a password, or a damaged zip: named with the reason, nothing unpacked.

## 4. Nothing else moved
- [ ] `version` says dsize 2.0.2. `q` still asks before leaving.
