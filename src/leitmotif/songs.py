"""Which tracks are the same song. Spotify has a song under several URIs: the single, the album, re-uploads, edits.

Two tracks are the same song if either (ADR 0008):

- they have the same artist and title, ignoring "feat. …" and "Remastered", and are at most 15 seconds apart in length.
  Versions that only differ in length ("Radio Edit", "Extended Mix") count too, however long they are;
- they have the same recording code (ISRC), again at most 15 seconds apart, and are in the same language.

Remixes, club mixes and sped-up versions stay separate songs.
"""

import re
from itertools import pairwise
from typing import Any

import numpy as np
import pandas as pd

from leitmotif.credits import credited, written_as
from leitmotif.export import ARTIST, TITLE, tracks_only
from leitmotif.metadata import cached_recordings

MAX_LENGTH_DIFFERENCE = 15.0  # seconds
_FEATURING = r"\s*[(\[]\s*(?:feat|ft|featuring)\b[^)\]]*[)\]]|\s+-?\s*(?:feat\.|ft\.|featuring\s)(?:(?!\s-\s)[^(\[])*"
_REMASTER = r"(?:\d{4}\s+)?(?:digital(?:ly)?\s+)?re-?master(?:ed)?(?:\s+(?:version|\d{4}))*"
_REMASTERED = rf"\s*[(\[]\s*{_REMASTER}\s*[)\]]|\s+-\s+{_REMASTER}(?=\s*$|\s+-\s)"
_LENGTH = (
    r"(?:(?:original|radio|video|extended|single|album|short|long|full)\s+)*(?:mix|edit|version|cut|original|extended)"
)
_LENGTH_SUFFIX = re.compile(rf"^(.+?)(?:\s+-\s+{_LENGTH}|\s*[(\[]\s*{_LENGTH}\s*[)\]])\s*$")
_LANGUAGE = (
    r"\b(english|swedish|german|finnish|norwegian|danish|dutch|french|spanish|italian|portuguese|romanian|hungarian|"
    r"polish|russian|ukrainian|turkish|greek|japanese|korean|chinese|deutsche?|svensk|suomi)\b"
)

# Words that mark "Title - Something" or "Title (Something)" as a version of Title rather than another song.
_VERSION = (
    r"(?:re-?)?(?:mix|master)(?:e[ds])?|edit|version|extended|radio|sped[ -]?up|speed[ -]?up|slowed|nightcore|live|"
    r"acoustic|instrumental|karaoke|bootleg|rework|vip|feat\.?|ft\.?|featuring"
)
_VERSION_SUFFIX = rf"\s*(?:\s[-–]\s.*\b(?:{_VERSION})(?!\w).*|[(\[][^)\]]*\b(?:{_VERSION})(?!\w)[^)\]]*[)\]]\s*)$"
PLAYED = {"played_uri": "spotify_track_uri", "played_title": TITLE, "played_artist": ARTIST}  # see `merge_releases`


def song_titles(titles: pd.Series) -> pd.Series:
    """Titles in lower case without version suffixes: "Song (feat. X) - Y Remix" becomes "song"."""
    short = titles.str.casefold()
    for _ in range(3):  # suffixes can be stacked
        short = short.str.replace(_VERSION_SUFFIX, "", regex=True)
    return short.where(short.str.strip() != "", titles.str.casefold())


def short_title(title: str) -> str:
    """One title as it is written, without version suffixes: "Song (feat. X) - Y Remix" becomes "Song"."""
    title = "".join(character for character in title if character.isprintable()).strip()  # some have invisible marks
    short = title
    for _ in range(3):  # suffixes can be stacked
        short = re.sub(_VERSION_SUFFIX, "", short, flags=re.IGNORECASE)
    return short.strip() or title


def same_songs(tracks: pd.DataFrame, versions: bool = False) -> pd.Series:
    """Per track URI, the URI of its song: the most played of the tracks that are the same song.

    `tracks` is indexed by URI, with `name`, `artist`, `plays`, `duration_ms` and `isrc`. An unknown length matches any
    other, and tracks without a name or artist only match by ISRC. With `versions`, an artist's remixes, edits and live
    versions of a song (see `song_titles`) are that song too.
    """
    tracks = tracks[~tracks.index.duplicated()].sort_values("plays", ascending=False, kind="stable")
    named = tracks.dropna(subset=["name", "artist"])
    named = named[named["name"].str.strip() != ""]
    title = named["name"].str.casefold().str.replace(_FEATURING, "", regex=True)
    title = title.str.replace(_REMASTERED, "", regex=True).str.strip()
    suffix = title.astype("object").map(_LENGTH_SUFFIX.match)
    base = title.astype("object").where(suffix.isna(), suffix.map(lambda m: m[1].strip(), na_action="ignore"))
    artist = named["artist"].str.casefold().astype("object")
    seconds = (tracks["duration_ms"].astype("float") / 1000).to_dict()

    parent = {uri: uri for uri in tracks.index}

    def find(uri: str) -> str:
        while parent[uri] != uri:
            parent[uri] = parent[parent[uri]]
            uri = parent[uri]
        return uri

    def join_close(uris: list[str]) -> None:
        by_length = sorted(uris, key=lambda uri: (pd.notna(seconds[uri]), seconds[uri]))  # unknown lengths first
        for a, b in pairwise(by_length):
            if not abs(seconds[b] - seconds[a]) > MAX_LENGTH_DIFFERENCE:
                parent[find(a)] = find(b)

    is_edit = suffix.notna().to_dict()
    for _, group in _groups([base, artist]):
        plain = [uri for uri in group if not is_edit[uri]]
        join_close(plain)
        edits = [uri for uri in group if is_edit[uri]]
        for uri in edits:  # named as an edit, so its length is explained; it belongs to the most played original
            parent[find(uri)] = find((plain or edits)[0])
    language = tracks["name"].fillna("").str.casefold().str.extract(_LANGUAGE, expand=False).fillna("")
    recording = tracks["isrc"].dropna().astype("object")
    for _, group in _groups([recording, language.reindex(recording.index).astype("object")]):
        join_close(group)
    if versions:
        for _, group in _groups([song_titles(named["name"]).astype("object"), artist]):
            for uri in group[1:]:
                parent[find(uri)] = find(group[0])

    song = pd.Series({uri: find(uri) for uri in tracks.index}, dtype="object")
    main = pd.Series(song.index, index=song.index, dtype="object").groupby(song).transform("first")  # most played first
    return main.rename_axis("spotify_track_uri")


