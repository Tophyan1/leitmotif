import datetime as dt

import pandas as pd

from leitmotif.comebacks import comebacks
from leitmotif.discovery import song_plays

from .conftest import history_from, play

REGULAR = dt.date(2020, 1, 1)


def daily(track, start, count, **more):
    return [play(f"{day:%Y-%m-%d}T10:00:00Z", track) | more for day in pd.date_range(start, periods=count)]


def found(tmp_path, items, regular=REGULAR):
    return comebacks(song_plays(history_from(tmp_path, items)), regular)


def test_only_songs_that_stayed(tmp_path):
    stayed = daily("a", "2020-01-01", 3) + daily("a", "2022-01-01", 5)
    once = daily("b", "2020-01-01", 3) + daily("b", "2022-01-01", 4)
    soon = daily("c", "2020-01-01", 3) + daily("c", "2020-12-01", 9)
    (row,) = found(tmp_path, stayed + once + soon).itertuples()
    assert (row.name, row.since, row.days) == ("Song a", 5, 729)
    assert (f"{row.left:%Y-%m-%d}", f"{row.back:%Y-%m-%d}") == ("2020-01-03", "2022-01-01")
    assert row.picked  # "clickrow"


def test_a_song_can_come_back_twice(tmp_path):
    shuffled = {"reason_start": "trackdone", "shuffle": True}
    items = daily("a", "2020-01-01", 1) + daily("a", "2021-06-01", 6) + daily("a", "2024-01-01", 7, **shuffled)
    table = found(tmp_path, items)
    assert table["since"].tolist() == [7, 6]  # longest silence first, and each until the next one
    assert table["picked"].tolist() == [False, True]


def test_plays_from_before_regular_listening_do_not_count(tmp_path):
    items = daily("a", "2020-01-01", 1) + daily("a", "2022-01-01", 6)
    assert found(tmp_path, items, dt.date(2021, 1, 1)).empty
