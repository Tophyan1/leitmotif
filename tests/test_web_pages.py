"""The site in a real browser: every kind of period, on a computer and a phone, without any error."""

import datetime as dt
import json
import os
import re
import socket
import time
from contextlib import ExitStack, contextmanager
from itertools import pairwise
from pathlib import Path
from threading import Thread

import pytest
import requests
import uvicorn
from playwright.sync_api import Error, expect, sync_playwright

from leitmotif import eras, metadata
from leitmotif.demo import demo_library
from leitmotif.lookup import _PLAIN_LETTERS, plain
from leitmotif.paths import DATA_DIR
from leitmotif.playlists.registry import RegisteredPlaylist, era_source, save_registry
from leitmotif.web.app import create_app
from leitmotif.web.library import Library
from leitmotif.web.run import prepare

from .conftest import era, history_from, play, plays
from .fakes import FakeSpotify

pytestmark = pytest.mark.slow
SIZES = {"computer": {"width": 1280, "height": 900}, "phone": {"width": 390, "height": 800}}
ZONES = {"phone": "America/Los_Angeles"}  # days are in UTC, whatever the clock where you look at them says
TITLE = "<img src=x onerror=alert(1)>"


@contextmanager
def running(library):
    """Runs the site in a thread; gives its address."""
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    # Python's usual event loop on Windows never closes a connection that the browser resets just as the server
    # closes it, and warns about that during any later test. This one, which Linux always has, does close it.
    config = uvicorn.Config(
        create_app(library),
        host="127.0.0.1",
        port=port,
        log_level="warning",
        loop="asyncio:SelectorEventLoop",
        timeout_graceful_shutdown=2,  # as in `run.py`: a connection that stays open must not hang the tests
    )
    server = uvicorn.Server(config)
    thread = Thread(target=server.run)
    thread.start()
    try:
        while not server.started and thread.is_alive():
            time.sleep(0.05)
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join()


@pytest.fixture(scope="module")
def address(tmp_path_factory):
    folder = tmp_path_factory.mktemp("site")
    songs = [
        record
        for n in range(12)
        for year in (2023, 2024)
        for month in (1, 4, 9)
        for record in plays(f"s{n}", month, 5 + n, f"Artist {n % 4}", year)
    ]
    hostile = [play("2024-04-20T10:00:00Z", "x") | {"master_metadata_track_name": TITLE} for _ in range(100)]
    binge = [
        play(f"2024-04-{d}T1{h}:00:00Z", "binge", ms=300_000, artist="Binge") for d in (10, 11, 12) for h in range(5)
    ]
    file = folder / "eras.toml"
    eras.save_eras([era("Winter songs", "2023-01-01", "2023-06-01"), era("Autumn", "2023-06-01", "2024-02-01")], file)
    credits = {f"s{n}": f"Artist {n % 4}" for n in range(12)}
    known = {"uri": "spotify:artist:0", "name": "Artist 0"}
    many = [{"uri": f"spotify:artist:g{n}", "name": f"Guest {n}"} for n in range(5)]
    guests = {"s1": [known, *many[:1]], "s2": many}
    tracks = {
        f"spotify:track:{track}": {
            "duration_ms": 200_000,
            "album": {"release_date": "1999"},
            "artists": [{"uri": f"spotify:artist:{name[-1]}", "name": name}, *guests.get(track, [])],
        }
        for track, name in credits.items()
    }
    artists = {f"spotify:artist:{n}": {"name": f"Artist {n}", "genres": ["pop", f"genre {n}"]} for n in range(4)}
    (folder / "cache").mkdir()
    (folder / "cache" / "tracks.json").write_text(json.dumps(tracks), encoding="utf-8")
    (folder / "cache" / "artists.json").write_text(json.dumps(artists), encoding="utf-8")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("leitmotif.metadata.CACHE_DIR", folder / "cache")
        registry = folder / "playlists.toml"
        made = [("Winter songs", "w1", "era", era_source(file, "Winter songs")), ("Lost", "l1", "era", f"{file}#Lost")]
        save_registry([RegisteredPlaylist(*one) for one in [*made, ("Obsessions", "o1", "obsessions")]], registry)
        library = Library(history_from(folder, [*songs, *binge, *hostile]), {"detected": file}, registry)
        prepare(library)  # as the site does; the tests themselves have an empty cache
        with running(library) as found:
            yield found


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        try:
            found = playwright.chromium.launch()
        except Error as error:
            if os.environ.get("CI"):
                raise
            pytest.skip(f"No test browser; run `uv run playwright install chromium` ({error.message.splitlines()[0]})")
        yield found
        found.close()


