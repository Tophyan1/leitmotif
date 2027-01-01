import pytest

from leitmotif.playlists.life_in_songs import life_in_songs

from .conftest import era, history_from, names, plays

ERAS = [
    era(f"Era {n}", f"2024-{n:02}-01", f"2024-{n + 1:02}-01") for n in range(1, 7)
]  # of 31, 29, 31, 30, 31, 30 days


def test_every_era_gives_its_share_in_time_order(tmp_path):
    records = [r for n in range(1, 7) for i in range(4) for r in plays(f"m{n}s{i}", n, 20 - i)]
    found = life_in_songs(history_from(tmp_path, records), ERAS[::-1], limit=14)
    assert found["era"].value_counts(sort=False).to_dict() == {
        "Era 1": 3, "Era 2": 2, "Era 3": 3, "Era 4": 2, "Era 5": 2, "Era 6": 2
    }  # fmt: skip
    assert found["era"].is_monotonic_increasing and "m1s3" not in names(found)


def test_within_an_era_the_best_weeks_are_in_order(tmp_path):
    late = [r | {"ts": f"2024-01-{20 + n}T10:00:00Z"} for n, r in enumerate(plays("big", 1, 9))]
    others = [r for n in range(2, 7) for r in plays(f"m{n}", n, 9)]
    found = life_in_songs(history_from(tmp_path, [*late, *plays("small", 1, 3), *others]), ERAS)
    assert names(found) == ["small", "big", "m2", "m3", "m4", "m5", "m6"]


def test_one_song_per_artist_while_there_are_others(tmp_path):
    """Era 2 only has songs by an artist who is in with Era 1, or that song itself, which never comes twice."""
    same = [*plays("one", 1, 20, "Same"), *plays("one", 2, 9, "Same"), *plays("two", 2, 20, "Same")]
    others = [r for n in range(3, 7) for r in plays(f"m{n}", n, 9)]
    found = life_in_songs(history_from(tmp_path, [*same, *others]), ERAS)
    assert names(found) == ["one", "two", "m3", "m4", "m5", "m6"]
    found = life_in_songs(history_from(tmp_path, [*same, *others]), ERAS, limit=5)
    assert names(found) == ["one", "m3", "m4", "m5", "m6"]


def test_others_get_the_places_an_era_cannot_fill(tmp_path):
    records = [r for i in range(8) for r in plays(f"s{i}", 1, 20 - i)]
    records += [r for n in range(2, 7) for r in plays(f"m{n}", n, 9)]
    found = life_in_songs(history_from(tmp_path, records), ERAS, limit=12)
    assert found["era"].value_counts()["Era 1"] == 7 and len(found) == 12


def test_with_more_eras_than_places_the_longest_have_one(tmp_path):
    records = [r for n in range(1, 7) for r in plays(f"m{n}", n, 9)]
    assert names(life_in_songs(history_from(tmp_path, records), ERAS, limit=3)) == ["m1", "m3", "m5"]


def test_too_few_eras(tmp_path):
    quiet = era("Quiet", "2024-07-01", "2024-08-01", kind="quiet")
    with pytest.raises(ValueError, match="at least 5 eras, and there are 4"):
        life_in_songs(history_from(tmp_path, plays("a", 1, 9)), [*ERAS[:4], quiet])


def test_an_era_without_music_gives_no_songs(tmp_path):
    """Such as one you wrote down yourself, from before the export begins."""
    eras = [era(f"E{n}", f"2024-0{n}-01", f"2024-0{n + 1}-01") for n in range(1, 6)]
    history = history_from(tmp_path, [r for month in (2, 3, 5) for r in plays(f"s{month}", month, 3)])
    assert life_in_songs(history, eras)["era"].tolist() == ["E2", "E3", "E5"]


def test_the_next_best_takes_the_place_of_a_song_left_out(tmp_path):
    """In the same era, also if another release of it is named."""
    records = [r for n in range(1, 7) for song, count in (("x", 9), ("y", 5)) for r in plays(f"{song}{n}", n, count)]
    remaster = [r | {"master_metadata_track_name": "Song x2 - Remastered"} for r in plays("again", 2, 2, "x2")]
    history = history_from(tmp_path, records + remaster)
    assert names(life_in_songs(history, ERAS, limit=6)) == ["x1", "x2", "x3", "x4", "x5", "x6"]
    for out in ("x2", "again"):
        found = life_in_songs(history, ERAS, limit=6, left_out=[f"spotify:track:{out}"])
        assert names(found) == ["x1", "y2", "x3", "x4", "x5", "x6"]
