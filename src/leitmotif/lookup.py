"""Your history with one artist or song: how much and when you played it, its best months, and the eras it was part of.

    songs = song_profiles(history, eras, weights)
    find(songs, "around the world")

A play counts from 30 seconds; only the skips look at shorter ones too.
"""

import unicodedata
from typing import Any

import numpy as np
import pandas as pd

from leitmotif.eras import Era, music_eras_only
from leitmotif.export import ARTIST, MS_PER_HOUR, TITLE, counted, filter_by_date
from leitmotif.localtime import country_zones, local_times
from leitmotif.scoring import best_windows, weights_for
from leitmotif.skips import early_skips
from leitmotif.songs import each_artist, merge_releases

BEST_DAYS = 90  # as for long obsessions
MIN_PLAYS = 5  # fewer: hardly a history, and most artists and songs are played only once or twice
TOP_SONGS = 10
PROFILE_COLUMNS = [
    "rank",
    "plays",
    "hours",
    "first",
    "last",
    "best_start",
    "best_end",
    "best_plays",
    "hours_by_year",
    "plays_by_hour",
    "era_shares",
]
_TOTALS: dict[str, Any] = {
    "plays": ("started", "size"),
    "hours": ("ms_played", "sum"),
    "first": ("started", "min"),
    "last": ("started", "max"),
}
# Letters that aren't a plain letter plus an accent, so Unicode doesn't take them apart. The page has the same list.
_PLAIN_LETTERS = str.maketrans({"ø": "o", "ł": "l", "đ": "d", "ı": "i", "æ": "ae", "œ": "oe", "ß": "ss"})  # noqa: RUF001


def artist_profiles(
    history: pd.DataFrame,
    eras: list[Era],
    weights: pd.Series | None = None,
    min_plays: int = MIN_PLAYS,
) -> pd.DataFrame:
    """One row per artist with at least `min_plays` plays, most played first. A play counts
    in full for each of its artists (ADR 0015).

    Columns: `name`; `rank` by plays, then hours; `plays` and `hours`; `first` and `last` day (UTC); the best 90 days
    (`best_start`, `best_end` and `best_plays`, its weighted plays); `hours_by_year` (year → hours); `plays_by_hour`
    (24 counts in local time, empty if no play has a known country); `era_shares` ((era, share of your listening time
    then) per era, in time order) and `songs` (the 10 most played, as (URI, title, plays)).

    `weights` are per-play weights aligned with `history` (default: 1 per play).
    """
    merged = merge_releases(history)
    by_artist = each_artist(merged.assign(weight=weights_for(merged, weights)))
    profiles = _profiles(merged, by_artist, by_artist[ARTIST], eras, min_plays)

    listened = counted(by_artist.assign(by=by_artist[ARTIST].astype("object")))
    songs = listened.groupby(["by", listened["spotify_track_uri"].astype("object")]).agg(
        title=(TITLE, "first"), plays=("started", "size"), ms=("ms_played", "sum")
    )
    songs = songs.sort_values(["plays", "ms"], ascending=False, kind="stable").reset_index()
    top = {
        artist: list(zip(group["spotify_track_uri"], group["title"], group["plays"].tolist(), strict=True))
        for artist, group in songs.groupby("by").head(TOP_SONGS).groupby("by")
    }
    profiles.insert(0, "name", profiles.index.astype("object"))
    profiles["songs"] = pd.Series(top, dtype="object").reindex(profiles.index)
    return profiles.reset_index(drop=True)


