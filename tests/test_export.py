import pandas as pd
import pytest

from leitmotif.era_ranking import era_ranking
from leitmotif.export import counted, filter_by_date, history_files, load_history, read_history_files, tracks_only
from leitmotif.obsessions import obsessions
from leitmotif.scoring import best_windows

from .conftest import era, history_from, play, write_export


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


def test_late_offline_plays_get_their_real_date(tmp_path):
    start = int(pd.Timestamp("2024-01-01T08:00:00Z").timestamp())
    logged = "2024-01-10T10:00:00Z"
    records = [
        play(logged, "late", ms=60_000) | {"offline": True, "offline_timestamp": start},
        play(logged, "millis", ms=60_000) | {"offline": True, "offline_timestamp": start * 1000},
        play(logged, "online", ms=60_000) | {"offline_timestamp": start},  # may have been paused
        play(logged, "missing") | {"offline": True},
        play(logged, "implausible") | {"offline": True, "offline_timestamp": 0},
        play("2024-01-05T10:00:00Z", "between"),
    ]
    write_export(tmp_path, {"h.json": records})
    history = read_history_files([tmp_path / "h.json"])
    assert history["ts"].is_monotonic_increasing
    ends = history.set_index("master_metadata_track_name")["ts"].dt.strftime("%m-%d %H:%M").to_dict()
    assert ends == {
        "Song late": "01-01 08:01",
        "Song millis": "01-01 08:01",
        "Song between": "01-05 10:00",
        "Song online": "01-10 10:00",
        "Song missing": "01-10 10:00",
        "Song implausible": "01-10 10:00",
    }
    assert (history["logged_at"] == pd.Timestamp(logged)).sum() == 5


@pytest.mark.parametrize("value", [-1, 10**18, -(10**18), 1e30, "?"])
def test_an_impossible_offline_timestamp_is_ignored(tmp_path, value):
    records = [play("2024-01-01T10:00:00Z", "a") | {"offline": True, "offline_timestamp": value}]
    history = history_from(tmp_path, records)
    assert history["ts"].tolist() == [pd.Timestamp("2024-01-01T10:00:00Z")]
    assert history["offline_timestamp"].isna().all()


def test_a_fractional_offline_timestamp_is_rounded(tmp_path):
    start = pd.Timestamp("2024-01-01T08:00:00Z")
    late = {"offline": True, "offline_timestamp": start.timestamp() + 0.4}
    history = history_from(tmp_path, [play("2024-01-10T10:00:00Z", "a", ms=60_000) | late])
    assert history["ts"].tolist() == [start + pd.Timedelta(minutes=1)]


@pytest.mark.parametrize(
    ("damage", "message"),
    [
        ({"ms_played": None}, "Entry 2 of second.json has no readable ms_played: it is missing"),
        ({"ts": "yesterday"}, "Entry 2 of second.json has no readable ts: 'yesterday'"),
        ({"ts": None}, "Entry 2 of second.json has no readable ts: it is missing"),
    ],
)
def test_an_unreadable_play_is_named(tmp_path, damage, message):
    good, bad = play("2024-01-01T10:00:00Z", "a"), play("2024-01-02T10:00:00Z", "b") | damage
    write_export(tmp_path, {"first.json": [good] * 3, "second.json": [good, bad]})
    files = [tmp_path / "first.json", tmp_path / "second.json"]
    with pytest.raises(ValueError, match=message) as error:
        read_history_files(files)
    assert "more like it" not in str(error.value)
    write_export(tmp_path, {"second.json": [good, bad, bad, bad]})
    with pytest.raises(ValueError, match="and 2 more like it"):
        read_history_files(files)


def test_a_play_counts_from_30_seconds(tmp_path):
    lengths = [29_999, 30_000, 200_000]
    records = [play(f"2024-01-0{day}T10:00:00Z", "a", ms=ms) for day, ms in enumerate(lengths, 1)]
    assert counted(history_from(tmp_path, records))["ms_played"].tolist() == [30_000, 200_000]


def test_a_play_over_midnight_ends_and_starts_on_different_days(tmp_path):
    history = history_from(tmp_path, [play("2024-02-01T00:01:00Z", "a", ms=120_000)])
    january = ("2024-01-01", "2024-02-01")
    assert filter_by_date(history, *january).empty
    assert len(filter_by_date(history, *january, by="started")) == 1
    assert best_windows(history.assign(weight=1.0), by="started")["start"].dt.day.tolist() == [31]
    songs = [era_ranking(history, era("January", *january), ranking=r, by="started") for r in ("score", "streams")]
    assert [len(found) for found in songs] == [1, 1]
    found = obsessions(history, start="2024-01-01", end="2024-02-01", min_burst=1, by="started")
    assert found["end"].dt.day.tolist() == [31]
    with pytest.raises(ValueError, match="by must be"):
        filter_by_date(history, *january, by="start")
