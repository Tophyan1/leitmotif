import pandas as pd

from leitmotif.places import stays


def times(*visits):
    """Plays from (country, first day, number of days, plays a day)."""
    rows = [
        (pd.Timestamp(day, tz="UTC") + pd.Timedelta(hours=9 + n), country)
        for country, start, days, a_day in visits
        for day in pd.date_range(start, periods=days)
        for n in range(a_day)
    ]
    return pd.DataFrame(rows, columns=["started", "country"])


def found(*visits):
    return [("+".join(r.countries), f"{r.first:%m-%d}", f"{r.last:%m-%d}") for r in stays(times(*visits)).itertuples()]


HOME = ("AT", "2024-01-01", 200, 5)


def test_plays_from_home_do_not_end_a_stay():
    assert found(HOME, ("BE", "2024-02-01", 5, 3), ("BE", "2024-02-20", 2, 3)) == [("BE", "02-01", "02-21")]


def test_a_long_time_without_plays_from_there_does():
    visits = ("BE", "2024-02-01", 5, 3), ("BE", "2024-04-01", 5, 3)
    assert found(HOME, *visits) == [("BE", "02-01", "02-05"), ("BE", "04-01", "04-05")]


def test_a_few_plays_are_no_stay_and_do_not_cut_one():
    assert found(HOME, ("BE", "2024-02-01", 9, 3), ("DK", "2024-02-05", 1, 4)) == [("BE", "02-01", "02-09")]


def test_crossing_a_border_and_coming_back_is_one_stay():
    visits = ("GR", "2024-02-01", 4, 9), ("BG", "2024-02-05", 1, 12), ("GR", "2024-02-06", 3, 9)
    assert found(HOME, *visits) == [("GR+BG", "02-01", "02-08")]


def test_a_country_visited_twice_during_a_stay_is_listed_once():
    """And by all its plays: CZ has more than AT only with both visits."""
    visits = ("DE", "2024-02-01", 60, 3), ("CZ", "2024-02-05", 2, 10), ("AT", "2024-02-20", 3, 10)
    home = ("HU", "2024-01-01", 200, 5)
    assert found(home, *visits, ("CZ", "2024-03-20", 2, 10)) == [("DE+CZ+AT", "02-01", "03-31")]


def test_moving_on_is_another_stay():
    visits = ("GR", "2024-02-01", 4, 9), ("BE", "2024-02-05", 4, 9)
    assert found(HOME, *visits) == [("GR", "02-01", "02-04"), ("BE", "02-05", "02-08")]


def test_never_away():
    assert found(HOME) == []
