"""What the Compare page shows: the chosen period beside another one."""

from typing import Any, Literal

import pandas as pd

from leitmotif.comparison import movers
from leitmotif.discovery import discoveries, song_plays, warmed_up
from leitmotif.periods import DAY, Period
from leitmotif.scoring import FULL_LISTEN_MS
from leitmotif.variety import variety_of
from leitmotif.web.habits import skipped_shares
from leitmotif.web.library import Library
from leitmotif.web.models import Compare, Figure, FigureUnit, Mover, Movers, Side
from leitmotif.web.music import songs_page
from leitmotif.web.overview import days_covered, numbers_of
from leitmotif.web.periods import period_info

MOVERS = 8
MONTH = 30  # days: periods of different length are compared by their average for so many


def compare_of(library: Library, text: str, with_text: str | None = None) -> Compare:
    """The period with the first ID beside the one with the second, or else the one before it.

    Raises `PeriodError` if there is no such period.
    """
    calendar = library.calendar()
    period = calendar.period(text)
    other = calendar.period(with_text) if with_text and with_text != period.id else calendar.compared_with(period)
    top = songs_page(library, text).rows
    page = Compare(
        period=period_info(calendar, period),
        cover=top[0].cover if top else None,
        other=None,
        sides=None,
        per_month=False,
        figures=[],
        artists=None,
        songs=None,
    )
    if other is None:
        return page
    page.other = period_info(calendar, calendar.period(other.id))
    one, two = calendar.matched(period, calendar.period(other.id))
    plays = library.plays(one), library.plays(two)
    if not all((side["ms_played"] >= FULL_LISTEN_MS).any() for side in plays):
        return page
    days = days_covered(library, one), days_covered(library, two)
    alike = one.kind == two.kind and one.kind in ("year", "month")  # a leap day is no reason to do anything
    per_month = not alike and days[0] != days[1]
    scale = (MONTH / days[0], MONTH / days[1]) if per_month else (1.0, 1.0)
    page.sides = [_side(library, side) for side in (one, two)]
    page.per_month = per_month
    page.figures = _figures(library, (one, two), plays, scale)
    page.artists = _movers(library, plays, "artist", scale)
    page.songs = _movers(library, plays, "song", scale)
    return page


def _side(library: Library, period: Period) -> Side:
    last = min(period.end - DAY, library.last)
    first = max(period.start, library.regular if period.kind == "all" else library.first)
    return Side(label=period.label.removeprefix("the same days of "), first=first.isoformat(), last=last.isoformat())


def _figures(
    library: Library,
    periods: tuple[Period, Period],
    plays: tuple[pd.DataFrame, pd.DataFrame],
    scale: tuple[float, float],
) -> list[Figure]:
    one, two = numbers_of(plays[0]), numbers_of(plays[1])

    def amount(name: str, key: str, unit: FigureUnit = "number") -> Figure:
        """One that grows with the length of the period."""
        return _figure(name, unit, getattr(one, key) * scale[0], getattr(two, key) * scale[1])

    def different(name: str, key: str) -> Figure:
        """Songs and artists come back, so their number doesn't grow evenly: no change for different lengths."""
        found = _figure(name, "number", getattr(one, key), getattr(two, key))
        return found if scale == (1, 1) else found.model_copy(update={"change": None, "total": True})

    every = library.once("song plays", lambda: song_plays(library.music))
    since = library.once("warmed up", lambda: warmed_up(every))
    new = [discoveries(every, period.contains(every["started"])) for period in periods]
    whole = [pd.Timestamp(period.start) >= since for period in periods]  # else some songs weren't counted
    found = [len(n.songs) * s if w else None for n, s, w in zip(new, scale, whole, strict=True)]
    skipped = [(skipped_shares(library, side) or [None])[0] for side in plays]
    varied = [variety_of(side) for side in plays]
    return [
        amount("Hours of music", "hours", "hours"),
        amount("Plays", "plays"),
        amount("Days with music", "days"),
        _figure("On a day with music", "minutes", one.minutes_per_day, two.minutes_per_day),
        different("Different songs", "songs"),
        different("Different artists", "artists"),
        _figure("Songs discovered", "number", *found),
        _figure("Plays of songs new to you", "share", new[0].new, new[1].new),
        _figure("Artists in 1,000 plays", "number", *(v[1] if v else None for v in varied)),
        _figure("Plays of your top 10 artists", "share", *(v[0] if v else None for v in varied)),
        _figure("Plays skipped", "share", *skipped),
    ]


def _figure(name: str, unit: FigureUnit, one: float | None, other: float | None) -> Figure:
    change = None
    if one is not None and other is not None:
        change = one - other if unit == "share" else one / other - 1 if other else None
    return Figure(
        name=name,
        unit=unit,
        one=None if one is None else round(float(one), 4),
        other=None if other is None else round(float(other), 4),
        change=None if change is None else round(float(change), 4),
    )


def _movers(
    library: Library,
    plays: tuple[pd.DataFrame, pd.DataFrame],
    kind: Literal["song", "artist"],
    scale: tuple[float, float],
) -> Movers:
    table = movers(*plays, kind, scale)
    more, less = table[table["change"] > 0].head(MOVERS), table[table["change"] < 0][::-1].head(MOVERS)

    def rows(part: pd.DataFrame) -> list[Mover]:
        found: list[Any] = list(part.itertuples())
        song = kind == "song"
        return [
            Mover(
                name=_text(r.name if song else r.Index),
                artist=_text(r.artist) if song else None,
                uri=r.Index if song else None,
                picture=library.cover_address(r.Index) if song else library.picture_address(r.Index),
                one=round(r.one, 2),
                other=round(r.other, 2),
            )
            for r in found
        ]

    return Movers(more=rows(more), less=rows(less))


def _text(value: Any) -> str:
    return "Unknown" if pd.isna(value) else str(value)
