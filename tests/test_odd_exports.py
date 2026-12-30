"""Every page of the website with exports unlike the owner's."""

import re

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from leitmotif.eras import save_eras
from leitmotif.export import ARTIST, TITLE
from leitmotif.web.app import create_app
from leitmotif.web.library import Library

from .conftest import era, history_from, play

ERA = "era:detected:2023-01-01"
NAMELESS = "spotify:track:nameless"
MISSING = re.compile(r"<NA>|\bnan\b|\bNaT\b")


def daily(start, days, tracks, **changes):
    """A play of each of `tracks` on each day; the artist of "a1" is "Artist a"."""
    return [
        play(f"{day:%Y-%m-%d}T{10 + n:02}:00:00Z", track, artist=f"Artist {track[0]}") | changes
        for day in pd.date_range(start, periods=days)
        for n, track in enumerate(tracks)
    ]


def usual():
    """14 months with regular listening: enough for every part of every page."""
    return daily("2022-12-01", 40, ["a1", "a2", "b1"]) + daily("2024-01-01", 30, ["a1", "c1", "c2"])


def without(records, *columns):
    return [{key: value for key, value in record.items() if key not in columns} for record in records]


def unnamed(records, *columns):
    return [record | dict.fromkeys(columns) for record in records]


def some_nameless():
    """The song played most has no title and no artist; two others lack one of them."""
    return [
        *usual(),
        *unnamed(daily("2023-01-02", 10, ["nameless"] * 8), TITLE, ARTIST),
        *unnamed(daily("2023-01-02", 10, ["untitled"]), TITLE),
        *unnamed(daily("2023-01-02", 10, ["by nobody"]), ARTIST),
    ]


OPTIONAL = [
    "conn_country",
    "platform",
    "shuffle",
    "skipped",
    "offline",
    "offline_timestamp",
    "reason_start",
    "reason_end",
]
EXPORTS = {
    "missing columns": lambda: without(usual(), *OPTIONAL),
    "unknown country": lambda: [record | {"conn_country": "ZZ"} for record in usual()],
    "a single play": lambda: [play("2023-01-05T10:00:00Z", "a1")],
    "only short plays": lambda: [record | {"ms_played": 5_000} for record in usual()],
    "no names": lambda: unnamed(usual(), TITLE, ARTIST),
    "no name columns": lambda: without(usual(), TITLE, ARTIST),
    "some nameless songs": some_nameless,
    "plays around New Year": lambda: [
        play(f"{year}T00:0{minute}:00Z", "a1") for year in ("2023-01-01", "2024-01-01") for minute in range(10)
    ],
    "mostly podcasts": lambda: [
        play("2023-01-05T10:00:00Z", "a1"),
        *(play(f"2024-01-{day:02}T10:00:00Z", episode="e") for day in range(1, 29)),
    ],
}


def site(tmp_path, records):
    file = tmp_path / "eras.toml"
    save_eras([era("First", "2023-01-01", "2023-02-01"), era("Later", "2024-01-01", "2024-02-01")], file)
    library = Library(history_from(tmp_path, records), {"detected": file})
    return TestClient(create_app(library), base_url="http://127.0.0.1:8750")


def get(client, page, **params):
    response = client.get(f"/api/{page}", params=params)
    assert response.status_code == 200, (page, params, response.text)
    assert not MISSING.search(response.text), (page, params, MISSING.findall(response.text))
    return response.json()


def addresses(client):
    """Every page and what to open it with, besides the period."""
    songs, artists = get(client, "songs")["rows"], get(client, "artists")["rows"]
    tracks = {row["uri"].rsplit(":", 1)[-1] for row in songs}
    sets = get(client, "playlists")["sets"]
    return {
        **{
            page: [{}]
            for page in (
                "history",
                "overview",
                "timeline",
                "eras",
                "habits",
                "taste",
                "records",
                "places",
                "film",
                "guess",
            )
        },
        "songs": [{}, *({"id": row["name"]} for row in artists)],
        "artists": [{}],
        "song": [{"id": track} for track in sorted(tracks)],
        "artist": [{"id": row["name"]} for row in artists],
        "compare": [{}, {"id": "2023"}],
        "playlists": [{}],
        "playlist": [{"id": one["id"]} for found in sets for one in found["playlists"]],
        "search": [{"text": "a"}, {"text": "unknown"}],
    }


@pytest.mark.parametrize("name", EXPORTS)
def test_every_page_opens(tmp_path, name):
    client = site(tmp_path, EXPORTS[name]())
    pages = addresses(client)
    routes = {route.path for route in client.app.routes if "GET" in (getattr(route, "methods", None) or ())}
    assert {f"/api/{page}" for page in pages} == {path for path in routes if path.startswith("/api/")}
    for page, choices in pages.items():
        for period in ("all", "2023", "2023-01", ERA):
            for params in choices:
                get(client, page, **{"period": period, **params})


def test_a_nameless_song_is_unknown_on_every_page(tmp_path):
    client = site(tmp_path, some_nameless())
    year, story = get(client, "overview", period="2023"), get(client, "overview", period=ERA)["era"]
    records = {record["kind"]: record["song"] for record in get(client, "records")["records"]}
    playlist = get(client, "playlist", id=f"new:{ERA}")
    shown = {
        "songs": get(client, "songs")["rows"][0],
        "overview": get(client, "overview")["songs"][0],
        "year": year["songs"][0],
        "month": year["year"]["months"][0]["song"],
        "defining": next(song for song in story["defining"] if song["uri"] == NAMELESS),
        "obsession": story["obsessions"][0],
        "timeline": get(client, "timeline")["week"][0],
        "record": records["song_day"],
        "playlist": next(song for song in playlist["songs"] if song["uri"] == NAMELESS),
    }
    for page, song in shown.items():
        assert (song["uri"], song["name"], song["artist"]) == (NAMELESS, "Unknown", "Unknown"), page
    others = {song["uri"]: (song["name"], song["artist"]) for song in get(client, "songs")["rows"]}
    assert others["spotify:track:untitled"] == ("Unknown", "Artist u")
    assert others["spotify:track:by nobody"] == ("Song by nobody", "Unknown")
