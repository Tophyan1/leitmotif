"""Small SVG charts for notebooks and web pages, without a plotting dependency. Hovering shows the values."""

from collections.abc import Callable
from html import escape

import pandas as pd

SURFACE, GRID, TEXT, MUTED = "#ffffff", "#e2e2df", "#191919", "#666666"
SERIES = ["#257de0", "#f47230", "#00b894"]  # told apart by colour-blind readers too, in this order; no more than 3
OTHER = "#b5b5b1"
RAMP = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
LEFT, RIGHT, TOP, BOTTOM = 44, 16, 34, 30


def heatmap(table: pd.DataFrame, value: str = "{:.0f} plays", width: int = 900) -> str:
    """A cell per value of a rows × hours table, darker for more; `value` formats it for the hover text."""
    if not table.to_numpy().any():
        return nothing_to_show(width)
    left, top, height = 84, 8, 28
    hours = [int(hour) for hour in table.columns]
    size = (width - left - RIGHT) / len(table.columns)
    highest = table.to_numpy().max() or 1
    bottom = top + height * len(table)
    parts = [f'<rect width="{width}" height="{bottom + 62}" fill="{SURFACE}"/>']
    for r, (name, row) in enumerate(table.iterrows()):
        y = top + r * height
        parts.append(svg_text(left - 8, y + height / 2 + 4, str(name), MUTED, "end"))
        for c, (hour, amount) in enumerate(zip(hours, row, strict=True)):
            shade = RAMP[min(int(amount / highest * len(RAMP)), len(RAMP) - 1)] if amount else "#f3f3f1"
            tooltip = f"{name} {hour:02d}:00–{hour + 1:02d}:00\n{value.format(amount)}"
            parts.append(
                f'<rect x="{left + c * size + 1:.1f}" y="{y + 1}" width="{size - 2:.1f}" height="{height - 2}" rx="3" '
                f'fill="{shade}"><title>{escape(tooltip)}</title></rect>'
            )
    for c, hour in enumerate(hours):
        if hour % 3 == 0:
            parts.append(svg_text(left + c * size + 1, bottom + 16, f"{hour:02d}:00", MUTED, "start"))
    parts.append(svg_text(left, bottom + 46, "Less", MUTED, "start"))
    for i, shade in enumerate(RAMP):
        parts.append(f'<rect x="{left + 34 + i * 20}" y="{bottom + 35}" width="18" height="14" rx="3" fill="{shade}"/>')
    most = f"More (darkest: up to {value.format(highest)})"
    parts.append(svg_text(left + 40 + len(RAMP) * 20, bottom + 46, most, MUTED, "start"))
    return svg(parts, width, bottom + 62, "Listening per hour of the day")


def stacked_shares(shares: pd.DataFrame, width: int = 900, height: int = 280) -> str:
    """A column per period, split by share; empty periods stay blank. "Other" is grey."""
    if shares.dropna(how="all").empty:
        return nothing_to_show(width)
    parts, x, y, step = _share_axes(shares, 1.0, width, height)
    colors = _colors(shares)
    filled = shares.dropna(how="all")
    for period, row in zip(filled.index, filled.itertuples(index=False), strict=True):
        below = 0.0
        for name, share in zip(shares.columns, row, strict=True):
            if share > 0:
                tall = max(y(below) - y(below + share) - 2, 0.5)
                parts.append(
                    f'<rect x="{x(period) + 1:.1f}" y="{y(below + share) + 1:.1f}" width="{step - 2:.1f}" '
                    f'height="{tall:.1f}" fill="{colors[name]}">'
                    f"<title>{escape(f'{_period_name(shares, period)}\n{name}: {share:.0%}')}</title></rect>"
                )
            below += share
    return svg(parts, width, height, "Shares per period: " + ", ".join(shares.columns))


