"""Loading the Spotify Extended Streaming History export."""

import datetime as dt
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

import pandas as pd

from leitmotif.paths import HISTORY_DIR

Date = str | dt.date  # a string can also have a time
Moment = Literal["ended", "started"]  # which time of a play a statistic goes by, see `moments`

# The export's columns that say what was played, besides `spotify_track_uri`
TITLE = "master_metadata_track_name"
ARTIST = "master_metadata_album_artist_name"
MS_PER_HOUR = 3_600_000
FULL_LISTEN_MS = 30_000  # Spotify counts a stream from here

COLUMN_TYPES = {
    "ts": "string",
    "platform": "string",
    "ms_played": "int64",
    "conn_country": "string",
    "ip_addr": "string",
    TITLE: "string",
    ARTIST: "string",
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

MAX_OFFLINE = pd.Timedelta(days=31)  # Spotify wants to go online at least every 30 days
LATE = pd.Timedelta(hours=1)
MAX_TIMESTAMP = 1e14  # in milliseconds: the year 5138; anything later is damaged, and too late for pandas


def history_files(history_dir: Path = HISTORY_DIR, include_video: bool = False) -> list[Path]:
    """The export's history files, in name order: audio, plus video if asked.

    Works with any file split Spotify uses (per year, or numbered ranges).
    """
    kinds = ["Audio", "Video"] if include_video else ["Audio"]
    return sorted(f for kind in kinds for f in history_dir.glob(f"Streaming_History_{kind}_*.json"))


def read_history_files(files: Sequence[str | Path]) -> pd.DataFrame:
    """Read history files into one typed DataFrame, with a `content_type` column.

    `ts` is when each play ended and `started` when it started (see `_play_starts`), both in UTC. The export's own time
    is kept as `logged_at`: it is the same as `ts`, except for offline plays that were logged when the device came back
    online, up to weeks later (see `_play_ends`).
    Columns missing from older exports (e.g. audiobooks) are added as empty; unknown new columns are kept.
    Raises `ValueError` if a play has no readable time or time played, saying where, or if a file has something else
    than plays in it.
    """
    records = []
    places: list[tuple[str, int]] = []
    for file in files:
        with open(file, encoding="utf-8") as f:
            plays = json.load(f)
        if not isinstance(plays, list) or not all(isinstance(one, dict) for one in plays):
            raise ValueError(f"{Path(file).name} isn't a list of plays")
        records.extend(plays)
        places.extend((Path(file).name, number) for number in range(1, len(plays) + 1))
    df = pd.DataFrame(records)
    for column in COLUMN_TYPES:
        if column not in df:
            df[column] = None
    _check_readable(df, places)
    clock = pd.to_numeric(df["offline_timestamp"], errors="coerce")
    df["offline_timestamp"] = clock.where(clock.between(0, MAX_TIMESTAMP)).round()
    df = df.astype(COLUMN_TYPES)
    df["logged_at"] = pd.to_datetime(df["ts"], utc=True)
    df["ts"] = _play_ends(df)
    df["started"] = _play_starts(df)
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


def played_uris(plays: pd.DataFrame) -> pd.Series:
    """The track that was really played, also where `songs.merge_releases` gave the song's plays one URI. For anything
    that depends on the release, such as its length."""
    return plays["played_uri" if "played_uri" in plays else "spotify_track_uri"].astype("object")


def counted(plays: pd.DataFrame) -> pd.DataFrame:
    """Only the plays that count as one, for every feature: those of at least 30 seconds."""
    return plays[plays["ms_played"] >= FULL_LISTEN_MS]


def moments(plays: pd.DataFrame, by: Moment) -> pd.Series:
    """When each play ended or started (UTC). Eras and playlists go by the end; the website goes by the start."""
    if by not in ("ended", "started"):
        raise ValueError(f"by must be 'ended' or 'started', not {by!r}")
    return plays["ts" if by == "ended" else "started"]


def filter_by_date(
    history: pd.DataFrame, start: Date | None, end: Date | None, tz: str = "UTC", by: Moment = "ended"
) -> pd.DataFrame:
    """Plays that `by` (ended or started) from `start` on and before `end`, dates read in time zone `tz`. A missing
    bound means unbounded."""
    ts = moments(history, by).dt.tz_convert(tz)
    mask = pd.Series(True, index=history.index)
    if start is not None:
        mask &= ts >= pd.Timestamp(start, tz=tz)
    if end is not None:
        mask &= ts < pd.Timestamp(end, tz=tz)
    return history.loc[mask]


def offline_starts(history: pd.DataFrame, logged_at: pd.Series) -> pd.Series:
    """When plays started by the device's clock (`offline_timestamp`, in seconds or milliseconds), in UTC.

    Empty if missing or implausible: over an hour after the play was logged, or longer before it than Spotify
    allows a device to stay offline. Newer exports also have it for online plays.
    """
    seconds = history["offline_timestamp"].astype("Float64").astype("float")
    seconds = seconds.where(seconds < 1e11, seconds / 1000)
    started = pd.to_datetime(seconds.round(), unit="s", utc=True)
    return started.where((logged_at - started).between(-LATE, MAX_OFFLINE))


def _check_readable(df: pd.DataFrame, places: list[tuple[str, int]]) -> None:
    """Raise if a play has no readable `ts` or `ms_played`: leaving it out silently would change every statistic."""
    ended = pd.to_datetime(df["ts"], utc=True, errors="coerce")
    readable = {
        "ts": ended.where(ended.dt.year.between(1, 9999)),  # as far as Python can write dates
        "ms_played": pd.to_numeric(df["ms_played"], errors="coerce"),
    }
    for column, values in readable.items():
        bad = values.isna().to_numpy().nonzero()[0]
        if len(bad):
            file, number = places[bad[0]]
            value = df[column].iloc[bad[0]]
            found = "it is missing" if pd.isna(value) else repr(value)
            more = f" (and {len(bad) - 1:,} more like it)" if len(bad) > 1 else ""
            raise ValueError(f"Entry {number:,} of {file} has no readable {column}: {found}{more}")


def _play_ends(df: pd.DataFrame) -> pd.Series:
    """`logged_at`, corrected for offline plays logged over an hour after they ended: their start plus the time played.

    Online plays are left alone: there, a gap can simply be a pause.
    """
    ended = offline_starts(df, df["logged_at"]) + pd.to_timedelta(df["ms_played"], unit="ms")
    late = df["offline"].fillna(False).astype(bool) & (df["logged_at"] - ended > LATE)
    return df["logged_at"].mask(late, ended)


def _play_starts(df: pd.DataFrame) -> pd.Series:
    """By the device's clock if known, otherwise the end minus the time played."""
    estimate = df["ts"] - pd.to_timedelta(df["ms_played"], unit="ms")
    return offline_starts(df, df["logged_at"]).fillna(estimate)


def _content_type(df: pd.DataFrame) -> pd.Series:
    content = pd.Series("unknown", index=df.index, dtype="string")
    content[df["audiobook_uri"].notna()] = "audiobook"
    content[df["spotify_episode_uri"].notna()] = "episode"
    content[df["spotify_track_uri"].notna()] = "track"
    return content.astype("category")
