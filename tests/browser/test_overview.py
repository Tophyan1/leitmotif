"""Choosing periods, the Overview, its charts, and days."""

import datetime as dt
import re

import pytest
from playwright.sync_api import expect

from ..conftest import plays
from .site import TITLE, answer, background, centre, scale, style, topic

pytestmark = pytest.mark.slow


@pytest.mark.parametrize(
    "period, title",
    [
        ("all", "All time"),
        ("2024", "2024"),
        ("2024-04", "April 2024"),
        ("2023-02", "February 2023"),
        ("era:detected:2023-01-01", "Winter songs"),
        ("2023-01-02..2023-01-05", "2 Jan 2023 – 5 Jan 2023"),
    ],
)
def test_every_kind_of_period(page, address, period, title):
    page.goto(f"{address}/?period={period}")
    expect(page.locator("h1")).to_have_text(title)
    expect(page.get_by_label("Period", exact=True)).to_have_value(period)
    if period == "2023-02":
        expect(page.get_by_text("No music in this period.")).to_be_visible()
    else:
        assert page.locator(".wall li").count() > 0
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"


def test_choosing_periods(page, address):
    page.goto(address)
    heading = page.locator("h1")
    page.get_by_role("button", name="2023", exact=True).first.click()
    expect(heading).to_have_text("2023")
    page.get_by_role("button", name="Next period").click()
    expect(heading).to_have_text("2024")
    page.get_by_label("Period", exact=True).select_option("era:detected:2023-06-01")
    expect(heading).to_have_text("Autumn")
    page.go_back()
    expect(heading).to_have_text("2024")
    page.reload()
    expect(heading).to_have_text("2024")
    expect(page).to_have_title("2024 · Leitmotif")
    page.get_by_role("button", name="Other dates").click()
    page.get_by_label("From").fill("2023-01-01")
    page.get_by_label("to", exact=True).fill("2023-01-03")
    page.get_by_role("button", name="Show", exact=True).click()
    expect(heading).to_have_text("1 Jan 2023 – 3 Jan 2023")
    assert page.url.endswith("?period=2023-01-01..2023-01-03")


def test_back_to_the_whole_history(page, address):
    page.goto(f"{address}/timeline?period=2024")
    button = page.get_by_role("button", name="All time", exact=True)
    expect(button).to_have_attribute("aria-pressed", "false")
    before = page.locator(".strip .months").bounding_box()
    button.click()
    expect(button).to_have_attribute("aria-pressed", "true")
    expect(page).to_have_url(re.compile(r"/timeline(\?period=all)?$"))
    months, years = (page.locator(f".strip .{part}").bounding_box() for part in ("months", "years"))
    assert (months["x"], months["width"]) == (years["x"], years["width"]), "the years aren't below their months"
    assert months["x"] == before["x"], "the strip moves when the button is chosen"


def test_dates_from_before_the_history(page, address):
    page.goto(f"{address}/?period=2022-01-01..2023-01-20")
    page.get_by_role("button", name="Other dates").click()
    page.get_by_label("to", exact=True).fill("2023-01-10")
    page.get_by_role("button", name="Show", exact=True).click()  # the browser refuses a day before the first play
    expect(page.locator("h1")).to_contain_text("– 10 Jan 2023")


def test_repeats_are_said_once(page, address):
    page.goto(f"{address}/?period=2024-04-20..2024-04-20")
    expect(page.locator(".tile")).to_have_count(100)
    expect(page.locator(".log li")).to_have_count(1)
    expect(page.locator(".log li")).to_contain_text("100 times in a row")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"


def test_the_calendar_leads_to_days(page, address):
    page.goto(address)
    expect(page.locator(".calendar > b")).to_have_text(["2024", "2023"])
    day = page.locator('.squares [data-tip^="Saturday 20 April 2024"]')
    expect(day).to_have_attribute("data-tip", re.compile("of music$"))
    assert day.evaluate("e => e.style.getPropertyValue('--share')") == "100%"
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"
    day.click()
    expect(page.locator("h1")).to_have_text("Saturday 20 April 2024")


