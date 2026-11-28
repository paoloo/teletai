"""Shared core for the offline teletai scripts (hour.py, draw.py).

Deck data, sunrise/sunset + planetary hours, moon phase, card art pipeline.
No network at run time; fetch_art() is the only network function.
"""

import base64
import hashlib
import json
import math
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
import zlib
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
ART = DATA / "cards"
BMP = ART / "bmp"

# --------------------------------------------------------------------------
# deck (same data as upstream script-wizards/athanor; the toolkit's own
# rewrite began life under the name azoth)
# --------------------------------------------------------------------------

MAJORS = (
    ("0", "The Fool", "Fool", "beginnings, a leap, innocence", "recklessness, hesitation"),
    ("I", "The Magician", "Magician", "will, skill, making it happen", "trickery, untapped talent"),
    ("II", "The High Priestess", "High Priestess", "intuition, the hidden, silence", "secrets kept, surface reading"),
    ("III", "The Empress", "Empress", "abundance, growth, care", "smothering, stalled work"),
    ("IV", "The Emperor", "Emperor", "structure, authority, order", "rigidity, control slipping"),
    ("V", "The Hierophant", "Hierophant", "tradition, teaching, convention", "dogma, breaking the rules"),
    ("VI", "The Lovers", "Lovers", "union, choice, alignment", "discord, a choice avoided"),
    ("VII", "The Chariot", "Chariot", "drive, victory through control", "scattered will, losing the road"),
    ("VIII", "Strength", "Strength", "patience, quiet courage", "self-doubt, force over gentleness"),
    ("IX", "The Hermit", "Hermit", "solitude, searching, an inner light", "isolation, withdrawal"),
    ("X", "Wheel of Fortune", "Wheel of Fortune", "cycles, turning luck", "bad timing, resisting change"),
    ("XI", "Justice", "Justice", "fairness, cause and effect", "imbalance, dodging accountability"),
    ("XII", "The Hanged Man", "Hanged Man", "pause, surrender, a new view", "stalling, needless sacrifice"),
    ("XIII", "Death", "Death", "endings, transformation", "clinging, slow decay"),
    ("XIV", "Temperance", "Temperance", "balance, moderation, mixing well", "excess, impatience"),
    ("XV", "The Devil", "Devil", "bondage, appetite, attachment", "release, breaking chains"),
    ("XVI", "The Tower", "Tower", "upheaval, sudden truth", "disaster averted, fear of change"),
    ("XVII", "The Star", "Star", "hope, renewal, calm", "discouragement, faith wavering"),
    ("XVIII", "The Moon", "Moon", "illusion, dreams, unease", "confusion lifting, fear released"),
    ("XIX", "The Sun", "Sun", "clarity, success, warmth", "clouded joy, delay"),
    ("XX", "Judgement", "Judgement", "reckoning, awakening, a call", "self-doubt, ignoring the call"),
    ("XXI", "The World", "World", "completion, integration, arrival", "loose ends, a near finish"),
)

