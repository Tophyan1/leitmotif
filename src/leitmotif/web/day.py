"""What a single day's page shows: every play, in its session."""

from typing import Any

import pandas as pd

from leitmotif.days import DaySession, day_sessions, fifths, minutes_per_day
from leitmotif.export import ARTIST, TITLE, counted
from leitmotif.periods import Period
from leitmotif.web import cards
from leitmotif.web.library import Library
from leitmotif.web.models import DayCalendar, DayPlay, DayStory
from leitmotif.web.models import DaySession as SessionInfo
from leitmotif.web.shared import shown_days


def day_story(library: Library, period: Period) -> DayStory | None:
    """The sessions of a day; None for any other period, or without music."""
    if not period.one_day:
        return None
    found = day_sessions(library.session_plays, period.start)
    if not found:
        return None
    uris = counted(library.plays(period))["spotify_track_uri"]
    counts = {str(uri): plays for uri, plays in uris.value_counts().items()}
    before = [None, *found]
    offset = None if library.local is None else _offset(library.local, found[0].plays)
    return DayStory(
        offset=None if offset is None else round(offset.total_seconds() / 60),
        sessions=[_session(library, one, last, counts) for last, one in zip(before, found, strict=False)],
    )


def calendar_of(library: Library, period: Period) -> DayCalendar | None:
    """How much music there was on every day; only for all time."""
    if period.kind != "all":
        return None
    _, start, end = shown_days(library, period)
    minutes = minutes_per_day(library.plays(period), start, end)
    return DayCalendar(first=start.isoformat(), minutes=minutes.tolist(), steps=fifths(minutes))


def _offset(local: pd.Series, plays: pd.DataFrame) -> pd.Timedelta:
    """How far the clocks were ahead of UTC at the first of these plays."""
    offset: pd.Timedelta = local[plays.index[0]] - plays["start"].iloc[0].tz_localize(None)
    return offset


def _session(library: Library, one: DaySession, before: DaySession | None, counts: dict[str, int]) -> SessionInfo:
    offset = pd.Timedelta(0) if library.local is None else _offset(library.local, one.plays)

    def clock(time: pd.Timestamp) -> str:
        return f"{time + offset:%H:%M}"

    skipped = library.skipped
    rows: list[Any] = list(one.plays.rename(columns={TITLE: "title", ARTIST: "artist"}).itertuples())
    return SessionInfo(
        start=clock(one.start),
        end=clock(one.end),
        began=clock(one.began) if one.began is not None else None,
        ended=clock(one.ended) if one.ended is not None else None,
        minutes=round(one.minutes),
        silence=round((one.start - before.end).total_seconds() / 60) if before else None,
        device=one.device,
        shuffled=one.shuffled,
        plays=[
            cards.song(
                DayPlay,
                library,
                r.spotify_track_uri,
                r.title,
                r.artist,
                counts.get(r.spotify_track_uri, 0),
                at=clock(r.start),
                minutes=round(r.ms_played / 60_000, 2),
                skipped=bool(skipped[r.Index]),
            )
            for r in rows
        ],
    )
