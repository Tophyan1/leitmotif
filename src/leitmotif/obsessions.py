"""Obsessions: the songs you couldn't stop playing, and when.

A song's obsession is its best 7 days: the week with the most weighted plays (see `scoring.best_windows`).
"""

import pandas as pd

from leitmotif.export import ARTIST, TITLE, Date, Moment, filter_by_date, moments
from leitmotif.scoring import best_windows, weights_for
from leitmotif.songs import merge_releases

OBSESSION_DAYS = 7
MIN_BURST = 7.0  # weighted plays in the best week: once a day


def obsessions(
    history: pd.DataFrame,
    weights: pd.Series | None = None,
    start: Date | None = None,
    end: Date | None = None,
    min_burst: float = MIN_BURST,
    limit: int | None = None,
    days: int = OBSESSION_DAYS,
    versions: bool = False,
    by: Moment = "ended",
) -> pd.DataFrame:
    """Each song's best `days` days between `start` (included) and `end` (excluded), biggest first.

    `burst` is the weighted plays in that window, `streams` all plays in it, `start` and `end` its first and last
    day (UTC; at most the last day with a play), and `share` its part of all weighted listening in those days.
    `weights` are per-play weights aligned with `history` (default: 1 per play). A longer window, e.g. `days=90`,
    finds songs played steadily rather than binged; raise `min_burst` with it. `versions` counts remixes and edits
    as the same song. `by` says whether a play counts for the day it ended or started.
    """
    music = merge_releases(history, versions)
    weight = weights_for(music, weights)
    music = filter_by_date(music.assign(weight=weight), start, end, by=by)
    when = moments(music, by)

    best = best_windows(music, days, by)
    best = best[best["burst"] >= min_burst]
    songs = music.groupby("spotify_track_uri").agg(name=(TITLE, "first"), artist=(ARTIST, "first"))
    found = songs.join(best, how="inner")
    found["end"] = (found["start"] + pd.Timedelta(days=days - 1)).clip(upper=when.max().floor("D"))

    plays = music[music["spotify_track_uri"].isin(found.index)]
    since = when[plays.index] - pd.DatetimeIndex(found["start"].reindex(plays["spotify_track_uri"]))
    inside = plays[(since >= pd.Timedelta(0)) & (since < pd.Timedelta(days=days))]
    found["streams"] = inside.groupby("spotify_track_uri").size()

    daily = music.groupby(when.dt.floor("D"))["weight"].sum()
    total = daily.asfreq("D", fill_value=0.0).cumsum()
    until = total.reindex(found["end"], method="ffill").to_numpy()
    before = total.reindex(found["start"] - pd.Timedelta(days=1)).fillna(0.0).to_numpy()
    found["share"] = found["burst"] / (until - before)

    found = found.sort_values(["burst", "start"], ascending=[False, True], kind="stable").reset_index()
    return found if limit is None else found.head(limit)


def biggest_per_period(found: pd.DataFrame, period: str = "M", n: int = 1) -> pd.DataFrame:
    """The `n` biggest of `obsessions` that started in each month ("M") or year ("Y"), in time order."""
    label = found["start"].dt.tz_localize(None).dt.to_period(period)
    ranked = found.assign(period=label).sort_values(["period", "burst"], ascending=[True, False], kind="stable")
    return ranked[ranked.groupby("period").cumcount() < n].reset_index(drop=True)
