import pandas as pd

from leitmotif.credits import credited, written_as


def track(*names):
    return {
        "name": "Song",
        "duration_ms": 1,
        "explicit": False,
        "album": {"name": "Album"},
        "artists": [{"uri": f"spotify:artist:{name}", "name": name} for name in names],
    }


def test_everybody_is_credited_in_spotifys_order():
    assert credited(track("Guest", "Main"), "Main") == ["Guest", "Main"]
    assert credited(track("MARLOW", "Guest", "Guest"), "Marlow") == ["Marlow", "Guest"]  # as in the export


def test_the_exports_artist_is_never_lost():
    assert credited(track("New Name"), "Old Name") == ["Old Name", "New Name"]
    assert credited(track("A", "B"), "Various Artists") == ["A", "B"]
    assert credited(track(""), "Main") == ["Main"]  # Spotify blanks the names of songs it has removed


def test_without_details_or_names():
    assert credited(None, "Main") == ["Main"]
    assert credited(None, pd.NA) == []
    assert credited(track("A"), None) == ["A"]


def test_names_are_written_as_in_the_history():
    assert written_as(["Marlow", "MARLOW", "Other"]) == {"marlow": "Marlow", "other": "Other"}
