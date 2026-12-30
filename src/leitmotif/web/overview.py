"""What the Overview page shows of a period, and the choice of periods."""

import datetime as dt
from typing import Any, Literal

import pandas as pd

from leitmotif.eras import music_eras_only, periods_between
from leitmotif.export import counted
from leitmotif.localtime import country_zones
from leitmotif.overview import listening, overview, top_artists, top_songs
from leitmotif.patterns import plays_by_hour
from leitmotif.periods import DAY, Period
from leitmotif.web.eras import DEFINING_SONGS, defining_songs, era_story
from leitmotif.web.library import ERA_LABELS, Library
from leitmotif.web.models import (
    Artist,
    Bar,
    Between,
    Comparison,
    EraInfo,
    EraSet,
    History,
    MissingDetails,
    MonthTop,
    Numbers,
    Overview,
    PeriodInfo,
    Song,
    YearStory,
)
from leitmotif.web.periods import period_info

Unit = Literal["day", "month", "year"]
FREQ: dict[Unit, str] = {"day": "D", "month": "MS", "year": "YS"}
MIN_COMPARED_PLAYS = 50


def history_choices(library: Library) -> History:
    """The months and eras to choose from."""
    calendar = library.calendar()
    regular = library.by_start[library.by_start["ts"] >= pd.Timestamp(library.regular, tz="UTC")]
    return History(
        first=library.first.isoformat(),
        last=library.last.isoformat(),
        months=bars(library.months, "month", library.regular, library.last),
        missing=MissingDetails(
            songs=library.songs_missing,
            all_songs=library.songs_missing == library.song_count,
            artists=library.artists_missing,
        ),
        era_sets=[
            EraSet(
                label=ERA_LABELS[name],
                eras=[
                    EraInfo(id=era.id, label=era.label, first=_iso(era.start), last=_iso(era.end - DAY))
                    for era in calendar.eras(name)
                ],
                between=[
                    Between(id=f"{gap.start}..{gap.end - DAY}", first=_iso(gap.start), last=_iso(gap.end - DAY))
                    for gap in periods_between(regular, music_eras_only(calendar.era_sets[name]))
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
    found = library.once(
        ("overview", about.model_dump_json(), period, compared), lambda: _overview(library, about, period, compared)
    )
    if found.numbers is None:
        return found
    return found.model_copy(update={"era": era_story(library, calendar, period), "year": year_story(library, period)})


def year_story(library: Library, period: Period) -> YearStory | None:
    """How this year went; None for any other period."""
    if period.kind != "year":
        return None
    return library.once(
        ("year", period.start),
        lambda: YearStory(
            months=_month_tops(library, period), defining=defining_songs(library, period)[:DEFINING_SONGS]
        ),
    )


def _month_tops(library: Library, year: Period) -> list[MonthTop]:
    plays = library.plays(year)
    songs: list[Any] = list(top_songs(plays, "MS", 1, min_plays=1, merged=plays).itertuples())
    artists: list[Any] = list(top_artists(plays, "MS", 1, min_plays=1, merged=plays).itertuples())
    song_of = {row.Index: _song(library, row) for row in songs}
    artist_of = {row.Index: _artist(library, row) for row in artists}
    first = max(year.start, library.first.replace(day=1))
    return [
        MonthTop(
            period=f"{month:%Y-%m}", start=f"{month:%Y-%m-%d}", song=song_of.get(month), artist=artist_of.get(month)
        )
        for month in pd.date_range(first, min(year.end - DAY, library.last), freq="MS")
    ]


def _overview(library: Library, about: PeriodInfo, period: Period, compared: Period | None) -> Overview:
    plays = library.plays(period)
    start = max(period.start, library.regular) if period.kind == "all" else period.start
    end = min(period.end - DAY, library.last)
    unit = _unit((end - start).days + 1)
    if counted(plays).empty:
        return Overview(
            period=about, numbers=None, comparison=None, unit=unit, bars=[], week=None, songs=[], artists=[]
        )
    numbers = numbers_of(plays)
    songs: list[Any] = list(top_songs(plays, None, min_plays=1, merged=plays).itertuples())
    artists: list[Any] = list(top_artists(plays, None, min_plays=1, merged=plays).itertuples())
    return Overview(
        period=about,
        numbers=numbers,
        comparison=_comparison(library, period, numbers, compared) if compared else None,
        unit=unit,
        bars=bars(listening(plays, FREQ[unit]), unit, start, end),
        week=week_hours(plays),
        songs=[_song(library, row) for row in songs],
        artists=[_artist(library, row) for row in artists],
    )


def _song(library: Library, row: Any) -> Song:
    return Song(
        name=_text(row.name),
        artist=_text(row.artist),
        uri=row.spotify_track_uri,
        plays=row.plays,
        cover=library.cover_address(row.spotify_track_uri),
    )


def _artist(library: Library, row: Any) -> Artist:
    return Artist(name=_text(row.artist), hours=round(row.hours, 1), picture=library.picture_address(row.artist))


def numbers_of(plays: pd.DataFrame) -> Numbers:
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
        change *= days_covered(library, compared) / days_covered(library, period)
    return Comparison(label=compared.label, change=change - 1, per_day=per_day)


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


def _unit(days: int) -> Unit:
    """What a bar of the listening chart is, so that there are neither too few nor too many."""
    return "day" if days <= 62 else "month" if days <= 1200 else "year"


def bars(table: pd.DataFrame, unit: Unit, start: dt.date, end: dt.date) -> list[Bar]:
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
