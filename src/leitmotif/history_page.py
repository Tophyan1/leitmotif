"""Your music history as one web page: eras, their artists and songs, obsessions, the periods in between, and a search
for your history with any artist or song.

    uv run python -m leitmotif.history_page

The page is a single file that loads nothing from the internet; the data stays on your computer.
"""

import datetime as dt
import json
from importlib import resources
from pathlib import Path
from typing import Any

import pandas as pd

from leitmotif.client import spotify_client
from leitmotif.era_ranking import era_ranking
from leitmotif.eras import DETECTED_ERAS_FILE, ERAS_FILE, Era, EraKind, load_eras, music_eras_only
from leitmotif.export import ARTIST, MS_PER_HOUR, filter_by_date, load_history, tracks_only
from leitmotif.lookup import artist_profiles, song_profiles
from leitmotif.obsessions import obsessions
from leitmotif.overview import overview, top_artists, top_songs
from leitmotif.paths import DATA_DIR
from leitmotif.pictures import artist_pictures
from leitmotif.scoring import listening_weights
from leitmotif.sessions import session_lengths, sessions
from leitmotif.songs import merge_releases
from leitmotif.variety import favourite_artists, variety

HISTORY_PAGE = DATA_DIR / "reports" / "music-history.html"
DETECTED_ERAS = "Detected eras"
MIN_GAP_DAYS = 14
MIN_WEEKLY_PLAYS = 20  # fewer: too little listening to say much, as in era detection
MIN_PLAYS = 20  # in a month to start the chart, or in a period to show it: fewer are only stray plays


def periods_between(history: pd.DataFrame, eras: list[Era]) -> list[Era]:
    """The periods of at least two weeks before, between and after `eras`: kind "quiet" with under 20 plays a week,
    otherwise "transition". Those with hardly any plays at all are left out."""
    music = tracks_only(history)
    first, last = music["ts"].min().floor("D"), music["ts"].max().floor("D") + pd.Timedelta(days=1)
    found, cursor = [], first
    edges = [*sorted((_day(era.start), _day(era.end)) for era in eras), (last, last)]
    for start, end in edges:
        weeks = (start - cursor).days / 7
        plays = int(((music["ts"] >= cursor) & (music["ts"] < start)).sum())
        if weeks * 7 >= MIN_GAP_DAYS and plays >= MIN_PLAYS:
            kind: EraKind = "transition" if plays / weeks >= MIN_WEEKLY_PLAYS else "quiet"
            found.append(Era(kind.capitalize(), cursor.date(), start.date(), kind))
        cursor = max(cursor, end)
    return found


