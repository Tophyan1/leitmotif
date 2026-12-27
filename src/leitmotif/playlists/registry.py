"""Which Spotify playlist was made for what, so playlists are rebuilt in place instead of created again.

The registry lives in git-ignored `data/playlists.toml`, one `[[playlist]]` table per playlist:

- `name`: the playlist's name when registered (Spotify's copy may be renamed in the app; `id` is what counts);
- `id`: the Spotify playlist id;
- `kind`: what builds it, e.g. "era" (one era of an eras file), "rediscover", "evergreens";
- `source`: for "era", the eras file (relative to `data/`) and the era's name, as "detected-eras.toml#Era 01 · …";
  for "rediscover" and "evergreens", the eras file; for "seasonal", a name in `seasonal.SEASONS`.

Updating a registered playlist keeps its URL and its visibility, so a playlist made private in the app stays
private (the API can't set that, see `writing.create_playlist`).
"""

import tomllib
from dataclasses import dataclass
from pathlib import Path

import spotipy

from leitmotif import tomlio
from leitmotif.paths import DATA_DIR

REGISTRY_FILE = DATA_DIR / "playlists.toml"


@dataclass(frozen=True)
class RegisteredPlaylist:
    name: str
    id: str
    kind: str
    source: str = ""


def load_registry(path: Path = REGISTRY_FILE) -> list[RegisteredPlaylist]:
    """The registered playlists, or none if the file doesn't exist yet."""
    if not path.exists():
        return []
    with open(path, "rb") as f:
        rows = tomllib.load(f).get("playlist", [])
    return [RegisteredPlaylist(r["name"], r["id"], r["kind"], r.get("source", "")) for r in rows]


def save_registry(entries: list[RegisteredPlaylist], path: Path = REGISTRY_FILE) -> None:
    rows = [{"name": e.name, "id": e.id, "kind": e.kind} | ({"source": e.source} if e.source else {}) for e in entries]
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
    from leitmotif.eras import load_eras, music_eras_only

    entries = load_registry(path)
    known = {e.id for e in entries}
    playlists = own_playlists(sp)
    outcome = {}
    for era in music_eras_only(load_eras(eras_file)):
        ids = playlists.get(era.name, [])
        if len(ids) == 1 and ids[0] in known:
            outcome[era.name] = "already registered"
        elif len(ids) == 1:
            entries = register(entries, RegisteredPlaylist(era.name, ids[0], "era", era_source(eras_file, era.name)))
            outcome[era.name] = f"registered {ids[0]}"
        elif ids:
            outcome[era.name] = f"several playlists with this name: {', '.join(ids)}"
        else:
            outcome[era.name] = "not found"
    if not dry_run:
        save_registry(entries, path)
    return outcome


def playlist_tracks_for(entry: RegisteredPlaylist, history, weights=None) -> list[str]:
    """The tracks a registered playlist should have now, built the way its `kind` says."""
    from leitmotif.era_ranking import era_ranking
    from leitmotif.eras import load_eras
    from leitmotif.playlists.evergreens import evergreen_ranking
    from leitmotif.playlists.rediscover import rediscover_ranking
    from leitmotif.playlists.seasonal import SEASONS, seasonal_ranking

    if entry.kind == "seasonal":
        if entry.source not in SEASONS:
            raise KeyError(f"No season {entry.source!r} in seasonal.SEASONS (playlist {entry.name!r})")
        return seasonal_ranking(history, SEASONS[entry.source], weights)["spotify_track_uri"].tolist()
    file, _, era_name = entry.source.partition("#")
    path = Path(file) if Path(file).is_absolute() else DATA_DIR / file
    if entry.kind == "rediscover":
        return rediscover_ranking(history, load_eras(path), weights)["spotify_track_uri"].tolist()
    if entry.kind == "evergreens":
        return evergreen_ranking(history, load_eras(path), weights)["spotify_track_uri"].tolist()
    if entry.kind == "era":
        eras = {era.name: era for era in load_eras(path)}
        if era_name not in eras:
            raise KeyError(f"Era {era_name!r} is no longer in {path} (playlist {entry.name!r})")
        return era_ranking(history, eras[era_name], 100, "score", weights)["spotify_track_uri"].tolist()
    raise NotImplementedError(f"No builder for playlists of kind {entry.kind!r} (playlist {entry.name!r})")


def create_registered_playlist(
    sp: spotipy.Spotify,
    history,
    name: str,
    kind: str,
    source: str,
    description: str = "",
    weights=None,
    path: Path = REGISTRY_FILE,
    dry_run: bool = True,
    require_private: bool = True,
) -> str | None:
    """Create a playlist of the given `kind` and register it, so `refresh_playlists` keeps it current.

    Raises if one with the same kind and source is registered already (refresh that one instead). With `dry_run`
    (the default) nothing is created or registered. `require_private` is passed to `writing.create_playlist`.
    Returns the playlist URL.
    """
    from leitmotif.playlists.writing import create_playlist
    from leitmotif.scoring import listening_weights
    from leitmotif.songs import playable_releases

    entries = load_registry(path)
    for e in entries:
        if (e.kind, e.source) == (kind, source):
            raise ValueError(f"Already registered as {e.name!r} ({e.id}); use refresh_playlists")
    if weights is None:
        weights = listening_weights(sp, history)
    uris = playlist_tracks_for(RegisteredPlaylist(name, "", kind, source), history, weights)
    uris = playable_releases(sp, uris, history)
    url = create_playlist(sp, uris, name, description, dry_run=dry_run, require_private=require_private)
    if url is not None:
        playlist_id = url.rsplit("/", 1)[-1].partition("?")[0]
        save_registry(register(entries, RegisteredPlaylist(name, playlist_id, kind, source)), path)
    return url


def refresh_playlists(
    sp: spotipy.Spotify,
    history,
    names: list[str] | None = None,
    weights=None,
    path: Path = REGISTRY_FILE,
    dry_run: bool = True,
) -> dict:
    """Rebuild registered playlists in place from the current data; `names` limits which (default: all).

    Returns playlist name -> `writing.PlaylistDiff`. With `dry_run` (the default) nothing changes on Spotify. All
    track lists are built before the first playlist is changed, so one that can't be built leaves every playlist alone.
    Without `weights`, plays are weighted by `scoring.listening_weights`.
    """
    from leitmotif.playlists.writing import update_playlist
    from leitmotif.scoring import listening_weights
    from leitmotif.songs import playable_releases

    entries = [e for e in load_registry(path) if names is None or e.name in names]
    if names is not None and len(entries) < len(set(names)):
        missing = set(names) - {e.name for e in entries}
        raise KeyError(f"Not in the registry: {sorted(missing)}")
    if weights is None and entries:
        weights = listening_weights(sp, history)
    rebuilt = []
    for e in entries:
        uris = playable_releases(sp, playlist_tracks_for(e, history, weights), history)
        if not uris:
            raise ValueError(f"No tracks for playlist {e.name!r}")
        rebuilt.append((e, uris))
    return {e.name: update_playlist(sp, e.id, uris, dry_run=dry_run) for e, uris in rebuilt}
