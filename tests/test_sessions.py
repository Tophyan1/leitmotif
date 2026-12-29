import pandas as pd
import pytest

from leitmotif.sessions import session_lengths, sessions

from .conftest import history_from, play


def ending(times, ms=600_000, artist="A", day="2024-01-01"):
    """10-minute plays ending at these times."""
    return [play(f"{day}T{time}:00Z", artist, ms=ms, artist=artist) for time in times]


def test_a_break_of_over_half_an_hour_starts_a_session(tmp_path):
    # Silence before each play: 0, 30 and 31 minutes
    found = sessions(history_from(tmp_path, ending(["10:10", "10:20", "11:00", "11:41"])))
    assert found["plays"].tolist() == [3, 1]
    assert found["minutes"].tolist() == pytest.approx([30, 10])  # without the pauses
    assert found["start"][0] == pd.Timestamp("2024-01-01T10:00Z")
    assert found["end"][0] == pd.Timestamp("2024-01-01T11:00Z")


def test_gap_can_be_changed(tmp_path):
    history = history_from(tmp_path, ending(["10:10", "10:20", "11:00", "11:41"]))
    assert len(sessions(history, gap_minutes=10)) == 3
    assert len(sessions(history, gap_minutes=31)) == 1


def test_sessions_can_pass_midnight(tmp_path):
    late, early = ending(["23:55"]), ending(["00:05"], day="2024-01-02")
    assert sessions(history_from(tmp_path, late + early))["plays"].tolist() == [2]


def test_stray_plays_are_no_session(tmp_path):
    records = ending(["10:00", "10:01"], ms=10_000) + ending(["15:00", "15:01"], ms=15_000)
    assert sessions(history_from(tmp_path, records))["start"].dt.hour.tolist() == [14]


def test_artist_listened_to_longest(tmp_path):
    records = ending(["10:01", "10:02"], ms=60_000, artist="Often") + ending(["10:15"], artist="Long")
    assert sessions(history_from(tmp_path, records))["artist"].tolist() == ["Long"]


def test_session_lengths(tmp_path):
    def year(year, minutes):
        days = pd.date_range(f"{year}-01-01", periods=len(minutes))
        return [play(f"{day:%Y-%m-%d}T12:00:00Z", "a", ms=m * 60_000) for day, m in zip(days, minutes, strict=True)]

    records = year(2021, range(1, 12)) + year(2022, [5]) + year(2023, [20] * 11)
    table = session_lengths(sessions(history_from(tmp_path, records)), min_sessions=11)
    assert table.index.year.tolist() == [2021, 2022, 2023]
    assert table["Sessions"].fillna(0).tolist() == [11, 0, 11]
    assert table["Typical minutes"].iloc[[0, 2]].tolist() == pytest.approx([6, 20])
    assert table["Long minutes"].iloc[[0, 2]].tolist() == pytest.approx([10, 20])
    assert table["Typical minutes"].isna().tolist() == [False, True, False]


def test_without_music(tmp_path):
    found = sessions(history_from(tmp_path, [play("2024-01-01T10:00:00Z", episode="e")]))
    assert found.empty and session_lengths(found).empty
