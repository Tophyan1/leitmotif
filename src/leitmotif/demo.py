"""The demo: the website with an invented listener, for a first look without an export of your own.

Made-up artists and songs, drawn covers (`demo_pictures.py`), and almost seven years of plays drawn at random from a
fixed seed. Everything is made in a temporary folder; your own export, eras, covers and playlists are never read, and
nothing is asked from Spotify.
"""

import datetime as dt
import json
import tempfile
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np

from leitmotif import metadata
from leitmotif.demo_pictures import cover, portrait
from leitmotif.detection.coherent_eras import coherent_eras, weekly_profiles
from leitmotif.era_names import name_eras
from leitmotif.eras import save_eras
from leitmotif.export import read_history_files
from leitmotif.genres import known_genres
from leitmotif.playlists.registry import save_registry
from leitmotif.scoring import play_weights
from leitmotif.web.library import Library
from leitmotif.web.pictures import COVERS, PICTURES

FIRST, LAST = dt.date(2019, 2, 4), dt.date(2025, 11, 30)
NEWER = 2017  # songs from this year on get a day they came out, older ones only a year
MADE = 4  # so many playlists look as if they were made already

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
    *["Amber", "Hollow", "Silver", "Distant", "Paper", "Midnight", "Crooked"],
    *["Golden", "Borrowed", "Electric", "Quiet", "Northern", "Broken", "Velvet"],
]
SECOND_WORDS = [
    *["Harbour", "Signals", "Garden", "Static", "Letters", "Orbit", "Kitchen"],
    *["Thunder", "Mirrors", "Highway", "Weather", "Lanterns", "Tides", "Rooftop"],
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
                        "ms": int(random.integers(150, 290)) * 1000,
                        "released": str(int(random.integers(1975, 2020)) if n % 3 == 0 else 2017 + n % 8),
                    }
                )
    return found


def date_releases(random: np.random.Generator, catalogue: dict[str, list[Song]], records: list[dict[str, Any]]) -> None:
    """Gives the newer songs a day they came out, not after their first play, so that some were found at once."""
    first: dict[str, str] = {}
    for record in records:
        first.setdefault(record["spotify_track_uri"], record["ts"])
    for song in (song for found in catalogue.values() for song in found if int(song["released"]) >= NEWER):
        heard = dt.datetime.fromisoformat(first.get(f"spotify:track:{song['id']}", f"{FIRST}"))
        song["released"] = f"{heard - dt.timedelta(days=int(random.exponential(1) ** 3 * 60)):%Y-%m-%d}"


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
    """What Spotify would say about these songs and artists, with their covers and pictures."""
    numbers = {name: n for n, name in enumerate(name for names in ARTISTS.values() for name in names)}
    tracks: dict[str, Any] = {}
    artists: dict[str, Any] = {}
    covers, portraits = cache / COVERS, cache / PICTURES
    covers.mkdir(parents=True)
    portraits.mkdir()

    def images(name: str) -> list[dict[str, Any]]:
        return [{"url": f"https://example.invalid/{name}", "width": 640}]  # never asked for, as the file is there

    with ThreadPoolExecutor() as at_once:
        drawing = []
        for genre, found in catalogue.items():
            for name in ARTISTS[genre]:
                artist = f"artist{numbers[name]}"
                artists[f"spotify:artist:{artist}"] = {"name": name, "genres": [genre], "images": images(artist)}
                drawing.append(at_once.submit(_draw_portrait, portraits / f"{artist}.webp", numbers[name], genre))
            for song in found:
                tracks[f"spotify:track:{song['id']}"] = {
                    "name": song["title"],
                    "duration_ms": song["ms"],
                    "explicit": False,
                    "album": {
                        "name": song["title"],
                        "id": song["album"],
                        "release_date": song["released"],
                        "images": images(song["album"]),
                    },
                    "artists": [{"uri": f"spotify:artist:artist{numbers[song['artist']]}", "name": song["artist"]}],
                }
                number = int(song["album"].removeprefix("album"))
                drawing.append(
                    at_once.submit(_draw_cover, covers / f"{song['album']}.webp", number, genre, song["title"])
                )
        for drawn in drawing:
            drawn.result()  # raises what went wrong
    (cache / "tracks.json").write_text(json.dumps(tracks), encoding="utf-8")
    (cache / "artists.json").write_text(json.dumps(artists), encoding="utf-8")


def _draw_cover(file: Path, number: int, genre: str, title: str) -> None:
    cover(number, genre, title).save(file, quality=88)


def _draw_portrait(file: Path, number: int, genre: str) -> None:
    portrait(number, genre).resize((320, 320)).save(file, quality=88)


@contextmanager
def demo_library() -> Iterator[Library]:
    """The website's library with the invented listener. Until the end, the whole program uses its covers and details
    instead of `data/cache/`; then they are deleted."""
    with tempfile.TemporaryDirectory(prefix="leitmotif-demo-", ignore_cleanup_errors=True) as made:
        folder = Path(made)
        random = np.random.default_rng(7)
        catalogue = songs(random)
        export = folder / "Streaming_History_Audio_0.json"
        records = listening(random, catalogue)
        export.write_text(json.dumps(records), encoding="utf-8")
        date_releases(random, catalogue, records)
        fill_cache(folder / "cache", catalogue)
        usual = metadata.cache_folder()
        setattr(metadata, "CACHE_DIR", folder / "cache")  # noqa: B010
        try:
            history = read_history_files([export])
            weights = play_weights(history, metadata.cached_recordings()["duration_ms"])
            found = coherent_eras(weekly_profiles(history, weights=weights))
            save_eras(name_eras(history, found, known_genres(history), weights), folder / "eras.toml")
            library = Library(history, {"detected": folder / "eras.toml"}, folder / "playlists.toml", demo=True)
            could = [one.entry for one in library.playlists.possible()][:MADE]
            save_registry([replace(one, id=f"demo{n}") for n, one in enumerate(could)], folder / "playlists.toml")
            yield library
        finally:
            setattr(metadata, "CACHE_DIR", usual)  # noqa: B010
