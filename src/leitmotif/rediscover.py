"""Rediscover: songs that once defined an era and have mostly faded since.

A song counts as faded when its weighted plays in the last months of the export are at most a small share of those
in its best era (the one where it scores highest, see `scoring.era_scores`). A few recent plays are fine.
"""

import pandas as pd

from leitmotif.export import tracks_only
from leitmotif.playlists import Era, music_eras_only
from leitmotif.scoring import era_scores

RECENT_MONTHS = 6
MAX_RECENT_SHARE = 0.1
MAX_PER_ARTIST = 2
PLAYLIST_LENGTH = 50


def merge_releases(history: pd.DataFrame) -> pd.DataFrame:
    """Music plays with one `spotify_track_uri` per song (same title and artist, ignoring case): its most played one.

    Spotify gives the single, the album version and re-uploads different URIs; without this, a song still played
    from another release would look forgotten.
    """
    music = tracks_only(history)
    uris = music["spotify_track_uri"].astype("object")
    keys = [  # a play without a title or artist is matched by its URI only
        music[column].str.casefold().astype("object").fillna(uris)
        for column in ("master_metadata_track_name", "master_metadata_album_artist_name")
    ]
    main = uris.groupby(keys).transform(lambda song: song.value_counts().index[0])
    return music.assign(spotify_track_uri=main.astype("string"))


def rediscover_ranking(
    history: pd.DataFrame,
    eras: list[Era],
    weights: pd.Series | None = None,
    months: int = RECENT_MONTHS,
    max_recent_share: float = MAX_RECENT_SHARE,
    min_score: float = 0.0,
    max_per_artist: int | None = MAX_PER_ARTIST,
    limit: int | None = PLAYLIST_LENGTH,
) -> pd.DataFrame:
    """Faded songs, best first by their highest era score; transitions and quiet periods are ignored.

    "Recent" is the last `months` months up to the last play in `history`, not up to today, so an older export
    doesn't make everything look forgotten. `recent_share` is the weighted plays in that time over those in the
    song's best `era`. `weights` are per-play weights aligned with `history` (default: 1 per play).
    """
    eras = music_eras_only(eras)
    if not eras:
        raise ValueError("No eras to rediscover songs from")
    music = merge_releases(history)
    weight = pd.Series(1.0, index=music.index) if weights is None else weights.reindex(music.index).fillna(0.0)

    scores = pd.concat(
        [era_scores(music, era.start, era.end, weight).assign(era=era.name) for era in eras], ignore_index=True
    )
    best = scores.sort_values(["score", "weighted"], ascending=False, kind="stable").drop_duplicates(
        "spotify_track_uri"
    )

    is_recent = music["ts"] > history["ts"].max() - pd.DateOffset(months=months)
    recent = weight[is_recent].groupby(music.loc[is_recent, "spotify_track_uri"]).sum()
    last_played = music.groupby("spotify_track_uri")["ts"].max()
    best = best.assign(
        recent=best["spotify_track_uri"].map(recent).astype("float").fillna(0.0),
        last_played=best["spotify_track_uri"].map(last_played),
    )
    best["recent_share"] = best["recent"] / best["weighted"]  # NaN (never faded) when the era's plays all weigh 0

    faded = best[(best["recent_share"] <= max_recent_share) & (best["score"] >= min_score)]
    if max_per_artist is not None:
        faded = faded[faded.groupby("artist", observed=True).cumcount() < max_per_artist]
    columns = ["spotify_track_uri", "name", "artist", "era", "score", "weighted", "recent", "recent_share"]
    faded = faded[[*columns, "last_played"]].reset_index(drop=True)
    return faded if limit is None else faded.head(limit)
