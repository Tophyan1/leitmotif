import json

import pandas as pd
import pytest

from leitmotif.era_ranking import era_ranking
from leitmotif.eras import Era
from leitmotif.export import read_history_files
from leitmotif.songs import merge_releases, playable_releases, same_songs

from .conftest import play, write_export
from .test_playlists import FakeCatalogue


def songs(*tracks, versions=False):
    """`same_songs` as a list of groups; tracks are (name, seconds, isrc, artist), most played first."""
    rows = [(*track, *(None, None, "A")[len(track) - 1 :]) for track in tracks]
    frame = pd.DataFrame(rows, columns=["name", "seconds", "isrc", "artist"], index=list("abcdefgh"[: len(rows)]))
    frame = frame.assign(duration_ms=frame["seconds"].astype("float") * 1000, plays=range(len(rows), 0, -1))
    main = same_songs(frame, versions)
    return ["".join(group.index) for _, group in main.groupby(main)]


@pytest.mark.parametrize(
    "other",
    [
        "SONG",
        "Song (feat. Someone)",
        "Song [ft. Someone & Co.]",
        "Song feat. Someone",
        "Song - Remastered",
        "Song - Remastered 2010",
        "Song - 2011 Remastered Version",
        "Song (2022 Remaster)",
    ],
)
def test_featuring_and_remasters_are_the_same_song_if_the_length_is_close(other):
    assert songs(("Song", 200), (other, 215)) == ["ab"]
    assert songs(("Song", 200), (other, 216)) == ["a", "b"]


@pytest.mark.parametrize(
    "other",
    ["Song - Extended Mix", "Song (Original Mix)", "Song - Radio Edit", "Song - Edit", "Song (feat. X) - Video Edit"],
)
def test_length_versions_are_the_same_song_whatever_their_length(other):
    assert songs(("Song", 200), (other, 400)) == ["ab"]


@pytest.mark.parametrize(
    "other",
    [
        "Song - X Remix",
        "Song - Club Mix",
        "Song (Sped Up)",
        "Song - Nightcore Edit",
        "Song - Spanish Version",
        "Song 2",
    ],
)
def test_other_versions_stay_separate(other):
    assert songs(("Song", 200), (other, 200)) == ["a", "b"]


def test_extended_mix_of_a_remix_belongs_to_the_remix():
    tracks = ("Song", 200), ("Song (X Remix)", 180), ("Song (X Remix) - Extended Mix", 260)
    assert songs(*tracks) == ["a", "bc"]


def test_an_edit_joins_only_the_most_played_of_different_songs_with_one_title():
    assert songs(("Song", 200), ("Song", 400), ("Song - Extended Mix", 390)) == ["ac", "b"]


def test_recording_code_joins_other_names_of_the_same_length_and_language():
    assert songs(("Song", 200, "X"), ("Sång", 205, "X", "A & B")) == ["ab"]
    assert songs(("Song", 200, "X"), ("Song - DJ Edit", 290, "X")) == ["a", "b"]
    assert songs(("Song - Spanish Version", 200, "X"), ("Song", 200, "X")) == ["a", "b"]


def test_artist_must_match_and_unknown_lengths_do():
    assert songs(("Song", 200), ("Song", 200, None, "B")) == ["a", "b"]
    assert songs(("Song", 200), ("Song",)) == ["ab"]


def test_versions_also_joins_remixes():
    assert songs(("Song", 200), ("Song - X Remix", 300), ("Other", 200), versions=True) == ["ab", "c"]


@pytest.fixture
def history(tmp_path):
    def named(track, title, count):
        return [
            play(f"2024-01-{day:02d}T10:00:00Z", track) | {"master_metadata_track_name": title}
            for day in range(1, count + 1)
        ]

    records = [*named("edit", "Tune - Edit", 4), *named("long", "Tune - Extended Mix", 6), *named("b", "B", 8)]
    write_export(tmp_path, {"h.json": records})
    return read_history_files([tmp_path / "h.json"])


def test_merged_plays_get_the_most_played_name_and_rank_higher(history):
    merged = merge_releases(history)
    assert merged.groupby("spotify_track_uri").size().to_dict() == {"spotify:track:b": 8, "spotify:track:long": 10}
    ranking = era_ranking(history, Era("January", "2024-01-01", "2024-02-01"), ranking="streams")
    assert ranking["master_metadata_track_name"].tolist() == ["Tune - Extended Mix", "B"]


def test_an_era_shows_the_version_played_most_in_it(tmp_path):
    def named(track, title, month, count):
        return [
            play(f"2024-{month:02d}-{day:02d}T10:00:00Z", track) | {"master_metadata_track_name": title}
            for day in range(1, count + 1)
        ]

    records = [*named("short", "Tune", 1, 5), *named("long", "Tune - Extended Mix", 1, 3)]
    write_export(tmp_path, {"h.json": [*records, *named("long", "Tune - Extended Mix", 2, 9)]})
    history = read_history_files([tmp_path / "h.json"])
    january = era_ranking(history, Era("January", "2024-01-01", "2024-02-01"))
    assert january[["spotify_track_uri", "name", "streams"]].values.tolist() == [["spotify:track:short", "Tune", 8]]
    february = era_ranking(history, Era("February", "2024-02-01", "2024-03-01"))
    assert february["name"].tolist() == ["Tune - Extended Mix"]


def test_most_played_songs_of_an_era_always_stay(tmp_path):
    def daily(track, month, count):
        return [
            play(f"2024-{month:02d}-{day:02d}T{hour:02d}:00:00Z", track)
            for day in range(1, 29)
            for hour in range(count)
        ]

    favourite = [r for month in range(1, 7) for r in daily("favourite", month, 3)]
    specials = [r for name in "abcd" for r in daily(f"special-{name}", 3, 2)]
    write_export(tmp_path, {"h.json": [*favourite, *specials]})
    history = read_history_files([tmp_path / "h.json"])
    march = Era("March", "2024-03-01", "2024-04-01")
    assert "Song favourite" not in era_ranking(history, march, limit=4, keep_share=0)["name"].tolist()
    kept = era_ranking(history, march, limit=4, keep_share=0.25)["name"].tolist()
    assert len(kept) == 4 and kept[-1] == "Song favourite"  # still in order of score


def test_lengths_come_from_the_metadata_cache(history, tmp_path):
    (tmp_path / "cache").mkdir()
    plain = history.assign(master_metadata_track_name="Tune")
    assert merge_releases(plain)["spotify_track_uri"].nunique() == 1
    lengths = {"spotify:track:edit": 200_000, "spotify:track:long": 300_000, "spotify:track:b": 205_000}
    cache = {uri: {"duration_ms": ms, "external_ids": {}} for uri, ms in lengths.items()}
    (tmp_path / "cache" / "tracks.json").write_text(json.dumps(cache), encoding="utf-8")
    assert merge_releases(plain)["spotify_track_uri"].nunique() == 2


def test_unavailable_tracks_are_replaced_by_a_playable_release(history):
    sp = FakeCatalogue()
    wanted = ["spotify:track:long", "spotify:track:b"]
    assert playable_releases(sp, wanted, history) == wanted
    sp.unavailable = ["spotify:track:long", "spotify:track:b"]
    assert playable_releases(sp, wanted, history) == ["spotify:track:edit", "spotify:track:b"]  # b has no other release
    sp.unavailable = ["spotify:track:long", "spotify:track:edit"]
    assert playable_releases(sp, wanted, history) == wanted