def test_dragging_over_months(page, address):
    page.goto(address)
    box = page.locator(".months").bounding_box()
    month, middle = box["width"] / page.locator(".months > span").count(), box["y"] + box["height"] / 2
    page.mouse.move(box["x"] + month * 0.5, middle)
    page.mouse.down()
    page.mouse.move(box["x"] + month * 3.5, middle, steps=4)
    page.mouse.up()
    expect(page.locator("h1")).to_have_text("1 Jan 2023 – 30 Apr 2023")
    page.mouse.click(box["x"] + month * 3.5, middle)
    expect(page.locator("h1")).to_have_text("April 2023")


def test_the_story_of_a_year(page, address):
    page.goto(f"{address}/?period=2023")
    story = page.locator("section", has=page.get_by_role("heading", name="Through the year"))
    expect(story.locator(".year-months > li")).to_have_count(12)
    expect(story.locator(".year-months > li").nth(1)).to_contain_text("No music")
    bars, months = story.locator(".columns > *"), story.locator(".year-months > li")
    for i in range(12):  # one axis
        bar, month = bars.nth(i).bounding_box(), months.nth(i).bounding_box()
        assert abs(bar["x"] - month["x"]) < 1 and abs(bar["width"] - month["width"]) < 1
    expect(page.get_by_role("heading", name="Month by month")).to_have_count(0)  # said once
    bands = story.locator(".year-eras li")
    expect(bands).to_have_count(2)
    first, second = (bands.nth(n).bounding_box() for n in range(2))
    assert (
        first["x"] + first["width"] <= second["x"] and second["width"] > first["width"]
    )  # January to May, then to December
    headings = page.locator("main h2").all_text_contents()
    assert headings[:5] == [
        "Through the year",
        "Most played songs",
        "First played in 2023",
        "Songs that define it",
        "Most time with",
    ]
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"
    story.get_by_role("link", name="Winter songs").click()
    expect(page.locator("h1")).to_have_text("Winter songs")
    page.go_back()
    story.get_by_role("link", name="April").click()
    expect(page.locator("h1")).to_have_text("April 2023")
    expect(page.get_by_role("heading", name="Through the year")).to_have_count(0)


def test_back_returns_to_the_same_place(page, address):
    page.goto(f"{address}/songs")
    link = page.locator(".music tbody tr").last.get_by_role("link").first
    link.scroll_into_view_if_needed()
    before = page.evaluate("scrollY")
    link.click()
    expect(page.locator(".which")).to_contain_text("Song, number")
    assert before > 0 and page.evaluate("scrollY") == 0
    page.go_back()
    expect(page.locator(".music")).to_be_visible()
    page.wait_for_function("y => Math.abs(scrollY - y) < 2", arg=before)


def test_where_you_were_is_hidden_until_asked_for(page, other_site):
    away = [r | {"conn_country": "BE"} for r in plays("there", 6, 12)]
    address = other_site(plays("a", 1, 28) + plays("a", 3, 28) + away)
    asked = []
    page.on("request", lambda request: asked.append(request.url))
    page.goto(address)
    button = page.get_by_role("button", name="Show countries")
    expect(button).to_be_visible()
    assert "Belgium" not in page.content() and not any("places" in url and "/api/" in url for url in asked)
    button.click()
    stay = page.locator(".stay")
    assert style(stay, "left") == pytest.approx(152 / 366 * 100, abs=0.1)  # 1 June is day 153 of 2024
    drawn, year = stay.locator("i").bounding_box()["width"], page.locator(".at-home").bounding_box()["width"]
    assert drawn / year == pytest.approx(12 / 366, abs=0.005)
    stay.click()
    expect(page.locator(".told")).to_contain_text("Belgium, 1 Jun to 12 Jun 2024: 12 days")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"
    page.get_by_role("button", name="Hide countries").click()
    expect(page.locator(".stay")).to_have_count(0)


