import pandas as pd

from leitmotif.detection.runs import Run, list_runs
from leitmotif.detection.sweep import finalists, run_metrics, sweep, visibly_different

from .conftest import SMALL, era, taste_history


def test_run_metrics_on_two_clean_tastes(tmp_path):
    history = taste_history(tmp_path)
    from leitmotif.detection.runs import run_detection

    run = run_detection(history, None, SMALL, runs_dir=tmp_path / "runs")
    metrics = run_metrics(history, None, SMALL, run.eras)
    assert metrics["coherence"] == 1.0  # every week of an era is the same artist
    assert metrics["distinctness"] == 1.0  # the two eras share no artist
    assert metrics["specificity"] == 1.0  # every track is played in one era only
    assert metrics["stability"] == 1.0  # no era is old enough to look for again


def test_stability_is_how_well_old_eras_are_found_again(tmp_path):
    history = taste_history(tmp_path, silent_weeks=12)  # without the last 13 weeks, only artist A is left
    whole, half = era("A", "2024-01-01", "2024-02-26"), era("A", "2024-01-01", "2024-01-29")
    later = era("B", "2024-05-20", "2024-07-15")
    assert run_metrics(history, None, SMALL, [whole, later])["stability"] == 1.0
    assert run_metrics(history, None, SMALL, [half, later])["stability"] == 0.5  # all 8 weeks are found, not 4


def test_sweep_saves_one_run_per_combination(tmp_path):
    history = taste_history(tmp_path)
    grid = {
        "bar": [0.4, 0.5],
        "min_weeks": [4],
        "smooth_weeks": [1],
        "min_plays": [1],
        "by": ["artist"],
        "weighted": [False],
    }
    table = sweep(history, None, grid, runs_dir=tmp_path / "runs")
    assert len(table) == 2
    assert set(list_runs(tmp_path / "runs")["run"]) == set(table["run"])
    assert {"coherence", "distinctness", "specificity", "stability", "coverage"} <= set(table.columns)


def test_finalists_keep_pareto_front_and_filters():
    table = pd.DataFrame(
        {
            "run": ["good", "dominated", "unstable", "other"],
            "eras": [5, 6, 7, 12],
            "coverage": [0.9, 0.9, 0.9, 0.8],
            "stability": [1.0, 1.0, 0.5, 0.9],
            "coherence": [0.8, 0.7, 0.9, 0.85],
            "distinctness": [0.5, 0.4, 0.9, 0.3],
            "specificity": [0.6, 0.5, 0.9, 0.4],
        }
    )
    assert finalists(table)["run"].tolist() == ["good", "other"]
    assert finalists(table, eras_range=(1, 10))["run"].tolist() == ["good"]
    duplicate = pd.concat([table, table.iloc[[0]].assign(run="same-as-good")])
    assert finalists(duplicate)["run"].tolist() == ["good", "other"]


def test_visibly_different():
    def run(*eras):
        return Run(path=None, params=SMALL, data={}, code={}, eras=list(eras))

    a = run(era("a", "2024-01-01", "2024-04-01"))
    nearly = run(era("b", "2024-01-01", "2024-03-25"))
    shifted = run(era("c", "2024-02-15", "2024-06-01"))
    assert not visibly_different(a, nearly)
    assert visibly_different(a, shifted)
