"""Found in a year: the songs you first played that year, the ones you played most since first."""

import pandas as pd

from leitmotif.discovery import song_plays
from leitmotif.export import ARTIST, TITLE
from leitmotif.playlists.selection import best_songs

MIN_PLAYS = 5
MAX_PER_ARTIST = 5  # so that one artist you got hooked on doesn't fill the year
PLAYLIST_LENGTH = 50


def found_in(
    history: pd.DataFrame,
    year: int,
    min_plays: int = MIN_PLAYS,
    max_per_artist: int | None = MAX_PER_ARTIST,
    limit: int | None = PLAYLIST_LENGTH,
) -> pd.DataFrame:
    """Songs whose first play of at least 30 seconds was in `year` (UTC), by their plays of that length since, from
    `min_plays`. Your first year also has the songs you knew from before."""
    songs = _songs(history, min_plays)
    return best_songs(songs[songs["discovered"].dt.year == year], max_per_artist, limit)


def years_found(
    history: pd.DataFrame,
    min_plays: int = MIN_PLAYS,
    max_per_artist: int | None = MAX_PER_ARTIST,
    length: int = PLAYLIST_LENGTH,
) -> list[int]:
    """The years with enough songs to fill a playlist, newest first."""
    songs = _songs(history, min_plays)
    years = songs.groupby(songs["discovered"].dt.year)
    full = [int(year) for year, found in years if len(best_songs(found, max_per_artist, length)) == length]
    return sorted(full, reverse=True)


def _songs(history: pd.DataFrame, min_plays: int) -> pd.DataFrame:
    """Per song with enough plays: uri, name, artist, plays and when you `discovered` it; most plays first, and of
    equals the one you found first."""
    plays = song_plays(history)
    songs = plays.groupby(plays["spotify_track_uri"].astype("object")).agg(
        name=(TITLE, "first"), artist=(ARTIST, "first"), plays=("ts", "size"), discovered=("discovered", "first")
    )
    songs = songs[songs["plays"] >= min_plays].reset_index()
    return songs.sort_values(["plays", "discovered"], ascending=[False, True], kind="stable")
