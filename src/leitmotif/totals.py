"""How much you played each song or artist: the one place that adds this up, for every list and ranking."""

from typing import Literal

import pandas as pd

from leitmotif.export import ARTIST, MS_PER_HOUR, TITLE
from leitmotif.songs import each_artist, merge_releases

Item = Literal["song", "artist"]


def totals(plays: pd.DataFrame, item: Item) -> pd.DataFrame:
    """One row per song (by its `spotify_track_uri`) or artist (by name) in `plays`: `plays`, `ms_played`, `hours`, and
    the `first` and `last` time one started. Songs also have their `name`, main `artist` and all `artists`; artists the
    number of `songs`.

    All `plays` count: pass `export.counted(plays)` for those of at least 30 seconds. A play counts in full for each of
    its artists (ADR 0015). A song without a name is still a song, but plays without an artist are no artist's. The
    rows aren't ranked. Artists are in the order you first played them, the one an album is filed under before its
    guests; so sort with `kind="stable"`.
    """
    if item == "song":
        rows = merge_releases(plays)
        groups = rows.groupby(rows["spotify_track_uri"].astype("object"))
        about = {"name": (TITLE, "first"), "artist": (ARTIST, "first"), "artists": ("artists", "first")}
    else:
        rows = each_artist(plays)
        groups = rows.groupby(rows[ARTIST].astype("object").rename("name"), sort=False)
        about = {"songs": ("spotify_track_uri", "nunique")}
    table: pd.DataFrame = groups.agg(
        **about,
        plays=("ms_played", "size"),
        ms_played=("ms_played", "sum"),
        first=("started", "min"),
        last=("started", "max"),
    )
    return table.assign(hours=table["ms_played"] / MS_PER_HOUR)
