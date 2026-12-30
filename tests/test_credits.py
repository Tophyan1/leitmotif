import pandas as pd

from leitmotif.credits import credited, written_as


def test_everybody_is_credited_in_spotifys_order():
    assert credited(["Guest", "Main"], "Main") == ["Guest", "Main"]
    assert credited(["MARLOW", "Guest", "Guest"], "Marlow") == ["Marlow", "Guest"]  # as in the export


def test_the_exports_artist_is_never_lost():
    assert credited(["New Name"], "Old Name") == ["Old Name", "New Name"]
    assert credited(["A", "B"], "Various Artists") == ["A", "B"]
    assert credited([""], "Main") == ["Main"]  # Spotify blanks the names of songs it has removed


def test_without_details_or_names():
    assert credited([], "Main") == ["Main"]
    assert credited([], pd.NA) == []
    assert credited(["A"], None) == ["A"]


def test_names_are_written_as_in_the_history():
    assert written_as(["Marlow", "MARLOW", "Other"]) == {"marlow": "Marlow", "other": "Other"}
