"""Drawn album covers and portraits for the demo's invented artists (see `demo.py`). Nothing here copies real artwork.

Every genre has a few styles and palettes of its own, and now and then borrows one. The same number always gives the
same picture.
"""

from collections.abc import Callable
from math import cos, pi, sin

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

Colours = tuple[str, str, str, str]  # background, two for the shapes, and the lightest or strongest one
Point = tuple[float, float]
Random = np.random.Generator

BIG = 960  # drawn at twice the size, so that edges come out smooth
GRAIN = 5.0  # how strong the paper's texture is
BUSY = 16.0  # from this much contrast behind it on, a title gets a plain label to stand on

PALETTES: dict[str, list[Colours]] = {
    "dream pop": [
        ("#2b2250", "#7b5ea7", "#e59ab5", "#ffe3d3"),
        ("#17405a", "#4f9aa8", "#f2b8a0", "#fdf0d5"),
        ("#4a2545", "#b0578d", "#f2a7a0", "#ffe9c9"),
        ("#dfe7ef", "#9fb7d9", "#c79bc4", "#5b4b8a"),
    ],
    "synthwave": [
        ("#170a33", "#ff3d8b", "#ffb03b", "#35e0e6"),
        ("#0b1740", "#8a3ffc", "#ff6f61", "#ffd166"),
        ("#2a0a3a", "#ff5db1", "#5f6cff", "#ffe66d"),
    ],
    "folk": [
        ("#f0dfbf", "#7a8b52", "#35523f", "#c8643b"),
        ("#e9c9a0", "#a65a3a", "#4b3a32", "#f7efdc"),
        ("#cfdcd2", "#5f8575", "#24443f", "#e0a63a"),
        ("#f3e3d0", "#8d6a8f", "#3f3a5a", "#d98a5f"),
    ],
    "indie rock": [
        ("#f4ead6", "#e4572e", "#29335c", "#f3a712"),
        ("#1d5c63", "#edc55b", "#f2eee3", "#e2583e"),
        ("#f6c8b6", "#1f4e79", "#d1344b", "#fdf6e3"),
        ("#2d2a32", "#dd614a", "#f4d35e", "#eef0eb"),
    ],
    "house": [
        ("#0f4c5c", "#fb8b24", "#e36414", "#f6e7cb"),
        ("#f7f3e9", "#2454e6", "#ff5e5b", "#111827"),
        ("#3d1152", "#19c6a6", "#f9c80e", "#fbf7ff"),
        ("#ffcf56", "#e84855", "#2b3a8c", "#fffaf0"),
    ],
    "jazz": [
        ("#12355b", "#d7263d", "#f4c95d", "#f5efe0"),
        ("#e9dcc3", "#1b1b1e", "#c8553d", "#2f6690"),
        ("#20403a", "#e0a030", "#d9622b", "#f3ecd8"),
        ("#b5382a", "#1c2541", "#f2c14e", "#f8f1e5"),
    ],
}


def cover(number: int, genre: str, title: str) -> Image.Image:
    """The cover of an album, 480 pixels wide."""
    random = np.random.default_rng([number, 1])
    style = genre if random.random() < 0.85 else _pick(random, list(STYLES))
    colours = _pick(random, PALETTES[genre])
    image = Image.new("RGB", (BIG, BIG), colours[0])
    _pick(random, STYLES[style])(image, random, colours)
    if random.random() < 0.55:
        _title(image, random, colours, title)
    return _finished(image, random)


def portrait(number: int, genre: str) -> Image.Image:
    """An artist's picture: a simple figure, or two or three of them for a band."""
    random = np.random.default_rng([number, 2])
    colours = _pick(random, PALETTES[genre])
    image = Image.new("RGB", (BIG, BIG), colours[0])
    draw = ImageDraw.Draw(image)
    x, y, size = random.uniform(0.3, 0.7) * BIG, random.uniform(0.3, 0.45) * BIG, random.uniform(0.32, 0.42) * BIG
    draw.circle((x, y), size, fill=_mixed(colours[0], colours[1], 0.45))
    people = int(random.choice([1, 2, 3], p=[0.55, 0.25, 0.2]))
    places = {1: [0.5], 2: [0.33, 0.68], 3: [0.2, 0.8, 0.5]}[people]
    for n, place in enumerate(places):
        _figure(draw, random, colours, place * BIG, {1: 1.0, 2: 0.78, 3: 0.66}[people], n)
    return _finished(image, random)


