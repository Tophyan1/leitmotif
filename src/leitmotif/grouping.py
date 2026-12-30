"""Totals per period: which month, quarter or year a play belongs to, and what is added up."""

from typing import Literal

import pandas as pd

from leitmotif.localtime import play_starts

By = Literal["streams", "time"]


def period_starts(music: pd.DataFrame, freq: str) -> pd.Series:
    """The start of each play's period (`freq` as in pandas: "MS" months, "QS" quarters, "YS" years)."""
    return to_periods(play_starts(music), freq)


def to_periods(started: pd.Series, freq: str) -> pd.Series:
    """The start of the period each of these times (UTC) is in."""
    offset = pd.tseries.frequencies.to_offset(freq)
    day = started.dt.tz_localize(None).dt.normalize()
    days = day.drop_duplicates()  # rollback is slow, and there are far fewer days than plays
    starts: pd.Series = days.map(offset.rollback).set_axis(days)
    return starts.reindex(day).set_axis(started.index).rename("period")


def every_period(table: pd.DataFrame, freq: str) -> pd.DataFrame:
    """From the first to the last period with data, with the ones between without data as empty rows."""
    table = table.dropna(how="all")
    if table.empty:
        return table
    return table.reindex(pd.date_range(table.index.min(), table.index.max(), freq=freq, name="period"))
