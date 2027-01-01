# dsize Labs

Labs features are **experimental and opt-in**. They are being tried out before they become normal dsize
features, so each one stays off until the person using dsize switches it on. This is not a hidden or secret
mode: the switch is a normal setting, the code marks where each Labs feature starts and ends, and once a
feature is on its commands are listed in `help` and `help adv`.

| Feature  | Switch on                          | What it does |
|----------|------------------------------------|--------------|
| Darkroom | `labs on darkroom`, then type `ENABLE DARKROOM` | Step through photos, videos and music, rate each with one key, split keepers from rejects; check whether FLAC files are really lossless. |
| Library  | `labs on library`, then type `ENABLE LIBRARY` | See and change the tags and covers inside music and films; sort the files into folders by album, film or season. |

- `settings labs` (or `labs`) lists the features and whether each is on.
- `labs off darkroom` switches it off. Ratings, the saved session and your verdicts stay; switch it on again and
  `sift resume` carries on where you were.
- The switch is saved in `settings.json` under `labs`.
- `lib` is short for `library` everywhere (`labs on lib`, `help lib`).
- While a feature is off, its commands behave like any unknown command and are not in help.

## Darkroom (`sift`)

Start in a folder: `sift` (or `sift photos`, `sift videos`, `sift audio`, `sift unrated`, `sift in mpv`).
`help sift` has every option.

**Where things show**
- Photos (JPEG, PNG, WebP, GIF, BMP, AVIF and RAW) show in a private page in your browser. The page is served
  by dsize on 127.0.0.1 only, at a random address for that session; requests from other hosts, or that change a
  rating without the session key, are refused. It ends with `sift stop` or when dsize closes.
- The page has buttons for everything (Prev, Next, 1-5, 0, Keep, Reject, Clear, Undo, Zoom, Pause) and tells a
  screen reader the name and rating after each step. **Keyboard keys: on/off** turns the single-key shortcuts off
  when they clash with the browser, an extension or a screen reader.
- RAW files show the full-size JPEG preview the camera stored in them (read by dsize; ExifTool covers more).
- A RAW file and a JPEG with the same name are one item, rated and moved together. `sift raw apart` rates them
  separately: the JPEG first, then the RAW, which is marked with a yellow RAW badge and frame on the page and with
  `[RAW]` in mpv and at the prompt. `sift raw together` goes back. dsize remembers the choice.
- Video, music and HEIC play in mpv once it is paired; you rate inside its window with the same keys.

**Keys:** Right/Left move, 1-5 rate, 0 worst, K keep, X or Del reject, `-` take off, U undo,
Shift+Right next unrated, Z zoom 100%, Space play/pause, J/L back/forward 10 seconds (in mpv also Up/Down),
A auto-advance, ? all keys, Esc pauses (on the page) or closes the window (in mpv). Closing mpv (Esc or q) closes the session; dsize says where you got to.

**Safety**
- Rating never changes a file. Ratings go into dsize's review ratings.
- `sift xmp on` (off by default) also writes a sidecar for each new rating: `IMG_0001.CR3` gets `IMG_0001.xmp`.
  When RAW and JPEG are rated separately, that file belongs to the RAW and the JPEG gets `IMG_0001.JPG.xmp`.
  It keeps anything else already in the file. `sift xmp write` adds sidecars for photos rated before.
- Deleted photos leave their sidecars behind. `sidecars orphans` lists those, `sidecars orphans clear` or `hogs xmp orphans clear` deletes them.
- `sift split <folder>` moves keepers there and rejects to a holding folder
  (`<drive>\_dsize_moved\darkroom-rejects-<time>`), each with the usual typed `MOVE n` phrase, verified copy and
  `restore` to undo. Unrated items stay where they are.
- `sift rejects` lists the rejects of the folder you are in and below: rated *D or *0 and still in place, and the
  ones `sift split` moved from here to a holding folder. `sift rejects bin` / `sift rejects perma` send them on,
  again with the usual typed phrases.

**Helper apps** (all free, all optional): mpv (video, music, HEIC), ExifTool (more RAW previews), FFmpeg (more
audio formats for `sift trueflac`). `sift apps` finds and pairs them. `sift apps get <app>` says which download
fits this PC (Windows version, x64 / ARM64) and opens the app's official download page. dsize never downloads or
installs anything itself, and it has no control over other people's downloads: check the source and download only
from the original developer (or with WinGet).

**Is it really lossless?** `sift trueflac` looks for the shelf lossy encoders leave in the spectrum and gives
LOSSLESS, LOSSY? (with the MP3 bitrate it looks like), UPSAMPLED, PADDED or UNSURE. `sift spec <#>` shows the
picture and asks for your own verdict (lossless or lossy), which trueflac then shows beside its own. It is a strong hint, not proof: some recordings stop early by nature.

## Library (`tags`, `cover`, `shelve`)

Go to a folder with music or films and type `tags`. `help library` has every option.

**Tags**
- `tags` lists the files album by album, numbered, and says what is missing. `tags 3` shows one file in full.
- Each album has a code, A01, A02 and so on, that means all its songs until dsize closes: `tags set A01 genre=Jazz`.
  `tags set 1-12 album="Kind of Blue" year=1959` changes many files at once.
- `tags find miles`, `tags find year=1990-1999` or `tags find genre=` (without a genre) search from the folder down. The
  results are a numbered list: `tags set all genre=Jazz`. `tags replace artist "old" "new"` changes words inside a tag. `comment=` with nothing after it takes a tag off.
- `tags number`, `tags from name`, `tags from cue` and `tags rename` turn list order, file names and cue sheets into
  tags, or tags into file names.
- dsize never goes online. Tags you looked up yourself go in with `tags save` (a table for Excel) and `tags load`.

**Covers**: `cover 3` shows them on a page, `cover set A01 front.jpg` puts one in, `cover set A01 auto` takes the
`cover.jpg` next to the songs, `cover check` lists albums with no cover, mixed covers or covers portable players often
can't show. `cover images` finds any picture here and below and gives it a code (`cover set A01 P03`). `cover mem add P03
"comment"` keeps a cover for later (`cover set A01 M01`); the copies are in `covers` in dsize's data folder.

**Sorting**
- `shelve music D:\Music` moves to `Album Artist\Album (Year)\01 Title.flac`. The album artist tag decides; without one,
  the artist; with several artists on one album, Various Artists. Songs without an album tag stay where they are.
- `shelve movies D:\Films` moves to `Title (Year)\Title (Year).mkv` and `Show\Season 01\Show S01E02.mkv`.
- Covers, cue sheets, logs, subtitles and posters go along. Nothing is overwritten.

**Formats**: MP3, FLAC, M4A/MP4/MOV, Ogg Vorbis and Opus are written by dsize itself. MKV needs the free MKVToolNix
(`apps get mkvtoolnix`), only for changing tags inside the file; `help mkv` says when that is worth it. WAV, AIFF, APE, WavPack, WMA, AVI and WebM are shown only.

**Safety**
- Old and new values are shown first, and nothing changes until you type `TAG n` (or `MOVE n` for `shelve`).
- The new tags go into a copy. dsize reads it back and checks that the sound and picture are byte for byte the same
  before it takes the old file's place. MKV files are changed in place by MKVToolNix and read again afterwards.
- `undo` puts the exact old file back (MKV: the old tags and cover), as long as the file hasn't changed since. The old
  tags and covers are kept in `tag-undo` in dsize's data folder, for the most recent changes.
