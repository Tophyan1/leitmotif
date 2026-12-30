"""Which genres you listen to, from the genres Spotify gives artists.

A play counts for every genre of its artist, so shares don't add up to 1. Shares are of the time with artists whose
genre is known, so that periods with more unknown artists compare fairly. Only plays of at least 30 seconds count.
"""

from typing import Any

import pandas as pd

from leitmotif.export import ARTIST, MS_PER_HOUR, counted
from leitmotif.grouping import period_starts
from leitmotif.metadata import Artist, cached_artists, cached_tracks
from leitmotif.pictures import artist_uris

Genres = dict[str, list[str]]  # artist name → genres
SAME_LISTENING = 0.8  # at 0.7, genres that differ are taken together too


def artist_genres(uris: dict[str, str], artists: dict[str, Artist | None]) -> Genres:
    """The genres of each artist that has any. `uris` (by name) are from `pictures.artist_uris`, `artists` from the
    metadata cache."""
    found = {name: artist.get("genres") for name, uri in uris.items() if (artist := artists.get(uri))}
    return {name: genres for name, genres in found.items() if genres}


def known_genres(history: pd.DataFrame) -> Genres:
    """The genres of every artist in `history` that the metadata cache has; fetches nothing."""
    return artist_genres(artist_uris(history, min_plays=1, tracks=cached_tracks()), cached_artists())


def top_genres(plays: pd.DataFrame, genres: Genres) -> pd.DataFrame:
    """Every genre with its `hours`, `share` and `artists` (names, most time first), most time first."""
    time = _time(plays, genres)
    by_artist = time.groupby(["genre", "artist"])["ms_played"].sum().sort_values(ascending=False, kind="stable")
    table = by_artist.reset_index().groupby("genre").agg(ms=("ms_played", "sum"), artists=("artist", list))
    known = _heard(plays)[lambda x: x["artist"].isin(genres.keys())]["ms_played"].sum()
    table = table.assign(hours=table["ms"] / MS_PER_HOUR, share=table["ms"] / known).drop(columns="ms")
    return table.sort_values("hours", ascending=False, kind="stable").reset_index()


def alike(plays: pd.DataFrame, genres: Genres) -> dict[str, list[str]]:
    """The genres with those that are nearly the same listening, which share at least `SAME_LISTENING` of the time with
    either: the biggest of each group → the others. Both most time first."""
    heard = _heard(plays)
    time = heard.groupby("artist")["ms_played"].sum().to_dict()
    found: dict[str, tuple[int, set[str], list[str]]] = {}  # time, artists and the others
    rows: list[Any] = list(top_genres(plays, genres).itertuples())
    for row in rows:
        artists = set(row.artists)
        total = sum(time[name] for name in artists)
        for bigger, others, also in found.values():
            if total < SAME_LISTENING * bigger:
                continue  # too small to share enough
            shared, either = (sum(time[name] for name in names) for names in (artists & others, artists | others))
            if shared >= SAME_LISTENING * either:
                also.append(row.genre)
                break
        else:
            found[row.genre] = (total, artists, [])
    return {genre: also for genre, (_, _, also) in found.items()}


def distinct_genres(plays: pd.DataFrame, genres: Genres, top: int) -> pd.DataFrame:
    """The `top_genres`, but with one row for those that are `alike`, whose names are in `also`."""
    groups = alike(plays, genres)
    table = top_genres(plays, genres)
    table = table[table["genre"].isin(groups.keys())].head(top)
    return table.assign(also=table["genre"].map(groups)).reset_index(drop=True)


def known_share(plays: pd.DataFrame, genres: Genres) -> float | None:
    """The share of the listening time with artists whose genre is known; None without plays."""
    heard = _heard(plays)
    total = heard["ms_played"].sum()
    return float(heard.loc[heard["artist"].isin(genres.keys()), "ms_played"].sum() / total) if total else None


def genre_years(plays: pd.DataFrame, genres: Genres, top: int = 3, min_plays: int = 50) -> pd.DataFrame:
    """The share of each genre (rows) in each year (columns, the first day), for those among the `top` of any year.
    Of genres that are `alike` over all these plays, only the biggest counts.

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
    shares = shares[shares.index.isin(alike(plays, genres).keys())]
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
