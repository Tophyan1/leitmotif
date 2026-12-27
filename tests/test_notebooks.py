"""Whether the tracked notebooks still fit the package, as linting and type checks don't look at that."""

import ast
import json
import os
import shutil
import subprocess
import sys

import pandas as pd
import pytest

from leitmotif.paths import REPO_ROOT

from .conftest import play, write_export

NOTEBOOKS = sorted((REPO_ROOT / "notebooks").glob("*.ipynb"))
NO_NETWORK = "http://127.0.0.1:9"  # a proxy that isn't there


def code_cells(notebook):
    return [cell for cell in notebook["cells"] if cell["cell_type"] == "code"]


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda path: path.stem)
def test_imports_from_the_package_exist(path):
    notebook = json.loads(path.read_text(encoding="utf-8"))
    for cell in code_cells(notebook):
        for node in ast.walk(ast.parse("".join(cell["source"]))):
            if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("leitmotif"):
                exec(ast.unparse(node), {})  # noqa: S102  # our own notebooks


def podcasts():
    return [play(f"2024-{month:02}-{day:02}T10:00:00Z", episode="e") for month in range(1, 7) for day in range(1, 29)]


def two_tastes():
    """20 weeks of one artist, then 20 of another; 5 songs a day."""
    days = pd.date_range("2024-01-01", periods=280)
    return [
        play(f"{day:%Y-%m-%d}T{10 + n}:00:00Z", f"{artist}{n}", artist=artist)
        for artist, part in (("x", days[:140]), ("y", days[140:]))
        for day in part
        for n in range(5)
    ]


@pytest.mark.slow
@pytest.mark.parametrize("records, expected", [(podcasts(), "has no music"), (two_tastes(), "music-history.html")])
def test_getting_started_runs(tmp_path, records, expected):
    """In a copy of the project with a made-up export, without network. Creating playlists is left out."""
    for name in ("src", "notebooks"):
        shutil.copytree(REPO_ROOT / name, tmp_path / name, ignore=shutil.ignore_patterns("personal", "__pycache__"))
    export = write_export(tmp_path / "download", {"Streaming_History_Audio_2024.json": records})
    uris = {record["spotify_track_uri"] for record in records if record["spotify_track_uri"]}
    track = {"name": "Song", "duration_ms": 200_000, "explicit": False, "album": {"name": "Album"}, "artists": []}
    (tmp_path / "data" / "cache").mkdir(parents=True)
    (tmp_path / "data" / "cache" / "tracks.json").write_text(json.dumps(dict.fromkeys(uris, track)), encoding="utf-8")

    path = tmp_path / "notebooks" / "getting_started.ipynb"
    notebook = json.loads(path.read_text(encoding="utf-8"))
    cells = [cell for cell in code_cells(notebook) if "PLAYLIST_SCOPE" not in "".join(cell["source"])]
    assert len(cells) == len(code_cells(notebook)) - 1
    first = "".join(cells[0]["source"])
    assert 'EXPORT = r""' in first
    no_browser = "import webbrowser\nwebbrowser.open = print\n"
    cells[0]["source"] = no_browser + first.replace('EXPORT = r""', f"EXPORT = {str(export)!r}")
    path.write_text(json.dumps(notebook | {"cells": cells}), encoding="utf-8")

    env = os.environ | {
        "PYTHONPATH": str(tmp_path / "src"),
        "SPOTIFY_CLIENT_ID": "x",
        "SPOTIFY_CLIENT_SECRET": "x",
        "HTTPS_PROXY": NO_NETWORK,
        "https_proxy": NO_NETWORK,
    }
    command = [sys.executable, "-m", "nbconvert", "--to", "notebook", "--execute", "--output", "done.ipynb", str(path)]
    run = subprocess.run(
        command, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False
    )
    assert run.returncode == 0, run.stderr
    done = json.loads(path.with_name("done.ipynb").read_text(encoding="utf-8"))
    printed = "".join("".join(output.get("text", "")) for cell in done["cells"] for output in cell["outputs"])
    assert expected in printed
