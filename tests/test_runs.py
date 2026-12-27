import datetime as dt
import tomllib

import pandas as pd
import pytest

from leitmotif import tomlio
from leitmotif.detection.coherent_eras import coherent_eras, weekly_profiles
from leitmotif.detection.runs import DetectionParams, compare_runs, list_runs, load_run, run_detection
from leitmotif.eras import Era, load_eras, music_eras_only, save_eras

from .conftest import play, write_export


def taste_history(tmp_path, silent_weeks=6):
    """8 weeks of artist A, `silent_weeks` without listening, 8 weeks of artist B; 3 plays a week."""
    from leitmotif.export import load_history

    first = pd.date_range("2024-01-01", periods=8, freq="7D")
    second = pd.date_range(first[-1] + pd.Timedelta(weeks=1 + silent_weeks), periods=8, freq="7D")
    records = [
        play(f"{week:%Y-%m-%d}T10:00:00Z", f"t{i}", artist="A" if i < 8 else "B")
        for i, week in enumerate([*first, *second])
        for _ in range(3)
    ]
    return load_history(write_export(tmp_path / "export", {"Streaming_History_Audio_0.json": records}))


SMALL = DetectionParams(bar=0.5, min_weeks=4, smooth_weeks=1, min_plays=1, by="artist", weighted=False)


def test_toml_roundtrip():
    data = {
        "title": 'say "hi"',
        "table": {"n": 3, "x": 0.25, "flag": True, "day": dt.date(2024, 1, 2), "tags": ["a", "b"]},
        "row": [{"name": "one"}, {"name": "two"}],
    }
    assert tomllib.loads(tomlio.dumps(data)) == data


def test_era_kind_is_validated():
    with pytest.raises(ValueError):
        Era("x", "2024-01-01", "2024-02-01", kind="party")


def test_save_and_load_eras_keep_kind(tmp_path):
    eras = [Era("a", "2024-01-01", "2024-02-01"), Era("gap", "2024-02-01", "2024-03-01", kind="transition")]
    save_eras(eras, tmp_path / "eras.toml", header="test")
    assert load_eras(tmp_path / "eras.toml") == eras
    assert music_eras_only(eras) == eras[:1]


def test_coherent_eras_with_gaps_marks_quiet_and_transition(tmp_path):
    profiles = weekly_profiles(taste_history(tmp_path), by="artist")
    eras = coherent_eras(profiles, bar=0.5, min_weeks=4, smooth_weeks=1, min_plays=1, include_gaps=True)
    assert [(e.kind, e.start, e.end) for e in eras] == [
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
    assert loaded.params == vars(SMALL)
    assert loaded.data["music_plays"] == 48

    again = run_detection(history, None, SMALL, runs_dir=tmp_path / "runs")
    assert again.id == run.id  # same settings, data and code: same run
    other = run_detection(history, None, DetectionParams(**(vars(SMALL) | {"min_weeks": 5})), tmp_path / "runs")
    assert list_runs(tmp_path / "runs")["run"].nunique() == 2
    assert other.id != run.id


def test_compare_runs_matches_eras(tmp_path):
    a = run_detection(taste_history(tmp_path / "a"), None, SMALL, runs_dir=tmp_path / "runs")
    b = run_detection(taste_history(tmp_path / "b", silent_weeks=4), None, SMALL, runs_dir=tmp_path / "runs")
    comparison = compare_runs(a, b)
    assert len(comparison) == 2
    assert comparison["overlap"].iloc[0] == 1.0
    assert comparison["start_shift_weeks"].tolist() == [0, -2]  # the second era starts 2 weeks earlier in b
