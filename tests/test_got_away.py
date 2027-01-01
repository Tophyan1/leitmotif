import json

import pandas as pd
import pytest

from leitmotif.playlists import got_away as module
from leitmotif.playlists.got_away import deal, got_away, next_hand

from .conftest import era, history_from, names, play, plays

ERAS = [era("Later", "2024-01-01", "2024-02-01")]
END = plays("now", 1, 28)  # the last music is from January 2024


def pool_of(*artists):
    """Songs by these artists: s0, s1, …"""
    uris = [f"spotify:track:s{n}" for n in range(len(artists))]
    return pd.DataFrame({"spotify_track_uri": uris, "name": uris, "artist": artists, "plays": 3})


def test_heard_a_few_times_to_the_end_and_forgotten(tmp_path):
    skips = [play(f"2022-07-{day:02}T10:00:00Z", "skipped", ms=9_000, reason_end="fwdbtn") for day in (1, 2)]
    records = [
        *plays("fits", 3, 3, year=2022),
        *plays("twelve", 3, 12, year=2022),
        *plays("two", 3, 2, year=2022),
        *plays("thirteen", 3, 13, year=2022),
        *[play(f"2022-04-01T1{hour}:00:00Z", "one day") for hour in range(5)],
        *[r | {"reason_end": "endplay"} for r in plays("left early", 5, 5, year=2022)],
        *plays("skipped", 6, 5, year=2022), *skips,
        *plays("recent", 2, 3, year=2023),
    ]  # fmt: skip
    assert names(got_away(history_from(tmp_path, [*records, *END]), ERAS)) == ["fits", "twelve"]


def test_with_its_length_known_most_of_a_song_is_the_end(tmp_path):
    (tmp_path / "cache").mkdir()
    lengths = {"most": 240_000, "half": 400_000}
    cached = {f"spotify:track:{uri}": {"duration_ms": ms, "artists": []} for uri, ms in lengths.items()}
    (tmp_path / "cache" / "tracks.json").write_text(json.dumps(cached), encoding="utf-8")
    left = [r | {"reason_end": "endplay"} for r in plays("most", 3, 3, year=2022)]
    assert names(got_away(history_from(tmp_path, [*left, *plays("half", 3, 3, year=2022), *END]), ERAS)) == ["most"]


def test_songs_of_another_playlist_did_not_get_away(tmp_path):
    history = history_from(tmp_path, [*plays("a", 3, 5, year=2022), *plays("b", 6, 5, year=2022), *END])
    assert names(got_away(history, ERAS)) == ["a", "b"]
    assert names(got_away(history, [*ERAS, era("Then", "2022-03-01", "2022-04-01")])) == ["b"]


def test_every_song_has_its_turn_before_one_comes_back():
    """Also of an artist with many: they don't end up in tiny hands of their own."""
    pool = pool_of(*["Many"] * 8, *[f"Artist {n}" for n in range(160)])
    hands, hand, dealt = [], [], []
    for _ in range(4):
        hand, dealt = next_hand(pool, hand, dealt)
        hands.append(hand)
        artists = pool.set_index("spotify_track_uri")["artist"].reindex(hand)
        assert (artists == "Many").sum() <= module.MAX_PER_ARTIST
    assert [len(one) for one in hands] == [50, 50, 50, 18]
    assert sorted(uri for one in hands for uri in one) == sorted(pool["spotify_track_uri"])
    again, dealt = next_hand(pool, hand, dealt)
    assert len(again) == 50 and not set(again) & set(hand) and dealt == hand  # a new round, without the last hand


def test_the_same_songs_until_others_are_dealt():
    pool = pool_of(*[f"Artist {n}" for n in range(120)])
    first = names(deal(pool))
    assert first == names(deal(pool.iloc[::-1])) and first != sorted(first)
    assert not set(first) & set(names(deal(pool, last=[f"spotify:track:{uri}" for uri in first])))


def test_nothing_else_to_deal():
    hand, dealt = next_hand(pool_of("A", "B"), [], [])
    with pytest.raises(ValueError, match="no other songs"):
        next_hand(pool_of("A", "B"), hand, dealt)
