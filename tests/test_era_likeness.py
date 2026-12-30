import numpy as np
import pandas as pd
import pytest

from leitmotif.era_likeness import in_common, likeness


def test_likeness_goes_by_songs_and_how_much_they_were_played():
    like = likeness(
        [pd.Series({"a": 1, "b": 1}), pd.Series({"a": 10, "b": 10}), pd.Series({"a": 5}), pd.Series({"c": 2})]
    )
    assert like[0, 1] == pytest.approx(1)  # however much was played in all
    assert like[0, 2] == pytest.approx(np.sqrt(0.5))
    assert like[0, 3] == 0


def test_an_era_without_plays_is_like_none():
    assert likeness([pd.Series({"a": 1}), pd.Series(dtype=int)])[0, 1] == 0


def test_in_common_starts_with_what_was_played_most_in_both():
    both = in_common(pd.Series({"a": 90, "b": 5, "c": 4, "d": 3}), pd.Series({"a": 1, "b": 5, "c": 9}))
    assert list(both.itertuples(name=None)) == [("b", 5, 5), ("c", 4, 9), ("a", 90, 1)]
