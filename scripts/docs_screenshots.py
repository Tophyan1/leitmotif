"""Take the pictures in `docs/images/` again, after the website has changed.

    uv run playwright install chromium     # once
    uv run python scripts/docs_screenshots.py

They show an invented listener: made-up artists and songs, plain coloured covers, and seven years of plays drawn at
random from a fixed seed. Everything is made in a temporary folder; your own export, eras and covers are never read, and
nothing is asked from Spotify.
"""

import datetime as dt
import json
import socket
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import Thread
from typing import Any

import numpy as np
import uvicorn
from PIL import Image
from playwright.sync_api import Page, sync_playwright

from leitmotif import metadata
from leitmotif.detection.coherent_eras import coherent_eras, weekly_profiles
from leitmotif.era_names import name_eras
from leitmotif.eras import save_eras
from leitmotif.export import read_history_files
from leitmotif.genres import known_genres
from leitmotif.paths import REPO_ROOT
from leitmotif.scoring import play_weights
from leitmotif.web import overview
from leitmotif.web.app import create_app
from leitmotif.web.library import Library
from leitmotif.web.run import prepare

IMAGES = REPO_ROOT / "docs" / "images"
SIZE = (1280, 800)
FIRST, LAST = dt.date(2019, 2, 4), dt.date(2025, 11, 30)
MINUTE = 60_000  # ms

# Genre -> its artists
ARTISTS = {
    "dream pop": ["Velvet Cartographers", "Marzipan Engine", "Pale Lantern Club", "Slow Aquarium"],
    "synthwave": ["Neon Orchardists", "Cassette Meridian", "Turbo Heliotrope", "Night Bus to Saturn"],
    "folk": ["Nine Quiet Foxes", "The Tin Harbourmasters", "Juniper Almanac", "Wren & Thimble"],
    "indie rock": ["Borrowed Umbrellas", "Paper Crocodile", "The Second Tuesdays", "Kitchen Astronauts"],
    "house": ["DJ Teaspoon", "Copper Flamingo", "Lowercase Sunday", "Ultramarine Post"],
    "jazz": ["Otto Pennywhistle Trio", "Blue Radiator", "The Velour Accountants", "Mint Staircase"],
}
FIRST_WORDS = [
    "Amber",
    "Hollow",
    "Silver",
    "Distant",
    "Paper",
    "Midnight",
    "Crooked",
    "Golden",
    "Borrowed",
    "Electric",
    "Quiet",
    "Northern",
    "Broken",
    "Velvet",
]
SECOND_WORDS = [
    "Harbour",
    "Signals",
    "Garden",
    "Static",
    "Letters",
    "Orbit",
    "Kitchen",
    "Thunder",
    "Mirrors",
    "Highway",
    "Weather",
    "Lanterns",
    "Tides",
    "Rooftop",
]
PALETTE = [
    "1f4e79",
    "b5483a",
    "2f6f4f",
    "c98a1b",
    "6b4c8c",
    "1d7a85",
    "a63d63",
    "c2557a",
    "d0662f",
    "3c4fa0",
    "7a8c2e",
    "8c5a3c",
]
# The weeks that sound alike, and what was played in them
PHASES = [
    (30, "indie rock", "folk"),
    (38, "synthwave", "house"),
    (44, "folk", "dream pop"),
    (32, "house", "synthwave"),
    (52, "dream pop", "indie rock"),
    (40, "jazz", "folk"),
    (46, "synthwave", "dream pop"),
    (40, "indie rock", "house"),
    (60, "dream pop", "jazz"),
]

Song = dict[str, Any]


def songs(random: np.random.Generator) -> dict[str, list[Song]]:
    """About a dozen songs for each artist, by genre."""
    titles = [f"{first} {second}" for first in FIRST_WORDS for second in SECOND_WORDS]
    titles = [str(title) for title in random.permutation(titles)] + [str(title) for title in random.permutation(titles)]
    found: dict[str, list[Song]] = {genre: [] for genre in ARTISTS}
    for genre, artists in ARTISTS.items():
        for artist in artists:
            for n in range(12):
                at = sum(map(len, found.values()))
                found[genre].append(
                    {
                        "id": f"song{at}",
                        "title": titles[at],
                        "artist": artist,
                        "album": f"album{at}",
                        "colour": PALETTE[int(random.integers(len(PALETTE)))],
                        "ms": int(random.integers(150, 290)) * 1000,
                        "released": str(int(random.integers(1975, 2020)) if n % 3 == 0 else 2017 + n % 8),
                    }
                )
    return found


