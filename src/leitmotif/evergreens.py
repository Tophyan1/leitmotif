"""Evergreens: songs that keep coming back era after era, the opposite of the era score's lift.

A song's score is the share of eras in which it had real listening × log(1 + all its weighted plays), so it takes
both staying power and volume. By default a song must also still be alive: played in the export's last year.
"""

import numpy as np
import pandas as pd

from leitmotif.export import filter_by_date, merge_releases
from leitmotif.playlists import Era, music_eras_only

MIN_ERA_PLAYS = 3.0
ALIVE_MONTHS = 12
MAX_PER_ARTIST = 2
PLAYLIST_LENGTH = 50


def evergreen_ranking(
    history: pd.DataFrame,
    eras: list[Era],
    weights: pd.Series | None = None,
    min_era_plays: float = MIN_ERA_PLAYS,
    alive_months: int | None = ALIVE_MONTHS,
    max_per_artist: int | None = MAX_PER_ARTIST,
    limit: int | None = PLAYLIST_LENGTH,
) -> pd.DataFrame:
    """Songs played across many eras, best first; transitions and quiet periods don't count as eras.

    An era counts for a song from `min_era_plays` weighted plays in it. Songs without a play in the last
    `alive_months` months up to the last play in `history` are left out (None keeps them). `weights` are per-play
    weights aligned with `history` (default: 1 per play).
    """
    eras = music_eras_only(eras)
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
    per_era = [
        filter_by_date(music, era.start, era.end).groupby("spotify_track_uri")["weight"].sum() >= min_era_plays
        for era in eras
    ]
    songs["eras"] = sum(real.reindex(songs.index, fill_value=False).astype(int) for real in per_era)
    songs["era_share"] = songs["eras"] / len(eras)
    songs["score"] = songs["era_share"] * np.log1p(songs["weighted"])

    ranking = songs[songs["eras"] > 0]
    if alive_months is not None:
        ranking = ranking[ranking["last_played"] > history["ts"].max() - pd.DateOffset(months=alive_months)]
    ranking = ranking.sort_values(["score", "weighted"], ascending=False, kind="stable").reset_index()
    if max_per_artist is not None:
        ranking = ranking[ranking.groupby("artist", observed=True).cumcount() < max_per_artist]
    ranking = ranking.reset_index(drop=True)
    return ranking if limit is None else ranking.head(limit)
