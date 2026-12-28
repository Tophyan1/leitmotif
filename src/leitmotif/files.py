"""Writing files safely."""

from pathlib import Path


def write_text(path: Path, text: str) -> None:
    """Write `text` to `path`, making its folder if needed. The file is replaced only once the new one is complete, so
    a crash can't leave half of it."""
    write_bytes(path, text.encode("utf-8"))


def write_bytes(path: Path, content: bytes) -> None:
    """Like `write_text`, for a file that isn't text."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(content)
    tmp.replace(path)
