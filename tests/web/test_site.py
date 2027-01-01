"""The site itself: its files and pictures, who can read it, and the command that starts it."""

import json
import socket
from pathlib import Path
from threading import Event

import pytest
import requests

from leitmotif.client import NoSpotifyApp
from leitmotif.web import __main__ as command
from leitmotif.web import app, run
from leitmotif.web.library import Library

from ..conftest import history_from, play, plays
from ..test_pictures import Web, jpeg
from .site import overview, site

ALBUM, ARTIST = "a" * 22, "b" * 22


def test_other_websites_cannot_read_it(client):
    assert client.get("/api/history", headers={"Host": "evil.example"}).status_code == 400
    assert client.get("/api/history", headers={"Host": "localhost:8750"}).status_code == 200
    assert "access-control-allow-origin" not in client.get("/api/history", headers={"Origin": "http://x"}).headers
    assert client.post("/api/history", headers={"Origin": "http://127.0.0.1:8750"}).status_code == 405


def test_the_page_only_uses_its_own_files(client):
    page = client.get("/")
    rules = [rule.split() for rule in page.headers["content-security-policy"].split(";")]
    assert page.status_code == 200 and ["default-src", "'none'"] in rules
    assert [rule for rule in rules if rule[0].startswith("script-src")] == [["script-src", "'self'"]]
    assert "http" not in page.text.replace("http-equiv", "")
    for file, kind in {"style.css": "css", "js/app.js": "javascript", "vendor/htm-preact.js": "javascript"}.items():
        assert client.get(f"/static/{file}").headers["content-type"].startswith(f"text/{kind}")
    assert client.get("/static/../app.py").status_code == 404


