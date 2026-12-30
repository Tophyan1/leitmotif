import pandas as pd
import pytest

from leitmotif.export import read_history_files
from leitmotif.playlists import cleanup

from .conftest import play, write_export
from .fakes import check_page


def track(uri, name="Song", artist="Artist", **fields):
    return {
        "item": {"type": "track", "uri": uri, "name": name, "artists": [{"name": artist}], "is_playable": True} | fields
    }


class FakeSpotify:
    def __init__(self, *pages):
        self.pages = pages

    def current_user(self):
        return {"id": "me"}

    def current_user_playlists(self, limit=50):
        check_page(limit)
        return {"items": [{"name": "Mine", "id": "p1", "owner": {"id": "me"}}], "next": None}

    def playlist_items(self, playlist_id, fields=None, limit=50, market=None, **_):
        check_page(limit, fields)
        assert market == "from_token"  # without a market Spotify doesn't say what is playable
        return self._page(0)

    def next(self, page):
        return self._page(page["next"])

    def _page(self, i):
        return {"items": self.pages[i], "next": i + 1 if i + 1 < len(self.pages) else None}


def items(*tracks):
    return cleanup.playlist_items(FakeSpotify(list(tracks)), "p1")


def history(tmp_path, records):
    write_export(tmp_path, {"h.json": records})
    return read_history_files([tmp_path / "h.json"])


NO_SKIPS = pd.DataFrame(columns=["plays", "skipped", "usually"], dtype="float")


def test_playlist_items_keeps_positions_and_original_uris():
    sp = FakeSpotify(
        [track("u:1"), {"item": None}, track("u:local") | {"is_local": True}],
        [track("u:other", linked_from={"uri": "u:4"}), track("u:5", is_playable=False), track("u:6", type="episode")],
    )
    found = cleanup.playlist_items(sp, "p1")
    assert found[["position", "spotify_track_uri", "playable"]].values.tolist() == [
        [1, "u:1", True],
        [4, "u:4", True],
        [5, "u:5", False],
    ]
    everything = cleanup.playlist_items(sp, "p1", only_tracks=False)
    assert everything["spotify_track_uri"].tolist() == ["u:1", "u:local", "u:4", "u:5", "u:6"]


def test_song_skips_counts_early_skips_of_all_releases(tmp_path):
    skip = {"reason_end": "fwdbtn"}
    same = {"master_metadata_track_name": "Song a"}
    h = history(
        tmp_path,
        [
            play("2024-01-01T10:00:00Z", "a", ms=1_000) | skip,
            play("2024-01-02T10:00:00Z", "a", ms=90_000) | skip,  # over half of the track
            play("2024-01-03T10:00:00Z", "a2", ms=1_000) | skip | same,
            play("2024-01-04T10:00:00Z", "a", ms=1_000),  # short, but not skipped
            play("2024-02-01T10:00:00Z", "b", ms=20_000) | skip,  # unknown duration
        ],
    )
    skips = cleanup.song_skips(h, pd.Series({"spotify:track:a": 100_000, "spotify:track:a2": 100_000}))
    assert skips.loc["spotify:track:a"].tolist() == [4, 0.5, 0.5]
    assert skips.loc["spotify:track:a2"].tolist() == [4, 0.5, 0.5]
    assert skips.loc["spotify:track:b"].tolist() == [1, 1, 1]


def test_skipped_needs_enough_plays_and_more_than_usual():
    skips = pd.DataFrame(
        {"plays": [10, 9, 10, 10], "skipped": [0.6, 1.0, 0.6, 0.4], "usually": [0.4, 0.1, 0.5, 0.1]},
        index=["u:yes", "u:few", "u:usual", "u:rare"],
    )
    playlist = items(*(track(uri, name=uri) for uri in [*skips.index, "u:never"]))
    issues = cleanup.playlist_issues(playlist, skips)
    assert issues[["issue", "name", "detail"]].values.tolist() == [
        ["skipped", "u:yes", "skipped 60% of 10 plays, usually 40%"]
    ]


def test_duplicates_and_versions():
    playlist = items(
        track("u:1", "Song"),
        track("u:2", "song", "ARTIST"),  # another release
        track("u:3", "Song - Club Remix"),
        track("u:1", "Song"),
        track("u:4", "Song", "Someone else"),
        track("u:5", "", ""),
        track("u:6", "", ""),  # removed tracks without names aren't the same song
    )
    issues = cleanup.playlist_issues(playlist, NO_SKIPS)
    assert issues[["issue", "position", "detail"]].values.tolist() == [
        ["duplicate", 2, "also at 1"],
        ["duplicate", 4, "also at 1"],
        ["version", 3, "“Song” is at 1"],
    ]


@pytest.mark.parametrize("entries", [[], [track("u:1", type="episode")]])
def test_playlist_without_tracks_has_no_issues(tmp_path, monkeypatch, entries):
    monkeypatch.setattr(cleanup, "load_registry", list)
    monkeypatch.setattr(cleanup, "get_tracks", lambda sp, uris: {"x": DURATION})
    h = history(tmp_path, [play("2024-01-01T10:00:00Z", "a")])
    report = cleanup.cleanup_report(FakeSpotify(entries), h)
    assert report.empty and list(report.columns) == cleanup.REPORT_COLUMNS
    assert cleanup.issue_counts(report).empty


def test_report(tmp_path, monkeypatch):
    monkeypatch.setattr(cleanup, "load_registry", list)
    monkeypatch.setattr(cleanup, "get_tracks", lambda sp, uris: dict.fromkeys(uris) | {"x": DURATION})
    h = history(tmp_path, [play("2024-01-01T10:00:00Z", "a")])
    sp = FakeSpotify([track("spotify:track:a", "", "", is_playable=False), track("u:2", "Fine")])
    report = cleanup.cleanup_report(sp, h)
    assert report.iloc[0][["playlist", "generated", "issue", "name", "artist"]].tolist() == [
        "Mine",
        False,
        "unavailable",
        "Song a",
        "Artist A",
    ]
    assert cleanup.issue_counts(report).loc["Mine", "unavailable"] == 1
    with pytest.raises(KeyError):
        cleanup.cleanup_report(sp, h, names=["Other"])


DURATION = {
    "name": "x",
    "duration_ms": 1000,
    "explicit": False,
    "album": {"name": "x"},
    "artists": [{"uri": "x"}],
}
