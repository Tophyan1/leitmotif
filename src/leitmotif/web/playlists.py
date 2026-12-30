"""The playlists this project made or could make: what each is built from, the songs it should have now, and how that
differs from Spotify. Only `check_of`, `update` and `make` ask Spotify, and only the last two change something there."""

import datetime as dt
import hashlib
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Lock
from typing import Any

import pandas as pd
import spotipy

from leitmotif.client import PROBLEMS, explain, spotify_client
from leitmotif.eras import load_eras, music_eras_only
from leitmotif.export import ARTIST, TITLE, counted
from leitmotif.periods import DAY, Period
from leitmotif.playlists.checking import PlaylistCheck, check_playlist, load_checks, now, save_check
from leitmotif.playlists.reading import own_playlists, playlist_items
from leitmotif.playlists.refresh import NotRegistered, create_registered_playlist, playlist_tracks_for
from leitmotif.playlists.registry import (
    RegisteredPlaylist,
    current_entry,
    era_source,
    find_registered,
    load_registry,
    save_registry,
)
from leitmotif.playlists.releases import playable_releases
from leitmotif.playlists.seasonal import SEASONS
from leitmotif.playlists.writing import PLAYLIST_SCOPE, StoppedPartway, replace_tracks
from leitmotif.songs import song_titles
from leitmotif.web import cards
from leitmotif.web.library import ERA_LABELS, Library, NotFound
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

ABOUT = {
    "rediscover": "Songs that once defined an era and have mostly faded since.",
    "evergreens": "Songs that keep coming back, era after era.",
    "obsessions": "Songs you kept playing for months, in time order.",
}
ABOUT_ERA = "Songs that define this era, and the ones you played most in it."
CARD_COVERS = 4
MOSAIC = 9
OWN_KEPT_S = 60  # checking all playlists doesn't ask for the list of your playlists each time
NEW = "new:"  # starts the ID of a playlist that isn't made yet
_asking = Lock()  # one check or change at a time, so pressing twice can't make two playlists


class NotSaved(RuntimeError):
    """A file couldn't be saved, and because of that nothing was changed on Spotify; the message says so."""


@dataclass(frozen=True)
class _Built:
    """A playlist with its era's current name and dates, and its songs; or without songs, and the `problem`."""

    entry: RegisteredPlaylist
    songs: list[Song]
    problem: str | None = None

    @property
    def uris(self) -> list[str]:
        return [song.uri for song in self.songs]


@dataclass(frozen=True)
class _Possible:
    """A playlist this project can make: its `entry` with a made-up ID, the text it gets on Spotify, and the entry of
    the one that was made, if any."""

    entry: RegisteredPlaylist
    description: str
    made: RegisteredPlaylist | None


def playlists_page(library: Library, text: str) -> Playlists:
    """All playlists, and the period with this ID, which stays chosen."""
    calendar = library.calendar()
    checks = load_checks(library.checks_file)
    sets: dict[str, list[_Built]] = {"Across all eras": [], **{label: [] for label in ERA_LABELS.values()}, "Other": []}
    entries = load_registry(library.playlists_file)
    for entry in entries:
        built = _built(library, entry)
        era_set = library.era_set(entry.eras_file) if entry.kind == "era" else None
        sets["Across all eras" if entry.kind != "era" else ERA_LABELS[era_set] if era_set else "Other"].append(built)
    for label, found in sets.items():
        if label != "Across all eras":
            found.sort(key=lambda built: built.entry.start or dt.date.max)
    possible = [_built(library, one.entry) for one in _possible(library, entries) if not one.made]
    sets["Not made yet"] = [built for built in possible if built.songs]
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
    entries = load_registry(library.playlists_file)
    description = None
    if playlist.startswith(NEW):
        one = _possible_one(library, entries, playlist)
        built = _built(library, one.made or one.entry)
        description = None if one.made else one.description
    else:
        built = _registered(library, playlist)
    checks = load_checks(library.checks_file)
    card = _card(library, built, MOSAIC, checks)
    songs = built.songs
    if card.check and not card.check.outdated and not card.check.gone:
        songs = [_song(library, uri) for uri in checks[card.id].wanted]  # with releases that can be played
        card.song_count = len(songs)
    if description:
        card.about = description
    return PlaylistPage(
        period=period_info(calendar, calendar.period(text)), playlist=card, songs=songs, version=_version(built)
    )


def _version(built: _Built) -> str:
    return hashlib.sha256("\n".join(built.uris).encode()).hexdigest()[:16]


