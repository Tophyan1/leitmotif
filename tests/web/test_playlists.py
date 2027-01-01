"""The Playlists pages: what they show, and checking, updating and making playlists."""

import datetime as dt
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event

import pytest
import requests
from fastapi.testclient import TestClient

from leitmotif import eras
from leitmotif.client import NoLogin, NoSpotifyApp, RateLimited
from leitmotif.era_ranking import era_ranking
from leitmotif.playlists import changing
from leitmotif.playlists.kinds import KINDS, Kind
from leitmotif.playlists.refresh import playlist_tracks_for
from leitmotif.playlists.registry import (
    RegisteredPlaylist,
    current_entry,
    era_source,
    load_registry,
    save_registry,
)
from leitmotif.scoring import play_weights
from leitmotif.web import run
from leitmotif.web.app import create_app
from leitmotif.web.library import Library

from ..conftest import era
from ..fakes import FakeSpotify
from .site import SITE, get, overview


@pytest.fixture
def playlists(tmp_path, history):
    """A site with playlists: an era's, one across all eras, one whose era is gone and one of an unknown kind."""
    file, registry = tmp_path / "eras.toml", tmp_path / "registry.toml"
    eras.save_eras([era("Era 1 · One", "2023-01-01", "2023-03-01"), era("Two", "2024-01-01", "2024-02-11")], file)
    save_registry(
        [
            RegisteredPlaylist("Gone", "p3", "era", f"{file}#Gone", dt.date(2020, 1, 1), dt.date(2020, 2, 1)),
            RegisteredPlaylist("Two", "p2", "era", era_source(file, "Two"), dt.date(2024, 1, 1), dt.date(2024, 2, 11)),
            RegisteredPlaylist("First", "p1", "era", era_source(file, "Era 1 · One")),
            RegisteredPlaylist("Obsessions", "p4", "obsessions"),
            RegisteredPlaylist("Strange", "p5", "strange"),
            RegisteredPlaylist("Lost", "p6", "evergreens", str(tmp_path / "nothing.toml")),
        ],
        registry,
    )
    return TestClient(create_app(Library(history, {"detected": file}, registry)), base_url="http://127.0.0.1:8750")


def test_the_playlists(playlists):
    sets = {one["label"]: one["playlists"] for one in get(playlists, "playlists")["sets"]}
    assert list(sets) == ["Across all eras", "Detected eras", "Not made yet"]
    assert [p["name"] for p in sets["Detected eras"]] == ["Gone", "First", "Two"]  # by date
    gone, first, two = sets["Detected eras"]
    assert (first["era"], first["first"], first["last"]) == ("era:detected:2023-01-01", "2023-01-01", "2023-02-28")
    assert first["problem"] is None and first["song_count"] == 1 and two["song_count"] == 1
    assert "Gone" in gone["problem"] and gone["era"] is None and gone["song_count"] == 0
    obsessions, strange, lost = sets["Across all eras"]
    assert obsessions["problem"] is None and obsessions["era"] is None
    assert "strange" in strange["problem"] and "nothing.toml, is missing" in lost["problem"]


def test_a_playlist_and_its_era(playlists):
    page = get(playlists, "playlist", id="p2")
    assert [(song["name"], song["plays"]) for song in page["songs"]] == [("Song b", 84)]
    assert overview(playlists, "era:detected:2024-01-01")["era"]["playlist"] == {"id": "p2", "song_count": 1}
    assert get(playlists, "playlist", id="p3")["songs"] == []
    assert playlists.get("/api/playlist", params={"id": "unknown"}).status_code == 404


def test_a_playlist_follows_its_changed_era(playlists, tmp_path):
    assert get(playlists, "playlist", id="p2")["songs"]
    file = tmp_path / "eras.toml"
    eras.save_eras([era("Two", "2023-01-01", "2023-02-01")], file)
    os.utime(file, ns=(1, 1))
    assert [song["name"] for song in get(playlists, "playlist", id="p2")["songs"]] == ["Song a"]


