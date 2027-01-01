import datetime as dt

import pandas as pd
import pytest
import requests

from leitmotif.eras import save_eras
from leitmotif.paths import DATA_DIR
from leitmotif.playlists.reading import own_playlists
from leitmotif.playlists.refresh import NotRegistered, create_registered_playlist, refresh_playlists
from leitmotif.playlists.registry import (
    RegisteredPlaylist,
    era_source,
    find_registered,
    load_registry,
    register,
    register_era_playlists,
    save_registry,
)

from .conftest import era, history_from, plays
from .fakes import FakeSpotify

JANUARY = dt.date(2024, 1, 1), dt.date(2024, 2, 1)


def test_registry_roundtrip(tmp_path):
    path = tmp_path / "playlists.toml"
    assert load_registry(path) == []
    entries = [
        RegisteredPlaylist("Era 01 · Cannons", "id1", "era", "detected-eras.toml#Era 01 · Cannons"),
        RegisteredPlaylist("Rediscover", "id2", "rediscover"),
    ]
    save_registry(entries, path)
    assert load_registry(path) == entries


def test_register_replaces_by_id_or_source():
    a = RegisteredPlaylist("A", "id1", "era", "eras.toml#A")
    entries = register([], a)
    renamed = RegisteredPlaylist("A (renamed)", "id1", "era", "eras.toml#A")
    assert register(entries, renamed) == [renamed]
    rebuilt = RegisteredPlaylist("A", "id9", "era", "eras.toml#A")  # same era, new playlist
    assert register(entries, rebuilt) == [rebuilt]
    other = RegisteredPlaylist("B", "id2", "rediscover")
    assert register(entries, other) == [a, other]


def test_era_source():
    assert era_source(DATA_DIR / "eras.toml", "High school") == "eras.toml#High school"
    assert era_source(DATA_DIR / "sub" / "x.toml", "E").endswith("sub/x.toml#E")


def test_own_playlists_pages_and_skips_others():
    sp = FakeSpotify({"1": [], "2": [], "3": []})
    sp.names, sp.owners = {"1": "Mine", "2": "Followed", "3": "Mine"}, {"2": "x"}
    sp.listed.append(None)
    assert own_playlists(sp) == {"Mine": ["1", "3"]}


def test_register_era_playlists(tmp_path):
    eras_file = tmp_path / "eras.toml"
    save_eras([era("Mine", "2024-01-01", "2024-02-01"), era("Missing", "2024-02-01", "2024-03-01")], eras_file)
    registry = tmp_path / "playlists.toml"
    sp = FakeSpotify({"1": []})
    sp.names["1"] = "Mine"
    assert register_era_playlists(sp, eras_file, registry) == {"Mine": "registered 1", "Missing": "not found"}
    assert load_registry(registry) == []  # dry run
    register_era_playlists(sp, eras_file, registry, dry_run=False)
    assert load_registry(registry)[0].source.endswith("eras.toml#Mine")
    assert register_era_playlists(sp, eras_file, registry)["Mine"] == "already registered"


def test_refresh_playlists_rebuilds_era_playlists_in_place(tmp_path, history):
    eras_file = tmp_path / "eras.toml"
    save_eras([era("January", "2024-01-01", "2024-02-01")], eras_file)
    registry = tmp_path / "playlists.toml"
    save_registry([RegisteredPlaylist("January", "p1", "era", era_source(eras_file, "January"))], registry)
    sp = FakeSpotify({"p1": ["spotify:track:old"]})
    weights = history["ms_played"] * 0 + 1.0

    diffs = refresh_playlists(sp, history, weights=weights, path=registry)
    assert diffs["January"].removed == ["spotify:track:old"]
    assert set(diffs["January"].added) == {"spotify:track:a", "spotify:track:b"}
    assert sp.uris("p1") == ["spotify:track:old"]  # dry run

    refresh_playlists(sp, history, weights=weights, path=registry, dry_run=False)
    assert set(sp.uris("p1")) == {"spotify:track:a", "spotify:track:b"}
    with pytest.raises(KeyError):
        refresh_playlists(sp, history, names=["February"], weights=weights, path=registry)


