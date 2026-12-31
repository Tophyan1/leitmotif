from dataclasses import replace

import pandas as pd
import pytest
import requests
import spotipy

from leitmotif.client import RateLimited
from leitmotif.eras import load_eras, save_eras
from leitmotif.playlists.writing import (
    StoppedPartway,
    create_era_playlists,
    create_playlist,
    playlist_diff,
    update_playlist,
)

from .conftest import era
from .fakes import FakePlaylistItems, FakeSpotify

ERAS = [era("January", "2024-01-01", "2024-02-01"), era("February", "2024-02-01", "2024-03-01")]


def test_dry_run_creates_nothing():
    sp = FakeSpotify()
    assert create_playlist(sp, ["spotify:track:a"], "x") is None
    assert sp.added == []


def test_era_playlists_are_a_dry_run_unless_asked(history):
    sp = FakeSpotify()
    assert create_era_playlists(sp, history, ERAS, ranking="streams") == {"January": None, "February": None}
    assert sp.created == [] and sp.added == []


def test_create_playlist_adds_in_batches_of_100():
    sp = FakeSpotify()
    uris = [f"spotify:track:{i}" for i in range(150)]
    url = create_playlist(sp, uris, "x", dry_run=False)
    assert url.endswith("/x")
    assert [len(batch) for batch in sp.added] == [100, 50]
    assert [uri for batch in sp.added for uri in batch] == uris


def test_create_playlist_without_tracks_raises():
    with pytest.raises(ValueError, match="No tracks"):
        create_playlist(FakeSpotify(), [], "empty", dry_run=False)


def test_create_era_playlists(history):
    sp = FakeSpotify()
    urls = create_era_playlists(sp, history, ERAS, dry_run=False, ranking="streams")
    assert list(urls) == ["January", "February"]
    assert sp.added == [["spotify:track:a", "spotify:track:b"], ["spotify:track:c"]]


def test_era_description_counts_only_music(history):
    sp = FakeSpotify()
    create_era_playlists(sp, history, ERAS[:1], dry_run=False, ranking="streams")
    assert sp.created == [("January", "Start date: 2024-01-01 | End date: 2024-02-01 | Streams: 4")]  # not the episode


def test_eras_with_the_same_name_keep_their_own_songs(history):
    sp = FakeSpotify()
    eras = [replace(e, name="Same") for e in ERAS]
    create_era_playlists(sp, history, eras, dry_run=False, weights=pd.Series(1.0, index=history.index))
    assert [set(uris) for uris in sp.added] == [{"spotify:track:a", "spotify:track:b"}, {"spotify:track:c"}]


def test_create_era_playlists_by_score_uses_given_weights(history):
    sp = FakeSpotify()
    weights = pd.Series(1.0, index=history.index)
    weights[history["spotify_track_uri"] == "spotify:track:b"] = 10.0  # b listened far more deliberately
    create_era_playlists(sp, history, ERAS, dry_run=False, weights=weights)
    assert sp.added[0][0] == "spotify:track:b"


def test_create_era_playlists_by_score_computes_weights_if_not_given(history, monkeypatch):
    weights = pd.Series(1.0, index=history.index).mask(history["spotify_track_uri"] == "spotify:track:b", 10.0)
    monkeypatch.setattr("leitmotif.playlists.writing.listening_weights", lambda sp, history: weights)
    sp = FakeSpotify()
    create_era_playlists(sp, history, ERAS[:1], dry_run=False)
    assert sp.added == [["spotify:track:b", "spotify:track:a"]]  # by plays alone, a is first


def test_private_playlist_is_made_private_after_creation():
    sp = FakeSpotify()
    create_playlist(sp, ["spotify:track:a"], "x", dry_run=False)
    assert sp.public == {"x": False}
    create_playlist(sp, ["spotify:track:a"], "shared", public=True, dry_run=False)
    assert sp.public["shared"] is True


def test_playlist_that_stays_public_is_deleted_again():
    sp = FakeSpotify(ignore_private=True)
    with pytest.raises(RuntimeError, match="deleted again"):
        create_playlist(sp, ["spotify:track:a"], "x", dry_run=False)
    assert sp.added == [] and sp.public == {}
    create_playlist(sp, ["spotify:track:a"], "y", dry_run=False, require_private=False)
    assert sp.added == [["spotify:track:a"]]


def test_public_playlist_that_cannot_be_deleted_is_named(monkeypatch):
    def failing(playlist_id):
        raise RateLimited(3600)

    sp = FakeSpotify(ignore_private=True)
    monkeypatch.setattr(sp, "current_user_unfollow_playlist", failing)
    with pytest.raises(RuntimeError, match=r"delete it in the Spotify app: https://open.spotify.com/playlist/x"):
        create_playlist(sp, ["spotify:track:a"], "x", dry_run=False)


def failing_after(calls, method, error):
    """`method`, but it raises `error` once it has worked `calls` times."""
    done = []

    def call(*args, **kwargs):
        if len(done) == calls:
            raise error
        done.append(1)
        return method(*args, **kwargs)

    return call


