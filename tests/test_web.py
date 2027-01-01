import datetime as dt
import json
import os
import socket
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event

import pandas as pd
import pytest
import requests
from fastapi.testclient import TestClient

from leitmotif import eras
from leitmotif.client import NoLogin, NoSpotifyApp, RateLimited
from leitmotif.era_ranking import era_ranking
from leitmotif.playlists import changing
from leitmotif.playlists.kinds import KINDS, Kind
from leitmotif.playlists.refresh import playlist_tracks_for
from leitmotif.playlists.registry import (
    RegisteredPlaylist,
    current_entry,
    era_source,
    load_registry,
    save_registry,
)
from leitmotif.scoring import play_weights
from leitmotif.web import __main__ as command
from leitmotif.web import run
from leitmotif.web.app import create_app
from leitmotif.web.library import Library
from leitmotif.web.models import Song
from leitmotif.web.pictures import Pictures
from leitmotif.web.shared import bars, different_covers

from .conftest import era, history_from, play, plays
from .fakes import FakeSpotify
from .test_pictures import Web, jpeg

ALBUM, ARTIST = "a" * 22, "b" * 22


def site(history, era_files=None):
    return TestClient(create_app(Library(history, era_files or {})), base_url="http://127.0.0.1:8750")


@pytest.fixture
def history(tmp_path):
    """A plays a song daily in January to March 2023; B in January and (twice) in February 2024. One stray in 2020."""
    records = [play("2020-05-01T10:00:00Z", "stray")]
    records += [r for month in (1, 2, 3) for r in plays("a", month, 28, "A", year=2023)]
    records += plays("b", 1, 28, "B") + [r for _ in range(2) for r in plays("b", 2, 28, "B")]
    return history_from(tmp_path, records)


@pytest.fixture
def client(tmp_path, history):
    file = tmp_path / "eras.toml"
    eras.save_eras([era("One", "2023-01-01", "2023-03-01"), era("Two", "2024-01-01", "2024-02-11")], file)
    return site(history, {"detected": file, "life": tmp_path / "missing.toml"})


def overview(client, period):
    response = client.get("/api/overview", params={"period": period})
    assert response.status_code == 200, response.text
    return response.json()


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


def test_the_periods_between_eras(client):
    between = client.get("/api/history").json()["era_sets"][0]["between"]
    assert [gap["id"] for gap in between] == ["2023-03-01..2023-12-31", "2024-02-11..2024-02-28"]  # not the stray play


def test_a_year(client):
    page = overview(client, "2023")
    assert page["period"]["next"] == "2024" and page["period"]["last"] == "2023-12-31"
    assert (page["numbers"]["plays"], page["numbers"]["days"], page["numbers"]["streak_days"]) == (84, 84, 56)
    assert page["comparison"] is None  # the only play in 2022 or before is a stray one
    assert [song["name"] for song in page["songs"]] == ["Song a"]
    assert page["unit"] == "month" and [bar["plays"] for bar in page["bars"]] == [28, 28, 28] + [0] * 9
    assert len(page["week"]) == 7 and sum(map(sum, page["week"])) == 84


def test_an_unfinished_year_is_compared_with_the_same_days(client):
    page = overview(client, "2024")
    assert page["comparison"]["label"] == "the same days of 2023"
    assert page["comparison"]["change"] == pytest.approx(84 / 56 - 1, abs=0.02)
    assert len(page["bars"]) == 59 and page["bars"][0]["period"] == "2024-01-01..2024-01-01"  # days, up to the last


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


def test_eras_are_compared_per_day(client):
    page = overview(client, "era:detected:2024-01-01")
    assert page["comparison"]["per_day"] and page["comparison"]["label"] == "One"
    assert page["comparison"]["change"] == pytest.approx((48 / 41) / (56 / 59) - 1)


def test_all_time(client):
    page = overview(client, "all")
    assert page["numbers"]["plays"] == 169 and page["period"]["first"] == "2020-05-01"
    assert page["bars"][0]["period"] == "2023-01"
    assert [artist["name"] for artist in page["artists"]] == ["A", "B", "Artist A"]


def test_a_period_without_music(client):
    page = overview(client, "2022")
    assert page["numbers"] is None and page["songs"] == [] and page["bars"] == []
    assert overview(client, "2031-01-01..2031-02-01")["numbers"] is None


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


def test_the_soundtrack_of_all_time(client):
    months = overview(client, "all")["months"]
    assert [month["period"] for month in months] == [f"2023-{n:02}" for n in range(1, 13)] + ["2024-01", "2024-02"]
    assert (months[0]["song"]["name"], months[3]["song"], months[-1]["song"]["plays"]) == ("Song a", None, 56)
    assert overview(client, "2023")["months"] == []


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


def test_comebacks_belong_to_when_they_returned(tmp_path):
    records = plays("always", 1, 28, year=2022) + plays("back", 1, 28, "A", 2022) + plays("back", 6, 6, "A", 2023)
    client = site(history_from(tmp_path, records))
    (song,) = get(client, "taste", period="2023")["comebacks"]["songs"]
    assert (song["name"], song["plays"], song["left"], song["back"]) == ("Song back", 6, "2022-01-28", "2023-06-01")
    assert get(client, "taste", period="2022")["comebacks"]["songs"] == []
    alone = site(history_from(tmp_path, plays("a", 1, 28)))
    assert get(alone, "taste")["comebacks"] is None


def test_eras_that_sound_alike(client):
    pairs = [pair for one in get(client, "eras")["sets"] for pair in one["pairs"]]
    assert pairs and all(pair["earlier"] < pair["later"] and 0 <= pair["like"] <= 1 for pair in pairs)
    for song in (song for pair in pairs for song in pair["songs"]):
        assert song["plays"] == song["plays_earlier"] + song["plays_later"]


def test_stays_elsewhere(tmp_path):
    away = [r | {"conn_country": "BE"} for r in plays("there", 6, 12)]
    client = site(history_from(tmp_path, plays("a", 1, 28) + plays("a", 3, 28) + away))
    (stay,) = get(client, "places")["stays"]
    assert (stay["countries"], stay["first"], stay["last"]) == (["BE"], "2024-06-01", "2024-06-12")
    assert (stay["period"], stay["songs"][0]["name"]) == ("2024-06-01..2024-06-12", "Song there")


def test_no_stays_without_countries(tmp_path):
    client = site(history_from(tmp_path, [r | {"conn_country": None} for r in plays("a", 1, 28)]))
    assert get(client, "places")["stays"] == []


