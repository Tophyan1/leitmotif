import pytest

from leitmotif.playlists.checking import OnSpotify, check_playlist, load_checks, save_check

from .conftest import history_from, play
from .fakes import FakeSpotify


def uri(track):
    return f"spotify:track:{track}"


@pytest.fixture
def history(tmp_path):
    """Two releases of song a (a2 played most), and b and c."""
    second = [play(f"2024-01-0{day}T10:00:00Z", "a2") | {"master_metadata_track_name": "Song a"} for day in (1, 2)]
    return history_from(tmp_path, [*second, *(play("2024-01-05T10:00:00Z", track) for track in "abc")])


def checked(history, there, expected, unavailable=()):
    account = FakeSpotify({"p": [(uri(track), f"Song {track}", "Artist A") for track in there]})
    account.unavailable = [uri(track) for track in unavailable]
    song_of = {uri("a2"): uri("a")}
    return check_playlist(account, "p", [uri(track) for track in expected], history, lambda one: song_of.get(one, one))


def test_the_same_songs_in_the_same_order(history):
    found = checked(history, "abc", "abc")
    assert (found.added, found.removed, found.replaced, found.reordered) == ([], [], [], False)


def test_added_removed_and_reordered(history):
    found = checked(history, "xba", "abc")
    assert (found.added, found.removed) == ([uri("c")], [OnSpotify(uri("x"), "Song x", "Artist A")])
    assert found.reordered


def test_another_release_of_a_song_is_replaced(history):
    found = checked(history, "abc", ["a2", "b", "c"])
    assert found.replaced == [(OnSpotify(uri("a"), "Song a", "Artist A"), uri("a2"))]
    assert (found.added, found.removed, found.reordered) == ([], [], False)


def test_releases_that_cannot_be_played_are_not_wanted(history):
    found = checked(history, ["a2", "b"], "ab", unavailable="a")
    assert (found.expected, found.wanted) == ([uri("a"), uri("b")], [uri("a2"), uri("b")])
    assert (found.added, found.removed, found.replaced) == ([], [], [])


def test_checks_are_kept(history, tmp_path):
    file = tmp_path / "checks.json"
    assert load_checks(file) == {}
    one, two = checked(history, "xa", ["a2", "b"]), checked(history, "ab", "ab")
    save_check("one", one, file)
    save_check("two", two, file)
    assert load_checks(file) == {"one": one, "two": two}


@pytest.mark.parametrize("text", ["", "[]", '{"p": {"other": 1}}', '{"p": 1}'])
def test_a_broken_file_counts_as_no_checks(tmp_path, text):
    file = tmp_path / "checks.json"
    file.write_text(text, encoding="utf-8")
    assert load_checks(file) == {}
