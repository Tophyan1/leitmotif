"""Scores for how much a track defines a period, beyond raw play counts.

The combined score (see `era_scores`) multiplies a volume term by how specific the track is to the era:

- each play is weighted by how much of the track was heard and how deliberately it was started;
- volume is log(1 + weighted plays in the era), so a binge can't drown everything else;
- specificity is the smoothed lift of the track's share of listening in the era over its share overall,
  so songs played steadily for years ("evergreens") stop topping every era.
"""

import numpy as np
import pandas as pd
import spotipy

from leitmotif.export import filter_by_date, tracks_only
from leitmotif.metadata import get_tracks, tracks_frame

FULL_LISTEN_MS = 30_000  # used as completion when a track's duration is unknown: Spotify's stream threshold

# How deliberately a play was started. Plays on shuffle get SHUFFLE_FACTOR on top.
START_WEIGHTS = {
    "backbtn": 2.0,  # went back to hear it again
    "clickrow": 1.5,  # picked it directly
    "playbtn": 1.0,
    "trackdone": 1.0,  # previous track ended: the queue moved on
    "fwdbtn": 1.0,  # previous track skipped
    "appload": 1.0,
    "remote": 0.5,
    "unknown": 1.0,
    "trackerror": 0.5,
}
SHUFFLE_FACTOR = 0.7


def play_weights(
    history: pd.DataFrame,
    durations: pd.Series | None = None,
    start_weights: dict[str, float] | None = None,
    shuffle_factor: float = SHUFFLE_FACTOR,
) -> pd.Series:
    """Weight per music play: completion × intentionality.

    `durations` maps spotify_track_uri to duration_ms (e.g. from `metadata.tracks_frame`). Completion is
    `ms_played / duration`, capped at 1; without a known duration, `ms_played / 30 s`, capped at 1.
    Start reasons not in `start_weights` count 1.0.
    """
    music = tracks_only(history)
    start_weights = START_WEIGHTS if start_weights is None else start_weights

    duration = (
        music["spotify_track_uri"].astype("object").map(durations).astype("float")
        if durations is not None
        else pd.Series(np.nan, index=music.index)
    )
    duration = duration.where(duration > 0, FULL_LISTEN_MS)
    completion = (music["ms_played"] / duration).clip(upper=1.0)

    intent = music["reason_start"].astype("object").map(start_weights).fillna(1.0).astype("float")
    intent = intent * np.where(music["shuffle"].fillna(False), shuffle_factor, 1.0)
    return (completion * intent).rename("weight")


def listening_weights(sp: spotipy.Spotify, history: pd.DataFrame) -> pd.Series:
    """`play_weights` with track durations from the Spotify API (cached, see `metadata`)."""
    durations = tracks_frame(get_tracks(sp, tracks_only(history)["spotify_track_uri"]))
    return play_weights(history, durations.set_index("spotify_track_uri")["duration_ms"])


def era_scores(
    history: pd.DataFrame,
    start: str | None,
    end: str | None,
    weights: pd.Series | None = None,
    pseudocount: float = 5.0,
    max_lift: float = 10.0,
) -> pd.DataFrame:
    """Every track played from `start` (included) to `end` (excluded), ranked by the combined score, with the parts of the score.

    `weights` is a per-play weight aligned with `history` (default: 1 per play, i.e. raw counts).
    Lift is smoothed as (observed + pseudocount) / (expected + pseudocount), where expected is the
    track's overall share of weighted listening times the era's total, then clipped to [1, max_lift].
    """
    music = tracks_only(history)
    weight = pd.Series(1.0, index=music.index) if weights is None else weights.reindex(music.index).fillna(0.0)
    music = music.assign(weight=weight)
    in_era = filter_by_date(music, start, end)

    keys = ["spotify_track_uri"]
    overall = music.groupby(keys, observed=True)["weight"].sum()
    era_tracks = in_era.groupby(keys, observed=True).agg(
        name=("master_metadata_track_name", "first"),
        artist=("master_metadata_album_artist_name", "first"),
        streams=("ts", "size"),
        weighted=("weight", "sum"),
    )
    expected = overall.reindex(era_tracks.index) / overall.sum() * in_era["weight"].sum()
    lift = ((era_tracks["weighted"] + pseudocount) / (expected + pseudocount)).clip(1.0, max_lift)
    return (
        era_tracks.assign(
            expected=expected,
            lift=lift,
            volume=np.log1p(era_tracks["weighted"]),
            score=lambda x: x["volume"] * x["lift"],
            era_share_of_track=era_tracks["weighted"] / overall.reindex(era_tracks.index),
        )
        .sort_values(["score", "weighted"], ascending=False)
        .reset_index()
    )
