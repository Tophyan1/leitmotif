import pytest

from leitmotif.comparison import movers

from .conftest import history_from, play, plays


def test_movers(tmp_path):
    short = [play("2024-02-20T10:00:00Z", "a", ms=29_999, artist="A")]
    items = plays("a", 1, 9, "A") + plays("b", 1, 2, "B") + plays("b", 2, 6, "B") + plays("c", 2, 1, "C") + short
    history = history_from(tmp_path, items)
    january = history["ts"].dt.month == 1
    songs = movers(history[~january], history[january], "song")
    assert songs["name"].tolist() == ["Song b", "Song c", "Song a"] and songs["artist"].tolist() == ["B", "C", "A"]
    assert songs[["one", "other", "change"]].to_numpy().tolist() == [[6, 2, 4], [1, 0, 1], [0, 9, -9]]
    artists = movers(history[~january], history[january], "artist", scale=(2, 1))
    assert artists.index.tolist() == ["B", "C", "A"]
    assert artists["one"]["B"] == pytest.approx(2 * 6 * 200 / 3600) and artists["other"]["B"] == pytest.approx(1 / 9)
