import pytest

from leitmotif.eras import Era, save_eras
from leitmotif.paths import DATA_DIR
from leitmotif.playlists.registry import (
    RegisteredPlaylist,
    create_registered_playlist,
    era_source,
    load_registry,
    own_playlists,
    refresh_playlists,
    register,
    register_era_playlists,
    save_registry,
)

from .conftest import history_from, plays
from .fakes import FakePlaylistItems, FakeSpotify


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


class FakeLister:
    def current_user(self):
        return {"id": "me"}

    def current_user_playlists(self, limit=50, offset=0):
        pages = [
            [{"name": "Mine", "id": "1", "owner": {"id": "me"}}, {"name": "Followed", "id": "2", "owner": {"id": "x"}}],
            [{"name": "Mine", "id": "3", "owner": {"id": "me"}}, None],
        ]
        return {"items": pages[offset], "next": offset + 1 if offset + 1 < len(pages) else None}

    def next(self, page):
        return self.current_user_playlists(offset=page["next"])


def test_own_playlists_pages_and_skips_others():
    assert own_playlists(FakeLister()) == {"Mine": ["1", "3"]}


def test_register_era_playlists(tmp_path):
    eras_file = tmp_path / "eras.toml"
    save_eras([Era("Mine", "2024-01-01", "2024-02-01"), Era("Missing", "2024-02-01", "2024-03-01")], eras_file)
    registry = tmp_path / "playlists.toml"
    sp = FakeLister()
    sp.current_user_playlists = lambda limit=50, offset=0: {
        "items": [{"name": "Mine", "id": "1", "owner": {"id": "me"}}],
        "next": None,
    }
    assert register_era_playlists(sp, eras_file, registry) == {"Mine": "registered 1", "Missing": "not found"}
    assert load_registry(registry) == []  # dry run
    register_era_playlists(sp, eras_file, registry, dry_run=False)
    assert load_registry(registry)[0].source.endswith("eras.toml#Mine")
    assert register_era_playlists(sp, eras_file, registry)["Mine"] == "already registered"


def test_refresh_playlists_rebuilds_era_playlists_in_place(tmp_path, history):
    eras_file = tmp_path / "eras.toml"
    save_eras([Era("January", "2024-01-01", "2024-02-01")], eras_file)
    registry = tmp_path / "playlists.toml"
    save_registry([RegisteredPlaylist("January", "p1", "era", era_source(eras_file, "January"))], registry)
    sp = FakePlaylistItems(["spotify:track:old"])
    weights = history["ms_played"] * 0 + 1.0

    diffs = refresh_playlists(sp, history, weights=weights, path=registry)
    assert diffs["January"].removed == ["spotify:track:old"]
    assert set(diffs["January"].added) == {"spotify:track:a", "spotify:track:b"}
    assert sp.uris == ["spotify:track:old"]  # dry run

    refresh_playlists(sp, history, weights=weights, path=registry, dry_run=False)
    assert set(sp.uris) == {"spotify:track:a", "spotify:track:b"}
    with pytest.raises(KeyError):
        refresh_playlists(sp, history, names=["February"], weights=weights, path=registry)


@pytest.mark.parametrize(
    "start, error",
    [
        (None, KeyError),  # the era was renamed
        ("2020-01-01", ValueError),  # the era has no plays
    ],
)
def test_refresh_changes_nothing_if_one_playlist_cannot_be_built(tmp_path, history, start, error):
    eras_file, registry = tmp_path / "eras.toml", tmp_path / "playlists.toml"
    eras = [Era("January", "2024-01-01", "2024-02-01")]
    save_eras(eras + ([Era("Second", start, "2020-02-01")] if start else []), eras_file)
    names = ["January", "Second"]
    save_registry([RegisteredPlaylist(n, n, "era", era_source(eras_file, n)) for n in names], registry)
    sp = FakePlaylistItems(["spotify:track:old"])
    with pytest.raises(error, match="Second"):
        refresh_playlists(sp, history, weights=history["ms_played"] * 0 + 1.0, path=registry, dry_run=False)
    assert sp.uris == ["spotify:track:old"] and sp.calls == []


def test_create_register_and_refresh(tmp_path):
    records = [*plays("gone", 1, 20), *plays("rare", 1, 10), *plays("rare", 12, 1)]
    history = history_from(tmp_path, [*records, *plays("alive", 1, 10), *plays("alive", 12, 2)])
    eras_file = tmp_path / "eras.toml"
    save_eras([Era("Winter", "2024-01-01", "2024-02-01")], eras_file)
    source, registry = eras_file.as_posix(), tmp_path / "playlists.toml"
    weights = history["ms_played"] * 0 + 1.0
    args = (history, "Rediscover", "rediscover", source)

    sp = FakeSpotify()
    assert create_registered_playlist(sp, *args, weights=weights, path=registry) is None
    assert sp.created == [] and load_registry(registry) == []  # dry run

    create_registered_playlist(sp, *args, weights=weights, path=registry, dry_run=False)
    assert sp.added == [["spotify:track:gone", "spotify:track:rare"]]
    assert load_registry(registry) == [RegisteredPlaylist("Rediscover", "Rediscover", "rediscover", source)]
    with pytest.raises(ValueError):
        create_registered_playlist(sp, *args, weights=weights, path=registry, dry_run=False)

    items = FakePlaylistItems(["spotify:track:alive", "spotify:track:gone"])
    diff = refresh_playlists(items, history, weights=weights, path=registry)["Rediscover"]
    assert (diff.added, diff.removed) == (["spotify:track:rare"], ["spotify:track:alive"])
