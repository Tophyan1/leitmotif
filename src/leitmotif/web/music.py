"""The lists of songs and artists, a page for each of them, and the search."""

import datetime as dt
from typing import Any, Literal

import pandas as pd

from leitmotif.export import ARTIST, counted
from leitmotif.lookup import artist_profiles, artist_table, find, milestones, plays_over_time, song_profiles
from leitmotif.overview import listening
from leitmotif.periods import Calendar, Period
from leitmotif.web import cards
from leitmotif.web.library import ERA_LABELS, Library, NotFound
from leitmotif.web.models import (
    ArtistPage,
    ArtistRow,
    Artists,
    EraShare,
    EraShares,
    Found,
    Inside,
    Milestone,
    Profile,
    SongPage,
    SongRow,
    Songs,
    Unit,
)
from leitmotif.web.periods import period_info
from leitmotif.web.shared import bars, shown_days, unit_starts

Kind = Literal["song", "artist"]
TOP_SONGS = 10
FOUND = 6  # results shown per kind


def songs_page(library: Library, text: str, artist: str | None = None) -> Songs:
    """Every song played in the period with this ID, or only an artist's."""
    calendar = library.calendar()
    period = calendar.period(text)
    if artist is not None:
        artist = library.artist_of(artist)
        _row(_table(library, calendar.period("all"), "artist"), "name", artist)
    rows = library.once(("songs", period.start, period.end), lambda: _listed_songs(library, period))
    shown = rows if artist is None else [row for row in rows if row.artist == artist]
    unit, times = _times(library, period)
    return Songs(
        period=period_info(calendar, period),
        artist=artist,
        rows=shown,
        unit=unit,
        times=[f"{t:%Y-%m-%d}" for t in times],
    )


def artists_page(library: Library, text: str) -> Artists:
    """Every artist played in the period with this ID."""
    calendar = library.calendar()
    period = calendar.period(text)
    unit, times = _times(library, period)
    return Artists(
        period=period_info(calendar, period),
        rows=library.once(("artists", period.start, period.end), lambda: _listed_artists(library, period)),
        unit=unit,
        times=[f"{t:%Y-%m-%d}" for t in times],
    )


def search(library: Library, text: str) -> Found:
    """The songs and artists with every word of `text` in their name."""
    everything = library.calendar().period("all")
    artists = find(_table(library, everything, "artist"), text)
    songs = find(_table(library, everything, "song"), text)
    return Found(
        artists=_artists(library, artists.head(FOUND)),
        songs=_songs(library, songs.head(FOUND)),
        artist_count=len(artists),
        song_count=len(songs),
    )


def song_page(library: Library, text: str, track: str) -> SongPage:
    """The page of the song that this track (a Spotify ID) is a release of."""
    calendar = library.calendar()
    period = calendar.period(text)
    uri = library.song_of(f"spotify:track:{track}")
    _, row = _row(_table(library, calendar.period("all"), "song"), "spotify_track_uri", uri)
    plays = library.merged_by_start
    plays = plays[plays["spotify_track_uri"] == uri]
    return SongPage(
        period=period_info(calendar, period),
        song=_songs(library, row)[0],
        skip_share=round(float(profiles(library, calendar)["song"]["skip_share"][uri]), 4),
        milestones=[Milestone(plays=n, date=f"{at:%Y-%m-%d}", days=days) for n, at, days in milestones(plays)],
        profile=_profile(library, calendar, period, "song", uri),
    )


def artist_page(library: Library, text: str, name: str) -> ArtistPage:
    """The page of the artist with this name."""
    calendar = library.calendar()
    period, everything = calendar.period(text), calendar.period("all")
    name = library.artist_of(name)
    _, row = _row(_table(library, everything, "artist"), "name", name)
    songs = _table(library, everything, "song")
    songs = songs[songs["artist"] == name]
    return ArtistPage(
        period=period_info(calendar, period),
        artist=_artists(library, row)[0],
        songs=_songs(library, songs.head(TOP_SONGS)),
        song_count=len(songs),
        profile=_profile(library, calendar, period, "artist", name),
    )


def profiles(library: Library, calendar: Calendar) -> dict[Kind, pd.DataFrame]:
    """`lookup`'s profiles of every song (by URI) and artist (by name), with the eras of all sets."""
    eras = [era for found in calendar.era_sets.values() for era in found]

    def calculate() -> dict[Kind, pd.DataFrame]:
        history, merged = library.by_start, library.merged_by_start
        songs = song_profiles(history, eras, library.weights, min_plays=1, merged=merged)
        # From the merged plays, so that a song has the same artist here as in every list
        artists = artist_profiles(merged, eras, library.weights, min_plays=1, merged=merged)
        return {"song": songs.set_index("spotify_track_uri"), "artist": artists.set_index("name")}

    return library.once(("profiles", tuple(eras)), calculate)


