"""Playlists built from listening history, e.g. one playlist per era of your life."""

import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import spotipy

from leitmotif.export import tracks_only
from leitmotif.paths import DATA_DIR

ERAS_FILE = DATA_DIR / "eras.json"
ADD_BATCH_SIZE = 100  # API maximum for adding items to a playlist
PLAYLIST_SCOPE = "playlist-modify-public playlist-modify-private"


@dataclass(frozen=True)
class Era:
    """A named period. `start` is included, `end` is excluded, so consecutive eras share a boundary date."""

    name: str
    start: str
    end: str
    note: str = ""


def load_eras(path: Path = ERAS_FILE) -> list[Era]:
    """Eras from a JSON list of {"name", "start", "end", optional "note"} objects (see eras.example.json)."""
    with open(path, encoding="utf-8") as f:
        return [Era(**era) for era in json.load(f)]


def filter_by_date(history: pd.DataFrame, start: str | None, end: str | None, tz: str = "UTC") -> pd.DataFrame:
    """Rows with `start <= ts < end`, dates read in time zone `tz`. A missing bound means unbounded."""
    ts = history["ts"].dt.tz_convert(tz)
    mask = pd.Series(True, index=history.index)
    if start is not None:
        mask &= ts >= pd.Timestamp(start, tz=tz)
    if end is not None:
        mask &= ts < pd.Timestamp(end, tz=tz)
    return history.loc[mask]


def top_tracks(history: pd.DataFrame, limit: int | None = 100) -> pd.DataFrame:
    """Most streamed tracks, one row each: URI, name, artist, album, streams and total time played.

    Ranked by stream count, ties broken by time played.
    """
    ranked = (
        tracks_only(history)
        .groupby("spotify_track_uri", observed=True)
        .agg(
            name=("master_metadata_track_name", "first"),
            artist=("master_metadata_album_artist_name", "first"),
            album=("master_metadata_album_album_name", "first"),
            streams=("ts", "size"),
            ms_played=("ms_played", "sum"),
        )
        .sort_values(["streams", "ms_played"], ascending=False)
        .reset_index()
    )
    return ranked if limit is None else ranked.head(limit)


def create_playlist(
    sp: spotipy.Spotify,
    track_uris: list[str],
    name: str,
    description: str = "",
    public: bool = False,
    dry_run: bool = True,
) -> str | None:
    """Create a playlist in the logged-in user's account with the tracks in the given order.

    With `dry_run` (the default) nothing is created; returns the playlist URL otherwise.
    """
    if not track_uris:
        raise ValueError(f"No tracks for playlist {name!r}")
    if dry_run:
        print(f"[dry run] would create {name!r} with {len(track_uris)} tracks")
        return None
    playlist = sp.current_user_playlist_create(name, public=public, description=description)
    for i in range(0, len(track_uris), ADD_BATCH_SIZE):
        sp.playlist_add_items(playlist["id"], track_uris[i : i + ADD_BATCH_SIZE])
    url = playlist["external_urls"]["spotify"]
    print(f"Created {name!r} with {len(track_uris)} tracks: {url}")
    return url


def era_top_tracks(history: pd.DataFrame, eras: list[Era], limit: int | None = 100) -> dict[str, pd.DataFrame]:
    """Top tracks per era, keyed by era name: the preview of what `create_era_playlists` would add."""
    return {era.name: top_tracks(filter_by_date(history, era.start, era.end), limit) for era in eras}


def create_era_playlists(
    sp: spotipy.Spotify,
    history: pd.DataFrame,
    eras: list[Era],
    limit: int = 100,
    public: bool = False,
    dry_run: bool = True,
) -> dict[str, str | None]:
    """One playlist per era with its top tracks, described by dates and stream count. Returns name -> URL."""
    urls = {}
    for era in eras:
        streams = filter_by_date(history, era.start, era.end)
        description = f"Start date: {era.start} | End date: {era.end} | Streams: {len(streams)}"
        uris = top_tracks(streams, limit)["spotify_track_uri"].tolist()
        urls[era.name] = create_playlist(sp, uris, era.name, description, public=public, dry_run=dry_run)
    return urls