def share_lines(shares: pd.DataFrame, width: int = 900, height: int = 280) -> str:
    """A line per column over the periods, broken where a period is empty."""
    if shares.dropna(how="all").empty:
        return nothing_to_show(width)
    highest = shares.max().max()
    top = next(limit for limit in (0.1, 0.25, 0.5, 0.75, 1.0) if highest <= limit)
    parts, x, y, step = _share_axes(shares, top, width, height)
    for name, color in _colors(shares).items():
        line, start = [], True
        for period, share in zip(shares.index, shares[name], strict=True):
            if pd.notna(share):
                line.append(f"{'M' if start else 'L'}{x(period) + step / 2:.1f} {y(share):.1f}")
            start = pd.isna(share)
        parts.append(f'<path d="{"".join(line)}" fill="none" stroke="{color}" stroke-width="2"/>')
        known = shares[name].dropna()
        for period, share in zip(known.index, known, strict=True):
            at = f'cx="{x(period) + step / 2:.1f}" cy="{y(share):.1f}"'
            tooltip = escape(f"{_period_name(shares, period)}\n{name}: {share:.0%}")
            parts.append(
                f'<g><title>{tooltip}</title><circle {at} r="9" fill="transparent"/>'
                f'<circle {at} r="4" fill="{color}" stroke="{SURFACE}" stroke-width="1.5"/></g>'
            )
    return svg(parts, width, height, "Rates per period: " + ", ".join(shares.columns))


def nothing_to_show(width: int) -> str:
    """What the charts are without data, so that a notebook goes on."""
    message = "Not enough listening to show here"
    parts = [f'<rect width="{width}" height="60" fill="{SURFACE}"/>', svg_text(width / 2, 34, message, MUTED, "middle")]
    return svg(parts, width, 60, message)


def svg_text(x: float, y: float, text: str, color: str, anchor: str) -> str:
    return f'<text x="{x:.1f}" y="{y:.1f}" fill="{color}" text-anchor="{anchor}">{escape(text)}</text>' if text else ""


def _share_axes(
    shares: pd.DataFrame, top: float, width: int, height: int
) -> tuple[list[str], Callable[[pd.Timestamp], float], Callable[[float], float], float]:
    """Background, legend and axes; and the functions placing a period (left edge) and a share, and a period's width."""
    step, bottom = (width - LEFT - RIGHT) / len(shares), height - BOTTOM
    position = {period: i for i, period in enumerate(shares.index)}

    def x(period: pd.Timestamp) -> float:
        return LEFT + position[period] * step

    def y(share: float) -> float:
        return bottom - (bottom - TOP) * share / top

    parts = [f'<rect width="{width}" height="{height}" fill="{SURFACE}"/>']
    at: float = LEFT
    for name, color in _colors(shares).items():
        parts.append(f'<rect x="{at}" y="8" width="11" height="11" rx="3" fill="{color}"/>')
        parts.append(svg_text(at + 16, 18, name, TEXT, "start"))
        at += 36 + len(name) * 6.3
    ticks = {0.1: 2, 0.75: 3}.get(top, 5)
    for i in range(ticks + 1):
        share = top * i / ticks
        parts.append(
            f'<line x1="{LEFT}" x2="{width - RIGHT}" y1="{y(share):.1f}" y2="{y(share):.1f}" stroke="{GRID}"/>'
        )
        parts.append(svg_text(LEFT - 8, y(share) + 4, f"{share:.0%}", MUTED, "end"))
    for i, period in enumerate(shares.index):
        if i == 0 or period.year != shares.index[i - 1].year:
            parts.append(svg_text(x(period) + 1, bottom + 19, str(period.year), MUTED, "start"))
    return parts, x, y, step


def _colors(shares: pd.DataFrame) -> dict[str, str]:
    named = [name for name in shares.columns if name != "Other"]
    if len(named) > len(SERIES):
        raise ValueError(f"At most {len(SERIES)} columns besides 'Other', not {len(named)}")
    colors = dict(zip(named, SERIES, strict=False))
    return {name: colors.get(name, OTHER) for name in shares.columns}


def _period_name(shares: pd.DataFrame, period: pd.Timestamp) -> str:
    assert isinstance(shares.index, pd.DatetimeIndex)
    freq = shares.index.freqstr or ""
    if freq.startswith("QS"):
        return f"{period.year}, {period:%b}–{period + pd.DateOffset(months=2):%b}"
    if freq.startswith("YS"):
        return str(period.year)
    return f"{period:%B %Y}" if freq == "MS" else f"From {period:%Y-%m-%d}"


def svg(parts: list[str], width: int, height: int, label: str) -> str:
    """The whole picture; `label` describes it to screen readers."""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" '
        f'aria-label="{escape(label)}" style="width:100%;max-width:{width}px;font:11px system-ui,sans-serif">'
        f"{''.join(parts)}</svg>"
    )
