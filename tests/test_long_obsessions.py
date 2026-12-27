from leitmotif.playlists.long_obsessions import long_obsessions
from leitmotif.playlists.refresh import create_registered_playlist, refresh_playlists
from leitmotif.playlists.registry import load_registry

from .conftest import history_from, names, plays
from .fakes import FakePlaylistItems, FakeSpotify


def months(track, first, per_month, year=2024):
    """`per_month` plays of `track` in each of two months from `first`."""
    return [*plays(track, first, per_month, year=year), *plays(track, first + 1, per_month, year=year)]


def records():
    return [
        *months("later", 8, 20),
        *months("small", 2, 15),  # starts on the same day as "big", exactly at the minimum
        *months("big", 2, 25),
        *months("rare", 5, 14),
        *plays("spread", 1, 20, year=2023),  # 40 plays, but never 30 within 90 days
        *plays("spread", 7, 20, year=2023),
    ]


def test_songs_played_for_months_in_time_order(tmp_path):
    history = history_from(tmp_path, records())
    assert names(long_obsessions(history)) == ["big", "small", "later"]
    assert names(long_obsessions(history, history["ms_played"] * 0 + 0.8)) == ["big", "later"]


def test_create_and_refresh_the_playlist(tmp_path):
    history, registry = history_from(tmp_path, records()), tmp_path / "playlists.toml"
    weights = history["ms_played"] * 0 + 1.0
    sp = FakeSpotify()
    args = (sp, history, "Obsessions", "obsessions")
    assert create_registered_playlist(*args, weights=weights, path=registry) is None
    assert sp.created == [] and load_registry(registry) == []  # dry run

    create_registered_playlist(*args, weights=weights, path=registry, dry_run=False)
    uris = [f"spotify:track:{track}" for track in ("big", "small", "later")]
    assert sp.added == [uris]
    assert [(e.kind, e.source) for e in load_registry(registry)] == [("obsessions", "")]
    assert refresh_playlists(FakePlaylistItems(uris), history, weights=weights, path=registry)["Obsessions"].unchanged
