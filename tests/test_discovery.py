import datetime as dt
import json

import pandas as pd
import pytest

from leitmotif import metadata
from leitmotif.discovery import (
    discovery_rate,
    first_ages,
    layers,
    release_ages,
    release_decades,
    song_plays,
    still_played,
)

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
    found = song_plays(history_from(tmp_path, [first, *later]))
    assert found["spotify_track_uri"].tolist() == ["spotify:track:album"] * 3
    assert found["discovered"].dt.date.unique().tolist() == [dt.date(2024, 1, 1)]
    assert found["released"].unique().tolist() == [pd.Timestamp("2019-03-01")]


def test_a_short_first_play_is_not_a_discovery(tmp_path):
    history = history_from(
        tmp_path,
        [
            play("2024-01-01T10:00:00Z", "a", ms=29999),
            play("2024-02-01T10:00:00Z", "a"),
            play("2024-01-01T11:00:00Z", "b", ms=5000),
        ],
    )
    found = song_plays(history)
    assert found["spotify_track_uri"].tolist() == ["spotify:track:a"]
    assert found["discovered"].dt.month.tolist() == [2]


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
    assert decades["hours"].tolist() == pytest.approx([400 / 3600, 200 / 3600, 200 / 3600])


def test_without_cached_metadata(tmp_path):
    history = history_from(tmp_path, daily("a", "2024-01-01", 60))
    assert release_ages(history).empty
    assert release_decades(history).index.tolist() == ["Unknown"]


def test_layers_go_by_the_year_a_song_was_discovered(tmp_path):
    stray = [play("2020-05-01T10:00:00Z", "old")]
    first = daily("old", "2022-01-01", 40) + daily("a", "2022-01-01", 40)
    second = daily("a", "2023-01-01", 60) + daily("b", "2023-01-01", 20)
    few = daily("b", "2023-07-01", 5)
    third = daily("old", "2023-10-01", 50)
    plays = song_plays(history_from(tmp_path, stray + first + second + few + third))
    found = layers(plays)
    assert found.columns.tolist() == [2022, 2023]  # the song from before regular listening is in the first one
    assert found.loc["2022-01-01"].tolist() == [1, 0]
    assert found.loc["2023-01-01"].tolist() == [0.75, 0.25]
    assert found.loc["2023-07-01"].isna().all()  # too few plays
    assert found.loc["2023-10-01"].tolist() == [1, 0]


def test_songs_you_still_play(tmp_path):
    items = daily("gone", "2022-01-01", 90) + daily("old", "2022-01-01", 30)
    items += daily("old", "2023-06-01", 5) + daily("older", "2022-02-01", 1) + daily("older", "2023-06-01", 9)
    items += daily("new", "2023-06-01", 10)
    since, songs = still_played(song_plays(history_from(tmp_path, items)), 1)
    assert since == dt.date(2022, 12, 10)
    assert songs[["layer", "name", "plays"]].to_numpy().tolist() == [[2023, "Song new", 10], [2022, "Song older", 9]]


def test_no_layers_without_regular_listening(tmp_path):
    assert layers(song_plays(history_from(tmp_path, daily("a", "2022-01-01", 5)))).empty


def ages_of(tmp_path, first, **album):
    """The age of a song first played on this day, from an album with these details."""
    track = {"name": "A", "duration_ms": 200_000, "album": {"name": "A", **album}}
    (tmp_path / "cache").mkdir(exist_ok=True)
    (tmp_path / "cache" / "tracks.json").write_text(json.dumps({"spotify:track:a": track}), encoding="utf-8")
    metadata._recordings.cache_clear()
    return first_ages(history_from(tmp_path, [play(f"{first}T10:00:00Z", "a")])).get("spotify:track:a")


@pytest.mark.parametrize(
    ("released", "first", "amount", "unit", "about"),
    [
        ("2024-03-10", "2024-03-10", 0, "day", False),
        ("2024-03-10", "2024-03-09", 0, "day", False),  # time zones
        ("2024-03-10", "2024-03-23", 13, "day", False),
        ("2024-03-10", "2024-03-24", 2, "week", False),
        ("2024-03-10", "2024-05-09", 8, "week", False),
        ("2024-03-10", "2024-05-10", 2, "month", False),
        ("2023-03-10", "2025-03-09", 23, "month", False),
        ("2023-03-10", "2025-03-10", 2, "year", False),
        ("2024", "2024-11-01", 0, "year", True),
        ("2012", "2024-01-05", 12, "year", True),
        ("2024-03", "2024-03-20", 0, "month", True),
        ("2024-03", "2024-05-01", 2, "month", True),
        ("2020-03", "2024-02-01", 3, "year", True),
    ],
)
def test_how_old_a_song_was_when_first_played(tmp_path, released, first, amount, unit, about):
    age = ages_of(tmp_path, first, release_date=released)
    assert (age.amount, age.unit, age.about, age.reissue) == (amount, unit, about, False)


def test_no_age_without_a_release_date_before_the_first_play(tmp_path):
    assert ages_of(tmp_path, "2024-03-10", release_date="2024-03-12") is None
    assert ages_of(tmp_path, "2024-03-10", release_date="2025") is None
    assert ages_of(tmp_path, "2024-03-10", release_date="0000") is None
    assert ages_of(tmp_path, "2024-03-10") is None


@pytest.mark.parametrize(
    ("album", "reissue"),
    [
        ({"name": "A (2011 Remaster)"}, True),
        ({"name": "Greatest Hits"}, True),
        ({"name": "Summer", "album_type": "compilation"}, True),
        ({"name": "Goldmaster", "album_type": "album"}, False),
    ],
)
def test_a_reissue_says_little_about_the_song(tmp_path, album, reissue):
    assert ages_of(tmp_path, "2024-03-10", release_date="2024-03-01", **album).reissue == reissue


def test_ages_go_by_the_first_counted_play_and_the_earliest_release(tmp_path, released):
    released(a="2024-02-01", b="2023-12-01")
    same = {"master_metadata_track_name": "Song"}
    records = [play("2024-02-05T10:00:00Z", "b", ms=5_000) | same]
    records += [play(f"2024-{month:02}-05T10:00:00Z", "a") | same for month in (3, 4, 5)]
    metadata._recordings.cache_clear()
    (age,) = first_ages(history_from(tmp_path, records)).values()
    assert (age.amount, age.unit) == (3, "month")


@pytest.mark.parametrize("exact", ["single", "album"])
def test_of_releases_with_the_same_date_the_exact_one_counts(tmp_path, released, exact):
    """One is from 1 January 2024, the other only from 2024, which is kept as that day."""
    other = {"single": "album", "album": "single"}[exact]
    released(**{exact: "2024-01-01", other: "2024"})
    same_title = {"master_metadata_track_name": "Song"}
    records = [play(f"2024-01-0{day}T10:00:00Z", track) | same_title for day, track in ((3, "single"), (4, "album"))]
    (age,) = first_ages(history_from(tmp_path, records)).values()
    assert (age.amount, age.unit, age.about) == (2, "day", False)
