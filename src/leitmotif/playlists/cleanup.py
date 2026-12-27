"""What could be cleaned up in your playlists: songs you keep skipping, duplicates, and songs Spotify can't play.

Read-only: nothing here changes a playlist.
"""

from typing import TypedDict, Unpack

import pandas as pd
import spotipy

from leitmotif.metadata import get_tracks, tracks_frame
from leitmotif.playlists.registry import load_registry, own_playlists
from leitmotif.skips import early_skips
from leitmotif.songs import merge_releases, same_songs, song_titles

ISSUES = {
    "skipped": "You usually skip it",
    "duplicate": "Same song more than once",
    "version": "Another version of a song in the list",
    "unavailable": "Can't be played in your country",
}
ITEM_COLUMNS = ["position", "spotify_track_uri", "name", "artist", "playable", "duration_ms", "isrc"]
REPORT_COLUMNS = ["playlist", "generated", "issue", "position", "name", "artist", "detail", "spotify_track_uri"]


class SkipLimits(TypedDict, total=False):
    """From when on a song counts as skipped too often; see `playlist_issues`, which has the defaults."""

    min_plays: int
    min_skipped: float
    min_ratio: float


def playlist_items(sp: spotipy.Spotify, playlist_id: str) -> pd.DataFrame:
    """A playlist's tracks in order: `position` (from 1), `spotify_track_uri`, `name`, `artist` and `playable`, in the
    country of the logged-in account. Episodes, local files and entries without a track are left out.

    When Spotify plays another release instead of an unavailable one, the URI is still the one in the playlist.
    """
    rows, position = [], 0
    page = sp.playlist_items(playlist_id, limit=50, market="from_token", additional_types=("track", "episode"))
    while page:
        for item in page["items"]:
            position += 1
            track = item.get("item")  # "track" is the deprecated name
            if not track or track.get("type") != "track" or item.get("is_local"):
                continue
            rows.append(
                {
                    "position": position,
                    "spotify_track_uri": (track.get("linked_from") or track)["uri"],
                    "name": track["name"],
                    "artist": track["artists"][0]["name"] if track["artists"] else "",
                    "playable": track.get("is_playable") is not False,
                    "duration_ms": track.get("duration_ms"),
                    "isrc": (track.get("external_ids") or {}).get("isrc"),
                }
            )
        page = sp.next(page) if page.get("next") else None
    return pd.DataFrame(rows, columns=ITEM_COLUMNS)


def song_skips(history: pd.DataFrame, durations: pd.Series | None = None) -> pd.DataFrame:
    """Per track URI: `plays` of the song in any of its releases, the share `skipped`, and the share you `usually`
    skipped in the months you played it, as you skip far more in some years than in others.

    What counts as a skip: `skips.early_skips`, which `durations` (URI -> ms) go to.
    """
    music = merge_releases(history)
    played = history.loc[music.index]
    own_uri = played["spotify_track_uri"].astype("object")
    skipped = early_skips(played, durations)
    usually = skipped.groupby(music["ts"].dt.strftime("%Y-%m")).transform("mean")
    songs = pd.DataFrame({"song": music["spotify_track_uri"].astype("object"), "skipped": skipped, "usually": usually})
    rates = songs.groupby("song").agg(
        plays=("skipped", "size"), skipped=("skipped", "mean"), usually=("usually", "mean")
    )
    song_of = songs["song"].groupby(own_uri).first()
    return rates.reindex(song_of).set_axis(song_of.index.rename("spotify_track_uri"))