def test_a_new_kind_of_playlist_only_needs_its_line(playlists, tmp_path, monkeypatch):
    """Offered, described, made again after its eras change, and with the songs its ranking gives."""

    def first_era(entry, history, weights):
        return era_ranking(history, eras.load_eras(entry.eras_file)[0], 1)

    monkeypatch.setitem(KINDS, "opening", Kind(first_era, "From {source}.", uses_eras=True, name="Opening"))
    offered = {one["name"]: one for one in get(playlists, "playlists")["sets"][-1]["playlists"]}["Opening"]
    assert offered["id"] == "new:opening" and offered["about"].endswith("eras.toml.") and not offered["made"]
    assert [song["name"] for song in get(playlists, "playlist", id="new:opening")["songs"]] == ["Song a"]
    file = tmp_path / "eras.toml"
    eras.save_eras([era("Two", "2024-01-01", "2024-02-11")], file)
    os.utime(file, ns=(1, 1))
    assert [song["name"] for song in get(playlists, "playlist", id="new:opening")["songs"]] == ["Song b"]


def test_a_site_without_playlists(client):
    sets = get(client, "playlists")["sets"]
    assert [one["label"] for one in sets] == ["Not made yet"] and not any(p["made"] for p in sets[0]["playlists"])
    assert overview(client, "era:detected:2024-01-01")["era"]["playlist"] is None


def test_playlists_have_the_songs_a_refresh_gives_them(playlists, history, tmp_path):
    for entry in load_registry(tmp_path / "registry.toml"):
        if entry.id in ("p1", "p2", "p4"):
            expected = playlist_tracks_for(current_entry(entry), history, play_weights(history))
            assert [song["uri"] for song in get(playlists, "playlist", id=entry.id)["songs"]] == expected


SONG_A, SONG_B = ("spotify:track:a", "Song a", "A"), ("spotify:track:b", "Song b", "B")


OTHER = ("spotify:track:other", "Not in the history", "Somebody")


@pytest.fixture
def account(monkeypatch):
    found = FakeSpotify({"p1": [SONG_A], "p2": [OTHER, SONG_A], "p4": []}, ignore_private=True)
    monkeypatch.setattr("leitmotif.playlists.changing.spotify_client", found.client)
    return found


def check(client, playlist, headers=SITE):
    return client.post("/api/check", params={"id": playlist}, headers=headers)


def test_checking_a_playlist(playlists, account):
    assert get(playlists, "playlist", id="p2")["playlist"]["check"] is None
    found = check(playlists, "p2").json()
    assert [song["name"] for song in found["added"]] == ["Song b"]
    assert [(song["name"], song["plays"]) for song in found["removed"]] == [("Not in the history", 0), ("Song a", 84)]
    assert (found["replaced"], found["reordered"], found["outdated"], found["gone"]) == ([], False, False, False)
    assert get(playlists, "playlist", id="p2")["playlist"]["check"] == found  # kept
    same = check(playlists, "p1").json()
    assert (same["added"], same["removed"], same["reordered"]) == ([], [], False)
    cards = {p["name"]: p["check"] for one in get(playlists, "playlists")["sets"] for p in one["playlists"]}
    assert cards["Two"] == found and cards["First"] == same and cards["Gone"] is None


def test_a_check_is_kept_after_a_restart_until_the_songs_change(playlists, account, history, tmp_path):
    found = check(playlists, "p2").json()
    file = tmp_path / "eras.toml"
    again = TestClient(create_app(Library(history, {"detected": file}, tmp_path / "registry.toml")), headers=SITE)
    again.base_url = "http://127.0.0.1:8750"
    assert get(again, "playlist", id="p2")["playlist"]["check"] == found
    eras.save_eras([era("Two", "2023-01-01", "2023-02-01")], file)
    os.utime(file, ns=(1, 1))
    assert get(again, "playlist", id="p2")["playlist"]["check"] == found | {"outdated": True}


def test_a_playlist_deleted_on_spotify(playlists, account):
    account.listed.remove("p2")
    assert check(playlists, "p2").json()["gone"]
    assert get(playlists, "playlist", id="p2")["songs"]


