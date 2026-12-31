"""Which songs and artists you played more in one period than in another."""

import pandas as pd

from leitmotif.export import ARTIST, TITLE, counted
from leitmotif.totals import Item, totals


def movers(one: pd.DataFrame, other: pd.DataFrame, kind: Item, scale: tuple[float, float] = (1, 1)) -> pd.DataFrame:
    """Every song (by plays) or artist (by hours) in either period: its amount in `one` and in the `other`, and
    `change`, how much more it is in `one`; largest first.

    Songs must be merged already. `scale` is what to multiply the amounts by, for periods of different length. Only
    plays of at least 30 seconds count.
    """
    amount = "plays" if kind == "song" else "hours"
    amounts = [totals(counted(plays), kind)[amount] * by for plays, by in zip((one, other), scale, strict=True)]
    table = pd.concat(amounts, axis=1, keys=["one", "other"]).fillna(0.0)
    table = table.assign(change=table["one"] - table["other"])
    if kind == "song":
        names = pd.concat([one, other]).drop_duplicates("spotify_track_uri").set_index("spotify_track_uri")
        table = table.assign(name=names[TITLE].reindex(table.index), artist=names[ARTIST].reindex(table.index))
    return table.sort_values("change", ascending=False, kind="stable")
