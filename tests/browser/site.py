"""Running the site, and reading what the browser shows."""

import re
import socket
import time
from contextlib import contextmanager
from threading import Thread

import uvicorn
from playwright.sync_api import expect

from leitmotif.web.app import PAGES as EVERY_PAGE
from leitmotif.web.app import create_app

PAGES = [path for path in EVERY_PAGE if path not in ("/song", "/artist", "/playlist")]  # those need an ID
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


def open_page(page, name):
    menu = page.get_by_role("button", name="Pages, now")
    if menu.is_visible():  # on a phone
        menu.click()
    page.locator("#pages").get_by_role("link", name=name).click()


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


def open_an_artist(page):
    """From the faces in rows, which take up their own room."""
    inside = "e => e.getBoundingClientRect().bottom <= e.closest('section').getBoundingClientRect().bottom + 1"
    faces = page.locator(".faces.grid")
    assert faces.evaluate(inside) and faces.locator("li").last.evaluate(inside), "the artists cover what is below them"
    link = faces.get_by_role("link").first
    name = link.inner_text()
    link.click(timeout=5000)
    expect(page.locator("h1")).to_have_text(name)


def drawn_points(path):
    return [(float(x), float(y)) for x, y in re.findall(r"[ML]([\d.]+) ([\d.]+)", path.get_attribute("d"))]


def style(element, name):
    """A style of the element itself, as a number: "left: 41.5%" → 41.5."""
    return float(element.evaluate("(e, name) => e.style.getPropertyValue(name)", name).rstrip("%"))
