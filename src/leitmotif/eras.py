"""Finding eras in the listening history itself.

Both methods start from a weekly listening profile (weighted plays per artist or per track):

- `coherent_eras` (main): stretches of weeks that all sound alike, found on their own; weeks that fit no such
  stretch (transitions, thin listening) belong to no era.
- `novelty` / `detect_boundaries`: split the whole history where the weeks before a point stop resembling the weeks
  after it (every week ends up in some era).
"""

from itertools import pairwise
from typing import Literal

import numpy as np
import pandas as pd

from leitmotif.export import tracks_only
from leitmotif.playlists import Era

ITEM_COLUMNS = {"artist": "master_metadata_album_artist_name", "track": "spotify_track_uri"}


def weekly_profiles(
    history: pd.DataFrame, weights: pd.Series | None = None, by: Literal["artist", "track"] = "artist"
) -> pd.DataFrame:
    """Weeks × artists (or tracks): weighted plays per week, with empty weeks included as zero rows.

    Weeks start on Monday (UTC). `weights` as from `scoring.listening_weights`; default 1 per play.
    """
    music = tracks_only(history)
    weight = pd.Series(1.0, index=music.index) if weights is None else weights.reindex(music.index).fillna(0.0)
    week = music["ts"].dt.tz_convert("UTC").dt.tz_localize(None).dt.to_period("W-SUN").dt.start_time
    profiles = (
        pd.DataFrame({"week": week, "item": music[ITEM_COLUMNS[by]].astype("object"), "weight": weight})
        .dropna(subset=["item"])
        .pivot_table(index="week", columns="item", values="weight", aggfunc="sum", fill_value=0.0)
    )
    all_weeks = pd.date_range(profiles.index.min(), profiles.index.max(), freq="7D")
    return profiles.reindex(all_weeks, fill_value=0.0).rename_axis("week")


def similarity_matrix(
    profiles: pd.DataFrame, smooth_weeks: int = 4, min_plays: float = 40.0
) -> tuple[np.ndarray, np.ndarray]:
    """Week × week cosine similarity of profiles summed over `smooth_weeks` (centred), and which weeks are usable.

    A week is usable when its smoothed profile has at least `min_plays` (weighted) plays.
    """
    smooth = profiles.rolling(smooth_weeks, center=True, min_periods=1).sum()
    values = smooth.to_numpy()
    norms = np.linalg.norm(values, axis=1, keepdims=True)
    unit = np.divide(values, norms, out=np.zeros_like(values), where=norms > 0)
    return unit @ unit.T, smooth.sum(axis=1).to_numpy() >= min_plays


def coherent_eras(
    profiles: pd.DataFrame,
    bar: float = 0.65,
    min_weeks: int = 8,
    smooth_weeks: int = 4,
    min_plays: float = 40.0,
) -> list[Era]:
    """Eras found on their own: stretches of at least `min_weeks` weeks whose weeks resemble each other.

    A stretch scores the sum over its pairs of weeks of (similarity - `bar`); unusable weeks count -1 against it.
    The best-scoring stretch becomes an era, its weeks are taken, and the search repeats until no stretch scores
    above 0. A higher `bar` gives shorter, tighter eras and leaves more weeks out. Returned in date order, named by
    their months.
    """
    similarity, usable = similarity_matrix(profiles, smooth_weeks, min_plays)
    gain = similarity - bar
    np.fill_diagonal(gain, 0.0)
    gain[~usable, :] = -1.0
    gain[:, ~usable] = -1.0
    n = len(gain)
    taken = np.zeros(n, dtype=bool)
    stretches: list[tuple[int, int]] = []
    while True:
        blocked = gain.copy()
        blocked[taken, :] = -1e6
        blocked[:, taken] = -1e6
        prefix = np.zeros((n + 1, n + 1))
        prefix[1:, 1:] = blocked.cumsum(axis=0).cumsum(axis=1)
        best_score, best = 0.0, None
        for i in range(n - min_weeks + 1):
            j = np.arange(i + min_weeks, n + 1)
            scores = prefix[j, j] - prefix[i, j] - prefix[j, i] + prefix[i, i]
            k = int(scores.argmax())
            if scores[k] > best_score:
                best_score, best = scores[k], (i, int(j[k]))
        if best is None:
            break
        taken[best[0] : best[1]] = True
        stretches.append(best)
    weeks = profiles.index
    eras = []
    for i, j in sorted(stretches):
        start, end = weeks[i], weeks[j - 1] + pd.Timedelta(days=7)
        eras.append(
            Era(name=f"{start:%Y-%m} to {weeks[j - 1]:%Y-%m}", start=f"{start:%Y-%m-%d}", end=f"{end:%Y-%m-%d}")
        )
    return eras