@pytest.fixture(params=SIZES)
def page(request, browser):
    """A page that fails the test if anything in it goes wrong, also what the content security policy blocks."""
    opened = browser.new_page(viewport=SIZES[request.param], timezone_id=ZONES.get(request.param))
    opened.set_default_timeout(10_000)
    problems = []
    opened.on("pageerror", lambda error: problems.append(str(error)))
    opened.on(
        "console", lambda message: problems.append(message.text) if message.type in ("error", "warning") else None
    )
    yield opened
    opened.close()
    assert problems == []


def open_page(page, name):
    menu = page.get_by_role("button", name="Pages, now")
    if menu.is_visible():  # on a phone
        menu.click()
    page.locator("#pages").get_by_role("link", name=name).click()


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


def test_an_address_without_its_song(browser, address):
    page = browser.new_page()
    page.goto(f"{address}/song")
    expect(page.get_by_role("alert")).to_contain_text("The server could not answer")
    page.close()


@pytest.mark.parametrize("width", [360, 570, 730])
def test_the_period_menu_is_between_its_arrows(browser, address, width):
    page = browser.new_page(viewport={"width": width, "height": 740})
    page.goto(f"{address}/?period=2023")
    previous, menu, following, dates = (
        found.bounding_box()
        for found in (
            page.get_by_role("button", name="Previous period"),
            page.get_by_label("Period", exact=True),
            page.get_by_role("button", name="Next period"),
            page.get_by_role("button", name="Other dates"),
        )
    )
    assert abs(previous["y"] - menu["y"]) < 5 and abs(following["y"] - menu["y"]) < 5
    assert previous["x"] < menu["x"] < following["x"] and (dates["y"] > menu["y"] + 30 or dates["x"] > following["x"])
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


def open_an_artist(page):
    """From the faces in rows, which take up their own room."""
    inside = "e => e.getBoundingClientRect().bottom <= e.closest('section').getBoundingClientRect().bottom + 1"
    faces = page.locator(".faces.grid")
    assert faces.evaluate(inside) and faces.locator("li").last.evaluate(inside), "the artists cover what is below them"
    link = faces.get_by_role("link").first
    name = link.inner_text()
    link.click(timeout=5000)
    expect(page.locator("h1")).to_have_text(name)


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


LONG = "Donaudampfschifffahrtsgesellschaftskapitaen Orchestra"


