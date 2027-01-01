# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A local toolkit for Spotify data (see `docs/adr/0001-build-a-private-spotify-toolkit.md` and 0016): listening stats
from a user's Extended Streaming History export, and playlists built from those stats. More features will follow.
The owner is the main user, but the repo is public: anyone may clone it and run it with their own export and Spotify app. So:

- Logic lives in the `leitmotif` package; notebooks stay thin and call it.
- Nothing personal in tracked files, commit messages or pull requests, which anyone can read: data, credentials and personal
  config (e.g. eras) are git-ignored.
- Don't assume one person's export: discover files by pattern, handle missing columns and non-music rows.

## Environment

- **uv** (`pyproject.toml`, `uv.lock`, Python 3.13): `uv run …`, `uv add …`. Tests: `uv run pytest`.
- Pre-commit: ruff (lint + format, line length 120), mypy, oxlint (JavaScript), nbstripout, gitleaks, file checks. If a
  hook modifies files, re-stage and commit again.
- Types: `uv run mypy` checks `src/` and `scripts/` in strict mode, with `pandas-stubs`. Rows from `itertuples()` go in a `list[Any]`, as
  the stubs can't know their columns.
- Tests: warnings are errors (`[tool.pytest]`); `tests/test_notebooks.py` runs the getting-started and stats notebooks without network
  and checks the package imports of every tracked notebook. Personal ones aren't checked: update them when moving things.
  The website's tests are split by page: `tests/web/` asks the server, `tests/browser/` opens the pages in Chromium
  (`uv run playwright install chromium`) and fails on any console error, and if text, pictures or links lie over each other at any of
  five widths (`layout.js`; a new page is in that test by itself, a new kind of period isn't). A new chart gets a test with a small
  known history: that more is drawn higher or darker, and one of its sentences in full.
  No test can reach spotify.com (`no_real_spotify` in `conftest.py`); use `FakeSpotify` in `tests/fakes.py`: the real client up to the request, which it answers like
  Spotify, or fails the test for. Let requests fail with `fail(error, "POST .*/items")` instead of replacing methods.
  `-m "not slow"` skips the notebook runs and the browser.
- CI (`.github/workflows/ci.yml`): the pre-commit hooks (except gitleaks) and the tests with ≥ 90 % coverage, on every pull request and on `main`; the tests on Windows too.
- Commands (`[project.scripts]`): `leitmotif` and `leitmotif-new-export`. On Windows `uv` can't reinstall the package while one runs; `python -m leitmotif.web`
  does the same without that.
- `.env`: `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET`, `SPOTIFY_REDIRECT_URI` (OAuth only). Never hardcode them.

## Architecture (`src/leitmotif/`)

- `paths.py`: `REPO_ROOT`, `DATA_DIR`, `HISTORY_DIR`, `CACHE_DIR`; absolute, so code works from any cwd.
- `export.py`: `load_history()` → typed DataFrame sorted by `ts` (UTC, when the play ended), with `started` (by the device's
  clock if known) and a `content_type`
  column (track / episode / audiobook / unknown); offline plays logged when the phone came back online get their real
  end, the export's own time stays in `logged_at` (ADR 0007); `history_files()`, `tracks_only()`, `filter_by_date()` (start included,
  end excluded).
- `ts` or `started`: eras and playlists go by the end of a play (moving it would change results chosen by comparison), the
  website by the start. Functions that both use take `by="ended"` (default) or `"started"`; pass it on, and never replace `ts`.
- `export.py` also has the names shared by every module: `TITLE`, `ARTIST` (columns) and `MS_PER_HOUR`, and
  `counted(plays)`: the plays of ≥ 30 s (ADR 0012); use it wherever only plays that count matter.
