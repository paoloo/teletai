#!/usr/bin/env python3
"""Tarot card draws in the terminal.

Importable (`import draw; draw.run(3)`, `draw.draw_card("the star")`) or
runnable:

  ./draw.py                    one card
  ./draw.py 3                  three cards (past / present / future)
  ./draw.py --day              the card of the day (stable for this machine)
  ./draw.py --card "the star" --card "the magician, reversed"
  ./draw.py 5 --text           skip the card images

Card scans live in ./data/cards (run `./draw.py fetch` once to download them
from Wikimedia Commons; everything else is offline).

Art: the cards print as real inline images in terminals that support the
iTerm2 protocol (iTerm2, WezTerm, VS Code, mintty), and as truecolor ANSI
half-block art elsewhere. Set TELETAI_ART=image|half|none to force a mode.
"""

import argparse
import sys

import teletai as A


def draw(n=1, rng=None) -> list[A.Draw]:
    """A spread of n cards (random, unique, random reversals)."""
    return A.spread(n, rng)


def draw_card(name: str) -> A.Draw | None:
    """A specific card by name, e.g. "the star" or "the magician, reversed"."""
    return A.draw_by_name(name)


def card_of_the_day() -> A.Draw:
    return A.card_of_day(A.datetime.now().astimezone().date(), A.host_digest())


def caption(draw: A.Draw, position: str = "", width=72, color=True) -> str:
    """The card as text: a small banner, name, and meaning."""
    color = color and A.color_enabled()
    head = f"{position} — " if position else ""
    title = f"{head}{draw.title}"
    if draw.reversed and not position:
        title += "  ✕"
    rule = "─" * min(width, max(len(title) + 4, 28))
    out = [A.paint(rule, 8, color),
           "  " + A.paint(title, 15, color),
           "  " + draw.meaning]
    return "\n".join(out)


def print_reading(draws, positions=(), text_only=False, color=True) -> None:
    """Captions + card images (unless text_only or no art support)."""
    color = color and A.color_enabled()
    for i, d in enumerate(draws):
        pos = positions[i] if i < len(positions) else ""
        print(caption(d, pos, color=color))
    if not text_only and A.art_mode() != "none":
        A.show_art(draws)
        if A.art_mode() == "half" and A.color_enabled():
            # the half-block art ends without a reset line; keep spacing tidy
            print("\033[0m", end="")


def run(n=1, by_name=None, day=False, text_only=False, color=True) -> None:
    if day:
        draws, positions = [card_of_the_day()], ("",)
    elif by_name:
        draws = []
        for name in by_name:
            d = draw_card(name)
            if d is None:
                raise ValueError(f"There is no card called {name!r}.")
            draws.append(d)
        positions = ("",) * len(draws)
    else:
        draws = draw(n)
        positions = A.SPREAD_POSITIONS.get(n) or tuple(str(i + 1) for i in range(n))
    print_reading(draws, positions, text_only=text_only, color=color)


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="draw tarot cards in the terminal")
    p.add_argument("n", nargs="?", type=int, default=1, choices=range(1, 11), metavar="N",
                   help="how many, 1 to 10")
    p.add_argument("--day", action="store_true", help="show the card of the day")
    p.add_argument("--card", action="append", metavar="NAME",
                   help='pick a card by name, like "the magician, reversed" (repeatable)')
    p.add_argument("--text", action="store_true", help="no card images")
    p.add_argument("--no-color", action="store_true")
    args = p.parse_args(argv)
    try:
        run(args.n, by_name=args.card, day=args.day, text_only=args.text,
            color=not args.no_color)
    except ValueError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    import signal
    try:
        main()
    except BrokenPipeError:
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)
