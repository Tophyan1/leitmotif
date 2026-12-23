# Better Wrapped

Custom Spotify listening statistics from your own Extended Streaming History export,
enriched with metadata from the Spotify Web API.

## Setup

1. Install [uv](https://docs.astral.sh/uv/), then from the repo root:

   ```sh
   uv sync
   uv run pre-commit install
   ```

2. Create a Spotify app at <https://developer.spotify.com/dashboard>, copy `.env.example`
   to `.env` and fill in `SPOTIFY_CLIENT_ID` and `SPOTIFY_CLIENT_SECRET`.

3. Request your **Extended streaming history** from Spotify (Account → Privacy settings) and
   extract it so the files sit in:

   ```
   data/Spotify Extended Streaming History/Streaming_History_Audio_*.json
   ```

   `data/` is git-ignored: it holds personal data and never leaves your machine.

4. Open the notebooks with `uv run jupyter lab`, or point your IDE at `.venv`.

## Layout

- `src/leitmotif/pipeline.py`: loading the streaming history and fetching track/artist metadata
- `notebooks/`: analysis (`better_wrapped.ipynb`), era playlists (`playlist_from_period.ipynb`),
  exploration (`sample.ipynb`, `extra_data_collection.ipynb`)

Notebook outputs are stripped on commit by the `nbstripout` pre-commit hook.

## Planned statistics

- Most listened songs by listening time and by number of plays (optionally filtering skips)
- Most skipped songs, above a minimum play count
- Most listened artists and genres
- Listening habits over time: artist/song streams with weekly aggregation
