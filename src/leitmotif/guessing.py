"""Questions for a game: in which year did you play these songs most?"""

import pandas as pd

from leitmotif.export import ARTIST, TITLE

MIN_PLAYS = 4  # in the month: with fewer, nobody would remember
CLEAR = 2  # times as many plays in its year as in any other, so that there is one right answer


def telling_songs(plays: pd.DataFrame) -> pd.DataFrame:
    """The songs that you played at least 4 times in a `month`, in the one year they belong to, by month and most plays:
    `spotify_track_uri`, `name`, `artist` and `plays` in the month. From `discovery.song_plays`."""
    song, started = plays["spotify_track_uri"].astype("object"), plays["started"]
    per_year = plays.groupby([song, started.dt.year]).size().rename_axis(["song", "year"]).reset_index(name="plays")
    per_year = per_year.sort_values("plays", ascending=False, kind="stable")
    best = per_year.drop_duplicates("song").set_index("song")
    others = per_year[per_year.duplicated("song")].groupby("song")["plays"].max().reindex(best.index, fill_value=0)
    year_of = best.loc[best["plays"] >= CLEAR * others, "year"]

    month = started.dt.to_period("M").dt.start_time
    found = (
        plays.groupby([month.rename("month"), song])
        .agg(name=(TITLE, "first"), artist=(ARTIST, "first"), plays=("started", "size"))
        .reset_index()
    )
    found = found[(found["plays"] >= MIN_PLAYS) & (found["month"].dt.year == found["spotify_track_uri"].map(year_of))]
    ranked: pd.DataFrame = found.sort_values(["month", "plays"], ascending=[True, False], kind="stable")
    return ranked.reset_index(drop=True)
