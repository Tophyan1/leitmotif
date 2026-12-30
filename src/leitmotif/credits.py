"""The artists of a song. The export only has the one its album is filed under; Spotify credits every artist."""

from collections.abc import Collection

import pandas as pd

from leitmotif.metadata import Track

VARIOUS = "various artists"  # what albums with songs of many artists are filed under


def credited(track: Track | None, album_artist: str | None) -> list[str]:
    """The names of a song's artists, in Spotify's order. Without details of the track, only the export's artist.

    The export's artist comes first if Spotify credits others only, which is rare: mostly another way to write a name.
    """
    names = [artist["name"] for artist in track["artists"] if artist["name"]] if track else []
    names = list(dict.fromkeys(names))
    if pd.isna(album_artist):
        return names
    main = str(album_artist)
    same = {name for name in names if name.casefold() == main.casefold()}
    if same:
        return list(dict.fromkeys(main if name in same else name for name in names))
    return names if names and main.casefold() == VARIOUS else [main, *names]


def written_as(names: Collection[str]) -> dict[str, str]:
    """How your history writes each name, whatever its case: "marlow" → "Marlow". The first of equal ones counts."""
    found: dict[str, str] = {}
    for name in names:
        found.setdefault(name.casefold(), name)
    return found