@pytest.fixture(scope="module")
def crowded(tmp_path_factory):
    """A site with much to fit in: eight years that begin in November, many eras with short gaps, songs that came back,
    obsessions from the first week on, and an artist with a very long word."""
    folder = tmp_path_factory.mktemp("crowded")
    months = [(year, month) for year in range(2018, 2027) for month in range(1, 13)][10:-2]
    records = [
        record
        for n, (year, month) in enumerate(months)
        for song in range(3)
        for record in plays(f"s{n // 4}x{song}", month, 20, LONG if song == 1 else f"Artist {n % 7}", year)
    ]
    records += [play(f"2018-11-0{d}T2{h}:00:00Z", "first", artist="Artist 0") for d in range(1, 6) for h in range(3)]
    records += [play(f"2024-04-0{d}T1{h}:30:00Z", "most", artist="Artist 1") for d in range(1, 7) for h in range(10)]
    records += [r for n in range(12) for r in plays(f"back{n}", 1 + n % 6, 5, f"Guest {n}", 2021)]
    records += [r for n in range(12) for r in plays(f"back{n}", 3 + n % 6, 9, f"Guest {n}", 2022 + n % 4)]
    start = dt.date(2018, 11, 1)
    starts = [start + dt.timedelta(days=n * 220) for n in range(13)]
    file, life = folder / "eras.toml", folder / "life.toml"
    gap, short = dt.timedelta(days=9), dt.timedelta(days=30)
    eras.save_eras(
        [eras.Era(f"A long name for era {n}", one, one + dt.timedelta(days=220) - gap) for n, one in enumerate(starts)],
        file,
    )
    eras.save_eras([eras.Era(f"Month {n}", start + n * short, start + (n + 1) * short) for n in range(12)], life)
    names = {r["master_metadata_track_name"][5:]: r["master_metadata_album_artist_name"] for r in records}
    uris = {name: f"spotify:artist:{n}" for n, name in enumerate(sorted(set(names.values())))}
    known = {"duration_ms": 200_000, "album": {"release_date": "1999"}}
    tracks = {
        f"spotify:track:{song}": known | {"artists": [{"uri": uris[name], "name": name}]}
        for song, name in names.items()
    }
    artists = {uri: {"name": name, "genres": [f"genre of {name}"]} for name, uri in uris.items()}
    (folder / "cache").mkdir()
    (folder / "cache" / "tracks.json").write_text(json.dumps(tracks), encoding="utf-8")
    (folder / "cache" / "artists.json").write_text(json.dumps(artists), encoding="utf-8")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("leitmotif.metadata.CACHE_DIR", folder / "cache")
        library = Library(history_from(folder, records), {"detected": file, "life": life}, folder / "playlists.toml")
        prepare(library)
    with running(library) as found:
        yield found


@pytest.mark.parametrize("width", [390, 570, 960, 1280, 1700])
def test_nothing_covers_anything_else(browser, crowded, width):
    """Also in windows between a phone's and a computer's, such as half a screen."""
    check = (Path(__file__).parent / "layout.js").read_text(encoding="utf-8")
    opened = browser.new_page(viewport={"width": width, "height": 900})
    pages = [
        "/",
        "/?period=2024",
        "/?period=2024-04",
        "/?period=era:detected:2019-06-09",
        "/?period=2024-04-03..2024-04-03",
    ]
    pages += [
        "/timeline",
        "/eras",
        "/songs",
        "/artists",
        "/habits",
        "/taste",
        "/taste?period=2024",
        "/compare?period=2024",
    ]
    pages += ["/records", "/playlists", "/film", "/guess", "/song?id=s12x1", f"/artist?id={LONG}"]
    problems = []
    for address in pages:
        for view in ("table", "grid") if address in ("/songs", "/artists") else ("",):
            opened.set_viewport_size({"width": width, "height": 900})
            opened.goto(crowded + address)
            expect(opened.locator("main > *").first).to_be_visible()
            if view:
                opened.get_by_role("button", name=view, exact=False).click()
            height = opened.evaluate("document.documentElement.scrollHeight")
            opened.set_viewport_size({"width": width, "height": min(height, 15_000)})
            opened.evaluate("new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))")
            problems += [f"{address} {view}: {problem}" for problem in opened.evaluate(check)]
    opened.close()
    assert not problems, "\n".join([f"{len(problems)} problems", *problems[:20]])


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


