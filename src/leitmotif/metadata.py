"""Track and artist metadata from the Spotify Web API, cached on disk.

Cache files are JSON objects mapping URI to the API's object (or null when Spotify doesn't know the URI),
so each URI is fetched only once.
"""

import json
from collections.abc import Callable, Iterable
from functools import lru_cache
from pathlib import Path

import pandas as pd
import spotipy

from leitmotif.paths import CACHE_DIR

BATCH_SIZE = 50  # API maximum for /tracks and /artists


def get_tracks(sp: spotipy.Spotify, uris: Iterable[str], cache_dir: Path | None = None) -> dict[str, dict | None]:
    """Track objects for the given URIs, fetching only those not cached yet."""
    return _cached_fetch(uris, _cache_file("tracks", cache_dir), lambda batch: sp.tracks(batch)["tracks"], "tracks")


def get_artists(sp: spotipy.Spotify, uris: Iterable[str], cache_dir: Path | None = None) -> dict[str, dict | None]:
    """Artist objects for the given URIs, fetching only those not cached yet."""
    return _cached_fetch(uris, _cache_file("artists", cache_dir), lambda batch: sp.artists(batch)["artists"], "artists")


def cached_recordings(cache_dir: Path | None = None) -> pd.DataFrame:
    """`duration_ms`, `isrc` (the recording's code) and `release_date` per URI, of the tracks in the cache; fetches
    nothing. A date with only a year or month is the first day of it; a missing or invalid one is empty."""
    cache_file = _cache_file("tracks", cache_dir)
    return _recordings(cache_file, cache_file.stat().st_mtime_ns if cache_file.exists() else None)


@lru_cache(maxsize=1)
def _recordings(cache_file: Path, modified: int | None) -> pd.DataFrame:
    rows = {
        uri: (
            track["duration_ms"],
            (track.get("external_ids") or {}).get("isrc"),
            (track.get("album") or {}).get("release_date"),
        )
        for uri, track in _read_cache(cache_file).items()
        if track
    }
    frame = pd.DataFrame.from_dict(rows, orient="index", columns=["duration_ms", "isrc", "release_date"])
    released = pd.to_datetime(frame["release_date"], format="ISO8601", errors="coerce")
    return frame.astype({"duration_ms": "float", "isrc": "object"}).assign(
        release_date=released.where(released.dt.year >= 1000)  # Spotify has "0000" for some
    )


def artist_uris(tracks: dict[str, dict | None]) -> list[str]:
    """Unique URIs of every artist credited on the given tracks."""
    return sorted({artist["uri"] for track in tracks.values() if track for artist in track["artists"]})


def tracks_frame(tracks: dict[str, dict | None]) -> pd.DataFrame:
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
    return pd.DataFrame(rows)


def artists_frame(artists: dict[str, dict | None]) -> pd.DataFrame:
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
    return pd.DataFrame(rows)


def _cached_fetch(
    uris: Iterable[str], cache_file: Path, fetch: Callable[[list[str]], list[dict | None]], label: str
) -> dict[str, dict | None]:
    wanted = list(dict.fromkeys(u for u in uris if isinstance(u, str) and u))
    cache = _read_cache(cache_file)
    missing = [u for u in wanted if u not in cache]
    batches = [missing[i : i + BATCH_SIZE] for i in range(0, len(missing), BATCH_SIZE)]
    if batches:
        print(f"{label}: fetching {len(missing)} not in cache ({len(batches)} requests)")
    try:
        for batch in batches:
            cache.update(zip(batch, fetch(batch)))
    finally:
        if batches:
            _write_cache(cache_file, cache)
    return {u: cache[u] for u in wanted if u in cache}


def _cache_file(name: str, cache_dir: Path | None) -> Path:
    # CACHE_DIR is looked up here, not as a parameter's default, so tests can point it elsewhere
    return (cache_dir or CACHE_DIR) / f"{name}.json"


def _read_cache(cache_file: Path) -> dict[str, dict | None]:
    if not cache_file.exists():
        return {}
    with open(cache_file, encoding="utf-8") as f:
        return json.load(f)


def _write_cache(cache_file: Path, cache: dict[str, dict | None]) -> None:
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    tmp = cache_file.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False)
    tmp.replace(cache_file)
