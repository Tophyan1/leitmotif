---
paths:
  - "src/leitmotif/detection/**"
  - "tests/test_abtest.py"
  - "tests/test_coherent_eras.py"
  - "tests/test_decided_settings.py"
  - "tests/test_runs.py"
  - "tests/test_sweep.py"
---

# Finding eras (`src/leitmotif/detection/`)

`detection/`: finding eras, and comparing and tuning detection settings.

- `coherent_eras.py`: `weekly_profiles` (weeks × artists/tracks), `similarity_matrix`, `coherent_eras` (greedy stretches of
  mutually similar weeks; defaults bar 0.5, min 12 weeks, smoothing 8, min plays 20, track profiles, the owner's
  A/B choice; with `include_gaps`, the periods between are returned as `Era`s of
  kind "transition" or "quiet").
- `runs.py`: `DetectionParams`, `run_detection` saves each run to `data/runs/era-detection/<id>/` (`params.toml`,
  `eras.toml`, `summary.toml`; id = hash of settings, data, play weights, commit); `load_run`, `list_runs`, `compare_runs`.
- `sweep.py`: `run_metrics` (coherence, distinctness, specificity, stability), `sweep(grid)`, `finalists`,
  `visibly_different`.
- `abtest.py`: `ABTest(experiment)`: `add_pair(context, {variant: lines})` with random sides, `judge()` widget,
  `results()` hidden until all trials are answered; `describe_ranking`, `describe_eras` make the lines.
  Judging notebook: `notebooks/personal/ab_judging.ipynb`.
