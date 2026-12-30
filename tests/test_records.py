import datetime as dt

import pytest

from leitmotif.discovery import song_plays
from leitmotif.records import records
from leitmotif.sessions import sessions

from .conftest import history_from, play, plays

FIRST = dt.date(2023, 1, 1)


def found(tmp_path, items, start="2024-01-01", end="2025-01-01", regular=FIRST):
    history = history_from(tmp_path, items)
    dates = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    return {r.kind: r for r in records(song_plays(history), sessions(history), *dates, regular)}


def at(time, track, artist="A", ms=180_000):
    return play(f"2024-{time}:00Z", track, ms=ms, artist=artist)


def test_a_day_with_the_most(tmp_path):
    quiet = [at("03-01T10:00", "a"), at("03-02T10:00", "a")]
    busy = [at(f"03-05T10:{n * 4:02}", track, artist) for n, (track, artist) in enumerate(["bB", "bB", "bB", "cC"])]
    short = [at("03-05T12:00", "d", ms=29_999)]
    best = found(tmp_path, quiet + busy + short)
    day = dt.date(2024, 3, 5)
    assert (best["day"].value, best["day"].first, best["day"].uri) == (12, day, "spotify:track:b")
    assert (best["song_day"].value, best["song_day"].uri) == (3, "spotify:track:b")
    assert (best["in_a_row"].value, best["in_a_row"].equalled) == (3, 0)
    assert (best["artist_day"].value, best["artist_day"].artist) == (9, "B")
    assert (best["songs"].value, best["artists"].value) == (2, 2)
    assert best["session"].value == pytest.approx(12)
    assert "month" not in best  # there is only one


def test_the_busiest_week_and_month_stay_in_the_period(tmp_path):
    items = plays("a", 1, 7) + plays("a", 2, 28)
    best = found(tmp_path, items, "2024-01-03", "2024-02-28")
    assert (best["month"].first, best["month"].last) == (dt.date(2024, 2, 1), dt.date(2024, 2, 27))
    assert best["week"].first == dt.date(2024, 2, 5) and best["week"].last == dt.date(2024, 2, 11)


def test_streaks_breaks_and_comebacks(tmp_path):
    items = [*plays("a", 1, 3), play("2023-06-01T10:00:00Z", "z"), *plays("b", 3, 3), at("03-20T10:00", "z")]
    best = found(tmp_path, items)
    assert (best["streak"].value, best["streak"].first, best["streak"].equalled) == (3, dt.date(2024, 1, 1), 1)
    assert (best["break"].first, best["break"].last) == (dt.date(2024, 1, 4), dt.date(2024, 2, 29))
    assert best["break"].value == 57
    comeback = best["comeback"]  # also from before the period
    assert (comeback.first, comeback.last) == (dt.date(2023, 6, 1), dt.date(2024, 3, 20))
    assert comeback.uri == "spotify:track:z" and comeback.value == 293


def test_a_break_is_cut_at_the_period(tmp_path):
    items = plays("a", 1, 3) + plays("a", 6, 1)
    best = found(tmp_path, items, "2024-02-01", "2024-07-01")
    assert (best["break"].first, best["break"].last) == (dt.date(2024, 2, 1), dt.date(2024, 5, 31))
    regular = dt.date(2024, 6, 1)  # before are only stray plays
    assert "break" not in found(tmp_path, items, regular=regular)


def test_new_songs_count_after_a_year(tmp_path):
    items = [*plays("old", 1, 25, year=2023), at("02-01T10:00", "n1"), at("02-01T11:00", "n2"), at("02-02T10:00", "n3")]
    items.append(at("02-01T12:00", "old"))  # isn't new any more
    best = found(tmp_path, items)
    assert (best["new_songs"].value, best["new_songs"].first) == (2, dt.date(2024, 2, 1))
    assert "new_songs" not in found(tmp_path, items, "2023-01-01", "2024-01-01")


def test_the_first_and_quickest_song_to_100_plays(tmp_path):
    def hourly(track, start, count):
        times = [dt.datetime.fromisoformat(start) + dt.timedelta(hours=n) for n in range(count)]
        return [play(f"{time:%Y-%m-%dT%H:%M:%S}Z", track) for time in times]

    known = hourly("known", "2022-01-01T00:10", 100)  # quicker than all, but maybe known before the history starts
    slow = hourly("slow", "2023-06-01T00:10", 99) + hourly("slow", "2024-02-01T00:10", 3)
    quick = hourly("quick", "2024-03-01T00:20", 100) + hourly("almost", "2024-03-01T00:30", 99)
    items = known + slow + quick

    best = found(tmp_path, items)
    first, quickest = best["first_100"], best["quickest_100"]
    assert (first.uri, first.first, first.last) == ("spotify:track:slow", dt.date(2023, 6, 1), dt.date(2024, 2, 1))
    assert first.value == 245  # its plays from before the period count
    assert (quickest.uri, quickest.first, quickest.value) == ("spotify:track:quick", dt.date(2024, 3, 1), 4)
    assert (quickest.next.uri, quickest.next.value) == ("spotify:track:slow", 245)
    assert quickest.last == dt.date(2024, 3, 5)

    ever = found(tmp_path, items, "2022-01-01")
    assert (ever["first_100"].uri, ever["quickest_100"].uri) == ("spotify:track:known", "spotify:track:quick")
    alone = found(tmp_path, items, "2024-03-01")
    assert alone["first_100"].uri == "spotify:track:quick" and "quickest_100" not in alone
    assert "first_100" not in found(tmp_path, items, "2023-01-01", "2024-01-01")


def test_no_records_without_music(tmp_path):
    assert found(tmp_path, plays("a", 1, 3), "2025-01-01", "2026-01-01") == {}


def test_the_next_best(tmp_path):
    day = [at(f"03-05T10:{n * 4:02}", "b", "B") for n in range(5)]
    next_day = [at(f"03-06T10:{n * 4:02}", "c", "C") for n in range(3)]
    best = found(tmp_path, [*plays("a", 1, 3), *day, *next_day])
    second = best["song_day"].next
    assert (best["song_day"].value, second.value, second.uri, second.first) == (
        5, 3, "spotify:track:c", dt.date(2024, 3, 6),
    )  # fmt: skip
    assert second.next is None
    assert (best["day"].value, best["day"].next.value, best["day"].next.uri) == (15, 9, "spotify:track:c")
    assert (best["artist_day"].next.artist, best["session"].next.artist) == ("C", "C")
    assert (best["streak"].value, best["streak"].next.value) == (3, 2)
    assert best["break"].next is None  # only one was long enough
    assert best["month"].next.first == dt.date(2024, 1, 1)


def test_an_equalled_record_has_no_next_best(tmp_path):
    items = [at(f"03-0{day}T10:{n * 4:02}", "b") for day in (1, 4) for n in range(3)]
    best = found(tmp_path, [*items, at("03-08T10:00", "c")])["song_day"]
    assert (best.value, best.equalled, best.next) == (3, 1, None)
