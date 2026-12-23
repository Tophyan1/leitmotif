"""Repo-relative locations, so code works from any working directory."""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data"
HISTORY_DIR = DATA_DIR / "Spotify Extended Streaming History"
CACHE_DIR = DATA_DIR / "cache"
