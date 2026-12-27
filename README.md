# Leitmotif

A private toolkit for your own Spotify data: listening stats ("Better Wrapped") from your Extended
Streaming History export, and playlists built from them, such as one playlist per era of your life.
Everything runs locally, with your own export and your own Spotify app.

## Setup

1. **Install** [uv](https://docs.astral.sh/uv/), then from the repo root:

   ```sh
   uv sync
   uv run pre-commit install
   ```

2. **Get your export.** In Spotify, request your **Extended streaming history** (Account → Privacy
   settings; it takes a few days). Extract it so the files sit in:

   ```
   data/Spotify Extended Streaming History/Streaming_History_Audio_*.json
   ```

   `data/` is git-ignored: your listening data never leaves your machine.

3. **Create a Spotify app** at <https://developer.spotify.com/dashboard> (Web API). Copy `.env.example`
   to `.env` and fill in its client ID and secret. For playlists, also add the `SPOTIFY_REDIRECT_URI`
   from `.env` (default `http://127.0.0.1:8888/callback`) to the app's Redirect URIs.

4. **For era playlists**, copy `eras.example.toml` to `data/eras.toml` and fill in your own eras.

5. Open the notebooks with `uv run jupyter lab`, or point your IDE at `.venv`.

## Notebooks

- `notebooks/stats.ipynb`: top tracks, artists and genres, skips, listening over time, listening patterns (hours, devices,
  shuffle, skipping)
- `notebooks/era_playlists.ipynb`: preview and create one playlist per era, hand-entered or found in the data (dry
  run by default)
- `notebooks/playlist_cleanup.ipynb`: songs you keep skipping, duplicates and unavailable songs in your playlists
  (report only)

Put your own notebooks in `notebooks/personal/`, which is git-ignored.

## Music history page

```sh
uv run python -m leitmotif.history_page
```

writes `data/reports/music-history.html`: a timeline of your listening, eras and obsessions, and a chapter per era with
its songs and artists. It uses `data/eras.toml` and, if present, `data/detected-eras.toml`. The page is one file that loads
nothing from the internet, but it does contain your listening data, so share it only if you mean to.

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
- `playlists`: eras, era previews, playlist creation (ranked by `scoring` by default)
- `songs`: which tracks are the same song (single, album, re-upload, radio edit, extended mix)
- `rediscover`: songs that once defined an era and have mostly faded since
- `evergreens`: songs that keep coming back era after era
- `seasonal`: songs that come back in the same season or month, e.g. every summer
- `obsessions`: each song's most intense week, and the biggest ones per month or year
- `timeline`: a chart of the obsessions over your eras
- `patterns`: when you listen (in local time), on what device, on shuffle or by choice, and how much you skip
- `localtime`: when plays really started, in the time zone of the country you were in
- `charts`: small SVG charts for the patterns
- `cleanup`: what could be cleaned up in your playlists (read-only)
- `history_page`: your music history as one local web page
- `new_export`: check a new export and switch to it if it's complete
- `eras`: music eras found in the listening data (`coherent_eras`), independent of hand-entered ones
- `runs`: saved era detection runs in `data/runs/era-detection/`, to compare settings
- `sweep`: screen many detection settings automatically (proxy metrics, finalists)
- `abtest`: blind A/B judging of two variants in a notebook, answers in `data/ab/`

## Development

```sh
uv run pytest
```

Pre-commit runs ruff, nbstripout (notebook outputs are never committed), gitleaks and basic file checks.
Design decisions are recorded in `docs/adr/`.
