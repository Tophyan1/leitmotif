"""The Playlists pages."""

import re

import pytest
import requests
from playwright.sync_api import expect

from leitmotif import eras
from leitmotif.playlists.registry import RegisteredPlaylist, save_registry
from leitmotif.web.library import Library

from ..conftest import era, history_from, plays
from ..fakes import FakeSpotify
from .site import running

pytestmark = pytest.mark.slow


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


def test_songs_that_cannot_be_played_are_left_out(page, other_site, monkeypatch):
    account = FakeSpotify(ignore_private=True)
    account.unavailable = {"spotify:track:s1x0"}
    monkeypatch.setattr("leitmotif.playlists.changing.spotify_client", account.client)
    eras_found = [era(f"E{n}", f"2024-0{n}-01", f"2024-0{n + 1}-01") for n in range(1, 6)]
    records = [r for n in range(1, 6) for song in range(11) for r in plays(f"s{n}x{song}", n, 25 - song)]
    page.goto(f"{other_site(records, eras_found)}/playlists")
    page.get_by_role("link", name="My life in 50 songs").click()
    table, gone = page.locator(".music tbody"), page.locator("p.note", has_text="Left out")
    expect(table).to_contain_text("Song s1x0")
    expect(page.get_by_role("button", name="Make playlist")).to_have_count(0)
    page.get_by_role("button", name="Check songs").click()
    expect(gone).to_have_text("Left out, as Spotify can't play it in your country: Song s1x0 by s1x0.")
    expect(table.locator("tr")).to_have_count(50)
    expect(table).not_to_contain_text("Song s1x0")
    assert account.writes == []
    page.get_by_role("button", name="Make playlist").click()
    page.get_by_role("button", name="Yes, make it").click()
    expect(page.get_by_role("status")).to_contain_text("up to date")
    account.unavailable = {"spotify:track:s2x0"}
    page.get_by_role("button", name="Check", exact=True).click()
    expect(page.locator(".change-lists")).to_contain_text("Added (2)")
    expect(gone).to_contain_text("Song s2x0")  # the list on the page follows the check
    expect(table).to_contain_text("Song s1x0")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the page scrolls sideways"
