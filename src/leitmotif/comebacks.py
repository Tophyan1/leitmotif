"""Songs you didn't play for over a year, and that then came back and stayed.

Most returns are a single play that shuffle brought up, so only those with several plays afterwards are listed.
"""

import datetime as dt

import pandas as pd

from leitmotif.export import ARTIST, TITLE
from leitmotif.patterns import PICKED

AWAY_DAYS = 365
STAYED = 5  # plays from the return on


def comebacks(plays: pd.DataFrame, regular: dt.date) -> pd.DataFrame:
    """Every return of a song after more than a year, longest silence first, from the `discovery.song_plays`.

    With its uri, `name` and `artist`, when you `left` it and it came `back`, the `days` between, the plays `since`
    (this one included, until the next silence of a year), and whether you `picked` it yourself then.

    Only plays since `regular` listening began count, and only returns with 5 plays or more.
    """
    plays = plays[plays["started"] >= pd.Timestamp(regular)].sort_values("started", kind="stable")
    song = plays["spotify_track_uri"].astype("object")
    left = plays["started"].groupby(song).shift()
    away = plays["started"] - left
    returned = away > pd.Timedelta(days=AWAY_DAYS)
    stay = returned.groupby(song).cumsum()
    since = plays["started"].groupby([song, stay]).transform("size")
    found = pd.DataFrame(
        {
            "spotify_track_uri": song,
            "name": plays[TITLE],
            "artist": plays[ARTIST],
            "left": left,
            "back": plays["started"],
            "days": away.dt.days,
            "since": since,
            "picked": plays["reason_start"].isin(PICKED),
        }
    )[returned & (since >= STAYED)]
    return found.astype({"days": int}).sort_values("days", ascending=False, kind="stable").reset_index(drop=True)
