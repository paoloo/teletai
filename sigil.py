#!/usr/bin/env python3
"""Chaos-magic sigil creation.

Importable (`import sigil; sigil.create("wealth", "wheel")`) or runnable:

  ./sigil.py --type wheel "it is done"        circle split in 26 letters,
                                              path through the letter-points
  ./sigil.py --type spare "there is money"    Spare: strip vowels + repeats,
                                              monogram the remaining letters
  ./sigil.py --type hebrew "IAO"              Golden Dawn Rose Cross: letters
                                              mapped to Hebrew, traced on the
                                              22-petal rose
  ./sigil.py --type wheel "..." --png out.png save the sigil as PNG too

Every sigil also prints its NUMERIC form: A=1..Z=26, dash-separated, which is
itself a valid sigil seed (the numbers are the letters' angles on the wheel).

Methods, per the literature:
- Spare (Austin Osman Spare, "Zos Kia", ~1913; popularized by chaos magic):
  write the desire, delete vowels, delete repeated letters, merge what remains
  into one glyph. Here the merge is a monogram of bitmap letters.
- Wheel / numeric: each letter is a point on a circle split in 26 arcs
  (A=1 at top, clockwise); the sigil is the line that visits the letters of
  the statement in order. The classic "numbers on a circle" construction.
- Hebrew Rose Cross (Golden Dawn): letters are transliterated to Hebrew and
  plotted on a rose of 22 petals in three rings after the Sepher Yetzirah -
  3 mothers (inner), 7 doubles (middle), 12 simples/zodiac (outer) - and
  connected in order. A repeated letter is marked with a hollow point.
"""

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import teletai

ALPHA = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
NUM = {c: i + 1 for i, c in enumerate(ALPHA)}

VOWELS = set("AEIOU")

# Latin -> Hebrew (standard Golden-Dawn style transliteration; multi-letter
# digraphs first). Matres lectionis carry the vowels: E->Heh, I/J->Yod,
# O->Ayin, U/V/W->Vav.
DIGRAPHS = {"SH": "Shin", "CH": "Cheth", "TH": "Tav", "PH": "Peh",
            "TS": "Tzaddi", "TZ": "Tzaddi"}
LATIN_TO_HEBREW = {
    "A": "Aleph", "B": "Beth", "C": "Kaph", "D": "Daleth", "E": "Heh",
    "F": "Peh", "G": "Gimel", "H": "Heh", "I": "Yod", "J": "Yod",
    "K": "Kaph", "L": "Lamed", "M": "Mem", "N": "Nun", "O": "Ayin",
    "P": "Peh", "Q": "Qoph", "R": "Resh", "S": "Samekh", "T": "Tav",
    "U": "Vav", "V": "Vav", "W": "Vav", "X": "Samekh", "Y": "Yod",
    "Z": "Zayin",
}

# Rose Cross rings, per Sepher Yetzirah:
#   mothers (3, elements, inner ring): Aleph-Air, Mem-Water, Shin-Fire
#   doubles (7, planets, middle ring)
#   simples (12, zodiac, outer ring, Heh=Aries starting at 9 o'clock)
ROSE_INNER = ("Aleph", "Mem", "Shin")
ROSE_MIDDLE = ("Beth", "Gimel", "Daleth", "Kaph", "Peh", "Resh", "Tav")
ROSE_OUTER = ("Heh", "Vav", "Zayin", "Cheth", "Teth", "Yod",
              "Lamed", "Nun", "Samekh", "Ayin", "Tzaddi", "Qoph")