def test_weights_are_computed_if_not_given(tmp_path, history, monkeypatch):
    weights = pd.Series(1.0, index=history.index).mask(history["spotify_track_uri"] == "spotify:track:b", 10.0)
    monkeypatch.setattr("leitmotif.playlists.refresh.listening_weights", lambda sp, history: weights)
    eras_file, registry = tmp_path / "eras.toml", tmp_path / "playlists.toml"
    save_eras([era("January", "2024-01-01", "2024-02-01")], eras_file)
    source, by_weight = era_source(eras_file, "January"), ["spotify:track:b", "spotify:track:a"]  # by plays, a is first

    sp = FakeSpotify()
    create_registered_playlist(sp, history, "January", "era", source, path=registry, dry_run=False)
    assert sp.uris("new0") == by_weight
    sp.playlists["new0"] = []
    refresh_playlists(sp, history, path=registry, dry_run=False)
    assert sp.uris("new0") == by_weight


def test_trying_again_after_a_lost_connection_makes_one_playlist(tmp_path, history):
    eras_file, registry = tmp_path / "eras.toml", tmp_path / "playlists.toml"
    save_eras([era("January", "2024-01-01", "2024-02-01")], eras_file)
    args = (history, "January", "era", era_source(eras_file, "January"), "", history["ms_played"] * 0 + 1.0, registry)

    sp = FakeSpotify()
    sp.fail(requests.ConnectionError("offline"), "POST .*/items")
    with pytest.raises(RuntimeError, match="deleted again"):
        create_registered_playlist(sp, *args, dry_run=False)
    sp.recover()
    assert sp.public == {} and load_registry(registry) == []
    create_registered_playlist(sp, *args, dry_run=False)
    assert list(sp.public) == ["January"] and len(load_registry(registry)) == 1


def test_a_playlist_that_cannot_be_registered_is_named(tmp_path, history, monkeypatch):
    eras_file, registry = tmp_path / "eras.toml", tmp_path / "playlists.toml"
    save_eras([era("January", "2024-01-01", "2024-02-01")], eras_file)
    problem = PermissionError("in use")

    def in_use(self, target):
        raise problem

    sp = FakeSpotify()
    monkeypatch.setattr("pathlib.Path.replace", in_use)
    with pytest.raises(NotRegistered, match=r"playlist/new0\).*isn't registered.*second playlist.*in use") as raised:
        create_registered_playlist(
            sp,
            history,
            "January",
            "era",
            era_source(eras_file, "January"),
            weights=history["ms_played"] * 0 + 1.0,
            path=registry,
            dry_run=False,
        )
    assert raised.value.__cause__ is problem
    assert list(sp.public) == ["January"] and load_registry(registry) == []  # it stays on Spotify


def test_an_interrupted_refresh_names_the_playlist(tmp_path, history):
    eras_file, registry = tmp_path / "eras.toml", tmp_path / "playlists.toml"
    save_eras([era("January", "2024-01-01", "2024-02-01")], eras_file)
    save_registry([RegisteredPlaylist("Winter", "p1", "era", era_source(eras_file, "January"))], registry)

    sp = FakeSpotify({"p1": ["spotify:track:old"]})
    sp.fail(requests.ConnectionError("offline"), "PUT .*/items")
    with pytest.raises(RuntimeError, match="Updating Winter stopped partway"):
        refresh_playlists(sp, history, weights=history["ms_played"] * 0 + 1.0, path=registry, dry_run=False)


