"""Your history week by week: the songs you played most around each week, to play it back like a film."""

import datetime as dt

import pandas as pd

WEEK = pd.Timedelta(days=7)
WEEKS = 4  # a single week often has no favourite, and the next one would look completely different


def weekly_favourites(plays: pd.DataFrame, first: dt.date, last: dt.date, limit: int) -> pd.DataFrame:
    """For every week (from Monday) from the one with `first` to the one with `last`: the `minutes` of music in it, and
    `songs`, the URIs of those played most in the four weeks that end with it. Of `discovery.song_plays`."""
    plays = plays.sort_values("started", kind="stable")
    started, song = plays["started"], plays["spotify_track_uri"].astype("object")
    monday = pd.Timestamp(first - dt.timedelta(days=first.weekday()))
    weeks = pd.date_range(monday, pd.Timestamp(last), freq=WEEK, name="week")
    until = started.searchsorted(weeks + WEEK)
    since, begin = started.searchsorted(weeks + WEEK - WEEKS * WEEK), started.searchsorted(weeks)
    rows = [
        (
            float(plays["ms_played"].iloc[start:end].sum()) / 60_000,
            song.iloc[before:end].value_counts().head(limit).index.tolist(),
        )
        for before, start, end in zip(since, begin, until, strict=True)
    ]
    return pd.DataFrame(rows, index=weeks, columns=["minutes", "songs"])
