# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A private, local toolkit for Spotify data (see `docs/adr/0001-build-a-private-spotify-toolkit.md`): listening stats
from a user's Extended Streaming History export, and playlists built from those stats. More features will follow.
The owner is the main user; friends may later clone it and run it with their own export and Spotify app. So:

- Logic lives in the `leitmotif` package; notebooks stay thin and call it.
- Nothing personal in tracked files: data, credentials and personal config (e.g. eras) are git-ignored.
- Don't assume one person's export: discover files by pattern, handle missing columns and non-music rows.

## Environment

- **uv** (`pyproject.toml`, `uv.lock`, Python 3.13): `uv run …`, `uv add …`. Tests: `uv run pytest`.
- Pre-commit: ruff (lint + format, line length 120), mypy, oxlint (JavaScript), nbstripout, gitleaks, file checks. If a
  hook modifies files, re-stage and commit again.
- Types: `uv run mypy` checks `src/` and `scripts/` in strict mode, with `pandas-stubs`. Rows from `itertuples()` go in a `list[Any]`, as
  the stubs can't know their columns.
- Tests: warnings are errors (`[tool.pytest]`); `tests/test_notebooks.py` runs the getting-started and stats notebooks without network
  and checks the package imports of every tracked notebook. Personal ones aren't checked: update them when moving things.
  `tests/test_web_pages.py` opens the website in Chromium (`uv run playwright install chromium`) and fails on any console error.
  No test can reach spotify.com (`no_real_spotify` in `conftest.py`); use the stand-ins in `tests/fakes.py`.
  `-m "not slow"` skips the notebook runs and the browser.
- CI (`.github/workflows/ci.yml`): the pre-commit hooks (except gitleaks) and the tests with ≥ 90 % coverage, on every pull request and on `main`.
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
  `song_releases` (discovered, earliest release date among the releases played), `discovery_rate` (plays within 90 days of
  discovery; empty in the first 12 months of regular listening), `release_ages`, `release_decades`; `layers` (plays per year their song was discovered in; the first year has all before it too) and `still_played`. Release dates come from
  `metadata.cached_recordings`; fetches nothing. `regular_since` is the one rule for when regular listening began: the first month with 20 plays of ≥ 30 s.
- `genres.py`: `top_genres`, `alike` (genres with ≥ 80 % of their listening in common), `distinct_genres` (those in one row),
  `genre_years` (the top 3 of any year) and `known_share`, from the genres of a play's artist (`artist_genres`, from the
  metadata cache); a play counts for each of them, shares are of the time with a known genre.
- `overview.py`: `overview` (hours, plays, songs, artists, days, busiest day, longest streak), `top_songs` (by plays) and
  `top_artists` (by time); per year, or everything with `freq=None`; plays of ≥ 30 s, songs merged, days in UTC.
- `records.py`: `records(plays, sessions, start, end, regular)`: personal bests between two days (busiest day, repeats, 100 plays, streaks, breaks,
  comebacks, exploring), from `discovery.song_plays`; of equals the first, with `equalled`, or else the `next` best.
- `comparison.py`: `movers`: songs or artists by how much more you played them in one period than in another.
- `periods.py`: `Period` (id, label, dates, `era_set`, `shortened`; read these, not its ID or label; `era_id` makes an era's ID) and `Calendar` (`period(id)`, `neighbours`, `compared_with`, `matched`: as many days of a year as of an unfinished one); IDs `all`, `2025`,
  `2025-03`, `era:detected:<start>`, `<first>..<last>` (`one_day` if both are the same; those have a page of their own). A play belongs to the period it **started** in (UTC); `filter_by_date` goes by the end.
- `days.py`: `day_sessions(played, day)`: one day's sessions from `sessions.session_plays`; `minutes_per_day` and `fifths` (the calendar's colours).
- `comebacks.py`: `comebacks(plays, regular)`: songs back after over a year of silence with ≥ 5 plays since.
- `variety.py`: `variety` (share of plays of the top 10 artists; artists per 1,000 plays, the exact average over random
  draws, so years compare fairly; needs ≥ 1,000 plays) and `favourite_artists`; per year by default, from plays of ≥ 30 s.
- `sessions.py`: `sessions(history, gap_minutes=30)`: music without a longer break (breaks of 20–45 min are the rarest);
  length = minutes listened, without pauses; under 30 s of music isn't one. `session_plays` has every play with its session. `session_lengths(found)`: median and top
  tenth per year.
- `new_export.py`: `uv run python -m leitmotif.new_export <zip or folder> [--check]`: unpacks into a temporary folder in
  `data/`, compares plays (logged time, item, ms played, counting repeats), reports new months and `era_changes` against
  `data/detected-eras.toml`, and switches by renaming as the last step. The old export is kept as `… - until <date>`.
