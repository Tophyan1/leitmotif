import pandas as pd
import pytest

from leitmotif.playlists import Era
from leitmotif.scoring import FULL_LISTEN_MS, era_scores, play_weights

from .conftest import play, write_export


def history_from(tmp_path, records):
    from leitmotif.export import load_history

    return load_history(write_export(tmp_path / "export", {"Streaming_History_Audio_0.json": records}))


def test_play_weights_completion_and_intent(tmp_path):
    records = [
        play("2024-01-01T10:00:00Z", "a", ms=100_000),  # half of a 200 s track
        play("2024-01-02T10:00:00Z", "a", ms=400_000),  # longer than the track: capped at 1
        play("2024-01-03T10:00:00Z", "b", ms=15_000),  # unknown duration: 15 s of 30 s
    ]
    records[1]["reason_start"] = "backbtn"
    records[2]["shuffle"] = True
    history = history_from(tmp_path, records)
    durations = pd.Series({"spotify:track:a": 200_000})
    weights = play_weights(history, durations, start_weights={"clickrow": 1.5, "backbtn": 2.0}, shuffle_factor=0.5)
    assert weights.tolist() == pytest.approx([0.5 * 1.5, 1.0 * 2.0, 15_000 / FULL_LISTEN_MS * 1.5 * 0.5])


def test_zero_duration_falls_back_to_stream_threshold(tmp_path):
    history = history_from(tmp_path, [play("2024-01-01T10:00:00Z", "a", ms=60_000)])
    weights = play_weights(history, pd.Series({"spotify:track:a": 0}), start_weights={})
    assert weights.tolist() == [1.0]


def test_era_scores_demote_evergreens(tmp_path):
    # "ever" is played every month; "era" only in March, a bit less often than "ever" in March
    records = []
    for month in range(1, 13):
        records += [play(f"2024-{month:02d}-01T10:00:00Z", "ever") for _ in range(4)]
    records += [play("2024-03-02T10:00:00Z", "era") for _ in range(3)]
    history = history_from(tmp_path, records)
    march = Era("March", "2024-03-01", "2024-04-01")

    scores = era_scores(history, march, pseudocount=1.0)
    assert scores["spotify_track_uri"].tolist() == ["spotify:track:era", "spotify:track:ever"]
    assert scores.set_index("spotify_track_uri").loc["spotify:track:ever", "streams"] == 4
    assert scores["lift"].between(1.0, 10.0).all()
