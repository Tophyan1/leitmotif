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

MAX_OFFLINE = pd.Timedelta(days=31)  # Spotify wants to go online at least every 30 days
LATE = pd.Timedelta(hours=1)


def history_files(history_dir: Path = HISTORY_DIR, include_video: bool = False) -> list[Path]:
    """The export's history files, in name order: audio, plus video if asked.

    Works with any file split Spotify uses (per year, or numbered ranges).
    """
    kinds = ["Audio", "Video"] if include_video else ["Audio"]
    return sorted(f for kind in kinds for f in history_dir.glob(f"Streaming_History_{kind}_*.json"))


def read_history_files(files: list[str | Path]) -> pd.DataFrame:
    """Read history files into one typed DataFrame, with a `content_type` column.

    `ts` is when each play ended. The export's own time is kept as `logged_at`: it is the same, except for offline
    plays that were logged when the device came back online, up to weeks later (see `_play_ends`).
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
    df["logged_at"] = pd.to_datetime(df["ts"], utc=True)
    df["ts"] = _play_ends(df)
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


# Words that mark "Title - Something" or "Title (Something)" as a version of Title rather than another song.
_VERSION = (
    r"(?:re-?)?(?:mix|master)(?:e[ds])?|edit|version|extended|radio|sped[ -]?up|speed[ -]?up|slowed|nightcore|live|"
    r"acoustic|instrumental|karaoke|bootleg|rework|vip|feat\.?|ft\.?|featuring"
)
_VERSION_SUFFIX = rf"\s*(?:\s[-–]\s.*\b(?:{_VERSION})(?!\w).*|[(\[][^)\]]*\b(?:{_VERSION})(?!\w)[^)\]]*[)\]]\s*)$"


def song_titles(titles: pd.Series) -> pd.Series:
    """Titles in lower case without version suffixes: "Song (feat. X) - Y Remix" becomes "song"."""
    short = titles.str.casefold()
    for _ in range(3):  # suffixes can be stacked
        short = short.str.replace(_VERSION_SUFFIX, "", regex=True)
    return short.where(short.str.strip() != "", titles.str.casefold())


def merge_releases(history: pd.DataFrame, versions: bool = False) -> pd.DataFrame:
    """Music plays with one `spotify_track_uri` per song (same title and artist, ignoring case): its most played one.

    Spotify gives the single, the album version and re-uploads different URIs; without this, a song still played
    from another release would look forgotten and its plays would be split. With `versions`, an artist's remixes,
    edits and live versions of a song count as that song too (see `song_titles`), under the title of the most
    played one.
    """
    music = tracks_only(history)
    uris = music["spotify_track_uri"].astype("object")
    title = music["master_metadata_track_name"]
    keys = [  # a play without a title or artist is matched by its URI only
        (song_titles(title) if versions else title.str.casefold()).astype("object").fillna(uris),
        music["master_metadata_album_artist_name"].str.casefold().astype("object").fillna(uris),
    ]
    main = uris.groupby(keys).transform(lambda song: song.value_counts().index[0])
    merged = music.assign(spotify_track_uri=main.astype("string"))
    if versions:
        names = title.groupby(uris).first()
        merged["master_metadata_track_name"] = main.map(names).astype("string")
    return merged


def filter_by_date(history: pd.DataFrame, start: str | None, end: str | None, tz: str = "UTC") -> pd.DataFrame:
    """Rows with `start <= ts < end`, dates read in time zone `tz`. A missing bound means unbounded."""
    ts = history["ts"].dt.tz_convert(tz)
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


def _play_ends(df: pd.DataFrame) -> pd.Series:
    """`logged_at`, corrected for offline plays logged over an hour after they ended: their start plus the time played.

    Online plays are left alone: there, a gap can simply be a pause.
    """
    ended = offline_starts(df, df["logged_at"]) + pd.to_timedelta(df["ms_played"], unit="ms")
    late = df["offline"].fillna(False).astype(bool) & (df["logged_at"] - ended > LATE)
    return df["logged_at"].mask(late, ended)


def _content_type(df: pd.DataFrame) -> pd.Series:
    content = pd.Series("unknown", index=df.index, dtype="string")
    content[df["audiobook_uri"].notna()] = "audiobook"
    content[df["spotify_episode_uri"].notna()] = "episode"
    content[df["spotify_track_uri"].notna()] = "track"
    return content.astype("category")
