import datetime as dt

import pandas as pd
import pytest

from leitmotif.days import day_sessions, fifths, minutes_per_day
from leitmotif.sessions import session_plays

from .conftest import history_from, play

DAY = dt.date(2024, 3, 5)


def ending(day, time, track="a", **more):
    """A 10-minute play that ends then."""
    return play(f"2024-03-{day:02}T{time}:00Z", track, ms=600_000) | more


def test_the_sessions_of_a_day(tmp_path):
    computer = {"platform": "windows", "shuffle": True}
    items = [ending(5, "10:10"), ending(5, "10:25", "b"), ending(5, "15:10", **computer), ending(6, "15:10")]
    items.append(play("2024-03-05T10:26:00Z", "c", ms=20_000))  # too short to count
    first, second = day_sessions(session_plays(history_from(tmp_path, items)), DAY)
    assert first.plays["spotify_track_uri"].tolist() == [f"spotify:track:{track}" for track in "abc"]
    assert (f"{first.start:%H:%M}", f"{first.end:%H:%M}", first.minutes) == ("10:00", "10:26", 20)
    assert (first.device, first.shuffled) == ("Phone or tablet", False)
    assert (second.device, second.shuffled) == ("Computer", True)
    assert first.began is first.ended is second.began is second.ended is None


def test_a_session_past_midnight_knows_its_other_part(tmp_path):
    items = [ending(4, "23:55"), ending(5, "00:12"), ending(5, "23:58"), ending(6, "00:20")]
    first, second = day_sessions(session_plays(history_from(tmp_path, items)), DAY)
    assert (first.began, first.ended) == (pd.Timestamp("2024-03-04T23:45Z"), None)
    assert (second.began, second.ended) == (None, pd.Timestamp("2024-03-06T00:20Z"))
    assert len(first.plays) == len(second.plays) == 1


def test_a_day_without_music(tmp_path):
    assert day_sessions(session_plays(history_from(tmp_path, [ending(4, "10:00")])), DAY) == []


def test_minutes_per_day(tmp_path):
    items = [ending(4, "10:00"), ending(4, "12:00"), play("2024-03-06T10:00:00Z", "a", ms=30_000 - 1)]
    items.append(play("2024-03-07T10:00:00Z", "a", ms=30_000))  # counts, so it isn't a day without music
    found = minutes_per_day(history_from(tmp_path, items), dt.date(2024, 3, 3), dt.date(2024, 3, 7))
    assert found.tolist() == [0, 20, 0, 0, 1]


def test_fifths_leave_out_the_days_without_music():
    assert fifths(pd.Series([0, 0, 0, 10, 20, 30, 40, 50, 60])) == pytest.approx([20, 30, 40, 50])
    assert fifths(pd.Series([0, 0])) == []
