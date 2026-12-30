import pandas as pd
import pytest

from leitmotif.genres import artist_genres, distinct_genres, genre_years, known_share, top_genres

from .conftest import history_from, play, plays

GENRES = {"A": ["rock", "metal"], "B": ["rock"]}


def test_only_artists_with_a_genre_count():
    uris = {"A": "a", "B": "b", "C": "c", "D": "d"}
    artists = {"a": {"name": "A", "genres": ["rock"]}, "b": {"name": "B", "genres": []}, "c": None}
    assert artist_genres(uris, artists) == {"A": ["rock"]}


def test_top_genres(tmp_path):
    short = [play("2024-05-01T10:00:00Z", "b", ms=29_999, artist="B")]
    history = history_from(tmp_path, plays("a", 1, 6, "A") + plays("b", 2, 12, "B") + plays("c", 3, 6, "C") + short)
    table = top_genres(history, GENRES)
    assert table["genre"].tolist() == ["rock", "metal"]
    assert table["artists"].tolist() == [["B", "A"], ["A"]]
    assert table["hours"].tolist() == pytest.approx([1, 1 / 3])
    assert table["share"].tolist() == pytest.approx([1, 1 / 3])  # C isn't part of the whole
    assert known_share(history, GENRES) == pytest.approx(0.75)


def test_genres_with_nearly_the_same_listening_share_a_row(tmp_path):
    history = history_from(tmp_path, plays("a", 1, 16, "A") + plays("b", 2, 4, "B") + plays("c", 3, 5, "C"))
    genres = {"A": ["metal", "rock", "loud"], "B": ["rock"], "C": ["pop", "loud"]}
    table = distinct_genres(history, genres, top=5)
    # loud (21 plays) and rock (20) have 16 of 25 in common; metal has 16 of the 21 of loud, and of the 20 of rock
    assert dict(zip(table["genre"], table["also"], strict=True)) == {"loud": [], "rock": ["metal"], "pop": []}
    assert table["hours"].is_monotonic_decreasing
    first = distinct_genres(history, genres, top=2)
    assert first["genre"].tolist() == ["loud", "rock"] and first["also"].tolist() == [[], ["metal"]]


def test_genre_years(tmp_path):
    few = plays("a", 1, 2, "A", year=2021)
    history = history_from(tmp_path, few + plays("b", 1, 10, "B", year=2022) + plays("a", 1, 10, "A", year=2023))
    table = genre_years(history, {"A": ["metal", "pop"], "B": ["rock"]}, top=1, min_plays=5)
    assert table.index.tolist() == ["rock", "metal"]  # by the year they were biggest in; pop is the same as metal
    assert table.columns.tolist() == [pd.Timestamp("2022-01-01"), pd.Timestamp("2023-01-01")]
    assert table.to_numpy().tolist() == [[1, 0], [0, 1]]


def test_without_known_genres(tmp_path):
    history = history_from(tmp_path, plays("a", 1, 3, "A"))
    assert top_genres(history, {}).empty and distinct_genres(history, {}, 5).empty and genre_years(history, {}).empty
    assert known_share(history, {}) == 0 and known_share(history.iloc[:0], {}) is None
