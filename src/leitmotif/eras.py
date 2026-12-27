"""Eras: named periods of your life, written by hand or found in the listening (see `era_detection`), and the files they are in."""

import datetime as dt
import tomllib
from dataclasses import dataclass
from pathlib import Path

from leitmotif import tomlio
from leitmotif.paths import DATA_DIR

ERAS_FILE = DATA_DIR / "eras.toml"  # your own
DETECTED_ERAS_FILE = DATA_DIR / "detected-eras.toml"  # found by `era_detection.coherent_eras`
ERA_KINDS = ("era", "transition", "quiet")


@dataclass(frozen=True)
class Era:
    """A named period. `start` is included, `end` is excluded, so consecutive eras share a boundary date.

    `kind` is "era", or for periods between detected eras "transition" (listening that fits no era) or "quiet"
    (too little listening to tell). `description`, if given, becomes the era playlist's description.
    """

    name: str
    start: str
    end: str
    kind: str = "era"
    description: str = ""

    def __post_init__(self) -> None:
        if self.kind not in ERA_KINDS:
            raise ValueError(f"Era kind must be one of {ERA_KINDS}, not {self.kind!r}")


def load_eras(path: Path = ERAS_FILE) -> list[Era]:
    """Eras from a TOML file of `[[era]]` tables with `name`, `start`, `end` and optional `kind` and `description`
    (see eras.example.toml). Dates can be TOML dates (`start = 2024-01-01`) or strings.
    """
    with open(path, "rb") as f:
        eras = tomllib.load(f)["era"]
    return [
        Era(
            name=era["name"],
            start=str(era["start"]),
            end=str(era["end"]),
            kind=era.get("kind", "era"),
            description=era.get("description", ""),
        )
        for era in eras
    ]


def save_eras(eras: list[Era], path: Path, header: str = "") -> None:
    """Write eras in the format `load_eras` reads (no comments are kept; use `header` for a note on top)."""
    rows = [
        {"name": era.name, "start": dt.date.fromisoformat(era.start), "end": dt.date.fromisoformat(era.end)}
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
    a0, a1 = dt.date.fromisoformat(a.start), dt.date.fromisoformat(a.end)
    b0, b1 = dt.date.fromisoformat(b.start), dt.date.fromisoformat(b.end)
    shared = (min(a1, b1) - max(a0, b0)).days
    either = (max(a1, b1) - min(a0, b0)).days
    return max(shared, 0) / either if either else 0.0
