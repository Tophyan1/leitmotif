"""The lists of songs and artists, their pages, and the search."""

import re

import pytest
from playwright.sync_api import expect

from .site import open_an_artist, open_page

pytestmark = pytest.mark.slow


def test_an_address_without_its_song(browser, address):
    page = browser.new_page()
    page.goto(f"{address}/song")
    expect(page.get_by_role("alert")).to_contain_text("The server could not answer")
    page.close()


def test_a_day_song_by_song(page, address):
    page.goto(f"{address}/?period=2024-04-10..2024-04-10")
    expect(page.locator("h1")).to_have_text("Wednesday 10 April 2024")
    expect(page.locator(".note").first).to_contain_text("this one ran from 02:00 to 02:00 the next day")
    expect(page.locator(".sitting").first).to_contain_text("Morning, 11:55")
    tiles, rows = page.locator(".tile"), page.locator(".log li")
    assert tiles.count() >= rows.count() > 0
    rows.first.hover()
    expect(page.locator(".tile.on").first).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"
    page.get_by_role("button", name="Next period").click()
    expect(page.locator("h1")).to_have_text("Thursday 11 April 2024")
    page.goto(f"{address}/?period=2024-05-01..2024-05-01")
    expect(page.get_by_text("No music on this day.")).to_be_visible()


