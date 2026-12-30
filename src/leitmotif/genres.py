"""Which genres you listen to, from the genres Spotify gives artists.

A play counts for every genre of its artist, so shares don't add up to 1. Shares are of the time with artists whose
genre is known, so that periods with more unknown artists compare fairly. Only plays of at least 30 seconds count.
"""

from typing import Any

import pandas as pd

from leitmotif.export import ARTIST, MS_PER_HOUR, counted
from leitmotif.grouping import period_starts
from leitmotif.metadata import Artist

Genres = dict[str, list[str]]  # artist name → genres
SAME_LISTENING = 0.8  # at 0.7, genres that differ are taken together too


def artist_genres(uris: dict[str, str], artists: dict[str, Artist | None]) -> Genres:
    """The genres of each artist that has any. `uris` (by name) are from `pictures.artist_uris`, `artists` from the
    metadata cache."""
    found = {name: artist.get("genres") for name, uri in uris.items() if (artist := artists.get(uri))}
    return {name: genres for name, genres in found.items() if genres}


def top_genres(plays: pd.DataFrame, genres: Genres) -> pd.DataFrame:
    """Every genre with its `hours`, `share` and `artists` (names, most time first), most time first."""
    time = _time(plays, genres)
    by_artist = time.groupby(["genre", "artist"])["ms_played"].sum().sort_values(ascending=False, kind="stable")
    table = by_artist.reset_index().groupby("genre").agg(ms=("ms_played", "sum"), artists=("artist", list))
    known = _heard(plays)[lambda x: x["artist"].isin(genres.keys())]["ms_played"].sum()
    table = table.assign(hours=table["ms"] / MS_PER_HOUR, share=table["ms"] / known).drop(columns="ms")
    return table.sort_values("hours", ascending=False, kind="stable").reset_index()


def distinct_genres(plays: pd.DataFrame, genres: Genres, top: int) -> pd.DataFrame:
    """The `top_genres`, but those with nearly the same listening are in one row, under the biggest; `also` names the
    others. Nearly the same: they share at least `SAME_LISTENING` of the time with either."""
    table = top_genres(plays, genres)
    heard = _heard(plays)
    time = heard.groupby("artist")["ms_played"].sum().to_dict()
    kept: dict[int, tuple[set[str], list[str]]] = {}  # row → its artists, and the genres it stands for
    rows: list[Any] = list(table[["genre", "artists"]].itertuples())
    for row in rows:
        artists = set(row.artists)
        for others, also in kept.values():
            shared, either = (sum(time[name] for name in names) for names in (artists & others, artists | others))
            if shared >= SAME_LISTENING * either:
                also.append(row.genre)
                break
        else:
            if len(kept) < top:
                kept[row.Index] = (artists, [])
    also_of = pd.Series({row: also for row, (_, also) in kept.items()}, dtype="object")
    return table.loc[list(kept)].assign(also=also_of).reset_index(drop=True)


def known_share(plays: pd.DataFrame, genres: Genres) -> float | None:
    """The share of the listening time with artists whose genre is known; None without plays."""
    heard = _heard(plays)
    total = heard["ms_played"].sum()
    return float(heard.loc[heard["artist"].isin(genres.keys()), "ms_played"].sum() / total) if total else None


def genre_years(plays: pd.DataFrame, genres: Genres, top: int = 3, min_plays: int = 50) -> pd.DataFrame:
    """The share of each genre (rows) in each year (columns, the first day), for those among the `top` of any year.

    In the order of the year they were biggest in. Years with fewer than `min_plays` plays of a known genre are left
    out.
    """
    heard = _heard(plays)
    heard = heard[heard["artist"].isin(genres.keys())]
    year = period_starts(plays, "YS").reindex(heard.index)
    enough = year.map(year.value_counts()) >= min_plays
    total = heard["ms_played"][enough].groupby(year[enough]).sum()
    time = _time(plays, genres).join(year)
    time = time[time["period"].isin(total.index)]
    shares = time.groupby(["genre", "period"])["ms_played"].sum().unstack(fill_value=0).div(total, axis=1)
    if shares.empty:
        return shares
    biggest = {genre for start in shares for genre in shares[start].nlargest(top).index if shares[start][genre] > 0}
    shown = shares[shares.index.isin(biggest)]
    order = pd.DataFrame({"year": shown.idxmax(axis=1), "share": -shown.max(axis=1)}).sort_values(["year", "share"])
    return shown.loc[order.index]


def _heard(plays: pd.DataFrame) -> pd.DataFrame:
    heard = counted(plays)
    return pd.DataFrame({"artist": heard[ARTIST].astype("object"), "ms_played": heard["ms_played"]})


def _time(plays: pd.DataFrame, genres: Genres) -> pd.DataFrame:
    """A row per play and genre of its artist."""
    heard = _heard(plays)
    return heard.assign(genre=heard["artist"].map(genres)).explode("genre").dropna(subset=["genre"])
