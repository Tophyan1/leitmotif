"""What the Eras page shows, and what an era's own page has besides the statistics every period has."""

from typing import Any

import pandas as pd

from leitmotif.era_likeness import in_common, likeness
from leitmotif.era_ranking import era_ranking
from leitmotif.eras import Era
from leitmotif.export import counted
from leitmotif.overview import overview, top_artists
from leitmotif.periods import DAY, Calendar, Period
from leitmotif.web import cards
from leitmotif.web.library import ERA_LABELS, Library
from leitmotif.web.models import EraCard, EraCards, EraPair, Eras, EraStory, SharedSong, Song
from leitmotif.web.periods import period_info
from leitmotif.web.playlists import playlist_of
from leitmotif.web.shared import days_covered, different_covers
from leitmotif.web.timeline import obsessions_in

DEFINING_SONGS = 10
MOSAIC = 9  # covers beside an era's title
CARD_COVERS = 4
RANKED = 40  # enough for that many different covers, as songs can share one
OBSESSIONS = 8
SHARED = 6  # songs shown of what two eras have in common


def eras_page(library: Library, text: str) -> Eras:
    """All eras, and the period with this ID, which stays chosen; raises `PeriodError` if there is none."""
    calendar = library.calendar()
    return Eras(
        period=period_info(calendar, calendar.period(text)),
        sets=[
            EraCards(label=ERA_LABELS[name], eras=[_card(library, era) for era in eras], pairs=_pairs(library, eras))
            for name in calendar.era_sets
            for eras in [calendar.eras(name)]
        ],
    )


def _pairs(library: Library, eras: list[Period]) -> list[EraPair]:
    """Every era with each one before it."""

    def calculate() -> list[EraPair]:
        counts = [counted(library.plays(era))["spotify_track_uri"].astype("object").value_counts() for era in eras]
        like = likeness(counts)
        return [
            EraPair(
                earlier=a, later=b, like=round(float(like[a, b]), 4), shared=len(both), songs=_shared(library, both)
            )
            for b in range(len(eras))
            for a in range(b)
            for both in [in_common(counts[a], counts[b])]
        ]

    return library.once(("alike", *((era.start, era.end) for era in eras)), calculate)


def _shared(library: Library, both: pd.DataFrame) -> list[SharedSong]:
    rows: list[Any] = list(both.head(SHARED).itertuples())
    names = library.song_names
    return [
        cards.song(
            SharedSong, library, r.Index, *names[r.Index], r.one + r.other, plays_earlier=r.one, plays_later=r.other
        )
        for r in rows
    ]


def era_story(library: Library, calendar: Calendar, period: Period) -> EraStory | None:
    """What makes this era special; None for any other period."""
    if period.era_set is None:
        return None
    eras = calendar.eras(period.era_set)
    ranked = defining_songs(library, period)
    return EraStory(
        set_label=ERA_LABELS[period.era_set],
        number=eras.index(period) + 1,
        count=len(eras),
        story=period.description or _mostly(library.plays(period)),
        covers=different_covers(ranked, MOSAIC),
        defining=ranked[:DEFINING_SONGS],
        obsessions=obsessions_in(library, period, "week")[:OBSESSIONS],
        playlist=playlist_of(library, period),
    )


def _card(library: Library, era: Period) -> EraCard:
    plays = library.plays(era)
    numbers = library.once(("era hours", era.start, era.end), lambda: overview(plays, None, 1, merged=plays))
    hours = 0.0 if numbers.empty else float(numbers["hours"].iloc[0])
    return EraCard(
        id=era.id,
        label=era.label,
        first=era.start.isoformat(),
        last=min(era.end - DAY, max(library.last, era.start)).isoformat(),
        hours=round(hours, 1),
        per_week=round(hours / max(days_covered(library, era), 1) * 7, 1),
        covers=different_covers(defining_songs(library, era), CARD_COVERS),
    )


def defining_songs(library: Library, period: Period) -> list[Song]:
    """The songs that define the period (`era_ranking`), with their plays counted as everywhere on the site."""

    def calculate() -> list[Song]:
        era = Era(period.label, period.start, period.end)
        ranking = era_ranking(
            library.by_start, era, RANKED, weights=library.weights, keep_share=0, merged=library.merged_by_start
        )
        plays = library.plays(period)
        counts = counted(plays)["spotify_track_uri"].value_counts().to_dict()
        rows: list[Any] = list(ranking.itertuples())
        return [
            cards.song(Song, library, r.spotify_track_uri, r.name, r.artist, counts[song])
            for r in rows
            if (song := library.song_of(r.spotify_track_uri)) in counts
        ]

    return library.once(("defining songs", period.start, period.end), calculate)


def _mostly(plays: pd.DataFrame) -> str:
    """A description for an era that has none."""
    names = [str(name) for name in top_artists(plays, None, 3, min_plays=1, merged=plays)["artist"].dropna()]
    if not names:
        return ""
    return f"Mostly {' and '.join([', '.join(names[:-1]), names[-1]] if len(names) > 1 else names)}."
