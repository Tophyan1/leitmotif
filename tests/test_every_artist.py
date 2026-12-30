"""A play counts in full for each of its artists (ADR 0015)."""

import datetime as dt
import json

import pandas as pd
import pytest

from leitmotif.comparison import movers
from leitmotif.discovery import song_plays
from leitmotif.genres import alike, known_share, top_genres
from leitmotif.lookup import artist_profiles, artist_table, find, plays_over_time, song_table
from leitmotif.overview import overview, top_artists
from leitmotif.pictures import artist_uris
from leitmotif.records import records
from leitmotif.sessions import sessions
from leitmotif.songs import as_played, each_artist, merge_releases
from leitmotif.variety import favourite_artists, variety_of

from .conftest import era, history_from, play, plays

CREDITS = {"both": ["GUEST", "Main"], "alone": ["Guest"], "other": ["Other"]}


@pytest.fixture
def history(tmp_path):
    """10 plays of a song by Main with Guest, 5 of one by Guest and 4 by Other, of 200 seconds each."""
    cache = tmp_path / "cache"
    cache.mkdir()
    tracks = {
        f"spotify:track:{track}": {"duration_ms": 200_000, "artists": [{"uri": n.lower(), "name": n} for n in names]}
        for track, names in CREDITS.items()
    }
    (cache / "tracks.json").write_text(json.dumps(tracks), encoding="utf-8")
    return history_from(
        tmp_path, plays("both", 1, 10, "Main") + plays("alone", 2, 5, "Guest") + plays("other", 3, 4, "Other")
    )


def hours(count):
    return pytest.approx(count * 200 / 3600)


def test_a_row_for_each_artist(history):
    merged = merge_releases(history)
    assert merged["artists"].unique().tolist() == [
        ("Guest", "Main"),
        ("Guest",),
        ("Other",),
    ]  # written as in the export
    rows = each_artist(merged)
    assert len(rows) == 10 * 2 + 5 + 4
    assert rows["master_metadata_album_artist_name"].tolist()[:2] == ["Main", "Guest"]  # the album's artist first
    assert each_artist(history).equals(rows)
    assert "artists" not in as_played(merged)


def test_a_play_without_an_artist_stays(tmp_path):
    unnamed = play("2024-01-01T10:00:00Z", "x") | {"master_metadata_album_artist_name": None}
    rows = each_artist(history_from(tmp_path, [unnamed]))
    assert len(rows) == 1 and rows["master_metadata_album_artist_name"].isna().all()


def test_totals_stay_those_of_the_plays(history):
    total = overview(history, None, min_plays=1).iloc[0]
    assert (total["plays"], total["hours"], total["artists"]) == (19, hours(19), 3)
    best = favourite_artists(history, min_plays=19).iloc[0]
    assert (best["artist"], best["plays"], best["share"]) == ("Guest", 15, pytest.approx(15 / 19))
    assert favourite_artists(history, min_plays=20).empty


def test_artists_by_time(history):
    top = top_artists(history, None, min_plays=1)
    assert top[["artist", "plays"]].to_numpy().tolist() == [["Guest", 15], ["Main", 10], ["Other", 4]]


def test_variety(history, monkeypatch):
    monkeypatch.setattr("leitmotif.variety.SAMPLE", 19)
    monkeypatch.setattr("leitmotif.variety.TOP_ARTISTS", 2)
    share, artists = variety_of(history)
    assert share == pytest.approx(15 / 19)  # a play of both counts once
    assert artists == pytest.approx(3)


def test_genres_count_a_play_once(history):
    genres = {"Guest": ["pop"], "Main": ["pop", "rock"]}
    table = top_genres(history, genres).set_index("genre")
    assert table["hours"].to_dict() == {"pop": hours(15), "rock": hours(10)}
    assert table["share"]["pop"] == 1 and table["artists"]["pop"] == ["Guest", "Main"]
    assert known_share(history, genres) == pytest.approx(15 / 19)
    assert alike(history, genres) == {"pop": [], "rock": []}  # 10 of 15 plays in common


def test_profiles_and_tables(history):
    one = artist_profiles(history, [era("First", "2024-01-01", "2024-02-01")]).set_index("name").loc["Guest"]
    assert (one["plays"], one["hours"], one["rank"], one["best_plays"]) == (15, hours(15), 1, 15)
    assert one["songs"][0][2] == 10 and sum(one["plays_by_hour"]) == 15
    assert one["era_shares"] == [("First", 1.0)]  # of the listening, not of the rows
    table = artist_table(history).set_index("name")
    assert (table["plays"]["Guest"], table["songs"]["Guest"]) == (15, 2)
    merged = merge_releases(history)
    starts = pd.DatetimeIndex(["2024-01-01", "2024-02-01"])
    over_time = plays_over_time(merged, "master_metadata_album_artist_name", starts)
    assert sum(over_time["Guest"]) == 15 and sum(over_time["Main"]) == 10
    assert find(song_table(merged), "guest both")["name"].tolist() == ["Song both"]


def test_comparison_sessions_and_records(history):
    merged = merge_releases(history)
    january, later = merged[merged["ts"] < "2024-02-01"], merged[merged["ts"] >= "2024-02-01"]
    changes = movers(january, later, "artist")["change"]
    assert changes.to_dict() == {"Main": hours(10), "Guest": hours(5), "Other": hours(-4)}
    assert sessions(history)["artist"].tolist()[:10] == ["Main"] * 10  # of equals, the album's artist
    found = records(
        song_plays(history), sessions(history), dt.date(2024, 1, 1), dt.date(2025, 1, 1), dt.date(2024, 1, 1)
    )
    by_kind = {record.kind: record for record in found}
    assert by_kind["artist_day"].artist == "Main"
    assert (by_kind["artists"].value, by_kind["artists"].equalled) == (2, 9)


def test_each_artist_has_an_address(history):
    assert artist_uris(history, min_plays=1) == {"Guest": "guest", "Main": "main", "Other": "other"}
