"""What you played in this week of other years, for the top of All time."""

import datetime as dt
from typing import Any

from leitmotif.overview import listening, top_songs
from leitmotif.periods import DAY
from leitmotif.web import cards
from leitmotif.web.library import Library
from leitmotif.web.models import Song, ThisWeek, WeekOfYear


def today() -> dt.date:
    """By the clock of this computer."""
    return dt.datetime.now().astimezone().date()


def this_week(library: Library, now: dt.date) -> ThisWeek | None:
    """The days of the week `now` is in, from Monday, in every earlier year of regular listening that the history
    reaches; None if there was never any music in them."""
    monday = now - now.weekday() * DAY
    found = []
    for year in range(library.regular.year, monday.year):
        start = _same_day(monday, year)
        if library.regular <= start <= library.last:
            found.append(_week(library, start))
    if not any(week.song for week in found):
        return None
    return ThisWeek(first=monday.isoformat(), last=(monday + 6 * DAY).isoformat(), years=found)


def _same_day(day: dt.date, year: int) -> dt.date:
    try:
        return day.replace(year=year)
    except ValueError:  # 29 February
        return day.replace(year=year, day=28)


def _week(library: Library, start: dt.date) -> WeekOfYear:
    end = start + 6 * DAY
    period = library.calendar().period(f"{start}..{end}")
    plays = library.plays(period)
    top: list[Any] = list(top_songs(plays, None, 1, min_plays=1).itertuples())
    return WeekOfYear(
        label=str(start.year) if start.year == end.year else f"{start.year}/{end:%y}",
        period=period.id,
        minutes=round(float(listening(plays, "D")["hours"].sum()) * 60),
        song=cards.song(Song, library, top[0].spotify_track_uri, top[0].name, top[0].artist, top[0].plays)
        if top
        else None,
    )
