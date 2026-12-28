import base64
import io
import json

import pytest
import requests
from PIL import Image

from leitmotif import pictures
from leitmotif.client import RateLimited
from leitmotif.pictures import artist_pictures, artist_uris

from .conftest import history_from, plays


def jpeg(width=320, height=320):
    out = io.BytesIO()
    Image.new("RGB", (width, height), "red").save(out, "JPEG")
    return out.getvalue()


class Web:
    """Stands in for `requests.Session`: address → content, or an error to raise."""

    def __init__(self, files):
        self.files, self.asked = files, []

    def __call__(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def get(self, url, timeout):
        self.asked.append(url)
        content = self.files.get(url)
        if isinstance(content, Exception):
            raise content
        response = requests.Response()
        response.status_code = 404 if content is None else 200
        response._content = content
        return response


class Artists:
    """Spotify's artist lookup; every artist has pictures 640, 320 and 160 pixels wide."""

    def __init__(self, error=None):
        self.error, self.asked = error, []

    def artists(self, uris):
        if self.error:
            raise self.error
        self.asked += uris
        return {
            "artists": [
                {"name": uri, "images": [{"url": f"{uri}/{size}", "width": size} for size in (640, 320, 160)]}
                for uri in uris
            ]
        }


@pytest.fixture
def setup(tmp_path, monkeypatch):
    """A history of artists A (6 plays) and B (5), their tracks in the cache, and a stand-in for the web."""
    cache = tmp_path / "cache"
    cache.mkdir()
    credits = {"a": [("A", "a1")], "b": [("Guest", "g"), ("b", "b1")]}
    tracks = {
        f"spotify:track:{track}": {"artists": [{"name": n, "uri": f"spotify:artist:{uri}"} for n, uri in artists]}
        for track, artists in credits.items()
    }
    (cache / "tracks.json").write_text(json.dumps(tracks), encoding="utf-8")

    def _setup(files):
        web = Web(files)
        monkeypatch.setattr(pictures.requests, "Session", web)
        return history_from(tmp_path, [*plays("a", 1, 6, "A"), *plays("b", 2, 5, "B"), *plays("c", 3, 5, "C")]), web

    return _setup


A, B = "spotify:artist:a1/160", "spotify:artist:b1/160"


def test_pictures_are_small_and_downloaded_once(setup):
    history, web = setup({A: jpeg(), B: jpeg(400, 200)})
    sp = Artists()
    found = artist_pictures(sp, history)
    assert list(found) == ["A", "B"]  # C's track isn't in the cache
    kind, content = found["B"].split(",")
    assert kind == "data:image/webp;base64"
    with Image.open(io.BytesIO(base64.b64decode(content))) as image:
        assert (image.format, image.size) == ("WEBP", (160, 80))
    assert artist_pictures(sp, history) == found
    assert web.asked == [A, B] and len(sp.asked) == 2


@pytest.mark.parametrize("broken", [None, b"not a picture"])
def test_a_missing_or_broken_picture_is_left_out(setup, broken):
    history, _ = setup({A: broken, B: jpeg()})
    assert list(artist_pictures(Artists(), history)) == ["B"]


def test_without_connection_it_goes_on_with_what_it_has(setup, capsys):
    history, web = setup({A: jpeg(), B: requests.ConnectionError("offline")})
    assert list(artist_pictures(Artists(), history)) == ["A"]
    assert "going on without: offline" in capsys.readouterr().out
    assert web.asked == [A, B]


def test_without_requests_left_there_are_no_pictures(setup, capsys):
    history, web = setup({})
    assert artist_pictures(Artists(RateLimited(3600)), history) == {}
    assert "request limit" in capsys.readouterr().out and web.asked == []


def test_the_artist_you_played_most_wins_a_shared_name(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    tracks = {f"spotify:track:{t}": {"artists": [{"name": "Same", "uri": uri}]} for t, uri in (("x", "1"), ("y", "2"))}
    (cache / "tracks.json").write_text(json.dumps(tracks), encoding="utf-8")
    history = history_from(tmp_path, [*plays("x", 1, 3, "Same"), *plays("y", 2, 6, "Same")])
    assert artist_uris(history) == {"Same": "2"}
    assert artist_uris(history, min_plays=10) == {}


def test_uses_the_largest_picture_if_all_are_small():
    images = [{"url": "s", "width": 64}, {"url": "m", "width": 100}]
    assert pictures._address({"name": "A", "images": images}) == "m"
    assert pictures._address({"name": "A", "images": []}) is None and pictures._address(None) is None
