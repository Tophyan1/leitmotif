"""The Taste page, and when songs were found."""

import datetime as dt
import json
import re
from itertools import pairwise

import pytest
from playwright.sync_api import expect

from ..conftest import play, plays
from .site import answer, centre, scale, style, topic

pytestmark = pytest.mark.slow


def test_taste(page, address):
    page.goto(f"{address}/taste?period=2024")
    expect(page.locator("h1")).to_have_text("Taste")
    titles = (
        "Biggest genres",
        "Genres, year by year",
        "Variety",
        "New to you",
        "Where your listening comes from",
        "Age of the music",
    )
    for title in titles:
        expect(page.get_by_role("heading", name=title, exact=True)).to_be_visible()
    page.locator(".genres button").first.click()
    expect(page.locator(".genres .faces li")).to_have_count(4)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"
    page.locator(".genre-years").get_by_role("link", name="2023").click()
    expect(page.get_by_label("Period", exact=True)).to_have_value("2023")
    expect(page.locator("h1")).to_have_text("Taste")


def test_following_a_layer(page, address):
    page.goto(f"{address}/taste?period=2024")
    layers = page.locator(".layers")
    names = layers.locator(".layer-names")
    expect(names.get_by_role("button", name="2024")).to_have_attribute("aria-pressed", "true")  # the chosen period's
    expect(layers.locator(".layer.on").first).to_have_attribute("data-tip", re.compile("songs you found in 2024$"))
    boxes = [button.bounding_box() for button in names.get_by_role("button").all()]
    assert all(one["y"] + one["height"] <= other["y"] + 1 for one, other in pairwise(boxes))
    names.get_by_role("button", name="≤ 2023").click()
    expect(page.get_by_role("heading", name="Songs from 2023 or before that you still play")).to_be_visible()
    layers.locator('.layer[data-tip$="found in 2024"]').first.click()
    expect(page.get_by_role("heading", name="Songs from 2024 that you still play")).to_be_visible()
    expect(page).to_have_url(f"{address}/taste?period=2024")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"


def test_who_ruled_when(page, address):
    page.goto(f"{address}/taste?period=2024")
    reigns = page.locator("section", has=page.get_by_role("heading", name="Who ruled when"))
    expect(reigns.locator(".reign-years a")).to_have_count(2)
    binge = reigns.locator('.face[data-tip*="Binge"]')
    binge.click()
    expect(reigns.locator(".told")).to_have_text(re.compile(r"Binge: 1 year in the top 8, .* in 2024\."))
    reigns.locator('.face[data-tip*="Artist 0"]').first.click()
    expect(reigns.locator(".face.on")).to_have_count(2)
    expect(reigns.locator(".on path")).to_have_count(1)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"


def test_comebacks_and_this_week(page, other_site):
    records = [r for year in (2022, 2023, 2024) for r in plays("always", 2, 28, "A", year)]
    returned = plays("back", 1, 12, "B", 2022) + plays("back", 6, 6, "B", 2023) + plays("more", 1, 12, "C", 2022)
    returned += [r | {"reason_start": "trackdone"} for r in plays("more", 4, 9, "C", 2023)]
    address = other_site(records + returned)
    page.goto(address)
    weeks = page.locator(".week-years li")
    expect(weeks).to_have_text([f"{year}Song alwaysA6 plays in 20 min of music" for year in (2022, 2023, 2024)])
    page.goto(f"{address}/taste")
    rows = page.locator("li.comeback b")
    expect(rows).to_have_text(["Song back", "Song more"])
    back, more = page.locator("ol .comeback").all()
    expect(back.locator(".way")).to_have_attribute("data-tip", "Last played in January 2022, back in June 2023")
    days = (dt.date(2024, 2, 29) - dt.date(2022, 1, 1)).days  # the axis: from the first year to the last play
    assert style(back.locator("u"), "left") == pytest.approx(11 / days * 100, abs=0.2)
    assert style(back.locator(".returned"), "left") == pytest.approx(516 / days * 100, abs=0.2)
    assert style(more.locator(".since i"), "width") == 100
    assert style(back.locator(".since i"), "width") == pytest.approx(6 / 9 * 100, abs=0.1)
    page.get_by_role("button", name="Most played since").click()
    expect(rows).to_have_text(["Song more", "Song back"])
    page.get_by_role("button", name="Picked by you").click()
    expect(rows).to_have_text(["Song back"])
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"