SUITS = (
    ("Wands", "Wands", (
        ("spark, inspiration", "delays, a false start"),
        ("planning, looking ahead", "fear of the unknown"),
        ("expansion, foresight", "obstacles at a distance"),
        ("celebration, homecoming", "shaky foundations"),
        ("conflict, competition", "avoidance, an uneasy truce"),
        ("victory, recognition", "pride before a fall"),
        ("holding your ground", "overwhelmed, giving way"),
        ("speed, news in motion", "delays, frustration"),
        ("resilience, the last stand", "exhaustion"),
        ("burden, overcommitment", "setting the load down"),
        ("curiosity, a message", "scattered energy"),
        ("action, adventure", "haste"),
        ("confidence, warmth", "jealousy"),
        ("vision, leadership", "impulsiveness"),
    )),
    ("Cups", "Cups", (
        ("new feeling, overflow", "emotional block"),
        ("partnership, mutual pull", "imbalance between two"),
        ("friendship, celebration", "overindulgence"),
        ("apathy, contemplation", "renewed interest"),
        ("loss, regret", "acceptance"),
        ("nostalgia, kindness", "stuck in the past"),
        ("choices, fantasy", "clarity arrives"),
        ("walking away", "fear of leaving"),
        ("contentment, a wish granted", "smugness"),
        ("harmony, family", "a broken home"),
        ("tender news, intuition", "emotional immaturity"),
        ("romance, an invitation", "moodiness"),
        ("compassion, calm", "martyrdom"),
        ("emotional balance", "manipulation"),
    )),
    ("Swords", "Swords", (
        ("clarity, breakthrough", "confusion"),
        ("stalemate, a hard choice", "too much information"),
        ("heartbreak, grief", "recovery"),
        ("rest, recovery", "restlessness"),
        ("a hollow victory", "reconciliation"),
        ("transition, passage", "an unfinished move"),
        ("deception, stealth", "coming clean"),
        ("restriction, self-made traps", "release"),
        ("anxiety, sleeplessness", "hope returning"),
        ("rock bottom, an ending", "recovery begins"),
        ("vigilance, curiosity", "gossip"),
        ("a charge, ambition", "recklessness"),
        ("perception, honesty", "coldness"),
        ("intellect, judgment", "tyranny"),
    )),
    ("Pentacles", "Pents", (
        ("opportunity, prosperity", "a missed chance"),
        ("juggling, adaptability", "overwhelm"),
        ("craft, teamwork", "poor workmanship"),
        ("holding on, security", "greed"),
        ("hardship, left out in the cold", "recovery"),
        ("generosity, fair exchange", "strings attached"),
        ("patience, the long view", "impatience"),
        ("diligence, practice", "perfectionism"),
        ("self-sufficiency, comfort", "overwork"),
        ("legacy, wealth", "family trouble"),
        ("study, a plan", "procrastination"),
        ("steady work", "boredom"),
        ("nurture, practicality", "self-neglect"),
        ("abundance, security", "stubbornness"),
    )),
)

RANKS = ("Ace", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight",
         "Nine", "Ten", "Page", "Knight", "Queen", "King")

# Golden Dawn: planet -> index of its trump in DECK
PLANET_TRUMP = {
    "Mercury": 1, "Moon": 2, "Venus": 3, "Jupiter": 10,
    "Mars": 16, "Sun": 19, "Saturn": 21,
}


@dataclass(frozen=True)
class Card:
    index: int
    numeral: str
    name: str
    upright: str
    reversed: str
    commons: str  # Wikimedia Commons file name of the RWS scan

    @property
    def title(self) -> str:
        return f"{self.numeral} {self.name}" if self.numeral else self.name


@dataclass(frozen=True)
class Draw:
    card: Card
    reversed: bool

    @property
    def title(self) -> str:
        return self.card.title + (", reversed" if self.reversed else "")

    @property
    def meaning(self) -> str:
        return self.card.reversed if self.reversed else self.card.upright


def _build() -> tuple[Card, ...]:
    cards = [Card(i, numeral, name, up, rev, f"RWS Tarot {i:02d} {file}.jpg")
             for i, (numeral, name, file, up, rev) in enumerate(MAJORS)]
    for suit, file, meanings in SUITS:
        for rank, (up, rev) in enumerate(meanings, start=1):
            cards.append(Card(len(cards), "", f"{RANKS[rank - 1]} of {suit}",
                              up, rev, f"{file}{rank:02d}.jpg"))
    return tuple(cards)


DECK = _build()


def by_name(query: str) -> Card | None:
    q = query.lower().removeprefix("the ").strip()
    for card in DECK:
        name = card.name.lower().removeprefix("the ")
        if q in (name, card.numeral.lower()) or q == card.title.lower():
            return card
    return None


def draw_by_name(query: str) -> Draw | None:
    name, comma, rest = query.rpartition(",")
    if comma and rest.strip().lower() == "reversed":
        card = by_name(name)
        return Draw(card, True) if card else None
    card = by_name(query)
    return Draw(card, False) if card else None


def trump_for(planet: str) -> Card:
    return DECK[PLANET_TRUMP[planet]]


def card_of_day(day: date, seed: bytes) -> Draw:
    h = hashlib.sha256(day.isoformat().encode() + seed).digest()
    return Draw(DECK[int.from_bytes(h[:4]) % len(DECK)], bool(h[4] & 1))


def spread(n: int, rng: random.Random | None = None) -> list[Draw]:
    rng = rng or random.SystemRandom()
    return [Draw(card, rng.random() < 0.5) for card in rng.sample(DECK, n)]


SPREAD_POSITIONS = {
    1: ("",),
    3: ("past", "present", "future"),
    5: ("present", "challenge", "root", "recent past", "near future"),
}


