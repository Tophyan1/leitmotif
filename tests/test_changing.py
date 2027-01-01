"""The rules for changing playlists, without the website; `web/test_playlists.py` has its answers there."""

import pytest
import requests

from leitmotif.eras import save_eras
from leitmotif.playlists.changing import NoSuchPlaylist, ProjectPlaylists
from leitmotif.playlists.registry import RegisteredPlaylist, era_source, load_registry, save_registry
from leitmotif.playlists.writing import StoppedPartway
from leitmotif.songs import merge_releases

from .conftest import era, history_from, play, plays
from .fakes import FakeSpotify

NEW_ERA = "new:era:detected:2024-02-01"


@pytest.fixture
def files(tmp_path):
    """Two eras, of which the first has a playlist, "p1"."""
    eras_file, registry = tmp_path / "eras.toml", tmp_path / "playlists.toml"
    save_eras([era("January", "2024-01-01", "2024-02-01"), era("February", "2024-02-01", "2024-03-01")], eras_file)
    save_registry([RegisteredPlaylist("January", "p1", "era", era_source(eras_file, "January"))], registry)
    return eras_file, registry


@pytest.fixture
def playlists(tmp_path, files):
    music = merge_releases(history_from(tmp_path, [*plays("a", 1, 5), *plays("b", 2, 5)]))
    eras_file, registry = files
    weights = music["ms_played"] * 0 + 1.0
    return ProjectPlaylists(music, weights, str, {"detected": eras_file}, registry, tmp_path / "checks.json")


@pytest.fixture
def account(monkeypatch):
    found = FakeSpotify({"p1": ["spotify:track:old"]}, ignore_private=True)
    monkeypatch.setattr("leitmotif.playlists.changing.spotify_client", found.client)
    return found


def test_an_update_writes_what_the_check_showed_once(playlists, account):
    found = playlists.check("p1")
    assert (found.added, [one.uri for one in found.removed]) == (["spotify:track:a"], ["spotify:track:old"])
    assert account.writes == [] and playlists.checks() == {"p1": found}
    done = playlists.update("p1", found.checked)
    assert account.uris("p1") == done.found == ["spotify:track:a"]
    for checked in (found.checked, done.checked):
        with pytest.raises(ValueError, match=r"last check any more|up to date already"):
            playlists.update("p1", checked)
    assert len(account.writes) == 1


def test_a_stopped_update_says_what_to_do_and_why(playlists, account):
    found, problem = playlists.check("p1"), requests.ConnectionError("offline")
    account.fail(problem, "PUT .*/items")
    with pytest.raises(StoppedPartway, match="Check it again") as raised:
        playlists.update("p1", found.checked)
    assert raised.value.__cause__ is problem
    assert playlists.checks()["p1"].expected == []  # it doesn't hold any more


def test_a_playlist_is_made_once_and_only_as_shown(playlists, account, files):
    shown = playlists.built(playlists.possible_one(NEW_ERA).entry)
    assert (shown.entry.name, shown.uris) == ("February", ["spotify:track:b"])
    with pytest.raises(ValueError, match="other songs"):
        playlists.make(NEW_ERA, "another version")
    assert account.writes == []
    made = playlists.make(NEW_ERA, shown.version)
    assert account.uris(made.id) == shown.uris and load_registry(files[1])[-1] == made
    assert playlists.possible_one(NEW_ERA).made == made
    with pytest.raises(ValueError, match="made already"):
        playlists.make(NEW_ERA, shown.version)
    assert len(account.created) == 1


def test_only_playlists_of_this_project(playlists, account):
    for ask in (playlists.registered, playlists.check, playlists.possible_one):
        with pytest.raises(NoSuchPlaylist):
            ask("somebody's")
    assert account.writes == []


def test_only_the_last_check_can_be_used(playlists, account, monkeypatch):
    times = iter(["2024-03-01T10:00", "2024-03-01T10:05"])
    monkeypatch.setattr("leitmotif.playlists.checking.now", lambda: next(times))
    first, second = playlists.check("p1"), playlists.check("p1")  # the first is still open in another tab
    with pytest.raises(ValueError, match="last check any more"):
        playlists.update("p1", first.checked)
    assert account.writes == []
    playlists.update("p1", second.checked)


def test_a_new_playlist_counts_as_public_until_it_is_private(playlists, account):
    made = playlists.make(NEW_ERA, playlists.built(playlists.possible_one(NEW_ERA).entry).version)
    assert playlists.check(made.id).public
    account.private.add(made.id)
    assert not playlists.check(made.id).public


GOT_AWAY = "new:got_away"


@pytest.fixture
def dealing(tmp_path, files):
    """60 songs that got away in 2022, and something else since."""
    old = [
        play(f"2022-0{month}-{1 + n % 28:02}T{n % 24:02}:00:00Z", f"s{n}", artist=f"Artist {n}")
        for month in (3, 4, 5)
        for n in range(60)
    ]
    music = merge_releases(history_from(tmp_path, [*old, *plays("a", 1, 5), *plays("b", 2, 5)]))
    weights = music["ms_played"] * 0 + 1.0
    return ProjectPlaylists(music, weights, str, {"detected": files[0]}, files[1], tmp_path / "checks.json")