def test_the_soundtrack(page, address):
    page.goto(address)
    covers = page.locator(".soundtrack a")
    expect(covers).to_have_count(6)  # the months with music
    expect(page.locator(".soundtrack b")).to_have_text(["2023", "2024"])
    april = page.locator('.soundtrack [data-tip^="April 2024"]')
    expect(april).to_have_attribute("data-tip", re.compile(", 100 plays$"))
    expect(april).not_to_have_class("weak")
    expect(page.locator('.soundtrack [data-tip^="January 2023"]')).not_to_have_class("weak")
    april.click()
    expect(page.locator("h1")).to_have_text("April 2024")


def test_months_with_the_same_song_are_joined_and_weak_ones_faded(page, other_site):
    page.goto(other_site([*plays("a", 1, 25), *plays("a", 2, 20), *plays("b", 3, 5), *plays("c", 5, 20)]))
    months = page.locator(".soundtrack")
    expect(months.locator(".run")).to_have_count(3)
    expect(months.locator(".run.joined")).to_have_count(1)
    expect(months.locator(".run.joined a")).to_have_count(2)
    expect(months.locator("a.weak")).to_have_count(1)
    expect(months.locator("a.weak")).to_have_attribute("data-tip", "March 2024: Song b by b, 5 plays")


def test_bars_match_their_scale(page, address):
    page.goto(address)
    page.wait_for_selector(".column")
    labels = page.locator(".area .gridlines b").all_inner_texts()
    assert labels[0] == "0" and len(labels) >= 3
    bars = page.locator(".columns .bar")
    shown = page.locator("figure:has(.columns) tbody td").all_text_contents()
    assert bars.count() == len(shown)
    area = page.locator(".columns").first.bounding_box()["height"]
    for i, value in enumerate(shown):
        height = bars.nth(i).bounding_box()["height"]
        # the table rounds to 0.1 hours
        assert height / area * float(labels[-1]) == pytest.approx(float(value), abs=0.06 + float(labels[-1]) / area)


@pytest.mark.parametrize(
    ("missing", "text"),
    [
        ({"songs": 9, "all_songs": True, "artists": 0}, "Covers and genres are missing, because"),
        ({"songs": 1, "all_songs": False, "artists": 4}, "1 song has no cover or genres yet. Start the website with"),
        ({"songs": 0, "all_songs": False, "artists": 4}, "4 artists have no picture or genres yet."),
        ({"songs": 0, "all_songs": False, "artists": 0}, None),
    ],
)
def test_missing_details_are_explained(page, address, missing, text):
    def answer(route):
        response = route.fetch()
        route.fulfill(response=response, json=response.json() | {"missing": missing})

    page.route("**/api/history", answer)
    for path in ("/", "/taste"):
        page.goto(f"{address}{path}")
        expect(page.locator("h1")).to_be_visible()
        expect(page.locator(".missing")).to_have_count(1 if text else 0)
        if text:
            expect(page.locator(".missing")).to_contain_text(text)
    page.goto(f"{address}/songs")
    expect(page.locator("h1")).to_have_text("Songs")
    expect(page.locator(".missing")).to_have_count(0)


def test_titles_are_only_text(page, address):
    page.goto(f"{address}/?period=2024")
    expect(page.locator(".wall b").first).to_have_text(TITLE)


def test_an_unknown_period_says_so(browser, address):
    page = browser.new_page()
    page.goto(f"{address}/?period=2024-99")
    expect(page.get_by_role("alert")).to_contain_text("2024-99")
    page.close()


