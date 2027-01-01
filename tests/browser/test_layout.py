"""How the pages are laid out at any width, and the menus."""

import datetime as dt
import json
from pathlib import Path

import pytest
from playwright.sync_api import expect

from leitmotif import eras
from leitmotif.web.library import Library
from leitmotif.web.run import prepare

from ..conftest import history_from, play, plays
from .site import PAGES, SIZES, running

pytestmark = pytest.mark.slow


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
    days = ["/?period=2024", "/?period=2024-04", "/?period=era:detected:2019-06-09", "/?period=2024-04-03..2024-04-03"]
    songs = ["/song?id=s12x1", f"/artist?id={LONG}"]
    pages = [*PAGES, *days, "/taste?period=2024", "/compare?period=2024", *songs]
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


def test_a_chosen_button_stays_readable_under_the_pointer(page, address):
    page.goto(f"{address}/timeline")
    button = page.locator(".switch button").last
    button.click()  # the pointer stays on it
    expect(button).to_have_attribute("aria-pressed", "true")
    assert button.evaluate("e => getComputedStyle(e).backgroundColor") == "rgb(255, 255, 255)"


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


@pytest.mark.parametrize("path", ["timeline", "songs", "artists", "habits", "taste", "compare", "records"])
def test_the_title_and_period_share_a_line(browser, address, path):
    page = browser.new_page(viewport=SIZES["computer"])
    page.goto(f"{address}/{path}?period=2024")
    title, period = page.locator("h1").bounding_box(), page.get_by_label("Period", exact=True).bounding_box()
    page.close()
    assert title["x"] < period["x"] and abs(title["y"] + title["height"] / 2 - period["y"] - period["height"] / 2) < 3
