import json

import pandas as pd
import pytest

from leitmotif import metadata
from leitmotif.discovery import discovery_rate, release_ages, release_decades, song_releases

from .conftest import history_from, play


@pytest.fixture
def released(tmp_path):
    """Puts tracks with these release dates in the metadata cache."""

    def _released(**dates):
        tracks = {
            f"spotify:track:{track}": {"duration_ms": 200_000, "album": {"release_date": date}}
            for track, date in dates.items()
        }
        (tmp_path / "cache").mkdir(exist_ok=True)
        (tmp_path / "cache" / "tracks.json").write_text(json.dumps(tracks), encoding="utf-8")

    return _released


def daily(track, start, count):
    return [play(f"{day:%Y-%m-%d}T10:00:00Z", track) for day in pd.date_range(start, periods=count)]


def test_release_dates_of_any_precision(released):
    released(year="1975", month="1975-10", day="1975-10-31", none=None, zero="0000")
    dates = metadata.cached_recordings()["release_date"].dt.strftime("%Y-%m-%d")
    assert dates.fillna("").tolist() == ["1975-01-01", "1975-10-01", "1975-10-31", "", ""]


def test_another_release_of_a_song_is_not_a_discovery(tmp_path, released):
    released(single="2019-03-01", album="2020-01-01")
    same_title = {"master_metadata_track_name": "Song"}
    first = play("2024-01-01T10:00:00Z", "single") | same_title
    later = [play(f"2024-06-0{day}T10:00:00Z", "album") | same_title for day in (1, 2)]
    songs = song_releases(history_from(tmp_path, [first, *later]))
    assert songs["spotify_track_uri"].tolist() == ["spotify:track:album"]
    assert songs["discovered"][0].date() == pd.Timestamp("2024-01-01").date()
    assert songs["released"][0] == pd.Timestamp("2019-03-01")
    assert songs["plays"][0] == 3


def test_a_short_first_play_is_not_a_discovery(tmp_path):
    history = history_from(
        tmp_path,
        [
            play("2024-01-01T10:00:00Z", "a", ms=29999),
            play("2024-02-01T10:00:00Z", "a"),
            play("2024-01-01T11:00:00Z", "b", ms=5000),
        ],
    )
    songs = song_releases(history)
    assert songs["name"].tolist() == ["Song a"]
    assert songs["discovered"][0].month == 2


def test_discovery_rate(tmp_path):
    history = history_from(
        tmp_path,
        daily("stray", "2020-05-01", 2)  # doesn't start the warm-up
        + daily("old", "2022-01-01", 640)
        + daily("kept", "2023-01-01", 10)
        + daily("kept", "2023-05-01", 1)
        + daily("dropped", "2023-01-01", 10)
        + daily("late", "2023-08-01", 10),
    )
    rate = discovery_rate(history, min_plays=1)
    assert rate.index[0] == pd.Timestamp("2023-01-01")  # a year after regular listening began
    assert rate["Discovered"].tolist() == [2, 0, 1, 0]
    assert rate["New to you"].tolist() == pytest.approx([20 / 110, 0, 10 / 102, 0])
    assert rate["Kept"].iloc[0] == 0.5
    assert rate["Kept"].iloc[1:].isna().all()  # nothing discovered, or too recently to tell


def test_periods_with_few_plays_are_empty(tmp_path):
    history = history_from(tmp_path, daily("a", "2022-01-01", 420) + daily("a", "2023-07-01", 60))
    rate = discovery_rate(history)
    assert rate["New to you"].isna().tolist() == [False, True, False]
    assert discovery_rate(history_from(tmp_path / "few", daily("a", "2022-01-01", 5))).empty


def test_release_ages(tmp_path, released):
    released(early="2025-01-01", new="2023-06-01", mid="2020", old="1975")
    history = history_from(
        tmp_path, [r for track in ["early", "new", "mid", "old", "unknown"] for r in daily(track, "2024-01-01", 10)]
    )
    ages = release_ages(history, min_plays=40)
    assert ages.iloc[0].to_dict() == pytest.approx(
        {"Under 1 year": 0.5, "1 to 10 years": 0.25, "Over 10 years": 0.25, "Known date": 0.8}
    )
    assert release_ages(history, min_plays=41).empty


def test_release_decades(tmp_path, released):
    released(a="1975", b="1979-05-01", c="2020")
    history = history_from(tmp_path, [r for track in "abcd" for r in daily(track, "2024-01-01", 1)])
    decades = release_decades(history)
    assert decades["plays"].to_dict() == {"1970s": 2, "2020s": 1, "Unknown": 1}
    assert decades["share"].sum() == 1


def test_without_cached_metadata(tmp_path):
    history = history_from(tmp_path, daily("a", "2024-01-01", 60))
    assert release_ages(history).empty
    assert release_decades(history).index.tolist() == ["Unknown"]
