"""Reading your playlists from Spotify: which ones you have and what is in them.

A playlist entry's song is its "item"; "track" is the deprecated name.
"""

from collections.abc import Iterator
from typing import Any

import pandas as pd
import spotipy

ITEM_COLUMNS = ["position", "spotify_track_uri", "name", "artist", "playable", "duration_ms", "isrc"]


def own_playlists(sp: spotipy.Spotify) -> dict[str, list[str]]:
    """The logged-in user's own playlists: name -> ids (names can repeat). Private ones need the
    `playlist-read-private` scope (in `writing.PLAYLIST_SCOPE`)."""
    me = sp.current_user()["id"]
    found: dict[str, list[str]] = {}
    for playlist in _entries(sp, sp.current_user_playlists(limit=50)):
        if playlist and playlist["owner"]["id"] == me:
            found.setdefault(playlist["name"], []).append(playlist["id"])
    return found


def playlist_track_uris(sp: spotipy.Spotify, playlist_id: str) -> list[str]:
    """The track URIs of a playlist, in order (episodes and removed tracks left out)."""
    page = sp.playlist_items(playlist_id, fields="items(item(uri,type)),next", additional_types=("track",))
    return [entry["item"]["uri"] for entry in _entries(sp, page) if (entry.get("item") or {}).get("uri")]


def playlist_items(sp: spotipy.Spotify, playlist_id: str, only_tracks: bool = True) -> pd.DataFrame:
    """A playlist's tracks in order: `position` (from 1), `spotify_track_uri`, `name`, `artist` and `playable`, in the
    country of the logged-in account. Entries without a track are left out, and episodes and local files too unless
    `only_tracks` is False; an episode's artist is then its show.

    When Spotify plays another release instead of an unavailable one, the URI is still the one in the playlist.
    """
    page = sp.playlist_items(playlist_id, limit=50, market="from_token", additional_types=("track", "episode"))
    rows = []
    for position, entry in enumerate(_entries(sp, page), start=1):
        track = entry.get("item")
        if not track or not track.get("uri"):
            continue
        if only_tracks and (track.get("type") != "track" or entry.get("is_local")):
            continue
        artists = track.get("artists") or [track.get("show") or {}]
        rows.append(
            {
                "position": position,
                "spotify_track_uri": (track.get("linked_from") or track)["uri"],
                "name": track["name"],
                "artist": artists[0].get("name") or "",
                "playable": track.get("is_playable") is not False,
                "duration_ms": track.get("duration_ms"),
                "isrc": (track.get("external_ids") or {}).get("isrc"),
            }
        )
    return pd.DataFrame(rows, columns=ITEM_COLUMNS)


def _entries(sp: spotipy.Spotify, page: dict[str, Any] | None) -> Iterator[Any]:
    """The entries of a paged answer, from the first page on."""
    while page:
        yield from page["items"]
        page = sp.next(page) if page.get("next") else None