def test_refresh_with_playlists_of_the_same_name(tmp_path, history):
    eras_file, registry = tmp_path / "eras.toml", tmp_path / "playlists.toml"
    save_eras([era("One", "2024-01-01", "2024-02-01"), era("Two", "2024-02-01", "2024-03-01")], eras_file)
    entries = [RegisteredPlaylist("Same", f"id{n}", "era", era_source(eras_file, n)) for n in ("One", "Two")]
    save_registry(entries, registry)
    weights = history["ms_played"] * 0 + 1.0
    sp = FakeSpotify({"idOne": [], "idTwo": []})
    diffs = refresh_playlists(sp, history, names=["Same"], weights=weights, path=registry)
    assert list(diffs) == ["Same (idOne)", "Same (idTwo)"]
    assert diffs["Same (idTwo)"].added == ["spotify:track:c"]
    with pytest.raises(KeyError, match="Missing"):
        refresh_playlists(sp, history, names=["Same", "Missing"], weights=weights, path=registry)


@pytest.mark.parametrize(
    "start, error",
    [
        (None, KeyError),  # the era is gone
        ("2020-01-01", ValueError),  # the era has no plays
    ],
)
def test_refresh_changes_nothing_if_one_playlist_cannot_be_built(tmp_path, history, start, error):
    eras_file, registry = tmp_path / "eras.toml", tmp_path / "playlists.toml"
    eras = [era("January", "2024-01-01", "2024-02-01")]
    save_eras(eras + ([era("Second", start, "2020-02-01")] if start else []), eras_file)
    names = ["January", "Second"]
    save_registry([RegisteredPlaylist(n, n, "era", era_source(eras_file, n)) for n in names], registry)
    sp = FakeSpotify({name: ["spotify:track:old"] for name in names})
    with pytest.raises(error, match="Second"):
        refresh_playlists(sp, history, weights=history["ms_played"] * 0 + 1.0, path=registry, dry_run=False)
    assert sp.uris("January") == ["spotify:track:old"] and sp.writes == []


def test_create_register_and_refresh(tmp_path):
    records = [*plays("gone", 1, 20), *plays("rare", 1, 10), *plays("rare", 12, 1)]
    history = history_from(tmp_path, [*records, *plays("alive", 1, 10), *plays("alive", 12, 2)])
    eras_file = tmp_path / "eras.toml"
    save_eras([era("Winter", "2024-01-01", "2024-02-01")], eras_file)
    source, registry = eras_file.as_posix(), tmp_path / "playlists.toml"
    weights = history["ms_played"] * 0 + 1.0
    args = (history, "Rediscover", "rediscover", source)

    sp = FakeSpotify()
    assert create_registered_playlist(sp, *args, weights=weights, path=registry) is None
    assert sp.writes == [] and load_registry(registry) == []  # dry run

    made = create_registered_playlist(sp, *args, weights=weights, path=registry, dry_run=False)
    assert sp.uris("new0") == ["spotify:track:gone", "spotify:track:rare"]
    assert load_registry(registry) == [made] == [RegisteredPlaylist("Rediscover", "new0", "rediscover", source)]
    with pytest.raises(ValueError, match="Already registered"):
        create_registered_playlist(sp, *args, weights=weights, path=registry, dry_run=False)

    sp.playlists["new0"] = ["spotify:track:alive", "spotify:track:gone"]
    diff = refresh_playlists(sp, history, weights=weights, path=registry)["Rediscover"]
    assert (diff.added, diff.removed) == (["spotify:track:rare"], ["spotify:track:alive"])


def renamed_era(tmp_path):
    """An eras file with one renamed era, and the registry with its playlist under the old name."""
    eras_file, registry = tmp_path / "eras.toml", tmp_path / "playlists.toml"
    save_eras([era("Better name", "2024-01-01", "2024-02-01"), era("Next", "2024-02-01", "2024-03-01")], eras_file)
    old = RegisteredPlaylist("January", "p1", "era", era_source(eras_file, "January"), *JANUARY)
    other = RegisteredPlaylist("Other", "p2", "era", era_source(eras_file, "Next"))
    save_registry([old, other], registry)
    return eras_file, registry, [old, other]


