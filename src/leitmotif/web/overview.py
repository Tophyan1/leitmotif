"""What the Overview page shows of a period, and the choice of periods."""

import datetime as dt
from typing import Any, Literal

import pandas as pd

from leitmotif.localtime import country_zones
from leitmotif.overview import listening, overview, top_artists, top_songs
from leitmotif.patterns import plays_by_hour
from leitmotif.periods import DAY, Calendar, Period
from leitmotif.scoring import FULL_LISTEN_MS
from leitmotif.web.library import ERA_LABELS, Library
from leitmotif.web.models import (
    Artist,
    Bar,
    Comparison,
    EraInfo,
    EraSet,
    History,
    Numbers,
    Overview,
    PeriodInfo,
    Song,
)

Unit = Literal["day", "month", "year"]
FREQ: dict[Unit, str] = {"day": "D", "month": "MS", "year": "YS"}
MIN_COMPARED_PLAYS = 50


def history_choices(library: Library) -> History:
    """The months and eras to choose from."""
    calendar = library.calendar()
    return History(
        first=library.first.isoformat(),
        last=library.last.isoformat(),
        months=_bars(library.months, "month", library.regular, library.last),
        era_sets=[
            EraSet(
                label=ERA_LABELS[name],
                eras=[
                    EraInfo(id=era.id, label=era.label, first=_iso(era.start), last=_iso(era.end - DAY))
                    for era in calendar.eras(name)
                ],
            )
            for name in calendar.era_sets
        ],
    )


def overview_of(library: Library, text: str) -> Overview:
    """The overview of the period with this ID; raises `PeriodError` if there is none."""
    calendar = library.calendar()
    period = calendar.period(text)
    about = period_info(calendar, period)
    compared = calendar.compared_with(period)
    return library.once(
        ("overview", about.model_dump_json(), period, compared), lambda: _overview(library, about, period, compared)
    )


def period_info(calendar: Calendar, period: Period) -> PeriodInfo:
    before, after = calendar.neighbours(period)
    return PeriodInfo(
        id=period.id,
        label=period.label,
        kind=period.kind,
        first=_iso(period.start),
        last=_iso(period.end - DAY),
        description=period.description,
        previous=before.id if before else None,
        next=after.id if after else None,
    )


def _overview(library: Library, about: PeriodInfo, period: Period, compared: Period | None) -> Overview:
    plays = library.plays(period)
    start = max(period.start, library.regular) if period.kind == "all" else period.start
    end = min(period.end - DAY, library.last)
    unit = _unit((end - start).days + 1)
    if not (plays["ms_played"] >= FULL_LISTEN_MS).any():
        return Overview(
            period=about, numbers=None, comparison=None, unit=unit, bars=[], week=None, songs=[], artists=[]
        )
    numbers = _numbers(plays)
    songs: list[Any] = list(top_songs(plays, None, min_plays=1, merged=plays).itertuples())
    artists: list[Any] = list(top_artists(plays, None, min_plays=1, merged=plays).itertuples())
    return Overview(
        period=about,
        numbers=numbers,
        comparison=_comparison(library, period, numbers, compared) if compared else None,
        unit=unit,
        bars=_bars(listening(plays, FREQ[unit]), unit, start, end),
        week=_week(plays),
        songs=[
            Song(
                name=_text(s.name),
                artist=_text(s.artist),
                uri=s.spotify_track_uri,
                plays=s.plays,
                cover=library.cover_address(s.spotify_track_uri),
            )
            for s in songs
        ],
        artists=[
            Artist(name=_text(a.artist), hours=round(a.hours, 1), picture=library.picture_address(a.artist))
            for a in artists
        ],
    )


def _numbers(plays: pd.DataFrame) -> Numbers:
    row = overview(plays, None, 1, merged=plays).iloc[0]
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


def _comparison(library: Library, period: Period, numbers: Numbers, compared: Period) -> Comparison | None:
    before = library.plays(compared)
    table = overview(before, None, MIN_COMPARED_PLAYS, merged=before)
    if table.empty:
        return None
    change = numbers.hours / float(table["hours"].iloc[0])
    per_day = period.kind == "era"
    if per_day:
        change *= _days(library, compared) / _days(library, period)
    return Comparison(label=compared.label, change=change - 1, per_day=per_day)


def _days(library: Library, period: Period) -> int:
    """How many days of `period` the history covers."""
    return (min(period.end, library.last + DAY) - max(period.start, library.first)).days


def _week(plays: pd.DataFrame) -> list[list[int]] | None:
    heard = plays[plays["ms_played"] >= FULL_LISTEN_MS]
    if not heard["conn_country"].isin(country_zones().keys()).any():
        return None  # no country, so no local time
    week: list[list[int]] = plays_by_hour(heard).to_numpy().tolist()
    return week


def _unit(days: int) -> Unit:
    """What a bar of the listening chart is, so that there are neither too few nor too many."""
    return "day" if days <= 62 else "month" if days <= 1200 else "year"


def _bars(table: pd.DataFrame, unit: Unit, start: dt.date, end: dt.date) -> list[Bar]:
    """A bar for every day, month or year from `start` to `end`, also those without listening."""
    first = {"day": start, "month": start.replace(day=1), "year": start.replace(month=1, day=1)}[unit]
    table = table.reindex(pd.date_range(first, max(end, first), freq=FREQ[unit]), fill_value=0)
    length = {"day": 0, "month": 7, "year": 4}[unit]
    rows: list[Any] = list(table.itertuples())
    return [
        Bar(
            start=f"{r.Index:%Y-%m-%d}",
            hours=round(r.hours, 2),
            plays=r.plays,
            period=f"{r.Index:%Y-%m-%d}"[:length] or None,
        )
        for r in rows
    ]


def _text(value: Any) -> str:
    return "Unknown" if pd.isna(value) else str(value)


def _iso(day: dt.date) -> str:
    return day.isoformat()
