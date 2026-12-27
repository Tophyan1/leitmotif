"""Screening era detection settings automatically, so only a few finalists need a human judgement.

`run_metrics` describes a run with numbers that stand in for what a person would judge; `sweep` saves one run per
combination of settings and returns them as one table; `finalists` picks a few different, good runs from it.
"""

import itertools
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from leitmotif.detection.coherent_eras import coherent_eras, similarity_matrix, weekly_profiles
from leitmotif.detection.runs import RUNS_DIR, DetectionParams, Run, run_detection, save_run
from leitmotif.eras import Era, era_overlap, music_eras_only
from leitmotif.scoring import era_scores

STABILITY_DROP_WEEKS = 13  # how much recent data to drop when testing stability
TOP_N = 25  # tracks per era for the specificity metric


def run_metrics(
    history: pd.DataFrame, weights: pd.Series | None, params: DetectionParams, eras: list[Era]
) -> dict[str, Any]:
    """Proxy metrics for one run (all 0 to 1, higher is better):

    - coherence: mean similarity between weeks of the same era (week-weighted over eras);
    - distinctness: mean 1 - similarity of consecutive eras' total listening;
    - specificity: median share of a top track's lifetime listening that falls in its era;
    - stability: with the last 13 weeks of data dropped, how well the earlier eras are found again
      (mean best overlap of eras that ended at least `min_weeks` before the new end).
    """
    music = music_eras_only(eras)
    if not music:
        return {"coherence": 0.0, "distinctness": 0.0, "specificity": 0.0, "stability": 0.0}
    profiles = weekly_profiles(history, weights if params.weighted else None, by=params.by)
    similarity, _ = similarity_matrix(profiles, params.smooth_weeks, params.min_plays)
    index = profiles.index

    def span(era: Era) -> slice:
        return slice(index.get_loc(pd.Timestamp(era.start)), index.searchsorted(pd.Timestamp(era.end)))

    weeks = np.array([span(e).stop - span(e).start for e in music])
    coherence = np.array([similarity[span(e), span(e)].mean() for e in music])
    totals = np.array([profiles.iloc[span(e)].to_numpy().sum(axis=0) for e in music])
    unit = totals / np.linalg.norm(totals, axis=1, keepdims=True)
    neighbours = [1 - float(unit[i] @ unit[i + 1]) for i in range(len(music) - 1)]

    used = weights if params.weighted else None
    shares = pd.concat([era_scores(history, e.start, e.end, used).head(TOP_N)["era_share_of_track"] for e in music])
    return {
        "coherence": round(float((coherence * weeks).sum() / weeks.sum()), 4),
        "distinctness": round(float(np.mean(neighbours)) if neighbours else 0.0, 4),
        "specificity": round(float(shares.median()), 4),
        "stability": round(_stability(history, weights, params, music, index[-1]), 4),
    }


def sweep(
    history: pd.DataFrame,
    weights: pd.Series | None,
    grid: dict[str, list[Any]],
    runs_dir: Path = RUNS_DIR,
) -> pd.DataFrame:
    """One saved run per combination of the settings in `grid` (DetectionParams field -> values to try).

    Each run's summary gets the proxy metrics. Returns one row per run, settings and summary side by side.
    """
    names = list(grid)
    rows = []
    for values in itertools.product(*(grid[name] for name in names)):
        params = DetectionParams(**dict(zip(names, values, strict=True)))
        run = run_detection(history, weights, params, runs_dir=runs_dir)
        run.summary |= run_metrics(history, weights, params, run.eras)
        save_run(run)
        rows.append({"run": run.id, **vars(run.params), **run.summary})
    return pd.DataFrame(rows)


def finalists(
    table: pd.DataFrame,
    n: int = 4,
    min_coverage: float = 0.7,
    min_stability: float = 0.8,
    eras_range: tuple[int, int] | None = None,
) -> pd.DataFrame:
    """A few good, different runs for a person to judge.

    Keeps runs covering at least `min_coverage` of listened weeks, with stability at least `min_stability` and,
    if given, a number of eras within `eras_range` (inclusive); then those not beaten on every one of coherence,
    distinctness and specificity by another run (Pareto front); then up to `n` of them spread over the number of
    eras. Runs with identical metrics (settings that made no difference) count once.
    """
    metrics = ["coherence", "distinctness", "specificity"]
    pool = table[(table["coverage"] >= min_coverage) & (table["stability"] >= min_stability)]
    if eras_range is not None:
        pool = pool[pool["eras"].between(*eras_range)]
    pool = pool.drop_duplicates(subset=["eras", "coverage", *metrics])
    values = pool[metrics].to_numpy()
    dominated = [bool(((values >= row).all(axis=1) & (values > row).any(axis=1)).any()) for row in values]
    front = pool[~np.array(dominated, dtype=bool)].sort_values(["eras", "specificity"], ascending=[True, False])
    if len(front) <= n:
        return front.reset_index(drop=True)
    picks = np.linspace(0, len(front) - 1, n).round().astype(int)
    return front.iloc[sorted(set(picks))].reset_index(drop=True)


def visibly_different(a: Run, b: Run, threshold: float = 0.9) -> bool:
    """Whether two runs' eras differ enough to be worth a human comparison: mean best overlap below `threshold`."""
    ours, theirs = music_eras_only(a.eras), music_eras_only(b.eras)
    if not ours or not theirs:
        return bool(ours or theirs)
    return _mean_best_overlap(ours, theirs) < threshold


def _mean_best_overlap(eras: list[Era], others: list[Era]) -> float:
    """How well `eras` are found again in `others`: the mean of each one's largest overlap."""
    return float(np.mean([max((era_overlap(e, other) for other in others), default=0.0) for e in eras]))


def _stability(
    history: pd.DataFrame, weights: pd.Series | None, params: DetectionParams, eras: list[Era], last_week: pd.Timestamp
) -> float:
    cutoff = last_week - pd.Timedelta(weeks=STABILITY_DROP_WEEKS)
    shorter = history[history["ts"].dt.tz_convert("UTC").dt.tz_localize(None) < cutoff]
    profiles = weekly_profiles(shorter, weights if params.weighted else None, by=params.by)
    again = coherent_eras(
        profiles,
        bar=params.bar,
        min_weeks=params.min_weeks,
        smooth_weeks=params.smooth_weeks,
        min_plays=params.min_plays,
    )
    settled = [e for e in eras if pd.Timestamp(e.end) <= cutoff - pd.Timedelta(weeks=params.min_weeks)]
    if not settled:
        return 1.0
    return _mean_best_overlap(settled, again)