def test_refresh_follows_a_renamed_era(tmp_path, history):
    eras_file, registry, before = renamed_era(tmp_path)
    assert load_registry(registry) == before
    weights = history["ms_played"] * 0 + 1.0
    sp = FakeSpotify({"p1": [], "p2": []})
    diffs = refresh_playlists(sp, history, weights=weights, path=registry)
    assert set(diffs["January"].added) == {"spotify:track:a", "spotify:track:b"}
    assert load_registry(registry) == before  # dry run

    refresh_playlists(sp, history, names=["January"], weights=weights, path=registry, dry_run=False)
    source = era_source(eras_file, "Better name")
    assert load_registry(registry) == [
        RegisteredPlaylist("January", "p1", "era", source, *JANUARY),
        before[1],  # not refreshed, so unchanged
    ]


def test_dates_of_an_era_are_added_and_updated_by_a_refresh(tmp_path, history):
    _, registry, _ = renamed_era(tmp_path)
    weights = history["ms_played"] * 0 + 1.0
    sp = FakeSpotify({"p1": [], "p2": []})
    refresh_playlists(sp, history, weights=weights, path=registry, dry_run=False)
    assert [(str(e.start), str(e.end)) for e in load_registry(registry)][1] == ("2024-02-01", "2024-03-01")


def test_a_renamed_era_gets_no_second_playlist(tmp_path, history):
    eras_file, registry, (old, _) = renamed_era(tmp_path)
    source = era_source(eras_file, "Better name")
    assert find_registered(load_registry(registry), "era", source) == old
    assert find_registered(load_registry(registry), "era", era_source(eras_file, "Unknown")) is None
    sp = FakeSpotify()
    with pytest.raises(ValueError, match="Already registered as 'January'"):
        create_registered_playlist(sp, history, "Better name", "era", source, path=registry, dry_run=False)
    assert sp.writes == []
    assert register_era_playlists(sp, eras_file, registry)["Better name"] == "already registered"


def test_equal_dates_alone_do_not_make_a_renamed_era(tmp_path):
    eras_file, other_file = tmp_path / "eras.toml", tmp_path / "other.toml"
    save_eras([era("Wanted", "2024-01-01", "2024-02-01"), era("Same dates", "2024-01-01", "2024-02-01")], eras_file)
    from_other_file = RegisteredPlaylist("A", "p1", "era", era_source(other_file, "Gone"), *JANUARY)
    not_renamed = RegisteredPlaylist("B", "p2", "era", era_source(eras_file, "Same dates"), *JANUARY)
    assert find_registered([from_other_file, not_renamed], "era", era_source(eras_file, "Wanted")) is None


def test_a_crash_while_saving_keeps_the_old_registry(tmp_path, monkeypatch):
    _, registry, before = renamed_era(tmp_path)

    def crash(self, target):
        raise OSError("crash")

    monkeypatch.setattr("pathlib.Path.replace", crash)
    with pytest.raises(OSError, match="crash"):
        save_registry([], registry)
    assert load_registry(registry) == before


def test_a_refresh_looks_again_which_songs_can_be_played(tmp_path):
    eras_file, registry = tmp_path / "eras.toml", tmp_path / "playlists.toml"
    save_eras([era(f"E{n}", f"2024-0{n}-01", f"2024-0{n + 1}-01") for n in range(1, 6)], eras_file)
    history = history_from(tmp_path, [r for n in range(1, 6) for r in plays(f"s{n}", n, 5)])
    account = FakeSpotify()
    account.unavailable = {"spotify:track:s2"}
    options = {"weights": history["ms_played"] * 0 + 1.0, "path": registry, "dry_run": False}
    made = create_registered_playlist(account, history, "Life", "life", eras_file.as_posix(), **options)
    assert made.left_out == ("spotify:track:s2",) and "spotify:track:s2" not in account.uris(made.id)
    account.unavailable = set()
    refresh_playlists(account, history, **options)
    assert load_registry(registry)[0].left_out == () and len(account.uris(made.id)) == 5
