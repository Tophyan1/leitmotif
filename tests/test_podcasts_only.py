"""An export can have no music at all, e.g. of someone who only listens to podcasts."""

import pytest

from leitmotif import patterns
from leitmotif.charts import heatmap
from leitmotif.detection.runs import load_run, run_detection
from leitmotif.history_page import history_data
from leitmotif.localtime import local_times
from leitmotif.playlists.rediscover import rediscover_ranking

from .conftest import WINTER_SPRING_GAP, history_from, play


@pytest.fixture
def podcasts(tmp_path):
    return history_from(tmp_path, [play(f"2024-01-{day:02}T10:00:00Z", episode="e") for day in range(1, 29)])


def test_no_eras_are_found(podcasts, tmp_path):
    run = run_detection(podcasts, None, runs_dir=tmp_path / "runs")
    assert run.eras == [] and run.data["music_plays"] == 0
    assert load_run(run.path).eras == []


def test_nothing_to_rediscover(podcasts):
    assert rediscover_ranking(podcasts, WINTER_SPRING_GAP).empty


def test_hours_are_empty(podcasts):
    by_weekday = patterns.plays_by_hour(podcasts)
    assert by_weekday.shape == (7, 24) and by_weekday.to_numpy().sum() == 0
    assert "Not enough listening" in heatmap(by_weekday)
    assert patterns.plays_by_hour(podcasts, rows="year").empty
    assert list(local_times(podcasts.iloc[:0])) == ["started", "country", "zone", "local"]


def test_history_page_says_there_is_no_music(podcasts):
    with pytest.raises(ValueError, match="No music"):
        history_data(podcasts, {"Eras": WINTER_SPRING_GAP})
