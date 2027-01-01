"""Single days, and the calendar."""

from ..conftest import history_from, play, plays
from .site import overview, site


def test_a_single_day(tmp_path):
    evening = [play(f"2024-07-01T{time}:00Z", "a", ms=240_000) for time in ("20:04", "20:08")]
    skipped = play("2024-07-01T20:08:10Z", "b", ms=10_000, reason_end="fwdbtn")
    late = [play("2024-07-01T23:58:00Z", "b"), play("2024-07-02T00:04:00Z", "a")]
    client = site(history_from(tmp_path, [*evening, skipped, *late]))
    page = overview(client, "2024-07-01..2024-07-01")
    assert (page["period"]["previous"], page["period"]["next"]) == (None, "2024-07-02..2024-07-02")
    assert page["comparison"] is None
    day = page["day"]
    assert day["offset"] == 120  # summer time in Austria
    first, second = day["sessions"]
    assert [(p["at"], p["name"], p["skipped"]) for p in first["plays"]] == [
        ("22:00", "Song a", False), ("22:04", "Song a", False), ("22:08", "Song b", True),
    ]  # fmt: skip
    assert [p["minutes"] for p in first["plays"]] == [4, 4, 0.17]
    assert (first["start"], first["end"], first["minutes"], first["silence"]) == ("22:00", "22:08", 8, None)
    assert (second["start"], second["ended"], second["silence"]) == ("01:54", "02:04", 226)
    assert overview(client, "2024-07-02..2024-07-02")["day"]["sessions"][0]["began"] == "01:54"
    assert overview(client, "2024-07")["day"] is None and overview(client, "2024-07-01..2024-07-02")["day"] is None


def test_a_single_day_without_music_or_countries(tmp_path):
    client = site(history_from(tmp_path, [r | {"conn_country": None} for r in plays("a", 1, 3)[::2]]))
    assert overview(client, "2024-01-02..2024-01-02")["day"] is None
    day = overview(client, "2024-01-01..2024-01-01")["day"]
    assert day["offset"] is None and day["sessions"][0]["end"] == "10:00"


def test_every_day_in_the_calendar(client):
    calendar = overview(client, "all")["calendar"]
    assert calendar["first"] == "2023-01-01"  # without the stray play
    assert len(calendar["minutes"]) == 424 and sum(n > 0 for n in calendar["minutes"]) == 140
    assert calendar["steps"] == sorted(calendar["steps"]) and len(calendar["steps"]) == 4
    assert overview(client, "2023")["calendar"] is None


def test_the_busiest_day_in_minutes(tmp_path):
    hours = [play(f"2024-01-10T{hour}:00:00Z", "a", ms=3_600_000) for hour in (12, 14, 16)]
    numbers = overview(site(history_from(tmp_path, plays("a", 1, 5) + hours)), "all")["numbers"]
    assert (numbers["busiest_day"], numbers["busiest_minutes"]) == ("2024-01-10", 180)


def test_the_best_90_days_count_remixes_together(tmp_path):
    remix = [r | {"master_metadata_track_name": "Song a - Night Remix"} for r in plays("r", 2, 18, "A")]
    found = site(history_from(tmp_path, plays("a", 1, 18, "A") + remix)).get("/api/timeline").json()
    assert sorted(one["name"] for one in found["week"]) == ["Song a", "Song a - Night Remix"]
    assert [(one["name"], one["plays"]) for one in found["quarter"]] == [("Song a", 36)]