def history_data(
    history: pd.DataFrame,
    era_sets: dict[str, list[Era]],
    weights: pd.Series | None = None,
    songs: int = 10,
    artists: int = 6,
    pictures: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Everything the page shows, ready for JSON. `era_sets` maps a label (e.g. "Detected eras") to its eras.

    Dates are ISO strings; the `end` of a period is excluded, that of an obsession is its last day. The shares per
    era in `lookup` are of the "Detected eras" only. `pictures` maps artists to their picture
    (see `pictures.artist_pictures`).
    """
    music = tracks_only(history)
    if music.empty:
        raise ValueError("No music in this history, so there is nothing to show on the page")
    merged = merge_releases(history)
    hours = music["ms_played"] / MS_PER_HOUR
    month = music["ts"].dt.strftime("%Y-%m")
    months = pd.DataFrame({"hours": hours.groupby(month).sum(), "plays": hours.groupby(month).size()})
    every = pd.period_range(months.index.min(), months.index.max(), freq="M").strftime("%Y-%m")
    months = months.reindex(every, fill_value=0)
    busy = months.index[months["plays"] >= MIN_PLAYS]
    return {
        "first": f"{music['ts'].min():%Y-%m-%d}",
        "last": f"{music['ts'].max():%Y-%m-%d}",
        "chart_start": f"{busy[0] if len(busy) else months.index[0]}-01",  # skips years with only a few stray plays
        "totals": {
            "hours": round(hours.sum()),
            "plays": len(music),
            "songs": int(merged["spotify_track_uri"].nunique()),
            "artists": int(music[ARTIST].nunique()),
        },
        "months": [
            {"month": m, "hours": round(h, 1), "plays": int(p)}
            for m, h, p in zip(months.index, months["hours"], months["plays"], strict=True)
        ],
        "numbers": _numbers(history),
        "years": _years(history),
        "sessions": _sessions(sessions(history)),
        "era_sets": [
            {
                "label": label,
                "periods": [
                    _period(history, merged, era, weights, songs, artists)
                    for era in sorted([*music_eras_only(eras), *periods_between(history, eras)], key=lambda e: e.start)
                ],
            }
            for label, eras in era_sets.items()
        ],
        "obsessions": {
            "short": _obsessions(obsessions(history, weights, min_burst=7)),
            "long": _obsessions(obsessions(history, weights, min_burst=30, days=90, versions=True)),
        },
        "lookup": _lookup(history, merged, era_sets, weights, pictures or {}),
    }


def history_page(data: dict[str, Any]) -> str:
    """The web page showing `history_data`."""
    template = resources.files("leitmotif").joinpath("templates/music_history.html").read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")  # can't close the script
    return template.replace("__HISTORY_DATA__", payload)


def write_history_page(
    history: pd.DataFrame,
    era_sets: dict[str, list[Era]],
    weights: pd.Series | None = None,
    path: Path = HISTORY_PAGE,
    pictures: dict[str, str] | None = None,
) -> Path:
    """Build the page and write it to `path` (default: git-ignored `data/reports/music-history.html`). `pictures` of
    artists come from `pictures.artist_pictures`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(history_page(history_data(history, era_sets, weights, pictures=pictures)), encoding="utf-8")
    return path


def _period(
    history: pd.DataFrame, merged: pd.DataFrame, era: Era, weights: pd.Series | None, songs: int, artists: int
) -> dict[str, Any]:
    music = filter_by_date(tracks_only(history), era.start, era.end)
    hours = music["ms_played"].sum() / MS_PER_HOUR
    by_artist = (music.groupby(ARTIST)["ms_played"].sum() / MS_PER_HOUR).sort_values(ascending=False).head(artists)
    ranked = pd.DataFrame()
    if len(music):
        ranked = era_ranking(history, era, limit=songs, weights=weights, keep_share=0, merged=merged)
    rows: list[Any] = list(ranked.itertuples(index=False))
    return {
        "name": era.name,
        "kind": era.kind,
        "start": era.start.isoformat(),
        "end": era.end.isoformat(),
        "description": era.description,
        "plays": len(music),
        "hours": round(hours, 1),
        "artists": [
            {"name": str(name), "hours": round(h, 1), "share": round(h / hours, 4) if hours else 0.0}
            for name, h in by_artist.items()
        ],
        "songs": [
            {"name": _text(r.name), "artist": _text(r.artist), "uri": r.spotify_track_uri, "plays": int(r.streams)}
            for r in rows
        ],
    }


def _numbers(history: pd.DataFrame) -> list[dict[str, Any]]:
    """The basic numbers and top 10s over all time, then for each year with enough plays, latest first."""
    found = []
    for freq, min_plays in ((None, 1), ("YS", 50)):
        table = overview(history, freq, min_plays)
        songs, artists = top_songs(history, freq, min_plays=min_plays), top_artists(history, freq, min_plays=min_plays)
        rows: list[Any] = list(table.iloc[::-1].itertuples())
        for r in rows:
            song_rows: list[Any] = list(songs[songs.index == r.Index].itertuples())
            artist_rows: list[Any] = list(artists[artists.index == r.Index].itertuples())
            found.append(
                {
                    "label": r.Index if freq is None else str(r.Index.year),
                    "hours": round(r.hours, 1),
                    "plays": int(r.plays),
                    "songs": int(r.songs),
                    "artists": int(r.artists),
                    "days": int(r.days),
                    "minutes_per_day": round(r.minutes_per_day),
                    "busiest": [f"{r.busiest_day:%Y-%m-%d}", round(r.busiest_hours * 60)],
                    "streak": [f"{r.streak_start:%Y-%m-%d}", int(r.streak_days)],
                    "top_songs": [
                        {"name": _text(s.name), "artist": _text(s.artist), "uri": s.spotify_track_uri, "plays": s.plays}
                        for s in song_rows
                    ],
                    "top_artists": [{"name": _text(a.artist), "hours": round(a.hours, 1)} for a in artist_rows],
                }
            )
    return found


def _years(history: pd.DataFrame) -> list[dict[str, Any]]:
    """Each year's favourite artist and variety; `top10` and `per_1000` are null in years with too few plays."""
    favourites = favourite_artists(history)
    rows: list[Any] = list(favourites.join(variety(history).set_axis(["top10", "per_1000"], axis=1)).itertuples())
    return [
        {
            "year": r.Index.year,
            "artist": _text(r.artist),
            "hours": round(r.hours, 1),
            "share": round(r.share, 4),
            "top10": None if pd.isna(r.top10) else round(r.top10, 4),
            "per_1000": None if pd.isna(r.per_1000) else round(r.per_1000),
        }
        for r in rows
    ]


def _sessions(found: pd.DataFrame, longest: int = 10) -> dict[str, Any]:
    """Session lengths per year, leaving out years with few sessions, and the longest sessions."""
    lengths = session_lengths(found).dropna().set_axis(["sessions", "typical", "long"], axis=1)
    years: list[Any] = list(lengths.itertuples())
    rows: list[Any] = list(found.nlargest(longest, "minutes").itertuples(index=False))
    return {
        "years": [
            {"year": r.Index.year, "sessions": int(r.sessions), "typical": round(r.typical), "long": round(r.long)}
            for r in years
        ],
        "longest": [
            {
                "start": f"{r.start:%Y-%m-%d}",
                "minutes": round(r.minutes),
                "plays": int(r.plays),
                "artist": _text(r.artist),
            }
            for r in rows
        ],
    }


def _obsessions(found: pd.DataFrame) -> list[dict[str, Any]]:
    rows: list[Any] = list(found.itertuples(index=False))
    return [
        {
            "name": _text(r.name),
            "artist": _text(r.artist),
            "uri": r.spotify_track_uri,
            "start": f"{r.start:%Y-%m-%d}",
            "end": f"{r.end:%Y-%m-%d}",
            "burst": round(r.burst, 1),
            "plays": int(r.streams),
            "share": round(r.share, 4),
        }
        for r in rows
    ]


def _lookup(
    history: pd.DataFrame,
    merged: pd.DataFrame,
    era_sets: dict[str, list[Era]],
    weights: pd.Series | None,
    pictures: dict[str, str],
) -> dict[str, Any]:
    """The search's artists and songs, most played first, kept short as there are thousands.

    `era_set` is the index of the era set that `eras` (a share per era, in time order) is about, if there is one.
    An artist's `songs` are [index in the list of songs, or the title of a song that isn't in it; plays]. `releases`
    maps the other URIs of a song to the one it is listed under.
    """
    eras = era_sets.get(DETECTED_ERAS, [])
    artists = artist_profiles(history, eras, weights, merged=merged)
    songs = song_profiles(history, eras, weights, merged=merged)
    index = {uri: i for i, uri in enumerate(songs["spotify_track_uri"])}
    uris = pd.DataFrame({"played": tracks_only(history)["spotify_track_uri"], "listed": merged["spotify_track_uri"]})
    uris = uris[(uris["played"] != uris["listed"]) & uris["listed"].isin(index.keys())].drop_duplicates("played")
    artist_rows: list[Any] = list(artists.itertuples(index=False))
    song_rows: list[Any] = list(songs.itertuples(index=False))
    return {
        "era_set": list(era_sets).index(DETECTED_ERAS) if DETECTED_ERAS in era_sets else None,
        "artists": [
            _profile(r)
            | {"songs": [[index.get(uri, _text(title)), plays] for uri, title, plays in r.songs]}
            | ({"picture": pictures[r.name]} if r.name in pictures else {})
            for r in artist_rows
        ],
        "songs": [
            _profile(r) | {"artist": _text(r.artist), "uri": r.spotify_track_uri, "skips": round(r.skip_share, 3)}
            for r in song_rows
        ],
        "releases": dict(zip(uris["played"], uris["listed"], strict=True)),
    }


def _profile(row: Any) -> dict[str, Any]:
    first_year, last_year = min(row.hours_by_year), max(row.hours_by_year)
    return {
        "name": _text(row.name),
        "rank": int(row.rank),
        "plays": int(row.plays),
        "hours": round(row.hours, 1),
        "first": f"{row.first:%Y-%m-%d}",
        "last": f"{row.last:%Y-%m-%d}",
        "best": [f"{row.best_start:%Y-%m-%d}", f"{row.best_end:%Y-%m-%d}", round(row.best_plays, 1)],
        "year": first_year,  # of the first of `years`: hours per year
        "years": [round(row.hours_by_year.get(year, 0.0), 1) for year in range(first_year, last_year + 1)],
        "clock": row.plays_by_hour,
        "eras": [round(share, 4) for _, share in row.era_shares],
    }


def _text(value: Any) -> str:
    return "Unknown" if pd.isna(value) else str(value)


def _day(date: dt.date) -> pd.Timestamp:
    return pd.Timestamp(date, tz="UTC")


def saved_era_sets() -> dict[str, list[Era]]:
    """The detected and your own eras, as far as their files exist, for `history_data`."""
    files = {DETECTED_ERAS: DETECTED_ERAS_FILE, "Life eras": ERAS_FILE}
    return {label: load_eras(file) for label, file in files.items() if file.exists()}


def main() -> None:
    era_sets = saved_era_sets()
    if not era_sets:
        raise SystemExit(f"No eras yet: add {ERAS_FILE} (see eras.example.toml) or detect them first")
    history = load_history()
    sp = spotify_client()
    weights = listening_weights(sp, history)
    path = write_history_page(history, era_sets, weights, pictures=artist_pictures(sp, history))
    print(f"Written: {path}")


if __name__ == "__main__":
    main()
