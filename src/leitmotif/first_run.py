"""Help for the first run with your own export (see `notebooks/getting_started.ipynb`)."""

from pathlib import Path

import pandas as pd
import spotipy

from leitmotif.client import PROBLEMS, explain, spotify_client
from leitmotif.eras import Era, music_eras_only, save_eras
from leitmotif.export import history_files, tracks_only
from leitmotif.genres import Genres, known_genres
from leitmotif.metadata import artist_uris, cached_recordings, cached_tracks, get_artists, get_tracks
from leitmotif.paths import HISTORY_DIR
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
        spotify_client().track(ANY_TRACK)
    except PROBLEMS as problem:
        return explain(problem)
    return None


def song_weights(history: pd.DataFrame, sp: spotipy.Spotify | None = None) -> pd.Series:
    """`scoring.listening_weights`, but it goes on if Spotify can't be asked for all songs, or there is no app.

    The most played songs are fetched first and everything fetched is kept, so running it again later continues. For
    songs still missing, a play of 30 seconds counts as a full one.
    """
    uris = tracks_only(history)["spotify_track_uri"].value_counts().index.tolist()
    try:
        get_tracks(sp or spotify_client(), uris)
        print(f"Details of all {len(uris):,} songs are there")
    except PROBLEMS as problem:
        known = len(cached_recordings().index.intersection(uris))
        first = ", your most played ones first" if known else ""
        print(f"{explain(problem)}. Details of {known:,} of {len(uris):,} songs are there{first}.")
        print("You can go on with these. Run this cell again later to get the rest, then the ones below it.")
    return play_weights(history, cached_recordings()["duration_ms"])


def song_genres(history: pd.DataFrame, sp: spotipy.Spotify | None = None) -> Genres:
    """The genres of the artists you played, looked up for the songs whose details are there. If Spotify can't be asked,
    only those looked up before."""
    played = set(tracks_only(history)["spotify_track_uri"])
    artists = artist_uris({uri: track for uri, track in cached_tracks().items() if uri in played})
    try:
        if artists:
            get_artists(sp or spotify_client(), artists)
    except PROBLEMS as problem:
        print(f"{explain(problem)}. Eras are named without some of the genres.")
    return known_genres(history)


def keep_eras(eras: list[Era], path: Path) -> bool:
    """Save detected eras to `path`, unless there is a file already: it may have your own names in it."""
    if path.exists():
        print(f"Kept your eras in {path}")
        return False
    if not music_eras_only(eras):
        print("No eras found: this needs at least a few months of regular listening")
        return False
    save_eras(
        music_eras_only(eras),
        path,
        header="Eras found in your listening. Change the names and descriptions to your own.",
    )
    print(f"Saved to {path}")
    return True