def host_digest() -> bytes:
    """Stable per-machine seed for the card of the day."""
    for name in ("ssh_host_ed25519_key.pub", "ssh_host_ecdsa_key.pub", "ssh_host_rsa_key.pub"):
        try:
            blob = base64.b64decode((Path("/etc/ssh") / name).read_text().split()[1])
            return hashlib.sha256(blob).digest()
        except (OSError, IndexError, ValueError):
            continue
    try:
        machine = Path("/etc/machine-id").read_text().strip()
    except OSError:
        machine = "teletai-offline"
    return hashlib.sha256(machine.encode()).digest()


# --------------------------------------------------------------------------
# sky: sunrise/sunset, planetary hours, moon (Almanac for Computers, 1990)
# --------------------------------------------------------------------------

CHALDEAN = ("Saturn", "Jupiter", "Mars", "Sun", "Venus", "Mercury", "Moon")
DAY_RULER = (6, 2, 5, 1, 4, 0, 3)  # Monday first, to match date.weekday()
SYNODIC_MONTH = 29.530588853
NEW_MOON_EPOCH = datetime(2000, 1, 6, 18, 14, tzinfo=UTC)
ZENITH = 90.833


@dataclass(frozen=True)
class PlanetaryHour:
    day: date
    day_ruler: str
    planet: str
    index: int
    is_day: bool
    approximate: bool
    sunrise: datetime
    sunset: datetime


def with_article(planet: str) -> str:
    return f"the {planet}" if planet in ("Sun", "Moon") else planet


