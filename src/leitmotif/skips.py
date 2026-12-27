"""What counts as a skip, for every feature (ADR 0010): the forward button before half of the track."""

import pandas as pd

from leitmotif.metadata import cached_recordings
from leitmotif.scoring import FULL_LISTEN_MS


def early_skips(music: pd.DataFrame, durations: pd.Series | None = None) -> pd.Series:
    """Whether each music play was skipped: ended with the forward button before half of the track.

    `durations` maps the played track's URI to ms (default: the metadata cache). For tracks without one, before 30
    seconds. The export's own `skipped` isn't used: it is false for every play from 2015 to October 2022.
    """
    if durations is None:
        durations = cached_recordings()["duration_ms"]
    length = music["spotify_track_uri"].astype("object").map(durations).astype("float")
    too_early = (length / 2).where(length > 0, FULL_LISTEN_MS)
    return ((music["reason_end"] == "fwdbtn") & (music["ms_played"] < too_early)).fillna(False).astype(bool)
