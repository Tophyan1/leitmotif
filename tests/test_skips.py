import json

import pytest

from leitmotif import stats
from leitmotif.patterns import skip_shares
from leitmotif.playlists.cleanup import song_skips
from leitmotif.skips import early_skips

from .conftest import history_from, play


@pytest.fixture
def skipped_history(tmp_path):
    """Song a is 100 s long, b's length is unknown."""
    (tmp_path / "cache").mkdir()
    cache = {"spotify:track:a": {"duration_ms": 100_000, "external_ids": {}}}
    (tmp_path / "cache" / "tracks.json").write_text(json.dumps(cache), encoding="utf-8")
    return history_from(
        tmp_path,
        [
            play("2020-01-01T10:00:00Z", "a", ms=49_000, reason_end="fwdbtn"),  # false in the export, as until 2022
            play("2020-01-02T10:00:00Z", "a", ms=50_000, reason_end="fwdbtn"),  # half of it heard
            play("2020-01-03T10:00:00Z", "a", ms=1_000, reason_end="endplay", skipped=True),  # picked something else
            play("2020-01-04T10:00:00Z", "a", ms=1_000, reason_end="backbtn", skipped=True),
            play("2020-01-05T10:00:00Z", "b", ms=29_000, reason_end="fwdbtn"),
            play("2020-01-06T10:00:00Z", "b", ms=30_000, reason_end="fwdbtn"),
        ],
    )


def test_a_skip_is_the_forward_button_before_half_of_the_track(skipped_history):
    assert early_skips(skipped_history).tolist() == [True, False, False, False, True, False]


def test_every_feature_counts_the_same_skips(skipped_history):
    rates = stats.skip_rates(skipped_history, min_streams=1)
    assert rates.set_index("spotify_track_uri")["skips"].to_dict() == {"spotify:track:a": 1, "spotify:track:b": 1}
    assert len(stats.plays(skipped_history, exclude_skipped=True)) == 4
    assert skip_shares(skipped_history, min_plays=1)["All plays"].tolist() == [pytest.approx(2 / 6)]
    skips = song_skips(skipped_history)
    assert (skips["plays"] * skips["skipped"]).tolist() == [1, 1]
