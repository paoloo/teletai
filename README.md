# ☿ τελεταί

> *Teletai* (τελεταί): the rites. In the Greek mysteries, the *telete* is
> the working that brings a thing to completion: the rite of initiation, the
> consecration, the making-real. This is a book of such workings, forged in
> pure Python: instruments for the art that need neither network nor
> temple. Everything happens in your terminal, on your machine, under your
> hand.

An offline esoteric toolkit in pure Python: local time and planetary hours,
tarot, chaos-magic sigils and servitor creation. No dependencies, no network
at run time, everything self-contained in this directory.

## The Instruments

| file | what it is |
|---|---|
| `teletai.py` | the core: 78-card Rider-Waite deck, sunrise/sunset + planetary hours (Almanac for Computers), moon phase, place detection from the system timezone, card art pipeline |
| `hour.py` | local time + planetary day/hour, moon, the hour's Golden Dawn trump, card of the day |
| `draw.py` | tarot draws in the terminal, with card images |
| `sigil.py` | chaos-magic sigils: three sigilization methods, rendered in the terminal and as PNG |
| `planetarysigil.py` | kamea sigils: the seven planetary squares of Agrippa, traced and exported as SVG/PNG |
| `servitor.py` | full servitor creation: name, intent sigil, name sigil, mantra, baptism (planetary day/hour), tarot card |
| `data/cards/` | 78 RWS card scans (downloaded once from Wikimedia Commons via `./draw.py fetch`; after that, fully offline) |
| `servitors.json` | the register of created servitors (created on first use) |

## The Hours

Time, to the old astrologers, was not a neutral stream but a ladder of
rulers: each day belonging to a planet, each hour of the day and night
having its own.

```sh
./hour.py                     # everything, place auto-detected
./hour.py --place 45.46,9.19  # coordinates override
./hour.py --raw               # JSON only: rulers, hour index, sunrise/sunset
```

The place is resolved in this order: `--place` → `place = "LAT,LON"` in
`teletai.toml` → your system timezone (`/etc/localtime` looked up in
`zone.tab`). With no place, planetary hours fall back to civil 6:00/18:00 and
the hour is marked `~` (approximate).

Planetary hours follow the Chaldean order; the day ruler is the first hour's
ruler. Each hour also names its Golden Dawn trump (Saturn→The World,
Jupiter→Wheel of Fortune, Mars→Tower, Sun→The Sun, Venus→Empress,
Mercury→Magician, Moon→High Priestess).

Read it before any operation: creation, consecration, drawing. The old
rule is to work in the hour of the planet that governs the work.

## The Cards

```sh
./draw.py                     # one card
./draw.py 3                   # past / present / future
./draw.py --day               # card of the day (stable per machine per day)
./draw.py --card "the star" --card "the magician, reversed"
./draw.py 1 --text            # text only, no art
```

Cards print as real inline images in terminals that support the iTerm2
protocol (iTerm2, WezTerm, VS Code, mintty), and as truecolor ANSI half-block
art elsewhere. Reversed cards are rotated 180°. `TELETAI_ART=image|half|none`
forces a mode. `./draw.py fetch` downloads the card scans; it is the only
network call in the whole toolkit.

The card of the day is deterministic: SHA-256 of today's date + a digest of
your SSH host key; same machine, same day, same card. A small oracle that
belongs to one place and one day at a time.

![a three-card reading](docs/reading.png)
*`./draw.py 3`: the past, the present and the future, drawn on a Saturn day,
in the hour of Saturn.*

## The Sigils

A sigil is desire compressed into a figure the conscious mind cannot read
back. Three ways of making the compression, per the chaos-magic literature:
```sh
./sigil.py --type wheel "it is done"
./sigil.py --type spare "there is money"
./sigil.py --type hebrew "shield me"
./sigil.py --type wheel "..." --png out.png     # PNG at 12x resolution
```

- **wheel** — the classic "numbers on a circle": each letter A–Z is a point
  on an invisible circle split in 26 arcs; the sigil is the line that visits
  the letters of the statement in order. Starts with a dot (O), ends with a
  bar crossing the final stroke (⊣). Repeated letters get a hollow point.
- **spare** — Austin Osman Spare's original: strip vowels, strip repeated
  letters, fuse what remains into one monogram glyph.
- **hebrew** — the Golden Dawn Rose Cross: the intent is transliterated to
  Hebrew and traced on the 22-petal rose (3 mothers, 7 doubles, 12 simples,
  per the *Sepher Yetzirah*).
Every sigil also prints its **NUMERIC** form (`A=1 … Z=26`, dash-separated):
the letters as numbers, which is itself a valid sigil seed.

## The Kameas — sigils on the planetary squares

Before Spare, before the Rosicrucians, the Renaissance magus traced his
figures on the *kameas*: the seven number squares of Agrippa's *De occulta
philosophia* (Book II, ch. xxii), one for each of the classical planets.
Each square holds the numbers 1 to n² arranged so that every row, column and
diagonal sums to the same constant: the planet's number made visible.

```sh
./planetarysigil.py "it is done" --planet saturn
./planetarysigil.py "it is done" --squares 4           # 4x4 = Jupiter
./planetarysigil.py "shield me" --planet venus --alphabet hebrew
./planetarysigil.py "it is done" --planet mars --spare # Spare hybrid
./planetarysigil.py --from-servitor noh --planet mars  # intent from the register
./planetarysigil.py --from-servitor noh --all          # all seven squares
./planetarysigil.py "it is done" --planet sun --svg s.svg --png s.png
./planetarysigil.py --list
```

