"""Writing simple TOML files (the standard library only reads TOML).

Supports what this package stores: top-level tables of scalars and arrays of tables (`[[era]]`). Values can be
str, bool, int, float, dates and lists of scalars.
"""

import datetime as dt
import json
import math
from pathlib import Path
from typing import Any


def dumps(data: dict[str, Any]) -> str:
    """TOML text for `data`: scalars first, then tables (dicts), then arrays of tables (lists of dicts)."""
    scalars = {k: v for k, v in data.items() if not isinstance(v, dict | list) or _is_scalar_list(v)}
    tables = {k: v for k, v in data.items() if isinstance(v, dict)}
    arrays = {k: v for k, v in data.items() if isinstance(v, list) and not _is_scalar_list(v)}
    lines = [f"{key} = {_value(value)}" for key, value in scalars.items()]
    for name, table in tables.items():
        lines += ["", f"[{name}]", *(f"{key} = {_value(value)}" for key, value in table.items())]
    for name, rows in arrays.items():
        for row in rows:
            lines += ["", f"[[{name}]]", *(f"{key} = {_value(value)}" for key, value in row.items())]
    return "\n".join(lines).lstrip("\n") + "\n"


def write(path: Path, data: dict[str, Any], header: str = "") -> None:
    """Write `data` as TOML, with an optional comment header (one `# ` line per line of `header`).

    The file is replaced only once the new one is complete, so a crash can't leave half of it.
    """
    comment = "".join(f"# {line}\n" for line in header.splitlines())
    path.parent.mkdir(parents=True, exist_ok=True)
    text = comment + ("\n" if comment else "") + dumps(data)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    tmp.replace(path)


def _is_scalar_list(value: Any) -> bool:
    return isinstance(value, list) and all(not isinstance(item, dict | list) for item in value)


def _value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if math.isnan(value):
            return "nan"
        return repr(value)
    if isinstance(value, dt.datetime):
        return value.isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, list):
        return "[" + ", ".join(_value(item) for item in value) + "]"
    if value is None:
        raise ValueError("TOML has no null; leave the key out instead")
    return json.dumps(str(value), ensure_ascii=False)
