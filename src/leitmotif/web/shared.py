"""What more than one page shows, besides songs and artists (`cards`) and shares (`trends`)."""

import datetime as dt
from collections.abc import Callable, Hashable, Iterable
from typing import Any

import pandas as pd

from leitmotif.export import counted
from leitmotif.localtime import country_zones
from leitmotif.overview import overview
from leitmotif.patterns import plays_by_hour
from leitmotif.periods import DAY, Period
from leitmotif.songs import song_titles
from leitmotif.web.library import Library
from leitmotif.web.models import Bar, Numbers, Song, Unit
from leitmotif.web.trends import rounded

FREQ: dict[Unit, str] = {"day": "D", "month": "MS", "year": "YS"}


def numbers_of(plays: pd.DataFrame) -> Numbers:
    row = overview(plays, None, 1).iloc[0]
    return Numbers(
        hours=row["hours"],
        plays=row["plays"],
        songs=row["songs"],
        artists=row["artists"],
        days=row["days"],
        minutes_per_day=round(row["minutes_per_day"]),
        busiest_day=f"{row['busiest_day']:%Y-%m-%d}",
        busiest_minutes=round(row["busiest_hours"] * 60),
        streak_days=row["streak_days"],
        streak_start=f"{row['streak_start']:%Y-%m-%d}",
    )


def first_played(library: Library, period: Period) -> set[str]:
    """The songs you had never played before `period`, but did in it."""
    first = library.first_plays
    return set(first.index[period.contains(first)])


def days_covered(library: Library, period: Period) -> int:
    """How many days of `period` the history covers."""
    first = library.regular if period.kind == "all" else library.first  # not the stray plays before
    return (min(period.end, library.last + DAY) - max(period.start, first)).days


def week_hours(plays: pd.DataFrame) -> list[list[int]] | None:
    heard = counted(plays)
    if not heard["conn_country"].isin(country_zones().keys()).any():
        return None  # no country, so no local time
    week: list[list[int]] = plays_by_hour(heard).to_numpy().tolist()
    return week


def shown_days(library: Library, period: Period) -> tuple[Unit, dt.date, dt.date]:
    """The first and last day of a chart over `period`, and what a bar (or point) of it is, so that there are neither
    too few nor too many."""
    start = max(period.start, library.regular) if period.kind == "all" else period.start
    end = min(period.end - DAY, library.last)
    days = (end - start).days + 1
    return "day" if days <= 62 else "month" if days <= 1200 else "year", start, end


def unit_starts(unit: Unit, start: dt.date, end: dt.date) -> pd.DatetimeIndex:
    """The start of every day, month or year from the one with `start` to the one with `end`."""
    first = {"day": start, "month": start.replace(day=1), "year": start.replace(month=1, day=1)}[unit]
    return pd.date_range(first, max(end, first), freq=FREQ[unit])


def bars(
    table: pd.DataFrame, unit: Unit, start: dt.date, end: dt.date, history_first: dt.date | None = None
) -> list[Bar]:
    """A bar for every day, month or year from `start` to `end`, also those without listening. Those that `end`, `start`
    or the history's first day cuts short say so."""
    since = max(start, history_first or start)
    table = table.reindex(unit_starts(unit, start, end), fill_value=0)
    length = {"day": 0, "month": 7, "year": 4}[unit]
    step = {"day": pd.DateOffset(days=1), "month": pd.DateOffset(months=1), "year": pd.DateOffset(years=1)}[unit]
    rows: list[Any] = list(table.itertuples())
    return [
        Bar(
            start=f"{r.Index:%Y-%m-%d}",
            hours=round(r.hours, 2),
            plays=r.plays,
            period=f"{day}"[:length] if length else f"{day}..{day}",
            since=since.isoformat() if day < since < after else None,
            until=end.isoformat() if day <= end < after - DAY else None,
        )
        for r in rows
        for day, after in [(r.Index.date(), (r.Index + step).date())]
    ]


def skipped_shares(library: Library, plays: pd.DataFrame) -> list[float | None] | None:
    """The shares skipped of all these plays, with shuffle on, and with shuffle off; None without plays."""
    if plays.empty:
        return None
    skipped = library.skipped.reindex(plays.index)
    shuffle = plays["shuffle"].fillna(False).astype(bool)
    return rounded(pd.Series([part.mean() for part in (skipped, skipped[shuffle], skipped[~shuffle])]))


def first_of_each[T](items: Iterable[T], key: Callable[[T], Hashable]) -> list[T]:
    """The items without those whose key an earlier one has, such as the best song of each cover."""
    found: dict[Hashable, T] = {}
    for item in items:
        found.setdefault(key(item), item)
    return list(found.values())


def different_covers(songs: list[Song], count: int) -> list[str]:
    """Different covers, and one per song: its edits and remixes often have the same picture on another release."""
    titles = song_titles(pd.Series([song.name for song in songs], dtype="object"))
    pictured = [(title, song) for title, song in zip(titles, songs, strict=True) if song.cover]
    covers = [song.cover for _, song in first_of_each(pictured, lambda one: (one[0], one[1].artist)) if song.cover]
    return list(dict.fromkeys(covers))[:count]
