"""The playlists this project made: what each is built from, the songs it should have now, and how that differs from
Spotify. Only `check_of` asks Spotify."""

import datetime as dt
import time
from dataclasses import dataclass
from threading import Lock
from typing import Any

import pandas as pd
import spotipy

from leitmotif.client import spotify_client
from leitmotif.export import ARTIST, TITLE, counted
from leitmotif.periods import DAY, Period
from leitmotif.playlists.checking import PlaylistCheck, check_playlist, load_checks, now, save_check
from leitmotif.playlists.reading import own_playlists
from leitmotif.playlists.refresh import playlist_tracks_for
from leitmotif.playlists.registry import RegisteredPlaylist, current_entry, load_registry
from leitmotif.playlists.writing import PLAYLIST_SCOPE
from leitmotif.songs import song_titles
from leitmotif.web.library import ERA_LABELS, Library, NotFound
from leitmotif.web.models import (
    Check,
    PlaylistCard,
    PlaylistCards,
    PlaylistLink,
    PlaylistPage,
    Playlists,
    Replaced,
    Song,
)
from leitmotif.web.periods import period_info

ABOUT = {
    "rediscover": "Songs that once defined an era and have mostly faded since.",
    "evergreens": "Songs that keep coming back, era after era.",
    "obsessions": "Songs you kept playing for months, in time order.",
}
CARD_COVERS = 4
MOSAIC = 9
OWN_KEPT_S = 60  # checking all playlists doesn't ask for the list of your playlists each time
_checking = Lock()  # one check at a time


@dataclass(frozen=True)
class _Built:
    """A playlist with its era's current name and dates, and its songs; or without songs, and the `problem`."""

    entry: RegisteredPlaylist
    songs: list[Song]
    problem: str | None = None


def playlists_page(library: Library, text: str) -> Playlists:
    """All playlists, and the period with this ID, which stays chosen."""
    calendar = library.calendar()
    checks = load_checks(library.checks_file)
    sets: dict[str, list[_Built]] = {"Across all eras": [], **{label: [] for label in ERA_LABELS.values()}, "Other": []}
    for entry in load_registry(library.playlists_file):
        built = _built(library, entry)
        era_set = library.era_set(entry.eras_file) if entry.kind == "era" else None
        sets["Across all eras" if entry.kind != "era" else ERA_LABELS[era_set] if era_set else "Other"].append(built)
    for label, found in sets.items():
        if label != "Across all eras":
            found.sort(key=lambda built: built.entry.start or dt.date.max)
    return Playlists(
        period=period_info(calendar, calendar.period(text)),
        sets=[
            PlaylistCards(label=label, playlists=[_card(library, built, CARD_COVERS, checks) for built in found])
            for label, found in sets.items()
            if found
        ],
    )


def playlist_page(library: Library, text: str, playlist: str) -> PlaylistPage:
    """The playlist with this Spotify ID."""
    calendar = library.calendar()
    built = _registered(library, playlist)
    checks = load_checks(library.checks_file)
    card = _card(library, built, MOSAIC, checks)
    songs = built.songs
    if card.check and not card.check.outdated and not card.check.gone:
        songs = [_song(library, uri) for uri in checks[playlist].wanted]  # with releases that can be played
        card.song_count = len(songs)
    return PlaylistPage(period=period_info(calendar, calendar.period(text)), playlist=card, songs=songs)


def check_of(library: Library, playlist: str) -> Check:
    """Compare the playlist with this ID with Spotify now, and keep the result. Changes nothing on Spotify.

    Raises one of `client.PROBLEMS` if Spotify can't be asked, and `ValueError` if the playlist's songs aren't known.
    """
    built = _registered(library, playlist)
    if not built.songs:
        raise ValueError(built.problem or "There are no songs for this playlist")
    expected = [song.uri for song in built.songs]
    with _checking:
        sp = spotify_client(PLAYLIST_SCOPE, saved_login=True)
        if _is_own(library, sp, playlist):
            check = check_playlist(sp, playlist, expected, library.history, library.song_of)
        else:
            check = PlaylistCheck(checked=now(), expected=expected, gone=True)
        save_check(playlist, check, library.checks_file)
    return _check(library, check, expected)


def _is_own(library: Library, sp: spotipy.Spotify, playlist: str) -> bool:
    """Whether the playlist is in the account. Spotify still answers for deleted ones, but no longer lists them."""
    if time.monotonic() > library.own_playlists[0] or playlist not in library.own_playlists[1]:
        ids = {one for same_name in own_playlists(sp).values() for one in same_name}
        library.own_playlists = (time.monotonic() + OWN_KEPT_S, ids)
    return playlist in library.own_playlists[1]


