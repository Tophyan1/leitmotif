"""Seasonal favourites: songs that come back in the same part of the year, e.g. every summer or every December.

A song's score for a season is lift × volume:

- lift is its weighted plays in the season against what its plays all year would give if they were spread like that
  year's other listening, both summed over the years (smoothed and clipped as in `scoring.era_scores`); comparing
  within each year keeps a year with little or missing listening in some months from looking seasonal;
- volume is log(1 + weighted plays) of each year's season, summed over the years, so coming back counts for more than
  one big year.

A song must have real plays in the season of at least `min_years` different years, so that one summer's obsession
doesn't qualify.
"""

import numpy as np
import pandas as pd

from leitmotif.export import merge_releases

# Months of each season, in order; a season that crosses New Year belongs to the year it starts in.
SEASONS: dict[str, tuple[int, ...]] = {
    "Spring": (3, 4, 5),
    "Summer": (6, 7, 8),
    "Autumn": (9, 10, 11),
    "Winter": (12, 1, 2),
    "December": (12,),
}
MIN_YEARS = 2
MIN_YEAR_PLAYS = 2.0
MIN_LIFT = 1.2
MAX_PER_ARTIST = 2
PLAYLIST_LENGTH = 50


def seasonal_ranking(
    history: pd.DataFrame,
    months: tuple[int, ...],
    weights: pd.Series | None = None,
    min_years: int = MIN_YEARS,
    min_year_plays: float = MIN_YEAR_PLAYS,
    min_lift: float = MIN_LIFT,
    max_per_artist: int | None = MAX_PER_ARTIST,
    limit: int | None = PLAYLIST_LENGTH,
    pseudocount: float = 5.0,
    max_lift: float = 10.0,
) -> pd.DataFrame:
    """Songs played more in `months` (e.g. `SEASONS["Summer"]`, UTC) than in the rest of the year, best first.

    A year counts for a song from `min_year_plays` weighted plays in that year's season; `years` lists them.
    `weights` are per-play weights aligned with `history` (default: 1 per play).
    """
    if not months or not set(months) <= set(range(1, 13)):
        raise ValueError(f"Months must be 1 to 12, not {months!r}")
    music = merge_releases(history)
    weight = pd.Series(1.0, index=music.index) if weights is None else weights.reindex(music.index).fillna(0.0)
    month = music["ts"].dt.month
    # Each year is the 12 months around its season, named after the calendar year the season starts in.
    before = (12 - (months[-1] - months[0]) % 12 - 1) // 2
    year = (music["ts"].dt.year * 12 + month - months[0] + before) // 12
    music = music.assign(weight=weight, year=year)
    in_season = music[month.isin(months)]

    per_year = in_season.groupby(["spotify_track_uri", "year"])["weight"].sum()
    real = per_year[per_year >= min_year_plays].reset_index()
    years = real.groupby("spotify_track_uri")["year"].agg(list)
    years = years[years.map(len) >= min_years]

    songs = music[music["spotify_track_uri"].isin(years.index)].groupby("spotify_track_uri")
    ranking = songs.agg(
        name=("master_metadata_track_name", "first"),
        artist=("master_metadata_album_artist_name", "first"),
        total=("weight", "sum"),
    )
    ranking["weighted"] = per_year.groupby("spotify_track_uri").sum().reindex(ranking.index)
    ranking["years"] = years.reindex(ranking.index)
    season_part = in_season.groupby("year")["weight"].sum() / music.groupby("year")["weight"].sum()
    song_years = music.groupby(["spotify_track_uri", "year"])["weight"].sum()
    expected = song_years.mul(season_part.fillna(0.0), level="year").groupby("spotify_track_uri").sum()
    expected = expected.reindex(ranking.index)
    ranking["lift"] = ((ranking["weighted"] + pseudocount) / (expected + pseudocount)).clip(upper=max_lift)
    ranking["volume"] = np.log1p(per_year).groupby("spotify_track_uri").sum().reindex(ranking.index)
    ranking["score"] = ranking["lift"] * ranking["volume"]
    ranking["season_share"] = ranking["weighted"] / ranking["total"]

    ranking = ranking[ranking["lift"] >= min_lift]
    ranking = ranking.sort_values(["score", "weighted"], ascending=False, kind="stable").reset_index()
    if max_per_artist is not None:
        ranking = ranking[ranking.groupby("artist", observed=True).cumcount() < max_per_artist]
    ranking = ranking.reset_index(drop=True)
    return ranking if limit is None else ranking.head(limit)
