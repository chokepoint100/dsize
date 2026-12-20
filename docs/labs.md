# dsize Labs

Labs features are **experimental and opt-in**. They are being tried out before they become normal dsize
features, so each one stays off until the person using dsize switches it on. This is not a hidden or secret
mode: the switch is a normal setting, the code marks where each Labs feature starts and ends, and once a
feature is on its commands are listed in `help` and `help adv`.

| Feature  | Switch on                          | What it does |
|----------|------------------------------------|--------------|
| Darkroom | `labs on darkroom`, then type `ENABLE DARKROOM` | Step through photos, videos and music, rate each with one key, split keepers from rejects; check whether FLAC files are really lossless. |

- `settings labs` (or `labs`) lists the features and whether each is on.
- `labs off darkroom` switches it off. Ratings made with it stay in `review`.
- The switch is saved in `settings.json` under `labs`.
- While a feature is off, its commands behave like any unknown command and are not in help.

## Darkroom (`sift`)

Start in a folder: `sift` (or `sift photos`, `sift videos`, `sift music`, `sift unrated`, `sift in mpv`).
`help sift` has every option.

**Where things show**
- Photos (JPEG, PNG, WebP, GIF, BMP, AVIF and RAW) show in a private page in your browser. The page is served
  by dsize on 127.0.0.1 only, at a random address for that session; requests from other hosts, or that change a
  rating without the session key, are refused. It ends with `sift stop` or when dsize closes.
- RAW files show the full-size JPEG preview the camera stored in them (read by dsize; ExifTool covers more).
- Video, music and HEIC play in mpv once it is paired; you rate inside its window with the same keys.

**Keys:** Right/Left move, 1-5 rate, 0 worst, K keep, X or Del reject, `-` take off, U undo,
Shift+Right next unrated, Z zoom 100%, Space play/pause, A auto-advance, ? all keys, Esc pause.

**Safety**
- Rating never changes a file. Ratings go into dsize's review ratings.
- `sift xmp on` (off by default) also writes `<photo>.xmp` sidecars. It keeps anything else already in them.
- `sift split <folder>` moves keepers there and rejects to a holding folder
  (`<drive>\_dsize_moved\darkroom-rejects-<time>`), each with the usual typed `MOVE n` phrase, verified copy and
  `restore` to undo. Unrated items stay where they are.
- `sift rejects bin` / `sift rejects perma` empty the holding folders, again with the usual typed phrases.

**Helper apps** (all free, all optional): mpv (video, music, HEIC), ExifTool (more RAW previews), FFmpeg (more
audio formats for `sift trueflac`). `sift apps` finds and pairs them. `sift apps get <app>` opens the app's
official download page; dsize never downloads or installs anything itself.

**Is it really lossless?** `sift trueflac` looks for the shelf lossy encoders leave in the spectrum and gives
LOSSLESS, LOSSY? (with the MP3 bitrate it looks like), UPSAMPLED, PADDED or UNSURE. `sift spectrum <#>` shows the
picture. It is a strong hint, not proof: some recordings stop early by nature.