def _registered(library: Library, playlist: str) -> _Built:
    for entry in load_registry(library.playlists_file):
        if entry.id == playlist:
            return _built(library, entry)
    raise NotFound("This project didn't make a playlist with that ID")


def _check(library: Library, check: PlaylistCheck, expected: list[str]) -> Check:
    return Check(
        checked=check.checked,
        outdated=check.expected != expected,
        gone=check.gone,
        added=[_song(library, uri) for uri in check.added],
        removed=[_song(library, one.uri, one.name, one.artist) for one in check.removed],
        replaced=[
            Replaced(old=_song(library, old.uri, old.name, old.artist), new=_song(library, new))
            for old, new in check.replaced
        ],
        reordered=check.reordered,
    )


def playlist_of(library: Library, era: Period) -> PlaylistLink | None:
    """The playlist made for this era, if there is one."""
    for entry in load_registry(library.playlists_file):
        if entry.kind == "era" and era.id.split(":")[1] == library.era_set(entry.eras_file):
            built = _built(library, entry)
            if built.songs and built.entry.start == era.start:
                return PlaylistLink(id=entry.id, song_count=len(built.songs))
    return None


def _built(library: Library, entry: RegisteredPlaylist) -> _Built:
    """Only kept until the eras it is made from change."""
    try:
        changed = entry.eras_file.stat().st_mtime_ns if entry.kind in ("era", "rediscover", "evergreens") else 0
        return library.once(("playlist", entry, changed), lambda: _build(library, entry))
    except FileNotFoundError:
        return _Built(entry, [], f"The file with its eras, {entry.eras_file.name}, is missing.")
    except (KeyError, ValueError, NotImplementedError) as problem:
        return _Built(entry, [], f"Its songs can't be worked out: {problem.args[0]}")


def _build(library: Library, entry: RegisteredPlaylist) -> _Built:
    entry = current_entry(entry)
    uris = playlist_tracks_for(entry, library.history, library.weights, library.merged)
    return _Built(entry, [_song(library, uri) for uri in uris])


def _song(library: Library, uri: str, name: str = "Unknown", artist: str = "Unknown") -> Song:
    """The song with this track; `name` and `artist` are for one that isn't in the history."""
    names, plays = library.once("track names and plays", lambda: _names_and_plays(library))
    if uri in names.index:
        name, artist = str(names.at[uri, TITLE]), str(names.at[uri, ARTIST])
    return Song(
        name=name, artist=artist, uri=uri, plays=plays.get(library.song_of(uri), 0), cover=library.cover_address(uri)
    )


def _names_and_plays(library: Library) -> tuple[pd.DataFrame, dict[str, int]]:
    """The title and artist of each track, and how often its song was played."""
    names = library.music.drop_duplicates("spotify_track_uri").set_index("spotify_track_uri")[[TITLE, ARTIST]]
    names.index = names.index.astype("object")
    counts = counted(library.merged)["spotify_track_uri"].value_counts()
    return names, {str(uri): int(plays) for uri, plays in counts.items()}


def _card(library: Library, built: _Built, covers: int, checks: dict[str, PlaylistCheck]) -> PlaylistCard:
    entry = built.entry
    check = checks.get(entry.id) if built.songs else None
    dates: dict[str, Any] = {}
    if entry.start and entry.end:
        dates = {
            "first": entry.start.isoformat(),
            "last": min(entry.end - DAY, max(library.last, entry.start)).isoformat(),
        }
        if (era_set := library.era_set(entry.eras_file)) and not built.problem:
            dates["era"] = f"era:{era_set}:{entry.start}"
    about = f"Songs that come back every {entry.source}." if entry.kind == "seasonal" else ABOUT.get(entry.kind, "")
    if entry.kind == "era":
        about = "Songs that define this era, and the ones you played most in it."
    return PlaylistCard(
        id=entry.id,
        name=entry.name,
        about=about,
        song_count=len(built.songs),
        covers=different_covers(built.songs, covers),
        problem=built.problem,
        check=_check(library, check, [song.uri for song in built.songs]) if check else None,
        **dates,
    )


def different_covers(songs: list[Song], count: int) -> list[str]:
    """Different covers, and one per song: its edits and remixes often have the same picture on another release."""
    titles = song_titles(pd.Series([song.name for song in songs], dtype="object"))
    covers: dict[tuple[str, str], str] = {}
    for title, song in zip(titles, songs, strict=True):
        if song.cover:
            covers.setdefault((title, song.artist), song.cover)
    return list(dict.fromkeys(covers.values()))[:count]
