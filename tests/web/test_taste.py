"""The Taste page."""

import json

from ..conftest import history_from, play, plays
from .site import get, overview, site


def test_where_listening_comes_from(tmp_path):
    records = [r for month in (1, 2, 3) for r in plays("a", month, 28, "A", year=2023)]
    records += [r for month in (1, 2, 3) for track in "ab" for r in plays(track, month, 28, "A")]
    found = get(site(history_from(tmp_path, records)), "taste")["layers"]
    assert (found["years"], found["since"]) == ([2023, 2024], "2023-09-28")
    assert [part["values"] for part in found["parts"]] == [[1, 0], None, None, None, [0.5, 0.5]]
    assert [[(song["name"], song["plays"]) for song in songs] for songs in found["songs"]] == [
        [("Song a", 84)], [("Song b", 84)],
    ]  # fmt: skip


def test_no_layers_of_one_year(tmp_path):
    assert get(site(history_from(tmp_path, plays("a", 1, 28))), "taste")["layers"] is None


def test_no_layers_without_a_quarter_of_enough_plays(tmp_path):
    """Songs found in two years, but never 50 plays in a quarter."""
    history = history_from(tmp_path, plays("a", 1, 25, year=2023) + plays("b", 1, 25))
    assert get(site(history), "taste")["layers"] is None


def test_comebacks_belong_to_when_they_returned(tmp_path):
    records = plays("always", 1, 28, year=2022) + plays("back", 1, 28, "A", 2022) + plays("back", 6, 6, "A", 2023)
    client = site(history_from(tmp_path, records))
    (song,) = get(client, "taste", period="2023")["comebacks"]["songs"]
    assert (song["name"], song["plays"], song["left"], song["back"]) == ("Song back", 6, "2022-01-28", "2023-06-01")
    assert get(client, "taste", period="2022")["comebacks"]["songs"] == []
    alone = site(history_from(tmp_path, plays("a", 1, 28)))
    assert get(alone, "taste")["comebacks"] is None


def test_taste(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    released = {"a": "1985", "b": "2023-12-01", "c": None}
    tracks = {
        f"spotify:track:{track}": {
            "duration_ms": 200_000,
            "album": {"release_date": date},
            "artists": [{"uri": f"spotify:artist:{track}", "name": track.upper()}],
        }
        for track, date in released.items()
    }
    artists = {"spotify:artist:a": {"name": "A", "genres": ["rock", "metal"]}, "spotify:artist:b": {"genres": ["pop"]}}
    (cache / "tracks.json").write_text(json.dumps(tracks), encoding="utf-8")
    (cache / "artists.json").write_text(json.dumps(artists), encoding="utf-8")
    records = [r for month in range(1, 13) for r in plays("a", month, 28, "A", year=2022)]
    records += plays("a", 1, 28, "A") + plays("b", 1, 14, "B") + plays("c", 1, 14, "C") + plays("a", 9, 28, "A")
    client = site(history_from(tmp_path, records))

    page = get(client, "taste", period="2024-01")
    genres = page["genres"]
    assert genres["known"] == 0.75  # nothing is known about C
    assert [(g["name"], g["also"], g["hours"], g["artist_count"]) for g in genres["top"]] == [
        ("metal", ["rock"], 1.56, 1),  # the same listening
        ("pop", [], 0.78, 1),
    ]
    assert genres["top"][1]["artists"][0]["name"] == "B"
    assert (genres["years"]["years"], genres["years"]["names"]) == ([2022, 2024], ["metal", "pop"])
    assert genres["years"]["also"] == [["rock"], []]
    assert genres["years"]["shares"] == [[1, 0.8], [0, 0.2]]
    assert page["variety"]["artists"] is None  # too few plays
    assert page["variety"]["years"] == []
    assert [(p["year"], p["rank"], p["share"]) for p in page["reigns"]] == [
        (2022, 1, 1), (2024, 1, 0.6667), (2024, 2, 0.1667), (2024, 3, 0.1667),
    ]  # fmt: skip
    names = [p["name"] for p in page["reigns"]]
    assert names[:2] == ["A", "A"] and set(names[2:]) == {"B", "C"}
    new = page["new"]
    assert (new["since"], new["new"], new["discovered"], new["kept"]) == ("2023-01-01", 0.5, 2, 0)
    assert new["parts"][0]["new"] == 0.5 and new["parts"][0]["period"] == "2024-01-01..2024-03-31"
    assert page["ages"]["now"] == [0.3333, 0, 0.6667] and page["dated"] == 0.75
    assert [(d["name"], d["plays"]) for d in page["decades"]] == [("1980s", 28), ("2020s", 14)]

    first_year = get(client, "taste", period="2022")["new"]  # every song looks new then
    assert first_year["new"] is None and first_year["discovered"] == 0
    everything = get(client, "taste")["new"]
    assert everything["new"] == 0.3333 and everything["discovered"] == 2


def test_first_played_in_a_period(tmp_path):
    """Also in the first year, when every song is new; not for all time or a single day."""
    records = plays("a", 1, 5, year=2023) + plays("b", 2, 9, year=2023) + plays("a", 3, 9) + plays("c", 3, 4)
    records += [play("2024-02-01T10:00:00Z", "d", ms=5_000), play("2024-03-09T10:00:00Z", "d")]
    client = site(history_from(tmp_path, records))

    def found(period):
        first = overview(client, period)["first_played"]
        return first and (first["count"], [(song["uri"][-1], song["plays"]) for song in first["songs"]])

    assert found("2023") == (2, [("b", 9), ("a", 5)])
    assert found("2024") == (2, [("c", 4), ("d", 1)])
    assert found("2024-02") is None  # a play under 30 seconds doesn't count
    assert found("2023-02-03..2023-02-20") is None  # first played before it
    assert found("all") is None and found("2024-03-01..2024-03-01") is None
    rows = get(client, "songs", period="2024")["rows"]
    assert [(row["uri"][-1], row["new"]) for row in rows] == [("a", False), ("c", True), ("d", True)]


def test_how_old_songs_were_when_first_played(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    dates = {"a": "2023-12-20", "b": "1999"}
    tracks = {
        f"spotify:track:{t}": {"duration_ms": 200_000, "album": {"release_date": d}, "artists": []}
        for t, d in dates.items()
    }
    (cache / "tracks.json").write_text(json.dumps(tracks), encoding="utf-8")
    client = site(history_from(tmp_path, plays("a", 1, 9) + plays("b", 1, 6) + plays("c", 1, 5) + plays("a", 5, 9)))

    days = {"days": 12, "amount": 12, "unit": "day", "about": False, "reissue": False}
    first = overview(client, "2024")["first_played"]["songs"]
    assert first[0]["age"] == days and first[2]["age"] is None
    assert (first[1]["age"]["amount"], first[1]["age"]["unit"], first[1]["age"]["about"]) == (25, "year", True)
    later = get(client, "songs", period="2024-05")["rows"]
    assert later[0]["age"] == days and not later[0]["new"]  # the first play ever, not the first in the period
    assert get(client, "song", id="a")["song"]["age"] == days


def test_taste_without_music_or_details(client):
    page = get(client, "taste", period="2022")
    assert page["genres"]["known"] is page["ages"]["now"] is page["dated"] is page["cover"] is None
    assert page["genres"]["top"] == page["decades"] == []
    page = get(client, "taste", period="2024")
    assert page["genres"]["known"] == page["dated"] == 0 and page["ages"]["now"] is None
    assert page["genres"]["years"] == {"years": [], "names": [], "also": [], "shares": []}
