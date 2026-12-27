"""Evergreens: songs that keep coming back era after era, the opposite of the era score's lift.

A song's score is its staying power × log(1 + all its weighted plays). Staying power is the geometric mean of two
shares of eras with real listening: of all eras, and of the eras since the first one the song counted in. The first
alone would hold a newer song's release date against it; the second alone would push out songs that have come and gone
for a decade. By default a song must also count in a quarter of all eras, and still be alive: played in the export's
last year.
"""

import numpy as np
import pandas as pd

from leitmotif.export import filter_by_date
from leitmotif.playlists import Era, music_eras_only
from leitmotif.songs import merge_releases

MIN_ERA_PLAYS = 3.0
MIN_ERA_SHARE = 0.25
ALIVE_MONTHS = 12
MAX_PER_ARTIST = 2
PLAYLIST_LENGTH = 75


def evergreen_ranking(
    history: pd.DataFrame,
    eras: list[Era],
    weights: pd.Series | None = None,
    min_era_plays: float = MIN_ERA_PLAYS,
    min_era_share: float = MIN_ERA_SHARE,
    alive_months: int | None = ALIVE_MONTHS,
    max_per_artist: int | None = MAX_PER_ARTIST,
    limit: int | None = PLAYLIST_LENGTH,
) -> pd.DataFrame:
    """Songs played across many eras, best first; transitions and quiet periods don't count as eras.

    An era counts for a song from `min_era_plays` weighted plays in it: `eras` is how many do, `possible` how many
    there are from the first of them on. Songs that count in less than `min_era_share` of all eras are left out. Songs without a play in the last
    `alive_months` months up to the last play in `history` are left out (None keeps them). `weights` are per-play
    weights aligned with `history` (default: 1 per play).
    """
    eras = sorted(music_eras_only(eras), key=lambda era: era.start)
    if not eras:
        raise ValueError("No eras to find evergreens in")
    music = merge_releases(history)
    weight = pd.Series(1.0, index=music.index) if weights is None else weights.reindex(music.index).fillna(0.0)
    music = music.assign(weight=weight)

    songs = music.groupby("spotify_track_uri").agg(
        name=("master_metadata_track_name", "first"),
        artist=("master_metadata_album_artist_name", "first"),
        weighted=("weight", "sum"),
        last_played=("ts", "max"),
    )
    real = [
        filter_by_date(music, era.start, era.end).groupby("spotify_track_uri")["weight"].sum() >= min_era_plays
        for era in eras
    ]
    counts = np.column_stack([era.reindex(songs.index, fill_value=False).to_numpy(dtype=bool) for era in real])
    songs["eras"] = counts.sum(axis=1)
    songs["possible"] = len(eras) - counts.argmax(axis=1)
    songs["era_share"] = songs["eras"] / len(eras)
    songs["share_since_first"] = songs["eras"] / songs["possible"]
    songs["score"] = np.sqrt(songs["era_share"] * songs["share_since_first"]) * np.log1p(songs["weighted"])

    ranking = songs[(songs["eras"] > 0) & (songs["era_share"] >= min_era_share)]
    if alive_months is not None:
        ranking = ranking[ranking["last_played"] > history["ts"].max() - pd.DateOffset(months=alive_months)]
    ranking = ranking.sort_values(["score", "weighted"], ascending=False, kind="stable").reset_index()
    if max_per_artist is not None:
        ranking = ranking[ranking.groupby("artist", observed=True).cumcount() < max_per_artist]
    ranking = ranking.reset_index(drop=True)
    return ranking if limit is None else ranking.head(limit)
