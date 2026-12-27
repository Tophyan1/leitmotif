from leitmotif.playlists.releases import playable_releases

from .conftest import history_from, plays
from .fakes import FakeCatalogue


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
    sp = FakeCatalogue()
    wanted = ["spotify:track:long", "spotify:track:b"]
    assert playable_releases(sp, wanted, history) == wanted
    sp.unavailable = ["spotify:track:long", "spotify:track:b"]
    assert playable_releases(sp, wanted, history) == ["spotify:track:edit", "spotify:track:b"]  # b has no other release
    sp.unavailable = ["spotify:track:long", "spotify:track:edit"]
    assert playable_releases(sp, wanted, history) == wanted
