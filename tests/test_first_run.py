import json

import pytest
import requests
import spotipy
from spotipy.oauth2 import SpotifyOauthError
from urllib3 import HTTPResponse

from leitmotif import first_run
from leitmotif.client import NoSpotifyApp, RateLimited, _ShortRetry, spotify_client, spotify_credentials
from leitmotif.eras import load_eras
from leitmotif.first_run import check_setup, keep_eras, song_genres, song_weights

from .conftest import era
from .fakes import FakeSpotify


def limited(seconds):
    return HTTPResponse(status=429, headers={"Retry-After": str(seconds)})


def test_short_waits_are_retried_and_long_ones_raise():
    retry = _ShortRetry(total=3, status_forcelist=[429], allowed_methods=["GET"])
    assert retry.increment("GET", "/", limited(2)).total == 2
    with pytest.raises(RateLimited) as error:
        retry.increment("GET", "/", limited(7200))
    assert error.value.seconds == 7200


def test_song_weights_go_on_when_the_limit_is_reached(history, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(first_run, "get_tracks", lambda sp, uris: get_tracks(sp, uris, cache_dir=tmp_path / "cache"))
    from leitmotif import metadata

    get_tracks = metadata.get_tracks
    monkeypatch.setattr(metadata, "BATCH_SIZE", 1)

    sp = FakeSpotify()
    sp.details = {f"spotify:track:{track}": {"duration_ms": 400_000} for track in "abc"}
    sp.fail(RateLimited(3600), "GET tracks", after=1)
    weights = song_weights(history, sp)
    assert sp.looked_up == [["spotify:track:a"]]  # the most played one
    assert "1 of 3 songs" in capsys.readouterr().out
    assert weights.iloc[0] == pytest.approx(0.5 * weights.iloc[3])  # half of "a"; "b" is unknown, so it counts in full


def test_genres_are_looked_up_and_kept(history, tmp_path, capsys):
    cache = tmp_path / "cache"
    cache.mkdir()
    credits = {"a": "A", "b": "B", "elsewhere": "Unplayed"}
    tracks = {
        f"spotify:track:{t}": {
            "duration_ms": 1,
            "artists": [{"uri": f"spotify:artist:{name}", "name": f"Artist {name}"}],
        }
        for t, name in credits.items()
    }
    (cache / "tracks.json").write_text(json.dumps(tracks), encoding="utf-8")

    sp = FakeSpotify()
    sp.details = {f"spotify:artist:{n}": {"name": f"Artist {n}", "genres": [f"genre of Artist {n}"]} for n in "AB"}
    sp.fail(RateLimited(3600))
    assert song_genres(history, sp) == {}
    assert "without some of the genres" in capsys.readouterr().out
    found = {"Artist A": ["genre of Artist A"], "Artist B": ["genre of Artist B"]}
    sp.recover()
    assert song_genres(history, sp) == found
    assert sp.looked_up == [["spotify:artist:A", "spotify:artist:B"]]
    capsys.readouterr()
    sp.fail(RateLimited(3600))
    assert song_genres(history, sp) == found  # kept, so nothing is asked
    assert capsys.readouterr().out == ""


def test_check_setup_says_what_is_missing(export_dir, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(first_run, "_app_problem", lambda: None)
    assert check_setup(export_dir)
    assert not check_setup(tmp_path / "nothing")
    assert "see step 1" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("error", "hint"),
    [
        (NoSpotifyApp("SPOTIFY_CLIENT_ID is missing"), "SPOTIFY_CLIENT_ID is missing"),
        (spotipy.SpotifyException(403, -1, "no"), "Premium"),
        (spotipy.SpotifyException(500, -1, "oops"), "refused the request: oops"),
        (SpotifyOauthError("invalid_client"), "doesn't accept the client ID and secret"),
        (requests.ConnectionError(), "internet connection"),
        (RateLimited(3600), "try again after"),
    ],
)
def test_app_problems_are_explained(monkeypatch, error, hint):
    def failing():
        raise error

    monkeypatch.setattr(first_run, "spotify_client", failing)
    assert hint in first_run._app_problem()


@pytest.mark.parametrize(
    ("file", "text", "hint"),
    [
        (None, "", "SPOTIFY_CLIENT_ID is missing; copy .env.example"),
        (".env", "SPOTIFY_CLIENT_ID=\nSPOTIFY_CLIENT_SECRET=\n", "SPOTIFY_CLIENT_ID is empty or missing in .env"),
        (".env", "SPOTIFY_CLIENT_ID=a\n", "SPOTIFY_CLIENT_SECRET is empty or missing in .env"),
        (".env.txt", "SPOTIFY_CLIENT_ID=a\nSPOTIFY_CLIENT_SECRET=b\n", "rename it to .env"),
    ],
)
def test_a_missing_app_is_explained(history, tmp_path, monkeypatch, capsys, file, text, hint):
    monkeypatch.setattr("leitmotif.client.REPO_ROOT", tmp_path)
    for name in ("SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET"):
        monkeypatch.setenv(name, "")
    if file:
        (tmp_path / file).write_text(text, encoding="utf-8")
    with pytest.raises(NoSpotifyApp, match=hint):
        spotify_client()
    assert hint in first_run._app_problem()
    weights = song_weights(history)  # goes on
    assert len(weights) and weights.notna().all()
    printed = capsys.readouterr().out
    assert hint in printed and "Details of 0 of 3 songs" in printed


def test_working_app_has_no_problem(monkeypatch):
    monkeypatch.setattr(first_run, "spotify_client", FakeSpotify)
    assert first_run._app_problem() is None


def test_corrected_env_file_counts_without_a_restart(tmp_path, monkeypatch):
    monkeypatch.setattr("leitmotif.client.REPO_ROOT", tmp_path)
    monkeypatch.setenv("SPOTIFY_CLIENT_ID", "")
    monkeypatch.setenv("SPOTIFY_CLIENT_SECRET", "")
    (tmp_path / ".env").write_text("SPOTIFY_CLIENT_ID=a\nSPOTIFY_CLIENT_SECRET=b\n", encoding="utf-8")
    assert spotify_credentials() == ("a", "b")


def test_kept_eras_are_never_overwritten(tmp_path):
    path = tmp_path / "eras.toml"
    assert not keep_eras([era("gap", "2024-01-01", "2024-02-01", kind="quiet")], path)
    assert not path.exists()
    assert keep_eras([era("Found", "2024-01-01", "2024-06-01")], path)
    assert not keep_eras([era("Other", "2024-01-01", "2024-06-01")], path)
    assert [era.name for era in load_eras(path)] == ["Found"]