@pytest.fixture
def other_site(tmp_path):
    """Runs the site in a thread with these records, on the 26th of February."""

    def start(records):
        library = Library(history_from(tmp_path, records), {}, tmp_path / "playlists.toml")
        return sites.enter_context(running(library))

    with ExitStack() as sites, pytest.MonkeyPatch.context() as patch:
        patch.setattr("leitmotif.web.overview.today", lambda: dt.date(2026, 2, 26))
        yield start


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
    page.locator(".stay").click()
    expect(page.locator(".told")).to_contain_text("Belgium, 1 Jun to 12 Jun 2024: 12 days")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"
    page.get_by_role("button", name="Hide countries").click()
    expect(page.locator(".stay")).to_have_count(0)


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
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"
    page.get_by_role("button", name="Play again").click()
    expect(page.get_by_text("Round 1 of 3")).to_be_visible()


def test_too_little_to_guess(page, other_site):
    page.goto(f"{other_site(plays('a', 1, 25))}/guess")
    expect(page.get_by_text("Your history is too short for this game")).to_be_visible()


def test_pressing_two_eras(page, address):
    page.goto(f"{address}/eras")
    square = page.locator(".matrix button").first
    square.click()
    expect(square).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".alike h3")).to_have_text(square.get_attribute("aria-label"))
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"


def test_comebacks_and_this_week(page, other_site):
    records = [r for year in (2022, 2023, 2024) for r in plays("always", 2, 28, "A", year)]
    returned = plays("back", 1, 12, "B", 2022) + plays("back", 6, 6, "B", 2023) + plays("more", 1, 12, "C", 2022)
    returned += [r | {"reason_start": "trackdone"} for r in plays("more", 4, 9, "C", 2023)]
    address = other_site(records + returned)
    page.goto(address)
    weeks = page.locator(".week-years li")
    expect(weeks).to_have_text([re.compile("2022Song always"), re.compile("2023"), re.compile("2024")])
    page.goto(f"{address}/taste")
    rows = page.locator("li.comeback b")
    expect(rows).to_have_text(["Song back", "Song more"])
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


def test_a_chosen_button_stays_readable_under_the_pointer(page, address):
    page.goto(f"{address}/timeline")
    button = page.locator(".switch button").last
    button.click()  # the pointer stays on it
    expect(button).to_have_attribute("aria-pressed", "true")
    assert button.evaluate("e => getComputedStyle(e).backgroundColor") == "rgb(255, 255, 255)"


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


def test_the_menu(page, address):
    page.goto(f"{address}/songs?period=2024")
    pages, button = page.locator("#pages"), page.get_by_role("button", name="Pages, now Songs")
    if page.viewport_size["width"] > 900:
        expect(button).to_be_hidden()
    else:
        expect(pages).to_be_hidden()
        button.click()
        expect(pages).to_be_visible()
        page.keyboard.press("Escape")
        expect(pages).to_be_hidden()
        button.click()
    pages.get_by_role("link", name="Taste").click()
    expect(page.locator("h1")).to_have_text("Taste")
    expect(page).to_have_url(f"{address}/taste?period=2024")
    if page.viewport_size["width"] < 900:
        expect(pages).to_be_hidden()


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


@pytest.mark.parametrize("path", ["timeline", "songs", "artists", "habits", "taste", "compare", "records"])
def test_the_title_and_period_share_a_line(browser, address, path):
    page = browser.new_page(viewport=SIZES["computer"])
    page.goto(f"{address}/{path}?period=2024")
    title, period = page.locator("h1").bounding_box(), page.get_by_label("Period", exact=True).bounding_box()
    page.close()
    assert title["x"] < period["x"] and abs(title["y"] + title["height"] / 2 - period["y"] - period["height"] / 2) < 3


def test_eras_show_how_intense_they_were(page, address):
    page.goto(f"{address}/eras")
    cards = page.locator(".cards li")
    expect(cards.first).to_contain_text(re.compile(r"hours?, [\d.]+ hours? a week"))
    widths = [bar.evaluate("e => parseFloat(e.style.width)") for bar in page.locator(".intensity").all()]
    assert len(widths) == cards.count() and max(widths) == 100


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


