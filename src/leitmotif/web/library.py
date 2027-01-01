"""The history the site shows, loaded once, and what was already calculated from it."""

import datetime as dt
from collections import defaultdict
from collections.abc import Callable, Hashable
from pathlib import Path
from threading import Lock
from typing import Any

import pandas as pd

from leitmotif.credits import credited, written_as
from leitmotif.discovery import Age, first_ages, first_plays, regular_since, song_plays, warmed_up
from leitmotif.eras import DETECTED_ERAS_FILE, ERAS_FILE, Era, load_eras
from leitmotif.export import ARTIST, TITLE, counted
from leitmotif.genres import artist_genres
from leitmotif.localtime import country_zones, local_times
from leitmotif.lookup import song_table
from leitmotif.metadata import artist_uris as credited_artists
from leitmotif.metadata import cache_folder, cached_artists, cached_recordings, cached_tracks
from leitmotif.overview import listening
from leitmotif.periods import Calendar, Period
from leitmotif.pictures import artist_uris, picture_address, saved_picture
from leitmotif.playlists.changing import ProjectPlaylists
from leitmotif.playlists.registry import REGISTRY_FILE
from leitmotif.scoring import play_weights
from leitmotif.sessions import session_plays, sessions_of
from leitmotif.skips import early_skips
from leitmotif.songs import merge_releases

ERA_LABELS = {"detected": "Detected eras", "life": "Life eras"}
ERA_FILES = {"detected": DETECTED_ERAS_FILE, "life": ERAS_FILE}
COVER_SIZE = 480  # pixels
PICTURE_SIZE = 320


class NotFound(LookupError):
    """There is no such song or artist in the history."""


