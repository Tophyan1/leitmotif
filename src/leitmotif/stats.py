"""Listening statistics from the streaming history ("Better Wrapped")."""

import pandas as pd

from leitmotif.export import ARTIST, MS_PER_HOUR, TITLE, tracks_only
from leitmotif.grouping import By
from leitmotif.metadata import Artist, Track, artists_frame, tracks_frame
from leitmotif.skips import early_skips
from leitmotif.songs import merge_releases
from leitmotif.totals import totals

TRACK_KEYS = ["spotify_track_uri", TITLE, ARTIST]


def plays(history: pd.DataFrame, min_ms_played: int = 0, exclude_skipped: bool = False) -> pd.DataFrame:
    """Music plays, optionally without short plays (Spotify counts a stream from 30 000 ms) or skips
    (see `skips.early_skips`)."""
    music = tracks_only(history)
    keep = music["ms_played"] >= min_ms_played
    if exclude_skipped:
        keep &= ~early_skips(music)
    return music[keep]


def top_tracks(history: pd.DataFrame, by: By = "streams", limit: int | None = 25) -> pd.DataFrame:
    """Tracks ranked by stream count or by total time played, with both columns and hours played."""
    songs = totals(tracks_only(history), "song").rename(columns={"name": TITLE, "artist": ARTIST})
    return _ranked(songs, [TITLE, ARTIST], by, limit)


def top_artists(history: pd.DataFrame, by: By = "streams", limit: int | None = 25) -> pd.DataFrame:
    """Artists ranked by stream count or by total time played. A play counts in full for each of its artists."""
    return _ranked(totals(tracks_only(history), "artist").rename_axis(ARTIST), [], by, limit)


def skip_rates(history: pd.DataFrame, min_streams: int = 10) -> pd.DataFrame:
    """Per track: streams, skips and skip percentage, for tracks with at least `min_streams` streams.

    Sorted by number of skips, then by skip percentage. What counts as a skip: `skips.early_skips`.
    """
    rates = (
        merge_releases(history)
        .assign(skipped=early_skips)
        .groupby(TRACK_KEYS, observed=True)
        .agg(streams=("skipped", "size"), skips=("skipped", "sum"))
        .assign(skip_pct=lambda x: x["skips"] / x["streams"] * 100)
        .reset_index()
    )
    rates = rates[rates["streams"] >= min_streams]
    return rates.sort_values(["skips", "skip_pct"], ascending=False, ignore_index=True)


def end_reasons(history: pd.DataFrame) -> pd.DataFrame:
    """How plays ended (`reason_end`): count and share of all music plays."""
    counts = tracks_only(history)["reason_end"].value_counts()
    return pd.DataFrame({"plays": counts, "share_pct": counts / counts.sum() * 100}).rename_axis("reason_end")


def listening_over_time(history: pd.DataFrame, freq: str = "W") -> pd.DataFrame:
    """Streams and hours played per period (`freq` as in pandas, e.g. "W" weekly, "MS" monthly)."""
    music = tracks_only(history).set_index("ts")
    return (
        music.resample(freq)
        .agg(streams=("ms_played", "size"), hours=("ms_played", "sum"))
        .assign(hours=lambda x: x["hours"] / MS_PER_HOUR)
    )


def top_genres(
    history: pd.DataFrame,
    tracks: dict[str, Track | None],
    artists: dict[str, Artist | None],
    by: By = "streams",
    limit: int | None = 25,
) -> pd.DataFrame:
    """Genres ranked by streams or time, using the genres of every artist credited on the track.

    `tracks` and `artists` come from `metadata.get_tracks` / `get_artists`. A play counts once for every
    genre any of them has; plays without one are left out.
    """
    credited = tracks_frame(tracks).explode("artist_uris").rename(columns={"artist_uris": "artist_uri"})
    genres = artists_frame(artists)[["artist_uri", "genres"]].explode("genres").dropna(subset=["genres"])
    of_track = credited[["spotify_track_uri", "artist_uri"]].merge(genres, on="artist_uri")
    of_track = of_track.drop_duplicates(["spotify_track_uri", "genres"])
    music = tracks_only(history)[["spotify_track_uri", "ms_played"]].astype({"spotify_track_uri": "object"})
    joined = music.merge(of_track, on="spotify_track_uri").rename(columns={"genres": "genre"})
    table = joined.groupby("genre").agg(plays=("ms_played", "size"), ms_played=("ms_played", "sum"))
    return _ranked(table.assign(hours=table["ms_played"] / MS_PER_HOUR), [], by, limit)


def _ranked(table: pd.DataFrame, about: list[str], by: By, limit: int | None) -> pd.DataFrame:
    """The rows of `table` (from `totals`) most played first, with the columns `about` and the amounts."""
    if by not in ("streams", "time"):
        raise ValueError(f"by must be 'streams' or 'time', not {by!r}")
    order = ["plays", "ms_played"] if by == "streams" else ["ms_played", "plays"]
    ranked = table.sort_values(order, ascending=False, kind="stable")[[*about, "plays", "ms_played", "hours"]]
    ranked = ranked.rename(columns={"plays": "streams"}).reset_index()
    return ranked if limit is None else ranked.head(limit)
