"""Spotify Web API clients, configured from the environment or `.env`."""

import os

import spotipy
from dotenv import load_dotenv
from spotipy.cache_handler import CacheFileHandler, MemoryCacheHandler
from spotipy.oauth2 import SpotifyClientCredentials, SpotifyOAuth

from leitmotif.paths import REPO_ROOT

DEFAULT_REDIRECT_URI = "http://127.0.0.1:8888/callback"
TOKEN_CACHE = REPO_ROOT / ".spotify_token_cache"


def spotify_credentials() -> tuple[str, str]:
    """SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET from the environment or `.env`."""
    load_dotenv(REPO_ROOT / ".env")
    return os.environ["SPOTIFY_CLIENT_ID"], os.environ["SPOTIFY_CLIENT_SECRET"]


def spotify_client(scope: str | None = None) -> spotipy.Spotify:
    """A Spotify client.

    Without `scope`: app-only access (client credentials), enough for public catalogue data.
    With `scope` (e.g. "playlist-modify-private"): user login via OAuth. The redirect URI comes from
    SPOTIFY_REDIRECT_URI and must be registered in the Spotify app; the token is cached in the repo root.
    """
    client_id, client_secret = spotify_credentials()
    if scope is None:
        # App tokens are short-lived; keep them in memory instead of a .cache file in the working directory
        auth = SpotifyClientCredentials(
            client_id=client_id, client_secret=client_secret, cache_handler=MemoryCacheHandler()
        )
    else:
        auth = SpotifyOAuth(
            client_id=client_id,
            client_secret=client_secret,
            redirect_uri=os.environ.get("SPOTIFY_REDIRECT_URI", DEFAULT_REDIRECT_URI),
            scope=scope,
            cache_handler=CacheFileHandler(cache_path=str(TOKEN_CACHE)),
        )
    return spotipy.Spotify(auth_manager=auth)
