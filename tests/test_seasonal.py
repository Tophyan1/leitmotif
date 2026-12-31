import pytest

from leitmotif.playlists.refresh import playlist_tracks_for
from leitmotif.playlists.registry import RegisteredPlaylist
from leitmotif.playlists.seasonal import SEASONS, seasonal_ranking

from .conftest import history_from, names, plays


def filler(years, count=4):
    """A different song every month, so that listening is spread evenly over the year."""
    return [r for y in years for m in range(1, 13) for r in plays(f"fill{y}-{m}", m, count, year=y)]


@pytest.fixture
def history(tmp_path):
    records = [
        *filler((2022, 2023, 2024)),
        *[r for y in (2022, 2023, 2024) for r in plays("summer", 7, 8, year=y)],
        *plays("one-summer", 7, 25, year=2023),
        *[r for y in (2022, 2023) for m in range(1, 13) for r in plays("always", m, 4, year=y)],
        *[r for y in (2022, 2023) for r in plays("newyear", 1, 8, year=y)],
        *plays("newyear", 12, 8, year=2022),
    ]
    return history_from(tmp_path, records)


def test_keeps_songs_that_come_back_in_the_season(history):
    ranking = seasonal_ranking(history, SEASONS["Summer"])
    assert names(ranking) == ["summer"]  # not the one-summer obsession, nor the song played all year
    assert ranking["years"].tolist() == [[2022, 2023, 2024]]
    assert ranking["season_share"].tolist() == [1.0]
    assert "one-summer" in names(seasonal_ranking(history, SEASONS["Summer"], min_years=1))


def test_a_year_needs_enough_weighted_plays(history):
    assert names(seasonal_ranking(history, SEASONS["Summer"], min_year_plays=9)) == []
    half = history["ms_played"] * 0 + 0.2
    assert names(seasonal_ranking(history, SEASONS["Summer"], half)) == []


def test_winter_crosses_new_year(history):
    ranking = seasonal_ranking(history, SEASONS["Winter"])
    assert names(ranking) == ["newyear"]
    assert ranking["years"].tolist() == [[2021, 2022]]  # January 2022 is winter 2021; Dec 2022 + Jan 2023 is one


def test_missing_months_do_not_look_seasonal(tmp_path):
    # Listening only in summer months: every song is "all summer", so none stands out.
    records = [r for y in (2022, 2023) for m in (6, 7, 8) for s in "ab" for r in plays(s, m, 8, year=y)]
    ranking = seasonal_ranking(history_from(tmp_path, records), SEASONS["Summer"], min_lift=0)
    assert ranking["lift"].tolist() == pytest.approx([1.0, 1.0])


def test_limits_songs_per_artist_and_length(tmp_path):
    songs = [
        r for i, n in enumerate((9, 8, 7)) for y in (2022, 2023) for r in plays(f"s{i}", 7, n, artist="Same", year=y)
    ]
    history = history_from(tmp_path, [*filler((2022, 2023)), *songs])
    assert names(seasonal_ranking(history, (7,))) == ["s0", "s1"]
    assert names(seasonal_ranking(history, (7,), max_per_artist=None)) == ["s0", "s1", "s2"]
    assert names(seasonal_ranking(history, (7,), limit=1)) == ["s0"]


@pytest.mark.parametrize("months", [(), (0, 1), (12, 13)])
def test_rejects_bad_months(history, months):
    with pytest.raises(ValueError, match="Months must be"):
        seasonal_ranking(history, months)


def test_registry_builds_seasonal_playlists(history):
    assert playlist_tracks_for(RegisteredPlaylist("Summers", "id", "seasonal", "Summer"), history) == [
        "spotify:track:summer"
    ]
    with pytest.raises(KeyError):
        playlist_tracks_for(RegisteredPlaylist("Monsoons", "id", "seasonal", "Monsoon"), history)
