import pytest

from leitmotif.playlists import Era, create_era_playlists, create_playlist, era_top_tracks, load_eras


class FakeSpotify:
    def __init__(self):
        self.added = []

    def current_user_playlist_create(self, name, public, description):
        return {"id": name, "external_urls": {"spotify": f"https://open.spotify.com/playlist/{name}"}}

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


def test_boundary_day_belongs_to_one_era_only(history):
    previews = era_top_tracks(history, ERAS)
    assert previews["January"]["spotify_track_uri"].tolist() == ["spotify:track:a", "spotify:track:b"]
    assert previews["February"]["spotify_track_uri"].tolist() == ["spotify:track:c"]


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
    urls = create_era_playlists(sp, history, ERAS, dry_run=False)
    assert list(urls) == ["January", "February"]
    assert sp.added == [["spotify:track:a", "spotify:track:b"], ["spotify:track:c"]]