# 5x7 bitmap font for the Spare monogram
FONT = {
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01111", "10000", "10000", "10000", "10000", "10000", "01111"),
    "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01110"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("11111", "00100", "00100", "00100", "00100", "00100", "11111"),
    "J": ("00111", "00010", "00010", "00010", "00010", "10010", "01100"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10001", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "Q": ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
    "X": ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
}

INK = (214, 178, 92)     # warm gold
BG = (10, 10, 14)
DETAIL = 12              # PNG export rasterizes geometry at 12x resolution


# --------------------------------------------------------------------------
# text reduction
# --------------------------------------------------------------------------

def letters_of(intent: str) -> str:
    return [c for c in intent.upper() if c.isalpha() and c in NUM]


def reduce_spare(intent: str) -> str:
    """Spare reduction: drop vowels, then repeated letters."""
    out = []
    for c in letters_of(intent):
        if c in VOWELS or c in out:
            continue
        out.append(c)
    return "".join(out)


def numeric_form(intent: str) -> str:
    return "-".join(str(NUM[c]) for c in letters_of(intent))


def to_hebrew(intent: str) -> list[str]:
    """Greedy transliteration to Hebrew letter names."""
    text = "".join(letters_of(intent))
    out, i = [], 0
    while i < len(text):
        if text[i:i + 2] in DIGRAPHS:
            out.append(DIGRAPHS[text[i:i + 2]])
            i += 2
        else:
            out.append(LATIN_TO_HEBREW[text[i]])
            i += 1
    return out


# --------------------------------------------------------------------------
# tiny raster canvas + terminal/PNG output
# --------------------------------------------------------------------------

class Canvas:
    def __init__(self, w, h, thickness=1):
        self.w, self.h = w, h
        self.t = max(1, round(thickness))
        self.px = [[0] * w for _ in range(h)]

    def _plot(self, x, y):
        xi, yi = int(round(x)), int(round(y))
        if self.t <= 1:
            if 0 <= xi < self.w and 0 <= yi < self.h:
                self.px[yi][xi] = 1
            return
        r = self.t / 2
        for yy in range(int(yi - r), int(yi + r) + 1):
            for xx in range(int(xi - r), int(xi + r) + 1):
                if (xx - xi) ** 2 + (yy - yi) ** 2 <= r * r + 0.5 and \
                        0 <= xx < self.w and 0 <= yy < self.h:
                    self.px[yy][xx] = 1

    def line(self, x0, y0, x1, y1):
        x0, y0, x1, y1 = int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1))
        dx, dy = abs(x1 - x0), abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx - dy
        while True:
            self._plot(x0, y0)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x0 += sx
            if e2 < dx:
                err += dx
                y0 += sy

    def circle(self, cx, cy, r, fill=False):
        if r <= 0:
            self._plot(cx, cy)
            return
        if fill:
            for yi in range(int(cy - r), int(cy + r) + 1):
                for xi in range(int(cx - r), int(cx + r) + 1):
                    if (xi - cx) ** 2 + (yi - cy) ** 2 <= r * r:
                        self._plot(xi, yi)
            return
        steps = max(24, int(8 * r))
        pts = [(cx + r * math.cos(2 * math.pi * i / steps),
                cy + r * math.sin(2 * math.pi * i / steps)) for i in range(steps)]
        for p, q in zip(pts, pts[1:] + pts[:1]):
            self.line(*p, *q)

    def dot(self, x, y, r=1):
        self.circle(x, y, r, fill=True)

    def _rgb(self):
        return [[INK if on else BG for on in row] for row in self.px]

    def png(self, scale: int = 1) -> bytes:
        if scale > 1:
            rgb = [[INK if on else BG for on in row] for row in self.px]
            big = []
            for row in rgb:
                wide = [px for px in row for _ in range(scale)]
                big.extend([wide] * scale)
            return teletai._png_encode(big)
        return teletai._png_encode(self._rgb())

    def show(self):
        """Half-block render: 2 pixel rows per terminal line."""
        tc = teletai.truecolor_enabled()
        out = []
        for y in range(0, self.h - 1, 2):
            line = []
            for x in range(self.w):
                top, bot = self.px[y][x], self.px[y + 1][x]
                ch = "█" if top and bot else ("▀" if top else ("▄" if bot else " "))
                if ch != " " and tc:
                    line.append(f"\033[38;2;{INK[0]};{INK[1]};{INK[2]}m{ch}\033[0m")
                else:
                    line.append(ch)
            out.append("".join(line))
        print("\n".join(out))


