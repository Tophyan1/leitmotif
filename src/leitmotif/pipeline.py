import json
import os
from pathlib import Path

import pandas as pd
import spotipy
from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data"
HISTORY_DIR = DATA_DIR / "Spotify Extended Streaming History"

data_types = {
    "ts": "object",
    "platform": "string",
    "ms_played": "int64",
    "conn_country": "string",
    "ip_addr": "string",
    "master_metadata_track_name": "string",
    "master_metadata_album_artist_name": "string",
    "master_metadata_album_album_name": "string",
    "spotify_track_uri": "string",
    "episode_name": "string",
    "episode_show_name": "string",
    "spotify_episode_uri": "string",
    "reason_start": "category",
    "reason_end": "category",
    "shuffle": "boolean",
    "skipped": "boolean",
    "offline": "boolean",
    "offline_timestamp": "Int64",
    "incognito_mode": "boolean",
}

BATCH_SIZE = 50


def audio_history_files(history_dir: Path = HISTORY_DIR) -> list[Path]:
    """All Streaming_History_Audio_*.json files of an export, in name order."""
    return sorted(history_dir.glob("Streaming_History_Audio_*.json"))


def spotify_credentials() -> tuple[str, str]:
    """Read SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET from the environment or .env."""
    load_dotenv(REPO_ROOT / ".env")
    return os.environ["SPOTIFY_CLIENT_ID"], os.environ["SPOTIFY_CLIENT_SECRET"]


def read_all_streaming_data(filenames: list[str | Path], dtypes=None) -> pd.DataFrame:
    if dtypes is None:
        dtypes = data_types
    file = []
    for filename in filenames:
        with open(filename, "r", encoding="utf-8") as f:
            file.extend(json.load(f))
    df = pd.DataFrame(file).astype(dtypes)
    df["ts"] = pd.to_datetime(df["ts"])
    return df


def _fetch_every_track(sp: spotipy.Spotify, streaming_data: pd.DataFrame, batch_size=BATCH_SIZE) -> list:
    track_uris = streaming_data["spotify_track_uri"].dropna().unique().tolist()
    chunked_uris = [track_uris[i : i + batch_size] for i in range(0, len(track_uris), batch_size)]

    all_track_data = []
    for idx, chunk in enumerate(chunked_uris):
        tracks = sp.tracks(tracks=chunk)
        all_track_data.extend(tracks["tracks"])
        print(f"{idx + 1}/{len(chunked_uris)} ({len(chunk)} tracks) done.")

    return all_track_data


def _fetch_every_artist(sp: spotipy.Spotify, tracks: list, batch_size=BATCH_SIZE) -> list:
    artist_uris = list({artist["uri"] for track in tracks for artist in track["artists"]})
    chunked_uris = [artist_uris[i : i + batch_size] for i in range(0, len(artist_uris), batch_size)]

    all_artist_data = []
    for idx, chunk in enumerate(chunked_uris):
        artists = sp.artists(artists=chunk)
        all_artist_data.extend(artists["artists"])
        print(f"{idx + 1}/{len(chunked_uris)} ({len(chunk)} artists) done.")

    return all_artist_data


def get_every_track(sp: spotipy.Spotify, streaming_data: pd.DataFrame, batch_size=BATCH_SIZE) -> list:
    # TODO: read from disk if it already exists
    return _fetch_every_track(sp, streaming_data, batch_size=batch_size)


def get_every_artist(sp: spotipy.Spotify, tracks: list, batch_size=BATCH_SIZE) -> list:
    # TODO: read from disk if it already exists
    return _fetch_every_artist(sp, tracks, batch_size=batch_size)