- `first_run.py`: `check_setup`, `song_weights` and `song_genres` (go on with what's cached if Spotify can't be asked), `keep_eras` (never
  overwrites `data/detected-eras.toml`); used by the getting-started notebook.
- `charts.py`: `heatmap`, `stacked_shares`, `share_lines`: SVG strings from those tables; shared colours and `svg_text`.
- `files.py`: `write_text` replaces a file only once the new one is complete; use it for anything kept in `data/`.
- `tomlio.py`: minimal TOML writer (`tomllib` only reads). `eras.save_eras` writes `Era`s with their `kind`.

`web/` (ADRs 0011, 0013): `uv run python -m leitmotif.web`, on 127.0.0.1:8750. Changes playlists on Spotify only from a confirmed button.

- `library.py`: `Library(history)`: loaded once; `plays(period)` (from `music`: songs merged over the whole history),
  `once(key, calculate)` keeps the results of one page; those of several have names (`song_plays`, `warmed_up`, `sessions`, `skipped`, `songs(period)`,
  `top_cover(period)`), `calendar()` rereads changed era files, covers and pictures are downloaded when first shown.
- `cards.py`: `song` and `artist` build every song and artist a page shows, `text` words a missing name ("Unknown"); use them on every page.
- `models.py`: what pages receive (pydantic); `overview.py` (also a year's months and defining songs), `day.py` (a single day, and the calendar on All time), `film.py` and `guess.py` (the film and the game), `week.py` (this week in every year, on All time; `today()` is the only place that asks the date), `eras.py` (cards, an era's story and defining songs) and `timeline.py`
  (obsessions), `music.py` (lists, song and artist pages, search; from `lookup.py`) and `habits.py`
  (from `patterns.py`, `skips.py`, `sessions.py`) and `taste.py` (from `genres.py`, `variety.py`, `discovery.py`) build it;
  `trends.py` has the shares per quarter that the last two use, `shared.py` what else several pages show (numbers, bars, hours of the week, covers).
  `playlists.py` (the registered playlists and the songs each should have now, as `refresh_playlists` builds them; and those it could make, with IDs from `new:`). Only its
  `check_of`, `update` (only what the last check showed, else it asks for a new check) and `make` ask Spotify.
  `compare.py` (periods of different length: averages per 30 days) and `records.py` use the modules of the same subject. No statistics in `web/`: they go in the modules above.