class Library:
    """Raises `ValueError` if the history has no music.

    `music` has the plays with songs merged over the whole history (`songs.merge_releases`), so that a song is the same
    one in every period. On every page a play belongs to when it `started`. Nothing is fetched from
    Spotify's API; covers and pictures are downloaded when first shown, from the addresses in the metadata cache.
    `demo` says that the history is invented (`leitmotif.demo`): every page says so, and playlists can't be changed.
    """

    def __init__(
        self,
        history: pd.DataFrame,
        era_files: dict[str, Path] | None = None,
        playlists_file: Path | None = None,
        demo: bool = False,
    ) -> None:
        self.demo = demo
        self.music = merge_releases(history)
        if self.music.empty:
            raise ValueError("There is no music in this export")
        self.started = self.music["started"].dt.tz_localize(None)
        self.first: dt.date = self.started.min().date()
        self.last: dt.date = self.started.max().date()
        regular = regular_since(self.music)
        self.regular: dt.date = self.first.replace(day=1) if regular is None else regular.date()
        self.months = listening(self.music, "MS")
        self.weights = play_weights(self.music, cached_recordings()["duration_ms"])
        merged_artists = dict(zip(self.music["played_artist"], self.music[ARTIST], strict=True))
        self.artists: dict[str, tuple[str, ...]] = dict(
            zip(self.music["spotify_track_uri"], self.music["artists"], strict=True)
        )  # every artist of each song
        kept = {name for names in self.artists.values() for name in names}
        written = written_as(kept)
        self._artists = {
            old: written.get(old.casefold()) or (old if pd.isna(new) else written.get(new.casefold(), new))
            for old, new in merged_artists.items()
            if pd.notna(old) and old not in kept
        }
        self._songs = dict(zip(self.music["played_uri"], self.music["spotify_track_uri"], strict=True))

        self.era_files = ERA_FILES if era_files is None else era_files
        registry = REGISTRY_FILE if playlists_file is None else playlists_file
        self.playlists = ProjectPlaylists(
            self.music,
            self.weights,
            self.song_of,
            self.era_files,
            registry,
            registry.with_name("playlist-checks.json"),
            demo,
        )
        self._eras: dict[Path, tuple[int, list[Era]]] = {}
        self._results: dict[Hashable, Any] = {}
        self._locks: defaultdict[Path, Lock] = defaultdict(Lock)

        tracks = cached_tracks()
        albums = {uri: track["album"] for uri, track in tracks.items() if track and track.get("album")}
        self._album_of = {uri: str(album["id"]) for uri, album in albums.items() if album.get("id")}
        self._cover_urls = {
            str(album["id"]): url
            for album in albums.values()
            if album.get("id") and (url := picture_address(album.get("images"), COVER_SIZE))
        }
        artists = cached_artists()
        songs = set(self.music["spotify_track_uri"])
        self.song_count = len(songs)
        self.songs_missing = len(songs - tracks.keys())  # without details, so without cover
        played = {uri: tracks.get(uri) for uri in self._songs}  # the cache also has songs from playlists
        self.artists_missing = len(set(credited_artists(played)) - artists.keys())
        self._artist_ids: dict[str, str] = {}
        self._picture_urls: dict[str, str] = {}
        uris = artist_uris(self.music, min_plays=1, tracks=tracks)
        self.genres = artist_genres(uris, artists)
        for name, uri in uris.items():
            artist = artists.get(uri)
            if artist and (url := picture_address(artist.get("images"), PICTURE_SIZE)):
                self._artist_ids[name] = uri.rsplit(":", 1)[-1]
                self._picture_urls[self._artist_ids[name]] = url

    def calendar(self) -> Calendar:
        """The periods there are now: a changed era file counts at once."""
        sets = {name: self._load_eras(file) for name, file in self.era_files.items() if file.exists()}
        return Calendar(self.first, self.last, self.regular, sets)

    def era_set(self, file: Path) -> str | None:
        """The set whose eras are in this file."""
        return next((name for name, known in self.era_files.items() if known == file), None)

    def _load_eras(self, file: Path) -> list[Era]:
        modified = file.stat().st_mtime_ns
        known = self._eras.get(file)
        if known is None or known[0] != modified:
            known = self._eras[file] = (modified, load_eras(file))
        return known[1]

    def plays(self, period: Period) -> pd.DataFrame:
        """The music plays that started in `period`, with one URI, title and artist per song."""
        return self.music[period.contains(self.started)]

    def artist_of(self, name: str) -> str:
        """The artist whose songs these are now, for one whose releases were all merged with somebody else's, or
        whose name is written in another way."""
        return str(self._artists.get(name, name))

    def song_of(self, uri: str) -> str:
        """The URI that stands for this track's song in `plays`."""
        return str(self._songs.get(uri, uri))

    def once[T](self, key: Hashable, calculate: Callable[[], T]) -> T:
        """What `calculate` returned the first time it was asked for with this key. For the results of one page; those
        that several pages need have a name below."""
        if key not in self._results:
            self._results[key] = calculate()
        result: T = self._results[key]
        return result

    @property
    def song_plays(self) -> pd.DataFrame:
        """`discovery.song_plays` of the whole history."""
        return self.once("song plays", lambda: song_plays(self.music))

    @property
    def first_plays(self) -> "pd.Series[pd.Timestamp]":
        """When each song (by URI) was first played for at least 30 seconds, in the whole history."""
        return self.once("first plays", lambda: first_plays(self.song_plays))

    @property
    def first_ages(self) -> dict[str, Age]:
        """How old each song (by URI) was when it was first played, if its release date is known."""
        return self.once("first ages", lambda: first_ages(self.music))

    @property
    def warmed_up(self) -> pd.Timestamp:
        """When songs can be new to you: after 12 months of regular listening."""
        return self.once("warmed up", lambda: warmed_up(self.song_plays))

    @property
    def sessions(self) -> pd.DataFrame:
        """Every listening session."""
        return self.once("sessions", lambda: sessions_of(self.session_plays))

    @property
    def session_plays(self) -> pd.DataFrame:
        """Every play in a listening session, with one URI, title and artist per song."""
        return self.once("session plays", lambda: session_plays(self.music))

    @property
    def local_times(self) -> pd.DataFrame | None:
        """Country and local time of each music play (`localtime.local_times`); None if the export has no countries."""

        def calculate() -> pd.DataFrame | None:
            known = self.music["conn_country"].isin(country_zones().keys()).any()
            return local_times(self.music) if known else None

        return self.once("local times", calculate)

    @property
    def local(self) -> pd.Series | None:
        """When each music play started by the clock on the wall; None if the export has no countries."""
        times = self.local_times
        return None if times is None else times["local"]

    @property
    def skipped(self) -> pd.Series:
        """Whether each music play was skipped."""
        return self.once("skipped", lambda: early_skips(self.music))

    @property
    def song_names(self) -> dict[str, tuple[Any, Any]]:
        """The title and artist of every song, by its URI."""

        def calculate() -> dict[str, tuple[Any, Any]]:
            songs = self.music.drop_duplicates("spotify_track_uri")
            return dict(zip(songs["spotify_track_uri"], zip(songs[TITLE], songs[ARTIST], strict=True), strict=True))

        return self.once("song names", calculate)

    @property
    def artists_with_page(self) -> dict[str, None]:
        """The artists with a page: those with a play that counts."""
        return self.once("artists", lambda: dict.fromkeys(counted(self.music)["artists"].explode().dropna()))

    def credited(self, uri: str, artist: Any) -> list[str]:
        """Every artist of a song (`credits.credited`), written as in your history. `artist` is the export's."""
        if uri in self.artists:
            return list(self.artists[uri])
        known = self.once("artist names", lambda: written_as(self.artists_with_page))
        names = credited(cached_recordings()["artists"].get(uri, ()), artist)
        return list(dict.fromkeys(known.get(name.casefold(), name) for name in names))

    def songs(self, period: Period) -> pd.DataFrame:
        """Every song played in `period` (`lookup.song_table`), most played first."""
        return self.once(("song table", period.start, period.end), lambda: song_table(self.plays(period)))

    def top_cover(self, period: Period) -> str | None:
        """Where the site has the cover of the song played most in `period`, which colours the page."""
        uris = self.songs(period)["spotify_track_uri"]
        return None if uris.empty else self.cover_address(uris.iloc[0])

    def cover_address(self, uri: str) -> str | None:
        """Where the site has the cover of a track's album, if Spotify has one."""
        album = self._album_of.get(uri)
        return f"/covers/{album}" if album in self._cover_urls else None

    def picture_address(self, artist: str) -> str | None:
        """Where the site has an artist's picture, if Spotify has one."""
        found = self._artist_ids.get(artist)
        return f"/pictures/{found}" if found else None

    def cover(self, album: str) -> Path | None:
        """The file with an album's cover, downloaded if it isn't there yet."""
        return self._saved(self._cover_urls.get(album), "album-covers", album, COVER_SIZE)

    def picture(self, artist: str) -> Path | None:
        """The file with an artist's picture, downloaded if it isn't there yet."""
        return self._saved(self._picture_urls.get(artist), f"artist-pictures-{PICTURE_SIZE}", artist, PICTURE_SIZE)

    def _saved(self, url: str | None, folder: str, name: str, size: int) -> Path | None:
        if url is None:  # also for any name that isn't an ID from the cache, so `name` is safe in a path
            return None
        file = cache_folder() / folder / f"{name}.webp"
        with self._locks[file]:  # a page can ask for the same one twice at once
            return saved_picture(url, file, size)
