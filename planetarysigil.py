#!/usr/bin/env python3
"""Planetary square (kamea) sigils.

The seven classical number squares of Agrippa's De occulta philosophia
(Book II, ch. xxii): Saturn 3x3 (constant 15) through the Moon 9x9 (369).
An intent is converted to numbers -- Latin A=1..Z=26, or Hebrew gematria
after transliteration (Aleph=1 ... Tav=400) -- each value is reduced by
stripping decades until it fits the square (200 -> 20 -> 2), and the
numbers are traced cell to cell in order:

  ./planetarysigil.py "it is done" --planet saturn
  ./planetarysigil.py "it is done" --squares 4           # 4x4 = Jupiter
  ./planetarysigil.py "shield me" --planet venus --alphabet hebrew
  ./planetarysigil.py "it is done" --planet mars --spare # Spare-reduced
  ./planetarysigil.py --from-servitor noh --planet mars  # intent from the register
  ./planetarysigil.py --from-servitor noh --all          # all seven squares
  ./planetarysigil.py "it is done" --planet sun --svg s.svg --png s.png
  ./planetarysigil.py --list

Unlike the wheel and Spare methods, the kamea path traces every letter in
order (vowels included), as the tradition traces full names; --spare gives
the modern hybrid that drops vowels and repeats first. The path starts at
an open circle (O) and ends with a short perpendicular stroke; a letter
landing on the cell it just left simply holds, with no extra mark.

Files: SVG is the primary output (vector, crisp at any size); PNG is
rasterized at 12x like the other sigils. Both draw the numbered grid
behind the path unless --bare.
"""

import argparse
import json
import math
import sys
from pathlib import Path

import teletai
import sigil
import servitor

# --------------------------------------------------------------------------
# the seven kameas (Agrippa, De occulta philosophia II, ch. xxii)
# --------------------------------------------------------------------------

SQUARES = {
    "saturn": {
        "order": 3, "grid": ((4, 9, 2), (3, 5, 7), (8, 1, 6)),
        "glyph": "♄", "metal": "lead", "day": "Saturday",
        "virtue": "boundaries, endurance, time, binding",
    },
    "jupiter": {
        "order": 4, "grid": ((4, 14, 15, 1), (9, 7, 6, 12),
                             (5, 11, 10, 8), (16, 2, 3, 13)),
        "glyph": "♃", "metal": "tin", "day": "Thursday",
        "virtue": "growth, prosperity, authority, justice",
    },
    "mars": {
        "order": 5, "grid": ((11, 24, 7, 20, 3), (4, 12, 25, 8, 16),
                             (17, 5, 13, 21, 9), (10, 18, 1, 14, 22),
                             (23, 6, 19, 2, 15)),
        "glyph": "♂", "metal": "iron", "day": "Tuesday",
        "virtue": "courage, force, defense, severing",
    },
    "sun": {
        "order": 6, "grid": ((6, 32, 3, 34, 35, 1), (7, 11, 27, 28, 8, 30),
                             (19, 14, 16, 15, 23, 24), (18, 20, 22, 21, 17, 13),
                             (25, 29, 10, 9, 26, 12), (36, 5, 33, 4, 2, 31)),
        "glyph": "☉", "metal": "gold", "day": "Sunday",
        "virtue": "vitality, success, visibility, sovereignty",
    },
    "venus": {
        "order": 7, "grid": ((22, 47, 16, 41, 10, 35, 4), (5, 23, 48, 17, 42, 11, 29),
                             (30, 6, 24, 49, 18, 36, 12), (13, 31, 7, 25, 43, 19, 37),
                             (38, 14, 32, 1, 26, 44, 20), (21, 39, 8, 33, 2, 27, 45),
                             (46, 15, 40, 9, 34, 3, 28)),
        "glyph": "♀", "metal": "copper", "day": "Friday",
        "virtue": "love, harmony, beauty, attraction",
    },
    "mercury": {
        "order": 8, "grid": ((8, 58, 59, 5, 4, 62, 63, 1), (49, 15, 14, 52, 53, 11, 10, 56),
                             (41, 23, 22, 44, 45, 19, 18, 48), (32, 34, 35, 29, 28, 38, 39, 25),
                             (40, 26, 27, 37, 36, 30, 31, 33), (17, 47, 46, 20, 21, 43, 42, 24),
                             (9, 55, 54, 12, 13, 51, 50, 16), (64, 2, 3, 61, 60, 6, 7, 57)),
        "glyph": "☿", "metal": "quicksilver", "day": "Wednesday",
        "virtue": "communication, learning, trade, divination",
    },
    "moon": {
        "order": 9, "grid": ((37, 78, 29, 70, 21, 62, 13, 54, 5), (6, 38, 79, 30, 71, 22, 63, 14, 46),
                             (47, 7, 39, 80, 31, 72, 23, 55, 15), (16, 48, 8, 40, 81, 32, 64, 24, 56),
                             (57, 17, 49, 9, 41, 73, 33, 65, 25), (26, 58, 18, 50, 1, 42, 74, 34, 66),
                             (67, 27, 59, 10, 51, 2, 43, 75, 35), (36, 68, 19, 60, 11, 52, 3, 44, 76),
                             (77, 28, 69, 20, 61, 12, 53, 4, 45)),
        "glyph": "☽", "metal": "silver", "day": "Monday",
        "virtue": "dreams, intuition, cycles, the home",
    },
}

