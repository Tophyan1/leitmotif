"""Which genres you listen to, from the genres Spotify gives artists.

A play counts once for every genre that any of its artists has, so shares don't add up to 1. Shares are of the time with
artists whose genre is known, so that periods with more unknown artists compare fairly. Only plays of at least 30
seconds count.
"""

import pandas as pd

from leitmotif.export import ARTIST, MS_PER_HOUR, counted
from leitmotif.grouping import period_starts
from leitmotif.metadata import Artist, cached_artists, cached_tracks
from leitmotif.pictures import artist_uris
from leitmotif.songs import each_artist, merge_releases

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
    heard = _heard(plays)
    table = pd.DataFrame({"ms": _time(heard, genres).groupby("genre")["ms_played"].sum()})
    by_artist = each_artist(heard).groupby(ARTIST, sort=False)["ms_played"].sum()
    names: dict[str, list[str]] = {}
    for artist in by_artist.sort_values(ascending=False, kind="stable").index.astype(str):
        for genre in genres.get(artist, []):
            names.setdefault(genre, []).append(artist)
    known = heard.loc[_known(heard, genres), "ms_played"].sum()
    table = table.assign(
        hours=table["ms"] / MS_PER_HOUR, share=table["ms"] / known, artists=pd.Series(names, dtype="object")
    )
    return table.drop(columns="ms").sort_values("hours", ascending=False, kind="stable").reset_index()


def alike(plays: pd.DataFrame, genres: Genres) -> dict[str, list[str]]:
    """The genres with those that are nearly the same listening, which share at least `SAME_LISTENING` of the time with
    either: the biggest of each group → the others. Both most time first."""
    heard = _heard(plays)
    time = heard.groupby(heard["spotify_track_uri"].astype("object"))["ms_played"].sum().to_dict()
    per_song = _time(heard, genres).drop_duplicates(["spotify_track_uri", "genre"])
    songs_of = {str(genre): set(songs) for genre, songs in per_song.groupby("genre")["spotify_track_uri"]}
    found: dict[str, tuple[int, set[str], list[str]]] = {}  # time, songs and the others
    totals = {genre: sum(time[uri] for uri in songs) for genre, songs in songs_of.items()}
    for genre in sorted(totals, key=totals.__getitem__, reverse=True):
        songs, total = songs_of[genre], totals[genre]
        for bigger, others, also in found.values():
            if total < SAME_LISTENING * bigger:
                continue  # too small to share enough
            shared, either = (sum(time[uri] for uri in uris) for uris in (songs & others, songs | others))
            if shared >= SAME_LISTENING * either:
                also.append(genre)
                break
        else:
            found[genre] = (total, songs, [])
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
    return float(heard.loc[_known(heard, genres), "ms_played"].sum() / total) if total else None


def genre_years(plays: pd.DataFrame, genres: Genres, top: int = 3, min_plays: int = 50) -> pd.DataFrame:
    """The share of each genre (rows) in each year (columns, the first day), for those among the `top` of any year.
    Of genres that are `alike` over all these plays, only the biggest counts.

    In the order of the year they were biggest in. Years with fewer than `min_plays` plays of a known genre are left
    out.
    """
    heard = _heard(plays)
    heard = heard[_known(heard, genres)]
    year = period_starts(heard, "YS")
    enough = year.map(year.value_counts()) >= min_plays
    total = heard["ms_played"][enough].groupby(year[enough]).sum()
    time = _time(heard, genres).join(year)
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
    return counted(merge_releases(plays))


def _genres_of(heard: pd.DataFrame, genres: Genres) -> pd.Series:
    """The genres of each play: all those of its artists."""
    of = {
        names: list(dict.fromkeys(g for name in names for g in genres.get(name, []))) for names in set(heard["artists"])
    }
    return heard["artists"].map(of)


def _known(heard: pd.DataFrame, genres: Genres) -> pd.Series:
    """Whether any artist of the play has a genre."""
    return _genres_of(heard, genres).map(bool).astype(bool)


def _time(heard: pd.DataFrame, genres: Genres) -> pd.DataFrame:
    """A row per play and genre."""
    rows = pd.DataFrame(
        {"spotify_track_uri": heard["spotify_track_uri"].astype("object"), "ms_played": heard["ms_played"]}
    )
    return rows.assign(genre=_genres_of(heard, genres)).explode("genre").dropna(subset=["genre"])
