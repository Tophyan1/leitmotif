"""Names and descriptions for detected eras, made from the listening itself.

A name is what stood out in the era and when that was: "Queen Autumn", "Reggae Year". What stood out is the first of
these that no era before it is named after:

- an artist with much of the era's listening, and a far larger share than in the other eras;
- a genre for which that is true, if it isn't mostly one artist;
- the artist who stood out most, whatever their share.

The description says who you listened to most, which genre you played more than usual and which songs define the era.
Names and descriptions written by hand are kept. The same listening always gives the same text.
"""

import re
from dataclasses import replace
from typing import Any

import numpy as np
import pandas as pd

from leitmotif.era_ranking import era_ranking
from leitmotif.eras import Era
from leitmotif.export import ARTIST, counted, filter_by_date
from leitmotif.genres import Genres
from leitmotif.songs import merge_releases, short_title

AUTOMATIC = re.compile(r"\d{4}-\d{2} to \d{4}-\d{2}")  # the name an era has from `coherent_eras`
ARTIST_SHARE = 0.12  # of the era's listening time
GENRE_SHARE = 0.10
TIMES_USUAL = 2.5  # the share in the era against the average of the other eras
ONE_ARTIST = 0.5  # a genre with more of its time from one artist is that artist rather than a genre
YEAR_DAYS = 40 * 7
SMALL_SHARE = 0.005  # added to both shares when ranking, so that something rare doesn't win for being rare
MAX_DESCRIPTION = 300  # Spotify's limit for a playlist's description
DEFINING_SONGS = 3
SEASONS = ("Winter", "Spring", "Summer", "Autumn")  # from December, three months each
ABBREVIATIONS = {"dnb", "ebm", "edm", "idm", "r&b", "uk", "us"}


def is_automatic(name: str) -> bool:
    """Whether a name is only the months of an era, as detection gives it."""
    return AUTOMATIC.fullmatch(name) is not None


def name_eras(
    history: pd.DataFrame, eras: list[Era], genres: Genres | None = None, weights: pd.Series | None = None
) -> list[Era]:
    """`eras` with a name for those that only have their months, and a description for those without one.

    `genres` are from `genres.artist_genres`; without them, names and descriptions are about artists and songs only.
    `weights` (from `scoring.listening_weights`) decide which songs define an era. Transitions and quiet periods stay
    as they are, and so does an era without any music.
    """
    merged = merge_releases(history)
    heard = counted(merged)
    heard = pd.DataFrame({"ts": heard["ts"], "artist": heard[ARTIST].astype("object"), "ms": heard["ms_played"]})
    parts = {i: filter_by_date(heard, era.start, era.end) for i, era in enumerate(eras) if era.kind == "era"}
    parts = {i: part for i, part in parts.items() if part["artist"].notna().any()}
    if not parts:
        return eras
    artists = _shares(parts, "artist")
    by_genre = {
        i: part.assign(genre=part["artist"].map(genres or {})).explode("genre").dropna(subset=["genre"])
        for i, part in parts.items()
    }
    genre_shares = _shares(by_genre, "genre", {i: part["ms"].sum() for i, part in parts.items()})

    named = list(eras)
    names = {era.name for era in eras}
    used: set[str] = set()
    for i in sorted(parts, key=lambda i: eras[i].start):
        era = eras[i]
        if is_automatic(era.name):
            what = _standout(artists, genre_shares, by_genre[i], i, used)
            name = f"{what} {_when(era, parts[i])}"
            if what is not None and name not in names:
                used.add(what)
                names.add(name)
                named[i] = replace(named[i], name=name)
        if not era.description:
            songs = _defining(era_ranking(history, era, limit=20, weights=weights, keep_share=0, merged=merged))
            named[i] = replace(named[i], description=_description(artists[i], _unusual(genre_shares, i), songs))
    return named


def _shares(parts: dict[int, pd.DataFrame], by: str, totals: dict[int, float] | None = None) -> pd.DataFrame:
    """Artists or genres × eras: the share of each era's listening time (of `totals`, or else of all in the part)."""
    shares = {}
    for i, part in parts.items():
        total = part["ms"].sum() if totals is None else totals[i]
        shares[i] = part.groupby(by)["ms"].sum() / total
    return pd.DataFrame(shares).fillna(0.0).sort_index()