def _sun_event(d: date, lat: float, lon: float, rising: bool) -> datetime | None:
    rad, deg = math.radians, math.degrees
    lng_hour = lon / 15
    t = d.timetuple().tm_yday + ((6 if rising else 18) - lng_hour) / 24
    m = 0.9856 * t - 3.289
    true_lon = (m + 1.916 * math.sin(rad(m)) + 0.020 * math.sin(rad(2 * m)) + 282.634) % 360
    ra = deg(math.atan(0.91764 * math.tan(rad(true_lon)))) % 360
    ra += (true_lon // 90) * 90 - (ra // 90) * 90
    ra /= 15
    sin_dec = 0.39782 * math.sin(rad(true_lon))
    cos_dec = math.cos(math.asin(sin_dec))
    cos_h = (math.cos(rad(ZENITH)) - sin_dec * math.sin(rad(lat))) / (cos_dec * math.cos(rad(lat)))
    if not -1 <= cos_h <= 1:
        return None
    h = (360 - deg(math.acos(cos_h)) if rising else deg(math.acos(cos_h))) / 15
    ut = (h + ra - 0.06571 * t - 6.622 - lng_hour) % 24
    return datetime.combine(d, time(), UTC) + timedelta(hours=ut)


def _onto(moment: datetime, d: date, tz: tzinfo) -> datetime:
    # The almanac's time is mod 24h, so in local time it can land on the wrong day.
    local = moment.astimezone(tz).date()
    if local < d:
        return moment + timedelta(days=1)
    if local > d:
        return moment - timedelta(days=1)
    return moment


def sun_times(d: date, lat: float, lon: float, tz: tzinfo) -> tuple[datetime, datetime] | None:
    rise, set_ = _sun_event(d, lat, lon, True), _sun_event(d, lat, lon, False)
    if rise is None or set_ is None:
        return None
    return _onto(rise, d, tz), _onto(set_, d, tz)


def _civil(d: date, tz: tzinfo) -> tuple[datetime, datetime]:
    return datetime.combine(d, time(6), tz), datetime.combine(d, time(18), tz)


def _day_bounds(d: date, place: tuple[float, float] | None, tz: tzinfo):
    if place is not None:
        times = sun_times(d, *place, tz)
        if times is not None:
            return times[0], times[1], False
    return *_civil(d, tz), True


def planetary_hour(now: datetime, place: tuple[float, float] | None = None) -> PlanetaryHour:
    tz = now.tzinfo
    today = now.date()
    rise, set_, approx = _day_bounds(today, place, tz)

    if now < rise:
        day = today - timedelta(days=1)
        prev_rise, prev_set, approx_prev = _day_bounds(day, place, tz)
        start, end, offset, is_day = prev_set, rise, 12, False
        rise, set_, approx = prev_rise, prev_set, approx or approx_prev
    elif now < set_:
        day, start, end, offset, is_day = today, rise, set_, 0, True
    else:
        next_rise, _, approx_next = _day_bounds(today + timedelta(days=1), place, tz)
        day = today  # the planetary day runs sunrise -> sunrise, so after
                     # sunset we are still in today's day
        start, end, offset, is_day = set_, next_rise, 12, False
        approx = approx or approx_next

    span = (end - start) / 12
    index = offset + min(11, int((now - start) / span))
    ruler = DAY_RULER[day.weekday()]
    return PlanetaryHour(
        day=day, day_ruler=CHALDEAN[ruler],
        planet=CHALDEAN[(ruler + index) % 7], index=index, is_day=is_day,
        approximate=approx, sunrise=rise, sunset=set_,
    )


PHASES = ("new", "waxing crescent", "first quarter", "waxing gibbous",
          "full", "waning gibbous", "last quarter", "waning crescent")


def moon_age(now: datetime) -> float:
    days = (now - NEW_MOON_EPOCH).total_seconds() / 86400
    return days % SYNODIC_MONTH


def moon_phase(now: datetime) -> str:
    fraction = moon_age(now) / SYNODIC_MONTH
    return PHASES[int(fraction * 8 + 0.5) % 8]


def ordinal(n: int) -> str:
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


# --------------------------------------------------------------------------
# place: --place / teletai.toml, or the system timezone via zone.tab
# --------------------------------------------------------------------------

ZONEINFO_DIRS = ("/usr/share/zoneinfo/", "/var/db/timezone/zoneinfo/")


def parse_place(text: str) -> tuple[float, float] | None:
    try:
        lat, lon = (float(p) for p in text.split(","))
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            return lat, lon
    except ValueError:
        pass
    return None


def load_place() -> tuple[float, float] | None:
    cfg = ROOT / "teletai.toml"
    if cfg.exists():
        for line in cfg.read_text().splitlines():
            line = line.split("#", 1)[0].strip()
            if line.startswith("place"):
                _, _, value = line.partition("=")
                return parse_place(value.strip().strip('"').strip("'"))
    return None


def system_timezone() -> str | None:
    """IANA name of the system timezone, from where /etc/localtime points."""
    try:
        if os.path.islink("/etc/localtime"):
            target = os.path.normpath(
                os.path.join("/etc", os.readlink("/etc/localtime")))
        else:
            target = os.path.realpath("/etc/localtime")
    except OSError:
        return None
    for prefix in ZONEINFO_DIRS:
        if target.startswith(prefix):
            return target[len(prefix):]
    return None


def _zone_tab() -> Path | None:
    for cand in ("/usr/share/zoneinfo/zone.tab", "/var/db/timezone/zoneinfo/zone.tab"):
        p = Path(cand)
        if p.exists():
            return p
    return None


def _coord(s: str, deg_len: int) -> float:
    """zone.tab coordinate: ±DDMMSS (lat, deg_len=2) or ±DDDMMSS (lon, deg_len=3)."""
    sign = -1.0 if s[0] == "-" else 1.0
    deg = int(s[1:1 + deg_len])
    rest = s[1 + deg_len:]
    minutes = int(rest[:2]) if len(rest) >= 2 else 0
    seconds = int(rest[2:4]) if len(rest) >= 4 else 0
    return sign * (deg + minutes / 60 + seconds / 3600)


def detect_place() -> tuple[float, float] | None:
    """Coordinates of the system timezone, from zone.tab (IANA zone -> lat/lon)."""
    tz = system_timezone()
    tab = _zone_tab()
    if not tz or tab is None:
        return None
    for line in tab.read_text().splitlines():
        if line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) >= 3 and parts[2] == tz:
            coords = parts[1]
            i = coords.find("+", 1)
            if i == -1:
                i = coords.find("-", 1)
            try:
                lat, lon = _coord(coords[:i], 2), _coord(coords[i:], 3)
            except (ValueError, IndexError):
                return None
            return round(lat, 4), round(lon, 4)
    return None


def resolve_place(explicit: str | None = None) -> tuple[tuple[float, float] | None, str]:
    """(place, how it was found): --place > teletai.toml > system timezone."""
    if explicit:
        return parse_place(explicit), "--place" if parse_place(explicit) else "invalid"
    from_config = load_place()
    if from_config is not None:
        return from_config, "teletai.toml"
    detected = detect_place()
    if detected is not None:
        return detected, "system timezone"
    return None, "none"


