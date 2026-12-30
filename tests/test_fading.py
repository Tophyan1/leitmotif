import pandas as pd
import pytest

from leitmotif.fading import fate, later, year_after

END = pd.Timestamp("2023-01-08")


def test_months_of_30_days_from_the_end_of_the_best_week():
    days = [-1, 0, 29, 30, 359, 360]
    started = pd.Series([END + pd.Timedelta(days=day, hours=1) for day in days])
    assert year_after(started, END) == [2, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1]


def test_no_plays_after():
    assert year_after(pd.Series([END - pd.Timedelta(days=1)]), END) == [0] * 12


@pytest.mark.parametrize(("plays", "group"), [(0, "burnt"), (5, "burnt"), (6, "faded"), (11, "faded"), (12, "stayed")])
def test_only_the_second_half_of_the_year_counts(plays, group):
    months = [50] * 6 + [0, plays, 0, 0, 0, 0]
    assert later(months) == plays
    assert fate(months) == group
