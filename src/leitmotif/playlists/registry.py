"""Which Spotify playlist was made for what, so playlists are rebuilt in place instead of created again.

The registry lives in git-ignored `data/playlists.toml`, one `[[playlist]]` table per playlist:

- `name`: the playlist's name when registered (Spotify's copy may be renamed in the app; `id` is what counts);
- `id`: the Spotify playlist id;
- `kind`: what builds it, one of `kinds.KINDS`, e.g. "era" (one era of an eras file);
- `source`: for "era", the eras file (relative to `data/`) and the era's name, as "detected-eras.toml#Era 01 · …";
  for "rediscover" and "evergreens", the eras file; for "seasonal", a name in `seasonal.SEASONS`;
  for "found", the year; "obsessions" has none;
- `start`, `end`: for "era", the era's dates when last looked up. They find the era again after it is renamed in the
  eras file; `source` then follows at the next refresh;
- `songs`, `dealt`: for "got_away", the songs dealt last, which it keeps until you deal new ones, and those before them
  that had their turn;
- `left_out`: for "life", the songs Spotify couldn't play when last asked, which others took the place of.

Updating a registered playlist keeps its URL and its visibility, so a playlist made private in the app stays
private (the API can't set that, see `writing.create_playlist`).
"""

import datetime as dt
import tomllib
from dataclasses import dataclass, replace
from pathlib import Path

import spotipy

from leitmotif import tomlio
from leitmotif.eras import Era, as_date, load_eras, music_eras_only
from leitmotif.files import reading
from leitmotif.paths import DATA_DIR
from leitmotif.playlists.reading import own_playlists

REGISTRY_FILE = DATA_DIR / "playlists.toml"


@dataclass(frozen=True)
class RegisteredPlaylist:
    name: str
    id: str
    kind: str
    source: str = ""
    start: dt.date | None = None
    end: dt.date | None = None
    songs: tuple[str, ...] = ()
    dealt: tuple[str, ...] = ()
    left_out: tuple[str, ...] = ()

    @property
    def eras_file(self) -> Path:
        """The eras file in `source`, for the kinds built from one."""
        file = Path(self.source.partition("#")[0])
        return file if file.is_absolute() else DATA_DIR / file

    @property
    def era_name(self) -> str:
        """The era's name in `source`, for kind "era"."""
        return self.source.partition("#")[2]


def load_registry(path: Path = REGISTRY_FILE) -> list[RegisteredPlaylist]:
    """The registered playlists, or none if the file doesn't exist yet. Raises `files.UnreadableFile` if something is
    wrong with it."""
    if not path.exists():
        return []
    with reading(path), open(path, "rb") as f:
        return [
            RegisteredPlaylist(
                name=str(r["name"]),
                id=str(r["id"]),
                kind=str(r["kind"]),
                source=str(r.get("source", "")),
                start=as_date(r["start"]) if "start" in r else None,
                end=as_date(r["end"]) if "end" in r else None,
                songs=tuple(str(uri) for uri in r.get("songs", [])),
                dealt=tuple(str(uri) for uri in r.get("dealt", [])),
                left_out=tuple(str(uri) for uri in r.get("left_out", [])),
            )
            for r in tomllib.load(f).get("playlist", [])
        ]


def save_registry(entries: list[RegisteredPlaylist], path: Path = REGISTRY_FILE) -> None:
    rows = [
        {"name": e.name, "id": e.id, "kind": e.kind}
        | ({"source": e.source} if e.source else {})
        | {key: day for key, day in (("start", e.start), ("end", e.end)) if day}
        | {key: list(uris) for key, uris in (("songs", e.songs), ("dealt", e.dealt), ("left_out", e.left_out)) if uris}
        for e in entries
    ]
    tomlio.write(path, {"playlist": rows}, header="Playlists made by leitmotif (see leitmotif/playlists/registry.py).")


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


def current_era(entry: RegisteredPlaylist) -> Era:
    """The era of an era playlist: by name or, if that is gone from the eras file, by the dates it had when last looked
    up. Raises if neither is there."""
    eras = load_eras(entry.eras_file)
    by_name = (e for e in eras if e.name == entry.era_name)
    by_dates = (e for e in eras if (e.start, e.end) == (entry.start, entry.end))
    era = next(by_name, None) or next(by_dates, None)
    if era is None:
        raise KeyError(f"Era {entry.era_name!r} is no longer in {entry.eras_file} (playlist {entry.name!r})")
    return era


def current_entry(entry: RegisteredPlaylist) -> RegisteredPlaylist:
    """`entry` with its era's current name and dates (see `current_era`); other kinds are returned as they are."""
    if entry.kind != "era":
        return entry
    era = current_era(entry)
    file = entry.source.partition("#")[0]
    return replace(entry, source=f"{file}#{era.name}", start=era.start, end=era.end)


def find_registered(entries: list[RegisteredPlaylist], kind: str, source: str) -> RegisteredPlaylist | None:
    """The entry for `kind` and `source`, also if its era has been renamed since."""
    for entry in entries:
        if (entry.kind, entry.source) == (kind, source):
            return entry
    if kind != "era":
        return None
    wanted = RegisteredPlaylist("", "", kind, source)
    eras = {era.name: era for era in load_eras(wanted.eras_file)}
    if wanted.era_name not in eras:
        return None
    era = eras[wanted.era_name]
    for entry in entries:
        renamed = entry.kind == "era" and entry.eras_file == wanted.eras_file and entry.era_name not in eras
        if renamed and (entry.start, entry.end) == (era.start, era.end):
            return entry
    return None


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
