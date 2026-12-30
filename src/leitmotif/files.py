"""Writing files safely, and saying what is wrong with one that can't be read."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


class UnreadableFile(ValueError):
    """A file you can edit, such as `data/eras.toml`, can't be read; the message says which one, why and what to do."""


@contextmanager
def reading(path: Path) -> Iterator[None]:
    """Around reading `path` and what is in it: raises `UnreadableFile` if that fails, unless the file is missing."""
    try:
        yield
    except PermissionError as error:
        raise UnreadableFile(f"{path.name} can't be opened. Close any program that uses it, then try again") from error
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        why = f"{error} is missing" if isinstance(error, KeyError) else str(error)
        raise UnreadableFile(
            f"{path.name} can't be read: {why}. Correct it in {path.parent}, then try again"
        ) from error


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
