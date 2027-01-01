"""The covers and artists' pictures the site shows, from the addresses in the metadata cache."""

from collections import defaultdict
from collections.abc import Mapping
from pathlib import Path
from threading import Lock

from leitmotif.metadata import Artist, Track, cache_folder
from leitmotif.pictures import picture_address, saved_picture

COVER_SIZE = 480  # pixels
PICTURE_SIZE = 320
COVERS, PICTURES = "album-covers", f"artist-pictures-{PICTURE_SIZE}"  # folders in the cache


class Pictures:
    """Each is downloaded when first shown, and kept in the cache. `tracks` and `artists` are what Spotify said about
    them, by URI, and `artist_uris` has the URI of each artist's name."""

    def __init__(
        self,
        tracks: Mapping[str, Track | None],
        artists: Mapping[str, Artist | None],
        artist_uris: Mapping[str, str],
    ) -> None:
        albums = {uri: track["album"] for uri, track in tracks.items() if track and track.get("album")}
        self._album_of = {uri: str(album["id"]) for uri, album in albums.items() if album.get("id")}
        self._cover_urls = {
            str(album["id"]): url
            for album in albums.values()
            if album.get("id") and (url := picture_address(album.get("images"), COVER_SIZE))
        }
        self._artist_ids: dict[str, str] = {}
        self._picture_urls: dict[str, str] = {}
        for name, uri in artist_uris.items():
            artist = artists.get(uri)
            if artist and (url := picture_address(artist.get("images"), PICTURE_SIZE)):
                self._artist_ids[name] = uri.rsplit(":", 1)[-1]
                self._picture_urls[self._artist_ids[name]] = url
        self._locks: defaultdict[Path, Lock] = defaultdict(Lock)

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
        return self._saved(self._cover_urls.get(album), COVERS, album, COVER_SIZE)

    def picture(self, artist: str) -> Path | None:
        """The file with an artist's picture, downloaded if it isn't there yet."""
        return self._saved(self._picture_urls.get(artist), PICTURES, artist, PICTURE_SIZE)

    def _saved(self, url: str | None, folder: str, name: str, size: int) -> Path | None:
        if url is None:  # also for any name that isn't an ID from the cache, so `name` is safe in a path
            return None
        file = cache_folder() / folder / f"{name}.webp"
        with self._locks[file]:  # a page can ask for the same one twice at once
            return saved_picture(url, file, size)