def check_of(library: Library, playlist: str) -> Check:
    """Compare the playlist with this ID with Spotify now, and keep the result. Changes nothing on Spotify.

    Raises one of `client.PROBLEMS` if Spotify can't be asked, `ValueError` if the playlist's songs aren't known, and
    `NotSaved` if the result can't be kept.
    """
    built = _registered(library, playlist)
    if not built.songs:
        raise ValueError(built.problem or "There are no songs for this playlist")
    with _asking:
        last = load_checks(library.checks_file).get(playlist)
        sp = spotify_client(PLAYLIST_SCOPE, saved_login=True)
        if _is_own(library, sp, playlist):
            check = check_playlist(sp, playlist, built.uris, library.history, library.song_of)
            if last and last.public:
                check = replace(check, public=_is_public(sp, playlist))
        else:
            check = PlaylistCheck(checked=now(), expected=built.uris, gone=True)
        with _saving(library.checks_file):
            save_check(playlist, check, library.checks_file)
    return _check(library, check, built.uris)


def update(library: Library, playlist: str, checked: str) -> Check:
    """Change the playlist on Spotify into what the check at `checked` showed, and return its new state.

    Raises `ValueError` and changes nothing if that isn't the last check, or if the playlist or its songs changed since;
    `NotSaved` if the registry or the check can't be saved first, which changes nothing on Spotify either;
    `StoppedPartway` if Spotify stops answering halfway; and one of `client.PROBLEMS` if it can't be asked at all.
    """
    built = _registered(library, playlist)
    with _asking:
        last = load_checks(library.checks_file).get(playlist)
        if not last or last.checked != checked or last.gone or last.expected != built.uris:
            raise ValueError("This isn't the last check any more. Check again to see what would change now")
        if last.found == last.wanted:
            raise ValueError("The playlist is up to date already")
        sp = spotify_client(PLAYLIST_SCOPE, saved_login=True)
        library.own_playlists = (0.0, set())  # ask again: it may just have been deleted
        there = playlist_items(sp, playlist, only_tracks=False) if _is_own(library, sp, playlist) else None
        if there is None or there["spotify_track_uri"].tolist() != last.found:
            with suppress(OSError):  # else the old check stays, and is refused here again
                _forget(library, playlist, last)
            raise ValueError("The playlist on Spotify changed since the check, so nothing was updated. Check again")
        # An era can have been renamed since; the registry follows, as with `refresh_playlists`
        entries = load_registry(library.playlists_file)
        current = [built.entry if entry.id == playlist else entry for entry in entries]
        if current != entries:
            with _saving(library.playlists_file):
                save_registry(current, library.playlists_file)
        # Before the change, so that whatever happens from here on, no check says what isn't true any more
        with _saving(library.checks_file):
            _forget(library, playlist, last)
        try:
            replace_tracks(sp, playlist, last.wanted, built.entry.name)
        except StoppedPartway as problem:
            raise StoppedPartway(
                f"Songs may be missing from the playlist now. Check it again and then update it. {_reason(problem)}"
            ) from problem
        done = PlaylistCheck(now(), last.expected, last.wanted, found=last.wanted, public=last.public)
        with suppress(OSError):  # the update worked; only the page will ask for a new check after a reload
            save_check(playlist, done, library.checks_file)
    return _check(library, done, built.uris)


def make(library: Library, playlist: str, version: str) -> Made:
    """Make a playlist that isn't there yet (an ID from the "Not made yet" ones) and register it. It is public, as
    Spotify makes no others.

    Raises like `update`; `version` is what the page showed, see `PlaylistPage`.
    """
    with _asking:
        one = _possible_one(library, load_registry(library.playlists_file), playlist)
        if one.made:
            raise ValueError("This playlist was made already")
        built = _built(library, one.entry)
        if not built.songs or _version(built) != version:
            raise ValueError("It would have other songs by now. Reload the page to see them")
        sp = spotify_client(PLAYLIST_SCOPE, saved_login=True)
        wanted = playable_releases(sp, built.uris, library.history)
        entry = one.entry
        try:
            url = create_registered_playlist(
                sp,
                library.history,
                entry.name,
                entry.kind,
                entry.source,
                one.description,
                path=library.playlists_file,
                dry_run=False,
                require_private=False,
                tracks=wanted,
            )
        except NotRegistered:
            raise  # its message is complete
        except StoppedPartway as problem:
            # Its message says whether there is something to delete; the reason is at its end
            raise StoppedPartway(
                f"{str(problem).removesuffix(f': {problem.__cause__}')}. {_reason(problem)}"
            ) from problem
        made = str(url).rsplit("/", 1)[-1].partition("?")[0]
        done = PlaylistCheck(now(), built.uris, wanted, found=wanted, public=_is_public(sp, made))
        with suppress(OSError):  # the playlist is there and registered; it only counts as not checked yet
            save_check(made, done, library.checks_file)
    return Made(id=made)


