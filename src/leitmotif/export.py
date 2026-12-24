"""Loading the Spotify Extended Streaming History export."""

import json
from pathlib import Path

import pandas as pd

from leitmotif.paths import HISTORY_DIR

COLUMN_TYPES = {
    "ts": "string",
    "platform": "string",
    "ms_played": "int64",
    "conn_country": "string",
    "ip_addr": "string",
    "master_metadata_track_name": "string",
    "master_metadata_album_artist_name": "string",
    "master_metadata_album_album_name": "string",
    "spotify_track_uri": "string",
    "episode_name": "string",
    "episode_show_name": "string",
    "spotify_episode_uri": "string",
    "audiobook_title": "string",
    "audiobook_uri": "string",
    "audiobook_chapter_uri": "string",
    "audiobook_chapter_title": "string",
    "reason_start": "category",
    "reason_end": "category",
    "shuffle": "boolean",
    "skipped": "boolean",
    "offline": "boolean",
    "offline_timestamp": "Int64",
    "incognito_mode": "boolean",
}


def history_files(history_dir: Path = HISTORY_DIR, include_video: bool = False) -> list[Path]:
    """The export's history files, in name order: audio, plus video if asked.

    Works with any file split Spotify uses (per year, or numbered ranges).
    """
    kinds = ["Audio", "Video"] if include_video else ["Audio"]
    return sorted(f for kind in kinds for f in history_dir.glob(f"Streaming_History_{kind}_*.json"))


def read_history_files(files: list[str | Path]) -> pd.DataFrame:
    """Read history files into one typed DataFrame, with a `content_type` column.

    Columns missing from older exports (e.g. audiobooks) are added as empty; unknown new columns are kept.
    """
    records = []
    for file in files:
        with open(file, encoding="utf-8") as f:
            records.extend(json.load(f))
    df = pd.DataFrame(records)
    for column in COLUMN_TYPES:
        if column not in df:
            df[column] = None
    df = df.astype(COLUMN_TYPES)
    df["ts"] = pd.to_datetime(df["ts"], utc=True)
    df["content_type"] = _content_type(df)
    return df.sort_values("ts", ignore_index=True)


def load_history(history_dir: Path = HISTORY_DIR, include_video: bool = False) -> pd.DataFrame:
    """Load the whole streaming history from an extracted export folder."""
    files = history_files(history_dir, include_video=include_video)
    if not files:
        raise FileNotFoundError(f"No Streaming_History_Audio_*.json files in {history_dir}")
    return read_history_files(files)


def tracks_only(history: pd.DataFrame) -> pd.DataFrame:
    """Only music plays: rows with a track URI."""
    return history[history["content_type"] == "track"]


def merge_releases(history: pd.DataFrame) -> pd.DataFrame:
    """Music plays with one `spotify_track_uri` per song (same title and artist, ignoring case): its most played one.

    Spotify gives the single, the album version and re-uploads different URIs; without this, a song still played
    from another release would look forgotten and its
    plays would be split.
    """
    music = tracks_only(history)
    uris = music["spotify_track_uri"].astype("object")
    keys = [  # a play without a title or artist is matched by its URI only
        music[column].str.casefold().astype("object").fillna(uris)
        for column in ("master_metadata_track_name", "master_metadata_album_artist_name")
    ]
    main = uris.groupby(keys).transform(lambda song: song.value_counts().index[0])
    return music.assign(spotify_track_uri=main.astype("string"))


def filter_by_date(history: pd.DataFrame, start: str | None, end: str | None, tz: str = "UTC") -> pd.DataFrame:
    """Rows with `start <= ts < end`, dates read in time zone `tz`. A missing bound means unbounded."""
    ts = history["ts"].dt.tz_convert(tz)
    mask = pd.Series(True, index=history.index)
    if start is not None:
        mask &= ts >= pd.Timestamp(start, tz=tz)
    if end is not None:
        mask &= ts < pd.Timestamp(end, tz=tz)
    return history.loc[mask]


def _content_type(df: pd.DataFrame) -> pd.Series:
    content = pd.Series("unknown", index=df.index, dtype="string")
    content[df["audiobook_uri"].notna()] = "audiobook"
    content[df["spotify_episode_uri"].notna()] = "episode"
    content[df["spotify_track_uri"].notna()] = "track"
    return content.astype("category")
