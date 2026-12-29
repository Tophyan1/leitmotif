"""The playlists this project made: what each is built from, and the songs it should have now. Asks Spotify nothing."""

import datetime as dt
from dataclasses import dataclass
from typing import Any

import pandas as pd

from leitmotif.export import ARTIST, TITLE, counted
from leitmotif.periods import DAY, Period
from leitmotif.playlists.refresh import playlist_tracks_for
from leitmotif.playlists.registry import RegisteredPlaylist, current_entry, load_registry
from leitmotif.songs import song_titles
from leitmotif.web.library import ERA_LABELS, Library, NotFound
from leitmotif.web.models import PlaylistCard, PlaylistCards, PlaylistLink, PlaylistPage, Playlists, Song
from leitmotif.web.periods import period_info

ABOUT = {
    "rediscover": "Songs that once defined an era and have mostly faded since.",
    "evergreens": "Songs that keep coming back, era after era.",
    "obsessions": "Songs you kept playing for months, in time order.",
}
CARD_COVERS = 4
MOSAIC = 9


@dataclass(frozen=True)
class _Built:
    """A playlist with its era's current name and dates, and its songs; or without songs, and the `problem`."""

    entry: RegisteredPlaylist
    songs: list[Song]
    problem: str | None = None


def playlists_page(library: Library, text: str) -> Playlists:
    """All playlists, and the period with this ID, which stays chosen."""
    calendar = library.calendar()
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
            PlaylistCards(label=label, playlists=[_card(library, built, CARD_COVERS) for built in found])
            for label, found in sets.items()
            if found
        ],
    )


def playlist_page(library: Library, text: str, playlist: str) -> PlaylistPage:
    """The playlist with this Spotify ID."""
    calendar = library.calendar()
    for entry in load_registry(library.playlists_file):
        if entry.id == playlist:
            built = _built(library, entry)
            return PlaylistPage(
                period=period_info(calendar, calendar.period(text)),
                playlist=_card(library, built, MOSAIC),
                songs=built.songs,
            )
    raise NotFound("This project didn't make a playlist with that ID")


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
    names, plays = library.once("track names and plays", lambda: _names_and_plays(library))
    return _Built(
        entry,
        [
            Song(
                name=str(names.at[uri, TITLE]),
                artist=str(names.at[uri, ARTIST]),
                uri=uri,
                plays=plays.get(library.song_of(uri), 0),
                cover=library.cover_address(uri),
            )
            for uri in uris
        ],
    )


def _names_and_plays(library: Library) -> tuple[pd.DataFrame, dict[str, int]]:
    """The title and artist of each track, and how often its song was played."""
    names = library.music.drop_duplicates("spotify_track_uri").set_index("spotify_track_uri")[[TITLE, ARTIST]]
    names.index = names.index.astype("object")
    counts = counted(library.merged)["spotify_track_uri"].value_counts()
    return names, {str(uri): int(plays) for uri, plays in counts.items()}


def _card(library: Library, built: _Built, covers: int) -> PlaylistCard:
    entry = built.entry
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
