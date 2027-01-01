"""The film and the game."""

import re
import time

import pytest
from playwright.sync_api import expect

from ..conftest import era, plays
from .site import answer, style

pytestmark = pytest.mark.slow


def test_playing_the_film(page, address):
    page.goto(f"{address}/")
    page.get_by_role("link", name="Play it back").click()
    title, slider = page.locator("h1"), page.get_by_role("slider", name="Week")
    first = title.inner_text()
    page.get_by_role("button", name="×4").click()
    page.get_by_role("button", name="Play", exact=False).last.click()
    expect(title).not_to_have_text(first)
    page.keyboard.press("Escape")
    expect(page.get_by_role("button", name="▶ Play")).to_be_visible()
    slider.fill("3")
    expect(slider).to_have_attribute("aria-valuetext", re.compile("^Week of "))
    title.click()
    page.keyboard.press("ArrowRight")
    expect(slider).to_have_value("4")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"
    page.get_by_role("link", name="See this week").click()
    expect(page).to_have_url(re.compile(r"/\?period=\d"))
    page.go_back()
    expect(slider).to_have_value("4")


def test_the_bar_and_the_era_of_a_week(page, other_site):
    page.goto(f"{other_site(plays('a', 1, 10), [era('Winter', '2024-01-01', '2024-02-01')])}/film")
    bar = page.locator(".film-meter i")  # seven plays in the first week and three in the second
    expect(page.locator(".film-era")).to_have_text("Era 1: Winter")
    assert style(bar, "width") == 100
    page.get_by_role("slider", name="Week").fill("1")
    expect(page.locator("h1")).to_have_text("Week of 8 Jan 2024")
    assert style(bar, "width") == pytest.approx(3 / 7 * 100, abs=3)  # minutes are rounded


@pytest.mark.parametrize(("speed", "weeks"), [("×1", 2), ("×4", 8)])
def test_the_film_goes_as_fast_as_chosen(page, address, speed, weeks):
    """A week takes 520 ms, by a clock that only goes on when the test says so."""
    page.clock.install()
    page.goto(f"{address}/film")
    page.get_by_role("button", name=speed).click()
    page.get_by_role("button", name="▶ Play").click()
    for _ in range(110):
        page.clock.run_for(10)
    assert abs(int(page.get_by_role("slider", name="Week").input_value()) - weeks) <= 1


def test_the_film_ends_at_the_last_week(page, address):
    page.goto(f"{address}/film?period=2024-04")
    slider = page.get_by_role("slider", name="Week")
    last = slider.get_attribute("max")
    slider.fill(last)
    page.locator("h1").click()
    page.keyboard.press("ArrowRight")
    expect(slider).to_have_value(last)
    page.goto(f"{address}/film?period=2023-02")
    expect(page.locator("h1")).to_be_visible()


def test_another_period_starts_the_film_at_its_first_week(page, address):
    """Also if its film takes longer to load than the old one's week takes to be kept."""

    def slowly(route):
        time.sleep(0.8)
        route.continue_()

    page.route(re.compile(r"/api/film\?period=2024$"), slowly)
    page.goto(f"{address}/film")
    slider = page.get_by_role("slider", name="Week")
    whole = slider.get_attribute("max")
    slider.fill("10")
    page.get_by_role("button", name="2024", exact=True).first.click()
    expect(slider).not_to_have_attribute("max", whole)
    expect(slider).to_have_value("0")
    page.go_back()
    expect(slider).to_have_attribute("max", whole)


def test_guessing_the_year(page, other_site):
    years = (2022, 2023, 2024)
    records = [r for year in years for n in range(3) for r in plays(f"y{year}n{n}", 1, 25, f"{year}{n}", year)]
    page.goto(f"{other_site(records)}/guess")
    page.wait_for_selector(".trio.large b")
    for n in range(3):
        expect(page.get_by_text(f"Round {n + 1} of 3")).to_be_visible()
        year = re.search(r"y(\d{4})", page.locator(".trio.large b").first.inner_text())[1]
        buttons = page.locator(".answers button")
        expect(buttons).to_have_text([str(one) for one in years])
        wrong = n == 0
        buttons.filter(has_text=year, has_not_text="✓").first.click() if not wrong else buttons.filter(
            has_not_text=year
        ).first.click()
        expect(page.locator(".told")).to_contain_text(f"No, it was {year}" if wrong else "Right!")
        if n == 1:  # looking at the month and coming back goes on with the same game
            page.locator(".told a").click()
            expect(page.locator("h1")).to_have_text(f"January {year}")
            page.go_back()
            expect(page.locator(".told")).to_contain_text("Right!")
        page.get_by_role("button", name=re.compile("Next|See your score")).click()
    expect(page.get_by_role("heading", name="2 of 3 right")).to_be_visible()
    expect(page.get_by_text("You remember more than half of it.")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"
    page.get_by_role("button", name="Play again").click()
    expect(page.get_by_text("Round 1 of 3")).to_be_visible()


def test_no_song_comes_twice_in_a_game(page, other_site):
    """Two months of 2022 have the same three songs, so only one of them is asked."""
    records = [r for month in (1, 2) for n in range(3) for r in plays(f"x{n}", month, 25, f"X{n}", 2022)]
    records += [r for n in range(3) for r in plays(f"y{n}", 1, 25, f"Y{n}", 2023)]
    address = other_site(records)
    assert len(answer(page, address, "guess")["questions"]) == 3
    page.goto(f"{address}/guess")
    expect(page.get_by_text("Round 1 of 2")).to_be_visible()


def test_too_little_to_guess(page, other_site):
    page.goto(f"{other_site(plays('a', 1, 25))}/guess")
    expect(page.get_by_text("Your history is too short for this game")).to_be_visible()
