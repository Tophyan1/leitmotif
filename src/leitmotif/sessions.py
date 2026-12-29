"""Listening sessions: music with no break of more than half an hour.

Breaks of about half an hour are rare: shorter ones are pauses, longer ones mostly mean
listening ended. A session's length is the time listened, without the pauses. Podcasts don't count, also not as
listening between two songs.
"""

import pandas as pd

from leitmotif.export import ARTIST, tracks_only
from leitmotif.localtime import play_starts
from leitmotif.patterns import every_period, to_periods
from leitmotif.scoring import FULL_LISTEN_MS

GAP_MINUTES = 30
MS_PER_MINUTE = 60_000


def sessions(history: pd.DataFrame, gap_minutes: float = GAP_MINUTES) -> pd.DataFrame:
    """Each session in time order: `start` and `end` (UTC), `plays`, `minutes` listened, and `artist`, the one listened
    to longest.

    A new session starts after more than `gap_minutes` without music. Sessions with less than 30 seconds of music
    are left out.
    """
    music = tracks_only(history)
    music = music.assign(start=play_starts(music)).sort_values("start", kind="stable")
    music["end"] = music["start"] + pd.to_timedelta(music["ms_played"], unit="ms")
    silence = music["start"] - music["end"].cummax().shift()
    music["session"] = (silence > pd.Timedelta(minutes=gap_minutes)).cumsum()

    found = music.groupby("session").agg(
        start=("start", "min"), end=("end", "max"), plays=("ms_played", "size"), ms=("ms_played", "sum")
    )
    per_artist = music.groupby(["session", ARTIST], observed=True)["ms_played"].sum().reset_index()
    longest = per_artist.sort_values("ms_played", ascending=False, kind="stable").drop_duplicates("session")
    found["artist"] = longest.set_index("session")[ARTIST].reindex(found.index)
    found = found[found["ms"] >= FULL_LISTEN_MS].assign(minutes=lambda x: x["ms"] / MS_PER_MINUTE)
    return found[["start", "end", "plays", "minutes", "artist"]].reset_index(drop=True)


def session_lengths(found: pd.DataFrame, freq: str = "YS", min_sessions: int = 50) -> pd.DataFrame:
    """Per period of `sessions`: how many `Sessions`, their `Typical minutes` (the median), and `Long minutes`, which
    one in ten reached. Periods with fewer than `min_sessions` are empty."""
    minutes = found["minutes"].groupby(to_periods(found["start"], freq))
    table = pd.DataFrame(
        {"Sessions": minutes.size(), "Typical minutes": minutes.median(), "Long minutes": minutes.quantile(0.9)}
    ).astype({"Sessions": "Int64"})
    return every_period(table[table["Sessions"] >= min_sessions], freq)
