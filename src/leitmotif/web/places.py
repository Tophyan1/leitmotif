"""Where you were: asked for only when you want to see it."""

from typing import Any

from leitmotif.overview import listening, top_songs
from leitmotif.places import stays
from leitmotif.web import cards
from leitmotif.web.library import Library
from leitmotif.web.models import Places, Song, Stay

SONGS = 6


def places_of(library: Library) -> Places:
    """Every stay outside your usual country; none if the export has no countries."""
    return library.once("places", lambda: _places(library))


def _places(library: Library) -> Places:
    times = library.local_times
    found = []
    if times is not None:
        regular = times[times["started"].dt.date >= library.regular]
        rows: list[Any] = list(stays(regular).itertuples()) if len(regular) else []
        found = [_stay(library, r.countries, f"{r.first:%Y-%m-%d}", f"{r.last:%Y-%m-%d}") for r in rows]
    return Places(first=library.regular.isoformat(), last=library.last.isoformat(), stays=found)


def _stay(library: Library, countries: list[str], first: str, last: str) -> Stay:
    period = library.calendar().period(f"{first}..{last}")
    plays = library.plays(period)
    songs: list[Any] = list(top_songs(plays, None, SONGS, min_plays=1, merged=plays).itertuples())
    return Stay(
        countries=countries,
        first=first,
        last=last,
        period=period.id,
        minutes=round(float(listening(plays, "D")["hours"].sum()) * 60),
        songs=[cards.song(Song, library, r.spotify_track_uri, r.name, r.artist, r.plays) for r in songs],
    )
