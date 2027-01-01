"""Eras: their pages, how alike they are, and stays abroad."""

import os

import pytest

from leitmotif import eras

from ..conftest import era, history_from, play, plays
from .site import get, overview, site


def test_the_periods_between_eras(client):
    between = client.get("/api/history").json()["era_sets"][0]["between"]
    assert [gap["id"] for gap in between] == ["2023-03-01..2023-12-31", "2024-02-11..2024-02-28"]  # not the stray play


def test_eras_are_compared_per_day(client):
    page = overview(client, "era:detected:2024-01-01")
    assert page["comparison"]["per_day"] and page["comparison"]["label"] == "One"
    assert page["comparison"]["change"] == pytest.approx((48 / 41) / (56 / 59) - 1)


def test_eras_that_sound_alike(tmp_path):
    file = tmp_path / "eras.toml"
    eras.save_eras([era("One", "2024-01-01", "2024-02-01"), era("Two", "2024-02-01", "2024-03-01")], file)
    records = [*plays("a", 1, 20), *plays("a", 2, 15), *plays("b", 2, 20), *plays("c", 1, 15)]
    (found,) = get(site(history_from(tmp_path, records), {"detected": file}), "eras")["sets"]
    (pair,) = found["pairs"]
    assert (pair["earlier"], pair["later"], pair["shared"]) == (0, 1, 1)
    assert pair["like"] == pytest.approx(20 * 15 / (25 * 25), abs=1e-4)  # both eras: √(20² + 15²) = 25
    assert [(s["name"], s["plays"], s["plays_earlier"], s["plays_later"]) for s in pair["songs"]] == [
        ("Song a", 35, 20, 15)
    ]


def test_stays_elsewhere(tmp_path):
    away = [r | {"conn_country": "BE"} for r in plays("there", 6, 12)]
    client = site(history_from(tmp_path, plays("a", 1, 28) + plays("a", 3, 28) + away))
    (stay,) = get(client, "places")["stays"]
    assert (stay["countries"], stay["first"], stay["last"]) == (["BE"], "2024-06-01", "2024-06-12")
    assert (stay["period"], stay["songs"][0]["name"]) == ("2024-06-01..2024-06-12", "Song there")


def test_no_stays_without_countries(tmp_path):
    client = site(history_from(tmp_path, [r | {"conn_country": None} for r in plays("a", 1, 28)]))
    assert get(client, "places")["stays"] == []


def test_changed_eras_count_at_once(client, tmp_path):
    assert overview(client, "era:detected:2023-01-01")["period"]["label"] == "One"
    file = tmp_path / "eras.toml"
    eras.save_eras([era("Renamed", "2023-01-01", "2023-02-01")], file)
    os.utime(file, ns=(1, 1))
    page = overview(client, "era:detected:2023-01-01")
    assert (page["period"]["label"], page["numbers"]["plays"]) == ("Renamed", 28)


def test_only_eras_have_a_story(client):
    assert overview(client, "2023")["era"] is None
    story = overview(client, "era:detected:2024-01-01")["era"]
    assert (story["set_label"], story["number"], story["count"]) == ("Detected eras", 2, 2)
    assert story["story"] == "Mostly B."
    assert [(song["name"], song["plays"]) for song in story["defining"]] == [("Song b", 48)]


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


def test_shares_belong_to_the_right_era_of_the_right_set(tmp_path, history):
    detected, life = tmp_path / "detected.toml", tmp_path / "life.toml"
    eras.save_eras([era("Same", "2023-01-01", "2023-03-01"), era("Later", "2024-01-01", "2024-02-01")], detected)
    eras.save_eras([era("Early", "2020-01-01", "2021-01-01"), era("Same", "2023-01-01", "2025-01-01")], life)
    page = get(site(history, {"detected": detected, "life": life}), "song", id="a")
    shares = [[(e["label"], e["share"]) for e in found["eras"]] for found in page["profile"]["era_sets"]]
    assert shares == [[("Same", 1), ("Later", 0)], [("Early", 0), ("Same", 0.5)]]