def test_songs_first_played_in_a_period(page, other_site):
    """From the period's page to the whole list, which goes back to every song without the box."""
    new = [play(f"2024-05-{n + 1:02}T10:00:00Z", f"n{n}") for n in range(12)]
    address = other_site([*plays("old", 1, 28, year=2023), *plays("old", 6, 9), *new])
    page.goto(f"{address}/?period=2024")
    section = page.locator("section", has=page.get_by_role("heading", name="First played in 2024"))
    expect(section.locator("li")).to_have_count(8)
    section.get_by_role("link", name="All 12 songs").click()
    box = page.get_by_label("First played in this period")
    expect(box).to_be_checked()
    expect(page.get_by_role("status")).to_have_text("12 of 13 songs")
    expect(page.locator(".music tbody tr")).to_have_count(12)
    box.uncheck()
    expect(page.locator(".music tbody tr")).to_have_count(13)
    page.get_by_role("button", name="All time").click()
    expect(page.locator(".music tbody tr")).to_have_count(13)
    expect(box).to_have_count(0)  # every song is, over all time
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"


def test_how_long_after_release(page, other_site, tmp_path):
    """Every wording, on the period's page, in the list and on the song's page."""
    dates = {"day": "2024-03-01", "weeks": "2024-02-10", "years": "2010-05-05", "about": "1999", "again": "2024-02-25"}
    tracks = {
        f"spotify:track:{t}": {"duration_ms": 200_000, "album": {"release_date": d}, "artists": []}
        for t, d in dates.items()
    }
    tracks["spotify:track:again"]["album"]["album_type"] = "compilation"
    (tmp_path / "cache").mkdir(exist_ok=True)
    (tmp_path / "cache" / "tracks.json").write_text(json.dumps(tracks), encoding="utf-8")
    address = other_site([r for n, name in enumerate([*dates, "unknown"]) for r in plays(name, 3, 20 - n)])
    page.goto(f"{address}/?period=2024")
    under = page.locator("section", has=page.get_by_role("heading", name="First played in 2024")).locator("li")
    expect(under).to_contain_text(
        [
            "out that same day",
            "then 2 weeks old",
            "then 13 years old",
            "then about 25 years old",
            "5 days after this version",
            "15 plays",  # no release date
        ]
    )

    page.goto(f"{address}/songs")
    page.get_by_label("Sort by").select_option(label="After release")
    cells = page.locator(".music tbody .after")
    ages = ["same day", "5 days", "2 weeks", "13 years", "about 25 years"]
    expect(cells).to_have_text([*ages, "–"])
    expect(cells.first).to_be_visible()
    page.get_by_role("button", name="After release").click()
    expect(cells).to_have_text([*reversed(ages), "–"])  # without a date still last
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"

    sentences = {
        "day": "the day it came out.",
        "weeks": "2 weeks after it came out.",
        "about": "about 25 years after it came out.",
        "again": "5 days after this version came out.",
    }
    for song, text in sentences.items():
        page.goto(f"{address}/song?id={song}")
        expect(page.locator(".age")).to_have_text(f"First played on Spotify {text}")
    page.goto(f"{address}/song?id=unknown")
    expect(page.locator("h1")).to_have_text("Song unknown")
    expect(page.locator(".age")).to_have_count(0)


def test_no_column_without_release_dates(page, other_site):
    page.goto(f"{other_site(plays('a', 1, 9))}/songs")
    expect(page.locator(".music tbody tr")).to_have_count(1)
    expect(page.locator(".music .after")).to_have_count(0)
    expect(page.get_by_label("Sort by").locator("option", has_text="After release")).to_have_count(0)


