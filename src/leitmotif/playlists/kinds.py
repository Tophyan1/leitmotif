"""The kinds of playlists: how each is built, and what the website says about it.

A new kind needs its ranking in a module of its own and a line in `KINDS`; refreshing, the registry and the website's
Playlists page then know it.
"""

from collections.abc import Callable
from dataclasses import dataclass

import pandas as pd

from leitmotif.era_ranking import era_ranking
from leitmotif.eras import load_eras
from leitmotif.playlists.evergreens import evergreen_ranking
from leitmotif.playlists.found_in import found_in, years_found
from leitmotif.playlists.got_away import deal, got_away
from leitmotif.playlists.life_in_songs import life_in_songs
from leitmotif.playlists.long_obsessions import long_obsessions
from leitmotif.playlists.rediscover import rediscover_ranking
from leitmotif.playlists.registry import RegisteredPlaylist, current_era
from leitmotif.playlists.seasonal import SEASONS, seasonal_ranking

Ranking = Callable[[RegisteredPlaylist, pd.DataFrame, pd.Series | None], pd.DataFrame]


@dataclass(frozen=True)
class Kind:
    """`ranking` gives the songs of a registered playlist from the history and the weights, in order. `about` describes
    the playlist, where "{source}" becomes its `source`.

    There is one playlist of a kind with a `name`, one for each of its `sources`, or else one for each era. `sources_in`
    gives those that depend on the history, and `title` names them. `uses_eras` says that its `source` starts with an
    eras file: the songs change when that file does. With a `section`, the website shows them under that heading,
    whether they are made yet or not. With a `pool`, a playlist has a random hand of its songs, and keeps them until you
    deal new ones. With `only_playable`, songs that Spotify can't play in your country are left out (the `left_out` of
    a playlist, see `refresh.with_playable_songs`); playlists of other kinds keep them, as they may come back.
    """

    ranking: Ranking
    about: str
    uses_eras: bool = False
    name: str = ""
    sources: tuple[str, ...] = ()
    sources_in: Callable[[pd.DataFrame], list[str]] | None = None
    title: str = "{source}"
    section: str = ""
    pool: Ranking | None = None
    only_playable: bool = False

    def describe(self, source: str) -> str:
        return self.about.replace("{source}", source)

    def name_of(self, source: str) -> str:
        return self.name or self.title.replace("{source}", source)


def _seasonal(entry: RegisteredPlaylist, history: pd.DataFrame, weights: pd.Series | None) -> pd.DataFrame:
    if entry.source not in SEASONS:
        raise KeyError(f"No season {entry.source!r} in seasonal.SEASONS (playlist {entry.name!r})")
    return seasonal_ranking(history, SEASONS[entry.source], weights)


def _pool(entry: RegisteredPlaylist, history: pd.DataFrame, weights: pd.Series | None) -> pd.DataFrame:
    return got_away(history, load_eras(entry.eras_file), weights)


def _hand(entry: RegisteredPlaylist, history: pd.DataFrame, weights: pd.Series | None) -> pd.DataFrame:
    if entry.songs:
        return pd.DataFrame({"spotify_track_uri": entry.songs})
    return deal(_pool(entry, history, weights))


KINDS = {  # in the order the website shows them; the names are kept in `data/playlists.toml`
    "rediscover": Kind(
        lambda entry, history, weights: rediscover_ranking(history, load_eras(entry.eras_file), weights),
        "Songs that once defined an era and have mostly faded since.",
        uses_eras=True,
        name="Rediscover",
    ),
    "evergreens": Kind(
        lambda entry, history, weights: evergreen_ranking(history, load_eras(entry.eras_file), weights),
        "Songs that keep coming back, era after era.",
        uses_eras=True,
        name="Evergreens",
    ),
    "obsessions": Kind(
        lambda entry, history, weights: long_obsessions(history, weights),
        "Songs you kept playing for months, in time order.",
        name="Obsessions",
    ),
    "life": Kind(
        lambda entry, history, weights: life_in_songs(
            history, load_eras(entry.eras_file), weights, left_out=entry.left_out
        ),
        "A few songs from each era, in the order you lived through them.",
        uses_eras=True,
        name="My life in 50 songs",
        only_playable=True,
    ),
    "got_away": Kind(
        _hand,
        "Songs you heard to the end a few times and then forgot, 50 at a time, in no particular order.",
        uses_eras=True,
        name="The ones that got away",
        pool=_pool,
    ),
    "era": Kind(
        lambda entry, history, weights: era_ranking(history, current_era(entry), 100, "score", weights),
        "Songs that define this era, and the ones you played most in it.",
        uses_eras=True,
    ),
    "seasonal": Kind(_seasonal, "Songs that come back every {source}.", sources=tuple(SEASONS)),
    "found": Kind(
        lambda entry, history, weights: found_in(history, int(entry.source)),
        "Songs you first played in {source}, the ones you played most since first.",
        sources_in=lambda history: [str(year) for year in years_found(history)],
        title="Found in {source}",
        section="Found in a year",
    ),
}
