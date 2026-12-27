"""Choosing which songs of a ranking go in a playlist."""

import pandas as pd


def best_songs(ranking: pd.DataFrame, max_per_artist: int | None, limit: int | None) -> pd.DataFrame:
    """The first `limit` rows of a ranking (best first), with at most `max_per_artist` per `artist`; None: no limit."""
    if max_per_artist is not None:
        ranking = ranking[ranking.groupby("artist", observed=True).cumcount() < max_per_artist]
    ranking = ranking.reset_index(drop=True)
    return ranking if limit is None else ranking.head(limit)
