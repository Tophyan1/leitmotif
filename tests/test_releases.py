from leitmotif.playlists.releases import not_playable, playable_releases

from .conftest import history_from, plays
from .fakes import FakeSpotify


def test_unavailable_tracks_are_replaced_by_a_playable_release(tmp_path):
    titles = {"edit": ("Tune - Edit", 4), "long": ("Tune - Extended Mix", 6), "b": ("B", 8)}
    history = history_from(
        tmp_path,
        [
            record | {"master_metadata_track_name": title}
            for track, (title, count) in titles.items()
            for record in plays(track, 1, count, artist="Artist A")
        ],
    )
    sp = FakeSpotify()
    wanted = ["spotify:track:long", "spotify:track:b"]
    assert playable_releases(sp, wanted, history) == wanted
    sp.unavailable = ["spotify:track:long", "spotify:track:b"]
    assert playable_releases(sp, wanted, history) == ["spotify:track:edit", "spotify:track:b"]  # b has no other release
    sp.unavailable = ["spotify:track:long", "spotify:track:edit"]
    assert playable_releases(sp, wanted, history) == wanted


def test_what_cannot_be_played_at_all(tmp_path):
    """ "edit" has a remaster that can; "b" has nothing else, and "new" isn't in the history."""
    remaster = [r | {"master_metadata_track_name": "Song edit - Remastered"} for r in plays("again", 2, 2, "A")]
    history = history_from(tmp_path, [*plays("edit", 1, 4, "A"), *remaster, *plays("b", 1, 3)])
    tracks = [f"spotify:track:{track}" for track in ("edit", "b", "new")]
    sp = FakeSpotify()
    assert not_playable(sp, tracks, history) == []
    sp.unavailable = tracks
    assert not_playable(sp, tracks, history) == tracks[1:]
