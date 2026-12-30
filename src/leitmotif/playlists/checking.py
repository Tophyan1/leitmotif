"""Comparing a playlist on Spotify with the songs it should have now, and keeping the result. Changes nothing there."""

import datetime as dt
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd
import spotipy

from leitmotif.files import write_text
from leitmotif.playlists.reading import playlist_items
from leitmotif.playlists.releases import playable_releases
from leitmotif.playlists.writing import playlist_diff


@dataclass(frozen=True)
class OnSpotify:
    """A song as the playlist on Spotify has it; it needn't be in the history."""

    uri: str
    name: str
    artist: str


@dataclass(frozen=True)
class PlaylistCheck:
    """What updating a playlist would have changed when it was `checked` (UTC, ISO format).

    `expected` are the tracks it should have by the history, `wanted` the same with releases that can be played in your
    country: what an update would write. `found` is what was in the playlist. `replaced` has the tracks (old, new) that
    change to another release of the same song; they aren't in `added` and `removed`. `gone` means the playlist isn't in
    the account any more, and `public` that Spotify made it public when the website made it, and it still was.
    """

    checked: str
    expected: list[str]
    wanted: list[str] = field(default_factory=list)
    found: list[str] = field(default_factory=list)
    added: list[str] = field(default_factory=list)
    removed: list[OnSpotify] = field(default_factory=list)
    replaced: list[tuple[OnSpotify, str]] = field(default_factory=list)
    reordered: bool = False
    gone: bool = False
    public: bool = False


def check_playlist(
    sp: spotipy.Spotify,
    playlist_id: str,
    expected: list[str],
    history: pd.DataFrame,
    song_of: Callable[[str], str],
) -> PlaylistCheck:
    """Compare the playlist with the tracks `expected` in it. `song_of` gives all releases of a song the same URI."""
    wanted = playable_releases(sp, expected, history)
    items = playlist_items(sp, playlist_id, only_tracks=False)
    columns = (items[column] for column in ("spotify_track_uri", "name", "artist"))
    there = {uri: OnSpotify(uri, name, artist) for uri, name, artist in zip(*columns, strict=True)}
    new = {song_of(uri): uri for uri in wanted if uri not in there}
    swaps: dict[str, str] = {}
    for uri in there:
        if uri not in wanted and song_of(uri) in new:
            swaps[uri] = new.pop(song_of(uri))
    diff = playlist_diff([swaps.get(uri, uri) for uri in items["spotify_track_uri"]], wanted)
    return PlaylistCheck(
        checked=now(),
        expected=expected,
        wanted=wanted,
        found=items["spotify_track_uri"].tolist(),
        added=diff.added,
        removed=[there[uri] for uri in dict.fromkeys(diff.removed)],
        replaced=[(there[old], uri) for old, uri in swaps.items()],
        reordered=diff.reordered,
    )


def now() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="milliseconds")


def load_checks(path: Path) -> dict[str, PlaylistCheck]:
    """The last check of each playlist, by its ID. A file that can't be read counts as none, and is replaced."""
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
        return {playlist: _from_row(row) for playlist, row in rows.items()}
    except (FileNotFoundError, ValueError, TypeError, KeyError, AttributeError):
        return {}


def _from_row(row: dict[str, Any]) -> PlaylistCheck:
    removed = [OnSpotify(**one) for one in row["removed"]]
    replaced = [(OnSpotify(**old), new) for old, new in row["replaced"]]
    return PlaylistCheck(**{**row, "removed": removed, "replaced": replaced})


def save_check(playlist_id: str, check: PlaylistCheck, path: Path) -> None:
    """Keep this as the playlist's last check."""
    rows = {playlist: asdict(one) for playlist, one in (load_checks(path) | {playlist_id: check}).items()}
    write_text(path, json.dumps(rows, ensure_ascii=False))
