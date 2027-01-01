"""The Overview page, and the periods it can show."""

import datetime as dt

import pandas as pd
import pytest

from leitmotif.web.models import Song
from leitmotif.web.shared import bars, different_covers

from ..conftest import history_from, play, plays
from .site import overview, site


def test_what_there_is_to_choose_from(client):
    found = client.get("/api/history").json()
    assert (found["first"], found["last"]) == ("2020-05-01", "2024-02-28")
    assert [month["period"] for month in found["months"]][:2] == ["2023-01", "2023-02"]  # without the stray play
    assert len(found["months"]) == 14 and found["months"][5]["hours"] == 0
    assert [s["label"] for s in found["era_sets"]] == ["Detected eras"]
    assert found["era_sets"][0]["eras"][1] == {
        "id": "era:detected:2024-01-01",
        "label": "Two",
        "first": "2024-01-01",
        "last": "2024-02-10",
    }


def test_a_year(client):
    page = overview(client, "2023")
    assert page["period"]["next"] == "2024" and page["period"]["last"] == "2023-12-31"
    assert (page["numbers"]["plays"], page["numbers"]["days"], page["numbers"]["streak_days"]) == (84, 84, 56)
    assert page["comparison"] is None  # the only play in 2022 or before is a stray one
    assert [song["name"] for song in page["songs"]] == ["Song a"]
    assert page["unit"] == "month" and [bar["plays"] for bar in page["bars"]] == [28, 28, 28] + [0] * 9
    assert len(page["week"]) == 7 and sum(map(sum, page["week"])) == 84


def test_bars_that_are_cut_short_say_so(client):
    found = overview(client, "all")["bars"]
    assert [(bar["period"], bar["since"], bar["until"]) for bar in found if bar["since"] or bar["until"]] == [
        ("2024-02", None, "2024-02-28")  # a leap year
    ]


@pytest.mark.parametrize(
    "unit, start, end, history_first, cut",
    [
        ("month", "2023-01-15", "2023-03-10", None, [("2023-01-15", None), (None, None), (None, "2023-03-10")]),
        ("month", "2023-01-01", "2023-02-28", None, [(None, None), (None, None)]),
        ("year", "2023-01-01", "2024-12-31", "2023-05-04", [("2023-05-04", None), (None, None)]),
        ("year", "2023-03-01", "2023-10-28", None, [("2023-03-01", "2023-10-28")]),
        ("day", "2023-03-01", "2023-03-02", None, [(None, None), (None, None)]),
    ],
)
def test_which_bars_are_cut_short(unit, start, end, history_first, cut):
    days = [dt.date.fromisoformat(day) if day else None for day in (start, end, history_first)]
    nothing = pd.DataFrame({"hours": [], "plays": []}, index=pd.DatetimeIndex([]))
    assert [(bar.since, bar.until) for bar in bars(nothing, unit, *days)] == cut


def test_all_time(client):
    page = overview(client, "all")
    assert page["numbers"]["plays"] == 169 and page["period"]["first"] == "2020-05-01"
    assert page["bars"][0]["period"] == "2023-01"
    assert [artist["name"] for artist in page["artists"]] == ["A", "B", "Artist A"]


def test_a_period_without_music(client):
    page = overview(client, "2022")
    assert page["numbers"] is None and page["songs"] == [] and page["bars"] == []
    assert overview(client, "2031-01-01..2031-02-01")["numbers"] is None


def test_the_soundtrack_of_all_time(client):
    months = overview(client, "all")["months"]
    assert [month["period"] for month in months] == [f"2023-{n:02}" for n in range(1, 13)] + ["2024-01", "2024-02"]
    assert (months[0]["song"]["name"], months[3]["song"], months[-1]["song"]["plays"]) == ("Song a", None, 56)
    assert overview(client, "2023")["months"] == []


def test_this_week_in_every_year(client, monkeypatch):
    monkeypatch.setattr("leitmotif.web.overview.today", lambda: dt.date(2026, 2, 26))  # a Thursday
    week = overview(client, "all")["this_week"]
    assert (week["first"], week["last"]) == ("2026-02-23", "2026-03-01")
    # Not 2025, which the export doesn't reach
    assert [(one["label"], one["song"]["plays"]) for one in week["years"]] == [("2023", 7), ("2024", 12)]
    assert week["years"][0]["period"] == "2023-02-23..2023-03-01" and week["years"][0]["minutes"] == 23
    assert overview(client, "2023")["this_week"] is None
    monkeypatch.setattr("leitmotif.web.overview.today", lambda: dt.date(2026, 7, 1))
    assert overview(client, "all")["this_week"] is None  # never any music then


