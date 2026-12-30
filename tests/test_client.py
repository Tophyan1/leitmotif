import pytest
import requests
from spotipy.cache_handler import MemoryCacheHandler
from spotipy.oauth2 import SpotifyClientCredentials, SpotifyOAuth, SpotifyOauthError
from urllib3.exceptions import ProtocolError, ReadTimeoutError

from leitmotif import client
from leitmotif.client import DEFAULT_REDIRECT_URI, NoLogin, _ShortRetry, spotify_client


@pytest.fixture(autouse=True)
def app(tmp_path, monkeypatch):
    """A made-up Spotify app, without the real `.env` and login token."""
    monkeypatch.setattr(client, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(client, "TOKEN_CACHE", tmp_path / "token")
    monkeypatch.setenv("SPOTIFY_CLIENT_ID", "id")
    monkeypatch.setenv("SPOTIFY_CLIENT_SECRET", "secret")
    monkeypatch.delenv("SPOTIFY_REDIRECT_URI", raising=False)


def test_without_scope_there_is_no_login_and_no_token_file():
    auth = spotify_client().auth_manager
    assert isinstance(auth, SpotifyClientCredentials)
    assert (auth.client_id, auth.client_secret) == ("id", "secret")
    assert isinstance(auth.cache_handler, MemoryCacheHandler)


def test_a_scope_means_login_with_a_kept_token(tmp_path, monkeypatch):
    auth = spotify_client("playlist-modify-private").auth_manager
    assert isinstance(auth, SpotifyOAuth)
    assert auth.scope == "playlist-modify-private"
    assert auth.redirect_uri == DEFAULT_REDIRECT_URI
    auth.cache_handler.save_token_to_cache({"access_token": "t"})
    assert (tmp_path / "token").exists()

    monkeypatch.setenv("SPOTIFY_REDIRECT_URI", "http://127.0.0.1:9999/callback")
    assert spotify_client("playlist-modify-private").auth_manager.redirect_uri == "http://127.0.0.1:9999/callback"


@pytest.mark.parametrize("scope", [None, "playlist-modify-private"])
def test_every_client_gives_up_on_long_waits(scope):
    retry = spotify_client(scope)._session.get_adapter("https://api.spotify.com").max_retries
    assert isinstance(retry, _ShortRetry)


SAVED = {"access_token": "t", "refresh_token": "r", "scope": "playlist-modify-private"}


@pytest.mark.parametrize("token", [None, SAVED | {"scope": "user-read-email", "expires_at": 9e9}])
def test_a_saved_login_never_starts_a_new_one(token):
    sp = spotify_client("playlist-modify-private", saved_login=True)
    if token:
        sp.auth_manager.cache_handler.save_token_to_cache(token)
    with pytest.raises(NoLogin, match="playlist_cleanup"):
        sp.current_user()


@pytest.mark.parametrize(("error", "raised"), [("invalid_grant", NoLogin), ("invalid_client", SpotifyOauthError)])
def test_a_saved_login_that_was_withdrawn(monkeypatch, error, raised):
    def refuse(self, refresh_token):
        raise SpotifyOauthError("no", error=error)

    monkeypatch.setattr(SpotifyOAuth, "refresh_access_token", refuse)
    sp = spotify_client("playlist-modify-private", saved_login=True)
    sp.auth_manager.cache_handler.save_token_to_cache(SAVED | {"expires_at": 0})
    with pytest.raises(raised):
        sp.current_user()


def test_only_requests_that_cannot_add_twice_are_repeated():
    retry = spotify_client()._session.get_adapter("https://api.spotify.com").max_retries
    assert [retry.is_retry(method, 502) for method in ("GET", "PUT", "POST")] == [True, True, False]
    assert retry.is_retry("POST", 429)


@pytest.mark.parametrize("lost", [ReadTimeoutError(None, "/", "no answer"), ProtocolError("connection closed")])
def test_a_request_whose_answer_was_lost_is_not_repeated(lost):
    """Spotify may have added the songs already."""
    retry = spotify_client()._session.get_adapter("https://api.spotify.com").max_retries
    with pytest.raises(type(lost)):
        retry.increment("POST", "/", error=lost)


def test_the_tests_cannot_reach_the_real_spotify():
    with pytest.raises(requests.ConnectionError, match="the real Spotify"):
        requests.get("https://api.spotify.com/v1/me", timeout=5)
