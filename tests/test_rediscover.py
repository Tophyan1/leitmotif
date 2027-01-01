import pytest

from leitmotif.playlists.rediscover import rediscover_ranking
from leitmotif.songs import merge_releases

from .conftest import WINTER_SPRING_GAP as ERAS
from .conftest import history_from, names, play, plays


@pytest.fixture
def faded_history(tmp_path):
    records = [
        *plays("gone", 1, 20),
        *plays("rare", 1, 10),
        *plays("rare", 12, 1),  # 10 % of its era
        *plays("alive", 1, 10),
        *plays("alive", 12, 2),  # 20 %
        *plays("quiet-only", 4, 10),
        *plays("new", 12, 10),
    ]
    return history_from(tmp_path, records)


def test_keeps_only_faded_songs_from_real_eras(faded_history):
    ranking = rediscover_ranking(faded_history, ERAS)
    assert names(ranking) == ["gone", "rare"]
    assert ranking["recent_share"].tolist() == [0.0, 0.1]
    assert set(names(rediscover_ranking(faded_history, ERAS, max_recent_share=0.2))) == {"gone", "rare", "alive"}
    assert names(rediscover_ranking(faded_history, ERAS, max_recent_share=0.0)) == ["gone"]


def test_min_score_and_limit(faded_history):
    ranking = rediscover_ranking(faded_history, ERAS)
    assert names(rediscover_ranking(faded_history, ERAS, limit=1)) == ["gone"]
    assert names(rediscover_ranking(faded_history, ERAS, min_score=ranking["score"][0])) == ["gone"]


def test_recent_counts_back_from_the_last_play(tmp_path):
    history = history_from(tmp_path, [*plays("a", 1, 10), *plays("b", 5, 1)])
    assert names(rediscover_ranking(history, ERAS, months=6)) == []  # all of it is recent
    assert names(rediscover_ranking(history, ERAS, months=2)) == ["a"]


def test_a_podcast_after_the_last_music_does_not_move_what_is_recent(tmp_path):
    records = [*plays("a", 1, 10), *plays("b", 5, 1), play("2024-12-01T10:00:00Z", episode="e")]
    history = history_from(tmp_path, records)
    assert names(rediscover_ranking(history, ERAS)) == names(rediscover_ranking(merge_releases(history), ERAS)) == []


def test_uses_the_era_where_the_song_scores_highest(tmp_path):
    history = history_from(tmp_path, [*plays("a", 1, 2), *plays("a", 3, 15), *plays("z", 12, 1)])
    ranking = rediscover_ranking(history, ERAS)
    assert ranking["era"].tolist() == ["Spring"]
    assert ranking["weighted"].tolist() == [15.0]


def test_limits_songs_per_artist(tmp_path):
    records = [r for i, n in enumerate((9, 8, 7)) for r in plays(f"s{i}", 1, n, artist="Same")]
    history = history_from(tmp_path, [*records, *plays("other", 1, 6), *plays("z", 12, 1)])
    assert names(rediscover_ranking(history, ERAS)) == ["s0", "s1", "other"]
    assert len(rediscover_ranking(history, ERAS, max_per_artist=None)) == 4


def test_another_release_still_played_is_not_faded(tmp_path):
    single = [r | {"master_metadata_track_name": "SONG ALBUM"} for r in plays("single", 12, 5, artist="album")]
    history = history_from(tmp_path, [*plays("album", 1, 10), *single, *plays("cover", 12, 1)])
    merged = merge_releases(history)["spotify_track_uri"].value_counts().to_dict()
    assert merged == {"spotify:track:album": 15, "spotify:track:cover": 1}
    assert names(rediscover_ranking(history, ERAS)) == []


def test_merge_releases_keeps_tracks_without_names(tmp_path):
    nameless = [r | {"master_metadata_track_name": None} for r in plays("x", 1, 1) + plays("y", 1, 1)]
    merged = merge_releases(history_from(tmp_path, nameless))
    assert set(merged["spotify_track_uri"]) == {"spotify:track:x", "spotify:track:y"}


def test_needs_an_era(faded_history):
    with pytest.raises(ValueError, match="No eras"):
        rediscover_ranking(faded_history, ERAS[2:])
