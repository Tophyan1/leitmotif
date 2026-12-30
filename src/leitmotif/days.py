"""One day, session by session, and how much music there was on every day.

Days are in UTC, as everywhere; a session that passes midnight is split there, but knows when it began and ended.
"""

import datetime as dt
from dataclasses import dataclass

import pandas as pd

from leitmotif.export import MS_PER_HOUR, counted
from leitmotif.overview import listening
from leitmotif.patterns import devices


@dataclass(frozen=True)
class DaySession:
    """The part of a listening session on one day. All times are in UTC."""

    plays: pd.DataFrame  # as from `sessions.session_plays`
    start: pd.Timestamp
    end: pd.Timestamp
    began: pd.Timestamp | None  # when it really began, if that was on an earlier day
    ended: pd.Timestamp | None  # and ended, if it went on after this one
    device: str  # the type of device listened on longest, as in `patterns.devices`
    shuffled: bool  # more than half of the plays

    @property
    def minutes(self) -> float:
        """Minutes listened, without the pauses, of plays that count, as in the day's total."""
        return float(counted(self.plays)["ms_played"].sum()) / 60_000


def day_sessions(played: pd.DataFrame, day: dt.date) -> list[DaySession]:
    """The sessions with a play that started on `day`, in time order, from the `session_plays` of the whole history."""
    midnight = pd.Timestamp(day, tz="UTC")
    chosen = played[(played["start"] >= midnight) & (played["start"] < midnight + pd.Timedelta(days=1))]
    found = []
    for number, plays in chosen.groupby("session"):
        whole = played[played["session"] == number]
        found.append(
            DaySession(
                plays,
                plays["start"].min(),
                plays["end"].max(),
                whole["start"].min() if whole["start"].min() < midnight else None,
                whole["end"].max() if whole["start"].max() > plays["start"].max() else None,
                str(plays["ms_played"].groupby(devices(plays)).sum().idxmax()),
                bool(plays["shuffle"].fillna(False).astype(bool).mean() > 0.5),
            )
        )
    return found


def minutes_per_day(plays: pd.DataFrame, start: dt.date, end: dt.date) -> pd.Series:
    """Whole minutes of music on every day from `start` to `end` (included); at least 1 on a day with any play that
    counts."""
    hours = listening(plays, "D")["hours"]
    minutes = (hours * MS_PER_HOUR / 60_000).round().clip(lower=1)
    return minutes.reindex(pd.date_range(start, end), fill_value=0).astype(int)


def fifths(minutes: pd.Series) -> list[int]:
    """The four values that split the days with music into five equally large groups. Listening is too uneven for equal
    steps: most days would look alike."""
    heard = minutes[minutes > 0]
    return [] if heard.empty else [round(value) for value in heard.quantile([0.2, 0.4, 0.6, 0.8])]
