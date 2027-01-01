"""Defaults that were chosen on purpose, by A/B tests or by the owner.

Changing one changes playlists or eras without an error, so it should be a decision: update this file and its ADR, if it
has one, together.
"""

from inspect import signature

import pytest

from leitmotif import era_ranking, scoring
from leitmotif.detection.coherent_eras import coherent_eras, similarity_matrix, weekly_profiles
from leitmotif.detection.runs import DetectionParams
from leitmotif.playlists import evergreens, found_in, got_away, life_in_songs, long_obsessions, rediscover, seasonal


def defaults(function, *names):
    return tuple(signature(function).parameters[name].default for name in names)


def test_play_weights():  # ADR 0002
    assert scoring.SHUFFLE_FACTOR == 0.7
    assert scoring.START_WEIGHTS == {
        "backbtn": 2.0,
        "clickrow": 1.5,
        "playbtn": 1.0,
        "trackdone": 1.0,
        "fwdbtn": 1.0,
        "appload": 1.0,
        "remote": 0.5,
        "unknown": 1.0,
        "trackerror": 0.5,
    }


def test_era_scores():  # ADRs 0002, 0003 and 0009
    names = ("pseudocount", "max_lift", "volume", "burst_days")
    assert defaults(scoring.era_scores, *names) == (5.0, 10.0, "burst", 7)
    assert defaults(era_ranking.era_ranking, "limit", "ranking", "keep_share") == (100, "score", 0.15)


def test_era_detection():  # ADR 0004
    chosen = DetectionParams(bar=0.5, min_weeks=12, smooth_weeks=8, min_plays=20.0, by="track", weighted=True)
    assert DetectionParams() == chosen
    assert defaults(coherent_eras, "bar", "min_weeks", "smooth_weeks", "min_plays") == (0.5, 12, 8, 20.0)
    assert defaults(similarity_matrix, "smooth_weeks", "min_plays") == (8, 20.0)
    assert defaults(weekly_profiles, "by") == ("track",)


def test_rediscover():  # ADR 0005
    names = ("months", "max_recent_share", "max_per_artist", "limit")
    assert defaults(rediscover.rediscover_ranking, *names) == (6, 0.1, 2, 50)


def test_evergreens():  # ADR 0006
    names = ("min_era_plays", "min_era_share", "alive_months", "max_per_artist", "limit")
    assert defaults(evergreens.evergreen_ranking, *names) == (3.0, 0.25, 12, 2, 75)


def test_long_obsessions():
    assert (long_obsessions.DAYS, long_obsessions.MIN_BURST) == (90, 30.0)


def test_seasonal():
    names = ("min_years", "min_year_plays", "min_lift", "max_per_artist", "limit")
    assert defaults(seasonal.seasonal_ranking, *names) == (2, 2.0, 1.2, 2, 50)


def test_found_in():
    assert defaults(found_in.found_in, "min_plays", "max_per_artist", "limit") == (5, 5, 50)


def test_life_in_songs():
    assert defaults(life_in_songs.life_in_songs, "limit", "min_eras") == (50, 5)


def test_got_away():  # ADR 0017
    assert (got_away.MIN_PLAYS, got_away.MAX_PLAYS, got_away.MIN_DAYS) == (3, 12, 3)
    assert (got_away.HEARD, got_away.MAX_SKIPPED, got_away.QUIET_MONTHS) == (0.8, 0.2, 12)
    assert (got_away.PLAYLIST_LENGTH, got_away.MAX_PER_ARTIST) == (50, 2)


@pytest.mark.parametrize(
    ("season", "months"),
    [
        ("Spring", (3, 4, 5)),
        ("Summer", (6, 7, 8)),
        ("Autumn", (9, 10, 11)),
        ("Winter", (12, 1, 2)),
        ("December", (12,)),
    ],
)
def test_seasons(season, months):
    assert seasonal.SEASONS[season] == months