def test_new_songs_are_dealt_here_and_only_an_update_writes_them(dealing, account, files):
    shown = dealing.built(dealing.possible_one(GOT_AWAY).entry)
    assert len(shown.uris) == 50
    made = dealing.make(GOT_AWAY, shown.version)
    assert list(load_registry(files[1])[-1].songs) == shown.uris == account.uris(made.id)
    writes = len(account.writes)

    dealing.deal(made.id, shown.version)
    with pytest.raises(ValueError, match="other songs by now"):
        dealing.deal(made.id, shown.version)  # pressed twice
    new = dealing.registered(made.id)
    assert len(new.uris) == 10 and not set(new.uris) & set(shown.uris)
    assert list(new.entry.dealt) == shown.uris and load_registry(files[1])[0].id == "p1"
    assert dealing.checks()[made.id].expected != new.uris  # so the last check is outdated
    assert account.uris(made.id) == shown.uris and len(account.writes) == writes

    dealing.update(made.id, dealing.check(made.id).checked)
    assert account.uris(made.id) == new.uris
    assert dealing.registered(made.id).uris == new.uris  # the update kept what was dealt


def test_dealt_songs_stay_when_they_are_played_again(dealing, account, files, tmp_path):
    made = dealing.make(GOT_AWAY, dealing.built(dealing.possible_one(GOT_AWAY).entry).version)
    later = merge_releases(history_from(tmp_path, plays("a", 1, 5)))  # where none of them got away
    weights = later["ms_played"] * 0 + 1.0
    after = ProjectPlaylists(later, weights, str, {"detected": files[0]}, files[1], tmp_path / "checks.json")
    assert after.registered(made.id).uris == list(made.songs)
    with pytest.raises(ValueError, match="no other songs"):
        after.deal(made.id, after.registered(made.id).version)


def test_only_a_dealt_playlist_gets_new_songs(playlists, files):
    with pytest.raises(ValueError, match="isn't dealt"):
        playlists.deal("p1", playlists.registered("p1").version)


def test_a_playlist_for_each_year_with_enough_songs(tmp_path, files):
    records = [
        r
        for year, count in ((2023, 50), (2024, 49))
        for n in range(count)
        for r in plays(f"y{year}s{n}", 1, 5, year=year)
    ]
    music = merge_releases(history_from(tmp_path, records))
    weights = music["ms_played"] * 0 + 1.0
    playlists = ProjectPlaylists(music, weights, str, {"detected": files[0]}, files[1], tmp_path / "checks.json")
    found = [one for one in playlists.possible() if one.entry.kind == "found"]
    assert [(one.entry.id, one.entry.name) for one in found] == [("new:found:2023", "Found in 2023")]
    assert "first played in 2023" in found[0].description and len(playlists.built(found[0].entry).uris) == 50


LIFE = "new:life"


@pytest.fixture
def life(tmp_path):
    """Five eras with 11 songs each, of 50 places; "s1x10" is the least played of the first era, and so on."""
    eras_file = tmp_path / "eras.toml"
    save_eras([era(f"E{n}", f"2024-0{n}-01", f"2024-0{n + 1}-01") for n in range(1, 6)], eras_file)
    records = [r for n in range(1, 6) for song in range(11) for r in plays(f"s{n}x{song}", n, 25 - song)]
    music = merge_releases(history_from(tmp_path, records))
    registry, checks = tmp_path / "playlists.toml", tmp_path / "checks.json"
    return ProjectPlaylists(music, music["ms_played"] * 0 + 1.0, str, {"detected": eras_file}, registry, checks)


def test_a_life_in_songs_that_can_all_be_played(life, account, tmp_path):
    gone, back = "spotify:track:s1x0", "spotify:track:s1x10"
    account.unavailable = {gone}
    first = life.built(life.possible_one(LIFE).entry)
    assert len(first.uris) == 50 and gone in first.uris and back not in first.uris
    with pytest.raises(ValueError, match="First ask Spotify"):
        life.make(LIFE, first.version)
    assert account.looked_up == [] and account.writes == []

    life.find_playable(LIFE)
    shown = life.built(life.possible_one(LIFE).entry)
    assert set(first.uris) ^ set(shown.uris) == {gone, back} and not life.must_ask(shown)
    asked = [uri for batch in account.looked_up for uri in batch]
    assert sorted(asked) == sorted({*first.uris, *shown.uris}) and account.writes == []  # each once
    made = life.make(LIFE, shown.version)
    assert account.uris(made.id) == shown.uris
    assert load_registry(tmp_path / "playlists.toml")[0].left_out == (gone,)

    account.unavailable = {"spotify:track:s2x0"}  # the other one came back
    check = life.check(made.id)
    assert set(check.added) == {gone, "spotify:track:s2x10"}
    assert {one.uri for one in check.removed} == {back, "spotify:track:s2x0"}
    life.update(made.id, check.checked)
    assert account.uris(made.id) == life.registered(made.id).uris
    with pytest.raises(ValueError, match="nothing to ask"):
        life.find_playable(LIFE)


def test_if_the_songs_changed_spotify_is_asked_again(life, account, tmp_path):
    life.find_playable(LIFE)
    assert not life.must_ask(life.built(life.possible_one(LIFE).entry))
    later = [era(f"E{n}", f"2024-0{n}-01", f"2024-0{n + 1}-01") for n in range(2, 6)]
    save_eras([era("E1", "2024-01-20", "2024-02-01"), *later], tmp_path / "eras.toml")
    now = life.built(life.possible_one(LIFE).entry)
    with pytest.raises(ValueError, match="First ask Spotify"):
        life.make(LIFE, now.version)


def test_other_playlists_keep_what_cannot_be_played(playlists, account):
    account.unavailable = {"spotify:track:a", "spotify:track:b"}
    assert playlists.check("p1").wanted == ["spotify:track:a"]
    assert not playlists.must_ask(playlists.built(playlists.possible_one(NEW_ERA).entry))
    with pytest.raises(ValueError, match="nothing to ask"):
        playlists.find_playable(NEW_ERA)
