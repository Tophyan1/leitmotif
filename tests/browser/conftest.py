"""Sites with a made-up history, and a browser to look at them."""

import datetime as dt
import json
import os
from contextlib import ExitStack

import pytest
from playwright.sync_api import Error, sync_playwright

from leitmotif import eras
from leitmotif.playlists.registry import RegisteredPlaylist, era_source, save_registry
from leitmotif.web.library import Library
from leitmotif.web.run import prepare

from ..conftest import era, history_from, play, plays
from .site import SIZES, TITLE, ZONES, running


@pytest.fixture(scope="module")
def address(tmp_path_factory):
    folder = tmp_path_factory.mktemp("site")
    songs = [
        record
        for n in range(12)
        for year in (2023, 2024)
        for month in (1, 4, 9)
        for record in plays(f"s{n}", month, 5 + n, f"Artist {n % 4}", year)
    ]
    hostile = [play("2024-04-20T10:00:00Z", "x") | {"master_metadata_track_name": TITLE} for _ in range(100)]
    binge = [
        play(f"2024-04-{d}T1{h}:00:00Z", "binge", ms=300_000, artist="Binge") for d in (10, 11, 12) for h in range(5)
    ]
    file = folder / "eras.toml"
    eras.save_eras([era("Winter songs", "2023-01-01", "2023-06-01"), era("Autumn", "2023-06-01", "2024-02-01")], file)
    credits = {f"s{n}": f"Artist {n % 4}" for n in range(12)}
    known = {"uri": "spotify:artist:0", "name": "Artist 0"}
    many = [{"uri": f"spotify:artist:g{n}", "name": f"Guest {n}"} for n in range(5)]
    guests = {"s1": [known, *many[:1]], "s2": many}
    tracks = {
        f"spotify:track:{track}": {
            "duration_ms": 200_000,
            "album": {"release_date": "1999"},
            "artists": [{"uri": f"spotify:artist:{name[-1]}", "name": name}, *guests.get(track, [])],
        }
        for track, name in credits.items()
    }
    artists = {f"spotify:artist:{n}": {"name": f"Artist {n}", "genres": ["pop", f"genre {n}"]} for n in range(4)}
    (folder / "cache").mkdir()
    (folder / "cache" / "tracks.json").write_text(json.dumps(tracks), encoding="utf-8")
    (folder / "cache" / "artists.json").write_text(json.dumps(artists), encoding="utf-8")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("leitmotif.metadata.CACHE_DIR", folder / "cache")
        registry = folder / "playlists.toml"
        made = [("Winter songs", "w1", "era", era_source(file, "Winter songs")), ("Lost", "l1", "era", f"{file}#Lost")]
        save_registry([RegisteredPlaylist(*one) for one in [*made, ("Obsessions", "o1", "obsessions")]], registry)
        library = Library(history_from(folder, [*songs, *binge, *hostile]), {"detected": file}, registry)
        prepare(library)  # as the site does; the tests themselves have an empty cache
        with running(library) as found:
            yield found


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        try:
            found = playwright.chromium.launch()
        except Error as error:
            if os.environ.get("CI"):
                raise
            pytest.skip(f"No test browser; run `uv run playwright install chromium` ({error.message.splitlines()[0]})")
        yield found
        found.close()


@pytest.fixture(params=SIZES)
def page(request, browser):
    """A page that fails the test if anything in it goes wrong, also what the content security policy blocks."""
    opened = browser.new_page(viewport=SIZES[request.param], timezone_id=ZONES.get(request.param))
    opened.set_default_timeout(10_000)
    problems = []
    opened.on("pageerror", lambda error: problems.append(str(error)))
    opened.on(
        "console", lambda message: problems.append(message.text) if message.type in ("error", "warning") else None
    )
    yield opened
    opened.close()
    assert problems == []


@pytest.fixture
def other_site(tmp_path):
    """Runs the site in a thread with these records and eras, on the 26th of February."""

    def start(records, periods=()):
        files = {"detected": tmp_path / "some-eras.toml"} if periods else {}
        for file in files.values():
            eras.save_eras(list(periods), file)
        library = Library(history_from(tmp_path, records), files, tmp_path / "playlists.toml")
        return sites.enter_context(running(library))

    with ExitStack() as sites, pytest.MonkeyPatch.context() as patch:
        patch.setattr("leitmotif.web.overview.today", lambda: dt.date(2026, 2, 26))
        yield start


@pytest.fixture
def varied(other_site):
    """Three years in which every quarter differs in devices, shuffle, skips, session lengths and new songs."""
    records = []
    for year in (2022, 2023, 2024):
        for quarter in range(4):
            for i in range(140):
                shuffle = i % 2 == 1
                skip = (shuffle and i < 30 + 14 * quarter) or i % 12 == 0
                found = 2022 + (i % 7 % (year - 2021))
                ms = 10_000 if skip else 200_000 * (1 + i % 5 * (year - 2021))
                at = f"{year}-{quarter * 3 + 1:02}-{1 + i % 28:02}T{9 + 3 * (i // 28) + year - 2022:02}:50:00Z"
                record = play(
                    at, f"{found} {i % 5}", ms, reason_end="fwdbtn" if skip else "trackdone", artist=f"A{i % 5}"
                )
                platform = "windows" if i < 20 * (quarter + 1) else "android" if i < 110 else "sonos"
                how = "clickrow" if i % 4 == 0 else "trackdone"
                records.append(record | {"platform": platform, "shuffle": shuffle, "reason_start": how})
    return other_site(records)
