import pandas as pd

from leitmotif.detection.coherent_eras import coherent_eras, weekly_profiles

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


def test_coherent_eras_finds_each_taste_and_skips_silence(tmp_path):
    from leitmotif.export import load_history

    # 8 weeks of A, 6 silent weeks, 8 weeks of B
    weeks = list(pd.date_range("2024-01-01", periods=8, freq="7D")) + list(
        pd.date_range("2024-03-25", periods=8, freq="7D")
    )
    records = [
        play(f"{week:%Y-%m-%d}T10:00:00Z", f"t{i}", artist="A" if i < 8 else "B")
        for i, week in enumerate(weeks)
        for _ in range(3)
    ]
    history = load_history(write_export(tmp_path / "export", {"Streaming_History_Audio_0.json": records}))
    eras = coherent_eras(weekly_profiles(history, by="artist"), bar=0.5, min_weeks=4, smooth_weeks=1, min_plays=1)
    assert [(str(e.start), str(e.end)) for e in eras] == [
        ("2024-01-01", "2024-02-26"),
        ("2024-03-25", "2024-05-20"),
    ]


def test_coherent_eras_need_min_weeks(tmp_path):
    profiles = weekly_profiles(two_taste_history(tmp_path), by="artist")
    assert coherent_eras(profiles, bar=0.5, min_weeks=21, smooth_weeks=1, min_plays=1) == []  # only 20 weeks exist
