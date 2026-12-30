"""Swapping tracks Spotify can't play in your country for another release of the same song."""

import pandas as pd
import spotipy

from leitmotif.export import tracks_only
from leitmotif.metadata import BATCH_SIZE
from leitmotif.songs import as_played, played_tracks, same_songs


def playable_releases(sp: spotipy.Spotify, uris: list[str], history: pd.DataFrame) -> list[str]:
    """`uris` with each track Spotify can't play in your country replaced by the most played release of the same song
    that it can. Songs without one keep their track, as it may come back. `sp` must be logged in."""
    unavailable = [uri for uri, playable in _playable(sp, uris).items() if not playable]
    if not unavailable:
        return uris
    tracks = played_tracks(tracks_only(as_played(history))).sort_values("plays", ascending=False, kind="stable")
    song = same_songs(tracks)
    others = {
        uri: [u for u in tracks.index[song.reindex(tracks.index) == song[uri]] if u not in uris]
        for uri in unavailable
        if uri in song.index
    }
    playable = _playable(sp, [u for group in others.values() for u in group])
    swaps = {uri: next((u for u in group if playable[u]), uri) for uri, group in others.items()}
    return list(dict.fromkeys(swaps.get(uri, uri) for uri in uris))


def _playable(sp: spotipy.Spotify, uris: list[str]) -> dict[str, bool]:
    found: dict[str, bool] = {}
    for i in range(0, len(uris), BATCH_SIZE):
        batch = uris[i : i + BATCH_SIZE]
        tracks = sp.tracks(batch, market="from_token")["tracks"]
        found |= {uri: bool(t) and t.get("is_playable") is not False for uri, t in zip(batch, tracks, strict=True)}
    return found
