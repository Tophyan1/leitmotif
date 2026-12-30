"""Shares over the chosen period and per quarter, as the charts of Habits and Taste need them."""

from collections.abc import Sequence
from typing import Any

import pandas as pd

from leitmotif.web.models import Part


def shares_of(labels: pd.Series, order: list[str]) -> list[float | None] | None:
    if labels.empty:
        return None
    return rounded(labels.value_counts(normalize=True).reindex(order, fill_value=0.0))


def quarters(table: pd.DataFrame, order: Sequence[str | int], missing: float | None = None) -> list[Part]:
    """A part per quarter; `missing` is what a share is that isn't in the table, in a quarter that has others."""
    rows: list[Any] = list(table.reindex(columns=list(order)).iterrows())
    return [
        Part(
            start=f"{start:%Y-%m-%d}",
            last=quarter_end(start),
            period=quarter_days(start),
            values=None if shares.isna().all() else rounded(shares, missing),
        )
        for start, shares in rows
    ]


def quarter_days(start: pd.Timestamp) -> str:
    """The ID of the quarter that starts then, as a period."""
    return f"{start:%Y-%m-%d}..{quarter_end(start)}"


def quarter_end(start: pd.Timestamp) -> str:
    """The last day of the quarter that starts then."""
    return f"{start + pd.offsets.QuarterEnd():%Y-%m-%d}"


def rounded(shares: pd.Series, missing: float | None = None) -> list[float | None]:
    return [missing if pd.isna(share) else round(float(share), 4) for share in shares]
