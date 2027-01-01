"""My life in 50 songs: a few songs from each era, in the order of the eras.

The places are shared equally over the eras, and the longest ones get those left over. Each era gives its best songs by
era score, with one song per artist in the whole list, or more only if it wouldn't be full otherwise. The ranking only
decides which songs are in: within an era they are in the order of their best weeks.
"""

from collections import Counter
from collections.abc import Collection
from typing import Any

import pandas as pd

from leitmotif.era_ranking import era_ranking
from leitmotif.eras import Era, music_eras_only
from leitmotif.export import filter_by_date
from leitmotif.scoring import best_windows, weights_for
from leitmotif.songs import merge_releases

PLAYLIST_LENGTH = 50
MIN_ERAS = 5  # with fewer it would be little else than the playlists of those eras


def life_in_songs(
    history: pd.DataFrame,
    eras: list[Era],
    weights: pd.Series | None = None,
    limit: int = PLAYLIST_LENGTH,
    min_eras: int = MIN_ERAS,
    left_out: Collection[str] = (),
) -> pd.DataFrame:
    """Songs in time order: `spotify_track_uri` (the version played most in that era), `name`, `artist`, `era`, `score`
    and `start`, the first day of the song's best 7 days in that era.

    Transitions and quiet periods are ignored. With more eras than places, only the longest have a song. What an era
    can't fill goes to the others. Songs in `left_out` (any release of them) give their place to the next best, such as
    those Spotify can't play. `weights` are per-play weights aligned with `history` (default: 1 per play).
    """
    eras = sorted(music_eras_only(eras), key=lambda era: era.start)
    if len(eras) < min_eras:
        raise ValueError(f"It needs at least {min_eras} eras, and there are {len(eras)}")
    music = merge_releases(history)
    music = music.assign(weight=weights_for(music, weights))
    song_of = dict(zip(music["played_uri"], music["spotify_track_uri"], strict=True))
    out = {song_of.get(uri, uri) for uri in left_out}

    waiting: list[list[Any]] = []  # per era, its songs that aren't in yet, best first
    for era in eras:
        ranking = era_ranking(music, era, None, weights=music["weight"])
        ranking = ranking[ranking["weighted"] > 0].assign(era=era.name)
        ranking["song"] = ranking["spotify_track_uri"].map(song_of)
        ranking = ranking[~ranking["song"].isin(out)]
        best = best_windows(filter_by_date(music, era.start, era.end))["start"]
        waiting.append(list(ranking.assign(start=best.reindex(ranking["song"]).array).itertuples()))

    chosen: list[list[Any]] = [[] for _ in eras]
    songs: set[str] = set()
    artists: Counter[str] = Counter()
    fair = _places(eras, limit)
    per_artist = 1
    while len(songs) < limit and any(waiting):
        for places in (fair, [limit] * len(eras)):
            added = True
            while added:
                added = False
                for era_songs, mine, most in zip(waiting, chosen, places, strict=True):  # in turns
                    era_songs[:] = [song for song in era_songs if song.song not in songs]
                    song = next((song for song in era_songs if artists[str(song.artist)] < per_artist), None)
                    if song is not None and len(mine) < most and len(songs) < limit:
                        mine.append(song)
                        songs.add(song.song)
                        artists[str(song.artist)] += 1
                        added = True
        per_artist += 1
    columns = ["spotify_track_uri", "name", "artist", "era", "score", "start"]
    rows = [song for mine in chosen for song in sorted(mine, key=lambda song: song.start)]
    return pd.DataFrame([[getattr(song, column) for column in columns] for song in rows], columns=columns)


def _places(eras: list[Era], limit: int) -> list[int]:
    """How many songs each era has: equally many, and one more for the longest until all places are given."""
    each, more = divmod(limit, len(eras))
    longest = sorted(range(len(eras)), key=lambda i: eras[i].end - eras[i].start, reverse=True)[:more]
    return [each + (i in longest) for i in range(len(eras))]