def _ranked(shares: pd.DataFrame, i: int) -> pd.DataFrame:
    """What stood out in era `i`, most first: its `share` there, and whether that is `far` above the `usual` one."""
    share = shares[i]
    others = shares.drop(columns=i)
    usual = others.mean(axis=1) if len(others.columns) else pd.Series(0.0, index=shares.index)
    score = share * np.log2((share + SMALL_SHARE) / (usual + SMALL_SHARE)).clip(lower=0)
    table = pd.DataFrame({"share": share, "far": share >= TIMES_USUAL * usual, "score": score})
    return table[table["share"] > 0].sort_values(["score", "share"], ascending=False, kind="stable")


def _standout(
    artists: pd.DataFrame, genres: pd.DataFrame, by_genre: pd.DataFrame, i: int, used: set[str]
) -> str | None:
    ranked = _ranked(artists, i)
    ranked = ranked[~ranked.index.isin(used)]
    large = ranked[ranked["far"] & (ranked["share"] >= ARTIST_SHARE)]
    if len(large):
        return str(large.index[0])
    for genre in _far_genres(genres, i):
        time = by_genre[by_genre["genre"] == genre].groupby("artist")["ms"].sum()
        if time.max() <= ONE_ARTIST * time.sum() and _capitalised(genre) not in used:
            return _capitalised(genre)
    return str(ranked.index[0]) if len(ranked) else None


def _far_genres(genres: pd.DataFrame, i: int) -> list[str]:
    ranked = _ranked(genres, i)
    return [str(genre) for genre in ranked.index[ranked["far"] & (ranked["share"] >= GENRE_SHARE)]]


def _unusual(genres: pd.DataFrame, i: int) -> str | None:
    """The genre played far more than in the other eras; None without any to compare with."""
    return next(iter(_far_genres(genres, i)), None) if len(genres.columns) > 1 else None


def _when(era: Era, plays: pd.DataFrame) -> str:
    """The season with most of the listening (in UTC, as on the northern half of the world), or "Year"."""
    if era.days >= YEAR_DAYS:
        return "Year"
    seasons = plays["ts"].dt.month.map(lambda month: SEASONS[month % 12 // 3])
    return str(plays["ms"].groupby(seasons).sum().idxmax())


def _capitalised(genre: str) -> str:
    """ "dream pop" → "Dream Pop", "uk dance" → "UK Dance"."""
    words = (word.upper() if word in ABBREVIATIONS else word[:1].upper() + word[1:] for word in genre.split())
    return " ".join(words)


def _defining(ranking: pd.DataFrame) -> list[str]:
    """The titles of the best songs, one per artist."""
    titles: dict[str, str] = {}
    rows: list[Any] = list(ranking.dropna(subset=["name", "artist"]).drop_duplicates("artist").itertuples())
    for row in rows:
        title = short_title(row.name)
        titles.setdefault(title.casefold(), title)
    return list(titles.values())[:DEFINING_SONGS]


def _description(shares: pd.Series, genre: str | None, songs: list[str]) -> str:
    """As many of the sentences as fit in a playlist's description."""
    top = shares[shares > 0].sort_values(ascending=False, kind="stable").head(3)
    first, *others = (str(name) for name in top.index)
    start = "Mostly" if top.iloc[0] >= ARTIST_SHARE else "Most time with"
    sentences = [
        f"{start} {first} ({top.iloc[0]:.0%} of your listening){', then ' + _listed(others) if others else ''}."
    ]
    if genre is not None:
        sentences.append(f"More {genre} than usual.")
    if songs:
        sentences.append(f"Defined by {_listed(songs)}.")
    text = ""
    for sentence in sentences:
        longer = f"{text} {sentence}".strip()
        text = longer if len(longer) <= MAX_DESCRIPTION else text
    return text


def _listed(names: list[str]) -> str:
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)
