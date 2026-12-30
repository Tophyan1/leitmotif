"""What the Taste page shows: genres, variety, new songs and how old the music is, for the chosen period and over the
whole history."""

from typing import Any

import pandas as pd

from leitmotif.discovery import AGES, ages, decades, discoveries, discovery_rate, layers, release_ages, still_played
from leitmotif.genres import alike, distinct_genres, genre_years, known_share
from leitmotif.periods import Period
from leitmotif.variety import favourite_artists, variety, variety_of
from leitmotif.web import cards
from leitmotif.web.library import Library
from leitmotif.web.models import (
    Artist,
    Decade,
    Genre,
    Genres,
    GenreYears,
    Layers,
    NewPart,
    NewSongs,
    Song,
    Taste,
    Trend,
    Variety,
    VarietyYear,
)
from leitmotif.web.music import artists_page
from leitmotif.web.periods import period_info
from leitmotif.web.trends import quarter_days, quarter_end, quarters, shares_of

TOP_GENRES = 15
TOP_ARTISTS = 8  # shown per genre
TOP_SONGS = 10
LAYER_SONGS = 8


def taste_of(library: Library, text: str) -> Taste:
    """The taste in the period with this ID; raises `PeriodError` if there is none."""
    calendar = library.calendar()
    period = calendar.period(text)
    every = library.song_plays
    chosen = every[period.contains(every["started"])]
    age = ages(chosen).dropna()
    by_decade: list[Any] = list(decades(chosen).drop(index="Unknown", errors="ignore").itertuples())
    return Taste(
        period=period_info(calendar, period),
        cover=library.top_cover(period),
        genres=_genres(library, period, {row.name: row for row in artists_page(library, text).rows}),
        variety=_variety(library, period),
        new=_new_songs(library, period, every),
        layers=library.once("layers", lambda: _layers(library)),
        ages=Trend(
            names=AGES,
            now=shares_of(age, AGES),
            parts=library.once("ages", lambda: quarters(release_ages(library.music), AGES, 0.0)),
        ),
        decades=[Decade(name=r.Index, plays=r.plays, share=round(r.plays / len(age), 4)) for r in by_decade],
        dated=round(len(age) / len(chosen), 4) if len(chosen) else None,
    )


def _genres(library: Library, period: Period, artists: dict[str, Any]) -> Genres:
    plays = library.plays(period)
    known = known_share(plays, library.genres)
    rows: list[Any] = list(distinct_genres(plays, library.genres, TOP_GENRES).itertuples())
    return Genres(
        known=None if known is None else round(known, 4),
        top=[
            Genre(
                name=r.genre,
                also=r.also,
                hours=round(r.hours, 2),
                artists=[cards.artist(Artist, library, name, artists[name].hours) for name in r.artists[:TOP_ARTISTS]],
                artist_count=len(r.artists),
            )
            for r in rows
        ],
        years=library.once("genre years", lambda: _genre_years(library)),
    )


def _genre_years(library: Library) -> GenreYears:
    regular = library.merged[library.started >= pd.Timestamp(library.regular)]
    table = genre_years(regular, library.genres)
    groups = alike(regular, library.genres)
    starts: list[Any] = table.columns.tolist()
    return GenreYears(
        years=[start.year for start in starts],
        names=table.index.tolist(),
        also=[groups[name] for name in table.index],
        shares=[[round(float(share), 4) for share in row] for row in table.to_numpy()],
    )


def _variety(library: Library, period: Period) -> Variety:
    now = variety_of(library.plays(period))
    top_ten, artists = (None, None) if now is None else now
    return Variety(
        top_ten=None if top_ten is None else round(top_ten, 4),
        artists=None if artists is None else round(artists, 1),
        years=library.once("variety", lambda: _variety_years(library)),
    )


def _variety_years(library: Library) -> list[VarietyYear]:
    regular = library.merged[library.started >= pd.Timestamp(library.regular)]
    table: list[Any] = list(variety(regular).dropna().set_axis(["top_ten", "artists"], axis=1).itertuples())
    figures = {r.Index: r for r in table}
    favourites: list[Any] = list(favourite_artists(regular).itertuples())
    found = []
    for r in favourites:
        year = figures.get(r.Index)
        found.append(
            VarietyYear(
                year=r.Index.year,
                top_ten=round(year.top_ten, 4) if year else None,
                artists=round(year.artists, 1) if year else None,
                favourite=cards.artist(Artist, library, r.artist, round(r.hours, 2)),
                share=round(r.share, 4),
            )
        )
    return found


def _new_songs(library: Library, period: Period, every: pd.DataFrame) -> NewSongs | None:
    since = library.warmed_up
    if every.empty or since > every["started"].max():
        return None
    found = discoveries(every, period.contains(every["started"]))
    rows: list[Any] = list(found.songs.head(TOP_SONGS).itertuples())
    return NewSongs(
        since=f"{since:%Y-%m-%d}",
        new=None if found.new is None else round(found.new, 4),
        discovered=len(found.songs),
        kept=None if found.kept is None else round(found.kept, 4),
        songs=[cards.song(Song, library, r.spotify_track_uri, r.name, r.artist, r.plays) for r in rows],
        parts=library.once("new songs", lambda: _new_parts(library)),
    )


def _layers(library: Library) -> Layers | None:
    shares = layers(library.song_plays)
    if len(shares.columns) < 2:
        return None
    years = [int(year) for year in shares.columns]
    since, songs = still_played(library.song_plays, LAYER_SONGS)
    rows: list[Any] = list(songs.itertuples())
    return Layers(
        years=years,
        parts=quarters(shares, years, 0.0),
        songs=[
            [cards.song(Song, library, r.spotify_track_uri, r.name, r.artist, r.plays) for r in rows if r.layer == year]
            for year in years
        ],
        since=since.isoformat(),
    )


def _new_parts(library: Library) -> list[NewPart]:
    table = discovery_rate(library.music).set_axis(["new", "discovered", "kept"], axis=1)
    rows: list[Any] = list(table.itertuples())
    return [
        NewPart(
            start=f"{r.Index:%Y-%m-%d}",
            last=quarter_end(r.Index),
            period=quarter_days(r.Index),
            new=None if pd.isna(r.new) else round(r.new, 4),
            discovered=0 if pd.isna(r.discovered) else r.discovered,
            kept=None if pd.isna(r.kept) else round(r.kept, 4),
        )
        for r in rows
    ]
