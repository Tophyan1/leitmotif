"""Obsession timeline: an SVG with one dot per obsession over bands for the eras. Works in notebooks and web pages."""

from html import escape

import pandas as pd

from leitmotif.playlists import Era, music_eras_only

SURFACE, BAND, GRID = "#ffffff", "#f3f3f1", "#e2e2df"
TEXT, MUTED, SERIES = "#191919", "#666666", "#257de0"
LEFT, RIGHT, TOP, BOTTOM = 44, 16, 34, 30
CHAR_WIDTH = 6.3  # a generous average for 11px sans-serif, to tell which labels fit


def obsession_timeline(
    found: pd.DataFrame, eras: list[Era] | None = None, width: int = 1150, height: int = 460, labels: int = 15
) -> str:
    """SVG of `obsessions.obsessions`: when each song peaked (x) and its weighted plays then (y). A line runs
    from the dot, the first day, to the last day of the song's best stretch.

    Up to `labels` of the biggest are named, skipping names that would overlap; hovering shows the details of any
    dot or era band.
    """
    if found.empty:
        raise ValueError("No obsessions to draw")
    found = found.sort_values("burst", ascending=False, kind="stable")
    eras = music_eras_only(eras or [])
    dates = [*found["start"], *found["end"], *(pd.Timestamp(d, tz="UTC") for era in eras for d in (era.start, era.end))]
    first, last = min(dates) - pd.Timedelta(days=14), max(dates) + pd.Timedelta(days=14)
    step = _tick_step(found["burst"].max())
    top = (int(found["burst"].max() // step) + 1) * step
    bottom, right = height - BOTTOM, width - RIGHT

    def x(date: pd.Timestamp) -> float:
        return round(LEFT + (right - LEFT) * ((date - first) / (last - first)), 1)

    def y(burst: float) -> float:
        return round(bottom - (bottom - TOP) * burst / top, 1)

    parts = [f'<rect width="{width}" height="{height}" fill="{SURFACE}"/>']
    for era in eras:
        x0, x1 = x(pd.Timestamp(era.start, tz="UTC")), x(pd.Timestamp(era.end, tz="UTC"))
        parts.append(
            f'<g><title>{escape(era.name)}\n{era.start} to {era.end}</title><rect x="{x0 + 1}" y="{TOP - 20}" '
            f'width="{max(x1 - x0 - 2, 1):.1f}" height="{bottom - TOP + 20}" fill="{BAND}"/>'
        )
        name = next((n for n in (era.name, era.name.split(" · ")[0]) if len(n) * CHAR_WIDTH < x1 - x0 - 6), "")
        parts.append(_text((x0 + x1) / 2, TOP - 7, name, MUTED, "middle") + "</g>")
    for value in range(0, top + 1, step):
        parts.append(f'<line x1="{LEFT}" x2="{right}" y1="{y(value)}" y2="{y(value)}" stroke="{GRID}"/>')
        parts.append(_text(LEFT - 8, y(value) + 4, str(value), MUTED, "end"))
    for year in range(first.year + 1, last.year + 1):
        at = x(pd.Timestamp(year, 1, 1, tz="UTC"))
        parts.append(f'<line x1="{at}" x2="{at}" y1="{bottom}" y2="{bottom + 5}" stroke="{MUTED}"/>')
        parts.append(_text(at, bottom + 19, str(year), MUTED, "middle"))

    rows = list(found.itertuples())
    for row in reversed(rows):  # biggest last, on top
        tooltip = (
            f"{row.name} ({row.artist})\n{row.start:%Y-%m-%d} to {row.end:%Y-%m-%d}\n{row.burst:.0f} weighted plays"
        )
        parts.append(
            f"<g><title>{escape(tooltip)}, {row.streams} streams, {row.share:.0%} of listening</title>"
            f'<circle cx="{x(row.start)}" cy="{y(row.burst)}" r="12" fill="transparent"/>'
            f'<line x1="{x(row.start)}" x2="{x(row.end)}" y1="{y(row.burst)}" y2="{y(row.burst)}" stroke="{SERIES}" '
            f'stroke-width="2" stroke-linecap="round" opacity="0.5"/>'
            f'<circle cx="{x(row.start)}" cy="{y(row.burst)}" r="5" fill="{SERIES}" stroke="{SURFACE}" '
            f'stroke-width="2"/></g>'
        )
    taken = [(x(r.start) - 6, y(r.burst) - 6, max(x(r.start) + 6, x(r.end)), y(r.burst) + 6) for r in rows]
    for row in rows[:labels]:
        text = row.name if len(row.name) <= 28 else row.name[:27].rstrip() + "…"
        size, cy = len(text) * CHAR_WIDTH, y(row.burst)
        for x0, anchor in ((max(x(row.start) + 9, x(row.end) + 5), "start"), (x(row.start) - 9 - size, "end")):
            box = (x0, cy - 7, x0 + size, cy + 7)
            if box[0] >= LEFT and box[2] <= right and not any(_overlap(box, other) for other in taken):
                parts.append(_text(x0 if anchor == "start" else x0 + size, cy + 4, text, TEXT, anchor))
                taken.append(box)
                break
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" '
        f'aria-label="Obsession timeline: weighted plays in each song\'s best stretch" '
        f'style="width:100%;max-width:{width}px;font:11px system-ui,sans-serif">{"".join(parts)}</svg>'
    )


def _tick_step(highest: float) -> int:
    return next((step for step in (1, 2, 5, 10, 20, 50, 100) if highest / step <= 6), 200)


def _text(x: float, y: float, text: str, color: str, anchor: str) -> str:
    return f'<text x="{x:.1f}" y="{y:.1f}" fill="{color}" text-anchor="{anchor}">{escape(text)}</text>' if text else ""


def _overlap(a: tuple[float, ...], b: tuple[float, ...]) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
