"""Songs and artists as every page shows them, also those without a name in the export."""

from typing import Any

import pandas as pd

from leitmotif.web.library import Library
from leitmotif.web.models import Artist, Credit, Song

UNKNOWN = "Unknown"


def text(value: Any) -> str:
    """A title or an artist's name; "Unknown" if the export has none."""
    return UNKNOWN if pd.isna(value) else str(value)


def song[S: Song](kind: type[S], library: Library, uri: str, name: Any, artist: Any, plays: int, **more: Any) -> S:
    """A song with its cover. `more` is what this `kind` has besides the fields of every song."""
    return kind(
        name=text(name),
        artist=text(artist),
        credits=credits_of(library, uri, artist),
        uri=uri,
        plays=plays,
        cover=library.pictures.cover_address(uri),
        **more,
    )


def credits_of(library: Library, uri: str, artist: Any) -> list[Credit]:
    """Every artist of a song; `artist` is the export's."""
    names = library.credited(uri, artist)
    return [Credit(name=name, page=name in library.artists_with_page) for name in names] or [
        Credit(name=UNKNOWN, page=False)
    ]


def artist[A: Artist](kind: type[A], library: Library, name: Any, hours: float, **more: Any) -> A:
    """An artist with their picture; `more` as for a song."""
    return kind(name=text(name), hours=hours, picture=library.pictures.picture_address(name), **more)
