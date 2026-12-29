"""What the Timeline page shows: the obsessions that began in a period."""

import datetime as dt
from typing import Any, Literal

import pandas as pd

from leitmotif.obsessions import obsessions
from leitmotif.periods import DAY, Period
from leitmotif.scoring import FULL_LISTEN_MS
from leitmotif.songs import merge_releases
from leitmotif.web.library import Library
from leitmotif.web.models import Obsession, Timeline
from leitmotif.web.periods import period_info

Kind = Literal["week", "quarter"]
DAYS: dict[Kind, int] = {"week": 7, "quarter": 90}
MIN_BURST: dict[Kind, float] = {"week": 7, "quarter": 30}  # weighted plays, as on the history page


def timeline_of(library: Library, text: str) -> Timeline:
    """The timeline of the period with this ID; raises `PeriodError` if there is none."""
    calendar = library.calendar()
    period = calendar.period(text)
    week, quarter = obsessions_in(library, period, "week"), obsessions_in(library, period, "quarter")
    start = period.start
    if period.kind == "all":  # not the years with only a few stray plays
        start = min([library.regular, *(dt.date.fromisoformat(found.first) for found in week + quarter)])
    end = max(start, min(period.end - DAY, library.last))
    return Timeline(
        period=period_info(calendar, period), first=start.isoformat(), last=end.isoformat(), week=week, quarter=quarter
    )


def obsessions_in(library: Library, period: Period, kind: Kind) -> list[Obsession]:
    """The obsessions that began in the period, biggest first."""
    start, end = period.start.isoformat(), period.end.isoformat()
    return [found for found in _all(library, kind) if start <= found.first < end]


def _all(library: Library, kind: Kind) -> list[Obsession]:
    def calculate() -> list[Obsession]:
        versions = kind == "quarter"
        found = obsessions(
            library.by_start, library.weights, min_burst=MIN_BURST[kind], days=DAYS[kind], versions=versions
        )
        merged = merge_releases(library.by_start, versions)
        heard = merged[merged["ms_played"] >= FULL_LISTEN_MS]
        days = dict(list(heard["ts"].dt.floor("D").groupby(heard["spotify_track_uri"].astype("object"))))
        rows: list[Any] = list(found.itertuples())
        return [
            Obsession(
                name=r.name,
                artist=r.artist,
                uri=r.spotify_track_uri,
                cover=library.cover_address(r.spotify_track_uri),
                first=f"{r.start:%Y-%m-%d}",
                last=f"{r.end:%Y-%m-%d}",
                burst=round(r.burst, 1),
                plays=_between(days.get(r.spotify_track_uri), r.start, r.end),
                share=round(r.share, 4),
            )
            for r in rows
        ]

    return library.once(("obsessions", kind), calculate)


def _between(days: pd.Series | None, first: pd.Timestamp, last: pd.Timestamp) -> int:
    return 0 if days is None else int(days.between(first, last).sum())
