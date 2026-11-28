#!/usr/bin/env python3
"""Servitor creation: a chaos-magic entity with name, sigil, tarot card,
and a baptism date elected from the current planetary hour.

Importable (`import servitor; servitor.create("Sargoth", "watch my room")`)
or runnable:

  ./servitor.py "Sargoth" "to watch over my room at night"
  ./servitor.py "Sargoth" "..." --type wheel --png sigils/sargoth.png
  ./servitor.py "Sargoth" "..." --name-sigil spare   (name sigilized by Spare)

What a servitor gets, all derived automatically:
- SIGIL      of its statement of intent, in the chosen method
- NAME SIGIL of the entity's own name (Spare method)
- DOB        the moment of baptism: current planetary day + hour (Chaldean),
             with sunrise/sunset for your timezone (teletai.place)
- CARD       one tarot card: stable hash of (name, intent, DoB minute)
- NUMERIC    the name and intent as A=1..Z number strings

The register (./servitors.json) keeps every entity so they can be listed or
re-invoked later.
"""

import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

import teletai
import sigil

REGISTER = Path(__file__).resolve().parent / "servitors.json"


# --------------------------------------------------------------------------
# creation
# --------------------------------------------------------------------------

def card_for(name: str, intent: str, dob: datetime):
    h = hashlib.sha256(
        f"{name}|{intent}|{dob:%Y-%m-%d %H:%M}".encode()).digest()
    card = teletai.DECK[int.from_bytes(h[:4]) % len(teletai.DECK)]
    return teletai.Draw(card, bool(h[4] & 1))


# --------------------------------------------------------------------------
# mantra: the intent reduced to a short, hash-selected chant
# --------------------------------------------------------------------------

# what sound each letter can carry when voiced, per chaos-magic mantra
# practice (letters are chanted in sigil order; hard clusters are broken with
# a soft vowel, chosen so the whole line stays rhythmic and breathable)
VOWELS_A = "AEIOU"
SOFT = {  # consonant -> connecting vowel that keeps it speakable
    "H": "A", "J": "A", "K": "E", "Q": "U", "V": "I", "W": "O",
    "X": "E", "Y": "A", "Z": "I",
}
HARD_RUNS = 2       # max consonants in a row before a vowel is inserted
MANTRA_WORDS = 4    # the mantra is at most this many words
UNITS_PER_WORD = 2  # each word is one or two syllable units


def _speakable(letters: list[str]) -> str:
    """Turn sigil letters into a chantable word: alternating flow, no mute
    clusters, ends open so it can be held on one breath."""
    out = []
    consonants = 0
    for i, c in enumerate(letters):
        out.append(c)
        if c in VOWELS_A:
            consonants = 0
            continue
        consonants += 1
        nxt = letters[i + 1] if i + 1 < len(letters) else None
        needs_break = (
            consonants > HARD_RUNS
            or (nxt is not None and nxt not in VOWELS_A and consonants >= HARD_RUNS)
            or nxt is None          # never end on a stopped consonant
            or c in SOFT            # inherently hard to voice alone
        )
        if needs_break and nxt != "E":
            out.append(SOFT.get(c, "E"))
            consonants = 0
    return "".join(out)


def _syllables(word: str) -> int:
    return sum(1 for c in word if c in VOWELS_A) or 1


def _speak(word: str) -> str:
    """Pronunciation: slice into the same syllable units the mantra uses,
    merging a bare consonant into the following consonant+vowel unit."""
    s = word.lower()
    vowels = VOWELS_A.lower()
    units = []
    i = 0
    while i < len(s):
        nxt = s[i + 1] if i + 1 < len(s) else None
        if s[i] not in vowels and nxt is not None and nxt in vowels:
            units.append(s[i:i + 2])
            i += 2
        else:
            units.append(s[i])
            i += 1
    # a bare onset consonant joins the following consonant+vowel syllable
    if (len(units) > 1 and len(units[0]) == 1 and units[0] not in vowels
            and len(units[1]) == 2):
        units[1] = units[0] + units[1]
        units = units[1:]
    return "-".join(units)


