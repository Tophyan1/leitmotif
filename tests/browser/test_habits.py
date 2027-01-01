"""The Habits page, and the charts of shares."""

import re

import pytest
from playwright.sync_api import expect

from .site import answer, background, centre, drawn_points, scale, topic

pytestmark = pytest.mark.slow


def test_habits(page, address):
    page.goto(f"{address}/habits?period=2024")
    expect(page.locator("h1")).to_have_text("Habits")
    for title in ("Through the week", "Hours of the day, year by year", "Devices", "How songs start", "Skips"):
        expect(page.get_by_role("heading", name=title, exact=True)).to_be_visible()
    assert page.locator(".topic .swatch").first.bounding_box()["width"] == 12
    for swatch in page.locator(".topic .swatch").all():  # in its line, before the name
        assert swatch.evaluate("e => getComputedStyle(e).position") == "static"
    assert page.locator(".stacked .part").first.bounding_box()["height"] > 100
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"
    expect(page.locator(".lines path")).to_have_count(1)
    expect(page.locator(".lines .end")).to_have_text(re.compile(r"^(< )?\d+%$"))
    page.get_by_label("Compare shuffle on and off").check()
    expect(page.locator(".lines path")).to_have_count(2)
    expect(page.locator(".lines .end")).to_have_count(0)
    expect(page.locator(".lines .column").first).to_have_attribute(
        "data-tip", re.compile(r"shuffle on too few plays \(0\)")
    )
    page.locator(".stacked").first.locator(".column").first.click()  # a quarter: stays here
    expect(page).to_have_url(f"{address}/habits?period=2023-01-01..2023-03-31")
    expect(page.get_by_label("Period", exact=True)).to_have_value("2023-01-01..2023-03-31")
    page.locator(".longest a").first.click()
    expect(page.locator("h1")).to_contain_text("2023")
    expect(page.get_by_role("heading", name="The day, song by song")).to_be_visible()


@pytest.mark.parametrize("path", ["habits", "taste"])
def test_the_chosen_period_is_marked_and_nothing_fades(page, address, path):
    page.goto(f"{address}/{path}?period=2024")
    marks = page.locator(".marked")
    expect(marks.first).to_be_visible()
    for area in page.locator(".area:has(.marked):has(button)").all():
        mark, places = area.locator(".marked").bounding_box(), []
        for column in area.locator(".column").all():
            box = column.bounding_box()
            assert column.evaluate("e => getComputedStyle(e).opacity") == "1"
            if mark["x"] - 1 <= box["x"] and box["x"] + box["width"] <= mark["x"] + mark["width"] + 1:
                places.append(column.get_attribute("data-tip"))
        assert places and all("2024" in tip for tip in places)
    page.goto(f"{address}/{path}")
    page.wait_for_selector(".area")
    expect(marks).to_have_count(0)  # everything is chosen


def test_the_week_says_what_its_colours_mean(page, address):
    page.goto(address)
    page.wait_for_selector(".week")
    most = max(int(cell) for cell in page.locator("figure:has(.week) tbody td").all_text_contents())
    expect(page.locator(".chart .shades")).to_contain_text(re.compile(rf"None\s*{most} plays"))
    expect(page.locator(".chart .busiest")).to_have_text(re.compile(r"Busiest: \w+day, \d\d:00–\d\d:00"))


@pytest.mark.parametrize(
    "path, title, key", [("habits", "Devices", "devices"), ("habits", "How songs start", "starts")]
)
def test_stacked_columns_show_their_shares(page, varied, path, title, key):
    trend = answer(page, varied, path, period="all")[key]
    page.goto(f"{varied}/{path}")
    chart = topic(page, title)
    expect(chart).to_be_visible()
    area, top = scale(chart)
    assert top == 100
    shown = [i for i, share in enumerate(trend["now"]) if share]
    assert len(shown) >= 2
    legend = {
        entry.locator("dt").inner_text(): background(entry.locator(".swatch"))
        for entry in chart.locator(".figures > div").all()
    }
    assert list(legend) == [trend["names"][i] for i in shown] and len(set(legend.values())) == len(shown)
    columns = chart.locator(".column").all()
    assert len(columns) == len(trend["parts"]) == 12
    for column, part in zip(columns, trend["parts"], strict=True):
        there = [i for i in shown if part["values"][i]]
        parts = column.locator(".part").all()
        for i, drawn in zip(there, parts, strict=True):
            assert drawn.bounding_box()["height"] / area == pytest.approx(part["values"][i], abs=0.02)
            assert background(drawn) == legend[trend["names"][i]]


def test_lines_show_their_shares(page, varied):
    skips = answer(page, varied, "habits", period="all")["skips"]
    page.goto(f"{varied}/habits")
    chart = topic(page, "Skips")
    expect(chart.locator("path")).to_have_count(1)

    def check(path, i):
        _, top = scale(chart)
        expected = [(n + 0.5, 100 - part["values"][i] * 100 / top * 100) for n, part in enumerate(skips["parts"])]
        for point, right in zip(drawn_points(path), expected, strict=True):
            assert point == pytest.approx(right, abs=0.01)

    check(chart.locator("path"), 0)
    end = chart.locator(".end").bounding_box()
    chart.get_by_label("Compare shuffle on and off").check()
    expect(chart.locator("path")).to_have_count(2)
    assert end["height"] > 0
    for i, name in ((1, "Shuffle on"), (2, "Shuffle off")):
        path = chart.locator("path").nth(i - 1)
        check(path, i)
        swatch = chart.locator(".figures > div", has_text=name).locator(".swatch")
        assert path.evaluate("e => getComputedStyle(e).stroke") == background(swatch)


def test_session_lengths_match_their_scale(page, varied):
    years = answer(page, varied, "habits", period="all")["sessions"]["years"]
    assert len({year["long"] for year in years}) == 3
    page.goto(f"{varied}/habits")
    chart = topic(page, "Listening sessions")
    expect(chart).to_be_visible()
    labels = chart.locator(".gridlines b").all_inner_texts()
    assert labels[0] == "0"
    top = float(labels[-1].split()[0]) * (60 if labels[-1].endswith("h") else 1)
    area = chart.locator(".area").bounding_box()
    for column, year in zip(chart.locator(".column").all(), years, strict=True):
        reach, dot = column.locator(".reach").bounding_box(), centre(column.locator(".typical"))
        floor = area["y"] + area["height"]
        assert (floor - reach["y"]) / area["height"] * top == pytest.approx(year["long"], abs=1.5)
        assert (floor - dot[1]) / area["height"] * top == pytest.approx(year["typical"], abs=1.5)


def test_the_hours_are_darker_for_more_plays(page, varied):
    page.goto(f"{varied}/habits")
    found = answer(page, varied, "habits", period="all")
    week = page.locator("section", has=page.get_by_role("heading", name="Through the week"))
    expect(week.locator(".shades")).to_be_visible()
    legend = [background(shade) for shade in week.locator(".shades .hour").all()]
    assert len(set(legend)) == 6
    plays_there = [n for day in found["week"] for n in day]
    cells = week.locator(".week .hour").all()
    assert len(cells) == len(plays_there)
    for cell, n in zip(cells, plays_there, strict=True):
        assert re.search(rf": {n} plays?$", cell.get_attribute("data-tip"))
        assert float(cell.evaluate("e => e.style.getPropertyValue('--share')").rstrip("%")) == pytest.approx(
            n / max(plays_there) * 100
        )
    assert background(cells[plays_there.index(0)]) == legend[0]
    assert background(cells[plays_there.index(max(plays_there))]) == legend[-1]
