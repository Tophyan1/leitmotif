import pandas as pd
import pytest

from leitmotif.lookup import artist_profiles, find, milestones, plain, plays_over_time, song_profiles
from leitmotif.stats import plays as counted_plays
from leitmotif.stats import top_artists

from .conftest import WINTER_SPRING_GAP, history_from, play, plays


def test_artist_profile(tmp_path):
    history = history_from(
        tmp_path,
        [
            *plays("a", 1, 6, "A"),
            *plays("b", 3, 2, "A", year=2025),
            *plays("c", 1, 2, "B"),
            play("2024-01-20T10:00:00Z", "a", ms=5_000, artist="A"),  # too short to count
        ],
    )
    profiles = artist_profiles(history, WINTER_SPRING_GAP)
    assert profiles["name"].tolist() == ["A"]  # B has too few plays
    a = profiles.iloc[0]
    assert (a["rank"], a["plays"]) == (1, 8)
    assert a["hours"] == pytest.approx(8 * 200 / 3600)
    assert (f"{a['first']:%Y-%m-%d}", f"{a['last']:%Y-%m-%d}") == ("2024-01-01", "2025-03-02")
    assert (f"{a['best_start']:%Y-%m-%d}", f"{a['best_end']:%Y-%m-%d}") == ("2024-01-01", "2024-03-30")
    assert a["hours_by_year"] == {2024: pytest.approx(1200 / 3600), 2025: pytest.approx(400 / 3600)}
    assert a["songs"] == [("spotify:track:a", "Song a", 6), ("spotify:track:b", "Song b", 2)]
    assert a["era_shares"] == [("Winter", 0.75), ("Spring", 0.0)]  # quiet periods aren't eras


def test_hours_are_local(tmp_path):
    profiles = artist_profiles(history_from(tmp_path, plays("a", 1, 5)), [])
    by_hour = profiles["plays_by_hour"][0]
    assert len(by_hour) == 24 and by_hour[10] == 5  # started 09:56 UTC, 10:56 in Austria


def test_no_hours_without_a_known_country(tmp_path):
    records = [{**record, "conn_country": "ZZ"} for record in plays("a", 1, 5)]
    assert artist_profiles(history_from(tmp_path, records), [])["plays_by_hour"][0] == []


def test_song_profile_merges_releases_and_counts_skips(tmp_path):
    single = [{**p, "master_metadata_track_name": "Hit"} for p in plays("single", 1, 4, "A")]
    album = [{**p, "master_metadata_track_name": "Hit - Remastered"} for p in plays("album", 2, 2, "A")]
    skips = [
        {**play(f"2024-03-0{d}T10:00:00Z", "single", ms=5_000, reason_end="fwdbtn", artist="A"), **title}
        for d in (1, 2)
        for title in [{"master_metadata_track_name": "Hit"}]
    ]
    profiles = song_profiles(history_from(tmp_path, [*single, *album, *skips]), [])
    song = profiles.iloc[0]
    assert len(profiles) == 1
    assert (song["spotify_track_uri"], song["name"], song["artist"]) == ("spotify:track:single", "Hit", "A")
    assert (song["plays"], song["skip_share"]) == (6, 0.25)


def test_equals_share_a_rank(tmp_path):
    history = history_from(tmp_path, [*plays("a", 1, 7), *plays("b", 2, 6), *plays("c", 3, 6), *plays("d", 4, 5)])
    ranks = artist_profiles(history, []).set_index("name")["rank"]
    assert ranks.to_dict() == {"a": 1, "b": 2, "c": 2, "d": 4}


def test_ranks_match_top_artists(tmp_path):
    history = history_from(tmp_path, [*plays("a", 1, 5), *plays("b", 2, 9), *plays("c", 3, 7)])
    top = top_artists(counted_plays(history, min_ms_played=30_000), limit=None)
    profiles = artist_profiles(history, [])
    assert profiles["name"].tolist() == top["master_metadata_album_artist_name"].tolist()
    assert profiles["plays"].tolist() == top["streams"].tolist()


def test_missing_names(tmp_path):
    unnamed = [{**p, "master_metadata_album_artist_name": None} for p in plays("x", 1, 6)]
    history = history_from(tmp_path, [*unnamed, *plays("a", 2, 5)])
    assert artist_profiles(history, [])["name"].tolist() == ["a"]
    songs = song_profiles(history, [])
    assert songs["name"].tolist() == ["Song x", "Song a"]
    assert find(songs, "song")["name"].tolist() == ["Song x", "Song a"]


@pytest.mark.parametrize(
    "records",
    [
        [play("2024-01-01T10:00:00Z", episode="e")],
        plays("a", 1, 1),
        [record | {"ms_played": 29_999} for record in plays("a", 1, 9)],  # enough plays, but all too short
    ],
    ids=["podcast", "one play", "short plays"],
)
def test_too_little_music_gives_no_profiles(tmp_path, records):
    history = history_from(tmp_path, records)
    for profiles in (artist_profiles(history, WINTER_SPRING_GAP), song_profiles(history, WINTER_SPRING_GAP)):
        assert profiles.empty and "name" in profiles and "rank" in profiles
        assert find(profiles, "a").empty


def test_find(tmp_path):
    history = history_from(
        tmp_path, [*plays("a", 1, 9, "The Beyoncé Band"), *plays("b", 2, 6, "Beyoncé"), *plays("c", 3, 5, "MØ")]
    )
    artists = artist_profiles(history, [])
    assert find(artists, "beyonce")["name"].tolist() == ["Beyoncé", "The Beyoncé Band"]
    assert find(artists, "BAND the")["name"].tolist() == ["The Beyoncé Band"]
    assert find(artists, "mo")["name"].tolist() == ["MØ"]
    assert find(artists, " ").empty and find(artists, "(").empty
    assert find(song_profiles(history, []), "song mø")["name"].tolist() == ["Song c"]


def test_plain():
    assert plain("Låt oss Dansa ß") == "lat oss dansa ss"


def test_milestones(tmp_path):
    short = [r | {"ms_played": 29_999} for r in plays("a", 1, 5, year=2023)]
    history = history_from(tmp_path, short + [r for month in (1, 2, 3, 4) for r in plays("a", month, 25)])
    found = milestones(history)
    assert [(n, f"{at:%Y-%m-%d}", days) for n, at, days in found] == [
        (10, "2024-01-10", 9),
        (50, "2024-02-25", 55),
        (100, "2024-04-25", 115),
    ]
    assert [n for n, _, _ in milestones(pd.concat([history] * 3))] == [10, 50, 100, 200, 300]
    assert [n for n, _, _ in milestones(history.head(5 + 10))] == [10]
    assert milestones(history.head(5 + 9)) == milestones(history.head(0)) == []


def test_plays_over_time(tmp_path):
    records = plays("a", 1, 3, "A") + plays("b", 2, 2, "B") + plays("a", 3, 4, "A") + plays("a", 12, 5, "A", year=2020)
    history = history_from(tmp_path, [*records, play("2024-02-20T10:00:00Z", "a", ms=29_999, artist="A")])
    history["started"] = history["started"].dt.as_unit("us") + pd.Timedelta(microseconds=123_457)  # as in offline plays
    months = pd.date_range("2024-01-01", "2024-03-01", freq="MS")
    found = plays_over_time(history, "spotify_track_uri", months)
    assert found == {"spotify:track:a": [3, 0, 4], "spotify:track:b": [0, 2, 0]}  # without 2020 and the short play
    assert plays_over_time(history.iloc[:0], "spotify_track_uri", months) == {}