def mantra_for(intent: str, name: str) -> dict:
    """Reduce the intent to a short mantra: up to MANTRA_WORDS speakable
    words drawn from the intent's letter stream, the window chosen by
    SHA-256(name|intent). Same intent -> same mantra, always."""
    stream = _speakable(sigil.letters_of(intent))
    if not stream:
        raise ValueError("the intent has no chantable letters")
    digest = hashlib.sha256(f"{name}|{intent}".encode()).digest()

    # slice the stream into syllable units
    units = []
    i = 0
    while i < len(stream):
        nxt = stream[i + 1] if i + 1 < len(stream) else None
        if stream[i] not in VOWELS_A and nxt is not None and nxt in VOWELS_A:
            units.append(stream[i:i + 2])   # consonant+vowel
            i += 2
        else:
            units.append(stream[i])         # bare consonant or vowel
            i += 1

    # hash-pick the window: word count 1..MANTRA_WORDS, then that many units,
    # as few units per word as the window allows (1..UNITS_PER_WORD)
    n_units = min(len(units), 1 + digest[0] % MANTRA_WORDS * UNITS_PER_WORD)
    window = units[:n_units]
    n_words = max(1, -(-n_units // UNITS_PER_WORD))
    words, take, u = [], n_units // n_words, 0
    for w in range(n_words):
        size = take + (1 if w < n_units % n_words else 0)
        words.append("".join(window[u:u + size]).capitalize())
        u += size

    return {
        "words": words,
        "mantra": " ".join(words),
        "pronunciation": " - ".join(_speak(w) for w in words),
        "letters": sigil.letters_of("".join(window)),
        "numeric": "-".join(str(sigil.NUM[c]) for c in sigil.letters_of("".join(window))),
    }


def create(name: str, intent: str, type: str = "wheel",
           name_type: str = "spare", now: datetime | None = None,
           place: tuple[float, float] | None = None,
           detail: int = 1) -> dict:
    """Create a servitor: everything derived, nothing random.

    Deterministic on purpose: same name + intent + minute -> same entity,
    so re-creation reproduces the exact same sigil and card.
    detail > 1 rasterizes the sigil geometry at true higher resolution."""
    if not name or not intent:
        raise ValueError("the servitor needs a name and an intent")
    now = now or datetime.now().astimezone()
    ph = teletai.planetary_hour(now, place)

    cv, info = sigil.create(intent, type, detail)
    ncv, ninfo = sigil.create(name, name_type, detail)
    draw = card_for(name, intent, now)
    entity = {
        "name": name,
        "intent": intent,
        "dob": f"{now:%Y-%m-%d %H:%M}",
        "baptism": {
            "day_ruler": ph.day_ruler,
            "hour_ruler": ph.planet,
            "hour_number": ph.index % 12 + 1,
            "is_day": ph.is_day,
            "sunrise": f"{ph.sunrise:%H:%M}",
            "sunset": f"{ph.sunset:%H:%M}",
            "approximate": ph.approximate,
        },
        "card": {"title": draw.title, "meaning": draw.meaning},
        "sigil": {
            "method": info["method"],
            "letters": info["letters"],
            "numeric": "-".join(map(str, info["numbers"])),
        },
        "name_sigil": {
            "method": ninfo["method"],
            "letters": ninfo["letters"],
            "numeric": "-".join(map(str, ninfo["numbers"])),
        },
        "mantra": mantra_for(intent, name),
    }
    entity["_canvases"] = {"intent": cv, "name": ncv}
    return entity


def save(entity: dict) -> None:
    register = json.loads(REGISTER.read_text()) if REGISTER.exists() else []
    register = [e for e in register if e.get("name") != entity["name"]]
    register.append({k: v for k, v in entity.items() if not k.startswith("_")})
    REGISTER.write_text(json.dumps(register, indent=2))


def load(name: str) -> dict | None:
    if not REGISTER.exists():
        return None
    for e in json.loads(REGISTER.read_text()):
        if e.get("name") == name:
            return e
    return None


# --------------------------------------------------------------------------
# output
# --------------------------------------------------------------------------

def show(entity: dict, png: str | None = None) -> None:
    b = entity["baptism"]
    print(f"  name      : {entity['name']}")
    print(f"  intent    : {entity['intent']}")
    print(f"  born      : {entity['dob']}  "
          f"(day of {teletai.with_article(b['day_ruler'])}, "
          f"hour of {teletai.with_article(b['hour_ruler'])} — "
          f"hour {b['hour_number']} of 12, {'day' if b['is_day'] else 'night'})")
    print(f"  card      : {entity['card']['title']} — {entity['card']['meaning']}")
    print(f"  sigil     : [{entity['sigil']['method']}] "
          f"{' '.join(entity['sigil']['letters'])}")
    print(f"  numeric   : {entity['sigil']['numeric']}")
    print(f"  name-sigil: [{entity['name_sigil']['method']}] "
          f"{' '.join(entity['name_sigil']['letters'])}")
    m = entity.get("mantra")
    if m:
        print(f"  mantra   : {m['mantra']} — {m['pronunciation']}")
    print()
    print("sigil of intent:")
    entity["_canvases"]["intent"].show()
    print()
    print("sigil of the name:")
    entity["_canvases"]["name"].show()
    if png:
        p = Path(png)
        stem = p if p.suffix else p.with_suffix(".png")
        place, _ = teletai.resolve_place(None)
        hi = create(entity["name"], entity["intent"],
                    entity["sigil"]["method"], entity["name_sigil"]["method"],
                    datetime.strptime(entity["dob"], "%Y-%m-%d %H:%M").astimezone(),
                    place=place, detail=sigil.DETAIL)
        for part, cv in (("intent", hi["_canvases"]["intent"]),
                         ("name", hi["_canvases"]["name"])):
            out = stem.with_name(f"{stem.stem}-{part}.png")
            out.write_bytes(cv.png())
            print(f"saved: {out}")


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="create a servitor entity")
    p.add_argument("name", help="the entity's name")
    p.add_argument("intent", help='its statement of intent, e.g. "to guard my room"')
    p.add_argument("--type", default="wheel", choices=("wheel", "spare", "hebrew"),
                   help="sigil method for the intent (default: wheel)")
    p.add_argument("--name-sigil", default="spare", choices=("wheel", "spare", "hebrew"),
                   help="sigil method for the name (default: spare)")
    p.add_argument("--png", metavar="PATH", help="also save both sigils as PNGs")
    p.add_argument("--no-register", dest="register", action="store_false",
                   help="do not append to ./servitors.json")
    p.add_argument("--register", dest="register", action="store_true",
                   help="append to ./servitors.json (default)")
    args = p.parse_args(argv)
    try:
        place, source = teletai.resolve_place(None)
        entity = create(args.name, args.intent, args.type, args.name_sigil, place=place)
        show(entity, args.png)
        if args.register:
            save(entity)
            print(f"\nregistered: {REGISTER} ({len(json.loads(REGISTER.read_text()))} entities)")
    except ValueError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    import signal
    try:
        main()
    except BrokenPipeError:
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)
