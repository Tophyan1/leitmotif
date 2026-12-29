import json
import re

import pytest

from leitmotif.export import read_history_files
from leitmotif.history_page import history_data, history_page, periods_between, write_history_page

from .conftest import era, play, write_export


@pytest.fixture
def load(tmp_path):
    def _load(*records):
        write_export(tmp_path, {"h.json": list(records)})
        return read_history_files([tmp_path / "h.json"])

    return _load


def daily(month, plays_a_day, track="a", days=28):
    return [
        play(f"2024-{month:02d}-{day:02d}T{hour:02d}:00:00Z", track)
        for day in range(1, days + 1)
        for hour in range(plays_a_day)
    ]


def test_periods_between_eras(load):
    history = load(*daily(1, 4), *daily(2, 4), *daily(3, 1), *daily(4, 4))
    eras = [era("One", "2024-01-01", "2024-02-01"), era("Two", "2024-03-01", "2024-03-02")]
    assert [(p.kind, str(p.start), str(p.end)) for p in periods_between(history, eras)] == [
        ("transition", "2024-02-01", "2024-03-01"),
        ("quiet", "2024-03-02", "2024-04-29"),
    ]
    eras = [era("One", "2024-01-01", "2024-03-01"), era("Two", "2024-04-01", "2025-01-01")]
    assert [p.kind for p in periods_between(history, eras)] == ["quiet"]


def test_periods_between_skips_short_empty_and_overlapped_ones(load):
    history = load(*daily(1, 4), *daily(4, 4))
    short = [era("One", "2024-01-01", "2024-01-15"), era("Two", "2024-01-22", "2024-05-01")]
    assert periods_between(history, short) == []
    empty = [era("One", "2024-01-01", "2024-02-01"), era("Two", "2024-04-01", "2024-05-01")]
    assert periods_between(history, empty) == []
    nested = [era("Long", "2024-01-01", "2024-05-01"), era("Inside", "2024-01-05", "2024-01-10")]
    assert periods_between(history, nested) == []


def test_history_data(load):
    history = load(play("2022-05-01T10:00:00Z", "stray"), *daily(1, 2, "a"), *daily(2, 1, "b"))
    data = history_data(history, {"Eras": [era("January", "2024-01-01", "2024-02-01", description="Cold")]})
    assert data["chart_start"] == "2024-01-01" and data["first"] == "2022-05-01"
    assert data["totals"]["plays"] == 85 and data["totals"]["songs"] == 3
    assert len(data["months"]) == 22  # months without plays are there too
    january = next(p for p in data["era_sets"][0]["periods"] if p["kind"] == "era")
    assert (january["plays"], january["description"]) == (56, "Cold")
    assert january["songs"][0] == {"name": "Song a", "artist": "Artist A", "uri": "spotify:track:a", "plays": 56}
    assert january["artists"][0]["share"] == 1
    assert data["obsessions"]["short"][0]["name"] == "Song a"


def test_favourite_artist_per_year(load):
    history = load(play("2022-05-01T10:00:00Z", "stray"), *daily(1, 2, "a"))
    assert history_data(history, {})["years"] == [
        {"year": 2024, "artist": "Artist A", "hours": 3.1, "share": 1.0, "top10": None, "per_1000": None}
    ]


def test_numbers(load):
    history = load(play("2022-05-01T10:00:00Z", "stray"), *daily(1, 2, "a"))
    everything, year = history_data(history, {})["numbers"]
    assert (everything["label"], everything["plays"], everything["songs"]) == ("All time", 57, 2)
    # The first play ended at midnight, so it started in 2023
    assert (year["label"], year["plays"], year["hours"], year["days"]) == ("2024", 55, 3.1, 28)
    assert year["streak"] == ["2024-01-01", 28]
    assert year["top_songs"] == [{"name": "Song a", "artist": "Artist A", "uri": "spotify:track:a", "plays": 55}]
    assert year["top_artists"] == [{"name": "Artist A", "hours": 3.1}]