def test_the_playlists(page, address):
    page.goto(f"{address}/playlists?period=2024")
    expect(page.locator("h2")).to_have_text(["Across all eras", "Detected eras", "Not made yet"])
    expect(page.locator(".cards li", has_text="Lost")).to_contain_text("Has a problem")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"
    page.get_by_role("link", name="Winter songs").click()
    expect(page.locator("h1")).to_have_text("Winter songs")
    expect(page.get_by_role("link", name="Open in Spotify")).to_have_attribute("href", re.compile("/playlist/w1$"))
    expect(page.locator(".music tbody tr").first).to_contain_text("Song s")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"
    page.get_by_role("link", name="About this era").click()
    expect(page.locator("h1")).to_have_text("Winter songs")
    page.get_by_role("link", name="See its playlist").click()
    expect(page).to_have_url(re.compile("/playlist\\?id=w1"))
    page.goto(f"{address}/playlist?id=l1")
    expect(page.get_by_role("status").first).to_contain_text("Lost")


def test_checking_the_playlists(page, address, monkeypatch):
    account = FakeSpotify({"w1": [("spotify:track:other", "Not mine", "Somebody")]})  # and o1 was deleted
    monkeypatch.setattr("leitmotif.playlists.changing.spotify_client", account.client)
    page.goto(f"{address}/playlists")
    button = page.get_by_role("button", name="Check all against Spotify")
    button.click()
    expect(page.locator(".cards li", has_text="Winter songs")).to_contain_text("1 to remove")
    expect(page.locator(".cards li", has_text="Obsessions")).to_contain_text("No longer on Spotify")
    expect(button).to_be_enabled()
    page.get_by_role("link", name="Winter songs").click()
    expect(page.locator("h2").first).to_have_text("What an update would change")
    expect(page.locator(".change-lists div", has_text="Removed (1)")).to_contain_text("Not mine")
    expect(page.get_by_role("status")).to_contain_text("Checked on")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"


def test_updating_and_making_a_playlist(page, address, monkeypatch):
    account = FakeSpotify({"w1": [("spotify:track:other", "Not mine", "Somebody")], "o1": []}, ignore_private=True)
    monkeypatch.setattr("leitmotif.playlists.changing.spotify_client", account.client)
    page.goto(f"{address}/playlist?id=w1")
    page.get_by_role("button", name="Check").click()
    page.get_by_role("button", name="Update").click()
    page.keyboard.press("Enter")  # the question has the focus, not its answer
    page.get_by_role("button", name="Cancel").click()
    expect(page.get_by_role("button", name="Update")).to_be_focused()
    assert account.writes == []
    page.get_by_role("button", name="Update").click()
    expect(page.locator(".confirmed [role=group]")).to_contain_text("remove 1 song on Spotify?")
    page.get_by_role("button", name="Yes, update").click()
    expect(page.get_by_role("status")).to_contain_text("up to date now")
    assert account.writes == [("replace", "w1", 12)]

    page.goto(f"{address}/playlists")
    page.locator("section", has_text="Not made yet").get_by_role("link").first.click()
    expect(page.locator(".which")).to_contain_text("Not made yet")
    page.get_by_role("button", name="Make playlist").click()
    expect(page.locator(".confirmed [role=group]")).to_contain_text("Everybody will be able to see it")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"
    page.get_by_role("button", name="Yes, make it").click()
    expect(page).to_have_url(re.compile("/playlist\\?id=new0"))
    expect(page.locator(".public")).to_contain_text("Make private")
    expect(page.get_by_role("status")).to_contain_text("up to date")
    assert len(account.created) == 1