def novelty(profiles: pd.DataFrame, window: int = 8, min_plays: float = 0.0) -> pd.Series:
    """Per week: 1 - cosine similarity of the `window` weeks before it and the `window` weeks after it (0 to 1).

    Weeks closer than `window` to either end, or where either side has less than `min_plays` (weighted) plays, get
    NaN: comparing a nearly empty stretch with a busy one says nothing about taste.
    """
    values = profiles.to_numpy()
    cumulative = np.vstack([np.zeros(values.shape[1]), values.cumsum(axis=0)])
    scores = np.full(len(values), np.nan)
    for i in range(window, len(values) - window + 1):
        before = cumulative[i] - cumulative[i - window]
        after = cumulative[i + window] - cumulative[i]
        if min(before.sum(), after.sum()) < max(min_plays, np.finfo(float).tiny):
            continue
        norms = np.linalg.norm(before) * np.linalg.norm(after)
        if norms > 0:
            scores[i] = 1.0 - before @ after / norms
    return pd.Series(scores, index=profiles.index, name="novelty")


def detect_boundaries(
    novelty_curve: pd.Series, min_gap_weeks: int = 13, threshold: float = 0.0, max_boundaries: int | None = None
) -> list[pd.Timestamp]:
    """Weeks where novelty peaks: the highest peaks first, each at least `min_gap_weeks` from any chosen one.

    A week counts only if it is a local maximum with novelty at least `threshold`; at most `max_boundaries` are
    kept. Returned in date order.
    """
    curve = novelty_curve.dropna()
    is_peak = (curve >= curve.shift(1, fill_value=-np.inf)) & (curve >= curve.shift(-1, fill_value=-np.inf))
    candidates = curve[is_peak & (curve >= threshold)].sort_values(ascending=False)
    chosen: list[pd.Timestamp] = []
    for week in candidates.index:
        if max_boundaries is not None and len(chosen) >= max_boundaries:
            break
        if all(abs((week - other).days) >= 7 * min_gap_weeks for other in chosen):
            chosen.append(week)
    return sorted(chosen)


def eras_from_boundaries(boundaries: list[pd.Timestamp], start: pd.Timestamp, end: pd.Timestamp) -> list[Era]:
    """Consecutive eras between the boundaries, named by their months (rename them as you like)."""
    edges = [pd.Timestamp(start).normalize(), *boundaries, pd.Timestamp(end).normalize() + pd.Timedelta(days=1)]
    return [Era(name=f"{a:%Y-%m} to {b:%Y-%m}", start=f"{a:%Y-%m-%d}", end=f"{b:%Y-%m-%d}") for a, b in pairwise(edges)]


def boundary_distances(detected: list[pd.Timestamp], reference: list[pd.Timestamp]) -> pd.Series:
    """For every reference boundary: weeks to the nearest detected boundary (NaN if nothing was detected)."""
    if not detected:
        return pd.Series(np.nan, index=pd.DatetimeIndex(reference), name="weeks_off")
    found = pd.DatetimeIndex(detected)
    return pd.Series(
        [min(abs((found - ref).days)) / 7 for ref in reference], index=pd.DatetimeIndex(reference), name="weeks_off"
    )
