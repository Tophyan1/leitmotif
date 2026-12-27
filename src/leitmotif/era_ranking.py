"""The top songs of an era, for playlists and previews. Only ranks; `playlists.writing` writes to Spotify."""

from typing import Literal

import pandas as pd

from leitmotif.eras import Era
from leitmotif.export import filter_by_date, tracks_only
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
    merged: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """An era's top tracks, best first.

    `ranking="score"` (default) uses `scoring.era_scores`: tracks that define the era rather than evergreens;
    pass `weights` from `scoring.listening_weights` to count full, deliberate listens more. `"streams"` ranks by
    raw stream count. A song's releases and edits count together (see `songs`) and appear as the one played most in
    the era.

    With a `limit`, the era's most played songs (by weighted plays, `keep_share` of the limit: 15 of 100) are always in,
    also all-time favourites that score low because they are played as much at other times. They take the places of
    the lowest scores.

    When ranking several eras by score, pass `merged=merge_releases(history)`, so the songs aren't merged again for
    each.
    """
    if ranking == "streams":
        return top_tracks(filter_by_date(history, era.start, era.end), limit=limit)
    if ranking == "score":
        merged = merge_releases(history) if merged is None else merged
        scores = era_scores(merged, era.start, era.end, weights)
        if limit is not None:
            kept = scores["weighted"].nlargest(round(limit * keep_share)).index
            others = scores.index.difference(kept, sort=False)[: limit - len(kept)]
            scores = scores.loc[kept.union(others)].reset_index(drop=True)  # sorted: best score first
        return _as_played(scores, history, merged, era)
    raise ValueError(f"ranking must be 'score' or 'streams', not {ranking!r}")


def _as_played(songs: pd.DataFrame, history: pd.DataFrame, merged: pd.DataFrame, era: Era) -> pd.DataFrame:
    """`songs` (rows by song) with the URI, name and artist of the track played most in the era for each."""
    played = filter_by_date(tracks_only(history), era.start, era.end)
    played = pd.DataFrame(
        {
            "track": played["spotify_track_uri"].astype("object"),
            "name": played["master_metadata_track_name"],
            "artist": played["master_metadata_album_artist_name"],
            "song": merged.loc[played.index, "spotify_track_uri"].astype("object"),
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
    merged = merge_releases(history) if ranking == "score" else None
    return {era.name: era_ranking(history, era, limit, ranking, weights, merged=merged) for era in eras}