def polar(cx, cy, r, deg):
    a = math.radians(deg)
    return cx + r * math.cos(a), cy - r * math.sin(a)  # y up


def _closing_bar(cv: Canvas, p_from, p_to, detail: int):
    """The sigil's closing mark: a short bar perpendicular to the final
    stroke, crossing it at the last point (the ⊣ that terminates the path)."""
    dx, dy = p_to[0] - p_from[0], p_to[1] - p_from[1]
    norm = math.hypot(dx, dy)
    if norm < 1e-9:
        return
    bx, by = -dy / norm, dx / norm  # perpendicular unit vector
    half = 1.8 * detail
    cv.line(p_to[0] - bx * half, p_to[1] - by * half,
            p_to[0] + bx * half, p_to[1] + by * half)


# --------------------------------------------------------------------------
# the three methods
# --------------------------------------------------------------------------

def sigil_wheel(intent: str, detail: int = 1) -> tuple[Canvas, dict]:
    """Letters as points on an invisible 26-arc wheel; a line visits each
    letter's point in order. detail > 1 rasterizes at true higher resolution
    (for PNG export)."""
    reduced = reduce_spare(intent) or "".join(dict.fromkeys(letters_of(intent)))
    seq = [NUM[c] for c in reduced]
    r, cx = 16, 18
    r, cx = r * detail, cx * detail
    cv = Canvas(2 * cx + 1, 2 * cx + 1, thickness=max(1, detail * 0.55))
    pts = {i + 1: polar(cx, cx, r, 90 - i * 360 / 26) for i in range(26)}
    dot_r, hollow_r = 1.2 * detail, 2.5 * detail
    prev = None
    for n in seq:
        x, y = pts[n]
        if prev is not None:
            if prev == n:
                cv.circle(x, y, hollow_r)  # doubled letter: hollow point
            else:
                cv.line(*pts[prev], x, y)
        prev = n
    cv.dot(*pts[seq[0]], dot_r)                 # start: the O-like dot
    if len(seq) > 1 and seq[-1] != seq[-2]:
        _closing_bar(cv, pts[seq[-2]], pts[seq[-1]], detail)  # end: the ⊣
    info = {"method": "wheel", "letters": list(reduced), "numbers": seq}
    return cv, info


def sigil_spare(intent: str, scale=3, max_letters=10, detail: int = 1) -> tuple[Canvas, dict]:
    """Spare monogram: union of the reduced letters' bitmaps. detail multiplies
    the bitmap scale for higher-resolution export."""
    reduced = reduce_spare(intent)[:max_letters]
    if not reduced:
        reduced = reduce_spare("teletai")  # degenerate intent; keep it valid
    fw, fh, overlap = 5, 7, 2
    scale = scale * detail
    w = 4 + (len(reduced) - 1) * (fw - overlap) * scale + 4
    h = fh * scale + 8
    cv = Canvas(w, h)
    for i, ch in enumerate(reduced):
        ox = 4 + i * (fw - overlap) * scale
        oy = 4
        for ry, row in enumerate(FONT[ch]):
            for rx, bit in enumerate(row):
                if bit == "1":
                    for yy in range(scale):
                        for xx in range(scale):
                            cv._plot(ox + rx * scale + xx, oy + ry * scale + yy)
    info = {"method": "spare", "letters": list(reduced),
            "numbers": [NUM[c] for c in reduced]}
    return cv, info


