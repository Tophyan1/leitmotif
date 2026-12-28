"""Artists' profile pictures from Spotify, made small and kept in `data/cache/artist-pictures/`."""

import base64
import io
from pathlib import Path
from typing import Any

import pandas as pd
import requests
import spotipy
from PIL import Image
from spotipy.oauth2 import SpotifyOauthError

from leitmotif.client import RateLimited
from leitmotif.export import ARTIST, tracks_only
from leitmotif.files import write_bytes
from leitmotif.lookup import MIN_PLAYS
from leitmotif.metadata import Artist, cache_folder, cached_tracks, get_artists
from leitmotif.scoring import FULL_LISTEN_MS

SIZE = 160  # pixels: twice the size shown, for sharp screens. Spotify's own are up to 3 times as large in bytes
QUALITY = 70
TIMEOUT_S = 20


def artist_pictures(
    sp: spotipy.Spotify, history: pd.DataFrame, min_plays: int = MIN_PLAYS, cache_dir: Path | None = None
) -> dict[str, str]:
    """Artist name → their picture as a `data:` address, for artists with at least `min_plays` plays of 30 seconds.

    Each picture is downloaded once. Artists without one are left out, and so are those Spotify can't be reached for:
    pictures are an extra, so no problem with them raises.
    """
    uris = artist_uris(history, min_plays)
    if not uris:
        return {}
    folder = cache_folder(cache_dir) / "artist-pictures"
    files = {name: folder / f"{uri.rsplit(':', 1)[-1]}.webp" for name, uri in uris.items()}
    missing = [name for name, file in files.items() if not file.exists()]
    if missing:
        try:
            artists = get_artists(sp, [uris[name] for name in missing], cache_dir)
            _download({files[name]: url for name in missing if (url := _address(artists.get(uris[name])))})
        except (RateLimited, SpotifyOauthError, spotipy.SpotifyException, requests.RequestException) as problem:
            print(f"Not all artist pictures could be downloaded, going on without: {problem}")
    return {
        name: "data:image/webp;base64," + base64.b64encode(file.read_bytes()).decode()
        for name, file in files.items()
        if file.exists()
    }


def artist_uris(history: pd.DataFrame, min_plays: int = MIN_PLAYS, cache_dir: Path | None = None) -> dict[str, str]:
    """Name → Spotify URI of the artists with at least `min_plays` plays of 30 seconds, most played first.

    The export only has names. The URI is that of the artist credited under this name on their tracks in the metadata
    cache; if several artists share the name, the one you played most.
    """
    music = tracks_only(history)
    music = music[music["ms_played"] >= FULL_LISTEN_MS]
    counts = music[ARTIST].value_counts()
    plays = music.groupby([music[ARTIST].astype("object"), music["spotify_track_uri"].astype("object")]).size()
    tracks = cached_tracks(cache_dir)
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


def _address(artist: Artist | None) -> str | None:
    """Where the smallest picture that is large enough is, or else the largest one."""
    images = (artist.get("images") if artist else None) or []
    by_width = sorted((image.get("width") or 0, str(image["url"])) for image in images)
    large_enough = [url for width, url in by_width if width >= SIZE]
    return large_enough[0] if large_enough else by_width[-1][1] if by_width else None


def _download(wanted: dict[Path, str]) -> None:
    if wanted:
        print(f"artist pictures: downloading {len(wanted)}")
    with requests.Session() as session:
        for file, url in wanted.items():
            response = session.get(url, timeout=TIMEOUT_S)  # no connection: no use trying the others
            if not response.ok:
                continue  # replaced or removed since the artist was looked up
            try:
                write_bytes(file, _small(response.content))
            except (OSError, Image.DecompressionBombError):  # Pillow can't read it
                continue


def _small(picture: bytes) -> bytes:
    with Image.open(io.BytesIO(picture)) as image:
        small = image.convert("RGB")
    small.thumbnail((SIZE, SIZE))
    out = io.BytesIO()
    small.save(out, "WEBP", quality=QUALITY)
    return out.getvalue()
