"""Personal bests in some period: the most music, repeats and exploring in a day, 100 plays, streaks and breaks.

Made from `discovery.song_plays`, so only plays of at least 30 seconds count, and songs, not tracks. Days are in UTC, by
when a play started; weeks start on Monday. Of equal records, the first one counts.
"""

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any, Literal

import pandas as pd

from leitmotif.discovery import warmed_up
from leitmotif.export import ARTIST
from leitmotif.grouping import to_periods
from leitmotif.songs import each_artist

RecordKind = Literal[
    "day", "week", "month", "session",
    "song_day", "in_a_row", "artist_day",
    "first_100", "quickest_100",
    "streak", "break", "comeback",
    "songs", "artists", "new_songs",
]  # fmt: skip
BREAK_FROM = 2  # days without music
COMEBACK_FROM = 30  # days
MANY = 100  # plays of a song
DAY = pd.Timedelta(days=1)
MS_PER_MINUTE = 60_000


@dataclass(frozen=True)
class Record:
    """`value` is in minutes (`day`, `week`, `month`, `session`, `artist_day`), days (`streak`, `break`, `comeback`,
    `first_100`, `quickest_100`), or a number of plays, songs or artists. It lasted from `first` to `last`; a
    comeback from the play before to the return, 100 plays from the song's discovery to its 100th play.
    """

    kind: RecordKind
    value: float
    first: dt.date
    last: dt.date
    uri: str | None = None  # the song it is about, or the one played most then
    artist: str | None = None  # the artist it is about
    equalled: int = 0  # how often it was reached again
    next: "Record | None" = None  # the next best one, unless it was equalled


def records(
    plays: pd.DataFrame, sessions: pd.DataFrame, start: dt.date, end: dt.date, regular: dt.date
) -> list[Record]:
    """The records between `start` and `end` (excluded), from all `song_plays` and `sessions` of the history.

    Kinds that make no sense there are left out: a busiest month needs more than one month with music. Breaks before
    `regular` listening began don't count, nor do new songs in its first 12 months. A song's 100 plays are counted
    from its first one ever, and belong to where the 100th was.
    """
    plays = plays.sort_values("started", kind="stable")
    plays = plays.assign(day=plays["started"].dt.normalize())
    song = plays["spotify_track_uri"].astype("object")
    before = plays["started"].groupby(song).shift()
    number = plays.groupby(song).cumcount() + 1
    chosen = plays[(plays["started"] >= pd.Timestamp(start)) & (plays["started"] < pd.Timestamp(end))]
    if chosen.empty:
        return []
    song = song[chosen.index]
    by_artist = each_artist(chosen)
    days = pd.Series(chosen["day"].unique())
    new = chosen[(chosen["started"] == chosen["discovered"]) & (chosen["started"] >= warmed_up(plays))]
    found = [
        *(_busiest(chosen, song, kind, start, end) for kind in ("day", "week", "month")),
        _session(sessions, start, end),
        _song_day(chosen, song),
        _in_a_row(chosen, song),
        _artist_day(by_artist),
        *_hundreds(chosen[number[chosen.index] == MANY], warmed_up(plays)),
        _streak(days),
        _break(days, plays["day"].max(), start, end, regular),
        _comeback(chosen, before, song),
        _most(chosen.groupby("day")["spotify_track_uri"].nunique(), "songs", chosen, song),
        _most(by_artist.groupby("day")[ARTIST].nunique(), "artists", chosen, song),
        _most(new.groupby("day").size(), "new_songs", new, song[new.index]),
    ]
    return [record for record in found if record]


def _session(sessions: pd.DataFrame, start: dt.date, end: dt.date) -> Record | None:
    """The longest session that began in the period; None if there was only one."""
    began = sessions["start"].dt.tz_localize(None)
    then = sessions[(began >= pd.Timestamp(start)) & (began < pd.Timestamp(end))]
    if len(then) < 2:
        return None

    def session(at: Any) -> Record:
        row = then.loc[at]
        artist = None if pd.isna(row["artist"]) else str(row["artist"])
        return Record("session", float(row["minutes"]), row["start"].date(), row["end"].date(), artist=artist)

    return _best(then["minutes"], session, equals=False)


def _song_day(chosen: pd.DataFrame, song: pd.Series) -> Record | None:
    """The most plays of one song in a day."""
    counts = chosen.groupby(["day", song]).size()
    if counts.max() < 2:
        return None
    return _best(counts, lambda at: _on_day("song_day", at[0], int(counts[at]), uri=at[1]))


def _in_a_row(chosen: pd.DataFrame, song: pd.Series) -> Record | None:
    """The most plays of one song without another in between."""
    run = (song != song.shift()).cumsum()
    runs = chosen.groupby(run).agg(plays=("day", "size"), first=("day", "first"), last=("day", "last"))
    if runs["plays"].max() < 2:
        return None

    def in_a_row(at: Any) -> Record:
        first, last = runs["first"][at].date(), runs["last"][at].date()
        return Record("in_a_row", int(runs["plays"][at]), first, last, uri=song[run == at].iloc[0])

    return _best(runs["plays"], in_a_row)