def playlist_issues(
    items: pd.DataFrame,
    skips: pd.DataFrame,
    min_plays: int = 10,
    min_skipped: float = 0.5,
    min_ratio: float = 1.5,
) -> pd.DataFrame:
    """The `ISSUES` of one playlist's `playlist_items`, with a `detail` to judge each by.

    "skipped" needs at least `min_plays` plays, `min_skipped` of them skipped, and `min_ratio` times your usual share
    (see `song_skips`). "duplicate" (see `songs.same_songs`) and "version" (e.g. a remix) point to the first place the
    song appears.
    """
    found = []

    def add(rows: pd.DataFrame, issue: str, detail: pd.Series) -> None:
        found.append(rows.assign(issue=issue, detail=detail))

    known = items.join(skips, on="spotify_track_uri")
    often = known[
        (known["plays"] >= min_plays)
        & (known["skipped"] >= min_skipped)
        & (known["skipped"] >= min_ratio * known["usually"] - 1e-9)  # 1.5 × 0.4 is just over 0.6
    ].sort_values("skipped", ascending=False, kind="stable")
    detail = [f"skipped {r.skipped:.0%} of {r.plays:.0f} plays, usually {r.usually:.0%}" for r in often.itertuples()]
    add(often, "skipped", pd.Series(detail, index=often.index, dtype="object"))

    named, artist = items["name"] != "", items["artist"].str.casefold()
    song = items["spotify_track_uri"].map(same_songs(items.set_index("spotify_track_uri").assign(plays=0)))
    first = items["position"].groupby(song).transform("min")
    duplicate = first < items["position"]
    add(items[duplicate], "duplicate", "also at " + first[duplicate].astype(str))

    any_version = items["position"].groupby([song_titles(items["name"]), artist]).transform("min")
    version = named & ~duplicate & (any_version < items["position"])
    originals = items.set_index("position")["name"]
    add(items[version], "version", any_version[version].map(lambda at: f"“{originals[at]}” is at {at}"))

    unavailable = items[~items["playable"].astype(bool)]  # without tracks the column has no type yet
    add(unavailable, "unavailable", pd.Series("", index=unavailable.index, dtype="object"))
    columns = ["issue", "position", "name", "artist", "detail", "spotify_track_uri"]
    return pd.concat([part[columns] for part in found], ignore_index=True)


def cleanup_report(
    sp: spotipy.Spotify, history: pd.DataFrame, names: list[str] | None = None, **limits: Unpack[SkipLimits]
) -> pd.DataFrame:
    """The `playlist_issues` of your own playlists (or only those in `names`), one row per issue. `sp` must be logged
    in with `writing.PLAYLIST_SCOPE`; `limits` go to `playlist_issues`.

    `generated` marks playlists this toolkit builds: songs removed from those come back at the next refresh.
    """
    playlists = own_playlists(sp)
    if names is not None:
        if missing := set(names) - set(playlists):
            raise KeyError(f"Not among your own playlists: {sorted(missing)}")
        playlists = {name: playlists[name] for name in names}
    durations = tracks_frame(get_tracks(sp, history["spotify_track_uri"].dropna()))
    skips = song_skips(history, durations.set_index("spotify_track_uri")["duration_ms"])
    titles = history.dropna(subset=["master_metadata_track_name"]).drop_duplicates("spotify_track_uri")
    titles = titles.set_index("spotify_track_uri")
    generated = {entry.id for entry in load_registry()}

    parts = []
    for name, ids in playlists.items():
        for playlist_id in ids:
            items = playlist_items(sp, playlist_id)
            uris = items["spotify_track_uri"]  # Spotify blanks the names of tracks it has removed
            for column, source in {"name": "track_name", "artist": "album_artist_name"}.items():
                known = uris.map(titles[f"master_metadata_{source}"]).fillna("").astype("object")
                items[column] = items[column].astype("object").where(items[column] != "", known)
            issues = playlist_issues(items, skips, **limits)
            parts.append(issues.assign(playlist=name, generated=playlist_id in generated))
    return pd.concat(parts, ignore_index=True)[REPORT_COLUMNS] if parts else pd.DataFrame(columns=REPORT_COLUMNS)


def issue_counts(report: pd.DataFrame) -> pd.DataFrame:
    """Number of issues of each kind per playlist, for those with any."""
    counts = report.groupby(["playlist", "generated", "issue"], sort=False).size().unstack(fill_value=0)
    return counts.reindex(columns=list(ISSUES), fill_value=0).reset_index("generated")
