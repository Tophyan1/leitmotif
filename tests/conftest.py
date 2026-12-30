import datetime as dt
import json
from urllib.parse import urlsplit

import pandas as pd
import pytest
import requests
from requests.adapters import HTTPAdapter

from leitmotif.detection.runs import DetectionParams
from leitmotif.eras import Era
from leitmotif.export import load_history, read_history_files


def era(name, start, end, kind="era", description=""):
    """An `Era` with its dates as strings."""
    return Era(name, dt.date.fromisoformat(start), dt.date.fromisoformat(end), kind, description)


def play(ts, track=None, ms=200_000, skipped=False, reason_end="trackdone", episode=None, artist="Artist A"):
    """One history record in the export's format (older exports have no audiobook fields)."""
    return {
        "ts": ts,
        "platform": "android",
        "ms_played": ms,
        "conn_country": "AT",
        "ip_addr": "0.0.0.0",
        "master_metadata_track_name": f"Song {track}" if track else None,
        "master_metadata_album_artist_name": artist if track else None,
        "master_metadata_album_album_name": "Album" if track else None,
        "spotify_track_uri": f"spotify:track:{track}" if track else None,
        "episode_name": "Episode" if episode else None,
        "episode_show_name": "Show" if episode else None,
        "spotify_episode_uri": f"spotify:episode:{episode}" if episode else None,
        "reason_start": "clickrow",
        "reason_end": reason_end,
        "shuffle": False,
        "skipped": skipped,
        "offline": False,
        "offline_timestamp": None,
        "incognito_mode": False,
    }


RECORDS = [
    play("2024-01-01T10:00:00Z", "a"),
    play("2024-01-02T10:00:00Z", "a"),
    play("2024-01-03T10:00:00Z", "a", ms=5_000, skipped=True, reason_end="fwdbtn"),
    play("2024-01-04T10:00:00Z", "b", ms=600_000, artist="Artist B"),
    play("2024-01-05T10:00:00Z", episode="e1"),
    play("2024-02-01T00:00:00Z", "c", artist="Artist B"),  # exactly on an era boundary
    play("2024-02-02T10:00:00Z", "c", artist="Artist B"),
]


def write_export(folder, files):
    """Write {filename: records} as an extracted export folder."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, records in files.items():
        (folder / name).write_text(json.dumps(records), encoding="utf-8")
    return folder


WINTER_SPRING_GAP = [
    era("Winter", "2024-01-01", "2024-02-01"),
    era("Spring", "2024-03-01", "2024-04-01"),
    era("Gap", "2024-04-01", "2024-05-01", kind="quiet"),
]
SMALL = DetectionParams(bar=0.5, min_weeks=4, smooth_weeks=1, min_plays=1, by="artist", weighted=False)


def plays(track, month, count, artist=None, year=2024):
    """`count` plays of `track`, one per day from the 1st of the month."""
    return [play(f"{year}-{month:02}-{day:02}T10:00:00Z", track, artist=artist or track) for day in range(1, count + 1)]


def history_from(tmp_path, records):
    folder = write_export(tmp_path / "export", {"Streaming_History_Audio_0.json": records})
    return read_history_files(sorted(folder.glob("*.json")))


def names(ranking):
    return [uri.removeprefix("spotify:track:") for uri in ranking["spotify_track_uri"]]


def taste_history(tmp_path, silent_weeks=6):
    """8 weeks of artist A, `silent_weeks` without listening, 8 weeks of artist B; 3 plays a week."""
    first = pd.date_range("2024-01-01", periods=8, freq="7D")
    second = pd.date_range(first[-1] + pd.Timedelta(weeks=1 + silent_weeks), periods=8, freq="7D")
    records = [
        play(f"{week:%Y-%m-%d}T10:00:00Z", f"t{i}", artist="A" if i < 8 else "B")
        for i, week in enumerate([*first, *second])
        for _ in range(3)
    ]
    return load_history(write_export(tmp_path / "export", {"Streaming_History_Audio_0.json": records}))


@pytest.fixture(autouse=True, scope="session")
def no_real_spotify():
    """No test reaches Spotify, where the saved login could change real playlists: not even a server that still
    runs after its test, and with it that test's stand-in, has ended."""
    send = HTTPAdapter.send

    def refuse(self, request, *args, **kwargs):
        if (urlsplit(request.url).hostname or "").endswith("spotify.com"):
            raise requests.ConnectionError(f"A test asked the real Spotify: {request.url}")
        return send(self, request, *args, **kwargs)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(HTTPAdapter, "send", refuse)
        yield


@pytest.fixture(autouse=True)
def no_personal_cache(tmp_path, monkeypatch):
    """Tests never read or write the real metadata cache."""
    monkeypatch.setattr("leitmotif.metadata.CACHE_DIR", tmp_path / "cache")


@pytest.fixture(autouse=True)
def no_personal_playlists_or_eras(tmp_path, monkeypatch):
    """The website in tests doesn't show the real playlists and eras."""
    files = {"detected": tmp_path / "detected-eras.toml", "life": tmp_path / "eras.toml"}
    monkeypatch.setattr("leitmotif.web.library.ERA_FILES", files)
    monkeypatch.setattr("leitmotif.web.library.REGISTRY_FILE", tmp_path / "playlists.toml")


@pytest.fixture
def export_dir(tmp_path):
    return write_export(
        tmp_path / "export",
        {
            "Streaming_History_Audio_2024_1.json": RECORDS[4:],
            "Streaming_History_Audio_2024_0.json": RECORDS[:4],
            "Streaming_History_Video_2024.json": [play("2024-03-01T10:00:00Z", "v")],
        },
    )


@pytest.fixture
def history(export_dir):
    return read_history_files(sorted(export_dir.glob("Streaming_History_Audio_*.json")))
