"""Which Spotify playlist was made for what, so playlists are rebuilt in place instead of created again.

The registry lives in git-ignored `data/playlists.toml`, one `[[playlist]]` table per playlist:

- `name`: the playlist's name when registered (Spotify's copy may be renamed in the app; `id` is what counts);
- `id`: the Spotify playlist id;
- `kind`: what builds it, e.g. "era" (one era of an eras file), "rediscover", "evergreens", "obsessions";
- `source`: for "era", the eras file (relative to `data/`) and the era's name, as "detected-eras.toml#Era 01 · …";
  for "rediscover" and "evergreens", the eras file; for "seasonal", a name in `seasonal.SEASONS`;
  "obsessions" has none;
- `start`, `end`: for "era", the era's dates when last looked up. They find the era again after it is renamed in the
  eras file; `source` then follows at the next refresh.

Updating a registered playlist keeps its URL and its visibility, so a playlist made private in the app stays
private (the API can't set that, see `writing.create_playlist`).
"""

import datetime as dt
import tomllib
from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path

import pandas as pd
import spotipy

from leitmotif import tomlio
from leitmotif.era_ranking import era_ranking
from leitmotif.eras import as_date, load_eras, music_eras_only
from leitmotif.paths import DATA_DIR
from leitmotif.playlists.evergreens import evergreen_ranking
from leitmotif.playlists.long_obsessions import long_obsessions
from leitmotif.playlists.rediscover import rediscover_ranking
from leitmotif.playlists.releases import playable_releases
from leitmotif.playlists.seasonal import SEASONS, seasonal_ranking
from leitmotif.playlists.writing import PlaylistDiff, create_playlist, update_playlist
from leitmotif.scoring import listening_weights
from leitmotif.songs import merge_releases

REGISTRY_FILE = DATA_DIR / "playlists.toml"


@dataclass(frozen=True)
class RegisteredPlaylist:
    name: str
    id: str
    kind: str
    source: str = ""
    start: dt.date | None = None
    end: dt.date | None = None


def load_registry(path: Path = REGISTRY_FILE) -> list[RegisteredPlaylist]:
    """The registered playlists, or none if the file doesn't exist yet."""
    if not path.exists():
        return []
    with open(path, "rb") as f:
        rows = tomllib.load(f).get("playlist", [])
    return [
        RegisteredPlaylist(
            name=r["name"],
            id=r["id"],
            kind=r["kind"],
            source=r.get("source", ""),
            start=as_date(r["start"]) if "start" in r else None,
            end=as_date(r["end"]) if "end" in r else None,
        )
        for r in rows
    ]


def save_registry(entries: list[RegisteredPlaylist], path: Path = REGISTRY_FILE) -> None:
    rows = [
        {"name": e.name, "id": e.id, "kind": e.kind}
        | ({"source": e.source} if e.source else {})
        | {key: day for key, day in (("start", e.start), ("end", e.end)) if day}
        for e in entries
    ]
    tomlio.write(
        path, {"playlist": rows}, header="Playlists made by leitmotif (see leitmotif/playlists/registry.py)."
    )


def register(entries: list[RegisteredPlaylist], entry: RegisteredPlaylist) -> list[RegisteredPlaylist]:
    """`entries` with `entry` added, replacing an entry with the same id or the same kind and source."""
    same = [
        i
        for i, e in enumerate(entries)
        if e.id == entry.id or (entry.source and (e.kind, e.source) == (entry.kind, entry.source))
    ]
    if not same:
        return [*entries, entry]
    entries = list(entries)
    entries[same[0]] = entry
    return [e for i, e in enumerate(entries) if i not in same[1:]]


def era_source(eras_file: Path, era_name: str) -> str:
    """The `source` of an era playlist: the eras file relative to `data/` (or as given) and the era's name."""
    try:
        file = eras_file.relative_to(DATA_DIR).as_posix()
    except ValueError:
        file = eras_file.as_posix()
    return f"{file}#{era_name}"


def _source_file(source: str) -> Path:
    file = Path(source.partition("#")[0])
    return file if file.is_absolute() else DATA_DIR / file


def current_entry(entry: RegisteredPlaylist) -> RegisteredPlaylist:
    """`entry` with its era's current name and dates; other kinds are returned as they are.

    The era is found by name or, if that is gone from the eras file, by the dates it had when last looked up. Raises
    if neither is there.
    """
    if entry.kind != "era":
        return entry
    file, _, name = entry.source.partition("#")
    eras = load_eras(_source_file(entry.source))
    era = next((e for e in eras if e.name == name), None)
    if era is None:
        era = next((e for e in eras if (e.start, e.end) == (entry.start, entry.end)), None)
    if era is None:
        raise KeyError(f"Era {name!r} is no longer in {_source_file(entry.source)} (playlist {entry.name!r})")
    return replace(entry, source=f"{file}#{era.name}", start=era.start, end=era.end)


