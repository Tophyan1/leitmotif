"""Saved era detection runs, so different settings can be compared later (e.g. in a parameter sweep).

Each run is a folder `data/runs/era-detection/<run id>/` with:

- `params.toml`: the detection settings, the data it ran on (with a hash of the play weights) and the code version;
- `eras.toml`: the eras found, plus transitions and quiet periods between them (same format as `data/eras.toml`);
- `summary.toml`: numbers describing the result.

The run id is a hash of settings, data, weights and code version, so re-running the same thing overwrites the same folder.
"""

import datetime as dt
import hashlib
import json
import subprocess
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import pandas as pd

from leitmotif import tomlio
from leitmotif.detection.coherent_eras import coherent_eras, weekly_profiles
from leitmotif.eras import Era, era_overlap, load_eras, music_eras_only, save_eras
from leitmotif.export import tracks_only
from leitmotif.paths import DATA_DIR, REPO_ROOT
from leitmotif.scoring import weights_for

RUNS_DIR = DATA_DIR / "runs" / "era-detection"


@dataclass(frozen=True)
class DetectionParams:
    """Settings of one era detection run (see `coherent_eras.coherent_eras` and `coherent_eras.weekly_profiles`).

    The defaults are the preferred run: blind A/B wins against the previous default and against
    the best artist-based finer split, after a 378-setting sweep.
    """

    bar: float = 0.5
    min_weeks: int = 12
    smooth_weeks: int = 8
    min_plays: float = 20.0
    by: Literal["artist", "track"] = "track"
    weighted: bool = True


@dataclass
class Run:
    """A saved run: where it lives, how it was made, and what it found."""

    path: Path
    params: dict[str, Any]
    data: dict[str, Any]
    code: dict[str, Any]
    eras: list[Era]
    summary: dict[str, Any] = field(default_factory=dict)

    @property
    def id(self) -> str:
        return self.path.name


def run_detection(
    history: pd.DataFrame,
    weights: pd.Series | None,
    params: DetectionParams = DetectionParams(),
    runs_dir: Path = RUNS_DIR,
) -> Run:
    """Detect eras with `params`, save the run and return it.

    `weights` (from `scoring.listening_weights`) is used when `params.weighted` is true.
    """
    profiles = weekly_profiles(history, weights if params.weighted else None, by=params.by)
    eras = coherent_eras(
        profiles,
        bar=params.bar,
        min_weeks=params.min_weeks,
        smooth_weeks=params.smooth_weeks,
        min_plays=params.min_plays,
        include_gaps=True,
    )
    music = tracks_only(history)
    data = {
        "first_play": music["ts"].min().date(),
        "last_play": music["ts"].max().date(),
        "music_plays": len(music),
        "weights": _weights_hash(music, weights if params.weighted else None),
    }
    params_dict = vars(params).copy()
    code = _code_version()
    run_id = _run_id(params_dict, data, code)
    run = Run(runs_dir / run_id, params_dict, data, code, eras, summarize(eras))
    save_run(run)
    return run


def summarize(eras: list[Era]) -> dict[str, Any]:
    """Basic numbers about a run: how many eras, and how much of the listened time they cover."""
    weeks = {kind: sum(_weeks(e) for e in eras if e.kind == kind) for kind in ("era", "transition", "quiet")}
    listened = weeks["era"] + weeks["transition"]
    return {
        "eras": sum(e.kind == "era" for e in eras),
        "transitions": sum(e.kind == "transition" for e in eras),
        "era_weeks": weeks["era"],
        "transition_weeks": weeks["transition"],
        "quiet_weeks": weeks["quiet"],
        "coverage": round(weeks["era"] / listened, 4) if listened else 0.0,
    }


def save_run(run: Run) -> None:
    """Write a run's three files into its folder."""
    tomlio.write(
        run.path / "params.toml",
        {"params": run.params, "data": run.data, "code": run.code},
        header="Era detection run: settings, data and code version",
    )
    save_eras(run.eras, run.path / "eras.toml", header="Detected eras, transitions and quiet periods")
    tomlio.write(run.path / "summary.toml", {"summary": run.summary})


def load_run(path: Path) -> Run:
    """Read a run saved by `save_run`."""
    with open(path / "params.toml", "rb") as f:
        meta = tomllib.load(f)
    summary = {}
    if (path / "summary.toml").exists():
        with open(path / "summary.toml", "rb") as f:
            summary = tomllib.load(f).get("summary", {})
    return Run(path, meta["params"], meta["data"], meta["code"], load_eras(path / "eras.toml"), summary)


def list_runs(runs_dir: Path = RUNS_DIR) -> pd.DataFrame:
    """One row per saved run: id, settings and summary, newest first."""
    rows = []
    for path in sorted(p for p in runs_dir.glob("*") if (p / "params.toml").exists()):
        run = load_run(path)
        rows.append({"run": run.id, "created": run.code.get("created"), **run.params, **run.summary})
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).sort_values("created", ascending=False, ignore_index=True)


def compare_runs(a: Run, b: Run) -> pd.DataFrame:
    """Each era of run `a` next to the era of run `b` it overlaps most.

    Columns: both eras' dates, overlap (shared weeks / weeks in either, 0 to 1) and how many weeks the start and
    end moved. Eras of `a` with no counterpart in `b` have empty `b` columns.
    """
    b_eras = music_eras_only(b.eras)
    rows = []
    for era in music_eras_only(a.eras):
        best = max(b_eras, key=lambda other: era_overlap(era, other), default=None)
        match = best if best is not None and era_overlap(era, best) > 0 else None
        rows.append(
            {
                "a_start": era.start,
                "a_end": era.end,
                "b_start": match.start if match else None,
                "b_end": match.end if match else None,
                "overlap": round(era_overlap(era, match), 2) if match else 0.0,
                "start_shift_weeks": _shift(era.start, match.start) if match else None,
                "end_shift_weeks": _shift(era.end, match.end) if match else None,
            }
        )
    return pd.DataFrame(rows)


def _weeks(era: Era) -> int:
    return (dt.date.fromisoformat(era.end) - dt.date.fromisoformat(era.start)).days // 7


def _shift(a: str, b: str) -> int:
    return (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days // 7


def _weights_hash(music: pd.DataFrame, weights: pd.Series | None) -> str:
    """Tells runs with other play weights apart, e.g. from before more track lengths were cached; "none" without."""
    if weights is None:
        return "none"
    used = weights_for(music, weights).astype("float64").round(6)
    return hashlib.sha256(used.to_numpy().tobytes()).hexdigest()[:10]


def _run_id(params: dict[str, Any], data: dict[str, Any], code: dict[str, Any]) -> str:
    key = json.dumps({"params": params, "data": data, "commit": code["commit"], "dirty": code["dirty"]}, default=str)
    return hashlib.sha256(key.encode()).hexdigest()[:10]


def _code_version() -> dict[str, Any]:
    def git(*args: str) -> str:
        try:
            return subprocess.run(
                ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=True
            ).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            return ""

    return {
        "commit": git("rev-parse", "--short", "HEAD") or "unknown",
        "dirty": bool(git("status", "--porcelain", "--untracked-files=no")),
        "created": dt.datetime.now().replace(microsecond=0),
    }
