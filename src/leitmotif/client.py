"""Spotify Web API clients, configured from the environment or `.env`."""

import datetime as dt
import os
from typing import Any

import requests
import spotipy
from dotenv import load_dotenv
from requests.adapters import HTTPAdapter
from spotipy.cache_handler import CacheFileHandler, MemoryCacheHandler
from spotipy.oauth2 import SpotifyClientCredentials, SpotifyOAuth, SpotifyOauthError
from spotipy.util import Retry
from urllib3 import BaseHTTPResponse

from leitmotif.paths import REPO_ROOT

DEFAULT_REDIRECT_URI = "http://127.0.0.1:8888/callback"
TOKEN_CACHE = REPO_ROOT / ".spotify_token_cache"
MAX_WAIT_S = 60  # wait this long when Spotify says to slow down; give up if it asks for more


class RateLimited(RuntimeError):
    """Spotify accepts no more requests for a while (`seconds`), e.g. because the app's quota is used up."""

    def __init__(self, seconds: int) -> None:
        self.seconds = seconds
        self.until = dt.datetime.now().astimezone() + dt.timedelta(seconds=seconds)
        super().__init__(f"Spotify's request limit is reached; try again after {self.until:%Y-%m-%d %H:%M}")


class NoSpotifyApp(RuntimeError):
    """The client ID or secret of your Spotify app isn't known; the message says what to do."""


class NoLogin(RuntimeError):
    """There is no saved Spotify login that can be used; the message says what to do."""

    def __init__(self) -> None:
        super().__init__("You aren't logged in to Spotify; run notebooks/playlist_cleanup.ipynb, which logs you in")


class OnlyADemo(RuntimeError):
    """The history is invented, so nothing may be asked from or changed on Spotify."""

    def __init__(self) -> None:
        super().__init__("This is a demo with invented songs, so nothing is asked from Spotify")


# What can go wrong when asking Spotify for something; `explain` puts it in words
PROBLEMS = (
    NoSpotifyApp,
    NoLogin,
    OnlyADemo,
    RateLimited,
    SpotifyOauthError,
    spotipy.SpotifyException,
    requests.RequestException,
)


def explain(problem: Exception) -> str:
    """What one of the `PROBLEMS` means and what to do about it."""
    if isinstance(problem, SpotifyOauthError):
        return "Spotify doesn't accept the client ID and secret in .env; copy them again from the app's settings"
    if isinstance(problem, spotipy.SpotifyException):
        hint = " (does the app's owner have Spotify Premium? It is required)" if problem.http_status == 403 else ""
        return f"Spotify refused the request: {problem.msg.strip()}{hint}"
    if isinstance(problem, requests.RequestException):
        return "Can't reach Spotify; check your internet connection"
    return str(problem)


class _ShortRetry(Retry):  # type: ignore[misc]  # spotipy has no type hints
    """Spotipy's retries, but without sleeping through a long wait, which can take hours, and without repeating a
    request that adds something when Spotify may have done it already."""

    def is_retry(self, method: str, status_code: int, has_retry_after: bool = False) -> bool:
        if method.upper() == "POST" and status_code != 429:
            return False
        return bool(super().is_retry(method, status_code, has_retry_after))

    def increment(
        self,
        method: str | None = None,
        url: str | None = None,
        response: BaseHTTPResponse | None = None,
        *args: Any,
        **kwargs: Any,
    ) -> Retry:
        wait = response.headers.get("Retry-After", "") if response is not None else ""
        if response is not None and response.status == 429 and wait.isdigit() and int(wait) > MAX_WAIT_S:
            raise RateLimited(int(wait))
        return super().increment(method, url, response, *args, **kwargs)


class _SavedLogin(SpotifyOAuth):  # type: ignore[misc]  # spotipy has no type hints
    """The login saved earlier. Without one that works it raises `NoLogin`, where spotipy would open a browser and
    wait for you."""

    def get_auth_response(self, open_browser: bool | None = None) -> str:
        raise NoLogin

    def refresh_access_token(self, refresh_token: str) -> Any:
        try:
            return super().refresh_access_token(refresh_token)
        except SpotifyOauthError as error:
            if error.error == "invalid_grant":  # the login was withdrawn or has expired
                raise NoLogin from error
            raise


def _session() -> requests.Session:
    """Like the session spotipy makes itself, with `_ShortRetry`."""
    retry = _ShortRetry(
        total=3,
        connect=None,
        read=False,
        status=3,
        allowed_methods=frozenset(["GET", "POST", "PUT", "DELETE"]),
        backoff_factor=0.3,
        status_forcelist=spotipy.Spotify.default_retry_codes,
    )
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry))
    return session


def spotify_credentials() -> tuple[str, str]:
    """SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET from `.env` or, if not there, the environment. Raises `NoSpotifyApp`
    if one is missing or empty."""
    load_dotenv(REPO_ROOT / ".env", override=True)  # so a corrected .env counts without a restart
    client_id, client_secret = (
        os.environ.get(name, "").strip() for name in ("SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET")
    )
    if client_id and client_secret:
        return client_id, client_secret
    if (REPO_ROOT / ".env").exists():
        todo = "is empty or missing in .env; fill it in"
    elif (REPO_ROOT / ".env.txt").exists():
        todo = "is missing: your file is called .env.txt, though Windows may hide the .txt; rename it to .env"
    else:
        todo = "is missing; copy .env.example to .env and fill it in"
    name = "SPOTIFY_CLIENT_SECRET" if client_id else "SPOTIFY_CLIENT_ID"
    raise NoSpotifyApp(f"{name} {todo}, see step 2 of notebooks/getting_started.ipynb")


def spotify_client(scope: str | None = None, saved_login: bool = False) -> spotipy.Spotify:
    """A Spotify client.

    Without `scope`: app-only access (client credentials), enough for public catalogue data.
    With `scope` (e.g. "playlist-modify-private"): user login via OAuth. The redirect URI comes from
    SPOTIFY_REDIRECT_URI and must be registered in the Spotify app; the token is cached in the repo root.
    With `saved_login` too, only a login saved earlier is used: requests raise `NoLogin` instead of starting a new one.
    Raises `NoSpotifyApp` without an app's ID and secret, and `RateLimited` instead of waiting when Spotify asks
    for more than a minute.
    """
    client_id, client_secret = spotify_credentials()
    if scope is None:
        # App tokens are short-lived; keep them in memory instead of a .cache file in the working directory
        auth = SpotifyClientCredentials(
            client_id=client_id, client_secret=client_secret, cache_handler=MemoryCacheHandler()
        )
    else:
        auth = (_SavedLogin if saved_login else SpotifyOAuth)(
            client_id=client_id,
            client_secret=client_secret,
            redirect_uri=os.environ.get("SPOTIFY_REDIRECT_URI", DEFAULT_REDIRECT_URI),
            scope=scope,
            cache_handler=CacheFileHandler(cache_path=str(TOKEN_CACHE)),
        )
    return spotipy.Spotify(auth_manager=auth, requests_session=_session())
