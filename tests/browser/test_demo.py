"""The demo, with its invented listener."""

import pytest
import requests
from playwright.sync_api import expect

from leitmotif import metadata
from leitmotif.demo import demo_library
from leitmotif.paths import DATA_DIR

from .site import PAGES, running

pytestmark = pytest.mark.slow


def test_the_demo(page, monkeypatch):
    """Every page has something to show and says it is a demo; Spotify isn't asked, and `data/` stays as it is."""
    monkeypatch.setattr(
        "leitmotif.playlists.changing.spotify_client", lambda *a, **k: pytest.fail("The demo used the login")
    )
    monkeypatch.setattr("leitmotif.web.pictures.saved_picture", lambda url, file, size: file)  # all drawn already
    before = {file: file.stat().st_mtime_ns for file in DATA_DIR.rglob("*")}
    usual = metadata.cache_folder()
    with demo_library() as library, running(library) as address:
        made = metadata.cache_folder()
        assert made != usual
        for path in [path if path != "/compare" else "/compare?period=2024" for path in PAGES]:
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
