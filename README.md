# Leitmotif

A private toolkit for your own Spotify data: listening stats ("Better Wrapped") from your Extended
Streaming History export, and playlists built from them, such as one playlist per era of your life.
Everything runs locally, with your own export and your own Spotify app.

## Setup

You need:

- [git](https://git-scm.com/) and [uv](https://docs.astral.sh/uv/)
- your Extended streaming history
- **your own Spotify app: highly recommended.** It's free, but needs Spotify Premium. Much of this project builds on it: playlists,
  covers and artist pictures, genres, the age of your music, and song lengths, which make eras and skips more exact. Without
  one you still get the other statistics, less exact eras and a plainer website.

1. **Request your export now:** Spotify → Account → Privacy settings → **Extended streaming history** (not "Account data").
   It can take days to weeks, and you get an email when it's ready.
2. **Get the code and install it.** As long as the repository is private, ask its owner to invite you on GitHub first.

   ```sh
   git clone https://github.com/Tophyan1/leitmotif.git
   cd leitmotif
   uv sync
   uv run pre-commit install   # only if you'll change the code
   ```

3. **Open the getting-started notebook**, from the same folder, and follow it from the top:

   ```sh
   uv run jupyter lab notebooks/getting_started.ipynb
   ```

It imports the export, helps you create the Spotify app (step 2, which you can do while you wait for the export), shows
your first stats, finds the eras in your listening and previews playlists. Nothing changes on Spotify unless you set
`dry_run=False` yourself.

`data/` and `.env` are git-ignored: your listening data and keys stay on your machine. Spotify's API only gets the IDs of
songs and artists to look up, and the playlists you create.

Besides the eras found in your listening, you can write down your own: copy `eras.example.toml` to `data/eras.toml`.

## Notebooks

- `notebooks/getting_started.ipynb`: the first run with your own export, step by step
- `notebooks/stats.ipynb`: top tracks, artists and genres, skips, listening over time, listening patterns (hours, devices,
  shuffle, skipping), new songs and the age of your music
- `notebooks/era_playlists.ipynb`: preview and create one playlist per era, hand-entered or found in the data (dry
  run by default)
- `notebooks/playlist_cleanup.ipynb`: songs you keep skipping, duplicates and unavailable songs in your playlists
  (report only)

Put your own notebooks in `notebooks/personal/`, which is git-ignored.

## Website

```sh
uv run python -m leitmotif.web
```

opens your music history in the browser: numbers, top songs and artists, and when you listened, for all time, a year, a
month, an era or any dates. A year also shows its eras, the top song and artist of each month and the songs that define
it. Eras have pages of their own, and the timeline shows the songs you couldn't stop playing.
Every song and artist has a page, found through the lists or the search (press `/`), and Habits shows when, on what and
how you listen. Taste is about genres, variety, songs new to you and the age of the music. Compare puts two periods
beside each other, Records has your personal bests, and Playlists keeps the playlists you made with this project up to
date (see below). Choose a period on the strip at the top (drag over months for several, "All time" for everything) or in the
menu. Faint gaps between the eras on the strip are periods that fit no era.

It runs on your computer only; stop it with Ctrl+C. Add `--update` to first fetch the details of songs that are new since
last time. Covers and artist pictures are downloaded from Spotify when first shown.

### Playlists

The page lists the playlists you made with this project and the songs each should have now. Press "Check" to compare one
with Spotify: it shows which songs an update would add, remove or replace, and "Update" then makes those changes. "Not made
yet" has playlists it can still make for you, such as one per era or season.

- Nothing on Spotify changes until you confirm it, and the website never deletes a playlist.
- New playlists are public, as Spotify ignores the setting. You can make them private in the Spotify app.
- Checking, updating and making need your Spotify app and the login a notebook saved. If you haven't logged in yet, run
  `notebooks/playlist_cleanup.ipynb` once.

## A new export

When Spotify sends you a newer export, close anything that uses the current one and run:

```sh
uv run python -m leitmotif.new_export "path/to/my_spotify_data.zip"
```

It checks that the new export has every play of the current one, shows what's new (months, tracks, eras) and then switches.
If a play is missing, it lists what and changes nothing. The previous export is kept next to it under another name; your
era files and playlists stay as they are. Add `--check` to only check.

## Scripts

One-off checks that aren't part of the package:

- `scripts/check_export_completeness.py`: does the export in use have every play other exports have? Run it before
  deleting older exports (see the script's docstring for usage). Read-only.

## Package

`src/leitmotif/`, usable from notebooks or scripts:

- `export`: load the export (`load_history`), filter by date, music plays only
- `client`: Spotify API client from `.env`, app-only or logged in (`spotify_client(scope)`)
- `metadata`: track and artist data from the API, cached in `data/cache/` so each item is fetched once
- `stats`: rankings, skip rates, end reasons, listening over time, genres
- `scoring`: how much a track defines a period (its best 7 days of weighted plays × lift over its usual share)
- `eras`: eras as named periods, and the files they are saved in
- `era_ranking`: the top songs of an era (ranked by `scoring` by default)
- `songs`: which tracks are the same song (single, album, re-upload, radio edit, extended mix)
- `pictures`: covers and artists' profile pictures, downloaded once and kept small in `data/cache/`
- `obsessions`: each song's most intense week, and the biggest ones per month or year
- `lookup`: your history with one artist or song (`artist_profiles`, `song_profiles`, `find`)
- `timeline`: a chart of the obsessions over your eras
- `skips`: what counts as a skip (the forward button before half of the track)
- `patterns`: when you listen (in local time), on what device, on shuffle or by choice, and how much you skip
- `discovery`: how much of your listening is new to you, and how old the music was when you played it
- `overview`: the basics per year or overall: hours, plays, busiest day, longest streak, top songs and artists
- `periods`: periods to look at: all time, a year, a month, an era or any dates
- `variety`: whether you play a few artists heavily or many lightly, and your favourite artist of each year
- `sessions`: listening sessions, how long they usually are and the longest ones
- `localtime`: when plays really started, in the time zone of the country you were in
- `charts`: small SVG charts for the patterns
- `first_run`: setup check and other help for the getting-started notebook
- `new_export`: check a new export and switch to it if it's complete

`web/`: the website (`library`: the loaded history, `app`: the server, `static/`: the pages)

`playlists/`: what goes in a playlist, and creating and updating it on Spotify

- `writing`: create and update playlists, e.g. one per era
- `registry`: which playlists this toolkit made, to update them in place
- `checking`: what an update would change, compared with the playlist on Spotify
- `releases`: swaps tracks unavailable in your country for another release of the same song
- `rediscover`: songs that once defined an era and have mostly faded since
- `evergreens`: songs that keep coming back era after era
- `long_obsessions`: songs you kept playing for months, in time order
- `seasonal`: songs that come back in the same season or month, e.g. every summer
- `cleanup`: what could be cleaned up in your playlists (read-only)

`detection/`: finding eras, and comparing and tuning the settings

- `coherent_eras`: music eras found in the listening data (`coherent_eras`), independent of hand-entered ones
- `runs`: saved era detection runs in `data/runs/era-detection/`, to compare settings
- `sweep`: screen many detection settings automatically (proxy metrics, finalists)
- `abtest`: blind A/B judging of two variants in a notebook, answers in `data/ab/`

## Development

```sh
uv run playwright install chromium   # once, for the website's tests
uv run pytest         # add --cov for coverage; CI needs at least 90 %
uv run pytest -m "not slow"   # without the notebooks and the browser
uv run mypy           # type checks
uv run ruff check     # lint
```

Pre-commit runs ruff, mypy, nbstripout (notebook outputs are never committed), gitleaks and basic file checks.
GitHub runs the same checks (except gitleaks) and the tests on every pull request.
The tests also run the getting-started and stats notebooks with a made-up export. Dependabot suggests updates once a month.
Design decisions are recorded in `docs/adr/`.