def find_registered(entries: list[RegisteredPlaylist], kind: str, source: str) -> RegisteredPlaylist | None:
    """The entry for `kind` and `source`, also if its era has been renamed since."""
    for entry in entries:
        if (entry.kind, entry.source) == (kind, source):
            return entry
    if kind != "era":
        return None
    file, _, name = source.partition("#")
    eras = {era.name: era for era in load_eras(_source_file(source))}
    if name not in eras:
        return None
    dates = (eras[name].start, eras[name].end)
    for entry in entries:
        entry_file, _, entry_name = entry.source.partition("#")
        if (entry.kind, entry_file) == (kind, file) and entry_name not in eras and (entry.start, entry.end) == dates:
            return entry
    return None


def own_playlists(sp: spotipy.Spotify) -> dict[str, list[str]]:
    """The logged-in user's own playlists: name -> ids (names can repeat). Private ones need the
    `playlist-read-private` scope (in `writing.PLAYLIST_SCOPE`)."""
    me = sp.current_user()["id"]
    found: dict[str, list[str]] = {}
    page = sp.current_user_playlists(limit=50)
    while page:
        for playlist in page["items"]:
            if playlist and playlist["owner"]["id"] == me:
                found.setdefault(playlist["name"], []).append(playlist["id"])
        page = sp.next(page) if page.get("next") else None
    return found


def register_era_playlists(
    sp: spotipy.Spotify, eras_file: Path, path: Path = REGISTRY_FILE, dry_run: bool = True
) -> dict[str, str]:
    """Find the playlists already made for the eras in `eras_file` (by exact name) and register them.

    Returns era name -> what happened: "registered <id>", "already registered", "not found" or
    "several playlists with this name: <ids>" (those are left for you to register by id). With `dry_run` (the
    default) the registry isn't written.
    """
    entries = load_registry(path)
    known = {e.id for e in entries}
    playlists = own_playlists(sp)
    outcome = {}
    for era in music_eras_only(load_eras(eras_file)):
        ids = playlists.get(era.name, [])
        if len(ids) == 1 and ids[0] in known:
            outcome[era.name] = "already registered"
        elif len(ids) == 1:
            source = era_source(eras_file, era.name)
            entries = register(entries, RegisteredPlaylist(era.name, ids[0], "era", source, era.start, era.end))
            outcome[era.name] = f"registered {ids[0]}"
        elif ids:
            outcome[era.name] = f"several playlists with this name: {', '.join(ids)}"
        elif find_registered(entries, "era", era_source(eras_file, era.name)):
            outcome[era.name] = "already registered"  # the era was renamed, the playlist wasn't
        else:
            outcome[era.name] = "not found"
    if not dry_run:
        save_registry(entries, path)
    return outcome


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
    path = _source_file(entry.source)
    if entry.kind == "rediscover":
        return rediscover_ranking(history, load_eras(path), weights)["spotify_track_uri"].tolist()
    if entry.kind == "evergreens":
        return evergreen_ranking(history, load_eras(path), weights)["spotify_track_uri"].tolist()
    if entry.kind == "era":
        era_name = current_entry(entry).source.partition("#")[2]
        era = next(era for era in load_eras(path) if era.name == era_name)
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
) -> str | None:
    """Create a playlist of the given `kind` and register it, so `refresh_playlists` keeps it current.

    Raises if one with the same kind and source is registered already (refresh that one instead). With `dry_run`
    (the default) nothing is created or registered. `require_private` is passed to `writing.create_playlist`.
    Returns the playlist URL.
    """
    entries = load_registry(path)
    if registered := find_registered(entries, kind, source):
        raise ValueError(f"Already registered as {registered.name!r} ({registered.id}); use refresh_playlists")
    if weights is None:
        weights = listening_weights(sp, history)
    entry = current_entry(RegisteredPlaylist(name, "", kind, source))
    uris = playlist_tracks_for(entry, history, weights)
    uris = playable_releases(sp, uris, history)
    url = create_playlist(sp, uris, name, description, dry_run=dry_run, require_private=require_private)
    if url is not None:
        playlist_id = url.rsplit("/", 1)[-1].partition("?")[0]
        save_registry(register(entries, replace(entry, id=playlist_id)), path)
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
    changed, so one that can't be built leaves every playlist alone.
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
        e.name if uses[e.name] == 1 else f"{e.name} ({e.id})": update_playlist(sp, e.id, uris, dry_run=dry_run)
        for e, uris in rebuilt
    }