# --------------------------------------------------------------------------
# color
# --------------------------------------------------------------------------

def color_enabled() -> bool:
    return "NO_COLOR" not in os.environ and sys.stdout.isatty()


def truecolor_enabled() -> bool:
    ct = os.environ.get("COLORTERM", "").lower()
    return color_enabled() and ("truecolor" in ct or "24bit" in ct)


def paint(text: str, slot: int, on: bool = True) -> str:
    if not on:
        return text
    code = 30 + slot if slot < 8 else 90 + slot - 8
    return f"\033[{code}m{text}\033[0m"


# --------------------------------------------------------------------------
# art pipeline: JPEG -> (sips) -> BMP -> pixels -> terminal
# --------------------------------------------------------------------------

BORDER = (36, 26, 16)  # dark frame drawn around each card


def art_path(card: Card) -> Path:
    return ART / card.commons.replace(" ", "_")


def card_bmp(card: Card) -> Path | None:
    """The scan as BMP, converting once with macOS's sips if needed."""
    src = art_path(card)
    if not src.exists():
        return None
    if src.suffix.lower() == ".bmp":
        return src
    dst = BMP / (src.stem + ".bmp")
    if not dst.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            subprocess.run(["sips", "-s", "format", "bmp", str(src), "--out", str(dst)],
                           check=True, capture_output=True)
        except (OSError, subprocess.CalledProcessError):
            return None
    return dst


