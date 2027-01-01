"""The timeline of obsessions."""

from ..conftest import history_from, play, plays
from .site import get, site


def test_the_timeline(tmp_path):
    binge = [play(f"2024-03-0{day}T{hour}:00:00Z", "b", artist="B") for day in (4, 5, 6) for hour in (10, 11, 12)]
    client = site(history_from(tmp_path, plays("a", 1, 28, "A") + binge + plays("c", 5, 3, "C")))
    found = client.get("/api/timeline").json()
    assert [(one["name"], one["first"], one["plays"]) for one in found["week"]] == [
        ("Song b", "2024-03-04", 9),
        ("Song a", "2024-01-01", 7),
    ]
    assert (found["first"], found["last"]) == ("2024-01-01", "2024-05-03")
    assert [(one["name"], one["plays"]) for one in found["quarter"]] == [("Song a", 28)]
    assert found["week"][0]["share"] == 1 and found["week"][0]["last"] == "2024-03-10"
    march = client.get("/api/timeline", params={"period": "2024-03"}).json()
    assert [one["name"] for one in march["week"]] == ["Song b"]
    assert client.get("/api/timeline", params={"period": "x"}).status_code == 404


def test_the_year_after_an_obsession(tmp_path):
    kept = [r for month in (8, 9, 10, 11) for r in plays("kept", month, 5, "K", 2023)]
    always = [r for month in range(1, 13) for r in plays(f"m{month}", month, 1, "X", 2023)]
    late = plays("late", 3, 7, "L", 2024)
    obsessed = plays("kept", 1, 20, "K", 2023) + plays("gone", 2, 20, "G", 2023)
    client = site(history_from(tmp_path, obsessed + kept + always + late))
    page = get(client, "timeline")["fading"]
    assert [(song["name"], song["fate"], sum(song["months"][6:])) for song in page["songs"]] == [
        ("Song kept", "stayed", 20), ("Song gone", "burnt", 0),
    ]  # fmt: skip
    assert page["songs"][1]["plays"] == 7 and page["songs"][1]["months"] == [13, *[0] * 11]
    assert page["recent"] == 1 and page["middle"][0] == 1
    assert [song["name"] for song in get(client, "timeline", period="2023-02")["fading"]["songs"]] == ["Song gone"]
    assert get(client, "timeline", period="2024")["fading"] is None