PLANETS = ("saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon")
ALIASES = {"sol": "sun", "luna": "moon"}
BY_ORDER = {}


def _verify():
    """Check every square is a normal magic square, then index it."""
    for name, sq in SQUARES.items():
        n, g = sq["order"], sq["grid"]
        const = n * (n * n + 1) // 2
        flat = [v for row in g for v in row]
        if sorted(flat) != list(range(1, n * n + 1)):
            raise AssertionError(f"{name}: not a normal square")
        if (any(sum(r) != const for r in g) or any(sum(c) != const for c in zip(*g))
                or sum(g[i][i] for i in range(n)) != const
                or sum(g[i][n - 1 - i] for i in range(n)) != const):
            raise AssertionError(f"{name}: rows/columns/diagonals do not sum to {const}")
        sq["constant"] = const
        sq["max"] = n * n
        sq["pos"] = {v: (r, c) for r, row in enumerate(g) for c, v in enumerate(row)}
        BY_ORDER[n] = name


_verify()


def resolve(spec=None, order=None) -> tuple[str, dict]:
    """A square by planet name (or --squares order). Returns (name, square)."""
    if (spec is None) == (order is None):
        raise ValueError("give one of --planet or --squares")
    if order is not None:
        if order not in BY_ORDER:
            raise ValueError(f"no planetary square of order {order} (3-9)")
        spec = BY_ORDER[order]
    name = str(spec).lower().strip()
    name = ALIASES.get(name, name)
    if name not in SQUARES:
        raise ValueError(f"unknown planet {spec!r} "
                         f"(saturn, jupiter, mars, sun, venus, mercury, moon)")
    return name, SQUARES[name]


# --------------------------------------------------------------------------
# letters -> numbers -> cells
# --------------------------------------------------------------------------

# Hebrew gematria for the letter names used by sigil.to_hebrew()
GEMATRIA = {
    "Aleph": 1, "Beth": 2, "Gimel": 3, "Daleth": 4, "Heh": 5, "Vav": 6,
    "Zayin": 7, "Cheth": 8, "Teth": 9, "Yod": 10, "Kaph": 20, "Lamed": 30,
    "Mem": 40, "Nun": 50, "Samekh": 60, "Ayin": 70, "Peh": 80, "Tzaddi": 90,
    "Qoph": 100, "Resh": 200, "Shin": 300, "Tav": 400,
}


def letter_values(intent: str, alphabet: str = "latin",
                  spare: bool = False) -> tuple[list, list]:
    """The intent as (labels, raw values) on the chosen alphabet.

    latin: A=1..Z=26, every letter in order (or Spare-reduced first).
    hebrew: transliterated to Hebrew (sigil.to_hebrew) and gematria-valued;
    the tradition traces whole names, so --spare does not apply here.
    """
    if alphabet == "latin":
        letters = sigil.reduce_spare(intent) if spare else sigil.letters_of(intent)
        return list(letters), [sigil.NUM[c] for c in letters]
    if alphabet == "hebrew":
        if spare:
            raise ValueError("--spare does not apply to the hebrew alphabet "
                             "(Hebrew carries no written vowels)")
        names = sigil.to_hebrew(intent)
        return names, [GEMATRIA[n] for n in names]
    raise ValueError("alphabet is 'latin' or 'hebrew'")


def reduce_value(v: int, vmax: int) -> int:
    """Strip decades until the value fits the square (200 -> 20 -> 2)."""
    while v > vmax:
        v //= 10
    return v


