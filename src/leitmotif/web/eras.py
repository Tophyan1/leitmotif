"""What the Eras page shows, and what an era's own page has besides the statistics every period has."""

from typing import Any

import pandas as pd

from leitmotif.era_ranking import era_ranking
from leitmotif.eras import Era
from leitmotif.overview import overview, top_artists
from leitmotif.periods import DAY, Calendar, Period
from leitmotif.scoring import FULL_LISTEN_MS
from leitmotif.songs import song_titles
from leitmotif.web.library import ERA_LABELS, Library
from leitmotif.web.models import EraCard, EraCards, Eras, EraStory, Song
from leitmotif.web.periods import period_info
from leitmotif.web.timeline import obsessions_in

DEFINING_SONGS = 10
MOSAIC = 9  # covers beside an era's title
CARD_COVERS = 4
RANKED = 40  # enough for that many different covers, as songs can share one
OBSESSIONS = 8


def eras_page(library: Library, text: str) -> Eras:
    """All eras, and the period with this ID, which stays chosen; raises `PeriodError` if there is none."""
    calendar = library.calendar()
    return Eras(
        period=period_info(calendar, calendar.period(text)),
        sets=[
            EraCards(label=ERA_LABELS[name], eras=[_card(library, era) for era in calendar.eras(name)])
            for name in calendar.era_sets
        ],
    )


def era_story(library: Library, calendar: Calendar, period: Period) -> EraStory | None:
    """What makes this era special; None for any other period."""
    if period.kind != "era":
        return None
    name = period.id.split(":")[1]
    eras = calendar.eras(name)
    ranked = _ranked(library, period)
    return EraStory(
        set_label=ERA_LABELS[name],
        number=eras.index(period) + 1,
        count=len(eras),
        story=period.description or _mostly(library.plays(period)),
        covers=_covers(ranked, MOSAIC),
        defining=ranked[:DEFINING_SONGS],
        obsessions=obsessions_in(library, period, "week")[:OBSESSIONS],
    )


def _card(library: Library, era: Period) -> EraCard:
    plays = library.plays(era)
    numbers = library.once(("era hours", era.start, era.end), lambda: overview(plays, None, 1, merged=plays))
    return EraCard(
        id=era.id,
        label=era.label,
        first=era.start.isoformat(),
        last=min(era.end - DAY, max(library.last, era.start)).isoformat(),
        hours=0 if numbers.empty else round(float(numbers["hours"].iloc[0]), 1),
        covers=_covers(_ranked(library, era), CARD_COVERS),
    )


def _ranked(library: Library, period: Period) -> list[Song]:
    """The songs that define the period (`era_ranking`), with their plays counted as everywhere on the site."""

    def calculate() -> list[Song]:
        era = Era(period.label, period.start, period.end)
        ranking = era_ranking(
            library.by_start, era, RANKED, weights=library.weights, keep_share=0, merged=library.merged_by_start
        )
        plays = library.plays(period)
        counts = plays.loc[plays["ms_played"] >= FULL_LISTEN_MS, "spotify_track_uri"].value_counts().to_dict()
        rows: list[Any] = list(ranking.itertuples())
        return [
            Song(
                name=r.name,
                artist=r.artist,
                uri=r.spotify_track_uri,
                plays=counts[song],
                cover=library.cover_address(r.spotify_track_uri),
            )
            for r in rows
            if (song := library.song_of(r.spotify_track_uri)) in counts
        ]

    return library.once(("defining songs", period.start, period.end), calculate)


def _covers(songs: list[Song], count: int) -> list[str]:
    """Different covers, and one per song: its edits and remixes often have the same picture on another release."""
    titles = song_titles(pd.Series([song.name for song in songs], dtype="object"))
    covers: dict[tuple[str, str], str] = {}
    for title, song in zip(titles, songs, strict=True):
        if song.cover:
            covers.setdefault((title, song.artist), song.cover)
    return list(dict.fromkeys(covers.values()))[:count]


def _mostly(plays: pd.DataFrame) -> str:
    """A description for an era that has none."""
    names = [str(name) for name in top_artists(plays, None, 3, min_plays=1, merged=plays)["artist"].dropna()]
    if not names:
        return ""
    return f"Mostly {' and '.join([', '.join(names[:-1]), names[-1]] if len(names) > 1 else names)}."
