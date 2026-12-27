"""Long obsessions: songs you kept playing for months, in the order you got hooked on them.

A song's place is set by its best 90 days (see `obsessions.obsessions`), with remixes and edits counted as the same song.
"""

import pandas as pd

from leitmotif.obsessions import obsessions

DAYS = 90
MIN_BURST = 30.0  # weighted plays in the best 90 days: about one every three days


def long_obsessions(history: pd.DataFrame, weights: pd.Series | None = None) -> pd.DataFrame:
    """Songs with at least `MIN_BURST` weighted plays in their best `DAYS` days, by when those days started.

    Of songs that started on the same day, the bigger obsession comes first. There is no limit on the number of songs or on songs
    per artist. Columns as in `obsessions.obsessions`; `weights` are per-play weights aligned with `history` (default:
    1 per play).
    """
    found = obsessions(history, weights, min_burst=MIN_BURST, days=DAYS, versions=True)
    return found.sort_values("start", kind="stable", ignore_index=True)  # `found` is sorted by burst