def test_only_short_plays_have_no_numbers(load):
    data = history_data(load(*(record | {"ms_played": 5_000} for record in daily(1, 1))), {})
    assert data["numbers"] == [] and data["lookup"]["artists"] == [] and data["lookup"]["songs"] == []


def test_sessions(load):
    history = load(*daily(1, 1), *daily(2, 1, "b"), play("2024-03-01T00:00:00Z", "c", ms=7_200_000))
    found = history_data(history, {})["sessions"]
    # The first play ended at midnight, so its session began in 2023
    assert found["years"] == [{"year": 2024, "sessions": 56, "typical": 3, "long": 3}]
    assert found["longest"][0] == {"start": "2024-02-29", "minutes": 120, "plays": 1, "artist": "Artist A"}
    assert len(found["longest"]) == 10
    assert history_data(load(*daily(1, 1)), {})["sessions"]["years"] == []  # too few to tell


def test_lookup(load):
    history = load(*daily(1, 2, "a"), *daily(2, 1, "b"), play("2025-02-01T10:00:00Z", "c"))
    january = era("January", "2024-01-01", "2024-02-01")
    lookup = history_data(history, {"Life eras": [january], "Detected eras": [january]})["lookup"]
    assert lookup["era_set"] == 1 and lookup["releases"] == {}
    artist, song = lookup["artists"][0], lookup["songs"][1]
    assert (artist["name"], artist["plays"], artist["eras"]) == ("Artist A", 85, [1.0])
    assert artist["songs"] == [[0, 56], [1, 28], ["Song c", 1]]  # c has too few plays for an entry of its own
    assert (artist["year"], artist["years"]) == (2024, [4.7, 0.1])
    assert (song["name"], song["uri"], song["skips"], song["eras"]) == ("Song b", "spotify:track:b", 0.0, [0.0])


def test_pictures_go_with_their_artist(load):
    history = load(*daily(1, 2, "a"))
    artists = history_data(history, {}, pictures={"Artist A": "data:x", "Other": "data:y"})["lookup"]["artists"]
    assert [artist["picture"] for artist in artists] == ["data:x"]
    assert "picture" not in history_data(history, {})["lookup"]["artists"][0]


def test_lookup_without_detected_eras_or_countries(load):
    records = [{**record, "conn_country": None} for record in daily(1, 1)]
    lookup = history_data(load(*records), {"Life eras": [era("All", "2024-01-01", "2024-02-01")]})["lookup"]
    assert lookup["era_set"] is None
    assert lookup["songs"][0]["eras"] == [] and lookup["songs"][0]["clock"] == []


def test_lookup_knows_the_other_releases_of_a_song(load):
    same = [{**record, "master_metadata_track_name": "Song a"} for record in daily(2, 1, "b", days=6)]
    lookup = history_data(load(*daily(1, 1, "a"), *same), {"Eras": []})["lookup"]
    assert lookup["releases"] == {"spotify:track:b": "spotify:track:a"}
    assert [song["plays"] for song in lookup["songs"]] == [34]


def test_an_era_without_plays_is_empty(load):
    data = history_data(load(*daily(1, 1)), {"Eras": [era("Before", "2020-01-01", "2021-01-01")]})
    period = data["era_sets"][0]["periods"][0]
    assert (period["plays"], period["songs"], period["artists"]) == (0, [], [])


def test_page_keeps_titles_from_breaking_out_of_the_data(load, tmp_path):
    history = load(*daily(1, 1, "</script><script>alert(1)</script>"))
    path = write_history_page(
        history, {"Eras": [era("All", "2024-01-01", "2024-02-01")]}, path=tmp_path / "r" / "h.html"
    )
    page = path.read_text(encoding="utf-8")
    assert "<script>alert" not in page and "__HISTORY_DATA__" not in page
    embedded = json.loads(re.search(r'type="application/json">(.*?)</script>', page, re.DOTALL)[1])
    assert embedded["era_sets"][0]["periods"][0]["songs"][0]["name"].startswith("Song </script>")


def test_page_loads_nothing_from_the_internet():
    page = history_page({})
    assert "default-src 'none'; img-src data:;" in page
    assert not re.search(r"""(src|@import|url\()\s*=?\s*["']?https?:""", page)
