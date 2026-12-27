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

import pandas as pd
import spotipy

from leitmotif.export import tracks_only
from leitmotif.metadata import BATCH_SIZE, cached_recordings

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


def song_titles(titles: pd.Series) -> pd.Series:
    """Titles in lower case without version suffixes: "Song (feat. X) - Y Remix" becomes "song"."""
    short = titles.str.casefold()
    for _ in range(3):  # suffixes can be stacked
        short = short.str.replace(_VERSION_SUFFIX, "", regex=True)
    return short.where(short.str.strip() != "", titles.str.casefold())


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

    Without this, a song still played from another release would look forgotten and its plays would be split. Lengths
    and ISRCs come from the metadata cache (`scoring.listening_weights` fills it); for tracks not in it only the title
    and artist count.
    """
    music = tracks_only(history)
    uris = music["spotify_track_uri"].astype("object")
    main = uris.map(same_songs(_played_tracks(music), versions))
    merged = music.assign(spotify_track_uri=main.astype("string"))
    for column in ["master_metadata_track_name", "master_metadata_album_artist_name"]:
        merged[column] = main.map(music[column].groupby(uris).first()).astype("string")
    return merged


def playable_releases(sp: spotipy.Spotify, uris: list[str], history: pd.DataFrame) -> list[str]:
    """`uris` with each track Spotify can't play in your country replaced by the most played release of the same song
    that it can. Songs without one keep their track, as it may come back. `sp` must be logged in."""
    unavailable = [uri for uri, playable in _playable(sp, uris).items() if not playable]
    if not unavailable:
        return uris
    tracks = _played_tracks(tracks_only(history)).sort_values("plays", ascending=False, kind="stable")
    song = same_songs(tracks)
    others = {
        uri: [u for u in tracks.index[song.reindex(tracks.index) == song[uri]] if u not in uris]
        for uri in unavailable
        if uri in song.index
    }
    playable = _playable(sp, [u for group in others.values() for u in group])
    swaps = {uri: next((u for u in group if playable[u]), uri) for uri, group in others.items()}
    return list(dict.fromkeys(swaps.get(uri, uri) for uri in uris))


def _playable(sp: spotipy.Spotify, uris: list[str]) -> dict[str, bool]:
    found: dict[str, bool] = {}
    for i in range(0, len(uris), BATCH_SIZE):
        batch = uris[i : i + BATCH_SIZE]
        tracks = sp.tracks(batch, market="from_token")["tracks"]
        found |= {uri: bool(t) and t.get("is_playable") is not False for uri, t in zip(batch, tracks, strict=True)}
    return found


def _played_tracks(music: pd.DataFrame) -> pd.DataFrame:
    tracks = music.groupby(music["spotify_track_uri"].astype("object")).agg(
        name=("master_metadata_track_name", "first"),
        artist=("master_metadata_album_artist_name", "first"),
        plays=("ts", "size"),
    )
    return tracks.join(cached_recordings())


def _groups(keys: list[pd.Series]) -> list[tuple[Any, list[str]]]:
    """(key, URIs) of the groups with more than one track, URIs in the order given."""
    table = pd.concat(keys, axis=1, keys=range(len(keys))).dropna()
    table = table[table.duplicated(keep=False)]  # most tracks are alone; looping over those is slow
    return [(key, list(group.index)) for key, group in table.groupby(list(table.columns), sort=False)]
