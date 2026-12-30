import io
import json

import pytest
import requests
from PIL import Image

from leitmotif import pictures
from leitmotif.pictures import artist_uris, picture_address, saved_picture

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


@pytest.fixture
def web(monkeypatch):
    """Stands in for the internet: put files in `web.files`."""
    found = Web({})
    monkeypatch.setattr(pictures.requests, "Session", found)
    return found


def test_a_picture_is_small_and_downloaded_once(tmp_path, web):
    web.files["cover"] = jpeg(400, 200)
    for _ in range(2):
        file = saved_picture("cover", tmp_path / "cover.webp", 160)
    with Image.open(file) as image:
        assert (image.format, image.size) == ("WEBP", (160, 80))
    assert web.asked == ["cover"]


@pytest.mark.parametrize("broken", [None, b"not a picture", requests.ConnectionError("offline")])
def test_a_missing_or_broken_picture_is_left_out(tmp_path, web, broken):
    web.files["cover"] = broken
    assert saved_picture("cover", tmp_path / "cover.webp", 160) is None


def test_the_artist_you_played_most_wins_a_shared_name(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    tracks = {
        f"spotify:track:{t}": {"duration_ms": 200_000, "artists": [{"name": "Same", "uri": uri}]}
        for t, uri in (("x", "1"), ("y", "2"))
    }
    (cache / "tracks.json").write_text(json.dumps(tracks), encoding="utf-8")
    history = history_from(tmp_path, [*plays("x", 1, 3, "Same"), *plays("y", 2, 6, "Same")])
    assert artist_uris(history) == {"Same": "2"}
    assert artist_uris(history, min_plays=10) == {}


def test_the_smallest_picture_that_is_large_enough():
    images = [{"url": "s", "width": 64}, {"url": "l", "width": 640}, {"url": "m", "width": 100}]
    assert picture_address(images, 100) == "m" and picture_address(images, 101) == "l"
    assert picture_address(images, 1000) == "l"
    assert picture_address([], 100) is None and picture_address(None, 100) is None