def _profile(library: Library, calendar: Calendar, period: Period, kind: Kind, item: str) -> Profile:
    everything = calendar.period("all")
    table, column = _table(library, everything, kind), "spotify_track_uri" if kind == "song" else "name"
    rank, _ = _row(table, column, item)
    about: Any = profiles(library, calendar)[kind].loc[item]
    plays = library.merged_by_start
    plays = plays[(plays["spotify_track_uri" if kind == "song" else ARTIST] == item).fillna(False)]
    heard = counted(plays)["ts"].dt.floor("D")
    first: dt.date = about["first"].date()
    return Profile(
        rank=rank,
        count=len(table),
        plays=about["plays"],
        hours=round(about["hours"], 2),
        first=first.isoformat(),
        last=f"{about['last']:%Y-%m-%d}",
        best_first=f"{about['best_start']:%Y-%m-%d}",
        best_last=f"{about['best_end']:%Y-%m-%d}",
        best_plays=int(heard.between(about["best_start"], about["best_end"]).sum()),
        months=bars(
            listening(library.merged.loc[plays.index], "MS"), "month", min(first, library.regular), library.last
        ),
        clock=about["plays_by_hour"],
        era_sets=_era_shares(calendar, about["era_shares"]),
        inside=None if period.kind == "all" else _inside(_table(library, period, kind), column, item),
    )


def _inside(table: pd.DataFrame, column: str, item: str) -> Inside | None:
    try:
        rank, row = _row(table, column, item)
    except NotFound:
        return None
    return Inside(plays=row["plays"].iloc[0], hours=round(row["hours"].iloc[0], 2), rank=rank)


def _era_shares(calendar: Calendar, shares: list[tuple[str, float]]) -> list[EraShares]:
    """The shares per set. `lookup` gives those of all sets together, by start (equals in the order of the sets)."""
    eras = [(name, era) for name in calendar.era_sets for era in calendar.eras(name)]
    eras.sort(key=lambda found: found[1].start)
    share_of = {era.id: share for (_, era), (_, share) in zip(eras, shares, strict=True)}
    return [
        EraShares(
            label=ERA_LABELS[name],
            eras=[EraShare(id=e.id, label=e.label, share=round(share_of[e.id], 4)) for e in calendar.eras(name)],
        )
        for name in calendar.era_sets
    ]


def _table(library: Library, period: Period, kind: Kind) -> pd.DataFrame:
    if kind == "song":
        return library.songs(period)
    return library.once(("artist table", period.start, period.end), lambda: artist_table(library.begun(period)))


def _row(table: pd.DataFrame, column: str, item: str) -> tuple[int, pd.DataFrame]:
    """The place in the table, from 1, and the row."""
    at = (table[column] == item).to_numpy().nonzero()[0]
    if not len(at):
        raise NotFound("That isn't in your history, or you never played it for 30 seconds")
    return int(at[0]) + 1, table.iloc[[at[0]]]


def _times(library: Library, period: Period) -> tuple[Unit, pd.DatetimeIndex]:
    unit, start, end = shown_days(library, period)
    return unit, unit_starts(unit, start, end)


def _listed_songs(library: Library, period: Period) -> list[SongRow]:
    rows = _songs(library, _table(library, period, "song"))
    over_time = plays_over_time(library.begun(period), "spotify_track_uri", _times(library, period)[1])
    return [row.model_copy(update={"over_time": over_time.get(row.uri, [])}) for row in rows]


def _listed_artists(library: Library, period: Period) -> list[ArtistRow]:
    rows = _artists(library, _table(library, period, "artist"))
    over_time = plays_over_time(library.begun(period), ARTIST, _times(library, period)[1])
    return [row.model_copy(update={"over_time": over_time.get(row.name, [])}) for row in rows]


def _songs(library: Library, table: pd.DataFrame) -> list[SongRow]:
    rows: list[Any] = list(table.itertuples())
    return [
        cards.song(
            SongRow,
            library,
            r.spotify_track_uri,
            r.name,
            r.artist,
            r.plays,
            hours=round(r.hours, 2),
            first=f"{r.first:%Y-%m-%d}",
            last=f"{r.last:%Y-%m-%d}",
        )
        for r in rows
    ]


def _artists(library: Library, table: pd.DataFrame) -> list[ArtistRow]:
    rows: list[Any] = list(table.itertuples())
    return [
        cards.artist(
            ArtistRow,
            library,
            r.name,
            round(r.hours, 2),
            plays=r.plays,
            songs=r.songs,
            first=f"{r.first:%Y-%m-%d}",
            last=f"{r.last:%Y-%m-%d}",
        )
        for r in rows
    ]