OFFLINE = requests.ConnectionError("offline")


@pytest.mark.parametrize("batches", [0, 1])
@pytest.mark.parametrize("error", [OFFLINE, RateLimited(3600), spotipy.SpotifyException(500, -1, "oops")])
def test_playlist_that_cannot_be_filled_is_deleted_again(monkeypatch, batches, error):
    sp = FakeSpotify()
    monkeypatch.setattr(sp, "playlist_add_items", failing_after(batches, sp.playlist_add_items, error))
    with pytest.raises(RuntimeError, match="'x' stopped partway, so it was deleted again"):
        create_playlist(sp, [f"spotify:track:{i}" for i in range(150)], "x", dry_run=False)
    assert sp.public == {}


@pytest.mark.parametrize(("error", "unsure"), [(OFFLINE, True), (spotipy.SpotifyException(403, -1, "no"), False)])
def test_a_playlist_that_may_have_been_made_is_mentioned(monkeypatch, error, unsure):
    sp = FakeSpotify()
    monkeypatch.setattr(sp, "current_user_playlist_create", failing_after(0, None, error))
    with pytest.raises(
        StoppedPartway if unsure else spotipy.SpotifyException, match="empty playlist" if unsure else "no"
    ):
        create_playlist(sp, ["spotify:track:a"], "x", dry_run=False)


def test_playlist_whose_visibility_is_unknown_is_deleted_again(monkeypatch):
    sp = FakeSpotify()
    monkeypatch.setattr(sp, "playlist_change_details", failing_after(0, None, OFFLINE))
    with pytest.raises(RuntimeError, match="deleted again"):
        create_playlist(sp, ["spotify:track:a"], "x", dry_run=False)
    assert sp.public == {} and sp.added == []


def test_partly_filled_playlist_that_cannot_be_deleted_is_named(monkeypatch):
    sp = FakeSpotify()
    for method in ("playlist_add_items", "current_user_unfollow_playlist"):
        monkeypatch.setattr(sp, method, failing_after(0, None, OFFLINE))
    with pytest.raises(
        RuntimeError, match=r"partway \(offline\).*delete it in the Spotify app: https://\S+/playlist/x"
    ):
        create_playlist(sp, ["spotify:track:a"], "x", dry_run=False)


def test_era_description_is_used_and_saved(history, tmp_path):
    eras = [era("Era 01 · January", "2024-01-01", "2024-02-01", description="Jan 2024 · a and b")]
    sp = FakeSpotify()
    create_era_playlists(sp, history, eras + ERAS[1:], dry_run=False, ranking="streams")
    assert sp.created[0] == ("Era 01 · January", "Jan 2024 · a and b")
    assert sp.created[1][1].startswith("Start date: 2024-02-01")
    save_eras(eras, tmp_path / "eras.toml")
    assert load_eras(tmp_path / "eras.toml") == eras


def test_playlist_diff():
    diff = playlist_diff(["a", "b", "c"], ["c", "b", "d"])
    assert (diff.added, diff.removed, diff.reordered) == (["d"], ["a"], True)
    assert playlist_diff(["a", "b"], ["a", "b"]).unchanged
    assert not playlist_diff(["a", "b"], ["a", "x", "b"]).reordered


def test_update_playlist_dry_run_changes_nothing():
    sp = FakePlaylistItems(["a", "b", "c"])
    diff = update_playlist(sp, "p", ["b", "d"])
    assert (diff.added, diff.removed) == (["d"], ["a", "c"])
    assert sp.uris == ["a", "b", "c"] and sp.calls == []


def test_update_playlist_never_empties_a_playlist():
    sp = FakePlaylistItems(["a", "b"])
    with pytest.raises(ValueError, match="No tracks"):
        update_playlist(sp, "p", [], dry_run=False)
    assert sp.uris == ["a", "b"] and sp.calls == []


def test_update_playlist_replaces_in_batches():
    sp = FakePlaylistItems(["a"])
    new = [f"t{i}" for i in range(250)]
    update_playlist(sp, "p", new, dry_run=False)
    assert sp.uris == new
    assert sp.calls == [("replace", 100), ("add", 100), ("add", 50)]
    sp.calls.clear()
    assert update_playlist(sp, "p", new, dry_run=False).unchanged and sp.calls == []


def test_interrupted_update_says_so_and_is_repaired_by_another(monkeypatch):
    sp = FakePlaylistItems(["old"])
    new = [f"t{i}" for i in range(250)]
    with monkeypatch.context() as patch:
        patch.setattr(sp, "playlist_add_items", failing_after(1, sp.playlist_add_items, OFFLINE))
        with pytest.raises(RuntimeError, match=r"Updating Mine stopped partway.*run it again"):
            update_playlist(sp, "p", new, dry_run=False, name="Mine")
    assert sp.uris == new[:200]
    update_playlist(sp, "p", new, dry_run=False)
    assert sp.uris == new
