"""Help for the first run with your own export (see `notebooks/getting_started.ipynb`)."""

from pathlib import Path

import pandas as pd
import requests
import spotipy
from spotipy.oauth2 import SpotifyOauthError

from leitmotif.client import RateLimited, spotify_client, spotify_credentials
from leitmotif.export import history_files, tracks_only
from leitmotif.metadata import cached_recordings, get_tracks
from leitmotif.paths import HISTORY_DIR
from leitmotif.playlists import Era, music_eras_only, save_eras
from leitmotif.scoring import play_weights

ANY_TRACK = "spotify:track:4uLU6hMCjMI75M1A2tKUQC"


def check_setup(history_dir: Path = HISTORY_DIR) -> bool:
    """Print whether the export and the Spotify app are ready, and what to do if not."""
    problems = {
        "Export": None if history_files(history_dir) else f"No history files in {history_dir}; see step 1",
        "Spotify app": _app_problem(),
    }
    for what, problem in problems.items():
        print(f"{what}: {problem or 'OK'}")
    return not any(problems.values())


def _app_problem() -> str | None:
    try:
        if not all(spotify_credentials()):
            return "SPOTIFY_CLIENT_ID or SPOTIFY_CLIENT_SECRET is empty in .env; fill them in, see step 2"
        sp = spotify_client()
        sp.track(ANY_TRACK)
    except KeyError as missing:
        return f"{missing.args[0]} is missing; copy .env.example to .env and fill it in, see step 2"
    except SpotifyOauthError:
        return "Spotify doesn't accept the client ID and secret in .env; copy them again from the app's settings"
    except RateLimited as limit:
        return str(limit)
    except spotipy.SpotifyException as error:
        hint = " (does the app's owner have Spotify Premium? It is required)" if error.http_status == 403 else ""
        return f"Spotify refused the request: {error.msg.strip()}{hint}"
    except requests.RequestException:
        return "Can't reach Spotify; check your internet connection"
    return None


def song_weights(sp: spotipy.Spotify, history: pd.DataFrame) -> pd.Series:
    """`scoring.listening_weights`, but it goes on if Spotify's request limit is reached before all songs are fetched.

    The most played songs are fetched first and everything fetched is kept, so running it again later continues. For
    songs still missing, a play of 30 seconds counts as a full one.
    """
    uris = tracks_only(history)["spotify_track_uri"].value_counts().index.tolist()
    try:
        get_tracks(sp, uris)
        print(f"Details of all {len(uris):,} songs are there")
    except RateLimited as limit:
        known = len(cached_recordings().index.intersection(uris))
        print(f"{limit}. Details of {known:,} of {len(uris):,} songs are there, your most played ones first.")
        print("You can go on with these. Run this cell again later to get the rest, then the ones below it.")
    return play_weights(history, cached_recordings()["duration_ms"])


def keep_eras(eras: list[Era], path: Path) -> bool:
    """Save detected eras to `path`, unless there is a file already: it may have your own names in it."""
    if path.exists():
        print(f"Kept your eras in {path}")
        return False
    if not music_eras_only(eras):
        print("No eras found: this needs at least a few months of regular listening")
        return False
    save_eras(music_eras_only(eras), path, header="Eras found in your listening. Change the names to your own.")
    print(f"Saved to {path}")
    return True
