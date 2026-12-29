import datetime as dt
import tomllib
from dataclasses import replace

import pandas as pd

from leitmotif import tomlio
from leitmotif.detection.coherent_eras import coherent_eras, weekly_profiles
from leitmotif.detection.runs import compare_runs, list_runs, load_run, run_detection

from .conftest import SMALL, taste_history


def test_toml_roundtrip():
    data = {
        "title": 'say "hi"',
        "odd": "back\\slash, new\nline, tab\t, \x01, \x7f and 🎵",
        "table": {"n": 3, "x": 0.25, "flag": True, "day": dt.date(2024, 1, 2), "tags": ["a", "b"]},
        "row": [{"name": "one"}, {"name": "two"}],
    }
    assert tomllib.loads(tomlio.dumps(data)) == data


def test_coherent_eras_with_gaps_marks_quiet_and_transition(tmp_path):
    profiles = weekly_profiles(taste_history(tmp_path), by="artist")
    eras = coherent_eras(profiles, bar=0.5, min_weeks=4, smooth_weeks=1, min_plays=1, include_gaps=True)
    assert [(e.kind, str(e.start), str(e.end)) for e in eras] == [
        ("era", "2024-01-01", "2024-02-26"),
        ("quiet", "2024-02-26", "2024-04-08"),
        ("era", "2024-04-08", "2024-06-03"),
    ]


def test_run_is_saved_listed_and_reloaded(tmp_path):
    history = taste_history(tmp_path)
    run = run_detection(history, None, SMALL, runs_dir=tmp_path / "runs")
    assert run.summary["eras"] == 2
    assert run.summary["coverage"] == 1.0
    assert run.summary["quiet_weeks"] == 6

    loaded = load_run(run.path)
    assert loaded.eras == run.eras
    assert loaded.params == SMALL
    assert loaded.data["music_plays"] == 48

    again = run_detection(history, None, SMALL, runs_dir=tmp_path / "runs")
    assert again.id == run.id  # same settings, data and code: same run
    other = run_detection(history, None, replace(SMALL, min_weeks=5), tmp_path / "runs")
    assert list_runs(tmp_path / "runs")["run"].nunique() == 2
    assert other.id != run.id


def test_runs_with_other_weights_have_their_own_id(tmp_path):
    history = taste_history(tmp_path)
    weights = pd.Series(1.0, index=history.index)
    other_weights = weights.where(weights.index > 0, 0.5)

    def run_id(weights, weighted=True):
        return run_detection(history, weights, replace(SMALL, weighted=weighted), tmp_path / "runs").id

    assert run_id(weights) == run_id(weights.copy())
    assert len({run_id(weights), run_id(other_weights), run_id(None)}) == 3
    assert run_id(weights, weighted=False) == run_id(other_weights, weighted=False)  # weights not used


def test_compare_runs_matches_eras(tmp_path):
    a = run_detection(taste_history(tmp_path / "a"), None, SMALL, runs_dir=tmp_path / "runs")
    b = run_detection(taste_history(tmp_path / "b", silent_weeks=4), None, SMALL, runs_dir=tmp_path / "runs")
    comparison = compare_runs(a, b)
    assert len(comparison) == 2
    assert comparison["overlap"].iloc[0] == 1.0
    assert comparison["start_shift_weeks"].tolist() == [0, -2]  # the second era starts 2 weeks earlier in b