def test_the_film(client):
    film = get(client, "film")
    starts = [dt.date.fromisoformat(week["start"]) for week in film["weeks"]]
    assert all(day.weekday() == 0 for day in starts) and starts == sorted(set(starts))
    assert all(i < len(film["songs"]) for week in film["weeks"] for i in week["songs"])
    year = get(client, "film", period="2024")["weeks"]
    assert year[0]["start"] == "2024-01-01" and len(year) < len(starts)
    assert client.get("/api/film", params={"period": "x"}).status_code == 404


def test_no_film_from_before_the_history(client):
    assert get(client, "film", period="2001")["weeks"] == []


def test_questions_have_one_right_answer(tmp_path):
    records = [r for year in (2022, 2023) for n in range(3) for r in plays(f"y{year}n{n}", 1, 25, f"{year}{n}", year)]
    guess = get(site(history_from(tmp_path, records)), "guess")
    assert guess["years"] == [2022, 2023]
    assert [(one["year"], one["period"], len(one["songs"])) for one in guess["questions"]] == [
        (2022, "2022-01", 3), (2023, "2023-01", 3),
    ]  # fmt: skip


def test_a_question_has_the_most_played_song_of_each_cover(tmp_path, monkeypatch):
    monkeypatch.setattr(Pictures, "cover_address", lambda self, uri: "/covers/" + {"d": "a"}.get(uri[-1], uri[-1]))
    records = [r for track, count in zip("abcd", (25, 20, 15, 10), strict=True) for r in plays(track, 1, count)]
    (question,) = get(site(history_from(tmp_path, records)), "guess")["questions"]
    assert [song["name"] for song in question["songs"]] == ["Song a", "Song b", "Song c"]


def test_no_such_period(client):
    response = client.get("/api/overview", params={"period": "2023-99"})
    assert response.status_code == 404 and "2023-99" in response.json()["detail"]


def test_changed_eras_count_at_once(client, tmp_path):
    assert overview(client, "era:detected:2023-01-01")["period"]["label"] == "One"
    file = tmp_path / "eras.toml"
    eras.save_eras([era("Renamed", "2023-01-01", "2023-02-01")], file)
    os.utime(file, ns=(1, 1))
    page = overview(client, "era:detected:2023-01-01")
    assert (page["period"]["label"], page["numbers"]["plays"]) == ("Renamed", 28)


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


def test_only_eras_have_a_story(client):
    assert overview(client, "2023")["era"] is None
    story = overview(client, "era:detected:2024-01-01")["era"]
    assert (story["set_label"], story["number"], story["count"]) == ("Detected eras", 2, 2)
    assert story["story"] == "Mostly B."
    assert [(song["name"], song["plays"]) for song in story["defining"]] == [("Song b", 48)]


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


def test_a_month_can_have_another_top_song_than_artist(tmp_path):
    """Songs go by plays and artists by time. A play after midnight belongs to the month it started in."""
    records = [*plays("short", 1, 9, "A"), play("2024-01-20T12:00:00Z", "long", ms=3_600_000, artist="B")]
    records.append(play("2024-02-01T00:01:00Z", "short", ms=180_000, artist="A"))
    months = overview(site(history_from(tmp_path, records)), "2024")["year"]["months"]
    assert len(months) == 1
    assert (months[0]["song"]["plays"], months[0]["artist"]) == (10, {"name": "B", "hours": 1.0, "picture": None})


def test_the_songs_that_define_a_year(tmp_path):
    """Not the one played as much in every year, though it has more plays."""
    records = [r for year in (2023, 2024) for month in range(1, 6) for r in plays("always", month, 6, "A", year)]
    records += plays("then", 3, 25, "B", 2024) + plays("before", 3, 25, "C", 2023)
    page = overview(site(history_from(tmp_path, records)), "2024")
    assert [song["name"] for song in page["songs"]] == ["Song always", "Song then"]
    defining = page["year"]["defining"][0]
    assert (defining["name"], defining["plays"]) == ("Song then", 25)


def test_an_era_can_have_a_description_or_no_music(tmp_path, history):
    file = tmp_path / "eras.toml"
    described = era("Described", "2023-01-01", "2023-02-01", description="Mostly rain")
    eras.save_eras([described, era("Silent", "2023-06-01", "2023-07-01")], file)
    client = site(history, {"life": file})
    assert overview(client, "era:life:2023-01-01")["era"]["story"] == "Mostly rain"
    assert overview(client, "era:life:2023-06-01")["era"] is None
    cards = client.get("/api/eras").json()["sets"][0]["eras"]
    assert [(card["label"], card["covers"]) for card in cards] == [("Described", []), ("Silent", [])]
    assert cards[0]["hours"] > 0 and cards[1]["hours"] == cards[1]["per_week"] == 0
    assert cards[0]["per_week"] == pytest.approx(cards[0]["hours"] / 31 * 7, abs=0.1)


def test_the_story_names_up_to_three_artists(tmp_path):
    file = tmp_path / "eras.toml"
    eras.save_eras([era("One", "2024-01-01", "2024-02-01")], file)
    records = [r for n, artist in enumerate("ABCD") for r in plays(artist.lower(), 1, 28 - n, artist)]
    page = overview(site(history_from(tmp_path, records), {"life": file}), "era:life:2024-01-01")
    assert page["era"]["story"] == "Mostly A, B and C."


def test_defining_songs_count_plays_like_the_rest_of_the_page(tmp_path):
    """Under 30 seconds isn't a play, and one after midnight still belongs to the day it started."""
    file = tmp_path / "eras.toml"
    eras.save_eras([era("One", "2024-01-01", "2024-02-01")], file)
    late = [play("2024-02-01T00:01:00Z", "a", ms=180_000, artist="A"), play("2024-01-30T10:00:00Z", "a", ms=5_000)]
    page = overview(site(history_from(tmp_path, plays("a", 1, 28, "A") + late), {"life": file}), "era:life:2024-01-01")
    assert page["era"]["defining"][0]["plays"] == page["songs"][0]["plays"] == 29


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


def test_a_mosaic_shows_each_song_once():
    names = ["Song", "Song - DJ Edit", "Other", "None", "Same album"]
    covers = ["/1", "/2", "/3", None, "/3"]
    songs = [Song(name=n, artist="A", credits=[], uri=n, plays=1, cover=c) for n, c in zip(names, covers, strict=True)]
    assert different_covers(songs, 9) == ["/1", "/3"]


def get(client, page, **asked):
    response = client.get(f"/api/{page}", params=asked)
    assert response.status_code == 200, response.text
    return response.json()


