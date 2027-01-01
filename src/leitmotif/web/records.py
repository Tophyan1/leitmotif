"""What the Records page shows."""

from leitmotif.export import ARTIST, TITLE, counted
from leitmotif.periods import DAY
from leitmotif.records import Record, records
from leitmotif.web import cards
from leitmotif.web.library import Library
from leitmotif.web.models import RecordCard, Records, Song
from leitmotif.web.periods import period_info


def records_of(library: Library, text: str) -> Records:
    """The records in the period with this ID; raises `PeriodError` if there is none."""
    calendar = library.calendar()
    period = calendar.period(text)
    return Records(
        period=period_info(calendar, period),
        cover=library.top_cover(period),
        records=library.once(
            ("records", period.start, period.end),
            lambda: [
                _card(library, r)
                for r in records(library.song_plays, library.sessions, period.start, period.end, library.regular)
            ],
        ),
    )


def _card(library: Library, record: Record) -> RecordCard:
    first, last = record.first, record.last
    whole_month = record.kind == "month" and first.day == 1 and ((last + DAY).day == 1 or last == library.last)
    if record.kind in ("comeback", "first_100"):
        shown = f"{last}..{last}"
    elif record.kind == "session":
        shown = f"{first}..{min(last, first + DAY)}"
    elif whole_month:
        shown = f"{first:%Y-%m}"
    else:
        shown = f"{first}..{last}"
    return RecordCard(
        kind=record.kind,
        value=round(record.value),
        first=first.isoformat(),
        last=last.isoformat(),
        period=shown,
        whole_month=whole_month,
        song=_song(library, record.uri) if record.uri else None,
        artist=record.artist,
        picture=library.pictures.picture_address(record.artist) if record.artist else None,
        equalled=record.equalled,
        next=_card(library, record.next) if record.next else None,
    )


def _song(library: Library, uri: str) -> Song:
    rows = library.music[library.music["spotify_track_uri"] == uri]
    return cards.song(Song, library, uri, rows[TITLE].iloc[0], rows[ARTIST].iloc[0], len(counted(rows)))
