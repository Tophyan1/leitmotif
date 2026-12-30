from leitmotif.web.library import Library

from .conftest import history_from, play, plays


def library_of(tmp_path, records):
    return Library(history_from(tmp_path, records), {})


def test_the_top_cover_is_that_of_the_first_song_in_the_list(tmp_path, monkeypatch):
    library = library_of(tmp_path, plays("a", 1, 9) + plays("b", 1, 5) + plays("b", 2, 5))
    monkeypatch.setattr(library, "cover_address", lambda uri: f"/covers/{uri[-1]}")
    calendar = library.calendar()
    assert [library.top_cover(calendar.period(text)) for text in ("2024-01", "2024-02", "all")] == [
        "/covers/a",
        "/covers/b",
        "/covers/b",
    ]
    assert library.top_cover(calendar.period("2023")) is None


def test_shared_results_are_worked_out_once(tmp_path):
    library = library_of(tmp_path, [*plays("a", 1, 25), play("2024-01-26T10:00:00Z", "a", ms=5_000)])
    assert len(library.song_plays) == 25 and len(library.skipped) == 26
    assert library.song_plays is library.song_plays and library.sessions is library.sessions
