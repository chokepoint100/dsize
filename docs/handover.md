# dsize – project handover (v2.2.7, 2027-01-01)

**What it is:** a disk space auditor for Windows. One Python file, stdlib only, Python 3.11 (3.9-compatible).
Scanning is read-only; `delete` / `move` change files only after a typed confirmation.

**Files:** `dsize.py` (source) and `dsize-portable-1.18.2.zip` (dsize + `tools/bench_scan.py` + bundled Python 3.11.9 x64 from the official PSF NuGet package, pyreadline3 3.5.6 for Tab completion, launchers `dsize.cmd`, `dsize-admin.cmd`, (1.15) `dsize-hunt.cmd` and (1.17) `dsize-unlock.cmd`, (1.18.1) `dsize-relock.cmd`, README.txt). Previous copy on PC: `C:\myscripts\dsize.py`.

## New in 2.2.7 (find sizes, sidecars, Ultra mode)
- `Browser.parseline` makes the command lower case (also for Tab); option words are lowered by each command.
- Ultra mode (setting `ultra`, opt-in, only named in `help adv`, `help ultra` and the manual's command index): `ultra_expand(line, there)` writes the full line before `onecmd` looks at it, so no command knows about it. Tables: `ULTRA_CMDS`, `ULTRA_ARGS` (`_Ux`), `ULTRA_RENAME`. **A new command or option word needs an entry there**; `TestUltra` fails when a command has no short form, or a short form has two meanings.
- Typed phrases: always ask with `typed_form(phrase)` and compare with `typed_ok(ans, phrase)`.
- Assistant: `_asst_live` (thread, Ultra mode only) reads the line while it is typed and writes the full command (`full` in asst-<id>.json). It must not print or swap sys.stdout, hence `_help_text`.
- `find`: `_split_sizes` cuts out min / max, `_find_on_disk` walks the disk. `_exc_node` tries the current folder first for `\name`.
- `CopyClock` (`COPY_CLOCK`) measures copy, hash and read-back; `SlowTip.arm(..., gain, caveat, when)` takes a function for the gain, and `when` may answer "later".
- `sidecar_owners(names)`: the photo of each .xmp file.

## New in 2.2.6 (speed tips)
- `SlowTip.arm(how, gain, caveat, when)` right before the work starts (after the question), `SlowTip.off()` when it ends; `onecmd` resets it. `Live` and `Waiting` ask `take()` while they draw. Add a tip only for a way that was measured to be faster. `typed_with(word, verbs, generic)` builds the line from what was typed.
- Armed in `do_delete`, `_carry_tip` (copy, move, keep), `_dupes_tip` and `scan_tip`. Setting `tips`.

## New in 2.2.5 (sidecars)
- `sidecar_orphans(names)`: the .xmp names in one folder's listing without an owner (when in doubt, it has one). `sidecar_type(p)`: dsize / other / preset / no / None. `do_sidecars` walks the disk, not the scan; a folder that can't be read is skipped whole.
- `hogs xmp` calls `do_sidecars("all ...")`; `clear` calls `do_delete("all")`, so every check and phrase stays. `_sidecars_left(gone)` prints the note after a delete.

## New in 2.2.4 (delete fast)
- `do_delete` picks `_check_fast` + `_delete_fast` (batches of `FAST_BATCH`) or `_check` + `_delete_checked` (looked at again before each; files for the bin `CHECK_BATCH` at a time). Both add what went to `gone`; ratings and mem are updated once afterwards.
- `_forget` only notes the path in `sc.gone_paths`; `drop_gone(sc)` filters the scan's lists once, at the end of the command and before `save_cache`. Filtering per item was what made long deletes slow. `is_under(path, set)` replaces "startswith any of these" loops.
- `recycle_many(paths)`: one Windows call; if it reports a problem, what is still there is sent one by one.
- `Waiting`: the "working" line of a command that prints nothing for a second. `_Capture.write` clears it; `Waiting.lives` counts Live areas on screen; pause()/resume() around anything that reads keys.
- `log_actions(rows)` / `hist_write([hist_rec(...)])` write many lines at once.

## New in 2.2.3 (find ... exc)
- `do_find`: `_split_exc(arg)` cuts at exc / except / exclude outside quotes; `_exc_folders(text)` turns the rest into folder paths (longest text that is a scanned folder wins, so names with spaces work). An unknown folder stops the command: the list feeds move and delete.

## New in 2.2.2 (2.2.1 retest, QC fixes)
- Never delete a whole folder that was copied or sealed: record `file_mark(path)` (size, exact date) before each file is read, then `remove_known(marks, folders)`, then `what_differs(...)` names what stayed. Used by `lock_flow`, `_collect_one`, `move_checked` (undo, restore, holding move) and Hunter. `seal_write` and `copy_folder_verified` fill `marks`.
- `do_delete`: `_check(items, marks)` takes a `disk_mark` of each item, compared again right before its delete; `_dupes_keepers` does the same for the copies that stay.
- `HoldCtrlC`: from the first original removed until the history and the restore batch are written, Ctrl+C only sets `.hit`. `remove_known(..., hold)` then stops before the next file. A partly done move is recorded file by file (`one_moved`, `CopyFailed.moved`).
- `hist_add` saves a list for each folder it records as copy / make / binrestore (`history-lists` in the data folder, 100 MB at most); `made_changed(op)` decides whether undo may delete it.
- Every `os.walk` whose result leads to a delete needs `onerror`. Windows programs: `win_exe(name)`; PATH searches: `which_safe(name)`.
- Assistant window: `asst_rows(text, names)` splits help text into forms ("cmd"), explanations ("text"), options ("sub") and titles ("head"); it relies on the 2+ spaces between a form and its explanation, so keep that in help texts. `asst_lines` wraps, `asst_paint` colours (`ASST_INK`), `asst_page` sets the page colour. `_asst_topic` returns (title, text, rest, names).
- `term_settings()` has the extra colour scheme `ASST_SCHEME`, used through `--colorScheme`.

## New in 2.2.1 (2.2 Windows test)
- Album codes: `_album_codes(infos)` keeps `_lib_codes` (code -> key, files) for the session; `_is_code` / `_album_code_files` turn A01 into the songs on disk, independent of the list on screen.
- `_tags_find` / `_tag_match` / `_tags_replace`; `_pair_split` is the shared `field=value` parser.
- Pictures: `_cover_source(word)` resolves P03 (`_lib_pics`), M01 (`cover_mem_load`, covers\covers.json in the data folder) or a file; `_cover_items` serves both `cover set` and `tags set ... cover=`.
- `do_psterm` / `open_psterm` / `psterm_args`: Windows PowerShell by full path, `-NoExit -Command` with exactly what was typed.

- RAW apart: setting `sift_raw`; `sift_items(files, apart)` builds the items (`twin` marks both halves), `SiftSession.regroup()` switches a live or saved session, `gen` goes up when item numbers change and the page sends it back, so an old page can't rate the wrong file. Sidecars: `xmp_for`, `xmp_is_raws`.
- Assistant: `precmd` -> `_asst_follow` -> `_asst_topic(line)` (title, text) -> `asst_write` to `asst-<id>.json` in the data folder; `dsize.py --asst <id>` runs `asst_view`, which only reads that file and ends when it is gone or the main process has ended. `open_asst` uses dsize's own terminal when the main window does, else a new console.

## New in 2.2 (Labs: Library)
- Opt-in Labs feature `library` (docs/labs.md). `LABS_COMMANDS` maps each Labs command to its feature; `LAB_APPS[..]["labs"]` does the same for helper apps.
- Tag engine before `class Browser` (starts at the `LIB_FIELDS` comment): `tag_info(path)` -> `TagInfo` (fields, pics, `why` = can't be written); `tag_write(path, changes, pic)` builds the new file as parts (`("l", bytes)` new, `("c", off, len)` copied), writes a temporary copy, reads it back, compares the sound, `_swap_in` (ReplaceFileW). Undo data in `tag-undo` in the data folder (at most `TAG_UNDO_MAX` bytes, oldest go first); `tag_undo_run` rebuilds the old file and checks its SHA-256. MKV: `mkv_*` through mkvpropedit.
- `LibraryMixin`: `_tag_apply(items)` is the one place that previews, asks `TAG n` and writes; `_lib_after` keeps lists, scan, mem, ratings and verdicts in step. `shelve` plans in `_shelve_music` / `_shelve_films` and moves with `_collect_run`. History op `tags`.
- Test media: tests/fixtures/library (generated tones and a blue picture).

## New in 2.1.4 (2.1.3 retest)
- Window icon: `_dee_pixels(size, "dsize")` -> `_duo_colour` (Dee in front of the platter; `DUO_LAYOUT` has the window layout and the tighter "tab" one, `TERM_ICONS` the two files; dots for eyes under 24 px). The right-click icons use `_dee_colour`. `term_apply()` writes the icon files only when they are missing.
- The Dee look (`glyphs`) is saved per kind of window: `glyph_key()` = `terminal_glyphs` in dsize's own window, else `glyphs`.

## New in 2.1.3 (dsize's own window)
- `terminal\` in the zip = Microsoft's unpackaged Windows Terminal x64, unchanged, plus `.portable`, `settings\settings.json` and `settings\dee.ico` (`add_terminal` in tools/build_portable.py; version + SHA-256 there; licences in packaging/windows-terminal). Files are not patched, so Microsoft's signature stays valid.
- `term_settings()` is the single source of settings.json (profile, `TERM_LOOKS` schemes + themes). `term_apply()` changes only colorScheme / theme / font.size, and only when chosen in dsize (settings `terminal_look`, `terminal_size`); a file it can't parse is left alone.
- Hand-off: `open_in_terminal` -> `own_check` -> `start_own` -> else `wt_check` -> else this console. `start_own` writes `term-<id>.wait` in the data folder, the new window (`--own-term <id>`, `own_arrived`) renames it to `.ok`; on timeout the starter renames it to `.gone` and a late window closes itself, so there are never two. Two failures in a row for a version + Windows build (`terminal_fail`) skip it until `terminal own`.
- `own_icon()` puts Dee on the title bar / taskbar with WM_SETICON (pseudo console window -> GA_ROOTOWNER) and puts the old icon back at exit.
- Real-window test on GitHub's Windows machine: tools/smoke_window.ps1 (UI Automation text, looks, quit, broken copy falls back).

## New in 2.1.2 (2.1.1 retest + zip + shading)
- `do_zip` -> `_zip_make` (stdlib, ZIP_STORED for `ZIP_STORED_EXT`) / `_zip_make_7z`, into `dest + UNZIP_TAG + xxxx`, then `_zip_check` / `_zip_check_7z`, rename, then the originals go through `do_delete`. `unzip` takes .7z/.rar via `_zip_plan_7z` (`archive_list_7z`, `_ArcEntry`) + `_zip_extract_7z` when `app_ready("7zip")`.
- `LAB_APPS["7zip"]` has `general: True` (shown by `apps` without Labs; `_sift_apps(arg, general)`).
- Zebra: `T.num` marks even rows (`T.shade_pending`), `_Capture.write` calls `T.shade_row`; setting `zebra` (on/light/off), command `zebra`.
- Darkroom sessions per folder: `sift_session_file(folder)`, `SiftSession.load(folder)` walks up, `_sift_saved()`. trueflac codes `mine-lossless` / `mine-lossy` from `verdict_get`.

## New in 2.1.1 (2.1 Windows test)
- Page: buttons (`data-r` / `data-a`, one `act()` for keys and clicks), `#sr` live region, `sift_keys` setting via POST `keys`, ping `closed` -> curtain (also after 2 failed pings).
- Background news: `LabsMixin.precmd/postcmd` set `_labs_busy`; `_labs_announce` prints at the prompt (session.announce), else `notes`. `MpvLink._watch` waits on the process; `_closed_event` fires once.
- `sift rejects`: review entries *D/*0 under `self.cur.path()` + holding batches whose origin (stored as `stamp\torigin` in `sift_rejects`) is under it.
- `pc_profile()` / `app_advice()` / `THIRD_PARTY_NOTE`; verdicts `verdict_get/verdict_set` in darkroom/audio-verdicts.json.

## New in 2.1 (Labs: Darkroom)
- Opt-in experimental features, see docs/labs.md. One code block before `class Browser`, opening with a NOTE FOR CODE REVIEWERS comment: `LABS_FEATURES`, `LABS_PHRASE`, `labs_on/labs_set` (settings `labs`), `LabsMixin` (Browser base). `sift`/`labs` are not `do_` commands: `Browser.default()` calls `_labs_route` first; help gets `_labs_help`, help/help adv a Labs section only when on.
- Partner apps: `LAB_APPS` (mpv, exiftool, ffmpeg: official page + WinGet id), `app_candidates` (apps\ folder, App Paths, PATH, WinGet, Scoop, Program Files), pairing in settings `labs_apps` (path, version, size:quick_hash fp; retested when it changes). Never downloads.
- Viewer: `SiftSession` (items grouped by stem for RAW+JPEG, ratings via `review_put_file`, saved per folder, resume), browser page `SIFT_PAGE` from `sift_server` (127.0.0.1:0, token path, Host check, POST needs X-Dsize token, CSP, Range), mpv via `MpvLink` (JSON IPC, Windows named pipe / Unix socket, input.conf `script-message dsize ...`).
- RAW: `raw_preview` = TIFF IFD walk (`_Tiff`, `_jpegs_in_tiff`), CR3 BMFF (`_cr3_jpegs`), RAF header, scan, ExifTool fallback; orientation added as APP1.
- Audio: stdlib `FlacFile` decoder, WAV reader, `_ffmpeg_pcm`; `audio_slices` -> `power_spectrum` (radix-2 FFT) -> `lossless_verdict` (floor/end-of-sound shelf); `spectrogram_png` via `_png`.
- Split: `_sift_split` uses `_collect` move (MOVE n, verified, restore); rejects holding folder batches in settings `sift_rejects`.

## New in 1.18.2 (1.18.1 feedback)
- View code: `Browser._code_on_title()` (T.vt, colours, no screen reader) -> `set_prompt` leaves it out and `_after_cmd` calls `_title_badge(cap, code)`: DECSC, CUU n, CHA col, badge, DECRC onto the first non-empty captured line; fallback = its own line under the list (off screen, `cap.asked` set by plain_input, no trailing newline, too wide).
- Lock: `LOCK_VERBS` labels "... with DSIZE", `Icon` = `dee_icon_file(verb)` (`dee_icon` / `_dee_pixels` / `_png`: stdlib-drawn PNG-in-ICO). `vol_id` (GetVolumePathNameW, GetVolumeNameForVolumeMountPointW, GetVolumeInformationW) stored as `vol` in locks.json; `lock_log_current()` = load + `lock_log_relocate` (vol_find by GUID, then serial+label over `vol_roots`) + save; used by refresh, note, find, `lock list`.
- `file_type_info(p, is_dir)` (SHGetFileInfoW TYPENAME|USEFILEATTRIBUTES, AssocQueryStringW FRIENDLYAPPNAME), cached per extension; props prints it under each row.
- Tree rows get field 7 = created (`births` from the listing for folders). Page JS: `csvText`, `parseCSV` (comma/semicolon/tab), Save CSV (shown/ticked/all), Load ticks from CSV. Python `marks_from_csv` used by `read_marks_file` for .csv or a header with path+ticked; `_marks_file` also globs dsize-ticked/list/all-*.csv.

## New in 1.18.1 (lock fixes + props, Chokepoint Labs' 1.17 test)
- Lock code is module-level now: `lock_flow(folder, relock)` (shared by `lock`, `relock`, `--relock`), `new_passphrase()`, `unlock_flow` -> `unseal_flow(..., keep_hidden=True)` -> `unseal_read(keep_hidden=True)` leaves the checked files in the hidden `.dee-partial-*` folder; `unlock_into` moves them up all-or-nothing (`_patient` retries PermissionError / winerror 5/32/33 for ~6 s, rollback on failure). No `<stem>_unsealed` folder in unlock any more.
- .dee keeps pax fields `DSIZE.ctime` (Created) and `DSIZE.attr` (read-only/hidden/system); `dee_fixups` puts back folder dates (deepest first), Created (`set_birth`, SetFileTime via `_usn_api` kernel32) and attributes after the manifest check. Older readers ignore them.
- Lock log `locks.json` in the data folder (`lock_log_load/save/find/note/drop`, `lock_state` locked/unlocked/missing). Never a passphrase. `lock list`/`locks`, `relock`, `lock remove`, `lock tidy` (`lock_leftovers`: `LOCKED by dsize_unsealed*` / `.dee-partial-*` compared by size+SHA-256; exact copies to the Bin after y).
- Right-click: `lock_menu_refresh()` writes `Directory\shell\dsize.unlock` and `dsize.relock` with `AppliesTo` = `System.ItemPathDisplay:="<path>" OR ...` from the log (key removed when its list is empty); setting `lock_menu` = on; refreshed after every lock/unlock/remove and at interactive start (fixes the 1.17 entry on every folder).
- `Stamp.finish()` draws the bar at 100% before close (seal, lock, unseal, unlock). `props` in TidyMixin (`item_birth`, `get_attrs`, `taken_time(_meta_for)`; numbers of the picked list kept).

## New in 1.18 (export tree + import marks, Chokepoint Labs)
- `tree_entries(node, files, min_file, file_cap, folder_cap, job, ratings)` -> rows `[parent, name, size, files, date, kind 0 folder/1 file/2 folded, rating]`, parent first (preorder, children by size). Folders from the scan; files listed live with `os.scandir` (no open); a size heap keeps the `file_cap` biggest; the rest fold into one `(N smaller files)` row per folder. `tree_report_html` = `html_page(..., extra_css=TREE_PAGE_CSS)` + `TREE_PAGE_HTML` + JSON blocks `tv-meta`, `tv-data`, `marks` (`{"t": ms, "marks": [row indexes]}`) + `TREE_PAGE_JS` (typed arrays, CSR children, virtual rows 24 px, sticky number columns; Save page = the page's own HTML captured at load with the `marks` block replaced; localStorage key `dsize-marks-<id>`; Export marks = `{"dsize_marks": 1, id, root, made, items: [{kind, path, size, mtime, rating}]}`).
- `read_marks_file(fn)` reads either format as untrusted data (type checks, absolute drive/UNC paths only, no `..`/control chars, 500k items, 1 GB). `Browser.do_import` checks each item on disk (lstat), lists changed/missing, drops items under ticked folders, `remember("marks <file>", rows)`; folder rows carry the page's newest date so `_check` refuses changed folders. `downloads_dir()` (User Shell Folders, Downloads GUID).

## New in 1.17 (tidy release)
- History: `hist_begin` (in `onecmd`, one batch per command line), `hist_add(op, src, dst, type, size, **extra)` at every file-changing site, `hist_load`, `hist_mark` (undone), `history.jsonl` in the data folder. Ops: rename move copy make recycle perma mkdir rmdir link unlink binrestore binperma attr lock unlock; `UNDO_OPS` vs `NO_UNDO`. `TidyMixin` (a base of `Browser`) holds history, undo, rename (`_rename_one` = old single rename, `_rename_many`, `_renamed_tree`), tweak, safepoint, lock/unlock (`_recount`), longpaths.
- Rename engine: `rename_tokens`, `parse_rename_rules`, `rename_apply`, `rename_pairs` (two passes via `.dsize-ren-*.tmp`). `longpaths_enabled()` reads LongPathsEnabled.
- `safepoint_make` (`sr_create` = SRSetRestorePointW BEGIN/END_SYSTEM_CHANGE, packed structs; `sr_list` = PowerShell Get-ComputerRestorePoint, admin only). `_confirm` calls `_safepoint_before` after a typed phrase (safepoint auto).
- Lock: `LOCK_NAME`, `LOCK_TXT`, `lock_refusal`, `unlock_flow` (uses `unseal_flow(mode="unlock")` then `unlock_into`), `cli_unlock` (`--unlock`), `lock_register` (HKCU `Software\Classes\Directory\shell\dsize.unlock`).

## New in 1.16.6 (1.16.5 test fixes)
- `_rv_fix`: after `_rv_unbin`, missing entries in the Bin (`_rv_bin_map` or `in_recycle_bin`) are set aside before the index/disk search (never matched to copies). `move_space_note` removed; `help_space` holds the explanation. Hunt: `before - after < 1 day` refused (question + `hunt_load`). `do_hunt` drops a `profile` word after the subcommand; `complete_hunt`.

## New in 1.16.5 (1.16.4 test fixes)
- Hunt questions: `HUNT_ANY_WORDS` (no/none/any/all/skip/-) = no limit, `HUNT_YES_WORDS` (y/yes/ok/default) = the suggestion; `ask(..., kind)` filter|pick|folders; example shown in every prompt; `hunt_load` reads answer-word lists as empty (note); `hunt_filters_text` always lists name/type/size/date ("any ...", "over X").
- Review + Recycle Bin: `in_recycle_bin(p)` (RV_BIN_DIRS); `_rv_live` returns None for it; index/folder candidates skip it; `_rv_bin_map` (read_bin records -> deleted-from path) for `review missing` notes; `_rv_unbin` (start of `_rv_fix`) points Bin ratings back to the original path. `_rv_status` counts missing with `_rv_live` (same as review missing).

## New in 1.16.4 (identical copies in review self-heal)
- `_rv_walk(top, sizes, names)` (skips RV_SKIP_DIRS: $Recycle.Bin, System Volume Information; real size via os.stat). `_rv_fix`: `same()` size+fp, `narrow()` = unique date match, then unique best path-tail match (>= 2 parts); else unsure -> `review fix` asks (input; Enter = leave missing).

## New in 1.16.3 (1.16.2 test fixes)
- `do_review` returns None (cmd stops on a true return; `_rv_fix` returned counts). `_rv_fix`: index pass (name+size), then disk pass via `_walk_sizes` over the scan root (same size, same name first, fingerprint; renamed files too); on scan open only when `sc.scanned_dirs <= RV_WALK_MAX_DIRS` (30,000), under `Busy`. Returns None.
- `Busy(Live)` (dots after 0.3 s; still line when anim off; nothing piped) around save_cache, saved-scan/previous/snapshot loads. `snap_save(from_file=)` gzips the cache file instead of pickling again.
- `Theme.rating_face(r)` / `RATING_FACES`. `_restore_list` (numbered, names, from -> to; `self.restore_list` makes `restore 2` work).
- Hunter: `_hunt_ask` wraps `_hunt_questions` (no raw errors); `T.code("meta")` (was `C["meta"]`, KeyError with colours on); `hunt_clean_name`.
- Run the suite with `dsize.T.color = "256"` too: Linux tests are colourless by default and miss colour-only paths.

## New in 1.16.2 (review ratings, Chokepoint Labs)
- Module: `RATINGS` (5 4 3 2 1 0 K D = list order), `RATING_SAY`, `norm_rating`, `RATING_TOKEN` (*5/*D in T.hint take the new `rating` colour token, lime A3E635, in COLOUR_ELEMENTS/legend), `_rv_key` (normcase/normpath), `_rv_split` (drive anchor + rest), `ReviewStore` (review.gz in data_dir: gzip text, `dsize-review 1`, `@<anchor>` lines, then `rating TAB rel TAB size TAB mtime TAB fp` where fp = quick_hash[:16] for files or `/files` for folders; load again only when mtime/size of the file changed, checked at most once a second; save atomic, gzip mtime 0; `follow(old,new)`, `drop(paths)`), `review_store()` (one store per data dir), `file_fingerprint` (skips online-only cloud files).
- Browser: `_rn(i, path, width)` = row number + badge (blank while nothing is rated, so lists are unchanged), `_rvh()` header pad; used by ls, ls files, tree, top, old, find, hogs, ticked, _confirm, cut/copy clip, last, media, docs, match, mem, mem check/trace, scour, empty, inactive, offenders, dupes, similar, sort/lookup/limit tables. `do_rate` (`_rv_targets`: numbers/all/mem/review/last via `_pick`, `here`, or a path; rating last; `-` clears), `do_review` (status `_rv_status`, list `_rv_rows` with `_rv_filter` = ratings + here + files/folders; `fix` = `_rv_fix`, `missing`, `forget`). `_pick` and `_targets` take `review ...` as a source like `mem`; `_split_dest` parses `review [ratings] [here] [files|folders] [to] <folder>` (here is always the scope there).
- Self-heal: `_rv_fix(quiet)` quick pass (files by name+size in sc.big/media/docs checked by fingerprint, folders by name+file count in the node tree; runs from `_switch` on every scan open), deep pass (`review fix`: size + fingerprint via `_same_size_files`). One match relinks, several = reported. `_mem_follow` calls `_rv_follow` (every dsize move/rename/keep/collect move); `do_delete` calls `_rv_drop`; `restore` calls `_rv_follow(src, p)`. `sort rating`.
- Family `tools` for rate/review; help adv section Review, basic line Review. Tests `TestReview` (7).

## New in 1.15.5 (fix)
- `seal_write` makes the parent folder of the .dee before opening `<out>.part`; `_seal` adds "<folder> is a new folder" to the Into line. Found by running the 1.15.4 sheet on Linux (windows-retest-1.15.4-results.md).

## New in 1.15.4 (perma, Chokepoint Labs)
- `PERMA_WORDS` + `perma_switch(arg)` (perma / --permanent / permanent / -p anywhere in a delete line). `do_perma` = `do_delete(arg + " perma")`; do_delete and `_dupes_action` use perma_switch. Family "change", in LIMIT_REFUSE and CHANGE_WORDS.

## New in 1.15.3 (prev/next, Chokepoint Labs)
- Browser `self.hist` (view codes in order seen) + `self.hpos`; `_hist_push(code)` from `_after_cmd` and after a successful `goto` (truncates forward entries; under `_in_hist` it replaces the current entry). `_hist_step(step, n)` skips codes evicted from `self.views`, then `_goto(snap)` with `_in_goto`/`_in_hist` set. `do_prev`/`do_next` (+ do_back, do_fwd, do_forward); `_after_cmd` ignores these words like goto.

## New in 1.15.2 (finish a staged move, Chokepoint Labs)
- Module `last_batches()` (collect_*.csv + moves_*.csv in the data dir, oldest first; collect record wins for the same stamp) and `prune_holding(paths)` (rmdir empty folders up to the `_dsize_moved\<stamp>` folder; called from `_collect_run` after moves). Browser `_last_rows(batch, quiet)`, `do_last` (`last`, `last list`, `last <batch>`), `_pick` takes `last`, `SEL_TOKEN` + Tab include it. `last` is in the "look" family.

## New in 1.15.1 (one-line copy/move/cut/paste, Chokepoint Labs)
- Browser `SEL_TOKEN`, `_split_dest(arg)` (selection = leading numbers/ranges/all/mem/@labels; rest = folder; " to " only right after the selection), `_dest_path` (here, .., \\folder = current drive), `_one_line(verb, sel, dest)` -> `_collect` (flat unless tree/by). `do_move` with a folder goes there (was holding\<stamp>\path). `do_copy`, `do_cut`, `_clip` (self.clip = (mode, rows), clip_mem), `do_paste` (no marks = mem paste). `_complete_onel` = complete_copy/move/cut/paste.

## New in 1.15 (reports, snapshots, Hunter, seal - one big release, Chokepoint Labs: fewer, bigger releases)
- Reports: `REPORT_GROUPS`, `file_group(path)`, `tree_data(node, big, cap=5000, levels=4, share=0.001)` (treemap JSON; folders get main group from the big-file index; small items folded into "(other files)"), `html_page()` (one template: gradient header, CSS variables dark/light, footer), `h_cards/h_kv/h_table/h_bar/h_treemap`, `scan_report_html`, `compare_report_html`, `write_report`, `open_report`. JSON goes in `<script type=application/json>` via `_json_script` (< > & escaped); the treemap JS builds DOM with textContent only. `export` stays CSV; `export html`.
- Snapshots: `snapshots\<tag>__<name>.dsnap` (gzip pickle of (root, sc)) + `.json` info. `snap_save/snap_all/snap_load/snap_delete`, `snap_auto` (from `save_cache(rotate=True)`: first full scan of the day, `auto-YYYY-MM-DD`, keep 10; setting `snap_auto` "off"). `compare_trees()` + Browser `do_compare` (`prev` = .prev.pkl), `_show_compare` (rows remembered: grown folders + new big files).
- Hunter: profile JSON (`HUNT_KEYS`), read with `lenient_json` (1.16.1: single backslashes, comments, trailing commas; errors with line/column), made/changed by questions in `Browser._hunt_ask` (`hunt new`/`hunt edit`; `hunt notepad` = text file), `hunt_load` refuses any key with silent/hidden/autorun/schedule/usb/logon/no_report... (`HUNT_FORBIDDEN`) and profiles with no filter. `hunt_search` (live scandir, links never followed, system dirs skipped unless include_system, destination + data dir never searched, online-only cloud skipped, text via `doc_text`), `hunt_run` (needs `interactive()`; plan box, Enter / --auto 5 s countdown; move = typed MOVE n + moves_<stamp>.csv), `hunt_report_html`, `hunt_cli` (--hunt). Profiles: `<dsize folder>\hunts` (else data dir). Destination relative to the dsize folder.
- Seal: format v1 (`DEE_HEAD` 76 bytes; scrypt N=2^17 r=8 p=1 -> enc+mac keys; keycheck BLAKE2b; per-chunk SHAKE-256 keystream with index+last flag, BLAKE2b tag over header/index/flag/len/ct). `DeeWriter`/`DeeReader` (look-ahead for the last chunk). Plaintext = PAX tar, `.dee-index.json` first, `.dee-manifest.json` (SHA-256 per file) last. `seal_plan`, `mostly_packed` (ext + zlib sample), `seal_write` (.part then rename), `seal_check`, `unseal_read` (hidden `.dee-partial-*`, refuses .., absolute, drive, links, devices; manifest check before rename to `<stem>_unsealed`), `dee_register` (HKCU\Software\Classes\.dee -> dsize.sealed, `--unseal "%1"`), `ask_secret` (getpass; tests patch), `Stamp` (wax-seal Live). Fixed vector tests/fixtures/dee/v1-sample.dee (passphrase "dsize test vector one").
- Measured on Linux: seal about 85 MB/s plus 0.4 s for the passphrase key; check about 100 MB/s.

## New in 1.14.7
- Module: `find_users(paths)` -> `_users_rm` (rstrtmgr RmStartSession/RmRegisterResources/RmGetList; per file when <= USERS_PER_FILE 60, else one batch) or `_users_proc` (/proc fd links). `_proc_exe(pid)` (QueryFullProcessImageNameW + GetProcessTimes creation time), `end_refusal(u)` (NEVER_END, PID 0/4, critical, own pid), `proc_alive(pid, start)`, `ask_close(u)` (WM_CLOSE to visible windows / sc stop / SIGTERM), `force_end(u)` (identity check, TerminateProcess / SIGKILL), `busy_note(err, path)`.
- LAYOUT_DEFAULT is "" (flat) again from 1.14.7 (Chokepoint Labs); `layout source` makes by-source the default.
- Browser `do_whouses` (self.users list, not last_rows, so delete/move never act on processes), `_user_pick`, `_say_proc`, `do_close` (y/N, waits `close_wait` 10 s), `do_end` (phrase END <EXE> <pid>). `_targets` uses `_abs_path`.

## New in 1.14.6
- Browser `SORT_KEYS`/`SORT_SAY`, `_row_key(key)`, `_row_files(r)`, `_rows_table(rows, nums)`. `do_sort`: re-sorts `last_rows` (dupes: `self.dupes["groups"]` then `_dupes_print`; nav lists re-`_set_nav` with nodes; tree refused); desc gets " · sort <key>". `do_lookup`: prints matching rows with their original numbers, leaves `last_rows` untouched (so no new view code).
- 1.14.5 Windows test all OK (covers 1.14.2-1.14.5).

## New in 1.14.5
- Browser `_abs_path(x)` (relative = current folder; `\\x` = current scan drive on Windows) and `_why_missing(p)` (missing folder / look-alike names incl. hidden double extensions / first files), used by `_mem_add`.

## New in 1.14.4
- `_mem_add`: a whole-line path that exists wins; otherwise quote-aware tokens (spaces/commas), numbers -> parse_sel on the last list, the rest paths. Empty files allowed (dedupe by path); `_mem_check`/`_mem_trace` skip size-0 entries in content searches.

## New in 1.14.3
- `_ls_files(args)` takes `deep` (stack walk with scandir, links skipped, `system_reason(deep=False)` on folders and files unless `system`, Job line, Ctrl+C keeps rows) and uses `self._cap(n)` so `limit` sees every row. Desc "ls files deep in <path>"; names shown relative to the current folder, rows keep full paths.

## New in 1.14.2
- `pct_text(part, whole)` (module level: <0.1%, one decimal under 10%); `do_info` shows % of the drive on Scanned and Unaccounted (Chokepoint Labs).

## New in 1.14.1 (review and keep: folders + labels in mem, layout, keep)
- Module: `LAYOUT_RULES` (by-words -> templates), `LAYOUT_DEFAULT` "{source}", `layout_template(word)` (rule or {template}, None if unknown field), `layout_name`, `type_folder`, `_safe_part`, `layout_subfolder(tpl, t, path, mtime, label)`.
- mem entries: `type` ("file"|"folder"; old entries without it are files), folders have `files`, sha256/quick None; `label` optional. `_mem_row(it)` -> list row; `_mem_sel(sel, items)` = numbers + `@label` (`@none`); `_mem_rows` also fills `self.mem_label` {path: label}. `_mem_label`, `_mem_list(text)` filters by @label but remembers all rows (numbers = mem numbers).
- `_gather_args` takes `by <rule>` / `layout <tpl>` out first (`_layout_opt`, quote-aware) into `self.gather_layout`; `_layout_pick(opts)` (flat/tree/by/else setting `layout` via `_layout_default`). `do_layout` sets the setting.
- `_collect(rows, shas, dest, mode, fast, tpl, stamp, from_mem)`: mode copy|move|keep; target = dest/layout_subfolder/name; per-item `-> sub\name` tags in `_confirm`. keep: `_check`, phrase KEEP n [+ PERMANENTLY where no Bin (`self.keep_bin`)][+ READ-ONLY][+ EVERYWHERE]; `_collect_run(..., keep)` -> `_keep_original` after copied/renamed/already there (recycle or remove_path, `_forget`, `_mem_follow`; a folder whose links were not copied keeps its original). `do_keep` remembers dest in setting `keep_to`; refuses fast/move/link kinds.
- dsize calls itself a "disk space auditor" everywhere user-facing (Chokepoint Labs: no other product names). A test checks dsize.py, README.md, handover and README.txt.

## New in 1.14 (Recycle Bin viewer, two help levels)
- Module: `parse_bin_info` ($I v1/v2), `make_bin_info` (tests), `current_sid` (token -> SID string), `bin_folders` (<drive>\$Recycle.Bin\<SID> per local drive), `read_bin` -> BinItem(drive, info, data, orig, size, deleted, is_dir), `empty_bin_drive` (SHEmptyRecycleBinW, flags 7).
- Browser: `do_bin` (list / restore / delete / flush). Rows are (type, size, deleted, original path) under BIN_DESC; `bin_map` maps (normcase path, deleted) -> BinItem, re-read when missing (goto). Restore = rename $R to the original place (unique_path, makedirs) and remove $I. Generic _pick/_targets/_file_arg/_bare refuse bin rows. Tests fake a bin via `b._bin_test` + `b._bin_folders`.
- `help` = `_help_basic` (10 lines), `help adv` = the full list.

## New in 1.13.1 (one colour rule for hints and help)
- RULE (Chokepoint Labs): all guidance text goes through `T.hint(text)`: command words in their family colour (`CMD_FAMILY`; a phrase with a `CHANGE_WORDS` word is Change), numbers row colour, other words the `explain` element. New commands need a `CMD_FAMILY` entry (test enforces). `help <cmd>` prints docstrings through T.hint; help body lines too. Phrase rules in `Theme.hint` / `_hint_word` docstrings.

## New in 1.13 (gather: mem basket, collect, bridge, mkdir, rename)
- Module level: `name_problem` (Windows name rules), `is_link`/`link_target` (symlink or junction), `unique_path` ('name (2).ext', never an existing path), `free_space`, `fs_name` (GetVolumeInformationW), `same_volume` (st_dev), `new_stamp` (batch names unique per kind), `copy_verified` (open 'xb' = never overwrite; hash while reading, read back + compare; `expect` = mem fingerprint; removes its own half copy on any exception incl. Ctrl+C), `copy_folder_verified` (links inside skipped), `make_link` (symlink stores a plain path, hardlink, junction via `_winapi.CreateJunction`), `can_symlink` (probe), `make_shortcuts` (one PowerShell WScript.Shell call, paths in a temp JSON), `Carry` / `Planks` (Live subclasses, Dee animations). `remove_path` on a link removes only the link.
- Browser: `_mem_word`/`_mem_rows` make `mem [#s]` the input of `_pick` (delete/move/collect/bridge), `_targets` (open/show) and `_file_arg` (hash/match). `self.pick_mem` is reset in onecmd. `_mem_follow(old, new)` after move/collect move/rename; `_mem_drop` after `mem delete`. `_mem_trace` uses `_find_copies` over the whole scan. mem entries now carry `origin`.
- `do_collect` -> `_gather_args` (source / `to` dest / options; quotes for names with spaces) -> `_collect` (checks, `_confirm(question=...)` for copy, typed phrase for move) -> `_collect_run` (collect_<stamp>.csv; moves also in moves_<stamp>.csv so `restore` works; `_tree_add` counts arrivals inside the scan).
- `do_bridge` -> `_link_plan` (auto order) -> `_bridge_run` (bridges_<stamp>.csv: link, target, type, file_id). `_link_state` decides what `unbridge` may remove.
- `do_mkdir` / `do_rename` (`_repath` fixes sc.big/media/docs, the list on screen and mem; folder Node renamed in place).
- Not done: hard links counted once per file ID in scans (would need a stat per file).

## New in 1.12.9 (usage colours)
- `bar(frac, width, col)`: with a colour code the bar takes it (ls share colour). `drive_colour(frac)` (DRIVE_AMBER 0.75 / DRIVE_RED 0.90, by the rounded % shown) colours the WHOLE drive line in `show_drives`. error token 16-colour form = 91. `parse_colour_file` skips `current` lines.

## New in 1.12.8 (Chokepoint Labs' colours, colours set/load/preview)
- Defaults in `Theme.TOKENS` are Chokepoint Labs' picks (row violet, group hot pink, value cyan, count lemon, date rose, head grey, bar periwinkle, families look/clean/change/tools/settings). `C["b"]` = head token; `bar()` is coloured.
- Own colours: `Theme.apply_colours(over)` builds `T.tokens` / `T.badge` / `T.families` from settings `colours` ({"row": "HEX/n256/s16", "code": "44", "families": false}); `parse_colour_file` / `colour_file_text` (the dsize-colours.html Copy format), `COLOUR_PALETTES` (default, classic = 1.12.7, bright), `colour_warnings` (contrast < 4.5 incl. 16-colour form). Help section colours via the `fam` map in `do_help`. `danger` never changes.
- docs/dsize-colours.html: the chart; keep its CURRENT table in step with TOKENS.

## New in 1.12.7 (Windows Terminal hand-off fix, console look)
- `find_wt()`: PATH, then `%LOCALAPPDATA%\Microsoft\WindowsApps\wt.exe` (os.path.lexists: 0-byte alias), then App Paths registry. `wt_check()` returns (go, reason, path) for both the hand-off and `wt test`; `_start_wt()` tries Popen then ShellExecuteW; `WT_START` keeps why this start stayed. `wt test` / `wt now`.
- `Console` class + `CONSOLE_PRESETS` (dark, reader, campbell, large), `font_missing()` (GDI GetGlyphIndicesW, checks GetTextFaceW so a substituted font counts as not installed), `fixed_width_fonts()` (EnumFontFamiliesExW, FIXED_PITCH + TrueType). Originals saved on first change, restored by atexit / `console reset` / `console off`. SetConsoleScreenBufferInfoEx needs srWindow Right/Bottom +1. Settings key `console`; `--console` flag. Nothing in Windows Terminal or when piped.

## New in 1.12.6 (system/app files left out by default)
- `system_reason(path, is_file, deep)` (module level) is the one rule: `APP_TOP` top folders (extended), `SYSTEM_DIR_NAMES` anywhere in the path, `UNIX_SYSTEM_TOP`, `SYSTEM_EXTS` + NTUSER.DAT-type names, dsize's own folder, and with deep=True `_is_app_dir` (an .exe next to a .dll/.pyd, cached, the folder and 3 above). Works on Windows paths on any OS (lower-cased, drive stripped by regex). `skip_note(n, what)`.
- dupes/similar: `_dupes_args` sets `self._with_system` on `system`/`apps`; `_drop_system(files)`; `_say_skipped()` prints the note under the summary. inactive: deep=False while walking, deep=True on hits; `system` word. old: filters `_big_here()` rows; `system` word. empty: `_app_folder` uses the rule (deep=False) and hits get a deep check; `apps` and `system` both include. `_system_warning(items, verb)` adds a red line to delete/move confirmations (phrase unchanged). `protected_reason` (never deletable) is unchanged.

## New in 1.12.5 (limit on every list)
- `parse_limit(line)` (module level; `LIMIT_SIDE`, `LIMIT_KEY`, `LIMIT_WORDS`, `limit_words`) strips `limit ...` anywhere in the line. `Browser.onecmd` -> `_limited(line, spec, cap)`: refuses change/one-item commands (`LIMIT_REFUSE`) and tree; sets `self._limit` (commands' `_cap(n)` then return every row: ls, top, old, diff, media, docs, similar); runs the command with stdout = `_Quiet` (keeps plain text back, lets progress lines through), then `_limit_render` sorts/cuts `last_rows`, prints the command's summary line + one numbered table (size, date, files for folders, path) + "showing x of y", and re-sets the list (`_set_nav` with the picked nodes for folder lists; desc gets " · limit t s 15"). dupes is not flattened: `do_dupes` sorts/cuts whole groups when `self._limit`. Mem rows: `_mem_row_cd` maps a (limited) mem row back to its mem number. The view code stores the full line with the limit.

## New in 1.12.4 (readable view codes, colour legend)
- `Theme.CODE_BADGE` = `\033[1;37;45m` (bright white on magenta, basic codes only) returned by `T.code("code")` at every colour level, so pyreadline3's prompt and the goto list look the same; `count` is now orange (16-colour `33`) because pink's 16-colour `35` was 2.6:1 on black. `do_colours`/`do_colors` prints `COLOUR_LEGEND`; help has a Colours line.

## New in 1.12.3 (mem list and mem cd)
- `_mem_list` now calls `remember(MEM_DESC, rows)`, so the mem list is the current numbered list (view code, goto, open/show/hash/print). `_mem_cd(n)` -> `_jump(folder of the file)`; `_bare` and `do_cd` send a bare number / `cd n` there when the current list is the mem list; `mem <n>` and `mem cd <n>` too.

## New in 1.12.2 (colours, xtree)
- Theme tokens `code` (violet, prompt + goto list + goto header), `group` (yellow) and `row` (sky blue) for the dupes list, its hints and `dupes keep` messages. The pyreadline3 prompt uses basic magenta for the code. No colour (plain/NO_COLOR/piped): plain text, as before.
- App-wide number colours: tokens `row`, `group`, `code`, `count`, `date` (+ `value` for sizes) in `Theme.TOKENS` (scheme comment there); helpers `T.num(n, w)`, `T.size(text, w)`, `T.count(n, w)`, `T.date(text, w)` pad first, then colour (columns stay aligned); `T.hint(text, base)` colours list numbers (not digits in paths/percentages, keeps existing escape codes) for every "Next:" line and, via a local `print` in `do_help`, the help screen.
- `do_xtree`: `self.view = "ls"` + `_ls_view`; tree hint line and help name it.

## New in 1.12.1 (view codes and goto, 3-level tree, dupes keep rules, elapsed time)
- View codes: `Browser.onecmd` swaps `sys.stdout` for a `_Capture` (passes everything through, keeps a copy of plain lines from the main thread; live lines with `\r`/cursor moves are not kept) and `builtins.input` for one that talks to the real stdout. After the command, `_after_cmd` gives a new code (`_new_code`: 3 chars from `CODE_ALPHABET`, never reused in the run, `codes_used`) when `last_rows` changed; delete/move/restore and `dupes clean/move` clear it. `self.views` (OrderedDict, newest `VIEWS_KEPT` = 200) stores scan, folder node + path, view mode, last_list, last_rows, nav_desc, a copy of the dupes stars, `_view_render` (`("ls", arg)` / `("tree", limit, depth)`), the captured lines and `gen`. `set_prompt` shows `(code)`.
- `do_goto` / `_goto`: switches back to the view's scan (or the newer scan of the same root), resolves the folder (`_alive()` = still attached to an open scan's tree, else `find_node` by path, else nearest parent with a note and a new code). ls/tree are drawn again from the scan as it is now; dupes are re-printed from the saved stars; other lists replay the captured lines and restore the rows. `gen` goes up in `_after` (delete/move) and `do_rescan`: an older view then gets a warning. `_go` refuses a number whose folder is gone. `norm_code` maps o/i/l/s/z to 0/1/1/5/2. `default()` hints `goto x` when a code is typed alone. The first `ls` in `main` goes through `onecmd` so it has a code too.
- Tree: `_tree_rows(node, depth, every)` walks `tree_depth` levels (default `TREE_DEPTH` 3, `tree levels n`), `TREE_PER_LEVEL` (25, 5, 3) biggest per folder, `TREE_MAX_ROWS` 200, "… n more folders" lines; numbering is top to bottom over all shown folders (no longer the ls order). Names end in `\` when every subfolder is shown below, `\…` when some are hidden.
- Dupes: `_dupes_keep` (row, `G.C`, `group G copy|row N`, `KEEP_RULES` new/old/short/long with optional groups, `in <text>`); `self.dupes["rule"]` names the rule in the footer; group headers show their row range.
- `clock(started, frac)` = "elapsed mm:ss · ETA mm:ss"; used by the scan, refresh, `Job` (`Live.t0`), hash and bench lines.
- `_confirm`: an empty folder's size column says "empty"; "1 item".

## New in 1.12 (find and clean, tree view, rescan here)
- Browser navigation: `_set_nav(nodes, desc, rows)` marks a folder list (ls, tree, scour, empty, inactive) so a bare number works (`onecmd` -> `_bare`: number, `..`, or a path/drive -> `_jump`, which cds inside the scan, switches to another of this session's scans, else `do_drive`). `_go(arg)` resolves cd/tree targets. `self.view` ("ls"/"tree") picks what `_show_here` draws after cd/up/home/numbers. `default()` prints "Unknown command".
- `tree`: `_tree_view(limit=25)` with `tree_head()` (scan root, one `…` per hidden level, parent and current named), glyphs `tee`/`elbow`/`ell`; old view is `_tree_deep` (`tree deep`). `ls files` = `_ls_files` (live scandir of the current folder only).
- `rescan` / `refresh` (`do_refresh = do_rescan`): at the top or `rescan all` = full rescan as before; `rescan drive` = drive root (do_drive --rescan); otherwise `_refresh()`: Scanner on `cur.path()` with `_render` replaced by `_refresh_render` (re-sweep, nothing for 0.3 s), `stop_msg`; grafts children/own/size/files/newest, adds deltas up the parents (newest recomputed with `_own_newest` when it went down), fixes scanned_bytes/files/dirs, swaps big/media/docs under the path, `sc.refreshes` list; the first refresh after a full scan rotates the cache so diff compares with that full scan. `sc.errors`, ext and age stay as of the full scan.
- Find/clean: `_scope_words`, `_walk_nodes`, `do_scour`, `do_empty` (+ `_empty_check` disk walk, `JUNK_NAMES`, `_app_folder`), `do_inactive` (`parse_age`, `age_words`, `MONTH`), `do_old` accepts ages and `old folders`, `do_offenders`/`do_big` (`_hogs_found` refactored out of `do_hogs`, `recycle_bin_size()` = SHQueryRecycleBinW), `_files_in` (index if min >= --min, else disk walk), `_hash_pool` (ThreadPoolExecutor, 4 workers on SSD/network else 1, stop Event), `do_dupes` (size -> hard links dropped by st_dev/st_ino -> quick_hash -> SHA-256; keeper = newest), `_dupes_print`, `_dupes_action` (keep / clean / move: re-checks the keeper, then do_delete/do_move "all"), `_dupes_guard` (in delete/move: never every copy of a group), `sim_key` + `do_similar`.
- `do_hash`: a 20+ hex-digit value of the wrong length gets its own message. `Scanner.scan` uses `stop_msg` when set.
- `tools/bench_scan.py`: control run + "two runs with the same thread count differ" detection -> "The folder changed while the test ran" (not a threading problem); `--selfcheck` builds a static tree, checks every thread count, removes it.

## New in 1.11 (speed: threads, drive type, hash, diskinfo, bench; open/show everywhere)
- Scanner: `threads` arg (default 1 = 1.10.3 loop). Per-folder body is `_scan_dir(acc, path, node, hardlinks, winsxs)`; `acc` is the Scanner itself (1 thread) or a `_Tally` per worker (`_scan_threaded`: LifoQueue, pending counter under a lock, `done` Event waited with 0.2 s timeouts so Ctrl+C reaches the main thread on Windows, `_stop` Event, worker exceptions re-raised). `_merge` adds tallies and sorts big/media/docs by path. `_totals()` feeds the live line. `_close_live` drops `_tallies`/`_stop` before pickling. `Live.poke` takes the lock non-blocking (several workers poke).
- `disk_info(path, fresh)` (cached per path): Windows `_win_volume` (GetVolumePathNameW, `\\.\X:` or volume GUID), `_win_open_device` (CreateFileW access 0), `_win_query` (IOCTL_STORAGE_QUERY_PROPERTY 0x2D1400: 0 device -> `parse_device_descriptor`, 6 alignment, 7 seek penalty, 8 TRIM, 52 temperature -> `parse_temperature`, retried on `\\.\PhysicalDriveN` from IOCTL_STORAGE_GET_DEVICE_NUMBER). Linux `_disk_info_linux` (/proc/mounts, /sys/dev/block). `media_label`, `pick_threads(path, wanted)`, `AUTO_THREADS` (network 8, local 1: measured, see CHANGELOG 1.11), global `SCAN_THREADS` (from `--threads`, settings `threads`, `threads` command). `scan_header` shows media + threads; `open_scan` sets `sc.threads_how`.
- `hash_file(path, algos, progress)` (one read, several algorithms; `full_hash` uses it), `sibling_checksum`, `_sum_lookup` (GNU/BSD/bare). Browser `do_hash` parses trailing algo / expected-hex tokens off the argument, `_hash_one` (cloud refused, Live bar from `HASH_BAR_MIN` 64 MB).
- Bench: `bench_place` (cloud refused; protected ancestors except drive root/profile/main user folders -> `<drive>\_dsize_bench`), `_BenchFile` (Windows CREATE_NEW + NO_BUFFERING + WRITE_THROUGH + DELETE_ON_CLOSE, VirtualAlloc buffers; else os.open O_EXCL|O_TEMPORARY + fsync + posix_fadvise DONTNEED, `cached` flag), `run_bench` (seq 1 MB blocks, random 4 KB QD1 for 3 s / 8 s), `bench.json` via `load_bench_history`/`save_bench_result`. Browser `do_bench` (prompt, Live with `T.speed_bar`, PermissionError -> `<drive>\_dsize_bench`, result bars, history), `do_diskinfo`, `do_threads`.
- Open/show: `Browser._targets` (numbers from `last_rows` or a path), `_gone`, `do_open`/`do_show` rewritten; `explorer_select()` module function (mockable). `hogs` remembers rows. `do_EOF` quits.
- Theme: glyphs `speed` (≡ / =) and `track`; `T.speed_bar()`.
- `tools/bench_scan.py` (also shipped in the portable zip under tools\).

## New in 1.10.3 (1.10.2 retest fixes)
- Animation off = nothing moves: `dee_bar()` returns the plain `bar()` and `Job._render`/`Scanner._render` drop the face/spinner when `not T.animate`; the drive-scan line starts with the word "scanning" instead of a bar. `T.mark()` (verdict) unchanged.
- `Theme._console_font()` (Windows, classic console only): `GetCurrentConsoleFontEx` face name; raster font -> lacks; TrueType -> GDI `CreateFontW` + `GetGlyphIndicesW(GGI_MARK_NONEXISTING_GLYPHS)` on `◔◑◕‿`. Lacking -> ASCII by default (`T.why["glyphs"]` names the font). Explicit `glyphs` (flag or settings.json) wins. `T.font`, `T.wt` stored.
- Windows Terminal hand-off: `dsize.cmd` sets `DSIZE_CLICK=1` when `%cmdcmdline%` contains `/c ` (cmd started for this file); `open_in_terminal()` in `main()` relaunches via `wt_command()` (`wt -w new --title dsize -d <cwd> <python> [-I] dsize.py <args> --no-wt`, `;` escaped) only if: DSIZE_CLICK, no WT_SESSION, not `_conpty()`, `GetConsoleProcessList` <= 2 (console made for this double-click), `find_wt()` finds wt.exe (1.12.7: also the WindowsApps alias and App Paths), settings `wt` not False, no `--no-wt`. Any failure -> runs in place.
- `elevation_type()` (TokenElevationType: standard/limited/full); `do_admin` warns standard accounts about the password prompt; `NO_ADMIN_TEXT` for ShellExecute 5; `admin_command` adds hidden `--from-admin`, and a non-elevated `--from-admin` window says so at start-up.
- Settings keys now `anim`, `glyphs`, `plain`, `wt`.

## New in 1.10.2
- `admin_command(paths)` (portable `dsize.cmd` next to dsize.py, else `sys.executable [-I] dsize.py`), `run_as_admin(paths)` (`ShellExecuteW` verb `runas`; 5 = UAC cancelled), Browser `do_admin` relaunches on `self.sc.root`.

## New in 1.10.1 (Windows test fixes)
- Screen reader no longer changes any default (user's decision 2026-12-04); `T.reader` is only reported by `--theme-test`.
- `T.set_animate(on, reason)` (respects `T.motion_ok`: tty + VT + not plain/NO_COLOR); Browser `anim [on|off]` and `glyphs unicode|ascii`. `Live` reads `T.animate` when created, so a switch applies from the next job.
- `Theme._conpty()`: `GetConsoleWindow` class `PseudoConsoleWindow` = Windows Terminal (defterm hand-off sets no `WT_SESSION`) -> 24-bit colour + Unicode.
- Flags `--anim/--no-anim` (`--fancy` hidden alias). Splash plays in ASCII mode too (`T.can_splash` = encoding can show box drawing).
- Unicode glyphs are the default whenever the console can encode them (no more classic-console ASCII default).
- `load_settings()` / `save_setting()`: `%LOCALAPPDATA%\dsize\settings.json` with `anim`, `glyphs`, `plain`, written by the `anim`, `glyphs` and `plain` commands and applied in `main()` under the command-line flags. `do_plain` re-runs `T.setup` on `T.stream` and refreshes the prompt.

## New in 1.10 (look and feel)
- Theme section near the top of dsize.py: `Theme` (single instance `T`), `vis_len`/`fit` (ANSI-aware width), `Live` (live status area: daemon thread redraws ≤10/s when `T.animate`; throttled single `\r` line when not animated; silent when not a tty; `say()` prints above it), `Job(Live)` (count/total line with Dee's eyes), `_key_pressed`/`_drain_keys` (splash skip).
- `T.setup(plain, glyphs, splash, fancy, tab, stream)` runs at import (plain defaults) and again in `main()` with the flags. It fills the global `C` dict in place: `b c y g r d x` keep their meaning (c=dee teal, y=warn, g=ok, r=error, d=meta grey) plus `v` (value) and `danger` (always `\033[1;31m`, used only by `_confirm`). Colour off -> every value is "".
- Detection: tty + VT (`SetConsoleMode` ENABLE_VIRTUAL_TERMINAL_PROCESSING) -> 24-bit if `WT_SESSION`/`COLORTERM`/`TERM_PROGRAM`, else 256 on Windows. Unicode glyphs only in Windows Terminal/VS Code by default. Screen reader: `SystemParametersInfoW(SPI_GETSCREENREADER)` (1.10 turned motion/faces/Tab off; 1.10.1 only reports it). `T.mark()` returns words when faces are off (plain/piped). `T.why` records the reason for each choice (shown by `--theme-test`).
- Scanner: `progress()` only stores `_at` and pokes the Live; `_render(tick)` builds the 2-line bar (drive: `target` known) or the 1-line spinner (folder). `scan()` wraps `_scan()` with the Live and removes `_live`/`_at` before the scan is pickled. `done_line()` = Dee's verdict; `scan_header()` + `drive_kind()` in `open_scan`. `_entries()` turns a mid-listing OSError into one unreadable item.
- `match`/`mem check` (`_same_size_files` -> `_walk_sizes`, `_find_copies`), `_meta_filter` and `docs contains` use `Job`.
- Splash: `T.LETTERS` (ANSI Shadow "DSIZE", 35 cols), `splash_frame(x)`, `show_splash()` (12 frames/0.9 s, `\033[6F` redraw, cursor hidden), `one_liner()`.
- Tab: `Browser(completekey="tab" if T.tab)`, `preloop()` imports readline and sets delimiters to whitespace only; `_complete_tail()` returns the part of a candidate after the last typed word (names with spaces). `complete_cd`, `complete_drive`, `complete_help`. Under pyreadline3 the prompt uses basic 16-colour codes (it misreads 256/24-bit codes as background colours).
- Flags: `--plain --no-splash --glyphs --fancy --tab/--no-tab --theme-test`; env `DSIZE_OPTIONS` is prepended to argv. Browser command `theme`.
- Build: `tools/build_portable.py` also downloads pyreadline3 (pinned URL + SHA-256) into `python/Lib/site-packages`.

## New in 1.9.1 (Windows test fixes)
- Read-only: `is_read_only(st)`; `Scanner.readonly_files` counts them; `_check` fills `self.readonly` [(path, n)]; `_readonly_warning()` adds the red warning and ` READ-ONLY` to delete/move phrases; `_confirm` tags rows `[READ-ONLY]`. Cross-drive move of read-only files finishes with `remove_path()` once the copy size matches.
- PDF text: `PdfReader` (object scan + object streams + trailer/XRef dicts, `_pdf_decode` filters, standard security handler with `_rc4`/`_Aes`/`_pdf_r6_hash`, `_PdfFont` with `_pdf_cmap` ToUnicode and encodings, `_run` content interpreter incl. forms) and `pdf_text(raw)` -> (text, reason). `_pdf_text_simple` is the old method, kept as a fallback for damaged files. `docs contains` lists unreadable files with reasons and retries PDFs with spaces removed.
- `version_text()`, `version` command, `VERSION_WORDS` accepted at the drive prompt and in the browser.

## New in 1.9 (safety and testing)
- `_check` now re-measures folders with `folder_now()` (a quiet `Scanner` on that folder) and compares file count (with the scan's `Node.files`) and newest mtime; changed folders are refused, unchanged ones show their size now. Files with no recorded mtime are refused.
- `print` writes an `mtime` column; `ticked` reads it and refuses checklists without it (1.8 and older).
- `cloud_service(path)`: OneDrive (env vars + `HKCU\Software\Microsoft\OneDrive\Accounts\*\UserFolder`), Dropbox (`info.json`), Box, Google Drive volume label, folder-name rules, cloud-file attributes. `_check` fills `self.cloud`; delete adds ` EVERYWHERE`, move adds ` OUT OF THE CLOUD` to the phrase.
- `no_recycle_bin(path)`: GetDriveTypeW removable/network/RAM disk and UNC paths. Those items are deleted with `remove_path()` and the phrase is `PERMANENTLY DELETE n`.
- `remove_path()`: permanent delete that clears read-only (rmtree `onerror`/`onexc`) and reports partial deletes.
- `_confirm(..., source, warnings)`: prints "From the list: ..." and red warnings.
- `tests/test_dsize.py` (24 unittest tests), `.github/workflows/tests.yml`, `docs/windows-test-checklist.md`, `--version`.

## New in 1.8
- `file_meta()` + per-format readers (`_meta_jpeg/_tiff_exif/_meta_png/_meta_mp3/_meta_flac/_meta_ogg/_meta_riff/_meta_mp4/_meta_mkv/_meta_office/_meta_pdf/_meta_text`), normalised keys in `META_LABELS`. `meta <#s>` command; `with` filters (`parse_meta_filters`, `meta_matches`, aliases in `META_ALIASES`); `details`. Cache: `meta_cache.pkl`. All readers are wrapped so a bad file never breaks a listing (fuzz-tested).

## New in 1.7
- `docs` command + `sc.docs` index (all non-empty documents). `doc_text()` extracts text: Office OOXML/OpenDocument/EPUB via zipfile + XML strip, old binary Office via 8-bit+UTF-16 decode, PDF via `pdf_text()` (rewritten in 1.9.1), text/RTF. Scanned and password-protected PDFs are reported, not searched.

## New in 1.6
- `cd 1,1,3` multi-level dive (`DIVE_RE`, `Browser._dive`); a child folder with that literal name wins. `up [n]`.

## New in 1.5
- File memory (`mem`): `%LOCALAPPDATA%\dsize\memory.json` holds path/size/mtime/quick hash/SHA-256 per file. `mem check` runs all of them through `_find_copies` (shared with `match`) against a scope (default: current folder). The prompt shows `[mem N]`.

## New in 1.4
- `match <#|file> [in <scope>]`: exact copies by size -> quick sample hash -> full SHA-256. Index for files >= --min, disk walk for smaller ones. Hard links excluded.
- `home` / `cd home`.
- `launch()`: when elevated, files are opened via explorer.exe (Store apps refuse to start from an admin process) - fixes .png not opening from dsize-admin.cmd.
- Full change history: CHANGELOG.md. Git repo with tags: dsize-github-repo.zip.

## New in 1.3
- Scan also indexes video/audio/image files from 100 KB up (`sc.media`; other files still from `--min`). Scans from 1.2 need `rescan` for this.
- `media [video|audio|image] [n] [size] [*name*] [Ny] [new|old|name] [all]`: lists media under the current folder with per-type totals. Program Files, Windows, ProgramData and AppData are hidden unless `all`.
- `play <#s|all>` (one file opens in its default app; several audio/video files become `%LOCALAPPDATA%\dsize\playlist.m3u8`), `open <#>` (default app, max 5, refuses .exe/.bat/.lnk etc.), `show <#>` (Explorer with the file selected). `open` with no number still opens the current folder.

## New in 1.2
- No path given (e.g. double-clicking dsize.cmd): lists every connected drive (label, type, size, used, free, last saved scan) and asks which to scan: numbers, letters, `all`, or a folder path; Enter = C:. Offers to reuse saved scans.
- Several paths on the command line (`dsize C:\ E:\`) scan them all.
- Browser: `drives` (list), `drive <#|letter|path> [--rescan]` (switch; reuses this session's scan or asks to reuse the saved one), `rescan`.
- Empty card readers/DVD drives show as "not ready" without Windows pop-ups (SetErrorMode).

## New in 1.1
- Windows fixes: OneDrive/dedup/CompactOS files counted (only symlinks + junctions skipped); online-only cloud files reported separately; safe dates (pre-1970/1601 no longer crash); one bad command no longer ends the session; export goes to the reports folder; WinSxS hard links counted once; compressed/sparse files counted at on-disk size; long paths (\\?\); `"D:\x\"` and `D:` arguments; real Documents folder via registry (OneDrive backup); case-insensitive hogs + works from drive root; `cd` accepts full paths; ETA over 1 hour; no crash on unprintable characters; warning when `--load` ignores `--min`.
- Bug found while testing: the scan cache never saved (shutil's disk-usage tuple can't be pickled), so `--load` never worked. Fixed.
- `diff [n]`: compare with the previous scan of the same path (kept automatically as `scan_<path>.prev.pkl`).
- `ticked [file]`: load items marked [x] in a print checklist.
- `delete <#s|all> [--permanent]` (Recycle Bin by default), `move <#s|all> [to <folder>]` (default `<drive>:\_dsize_moved\<stamp>\`, keeps structure), `restore [batch]`.
  - Confirmation: full list + total, then type the exact phrase (`DELETE 3`, `PERMANENTLY DELETE 3`, `MOVE 3`, `RESTORE 3`).
  - Refused: drive roots, Windows, Program Files, ProgramData itself/\Microsoft/\Package Cache, Windows.old, $Recycle.Bin, System Volume Information, pagefile/hiberfil/swapfile, user profile + main user folders, AppData\Local\Microsoft (top levels), System-attribute items, files modified since the scan, dsize's own folder.
  - Log: `%LOCALAPPDATA%\dsize\actions.log`; move manifests `moves_<stamp>.csv`.
  - After each action the list is cleared so numbers can't point at the wrong items.

## Status
- Automated tests pass on Linux (Python 3.9, 3.11, 3.12, 3.13; 122 tests in 1.12.3). 1.9 tested on Windows 2026-12-01; 1.9.1 fixes confirmed on Windows 2026-12-02 (results in docs/test-sheets/windows-test-1.9*-results.md). 1.10 tested on Windows 2026-12-04 (no animation: screen-reader default, fixed in 1.10.1); 1.10.2 retest 2026-12-05: all OK except `anim off` during scans (fixed in 1.10.3) and boxes for the eyes in classic cmd (ASCII fallback in 1.10.3). 1.10.3 retest: `docs/test-sheets/windows-retest-1.10.3.md`.
- Animation stays on with a screen reader (user's choice); `--plain`/`anim off` give screen-reader-friendly output.
- 1.11 built 2026-12-05 on top of 1.10.3 before its retest came back; 1.10.3 behaviour unchanged. Windows test: `docs/test-sheets/windows-retest-1.11.md` (section 2 = thread benchmark that decides the local-drive default).
- 1.11 Windows test 2026-12-05: all OK. bench_scan "TOTALS DIFFER" on C:\Users was the profile changing between runs (fixed wording in 1.12). Threads: NVMe best 1.44x at 4, Storage Spaces SSD 0.5x, USB no change -> local default stays 1.
- 1.12 built 2026-12-05: find & clean + tree view + rescan-here. Windows test 2026-12-06: all OK (`docs/test-sheets/windows-retest-1.12-results.md`).
- 1.12.1 built 2026-12-06: view codes + goto, 3-level tree, dupes keep rules, elapsed time. Windows test 2026-12-06: all OK (`docs/test-sheets/windows-retest-1.12.1-results.md`).
- 1.12.9 built 2026-12-06: bars follow % colour in ls; drive lines amber >=75% / red >=90% full (whole line); error 16-col = 91. Windows test: `docs/test-sheets/windows-retest-1.12.9.md`.
- 1.12.8 built 2026-12-06: Chokepoint Labs' colours as defaults, command-family colours in help, `colours set/preview/load/save/reset/families`. Windows test: `docs/test-sheets/windows-retest-1.12.8.md`.
- 1.12.7 built 2026-12-06: WT hand-off finds wt.exe beyond PATH + ShellExecute fallback, `wt test`/`wt now`; `console` presets/font/fonttest for the classic window. Windows test: `docs/test-sheets/windows-retest-1.12.7.md`.
- 1.12.6 built 2026-12-06: system/app files left out of dupes/similar/empty/inactive/old by default, `system` to include (Chokepoint Labs). Windows test: `docs/test-sheets/windows-retest-1.12.6.md`.
- 1.12.5 built 2026-12-06: `limit` on every list (Chokepoint Labs). Windows test: `docs/test-sheets/windows-retest-1.12.5.md`.
- 1.12.4 built 2026-12-06: view-code badge (prompt code was too dark and differed from the goto list on Chokepoint Labs' Windows Terminal), counts orange, `colours` legend. Windows test: `docs/test-sheets/windows-retest-1.12.4.md`.
- 1.12.3 built 2026-12-06: mem list as the current list + `mem cd` (Chokepoint Labs, found during the 1.12.2 retest). Windows test: `docs/test-sheets/windows-retest-1.12.3.md` (with the 1.12.2 sheet).
- 1.12.2 built 2026-12-06: Chokepoint Labs' three notes from that test (code colour, xtree, dupes group/row colours). Windows test: `docs/test-sheets/windows-retest-1.12.2.md`.
- 1.13 built 2026-12-06: mem basket (paste/copy/move/delete/trace, mem as input everywhere), collect, bridge/unbridge, mkdir, rename. Windows test: `docs/test-sheets/windows-retest-1.13.md`.
- 1.13.1 built 2026-12-06: one colour rule for hints/usage/help (`explain` element). Windows test: `docs/test-sheets/windows-retest-1.13.1.md` (with the 1.13 sheet).
- 1.13 and 1.13.1 Windows tests: all OK (2026-12-06).
- 1.14 built 2026-12-06: Recycle Bin viewer (`bin`, restore, delete, flush) + help / help adv. Windows test: `docs/test-sheets/windows-retest-1.14.md`.
- 1.14.1 built 2026-12-06: folders + labels in mem, `keep`, collect/keep layouts + `layout`, "disk space auditor" wording. Windows test: `docs/test-sheets/windows-retest-1.14.1.md` (do the 1.14 sheet too if not done yet).
- 1.15 to 1.18.2 (2026-12-07 to 2026-12-14): reports, snapshots, Hunter, seal/unseal, speed, review ratings, tidy (undo, rename rules, lock/unlock, safepoint), export tree / import marks, props. Each tested OK on Windows; details in CHANGELOG.md.
- 2.0 (2026-12-14): public release polish only: first-run `welcome`, short `help` by task, grouped `help adv`, README and portable README.txt rewritten for new users, test sheets in `docs/test-sheets/`, drive note backfilled for locks made before 1.18.2 (`lock_log_backfill`, reason kept in `vol_err`). Windows test: `docs/test-sheets/windows-retest-2.0.md`.

## Backlog
- 2.1 ideas (not decided): `syscheck`, `leftovers`, `caches`; 2.2: compact, cloud free-up, archive, scheduled snapshots. See CHANGELOG and the 2.0 release notes.
