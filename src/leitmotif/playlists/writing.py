"""Writing playlists to Spotify: creating them, replacing their tracks, and one playlist per era."""

from dataclasses import dataclass

import pandas as pd
import requests
import spotipy
from spotipy.oauth2 import SpotifyOauthError

from leitmotif.client import NoLogin, RateLimited
from leitmotif.era_ranking import Ranking, era_ranking
from leitmotif.eras import Era
from leitmotif.export import filter_by_date, tracks_only
from leitmotif.playlists.reading import playlist_track_uris
from leitmotif.playlists.releases import playable_releases
from leitmotif.scoring import listening_weights
from leitmotif.songs import merge_releases

ADD_BATCH_SIZE = 100  # API maximum for adding items to a playlist
# Modify to create and update playlists; read-private to find your own private playlists by name.
PLAYLIST_SCOPE = "playlist-modify-public playlist-modify-private playlist-read-private"
SPOTIFY_ERRORS = (spotipy.SpotifyException, SpotifyOauthError, requests.RequestException, NoLogin, RateLimited)


class StoppedPartway(RuntimeError):
    """Spotify couldn't be reached halfway through a change. `advice` says what happened and what to do; the message
    ends with the `error` too, if given."""

    def __init__(self, advice: str, error: Exception | None = None) -> None:
        self.advice = advice
        super().__init__(advice if error is None else f"{advice}: {error}")


@dataclass(frozen=True)
class NewPlaylist:
    """A playlist that was just made on Spotify."""

    id: str
    url: str


def create_playlist(
    sp: spotipy.Spotify,
    track_uris: list[str],
    name: str,
    description: str = "",
    public: bool = False,
    dry_run: bool = True,
    require_private: bool = True,
) -> NewPlaylist | None:
    """Create a playlist in the logged-in user's account with the tracks in the given order.

    With `dry_run` (the default) nothing is created or returned. Spotify may create a playlist public even when asked
    for a private one, so a private playlist is set private again after creation; if it still isn't, the empty
    playlist is deleted again and an error is raised, or with `require_private=False` a warning is printed and the
    playlist is filled anyway (make it private in the Spotify app). If Spotify can't be reached partway, the playlist
    is deleted again too, so trying again doesn't leave two; `StoppedPartway` says so.
    """
    if not track_uris:
        raise ValueError(f"No tracks for playlist {name!r}")
    if dry_run:
        print(f"[dry run] would create {name!r} with {len(track_uris)} tracks")
        return None
    try:
        playlist = sp.current_user_playlist_create(name, public=public, description=description)
    except (requests.RequestException, spotipy.SpotifyException) as error:
        if isinstance(error, spotipy.SpotifyException) and error.http_status < 500:
            raise  # refused, so there is no playlist
        raise StoppedPartway(
            f"Spotify didn't confirm that it made {name!r}; if there is an empty playlist with that name in the "
            f"Spotify app, delete it before you try again",
            error,
        ) from error
    new = NewPlaylist(str(playlist["id"]), str(playlist["external_urls"]["spotify"]))
    try:
        if not public:
            sp.playlist_change_details(new.id, public=False)
            still_public = sp.playlist(new.id, fields="public")["public"]
            if still_public and require_private:
                _delete_new(sp, new, f"Spotify made {name!r} public")
                raise RuntimeError(
                    f"Spotify made {name!r} public, so it was deleted again. To create it anyway and make it private "
                    "in the Spotify app, use require_private=False"
                )
            if still_public:
                print(f"Warning: Playlist {name!r} is still public: {new.url} (make it private in the Spotify app)")
        for i in range(0, len(track_uris), ADD_BATCH_SIZE):
            sp.playlist_add_items(new.id, track_uris[i : i + ADD_BATCH_SIZE])
    except SPOTIFY_ERRORS as error:
        _delete_new(sp, new, f"Creating {name!r} stopped partway ({error})")
        raise StoppedPartway(f"Creating {name!r} stopped partway, so it was deleted again; try again", error) from error
    print(f"Created {name!r} with {len(track_uris)} tracks: {new.url}")
    return new


def _delete_new(sp: spotipy.Spotify, new: NewPlaylist, problem: str) -> None:
    """Delete a playlist that was just created; if that fails, the error says so, with its address."""
    try:
        sp.current_user_unfollow_playlist(new.id)  # Spotify's way to delete your own playlist
    except SPOTIFY_ERRORS as error:
        raise StoppedPartway(f"{problem}, and deleting it failed; delete it in the Spotify app: {new.url}") from error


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


def update_playlist(
    sp: spotipy.Spotify, playlist_id: str, track_uris: list[str], dry_run: bool = True, name: str = ""
) -> PlaylistDiff:
    """Replace the tracks of an existing playlist, keeping its id, URL, name and visibility.

    With `dry_run` (the default) nothing changes; the returned diff says what would. If Spotify can't be reached
    partway, songs can be missing until it is run again; the error says so, with the playlist's `name` if given.
    """
    if not track_uris:
        raise ValueError(f"No tracks for playlist {playlist_id!r}")
    diff = playlist_diff(playlist_track_uris(sp, playlist_id), track_uris)
    if dry_run or diff.unchanged:
        return diff
    replace_tracks(sp, playlist_id, track_uris, name)
    return diff


def replace_tracks(sp: spotipy.Spotify, playlist_id: str, track_uris: list[str], name: str = "") -> None:
    """Give a playlist exactly these tracks, without looking at what is in it. Raises `StoppedPartway` like
    `update_playlist`."""
    if not track_uris:
        raise ValueError(f"No tracks for playlist {name or playlist_id!r}")
    try:
        sp.playlist_replace_items(playlist_id, track_uris[:ADD_BATCH_SIZE])
        for i in range(ADD_BATCH_SIZE, len(track_uris), ADD_BATCH_SIZE):
            sp.playlist_add_items(playlist_id, track_uris[i : i + ADD_BATCH_SIZE])
    except SPOTIFY_ERRORS as error:
        raise StoppedPartway(
            f"Updating {name or playlist_id} stopped partway, so songs may be missing from it; run it again to "
            f"repair it",
            error,
        ) from error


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
    plays = merge_releases(history) if ranking == "score" else history
    urls: dict[str, str | None] = {}
    for era in eras:
        streams = filter_by_date(tracks_only(history), era.start, era.end)
        description = era.description or f"Start date: {era.start} | End date: {era.end} | Streams: {len(streams)}"
        uris = era_ranking(plays, era, limit, ranking, weights)["spotify_track_uri"].tolist()
        uris = playable_releases(sp, uris, history)
        new = create_playlist(
            sp, uris, era.name, description, public=public, dry_run=dry_run, require_private=require_private
        )
        urls[era.name] = new.url if new else None
    return urls