def test_dealing_new_songs(page, tmp_path, monkeypatch):
    account = FakeSpotify(ignore_private=True)
    monkeypatch.setattr("leitmotif.playlists.changing.spotify_client", account.client)
    old = [
        r | {"ts": r["ts"].replace("T10", f"T{n % 24:02}")}
        for n in range(60)
        for r in plays(f"s{n}", 3, 5, f"A{n}", 2022)
    ]
    eras.save_eras([era("Now", "2024-01-01", "2024-02-01")], tmp_path / "eras.toml")
    history = history_from(tmp_path, [*old, *plays("now", 1, 25)])
    library = Library(history, {"detected": tmp_path / "eras.toml"}, tmp_path / "registry.toml")
    with running(library) as address:
        page.goto(f"{address}/playlists")
        expect(page.locator("h2")).to_have_text(["Found in a year", "Not made yet"])
        expect(page.locator(".cards li", has_text="Found in 2022")).to_contain_text("Not made yet")
        page.get_by_role("link", name="The ones that got away").click()
        expect(page.get_by_role("button", name="Deal 50 new songs")).to_have_count(0)  # there is one to make first
        page.get_by_role("button", name="Make playlist").click()
        page.get_by_role("button", name="Yes, make it").click()
        rows = page.locator(".music tbody tr")
        expect(page.get_by_role("status")).to_contain_text("up to date")
        expect(rows).to_have_count(50)
        before = account.uris("new0")
        page.get_by_role("button", name="Deal 50 new songs").click()
        expect(rows).to_have_count(10)
        expect(page.get_by_role("status")).to_contain_text("check again")
        assert account.uris("new0") == before
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"
        page.get_by_role("button", name="Check", exact=True).click()
        page.get_by_role("button", name="Update").click()
        page.get_by_role("button", name="Yes, update").click()
        expect(page.get_by_role("status")).to_contain_text("up to date now")
        assert len(account.uris("new0")) == 10 and not set(account.uris("new0")) & set(before)


def test_a_playlist_made_but_not_registered_is_not_called_unmade(browser, address, monkeypatch):
    def in_use(*args):
        raise PermissionError("in use")

    monkeypatch.setattr("leitmotif.playlists.changing.spotify_client", FakeSpotify(ignore_private=True).client)
    monkeypatch.setattr("leitmotif.playlists.refresh.save_registry", in_use)
    page = browser.new_page()
    page.goto(f"{address}/playlists")
    page.locator("section", has_text="Not made yet").get_by_role("link").first.click()
    page.get_by_role("button", name="Make playlist").click()
    page.get_by_role("button", name="Yes, make it").click()
    alert = page.get_by_role("alert")
    expect(alert).to_contain_text("Making the playlist stopped partway.")
    expect(alert).to_contain_text("https://open.spotify.com/playlist/new0")
    expect(alert).not_to_contain_text("wasn't made")
    page.close()


def test_an_update_that_cannot_be_saved_says_that_nothing_changed(browser, address, monkeypatch):
    def in_use(*args):
        raise PermissionError("in use")

    account = FakeSpotify({"w1": [("spotify:track:other", "Not mine", "Somebody")]})
    monkeypatch.setattr("leitmotif.playlists.changing.spotify_client", account.client)
    page = browser.new_page()
    page.goto(f"{address}/playlist?id=w1")
    page.get_by_role("button", name="Check").click()
    page.get_by_role("button", name="Update").click()
    monkeypatch.setattr("leitmotif.playlists.changing.save_check", in_use)
    page.get_by_role("button", name="Yes, update").click()
    alert = page.get_by_role("alert")
    expect(alert).to_contain_text("The update didn't work.")
    expect(alert).to_contain_text("nothing was changed on Spotify")
    expect(page.get_by_role("button", name="Update")).to_be_enabled()  # the check still holds
    assert account.writes == []
    page.close()


def test_titles_are_only_text(page, address):
    page.goto(f"{address}/?period=2024")
    expect(page.locator(".wall b").first).to_have_text(TITLE)


