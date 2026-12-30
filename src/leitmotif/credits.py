"""The artists of a song. The export only has the one its album is filed under; Spotify credits every artist."""

from collections.abc import Iterable
from typing import Any

import pandas as pd

VARIOUS = "various artists"  # what albums with songs of many artists are filed under


def credited(names: Iterable[str], album_artist: Any) -> list[str]:
    """Every artist of a song: the `names` Spotify credits, in its order. Without any, only the export's artist.

    The export's artist comes first if Spotify credits others only, which is rare: mostly another way to write a name.
    """
    names = list(dict.fromkeys(name for name in names if name))  # Spotify blanks those of tracks it has removed
    if pd.isna(album_artist):
        return names
    main = str(album_artist)
    same = {name for name in names if name.casefold() == main.casefold()}
    if same:
        return list(dict.fromkeys(main if name in same else name for name in names))
    return names if names and main.casefold() == VARIOUS else [main, *names]


def written_as(names: Iterable[str]) -> dict[str, str]:
    """How your history writes each name, whatever its case: "marlow" → "Marlow". The first of equal ones counts."""
    found: dict[str, str] = {}
    for name in names:
        found.setdefault(name.casefold(), name)
    return found
