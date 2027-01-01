"""The ones that got away: songs you heard to the end a few times and then forgot, without them ever defining an era.

No sign tells which of them you liked best, so they aren't ranked: each playlist is a random hand of them, dealt like
cards. None comes back until all have had their turn (ADR 0017).
"""

import hashlib
import math
from collections.abc import Collection

import pandas as pd

from leitmotif.era_ranking import era_ranking
from leitmotif.eras import Era, music_eras_only
from leitmotif.export import ARTIST, TITLE, counted, played_uris
from leitmotif.metadata import cached_recordings
from leitmotif.playlists.evergreens import evergreen_ranking
from leitmotif.playlists.rediscover import rediscover_ranking
from leitmotif.playlists.selection import best_songs
from leitmotif.skips import early_skips
from leitmotif.songs import merge_releases

MIN_PLAYS, MAX_PLAYS = 3, 12
HEARD = 0.8  # of the song, to count as heard to the end
MIN_DAYS = 3  # on which it was heard to the end
MAX_SKIPPED = 0.2
QUIET_MONTHS = 12
ERA_SONGS = 100  # as in the playlist of an era
MAX_PER_ARTIST = 2
PLAYLIST_LENGTH = 50


def got_away(history: pd.DataFrame, eras: list[Era], weights: pd.Series | None = None) -> pd.DataFrame:
    """Every song that got away: `spotify_track_uri`, `name`, `artist` and `plays`, in no order that means anything.

    They have 3 to 12 plays of at least 30 seconds, were heard to the end on 3 different days (UTC) or more, skipped in
    at most a fifth of all plays, and not played in the last 12 months up to the last music play. Songs in the playlist
    of an era, Rediscover or Evergreens are left out. If the length of a song isn't known, it was heard to the end when
    it ended by itself.
    """
    music = merge_releases(history)
    length = played_uris(music).map(cached_recordings()["duration_ms"]).astype("float")
    to_the_end = (music["ms_played"] >= HEARD * length).where(length > 0, music["reason_end"] == "trackdone")
    song = music["spotify_track_uri"].astype("object")
    days = music["ts"].dt.floor("D")[to_the_end.fillna(False).astype(bool)].groupby(song).nunique()
    songs = music.groupby(song).agg(name=(TITLE, "first"), artist=(ARTIST, "first"), last_played=("ts", "max"))
    songs["plays"] = counted(music).groupby(song).size().reindex(songs.index, fill_value=0)
    fits = (
        songs["plays"].between(MIN_PLAYS, MAX_PLAYS)
        & (days.reindex(songs.index, fill_value=0) >= MIN_DAYS)
        & (early_skips(music).groupby(song).mean() <= MAX_SKIPPED)
        & songs["artist"].notna()
        & (songs["last_played"] <= music["ts"].max() - pd.DateOffset(months=QUIET_MONTHS))
    )
    others = [era_ranking(music, era, ERA_SONGS, weights=weights) for era in music_eras_only(eras)]
    others += [rediscover_ranking(music, eras, weights), evergreen_ranking(music, eras, weights)]
    song_of = dict(zip(music["played_uri"], music["spotify_track_uri"], strict=True))
    listed = {song_of[uri] for ranking in others for uri in ranking["spotify_track_uri"]}
    found: pd.DataFrame = songs.loc[fits & ~songs.index.isin(listed), ["name", "artist", "plays"]]
    return found.reset_index()


def deal(pool: pd.DataFrame, dealt: Collection[str] = (), last: Collection[str] = ()) -> pd.DataFrame:
    """The next hand of a `pool` of songs: up to 50 that aren't in `dealt` or `last`, at most 2 per artist.

    An artist with many songs left is dealt in time, so that the limit doesn't leave a few songs for a last tiny hand.
    The same pool and `last` hand always give the same songs, which a page that shows them relies on.
    """
    seed = "".join(last)
    left = pool[~pool["spotify_track_uri"].isin([*dealt, *last])]
    order = left["spotify_track_uri"].map(lambda uri: hashlib.sha256(f"{seed}{uri}".encode()).hexdigest())
    left = left.loc[order.sort_values().index].reset_index(drop=True)
    artist = left.groupby("artist")["artist"]
    later = MAX_PER_ARTIST * (math.ceil(len(left) / PLAYLIST_LENGTH) - 1)  # so many fit in the hands after it
    waits = artist.cumcount() >= artist.transform("size") - later
    hand = best_songs(left.loc[waits.sort_values(kind="stable").index], MAX_PER_ARTIST, PLAYLIST_LENGTH)
    return left[left["spotify_track_uri"].isin(hand["spotify_track_uri"])].reset_index(drop=True)


def next_hand(pool: pd.DataFrame, hand: Collection[str], dealt: Collection[str]) -> tuple[list[str], list[str]]:
    """The songs after this `hand`, and all that were `dealt` before them. When every song had its turn, it starts again
    with all but the last hand. Raises `ValueError` if there are no others."""
    for before in ([*dealt, *hand], [*hand]):
        new: list[str] = deal(pool, before, hand)["spotify_track_uri"].tolist()
        if new:
            return new, before
    raise ValueError("There are no other songs to deal")
