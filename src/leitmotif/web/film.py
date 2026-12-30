"""Your history played back week by week."""

import pandas as pd

from leitmotif.periods import DAY, Period
from leitmotif.replay import weekly_favourites
from leitmotif.web import cards
from leitmotif.web.library import Library
from leitmotif.web.models import Film, FilmWeek, Song
from leitmotif.web.periods import period_info

COVERS = 10
CANDIDATES = 25  # enough for that many different covers


def film_of(library: Library, text: str) -> Film:
    """The weeks of the period with this ID; raises `PeriodError` if there is none."""
    calendar = library.calendar()
    period = calendar.period(text)
    return library.once(("film", period), lambda: _film(library, period)).model_copy(
        update={"period": period_info(calendar, period)}
    )


def _film(library: Library, period: Period) -> Film:
    about = period_info(library.calendar(), period)
    first = max(period.start, library.regular if period.kind == "all" else library.first)
    last = min(period.end - DAY, library.last)
    if first > last:
        return Film(period=about, first="", last="", songs=[], weeks=[])
    found = library.once(
        "weekly favourites",
        lambda: weekly_favourites(library.song_plays, library.first, library.last, CANDIDATES),
    )
    weeks = found[(found.index > pd.Timestamp(first - 7 * DAY)) & (found.index <= pd.Timestamp(last))]
    plays = library.once("plays per song", lambda: library.song_plays["spotify_track_uri"].astype(str).value_counts())
    shown = [_different(library, songs) for songs in weeks["songs"]]
    place = {uri: i for i, uri in enumerate(dict.fromkeys(uri for songs in shown for uri in songs))}
    return Film(
        period=about,
        first=first.isoformat(),
        last=last.isoformat(),
        songs=[cards.song(Song, library, uri, *library.song_names[uri], plays[uri]) for uri in place],
        weeks=[
            FilmWeek(start=f"{week:%Y-%m-%d}", minutes=round(minutes), songs=[place[uri] for uri in songs])
            for week, minutes, songs in zip(weeks.index, weeks["minutes"], shown, strict=True)
        ],
    )


def _different(library: Library, uris: list[str]) -> list[str]:
    """The first songs with different covers."""
    covers: dict[str, str] = {}
    for uri in uris:
        covers.setdefault(library.cover_address(uri) or uri, uri)
    return list(covers.values())[:COVERS]
