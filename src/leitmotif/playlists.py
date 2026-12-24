"""Playlists built from listening history, e.g. one playlist per era of your life."""

import datetime as dt
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import pandas as pd
import spotipy

from leitmotif import tomlio
from leitmotif.export import filter_by_date
from leitmotif.paths import DATA_DIR
from leitmotif.scoring import era_scores, listening_weights
from leitmotif.stats import top_tracks

ERAS_FILE = DATA_DIR / "eras.toml"
ADD_BATCH_SIZE = 100  # API maximum for adding items to a playlist
# Modify to create and update playlists; read-private to find your own private playlists by name.
PLAYLIST_SCOPE = "playlist-modify-public playlist-modify-private playlist-read-private"


ERA_KINDS = ("era", "transition", "quiet")


@dataclass(frozen=True)
class Era:
    """A named period. `start` is included, `end` is excluded, so consecutive eras share a boundary date.

    `kind` is "era", or for periods between detected eras "transition" (listening that fits no era) or "quiet"
    (too little listening to tell). `description`, if given, becomes the era playlist's description.
    """

    name: str
    start: str
    end: str
    kind: str = "era"
    description: str = ""

    def __post_init__(self) -> None:
        if self.kind not in ERA_KINDS:
            raise ValueError(f"Era kind must be one of {ERA_KINDS}, not {self.kind!r}")


def load_eras(path: Path = ERAS_FILE) -> list[Era]:
    """Eras from a TOML file of `[[era]]` tables with `name`, `start`, `end` and optional `kind` and `description`
    (see eras.example.toml). Dates can be TOML dates (`start = 2024-01-01`) or strings.
    """
    with open(path, "rb") as f:
        eras = tomllib.load(f)["era"]
    return [
        Era(
            name=era["name"],
            start=str(era["start"]),
            end=str(era["end"]),
            kind=era.get("kind", "era"),
            description=era.get("description", ""),
        )
        for era in eras
    ]


def save_eras(eras: list[Era], path: Path, header: str = "") -> None:
    """Write eras in the format `load_eras` reads (no comments are kept; use `header` for a note on top)."""
    rows = [
        {"name": era.name, "start": dt.date.fromisoformat(era.start), "end": dt.date.fromisoformat(era.end)}
        | ({"kind": era.kind} if era.kind != "era" else {})
        | ({"description": era.description} if era.description else {})
        for era in eras
    ]
    tomlio.write(path, {"era": rows}, header=header)


def music_eras_only(eras: list[Era]) -> list[Era]:
    """Only the eras proper, without transitions and quiet periods."""
    return [era for era in eras if era.kind == "era"]


def create_playlist(
    sp: spotipy.Spotify,
    track_uris: list[str],
    name: str,
    description: str = "",
    public: bool = False,
    dry_run: bool = True,
    require_private: bool = True,
) -> str | None:
    """Create a playlist in the logged-in user's account with the tracks in the given order.

    With `dry_run` (the default) nothing is created; returns the playlist URL otherwise. Spotify may create a
    playlist public even when asked for a private one, so a private playlist is set private again after creation;
    if it still isn't, an error is raised before any track is added, or with `require_private=False` a warning is
    printed and the playlist is filled anyway (make it private in the Spotify app).
    """
    if not track_uris:
        raise ValueError(f"No tracks for playlist {name!r}")
    if dry_run:
        print(f"[dry run] would create {name!r} with {len(track_uris)} tracks")
        return None
    playlist = sp.current_user_playlist_create(name, public=public, description=description)
    if not public:
        sp.playlist_change_details(playlist["id"], public=False)
        if sp.playlist(playlist["id"], fields="public")["public"]:
            message = f"Playlist {name!r} is still public: {playlist['external_urls']['spotify']}"
            if require_private:
                raise RuntimeError(message)
            print(f"Warning: {message} (make it private in the Spotify app)")
    for i in range(0, len(track_uris), ADD_BATCH_SIZE):
        sp.playlist_add_items(playlist["id"], track_uris[i : i + ADD_BATCH_SIZE])
    url = playlist["external_urls"]["spotify"]
    print(f"Created {name!r} with {len(track_uris)} tracks: {url}")
    return url


