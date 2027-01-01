"""Take the pictures in `docs/images/` again, after the website has changed.

    uv run playwright install chromium     # once
    uv run python scripts/docs_screenshots.py

They show the invented listener of `leitmotif.demo`, the same as `uv run leitmotif --demo`.
"""

import socket
import time
from collections.abc import Iterator
from contextlib import contextmanager
from threading import Thread

import uvicorn
from playwright.sync_api import Page, sync_playwright

from leitmotif.demo import LAST, demo_library
from leitmotif.paths import REPO_ROOT
from leitmotif.web import overview
from leitmotif.web.app import create_app
from leitmotif.web.library import Library
from leitmotif.web.run import prepare

IMAGES = REPO_ROOT / "docs" / "images"
SIZE = (1280, 800)


@contextmanager
def running(library: Library) -> Iterator[str]:
    """Runs the site in a thread; gives its address."""
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(library), host="127.0.0.1", port=port, log_level="warning", timeout_graceful_shutdown=2
        )
    )
    thread = Thread(target=server.run)
    thread.start()
    try:
        while not server.started and thread.is_alive():
            time.sleep(0.05)
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join()


def take(page: Page, name: str, address: str, heading: str | None = None) -> None:
    """A picture of the window at `address`, from the section with `heading` on if there is one."""
    page.goto(address)
    page.locator("main section").first.wait_for()
    if heading:
        section = page.locator("section", has=page.get_by_role("heading", name=heading, exact=True)).last
        section.evaluate(
            "(e, strip) => scrollTo(0, scrollY + e.getBoundingClientRect().top - strip)",
            page.locator(".strip").evaluate("e => e.offsetHeight"),
        )
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(500)  # the colour of the page fades in
    page.screenshot(path=IMAGES / f"{name}.png")


def main() -> None:
    setattr(overview, "today", lambda: LAST)  # noqa: B010
    IMAGES.mkdir(parents=True, exist_ok=True)
    with demo_library() as library:
        prepare(library)
        print(f"{len(library.music):,} plays")
        with running(library) as address, sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(viewport={"width": SIZE[0], "height": SIZE[1]})
            take(page, "overview", f"{address}/")
            take(page, "timeline", f"{address}/timeline")
            take(page, "eras", f"{address}/eras")
            take(page, "habits", f"{address}/habits", "Through the week")
            browser.close()


if __name__ == "__main__":
    main()
