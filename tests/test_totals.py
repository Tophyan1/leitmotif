import pytest

from leitmotif import stats
from leitmotif.comparison import movers
from leitmotif.export import ARTIST
from leitmotif.lookup import artist_profiles, artist_table, song_profiles, song_table
from leitmotif.overview import top_artists, top_songs
from leitmotif.songs import merge_releases
from leitmotif.totals import totals

from .conftest import history_from, plays


@pytest.fixture
def merged(tmp_path):
    """9 plays of a song without a title or artist, 7 of `a` and 5 each of `z` and `b`, `z` first."""
    nameless = [
        one | {"master_metadata_track_name": None, "master_metadata_album_artist_name": None}
        for one in plays("nameless", 1, 9)
    ]
    return merge_releases(history_from(tmp_path, [*nameless, *plays("a", 2, 7), *plays("z", 3, 5), *plays("b", 4, 5)]))


def test_totals(merged):
    songs, artists = totals(merged, "song"), totals(merged, "artist")
    assert songs["plays"].to_dict() == {
        "spotify:track:nameless": 9,
        "spotify:track:a": 7,
        "spotify:track:z": 5,
        "spotify:track:b": 5,
    }
    assert songs["hours"].sum() == pytest.approx(26 * 200 / 3600)
    assert artists.index.tolist() == ["a", "z", "b"] and artists["songs"].tolist() == [1, 1, 1]  # as first played
    assert f"{artists['first']['a']:%m-%d} {artists['last']['a']:%m-%d}" == "02-01 02-07"


def test_every_list_has_the_same_songs(merged):
    nameless = "spotify:track:nameless"
    lists = {
        "overview": top_songs(merged, freq=None, min_plays=1)["spotify_track_uri"],
        "songs": song_table(merged)["spotify_track_uri"],
        "profiles": song_profiles(merged, [])["spotify_track_uri"],
        "compare": movers(merged, merged[:0], "song").index,
        "stats": stats.top_tracks(merged)["spotify_track_uri"],
    }
    assert {name: (next(iter(found)), len(found)) for name, found in lists.items()} == dict.fromkeys(
        lists, (nameless, 4)
    )


def test_every_list_has_the_same_artists_in_the_same_order(merged):
    lists = {
        "overview": top_artists(merged, freq=None, min_plays=1)["artist"],
        "artists": artist_table(merged)["name"],
        "profiles": artist_profiles(merged, [])["name"],
        "compare": movers(merged, merged[:0], "artist").index,
        "stats": stats.top_artists(merged)[ARTIST],
    }
    assert {name: list(found) for name, found in lists.items()} == {name: ["a", "z", "b"] for name in lists}