def _derive(intent: str, planet: str, alphabet: str = "latin",
            spare: bool = False) -> tuple[dict, list, list, list, list]:
    name, square = resolve(planet)
    labels, values = letter_values(intent, alphabet, spare)
    if not values:
        raise ValueError("intent contains no letters")
    numbers = [reduce_value(v, square["max"]) for v in values]
    cells = [square["pos"][v] for v in numbers]
    info = {
        "method": f"kamea-{name}",
        "planet": name, "order": square["order"],
        "constant": square["constant"], "max": square["max"],
        "alphabet": alphabet,
        "letters": labels, "values": values, "numbers": numbers, "cells": cells,
    }
    return square, labels, values, numbers, cells, info


# --------------------------------------------------------------------------
# geometry + rendering (units: 1 cell = CELL units, then scaled by detail)
# --------------------------------------------------------------------------

CELL = 13    # cell side, in canvas units
MARGIN = 2   # outer margin, in canvas units
PATH_W = 0.55    # path stroke, in units (canvas raster width)
GRID_W = 0.35    # grid stroke, in units
SVG_UNIT = 10    # px per unit in the SVG viewBox

INK = sigil.INK          # the path
GRID_INK = (122, 102, 60)  # grid and numbers, dimmer gold
BG = sigil.BG

# 5x7 bitmap digits for the numbered grid
DIGITS = {
    "0": ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00010", "00100", "01000", "11111"),
    "3": ("11111", "00010", "00100", "00010", "00001", "10001", "01110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    "6": ("00110", "01000", "10000", "11110", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00010", "01100"),
}


def _side(square, detail=1) -> int:
    return (MARGIN * 2 + square["order"] * CELL) * detail + 1


def _center(cell, detail=1) -> tuple[float, float]:
    r, c = cell
    return ((MARGIN + (c + 0.5) * CELL) * detail,
            (MARGIN + (r + 0.5) * CELL) * detail)


def _blit_digits(cv, x, y, rows, s):
    """Crisp bitmap: no stroke dilation, direct pixel writes."""
    h, w = len(cv.px), len(cv.px[0])
    for ry, row in enumerate(rows):
        for rx, bit in enumerate(row):
            if bit != "1":
                continue
            for yy in range(s):
                for xx in range(s):
                    yi, xi = y + ry * s + yy, x + rx * s + xx
                    if 0 <= yi < h and 0 <= xi < w:
                        cv.px[yi][xi] = 1


def _grid_canvas(square, detail=1):
    """The numbered square, alone."""
    n = square["order"]
    cv = sigil.Canvas(_side(square, detail), _side(square, detail),
                      thickness=max(1, round(detail * GRID_W)))
    edge = (MARGIN + n * CELL) * detail
    for i in range(n + 1):
        p = (MARGIN + i * CELL) * detail
        cv.line(p, MARGIN * detail, p, edge)
        cv.line(MARGIN * detail, p, edge, p)
    for r in range(n):
        for c in range(n):
            v = square["grid"][r][c]
            text = str(v)
            cx, cy = _center((r, c), detail)
            x0 = int(cx - (len(text) * 6 - 1) * detail / 2)
            y0 = int(cy - 3.5 * detail)
            for i, ch in enumerate(text):
                _blit_digits(cv, x0 + i * 6 * detail, y0, DIGITS[ch], detail)
    return cv


