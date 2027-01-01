"""What the Overview page shows of a period, and the choice of periods."""

import datetime as dt
from typing import Any

import pandas as pd

from leitmotif.eras import music_eras_only, periods_between
from leitmotif.export import counted
from leitmotif.overview import listening, overview, top_artists, top_songs
from leitmotif.periods import DAY, Period
from leitmotif.web import cards
from leitmotif.web.day import calendar_of, day_story
from leitmotif.web.eras import DEFINING_SONGS, defining_songs, era_story
from leitmotif.web.library import ERA_LABELS, Library
from leitmotif.web.models import (
    Artist,
    Between,
    Comparison,
    EraInfo,
    EraSet,
    FirstPlayed,
    History,
    MissingDetails,
    MonthTop,
    NewSong,
    Numbers,
    Overview,
    PeriodInfo,
    Song,
    YearStory,
)
from leitmotif.web.periods import period_info
from leitmotif.web.shared import FREQ, bars, days_covered, first_played, numbers_of, shown_days, week_hours
from leitmotif.web.week import this_week, today

MIN_COMPARED_PLAYS = 50
FIRST_SONGS = 8  # one row


def history_choices(library: Library) -> History:
    """The months and eras to choose from."""
    calendar = library.calendar()
    regular = library.music[library.started >= pd.Timestamp(library.regular)]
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
        demo=library.demo,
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
    now = today()
    return found.model_copy(
        update={
            "era": era_story(library, calendar, period),
            "year": year_story(library, period),
            "this_week": library.once(("week", now), lambda: this_week(library, now)) if period.kind == "all" else None,
        }
    )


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


def _month_tops(library: Library, period: Period) -> list[MonthTop]:
    """The favourites of each month in a year or of all time, as far as there is any history."""
    plays = library.plays(period)
    songs: list[Any] = list(top_songs(plays, "MS", 1, min_plays=1).itertuples())
    artists: list[Any] = list(top_artists(plays, "MS", 1, min_plays=1).itertuples())
    song_of = {row.Index: _song(library, row) for row in songs}
    artist_of = {row.Index: _artist(library, row) for row in artists}
    first = library.regular if period.kind == "all" else library.first.replace(day=1)
    start, end = max(period.start, first), min(period.end - DAY, library.last)
    return [
        MonthTop(
            period=str(bar.period),
            start=bar.start,
            song=song_of.get(pd.Timestamp(bar.start)),
            artist=artist_of.get(pd.Timestamp(bar.start)),
            bar=bar,
        )
        for bar in bars(listening(plays, "MS"), "month", start, end, library.first)
    ]


def _overview(library: Library, about: PeriodInfo, period: Period, compared: Period | None) -> Overview:
    plays = library.plays(period)
    unit, start, end = shown_days(library, period)
    if counted(plays).empty:
        return Overview(
            period=about, numbers=None, comparison=None, unit=unit, bars=[], week=None, songs=[], artists=[]
        )
    numbers = numbers_of(plays)
    songs: list[Any] = list(top_songs(plays, None, min_plays=1).itertuples())
    artists: list[Any] = list(top_artists(plays, None, min_plays=1).itertuples())
    return Overview(
        period=about,
        numbers=numbers,
        comparison=_comparison(library, period, numbers, compared) if compared else None,
        unit=unit,
        bars=bars(listening(plays, FREQ[unit]), unit, start, end, library.first),
        week=week_hours(plays),
        songs=[_song(library, row) for row in songs],
        artists=[_artist(library, row) for row in artists],
        first_played=_first_played(library, period),
        day=day_story(library, period),
        calendar=calendar_of(library, period),
        months=_month_tops(library, period) if period.kind == "all" else [],
    )


def _first_played(library: Library, period: Period) -> FirstPlayed | None:
    if period.kind == "all" or period.one_day:
        return None
    table = library.songs(period)
    new = table[table["spotify_track_uri"].isin(first_played(library, period))]
    rows: list[Any] = list(new.head(FIRST_SONGS).itertuples())
    ages = library.first_ages
    songs = [
        cards.song(
            NewSong,
            library,
            r.spotify_track_uri,
            r.name,
            r.artist,
            r.plays,
            age=ages.get(r.spotify_track_uri),
        )
        for r in rows
    ]
    return FirstPlayed(count=len(new), songs=songs) if songs else None


def _song(library: Library, row: Any) -> Song:
    return cards.song(Song, library, row.spotify_track_uri, row.name, row.artist, row.plays)


def _artist(library: Library, row: Any) -> Artist:
    return cards.artist(Artist, library, row.artist, round(row.hours, 1))


def _comparison(library: Library, period: Period, numbers: Numbers, compared: Period) -> Comparison | None:
    before = library.plays(compared)
    table = overview(before, None, MIN_COMPARED_PLAYS)
    if table.empty:
        return None
    change = numbers.hours / float(table["hours"].iloc[0])
    per_day = period.kind == "era"
    if per_day:
        change *= days_covered(library, compared) / days_covered(library, period)
    return Comparison(label=compared.label, change=change - 1, per_day=per_day, shortened=compared.shortened)


def _iso(day: dt.date) -> str:
    return day.isoformat()
