import pandas as pd
import pytest

from leitmotif.export import filter_by_date, history_files, load_history, tracks_only


def test_history_files_audio_only_unless_video_asked(export_dir):
    assert [f.name for f in history_files(export_dir)] == [
        "Streaming_History_Audio_2024_0.json",
        "Streaming_History_Audio_2024_1.json",
    ]
    assert len(history_files(export_dir, include_video=True)) == 3


def test_load_history_types_sorts_and_fills_missing_columns(export_dir):
    history = load_history(export_dir)
    assert len(history) == 7
    assert history["ts"].is_monotonic_increasing
    assert str(history["ts"].dt.tz) == "UTC"
    assert history["audiobook_uri"].isna().all()  # absent from this (older-style) export


def test_load_history_without_files_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_history(tmp_path)


def test_content_type_and_tracks_only(history):
    assert history["content_type"].value_counts().to_dict() == {"track": 6, "episode": 1}
    assert tracks_only(history)["spotify_track_uri"].notna().all()


def test_filter_by_date_includes_start_excludes_end(history):
    january = filter_by_date(history, "2024-01-01", "2024-02-01")
    february = filter_by_date(history, "2024-02-01", "2024-03-01")
    assert len(january) == 5
    assert len(february) == 2
    assert len(january) + len(february) == len(history)


def test_filter_by_date_open_bounds_and_time_zone(history):
    assert len(filter_by_date(history, None, None)) == len(history)
    # 2024-02-01 00:00 UTC is 01:00 in Vienna, so it is still before 2024-02-01 01:30 local time
    before = filter_by_date(history, None, "2024-02-01 01:30", tz="Europe/Vienna")
    assert pd.Timestamp("2024-02-01T00:00:00Z") in set(before["ts"])
