"""The film and the game."""

import datetime as dt

from leitmotif.web.pictures import Pictures

from ..conftest import history_from, plays
from .site import get, site


def test_the_film(client):
    film = get(client, "film")
    starts = [dt.date.fromisoformat(week["start"]) for week in film["weeks"]]
    assert all(day.weekday() == 0 for day in starts) and starts == sorted(set(starts))
    assert all(i < len(film["songs"]) for week in film["weeks"] for i in week["songs"])
    year = get(client, "film", period="2024")["weeks"]
    assert year[0]["start"] == "2024-01-01" and len(year) < len(starts)
    month = get(client, "film", period="2024-02")
    assert month["weeks"][0]["start"] == "2024-01-29"  # the week in which the month begins
    assert month["weeks"][1] == {"start": "2024-02-05", "minutes": 47, "songs": [0]}  # two plays of 200 s a day
    assert [(song["name"], song["plays"]) for song in month["songs"]] == [("Song b", 84)]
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