def sigil_hebrew(intent: str, detail: int = 1) -> tuple[Canvas, dict]:
    """Rose Cross: Hebrew-transliterated letters traced on the 22-petal rose.
    detail > 1 rasterizes at true higher resolution (for PNG export)."""
    heb = to_hebrew(intent)
    r_out, r_mid, r_in = 17, 11.5, 5.5
    r_out, r_mid, r_in = r_out * detail, r_mid * detail, r_in * detail
    cx = 19 * detail
    cv = Canvas(2 * cx + 1, 2 * cx + 1, thickness=max(1, detail * 0.55))
    pos = {}
    # outer ring: simples/zodiac, Heh (Aries) at 9 o'clock, counterclockwise
    for i, name in enumerate(ROSE_OUTER):
        pos[name] = polar(cx, cx, r_out, 180 + i * 30)
    # middle ring: doubles/planets, offset between spokes
    for i, name in enumerate(ROSE_MIDDLE):
        pos[name] = polar(cx, cx, r_mid, 90 + (i + 0.5) * 360 / 7)
    # inner ring: mothers/elements
    for i, name in enumerate(ROSE_INNER):
        pos[name] = polar(cx, cx, r_in, 90 + i * 120)
    dot_r, hollow_r = 1.1 * detail, 2.5 * detail
    prev = None
    for name in heb:
        x, y = pos[name]
        if prev is not None:
            if prev == name:
                cv.circle(x, y, hollow_r)  # repeated letter: hollow point
            else:
                cv.line(*pos[prev], x, y)
        prev = name
    cv.dot(*pos[heb[0]], dot_r)                 # start: the O-like dot
    if len(heb) > 1 and heb[-1] != heb[-2]:
        _closing_bar(cv, pos[heb[-2]], pos[heb[-1]], detail)  # end: the ⊣
    info = {"method": "hebrew", "letters": heb,
            "numbers": [NUM.get(LATIN_TO_HEBREW_REV.get(h, ""), 0) for h in heb]}
    return cv, info


# invert the transliteration for numeric display of hebrew sigils
LATIN_TO_HEBREW_REV = {}
for _lat, _heb in LATIN_TO_HEBREW.items():
    LATIN_TO_HEBREW_REV.setdefault(_heb, _lat)


BUILDERS = {"wheel": sigil_wheel, "spare": sigil_spare, "hebrew": sigil_hebrew}


# --------------------------------------------------------------------------
# API + CLI
# --------------------------------------------------------------------------

def create(intent: str, type: str = "wheel", detail: int = 1) -> tuple[Canvas, dict]:
    """Build a sigil. Returns (canvas, info); canvas.png() / canvas.show().
    detail > 1 rasterizes the geometry at true higher resolution (PNG)."""
    if not letters_of(intent):
        raise ValueError("intent contains no letters")
    type = type.lower()
    if type not in BUILDERS:
        raise ValueError(f"unknown sigil type {type!r} (wheel, spare, hebrew)")
    return BUILDERS[type](intent, detail)


def _save_png(cv: Canvas, path: str) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(cv.png())
    return p


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="create chaos-magic sigils")
    p.add_argument("--type", default="wheel", choices=("wheel", "spare", "hebrew"),
                   help="sigilization method (default: wheel)")
    p.add_argument("intent", help='the statement of intent, e.g. "it is done"')
    p.add_argument("--png", metavar="PATH", help="also save as PNG")
    args = p.parse_args(argv)

    cv, info = create(args.intent, args.type)
    print(f"intent : {args.intent}")
    print(f"method : {info['method']}")
    print(f"letters: {' '.join(info['letters'])}")
    print(f"numeric: {'-'.join(map(str, info['numbers']))}")
    if info["method"] == "hebrew":
        print(f"hebrew : {' -> '.join(info['letters'])}")
    print()
    cv.show()
    if args.png:
        path = Path(args.png)
        if path.suffix != ".png":
            path = path.with_suffix(".png")
        pcv, _ = create(args.intent, args.type, detail=DETAIL)
        print(f"\nsaved: {_save_png(pcv, path)}")


if __name__ == "__main__":
    import signal
    try:
        main()
    except BrokenPipeError:
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)