@contextmanager
def _saving(file: Path) -> Iterator[None]:
    """Around saving a file before anything changes on Spotify: raises `NotSaved` if that fails."""
    try:
        yield
    except OSError as error:
        raise NotSaved(
            f"{file.name} couldn't be saved, so nothing was changed on Spotify. Close any program that has it open and "
            f"try again. What went wrong: {error}"
        ) from error


def _reason(problem: StoppedPartway) -> str:
    return explain(problem.__cause__) if isinstance(problem.__cause__, PROBLEMS) else ""


def _forget(library: Library, playlist: str, check: PlaylistCheck) -> None:
    """The check doesn't hold any more; it is only kept to say when it was."""
    save_check(playlist, replace(check, expected=[]), library.checks_file)


def _is_public(sp: spotipy.Spotify, playlist: str) -> bool:
    """Whether everybody can see the playlist; also if that can't be found out, as new ones are public."""
    try:
        return bool(sp.playlist(playlist, fields="public")["public"])
    except PROBLEMS:
        return True


def _possible(library: Library, entries: list[RegisteredPlaylist]) -> Iterator[_Possible]:
    """Every playlist the history and the eras allow, in the order the page shows them."""
    kinds = {entry.kind: entry for entry in reversed(entries)}
    eras = {name: file for name, file in library.era_files.items() if file.exists()}
    across = {"rediscover": "Rediscover", "evergreens": "Evergreens", "obsessions": "Obsessions"}
    for kind, name in across.items():
        source = ""
        if kind != "obsessions":
            if not eras:
                continue
            source = era_source(next(iter(eras.values())), "").removesuffix("#")
        yield _Possible(RegisteredPlaylist(name, f"{NEW}{kind}", kind, source), ABOUT[kind], kinds.get(kind))
    for era_set, file in eras.items():
        for era in music_eras_only(load_eras(file)):
            source = era_source(file, era.name)
            entry = RegisteredPlaylist(era.name, f"{NEW}era:{era_set}:{era.start}", "era", source, era.start, era.end)
            yield _Possible(entry, era.description or ABOUT_ERA, find_registered(entries, "era", source))
    for season in SEASONS:
        entry = RegisteredPlaylist(season, f"{NEW}seasonal:{season}", "seasonal", season)
        yield _Possible(entry, _about(entry), find_registered(entries, "seasonal", season))


def _possible_one(library: Library, entries: list[RegisteredPlaylist], playlist: str) -> _Possible:
    for one in _possible(library, entries):
        if one.entry.id == playlist:
            return one
    raise NotFound("There is no such playlist to make")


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
        public=check.public,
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


def _song(library: Library, uri: str, name: Any = cards.UNKNOWN, artist: Any = cards.UNKNOWN) -> Song:
    """The song with this track; `name` and `artist` are for one that isn't in the history."""
    names, plays = library.once("track names and plays", lambda: _names_and_plays(library))
    if uri in names.index:
        name, artist = names.at[uri, TITLE], names.at[uri, ARTIST]
    return cards.song(Song, library, uri, name, artist, plays.get(library.song_of(uri), 0))


def _names_and_plays(library: Library) -> tuple[pd.DataFrame, dict[str, int]]:
    """The title and artist of each track, and how often its song was played."""
    names = library.music.drop_duplicates("spotify_track_uri").set_index("spotify_track_uri")[[TITLE, ARTIST]]
    names.index = names.index.astype("object")
    counts = counted(library.merged)["spotify_track_uri"].value_counts()
    return names, {str(uri): int(plays) for uri, plays in counts.items()}


def _about(entry: RegisteredPlaylist) -> str:
    if entry.kind == "seasonal":
        return f"Songs that come back every {entry.source}."
    return ABOUT_ERA if entry.kind == "era" else ABOUT.get(entry.kind, "")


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
    return PlaylistCard(
        id=entry.id,
        name=entry.name,
        about=_about(entry),
        made=not entry.id.startswith(NEW),
        song_count=len(built.songs),
        covers=different_covers(built.songs, covers),
        problem=built.problem,
        check=_check(library, check, built.uris) if check else None,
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
