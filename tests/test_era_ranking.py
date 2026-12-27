import pytest

from leitmotif.era_ranking import era_ranking, era_top_tracks
from leitmotif.eras import Era
from leitmotif.export import read_history_files
from leitmotif.songs import merge_releases

from .conftest import play, write_export

ERAS = [Era("January", "2024-01-01", "2024-02-01"), Era("February", "2024-02-01", "2024-03-01")]


@pytest.mark.parametrize("ranking", ["streams", "score"])
def test_boundary_day_belongs_to_one_era_only(history, ranking):
    previews = era_top_tracks(history, ERAS, ranking=ranking)
    assert set(previews["January"]["spotify_track_uri"]) == {"spotify:track:a", "spotify:track:b"}
    assert previews["February"]["spotify_track_uri"].tolist() == ["spotify:track:c"]


def test_unknown_ranking_raises(history):
    with pytest.raises(ValueError):
        era_top_tracks(history, ERAS, ranking="popularity")


def test_an_era_shows_the_version_played_most_in_it(tmp_path):
    def named(track, title, month, count):
        return [
            play(f"2024-{month:02d}-{day:02d}T10:00:00Z", track) | {"master_metadata_track_name": title}
            for day in range(1, count + 1)
        ]

    records = [*named("short", "Tune", 1, 5), *named("long", "Tune - Extended Mix", 1, 3)]
    write_export(tmp_path, {"h.json": [*records, *named("long", "Tune - Extended Mix", 2, 9)]})
    history = read_history_files([tmp_path / "h.json"])
    january = era_ranking(history, Era("January", "2024-01-01", "2024-02-01"))
    assert january[["spotify_track_uri", "name", "streams"]].values.tolist() == [["spotify:track:short", "Tune", 8]]
    february = era_ranking(history, Era("February", "2024-02-01", "2024-03-01"))
    assert february["name"].tolist() == ["Tune - Extended Mix"]


def test_most_played_songs_of_an_era_always_stay(tmp_path):
    def daily(track, month, count):
        return [
            play(f"2024-{month:02d}-{day:02d}T{hour:02d}:00:00Z", track)
            for day in range(1, 29)
            for hour in range(count)
        ]

    favourite = [r for month in range(1, 7) for r in daily("favourite", month, 3)]
    specials = [r for name in "abcd" for r in daily(f"special-{name}", 3, 2)]
    write_export(tmp_path, {"h.json": [*favourite, *specials]})
    history = read_history_files([tmp_path / "h.json"])
    march = Era("March", "2024-03-01", "2024-04-01")
    assert "Song favourite" not in era_ranking(history, march, limit=4, keep_share=0)["name"].tolist()
    kept = era_ranking(history, march, limit=4, keep_share=0.25)["name"].tolist()
    assert len(kept) == 4 and kept[-1] == "Song favourite"  # still in order of score


def test_songs_are_merged_once_for_all_eras(history, monkeypatch):
    calls = []

    def counted(history):
        calls.append(1)
        return merge_releases(history)

    monkeypatch.setattr("leitmotif.era_ranking.merge_releases", counted)
    previews = era_top_tracks(history, ERAS)
    assert len(calls) == 1
    for era in ERAS:
        assert previews[era.name].equals(era_ranking(history, era))