def test_lists(page, address):
    page.goto(f"{address}/songs")
    rows = page.locator(".music tbody tr")
    expect(rows).to_have_count(14)
    shapes = page.locator(".music .shape")
    expect(shapes).to_have_count(14)
    assert re.fullmatch(r"Most in \w+ \d{4}: \d+ plays?", shapes.first.get_attribute("data-tip"))
    amounts = [bar.evaluate("e => parseFloat(e.style.width)") for bar in page.locator(".music .amount").all()]
    assert amounts[0] == 100 and amounts == sorted(amounts, reverse=True)
    page.get_by_label("Sort by").select_option("name")
    expect(rows.nth(1)).to_contain_text("Song binge")
    page.get_by_label("Filter").fill("sóng S1")
    expect(rows).to_have_count(3)  # s1, s10 and s11
    page.get_by_role("link", name="Song s10").click()
    expect(page.locator("h1")).to_have_text("Song s10")
    page.go_back()
    expect(page.get_by_label("Filter")).to_have_value("sóng S1")
    expect(rows).to_have_count(3)
    page.get_by_role("button", name="Grid").click()
    expect(page.locator(".wall.even li")).to_have_count(3)
    open_page(page, "Artists")
    expect(page.locator(".faces.grid li")).to_have_count(11)  # the grid stays chosen
    expect(page.get_by_text("A song counts in full for each of its artists")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"
    open_an_artist(page)


def test_the_milestones_of_a_song(page, address):
    page.goto(f"{address}/song?id=x")
    cards = page.locator(".milestones li")
    expect(cards.locator("b")).to_have_text(["10 plays", "50 plays", "100 plays"])
    expect(cards.first).to_contain_text("within a day of the first play")
    page.goto(f"{address}/song?id=s1")
    expect(cards).to_contain_text(re.compile(r"10 plays.*93 days after the first play", re.DOTALL))
    cards.get_by_role("link").click()
    expect(page.locator("h1")).to_have_text("Tuesday 4 April 2023")
    page.goto(f"{address}/song?id=binge")
    expect(page.get_by_role("heading", name="Milestones")).to_have_count(1)
    page.goto(f"{address}/artist?id=Binge")
    expect(page.locator("h1")).to_have_text("Binge")
    expect(page.get_by_role("heading", name="Milestones")).to_have_count(0)


def test_the_total_of_a_song_passes_its_milestones(page, address):
    page.goto(f"{address}/song?id=x&period=2024")
    expect(page.get_by_role("heading", name="Plays per month")).to_be_visible()  # first
    expect(page.locator(".total")).to_have_count(0)
    page.get_by_role("button", name="Total so far").click()
    expect(page.locator(".total .end")).to_have_text("100 plays")
    dots = page.locator(".reached")
    expect(dots).to_have_count(3)
    heights = [dot.bounding_box()["y"] for dot in dots.all()]
    assert heights == sorted(heights, reverse=True) and len(set(heights)) == 3
    assert page.locator(".within").count() == 9  # January to September
    page.get_by_role("button", name="Per month").click()
    expect(page.locator(".months-chart .bar").first).to_be_attached()
    page.goto(f"{address}/artist?id=Binge")
    page.get_by_role("button", name="Total so far").click()
    expect(page.locator(".total .end")).to_have_text("15 plays")
    expect(dots).to_have_count(0)


def test_a_song_and_its_artist(page, address):
    page.goto(f"{address}/song?id=s1&period=2023")
    expect(page.locator(".inside")).to_contain_text("2023:")
    expect(page.get_by_role("link", name="Open in Spotify")).to_have_attribute("href", re.compile("/track/s1$"))
    page.get_by_role("button", name="Next period").click()
    expect(page.locator(".inside")).to_contain_text("2024:")
    page.get_by_role("link", name="Artist 1").click()
    expect(page.locator("h1")).to_have_text("Artist 1")
    expect(page).to_have_url(f"{address}/artist?id=Artist%201&period=2024")
    page.locator(".over-eras .column").first.click()
    expect(page.locator("h1")).to_have_text("January 2023")
    page.go_back()
    expect(page.locator("h1")).to_have_text("Artist 1")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"


def test_every_artist_of_a_song(page, address):
    page.goto(f"{address}/song?id=s1")
    expect(page.locator(".by")).to_have_text("Artist 1, Artist 0, Guest 0")
    expect(page.locator(".by a")).to_have_text(["Artist 1", "Artist 0", "Guest 0"])
    page.locator(".by").get_by_role("link", name="Artist 0").click()
    expect(page.locator("h1")).to_have_text("Artist 0")
    page.goto(f"{address}/songs?period=2024")
    page.get_by_label("Filter").fill("guest 4")
    row = page.locator(".music tbody tr")
    expect(row).to_have_count(1)
    expect(row).to_contain_text("Artist 2, Guest 0, Guest 1 and 3 more")
    page.goto(f"{address}/song?id=s2")
    expect(page.locator(".by")).to_have_text("Artist 2, Guest 0, Guest 1, Guest 2, Guest 3, Guest 4")  # everybody


def test_searching(page, address):
    page.goto(f"{address}/timeline?period=2024")
    expect(page.locator("h1")).to_have_text("Timeline")
    page.keyboard.press("/")
    field = page.get_by_role("combobox", name="Search songs and artists")
    expect(field).to_be_focused()
    field.fill("binge")
    expect(page.locator(".results li")).to_have_count(2)  # the artist and the song
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    expect(page.locator("h1")).to_have_text("Song binge")
    page.keyboard.press("/")
    page.keyboard.type("artist 2")
    page.keyboard.press("Enter")  # maybe before the results are there
    expect(page.locator("h1")).to_have_text("Artist 2")
    page.keyboard.press("/")
    field.fill("<img src=x>")
    expect(page.get_by_text("Nothing in your history matches.")).to_be_visible()


def test_an_unknown_artist_is_no_link_but_keeps_its_picture(page, address):
    page.goto(address)
    found = page.evaluate("""async () => {
      const { ArtistLink } = await import("/static/js/songs.js"), { html, render } = await import("/static/js/lib.js");
      return ["Unknown", "Known"].map((name) => {
        const box = document.createElement("div");
        render(html`<${ArtistLink} name=${name}><b>${name}</b><//>`, box);
        return [box.querySelectorAll("a").length, box.querySelector("b")?.textContent];
      });
    }""")
    assert found == [[0, "Unknown"], [1, "Known"]]
