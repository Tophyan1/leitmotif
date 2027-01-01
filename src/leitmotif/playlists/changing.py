"""Keeping this project's playlists as they should be: what each should have now, checking that against Spotify,
updating one to what the check showed, and making those that aren't there yet, by the rules of ADR 0013."""

import hashlib
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Lock

import pandas as pd
import spotipy

from leitmotif.client import PROBLEMS, OnlyADemo, spotify_client
from leitmotif.eras import load_eras, music_eras_only
from leitmotif.periods import era_id
from leitmotif.playlists.checking import PlaylistCheck, check_playlist, load_checks, now, save_check
from leitmotif.playlists.got_away import next_hand
from leitmotif.playlists.kinds import KINDS
from leitmotif.playlists.reading import own_playlists, playlist_items
from leitmotif.playlists.refresh import create_registered_playlist, playlist_tracks_for, with_playable_songs
from leitmotif.playlists.registry import (
    RegisteredPlaylist,
    current_entry,
    era_source,
    find_registered,
    load_registry,
    save_registry,
)
from leitmotif.playlists.releases import playable_releases
from leitmotif.playlists.writing import PLAYLIST_SCOPE, StoppedPartway, replace_tracks

OWN_KEPT_S = 60  # checking all playlists doesn't ask for the list of your playlists each time
NEW = "new:"  # starts the ID of a playlist that isn't made yet
# One check or change at a time in the whole program, so pressing twice can't make two playlists
_asking = Lock()


class NoSuchPlaylist(LookupError):
    """This project didn't make a playlist with this ID, or can't make it."""


class NotSaved(RuntimeError):
    """A file couldn't be saved, and because of that nothing was changed on Spotify; the message says so."""


@dataclass(frozen=True)
class Built:
    """A playlist with its era's current name and dates, and the tracks it should have now; or without tracks, and the
    `problem`."""

    entry: RegisteredPlaylist
    uris: list[str]
    problem: str | None = None

    @property
    def version(self) -> str:
        """Another one whenever the tracks change."""
        return hashlib.sha256("\n".join(self.uris).encode()).hexdigest()[:16]


@dataclass(frozen=True)
class Possible:
    """A playlist this project can make: its `entry` with a made-up ID, the text it gets on Spotify, and the entry of
    the one that was made, if any."""

    entry: RegisteredPlaylist
    description: str
    made: RegisteredPlaylist | None


