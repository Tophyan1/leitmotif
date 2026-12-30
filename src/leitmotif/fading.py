"""How obsessions fade: the plays of a song in the year after its best week, and whether it stayed (ADR 0014)."""

from typing import Literal

import numpy as np
import pandas as pd

MONTHS = 12
MONTH = pd.Timedelta(days=30)
FADED_FROM = 6  # plays in months 7 to 12; fewer is burnt out
STAYED_FROM = 12

Fate = Literal["burnt", "faded", "stayed"]


def year_after(started: pd.Series, end: pd.Timestamp) -> list[int]:
    """The plays in each of the 12 times 30 days from `end`, the day after the best week."""
    month = (started[started >= end] - end) // MONTH
    return [int(n) for n in np.bincount(month[month < MONTHS].to_numpy(dtype=int), minlength=MONTHS)]


def later(months: list[int]) -> int:
    """The plays in the second half of the year, which decide the group."""
    return sum(months[MONTHS // 2 :])


def fate(months: list[int]) -> Fate:
    plays = later(months)
    return "stayed" if plays >= STAYED_FROM else "faded" if plays >= FADED_FROM else "burnt"
