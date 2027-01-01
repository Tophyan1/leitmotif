import datetime as dt
import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from leitmotif.web.app import create_app
from leitmotif.web.library import Library
from leitmotif.web.records import records_of

from .conftest import history_from, play, plays


def library_of(tmp_path, records):
    return Library(history_from(tmp_path, records), {})


def test_the_top_cover_is_that_of_the_first_song_in_the_list(tmp_path, monkeypatch):
    library = library_of(tmp_path, plays("a", 1, 9) + plays("b", 1, 5) + plays("b", 2, 5))
    monkeypatch.setattr(library.pictures, "cover_address", lambda uri: f"/covers/{uri[-1]}")
    calendar = library.calendar()
    assert [library.top_cover(calendar.period(text)) for text in ("2024-01", "2024-02", "all")] == [
        "/covers/a",
        "/covers/b",
        "/covers/b",
    ]
    assert library.top_cover(calendar.period("2023")) is None


def test_a_song_whose_most_played_release_has_no_artist(tmp_path):
    """Another release of it, with the same recording, has one."""
    track = {"duration_ms": 200_000, "external_ids": {"isrc": "X"}, "artists": []}
    (tmp_path / "cache").mkdir()
    cached = {f"spotify:track:{uri}": track for uri in ("nameless", "named")}
    (tmp_path / "cache" / "tracks.json").write_text(json.dumps(cached), encoding="utf-8")
    nameless = [r | {"master_metadata_album_artist_name": None} for r in plays("nameless", 1, 25)]
    library = library_of(tmp_path, nameless + plays("named", 2, 5, "A"))
    assert library.song_of("spotify:track:named") == "spotify:track:nameless"
    assert library.artist_of("A") == "A"
    client = TestClient(create_app(library), base_url="http://127.0.0.1:8750")
    for page in ("overview", "songs", "artists", "taste"):
        assert client.get(f"/api/{page}", params={"period": "all"}).status_code == 200


def test_shared_results_are_worked_out_once(tmp_path):
    library = library_of(tmp_path, [*plays("a", 1, 25), play("2024-01-26T10:00:00Z", "a", ms=5_000)])
    assert len(library.song_plays) == 25 and len(library.skipped) == 26
    assert library.song_plays is library.song_plays and library.sessions is library.sessions


def test_short_plays_do_not_start_regular_listening(tmp_path):
    """Also not on the Records page: there is no break before regular listening, and no new song in its first year."""
    short = [play(f"2023-01-{day:02}T10:00:00Z", "a", ms=5_000) for day in range(1, 29)]
    stray = [play("2023-01-30T10:00:00Z", "a")]
    regular = plays("a", 3, 25, year=2023) + plays("a", 4, 25, year=2023)
    new = [
        play(f"2024-{month:02}-10T1{n}:00:00Z", f"{month}{n}")
        for month, count in ((2, 4), (3, 2))
        for n in range(count)
    ]
    library = library_of(tmp_path, short + stray + regular + new)
    calendar = library.calendar()
    assert library.regular == calendar.regular == dt.date(2023, 3, 1)
    assert library.warmed_up == pd.Timestamp("2024-03-01")
    assert calendar.compared_with(calendar.period("2023-03")) is None
    assert calendar.compared_with(calendar.period("2023-04")) == calendar.period("2023-03")
    early = {record.kind: record for record in records_of(library, "2023-01-01..2023-04-30").records}
    assert (early["break"].first, early["break"].last) == ("2023-03-26", "2023-03-31")  # not all of February
    found = {record.kind: record for record in records_of(library, "all").records}
    assert (found["new_songs"].value, found["new_songs"].first) == (2, "2024-03-10")  # not the four in February


@pytest.mark.parametrize("ms", [200_000, 5_000])
def test_without_regular_listening_it_starts_with_the_first_month(tmp_path, ms):
    records = [play(f"2024-0{month}-10T10:00:00Z", "a", ms=ms) for month in (2, 3)]
    library = library_of(tmp_path, records)
    assert library.regular == dt.date(2024, 2, 1)
    assert library.warmed_up == pd.Timestamp.max
    client = TestClient(create_app(library), base_url="http://127.0.0.1:8750")
    for page in (
        "overview",
        "timeline",
        "eras",
        "songs",
        "artists",
        "habits",
        "taste",
        "compare",
        "records",
        "playlists",
    ):
        for period in ("all", "2024", "2024-03"):
            assert client.get(f"/api/{page}", params={"period": period}).status_code == 200
    months = client.get("/api/history").json()["months"]
    assert [month["period"] for month in months] == ["2024-02", "2024-03"]
