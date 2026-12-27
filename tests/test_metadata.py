from leitmotif.metadata import artist_uris, get_artists, get_tracks


class FakeSpotify:
    def __init__(self):
        self.requests = []

    def tracks(self, uris):
        self.requests.append(list(uris))
        return {
            "tracks": [None if u.endswith("missing") else {"uri": u, "artists": [{"uri": "artist:1"}]} for u in uris]
        }

    def artists(self, uris):
        return {"artists": [{"uri": u} for u in uris]}


def test_fetches_only_uncached_and_persists(tmp_path):
    sp = FakeSpotify()
    first = get_tracks(sp, ["spotify:track:1", "spotify:track:missing", None], cache_dir=tmp_path)
    assert first["spotify:track:missing"] is None
    assert (tmp_path / "tracks.json").exists()

    second = get_tracks(sp, ["spotify:track:1", "spotify:track:2"], cache_dir=tmp_path)
    assert sp.requests == [["spotify:track:1", "spotify:track:missing"], ["spotify:track:2"]]
    assert set(second) == {"spotify:track:1", "spotify:track:2"}


def test_the_default_cache_is_not_the_real_one_in_tests(tmp_path):
    get_tracks(FakeSpotify(), ["spotify:track:1"])
    get_artists(FakeSpotify(), ["spotify:artist:1"])
    assert sorted(f.name for f in (tmp_path / "cache").iterdir()) == ["artists.json", "tracks.json"]


def test_batches_of_50(tmp_path):
    sp = FakeSpotify()
    get_tracks(sp, [f"spotify:track:{i}" for i in range(120)], cache_dir=tmp_path)
    assert [len(r) for r in sp.requests] == [50, 50, 20]


def test_artist_uris_skips_unknown_tracks():
    tracks = {"t1": {"artists": [{"uri": "b"}, {"uri": "a"}]}, "t2": None, "t3": {"artists": [{"uri": "a"}]}}
    assert artist_uris(tracks) == ["a", "b"]