def merge_releases(history: pd.DataFrame, versions: bool = False) -> pd.DataFrame:
    """Music plays with one `spotify_track_uri`, title and artist per song (see `same_songs`): its most played ones.
    What was really played stays in `played_uri`, `played_title` and `played_artist`. `artists` has every artist of the
    song (`credits.credited`), written as in this history.

    Without this, a song still played from another release would look forgotten and its plays would be split. Lengths
    and ISRCs come from the metadata cache (`scoring.listening_weights` fills it); for tracks not in it only the title
    and artist count.

    Plays that were merged already are returned as they are, so a part of them keeps the songs of the whole history:
    merge once, and pass that on. Only `versions=True` starts again from what was played.
    """
    if "played_uri" in history and not versions:
        return history
    music = tracks_only(as_played(history))
    uris = music["spotify_track_uri"].astype("object")
    main = uris.map(same_songs(played_tracks(music), versions))
    merged = music.assign(spotify_track_uri=main.astype("string"), **{new: music[old] for new, old in PLAYED.items()})
    for column in [TITLE, ARTIST]:
        merged[column] = main.map(music[column].groupby(uris).first()).astype("string")
    credits = _credits(pd.Series(merged[ARTIST].array, index=main.array).groupby(level=0).first(), music[ARTIST])
    merged["artists"] = main.map(credits)
    return merged


def each_artist(plays: pd.DataFrame) -> pd.DataFrame:
    """A row for every artist of each play, named in the export's artist column: what counts for an artist (ADR 0015).

    Plays whose songs aren't merged yet are merged first. The artist its album is filed under comes first, so of
    artists you only heard together that one stays first (group with `sort=False`). The index repeats, and adding up
    these rows gives more than there was: take totals from the plays themselves.
    """
    merged = merge_releases(plays)
    artists = [
        [main, *(name for name in names if name != main)] if main in names else names or (None,)
        for names, main in zip(
            merged["artists"], merged[ARTIST].astype("object").where(merged[ARTIST].notna(), None), strict=True
        )
    ]
    rows = merged.take(np.repeat(np.arange(len(merged)), [len(names) for names in artists]))
    return rows.assign(**{ARTIST: pd.array([name for names in artists for name in names], dtype="string")})


def _credits(artist_of: pd.Series, known: pd.Series) -> dict[str, tuple[str, ...]]:
    """Every artist per song, from its URI → the export's artist. `known` are the names as the export writes them."""
    names = cached_recordings()["artists"].to_dict()
    found = {str(uri): credited(names.get(uri, ()), artist) for uri, artist in artist_of.items()}
    written = written_as([*known.dropna().unique(), *(name for credits in found.values() for name in credits)])
    return {uri: tuple(dict.fromkeys(written[name.casefold()] for name in credits)) for uri, credits in found.items()}


def as_played(plays: pd.DataFrame) -> pd.DataFrame:
    """The plays with the URI, title and artist of the release that was played: `merge_releases` undone."""
    if "played_uri" not in plays:
        return plays
    return plays.assign(**{old: plays[new] for new, old in PLAYED.items()}).drop(columns=[*PLAYED, "artists"])


def played_tracks(music: pd.DataFrame) -> pd.DataFrame:
    """Title, artist, plays, and the cached length and ISRC of each track in `music`: the input of `same_songs`."""
    tracks = music.groupby(music["spotify_track_uri"].astype("object")).agg(
        name=(TITLE, "first"),
        artist=(ARTIST, "first"),
        plays=("ts", "size"),
    )
    return tracks.join(cached_recordings())


def _groups(keys: list[pd.Series]) -> list[tuple[Any, list[str]]]:
    """(key, URIs) of the groups with more than one track, URIs in the order given."""
    table = pd.concat(keys, axis=1, keys=range(len(keys))).dropna()
    table = table[table.duplicated(keep=False)]  # most tracks are alone; looping over those is slow
    return [(key, list(group.index)) for key, group in table.groupby(list(table.columns), sort=False)]