def listening(random: np.random.Generator, catalogue: dict[str, list[Song]]) -> list[dict[str, Any]]:
    """The plays in the export's format: every phase has its own favourites, some weeks one song on repeat."""
    records: list[dict[str, Any]] = []
    known: list[Song] = []
    day, phase_ends, favourites, chances = FIRST, FIRST, known, np.ones(1)
    phases = iter(PHASES)
    obsession: Song | None = None
    mood = 1.0  # some months have more music than others
    while day <= LAST:
        if day >= phase_ends and (phase := next(phases, None)):
            weeks, main, second = phase
            phase_ends = day + dt.timedelta(weeks=weeks)
            fresh = [song for song in catalogue[main] if song not in known]
            pool = (fresh or catalogue[main])[:26] + [catalogue[second][int(i)] for i in random.integers(48, size=8)]
            pool += [known[int(i)] for i in random.integers(len(known), size=6)] if known else []
            favourites = [pool[int(i)] for i in random.permutation(len(pool))]
            chances = 1 / np.arange(2, len(favourites) + 2)
            known = [*known, *(song for song in favourites if song not in known)]
        if day.day == 1:
            mood = float(random.uniform(0.5, 1.5))
        if day.weekday() == 0:
            obsession = favourites[int(random.integers(12))] if random.random() < 0.3 else None
        busy = 1.35 if day.weekday() >= 4 else 1.0
        plays = int(random.poisson(13 * mood * busy * (1.25 if day.month in (6, 7, 12) else 0.9)))
        if random.random() < 0.06:
            plays = 0
        hour = float(random.choice([7.3, 12.2, 16.5, 19.0, 20.5], p=[0.2, 0.1, 0.25, 0.25, 0.2]))
        at = dt.datetime.combine(day, dt.time(), dt.UTC) + dt.timedelta(hours=hour + float(random.random()))
        for n in range(plays):
            if n and random.random() < 0.06:
                at += dt.timedelta(minutes=int(random.integers(40, 150)))
            song = favourites[int(random.choice(len(favourites), p=chances / chances.sum()))]
            if obsession and random.random() < 0.3:
                song = obsession
            shuffled, skipped = bool(random.random() < 0.45), random.random() < 0.13
            heard = int(random.integers(3, 40)) * 1000 if skipped else song["ms"]
            at += dt.timedelta(milliseconds=heard)
            records.append(
                record(song, at, heard, shuffled, skipped, str(random.choice(["android", "windows"], p=[0.7, 0.3])))
            )
        day += dt.timedelta(days=1)
    return records


def record(song: Song, at: dt.datetime, heard: int, shuffled: bool, skipped: bool, platform: str) -> dict[str, Any]:
    return {
        "ts": at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "platform": platform,
        "ms_played": heard,
        "conn_country": "BE",
        "master_metadata_track_name": song["title"],
        "master_metadata_album_artist_name": song["artist"],
        "master_metadata_album_album_name": song["title"],
        "spotify_track_uri": f"spotify:track:{song['id']}",
        "episode_name": None,
        "episode_show_name": None,
        "spotify_episode_uri": None,
        "reason_start": "fwdbtn" if skipped else "trackdone" if shuffled else "clickrow",
        "reason_end": "fwdbtn" if skipped else "trackdone",
        "shuffle": shuffled,
        "skipped": skipped,
        "offline": False,
        "offline_timestamp": None,
        "incognito_mode": False,
    }


def fill_cache(cache: Path, catalogue: dict[str, list[Song]]) -> None:
    """What Spotify would say about these songs and artists, and their covers and pictures as plain colours."""
    for folder in ("album-covers", "artist-pictures-320"):
        (cache / folder).mkdir(parents=True)

    def picture(folder: str, name: str, colour: str) -> list[dict[str, Any]]:
        Image.new("RGB", (320, 320), f"#{colour}").save(cache / folder / f"{name}.webp")
        return [{"url": f"https://example.invalid/{name}", "width": 640}]  # never asked for, as the file is there

    tracks: dict[str, Any] = {}
    artists: dict[str, Any] = {}
    for genre, found in catalogue.items():
        for song in found:
            number = f"artist{[name for names in ARTISTS.values() for name in names].index(song['artist'])}"
            if f"spotify:artist:{number}" not in artists:
                images = picture("artist-pictures-320", number, PALETTE[len(artists) % len(PALETTE)])
                artists[f"spotify:artist:{number}"] = {"name": song["artist"], "genres": [genre], "images": images}
            tracks[f"spotify:track:{song['id']}"] = {
                "name": song["title"],
                "duration_ms": song["ms"],
                "explicit": False,
                "album": {
                    "name": song["title"],
                    "id": song["album"],
                    "release_date": song["released"],
                    "images": picture("album-covers", song["album"], song["colour"]),
                },
                "artists": [{"uri": f"spotify:artist:{number}", "name": song["artist"]}],
            }
    (cache / "tracks.json").write_text(json.dumps(tracks), encoding="utf-8")
    (cache / "artists.json").write_text(json.dumps(artists), encoding="utf-8")


def invented_library(folder: Path) -> Library:
    random = np.random.default_rng(7)
    catalogue = songs(random)
    fill_cache(folder / "cache", catalogue)
    setattr(metadata, "CACHE_DIR", folder / "cache")  # noqa: B010
    export = folder / "Streaming_History_Audio_0.json"
    export.write_text(json.dumps(listening(random, catalogue)), encoding="utf-8")
    history = read_history_files([export])
    weights = play_weights(history, metadata.cached_recordings()["duration_ms"])
    found = coherent_eras(weekly_profiles(history, weights=weights))
    save_eras(name_eras(history, found, known_genres(history), weights), folder / "eras.toml")
    return Library(history, {"detected": folder / "eras.toml"}, folder / "playlists.toml")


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
    with tempfile.TemporaryDirectory() as folder:
        library = invented_library(Path(folder))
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
