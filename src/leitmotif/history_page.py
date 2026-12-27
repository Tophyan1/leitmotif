"""Your music history as one web page: eras, their artists and songs, obsessions, and the periods in between.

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
from leitmotif.obsessions import obsessions
from leitmotif.paths import DATA_DIR
from leitmotif.scoring import listening_weights
from leitmotif.songs import merge_releases

HISTORY_PAGE = DATA_DIR / "reports" / "music-history.html"
MIN_GAP_DAYS = 14
MIN_WEEKLY_PLAYS = 20  # fewer: too little listening to say much, as in era detection
MIN_PLAYS = 20  # in a month to start the chart, or in a period to show it: fewer are only stray plays


def periods_between(history: pd.DataFrame, eras: list[Era]) -> list[Era]:
    """The periods of at least two weeks before, between and after `eras`: kind "quiet" with under 20 plays a week,
    otherwise "transition". Those with hardly any plays at all are left out."""
    music = tracks_only(history)
    first, last = music["ts"].min().floor("D"), music["ts"].max().floor("D") + pd.Timedelta(days=1)
    found, cursor = [], first
    edges = sorted((_day(era.start), _day(era.end)) for era in eras) + [(last, last)]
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
) -> dict[str, Any]:
    """Everything the page shows, ready for JSON. `era_sets` maps a label (e.g. "Detected eras") to its eras.

    Dates are ISO strings; the `end` of a period is excluded, that of an obsession is its last day.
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
    }


def history_page(data: dict[str, Any]) -> str:
    """The web page showing `history_data`."""
    template = resources.files("leitmotif").joinpath("templates/music_history.html").read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")  # can't close the script
    return template.replace("__HISTORY_DATA__", payload)


def write_history_page(
    history: pd.DataFrame, era_sets: dict[str, list[Era]], weights: pd.Series | None = None, path: Path = HISTORY_PAGE
) -> Path:
    """Build the page and write it to `path` (default: git-ignored `data/reports/music-history.html`)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(history_page(history_data(history, era_sets, weights)), encoding="utf-8")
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


def _text(value: Any) -> str:
    return "Unknown" if pd.isna(value) else str(value)


def _day(date: dt.date) -> pd.Timestamp:
    return pd.Timestamp(date, tz="UTC")


def saved_era_sets() -> dict[str, list[Era]]:
    """The detected and your own eras, as far as their files exist, for `history_data`."""
    files = {"Detected eras": DETECTED_ERAS_FILE, "Life eras": ERAS_FILE}
    return {label: load_eras(file) for label, file in files.items() if file.exists()}


def main() -> None:
    era_sets = saved_era_sets()
    if not era_sets:
        raise SystemExit(f"No eras yet: add {ERAS_FILE} (see eras.example.toml) or detect them first")
    history = load_history()
    path = write_history_page(history, era_sets, listening_weights(spotify_client(), history))
    print(f"Written: {path}")


if __name__ == "__main__":
    main()
