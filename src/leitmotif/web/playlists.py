"""The Playlists pages: what each playlist is, its songs, and how it differs from Spotify. What each should have, and
checking, updating and making them, is in `playlists.changing`."""

import datetime as dt
from typing import Any

import pandas as pd

from leitmotif.export import ARTIST, TITLE, counted
from leitmotif.files import UnreadableFile
from leitmotif.periods import DAY, Period, era_id
from leitmotif.playlists.changing import NEW, Built, about
from leitmotif.playlists.checking import PlaylistCheck
from leitmotif.playlists.kinds import KINDS
from leitmotif.songs import as_played
from leitmotif.web import cards
from leitmotif.web.library import ERA_LABELS, Library
from leitmotif.web.models import (
    Check,
    Made,
    PlaylistCard,
    PlaylistCards,
    PlaylistLink,
    PlaylistPage,
    Playlists,
    Replaced,
    Song,
)
from leitmotif.web.periods import period_info
from leitmotif.web.shared import different_covers

CARD_COVERS = 4
MOSAIC = 9


def playlists_page(library: Library, text: str) -> Playlists:
    """All playlists, and the period with this ID, which stays chosen."""
    calendar = library.calendar()
    playlists = library.playlists
    checks = playlists.checks()
    sections = {kind: its.section for kind, its in KINDS.items() if its.section}
    labels = ["Across all eras", *ERA_LABELS.values(), *sections.values(), "Other"]
    sets: dict[str, list[Built]] = {label: [] for label in labels}
    for entry in playlists.entries():
        built = playlists.built(entry)
        era_set = library.era_set(entry.eras_file) if entry.kind == "era" else None
        others = sections.get(entry.kind, "Across all eras")
        sets[others if entry.kind != "era" else ERA_LABELS[era_set] if era_set else "Other"].append(built)
    for label in [*ERA_LABELS.values(), "Other"]:
        sets[label].sort(key=lambda built: built.entry.start or dt.date.max)
    possible = [playlists.built(one.entry) for one in playlists.possible() if not one.made]
    sets["Not made yet"] = []
    for built in possible:
        if built.uris:
            sets[sections.get(built.entry.kind, "Not made yet")].append(built)
    for label in sections.values():
        sets[label].sort(key=lambda built: built.entry.source, reverse=True)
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
    description = None
    if playlist.startswith(NEW):
        one = library.playlists.possible_one(playlist)
        built = library.playlists.built(one.made or one.entry)
        description = None if one.made else one.description
    else:
        built = library.playlists.registered(playlist)
    checks = library.playlists.checks()
    card = _card(library, built, MOSAIC, checks)
    songs = _songs(library, built)
    if card.check and not card.check.outdated and not card.check.gone:
        songs = [_song(library, uri) for uri in checks[card.id].wanted]  # with releases that can be played
        card.song_count = len(songs)
    if description:
        card.about = description
    return PlaylistPage(
        period=period_info(calendar, calendar.period(text)),
        playlist=card,
        songs=songs,
        version=built.version,
        must_ask=library.playlists.must_ask(built),
        left_out=[_song(library, uri) for uri in built.entry.left_out],
    )


def check_of(library: Library, playlist: str) -> Check:
    """Compare the playlist with this ID with Spotify now, see `ProjectPlaylists.check`."""
    check = library.playlists.check(playlist)
    return _check(library, check, check.expected)


def update(library: Library, playlist: str, checked: str) -> Check:
    """Change the playlist on Spotify into what the check at `checked` showed, see `ProjectPlaylists.update`."""
    check = library.playlists.update(playlist, checked)
    return _check(library, check, check.expected)


def make(library: Library, playlist: str, version: str) -> Made:
    """Make one of the "Not made yet" playlists, see `ProjectPlaylists.make`; `version` is what the page showed."""
    return Made(id=library.playlists.make(playlist, version).id)


def deal(library: Library, playlist: str, version: str) -> PlaylistPage:
    """Deal new songs for this playlist, see `ProjectPlaylists.deal`, and show it."""
    library.playlists.deal(playlist, version)
    return playlist_page(library, "all", playlist)


def find_playable(library: Library, playlist: str) -> PlaylistPage:
    """Ask Spotify which songs it can play, see `ProjectPlaylists.find_playable`, and show the playlist with those."""
    library.playlists.find_playable(playlist)
    return playlist_page(library, "all", playlist)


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
        public=check.public,
    )


def playlist_of(library: Library, era: Period) -> PlaylistLink | None:
    """The playlist made for this era, if there is one. None too if the registry can't be read: the Playlists page says
    so, and the era's page can do without."""
    try:
        entries = library.playlists.entries()
    except UnreadableFile:
        return None
    for entry in entries:
        if entry.kind == "era" and era.era_set == library.era_set(entry.eras_file):
            built = library.playlists.built(entry)
            if built.uris and built.entry.start == era.start:
                return PlaylistLink(id=entry.id, song_count=len(built.uris))
    return None


def _songs(library: Library, built: Built) -> list[Song]:
    return library.once(("songs", *built.uris), lambda: [_song(library, uri) for uri in built.uris])


def _song(library: Library, uri: str, name: Any = cards.UNKNOWN, artist: Any = cards.UNKNOWN) -> Song:
    """The song with this track; `name` and `artist` are for one that isn't in the history."""
    names, plays = library.once("track names and plays", lambda: _names_and_plays(library))
    if uri in names.index:
        name, artist = names.at[uri, TITLE], names.at[uri, ARTIST]
    return cards.song(Song, library, uri, name, artist, plays.get(library.song_of(uri), 0))


def _names_and_plays(library: Library) -> tuple[pd.DataFrame, dict[str, int]]:
    """The title and artist of each track, and how often its song was played."""
    names = (
        as_played(library.music).drop_duplicates("spotify_track_uri").set_index("spotify_track_uri")[[TITLE, ARTIST]]
    )
    names.index = names.index.astype("object")
    counts = counted(library.music)["spotify_track_uri"].value_counts()
    return names, {str(uri): int(plays) for uri, plays in counts.items()}


def _card(library: Library, built: Built, covers: int, checks: dict[str, PlaylistCheck]) -> PlaylistCard:
    entry = built.entry
    check = checks.get(entry.id) if built.uris else None
    dates: dict[str, Any] = {}
    if entry.start and entry.end:
        dates = {
            "first": entry.start.isoformat(),
            "last": min(entry.end - DAY, max(library.last, entry.start)).isoformat(),
        }
        if (era_set := library.era_set(entry.eras_file)) and not built.problem:
            dates["era"] = era_id(era_set, entry.start)
    return PlaylistCard(
        id=entry.id,
        name=entry.name,
        about=about(entry),
        made=not entry.id.startswith(NEW),
        deals=not entry.id.startswith(NEW) and entry.kind in KINDS and KINDS[entry.kind].pool is not None,
        song_count=len(built.uris),
        covers=different_covers(_songs(library, built), covers),
        problem=built.problem,
        check=_check(library, check, built.uris) if check else None,
        **dates,
    )