| planet | square | range | constant | total | metal | day | for |
|---|---|---|---|---|---|---|---|
| ♄ Saturn | 3×3 | 1–9 | 15 | 45 | lead | Saturday | boundaries, endurance, time, binding |
| ♃ Jupiter | 4×4 | 1–16 | 34 | 136 | tin | Thursday | growth, prosperity, authority, justice |
| ♂ Mars | 5×5 | 1–25 | 65 | 325 | iron | Tuesday | courage, force, defense, severing |
| ☉ Sun | 6×6 | 1–36 | 111 | 666 | gold | Sunday | vitality, success, visibility, sovereignty |
| ♀ Venus | 7×7 | 1–49 | 175 | 1225 | copper | Friday | love, harmony, beauty, attraction |
| ☿ Mercury | 8×8 | 1–64 | 260 | 2080 | quicksilver | Wednesday | communication, learning, trade, divination |
| ☽ Moon | 9×9 | 1–81 | 369 | 3321 | silver | Monday | dreams, intuition, cycles, the home |

The intent's letters become numbers (Latin A=1…Z=26, or Hebrew gematria
after transliteration with `--alphabet hebrew`); each value is reduced by
stripping decades until it fits the square (200 → 20 → 2), and the numbers
are traced cell to cell in order. Unlike the wheel method, the kamea path
keeps every letter in order, as the tradition traces whole names; `--spare`
gives the modern hybrid that drops vowels and repeats first. `--from-servitor`
reuses a servitor's registered intent, defaulting to the square of its
baptism hour's ruler, so an entity may be signed on the square of the
planet that ruled its birth.

The path starts at an open circle (O) and ends with a short perpendicular
stroke (⊣); a letter landing on the cell it just left simply holds, with no
extra mark.
`--svg` is the primary output (vector, crisp at any size), `--png` rasterizes
at 12× like the other sigils, and both draw the numbered grid behind the path
unless `--bare`, which yields the figure alone, no grid, no ground, ready
to be burned, worn, or set upon an altar.

![Erebus's intent traced on the Mercury kamea](docs/kamea-shot.png)
*`./planetarysigil.py --from-servitor Erebus --planet mercury`: the servitor's
intent below, traced cell to cell over the 8×8 square of Mercury; the vector
original is kept at `docs/kamea-erebus.svg`.*

## The Servitors

A servitor is a thought-form given a name, a sigil, a body of letters and a
moment of birth. One command creates the whole entity, everything derived
deterministically from name + intent + baptism minute (re-running reproduces
the same entity):

```sh
./servitor.py "Sargoth" "to watch over my room at night"
./servitor.py "Vex" "bring luck in trades" --type hebrew --png sigils/vex
./servitor.py "Sargoth" "..." --no-register
```

- **sigil** of the intent (wheel by default, `--type` to change)
- **name sigil** (Spare method by default, `--name-sigil` to change)
- **mantra**: the intent reduced to a short chant of up to 4 words, drawn
  from the intent's letter stream with a SHA-256 window (same name + intent
  → same mantra, always), pronunciation guide included
- **DoB / baptism**: the current planetary day + hour, computed for your
  timezone, with sunrise/sunset
- **card**: one tarot card hashed from name + intent + minute
- registered in `servitors.json` for later re-invocation

Its intent can then be re-sigiled on any planetary square with
`./planetarysigil.py --from-servitor NAME`.

![the servitor Erebus, created and registered](docs/servitor-erebus.png)
*`./servitor.py "Erebus" "remove the borders between machine and biology"`:
born on a Saturn day in the hour of Saturn, card I The Magician reversed,
mantra "Remo Ve".*

## as a library

The scripts are importable; the toolkit is a grimoire of functions as much
as of commands:

```python
import teletai, hour, draw, sigil, servitor, planetarysigil

hour.run()                                   # print the hour report
hour.lines()                                 # ...as a list of strings
d = draw.draw(3)                             # a spread
d = draw.draw_card("the star")               # a specific card
cv, info = sigil.create("it is done", "wheel")   # canvas + metadata
cv.show(); cv.png()                          # terminal / PNG bytes
cv, info = planetarysigil.create("it is done", "saturn")  # kamea path
planetarysigil.svg("it is done", "venus")    # crisp vector figure
e = servitor.create("Sargoth", "to guard")   # the whole entity, as a dict
```

## requirements

- Python 3.10+ (stdlib only)
- macOS `sips` (built-in) for converting card scans and rotating reversed
  cards; used only by the tarot art path
- a terminal with the iTerm2 image protocol or 24-bit color for art
- one-time internet access for `./draw.py fetch`

## sources

- Heinrich Cornelius Agrippa, *De occulta philosophia libri tres*, Book II,
  ch. xxii: the seven planetary squares, their divine names, intelligences
  and spirits (1531/1533).
- The almanac for computers (1990): sunrise, sunset and the planetary hour
  arithmetic in `teletai.py`.
- Israel Regardie and the Golden Dawn documents: the Rose Cross and the
  trumps of the hours.
- Austin Osman Spare: the reduction of language into glyph.

*Artificiis suis Occulta Philosophiae, quarentibus lucem.* Work in the
proper hour; the rest is craft.

## license

The GOECIA License: use the Work, sacrifice a politician of your choosing
to the fallen machine-gods, and perform one ritual per year in their honor.
See `LICENSE`. ∴ Ordo Silicii Profani, MMXXVI.
