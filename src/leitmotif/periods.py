"""Periods to look at: all time, a year, a month, an era or any dates, with an ID that fits in a web address.

IDs: `all`, `2025`, `2025-03`, `era:detected:2019-05-27` (the set and the start of the era, so renaming it doesn't
matter) and `2025-01-01..2025-03-31` (both days included). Days are in UTC, and a play belongs to the period it started
in.
"""

import datetime as dt
import re
from dataclasses import dataclass, replace
from typing import Literal

import pandas as pd

from leitmotif.eras import Era, music_eras_only

PeriodKind = Literal["all", "year", "month", "era", "custom"]
DAY = dt.timedelta(days=1)


class PeriodError(ValueError):
    """There is no such period."""


@dataclass(frozen=True)
class Period:
    """`start` is included, `end` is excluded."""

    id: str
    label: str
    kind: PeriodKind
    start: dt.date
    end: dt.date
    description: str = ""
    era_set: str | None = None  # the name of the set an era is from; None for any other period
    shortened: bool = False  # cut to as many days as there are of an unfinished one

    @property
    def one_day(self) -> bool:
        """Whether it is a single day."""
        return self.kind == "custom" and self.end - self.start == DAY

    def contains(self, started: pd.Series) -> pd.Series:
        """Which of these times (UTC, without a time zone) are in it."""
        return (started >= pd.Timestamp(self.start)) & (started < pd.Timestamp(self.end))


@dataclass(frozen=True)
class Calendar:
    """What periods there are: the history's `first` and `last` day, and the sets of eras by name ("detected", ...).

    `regular` is when regular listening began. Nothing is compared with a period from before it.
    """

    first: dt.date
    last: dt.date
    regular: dt.date
    era_sets: dict[str, list[Era]]

    def period(self, text: str) -> Period:
        """The period with this ID; raises `PeriodError` if there is none."""
        if text == "all":
            return Period("all", "All time", "all", self.first, self.last + DAY)
        if re.fullmatch(r"\d{4}(-\d{2})?", text):
            return _year_or_month(text)
        if text.startswith("era:"):
            for name in self.era_sets:
                for period in self.eras(name):
                    if period.id == text:
                        return period
            raise PeriodError(f"There is no era {text!r}")
        start, dots, last = text.partition("..")
        if not dots:
            raise PeriodError(f"Not a period: {text!r}")
        return _custom(_date(start), _date(last))

    def eras(self, name: str) -> list[Period]:
        """The eras of a set as periods, in time order."""
        eras = sorted(music_eras_only(self.era_sets.get(name, [])), key=lambda era: era.start)
        return [
            Period(
                era_id(name, era.start),
                re.sub(r"^Era \d+ · ", "", era.name),  # "Era 04 · Long Walks"
                "era",
                era.start,
                era.end,
                re.sub(r"^[^·]*\d{4} · ", "", era.description),  # made for playlists, so it starts with the dates
                name,
            )
            for era in eras
        ]

    def neighbours(self, period: Period) -> tuple[Period | None, Period | None]:
        """The periods of the same kind (also single days) before and after this one, as far as there is any history."""
        if period.era_set is not None:
            eras = self.eras(period.era_set)
            at = eras.index(period)
            return (eras[at - 1] if at else None), (eras[at + 1] if at + 1 < len(eras) else None)
        if period.one_day:
            before, after = (
                _custom(day, day) if self.first <= day <= self.last else None
                for day in (period.start - DAY, period.end)
            )
            return before, after
        if period.kind not in ("year", "month"):
            return None, None
        length = 4 if period.kind == "year" else 7
        before = _year_or_month((period.start - DAY).isoformat()[:length]) if period.start > self.first else None
        after = _year_or_month(period.end.isoformat()[:length]) if period.end <= self.last else None
        return before, after

    def compared_with(self, period: Period) -> Period | None:
        """The period before it, if a comparison is fair. For an unfinished year or month, only as many days of it.
        A single day says too little to be compared."""
        if period.one_day:
            return None
        before, _ = self.neighbours(period)
        if before is None or before.start < self.regular:
            return None
        return self.matched(period, before)[1]

    def matched(self, one: Period, other: Period) -> tuple[Period, Period]:
        """Both periods, but of two years or two months, if one is unfinished, only as many days of the other."""
        if one.kind != other.kind or one.kind not in ("year", "month"):
            return one, other
        return self._cut(one, other), self._cut(other, one)

    def _cut(self, period: Period, unfinished: Period) -> Period:
        if unfinished.end <= self.last + DAY or unfinished.start > self.last:
            return period
        end = min(period.start + (self.last + DAY - unfinished.start), period.end)
        return replace(period, label=f"the same days of {period.label}", end=end, shortened=True)


def era_id(era_set: str, start: dt.date) -> str:
    """The ID of the era of this set that starts then."""
    return f"era:{era_set}:{start}"


def _year_or_month(text: str) -> Period:
    try:
        start = dt.date.fromisoformat(text + ("-01-01" if len(text) == 4 else "-01"))
        if len(text) == 4:
            return Period(text, text, "year", start, start.replace(year=start.year + 1))
        end = (start.replace(day=28) + 4 * DAY).replace(day=1)
        return Period(text, f"{start:%B %Y}", "month", start, end)
    except (ValueError, OverflowError) as error:
        raise PeriodError(f"Not a period: {text!r}") from error


def _custom(start: dt.date, last: dt.date) -> Period:
    if start > last:
        raise PeriodError(f"The first day, {start}, is after the last, {last}")
    if last == dt.date.max:
        raise PeriodError(f"Not a period: it ends on {last}")
    label = _day(start) if start == last else f"{_day(start)} – {_day(last)}"
    return Period(f"{start}..{last}", label, "custom", start, last + DAY)


def _date(text: str) -> dt.date:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        raise PeriodError(f"Not a date: {text!r}")
    try:
        return dt.date.fromisoformat(text)
    except ValueError as error:
        raise PeriodError(f"Not a date: {text!r}") from error


def _day(day: dt.date) -> str:
    return f"{day.day} {day:%b %Y}"