def _artist_day(by_artist: pd.DataFrame) -> Record | None:
    """The longest time with one artist in a day."""
    time = by_artist.groupby(["day", by_artist[ARTIST].astype("object")], sort=False)["ms_played"].sum()
    if time.empty:
        return None
    return _best(
        time, lambda at: _on_day("artist_day", at[0], float(time[at]) / MS_PER_MINUTE, artist=at[1]), equals=False
    )


def _streak(days: pd.Series) -> Record | None:
    """The most `days` with music in a row."""
    streaks = days.groupby((days.diff() != DAY).cumsum()).agg(["size", "min", "max"])
    if streaks["size"].max() < 2:
        return None

    def streak(at: Any) -> Record:
        row = streaks.loc[at]
        return Record("streak", int(row["size"]), row["min"].date(), row["max"].date())

    return _best(streaks["size"], streak, least=2)


def _comeback(chosen: pd.DataFrame, before: pd.Series, song: pd.Series) -> Record | None:
    """The longest time between two plays of a song; `before` has when each was played the time before."""
    away = (chosen["started"] - before[chosen.index]).dt.days
    if not away.max() >= COMEBACK_FROM:  # also if no song was played twice
        return None
    return _best(
        away,
        lambda at: Record("comeback", int(away[at]), before[at].date(), chosen["started"][at].date(), uri=song[at]),
        equals=False,
        least=COMEBACK_FROM,
    )


def _hundreds(reached: pd.DataFrame, warm: pd.Timestamp) -> list[Record]:
    """The first and the quickest song to 100 plays, from the 100th plays in time order.

    There is no quickest of only one. Songs that were there before `warm` can't be it: you may have known them already.
    """

    def record(kind: RecordKind, at: Any) -> Record:
        first, last = reached["discovered"][at].date(), reached["started"][at].date()
        return Record(kind, int(took[at].days), first, last, uri=str(reached["spotify_track_uri"][at]))

    if reached.empty:
        return []
    took = reached["started"] - reached["discovered"]
    found = [record("first_100", reached.index[0])]
    known = took[reached["discovered"] >= warm]
    if len(reached) > 1 and len(known):
        found.append(_best(-known, lambda at: record("quickest_100", at), equals=False))
    return found


def _busiest(
    chosen: pd.DataFrame, song: pd.Series, kind: Literal["day", "week", "month"], start: dt.date, end: dt.date
) -> Record | None:
    unit = to_periods(chosen["started"], {"day": "D", "week": "W-MON", "month": "MS"}[kind])
    time = chosen["ms_played"].groupby(unit).sum()
    if len(time) < 2:
        return None

    def busy(at: Any) -> Record:
        after = at + {"day": DAY, "week": pd.Timedelta(days=7), "month": pd.offsets.MonthBegin()}[kind]
        first, last = max(at.date(), start), min(after.date(), end) - dt.timedelta(days=1)
        return Record(kind, float(time[at]) / MS_PER_MINUTE, first, last, uri=_top_song(song[unit == at]))

    return _best(time, busy, equals=False)


def _most(per_day: pd.Series, kind: RecordKind, plays: pd.DataFrame, song: pd.Series) -> Record | None:
    if per_day.empty or per_day.max() < 2:
        return None
    return _best(per_day, lambda day: _on_day(kind, day, int(per_day[day]), uri=_top_song(song[plays["day"] == day])))


def _break(days: pd.Series, last_day: pd.Timestamp, start: dt.date, end: dt.date, regular: dt.date) -> Record | None:
    """The longest time without music; one that began before the period, or went on after it, is cut there."""
    days = days[days >= pd.Timestamp(regular)]
    edges = [pd.Timestamp(start) - DAY] if start > regular else []
    after = [pd.Timestamp(end)] if pd.Timestamp(end) <= last_day else []
    days = pd.Series([*edges, *days, *after])
    empty = (days.diff().dt.days - 1).fillna(0)
    if days.empty or empty.max() < BREAK_FROM:
        return None
    return _best(
        empty,
        lambda at: Record("break", int(empty[at]), (days[at - 1] + DAY).date(), (days[at] - DAY).date()),
        least=BREAK_FROM,
    )


def _top_song(song: pd.Series) -> str:
    return str(song.value_counts(sort=False).idxmax())  # the first one played, of equals


def _on_day(kind: RecordKind, day: pd.Timestamp, value: float, uri: str | None = None, artist: Any = None) -> Record:
    return Record(kind, value, day.date(), day.date(), uri=uri, artist=artist)


def _best(values: pd.Series, make: Callable[[Any], Record], equals: bool = True, least: float | None = None) -> Record:
    """The record that `make` makes of where the largest value is (of equals, the first), with how often it was reached
    again (if `equals` count) or else the next best one, if that is `least` or more."""
    at = values.idxmax()
    equalled = int((values == values.max()).sum()) - 1 if equals else 0
    rest = values.drop(at).dropna()
    if equalled or rest.empty or (least is not None and rest.max() < least):
        return replace(make(at), equalled=equalled)
    return replace(make(at), next=make(rest.idxmax()))