def test_an_unknown_period_says_so(browser, address):
    page = browser.new_page()
    page.goto(f"{address}/?period=2024-99")
    expect(page.get_by_role("alert")).to_contain_text("2024-99")
    page.close()


def answer(page, address, what, **query):
    """What the server says, to compare the page with."""
    return page.request.get(f"{address}/api/{what}", params=query).json()


def topic(page, title):
    return page.locator("section").filter(has=page.get_by_role("heading", name=title, exact=True))


def background(element):
    return element.evaluate("e => getComputedStyle(e).backgroundColor")


def scale(chart):
    """The height of the chart's area in pixels, and the value at its top. 0 is at the bottom."""
    lines = [(line.bounding_box()["y"], line.inner_text()) for line in chart.locator(".gridlines span").all()]
    lines.sort()
    assert lines[-1][1].startswith("0")
    return chart.locator(".area").bounding_box()["height"], float(lines[0][1].rstrip("%h ").replace(",", ""))


def centre(element):
    box = element.bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


@pytest.fixture
def varied(other_site):
    """Three years in which every quarter differs in devices, shuffle, skips, session lengths and new songs."""
    records = []
    for year in (2022, 2023, 2024):
        for quarter in range(4):
            for i in range(140):
                shuffle = i % 2 == 1
                skip = (shuffle and i < 30 + 14 * quarter) or i % 12 == 0
                found = 2022 + (i % 7 % (year - 2021))
                ms = 10_000 if skip else 200_000 * (1 + i % 5 * (year - 2021))
                at = f"{year}-{quarter * 3 + 1:02}-{1 + i % 28:02}T{9 + 3 * (i // 28) + year - 2022:02}:50:00Z"
                record = play(
                    at, f"{found} {i % 5}", ms, reason_end="fwdbtn" if skip else "trackdone", artist=f"A{i % 5}"
                )
                platform = "windows" if i < 20 * (quarter + 1) else "android" if i < 110 else "sonos"
                how = "clickrow" if i % 4 == 0 else "trackdone"
                records.append(record | {"platform": platform, "shuffle": shuffle, "reason_start": how})
    return other_site(records)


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


def drawn_points(path):
    return [(float(x), float(y)) for x, y in re.findall(r"[ML]([\d.]+) ([\d.]+)", path.get_attribute("d"))]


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
    first = dt.date.fromisoformat(calendar["first"])
    seen = set()
    for n, minutes in list(enumerate(calendar["minutes"]))[:120]:
        date = first + dt.timedelta(days=n)
        expected = sum(minutes > step for step in calendar["steps"]) + 1 if minutes else 0
        seen.add(expected)
        assert background(section.locator(f'a[href$="={date}..{date}"]')) == legend[expected]
    assert len(seen) >= 3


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


@pytest.fixture
def obsessed(other_site, tmp_path):
    """A site with one playlist, `o1`, which should have the songs `a` and `b`; `b2` is another release of `b`."""
    save_registry([RegisteredPlaylist("Obsessions", "o1", "obsessions")], tmp_path / "playlists.toml")
    second = [record | {"master_metadata_track_name": "Song b"} for record in plays("b2", 5, 3, "B")]
    return other_site([r for name in "ab" for month in (1, 2) for r in plays(name, month, 28, name.upper())] + second)


def test_every_list_of_a_check(page, obsessed, monkeypatch):
    account = FakeSpotify({"o1": [("spotify:track:b2", "Song b", "B"), ("spotify:track:x", "Not mine", "Somebody")]})
    monkeypatch.setattr("leitmotif.playlists.changing.spotify_client", account.client)
    page.goto(f"{obsessed}/playlist?id=o1")
    page.get_by_role("button", name="Check").click()
    lists = page.locator(".change-lists > div")
    expect(lists).to_have_count(3)
    expect(lists.nth(0)).to_have_text(re.compile(r"^Added \(1\)\s*Song a\s*A$"))
    expect(lists.nth(1)).to_have_text(re.compile(r"^Removed \(1\)\s*Not mine\s*Somebody$"))
    expect(lists.nth(2)).to_have_text(re.compile(r"^Replaced by another release \(1\)\s*Song b\s*B$"))
    expect(lists.nth(2).get_by_role("link", name="Song b")).to_have_attribute("href", re.compile(r"id=b(&|$)"))
    page.get_by_role("button", name="Update").click()
    expect(page.locator(".confirmed [role=group]")).to_contain_text("Add 1, remove 1 and replace 1 song on Spotify?")
    assert account.writes == []


