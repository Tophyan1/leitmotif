"""What the Habits page shows: when, on what and how you listen, for the chosen period and over the whole history."""

import datetime as dt
from typing import Any

import pandas as pd

from leitmotif.patterns import (
    DEVICE_ORDER,
    START_ORDER,
    device_shares,
    devices,
    period_starts,
    plays_by_hour,
    skip_shares,
    start_shares,
    starts,
)
from leitmotif.periods import DAY, Period
from leitmotif.scoring import FULL_LISTEN_MS
from leitmotif.sessions import session_lengths, sessions
from leitmotif.skips import early_skips
from leitmotif.web.library import Library
from leitmotif.web.models import Habits, Part, Session, Sessions, SessionYear, Trend, YearHours
from leitmotif.web.music import songs_page
from leitmotif.web.overview import week_hours
from leitmotif.web.periods import period_info
from leitmotif.web.trends import quarters, rounded, shares_of

SKIPS = ["All plays", "Shuffle on", "Shuffle off"]
LONGEST = 10


def habits_of(library: Library, text: str) -> Habits:
    """The habits in the period with this ID; raises `PeriodError` if there is none."""
    calendar = library.calendar()
    period = calendar.period(text)
    plays = library.plays(period)
    heard = plays[plays["ms_played"] >= FULL_LISTEN_MS]
    every = library.merged[library.merged["ms_played"] >= FULL_LISTEN_MS]
    top = songs_page(library, text).rows
    return Habits(
        period=period_info(calendar, period),
        cover=top[0].cover if top else None,
        week=week_hours(plays) if len(heard) else None,
        years=library.once("hours per year", lambda: _years(library, every)),
        devices=Trend(
            names=DEVICE_ORDER,
            now=shares_of(devices(heard), DEVICE_ORDER),
            parts=library.once("devices", lambda: quarters(device_shares(every), DEVICE_ORDER, 0.0)),
        ),
        starts=Trend(
            names=START_ORDER,
            now=shares_of(starts(heard), START_ORDER),
            parts=library.once("starts", lambda: quarters(start_shares(every), START_ORDER, 0.0)),
        ),
        # Of all plays: most skipped ones are too short to count elsewhere
        skips=Trend(
            names=SKIPS,
            now=skipped_shares(library, plays),
            parts=library.once("skips", lambda: _skip_parts(library)),
        ),
        sessions=_sessions(library, period),
    )


def _years(library: Library, plays: pd.DataFrame) -> list[YearHours]:
    if week_hours(plays) is None:
        return []
    table = plays_by_hour(plays, "year")
    rows: list[Any] = list(table[table.index >= library.regular.year].iterrows())
    return [YearHours(year=year, plays=hours.tolist()) for year, hours in rows]


def skipped_shares(library: Library, plays: pd.DataFrame) -> list[float | None] | None:
    """The shares skipped of all these plays, with shuffle on, and with shuffle off; None without plays."""
    if plays.empty:
        return None
    skipped = library.once("skipped", lambda: early_skips(library.music)).reindex(plays.index)
    shuffle = plays["shuffle"].fillna(False).astype(bool)
    return rounded(pd.Series([part.mean() for part in (skipped, skipped[shuffle], skipped[~shuffle])]))


def _skip_parts(library: Library) -> list[Part]:
    """With the number of plays, so the page can say why a value is missing."""
    shuffle = library.music["shuffle"].fillna(False).astype(bool)
    quarter = period_starts(library.music, "QS").dt.strftime("%Y-%m-%d")
    on, off = quarter[shuffle].value_counts().to_dict(), quarter[~shuffle].value_counts().to_dict()
    parts = quarters(skip_shares(library.music), SKIPS)
    for part in parts:
        with_shuffle, without = on.get(part.start, 0), off.get(part.start, 0)
        part.counts = [with_shuffle + without, with_shuffle, without]
    return parts


def _sessions(library: Library, period: Period) -> Sessions:
    every = library.once("sessions", lambda: sessions(library.merged))
    found = every[period.contains(every["start"].dt.tz_localize(None))]
    longest: list[Any] = list(found.nlargest(LONGEST, "minutes").itertuples())
    lengths = library.once("session lengths", lambda: session_lengths(every).dropna())
    years: list[Any] = list(lengths.set_axis(["sessions", "typical", "long"], axis=1).itertuples())
    return Sessions(
        count=len(found),
        typical=round(found["minutes"].median()) if len(found) else 0,
        long=round(found["minutes"].quantile(0.9)) if len(found) else 0,
        longest=[
            Session(
                period=_days(r.start.date(), r.end.date()),
                start=f"{r.start:%Y-%m-%d}",
                minutes=round(r.minutes),
                plays=r.plays,
                artist="Unknown" if pd.isna(r.artist) else r.artist,
                picture=library.picture_address(r.artist),
            )
            for r in longest
        ],
        years=[
            SessionYear(year=r.Index.year, sessions=r.sessions, typical=round(r.typical), long=round(r.long))
            for r in years
        ],
    )


def _days(first: dt.date, last: dt.date) -> str:
    """The ID of these days; at most two, as only the longest sessions go past midnight."""
    return f"{first}..{min(last, first + DAY)}"
