import datetime as dt

import pandas as pd
import pytest

from leitmotif.discovery import song_plays
from leitmotif.guessing import telling_songs
from leitmotif.replay import weekly_favourites

from .conftest import history_from, plays


def test_favourites_of_the_last_four_weeks(tmp_path):
    # Monday 1 January 2024: "a" in the first week, "b" in the first ten days of February
    found = weekly_favourites(
        song_plays(history_from(tmp_path, plays("a", 1, 7) + plays("b", 2, 10))),
        dt.date(2024, 1, 3),
        dt.date(2024, 3, 10),
        5,
    )
    assert [f"{week:%m-%d}" for week in found.index][:2] == ["01-01", "01-08"] and len(found) == 10
    uris = [[uri[-1] for uri in songs] for songs in found["songs"]]
    assert uris == [["a"]] * 4 + [["b"]] * 5 + [[]]
    assert found["minutes"].iloc[[0, 4, 5]].tolist() == pytest.approx([n * 200 / 60 for n in (7, 4, 6)])
    assert found["minutes"].gt(0).tolist() == [True, False, False, False, True, True, *[False] * 4]


def test_only_the_most_played(tmp_path):
    records = plays("a", 1, 3) + plays("b", 1, 7) + plays("c", 1, 5)
    first = dt.date(2024, 1, 1)
    found = weekly_favourites(song_plays(history_from(tmp_path, records)), first, first, 2)
    assert [uri[-1] for uri in found["songs"].iloc[0]] == ["b", "c"]


def test_songs_that_belong_to_one_year(tmp_path):
    clear = plays("clear", 5, 9, year=2022) + plays("clear", 5, 4, year=2023)
    unclear = plays("unclear", 5, 9, year=2022) + plays("unclear", 5, 5, year=2023)
    few = plays("few", 5, 3, year=2022)
    found = telling_songs(song_plays(history_from(tmp_path, clear + unclear + few)))
    assert found[["name", "plays"]].values.tolist() == [["Song clear", 9]]
    assert found["month"].tolist() == [pd.Timestamp("2022-05-01")]


def test_no_songs_to_guess(tmp_path):
    assert telling_songs(song_plays(history_from(tmp_path, plays("a", 1, 2)))).empty
