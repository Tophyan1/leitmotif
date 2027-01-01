import numpy as np
import pytest

from leitmotif.eras import save_eras
from leitmotif.playlists.evergreens import evergreen_ranking
from leitmotif.playlists.refresh import playlist_tracks_for
from leitmotif.playlists.registry import RegisteredPlaylist

from .conftest import WINTER_SPRING_GAP, era, history_from, names, play, plays

ERAS = [*WINTER_SPRING_GAP, era("Autumn", "2024-10-01", "2024-11-01")]


@pytest.fixture
def history(tmp_path):
    records = [
        *[r for month in (1, 3, 10) for r in plays("evergreen", month, 3)],
        *plays("binge", 1, 25),
        *plays("binge", 10, 2),  # too few for the era to count
        *plays("quiet", 4, 10),  # only in a quiet period
    ]
    return history_from(tmp_path, records)


def test_prefers_songs_played_in_many_eras(history):
    ranking = evergreen_ranking(history, ERAS)
    assert names(ranking) == ["evergreen", "binge"]
    assert ranking["eras"].tolist() == [3, 1]
    assert ranking["possible"].tolist() == [3, 3]
    assert ranking["score"].tolist() == pytest.approx([np.log1p(9), np.log1p(27) / 3])


def test_a_newer_song_is_not_punished_for_its_release_date(tmp_path):
    records = [
        *[r for month in (3, 10) for r in plays("newer", month, 5)],  # every era since it came out
        *[r for month in (1, 10) for r in plays("on-and-off", month, 5)],  # missed one
        *plays("brand-new", 10, 9),
    ]
    history = history_from(tmp_path, records)
    ranking = evergreen_ranking(history, ERAS, min_era_share=0.5)
    assert names(ranking) == ["newer", "on-and-off"]  # one era of three is too few for "brand-new"
    assert ranking["possible"].tolist() == [2, 3]
    assert ranking["score"].tolist() == pytest.approx([np.sqrt(2 / 3) * np.log1p(10), 2 / 3 * np.log1p(10)])
    assert names(evergreen_ranking(history, ERAS[::-1], min_era_share=0.5)) == ["newer", "on-and-off"]


def test_min_era_plays_uses_weights(history):
    assert evergreen_ranking(history, ERAS, min_era_plays=2)["eras"].tolist() == [3, 2]
    half = history["ms_played"] * 0 + 0.5
    assert names(evergreen_ranking(history, ERAS, half)) == ["binge"]


def test_alive_filter_counts_back_from_the_last_play(tmp_path):
    history = history_from(tmp_path, [*plays("old", 1, 9), *plays("new", 3, 5), play("2025-02-15T10:00:00Z", "z")])
    assert names(evergreen_ranking(history, ERAS)) == ["new"]
    assert names(evergreen_ranking(history, ERAS, alive_months=None)) == ["old", "new"]


def test_a_podcast_after_the_last_music_makes_no_song_old(tmp_path):
    history = history_from(tmp_path, [*plays("a", 1, 9), play("2025-06-15T10:00:00Z", episode="e")])
    assert names(evergreen_ranking(history, ERAS)) == ["a"]


def test_limits_songs_per_artist_and_length(tmp_path):
    records = [r for i, n in enumerate((9, 8, 7)) for r in plays(f"s{i}", 1, n, artist="Same")]
    history = history_from(tmp_path, [*records, *plays("other", 1, 6)])
    assert names(evergreen_ranking(history, ERAS)) == ["s0", "s1", "other"]
    assert names(evergreen_ranking(history, ERAS, max_per_artist=None, limit=3)) == ["s0", "s1", "s2"]


def test_adds_up_releases_of_a_song(tmp_path):
    single = [r | {"master_metadata_track_name": "SONG ALBUM"} for r in plays("single", 3, 4, artist="album")]
    ranking = evergreen_ranking(history_from(tmp_path, [*plays("album", 1, 5), *single]), ERAS)
    assert (names(ranking), ranking["eras"].tolist(), ranking["weighted"].tolist()) == (["album"], [2], [9.0])


def test_needs_an_era(history):
    with pytest.raises(ValueError, match="No eras"):
        evergreen_ranking(history, [e for e in ERAS if e.kind == "quiet"])


def test_registry_builds_evergreens(tmp_path, history):
    eras_file = tmp_path / "eras.toml"
    save_eras(ERAS, eras_file)
    entry = RegisteredPlaylist("Evergreens", "id", "evergreens", eras_file.as_posix())
    assert playlist_tracks_for(entry, history) == ["spotify:track:evergreen", "spotify:track:binge"]
