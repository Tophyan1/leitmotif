"""Which eras sound alike: how much their songs, and how often you played each, have in common."""

import numpy as np
import pandas as pd


def likeness(counts: list[pd.Series]) -> np.ndarray:
    """Era × era, from 0 (no song in common) to 1 (the same songs, in the same proportions): the cosine similarity of
    `counts`, the plays per song of each era, as `detection.similarity_matrix` has it for weeks."""
    table = pd.DataFrame(dict(enumerate(counts))).fillna(0.0).to_numpy(dtype=float).T
    size = np.linalg.norm(table, axis=1, keepdims=True)
    unit = np.divide(table, size, out=np.zeros_like(table), where=size > 0)
    result: np.ndarray = unit @ unit.T
    return result


def in_common(one: pd.Series, other: pd.Series) -> pd.DataFrame:
    """The songs played in both eras, with their plays in `one` and in the `other`; first those played a lot in both."""
    both = pd.DataFrame({"one": one, "other": other}).dropna().astype(int)
    return both.assign(least=both.min(axis=1), most=both.max(axis=1)).sort_values(
        ["least", "most"], ascending=False, kind="stable"
    )[["one", "other"]]
