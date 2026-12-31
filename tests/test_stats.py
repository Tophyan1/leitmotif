import pytest

from leitmotif import stats


def test_top_tracks_by_streams_and_by_time(history):
    by_streams = stats.top_tracks(history, by="streams", limit=None)
    assert by_streams["spotify_track_uri"].tolist() == ["spotify:track:a", "spotify:track:c", "spotify:track:b"]
    by_time = stats.top_tracks(history, by="time", limit=1)
    assert by_time["spotify_track_uri"].tolist() == ["spotify:track:b"]
    assert by_time["hours"].tolist() == pytest.approx([600 / 3600])


def test_top_tracks_rejects_unknown_ranking(history):
    with pytest.raises(ValueError, match="by must be"):
        stats.top_tracks(history, by="popularity")


def test_plays_filters_short_and_skipped(history):
    assert len(stats.plays(history)) == 6
    assert len(stats.plays(history, min_ms_played=30_000)) == 5
    assert len(stats.plays(history, exclude_skipped=True)) == 5


def test_top_artists(history):
    artists = stats.top_artists(history, limit=None)
    assert artists.set_index("master_metadata_album_artist_name")["streams"].to_dict() == {
        "Artist A": 3,
        "Artist B": 3,
    }
    assert artists["hours"].tolist() == pytest.approx([1000 / 3600, 405 / 3600])


def test_skip_rates_respects_min_streams(history):
    rates = stats.skip_rates(history, min_streams=3)
    assert rates["spotify_track_uri"].tolist() == ["spotify:track:a"]
    assert rates["skip_pct"].iloc[0] == pytest.approx(100 / 3)


def test_end_reasons_shares_add_up(history):
    reasons = stats.end_reasons(history)
    assert reasons.loc["fwdbtn", "plays"] == 1
    assert reasons["share_pct"].sum() == pytest.approx(100)


def test_listening_over_time_monthly(history):
    monthly = stats.listening_over_time(history, freq="MS")
    assert monthly["streams"].tolist() == [4, 2]
    assert monthly["hours"].tolist() == pytest.approx([1005 / 3600, 400 / 3600])


def test_top_genres_uses_every_artist(history):
    def track(uri, *artists):
        return {
            "name": uri,
            "duration_ms": 1,
            "explicit": False,
            "album": {"name": "x"},
            "artists": [{"uri": a} for a in artists],
        }

    tracks = {
        "spotify:track:a": track("a", "artist:1", "artist:2"),
        "spotify:track:b": track("b", "artist:2"),
        "spotify:track:c": None,  # unknown to Spotify
    }
    artists = {
        "artist:1": {"name": "One", "genres": ["pop", "dance"]},
        "artist:2": {"name": "Two", "genres": ["rock", "pop"]},
    }
    genres = stats.top_genres(history, tracks, artists, limit=None).set_index("genre")["streams"].to_dict()
    assert genres == {"pop": 4, "dance": 3, "rock": 4}  # pop once per play, though both artists of a have it


def test_top_genres_without_known_tracks(history):
    assert stats.top_genres(history, {"spotify:track:a": None}, {}).empty
