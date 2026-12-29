"""What the Records page shows."""

from leitmotif.discovery import song_plays
from leitmotif.export import ARTIST, TITLE
from leitmotif.periods import DAY
from leitmotif.records import Record, records
from leitmotif.scoring import FULL_LISTEN_MS
from leitmotif.sessions import sessions
from leitmotif.web.library import Library
from leitmotif.web.models import RecordCard, Records, Song
from leitmotif.web.music import songs_page
from leitmotif.web.periods import period_info


def records_of(library: Library, text: str) -> Records:
    """The records in the period with this ID; raises `PeriodError` if there is none."""
    calendar = library.calendar()
    period = calendar.period(text)
    top = songs_page(library, text).rows
    every = library.once("song plays", lambda: song_plays(library.music))
    sat = library.once("sessions", lambda: sessions(library.merged))
    return Records(
        period=period_info(calendar, period),
        cover=top[0].cover if top else None,
        records=library.once(
            ("records", period.start, period.end),
            lambda: [_card(library, r) for r in records(every, sat, period.start, period.end, library.regular)],
        ),
    )


def _card(library: Library, record: Record) -> RecordCard:
    first, last = record.first, record.last
    if record.kind == "comeback":
        shown = f"{last}..{last}"
    elif record.kind == "session":
        shown = f"{first}..{min(last, first + DAY)}"
    elif record.kind == "month" and first.day == 1 and ((last + DAY).day == 1 or last == library.last):
        shown = f"{first:%Y-%m}"
    else:
        shown = f"{first}..{last}"
    return RecordCard(
        kind=record.kind,
        value=round(record.value),
        first=first.isoformat(),
        last=last.isoformat(),
        period=shown,
        song=_song(library, record.uri) if record.uri else None,
        artist=record.artist,
        picture=library.picture_address(record.artist) if record.artist else None,
        equalled=record.equalled,
    )


def _song(library: Library, uri: str) -> Song:
    rows = library.merged[library.merged["spotify_track_uri"] == uri]
    heard = int((rows["ms_played"] >= FULL_LISTEN_MS).sum())
    name, artist = rows[TITLE].iloc[0], rows[ARTIST].iloc[0]
    return Song(name=str(name), artist=str(artist), uri=uri, plays=heard, cover=library.cover_address(uri))
