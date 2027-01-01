"""Building registered playlists: creating one of a kind, and rebuilding them in place from the current data.

How each kind is built: see `kinds`. Which playlists there are: see `registry`.
"""

from collections import Counter
from dataclasses import replace
from pathlib import Path

import pandas as pd
import spotipy

from leitmotif.playlists.kinds import KINDS
from leitmotif.playlists.registry import (
    REGISTRY_FILE,
    RegisteredPlaylist,
    current_entry,
    find_registered,
    load_registry,
    register,
    save_registry,
)
from leitmotif.playlists.releases import not_playable, playable_releases
from leitmotif.playlists.writing import PlaylistDiff, StoppedPartway, create_playlist, update_playlist
from leitmotif.scoring import listening_weights
from leitmotif.songs import merge_releases


class NotRegistered(StoppedPartway):
    """A playlist was made on Spotify but couldn't be saved in the registry; the message has its address."""


def playlist_tracks_for(
    entry: RegisteredPlaylist, history: pd.DataFrame, weights: pd.Series | None = None
) -> list[str]:
    """The tracks a registered playlist should have now, built the way its `kind` says. For several playlists, pass
    `songs.merge_releases(history)`, so the songs aren't merged again for each."""
    if entry.kind not in KINDS:
        raise NotImplementedError(f"No builder for playlists of kind {entry.kind!r} (playlist {entry.name!r})")
    uris: list[str] = KINDS[entry.kind].ranking(entry, history, weights)["spotify_track_uri"].tolist()
    return uris


def with_its_songs(
    entry: RegisteredPlaylist, history: pd.DataFrame, weights: pd.Series | None = None
) -> RegisteredPlaylist:
    """`entry` with the songs dealt for it, if it is of a kind that keeps those."""
    if entry.songs or entry.kind not in KINDS or not KINDS[entry.kind].pool:
        return entry
    return replace(entry, songs=tuple(playlist_tracks_for(entry, history, weights)))


def with_playable_songs(
    sp: spotipy.Spotify, entry: RegisteredPlaylist, history: pd.DataFrame, weights: pd.Series | None = None
) -> RegisteredPlaylist:
    """`entry` leaving out what Spotify can't play in your country, if it is of a kind that does so. Starts from all
    songs, so one that came back has its place again, and asks for each only once."""
    if entry.kind not in KINDS or not KINDS[entry.kind].only_playable:
        return entry
    entry, asked = replace(entry, left_out=()), set[str]()
    while new := [uri for uri in playlist_tracks_for(entry, history, weights) if uri not in asked]:
        asked.update(new)
        entry = replace(entry, left_out=(*entry.left_out, *not_playable(sp, new, history)))
    return entry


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
    songs: tuple[str, ...] = (),
    left_out: tuple[str, ...] = (),
) -> RegisteredPlaylist | None:
    """Create a playlist of the given `kind` and register it, so `refresh_playlists` keeps it current.

    Raises if one with the same kind and source is registered already (refresh that one instead). With `dry_run`
    (the default) nothing is created or registered. `require_private` is passed to `writing.create_playlist`.
    `tracks` are its tracks if you have them already, from `playlist_tracks_for` and `playable_releases`; without them
    they are worked out. `songs` are those dealt for it and `left_out` those Spotify can't play, which the registry then
    keeps. Returns its entry in the
    registry. Raises `NotRegistered` if the playlist was made but the registry can't be saved; the playlist stays, and
    trying again would make a second one.
    """
    entries = load_registry(path)
    if registered := find_registered(entries, kind, source):
        raise ValueError(f"Already registered as {registered.name!r} ({registered.id}); use refresh_playlists")
    entry = current_entry(RegisteredPlaylist(name, "", kind, source, songs=songs, left_out=left_out))
    if tracks is None:
        if weights is None:
            weights = listening_weights(sp, history)
        entry = with_playable_songs(sp, with_its_songs(entry, history, weights), history, weights)
        tracks = playable_releases(sp, playlist_tracks_for(entry, history, weights), history)
    new = create_playlist(sp, tracks, name, description, dry_run=dry_run, require_private=require_private)
    if new is None:
        return None
    made = replace(entry, id=new.id)
    try:
        save_registry(register(entries, made), path)
    except Exception as error:  # whatever it is, you have to know that there is a playlist
        raise NotRegistered(
            f"{name!r} exists on Spotify now ({new.url}), but it isn't registered, as {path.name} couldn't be saved. "
            f"Trying again would make a second playlist, so delete this one in the Spotify app first. "
            f"What went wrong: {error}"
        ) from error
    return made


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
    current name and dates, and which songs Spotify can't play.
    """
    registered = load_registry(path)
    if names is not None and (missing := set(names) - {e.name for e in registered}):
        raise KeyError(f"Not in the registry: {sorted(missing)}")
    entries = [current_entry(e) for e in registered if names is None or e.name in names]
    if weights is None and entries:
        weights = listening_weights(sp, history)
    plays = merge_releases(history) if entries else history
    entries = [with_playable_songs(sp, e, plays, weights) for e in entries]
    rebuilt = []
    for e in entries:
        uris = playable_releases(sp, playlist_tracks_for(e, plays, weights), history)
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