- `app.py`: routes, `PAGES`, security headers (strict CSP: no inline scripts or styles), the host check, and the origin check for anything but GET.
- `run.py`: `update` (fetch missing details), `prepare`, and `open_site(history)`, which runs the site from a notebook.
- `static/`: Preact + htm from `vendor/` (as published, no build step); `js/lib.js` (`useServer`, `useAddress`, `go`, `Link`, formats), `charts.js` (`Plot`,
  `steps`: every chart's scale, and the mark for the chosen period),
  `periods.js` (strip and menu), `songs.js` (covers and lists), `shared.js` (`PlainHead`: the top of a page without a cover, facts, listening over time, a mosaic of covers), `year.js` (a year's months and eras on one axis, on the Overview page), `day.js` and `calendar.js` (a single day, and every day as a square), `soundtrack.js` (a cover per month, on All time), `week.js` (above it), `layers.js`, `reigns.js` and `comebacks.js` (on Taste), `alike.js` (on Eras), `fading.js` (on Timeline), `film.js` and `guess.js` (pages linked from the soundtrack, not in the menu), `places.js` (All time and years; countries are off by default: hidden and not even loaded until asked for), `checks.js` (checking, updating and making playlists, which goes on while you change pages), one file per page (`app.js` lists them; a page returns its `head` and `body`). Colour comes from the top cover (`colour.js`, `--tone`).

`playlists/`: a new playlist kind goes here, with its builder in `refresh.playlist_tracks_for`.

- `writing.py`: `create_playlist`, `create_era_playlists`
  (`dry_run=True` by default; computes weights when ranking by score). Spotify's API ignores `public=False` (on
  create and on change), so private playlists raise unless `require_private=False`; then make them private in the app.
  `update_playlist` (dry run by default) replaces a playlist's tracks in place and returns a `PlaylistDiff`.
- `reading.py`: `own_playlists`, `playlist_items`, `playlist_track_uris`: what is on Spotify now.
- `checking.py`: `check_playlist` → `PlaylistCheck`: what an update would change (added, removed, replaced by another release,
  reordered); `save_check` / `load_checks` keep the last one per playlist in `data/playlist-checks.json`. It is outdated once the
  playlist should have other songs (`expected`).
- `releases.py`: `playable_releases(sp, uris, history)` swaps tracks unavailable in your country for another release of the
  same song before a playlist is written.
- `registry.py`: git-ignored `data/playlists.toml` maps playlists to what builds them (`kind`, `source`), so they
  are rebuilt in place (keeping URL and visibility); `register_era_playlists` finds existing ones by name;
  an era renamed in its file is found by the dates kept in the registry (`current_era`, `find_registered`).
- `refresh.py`: `refresh_playlists(sp, history, names=None, dry_run=True)` rebuilds registered playlists and returns
  their diffs;
  `create_registered_playlist` creates one of a kind ("era", "rediscover", "evergreens", "seasonal",
  "obsessions") and registers it (dry run by default); `NotRegistered` if it was made but the registry can't be saved.
- `selection.py`: `best_songs`: the end of every ranking (limit per artist, then length).
- `rediscover.py`: `rediscover_ranking(history, eras, weights)`: songs whose weighted plays in the export's last 6
  months are at most 10 % of those in their best era, by best era score, ≤ 2 per artist, 50 songs
  (ADR 0005).
- `evergreens.py`: `evergreen_ranking(history, eras, weights)`: staying power × log(1 + all weighted plays), staying
  power = √(share of all eras × share of eras since its first), an era counting from 3 weighted plays; in ≥ 25 % of all
  eras, played in the export's last 12 months, ≤ 2 per artist, 75 songs (ADR 0006).
- `long_obsessions.py`: `long_obsessions(history, weights)`: songs with ≥ 30 weighted plays in their best 90 days
  (versions merged), in time order; no limit.
- `seasonal.py`: `SEASONS` (name → months), `seasonal_ranking(history, months, weights)`: lift within each year × summed
  yearly log volume; ≥ 2 years with ≥ 2 weighted plays, lift ≥ 1.2, ≤ 2 per artist, up to 50 songs.
- `cleanup.py`: `cleanup_report(sp, history, names=None)`: per own playlist, songs you keep skipping (`song_skips`: forward
  button before half of the track, compared with your usual share in those months), duplicates, other versions and songs
  unavailable in your country. Read-only; `generated` marks playlists from the registry, where removals don't last.

`detection/`: finding eras, and comparing and tuning detection settings.

- `coherent_eras.py`: `weekly_profiles` (weeks × artists/tracks), `similarity_matrix`, `coherent_eras` (greedy stretches of
  mutually similar weeks; defaults bar 0.5, min 12 weeks, smoothing 8, min plays 20, track profiles, the owner's
  A/B choice; with `include_gaps`, the periods between are returned as `Era`s of
  kind "transition" or "quiet").
- `runs.py`: `DetectionParams`, `run_detection` saves each run to `data/runs/era-detection/<id>/` (`params.toml`,
  `eras.toml`, `summary.toml`; id = hash of settings, data, play weights, commit); `load_run`, `list_runs`, `compare_runs`.
- `sweep.py`: `run_metrics` (coherence, distinctness, specificity, stability), `sweep(grid)`, `finalists`,
  `visibly_different`.
- `abtest.py`: `ABTest(experiment)`: `add_pair(context, {variant: lines})` with random sides, `judge()` widget,
  `results()` hidden until all trials are answered; `describe_ranking`, `describe_eras` make the lines.
  Judging notebook: `notebooks/personal/ab_judging.ipynb`.

Notebooks: `notebooks/getting_started.ipynb` (for a friend's first run), `notebooks/stats.ipynb`, `notebooks/era_playlists.ipynb`, `notebooks/playlist_cleanup.ipynb`; personal ones in git-ignored
`notebooks/personal/`.

Scripts (`scripts/`): standalone one-off checks, deliberately outside the package (no tests);
`check_export_completeness.py` compares the export in use with older Extended / Account Data exports.

## Data (git-ignored, personal)

- Export: `data/Spotify Extended Streaming History/Streaming_History_{Audio,Video}_*.json`
- API cache: `data/cache/`; eras: `data/eras.toml` (template: `eras.example.toml`)
- Key columns: `ts`, `ms_played`, `master_metadata_track_name`, `master_metadata_album_artist_name`,
  `spotify_track_uri`, `reason_start`, `reason_end`, `shuffle`, `skipped`, `content_type`
- `skipped` is false on every play from 2015 to 2022-10-17; since then it is true exactly when `reason_end` is `fwdbtn`,
  `backbtn` or `endplay` (ADR 0010).
