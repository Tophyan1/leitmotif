"""Eras and obsessions."""

import re
from itertools import pairwise

import pytest
from playwright.sync_api import expect

from ..conftest import era, plays
from .site import answer, centre, drawn_points, open_an_artist, open_page, style

pytestmark = pytest.mark.slow


def test_an_era_has_its_own_page(page, address):
    page.goto(f"{address}/eras")
    page.get_by_role("link", name="Winter songs").click()
    expect(page.locator("h1")).to_have_text("Winter songs")
    expect(page.locator(".which")).to_have_text("Detected eras, 1 of 2")
    expect(page.get_by_role("heading", name="Songs that define it")).to_be_visible()
    assert page.url.endswith("/?period=era:detected:2023-01-01")
    open_an_artist(page)
    open_page(page, "Eras")
    expect(page.locator("h1")).to_have_text("Eras")
    page.get_by_role("button", name="2024", exact=True).first.click()  # on the strip: opens the year
    expect(page.locator("h1")).to_have_text("2024")
    page.go_back()
    expect(page.locator("h1")).to_have_text("Eras")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"


def test_between_eras(page, address):
    page.goto(address)
    gap = page.get_by_role("button", name="Between eras: 1 Feb 2024")
    if page.viewport_size["width"] < 560:
        expect(gap).to_be_hidden()  # as the eras: too narrow to press
    else:
        gap.click()
        expect(page.locator("h1")).to_contain_text("1 Feb 2024")


def test_the_timeline(page, address):
    page.goto(f"{address}/timeline")
    expect(page.locator("h1")).to_have_text("Timeline")
    page.get_by_role("button", name="2024", exact=True).first.click()  # on the strip: stays here
    expect(page).to_have_url(f"{address}/timeline?period=2024")
    expect(page.locator(".lead")).to_contain_text("began in 2024")
    song = page.get_by_role("button", name="Song binge")
    song.click()
    card = page.get_by_role("dialog", name="Song binge")
    expect(card).to_contain_text("15 plays")
    expect(page.locator("#tip")).to_be_hidden()
    page.keyboard.press("Escape")
    expect(card).to_be_hidden()
    expect(song).to_be_focused()
    song.press("Enter")
    page.get_by_role("link", name="Show this week").click()
    expect(page.locator("h1")).to_have_text("10 Apr 2024 – 16 Apr 2024")
    page.go_back()
    page.get_by_role("button", name="Best 90 days").click()
    expect(page.get_by_text("their best 90 days")).to_be_visible()
    expect(page.get_by_text("Weighted plays in 90 days")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"


def test_the_year_after_an_obsession(page, other_site):
    names = [f"s{n}" for n in range(10)]
    address = other_site([r for name in names for r in plays(name, 1, 25, "A", 2023)] + plays("end", 6, 3))
    page.goto(f"{address}/timeline")
    burnt = page.locator(".fate", has=page.get_by_role("heading", name="Burnt out: 10 songs"))
    expect(burnt.locator(".fades li")).to_have_count(8)
    burnt.get_by_role("button", name="Show all 10").click()
    expect(burnt.locator(".fades li")).to_have_count(10)
    burnt.locator(".fade i").nth(1).hover()
    expect(page.locator("#tip")).to_contain_text("Month 1 after: 18 plays")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"
    page.get_by_role("button", name="Best 90 days").click()
    expect(page.locator(".fate")).to_have_count(0)


def test_the_chart_of_an_obsession_is_higher_for_more_plays(page, other_site):
    """One song burnt out, and one was played for a week in each month of its year."""
    records = [*plays("burnt", 1, 25, year=2023), *plays("end", 6, 3)]
    records += [r for month in range(1, 13) for r in plays("stayed", month, 7, year=2023)]
    page.goto(f"{other_site(records)}/timeline")
    notes = {
        "Stayed: 1 song": "At least 12 plays in months 7 to 12, about 2 a month.",
        "Burnt out: 1 song": "At most 5 plays in months 7 to 12.",
    }
    for title, note in notes.items():
        group = page.locator(".fate", has=page.get_by_role("heading", name=title))
        expect(group.locator(".note")).to_have_text(note)
    line = group.locator(".fade path:not(.middle)")
    heights = [100 - y for _, y in drawn_points(line)]
    assert heights == pytest.approx([7 / 18 * 100, 100, *[0] * 11], abs=0.1)  # 7 plays in its best week, 18 after it
    expect(group.locator(".fade b").first).to_have_text("18")


def test_pressing_two_eras(page, address):
    page.goto(f"{address}/eras")
    square = page.locator(".matrix button").first
    square.click()
    expect(square).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".alike h3")).to_have_text(square.get_attribute("aria-label"))
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"


def test_what_two_eras_have_in_common(page, other_site):
    """The plays of "a" are 20, 25 and 5, so by the cosine rule the third era is 24 % like the first and 23 % like the
    second, and those two 93 % like each other."""
    names = ("First", "Second", "Third")
    periods = [era(name, f"2024-0{n}-01", f"2024-0{n + 1}-01") for n, name in enumerate(names, 1)]
    records = [*plays("a", 1, 20), *plays("a", 2, 25), *plays("b", 2, 10), *plays("a", 3, 5), *plays("c", 3, 20)]
    page.goto(f"{other_site(records, periods)}/eras")
    said, song = page.locator(".alike .note.under"), page.locator(".alike .list li")
    expect(page.locator(".alike h3")).to_have_text("First and Third")
    expect(said).to_have_text("24% alike, with 1 song in common. No era before Third is more like it.")
    expect(song).to_contain_text("20 and 5 plays")
    square = {pair: page.get_by_role("button", name=pair) for pair in ("First and Second", "Second and Third")}
    square["Second and Third"].click()
    expect(said).to_have_text(
        "23% alike, with 1 song in common. Of the eras before it, First is most like Third (24%)."
    )
    expect(song).to_contain_text("25 and 5 plays")
    assert [style(one, "--share") for one in square.values()] == [100, 60]  # the stronger, the more alike


def test_eras_show_how_intense_they_were(page, address):
    page.goto(f"{address}/eras")
    cards = page.locator(".cards li")
    expect(cards.first).to_contain_text(re.compile(r"hours?, [\d.]+ hours? a week"))
    widths = [bar.evaluate("e => parseFloat(e.style.width)") for bar in page.locator(".intensity").all()]
    assert len(widths) == cards.count() and max(widths) == 100


def test_the_timeline_puts_bigger_and_later_obsessions_where_they_belong(page, address):
    found = answer(page, address, "timeline", period="all")["week"]
    page.goto(f"{address}/timeline")
    expect(page.locator(".timeline .line").first).to_be_visible()
    lines = {float(line.inner_text()): line.bounding_box()["y"] for line in page.locator(".timeline .line").all()}
    assert len(lines) >= 3
    places = {}
    for one in found:
        at = page.locator(".timeline").get_by_role("button", name=re.compile(f"^{re.escape(one['name'])}, "))
        places[one["uri"]] = centre(at)
        for value, y in lines.items():
            if abs(one["burst"] - value) > 0.3:
                assert (one["burst"] > value) == (places[one["uri"]][1] < y)
    by_time = sorted(found, key=lambda one: one["first"])
    for one, later in pairwise(by_time):
        if one["first"] < later["first"]:
            assert places[one["uri"]][0] < places[later["uri"]][0]