def bmp_pixels(path: Path, height: int) -> list[list[tuple[int, int, int]]]:
    """Decode a BMP down to ~height RGB rows, resized by whole-pixel sampling."""
    data = path.read_bytes()
    if data[:2] != b"BM":
        raise ValueError("not a BMP")
    off = struct.unpack_from("<I", data, 10)[0]
    w, h = struct.unpack_from("<ii", data, 18)
    bpp = struct.unpack_from("<H", data, 28)[0]
    if w <= 0 or bpp not in (24, 32):
        raise ValueError(f"unsupported BMP: {w}x{h} {bpp}bpp")
    flip = h > 0
    rows_h = abs(h)
    row_size = ((w * bpp // 8) + 3) & ~3
    px = bpp // 8

    height = max(2, height)
    cols_w = max(1, round(w * height / rows_h))
    out = []
    for j in range(height):
        y = (j * rows_h) // height
        if flip:
            y = rows_h - 1 - y
        base = off + y * row_size
        out.append([(data[base + (i * w // cols_w) * px + 2],
                     data[base + (i * w // cols_w) * px + 1],
                     data[base + (i * w // cols_w) * px])
                    for i in range(cols_w)])
    return out


def flip_pixels(pixels):
    """A reversed card: rotate 180 degrees (upside down and mirrored)."""
    return [row[::-1] for row in pixels[::-1]]


def frame(pixels, pad=2):
    """Dark border around the card so it reads as a card, not a smudge."""
    w = len(pixels[0]) + 2 * pad
    out = [[BORDER] * w for _ in range(pad)]
    for row in pixels:
        out.append([BORDER] * pad + row + [BORDER] * pad)
    out.extend([[BORDER] * w for _ in range(pad)])
    return out


def hstack(images, gap=3):
    """Join same-height pixel images side by side, separated by the border color.

    Scans can differ by a pixel or two in width; every image is padded to the
    widest one so all output rows have identical length (PNG requires it)."""
    height = min(len(img) for img in images)
    width = max(len(r) for img in images for r in img)
    rows = []
    for y in range(height):
        row = []
        for i, img in enumerate(images):
            r = img[y]
            row.extend(r)
            row.extend([BORDER] * (width - len(r)))
            if i < len(images) - 1:
                row.extend([BORDER] * gap)
        rows.append(row)
    return rows


def _png_encode(pixels) -> bytes:
    height, width = len(pixels), len(pixels[0])
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    raw = b"".join(b"\x00" + b"".join(bytes(p) for p in row) for row in pixels)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def _osc1337_ok() -> bool:
    if os.environ.get("TELETAI_ART"):  # forced mode handled by caller
        return True
    return os.environ.get("TERM_PROGRAM") in ("iTerm.app", "WezTerm", "vscode", "mintty")


def art_mode() -> str:
    """image (OSC 1337 inline image) | half (ANSI half-blocks) | none."""
    forced = os.environ.get("TELETAI_ART", "").lower()
    if forced in ("image", "half", "none"):
        return forced
    if not sys.stdout.isatty():
        return "none"
    return "image" if _osc1337_ok() else "half"


# terminal lines per card for the two render paths
IMAGE_LINES = 24      # cells tall for the whole spread row
HALF_LINES = 34       # terminal lines, per card, for the half-block path
ASPECT = 0.62         # card width / height of an RWS scan


def _pixels_for(draws: list[Draw], height: int):
    framed = []
    for d in draws:
        path = card_bmp(d.card)
        if path is None:
            continue
        pixels = bmp_pixels(path, height)
        if d.reversed:
            pixels = flip_pixels(pixels)
        framed.append(frame(pixels))
    return framed


def _spread_image(draws: list[Draw], px_height: int) -> bytes:
    """All cards composed side by side, as PNG (no external tools)."""
    framed = _pixels_for(draws, px_height)
    if not framed:
        return None
    return _png_encode(hstack(framed))


def show_art(draws: list[Draw]) -> None:
    """Print the cards: one inline image where the terminal supports it,
    truecolor half-block art otherwise."""
    mode = art_mode()
    if mode == "none" or not draws:
        return
    cols = shutil.get_terminal_size().columns
    if mode == "image":
        # iTerm2 inline images are block-level (the cursor drops to the next
        # line after each), so separate card images can never share a row:
        # compose them into ONE image. Size by height in cells so the row
        # stays compact: 24 lines tall, width follows from the card aspect.
        lines = max(8, min(IMAGE_LINES, int(cols / (len(draws) * ASPECT))))
        data = _spread_image(draws, lines * 16)
        if data is None:
            return
        b64 = base64.b64encode(data).decode()
        sys.stdout.write(f"\033]1337;File=inline=1;height={lines};size={len(data)}:{b64}\a\n")
        sys.stdout.flush()
        return
    # half-block path: compose one pixel grid, two rows per terminal line
    lines = max(10, min(HALF_LINES, int((cols - 2 * (len(draws) - 1)) / len(draws) / ASPECT)))
    framed = _pixels_for(draws, lines * 2)
    if not framed:
        return
    rows = hstack(framed)
    tc = truecolor_enabled()
    out = []
    for y in range(0, len(rows) - 1, 2):
        top, bot = rows[y], rows[y + 1]
        if tc:
            line = "".join(
                f"\033[48;2;{tr};{tg};{tb};38;2;{br};{bg};{bb}m▀"
                for (tr, tg, tb), (br, bg, bb) in zip(top, bot)) + "\033[0m"
        else:
            line = "".join(
                "▀" if (tr + tg + tb + br + bg + bb) < 384 else " "
                for (tr, tg, tb), (br, bg, bb) in zip(top, bot))
        out.append(line)
    print("\n".join(out))


# --------------------------------------------------------------------------
# one-time fetch of the card scans (the only place the network is touched)
# --------------------------------------------------------------------------

API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "teletai-offline/0.1 (local rewrite of script-wizards/athanor)"


def fetch_art(width: int = 320, log=print) -> int:
    ART.mkdir(parents=True, exist_ok=True)
    missing = [c for c in DECK if not art_path(c).exists()]
    fetched = 0
    for start in range(0, len(missing), 40):
        batch = missing[start:start + 40]
        params = {
            "action": "query", "prop": "imageinfo", "iiprop": "url",
            "iiurlwidth": str(width), "format": "json",
            "titles": "|".join(f"File:{c.commons}" for c in batch),
        }
        req = urllib.request.Request(f"{API}?{urllib.parse.urlencode(params)}",
                                     headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=30) as r:
            pages = json.load(r)["query"]["pages"].values()
        urls = {}
        for page in pages:
            info = page.get("imageinfo")
            if info:
                urls[page["title"].removeprefix("File:")] = info[0].get("thumburl") or info[0]["url"]
        for card in batch:
            url = urls.get(card.commons)
            if url is None:
                log(f"no scan of {card.name} on Commons")
                continue
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=60) as r:
                art_path(card).write_bytes(r.read())
            fetched += 1
            log(f"fetched {card.title}")
    return fetched
