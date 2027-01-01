"""A small history and its site."""

import pytest

from leitmotif import eras

from ..conftest import era, history_from, play, plays
from .site import site


@pytest.fixture
def history(tmp_path):
    """A plays a song daily in January to March 2023; B in January and (twice) in February 2024. One stray in 2020."""
    records = [play("2020-05-01T10:00:00Z", "stray")]
    records += [r for month in (1, 2, 3) for r in plays("a", month, 28, "A", year=2023)]
    records += plays("b", 1, 28, "B") + [r for _ in range(2) for r in plays("b", 2, 28, "B")]
    return history_from(tmp_path, records)


@pytest.fixture
def client(tmp_path, history):
    file = tmp_path / "eras.toml"
    eras.save_eras([era("One", "2023-01-01", "2023-03-01"), era("Two", "2024-01-01", "2024-02-11")], file)
    return site(history, {"detected": file, "life": tmp_path / "missing.toml"})
