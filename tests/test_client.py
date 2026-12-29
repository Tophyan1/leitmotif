import pytest
from spotipy.cache_handler import MemoryCacheHandler
from spotipy.oauth2 import SpotifyClientCredentials, SpotifyOAuth

from leitmotif import client
from leitmotif.client import DEFAULT_REDIRECT_URI, _ShortRetry, spotify_client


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
