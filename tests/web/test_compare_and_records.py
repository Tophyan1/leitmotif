"""The Compare and Records pages."""

import pytest

from ..conftest import history_from, plays
from .site import get, overview, site


def test_an_unfinished_year_is_compared_with_the_same_days(client):
    page = overview(client, "2024")
    assert page["comparison"]["label"] == "the same days of 2023"
    assert page["comparison"]["change"] == pytest.approx(84 / 56 - 1, abs=0.02)
    assert len(page["bars"]) == 59 and page["bars"][0]["period"] == "2024-01-01..2024-01-01"  # days, up to the last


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