- `songs.py`: which tracks are the same song, for every feature (ADR 0008): `same_songs(tracks)` by title and artist
  (ignoring feat. and remasters) or ISRC, within 15 s; radio edits and extended mixes count whatever their length, remixes
  don't. `merge_releases(history)` gives each song's plays its most played URI, title and artist (`versions=True` also merges
  the artist's remixes) and keeps what was really played in `played_uri`, `played_title` and `played_artist`: use
  `export.played_uris(plays)` for anything about the release, such as its length, and `as_played(plays)` for the plays as
  they were. Plays merged already stay as they are, so merge the whole history once and pass that, or a part of it, on.
  `played_tracks(music)` makes the input table of `same_songs`.
  Era detection (`detection.coherent_eras`) still counts tracks, not songs.
- `client.py`: `spotify_client(scope=None)`: client credentials without scope, OAuth with one; token cached in
  `.spotify_token_cache`. Raises `RateLimited` when Spotify asks to wait over a minute, `NoSpotifyApp` without keys;
  `saved_login=True` never starts a login (`NoLogin` instead; use it on the website).
  `explain(problem)` words any of `PROBLEMS`. Everything but playlists must work without an app. Quota (since July 2026, unpublished)
  counts every looked-up ID, also in batches; read a playlist entry's `item`, `track` is deprecated.
- `metadata.py`: `get_tracks` / `get_artists` fetch in batches of 50 and cache to `data/cache/{tracks,artists}.json`
  (URI → API object or null); `tracks_frame` / `artists_frame` flatten them.
  Don't delete or refetch `artists.json`: Spotify now gives some artists fewer genres than when it was saved, or none.
- `credits.py`: `credited(names, album_artist)`: every artist of a song, from Spotify's names and the export's. `merge_releases` puts them in `artists`.
  A play counts in full for each (ADR 0015): use `songs.each_artist(plays)`, a row per play and artist, for any statistic about artists,
  and take totals from the plays. `ARTIST` alone is only for which tracks are one song, limits in playlists, and detecting and naming eras.
- `totals.py`: `totals(plays, "song" | "artist")`: plays, hours, names, first and last play of each; use it for every list or ranking of songs or artists,
  after `counted` where only plays of ≥ 30 s matter. It doesn't rank; sort with `kind="stable"`, so equals keep its order.
- `skips.py`: `early_skips(music, durations=None)`: what counts as a skip, for every feature (ADR 0010): `fwdbtn` before half
  of the track, or before 30 s if its length isn't known. Don't use the export's `skipped`.
- `stats.py`: `top_tracks`, `top_artists`, `top_genres` (by streams or time), `plays` (filter short/skipped),
  `skip_rates`, `end_reasons`, `listening_over_time`.
- `scoring.py`: `play_weights` (completion × start-reason intent, ×0.7 on shuffle), `listening_weights(sp, history)`
  (same, durations from the API), `weights_for(music, weights)` (use it wherever a function takes `weights`: 1 per play
  without them, raises if they don't cover the plays), `era_scores(history, start, end, weights)`: log volume × smoothed lift, clipped 1–10; volume is the most weighted plays in
  any 7 calendar days (`volume="burst"`, ADR 0003) or all of them (`"total"`); `best_window` computes the burst, `best_windows` also when.
- `eras.py`: `Era` (`start` and `end` are `datetime.date`; optional `description` for its playlist), `load_eras` / `save_eras` (`data/eras.toml`, and
  `DETECTED_ERAS_FILE` for found ones), `music_eras_only`, `era_overlap`, `closest_era`, `periods_between(history, eras)`
  ("transition" or "quiet"; the website's strip shows them).
- `era_ranking.py`: `era_ranking` / `era_top_tracks` (`ranking="score"` by default, or `"streams"`; the era's 15 most played
  of 100 always stay, ADR 0009; each song as the version played most in that era). Never writes to Spotify.
- `era_likeness.py`: `likeness(counts)` (era × era, 0 to 1, from plays per song) and `in_common`.
- `places.py`: `stays(local_times)`: stays outside the usual country; plays that say you are at home don't end one, as a foreign SIM card gives those.
- `era_names.py`: `name_eras(history, eras, genres, weights)`: names detected eras after what stood out and the season ("Queen Autumn"), and
  describes them, by fixed rules; only fills in names that are still months (`is_automatic`) and missing descriptions.
- `obsessions.py`: `obsessions(history, weights, start, end, min_burst=7)`: each song's best 7 days (when, weighted
  plays, share of that week's listening); `biggest_per_period(found, "M" | "Y", n)`.
  `days=90, versions=True, min_burst=30` finds songs played steadily for months.
- `fading.py`: `year_after` (plays per 30 days after an obsession's best week) and `fate`: burnt out, faded slowly or stayed, by the plays in months 7–12 (ADR 0014).
- `replay.py`: `weekly_favourites(plays, first, last, limit)`: minutes per week, and the songs played most in the four weeks up to its end; for the film.
- `guessing.py`: `telling_songs(plays)`: songs with ≥ 4 plays in a month and at least twice as many plays in its year as in any other; for the game.
- `lookup.py`: `artist_profiles` / `song_profiles(history, eras, weights)`: one row per artist or song with ≥ 5 plays (of
  ≥ 30 s; only `skip_share` and the best 90 days count shorter ones): rank, first and last play, hours per year, plays by
  local hour, share per era. `find(profiles, text)` ignores case and accents; the website's `lib.js` has its own copy of that
  rule (`plain`). `song_table` / `artist_table(plays)` list everything in some plays;
  `plays_over_time(plays, column, starts)`: the small lines in the lists; `milestones(plays)`: when a song reached 10, 50, 100, 200 … plays.
- `pictures.py`: `saved_picture(url, file, size)`: a cover or profile picture as a small WebP in `data/cache/`, downloaded
  once, None if that fails; `picture_address` picks one of Spotify's sizes; `artist_uris(history)`: artist name → URI.
- `timeline.py`: `obsession_timeline(found, eras)`: SVG string, dots over era bands, hover via `<title>`; no plotting
  dependency.
- `localtime.py`: `local_times` adds country, zone and local wall time (from
  `conn_country`; the nearest play's when unknown); `zones_used` reports them.
- `grouping.py`: `period_starts`, `to_periods` (the month, quarter or year of each play), `every_period` (fills the gaps between) and `By` (streams or time).
- `patterns.py`: `plays_by_hour` (weekday or year × hour, local time), `device_shares`, `start_shares` (shuffle / next in
  order / picked), `skip_shares`; per quarter by default, periods under 50 plays are empty.
- `discovery.py`: how much of your listening is new to you and how old the music was, per song, from plays of ≥ 30 s:
  `song_plays` (each play with when its song was `discovered` and, by the earliest of the releases played, `released`), `discovery_rate` (plays within 90 days of
  discovery; empty in the first 12 months of regular listening), `release_ages`, `release_decades`; `layers` (plays per year their song was discovered in; the first year has all before it too) and `still_played`; `first_plays` (when you discovered each song, first 12 months included) and
  `first_ages` (how old it was then; `Age` says how exactly that is known). Release dates come from
  `metadata.cached_recordings`; fetches nothing. `regular_since` is the one rule for when regular listening began: the first month with 20 plays of ≥ 30 s.
- `genres.py`: `top_genres`, `alike` (genres with ≥ 80 % of their listening in common), `distinct_genres` (those in one row),
  `genre_years` (the top 3 of any year) and `known_share`, from the genres of a play's artists (`artist_genres`, from the
  metadata cache); a play counts once for each genre any of them has, shares are of the time with a known genre.
- `overview.py`: `overview` (hours, plays, songs, artists, days, busiest day, longest streak), `top_songs` (by plays) and
  `top_artists` (by time); per year, or everything with `freq=None`; plays of ≥ 30 s, songs merged, days in UTC.
- `records.py`: `records(plays, sessions, start, end, regular)`: personal bests between two days (busiest day, repeats, 100 plays, streaks, breaks,
  comebacks, exploring), from `discovery.song_plays`; of equals the first, with `equalled`, or else the `next` best.
- `comparison.py`: `movers`: songs or artists by how much more you played them in one period than in another.
- `periods.py`: `Period` (id, label, dates, `era_set`, `shortened`; read these, not its ID or label; `era_id` makes an era's ID) and `Calendar` (`period(id)`, `neighbours`, `compared_with`, `matched`: as many days of a year as of an unfinished one); IDs `all`, `2025`,
  `2025-03`, `era:detected:<start>`, `<first>..<last>` (`one_day` if both are the same; those have a page of their own). A play belongs to the period it **started** in (UTC); `filter_by_date` goes by the end unless told otherwise.
- `days.py`: `day_sessions(played, day)`: one day's sessions from `sessions.session_plays`; `minutes_per_day` and `fifths` (the calendar's colours).
- `comebacks.py`: `comebacks(plays, regular)`: songs back after over a year of silence with ≥ 5 plays since.
- `variety.py`: `variety` (share of plays of the top 10 artists; artists per 1,000 plays, the exact average over random
  draws, so years compare fairly; needs ≥ 1,000 plays) and `favourite_artists`; per year by default, from plays of ≥ 30 s.
- `sessions.py`: `sessions(history, gap_minutes=30)`: music without a longer break (breaks of 20–45 min are the rarest);
  length = minutes listened, without pauses; under 30 s of music isn't one. `session_plays` has every play with its session. `session_lengths(found)`: median and top
  tenth per year.
- `new_export.py`: `uv run leitmotif-new-export <zip or folder> [--check]`: unpacks into a temporary folder in
  `data/`, compares plays (logged time, item, ms played, counting repeats), reports new months and `era_changes` against
  `data/detected-eras.toml`, and switches by renaming as the last step. The old export is kept as `… - until <date>`.
- `first_run.py`: `check_setup`, `song_weights` and `song_genres` (go on with what's cached if Spotify can't be asked), `keep_eras` (never
  overwrites `data/detected-eras.toml`); used by the getting-started notebook.
- `charts.py`: `heatmap`, `stacked_shares`, `share_lines`: SVG strings from those tables; shared colours and `svg_text`.
- `demo.py`: `demo_library()`: the website's library with an invented listener, in a temporary folder, for `leitmotif --demo` and the
  screenshots; points `metadata.CACHE_DIR` there until it ends. `demo_pictures.py` draws its covers and portraits, in styles per genre.
- `files.py`: `write_text` replaces a file only once the new one is complete; use it for anything kept in `data/`. `reading(path)` around reading
  one that people edit (eras, registered playlists) raises `UnreadableFile`, which says what is wrong; the website shows its message.
- `tomlio.py`: minimal TOML writer (`tomllib` only reads). `eras.save_eras` writes `Era`s with their `kind`.

Three parts have their modules described in `.claude/rules/`. Those files load when you read a matching file; before changing
one in another way, or planning work there, read them yourself.

- `web/` (`.claude/rules/web.md`): the local website, `uv run leitmotif`. No statistics here: they go in the
  modules above. Changes playlists on Spotify only from a confirmed button.
- `playlists/` (`.claude/rules/playlists.md`): what is in each kind of playlist, and reading and writing them. Whatever changes
  Spotify is a dry run by default, or needs what was shown first (`changing.py`). A new playlist kind goes here, with a line in `kinds.KINDS`.
- `detection/` (`.claude/rules/detection.md`): finding eras, and comparing and tuning detection settings.

Describe a new module where its part is described, in `.claude/rules/` or above.

Notebooks: `notebooks/getting_started.ipynb` (for a first run), `notebooks/stats.ipynb`, `notebooks/era_playlists.ipynb`, `notebooks/playlist_cleanup.ipynb`; personal ones in git-ignored
`notebooks/personal/`.

Scripts (`scripts/`): standalone one-off checks, deliberately outside the package (no tests);
`check_export_completeness.py` compares the export in use with older Extended / Account Data exports;
`docs_screenshots.py` takes the pictures in `docs/images/` again, from the demo's invented history: run it when a page in them looks different.
`docs/features.md` says what each feature is for: add new ones there.

## Data (git-ignored, personal)

- Export: `data/Spotify Extended Streaming History/Streaming_History_{Audio,Video}_*.json`
- API cache: `data/cache/`; eras: `data/eras.toml` (template: `eras.example.toml`)
- Key columns: `ts`, `ms_played`, `master_metadata_track_name`, `master_metadata_album_artist_name`,
  `spotify_track_uri`, `reason_start`, `reason_end`, `shuffle`, `skipped`, `content_type`
- `skipped` is false on every play from 2015 to 2022-10-17; since then it is true exactly when `reason_end` is `fwdbtn`,
  `backbtn` or `endplay` (ADR 0010).