def test_layers_have_the_newest_songs_on_top(page, varied):
    layers = answer(page, varied, "taste", period="all")["layers"]
    page.goto(f"{varied}/taste")
    chart = page.locator(".layers")
    expect(chart).to_be_visible()
    area, _ = scale(chart)
    assert layers["years"] == [2022, 2023, 2024]
    for column, part in zip(chart.locator(".column").all(), layers["parts"], strict=True):
        drawn = [(one.bounding_box(), one.get_attribute("data-tip")) for one in column.locator(".part").all()]
        there = [(year, share) for year, share in zip(layers["years"], part["values"], strict=True) if share][::-1]
        assert [box["y"] for box, _ in drawn] == sorted(box["y"] for box, _ in drawn)
        for (box, tip), (year, share) in zip(drawn, there, strict=True):
            assert str(year) in tip.split("found in ")[1]
            assert box["height"] / area == pytest.approx(share, abs=0.02)


def test_new_songs_match_their_scale(page, varied):
    parts = answer(page, varied, "taste", period="all")["new"]["parts"]
    page.goto(f"{varied}/taste")
    chart = topic(page, "New to you")
    expect(chart).to_be_visible()
    area, top = scale(chart)
    columns = chart.locator(".column").all()
    assert len(columns) == len(parts) and len({part["new"] for part in parts}) > 2
    for column, part in zip(columns, parts, strict=True):
        bars = column.locator(".part")
        assert bars.count() == (part["new"] is not None)
        if part["new"]:
            assert bars.bounding_box()["height"] / area * top == pytest.approx(part["new"] * 100, abs=top * 0.02)


def test_the_first_place_is_at_the_top(page, varied):
    reigns = answer(page, varied, "taste", period="all")["reigns"]
    page.goto(f"{varied}/taste")
    faces = page.locator(".reigns .face")
    expect(faces).to_have_count(len(reigns))
    rows = [centre(number)[1] for number in page.locator(".reigns .places span").all()]
    years = {int(year.get_attribute("aria-label")): centre(year)[0] for year in page.locator(".reign-years a").all()}
    for place in reigns:
        face = page.locator(f'.reigns .face[data-tip^="{place["year"]}, place {place["rank"]}: {place["name"]},"]')
        assert centre(face) == pytest.approx((years[place["year"]], rows[place["rank"] - 1]), abs=3)


def test_what_is_said_about_an_artists_places(page, other_site):
    records = [r for year in (2022, 2023, 2024) for month in (1, 4) for r in plays("s", month, 28, "Steady", year)]
    records += [*plays("g", 2, 10, "Gone", 2022), *plays("g", 2, 5, "Gone", 2024), *plays("o", 3, 10, "Other", 2024)]
    page.goto(f"{other_site(records)}/taste")
    reigns = topic(page, "Who ruled when")
    told, lines = reigns.locator(".told"), reigns.locator(".on path")
    expect(told).to_have_text("Steady: 3 years in the top 8, first in 2022, 2023 and 2024.")
    expect(lines).to_have_count(2)
    expect(reigns.locator(".on .dotted")).to_have_count(0)
    reigns.locator('.face[data-tip*="Gone"]').first.click()
    expect(told).to_have_text("Gone: 2 years in the top 8, at best place 2 in 2022.")
    expect(lines).to_have_count(1)
    expect(reigns.locator(".on .dotted")).to_have_count(1)  # over the year without


def test_each_layer_has_its_own_songs(page, varied):
    layers = answer(page, varied, "taste", period="all")["layers"]
    page.goto(f"{varied}/taste")
    seen = []
    for year, songs in zip(layers["years"], layers["songs"], strict=True):
        page.locator(".layer-names").get_by_role("button", name=str(year)).click()
        section = page.locator("section", has=page.get_by_role("heading", name=re.compile(f"^Songs from {year}")))
        names = [song["name"] for song in songs]
        expect(section.locator("li")).to_contain_text(names)
        seen.append(names)
        assert all(name.startswith(f"Song {year} ") for name in names)
    assert all(seen)