def test_the_months_of_a_year_match_their_scale(page, varied):
    months = answer(page, varied, "overview", period="2024")["year"]["months"]
    page.goto(f"{varied}/?period=2024")
    chart = topic(page, "Through the year")
    expect(chart).to_be_visible()
    area, top = scale(chart)
    hours = {int(month["start"][5:7]): month["bar"]["hours"] for month in months}
    assert len({round(n, 2) for n in hours.values()}) > 2
    for number, column in enumerate(chart.locator(".column").all(), 1):
        bar = column.locator(".bar")
        drawn = bar.bounding_box()["height"] if bar.count() else 0
        assert drawn / area * top == pytest.approx(hours.get(number, 0), abs=top * 0.02)


def test_the_calendar_is_darker_for_more_music(page, varied):
    calendar = answer(page, varied, "overview", period="all")["calendar"]
    page.goto(varied)
    section = topic(page, "Every day")
    expect(section).to_be_visible()
    legend = [background(shade) for shade in section.locator(".shades .hour").all()]
    assert len(set(legend)) == 6
    days = [f"{sum(n > 0 for n in calendar['minutes'])}", f"{len(calendar['minutes']):,} days"]
    assert days[0] != days[1]
    expect(section.locator(".note")).to_contain_text(f"You had music on {days[0]} of {days[1]}.")
    rows = section.locator(".squares").evaluate_all(
        "all => all.map((e) => getComputedStyle(e.firstChild).gridRowStart)"
    )
    assert rows == ["1", "1", "7", "6", "6", "5"]  # the weekday of 1 January and 1 July of 2024, 2023 and 2022
    first = dt.date.fromisoformat(calendar["first"])
    seen = set()
    for n, minutes in list(enumerate(calendar["minutes"]))[:120]:
        date = first + dt.timedelta(days=n)
        expected = sum(minutes > step for step in calendar["steps"]) + 1 if minutes else 0
        seen.add(expected)
        assert background(section.locator(f'a[href$="={date}..{date}"]')) == legend[expected]
    assert len(seen) >= 3


def test_the_sentences_say_more_or_less(page, address):
    for period, other, word in (("2024", "2023", "more"), ("2023", "2024", "less")):
        found = answer(page, address, "compare", period=period, id=other)
        change = found["figures"][0]["change"]
        assert (change > 0) == (word == "more")
        share = f"{abs(round(change * 100))}% {word}"
        page.goto(f"{address}/compare?period={period}&id={other}")
        expect(page.locator(".lead")).to_have_text(f"{share} music in {period} than in {other}.")
        for row, figure in zip(page.locator(".versions tbody tr").all(), found["figures"], strict=True):
            written = row.locator("td").last.inner_text()
            if figure["change"] and round(figure["change"] * 100):
                assert written[0] == ("+" if figure["change"] > 0 else "\N{MINUS SIGN}")
        for amounts in page.locator(".list .amounts").all_inner_texts():
            here, there = re.findall(r"[\d.,]+", amounts)[:2]
            assert float(here.replace(",", "")) >= float(there.replace(",", ""))
    page.goto(f"{address}/?period=2024")
    comparison = answer(page, address, "overview", period="2024")["comparison"]
    assert comparison["change"] > 0
    expect(page.locator(".lead a")).to_contain_text(f"{round(comparison['change'] * 100)}% more than ")


def test_the_figures_of_a_period_have_their_own_names(page, address):
    numbers = answer(page, address, "overview", period="2024")["numbers"]
    assert len({numbers[name] for name in ("plays", "songs", "artists")}) == 3
    page.goto(f"{address}/?period=2024")
    for name in ("plays", "songs", "artists"):
        fact = page.locator(".facts div").filter(has=page.locator("dt").get_by_text(name, exact=True))
        expect(fact.locator("dd")).to_have_text(str(numbers[name]))


def test_pointing_at_a_column_says_what_it_is(page, address):
    page.goto(address)
    column = page.locator(".columns .column").first
    column.hover()  # scrolls to it, which hides the label
    page.wait_for_timeout(200)
    page.mouse.move(*(at + 1 for at in centre(column)))
    expect(page.locator("#tip")).to_be_visible()
    expect(page.locator("#tip")).to_have_text(column.get_attribute("data-tip"))
