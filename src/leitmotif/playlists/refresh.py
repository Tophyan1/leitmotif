"""Building registered playlists: creating one of a kind, and rebuilding them in place from the current data.

A new kind of playlist gets its builder in `playlist_tracks_for`. Which playlists there are: see `registry`.
"""

from collections import Counter
from dataclasses import replace
from pathlib import Path

import pandas as pd
import spotipy

from leitmotif.era_ranking import era_ranking
from leitmotif.eras import load_eras
from leitmotif.playlists.evergreens import evergreen_ranking
from leitmotif.playlists.long_obsessions import long_obsessions
from leitmotif.playlists.rediscover import rediscover_ranking
from leitmotif.playlists.registry import (
    REGISTRY_FILE,
    RegisteredPlaylist,
    current_entry,
    current_era,
    find_registered,
    load_registry,
    register,
    save_registry,
)
from leitmotif.playlists.releases import playable_releases
from leitmotif.playlists.seasonal import SEASONS, seasonal_ranking
from leitmotif.playlists.writing import PlaylistDiff, StoppedPartway, create_playlist, update_playlist
from leitmotif.scoring import listening_weights
from leitmotif.songs import merge_releases


class NotRegistered(StoppedPartway):
    """A playlist was made on Spotify but couldn't be saved in the registry; the message has its address."""


def playlist_tracks_for(
    entry: RegisteredPlaylist,
    history: pd.DataFrame,
    weights: pd.Series | None = None,
    merged: pd.DataFrame | None = None,
) -> list[str]:
    """The tracks a registered playlist should have now, built the way its `kind` says. `merged` is only used for eras
    (see `era_ranking.era_ranking`)."""
    if entry.kind == "seasonal":
        if entry.source not in SEASONS:
            raise KeyError(f"No season {entry.source!r} in seasonal.SEASONS (playlist {entry.name!r})")
        return seasonal_ranking(history, SEASONS[entry.source], weights)["spotify_track_uri"].tolist()
    if entry.kind == "obsessions":
        return long_obsessions(history, weights)["spotify_track_uri"].tolist()
    if entry.kind == "rediscover":
        return rediscover_ranking(history, load_eras(entry.eras_file), weights)["spotify_track_uri"].tolist()
    if entry.kind == "evergreens":
        return evergreen_ranking(history, load_eras(entry.eras_file), weights)["spotify_track_uri"].tolist()
    if entry.kind == "era":
        era = current_era(entry)
        return era_ranking(history, era, 100, "score", weights, merged=merged)["spotify_track_uri"].tolist()
    raise NotImplementedError(f"No builder for playlists of kind {entry.kind!r} (playlist {entry.name!r})")


def create_registered_playlist(
    sp: spotipy.Spotify,
    history: pd.DataFrame,
    name: str,
    kind: str,
    source: str = "",
    description: str = "",
    weights: pd.Series | None = None,
    path: Path = REGISTRY_FILE,
    dry_run: bool = True,
    require_private: bool = True,
    tracks: list[str] | None = None,
) -> str | None:
    """Create a playlist of the given `kind` and register it, so `refresh_playlists` keeps it current.

    Raises if one with the same kind and source is registered already (refresh that one instead). With `dry_run`
    (the default) nothing is created or registered. `require_private` is passed to `writing.create_playlist`.
    `tracks` are its tracks if you have them already, from `playlist_tracks_for` and `playable_releases`; without them
    they are worked out. Returns the playlist URL. Raises `NotRegistered` if the playlist was made but the registry
    can't be saved; the playlist stays, and trying again would make a second one.
    """
    entries = load_registry(path)
    if registered := find_registered(entries, kind, source):
        raise ValueError(f"Already registered as {registered.name!r} ({registered.id}); use refresh_playlists")
    entry = current_entry(RegisteredPlaylist(name, "", kind, source))
    if tracks is None:
        if weights is None:
            weights = listening_weights(sp, history)
        tracks = playable_releases(sp, playlist_tracks_for(entry, history, weights), history)
    url = create_playlist(sp, tracks, name, description, dry_run=dry_run, require_private=require_private)
    if url is not None:
        playlist_id = url.rsplit("/", 1)[-1].partition("?")[0]
        try:
            save_registry(register(entries, replace(entry, id=playlist_id)), path)
        except Exception as error:  # whatever it is, you have to know that there is a playlist
            raise NotRegistered(
                f"{name!r} exists on Spotify now ({url}), but it isn't registered, as {path.name} couldn't be saved. "
                f"Trying again would make a second playlist, so delete this one in the Spotify app first. "
                f"What went wrong: {error}"
            ) from error
    return url


def refresh_playlists(
    sp: spotipy.Spotify,
    history: pd.DataFrame,
    names: list[str] | None = None,
    weights: pd.Series | None = None,
    path: Path = REGISTRY_FILE,
    dry_run: bool = True,
) -> dict[str, PlaylistDiff]:
    """Rebuild registered playlists in place from the current data; `names` limits which (default: all).

    Returns playlist name -> `writing.PlaylistDiff`; playlists with the same name have their id added to it.
    With `dry_run` (the default) nothing changes on Spotify. All track lists are built before the first playlist is
    changed, so one that can't be built leaves every playlist alone. If Spotify can't be reached partway, the ones
    after that aren't updated either; running it again finishes the job.
    Without `weights`, plays are weighted by `scoring.listening_weights`.

    A playlist whose era was renamed keeps its own name. Unless it is a dry run, the registry takes over the era's
    current name and dates.
    """
    registered = load_registry(path)
    if names is not None and (missing := set(names) - {e.name for e in registered}):
        raise KeyError(f"Not in the registry: {sorted(missing)}")
    entries = [current_entry(e) for e in registered if names is None or e.name in names]
    if weights is None and entries:
        weights = listening_weights(sp, history)
    merged = merge_releases(history) if any(e.kind == "era" for e in entries) else None
    rebuilt = []
    for e in entries:
        uris = playable_releases(sp, playlist_tracks_for(e, history, weights, merged), history)
        if not uris:
            raise ValueError(f"No tracks for playlist {e.name!r}")
        rebuilt.append((e, uris))
    if not dry_run:
        current = {e.id: e for e in entries}
        updated = [current.get(e.id, e) for e in registered]
        if updated != registered:
            save_registry(updated, path)
    uses = Counter(e.name for e in entries)
    return {
        e.name if uses[e.name] == 1 else f"{e.name} ({e.id})": update_playlist(
            sp, e.id, uris, dry_run=dry_run, name=e.name
        )
        for e, uris in rebuilt
    }