def test_this_week_leaves_out_the_current_year(client, monkeypatch):
    monkeypatch.setattr("leitmotif.web.overview.today", lambda: dt.date(2024, 2, 26))
    assert [one["label"] for one in overview(client, "all")["this_week"]["years"]] == ["2023"]


def test_this_week_at_new_year(tmp_path, monkeypatch):
    """On 1 January the week began last year: that one is the current week, and the others say both years."""
    records = [record for year in (2021, 2022, 2023) for record in plays("a", 12, 31, year=year)]
    client = site(history_from(tmp_path, [*records, *plays("b", 1, 20, year=2024)]))
    monkeypatch.setattr("leitmotif.web.overview.today", lambda: dt.date(2025, 1, 1))  # the week of 30 December 2024
    years = overview(client, "all")["this_week"]["years"]
    assert [(one["label"], one["period"]) for one in years] == [
        ("2021/22", "2021-12-30..2022-01-05"),
        ("2022/23", "2022-12-30..2023-01-05"),
        ("2023/24", "2023-12-30..2024-01-05"),
    ]
    assert [one["song"]["name"] for one in years] == ["Song a", "Song a", "Song b"]


def test_this_week_in_a_leap_year(client, monkeypatch):
    monkeypatch.setattr("leitmotif.web.overview.today", lambda: dt.date(2044, 2, 29))  # a Monday
    first = overview(client, "all")["this_week"]["years"][0]
    assert first["period"] == "2023-02-28..2023-03-06"


def test_no_such_period(client):
    response = client.get("/api/overview", params={"period": "2023-99"})
    assert response.status_code == 404 and "2023-99" in response.json()["detail"]


def test_a_song_is_the_same_one_in_every_period(tmp_path):
    same = {"master_metadata_track_name": "Song"}
    single = [record | same for record in plays("single", 1, 20, "A")]
    album = [record | same for record in plays("album", 2, 25, "A")]
    client = site(history_from(tmp_path, single + album))
    assert [s["uri"] for s in overview(client, "2024-01")["songs"]] == ["spotify:track:album"]


def test_a_play_belongs_to_the_period_it_started_in(tmp_path):
    late = play("2024-01-01T00:01:00Z", "late", ms=180_000)
    client = site(history_from(tmp_path, [late, *plays("a", 1, 28)]))
    assert overview(client, "2023")["numbers"]["plays"] == 1


def test_without_countries_there_are_no_local_hours(tmp_path):
    client = site(history_from(tmp_path, [r | {"conn_country": None} for r in plays("a", 1, 28)]))
    assert overview(client, "2024")["week"] is None


def test_a_year_month_by_month(client):
    months = overview(client, "2023")["year"]["months"]
    assert [month["period"] for month in months] == [f"2023-{n:02}" for n in range(1, 13)]
    assert (months[2]["song"]["name"], months[2]["song"]["plays"], months[2]["artist"]["name"]) == ("Song a", 28, "A")
    assert months[3]["song"] is None and months[3]["artist"] is None
    unfinished = overview(client, "2024")["year"]["months"]
    assert [(month["period"], month["song"]["plays"]) for month in unfinished] == [("2024-01", 28), ("2024-02", 56)]
    assert [(month["bar"]["plays"], month["bar"]["until"]) for month in unfinished] == [(28, None), (56, "2024-02-28")]
    assert overview(client, "2020")["year"]["months"][0]["period"] == "2020-05"  # where the history starts
    assert overview(client, "2023-01")["year"] is None and overview(client, "all")["year"] is None


def test_the_songs_that_define_a_year(tmp_path):
    """Not the one played as much in every year, though it has more plays."""
    records = [r for year in (2023, 2024) for month in range(1, 6) for r in plays("always", month, 6, "A", year)]
    records += plays("then", 3, 25, "B", 2024) + plays("before", 3, 25, "C", 2023)
    page = overview(site(history_from(tmp_path, records)), "2024")
    assert [song["name"] for song in page["songs"]] == ["Song always", "Song then"]
    defining = page["year"]["defining"][0]
    assert (defining["name"], defining["plays"]) == ("Song then", 25)


def test_a_mosaic_shows_each_song_once():
    names = ["Song", "Song - DJ Edit", "Other", "None", "Same album"]
    covers = ["/1", "/2", "/3", None, "/3"]
    songs = [Song(name=n, artist="A", credits=[], uri=n, plays=1, cover=c) for n, c in zip(names, covers, strict=True)]
    assert different_covers(songs, 9) == ["/1", "/3"]


@pytest.mark.parametrize("before, first", [(19, "2024-03"), (20, "2024-01")])
def test_regular_listening_starts_with_20_plays_in_a_month(tmp_path, before, first):
    client = site(history_from(tmp_path, plays("a", 1, before) + plays("a", 3, 25)))
    assert client.get("/api/history").json()["months"][0]["period"] == first
