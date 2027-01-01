from leitmotif.playlists.found_in import found_in, years_found

from .conftest import history_from, names, play, plays


def test_songs_first_played_that_year_by_their_plays_since(tmp_path):
    records = [
        *plays("before", 12, 9, year=2022),
        *plays("before", 1, 20, year=2023),
        *plays("few", 2, 6, year=2023),
        *plays("later", 3, 5, year=2023),
        *plays("later", 1, 9, year=2024),  # plays of any year since count
        *plays("four", 4, 4, year=2023),
        *plays("next", 1, 9, year=2024),
    ]
    history = history_from(tmp_path, records)
    assert names(found_in(history, 2023)) == ["later", "few"]
    assert found_in(history, 2023)["plays"].tolist() == [14, 6]
    assert names(found_in(history, 2023, limit=1)) == ["later"]
    assert names(found_in(history, 2023, min_plays=1, limit=None)) == ["later", "few", "four"]
    assert years_found(history, length=2) == [2023]
    assert years_found(history, length=1) == [2024, 2023, 2022]


def test_at_most_five_songs_per_artist(tmp_path):
    """Also when counting whether a year has enough."""
    hooked = [r for n in range(7) for r in plays(f"h{n}", 1, 20 - n, "Hooked", 2023)]
    history = history_from(tmp_path, [*hooked, *plays("other", 1, 5, year=2023)])
    assert names(found_in(history, 2023)) == ["h0", "h1", "h2", "h3", "h4", "other"]
    assert years_found(history, length=6) == [2023] and years_found(history, length=7) == []


def test_a_short_play_is_not_the_first(tmp_path):
    history = history_from(tmp_path, [play("2022-05-01T10:00:00Z", "a", ms=5_000), *plays("a", 1, 5, year=2023)])
    assert names(found_in(history, 2022)) == []
    assert names(found_in(history, 2023)) == ["a"]
