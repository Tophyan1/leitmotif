"""The Habits page."""

from ..conftest import history_from, play, plays
from .site import get, site


def test_habits(tmp_path):
    phone = plays("a", 1, 30, "A")
    computer = [r | {"platform": "windows 10", "shuffle": True, "reason_start": "trackdone"} for r in plays("b", 2, 28)]
    skipped = [r | {"ms_played": 5_000, "reason_end": "fwdbtn"} for r in computer]
    client = site(history_from(tmp_path, phone + computer + skipped))
    page = get(client, "habits", period="2024-02")
    assert dict(zip(page["devices"]["names"], page["devices"]["now"], strict=True)) == {
        "Phone or tablet": 0,
        "Computer": 1,
        "Speaker, TV or car": 0,
        "Other": 0,
    }
    assert page["starts"]["now"] == [1, 0, 0]
    assert page["skips"]["now"] == [0.5, 0.5, None]  # nothing without shuffle
    [quarter] = page["devices"]["parts"]
    assert quarter["period"] == "2024-01-01..2024-03-31" and quarter["values"] == [0.5172, 0.4828, 0, 0]
    skips = page["skips"]["parts"][0]
    assert (skips["values"], skips["counts"]) == ([0.3256, 0.5, None], [86, 56, 30])  # too few without shuffle
    assert sum(map(sum, page["week"])) == 28 and sum(page["years"][0]["plays"]) == 58
    assert get(client, "habits")["skips"]["now"] == [0.3256, 0.5, 0]


def test_habits_without_music(client):
    page = get(client, "habits", period="2022")
    assert page["week"] is page["cover"] is page["devices"]["now"] is page["skips"]["now"] is None
    assert page["sessions"]["count"] == 0 and page["sessions"]["longest"] == []


def test_sessions(tmp_path):
    def at(day, hour, minute, artist):
        return play(f"2024-01-{day:02}T{hour:02}:{minute:02}:00Z", artist.lower(), ms=1_200_000, artist=artist)

    night = [at(1, 23, 50, "A"), at(2, 0, 10, "A"), at(2, 0, 30, "B")]
    client = site(history_from(tmp_path, [*night, at(5, 12, 0, "B")]))
    page = get(client, "habits", period="2024-01")["sessions"]
    assert page["count"] == 2 and page["typical"] == 40 and page["years"] == []
    assert [(s["period"], s["minutes"], s["plays"], s["artist"]) for s in page["longest"]] == [
        ("2024-01-01..2024-01-02", 60, 3, "A"),
        ("2024-01-05..2024-01-05", 20, 1, "B"),
    ]
    assert get(client, "habits", period="2024-01-02..2024-01-04")["sessions"]["count"] == 0  # it began the day before
