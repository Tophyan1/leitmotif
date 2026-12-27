"""Listening statistics from the streaming history ("Better Wrapped")."""

from typing import Literal

import pandas as pd

from leitmotif.export import tracks_only
from leitmotif.metadata import artists_frame, tracks_frame
from leitmotif.skips import early_skips
from leitmotif.songs import merge_releases

TRACK_KEYS = ["spotify_track_uri", "master_metadata_track_name", "master_metadata_album_artist_name"]
ARTIST_KEY = "master_metadata_album_artist_name"


def plays(history: pd.DataFrame, min_ms_played: int = 0, exclude_skipped: bool = False) -> pd.DataFrame:
    """Music plays, optionally without short plays (Spotify counts a stream from 30 000 ms) or skips
    (see `skips.early_skips`)."""
    music = tracks_only(history)
    keep = music["ms_played"] >= min_ms_played
    if exclude_skipped:
        keep &= ~early_skips(music)
    return music[keep]


def top_tracks(
    history: pd.DataFrame, by: Literal["streams", "time"] = "streams", limit: int | None = 25
) -> pd.DataFrame:
    """Tracks ranked by stream count or by total time played, with both columns and hours played."""
    return _ranked(merge_releases(history), TRACK_KEYS, by, limit)


def top_artists(
    history: pd.DataFrame, by: Literal["streams", "time"] = "streams", limit: int | None = 25
) -> pd.DataFrame:
    """Artists ranked by stream count or by total time played."""
    return _ranked(history, [ARTIST_KEY], by, limit)


def skip_rates(history: pd.DataFrame, min_streams: int = 10) -> pd.DataFrame:
    """Per track: streams, skips and skip percentage, for tracks with at least `min_streams` streams.

    Sorted by number of skips, then by skip percentage. What counts as a skip: `skips.early_skips`.
    """
    rates = (
        merge_releases(history)
        .assign(skipped=early_skips(tracks_only(history)))  # by the length of the release played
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
        .assign(hours=lambda x: x["hours"] / 3_600_000)
    )


def top_genres(
    history: pd.DataFrame,
    tracks: dict[str, dict | None],
    artists: dict[str, dict | None],
    by: Literal["streams", "time"] = "streams",
    limit: int | None = 25,
) -> pd.DataFrame:
    """Genres ranked by streams or time, using the genres of each track's first credited artist.

    `tracks` and `artists` come from `metadata.get_tracks` / `get_artists`. A play counts once for every
    genre of that artist; plays whose artist has no genres are left out.
    """
    first_artist = tracks_frame(tracks).assign(artist_uri=lambda x: x["artist_uris"].str[0])
    genres = artists_frame(artists)[["artist_uri", "genres"]].explode("genres").dropna(subset=["genres"])
    music = tracks_only(history)[["spotify_track_uri", "ms_played"]].astype({"spotify_track_uri": "object"})
    joined = music.merge(first_artist[["spotify_track_uri", "artist_uri"]], on="spotify_track_uri").merge(
        genres, on="artist_uri"
    )
    return _ranked(joined.rename(columns={"genres": "genre"}), ["genre"], by, limit, music_only=False)


def _ranked(
    history: pd.DataFrame, keys: list[str], by: str, limit: int | None, music_only: bool = True
) -> pd.DataFrame:
    if by not in ("streams", "time"):
        raise ValueError(f"by must be 'streams' or 'time', not {by!r}")
    data = tracks_only(history) if music_only else history
    ranked = (
        data.groupby(keys, observed=True)
        .agg(streams=("ms_played", "size"), ms_played=("ms_played", "sum"))
        .assign(hours=lambda x: x["ms_played"] / 3_600_000)
        .sort_values(["streams", "ms_played"] if by == "streams" else ["ms_played", "streams"], ascending=False)
        .reset_index()
    )
    return ranked if limit is None else ranked.head(limit)