def playlist_track_uris(sp: spotipy.Spotify, playlist_id: str) -> list[str]:
    """The track URIs of a playlist, in order (episodes and removed tracks left out)."""
    uris = []
    page = sp.playlist_items(playlist_id, fields="items(track(uri,type)),next", additional_types=("track",))
    while page:
        uris += [item["track"]["uri"] for item in page["items"] if item.get("track") and item["track"].get("uri")]
        page = sp.next(page) if page.get("next") else None
    return uris


@dataclass(frozen=True)
class PlaylistDiff:
    """How a playlist's tracks would change: tracks `added` and `removed`, and whether the order of the tracks kept
    changes (`reordered`)."""

    added: list[str]
    removed: list[str]
    reordered: bool

    @property
    def unchanged(self) -> bool:
        return not self.added and not self.removed and not self.reordered


def playlist_diff(old: list[str], new: list[str]) -> PlaylistDiff:
    """What changes when a playlist with tracks `old` gets tracks `new`."""
    old_set, new_set = set(old), set(new)
    return PlaylistDiff(
        added=[uri for uri in new if uri not in old_set],
        removed=[uri for uri in old if uri not in new_set],
        reordered=[uri for uri in old if uri in new_set] != [uri for uri in new if uri in old_set],
    )


def update_playlist(sp: spotipy.Spotify, playlist_id: str, track_uris: list[str], dry_run: bool = True) -> PlaylistDiff:
    """Replace the tracks of an existing playlist, keeping its id, URL, name and visibility.

    With `dry_run` (the default) nothing changes; the returned diff says what would.
    """
    if not track_uris:
        raise ValueError(f"No tracks for playlist {playlist_id!r}")
    diff = playlist_diff(playlist_track_uris(sp, playlist_id), track_uris)
    if dry_run or diff.unchanged:
        return diff
    sp.playlist_replace_items(playlist_id, track_uris[:ADD_BATCH_SIZE])
    for i in range(ADD_BATCH_SIZE, len(track_uris), ADD_BATCH_SIZE):
        sp.playlist_add_items(playlist_id, track_uris[i : i + ADD_BATCH_SIZE])
    return diff


Ranking = Literal["score", "streams"]


def era_ranking(
    history: pd.DataFrame,
    era: Era,
    limit: int | None = 100,
    ranking: Ranking = "score",
    weights: pd.Series | None = None,
) -> pd.DataFrame:
    """An era's top tracks, best first.

    `ranking="score"` (default) uses `scoring.era_scores`: tracks that define the era rather than evergreens;
    pass `weights` from `scoring.listening_weights` to count full, deliberate listens more. `"streams"` ranks by
    raw stream count.
    """
    if ranking == "streams":
        return top_tracks(filter_by_date(history, era.start, era.end), limit=limit)
    if ranking == "score":
        scores = era_scores(history, era.start, era.end, weights)
        return scores if limit is None else scores.head(limit)
    raise ValueError(f"ranking must be 'score' or 'streams', not {ranking!r}")


def era_top_tracks(
    history: pd.DataFrame,
    eras: list[Era],
    limit: int | None = 100,
    ranking: Ranking = "score",
    weights: pd.Series | None = None,
) -> dict[str, pd.DataFrame]:
    """Top tracks per era, keyed by era name: the preview of what `create_era_playlists` would add."""
    return {era.name: era_ranking(history, era, limit, ranking, weights) for era in eras}


def create_era_playlists(
    sp: spotipy.Spotify,
    history: pd.DataFrame,
    eras: list[Era],
    limit: int = 100,
    public: bool = False,
    dry_run: bool = True,
    ranking: Ranking = "score",
    weights: pd.Series | None = None,
    require_private: bool = True,
) -> dict[str, str | None]:
    """One playlist per era with its top tracks (see `era_ranking`), created in the order of `eras`. The
    description is the era's own, or its dates and stream count.

    With `ranking="score"` and no `weights`, plays are weighted by `scoring.listening_weights`.
    `require_private` is passed to `create_playlist`. Returns era name -> playlist URL.
    """
    if ranking == "score" and weights is None:
        weights = listening_weights(sp, history)
    urls = {}
    for era in eras:
        streams = filter_by_date(history, era.start, era.end)
        description = era.description or f"Start date: {era.start} | End date: {era.end} | Streams: {len(streams)}"
        uris = era_ranking(history, era, limit, ranking, weights)["spotify_track_uri"].tolist()
        urls[era.name] = create_playlist(
            sp, uris, era.name, description, public=public, dry_run=dry_run, require_private=require_private
        )
    return urls
