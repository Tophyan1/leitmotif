"""Track and artist metadata from the Spotify Web API, cached on disk.

Cache files are JSON objects mapping URI to the API's object (or null when Spotify doesn't know the URI),
so each URI is fetched only once.
"""

import json
import re
from collections.abc import Callable, Iterable
from functools import lru_cache
from pathlib import Path
from typing import Any, NotRequired, TypedDict

import pandas as pd
import spotipy

from leitmotif.files import write_text
from leitmotif.paths import CACHE_DIR

TRACK_COLUMNS = [
    "spotify_track_uri",
    "name",
    "duration_ms",
    "explicit",
    "popularity",
    "album",
    "release_date",
    "artist_uris",
]
ARTIST_COLUMNS = ["artist_uri", "name", "genres", "popularity", "followers"]
_REISSUE = re.compile(
    r"\b(re-?master(ed)?|re-?issued?|greatest hits|best of|anniversary|deluxe|expanded|(special|legacy) edition)\b",
    re.IGNORECASE,
)
BATCH_SIZE = 50  # API maximum for /tracks and /artists


# The parts of the API's objects that are used here. Fields marked `NotRequired` can be missing, or null.
class TrackArtist(TypedDict):
    uri: str
    name: str


class Album(TypedDict):
    name: str
    id: NotRequired[str | None]
    images: NotRequired[list[dict[str, Any]] | None]
    release_date: NotRequired[str | None]
    album_type: NotRequired[str | None]


class Track(TypedDict):
    name: str
    duration_ms: int
    explicit: bool
    album: Album
    artists: list[TrackArtist]
    popularity: NotRequired[int | None]
    external_ids: NotRequired[dict[str, str] | None]


class Artist(TypedDict):
    name: str
    genres: NotRequired[list[str]]
    popularity: NotRequired[int | None]
    followers: NotRequired[dict[str, Any] | None]
    images: NotRequired[list[dict[str, Any]] | None]


def get_tracks(sp: spotipy.Spotify, uris: Iterable[str], cache_dir: Path | None = None) -> dict[str, Track | None]:
    """Track objects for the given URIs, fetching only those not cached yet."""
    return _cached_fetch(uris, _cache_file("tracks", cache_dir), lambda batch: sp.tracks(batch)["tracks"], "tracks")


def get_artists(sp: spotipy.Spotify, uris: Iterable[str], cache_dir: Path | None = None) -> dict[str, Artist | None]:
    """Artist objects for the given URIs, fetching only those not cached yet."""
    return _cached_fetch(uris, _cache_file("artists", cache_dir), lambda batch: sp.artists(batch)["artists"], "artists")


def cached_tracks(cache_dir: Path | None = None) -> dict[str, Track | None]:
    """The track objects in the cache; fetches nothing."""
    return _read_cache(_cache_file("tracks", cache_dir))


def cached_artists(cache_dir: Path | None = None) -> dict[str, Artist | None]:
    """The artist objects in the cache; fetches nothing."""
    return _read_cache(_cache_file("artists", cache_dir))


def cached_recordings(cache_dir: Path | None = None) -> pd.DataFrame:
    """`duration_ms`, `isrc` (the recording's code), `release_date` and `artists` (all names) per URI, of the tracks in
    the cache; fetches nothing. A date with only a year or month is the first day of it, and `date_unit` says so ("day",
    "month" or "year"); a missing or invalid one is empty. `reissue`: remasters, compilations and the like, as far as
    they are labelled; the song itself may be older."""
    cache_file = _cache_file("tracks", cache_dir)
    return _recordings(cache_file, cache_file.stat().st_mtime_ns if cache_file.exists() else None)


@lru_cache(maxsize=1)
def _recordings(cache_file: Path, modified: int | None) -> pd.DataFrame:
    rows = {
        uri: (
            track["duration_ms"],
            (track.get("external_ids") or {}).get("isrc"),
            (track.get("album") or {}).get("release_date"),
            tuple(artist["name"] for artist in track.get("artists") or []),
            _is_reissue(track),
        )
        for uri, track in _read_cache(cache_file).items()
        if track
    }
    frame = pd.DataFrame.from_dict(
        rows, orient="index", columns=["duration_ms", "isrc", "release_date", "artists", "reissue"]
    )
    units = frame["release_date"].str.len().map({4: "year", 7: "month", 10: "day"})
    released = pd.to_datetime(frame["release_date"], format="ISO8601", errors="coerce")
    return frame.astype({"duration_ms": "float", "isrc": "object"}).assign(
        release_date=released.where(released.dt.year >= 1000),  # Spotify has "0000" for some
        date_unit=units,
    )


def _is_reissue(track: Track) -> bool:
    album = track.get("album") or {}
    names = f"{track.get('name') or ''}\n{album.get('name') or ''}"
    return album.get("album_type") == "compilation" or _REISSUE.search(names) is not None


def artist_uris(tracks: dict[str, Track | None]) -> list[str]:
    """Unique URIs of every artist credited on the given tracks."""
    return sorted({artist["uri"] for track in tracks.values() if track for artist in track["artists"]})


def tracks_frame(tracks: dict[str, Track | None]) -> pd.DataFrame:
    """One row per track: the fields useful for analysis."""
    rows = [
        {
            "spotify_track_uri": uri,
            "name": t["name"],
            "duration_ms": t["duration_ms"],
            "explicit": t["explicit"],
            "popularity": t.get("popularity"),
            "album": t["album"]["name"],
            "release_date": t["album"].get("release_date"),
            "artist_uris": [a["uri"] for a in t["artists"]],
        }
        for uri, t in tracks.items()
        if t
    ]
    return pd.DataFrame(rows, columns=TRACK_COLUMNS)


def artists_frame(artists: dict[str, Artist | None]) -> pd.DataFrame:
    """One row per artist: name, genres, popularity and followers."""
    rows = [
        {
            "artist_uri": uri,
            "name": a["name"],
            "genres": a.get("genres", []),
            "popularity": a.get("popularity"),
            "followers": (a.get("followers") or {}).get("total"),
        }
        for uri, a in artists.items()
        if a
    ]
    return pd.DataFrame(rows, columns=ARTIST_COLUMNS)


def _cached_fetch[T](
    uris: Iterable[str], cache_file: Path, fetch: Callable[[list[str]], list[T | None]], label: str
) -> dict[str, T | None]:
    wanted = list(dict.fromkeys(u for u in uris if isinstance(u, str) and u))
    cache: dict[str, T | None] = _read_cache(cache_file)
    missing = [u for u in wanted if u not in cache]
    batches = [missing[i : i + BATCH_SIZE] for i in range(0, len(missing), BATCH_SIZE)]
    if batches:
        print(f"{label}: fetching {len(missing)} not in cache ({len(batches)} requests)")
    try:
        for batch in batches:
            cache.update(zip(batch, fetch(batch), strict=True))
    finally:
        if batches:
            write_text(cache_file, json.dumps(cache, ensure_ascii=False))
    return {u: cache[u] for u in wanted if u in cache}


def cache_folder(cache_dir: Path | None = None) -> Path:
    """`cache_dir`, or else the usual one."""
    return cache_dir or CACHE_DIR  # looked up here, not as a parameter's default, so tests can point it elsewhere


def _cache_file(name: str, cache_dir: Path | None) -> Path:
    return cache_folder(cache_dir) / f"{name}.json"


def _read_cache(cache_file: Path) -> dict[str, Any]:
    if not cache_file.exists():
        return {}
    with open(cache_file, encoding="utf-8") as f:
        cache: dict[str, Any] = json.load(f)
    return cache
