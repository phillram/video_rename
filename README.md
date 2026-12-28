# video_rename

Renames movie and TV downloads into one consistent style for Plex. One Python file, no dependencies.

```
D:\Movies\Name (2026)(1080p).mkv
D:\Movies\Name (1986) (Director's Cut)(1080p).mkv
D:\Movies\Harbor Night Collection\Harbor Night (1985)(1080p).mkv
D:\TV\Show (1996)\Season 2 (1997)\Show - S02E01 - Episode Title (480p).avi
```

## Use

```
python video_rename.py               # dry run: lists every rename, changes nothing
python video_rename.py --apply       # rename
python video_rename.py --undo journals\video_rename_<date>.jsonl
```

`--movies <folder>` and `--tv <folder>` point it somewhere other than `D:\Movies` and `D:\TV`.

`--apply` will not start if two files would get the same name, a name is already taken,
or a question is still open. Running it again on renamed folders finds nothing to do.

## Questions

When the files don't say something, the dry run asks (in a console) or lists it with a key:

```
== Questions: 2
  - [show|The.Kiln.S03.1080p.WEB.h264-GRP] New show 'The Kiln': what year did it start?
  - [season|The Kiln|3] What year did season 3 of 'The Kiln' start?
```

Answer without prompts:

```
python video_rename.py --answer "show|The.Kiln.S03.1080p.WEB.h264-GRP=The Kiln (2022)" --answer "season|The Kiln|3=2024"
```

| Key | Value |
|---|---|
| `show\|<folder>` | `Name (Year)`, the show's name and first year |
| `season\|<show>\|<n>` | year season *n* started (season 1 is the show's year) |
| `movie_years\|<title>` | year |
| `absolute\|<show>` | which episode number starts each season, `1=1,2=13`, for shows numbered straight through |
| `res\|<file or folder>` | `2160p` `1440p` `1080p` `720p` `576p` `480p`, only if the header can't be read |

Answers are saved in `video_rename_rulings.json` and never asked again. Edit it by hand
to fix a title the filename words wrongly:

```json
"movie_titles": {"Moth-Man Bright New Day": "Moth-Man - Bright New Day"}
```

A show's `aliases` are the other names its folders or files use.

To name a season, add `season_names` to the show by hand. The name goes in the season
folder only, never in the episode file names:

```json
"Sky - Nine Islands": {"year": 2026, "season_names": {"1": "Book 1 - Arrival"}}
```

gives `Sky - Nine Islands (2026)\Season 1 - Book 1 - Arrival (2026)\`.

To fix an episode title the filename words wrongly, add `episode_titles` to the show:

```json
"episode_titles": {"S01E08": "The Visitors (Part 1)", "S01E09": "The Visitors (Part 2)"}
```

## Rules

- The filename is the source of truth for title, year, episode numbers and episode title.
  Release junk (`WEB-DL`, `x265`, `DDP5.1`, groups) and leading pack numbers (`01.01. `) are removed; dotted names become spaced.
- Resolution comes from the video header (MKV, MP4, AVI), judged on width so a letterboxed
  1920x800 film is `1080p`. Under 576p is `480p`. If the header can't be read, the
  filename's resolution is used.
- Movies go flat in the movies folder. One downloaded inside its own folder is moved up;
  the folder stays if anything else (an `.nfo`) is left in it.
- A top-level folder holding two or more movies is a collection. It stays, renamed
  `Name Collection` (`Harbor Night Collection 1985-2013 1080p BluRay` becomes
  `Harbor Night Collection`), and its movies are renamed inside it.
- Editions kept: Director's Cut, Extended, Final Cut, Special Edition, Theatrical, Unrated, Uncut,
  Uncensored, Remastered, Despecialized. The edition goes after the year,
  `Name (1985) (Remastered)(1080p)`: before it, Plex reads it as part of the title and can lose
  the match.
- Each top-level TV folder is one show. Episodes are read from `S01E01`, `S01 E01`, `1x01`,
  `101` in a Season 1 folder, or `E01` in a season folder. `[Part 1]` becomes `(Part 1)`;
  `S01E01a` and `S01E01-E02` are kept. Season 0 goes in `Specials`.
- Anime packs numbered straight through (`[Group] Show - 13v2 [CRC]`) are read too. Outside a
  season folder the tool asks where each season starts, so `13` can become `S02E01`.
  A `v2` after an episode number is a release version and is dropped.
- YouTube-style names work too: `Quiz Night Season 22, Episode 8 - 'The wrong buzzer.' ｜ Full Episode`
  becomes `Quiz Night - S22E08 - The wrong buzzer`, without the quotes, period or tail.
- Anything in a show folder that isn't an episode keeps its name and goes to the show's
  `Extras` folder for sorting by hand. Check that list in the dry run: an episode the
  script couldn't read lands there too.
- Subtitles (`.srt`, `.ass`, `.vtt`, …) named like a video move with it, keeping `.en`.
- Case-only renames go via a temporary name (exFAT ignores them otherwise). Every rename is
  checked by exact name and size. Folders left empty are removed.

## Undo

Each `--apply` writes `journals/video_rename_<date>_<time>.jsonl`. **Keep these:** they
are the only record of the old names.

## Tests

```
python test_video_rename.py
```
