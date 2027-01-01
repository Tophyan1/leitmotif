"""The lists of songs and artists, their pages, and the search."""

import json

from ..conftest import history_from, play, plays
from .site import get, overview, site


def test_a_month_can_have_another_top_song_than_artist(tmp_path):
    """Songs go by plays and artists by time. A play after midnight belongs to the month it started in."""
    records = [*plays("short", 1, 9, "A"), play("2024-01-20T12:00:00Z", "long", ms=3_600_000, artist="B")]
    records.append(play("2024-02-01T00:01:00Z", "short", ms=180_000, artist="A"))
    months = overview(site(history_from(tmp_path, records)), "2024")["year"]["months"]
    assert len(months) == 1
    assert (months[0]["song"]["plays"], months[0]["artist"]) == (10, {"name": "B", "hours": 1.0, "picture": None})


def test_lists_have_everything_of_the_period(client):
    songs = get(client, "songs", period="2024")
    assert [(row["name"], row["artist"], row["plays"]) for row in songs["rows"]] == [("Song b", "B", 84)]
    assert (songs["rows"][0]["first"], songs["rows"][0]["last"]) == ("2024-01-01", "2024-02-28")
    assert songs["unit"] == "day" and len(songs["times"]) == len(songs["rows"][0]["over_time"]) == 59
    assert sum(songs["rows"][0]["over_time"]) == 84
    everything = get(client, "songs")
    assert len(everything["rows"]) == 3 and everything["unit"] == "month" and everything["times"][0] == "2023-01-01"
    shapes = {row["name"]: row["over_time"] for row in everything["rows"]}
    assert shapes["Song a"] == [28, 28, 28] + [0] * 11 and sum(shapes["Song stray"]) == 0  # before regular listening
    artists = get(client, "artists")["rows"]
    assert artists[0]["over_time"] == [28, 28, 28] + [0] * 11
    assert [(row["name"], row["songs"], row["plays"]) for row in artists][:2] == [("A", 1, 84), ("B", 1, 84)]
    assert get(client, "songs", period="2022")["rows"] == get(client, "artists", period="2022")["rows"] == []


def test_the_songs_of_an_artist(client):
    found = get(client, "songs", id="B")
    assert found["artist"] == "B" and [row["name"] for row in found["rows"]] == ["Song b"]
    assert get(client, "songs", id="B", period="2023")["rows"] == []
    assert client.get("/api/songs", params={"id": "Nobody"}).status_code == 404


def test_a_song(client):
    page = get(client, "song", id="b", period="era:detected:2024-01-01")
    profile = page["profile"]
    assert page["song"]["name"] == "Song b" and page["skip_share"] == 0
    assert (profile["rank"], profile["count"], profile["plays"]) == (2, 3, 84)
    assert (profile["first"], profile["last"]) == ("2024-01-01", "2024-02-28") and profile["best_plays"] == 84
    assert profile["months"][0]["start"] == "2023-01-01" and sum(month["plays"] for month in profile["months"]) == 84
    assert profile["inside"]["plays"] == 48 and profile["inside"]["rank"] == 1
    assert sum(profile["clock"]) == 84
    assert [(era["label"], era["share"]) for era in profile["era_sets"][0]["eras"]] == [("One", 0), ("Two", 1)]
    assert [tuple(m.values()) for m in page["milestones"]] == [(10, "2024-01-10", 9), (50, "2024-02-11", 41)]
    assert get(client, "song", id="stray")["milestones"] == []
    assert get(client, "song", id="b", period="2023")["profile"]["inside"] is None
    assert get(client, "song", id="b")["profile"]["inside"] is None
    assert client.get("/api/song", params={"id": "nothing"}).status_code == 404


def test_the_hours_of_a_song_are_when_it_started(tmp_path):
    late = [play(f"2024-01-{day:02}T10:04:00Z", "a", ms=200_000) for day in range(1, 29)]
    client = site(history_from(tmp_path, late))
    clock = get(client, "song", id="a")["profile"]["clock"]
    assert clock[11] == sum(clock) == 28  # started at 10:00:40 UTC, 11 in Austria


def test_an_artist(client):
    page = get(client, "artist", id="A", period="2023")
    assert (page["artist"]["name"], page["song_count"], page["songs"][0]["name"]) == ("A", 1, "Song a")
    assert page["profile"]["inside"]["plays"] == page["profile"]["plays"] == 84
    assert client.get("/api/artist", params={"id": "Nobody"}).status_code == 404


def test_any_release_leads_to_its_song_and_artist(tmp_path):
    """The same recording, known by its ISRC, was released by two artists; the less played one has nothing left."""
    single = [record | {"master_metadata_track_name": "Song"} for record in plays("single", 1, 20, "Other")]
    album = [record | {"master_metadata_track_name": "Song"} for record in plays("album", 2, 25, "Main")]
    known = {"duration_ms": 200_000, "external_ids": {"isrc": "X"}, "artists": []}
    cache = tmp_path / "cache"
    cache.mkdir()
    tracks = {f"spotify:track:{name}": known for name in ("single", "album")}
    (cache / "tracks.json").write_text(json.dumps(tracks), encoding="utf-8")
    client = site(history_from(tmp_path, single + album))
    assert get(client, "song", id="single")["song"]["uri"] == "spotify:track:album"
    assert get(client, "artist", id="Other")["artist"]["name"] == "Main"
    assert get(client, "artist", id="Main")["profile"]["plays"] == 45


def test_a_song_has_all_its_artists(tmp_path):
    """Its plays count for each of them, and names are written as in the export."""
    names = {"a": ["MAIN", "Known Guest", "New Guest"], "b": ["Known Guest"]}
    cache = tmp_path / "cache"
    cache.mkdir()
    tracks = {
        f"spotify:track:{track}": {"duration_ms": 200_000, "artists": [{"uri": n, "name": n} for n in credits]}
        for track, credits in names.items()
    }
    (cache / "tracks.json").write_text(json.dumps(tracks), encoding="utf-8")
    client = site(
        history_from(
            tmp_path, plays("a", 1, 20, "Main") + plays("b", 2, 5, "Known Guest", 2025) + plays("c", 3, 5, "MAIN")
        )
    )
    everybody = [("Main", True), ("Known Guest", True), ("New Guest", True)]
    song = get(client, "song", id="a")["song"]
    assert song["artist"] == "Main" and [(one["name"], one["page"]) for one in song["credits"]] == everybody
    for name, count in (("Main", 2), ("Known Guest", 2), ("New Guest", 1)):
        assert get(client, "artist", id=name)["song_count"] == count
        assert len(get(client, "songs", period="all", id=name)["rows"]) == count
    assert get(client, "artist", id="MAIN")["artist"]["name"] == "Main"  # as the export writes it on c
    assert get(client, "artist", id="Known Guest")["profile"]["plays"] == 25
    assert [one["name"] for one in get(client, "search", text="new")["artists"]] == ["New Guest"]
    songs = get(client, "compare", period="2024", id="2025")["songs"]
    assert [(one["name"], one["page"]) for one in songs["more"][0]["credits"]] == everybody


def test_search(client):
    found = get(client, "search", text=" SÓNG b")
    assert [song["name"] for song in found["songs"]] == ["Song b"] and found["artist_count"] == 0
    assert get(client, "search", text="song")["song_count"] == 3
    assert get(client, "search", text="  ")["songs"] == []