def song_profiles(
    history: pd.DataFrame,
    eras: list[Era],
    weights: pd.Series | None = None,
    min_plays: int = MIN_PLAYS,
) -> pd.DataFrame:
    """One row per song (see `songs.same_songs`) with at least `min_plays` plays, most played first.

    Columns as in `artist_profiles`, but instead of `songs` it has `spotify_track_uri`, `artist` and `skip_share`: the
    share of all its plays, short ones included, that you skipped (see `skips.early_skips`).
    """
    merged = merge_releases(history)
    uris = merged["spotify_track_uri"].astype("object")
    weighted = merged.assign(weight=weights_for(merged, weights))
    profiles = _profiles(merged, weighted, uris, eras, min_plays)
    about = merged.groupby(uris).agg(name=(TITLE, "first"), artist=(ARTIST, "first"), artists=("artists", "first"))
    about = about.reindex(profiles.index)
    skipped = early_skips(merged).groupby(uris).mean()  # by the length of the release played
    profiles = about.join(profiles).assign(skip_share=skipped.reindex(profiles.index))
    return profiles.rename_axis("spotify_track_uri").reset_index()


def song_table(plays: pd.DataFrame) -> pd.DataFrame:
    """Every song in `plays` (songs already merged), most played first: `spotify_track_uri`, `name`, `artist`, all
    `artists`, `plays`, `hours`, and the `first` and `last` play."""
    listened = counted(plays)
    by_song = listened.groupby(listened["spotify_track_uri"].astype("object"))
    table: pd.DataFrame = by_song.agg(
        name=(TITLE, "first"), artist=(ARTIST, "first"), artists=("artists", "first"), **_TOTALS
    )
    table = table.assign(hours=table["hours"] / MS_PER_HOUR)
    return table.sort_values(["plays", "hours"], ascending=False, kind="stable").reset_index()


def artist_table(plays: pd.DataFrame) -> pd.DataFrame:
    """Every artist in `plays`, most time first: columns as in `song_table`, but with the number of `songs`."""
    listened = counted(each_artist(plays))
    by_artist = listened.groupby(listened[ARTIST].astype("object").rename("name"), sort=False)
    table: pd.DataFrame = by_artist.agg(songs=("spotify_track_uri", "nunique"), **_TOTALS)
    table = table.assign(hours=table["hours"] / MS_PER_HOUR)
    return table.sort_values(["hours", "plays"], ascending=False, kind="stable").reset_index()


def plays_over_time(plays: pd.DataFrame, column: str, starts: pd.DatetimeIndex) -> dict[str, list[int]]:
    """For each song or artist (the values of `column`) its plays from each of `starts` to the next one, or to the end.
    Those before the first don't count."""
    listened = counted(each_artist(plays) if column == ARTIST else plays)
    began = listened["started"].dt.tz_localize(None).dt.as_unit("ns")  # some have fractions of a second
    place = starts.as_unit("ns").searchsorted(began, side="right") - 1
    known = listened[column].notna().to_numpy() & (place >= 0)
    codes, items = pd.factorize(listened[column].astype("object")[known])
    table = np.zeros((len(items), len(starts)), dtype=int)
    np.add.at(table, (codes, place[known]), 1)
    return dict(zip(items, table.tolist(), strict=True))


def find(profiles: pd.DataFrame, text: str) -> pd.DataFrame:
    """The artists or songs of `profiles` with every word of `text` in their name (or the song's artists), ignoring case
    and accents. Names that start with `text` come first, then the most played."""
    names = profiles["name"].fillna("").map(plain)
    searched = names
    if "artists" in profiles:
        searched = names + " " + profiles["artists"].map(" ".join).map(plain)
    wanted = plain(text).strip()
    found = pd.Series(bool(wanted), index=profiles.index)
    for word in wanted.split():
        found &= searched.str.contains(word, regex=False)
    starts = names[found].str.startswith(wanted)
    return profiles.loc[starts.sort_values(ascending=False, kind="stable").index].reset_index(drop=True)


def plain(text: str) -> str:
    """`text` in lower case and without accents, to compare names."""
    letters = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in letters if not unicodedata.combining(c)).translate(_PLAIN_LETTERS)


