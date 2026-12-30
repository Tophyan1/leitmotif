"""Scores for how much a track defines a period, beyond raw play counts.

The combined score (see `era_scores`) multiplies a volume term by how specific the track is to the era:

- each play is weighted by how much of the track was heard and how deliberately it was started;
- volume is log(1 + the most weighted plays in any 7 days of the era) by default ("burst": the songs you couldn't
  stop playing), or log(1 + all weighted plays in the era) ("total"); the log keeps a binge from drowning the rest;
- specificity is the smoothed lift of the track's share of listening in the era over its share overall,
  so songs played steadily for years ("evergreens") stop topping every era.
"""

from typing import Literal

import numpy as np
import pandas as pd
import spotipy

from leitmotif.export import (
    ARTIST,
    FULL_LISTEN_MS,
    TITLE,
    Date,
    Moment,
    filter_by_date,
    moments,
    played_uris,
    tracks_only,
)
from leitmotif.metadata import get_tracks, tracks_frame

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
        played_uris(music).map(durations).astype("float")
        if durations is not None
        else pd.Series(np.nan, index=music.index)
    )
    duration = duration.where(duration > 0, FULL_LISTEN_MS)  # unknown: a play that counts is a complete one
    completion = (music["ms_played"] / duration).clip(upper=1.0)

    intent = music["reason_start"].astype("object").map(start_weights).fillna(1.0).astype("float")
    intent = intent * np.where(music["shuffle"].fillna(False), shuffle_factor, 1.0)
    return (completion * intent).rename("weight")


def listening_weights(sp: spotipy.Spotify, history: pd.DataFrame) -> pd.Series:
    """`play_weights` with track durations from the Spotify API (cached, see `metadata`)."""
    durations = tracks_frame(get_tracks(sp, played_uris(tracks_only(history))))
    return play_weights(history, durations.set_index("spotify_track_uri")["duration_ms"])


def weights_for(music: pd.DataFrame, weights: pd.Series | None) -> pd.Series:
    """The weight of each play in `music`, from per-play `weights` of the same history (matched by row); 1 without them.

    Raises if a play has no weight: the weights are then from another history, e.g. an older export, and would end up
    on the wrong plays. Weights for more plays are fine, so `music` can be a part of the history.
    """
    if weights is None:
        return pd.Series(1.0, index=music.index)
    matched = weights.reindex(music.index)
    if missing := int(matched.isna().sum()):
        raise ValueError(
            f"{missing:,} of {len(music):,} plays have no weight; compute the weights again from this history "
            "(scoring.listening_weights)"
        )
    return matched


def era_scores(
    history: pd.DataFrame,
    start: Date | None,
    end: Date | None,
    weights: pd.Series | None = None,
    pseudocount: float = 5.0,
    max_lift: float = 10.0,
    volume: Literal["burst", "total"] = "burst",
    burst_days: int = 7,
    by: Moment = "ended",
) -> pd.DataFrame:
    """Every track played from `start` (included) to `end` (excluded), ranked by the combined score, with the parts
    of the score.

    `weights` is a per-play weight aligned with `history` (default: 1 per play, i.e. raw counts).
    Lift is smoothed as (observed + pseudocount) / (expected + pseudocount), where expected is the
    track's overall share of weighted listening times the era's total, then clipped to [1, max_lift].
    Volume is log(1 + `burst`), the most weighted plays in any `burst_days` consecutive calendar days (UTC) of the
    era, or with `volume="total"` log(1 + all weighted plays in the era). `by` is the time of a play that counts.
    """
    if volume not in ("burst", "total"):
        raise ValueError(f"volume must be 'burst' or 'total', not {volume!r}")
    music = tracks_only(history)
    weight = weights_for(music, weights)
    music = music.assign(weight=weight)
    in_era = filter_by_date(music, start, end, by=by)

    keys = ["spotify_track_uri"]
    overall = music.groupby(keys, observed=True)["weight"].sum()
    era_tracks = in_era.groupby(keys, observed=True).agg(
        name=(TITLE, "first"),
        artist=(ARTIST, "first"),
        streams=("ts", "size"),
        weighted=("weight", "sum"),
    )
    expected = overall.reindex(era_tracks.index) / overall.sum() * in_era["weight"].sum()
    lift = ((era_tracks["weighted"] + pseudocount) / (expected + pseudocount)).clip(1.0, max_lift)
    burst = best_window(in_era, burst_days, by).reindex(era_tracks.index).fillna(0.0)
    return (
        era_tracks.assign(
            burst=burst,
            expected=expected,
            lift=lift,
            volume=np.log1p(burst if volume == "burst" else era_tracks["weighted"]),
            score=lambda x: x["volume"] * x["lift"],
            era_share_of_track=era_tracks["weighted"] / overall.reindex(era_tracks.index),
        )
        .sort_values(["score", "weighted"], ascending=False)
        .reset_index()
    )


def best_window(plays: pd.DataFrame, days: int = 7, by: Moment = "ended") -> pd.Series:
    """Per track: the most `weight` in any `days` consecutive calendar days (UTC), from columns
    spotify_track_uri, `by` (see `export.moments`) and weight. See `best_windows` for when that was."""
    return best_windows(plays, days, by)["burst"]


def best_windows(plays: pd.DataFrame, days: int = 7, by: Moment = "ended") -> pd.DataFrame:
    """Per track: `burst`, the most `weight` in any `days` consecutive calendar days (UTC), and `start`, the first
    day of that window (the earliest one if several are equal), from columns spotify_track_uri, weight
    and `ts`, or `started` if `by` says so.

    A best window always starts on the day of a play, so for each play the window [its day, its day + `days`) is
    summed with a cumulative sum over the plays sorted by track and time.
    """
    if plays.empty:
        return pd.DataFrame(
            {"burst": pd.Series(dtype="float"), "start": pd.Series(dtype="datetime64[ns, UTC]")},
            index=pd.Index([], name="spotify_track_uri"),
        )
    data = pd.DataFrame(
        {
            "track": plays["spotify_track_uri"].astype("object").to_numpy(),
            "day": moments(plays, by).dt.tz_convert("UTC").dt.floor("D").dt.tz_localize(None).to_numpy(),
            "weight": plays["weight"].to_numpy(dtype="float"),
        }
    ).sort_values(["track", "day"], ignore_index=True)
    codes, tracks = pd.factorize(data["track"])
    day_number = (data["day"] - pd.Timestamp("1970-01-01")).dt.days.to_numpy()
    span = int(day_number.max() - day_number.min()) + days + 1
    keys = codes.astype("int64") * span + (day_number - day_number.min())
    window_end = np.searchsorted(keys, keys + days, side="left")
    cumulative = np.concatenate([[0.0], np.cumsum(data["weight"].to_numpy())])
    window = cumulative[window_end] - cumulative[np.arange(len(data))]
    best = pd.Series(window.round(9)).groupby(codes).idxmax().to_numpy()  # rounded: cumulative sums carry tiny errors
    return pd.DataFrame(
        {"burst": window[best], "start": data["day"].dt.tz_localize("UTC").to_numpy()[best]},
        index=pd.Index(tracks, name="spotify_track_uri"),
    ).assign(start=lambda x: pd.to_datetime(x["start"], utc=True))