def test_lists_have_everything_of_the_period(client):
    songs = get(client, "songs", period="2024")
    assert [(row["name"], row["artist"], row["plays"]) for row in songs["rows"]] == [("Song b", "B", 84)]
    assert (songs["rows"][0]["first"], songs["rows"][0]["last"]) == ("2024-01-01", "2024-02-28")
    assert songs["unit"] == "day" and len(songs["times"]) == len(songs["rows"][0]["over_time"]) == 59
    assert sum(songs["rows"][0]["over_time"]) == 84
    everything = get(client, "songs")
    assert len(everything["rows"]) == 3 and everything["unit"] == "month" and everything["times"][0] == "2023-01-01"
    shapes = {row["name"]: row["over_time"] for row in everything["rows"]}
    assert shapes["Song a"] == [28, 28, 28] + [0] * 11 and sum(shapes["Song stray"]) == 0  # before regular listening
    artists = get(client, "artists")["rows"]
    assert artists[0]["over_time"] == [28, 28, 28] + [0] * 11
    assert [(row["name"], row["songs"], row["plays"]) for row in artists][:2] == [("A", 1, 84), ("B", 1, 84)]
    assert get(client, "songs", period="2022")["rows"] == get(client, "artists", period="2022")["rows"] == []


def test_the_songs_of_an_artist(client):
    found = get(client, "songs", id="B")
    assert found["artist"] == "B" and [row["name"] for row in found["rows"]] == ["Song b"]
    assert get(client, "songs", id="B", period="2023")["rows"] == []
    assert client.get("/api/songs", params={"id": "Nobody"}).status_code == 404


def test_a_song(client):
    page = get(client, "song", id="b", period="era:detected:2024-01-01")
    profile = page["profile"]
    assert page["song"]["name"] == "Song b" and page["skip_share"] == 0
    assert (profile["rank"], profile["count"], profile["plays"]) == (2, 3, 84)
    assert (profile["first"], profile["last"]) == ("2024-01-01", "2024-02-28") and profile["best_plays"] == 84
    assert profile["months"][0]["start"] == "2023-01-01" and sum(month["plays"] for month in profile["months"]) == 84
    assert profile["inside"]["plays"] == 48 and profile["inside"]["rank"] == 1
    assert sum(profile["clock"]) == 84
    assert [(era["label"], era["share"]) for era in profile["era_sets"][0]["eras"]] == [("One", 0), ("Two", 1)]
    assert [tuple(m.values()) for m in page["milestones"]] == [(10, "2024-01-10", 9), (50, "2024-02-11", 41)]
    assert get(client, "song", id="stray")["milestones"] == []
    assert get(client, "song", id="b", period="2023")["profile"]["inside"] is None
    assert get(client, "song", id="b")["profile"]["inside"] is None
    assert client.get("/api/song", params={"id": "nothing"}).status_code == 404


def test_the_hours_of_a_song_are_when_it_started(tmp_path):
    late = [play(f"2024-01-{day:02}T10:04:00Z", "a", ms=200_000) for day in range(1, 29)]
    client = site(history_from(tmp_path, late))
    clock = get(client, "song", id="a")["profile"]["clock"]
    assert clock[11] == sum(clock) == 28  # started at 10:00:40 UTC, 11 in Austria


def test_an_artist(client):
    page = get(client, "artist", id="A", period="2023")
    assert (page["artist"]["name"], page["song_count"], page["songs"][0]["name"]) == ("A", 1, "Song a")
    assert page["profile"]["inside"]["plays"] == page["profile"]["plays"] == 84
    assert client.get("/api/artist", params={"id": "Nobody"}).status_code == 404


def test_shares_belong_to_the_right_era_of_the_right_set(tmp_path, history):
    detected, life = tmp_path / "detected.toml", tmp_path / "life.toml"
    eras.save_eras([era("Same", "2023-01-01", "2023-03-01"), era("Later", "2024-01-01", "2024-02-01")], detected)
    eras.save_eras([era("Early", "2020-01-01", "2021-01-01"), era("Same", "2023-01-01", "2025-01-01")], life)
    page = get(site(history, {"detected": detected, "life": life}), "song", id="a")
    shares = [[(e["label"], e["share"]) for e in found["eras"]] for found in page["profile"]["era_sets"]]
    assert shares == [[("Same", 1), ("Later", 0)], [("Early", 0), ("Same", 0.5)]]


def test_any_release_leads_to_its_song_and_artist(tmp_path):
    """The same recording, known by its ISRC, was released by two artists; the less played one has nothing left."""
    single = [record | {"master_metadata_track_name": "Song"} for record in plays("single", 1, 20, "Other")]
    album = [record | {"master_metadata_track_name": "Song"} for record in plays("album", 2, 25, "Main")]
    known = {"duration_ms": 200_000, "external_ids": {"isrc": "X"}, "artists": []}
    cache = tmp_path / "cache"
    cache.mkdir()
    tracks = {f"spotify:track:{name}": known for name in ("single", "album")}
    (cache / "tracks.json").write_text(json.dumps(tracks), encoding="utf-8")
    client = site(history_from(tmp_path, single + album))
    assert get(client, "song", id="single")["song"]["uri"] == "spotify:track:album"
    assert get(client, "artist", id="Other")["artist"]["name"] == "Main"
    assert get(client, "artist", id="Main")["profile"]["plays"] == 45


def test_a_song_has_all_its_artists(tmp_path):
    """Its plays count for each of them, and names are written as in the export."""
    names = {"a": ["MAIN", "Known Guest", "New Guest"], "b": ["Known Guest"]}
    cache = tmp_path / "cache"
    cache.mkdir()
    tracks = {
        f"spotify:track:{track}": {"duration_ms": 200_000, "artists": [{"uri": n, "name": n} for n in credits]}
        for track, credits in names.items()
    }
    (cache / "tracks.json").write_text(json.dumps(tracks), encoding="utf-8")
    client = site(
        history_from(
            tmp_path, plays("a", 1, 20, "Main") + plays("b", 2, 5, "Known Guest", 2025) + plays("c", 3, 5, "MAIN")
        )
    )
    everybody = [("Main", True), ("Known Guest", True), ("New Guest", True)]
    song = get(client, "song", id="a")["song"]
    assert song["artist"] == "Main" and [(one["name"], one["page"]) for one in song["credits"]] == everybody
    for name, count in (("Main", 2), ("Known Guest", 2), ("New Guest", 1)):
        assert get(client, "artist", id=name)["song_count"] == count
        assert len(get(client, "songs", period="all", id=name)["rows"]) == count
    assert get(client, "artist", id="MAIN")["artist"]["name"] == "Main"  # as the export writes it on c
    assert get(client, "artist", id="Known Guest")["profile"]["plays"] == 25
    assert [one["name"] for one in get(client, "search", text="new")["artists"]] == ["New Guest"]
    songs = get(client, "compare", period="2024", id="2025")["songs"]
    assert [(one["name"], one["page"]) for one in songs["more"][0]["credits"]] == everybody