def milestones(plays: pd.DataFrame) -> list[tuple[int, pd.Timestamp, int]]:
    """When a song reached 10, 50, 100, 200, 300 ... plays: the number, when, and the full days since its first play.

    `plays` are those of the song.
    """
    times = counted(plays)["started"].sort_values(ignore_index=True)
    numbers = [10, 50, *range(100, len(times) + 1, 100)]
    return [(n, times[n - 1], (times[n - 1] - times[0]).days) for n in numbers if n <= len(times)]


def _profiles(
    music: pd.DataFrame, rows: pd.DataFrame, item: pd.Series, eras: list[Era], min_plays: int
) -> pd.DataFrame:
    """What artists and songs have in common, by `item`: the artist or song of each of the `rows`: the plays in
    `music` with their `weight`, and for artists a row for each of them."""
    rows = rows.assign(item=item.astype("object"))
    plays = counted(rows)  # in this order: an empty table would take over all of `item`
    totals = plays.groupby("item").agg(
        plays=("started", "size"), ms=("ms_played", "sum"), first=("started", "min"), last=("started", "max")
    )
    totals = totals.sort_values(["plays", "ms"], ascending=False, kind="stable")
    place = pd.Series(range(1, len(totals) + 1), index=totals.index)
    totals["rank"] = place.groupby([totals["plays"], totals["ms"]]).transform("min")  # equals share a rank
    totals = totals[totals["plays"] >= min_plays]
    if totals.empty:
        return pd.DataFrame(columns=PROFILE_COLUMNS, index=totals.index)

    weighted = rows.assign(spotify_track_uri=rows["item"])
    best = best_windows(weighted[rows["item"].isin(totals.index)], BEST_DAYS, by="started").reindex(totals.index)
    last_day = music["started"].max().floor("D")

    kept = plays[plays["item"].isin(totals.index)]
    hours = kept["ms_played"] / MS_PER_HOUR
    by_year = hours.groupby([kept["item"], kept["started"].dt.year]).sum()
    years: dict[str, dict[int, float]] = {name: {} for name in totals.index}
    amounts: list[Any] = list(by_year.items())
    for (name, year), amount in amounts:
        years[name][int(year)] = float(amount)

    return pd.DataFrame(
        {
            "rank": totals["rank"],
            "plays": totals["plays"],
            "hours": totals["ms"] / MS_PER_HOUR,
            "first": totals["first"].dt.floor("D"),
            "last": totals["last"].dt.floor("D"),
            "best_start": best["start"],
            "best_end": (best["start"] + pd.Timedelta(days=BEST_DAYS - 1)).clip(upper=last_day),
            "best_plays": best["burst"],
            "hours_by_year": pd.Series(years),
            "plays_by_hour": _plays_by_hour(music, kept, totals.index),
            "era_shares": _era_shares(counted(music), plays, eras, totals.index),
        },
        index=totals.index,
    )[PROFILE_COLUMNS]


def _plays_by_hour(music: pd.DataFrame, kept: pd.DataFrame, items: pd.Index) -> pd.Series:
    if not music["conn_country"].isin(country_zones().keys()).any():
        return pd.Series([[] for _ in items], index=items)
    hour = local_times(music)["local"].dt.hour.loc[kept.index]  # an index that repeats
    table = kept.groupby(["item", hour.to_numpy()]).size().unstack(fill_value=0)
    table = table.reindex(index=items, columns=range(24), fill_value=0)
    return pd.Series(table.to_numpy().tolist(), index=items)


def _era_shares(music: pd.DataFrame, plays: pd.DataFrame, eras: list[Era], items: pd.Index) -> pd.Series:
    shares: list[list[tuple[str, float]]] = [[] for _ in items]
    for era in sorted(music_eras_only(eras), key=lambda e: e.start):
        inside = filter_by_date(plays, era.start, era.end, by="started")
        total = filter_by_date(music, era.start, era.end, by="started")["ms_played"].sum()
        share = inside.groupby("item")["ms_played"].sum().reindex(items, fill_value=0) / (total or 1)
        for row, value in zip(shares, share, strict=True):
            row.append((era.name, float(value)))
    return pd.Series(shares, index=items)
