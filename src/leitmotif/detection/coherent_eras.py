"""Finding music eras in the listening history itself.

`coherent_eras` looks for stretches of weeks whose listening (a weekly profile of weighted plays per artist or per
track) all resembles each other. Eras are found on their own: weeks that fit no such stretch (transitions, thin
listening) belong to no era.
"""

from typing import Literal

import numpy as np
import pandas as pd

from leitmotif.eras import Era, EraKind
from leitmotif.export import ARTIST, tracks_only
from leitmotif.scoring import weights_for
from leitmotif.songs import as_played

ITEM_COLUMNS = {"artist": ARTIST, "track": "spotify_track_uri"}


def weekly_profiles(
    history: pd.DataFrame, weights: pd.Series | None = None, by: Literal["artist", "track"] = "track"
) -> pd.DataFrame:
    """Weeks × artists (or tracks): weighted plays per week, with empty weeks included as zero rows.

    Weeks start on Monday (UTC). `weights` as from `scoring.listening_weights`; default 1 per play.
    """
    music = tracks_only(as_played(history))  # tracks, not songs (ADR 0008)
    weight = weights_for(music, weights)
    week = music["ts"].dt.tz_convert("UTC").dt.tz_localize(None).dt.to_period("W-SUN").dt.start_time
    profiles = (
        pd.DataFrame({"week": week, "item": music[ITEM_COLUMNS[by]].astype("object"), "weight": weight})
        .dropna(subset=["item"])
        .pivot_table(index="week", columns="item", values="weight", aggfunc="sum", fill_value=0.0)
    )
    if profiles.empty:
        return profiles.set_axis(pd.DatetimeIndex([], name="week"))
    all_weeks = pd.date_range(profiles.index.min(), profiles.index.max(), freq="7D")
    return profiles.reindex(all_weeks, fill_value=0.0).rename_axis("week")


def similarity_matrix(
    profiles: pd.DataFrame, smooth_weeks: int = 8, min_plays: float = 20.0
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
    bar: float = 0.5,
    min_weeks: int = 12,
    smooth_weeks: int = 8,
    min_plays: float = 20.0,
    include_gaps: bool = False,
) -> list[Era]:
    """Eras found on their own: stretches of at least `min_weeks` weeks whose weeks resemble each other.

    The defaults suit track profiles (`weekly_profiles(..., by="track")`, the default); artist profiles are more
    alike week to week and need a higher `bar` (around 0.65).

    A stretch scores the sum over its pairs of weeks of (similarity - `bar`); unusable weeks count -1 against it.
    The best-scoring stretch becomes an era, its weeks are taken, and the search repeats until no stretch scores
    above 0. A higher `bar` gives shorter, tighter eras and leaves more weeks out. Returned in date order, named by
    their months.

    With `include_gaps`, the periods between (and around) eras are returned too: kind "quiet" when most of their
    weeks have too little listening, "transition" otherwise.
    """
    if profiles.empty:
        return []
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
    weeks = pd.DatetimeIndex(profiles.index)
    week_end = weeks[-1] + pd.Timedelta(days=7)
    eras: list[Era] = []
    cursor = 0
    for start, stop in sorted(stretches):
        if include_gaps and start > cursor:
            eras.append(_gap(weeks, usable, cursor, start, week_end))
        eras.append(_period(weeks, start, stop, week_end, "era"))
        cursor = stop
    if include_gaps and cursor < n:
        eras.append(_gap(weeks, usable, cursor, n, week_end))
    return eras


def _period(weeks: pd.DatetimeIndex, i: int, j: int, week_end: pd.Timestamp, kind: EraKind) -> Era:
    start = weeks[i]
    end = weeks[j] if j < len(weeks) else week_end
    label = f"{start:%Y-%m} to {weeks[j - 1]:%Y-%m}"
    return Era(label if kind == "era" else f"{kind} {label}", start.date(), end.date(), kind)


def _gap(weeks: pd.DatetimeIndex, usable: np.ndarray, i: int, j: int, week_end: pd.Timestamp) -> Era:
    kind: EraKind = "quiet" if (~usable[i:j]).mean() > 0.5 else "transition"
    return _period(weeks, i, j, week_end, kind)