@pytest.mark.parametrize(
    ("problem", "said"),
    [
        (NoLogin(), "logged in"),
        (NoSpotifyApp("No app"), "No app"),
        (RateLimited(3600), "limit"),
        (requests.ConnectionError(), "internet"),
    ],
)
def test_a_check_that_cannot_ask_spotify(playlists, account, problem, said):
    account.fail(problem)
    answer = check(playlists, "p2")
    assert answer.status_code == 503 and said in answer.json()["detail"]
    assert get(playlists, "playlist", id="p2")["playlist"]["check"] is None


def test_what_cannot_be_checked(playlists, account):
    assert check(playlists, "p3").status_code == 409
    assert check(playlists, "unknown").status_code == 404


@pytest.mark.parametrize("origin", [None, "null", "http://evil.example", "http://127.0.0.1:9999"])
def test_only_the_site_itself_can_start_a_check(playlists, account, origin):
    assert check(playlists, "p2", {"Origin": origin} if origin else {}).status_code == 403
    assert get(playlists, "playlist", id="p2")["playlist"]["check"] is None


def update(client, playlist, checked):
    return client.post("/api/update", params={"id": playlist, "checked": checked}, headers=SITE)


def test_updating_does_what_the_check_showed(playlists, account):
    found = check(playlists, "p2").json()
    done = update(playlists, "p2", found["checked"])
    assert done.status_code == 200 and account.uris("p2") == ["spotify:track:b"]
    assert (done.json()["added"], done.json()["removed"], done.json()["outdated"]) == ([], [], False)
    assert get(playlists, "playlist", id="p2")["playlist"]["check"] == done.json()
    assert check(playlists, "p2").json()["added"] == []
    account.writes.clear()
    assert update(playlists, "p2", found["checked"]).status_code == 409  # pressed twice
    assert update(playlists, "p2", done.json()["checked"]).status_code == 409  # nothing to do
    assert account.writes == []


def test_nothing_is_updated_without_a_check(playlists, account):
    assert update(playlists, "p2", "2024-01-01").status_code == 409
    assert update(playlists, "unknown", "2024-01-01").status_code == 404
    assert account.writes == []


@pytest.mark.parametrize("change", ["added", "deleted", "eras"])
def test_nothing_is_updated_if_something_changed_since_the_check(playlists, account, tmp_path, change):
    found = check(playlists, "p2").json()
    if change == "added":
        account.playlists["p2"].append(SONG_B)
    elif change == "deleted":
        account.listed.remove("p2")
    else:
        file = tmp_path / "eras.toml"
        eras.save_eras([era("Two", "2023-01-01", "2023-02-01")], file)
        os.utime(file, ns=(1, 1))
    assert update(playlists, "p2", found["checked"]).status_code == 409
    assert account.writes == []
    assert get(playlists, "playlist", id="p2")["playlist"]["check"]["outdated"]


def test_an_update_that_cannot_start_keeps_the_check(playlists, account):
    found = check(playlists, "p2").json()
    account.fail(RateLimited(3600))
    assert update(playlists, "p2", found["checked"]).status_code == 503
    account.recover()
    assert update(playlists, "p2", found["checked"]).status_code == 200


def test_an_update_that_stops_partway_needs_a_new_check(playlists, account):
    found = check(playlists, "p2").json()
    account.fail(requests.ConnectionError("offline"), "PUT .*/items")
    answer = update(playlists, "p2", found["checked"])
    assert answer.status_code == 502 and "may be missing" in answer.json()["detail"]
    assert "internet" in answer.json()["detail"] and "offline" not in answer.json()["detail"]
    account.recover()
    assert update(playlists, "p2", found["checked"]).status_code == 409
    assert update(playlists, "p2", check(playlists, "p2").json()["checked"]).status_code == 200


def test_an_update_follows_a_renamed_era(playlists, account, tmp_path):
    file = tmp_path / "eras.toml"
    eras.save_eras([era("Renamed", "2024-01-01", "2024-02-11")], file)
    os.utime(file, ns=(1, 1))
    before = load_registry(tmp_path / "registry.toml")
    assert update(playlists, "p2", check(playlists, "p2").json()["checked"]).status_code == 200
    renamed = era_source(file, "Renamed")
    expected = [replace(one, source=renamed) if one.id == "p2" else one for one in before]
    assert load_registry(tmp_path / "registry.toml") == expected != before  # the others stay as they were