def _pick[T](random: Random, options: list[T]) -> T:
    return options[int(random.integers(len(options)))]


def _mixed(one: str, other: str, share: float) -> str:
    """A colour between two, with this `share` of the `other`."""
    parts = [round(int(one[i : i + 2], 16) * (1 - share) + int(other[i : i + 2], 16) * share) for i in (1, 3, 5)]
    return "#" + "".join(f"{part:02x}" for part in parts)


def _light(colour: str) -> float:
    return sum(int(colour[i : i + 2], 16) * part for i, part in ((1, 0.3), (3, 0.59), (5, 0.11)))


def _fade(image: Image.Image, top: str, bottom: str, until: float = 1.0) -> None:
    draw = ImageDraw.Draw(image)
    end = int(BIG * until)
    for y in range(end):
        draw.line((0, y, BIG, y), fill=_mixed(top, bottom, y / end))


def _finished(image: Image.Image, random: Random) -> Image.Image:
    small = image.resize((BIG // 2, BIG // 2), Image.Resampling.LANCZOS)
    grain = random.normal(0, GRAIN, (BIG // 2, BIG // 2, 1))
    return Image.fromarray(np.clip(np.asarray(small) + grain, 0, 255).astype(np.uint8))


def _title(image: Image.Image, random: Random, colours: Colours, title: str) -> None:
    draw = ImageDraw.Draw(image)
    text = title.upper() if random.random() < 0.5 else title.lower()
    font = ImageFont.load_default(int(random.integers(52, 84)))
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    x = 56 if random.random() < 0.6 else BIG - 56 - (right - left)
    y = 48 if random.random() < 0.5 else BIG - 70 - (bottom - top)
    behind = np.asarray(image.crop((int(x), int(y + top), int(x + right - left), int(y + bottom))), dtype=float)
    under = "#{:02x}{:02x}{:02x}".format(*behind.mean(axis=(0, 1)).astype(int))
    if behind.std(axis=(0, 1)).max() > BUSY:
        under = colours[0]
        draw.rectangle((x - 24, y + top - 20, x + right - left + 24, y + bottom + 20), fill=under)
    draw.text(
        (x, y),
        text,
        font=font,
        fill=max([*colours, "#ffffff", "#1a1a1a"], key=lambda one: abs(_light(one) - _light(under))),
    )


def _wave(random: Random, height: float, swing: float) -> list[Point]:
    """A hilly line from left to right, closed below the picture."""
    waves = [(random.uniform(0.6, 1.4) * n, random.uniform(0, 2 * pi), swing / n) for n in (1, 2, 3)]
    line = [
        (x, height + sum(size * sin(x / BIG * 2 * pi * often + at) for often, at, size in waves))
        for x in range(0, BIG + 1, 8)
    ]
    return [*line, (BIG, BIG), (0, BIG)]


# Dream pop
def _orbs(image: Image.Image, random: Random, colours: Colours) -> None:
    _fade(image, colours[0], colours[1])
    for n in range(5):
        layer = Image.new("L", image.size, 0)
        size = random.uniform(0.12, 0.34) * BIG
        ImageDraw.Draw(layer).circle((random.uniform(0.1, 0.9) * BIG, random.uniform(0.1, 0.9) * BIG), size, fill=215)
        layer = layer.filter(ImageFilter.GaussianBlur(_pick(random, [3, 30, 70])))
        image.paste(Image.new("RGB", image.size, colours[1 + n % 3]), mask=layer)


def _moon_over_water(image: Image.Image, random: Random, colours: Colours) -> None:
    _fade(image, colours[0], colours[2], 0.62)
    draw = ImageDraw.Draw(image)
    x, size = random.uniform(0.3, 0.7) * BIG, random.uniform(0.11, 0.2) * BIG
    draw.circle((x, 0.34 * BIG), size, fill=colours[3])
    draw.rectangle((0, 0.6 * BIG, BIG, BIG), fill=_mixed(colours[0], colours[1], 0.5))
    for n in range(13):
        y, wide = (0.63 + n * 0.028) * BIG, size * random.uniform(0.35, 1.3) * (1 - n / 20)
        draw.rounded_rectangle((x - wide, y, x + wide, y + 11), 6, fill=_mixed(colours[3], colours[1], n / 16))


def _veils(image: Image.Image, random: Random, colours: Colours) -> None:
    _fade(image, colours[3], colours[2])
    draw = ImageDraw.Draw(image)
    for n in range(7):
        share = n / 6
        colour = (
            _mixed(colours[2], colours[1], share * 2) if share < 0.5 else _mixed(colours[1], colours[0], share * 2 - 1)
        )
        draw.polygon(_wave(random, (0.3 + n * 0.1) * BIG, 70), fill=colour)


# Synthwave
def _sun_over_grid(image: Image.Image, random: Random, colours: Colours) -> None:
    horizon = random.uniform(0.56, 0.68) * BIG
    _fade(image, colours[0], _mixed(colours[0], colours[1], 0.6), horizon / BIG)
    draw = ImageDraw.Draw(image)
    size = random.uniform(0.24, 0.32) * BIG
    top = horizon - size * 1.5
    for y in range(int(top), int(horizon)):
        half = max(0.0, size**2 - (y - top - size) ** 2) ** 0.5
        down = (y - top) / (horizon - top)
        if down > 0.4 and (y - top) % 46 < 46 * (down - 0.3) * 0.7:
            continue
        draw.line((BIG / 2 - half, y, BIG / 2 + half, y), fill=_mixed(colours[2], colours[1], down))
    draw.rectangle((0, horizon, BIG, BIG), fill=_mixed(colours[0], "#000000", 0.25))
    for n in range(-14, 15):
        draw.line((BIG / 2 + n * 42, horizon, BIG / 2 + n * 210, BIG), fill=colours[3], width=4)
    for n in range(9):
        line = horizon + (BIG - horizon) * (n / 8) ** 2
        draw.line((0, line, BIG, line), fill=colours[3], width=4)


def _city(image: Image.Image, random: Random, colours: Colours) -> None:
    _fade(image, colours[0], colours[1])
    draw = ImageDraw.Draw(image)
    for _ in range(60):
        draw.circle((random.uniform(0, BIG), random.uniform(0, 0.5) * BIG), random.uniform(1.5, 4), fill=colours[3])
    draw.circle((random.uniform(0.2, 0.8) * BIG, 0.3 * BIG), 0.13 * BIG, fill=colours[2])
    for depth, lowest in ((0.55, 0.45), (0.15, 0.62)):
        x = -20.0
        while x < BIG:
            wide, top = random.uniform(70, 150), random.uniform(lowest, lowest + 0.24) * BIG
            draw.rectangle((x, top, x + wide, BIG), fill=_mixed(_mixed(colours[0], "#000000", 0.35), colours[1], depth))
            if depth < 0.5:
                for at_x in range(int(x) + 16, int(x + wide) - 20, 30):
                    for at_y in range(int(top) + 22, BIG, 44):
                        if random.random() < 0.45:
                            draw.rectangle(
                                (at_x, at_y, at_x + 13, at_y + 20), fill=colours[2 + int(random.integers(2))]
                            )
            x += wide + random.uniform(-8, 14)


def _neon(image: Image.Image, random: Random, colours: Colours) -> None:
    corners = _pick(random, [3, 4, 6])
    turn = random.uniform(0, 2 * pi)
    sharp = Image.new("RGB", image.size, colours[0])
    draw = ImageDraw.Draw(sharp)
    for n in range(6):
        size, tilt = (0.46 - n * 0.07) * BIG, turn + n * 0.14
        points = [
            (BIG / 2 + size * cos(tilt + i * 2 * pi / corners), BIG / 2 + size * sin(tilt + i * 2 * pi / corners))
            for i in range(corners)
        ]
        draw.line([*points, points[0], points[1]], fill=colours[1 + n % 3], width=14, joint="curve")
    glow = np.asarray(sharp.filter(ImageFilter.GaussianBlur(26)), dtype=float)
    base = np.asarray(Image.new("RGB", (1, 1), colours[0]), dtype=float)
    image.paste(Image.fromarray(np.clip(np.asarray(sharp) + (glow - base) * 1.3, 0, 255).astype(np.uint8)))


# Folk
def _hills(image: Image.Image, random: Random, colours: Colours) -> None:
    draw = ImageDraw.Draw(image)
    draw.circle(
        (random.uniform(0.25, 0.75) * BIG, random.uniform(0.22, 0.36) * BIG),
        random.uniform(0.09, 0.16) * BIG,
        fill=colours[3],
    )
    for n in range(4):
        line = _wave(random, (0.5 + n * 0.13) * BIG, 60)
        colour = _mixed(colours[1], colours[2], n / 3)
        draw.polygon(line, fill=colour)
        for _ in range(4 + 3 * n):
            x, y = line[int(random.integers(4, BIG // 8 - 4))]
            tall = (34 + 22 * n) * random.uniform(0.8, 1.3)
            draw.polygon([(x - tall * 0.3, y + 8), (x + tall * 0.3, y + 8), (x, y - tall)], fill=colour)


def _leaves(image: Image.Image, random: Random, colours: Colours) -> None:
    draw = ImageDraw.Draw(image)
    for stem in range(3):
        foot, lean = (0.25 + stem * 0.25) * BIG, random.uniform(-0.16, 0.16) * BIG
        tall = random.uniform(0.6, 0.85) * BIG
        colour = colours[1 + int(random.integers(3))]
        points = [(foot + lean * (i / 20) ** 2, BIG - tall * i / 20) for i in range(21)]
        draw.line([(x, y) for x, y in points], fill=colour, width=10, joint="curve")
        for i in range(4, 21, 2):
            x, y = points[i]
            size = (1.2 - i / 24) * 0.17 * BIG
            for side in (-1, 1):
                angle = -pi / 2 + side * 0.95
                tip = (x + size * cos(angle), y + size * sin(angle))
                across = (size * 0.2 * sin(angle), -size * 0.2 * cos(angle))
                middle = ((x + tip[0]) / 2, (y + tip[1]) / 2)
                draw.polygon(
                    [
                        (x, y),
                        (middle[0] + across[0], middle[1] + across[1]),
                        tip,
                        (middle[0] - across[0], middle[1] - across[1]),
                    ],
                    fill=colour,
                )


def _house_on_a_hill(image: Image.Image, random: Random, colours: Colours) -> None:
    _fade(image, colours[0], _mixed(colours[0], colours[3], 0.5))
    draw = ImageDraw.Draw(image)
    for n in range(5):
        draw.arc(
            (BIG * 0.1 - n * 50, BIG * 0.12 - n * 50, BIG * 0.9 + n * 50, BIG * 0.92 + n * 50),
            180,
            360,
            fill=_mixed(colours[0], colours[1], 0.35),
            width=8,
        )
    x, y = random.uniform(0.3, 0.6) * BIG, 0.62 * BIG
    draw.rectangle((x, y - 150, x + 190, y + 60), fill=colours[3])
    draw.polygon([(x - 34, y - 146), (x + 224, y - 146), (x + 95, y - 270)], fill=colours[2])
    draw.rectangle((x + 30, y - 100, x + 82, y - 48), fill=colours[0])
    draw.rectangle((x + 112, y - 90, x + 162, y + 60), fill=colours[1])
    hill = [(at, y + 40 + 0.0006 * (at - x - 95) ** 2) for at in range(0, BIG + 1, 16)]
    draw.polygon([*hill, (BIG, BIG), (0, BIG)], fill=colours[1])
    draw.polygon(_wave(random, 0.88 * BIG, 26), fill=colours[2])


# Indie rock
def _cutouts(image: Image.Image, random: Random, colours: Colours) -> None:
    draw = ImageDraw.Draw(image)
    for n in range(8):
        x, y, size = random.uniform(0.1, 0.9) * BIG, random.uniform(0.1, 0.9) * BIG, random.uniform(0.14, 0.34) * BIG
        corners = int(random.integers(4, 8))
        points = [
            (
                x + size * random.uniform(0.6, 1.1) * cos(i * 2 * pi / corners),
                y + size * random.uniform(0.6, 1.1) * sin(i * 2 * pi / corners),
            )
            for i in range(corners)
        ]
        draw.polygon([(a + 12, b + 14) for a, b in points], fill=_mixed(colours[0], "#000000", 0.3))
        draw.polygon(points, fill=colours[1 + n % 3])


def _rays(image: Image.Image, random: Random, colours: Colours) -> None:
    draw = ImageDraw.Draw(image)
    x, y = random.uniform(0.2, 0.8) * BIG, random.uniform(0.45, 0.85) * BIG
    parts = int(random.integers(9, 15)) * 2
    for n in range(parts):
        one, other = (2 * pi * (n + side) / parts for side in (0, 1))
        draw.polygon(
            [
                (x, y),
                (x + 2 * BIG * cos(one), y + 2 * BIG * sin(one)),
                (x + 2 * BIG * cos(other), y + 2 * BIG * sin(other)),
            ],
            fill=colours[n % 2],
        )
    size = random.uniform(0.16, 0.24) * BIG
    draw.circle((x, y), size, fill=colours[2])
    draw.circle((x, y), size * 0.62, fill=colours[3])


def _umbrella_dots(image: Image.Image, random: Random, colours: Colours) -> None:
    draw = ImageDraw.Draw(image)
    many = int(random.integers(3, 6))
    step = BIG / many
    for row in range(many):
        for column in range(many):
            x, y, turn = (column + 0.5) * step, (row + 0.5) * step, int(random.integers(4)) * 90
            box = (x - step * 0.42, y - step * 0.42, x + step * 0.42, y + step * 0.42)
            one, other = random.permutation(3)[:2]
            draw.pieslice(box, turn, turn + 180, fill=colours[1 + one])
            draw.pieslice(box, turn + 180, turn + 360, fill=colours[1 + other])


# House
def _rings(image: Image.Image, random: Random, colours: Colours) -> None:
    draw = ImageDraw.Draw(image)
    centre = (_pick(random, [0.0, 0.5, 1.0]) * BIG, _pick(random, [0.5, 1.0]) * BIG)
    many = int(random.integers(7, 12))
    for n in range(many):
        draw.circle(centre, 1.05 * BIG * (1 - n / many), fill=colours[(n % 3) + 1] if n % 2 else colours[0])


def _stripes(image: Image.Image, random: Random, colours: Colours) -> None:
    draw = ImageDraw.Draw(image)
    lean, x = random.uniform(-0.7, 0.7) * BIG, -BIG
    while x < 2 * BIG:
        wide = _pick(random, [24, 48, 96, 130])
        draw.polygon(
            [(x, 0), (x + wide, 0), (x + wide + lean, BIG), (x + lean, BIG)], fill=colours[int(random.integers(1, 4))]
        )
        x += wide + _pick(random, [20, 40, 90])
    draw.circle((BIG / 2, BIG / 2), 0.26 * BIG, fill=colours[0])


def _tiles(image: Image.Image, random: Random, colours: Colours) -> None:
    draw = ImageDraw.Draw(image)
    step = BIG // _pick(random, [4, 5, 6])
    for x in range(0, BIG, step):
        for y in range(0, BIG, step):
            back, front = (colours[int(i)] for i in random.permutation(4)[:2])
            draw.rectangle((x, y, x + step, y + step), fill=back)
            left, top = x - step * int(random.integers(2)), y - step * int(random.integers(2))
            quarter = Image.new("L", (step, step), 0)
            ImageDraw.Draw(quarter).ellipse((left - x, top - y, left - x + 2 * step, top - y + 2 * step), fill=255)
            image.paste(Image.new("RGB", (step, step), front), (x, y), quarter)


# Jazz
def _keys(image: Image.Image, random: Random, colours: Colours) -> None:
    draw = ImageDraw.Draw(image)
    many = int(random.integers(7, 11))
    wide = BIG / many
    for n in range(many):
        top = random.uniform(0.2, 0.62) * BIG
        draw.rectangle(
            (n * wide + 5, top, (n + 1) * wide - 5, BIG),
            fill=colours[3] if random.random() < 0.7 else colours[1 + int(random.integers(2))],
        )
        if n % 7 not in (0, 3):
            draw.rectangle(
                (n * wide - wide * 0.28, top * 0.8, n * wide + wide * 0.28, 0.78 * BIG),
                fill=_mixed(colours[0], "#000000", 0.45),
            )
    draw.circle((random.uniform(0.2, 0.8) * BIG, 0.16 * BIG), 0.08 * BIG, fill=colours[2])


def _blocks(image: Image.Image, random: Random, colours: Colours) -> None:
    draw = ImageDraw.Draw(image)
    across, down = random.uniform(0.3, 0.7) * BIG, random.uniform(0.35, 0.65) * BIG
    draw.rectangle((0, 0, across, down), fill=colours[1])
    draw.rectangle((across, down, BIG, BIG), fill=colours[2])
    draw.circle((across, down), random.uniform(0.18, 0.28) * BIG, fill=colours[3])
    for n in range(int(random.integers(4, 8))):
        draw.rectangle((across + 40 + n * 44, 60, across + 58 + n * 44, down - 60), fill=colours[3])


def _swing(image: Image.Image, random: Random, colours: Colours) -> None:
    draw = ImageDraw.Draw(image)
    at, often, size = random.uniform(0, 2 * pi), random.uniform(0.7, 1.6), random.uniform(0.1, 0.2) * BIG
    for n in range(15):
        line = [
            (x, (0.08 + n * 0.06) * BIG + size * sin(x / BIG * 2 * pi * often + at + n * 0.22))
            for x in range(-20, BIG + 21, 10)
        ]
        draw.line(line, fill=colours[1 + n % 3], width=24, joint="curve")


Style = Callable[[Image.Image, Random, Colours], None]
STYLES: dict[str, list[Style]] = {
    "dream pop": [_orbs, _moon_over_water, _veils],
    "synthwave": [_sun_over_grid, _city, _neon],
    "folk": [_hills, _leaves, _house_on_a_hill],
    "indie rock": [_cutouts, _rays, _umbrella_dots],
    "house": [_rings, _stripes, _tiles],
    "jazz": [_keys, _blocks, _swing],
}


def _figure(draw: ImageDraw.ImageDraw, random: Random, colours: Colours, x: float, size: float, n: int) -> None:
    """A head and shoulders in flat colours, standing on the lower edge."""
    unit = size * BIG / 10
    by_light = sorted(colours[1:], key=_light)
    skin = _mixed(by_light[2], _pick(random, ["#f2c9a5", "#c98f62", "#8a5a3c", "#e8b08a"]), 0.75)
    hair, shirt = _mixed(by_light[0], "#15101c", 0.55), colours[1 + n % 3]
    y = BIG - 5.6 * unit
    style = int(random.integers(4))
    if style == 1:  # long
        draw.rounded_rectangle((x - 2.1 * unit, y - 1.6 * unit, x + 2.1 * unit, y + 2.9 * unit), 2 * unit, fill=hair)
    if style == 2:  # curly
        for i in range(11):
            angle = pi + i * pi / 10
            draw.circle((x + 1.7 * unit * cos(angle), y - 0.3 * unit + 1.8 * unit * sin(angle)), 0.85 * unit, fill=hair)
    draw.rounded_rectangle((x - 3.1 * unit, y + 2.7 * unit, x + 3.1 * unit, BIG + 3 * unit), 2 * unit, fill=shirt)
    draw.rounded_rectangle(
        (x - 0.75 * unit, y + 0.8 * unit, x + 0.75 * unit, y + 3.4 * unit),
        0.7 * unit,
        fill=_mixed(skin, "#000000", 0.14),
    )
    draw.ellipse((x - 1.6 * unit, y - 2.0 * unit, x + 1.6 * unit, y + 2.1 * unit), fill=skin)
    if style == 3:  # a hat
        draw.rounded_rectangle((x - 1.5 * unit, y - 3.1 * unit, x + 1.5 * unit, y - 1.1 * unit), 0.5 * unit, fill=hair)
        draw.rounded_rectangle(
            (x - 2.6 * unit, y - 1.45 * unit, x + 2.6 * unit, y - 0.95 * unit), 0.25 * unit, fill=hair
        )
    else:
        draw.chord((x - 1.75 * unit, y - 2.3 * unit, x + 1.75 * unit, y + 1.3 * unit), 180 + 8, 360 + 8, fill=hair)
    if random.random() < 0.45:
        for side in (-1, 1):
            draw.circle((x + side * 0.68 * unit, y + 0.15 * unit), 0.52 * unit, fill=_mixed(hair, "#000000", 0.3))
        draw.line((x - 0.3 * unit, y + 0.1 * unit, x + 0.3 * unit, y + 0.1 * unit), fill=hair, width=int(0.16 * unit))
    else:
        for side in (-1, 1):
            draw.circle((x + side * 0.62 * unit, y + 0.15 * unit), 0.15 * unit, fill=hair)
    draw.arc(
        (x - 0.55 * unit, y + 0.5 * unit, x + 0.55 * unit, y + 1.3 * unit),
        25,
        155,
        fill=_mixed(skin, "#5a1a1a", 0.65),
        width=int(0.16 * unit),
    )
