import datetime as dt

import pandas as pd
import pytest

from leitmotif.periods import DAY, Calendar, PeriodError, era_id

from .conftest import era


def day(text):
    return dt.date.fromisoformat(text)


CALENDAR = Calendar(
    first=day("2021-06-01"),
    last=day("2024-10-28"),
    regular=day("2022-01-01"),
    era_sets={
        "detected": [
            era("Two", "2022-07-01", "2023-01-01", description="Second"),
            era("One", "2022-01-01", "2022-07-01"),
            era("Gap", "2023-01-01", "2023-02-01", kind="quiet"),
        ]
    },
)


@pytest.mark.parametrize(
    "text, label, start, end",
    [
        ("all", "All time", "2021-06-01", "2024-10-29"),
        ("2023", "2023", "2023-01-01", "2024-01-01"),
        ("2024-02", "February 2024", "2024-02-01", "2024-03-01"),
        ("2023-12", "December 2023", "2023-12-01", "2024-01-01"),
        ("era:detected:2022-07-01", "Two", "2022-07-01", "2023-01-01"),
        ("2024-01-05..2024-02-01", "5 Jan 2024 – 1 Feb 2024", "2024-01-05", "2024-02-02"),
        ("2024-01-05..2024-01-05", "5 Jan 2024", "2024-01-05", "2024-01-06"),
    ],
)
def test_period(text, label, start, end):
    period = CALENDAR.period(text)
    assert (period.id, period.label, period.start, period.end) == (text, label, day(start), day(end))


@pytest.mark.parametrize(
    "text",
    [
        *("", "x", "20", "0000", "9999", "2024-13", "2024-1", "2024\n", "20240101..20240201"),
        *("era:", "era:detected", "era:detected:2022-07-02", "era:other:2022-07-01", "era:detected:2023-01-01"),
        *("..", "2024-01-01..", "2024-02-01..2024-01-01", "2024-01-01..2024-02-30", "2024-01-01..9999-12-31"),
    ],
)
def test_no_such_period(text):
    with pytest.raises(PeriodError):
        CALENDAR.period(text)


def test_the_start_is_included_and_the_end_is_not():
    times = pd.Series(
        pd.to_datetime(["2022-12-31 23:59:59", "2023-01-01", "2023-12-31 23:59:59", "2024-01-01"], format="ISO8601")
    )
    assert CALENDAR.period("2023").contains(times).tolist() == [False, True, True, False]


@pytest.mark.parametrize(
    "text, before, after",
    [
        ("2023", "2022", "2024"),
        ("2021", None, "2022"),
        ("2024", "2023", None),
        ("2024-01", "2023-12", "2024-02"),
        ("2024-10", "2024-09", None),
        ("era:detected:2022-01-01", None, "era:detected:2022-07-01"),
        ("era:detected:2022-07-01", "era:detected:2022-01-01", None),
        ("all", None, None),
        ("2023-01-01..2023-12-31", None, None),
    ],
)
def test_neighbours(text, before, after):
    found = CALENDAR.neighbours(CALENDAR.period(text))
    assert tuple(period and period.id for period in found) == (before, after)


def test_the_days_around_a_day():
    first, last = CALENDAR.first, CALENDAR.last
    before, after = CALENDAR.neighbours(CALENDAR.period(f"{first}..{first}"))
    assert before is None and after.start == first + DAY and after.one_day
    before, after = CALENDAR.neighbours(CALENDAR.period(f"{last}..{last}"))
    assert before.start == last - DAY and after is None
    assert CALENDAR.compared_with(before) is None


def test_names_and_descriptions_made_for_playlists_are_shortened():
    numbered = era("Era 04 · Club", "2022-01-01", "2022-07-01", description="Jan 2022 – Jul 2022 · Disco")
    calendar = Calendar(CALENDAR.first, CALENDAR.last, CALENDAR.regular, {"detected": [numbered]})
    assert [(p.label, p.description) for p in calendar.eras("detected")] == [("Club", "Disco")]


def compared(text):
    period = CALENDAR.compared_with(CALENDAR.period(text))
    return period and (period.label, str(period.start), str(period.end))


def test_compared_with_the_period_before():
    assert compared("2023") == ("2022", "2022-01-01", "2023-01-01")
    assert compared("era:detected:2022-07-01") == ("One", "2022-01-01", "2022-07-01")
    assert compared("all") is None


def test_an_unfinished_year_is_compared_with_as_many_days():
    label, start, end = compared("2024")
    assert (label, start) == ("the same days of 2023", "2023-01-01")
    assert day(end) - day(start) == dt.timedelta(days=302)  # 1 January to 28 October 2024
    assert compared("2024-10") == ("the same days of September 2024", "2024-09-01", "2024-09-29")


def test_no_comparison_with_a_time_before_regular_listening():
    assert compared("2022") is None and compared("2022-01") is None


def test_a_period_says_which_eras_it_is_from_and_whether_it_was_cut():
    era_of = CALENDAR.period(era_id("detected", day("2022-07-01")))
    assert (era_of.label, era_of.era_set, era_of.shortened) == ("Two", "detected", False)
    assert [CALENDAR.period(text).era_set for text in ("all", "2023", "2024-01-05..2024-02-01")] == [None] * 3
    assert [CALENDAR.compared_with(CALENDAR.period(text)).shortened for text in ("2023", "2024")] == [False, True]


def test_two_sets_can_have_an_era_that_starts_on_the_same_day():
    sets = {name: [era(name.title(), "2022-01-01", "2022-07-01")] for name in ("detected", "life")}
    calendar = Calendar(CALENDAR.first, CALENDAR.last, CALENDAR.regular, sets)
    life = calendar.period("era:life:2022-01-01")
    assert (life.label, life.era_set) == ("Life", "life")
    assert calendar.neighbours(life) == (None, None)
