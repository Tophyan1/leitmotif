import pandas as pd
import pytest

from leitmotif.eras import (
    boundary_distances,
    detect_boundaries,
    eras_from_boundaries,
    novelty,
    weekly_profiles,
)
from leitmotif.playlists import Era

from .conftest import play, write_export


def two_taste_history(tmp_path):
    """Ten weeks of artist A, then ten weeks of artist B, 3 plays a week (Mondays from 2024-01-01)."""
    from leitmotif.export import load_history

    weeks = pd.date_range("2024-01-01", periods=20, freq="7D")
    records = [
        play(f"{week:%Y-%m-%d}T10:00:00Z", f"t{i}", artist="A" if i < 10 else "B")
        for i, week in enumerate(weeks)
        for _ in range(3)
    ]
    return load_history(write_export(tmp_path / "export", {"Streaming_History_Audio_0.json": records}))


def test_weekly_profiles_fill_empty_weeks(tmp_path):
    from leitmotif.export import load_history

    records = [play("2024-01-01T10:00:00Z", "a"), play("2024-01-22T10:00:00Z", "a", artist="B")]
    history = load_history(write_export(tmp_path / "export", {"Streaming_History_Audio_0.json": records}))
    profiles = weekly_profiles(history)
    assert len(profiles) == 4  # weeks of Jan 1, 8, 15, 22
    assert profiles.sum(axis=1).tolist() == [1.0, 0.0, 0.0, 1.0]


def test_novelty_peaks_where_taste_changes(tmp_path):
    curve = novelty(weekly_profiles(two_taste_history(tmp_path)), window=4)
    assert curve.idxmax() == pd.Timestamp("2024-03-11")  # first week of artist B
    assert curve.max() == pytest.approx(1.0)
    assert curve.iloc[:4].isna().all()


def test_novelty_skips_thin_sides(tmp_path):
    curve = novelty(weekly_profiles(two_taste_history(tmp_path)), window=4, min_plays=13)
    assert curve.isna().all()  # each side has only 12 plays


def test_detect_boundaries_respects_gap_and_limit():
    curve = pd.Series([0.1, 0.9, 0.2, 0.8, 0.1, 0.7, 0.1], index=pd.date_range("2024-01-01", periods=7, freq="7D"))
    assert detect_boundaries(curve, min_gap_weeks=1) == list(curve.index[[1, 3, 5]])
    assert detect_boundaries(curve, min_gap_weeks=3) == list(curve.index[[1, 5]])
    assert detect_boundaries(curve, min_gap_weeks=1, max_boundaries=1) == [curve.index[1]]


def test_eras_from_boundaries_and_distances():
    eras = eras_from_boundaries([pd.Timestamp("2024-03-01")], pd.Timestamp("2024-01-05"), pd.Timestamp("2024-06-30"))
    assert eras == [
        Era("2024-01 to 2024-03", "2024-01-05", "2024-03-01"),
        Era("2024-03 to 2024-07", "2024-03-01", "2024-07-01"),
    ]
    distances = boundary_distances([pd.Timestamp("2024-03-01")], [pd.Timestamp("2024-03-15")])
    assert distances.tolist() == [2.0]