def test_an_update_that_stops_partway_asks_for_a_new_check(browser, obsessed, monkeypatch):
    account = FakeSpotify({"o1": [("spotify:track:x", "Not mine", "Somebody")]})
    monkeypatch.setattr("leitmotif.playlists.changing.spotify_client", account.client)
    page = browser.new_page()  # the browser logs the failed request, which `page` doesn't allow
    page.goto(f"{obsessed}/playlist?id=o1")
    page.get_by_role("button", name="Check").click()
    page.get_by_role("button", name="Update").click()
    account.fail(requests.ConnectionError("offline"), "PUT .*/items")
    page.get_by_role("button", name="Yes, update").click()
    alert = page.get_by_role("alert")
    expect(alert).to_contain_text("The update didn't work.")
    expect(alert).to_contain_text("Songs may be missing from the playlist now")
    expect(page.locator(".changes [role=status]")).to_contain_text("so check again")
    expect(page.get_by_role("button", name="Update")).to_have_count(0)
    expect(page.locator(".change-lists")).to_have_count(0)
    account.recover()
    page.get_by_role("button", name="Check").click()
    expect(page.get_by_role("button", name="Update")).to_be_visible()
    expect(alert).to_have_count(0)
    page.close()


def test_the_demo(page, monkeypatch):
    """Every page has something to show and says it is a demo; Spotify isn't asked, and `data/` stays as it is."""
    monkeypatch.setattr(
        "leitmotif.playlists.changing.spotify_client", lambda *a, **k: pytest.fail("The demo used the login")
    )
    monkeypatch.setattr("leitmotif.web.library.saved_picture", lambda url, file, size: file)  # all drawn already
    before = {file: file.stat().st_mtime_ns for file in DATA_DIR.rglob("*")}
    usual = metadata.cache_folder()
    with demo_library() as library, running(library) as address:
        made = metadata.cache_folder()
        assert made != usual
        for path in ["/", "/timeline", "/eras", "/songs", "/artists", "/habits", "/taste", "/compare?period=2024"]:
            page.goto(address + path)
            expect(page.get_by_text("Demo: an invented listener")).to_be_visible()
            expect(page.locator("main section").first).to_be_visible()
            page.wait_for_load_state("networkidle")
        song = library.music["spotify_track_uri"].mode()[0].removeprefix("spotify:track:")
        page.goto(f"{address}/song?id={song}")
        expect(page.locator("main section").first).to_be_visible()
        expect(page.get_by_role("link", name="Open in Spotify")).to_have_count(0)  # it isn't there
        answer = requests.post(f"{address}/api/check?id=demo0", headers={"Origin": address}, timeout=30)
        assert (answer.status_code, "This is a demo" in answer.json()["detail"]) == (503, True)
        possible = next(
            one.entry
            for one in library.playlists.possible()
            if not one.made and library.playlists.built(one.entry).uris
        )
        version = library.playlists.built(possible).version
        query = {"id": possible.id, "version": version}
        answer = requests.post(f"{address}/api/make", params=query, headers={"Origin": address}, timeout=30)
        assert (answer.status_code, "This is a demo" in answer.json()["detail"]) == (503, True)
    assert not made.exists()
    assert metadata.cache_folder() == usual
    assert {file: file.stat().st_mtime_ns for file in DATA_DIR.rglob("*")} == before