def test_search(client):
    found = get(client, "search", text=" SÓNG b")
    assert [song["name"] for song in found["songs"]] == ["Song b"] and found["artist_count"] == 0
    assert get(client, "search", text="song")["song_count"] == 3
    assert get(client, "search", text="  ")["songs"] == []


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


def test_comparing_an_unfinished_year(client):
    page = get(client, "compare", period="2024")
    assert (page["other"]["id"], page["per_month"]) == ("2023", False)
    assert [(side["label"], side["last"]) for side in page["sides"]] == [("2024", "2024-02-28"), ("2023", "2023-02-28")]
    figures = {figure["name"]: figure for figure in page["figures"]}
    assert (figures["Plays"]["one"], figures["Plays"]["other"], figures["Plays"]["change"]) == (84, 56, 0.5)
    assert figures["Hours of music"]["change"] == pytest.approx(overview(client, "2024")["comparison"]["change"])
    assert figures["Songs discovered"]["other"] is None  # the first year of listening
    assert [(a["name"], a["other"]) for a in page["artists"]["more"]] == [("B", 0)]
    assert [(s["name"], s["one"], s["other"]) for s in page["songs"]["less"]] == [("Song a", 0, 56)]
    turned = get(client, "compare", period="2023", id="2024")  # as many days, whichever comes first
    assert [side["last"] for side in turned["sides"]] == ["2023-02-28", "2024-02-28"]


def test_comparing_periods_of_different_length(client):
    page = get(client, "compare", period="era:detected:2024-01-01", id="2023")
    assert page["per_month"]
    figures = {figure["name"]: figure for figure in page["figures"]}
    assert figures["Plays"]["one"] == pytest.approx(48 / 41 * 30, abs=0.01)
    assert figures["Plays"]["other"] == pytest.approx(84 / 365 * 30, abs=0.01)
    songs = figures["Different songs"]
    assert (songs["one"], songs["total"], songs["change"]) == (1, True, None)
    by_era = get(client, "compare", period="era:detected:2024-01-01")
    change = overview(client, "era:detected:2024-01-01")["comparison"]["change"]
    assert by_era["figures"][0]["change"] == pytest.approx(change, abs=0.001)


def test_new_songs_and_shares_in_periods_of_different_length(tmp_path):
    items = plays("a", 1, 28, year=2022)  # known, and starts the first year of listening
    items += plays("a", 3, 12, year=2023) + [r for new in ("k", "l", "m") for r in plays(new, 3, 4, year=2023)]
    items += plays("a", 3, 24, year=2024) + [r for new in ("n", "o") for r in plays(new, 3, 4, year=2024)]
    page = get(site(history_from(tmp_path, items)), "compare", period="2024-03-01..2024-03-24", id="2023-03")
    figures = {figure["name"]: figure for figure in page["figures"]}
    songs, share = figures["Songs discovered"], figures["Plays of songs new to you"]
    assert songs["one"] == 2.5 and songs["other"] == pytest.approx(3 / 31 * 30, abs=0.001)  # 2 in 24 days, 3 in 31
    assert (share["one"], share["other"], share["change"]) == (0.25, 0.5, -0.25)


@pytest.mark.parametrize("period, other", [("all", ""), ("2023", ""), ("2023", "2023"), ("2022", "2023")])
def test_nothing_to_compare_with(client, period, other):
    page = get(client, "compare", period=period, id=other)
    assert page["sides"] is page["artists"] is None and page["figures"] == []


def test_records(client):
    page = get(client, "records")
    best = {record["kind"]: record for record in page["records"]}
    assert best["song_day"]["value"] == 2 and best["song_day"]["equalled"] == 27
    assert best["song_day"]["song"]["name"] == "Song b"
    assert (best["month"]["period"], best["day"]["period"]) == ("2024-02", "2024-02-01..2024-02-01")
    assert (best["streak"]["value"], best["streak"]["first"], best["streak"]["equalled"]) == (56, "2023-02-01", 0)
    assert get(client, "records", period="2022")["records"] == []


def test_other_websites_cannot_read_it(client):
    assert client.get("/api/history", headers={"Host": "evil.example"}).status_code == 400
    assert client.get("/api/history", headers={"Host": "localhost:8750"}).status_code == 200
    assert "access-control-allow-origin" not in client.get("/api/history", headers={"Origin": "http://x"}).headers
    assert client.post("/api/history", headers={"Origin": "http://127.0.0.1:8750"}).status_code == 405


def test_the_page_only_uses_its_own_files(client):
    page = client.get("/")
    rules = [rule.split() for rule in page.headers["content-security-policy"].split(";")]
    assert page.status_code == 200 and ["default-src", "'none'"] in rules
    assert [rule for rule in rules if rule[0].startswith("script-src")] == [["script-src", "'self'"]]
    assert "http" not in page.text.replace("http-equiv", "")
    for file, kind in {"style.css": "css", "js/app.js": "javascript", "vendor/htm-preact.js": "javascript"}.items():
        assert client.get(f"/static/{file}").headers["content-type"].startswith(f"text/{kind}")
    assert client.get("/static/../app.py").status_code == 404


