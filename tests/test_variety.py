import numpy as np
import pandas as pd
import pytest

from leitmotif import variety as module
from leitmotif.variety import favourite_artists, variety

from .conftest import history_from, play


def year_of(year, counts, ms=200_000):
    """Plays in `year`, a few minutes apart: {artist: number of plays}."""
    artists = [artist for artist, count in counts.items() for _ in range(count)]
    times = pd.date_range(f"{year}-02-01", periods=len(artists), freq="5min")
    return [
        play(f"{at:%Y-%m-%dT%H:%M:%SZ}", artist, artist=artist, ms=ms)
        for at, artist in zip(times, artists, strict=True)
    ]


def test_variety_per_year(tmp_path, monkeypatch):
    monkeypatch.setattr(module, "SAMPLE", 20)
    few = year_of(2021, {"a": 20, "b": 20})
    many = year_of(2023, {f"m{i}": 2 for i in range(20)})
    table = variety(history_from(tmp_path, few + year_of(2022, {"a": 19}) + many))
    assert table.index.year.tolist() == [2021, 2022, 2023]
    assert table["Top 10 artists"].tolist() == pytest.approx([1.0, np.nan, 0.5], nan_ok=True)
    assert table["Artists per 1,000 plays"].iloc[0] == pytest.approx(2)
    assert table["Artists per 1,000 plays"].iloc[2] == pytest.approx(20 * (1 - 20 * 19 / (40 * 39)))


def test_listening_more_is_not_more_variety(tmp_path, monkeypatch):
    monkeypatch.setattr(module, "SAMPLE", 20)
    artists = {f"a{i}": 3 for i in range(10)}
    more = dict.fromkeys(artists, 30)
    table = variety(history_from(tmp_path, year_of(2021, artists) + year_of(2022, more)))
    less, full = table["Artists per 1,000 plays"]
    assert less == pytest.approx(full, rel=0.1)


def test_a_sample_of_all_plays_has_every_artist():
    assert module._expected_artists(np.array([5, 3, 2]), 10, 10) == pytest.approx(3)


def test_favourite_artist_by_time_or_streams(tmp_path):
    long, short = year_of(2021, {"long": 20}, ms=600_000), year_of(2021, {"short": 40}, ms=60_000)
    skipped = year_of(2021, {"skipped": 90}, ms=29_999)
    history = history_from(tmp_path, long + short + skipped + year_of(2022, {"few": 49}))
    by_time = favourite_artists(history)
    assert by_time.index.year.tolist() == [2021]
    assert by_time.iloc[0].to_dict() == pytest.approx(
        {"artist": "long", "plays": 20, "hours": 10 / 3, "share": 200 / 240}
    )
    by_streams = favourite_artists(history, by="streams")
    assert (by_streams["artist"].iloc[0], by_streams["share"].iloc[0]) == ("short", pytest.approx(40 / 60))
    with pytest.raises(ValueError, match="by must be"):
        favourite_artists(history, by="popularity")


def test_without_music(tmp_path):
    history = history_from(tmp_path, [play("2024-01-01T10:00:00Z", episode="e")])
    assert variety(history).empty and favourite_artists(history).empty