class ProjectPlaylists:
    """The playlists this project made or could make from a history. Only `check`, `find_playable`, `update` and `make`
    ask Spotify, with the login that was saved, and only the last two change something there. They have no dry run:
    `update` needs a check and `make` a version, which show what they will do.

    `music` has its songs merged (`songs.merge_releases`), with a weight for each play in `weights`; `song_of` gives all
    releases of a song the same URI. `era_files` are the files with eras by the name of their set, `registry_file` says
    which playlists were made, and `checks_file` keeps the last check of each. In a `demo` those four
    raise `OnlyADemo`, as the saved login is for a real account.
    """

    def __init__(
        self,
        music: pd.DataFrame,
        weights: pd.Series,
        song_of: Callable[[str], str],
        era_files: dict[str, Path],
        registry_file: Path,
        checks_file: Path,
        demo: bool = False,
    ) -> None:
        self._music = music
        self._weights = weights
        self._song_of = song_of
        self._era_files = era_files
        self._registry_file = registry_file
        self._checks_file = checks_file
        self._demo = demo
        self._built: dict[tuple[RegisteredPlaylist, int], Built] = {}
        self._sources: dict[str, list[str]] = {}
        # Of those to make, by made-up ID: the songs Spotify can't play, and the version without them
        self._asked: dict[str, tuple[tuple[str, ...], str]] = {}
        self._own: set[str] = set()  # the IDs of the playlists in the account
        self._own_until = 0.0  # by `time.monotonic`

    def entries(self) -> list[RegisteredPlaylist]:
        """The playlists that were made. Raises `files.UnreadableFile` if something is wrong with the registry."""
        return load_registry(self._registry_file)

    def checks(self) -> dict[str, PlaylistCheck]:
        """The last check of each playlist, by its ID."""
        return load_checks(self._checks_file)

    def registered(self, playlist: str) -> Built:
        """The playlist with this Spotify ID."""
        for entry in self.entries():
            if entry.id == playlist:
                return self.built(entry)
        raise NoSuchPlaylist("This project didn't make a playlist with that ID")

    def built(self, entry: RegisteredPlaylist) -> Built:
        """What this playlist should be now. Only kept until the eras it is made from change."""
        try:
            uses_eras = entry.kind in KINDS and KINDS[entry.kind].uses_eras
            key = (entry, entry.eras_file.stat().st_mtime_ns if uses_eras else 0)
            if key not in self._built:
                current = current_entry(entry)
                self._built[key] = Built(current, playlist_tracks_for(current, self._music, self._weights))
            return self._built[key]
        except FileNotFoundError:
            return Built(entry, [], f"The file with its eras, {entry.eras_file.name}, is missing.")
        except (KeyError, ValueError, NotImplementedError) as problem:
            return Built(entry, [], f"Its songs can't be worked out: {problem.args[0]}")

    def possible(self) -> Iterator[Possible]:
        """Every playlist the history and the eras allow, made or not, in the order the website shows them."""
        entries = self.entries()
        made = {entry.kind: entry for entry in reversed(entries)}
        eras = {name: file for name, file in self._era_files.items() if file.exists()}
        for kind, its in KINDS.items():
            if not its.name or (its.uses_eras and not eras):
                continue
            source = era_source(next(iter(eras.values())), "").removesuffix("#") if its.uses_eras else ""
            left_out, _ = self._asked.get(f"{NEW}{kind}", ((), ""))
            entry = RegisteredPlaylist(its.name, f"{NEW}{kind}", kind, source, left_out=left_out)
            yield Possible(entry, about(entry), made.get(kind))
        for era_set, file in eras.items():
            for era in music_eras_only(load_eras(file)):
                source = era_source(file, era.name)
                entry = RegisteredPlaylist(
                    era.name, f"{NEW}{era_id(era_set, era.start)}", "era", source, era.start, era.end
                )
                yield Possible(entry, era.description or about(entry), find_registered(entries, "era", source))
        for kind, its in KINDS.items():
            for source in self._sources_of(kind):
                entry = RegisteredPlaylist(its.name_of(source), f"{NEW}{kind}:{source}", kind, source)
                yield Possible(entry, about(entry), find_registered(entries, kind, source))

    def _sources_of(self, kind: str) -> list[str]:
        """What there can be a playlist of this kind for, besides eras."""
        its = KINDS[kind]
        if not its.sources_in:
            return list(its.sources)
        if kind not in self._sources:
            self._sources[kind] = its.sources_in(self._music)
        return self._sources[kind]

    def possible_one(self, playlist: str) -> Possible:
        """The one with this made-up ID."""
        for one in self.possible():
            if one.entry.id == playlist:
                return one
        raise NoSuchPlaylist("There is no such playlist to make")

    def must_ask(self, built: Built) -> bool:
        """Whether Spotify has to say first which of these songs it can play, before the playlist can be made."""
        new = built.entry.id.startswith(NEW) and KINDS[built.entry.kind].only_playable
        return new and self._asked.get(built.entry.id, ((), ""))[1] != built.version

    def find_playable(self, playlist: str) -> None:
        """Ask Spotify which songs of a playlist that isn't made yet (a made-up ID) it can play, and give the places of
        the others to the next best. This holds until the program ends or the songs change. Changes nothing on Spotify.

        Raises `ValueError` if it is made already, or doesn't leave out songs, and one of `client.PROBLEMS`.
        """
        with _asking:
            one = self.possible_one(playlist)
            if one.made or not KINDS[one.entry.kind].only_playable:
                raise ValueError("There is nothing to ask for this playlist. Reload the page")
            built = self.built(one.entry)
            if not built.uris:
                raise ValueError(built.problem or "There are no songs for this playlist")
            entry = with_playable_songs(self._spotify(), built.entry, self._music, self._weights)
            self._asked[playlist] = (entry.left_out, self.built(entry).version)

    def check(self, playlist: str) -> PlaylistCheck:
        """Compare the playlist with this ID with Spotify now, and keep the result. Changes nothing on Spotify.

        If it only has songs Spotify can play, the registry keeps which those are now.

        Raises one of `client.PROBLEMS` if Spotify can't be asked, `ValueError` if the playlist's songs aren't known,
        and `NotSaved` if the result can't be kept.
        """
        with _asking:
            built = self.registered(playlist)
            if not built.uris:
                raise ValueError(built.problem or "There are no songs for this playlist")
            last = self.checks().get(playlist)
            sp = self._spotify()
            if self._is_own(sp, playlist):
                entry = with_playable_songs(sp, built.entry, self._music, self._weights)
                if entry.left_out != built.entry.left_out:
                    self._save(entry)
                    built = self.built(entry)
                check = check_playlist(sp, playlist, built.uris, self._music, self._song_of)
                if last and last.public:
                    check = replace(check, public=_is_public(sp, playlist))
            else:
                check = PlaylistCheck(checked=now(), expected=built.uris, gone=True)
            with _saving(self._checks_file):
                save_check(playlist, check, self._checks_file)
        return check

    def update(self, playlist: str, checked: str) -> PlaylistCheck:
        """Change the playlist on Spotify into what the check at `checked` showed, and return its new state.

        Raises `ValueError` and changes nothing if that isn't the last check, or if the playlist or its songs changed
        since; `NotSaved` if the registry or the check can't be saved first, which changes nothing on Spotify either;
        `StoppedPartway` if Spotify stops answering halfway; and one of `client.PROBLEMS` if it can't be asked at all.
        """
        with _asking:
            built = self.registered(playlist)
            last = self.checks().get(playlist)
            if not last or last.checked != checked or last.gone or last.expected != built.uris:
                raise ValueError("This isn't the last check any more. Check again to see what would change now")
            if last.found == last.wanted:
                raise ValueError("The playlist is up to date already")
            sp = self._spotify()
            self._own_until = 0.0  # ask again: it may just have been deleted
            there = playlist_items(sp, playlist, only_tracks=False) if self._is_own(sp, playlist) else None
            if there is None or there["spotify_track_uri"].tolist() != last.found:
                with suppress(OSError):  # else the old check stays, and is refused here again
                    self._forget(playlist, last)
                raise ValueError("The playlist on Spotify changed since the check, so nothing was updated. Check again")
            # An era can have been renamed since; the registry follows, as with `refresh_playlists`
            self._save(built.entry)
            # Before the change, so that whatever happens from here on, no check says what isn't true any more
            with _saving(self._checks_file):
                self._forget(playlist, last)
            try:
                replace_tracks(sp, playlist, last.wanted, built.entry.name)
            except StoppedPartway as problem:
                raise StoppedPartway(
                    "Songs may be missing from the playlist now. Check it again and then update it"
                ) from problem.__cause__
            done = PlaylistCheck(now(), last.expected, last.wanted, found=last.wanted, public=last.public)
            with suppress(OSError):  # the update worked; it only counts as not checked since
                save_check(playlist, done, self._checks_file)
        return done

    def make(self, playlist: str, version: str) -> RegisteredPlaylist:
        """Make a playlist that isn't there yet (a made-up ID, see `possible`) and register it. It is public, as Spotify
        makes no others.

        Raises like `update`, and `refresh.NotRegistered`; `version` is the `Built.version` that was shown.
        """
        with _asking:
            one = self.possible_one(playlist)
            if one.made:
                raise ValueError("This playlist was made already")
            built = self.built(one.entry)
            if not built.uris or built.version != version:
                raise ValueError("It would have other songs by now. Reload the page to see them")
            if self.must_ask(built):
                raise ValueError("First ask Spotify which of its songs can be played. Reload the page to do that")
            sp = self._spotify()
            wanted = playable_releases(sp, built.uris, self._music)
            made = create_registered_playlist(
                sp,
                self._music,
                one.entry.name,
                one.entry.kind,
                one.entry.source,
                one.description,
                path=self._registry_file,
                dry_run=False,
                require_private=False,
                tracks=wanted,
                songs=tuple(built.uris) if KINDS[one.entry.kind].pool else (),
                left_out=one.entry.left_out,
            )
            assert made is not None  # only a dry run makes none
            done = PlaylistCheck(now(), built.uris, wanted, found=wanted, public=_is_public(sp, made.id))
            with suppress(OSError):  # the playlist is there and registered; it only counts as not checked yet
                save_check(made.id, done, self._checks_file)
        return made

    def deal(self, playlist: str, version: str) -> None:
        """Give a playlist with a random hand of songs the next ones. Only the registry changes, and nothing on Spotify:
        that takes a check and an update, as always.

        `version` is the `Built.version` that was shown, so that pressing twice deals once. Raises `ValueError` if it
        has other songs by now, or if there are no others to deal, and `NotSaved`.
        """
        with _asking:
            built = self.registered(playlist)
            pool = KINDS[built.entry.kind].pool if built.entry.kind in KINDS else None
            if not pool:
                raise ValueError("This playlist isn't dealt: its songs follow from your history")
            if built.problem:
                raise ValueError(built.problem)
            if built.version != version:
                raise ValueError("It has other songs by now. Reload the page to see them")
            # A new export can have made another release the one that stands for a song
            hand, dealt = ([self._song_of(uri) for uri in uris] for uris in (built.uris, built.entry.dealt))
            songs, before = next_hand(pool(built.entry, self._music, self._weights), hand, dealt)
            self._save(replace(built.entry, songs=tuple(songs), dealt=tuple(before)))

    def _save(self, entry: RegisteredPlaylist) -> None:
        """Keep a playlist that changed in the registry. Raises `NotSaved`."""
        entries = self.entries()
        current = [entry if one.id == entry.id else one for one in entries]
        if current != entries:
            with _saving(self._registry_file):
                save_registry(current, self._registry_file)

    def _spotify(self) -> spotipy.Spotify:
        if self._demo:
            raise OnlyADemo
        return spotify_client(PLAYLIST_SCOPE, saved_login=True)

    def _is_own(self, sp: spotipy.Spotify, playlist: str) -> bool:
        """Whether the playlist is in the account. Spotify still answers for deleted ones, but no longer lists them."""
        if time.monotonic() > self._own_until or playlist not in self._own:
            self._own = {one for same_name in own_playlists(sp).values() for one in same_name}
            self._own_until = time.monotonic() + OWN_KEPT_S
        return playlist in self._own

    def _forget(self, playlist: str, check: PlaylistCheck) -> None:
        """The check doesn't hold any more; it is only kept to say when it was."""
        save_check(playlist, replace(check, expected=[]), self._checks_file)


def about(entry: RegisteredPlaylist) -> str:
    """What the playlist is, in a sentence."""
    return KINDS[entry.kind].describe(entry.source) if entry.kind in KINDS else ""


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


def _is_public(sp: spotipy.Spotify, playlist: str) -> bool:
    """Whether everybody can see the playlist; also if that can't be found out, as new ones are public."""
    try:
        return bool(sp.playlist(playlist, fields="public")["public"])
    except PROBLEMS:
        return True
