#!/usr/bin/env python3
"""Local time and planetary hours.

Importable (`import hour; hour.run()`, `hour.lines()`) or runnable:

  ./hour.py                    today, the clock, the planetary day/hour, the
                               hour's trump, the moon, the card of the day
  ./hour.py --place LAT,LON    coordinates override
  ./hour.py --raw              only the planetary hour, as JSON
  ./hour.py --no-color

The place is auto-detected from the system timezone (zone.tab); override with
--place or a place = "LAT,LON" line in ./teletai.toml. Without any, planetary
hours fall back to civil 6:00/18:00 and say so.
"""

import argparse
import json
import sys

import teletai as A


def lines(place=None, now=None) -> list[str]:
    """The report, as a list of plain (uncolored) lines."""
    now = now or A.datetime.now().astimezone()
    ph = A.planetary_hour(now, place)
    approx = "~" if ph.approximate else ""
    day, hour = A.with_article(ph.day_ruler), A.with_article(ph.planet)
    trump = A.trump_for(ph.planet)
    cod = A.card_of_day(now.date(), A.host_digest())
    return [
        f"{now:%A}, the {A.ordinal(now.day)} of {now:%B %Y}",
        f"{now:%H:%M:%S}  Day of {day}, hour of {hour}{approx} "
        f"({ph.index % 12 + 1} of 12, {'day' if ph.is_day else 'night'})",
        f"The hour's trump: {trump.title}",
        f"Moon {A.moon_phase(now)}, {A.moon_age(now):.0f} days old",
        f"Card of the day: {cod.title}",
        f"Sunrise {ph.sunrise:%H:%M}, sunset {ph.sunset:%H:%M}"
        + ("  (no place; using 6:00 and 18:00)" if ph.approximate else ""),
    ]


def run(place=None, now=None) -> None:
    for line in lines(place, now):
        print(line)


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="local time + planetary hours")
    p.add_argument("--place", metavar="LAT,LON", help="coordinates override")
    p.add_argument("--raw", action="store_true", help="only the planetary hour, as JSON")
    p.add_argument("--no-color", action="store_true")
    args = p.parse_args(argv)

    place, source = A.resolve_place(args.place)
    if args.raw:
        now = A.datetime.now().astimezone()
        ph = A.planetary_hour(now, place)
        print(json.dumps({
            "local_time": f"{now:%H:%M:%S}",
            "date": f"{now:%Y-%m-%d}",
            "place_source": source,
            "place": place,
            "day_ruler": ph.day_ruler,
            "planet": ph.planet,
            "hour_index": ph.index,
            "hour_number": ph.index % 12 + 1,
            "is_day": ph.is_day,
            "approximate": ph.approximate,
            "sunrise": f"{ph.sunrise:%H:%M}",
            "sunset": f"{ph.sunset:%H:%M}",
            "trump": A.trump_for(ph.planet).title,
            "moon": A.moon_phase(now),
            "card_of_day": A.card_of_day(now.date(), A.host_digest()).title,
        }, indent=2))
        return

    if args.no_color or not sys.stdout.isatty():
        run(place)
        return
    # color: labels dim, findings bright
    colors = (0, 15, 11, 13, 14, 8)
    for line, slot in zip(lines(place), colors):
        print(A.paint(line, slot))


if __name__ == "__main__":
    main()