@pytest.fixture
def pictured(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    cache.mkdir()
    artist = {"name": "A", "uri": f"spotify:artist:{ARTIST}"}
    images = [{"url": "cover", "width": 640}]
    track = {"duration_ms": 200_000, "album": {"id": ALBUM, "images": images}, "artists": [artist]}
    (cache / "tracks.json").write_text(json.dumps({"spotify:track:a": track}), encoding="utf-8")
    known = {artist["uri"]: {"name": "A", "images": [{"url": "face", "width": 320}]}}
    (cache / "artists.json").write_text(json.dumps(known), encoding="utf-8")
    web = Web({"cover": jpeg(640, 640)})
    monkeypatch.setattr("leitmotif.pictures.requests.Session", web)
    return site(history_from(tmp_path, plays("a", 1, 28, "A") + plays("b", 2, 28, "B"))), web


def test_covers_are_downloaded_when_first_shown(pictured):
    client, web = pictured
    page = overview(client, "2024")
    assert [song["cover"] for song in page["songs"]] == [f"/covers/{ALBUM}", None]
    assert [artist["picture"] for artist in page["artists"]] == [f"/pictures/{ARTIST}", None]
    assert web.asked == []
    for _ in range(2):
        cover = client.get(f"/covers/{ALBUM}")
        assert (cover.status_code, cover.headers["content-type"]) == (200, "image/webp")
    assert web.asked == ["cover"]


def test_a_picture_that_is_not_there(pictured):
    client, _ = pictured
    assert client.get(f"/pictures/{ARTIST}").status_code == 404  # Spotify no longer has it
    assert client.get("/covers/..%2Ftracks.json").status_code == 404
    assert client.get("/covers/unknown").status_code == 404


def no_app():
    raise NoSpotifyApp("SPOTIFY_CLIENT_ID is missing")


@pytest.fixture
def free_port(monkeypatch):
    """The command finds every port free, whatever runs on this computer; asking takes 2 seconds on Windows."""
    monkeypatch.setattr(command, "in_use", lambda port: False)


def test_the_command(free_port, history, monkeypatch, capsys):
    ran = []
    monkeypatch.setattr(command, "history_files", lambda: ["file"])
    monkeypatch.setattr(command, "load_history", lambda: history)
    monkeypatch.setattr(command, "Library", lambda history: Library(history, {}))
    monkeypatch.setattr(command.uvicorn, "run", lambda app, **options: ran.append(options))
    monkeypatch.setattr(run, "spotify_client", no_app)
    command.main(["--no-browser", "--update", "--port", "8751"])
    assert (ran[0]["host"], ran[0]["port"]) == ("127.0.0.1", 8751)
    printed = capsys.readouterr().out
    assert "http://127.0.0.1:8751/" in printed and "SPOTIFY_CLIENT_ID is missing" in printed


def test_the_command_when_the_port_is_in_use(monkeypatch):
    monkeypatch.setattr(command, "history_files", list)  # so it stops there if it doesn't notice
    with socket.create_server(("127.0.0.1", 0)) as other:
        port = other.getsockname()[1]
        with pytest.raises(SystemExit, match=f"Port {port} is in use: is the site running already"):
            command.main(["--no-browser", "--port", str(port)])


def test_the_command_without_an_export_or_music(free_port, tmp_path, monkeypatch):
    monkeypatch.setattr(command, "history_files", list)
    with pytest.raises(SystemExit, match="No history files"):
        command.main(["--no-browser", "--port", "8751"])
    podcasts = history_from(tmp_path, [play("2024-01-01T10:00:00Z", episode="e")])
    monkeypatch.setattr(command, "history_files", lambda: ["file"])
    monkeypatch.setattr(command, "load_history", lambda: podcasts)
    with pytest.raises(SystemExit, match="no music"):
        command.main(["--no-browser", "--port", "8751"])


def test_a_site_from_a_notebook(history, monkeypatch):
    opened = []
    monkeypatch.setattr(run.webbrowser, "open", opened.append)
    monkeypatch.setattr(run, "spotify_client", no_app)
    monkeypatch.setattr(run, "in_use", lambda port: True)  # so it takes a free one
    try:
        first = run.open_site(history)
        assert requests.get(f"{first}api/history", timeout=10).json()["last"] == "2024-02-28"
        second = run.open_site(history)
        assert opened == [first, second] and len(run._running) == 1
    finally:
        run.close_site()
    with pytest.raises(requests.ConnectionError):
        requests.get(second, timeout=10)


def test_a_closed_site_stops_calculating(history, monkeypatch):
    started, calculated = Event(), []

    def slow(library, period):
        [(_, closing, _)] = run._running
        started.set()
        assert closing.wait(10)
        calculated.append("timeline")

    monkeypatch.setattr(run.webbrowser, "open", lambda address: None)
    monkeypatch.setattr(run, "spotify_client", no_app)
    monkeypatch.setattr(run, "in_use", lambda port: True)
    monkeypatch.setattr(run, "timeline_of", slow)
    monkeypatch.setattr(run, "eras_page", lambda library, period: calculated.append("eras"))
    try:
        run.open_site(history)
        [(_, _, threads)] = run._running
        assert started.wait(10)
    finally:
        run.close_site()
    assert calculated == ["timeline"]  # finished, but nothing after it
    assert not any(thread.is_alive() for thread in threads)


def test_what_was_not_fetched_from_spotify_yet(tmp_path, history):
    def missing():
        return site(history).get("/api/history").json()["missing"]

    def save(kind, details):
        (tmp_path / "cache").mkdir(exist_ok=True)
        (tmp_path / "cache" / f"{kind}.json").write_text(json.dumps(details), encoding="utf-8")

    song = {"name": "Song", "duration_ms": 200_000, "artists": [{"uri": "spotify:artist:A", "name": "A"}]}
    assert missing() == {"songs": 3, "all_songs": True, "artists": 0}
    unplayed = song | {"artists": [{"uri": "spotify:artist:B", "name": "B"}]}
    save("tracks", {"spotify:track:a": song, "spotify:track:unplayed": unplayed})
    assert missing() == {"songs": 2, "all_songs": False, "artists": 1}
    save("tracks", {"spotify:track:a": song, "spotify:track:b": None, "spotify:track:stray": None})  # not on Spotify
    save("artists", {"spotify:artist:A": None})
    assert missing() == {"songs": 0, "all_songs": False, "artists": 0}


def test_no_script_has_very_long_lines():
    """No formatter wraps the templates in them, and a change in a long line is hard to review."""
    scripts = list((Path(app.__file__).parent / "static" / "js").glob("*.js"))
    lines = [(file.name, n, line) for file in scripts for n, line in enumerate(file.read_text("utf-8").split("\n"), 1)]
    assert len(scripts) > 20 and [(name, n) for name, n, line in lines if len(line) > 200] == []
