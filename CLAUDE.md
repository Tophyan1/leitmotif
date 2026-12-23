# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A personal "Better Wrapped" project: custom Spotify listening statistics generated from a user's exported
Extended Streaming History data, enriched via the Spotify Web API. Setup and planned statistics are in `README.md`.

## Environment

- Managed with **uv** (`pyproject.toml`, `uv.lock`, Python 3.13). Use `uv run …` / `uv add …`; there is no conda
  env or `requirements.txt`.
- Pre-commit hooks: nbstripout, gitleaks, ruff (lint + format), large-file and whitespace checks.
- Credentials come from `.env` (`SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET`), loaded by
  `spotify_credentials()`. Never hardcode them in notebooks.

## Architecture

**Package `src/leitmotif/` (installed editable by uv)**
- `pipeline.py`:
  - `REPO_ROOT`, `DATA_DIR`, `HISTORY_DIR`: absolute paths, so notebooks work from any cwd
  - `audio_history_files()`: the export's `Streaming_History_Audio_*.json` files
  - `spotify_credentials()`: reads credentials from the environment / `.env`
  - `read_all_streaming_data(filenames)`: loads the history into a typed pandas DataFrame 
  - `get_every_track(sp, streaming_data)` / `get_every_artist(sp, tracks)`: batch-fetch metadata from the
    Spotify API (batch size 50, the API max). Both have a TODO to cache results to disk.

**Notebooks (`notebooks/`)**: import from `leitmotif.pipeline`. Git-ignored (`/notebooks/*.ipynb`) until
they are cleaned up; they exist only locally.
- `better_wrapped.ipynb`: main analysis
- `playlist_from_period.ipynb`: creates Spotify playlists from the top tracks of a time period (OAuth; its
  token cache `.cache` is git-ignored)
- `extra_data_collection.ipynb`: inspects cached track data

## Data (git-ignored, personal)

- Streaming history: `data/Spotify Extended Streaming History/Streaming_History_Audio_*.json` (yearly files);
  an older export with a different file split is in `data/Spotify Extended Streaming History - Old/`
- Cached API responses: `data/tracks/all.json`, `data/artists/all.json`
- Key DataFrame columns: `ts` (tz-aware datetime), `ms_played`, `master_metadata_track_name`,
  `master_metadata_album_artist_name`, `spotify_track_uri`, `reason_start`, `reason_end`, `shuffle`, `skipped`
