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
from leitmotif.playlists.long_obsessions import long_obsessions
from leitmotif.playlists.rediscover import rediscover_ranking
from leitmotif.playlists.registry import RegisteredPlaylist, current_era
from leitmotif.playlists.seasonal import SEASONS, seasonal_ranking

Ranking = Callable[[RegisteredPlaylist, pd.DataFrame, pd.Series | None], pd.DataFrame]


@dataclass(frozen=True)
class Kind:
    """`ranking` gives the songs of a registered playlist from the history and the weights, in order. `about` describes
    the playlist, where "{source}" becomes its `source`.

    There is one playlist of a kind with a `name`, one for each of its `sources`, or else one for each era.
    `uses_eras` says that its `source` starts with an eras file: the songs change when that file does.
    """

    ranking: Ranking
    about: str
    uses_eras: bool = False
    name: str = ""
    sources: tuple[str, ...] = ()

    def describe(self, source: str) -> str:
        return self.about.replace("{source}", source)


def _seasonal(entry: RegisteredPlaylist, history: pd.DataFrame, weights: pd.Series | None) -> pd.DataFrame:
    if entry.source not in SEASONS:
        raise KeyError(f"No season {entry.source!r} in seasonal.SEASONS (playlist {entry.name!r})")
    return seasonal_ranking(history, SEASONS[entry.source], weights)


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
    "era": Kind(
        lambda entry, history, weights: era_ranking(history, current_era(entry), 100, "score", weights),
        "Songs that define this era, and the ones you played most in it.",
        uses_eras=True,
    ),
    "seasonal": Kind(_seasonal, "Songs that come back every {source}.", sources=tuple(SEASONS)),
}