def unsaveable(monkeypatch, name, works=0):
    """Saving with this function of `playlists.changing` fails from now on, after it worked so many times."""
    save, calls = getattr(changing, name), []

    def in_use(*args):
        calls.append(args)
        if len(calls) > works:
            raise PermissionError("in use")
        save(*args)

    monkeypatch.setattr(changing, name, in_use)


@pytest.mark.parametrize("function, file", [("save_registry", "registry.toml"), ("save_check", "playlist-checks.json")])
def test_nothing_is_updated_if_it_cannot_be_saved_first(playlists, account, tmp_path, monkeypatch, function, file):
    eras.save_eras([era("Renamed", "2024-01-01", "2024-02-11")], tmp_path / "eras.toml")  # the registry follows
    os.utime(tmp_path / "eras.toml", ns=(1, 1))
    found = check(playlists, "p2").json()
    with monkeypatch.context() as patch:
        unsaveable(patch, function)
        answer = update(playlists, "p2", found["checked"])
    said = answer.json()["detail"]
    assert answer.status_code == 503 and said.startswith(f"{file} couldn't be saved, so nothing was changed on Spotify")
    assert account.writes == [] and get(playlists, "playlist", id="p2")["playlist"]["check"] == found
    assert update(playlists, "p2", found["checked"]).status_code == 200


def test_an_update_that_worked_says_so_even_if_that_cannot_be_saved(playlists, account, monkeypatch):
    found = check(playlists, "p2").json()
    unsaveable(monkeypatch, "save_check", works=1)
    done = update(playlists, "p2", found["checked"])
    assert done.status_code == 200 and account.uris("p2") == ["spotify:track:b"]
    assert (done.json()["added"], done.json()["outdated"]) == ([], False)
    assert get(playlists, "playlist", id="p2")["playlist"]["check"]["outdated"]  # the one from before


def test_a_check_that_cannot_be_saved(playlists, account, monkeypatch):
    found = check(playlists, "p2").json()
    unsaveable(monkeypatch, "save_check")
    answer = check(playlists, "p2")
    assert answer.status_code == 503 and "playlist-checks.json couldn't be saved" in answer.json()["detail"]
    account.playlists["p2"].append(SONG_B)
    answer = update(playlists, "p2", found["checked"])
    assert answer.status_code == 409 and "nothing was updated" in answer.json()["detail"]
    assert account.writes == []


NEW_ERA = "new:era:detected:2024-01-01"


def make(client, playlist, version=None):
    version = version or get(client, "playlist", id=playlist)["version"]
    return client.post("/api/make", params={"id": playlist, "version": version}, headers=SITE)


def test_making_a_playlist(client, account, tmp_path):
    page = get(client, "playlist", id=NEW_ERA)
    assert (page["playlist"]["name"], page["playlist"]["made"]) == ("Two", False)
    new = make(client, NEW_ERA).json()["id"]
    assert account.writes[0] == ("create", "Two", page["playlist"]["about"])
    assert account.uris(new) == [song["uri"] for song in page["songs"]]
    made = get(client, "playlist", id=new)["playlist"]
    assert made["made"] and made["check"]["public"] and not made["check"]["outdated"]
    assert get(client, "playlist", id=NEW_ERA)["playlist"]["id"] == new  # the old address still works
    assert overview(client, "era:detected:2024-01-01")["era"]["playlist"]["id"] == new
    assert make(client, NEW_ERA).status_code == 409 and len(account.created) == 1  # pressed twice
    account.private.add(new)
    assert not check(client, new).json()["public"]


def test_two_requests_at_once_make_one_playlist(client, account, monkeypatch, tmp_path):
    version = get(client, "playlist", id=NEW_ERA)["version"]
    first_is_writing, second_is_writing = Event(), Event()
    create = account.current_user_playlist_create

    def slow(*args, **kwargs):
        if first_is_writing.is_set():
            second_is_writing.set()
        first_is_writing.set()
        second_is_writing.wait(0.5)  # in vain if the second request waits for the first, as it should
        return create(*args, **kwargs)

    monkeypatch.setattr(account, "current_user_playlist_create", slow)
    with ThreadPoolExecutor(1) as other:
        first = other.submit(make, client, NEW_ERA, version)
        assert first_is_writing.wait(10)
        second = make(client, NEW_ERA, version)
    assert (first.result().status_code, second.status_code) == (200, 409)
    assert len(account.created) == 1 and len(load_registry(tmp_path / "playlists.toml")) == 1


