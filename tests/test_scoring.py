import pandas as pd
import pytest

from leitmotif.export import FULL_LISTEN_MS
from leitmotif.scoring import best_window, era_scores, listening_weights, play_weights, weights_for

from .conftest import play, write_export


def history_from(tmp_path, records):
    from leitmotif.export import load_history

    return load_history(write_export(tmp_path / "export", {"Streaming_History_Audio_0.json": records}))


class NothingKnown:
    """Spotify, not knowing any track."""

    def tracks(self, uris):
        return {"tracks": [None for _ in uris]}


def test_listening_weights_without_music_or_known_tracks(tmp_path):
    podcasts = history_from(tmp_path / "podcasts", [play("2024-01-01T10:00:00Z", episode="e")])
    assert listening_weights(NothingKnown(), podcasts).empty
    unknown = history_from(tmp_path / "unknown", [play("2024-01-01T10:00:00Z", "a", ms=15_000)])
    assert listening_weights(NothingKnown(), unknown).tolist() == [0.75]  # half of 30 s × picked (1.5)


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
    records = [play("2024-01-01T10:00:00Z", "a", ms=15_000), play("2024-01-02T10:00:00Z", "a", ms=60_000)]
    weights = play_weights(history_from(tmp_path, records), pd.Series({"spotify:track:a": 0}), start_weights={})
    assert weights.tolist() == [0.5, 1.0]


def test_era_scores_demote_evergreens(tmp_path):
    # "ever" is played every month; "era" only in March, a bit less often than "ever" in March
    records = []
    for month in range(1, 13):
        records += [play(f"2024-{month:02d}-01T10:00:00Z", "ever") for _ in range(4)]
    records += [play("2024-03-02T10:00:00Z", "era") for _ in range(3)]
    history = history_from(tmp_path, records)
    scores = era_scores(history, "2024-03-01", "2024-04-01", pseudocount=1.0)
    assert scores["spotify_track_uri"].tolist() == ["spotify:track:era", "spotify:track:ever"]
    assert scores.set_index("spotify_track_uri").loc["spotify:track:ever", "streams"] == 4
    # Of 51 plays, 48 are "ever" and 3 "era"; in March there are 7, so 6.59 and 0.41 were to be expected
    lift = scores.set_index("spotify_track_uri")["lift"]
    assert lift["spotify:track:era"] == pytest.approx((3 + 1) / (7 * 3 / 51 + 1))
    assert lift["spotify:track:ever"] == 1.0  # (4 + 1) / (6.59 + 1) is less, but nothing counts against a song


def test_burst_favours_concentrated_listening(tmp_path):
    # "binge": 6 plays in one week; "steady": 9 plays, one a week; both only ever played in this period
    records = [play(f"2024-03-0{d}T10:00:00Z", "binge") for d in range(1, 7)]
    records += [play(f"2024-{1 + w // 4:02d}-{1 + 7 * (w % 4):02d}T10:00:00Z", "steady") for w in range(9)]
    history = history_from(tmp_path, records)

    burst = era_scores(history, "2024-01-01", "2024-06-01", pseudocount=1.0)
    total = era_scores(history, "2024-01-01", "2024-06-01", pseudocount=1.0, volume="total")
    assert burst["spotify_track_uri"].tolist() == ["spotify:track:binge", "spotify:track:steady"]
    assert total["spotify_track_uri"].tolist() == ["spotify:track:steady", "spotify:track:binge"]
    assert burst.set_index("spotify_track_uri")["burst"].to_dict() == {
        "spotify:track:binge": 6,
        "spotify:track:steady": 1,
    }


def test_best_window_counts_calendar_days(tmp_path):
    records = [
        play("2024-01-01T23:00:00Z", "a"),
        play("2024-01-07T01:00:00Z", "a"),  # day 7 of a window starting Jan 1: inside
        play("2024-01-08T00:30:00Z", "a"),  # day 8: outside that window, inside one starting Jan 7
        play("2024-01-08T02:00:00Z", "b"),
    ]
    history = history_from(tmp_path, records)
    music = history.assign(weight=1.0)
    best = best_window(music, days=7)
    assert best.to_dict() == {"spotify:track:a": 2.0, "spotify:track:b": 1.0}
    assert best_window(music, days=8)["spotify:track:a"] == 3.0
    assert best_window(music.iloc[0:0]).empty


def test_unknown_volume_raises(tmp_path):
    history = history_from(tmp_path, [play("2024-01-01T10:00:00Z", "a")])
    with pytest.raises(ValueError, match="volume must be"):
        era_scores(history, None, None, volume="peak")


def test_weights_for_matches_plays_by_row(history):
    music = history[history["content_type"] == "track"]
    assert weights_for(music, None).tolist() == [1.0] * len(music)
    weights = pd.Series(range(len(history)), index=history.index, dtype="float")
    part = music.iloc[2:4]  # weights of the whole history work for a part of it
    assert weights_for(part, weights).tolist() == part.index.tolist()


def test_weights_of_another_history_raise(history):
    weights = play_weights(history)
    with pytest.raises(ValueError, match="1 of 6 plays have no weight"):
        era_scores(history, None, None, weights.iloc[:-1])
    with pytest.raises(ValueError, match="no weight"):
        era_scores(history, None, None, weights.where(weights.index != weights.index[0]))
