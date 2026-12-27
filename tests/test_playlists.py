import pandas as pd
import pytest

from leitmotif.client import RateLimited
from leitmotif.era_ranking import era_top_tracks
from leitmotif.eras import Era, load_eras, save_eras
from leitmotif.playlists.writing import create_era_playlists, create_playlist, playlist_diff, update_playlist


class FakeCatalogue:
    """Spotify's track lookup: everything is playable except `unavailable`."""

    unavailable = ()

    def tracks(self, uris, market=None):
        assert market == "from_token" and len(uris) <= 50
        return {"tracks": [{"uri": uri, "is_playable": uri not in self.unavailable} for uri in uris]}


class FakeSpotify(FakeCatalogue):
    """Like Spotify, creates every playlist public whatever is asked."""

    def __init__(self, ignore_private=False):
        self.added = []
        self.created = []
        self.public = {}
        self.ignore_private = ignore_private

    def current_user_playlist_create(self, name, public, description):
        self.created.append((name, description))
        self.public[name] = True
        return {"id": name, "external_urls": {"spotify": f"https://open.spotify.com/playlist/{name}"}}

    def playlist_change_details(self, playlist_id, public=None):
        if public is not None and not self.ignore_private:
            self.public[playlist_id] = public

    def playlist(self, playlist_id, fields=None):
        return {"public": self.public[playlist_id]}

    def current_user_unfollow_playlist(self, playlist_id):
        del self.public[playlist_id]

    def playlist_add_items(self, playlist_id, uris):
        self.added.append(list(uris))


ERAS = [Era("January", "2024-01-01", "2024-02-01"), Era("February", "2024-02-01", "2024-03-01")]


def test_load_eras_accepts_dates_strings_and_comments(tmp_path):
    path = tmp_path / "eras.toml"
    path.write_text(
        """
[[era]]
name = "x"  # a comment on the name
start = 2024-01-01
end = "2024-02-01"  # a comment on the end date
""",
        encoding="utf-8",
    )
    assert load_eras(path) == [Era("x", "2024-01-01", "2024-02-01")]


def test_example_eras_file_is_valid():
    from leitmotif.paths import REPO_ROOT

    assert load_eras(REPO_ROOT / "eras.example.toml")


@pytest.mark.parametrize("ranking", ["streams", "score"])
def test_boundary_day_belongs_to_one_era_only(history, ranking):
    previews = era_top_tracks(history, ERAS, ranking=ranking)
    assert set(previews["January"]["spotify_track_uri"]) == {"spotify:track:a", "spotify:track:b"}
    assert previews["February"]["spotify_track_uri"].tolist() == ["spotify:track:c"]


def test_unknown_ranking_raises(history):
    with pytest.raises(ValueError):
        era_top_tracks(history, ERAS, ranking="popularity")


def test_dry_run_creates_nothing():
    sp = FakeSpotify()
    assert create_playlist(sp, ["spotify:track:a"], "x") is None
    assert sp.added == []


def test_create_playlist_adds_in_batches_of_100():
    sp = FakeSpotify()
    uris = [f"spotify:track:{i}" for i in range(150)]
    url = create_playlist(sp, uris, "x", dry_run=False)
    assert url.endswith("/x")
    assert [len(batch) for batch in sp.added] == [100, 50]
    assert [uri for batch in sp.added for uri in batch] == uris


def test_create_playlist_without_tracks_raises():
    with pytest.raises(ValueError):
        create_playlist(FakeSpotify(), [], "empty", dry_run=False)


def test_create_era_playlists(history):
    sp = FakeSpotify()
    urls = create_era_playlists(sp, history, ERAS, dry_run=False, ranking="streams")
    assert list(urls) == ["January", "February"]
    assert sp.added == [["spotify:track:a", "spotify:track:b"], ["spotify:track:c"]]


def test_create_era_playlists_by_score_uses_given_weights(history):
    sp = FakeSpotify()
    weights = pd.Series(1.0, index=history.index)
    weights[history["spotify_track_uri"] == "spotify:track:b"] = 10.0  # b listened far more deliberately
    create_era_playlists(sp, history, ERAS, dry_run=False, weights=weights)
    assert sp.added[0][0] == "spotify:track:b"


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
    with pytest.raises(RuntimeError, match="delete it in the Spotify app: https://open.spotify.com/playlist/x"):
        create_playlist(sp, ["spotify:track:a"], "x", dry_run=False)


def test_era_description_is_used_and_saved(history, tmp_path):
    eras = [Era("Era 01 · January", "2024-01-01", "2024-02-01", description="Jan 2024 · a and b")]
    sp = FakeSpotify()
    create_era_playlists(sp, history, eras + ERAS[1:], dry_run=False, ranking="streams")
    assert sp.created[0] == ("Era 01 · January", "Jan 2024 · a and b")
    assert sp.created[1][1].startswith("Start date: 2024-02-01")
    save_eras(eras, tmp_path / "eras.toml")
    assert load_eras(tmp_path / "eras.toml") == eras


class FakePlaylistItems(FakeCatalogue):
    """A Spotify playlist with tracks, served in pages of 2 like the API's paging."""

    def __init__(self, uris):
        self.uris = list(uris)
        self.calls = []

    def playlist_items(self, playlist_id, fields=None, additional_types=None, offset=0):
        items = [{"item": {"uri": uri, "type": "track"}} for uri in self.uris[offset : offset + 2]]
        more = offset + 2 < len(self.uris)
        return {"items": items, "next": offset + 2 if more else None}

    def next(self, page):
        return self.playlist_items(None, offset=page["next"])

    def playlist_replace_items(self, playlist_id, uris):
        self.calls.append(("replace", len(uris)))
        self.uris = list(uris)

    def playlist_add_items(self, playlist_id, uris):
        self.calls.append(("add", len(uris)))
        self.uris += list(uris)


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


def test_update_playlist_replaces_in_batches():
    sp = FakePlaylistItems(["a"])
    new = [f"t{i}" for i in range(250)]
    update_playlist(sp, "p", new, dry_run=False)
    assert sp.uris == new
    assert sp.calls == [("replace", 100), ("add", 100), ("add", 50)]
    sp.calls.clear()
    assert update_playlist(sp, "p", new, dry_run=False).unchanged and sp.calls == []