def test_a_new_playlist_that_cannot_be_registered_is_named(client, account, monkeypatch):
    def in_use(*args):
        raise PermissionError("in use")

    monkeypatch.setattr("leitmotif.playlists.refresh.save_registry", in_use)
    answer = make(client, NEW_ERA)
    said = answer.json()["detail"]
    assert answer.status_code == 502 and "https://open.spotify.com/playlist/new0" in said
    assert "isn't registered" in said and "second playlist" in said and said.endswith("in use")
    assert account.listed[-1] == "new0"  # not deleted


def test_a_new_playlist_whose_check_cannot_be_saved_is_made(client, account, monkeypatch):
    unsaveable(monkeypatch, "save_check")
    answer = make(client, NEW_ERA)
    assert answer.status_code == 200 and account.listed[-1] == answer.json()["id"]
    page = get(client, "playlist", id=NEW_ERA)["playlist"]
    assert page["made"] and page["check"] is None
    assert make(client, NEW_ERA).status_code == 409 and len(account.created) == 1


def test_only_playlists_that_are_not_made_are_offered(playlists):
    sets = {one["label"]: [p["id"] for p in one["playlists"]] for one in get(playlists, "playlists")["sets"]}
    assert "new:obsessions" not in sets["Not made yet"] and NEW_ERA not in sets["Not made yet"]
    assert all(one.startswith("new:") for one in sets["Not made yet"])


def test_no_playlist_is_made_with_other_songs_than_shown(client, account):
    assert make(client, NEW_ERA, "other").status_code == 409
    assert make(client, "new:unknown", "x").status_code == 404
    assert account.writes == []


def test_making_a_playlist_that_stops_partway(client, account):
    account.fail(requests.ConnectionError("offline"), "POST .*/items")
    answer = make(client, NEW_ERA)
    assert answer.status_code == 502 and "deleted again; try again" in answer.json()["detail"]
    assert account.created and not any(one.startswith("new") for one in account.listed)
    account.recover()
    assert make(client, NEW_ERA).status_code == 200


@pytest.mark.parametrize("what", ["update?id=p2&checked=x", "make?id=new:obsessions&version=x"])
def test_only_the_site_itself_can_change_playlists(playlists, account, what):
    assert playlists.post(f"/api/{what}", headers={"Origin": "http://evil.example"}).status_code == 403


def test_a_file_that_cannot_be_read_is_named(tmp_path, history):
    """The site goes on once it is corrected, and the file is never overwritten."""
    eras_file, registry = tmp_path / "eras.toml", tmp_path / "playlists.toml"
    eras.save_eras([era("Winter", "2023-01-01", "2023-03-01")], eras_file)
    library = Library(history, {"detected": eras_file}, registry)
    client = TestClient(create_app(library), base_url="http://127.0.0.1:8750")
    headers = {"Origin": "http://127.0.0.1:8750"}

    registry.write_text("[[playlist]\n", encoding="utf-8")
    run.prepare(library)  # goes on without it
    asked = [client.get("/api/playlists"), client.get("/api/playlist", params={"id": "x"})]
    asked.append(client.post("/api/check", params={"id": "x"}, headers=headers))
    asked.append(client.post("/api/make", params={"id": "new:obsessions", "version": "x"}, headers=headers))
    for answer in asked:
        assert answer.status_code == 503
        assert answer.json()["detail"].startswith("playlists.toml can't be read: ")
    assert registry.read_text(encoding="utf-8") == "[[playlist]\n"
    get(client, "overview", period="era:detected:2023-01-01")  # only its link to a playlist is left out
    registry.unlink()
    get(client, "playlists")

    good = eras_file.read_text(encoding="utf-8")
    eras_file.write_text(good.replace("start", "begin"), encoding="utf-8")
    answer = client.get("/api/history")
    assert (answer.status_code, "eras.toml can't be read: 'start' is missing" in answer.text) == (503, True)
    eras_file.write_text(good, encoding="utf-8")
    get(client, "history")
