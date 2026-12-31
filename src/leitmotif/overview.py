"""The basics: how much you listened, your busiest day, longest streak, and top songs and artists, per year or overall.

Only plays of at least 30 seconds count, and songs are counted, not tracks (ADR 0008). Days are in UTC, by when a play
started.
"""

from typing import Any

import pandas as pd

from leitmotif.export import MS_PER_HOUR, counted, tracks_only
from leitmotif.grouping import to_periods
from leitmotif.songs import merge_releases
from leitmotif.totals import Item, totals

MIN_PLAYS = 50  # periods with fewer are left out, as with favourite artists


def overview(
    history: pd.DataFrame,
    freq: str | None = "YS",
    min_plays: int = MIN_PLAYS,
) -> pd.DataFrame:
    """Per period, or over everything with `freq=None`: `hours`, `plays`, `songs`, `artists`, `days` with music and
    `minutes_per_day` on those days; `busiest_day` and its `busiest_hours`; and the longest streak of days with music,
    `streak_days` from `streak_start`.

    A streak that goes on into the next period is cut there. Periods with fewer than `min_plays` plays are left out.
    For a part of the history, pass a part of `merge_releases(history)`, so that its songs are those of the whole.
    """
    rows = {period: _summary(plays) for period, plays in _periods(history, freq, min_plays)}
    columns = ["hours", "plays", "songs", "artists", "days", "minutes_per_day"]
    columns += ["busiest_day", "busiest_hours", "streak_days", "streak_start"]
    return pd.DataFrame(list(rows.values()), index=pd.Index(list(rows), name="period"), columns=columns)


def top_songs(
    history: pd.DataFrame,
    freq: str | None = "YS",
    limit: int = 10,
    min_plays: int = MIN_PLAYS,
) -> pd.DataFrame:
    """The most played songs of each period (see `overview`), with their `rank` in it, `plays` and `hours`."""
    return _top(history, "song", ["plays", "hours"], freq, limit, min_plays)


def top_artists(
    history: pd.DataFrame,
    freq: str | None = "YS",
    limit: int = 10,
    min_plays: int = MIN_PLAYS,
) -> pd.DataFrame:
    """The artists you spent most time with in each period (see `overview`), with `rank`, `plays` and `hours`. A play
    counts in full for each of its artists."""
    return _top(history, "artist", ["hours", "plays"], freq, limit, min_plays)


def listening(history: pd.DataFrame, freq: str) -> pd.DataFrame:
    """`hours` and `plays` per period with any (`freq` as in pandas: "D" days, "MS" months, "YS" years)."""
    music = counted(tracks_only(history))
    table = music.groupby(to_periods(music["started"], freq)).agg(
        hours=("ms_played", "sum"), plays=("ms_played", "size")
    )
    return table.assign(hours=table["hours"] / MS_PER_HOUR)


def _periods(history: pd.DataFrame, freq: str | None, min_plays: int) -> list[tuple[Any, pd.DataFrame]]:
    """The plays of each period with enough of them, with the `day` they started. Over everything: "All time"."""
    music = counted(merge_releases(history))
    started = music["started"]
    music = music.assign(day=started.dt.tz_localize(None).dt.normalize())
    if freq is None:
        return [("All time", music)] if len(music) >= max(min_plays, 1) else []
    return [(period, plays) for period, plays in music.groupby(to_periods(started, freq)) if len(plays) >= min_plays]


def _summary(plays: pd.DataFrame) -> dict[str, Any]:
    per_day = plays.groupby("day")["ms_played"].sum() / MS_PER_HOUR
    days = per_day.index.to_series()
    streak = days.groupby((days.diff() != pd.Timedelta(days=1)).cumsum()).agg(["size", "min"])
    longest = streak.sort_values("size", ascending=False, kind="stable").iloc[0]  # the earliest one if several
    return {
        "hours": per_day.sum(),
        "plays": len(plays),
        "songs": plays["spotify_track_uri"].nunique(),
        "artists": plays["artists"].explode().nunique(),
        "days": len(per_day),
        "minutes_per_day": per_day.mean() * 60,
        "busiest_day": per_day.idxmax(),
        "busiest_hours": per_day.max(),
        "streak_days": longest["size"],
        "streak_start": longest["min"],
    }


def _top(
    history: pd.DataFrame,
    item: Item,
    order: list[str],
    freq: str | None,
    limit: int,
    min_plays: int,
) -> pd.DataFrame:
    columns = ["spotify_track_uri", "name", "artist"] if item == "song" else ["artist"]
    tables: list[pd.DataFrame] = []
    for period, plays in _periods(history, freq, min_plays):
        table = totals(plays, item).sort_values(order, ascending=False, kind="stable").head(limit).reset_index()
        if item == "artist":
            table = table.rename(columns={"name": "artist"})
        ranked = table[[*columns, "plays", "hours"]]
        ranked.insert(0, "rank", range(1, len(ranked) + 1))
        tables.append(ranked.set_index(pd.Index([period] * len(ranked), name="period")))
    if not tables:
        return pd.DataFrame(columns=["rank", *columns, "plays", "hours"], index=pd.Index([], name="period"))
    return pd.concat(tables)
