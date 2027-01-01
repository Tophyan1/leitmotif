"""Found in a year: the songs you first played that year, the ones you played most since first."""

import pandas as pd

from leitmotif.discovery import song_plays
from leitmotif.export import ARTIST, TITLE

MIN_PLAYS = 5
PLAYLIST_LENGTH = 50


def found_in(
    history: pd.DataFrame, year: int, min_plays: int = MIN_PLAYS, limit: int | None = PLAYLIST_LENGTH
) -> pd.DataFrame:
    """Songs whose first play of at least 30 seconds was in `year` (UTC), by their plays of that length since, from
    `min_plays`. Your first year also has the songs you knew from before."""
    songs = _songs(history, min_plays)
    found: pd.DataFrame = songs[songs["discovered"].dt.year == year].sort_values(
        "plays", ascending=False, kind="stable"
    )
    return found.reset_index().head(len(found) if limit is None else limit)


def years_found(history: pd.DataFrame, min_plays: int = MIN_PLAYS, length: int = PLAYLIST_LENGTH) -> list[int]:
    """The years with enough songs to fill a playlist, newest first."""
    songs = _songs(history, min_plays)["discovered"].dt.year.value_counts()
    return sorted((int(year) for year in songs.index[songs >= length]), reverse=True)


def _songs(history: pd.DataFrame, min_plays: int) -> pd.DataFrame:
    """Per song with enough plays: name, artist, plays and when you `discovered` it, in the order of that."""
    plays = song_plays(history)
    songs = plays.groupby(plays["spotify_track_uri"].astype("object")).agg(
        name=(TITLE, "first"), artist=(ARTIST, "first"), plays=("ts", "size"), discovered=("discovered", "first")
    )
    return songs[songs["plays"] >= min_plays].sort_values("discovered", kind="stable")
