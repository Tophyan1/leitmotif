"""What the pages receive. Dates are ISO strings (UTC days), and a period's last day is included."""

from typing import Literal

from pydantic import BaseModel

from leitmotif.periods import PeriodKind


class PeriodInfo(BaseModel):
    id: str
    label: str
    kind: PeriodKind
    first: str
    last: str
    description: str
    previous: str | None  # IDs of the periods before and after
    next: str | None


class EraInfo(BaseModel):
    id: str
    label: str
    first: str
    last: str


class EraSet(BaseModel):
    label: str
    eras: list[EraInfo]


class Bar(BaseModel):
    start: str
    hours: float
    plays: int
    period: str | None  # the ID of the bar's own period; days have none


class History(BaseModel):
    """What there is to choose from."""

    first: str
    last: str
    months: list[Bar]  # from the start of regular listening
    era_sets: list[EraSet]


class Numbers(BaseModel):
    hours: float
    plays: int
    songs: int
    artists: int
    days: int
    minutes_per_day: int  # on days with music
    busiest_day: str
    busiest_minutes: int
    streak_days: int
    streak_start: str


class Comparison(BaseModel):
    label: str
    change: float  # of the hours: 0.5 is 50 % more
    per_day: bool  # for eras, which differ in length


class Song(BaseModel):
    name: str
    artist: str
    uri: str
    plays: int
    cover: str | None


class Artist(BaseModel):
    name: str
    hours: float
    picture: str | None


class Overview(BaseModel):
    """`numbers` is null if there was no music in the period; the rest is empty then."""

    period: PeriodInfo
    numbers: Numbers | None
    comparison: Comparison | None
    unit: Literal["day", "month", "year"]
    bars: list[Bar]
    week: list[list[int]] | None  # plays per weekday, from Monday, and hour in local time
    songs: list[Song]
    artists: list[Artist]