def _end_bar(a, b, half) -> tuple[float, float, float, float] | None:
    """A short bar perpendicular to the final stroke, crossing it at b."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    norm = math.hypot(dx, dy)
    if norm < 1e-9:
        return None
    bx, by = -dy / norm, dx / norm
    return (b[0] - bx * half, b[1] - by * half,
            b[0] + bx * half, b[1] + by * half)


def _path_geometry(square, cells, detail=1) -> dict:
    """Points, start ring and end bar, in canvas units. A letter landing on
    the cell it just left simply holds: no line, no extra mark."""
    pts = [_center(cell, detail) for cell in cells]
    lines = [(a, b) for a, b in zip(pts, pts[1:]) if a != b]
    start = pts[0]
    bar = _end_bar(pts[-2], pts[-1], 2.4 * detail) if len(pts) > 1 and pts[-1] != pts[-2] else None
    return {"pts": pts, "lines": lines,
            "start": start, "bar": bar, "ring_r": 3.0 * detail}


def _path_canvas(square, cells, detail=1):
    """The path alone: lines, open-circle start, perpendicular end stroke."""
    cv = sigil.Canvas(_side(square, detail), _side(square, detail),
                      thickness=max(1, round(detail * PATH_W)))
    geo = _path_geometry(square, cells, detail)
    for a, b in geo["lines"]:
        cv.line(*a, *b)
    cv.circle(*geo["start"], geo["ring_r"])      # start: the open O
    if geo["bar"]:
        cv.line(*geo["bar"])                     # end: the perpendicular stroke
    return cv


def _merge_px(square, cells, detail=1):
    """Full art as a value grid: 0 background, 1 grid, 2 path."""
    g = _grid_canvas(square, detail).px
    p = _path_canvas(square, cells, detail).px
    return [[2 if pv else (1 if gv else 0) for gv, pv in zip(gr, pr)]
            for gr, pr in zip(g, p)]


# --------------------------------------------------------------------------
# public API
# --------------------------------------------------------------------------

def create(intent: str, planet: str, alphabet: str = "latin",
           spare: bool = False, detail: int = 1) -> tuple[sigil.Canvas, dict]:
    """The kamea path alone, as a Canvas (like sigil.create)."""
    square, labels, values, numbers, cells, info = _derive(
        intent, planet, alphabet, spare)
    return _path_canvas(square, cells, detail), info


def grid_png_bytes(intent: str, planet: str, alphabet: str = "latin",
                   spare: bool = False, detail: int = sigil.DETAIL) -> bytes:
    """The full numbered square with the path, as PNG bytes."""
    square, labels, values, numbers, cells, info = _derive(
        intent, planet, alphabet, spare)
    tones = {0: BG, 1: GRID_INK, 2: INK}
    rgb = [[tones[v] for v in row] for row in _merge_px(square, cells, detail)]
    return teletai._png_encode(rgb)


def bare_png_bytes(intent: str, planet: str, alphabet: str = "latin",
                   spare: bool = False, detail: int = sigil.DETAIL) -> bytes:
    """The path alone (no grid), as PNG bytes."""
    cv, _ = create(intent, planet, alphabet, spare, detail)
    return cv.png()


def png(intent: str, planet: str, alphabet: str = "latin", spare: bool = False,
        bare: bool = False, detail: int = sigil.DETAIL) -> bytes:
    if bare:
        return bare_png_bytes(intent, planet, alphabet, spare, detail)
    return grid_png_bytes(intent, planet, alphabet, spare, detail)


def svg(intent: str, planet: str, alphabet: str = "latin", spare: bool = False,
        bare: bool = False) -> str:
    """The sigil as a crisp vector SVG (the primary file output)."""
    square, labels, values, numbers, cells, info = _derive(
        intent, planet, alphabet, spare)
    n = square["order"]
    geo = _path_geometry(square, cells)
    side = (MARGIN * 2 + n * CELL) * SVG_UNIT
    u = SVG_UNIT
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {side} {side}" '
           f'width="{side}px" height="{side}px">']
    if not bare:
        out.append(f'<rect width="{side}" height="{side}" fill="#0a0a0e"/>')
    if not bare:
        for i in range(n + 1):
            p = (MARGIN + i * CELL) * u
            out.append(f'<line x1="{p}" y1="{MARGIN * u}" x2="{p}" '
                       f'y2="{side - MARGIN * u}" stroke="#3f3620" stroke-width="{GRID_W * u}"/>')
            out.append(f'<line x1="{MARGIN * u}" y1="{p}" '
                       f'x2="{side - MARGIN * u}" y2="{p}" stroke="#3f3620" stroke-width="{GRID_W * u}"/>')
        for r in range(n):
            for c in range(n):
                cx, cy = _center((r, c), u)
                out.append(f'<text x="{cx:g}" y="{cy:g}" font-family="Menlo, monospace" '
                           f'font-size="{8 * u}" fill="#8a7748" text-anchor="middle" '
                           f'dominant-baseline="central">{square["grid"][r][c]}</text>')
    if len(geo["pts"]) > 1:
        pts = " ".join(f"{x:g},{y:g}" for x, y in geo["pts"])
        out.append(f'<polyline points="{pts}" fill="none" stroke="#d6b25c" '
                   f'stroke-width="{PATH_W * 1.4 * u}" stroke-linecap="round" '
                   f'stroke-linejoin="round"/>')
    sx, sy = geo["start"]
    out.append(f'<circle cx="{sx:g}" cy="{sy:g}" r="{geo["ring_r"] * SVG_UNIT:g}" '
               f'fill="none" stroke="#d6b25c" stroke-width="{PATH_W * u}"/>')
    if geo["bar"]:
        x0, y0, x1, y1 = geo["bar"]
        out.append(f'<line x1="{x0 * SVG_UNIT:g}" y1="{y0 * SVG_UNIT:g}" '
                   f'x2="{x1 * SVG_UNIT:g}" y2="{y1 * SVG_UNIT:g}" '
                   f'stroke="#d6b25c" stroke-width="{PATH_W * u}" stroke-linecap="round"/>')
    out.append("</svg>")
    return "\n".join(out)


# --------------------------------------------------------------------------
# servitors
# --------------------------------------------------------------------------

def _load_servitor(name: str) -> dict:
    if not servitor.REGISTER.exists():
        raise ValueError(f"no register at {servitor.REGISTER}")
    entries = json.loads(servitor.REGISTER.read_text())
    for e in entries:
        if e.get("name") == name:
            return e
    for e in entries:                       # case-insensitive fallback
        if e.get("name", "").lower() == name.lower():
            return e
    raise ValueError(f"no servitor named {name!r} in {servitor.REGISTER}")


def from_servitor(name: str) -> tuple[str, dict, str]:
    """(intent, entity, default planet) for a registered servitor."""
    entity = _load_servitor(name)
    intent = entity.get("intent")
    if not intent:
        raise ValueError(f"servitor {name!r} has no intent in the register")
    planet = entity.get("baptism", {}).get("hour_ruler", "").lower() or None
    return intent, entity, planet


# --------------------------------------------------------------------------
# output
# --------------------------------------------------------------------------

GRID_RGB = {0: BG, 1: GRID_INK, 2: INK}


def _show_px(px):
    """Two-tone half-block render: dim grid, bright path."""
    tc = teletai.truecolor_enabled()
    out = []
    for y in range(0, len(px) - 1, 2):
        line = []
        for x in range(len(px[0])):
            top, bot = px[y][x], px[y + 1][x]
            val = max(top, bot)
            ch = "█" if top and bot else ("▀" if top else ("▄" if bot else " "))
            if ch != " " and tc and val:
                r, g, b = GRID_RGB[val]
                line.append(f"\033[38;2;{r};{g};{b}m{ch}\033[0m")
            else:
                line.append(ch)
        out.append("".join(line))
    print("\n".join(out))


def _show_table(square, cells):
    """The square as text, visited cells starred."""
    n = square["order"]
    visited = set(cells)
    width = len(str(square["max"]))
    for row in square["grid"]:
        print("   " + "  ".join(f"{'*' if v in visited else ' '}{v:>{width}}"
                                for v in row))
    print()


def show(intent, planet, alphabet="latin", spare=False) -> dict:
    """Terminal report: info, the square as text, then the path."""
    square, labels, values, numbers, cells, info = _derive(
        intent, planet, alphabet, spare)
    sq = SQUARES[info["planet"]]
    print(f"intent  : {intent}")
    print(f"square  : {sq['glyph']} {info['planet']} "
          f"({info['order']}x{info['order']}, constant {info['constant']}, "
          f"range 1-{info['max']})")
    print(f"alphabet: {info['alphabet']}"
          + ("  (spare-reduced)" if spare else ""))
    joiner = " -> " if alphabet == "hebrew" else " "
    print(f"letters : {joiner.join(labels)}")
    raw = "-".join(map(str, values))
    traced = "-".join(map(str, numbers))
    if raw != traced:
        print(f"numeric : {raw}")
        print(f"traced  : {traced}  (decades stripped to fit 1-{info['max']})")
    else:
        print(f"numeric : {raw}")
    print()
    _show_table(square, cells)
    cv, _ = create(intent, info["planet"], alphabet, spare)
    cv.show()
    return info


def _save(path: Path, data, text: bool) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if text:
        path.write_text(data)
    else:
        path.write_bytes(data)
    return path


def save(intent, planet, png_path=None, svg_path=None, alphabet="latin",
         spare=False, bare=False):
    written = []
    if svg_path:
        p = Path(svg_path)
        written.append(_save(p.with_suffix(".svg") if p.suffix != ".svg" else p,
                             svg(intent, planet, alphabet, spare, bare), True))
    if png_path:
        p = Path(png_path)
        written.append(_save(p.with_suffix(".png") if p.suffix != ".png" else p,
                             png(intent, planet, alphabet, spare, bare), False))
    return written


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def _list():
    print("the seven kameas (Agrippa, De occulta philosophia II, ch. xxii)\n")
    print(f"{'planet':<9}{'square':<7}{'range':<7}{'const':<7}{'total':<7}"
          f"{'metal':<12}{'day':<10}for")
    for name in PLANETS:
        sq = SQUARES[name]
        n = sq["order"]
        print(f"{name:<9}{f'{n}x{n}':<7}{f'1-{n*n}':<7}{sq['constant']:<7}"
              f"{sq['constant']*n:<7}{sq['metal']:<12}{sq['day']:<10}{sq['virtue']}")
    print("\n--squares N picks the square by its order: 3=saturn ... 9=moon")


def main(argv=None) -> None:
    p = argparse.ArgumentParser(
        description="sigils on the seven planetary squares (kameas)")
    p.add_argument("intent", nargs="?", help='the statement of intent')
    p.add_argument("--planet", help="saturn | jupiter | mars | sun | venus | mercury | moon")
    p.add_argument("--squares", type=int, choices=range(3, 10), metavar="3-9",
                   help="pick the square by its order (3x3=saturn ... 9x9=moon)")
    p.add_argument("--from-servitor", metavar="NAME",
                   help="take the intent from a registered servitor")
    p.add_argument("--alphabet", default="latin", choices=("latin", "hebrew"),
                   help="latin A=1..Z=26, or Hebrew gematria (default: latin)")
    p.add_argument("--spare", action="store_true",
                   help="drop vowels and repeats first (Spare hybrid; latin only)")
    p.add_argument("--png", metavar="PATH", help="save as PNG")
    p.add_argument("--svg", metavar="PATH", help="save as SVG (primary, crisp)")
    p.add_argument("--bare", action="store_true",
                   help="path only, without the numbered grid")
    p.add_argument("--all", action="store_true",
                   help="generate on all seven squares (files get -planet suffixes)")
    p.add_argument("--list", action="store_true", help="show the seven squares")
    args = p.parse_args(argv)

    try:
        if args.list:
            _list()
            return

        if args.from_servitor:
            intent, entity, default_planet = from_servitor(args.from_servitor)
            source = f"servitor {entity['name']}"
        else:
            if not args.intent:
                p.error("give an intent, or --from-servitor NAME")
            intent, source, default_planet = args.intent, None, None

        if args.all:
            planets = list(PLANETS)
        else:
            if args.planet and args.squares is not None:
                name, _ = resolve(args.planet)
                if BY_ORDER[args.squares] != name:
                    raise ValueError("--planet and --squares disagree")
                planet = name
            elif args.planet:
                planet, _ = resolve(args.planet)[0], None
            elif args.squares is not None:
                planet = BY_ORDER[args.squares]
            elif default_planet in SQUARES:
                planet = default_planet      # the servitor's baptism hour
                print(f"(no planet given: using {source}'s baptism hour, "
                      f"{planet})\n")
            else:
                raise ValueError("give --planet PLANET or --squares N")
            planets = [planet]
            resolve(planet)                  # validate early

        if args.all and not (args.png or args.svg):
            stem = f"sigils/{(args.from_servitor or 'kamea').lower()}"
            args.svg = stem

        for name in planets:
            info = show(intent, name, args.alphabet, args.spare)
            written = []
            if args.all:
                stem = args.svg or args.png
                base = Path(stem)
                suffix = base.suffix or (".svg" if args.svg else ".png")
                out = base.with_name(f"{base.stem}-{name}{suffix}")
                written = save(intent, name,
                               out if suffix == ".png" else None,
                               out if suffix == ".svg" else None,
                               args.alphabet, args.spare, args.bare)
            elif args.png or args.svg:
                written = save(intent, name, args.png, args.svg,
                               args.alphabet, args.spare, args.bare)
            elif args.from_servitor:
                # a servitor sigil wants a file: default to a crisp SVG
                out = Path(f"sigils/{args.from_servitor.lower()}-{name}-kamea.svg")
                written = save(intent, name, None, out,
                               args.alphabet, args.spare, args.bare)
            for w in written:
                print(f"saved: {w}")
            if len(planets) > 1:
                print()
    except ValueError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    import signal
    try:
        main()
    except BrokenPipeError:
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)
