"""Whether you play a few artists heavily or many lightly, and your favourite artist of each year.

Only plays of at least 30 seconds count. Unique artists ÷ plays isn't used: it rises whenever you listen less.
"""

import numpy as np
import pandas as pd

from leitmotif.export import ARTIST, MS_PER_HOUR
from leitmotif.patterns import every_period, period_starts
from leitmotif.scoring import FULL_LISTEN_MS
from leitmotif.stats import By, plays

TOP_ARTISTS = 10
SAMPLE = 1000  # plays: periods are compared by the artists in this many


def variety(history: pd.DataFrame, freq: str = "YS") -> pd.DataFrame:
    """Per period: `Top 10 artists`, the share of plays that went to its ten most played artists, and `Artists per
    1,000 plays`, how many different artists 1,000 random plays from it have on average.

    Periods with fewer than 1,000 plays are empty.
    """
    music = plays(history, min_ms_played=FULL_LISTEN_MS)
    counts = music.groupby([period_starts(music, freq), music[ARTIST]], observed=True).size()
    rows = {start: _figures(artists) for start, artists in counts.groupby(level=0) if artists.sum() >= SAMPLE}
    columns = ["Top 10 artists", "Artists per 1,000 plays"]
    return every_period(pd.DataFrame.from_dict(rows, orient="index", columns=columns), freq)


def variety_of(history: pd.DataFrame) -> tuple[float, float] | None:
    """The two figures of `variety` for all of these plays together; None if there are fewer than 1,000."""
    artists = plays(history, min_ms_played=FULL_LISTEN_MS)[ARTIST].value_counts()
    return _figures(artists[artists > 0]) if artists.sum() >= SAMPLE else None


def _figures(artists: pd.Series) -> tuple[float, float]:
    top = float(artists.nlargest(TOP_ARTISTS).sum() / artists.sum())
    return top, _expected_artists(artists.to_numpy(), SAMPLE)


def favourite_artists(history: pd.DataFrame, freq: str = "YS", by: By = "time", min_plays: int = 50) -> pd.DataFrame:
    """The artist you played most in each period, by time or by streams: `artist`, `plays`, `hours`, and `share` of all
    time or streams in it. Periods with fewer than `min_plays` plays are left out."""
    if by not in ("streams", "time"):
        raise ValueError(f"by must be 'streams' or 'time', not {by!r}")
    music = plays(history, min_ms_played=FULL_LISTEN_MS)
    table = (
        music.groupby([period_starts(music, freq), music[ARTIST].rename("artist")], observed=True)
        .agg(plays=("ms_played", "size"), hours=("ms_played", "sum"))
        .assign(hours=lambda x: x["hours"] / MS_PER_HOUR)
        .reset_index("artist")
    )
    order = ["hours", "plays"] if by == "time" else ["plays", "hours"]
    totals = table.groupby(level=0)[["plays", "hours"]].sum()
    best = table.sort_values(order, ascending=False, kind="stable").groupby(level=0).head(1).sort_index()
    return best.assign(share=best[order[0]] / totals[order[0]])[totals["plays"] >= min_plays]


def _expected_artists(counts: np.ndarray, sample: int) -> float:
    """How many different artists `sample` plays drawn at random, without repeats, have on average.

    An artist with n of the N plays is missing from the draw with probability C(N - n, sample) / C(N, sample).
    """
    total = int(counts.sum())
    log_factorial = np.concatenate([[0.0], np.cumsum(np.log(np.arange(1, total + 1)))])
    others = total - counts
    possible = others >= sample  # otherwise the draw can't miss the artist
    others = others[possible]
    missing = np.exp(
        log_factorial[others] - log_factorial[others - sample] - log_factorial[total] + log_factorial[total - sample]
    )
    return float(len(counts) - missing.sum())
