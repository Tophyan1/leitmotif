import pytest

from leitmotif.eras import Era, save_eras
from leitmotif.export import read_history_files
from leitmotif.playlists.rediscover import rediscover_ranking
from leitmotif.playlists.registry import (
    RegisteredPlaylist,
    create_registered_playlist,
    load_registry,
    refresh_playlists,
)
from leitmotif.songs import merge_releases

from .conftest import play, write_export
from .test_playlists import FakePlaylistItems, FakeSpotify

ERAS = [
    Era("Winter", "2024-01-01", "2024-02-01"),
    Era("Spring", "2024-03-01", "2024-04-01"),
    Era("Gap", "2024-04-01", "2024-05-01", kind="quiet"),
]


def plays(track, month, count, artist=None, year=2024):
    """`count` plays of `track`, one per day from the 1st of the month."""
    return [play(f"{year}-{month:02}-{day:02}T10:00:00Z", track, artist=artist or track) for day in range(1, count + 1)]


def history_from(tmp_path, records):
    folder = write_export(tmp_path / "export", {"Streaming_History_Audio_0.json": records})
    return read_history_files(sorted(folder.glob("*.json")))


def names(ranking):
    return [uri.removeprefix("spotify:track:") for uri in ranking["spotify_track_uri"]]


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
    with pytest.raises(ValueError):
        rediscover_ranking(faded_history, ERAS[2:])


def test_create_register_and_refresh(tmp_path, faded_history):
    eras_file = tmp_path / "eras.toml"
    save_eras(ERAS, eras_file)
    source, registry = eras_file.as_posix(), tmp_path / "playlists.toml"
    weights = faded_history["ms_played"] * 0 + 1.0
    args = (faded_history, "Rediscover", "rediscover", source)

    sp = FakeSpotify()
    assert create_registered_playlist(sp, *args, weights=weights, path=registry) is None
    assert sp.created == [] and load_registry(registry) == []  # dry run

    create_registered_playlist(sp, *args, weights=weights, path=registry, dry_run=False)
    assert sp.added == [["spotify:track:gone", "spotify:track:rare"]]
    assert load_registry(registry) == [RegisteredPlaylist("Rediscover", "Rediscover", "rediscover", source)]
    with pytest.raises(ValueError):
        create_registered_playlist(sp, *args, weights=weights, path=registry, dry_run=False)

    items = FakePlaylistItems(["spotify:track:alive", "spotify:track:gone"])
    diff = refresh_playlists(items, faded_history, weights=weights, path=registry)["Rediscover"]
    assert (diff.added, diff.removed) == (["spotify:track:rare"], ["spotify:track:alive"])
