"""Eras: named periods of your life, written by hand or found in the listening (see `detection`), and their files."""

import datetime as dt
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, get_args

import pandas as pd

from leitmotif import tomlio
from leitmotif.export import tracks_only
from leitmotif.files import reading
from leitmotif.paths import DATA_DIR

ERAS_FILE = DATA_DIR / "eras.toml"  # your own
DETECTED_ERAS_FILE = DATA_DIR / "detected-eras.toml"  # found by `coherent_eras.coherent_eras`
EraKind = Literal["era", "transition", "quiet"]
MIN_GAP_DAYS = 14
MIN_GAP_PLAYS = 20  # fewer are only stray plays
MIN_WEEKLY_PLAYS = 20  # fewer: too little listening to say much, as in era detection
ERA_KINDS: tuple[EraKind, ...] = get_args(EraKind)


@dataclass(frozen=True)
class Era:
    """A named period. `start` is included, `end` is excluded, so consecutive eras share a boundary date.

    `kind` is "era", or for periods between detected eras "transition" (listening that fits no era) or "quiet"
    (too little listening to tell). `description`, if given, becomes the era playlist's description.
    """

    name: str
    start: dt.date
    end: dt.date
    kind: EraKind = "era"
    description: str = ""

    def __post_init__(self) -> None:
        if self.kind not in ERA_KINDS:
            raise ValueError(f"Era kind must be one of {ERA_KINDS}, not {self.kind!r}")
        for day in (self.start, self.end):
            if type(day) is not dt.date:  # timestamps are dates too, but don't compare with them
                raise TypeError(f"Dates of era {self.name!r} must be datetime.date, not {day!r}")
        if self.start >= self.end:
            raise ValueError(f"Era {self.name!r} must end after it starts, not {self.start} to {self.end}")

    @property
    def days(self) -> int:
        """Length in days."""
        return (self.end - self.start).days


def as_date(value: Any) -> dt.date:
    """A date from a TOML file, written as a date or as a string like "2024-01-01"."""
    return dt.date.fromisoformat(str(value))


def load_eras(path: Path = ERAS_FILE) -> list[Era]:
    """Eras from a TOML file of `[[era]]` tables with `name`, `start`, `end` and optional `kind` and `description`
    (see eras.example.toml). Dates can be TOML dates (`start = 2024-01-01`) or strings. Raises `files.UnreadableFile` if
    something is wrong with the file.
    """
    with reading(path), open(path, "rb") as f:
        return [
            Era(
                name=str(era["name"]),
                start=as_date(era["start"]),
                end=as_date(era["end"]),
                kind=era.get("kind", "era"),
                description=str(era.get("description", "")),
            )
            for era in tomllib.load(f)["era"]
        ]


def save_eras(eras: list[Era], path: Path, header: str = "") -> None:
    """Write eras in the format `load_eras` reads (no comments are kept; use `header` for a note on top)."""
    rows = [
        {"name": era.name, "start": era.start, "end": era.end}
        | ({"kind": era.kind} if era.kind != "era" else {})
        | ({"description": era.description} if era.description else {})
        for era in eras
    ]
    tomlio.write(path, {"era": rows}, header=header)


def music_eras_only(eras: list[Era]) -> list[Era]:
    """Only the eras proper, without transitions and quiet periods."""
    return [era for era in eras if era.kind == "era"]


def era_overlap(a: Era, b: Era) -> float:
    """Shared days of two periods divided by the days covered by either (0 to 1)."""
    shared = (min(a.end, b.end) - max(a.start, b.start)).days
    either = (max(a.end, b.end) - min(a.start, b.start)).days
    return max(shared, 0) / either


def closest_era(era: Era, others: list[Era]) -> Era | None:
    """The one of `others` that overlaps `era` most, or None if none does."""
    best = max(others, key=lambda other: era_overlap(era, other), default=None)
    return best if best is not None and era_overlap(era, best) > 0 else None


def periods_between(history: pd.DataFrame, eras: list[Era]) -> list[Era]:
    """The periods of at least two weeks before, between and after `eras`: kind "quiet" with under 20 plays a week,
    otherwise "transition". Those with hardly any plays at all are left out. A play
    belongs to the period it started in."""
    music = tracks_only(history)
    if music.empty:
        return []
    first, last = music["started"].min().floor("D"), music["started"].max().floor("D") + pd.Timedelta(days=1)
    found, cursor = [], first
    edges = [*sorted((_utc(era.start), _utc(era.end)) for era in eras), (last, last)]
    for start, end in edges:
        days = (start - cursor).days
        plays = int(((music["started"] >= cursor) & (music["started"] < start)).sum())
        if days >= MIN_GAP_DAYS and plays >= MIN_GAP_PLAYS:
            kind: EraKind = "transition" if plays / days * 7 >= MIN_WEEKLY_PLAYS else "quiet"
            found.append(Era(kind.capitalize(), cursor.date(), start.date(), kind))
        cursor = max(cursor, end)
    return found


def _utc(date: dt.date) -> pd.Timestamp:
    return pd.Timestamp(date, tz="UTC")
