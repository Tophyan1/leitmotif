"""A game: in which year did you play these songs most?"""

from typing import Any

import pandas as pd

from leitmotif.guessing import telling_songs
from leitmotif.web import cards
from leitmotif.web.library import Library
from leitmotif.web.models import Guess, Question, Song
from leitmotif.web.periods import period_info

COVERS = 3


def guess_page(library: Library, text: str) -> Guess:
    """Every question, and the period with this ID, which stays chosen; raises `PeriodError` if there is none."""
    calendar = library.calendar()
    return Guess(
        period=period_info(calendar, calendar.period(text)),
        years=list(range(library.regular.year, library.last.year + 1)),
        questions=library.once("questions", lambda: _questions(library)),
    )


def _questions(library: Library) -> list[Question]:
    plays = library.song_plays
    found = telling_songs(plays[plays["started"] >= pd.Timestamp(library.regular)])
    questions = []
    for month, table in found.groupby("month"):
        rows: list[Any] = list(table.itertuples())
        songs = [cards.song(Song, library, r.spotify_track_uri, r.name, r.artist, r.plays) for r in rows]
        by_cover: dict[str, Song] = {}
        for song in songs:
            by_cover.setdefault(song.cover or song.uri, song)  # the most played one of each cover
        different = list(by_cover.values())
        if len(different) >= COVERS:
            start = pd.Timestamp(str(month))
            questions.append(Question(year=start.year, period=f"{start:%Y-%m}", songs=different[:COVERS]))
    return questions
