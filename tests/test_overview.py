import pandas as pd
import pytest

from leitmotif.overview import overview, top_artists, top_songs

from .conftest import history_from, play


@pytest.fixture
def two_years(tmp_path):
    """2023: a on 1–3 January (an hour in all) and b for two hours on the 10th. 2024: c once."""
    return history_from(
        tmp_path,
        [
            *(play(f"2023-01-0{day}T10:00:00Z", "a", ms=1_200_000, artist="Often") for day in (1, 2, 3)),
            play("2023-01-10T10:00:00Z", "b", ms=7_200_000, artist="Long"),
            play("2023-01-20T10:00:00Z", "skipped", ms=29_999),
            play("2024-05-01T10:00:00Z", "c", artist="Often"),
        ],
    )


def test_overview_per_year(two_years):
    table = overview(two_years, min_plays=1)
    assert table.index.year.tolist() == [2023, 2024]
    year = table.iloc[0]
    assert year[["plays", "songs", "artists", "days"]].tolist() == [4, 2, 2, 4]
    assert (year["hours"], year["minutes_per_day"]) == pytest.approx((3, 45))
    assert (year["busiest_day"], year["busiest_hours"]) == (pd.Timestamp("2023-01-10"), pytest.approx(2))
    assert (year["streak_days"], year["streak_start"]) == (3, pd.Timestamp("2023-01-01"))


def test_overview_of_everything(two_years):
    table = overview(two_years, freq=None, min_plays=1)
    assert table.index.tolist() == ["All time"]
    assert (table["plays"].iloc[0], table["songs"].iloc[0], table["artists"].iloc[0]) == (5, 3, 2)


def test_songs_by_plays_and_artists_by_time(two_years):
    songs = top_songs(two_years, min_plays=1)
    assert songs["name"].tolist() == ["Song a", "Song b", "Song c"]
    assert songs["rank"].tolist() == [1, 2, 1]
    assert top_artists(two_years, min_plays=1)["artist"].tolist() == ["Long", "Often", "Often"]
    assert top_songs(two_years, freq=None, limit=1, min_plays=1)["plays"].tolist() == [3]


def test_periods_with_few_plays_are_left_out(two_years):
    assert overview(two_years, min_plays=4).index.year.tolist() == [2023]
    assert overview(two_years).empty and top_songs(two_years).empty


@pytest.mark.parametrize("freq", ["YS", None])
def test_without_music(tmp_path, freq):
    history = history_from(tmp_path, [play("2024-01-01T10:00:00Z", episode="e")])
    assert overview(history, freq, min_plays=0).empty
    assert top_songs(history, freq, min_plays=0).empty and top_artists(history, freq, min_plays=0).empty
