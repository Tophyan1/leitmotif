"""Playlists built from listening history, e.g. one playlist per era of your life."""

import datetime as dt
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import pandas as pd
import requests
import spotipy

from leitmotif import tomlio
from leitmotif.client import RateLimited
from leitmotif.export import filter_by_date, tracks_only
from leitmotif.paths import DATA_DIR
from leitmotif.scoring import era_scores, listening_weights
from leitmotif.songs import merge_releases, playable_releases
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
    if it still isn't, the empty playlist is deleted again and an error is raised, or with `require_private=False` a
    warning is printed and the playlist is filled anyway (make it private in the Spotify app).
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
            url = playlist["external_urls"]["spotify"]
            if require_private:
                try:
                    sp.current_user_unfollow_playlist(playlist["id"])  # Spotify's way to delete your own playlist
                except (spotipy.SpotifyException, requests.RequestException, RateLimited) as error:
                    raise RuntimeError(
                        f"Spotify made {name!r} public, and deleting it failed; delete it in the Spotify app: {url}"
                    ) from error
                raise RuntimeError(
                    f"Spotify made {name!r} public, so it was deleted again. To create it anyway and make it private "
                    "in the Spotify app, use require_private=False"
                )
            print(f"Warning: Playlist {name!r} is still public: {url} (make it private in the Spotify app)")
    for i in range(0, len(track_uris), ADD_BATCH_SIZE):
        sp.playlist_add_items(playlist["id"], track_uris[i : i + ADD_BATCH_SIZE])
    url = playlist["external_urls"]["spotify"]
    print(f"Created {name!r} with {len(track_uris)} tracks: {url}")
    return url


def playlist_track_uris(sp: spotipy.Spotify, playlist_id: str) -> list[str]:
    """The track URIs of a playlist, in order (episodes and removed tracks left out)."""
    uris = []  # each entry's song is its "item"; "track" is the deprecated name
    page = sp.playlist_items(playlist_id, fields="items(item(uri,type)),next", additional_types=("track",))
    while page:
        uris += [entry["item"]["uri"] for entry in page["items"] if (entry.get("item") or {}).get("uri")]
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
KEEP_SHARE = 0.15  # part of an era playlist reserved for the era's most played songs


def era_ranking(
    history: pd.DataFrame,
    era: Era,
    limit: int | None = 100,
    ranking: Ranking = "score",
    weights: pd.Series | None = None,
    keep_share: float = KEEP_SHARE,
) -> pd.DataFrame:
    """An era's top tracks, best first.

    `ranking="score"` (default) uses `scoring.era_scores`: tracks that define the era rather than evergreens;
    pass `weights` from `scoring.listening_weights` to count full, deliberate listens more. `"streams"` ranks by
    raw stream count. A song's releases and edits count together (see `songs`) and appear as the one played most in the era.

    With a `limit`, the era's most played songs (by weighted plays, `keep_share` of the limit: 15 of 100) are always in,
    also all-time favourites that score low because they are played as much at other times. They take the places of
    the lowest scores.
    """
    if ranking == "streams":
        return top_tracks(filter_by_date(history, era.start, era.end), limit=limit)
    if ranking == "score":
        merged = merge_releases(history)
        scores = era_scores(merged, era.start, era.end, weights)
        if limit is not None:
            kept = scores["weighted"].nlargest(round(limit * keep_share)).index
            others = scores.index.difference(kept, sort=False)[: limit - len(kept)]
            scores = scores.loc[kept.union(others)].reset_index(drop=True)  # sorted: best score first
        return _as_played(scores, history, merged, era)
    raise ValueError(f"ranking must be 'score' or 'streams', not {ranking!r}")


def _as_played(songs: pd.DataFrame, history: pd.DataFrame, merged: pd.DataFrame, era: Era) -> pd.DataFrame:
    """`songs` (rows by song) with the URI, name and artist of the track played most in the era for each."""
    played = filter_by_date(tracks_only(history), era.start, era.end)
    played = pd.DataFrame(
        {
            "track": played["spotify_track_uri"].astype("object"),
            "name": played["master_metadata_track_name"],
            "artist": played["master_metadata_album_artist_name"],
            "song": merged.loc[played.index, "spotify_track_uri"].astype("object"),
        }
    )
    tracks = played.groupby(["song", "track"]).agg(
        plays=("name", "size"), name=("name", "first"), artist=("artist", "first")
    )
    tracks = tracks.reset_index().assign(main=lambda x: x["song"] == x["track"])  # wins a tie
    tracks = tracks.sort_values(["plays", "main"], ascending=False, kind="stable").drop_duplicates("song")
    tracks = tracks.set_index("song").reindex(songs["spotify_track_uri"].astype("object"))
    return songs.assign(
        spotify_track_uri=tracks["track"].to_numpy(), name=tracks["name"].array, artist=tracks["artist"].array
    )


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
        uris = playable_releases(sp, uris, history)
        urls[era.name] = create_playlist(
            sp, uris, era.name, description, public=public, dry_run=dry_run, require_private=require_private
        )
    return urls
