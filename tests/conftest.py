import json

import pytest

from leitmotif.export import read_history_files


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


@pytest.fixture(autouse=True)
def no_personal_cache(tmp_path, monkeypatch):
    """Tests never read the real metadata cache."""
    monkeypatch.setattr("leitmotif.metadata.CACHE_DIR", tmp_path / "cache")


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
