"""The Compare and Records pages."""

import re

import pytest
from playwright.sync_api import expect

from leitmotif.lookup import _PLAIN_LETTERS, plain

pytestmark = pytest.mark.slow


def test_the_browser_compares_names_as_the_server_does(page, address):
    page.goto(address)
    names = [
        "Låt oss Dansa ß",
        "BEYONCÉ",
        "Smørrebrød",
        "Ħ Łódź đ",
        "İ",
        "Æon œuvre",
        "e\u0301",
        "ﬁ Ⅳ",
        "日本 が",
        "Й ё",
    ]
    names += map(chr, _PLAIN_LETTERS)
    in_browser = """async (names) => {
        const { plain } = await import("/static/js/lib.js");
        return names.map((name) => plain(name));
    }"""
    assert page.evaluate(in_browser, names) == [plain(name) for name in names]


def test_comparing(page, address):
    page.goto(f"{address}/?period=2024")
    page.locator(".lead a").click()
    expect(page.locator("h1")).to_have_text("Compare")
    expect(page.get_by_label("Compare with", exact=True)).to_have_value("2023")
    expect(page.locator(".versions tbody tr")).to_have_count(11)
    expect(page.get_by_role("heading", name="More in 2024")).to_have_count(2)
    assert page.locator(".list .picture").first.bounding_box()["width"] == 44
    expect(page.locator(".gap-key").first).to_have_text(re.compile(r"2024\s+2023"))
    for title, now_is_right in (("More in 2024", True), ("More in 2023", False)):
        for row in page.locator(f"div:has(> h3:text-is('{title}')) .gap").all():
            then, now = (row.locator(dot).bounding_box()["x"] for dot in ("u.then", "u:not(.then)"))
            assert (now > then) == now_is_right
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"
    page.get_by_label("Compare with", exact=True).select_option("era:detected:2023-01-01")
    expect(page.get_by_text("the average per 30 days")).to_be_visible()
    page.get_by_label("Period", exact=True).select_option("all")
    expect(page.locator(".lead")).to_contain_text("in All time than in Winter songs")


def test_records(page, address):
    page.goto(f"{address}/records")
    for title in ("Days with several records", "Busiest times", "Streaks, breaks and comebacks"):
        expect(page.get_by_role("heading", name=title, exact=True)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"
    comeback = page.locator(".records li", has_text="Biggest comeback")
    expect(comeback).to_contain_text(re.compile(r"First play in \d+ days.*Back on .*, last played on "))


def test_a_day_with_several_records_is_said_once(page, address):
    page.goto(f"{address}/records")
    held = page.locator(".record-days > li", has_text="20 Apr 2024 holds")
    expect(held.locator("h3")).to_have_text(re.compile(r"^20 Apr 2024 holds (two|three|four|five|six) records$"))
    repeat = held.locator("ul > li", has_text="Most plays of a song in a day")
    expect(repeat).to_contain_text(re.compile(r"100 plays.*Next best: 5 plays, Song binge by Binge, ", re.DOTALL))
    expect(page.locator(".records li", has_text="Most plays of a song in a day")).to_have_count(0)
    held.locator("h3").get_by_role("link").click()
    expect(page.locator("h1")).to_have_text("Saturday 20 April 2024")


def test_the_first_song_to_100_plays(page, address):
    page.goto(f"{address}/records")
    card = page.locator("section", has=page.get_by_role("heading", name="100 plays")).get_by_role("listitem")
    expect(card).to_contain_text("20 Apr 2024First song to reach 100 plays")  # the only one, so there is no quickest
    card.get_by_role("link", name="On the day of its first play").click()
    expect(page).to_have_url(f"{address}/?period=2024-04-20..2024-04-20")
