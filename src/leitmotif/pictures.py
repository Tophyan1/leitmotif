"""Album covers and artists' profile pictures from Spotify, made small and kept in `data/cache/`."""

import io
from pathlib import Path
from typing import Any

import pandas as pd
import requests
from PIL import Image

from leitmotif.export import ARTIST, tracks_only
from leitmotif.files import write_bytes
from leitmotif.lookup import MIN_PLAYS
from leitmotif.metadata import Track, cached_tracks
from leitmotif.scoring import FULL_LISTEN_MS

QUALITY = 70  # Spotify's own are up to 3 times as large in bytes
TIMEOUT_S = 20


def saved_picture(url: str, file: Path, size: int) -> Path | None:
    """`file`, after downloading the picture at `url` to it, at most `size` pixels wide and high, if it isn't there yet.
    None if that fails."""
    if not file.exists():
        try:
            _download({file: url}, size)
        except requests.RequestException:
            return None
    return file if file.exists() else None


def picture_address(images: list[dict[str, Any]] | None, size: int) -> str | None:
    """Where the smallest of Spotify's `images` that is at least `size` pixels wide is, or else the largest one."""
    by_width = sorted((image.get("width") or 0, str(image["url"])) for image in images or [])
    large_enough = [url for width, url in by_width if width >= size]
    return large_enough[0] if large_enough else by_width[-1][1] if by_width else None


def artist_uris(
    history: pd.DataFrame,
    min_plays: int = MIN_PLAYS,
    cache_dir: Path | None = None,
    tracks: dict[str, Track | None] | None = None,
) -> dict[str, str]:
    """Name → Spotify URI of the artists with at least `min_plays` plays of 30 seconds, most played first.

    The export only has names. The URI is that of the artist credited under this name on their tracks in the metadata
    cache (`tracks`, if already read); if several artists share the name, the one you played most.
    """
    music = tracks_only(history)
    music = music[music["ms_played"] >= FULL_LISTEN_MS]
    counts = music[ARTIST].value_counts()
    plays = music.groupby([music[ARTIST].astype("object"), music["spotify_track_uri"].astype("object")]).size()
    tracks = cached_tracks(cache_dir) if tracks is None else tracks
    credited: dict[str, dict[str, int]] = {}
    rows: list[Any] = list(plays.items())
    for (name, track_uri), n in rows:
        track = tracks.get(track_uri)
        for artist in track["artists"] if track else []:
            if artist["name"].casefold() == name.casefold():
                votes = credited.setdefault(name, {})
                votes[artist["uri"]] = votes.get(artist["uri"], 0) + n
    return {
        name: max(credited[name], key=credited[name].__getitem__)
        for name in counts.index[counts >= min_plays]
        if name in credited
    }


def _download(wanted: dict[Path, str], size: int) -> None:
    with requests.Session() as session:
        for file, url in wanted.items():
            response = session.get(url, timeout=TIMEOUT_S)  # no connection: no use trying the others
            if not response.ok:
                continue  # replaced or removed since the artist was looked up
            try:
                write_bytes(file, _small(response.content, size))
            except (OSError, Image.DecompressionBombError):  # Pillow can't read it
                continue


def _small(picture: bytes, size: int) -> bytes:
    with Image.open(io.BytesIO(picture)) as image:
        small = image.convert("RGB")
    small.thumbnail((size, size))
    out = io.BytesIO()
    small.save(out, "WEBP", quality=QUALITY)
    return out.getvalue()
