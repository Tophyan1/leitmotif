from leitmotif.metadata import artist_uris, get_artists, get_tracks

from .fakes import FakeSpotify


def test_fetches_only_uncached_and_persists(tmp_path):
    sp = FakeSpotify()
    sp.unknown = ["spotify:track:missing"]
    first = get_tracks(sp, ["spotify:track:1", "spotify:track:missing", None], cache_dir=tmp_path)
    assert first["spotify:track:missing"] is None
    assert (tmp_path / "tracks.json").exists()

    assert sp.looked_up == [["spotify:track:1", "spotify:track:missing"]]
    second = get_tracks(sp, ["spotify:track:1", "spotify:track:2"], cache_dir=tmp_path)
    assert sp.looked_up[1:] == [["spotify:track:2"]]
    assert set(second) == {"spotify:track:1", "spotify:track:2"}


def test_the_default_cache_is_not_the_real_one_in_tests(tmp_path):
    get_tracks(FakeSpotify(), ["spotify:track:1"])
    get_artists(FakeSpotify(), ["spotify:artist:1"])
    assert sorted(f.name for f in (tmp_path / "cache").iterdir()) == ["artists.json", "tracks.json"]


def test_batches_of_50(tmp_path):
    sp = FakeSpotify()
    get_tracks(sp, [f"spotify:track:{i}" for i in range(120)], cache_dir=tmp_path)
    assert [len(batch) for batch in sp.looked_up] == [50, 50, 20]


def test_artist_uris_skips_unknown_tracks():
    tracks = {"t1": {"artists": [{"uri": "b"}, {"uri": "a"}]}, "t2": None, "t3": {"artists": [{"uri": "a"}]}}
    assert artist_uris(tracks) == ["a", "b"]