@pytest.fixture
def pictured(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    cache.mkdir()
    artist = {"name": "A", "uri": f"spotify:artist:{ARTIST}"}
    images = [{"url": "cover", "width": 640}]
    track = {"duration_ms": 200_000, "album": {"id": ALBUM, "images": images}, "artists": [artist]}
    (cache / "tracks.json").write_text(json.dumps({"spotify:track:a": track}), encoding="utf-8")
    known = {artist["uri"]: {"name": "A", "images": [{"url": "face", "width": 320}]}}
    (cache / "artists.json").write_text(json.dumps(known), encoding="utf-8")
    web = Web({"cover": jpeg(640, 640)})
    monkeypatch.setattr("leitmotif.pictures.requests.Session", web)
    return site(history_from(tmp_path, plays("a", 1, 28, "A") + plays("b", 2, 28, "B"))), web


def test_covers_are_downloaded_when_first_shown(pictured):
    client, web = pictured
    page = overview(client, "2024")
    assert [song["cover"] for song in page["songs"]] == [f"/covers/{ALBUM}", None]
    assert [artist["picture"] for artist in page["artists"]] == [f"/pictures/{ARTIST}", None]
    assert web.asked == []
    for _ in range(2):
        cover = client.get(f"/covers/{ALBUM}")
        assert (cover.status_code, cover.headers["content-type"]) == (200, "image/webp")
    assert web.asked == ["cover"]


def test_a_picture_that_is_not_there(pictured):
    client, _ = pictured
    assert client.get(f"/pictures/{ARTIST}").status_code == 404  # Spotify no longer has it
    assert client.get("/covers/..%2Ftracks.json").status_code == 404
    assert client.get("/covers/unknown").status_code == 404


def no_app():
    raise NoSpotifyApp("SPOTIFY_CLIENT_ID is missing")


@pytest.fixture
def free_port(monkeypatch):
    """The command finds every port free, whatever runs on this computer; asking takes 2 seconds on Windows."""
    monkeypatch.setattr(command, "in_use", lambda port: False)


def test_the_command(free_port, history, monkeypatch, capsys):
    ran = []
    monkeypatch.setattr(command, "history_files", lambda: ["file"])
    monkeypatch.setattr(command, "load_history", lambda: history)
    monkeypatch.setattr(command, "Library", lambda history: Library(history, {}))
    monkeypatch.setattr(command.uvicorn, "run", lambda app, **options: ran.append(options))
    monkeypatch.setattr(run, "spotify_client", no_app)
    command.main(["--no-browser", "--update", "--port", "8751"])
    assert (ran[0]["host"], ran[0]["port"]) == ("127.0.0.1", 8751)
    printed = capsys.readouterr().out
    assert "http://127.0.0.1:8751/" in printed and "SPOTIFY_CLIENT_ID is missing" in printed


def test_the_command_when_the_port_is_in_use(monkeypatch):
    monkeypatch.setattr(command, "history_files", list)  # so it stops there if it doesn't notice
    with socket.create_server(("127.0.0.1", 0)) as other:
        port = other.getsockname()[1]
        with pytest.raises(SystemExit, match=f"Port {port} is in use: is the site running already"):
            command.main(["--no-browser", "--port", str(port)])


def test_the_command_without_an_export_or_music(free_port, tmp_path, monkeypatch):
    monkeypatch.setattr(command, "history_files", list)
    with pytest.raises(SystemExit, match="No history files"):
        command.main(["--no-browser", "--port", "8751"])
    podcasts = history_from(tmp_path, [play("2024-01-01T10:00:00Z", episode="e")])
    monkeypatch.setattr(command, "history_files", lambda: ["file"])
    monkeypatch.setattr(command, "load_history", lambda: podcasts)
    with pytest.raises(SystemExit, match="no music"):
        command.main(["--no-browser", "--port", "8751"])


def test_a_site_from_a_notebook(history, monkeypatch):
    opened = []
    monkeypatch.setattr(run.webbrowser, "open", opened.append)
    monkeypatch.setattr(run, "spotify_client", no_app)
    monkeypatch.setattr(run, "in_use", lambda port: True)  # so it takes a free one
    try:
        first = run.open_site(history)
        assert requests.get(f"{first}api/history", timeout=10).json()["last"] == "2024-02-28"
        second = run.open_site(history)
        assert opened == [first, second] and len(run._running) == 1
    finally:
        run.close_site()
    with pytest.raises(requests.ConnectionError):
        requests.get(second, timeout=10)


def test_a_closed_site_stops_calculating(history, monkeypatch):
    started, calculated = Event(), []

    def slow(library, period):
        [(_, closing, _)] = run._running
        started.set()
        assert closing.wait(10)
        calculated.append("timeline")

    monkeypatch.setattr(run.webbrowser, "open", lambda address: None)
    monkeypatch.setattr(run, "spotify_client", no_app)
    monkeypatch.setattr(run, "in_use", lambda port: True)
    monkeypatch.setattr(run, "timeline_of", slow)
    monkeypatch.setattr(run, "eras_page", lambda library, period: calculated.append("eras"))
    try:
        run.open_site(history)
        [(_, _, threads)] = run._running
        assert started.wait(10)
    finally:
        run.close_site()
    assert calculated == ["timeline"]  # finished, but nothing after it
    assert not any(thread.is_alive() for thread in threads)


def test_the_busiest_day_in_minutes(tmp_path):
    hours = [play(f"2024-01-10T{hour}:00:00Z", "a", ms=3_600_000) for hour in (12, 14, 16)]
    numbers = overview(site(history_from(tmp_path, plays("a", 1, 5) + hours)), "all")["numbers"]
    assert (numbers["busiest_day"], numbers["busiest_minutes"]) == ("2024-01-10", 180)


@pytest.mark.parametrize("before, first", [(19, "2024-03"), (20, "2024-01")])
def test_regular_listening_starts_with_20_plays_in_a_month(tmp_path, before, first):
    client = site(history_from(tmp_path, plays("a", 1, before) + plays("a", 3, 25)))
    assert client.get("/api/history").json()["months"][0]["period"] == first


def test_the_best_90_days_count_remixes_together(tmp_path):
    remix = [r | {"master_metadata_track_name": "Song a - Night Remix"} for r in plays("r", 2, 18, "A")]
    found = site(history_from(tmp_path, plays("a", 1, 18, "A") + remix)).get("/api/timeline").json()
    assert sorted(one["name"] for one in found["week"]) == ["Song a", "Song a - Night Remix"]
    assert [(one["name"], one["plays"]) for one in found["quarter"]] == [("Song a", 36)]


def test_what_was_not_fetched_from_spotify_yet(tmp_path, history):
    def missing():
        return site(history).get("/api/history").json()["missing"]

    def save(kind, details):
        (tmp_path / "cache").mkdir(exist_ok=True)
        (tmp_path / "cache" / f"{kind}.json").write_text(json.dumps(details), encoding="utf-8")

    song = {"name": "Song", "duration_ms": 200_000, "artists": [{"uri": "spotify:artist:A", "name": "A"}]}
    assert missing() == {"songs": 3, "all_songs": True, "artists": 0}
    unplayed = song | {"artists": [{"uri": "spotify:artist:B", "name": "B"}]}
    save("tracks", {"spotify:track:a": song, "spotify:track:unplayed": unplayed})
    assert missing() == {"songs": 2, "all_songs": False, "artists": 1}
    save("tracks", {"spotify:track:a": song, "spotify:track:b": None, "spotify:track:stray": None})  # not on Spotify
    save("artists", {"spotify:artist:A": None})
    assert missing() == {"songs": 0, "all_songs": False, "artists": 0}


@pytest.fixture
def playlists(tmp_path, history):
    """A site with playlists: an era's, one across all eras, one whose era is gone and one of an unknown kind."""
    file, registry = tmp_path / "eras.toml", tmp_path / "registry.toml"
    eras.save_eras([era("Era 1 · One", "2023-01-01", "2023-03-01"), era("Two", "2024-01-01", "2024-02-11")], file)
    save_registry(
        [
            RegisteredPlaylist("Gone", "p3", "era", f"{file}#Gone", dt.date(2020, 1, 1), dt.date(2020, 2, 1)),
            RegisteredPlaylist("Two", "p2", "era", era_source(file, "Two"), dt.date(2024, 1, 1), dt.date(2024, 2, 11)),
            RegisteredPlaylist("First", "p1", "era", era_source(file, "Era 1 · One")),
            RegisteredPlaylist("Obsessions", "p4", "obsessions"),
            RegisteredPlaylist("Strange", "p5", "strange"),
            RegisteredPlaylist("Lost", "p6", "evergreens", str(tmp_path / "nothing.toml")),
        ],
        registry,
    )
    return TestClient(create_app(Library(history, {"detected": file}, registry)), base_url="http://127.0.0.1:8750")


def test_the_playlists(playlists):
    sets = {one["label"]: one["playlists"] for one in get(playlists, "playlists")["sets"]}
    assert list(sets) == ["Across all eras", "Detected eras", "Not made yet"]
    assert [p["name"] for p in sets["Detected eras"]] == ["Gone", "First", "Two"]  # by date
    gone, first, two = sets["Detected eras"]
    assert (first["era"], first["first"], first["last"]) == ("era:detected:2023-01-01", "2023-01-01", "2023-02-28")
    assert first["problem"] is None and first["song_count"] == 1 and two["song_count"] == 1
    assert "Gone" in gone["problem"] and gone["era"] is None and gone["song_count"] == 0
    obsessions, strange, lost = sets["Across all eras"]
    assert obsessions["problem"] is None and obsessions["era"] is None
    assert "strange" in strange["problem"] and "nothing.toml, is missing" in lost["problem"]


def test_a_playlist_and_its_era(playlists):
    page = get(playlists, "playlist", id="p2")
    assert [(song["name"], song["plays"]) for song in page["songs"]] == [("Song b", 84)]
    assert overview(playlists, "era:detected:2024-01-01")["era"]["playlist"] == {"id": "p2", "song_count": 1}
    assert get(playlists, "playlist", id="p3")["songs"] == []
    assert playlists.get("/api/playlist", params={"id": "unknown"}).status_code == 404


def test_a_playlist_follows_its_changed_era(playlists, tmp_path):
    assert get(playlists, "playlist", id="p2")["songs"]
    file = tmp_path / "eras.toml"
    eras.save_eras([era("Two", "2023-01-01", "2023-02-01")], file)
    os.utime(file, ns=(1, 1))
    assert [song["name"] for song in get(playlists, "playlist", id="p2")["songs"]] == ["Song a"]


def test_a_new_kind_of_playlist_only_needs_its_line(playlists, tmp_path, monkeypatch):
    """Offered, described, made again after its eras change, and with the songs its ranking gives."""

    def first_era(entry, history, weights):
        return era_ranking(history, eras.load_eras(entry.eras_file)[0], 1)

    monkeypatch.setitem(KINDS, "opening", Kind(first_era, "From {source}.", uses_eras=True, name="Opening"))
    offered = {one["name"]: one for one in get(playlists, "playlists")["sets"][-1]["playlists"]}["Opening"]
    assert offered["id"] == "new:opening" and offered["about"].endswith("eras.toml.") and not offered["made"]
    assert [song["name"] for song in get(playlists, "playlist", id="new:opening")["songs"]] == ["Song a"]
    file = tmp_path / "eras.toml"
    eras.save_eras([era("Two", "2024-01-01", "2024-02-11")], file)
    os.utime(file, ns=(1, 1))
    assert [song["name"] for song in get(playlists, "playlist", id="new:opening")["songs"]] == ["Song b"]


def test_a_site_without_playlists(client):
    sets = get(client, "playlists")["sets"]
    assert [one["label"] for one in sets] == ["Not made yet"] and not any(p["made"] for p in sets[0]["playlists"])
    assert overview(client, "era:detected:2024-01-01")["era"]["playlist"] is None


def test_playlists_have_the_songs_a_refresh_gives_them(playlists, history, tmp_path):
    for entry in load_registry(tmp_path / "registry.toml"):
        if entry.id in ("p1", "p2", "p4"):
            expected = playlist_tracks_for(current_entry(entry), history, play_weights(history))
            assert [song["uri"] for song in get(playlists, "playlist", id=entry.id)["songs"]] == expected


SITE = {"Origin": "http://127.0.0.1:8750"}
SONG_A, SONG_B = ("spotify:track:a", "Song a", "A"), ("spotify:track:b", "Song b", "B")
OTHER = ("spotify:track:other", "Not in the history", "Somebody")


@pytest.fixture
def account(monkeypatch):
    found = FakeSpotify({"p1": [SONG_A], "p2": [OTHER, SONG_A], "p4": []}, ignore_private=True)
    monkeypatch.setattr("leitmotif.playlists.changing.spotify_client", found.client)
    return found


def check(client, playlist, headers=SITE):
    return client.post("/api/check", params={"id": playlist}, headers=headers)


def test_checking_a_playlist(playlists, account):
    assert get(playlists, "playlist", id="p2")["playlist"]["check"] is None
    found = check(playlists, "p2").json()
    assert [song["name"] for song in found["added"]] == ["Song b"]
    assert [(song["name"], song["plays"]) for song in found["removed"]] == [("Not in the history", 0), ("Song a", 84)]
    assert (found["replaced"], found["reordered"], found["outdated"], found["gone"]) == ([], False, False, False)
    assert get(playlists, "playlist", id="p2")["playlist"]["check"] == found  # kept
    same = check(playlists, "p1").json()
    assert (same["added"], same["removed"], same["reordered"]) == ([], [], False)
    cards = {p["name"]: p["check"] for one in get(playlists, "playlists")["sets"] for p in one["playlists"]}
    assert cards["Two"] == found and cards["First"] == same and cards["Gone"] is None


def test_a_check_is_kept_after_a_restart_until_the_songs_change(playlists, account, history, tmp_path):
    found = check(playlists, "p2").json()
    file = tmp_path / "eras.toml"
    again = TestClient(create_app(Library(history, {"detected": file}, tmp_path / "registry.toml")), headers=SITE)
    again.base_url = "http://127.0.0.1:8750"
    assert get(again, "playlist", id="p2")["playlist"]["check"] == found
    eras.save_eras([era("Two", "2023-01-01", "2023-02-01")], file)
    os.utime(file, ns=(1, 1))
    assert get(again, "playlist", id="p2")["playlist"]["check"] == found | {"outdated": True}


def test_a_playlist_deleted_on_spotify(playlists, account):
    account.listed.remove("p2")
    assert check(playlists, "p2").json()["gone"]
    assert get(playlists, "playlist", id="p2")["songs"]


@pytest.mark.parametrize(
    ("problem", "said"),
    [
        (NoLogin(), "logged in"),
        (NoSpotifyApp("No app"), "No app"),
        (RateLimited(3600), "limit"),
        (requests.ConnectionError(), "internet"),
    ],
)
def test_a_check_that_cannot_ask_spotify(playlists, account, problem, said):
    account.fail(problem)
    answer = check(playlists, "p2")
    assert answer.status_code == 503 and said in answer.json()["detail"]
    assert get(playlists, "playlist", id="p2")["playlist"]["check"] is None


def test_what_cannot_be_checked(playlists, account):
    assert check(playlists, "p3").status_code == 409
    assert check(playlists, "unknown").status_code == 404


@pytest.mark.parametrize("origin", [None, "null", "http://evil.example", "http://127.0.0.1:9999"])
def test_only_the_site_itself_can_start_a_check(playlists, account, origin):
    assert check(playlists, "p2", {"Origin": origin} if origin else {}).status_code == 403
    assert get(playlists, "playlist", id="p2")["playlist"]["check"] is None


def update(client, playlist, checked):
    return client.post("/api/update", params={"id": playlist, "checked": checked}, headers=SITE)


def test_updating_does_what_the_check_showed(playlists, account):
    found = check(playlists, "p2").json()
    done = update(playlists, "p2", found["checked"])
    assert done.status_code == 200 and account.uris("p2") == ["spotify:track:b"]
    assert (done.json()["added"], done.json()["removed"], done.json()["outdated"]) == ([], [], False)
    assert get(playlists, "playlist", id="p2")["playlist"]["check"] == done.json()
    assert check(playlists, "p2").json()["added"] == []
    account.writes.clear()
    assert update(playlists, "p2", found["checked"]).status_code == 409  # pressed twice
    assert update(playlists, "p2", done.json()["checked"]).status_code == 409  # nothing to do
    assert account.writes == []


def test_nothing_is_updated_without_a_check(playlists, account):
    assert update(playlists, "p2", "2024-01-01").status_code == 409
    assert update(playlists, "unknown", "2024-01-01").status_code == 404
    assert account.writes == []


@pytest.mark.parametrize("change", ["added", "deleted", "eras"])
def test_nothing_is_updated_if_something_changed_since_the_check(playlists, account, tmp_path, change):
    found = check(playlists, "p2").json()
    if change == "added":
        account.playlists["p2"].append(SONG_B)
    elif change == "deleted":
        account.listed.remove("p2")
    else:
        file = tmp_path / "eras.toml"
        eras.save_eras([era("Two", "2023-01-01", "2023-02-01")], file)
        os.utime(file, ns=(1, 1))
    assert update(playlists, "p2", found["checked"]).status_code == 409
    assert account.writes == []
    assert get(playlists, "playlist", id="p2")["playlist"]["check"]["outdated"]


def test_an_update_that_cannot_start_keeps_the_check(playlists, account):
    found = check(playlists, "p2").json()
    account.fail(RateLimited(3600))
    assert update(playlists, "p2", found["checked"]).status_code == 503
    account.recover()
    assert update(playlists, "p2", found["checked"]).status_code == 200


def test_an_update_that_stops_partway_needs_a_new_check(playlists, account):
    found = check(playlists, "p2").json()
    account.fail(requests.ConnectionError("offline"), "PUT .*/items")
    answer = update(playlists, "p2", found["checked"])
    assert answer.status_code == 502 and "may be missing" in answer.json()["detail"]
    assert "internet" in answer.json()["detail"] and "offline" not in answer.json()["detail"]
    account.recover()
    assert update(playlists, "p2", found["checked"]).status_code == 409
    assert update(playlists, "p2", check(playlists, "p2").json()["checked"]).status_code == 200


def test_an_update_follows_a_renamed_era(playlists, account, tmp_path):
    file = tmp_path / "eras.toml"
    eras.save_eras([era("Renamed", "2024-01-01", "2024-02-11")], file)
    os.utime(file, ns=(1, 1))
    before = load_registry(tmp_path / "registry.toml")
    assert update(playlists, "p2", check(playlists, "p2").json()["checked"]).status_code == 200
    renamed = era_source(file, "Renamed")
    expected = [replace(one, source=renamed) if one.id == "p2" else one for one in before]
    assert load_registry(tmp_path / "registry.toml") == expected != before  # the others stay as they were


def unsaveable(monkeypatch, name, works=0):
    """Saving with this function of `playlists.changing` fails from now on, after it worked so many times."""
    save, calls = getattr(changing, name), []

    def in_use(*args):
        calls.append(args)
        if len(calls) > works:
            raise PermissionError("in use")
        save(*args)

    monkeypatch.setattr(changing, name, in_use)


@pytest.mark.parametrize("function, file", [("save_registry", "registry.toml"), ("save_check", "playlist-checks.json")])
def test_nothing_is_updated_if_it_cannot_be_saved_first(playlists, account, tmp_path, monkeypatch, function, file):
    eras.save_eras([era("Renamed", "2024-01-01", "2024-02-11")], tmp_path / "eras.toml")  # the registry follows
    os.utime(tmp_path / "eras.toml", ns=(1, 1))
    found = check(playlists, "p2").json()
    with monkeypatch.context() as patch:
        unsaveable(patch, function)
        answer = update(playlists, "p2", found["checked"])
    said = answer.json()["detail"]
    assert answer.status_code == 503 and said.startswith(f"{file} couldn't be saved, so nothing was changed on Spotify")
    assert account.writes == [] and get(playlists, "playlist", id="p2")["playlist"]["check"] == found
    assert update(playlists, "p2", found["checked"]).status_code == 200


def test_an_update_that_worked_says_so_even_if_that_cannot_be_saved(playlists, account, monkeypatch):
    found = check(playlists, "p2").json()
    unsaveable(monkeypatch, "save_check", works=1)
    done = update(playlists, "p2", found["checked"])
    assert done.status_code == 200 and account.uris("p2") == ["spotify:track:b"]
    assert (done.json()["added"], done.json()["outdated"]) == ([], False)
    assert get(playlists, "playlist", id="p2")["playlist"]["check"]["outdated"]  # the one from before


def test_a_check_that_cannot_be_saved(playlists, account, monkeypatch):
    found = check(playlists, "p2").json()
    unsaveable(monkeypatch, "save_check")
    answer = check(playlists, "p2")
    assert answer.status_code == 503 and "playlist-checks.json couldn't be saved" in answer.json()["detail"]
    account.playlists["p2"].append(SONG_B)
    answer = update(playlists, "p2", found["checked"])
    assert answer.status_code == 409 and "nothing was updated" in answer.json()["detail"]
    assert account.writes == []


NEW_ERA = "new:era:detected:2024-01-01"


def make(client, playlist, version=None):
    version = version or get(client, "playlist", id=playlist)["version"]
    return client.post("/api/make", params={"id": playlist, "version": version}, headers=SITE)


def test_making_a_playlist(client, account, tmp_path):
    page = get(client, "playlist", id=NEW_ERA)
    assert (page["playlist"]["name"], page["playlist"]["made"]) == ("Two", False)
    new = make(client, NEW_ERA).json()["id"]
    assert account.writes[0] == ("create", "Two", page["playlist"]["about"])
    assert account.uris(new) == [song["uri"] for song in page["songs"]]
    made = get(client, "playlist", id=new)["playlist"]
    assert made["made"] and made["check"]["public"] and not made["check"]["outdated"]
    assert get(client, "playlist", id=NEW_ERA)["playlist"]["id"] == new  # the old address still works
    assert overview(client, "era:detected:2024-01-01")["era"]["playlist"]["id"] == new
    assert make(client, NEW_ERA).status_code == 409 and len(account.created) == 1  # pressed twice
    account.private.add(new)
    assert not check(client, new).json()["public"]


def test_two_requests_at_once_make_one_playlist(client, account, monkeypatch, tmp_path):
    version = get(client, "playlist", id=NEW_ERA)["version"]
    first_is_writing, second_is_writing = Event(), Event()
    create = account.current_user_playlist_create

    def slow(*args, **kwargs):
        if first_is_writing.is_set():
            second_is_writing.set()
        first_is_writing.set()
        second_is_writing.wait(0.5)  # in vain if the second request waits for the first, as it should
        return create(*args, **kwargs)

    monkeypatch.setattr(account, "current_user_playlist_create", slow)
    with ThreadPoolExecutor(1) as other:
        first = other.submit(make, client, NEW_ERA, version)
        assert first_is_writing.wait(10)
        second = make(client, NEW_ERA, version)
    assert (first.result().status_code, second.status_code) == (200, 409)
    assert len(account.created) == 1 and len(load_registry(tmp_path / "playlists.toml")) == 1


def test_a_new_playlist_that_cannot_be_registered_is_named(client, account, monkeypatch):
    def in_use(*args):
        raise PermissionError("in use")

    monkeypatch.setattr("leitmotif.playlists.refresh.save_registry", in_use)
    answer = make(client, NEW_ERA)
    said = answer.json()["detail"]
    assert answer.status_code == 502 and "https://open.spotify.com/playlist/new0" in said
    assert "isn't registered" in said and "second playlist" in said and said.endswith("in use")
    assert account.listed[-1] == "new0"  # not deleted


def test_a_new_playlist_whose_check_cannot_be_saved_is_made(client, account, monkeypatch):
    unsaveable(monkeypatch, "save_check")
    answer = make(client, NEW_ERA)
    assert answer.status_code == 200 and account.listed[-1] == answer.json()["id"]
    page = get(client, "playlist", id=NEW_ERA)["playlist"]
    assert page["made"] and page["check"] is None
    assert make(client, NEW_ERA).status_code == 409 and len(account.created) == 1


def test_only_playlists_that_are_not_made_are_offered(playlists):
    sets = {one["label"]: [p["id"] for p in one["playlists"]] for one in get(playlists, "playlists")["sets"]}
    assert "new:obsessions" not in sets["Not made yet"] and NEW_ERA not in sets["Not made yet"]
    assert all(one.startswith("new:") for one in sets["Not made yet"])


def test_no_playlist_is_made_with_other_songs_than_shown(client, account):
    assert make(client, NEW_ERA, "other").status_code == 409
    assert make(client, "new:unknown", "x").status_code == 404
    assert account.writes == []


def test_making_a_playlist_that_stops_partway(client, account):
    account.fail(requests.ConnectionError("offline"), "POST .*/items")
    answer = make(client, NEW_ERA)
    assert answer.status_code == 502 and "deleted again; try again" in answer.json()["detail"]
    assert account.created and not any(one.startswith("new") for one in account.listed)
    account.recover()
    assert make(client, NEW_ERA).status_code == 200


@pytest.mark.parametrize("what", ["update?id=p2&checked=x", "make?id=new:obsessions&version=x"])
def test_only_the_site_itself_can_change_playlists(playlists, account, what):
    assert playlists.post(f"/api/{what}", headers={"Origin": "http://evil.example"}).status_code == 403


def test_a_file_that_cannot_be_read_is_named(tmp_path, history):
    """The site goes on once it is corrected, and the file is never overwritten."""
    eras_file, registry = tmp_path / "eras.toml", tmp_path / "playlists.toml"
    eras.save_eras([era("Winter", "2023-01-01", "2023-03-01")], eras_file)
    library = Library(history, {"detected": eras_file}, registry)
    client = TestClient(create_app(library), base_url="http://127.0.0.1:8750")
    headers = {"Origin": "http://127.0.0.1:8750"}

    registry.write_text("[[playlist]\n", encoding="utf-8")
    run.prepare(library)  # goes on without it
    asked = [client.get("/api/playlists"), client.get("/api/playlist", params={"id": "x"})]
    asked.append(client.post("/api/check", params={"id": "x"}, headers=headers))
    asked.append(client.post("/api/make", params={"id": "new:obsessions", "version": "x"}, headers=headers))
    for answer in asked:
        assert answer.status_code == 503
        assert answer.json()["detail"].startswith("playlists.toml can't be read: ")
    assert registry.read_text(encoding="utf-8") == "[[playlist]\n"
    get(client, "overview", period="era:detected:2023-01-01")  # only its link to a playlist is left out
    registry.unlink()
    get(client, "playlists")

    good = eras_file.read_text(encoding="utf-8")
    eras_file.write_text(good.replace("start", "begin"), encoding="utf-8")
    answer = client.get("/api/history")
    assert (answer.status_code, "eras.toml can't be read: 'start' is missing" in answer.text) == (503, True)
    eras_file.write_text(good, encoding="utf-8")
    get(client, "history")
