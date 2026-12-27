"""Writing files safely."""

from pathlib import Path


def write_text(path: Path, text: str) -> None:
    """Write `text` to `path`, making its folder if needed. The file is replaced only once the new one is complete, so
    a crash can't leave half of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    tmp.replace(path)
