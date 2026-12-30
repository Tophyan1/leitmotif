"""The top songs of an era, for playlists and previews. Only ranks; `playlists.writing` writes to Spotify."""

from typing import Literal

import pandas as pd

from leitmotif.eras import Era
from leitmotif.export import Moment, filter_by_date
from leitmotif.scoring import era_scores
from leitmotif.songs import merge_releases
from leitmotif.stats import top_tracks

Ranking = Literal["score", "streams"]
KEEP_SHARE = 0.15  # part of an era playlist reserved for the era's most played songs


def era_ranking(
    history: pd.DataFrame,
    era: Era,
    limit: int | None = 100,
    ranking: Ranking = "score",
    weights: pd.Series | None = None,
    keep_share: float = KEEP_SHARE,
    by: Moment = "ended",
) -> pd.DataFrame:
    """An era's top tracks, best first.

    `ranking="score"` (default) uses `scoring.era_scores`: tracks that define the era rather than evergreens;
    pass `weights` from `scoring.listening_weights` to count full, deliberate listens more. `"streams"` ranks by
    raw stream count. A song's releases and edits count together (see `songs`) and appear as the one played most in
    the era.

    With a `limit`, the era's most played songs (by weighted plays, `keep_share` of the limit: 15 of 100) are always in,
    also all-time favourites that score low because they are played as much at other times. They take the places of
    the lowest scores.

    When ranking several eras by score, pass `merge_releases(history)`, so the songs aren't merged again for each.
    `by` says whether a play belongs to the era it ended or started in.
    """
    if ranking == "streams":
        return top_tracks(filter_by_date(history, era.start, era.end, by=by), limit=limit)
    if ranking == "score":
        merged = merge_releases(history)
        scores = era_scores(merged, era.start, era.end, weights, by=by)
        if limit is not None:
            kept = scores["weighted"].nlargest(round(limit * keep_share)).index
            others = scores.index.difference(kept, sort=False)[: limit - len(kept)]
            scores = scores.loc[kept.union(others)].reset_index(drop=True)  # sorted: best score first
        return _as_played(scores, filter_by_date(merged, era.start, era.end, by=by))
    raise ValueError(f"ranking must be 'score' or 'streams', not {ranking!r}")


def _as_played(songs: pd.DataFrame, played: pd.DataFrame) -> pd.DataFrame:
    """`songs` (rows by song) with the URI, name and artist of the track played most for each, from the era's plays."""
    played = pd.DataFrame(
        {
            "track": played["played_uri"].astype("object"),
            "name": played["played_title"],
            "artist": played["played_artist"],
            "song": played["spotify_track_uri"].astype("object"),
        }
    )
    tracks = played.groupby(["song", "track"]).agg(
        plays=("name", "size"), name=("name", "first"), artist=("artist", "first")
    )
    tracks = tracks.reset_index().assign(main=lambda x: x["song"] == x["track"])  # wins a tie
    tracks = tracks.sort_values(["plays", "main"], ascending=False, kind="stable").drop_duplicates("song")
    tracks = tracks.set_index("song").reindex(songs["spotify_track_uri"].astype("object"))
    return songs.assign(
        spotify_track_uri=tracks["track"].to_numpy(), name=tracks["name"].array, artist=tracks["artist"].array
    )


def era_top_tracks(
    history: pd.DataFrame,
    eras: list[Era],
    limit: int | None = 100,
    ranking: Ranking = "score",
    weights: pd.Series | None = None,
) -> dict[str, pd.DataFrame]:
    """Top tracks per era, keyed by era name: the preview of what `create_era_playlists` would add."""
    plays = merge_releases(history) if ranking == "score" else history
    return {era.name: era_ranking(plays, era, limit, ranking, weights) for era in eras}
