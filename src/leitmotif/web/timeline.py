"""What the Timeline page shows: the obsessions that began in a period."""

import datetime as dt
from typing import Any, Literal

import pandas as pd

from leitmotif.export import counted
from leitmotif.fading import FADED_FROM, MONTH, MONTHS, STAYED_FROM, fate, later, year_after
from leitmotif.obsessions import obsessions
from leitmotif.periods import DAY, Period
from leitmotif.songs import merge_releases
from leitmotif.web import cards
from leitmotif.web.library import Library
from leitmotif.web.models import Fading, FadingSong, Obsession, Timeline
from leitmotif.web.periods import period_info

Kind = Literal["week", "quarter"]
DAYS: dict[Kind, int] = {"week": 7, "quarter": 90}
MIN_BURST: dict[Kind, float] = {"week": 7, "quarter": 30}  # weighted plays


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
        period=period_info(calendar, period),
        first=start.isoformat(),
        last=end.isoformat(),
        week=week,
        quarter=quarter,
        fading=_fading(library, week),
    )


def obsessions_in(library: Library, period: Period, kind: Kind) -> list[Obsession]:
    """The obsessions that began in the period, biggest first."""
    start, end = period.start.isoformat(), period.end.isoformat()
    return [found for found in _all(library, kind) if start <= found.first < end]


def _fading(library: Library, found: list[Obsession]) -> Fading | None:
    after = library.once("fading", lambda: _years_after(library))
    songs = [after[one.uri] for one in found if one.uri in after]
    if not songs:
        return None
    shares = [[1.0, *(plays / song.plays for plays in song.months)] for song in after.values()]
    regular = [one for one in found if one.first >= library.regular.isoformat()]
    return Fading(
        faded_from=FADED_FROM,
        stayed_from=STAYED_FROM,
        middle=[round(float(share), 4) for share in pd.DataFrame(shares).median()],
        recent=len(regular) - len(songs),
        songs=sorted(songs, key=lambda song: later(song.months), reverse=True),
    )


def _years_after(library: Library) -> dict[str | None, FadingSong]:
    """Every obsession of a week with a full year of history after it, by its song's URI."""
    plays = library.song_plays
    started = dict(list(plays["started"].groupby(plays["spotify_track_uri"].astype("object"))))
    songs: dict[str | None, FadingSong] = {}
    for one in _all(library, "week"):
        end = pd.Timestamp(one.last) + pd.Timedelta(days=1)
        full = (end + MONTHS * MONTH).date() <= library.last + DAY
        if not full or not one.plays or one.first < library.regular.isoformat():
            continue
        months = year_after(started[one.uri], end)
        kept = one.model_dump(include=set(FadingSong.model_fields))
        songs[one.uri] = FadingSong(**kept, months=months, fate=fate(months))
    return songs


def _all(library: Library, kind: Kind) -> list[Obsession]:
    def calculate() -> list[Obsession]:
        versions = kind == "quarter"
        found = obsessions(
            library.music,
            library.weights,
            min_burst=MIN_BURST[kind],
            days=DAYS[kind],
            versions=versions,
            by="started",
        )
        merged = merge_releases(library.music, versions)
        heard = counted(merged)
        days = dict(list(heard["started"].dt.floor("D").groupby(heard["spotify_track_uri"].astype("object"))))
        rows: list[Any] = list(found.itertuples())
        return [
            cards.song(
                Obsession,
                library,
                r.spotify_track_uri,
                r.name,
                r.artist,
                plays=_between(days.get(r.spotify_track_uri), r.start, r.end),
                first=f"{r.start:%Y-%m-%d}",
                last=f"{r.end:%Y-%m-%d}",
                burst=round(r.burst, 1),
                share=round(r.share, 4),
            )
            for r in rows
        ]

    return library.once(("obsessions", kind), calculate)


def _between(days: pd.Series | None, first: pd.Timestamp, last: pd.Timestamp) -> int:
    return 0 if days is None else int(days.between(first, last).sum())
