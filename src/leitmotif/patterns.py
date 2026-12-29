"""How you listen: when in the week, on what device, on shuffle or by choice, and how much you skip."""

from typing import Literal

import pandas as pd

from leitmotif.export import MS_PER_HOUR, tracks_only
from leitmotif.localtime import local_times, play_starts
from leitmotif.skips import early_skips
from leitmotif.stats import By

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
PICKED = ["clickrow", "playbtn", "backbtn"]  # start reasons: chose the song, pressed play, went back to it
# First match wins, on the `platform` column in lower case. Web players count as computers.
DEVICES = {
    "Speaker, TV or car": r"cast|sonos|speaker|_tv|\btv\b|alexa|amazon|echo|playstation|ps[345]\b|xbox|roku|car\b",
    "Computer": r"web_?player|windows|os ?x|macos|linux",
    "Phone or tablet": r"android|ios|iphone|ipad",
}
DEVICE_ORDER = [*reversed(DEVICES), "Other"]
START_ORDER = ["Shuffle", "Next in order", "Picked"]


def plays_by_hour(
    history: pd.DataFrame, rows: Literal["weekday", "year"] = "weekday", by: By = "streams"
) -> pd.DataFrame:
    """Table of music plays (or hours played) per weekday or year × hour of the day, in local time."""
    music = tracks_only(history)
    local = local_times(music)["local"]
    index: list[str] | range
    if rows == "weekday":
        row, index = local.dt.day_of_week.map(dict(enumerate(WEEKDAYS))), WEEKDAYS
    elif rows == "year":
        row = local.dt.year
        index = range(row.min(), row.max() + 1) if len(row) else range(0)
    else:
        raise ValueError(f"rows must be 'weekday' or 'year', not {rows!r}")
    table = _amounts(music, by).groupby([row, local.dt.hour]).sum().unstack(fill_value=0)
    return table.reindex(index=index, columns=range(24), fill_value=0).rename_axis(index=rows, columns="hour")


def device_shares(history: pd.DataFrame, freq: str = "QS", by: By = "streams", min_plays: int = 50) -> pd.DataFrame:
    """Share of listening per device type and period; periods with fewer than `min_plays` plays are empty."""
    music = tracks_only(history)
    return _shares(music, devices(music), DEVICE_ORDER, freq, by, min_plays)


def devices(music: pd.DataFrame) -> pd.Series:
    """The type of device each play was on: one of `DEVICE_ORDER`."""
    platform = music["platform"].fillna("").str.lower()
    device = pd.Series("Other", index=music.index)
    for name, pattern in reversed(DEVICES.items()):
        device[platform.str.contains(pattern, regex=True)] = name
    return device


def start_shares(history: pd.DataFrame, freq: str = "QS", by: By = "streams", min_plays: int = 50) -> pd.DataFrame:
    """Share of listening per period that you picked, that came up on shuffle, or that simply came next (`starts`)."""
    music = tracks_only(history)
    return _shares(music, starts(music), START_ORDER, freq, by, min_plays)


def starts(music: pd.DataFrame) -> pd.Series:
    """How each play started: one of `START_ORDER`. A song picked while shuffle was on counts as picked."""
    how = pd.Series("Next in order", index=music.index)
    how[music["shuffle"].fillna(False).astype(bool)] = "Shuffle"
    how[music["reason_start"].isin(PICKED)] = "Picked"
    return how


def skip_shares(history: pd.DataFrame, freq: str = "QS", min_plays: int = 50) -> pd.DataFrame:
    """Share of plays skipped (see `skips.early_skips`) per period: of all plays, and with shuffle on and off."""
    music = tracks_only(history)
    skipped = early_skips(music)
    shuffle = music["shuffle"].fillna(False).astype(bool)
    period = period_starts(music, freq)
    rates = {}
    for name, part in {"All plays": shuffle | True, "Shuffle on": shuffle, "Shuffle off": ~shuffle}.items():
        grouped = skipped[part].groupby(period[part])
        rates[name] = grouped.mean().where(grouped.size() >= min_plays)
    return every_period(pd.DataFrame(rates), freq)


def _shares(music: pd.DataFrame, label: pd.Series, order: list[str], freq: str, by: By, min_plays: int) -> pd.DataFrame:
    period = period_starts(music, freq)
    amounts = _amounts(music, by).groupby([period, label]).sum().unstack(fill_value=0)
    shares = amounts.div(amounts.sum(axis=1), axis=0)[period.value_counts().reindex(amounts.index) >= min_plays]
    return every_period(shares[[name for name in order if name in shares]], freq)


def _amounts(music: pd.DataFrame, by: By) -> pd.Series:
    if by not in ("streams", "time"):
        raise ValueError(f"by must be 'streams' or 'time', not {by!r}")
    return music["ms_played"] / MS_PER_HOUR if by == "time" else pd.Series(1, index=music.index)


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
