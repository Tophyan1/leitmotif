"""Whether the tracked notebooks still fit the package, as linting and type checks don't look at that."""

import ast
import json
import os
import shutil
import subprocess
import sys

import pandas as pd
import pytest

from leitmotif.paths import HISTORY_DIR, REPO_ROOT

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


def project(folder, records):
    """A copy of the project with a made-up export, and the details of its songs in the cache."""
    for name in ("src", "notebooks"):
        shutil.copytree(REPO_ROOT / name, folder / name, ignore=shutil.ignore_patterns("personal", "__pycache__"))
    uris = {record["spotify_track_uri"] for record in records if record["spotify_track_uri"]}
    track = {"name": "Song", "duration_ms": 200_000, "explicit": False, "album": {"name": "Album"}, "artists": []}
    (folder / "data" / "cache").mkdir(parents=True)
    (folder / "data" / "cache" / "tracks.json").write_text(json.dumps(dict.fromkeys(uris, track)), encoding="utf-8")
    return folder


def run_notebook(path, cells, app="x"):
    """Run `cells` as the notebook at `path`, without network; returns what they printed. `app` is its ID and secret."""
    notebook = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps(notebook | {"cells": cells}), encoding="utf-8")
    env = os.environ | {
        "PYTHONPATH": str(path.parents[1] / "src"),
        "SPOTIFY_CLIENT_ID": app,
        "SPOTIFY_CLIENT_SECRET": app,
        "HTTPS_PROXY": NO_NETWORK,
        "https_proxy": NO_NETWORK,
    }
    command = [sys.executable, "-m", "nbconvert", "--to", "notebook", "--execute", "--output", "done.ipynb", str(path)]
    run = subprocess.run(
        command, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False
    )
    assert run.returncode == 0, run.stderr
    done = json.loads(path.with_name("done.ipynb").read_text(encoding="utf-8"))
    return "".join("".join(output.get("text", "")) for cell in done["cells"] for output in cell["outputs"])


@pytest.mark.slow
@pytest.mark.parametrize(
    "records, app, expected",
    [
        (podcasts(), "x", "has no music"),
        (two_tastes(), "x", "Your music history is at http://127.0.0.1:"),
        (two_tastes(), "", "Details of 0 of 10 songs"),
    ],
    ids=["podcasts", "music", "no Spotify app"],
)
def test_getting_started_runs(tmp_path, records, app, expected):
    """Creating playlists is left out."""
    path = project(tmp_path, records) / "notebooks" / "getting_started.ipynb"
    if not app:
        shutil.rmtree(tmp_path / "data" / "cache")
    export = write_export(tmp_path / "download", {"Streaming_History_Audio_2024.json": records})
    every = code_cells(json.loads(path.read_text(encoding="utf-8")))
    cells = [cell for cell in every if "PLAYLIST_SCOPE" not in "".join(cell["source"])]
    assert len(cells) == len(every) - 1
    first = "".join(cells[0]["source"])
    assert 'EXPORT = r""' in first
    no_browser = "import webbrowser\nwebbrowser.open = print\n"
    cells[0]["source"] = no_browser + first.replace('EXPORT = r""', f"EXPORT = {str(export)!r}")
    assert expected in run_notebook(path, cells, app)
    assert (tmp_path / "data" / "detected-eras.toml").exists() == (records != podcasts())


@pytest.mark.slow
@pytest.mark.parametrize("records", [podcasts(), two_tastes()], ids=["podcasts", "music"])
def test_stats_runs(tmp_path, records):
    """Also with too little listening for some of the charts."""
    path = project(tmp_path, records) / "notebooks" / "stats.ipynb"
    write_export(tmp_path / "data" / HISTORY_DIR.name, {"Streaming_History_Audio_2024.json": records})
    run_notebook(path, code_cells(json.loads(path.read_text(encoding="utf-8"))))
