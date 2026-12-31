"""Draws the Earth in a terminal. Knows nothing about satellites: cli.py says what to show.

A picture is a list of lines, a line is a list of (character, color).
"""
import gzip
import math
import os
import random
import signal
import sys
import time
import unicodedata

from .common import DATA

FULL = os.environ.get("COLORTERM", "") in ("truecolor", "24bit") or "WT_SESSION" in os.environ


def _color(rgb, near):
    """near: the closest of 256 colors, for terminals without full color"""
    return f"38;2;{rgb}" if FULL else f"38;5;{near}"


LAND = _color("0;190;75", 35)
SCAN = _color("150;255;180", 120)  # the scan line, and the glint on the outline
RIM = _color("0;165;75", 35)
ORBIT = _color("190;255;205", 157)
AMBER = f"1;{_color('255;185;0', 214)}"
DIM = _color("0;130;60", 29)
SOFT = _color("150;165;155", 248)
BOLD = "1"
PLAIN = ""


def text(s, color=PLAIN):
    return [(c, color) for c in s]


def plain(lines):
    return "\n".join("".join(c for c, _ in line).rstrip() for line in lines)


GLYPHS = "ｱｲｳｴｵｶｷｸｹｺｻｼｽｾｿﾀﾁﾂﾃﾄﾅﾆﾇﾈﾉﾊﾋﾌﾍﾎ0123456789"


def noise(n):
    return [(random.choice(GLYPHS), DIM) for _ in range(n)]


def settle(line, done):
    """The line as it looks `done` (0 to 1) of the way from random characters to the real thing"""
    if done >= 1:
        return line
    return [(c, color) if c == " " or i * 7919 % 100 / 100 < done else (random.choice(GLYPHS), DIM)
            for i, (c, color) in enumerate(line)]


# ---------- Block letters, two lines high ----------
FONT = {row.split()[0]: row.split()[1:] for row in """A ▄▀█ █▀█|B █▄▄ █▄█|C █▀▀ █▄▄|D █▀▄ █▄▀|E █▀▀ ██▄|F █▀▀ █▀.
G █▀▀ █▄█|H █.█ █▀█|I █ █|J ..█ █▄█|K █▄▀ █.█|L █.. █▄▄|M █▀▄▀█ █.▀.█|N █▄.█ █.▀█|O █▀█ █▄█|P █▀█ █▀▀|Q █▀█ ▀▀█
R █▀█ █▀▄|S █▀ ▄█|T ▀█▀ .█.|U █.█ █▄█|V █.█ ▀▄▀|W █.█.█ ▀▄▀▄▀|X ▀▄▀ █.█|Y █▄█ .█.|Z ▀█ █▄|0 █▀█ █▄█|1 ▄█ .█|2 ▀█ █▄
3 ▀▀█ ▄██|4 █.█ ▀▀█|5 █▀ ▄█|6 █▄▄ █▄█|7 ▀▀█ ..█|8 ███ █▄█|9 █▀█ ▀▀█|- ▄▄ ..|, . ▄|' ▀ .""".replace("\n", "|").split("|")}
FONT["."] = [".", "▄"]
FONT[" "] = [".", "."]
LATIN = str.maketrans({"ø": "o", "ł": "l", "đ": "d", "ı": "i", "æ": "ae", "œ": "oe", "ß": "ss", "þ": "th", "ð": "d",
                       "’": "'", "ʻ": "'"})


def title(name, width):
    """Two lines. Too long, or letters that aren't in the font: ordinary bold text and an empty line."""
    base = unicodedata.normalize("NFD", name.lower().translate(LATIN))
    letters = [FONT.get(c) for c in "".join(c for c in base if not unicodedata.combining(c)).upper()]
    if all(letters):
        lines = [" ".join(letter[r].replace(".", " ") for letter in letters) for r in (0, 1)]
        if len(lines[0]) <= width:
            return [text(line, AMBER) for line in lines]
    return [text(name[:width], AMBER), []]


# ---------- Globe ----------
_land = gzip.decompress((DATA / "land.bin.gz").read_bytes())  # half-degree cells from the north, one bit each


def is_land(lat, lng):
    i = max(0, min(359, int((90 - lat) * 2))) * 720 + int(((lng + 180) % 360) * 2) % 720
    return _land[i >> 3] >> (i & 7) & 1


DOTS = ((1, 8), (2, 16), (4, 32), (64, 128))  # Braille: 2 x 4 dots in each character
SIZE = 3  # a dot is land if at least half of 3 x 3 points in it are
DASH, GAP = 4, 3.2  # the outline, in dots


class Globe:
    def __init__(self, width):
        self.w, self.h = width, round(width / 2)
        self.rim = self._outline()  # {(column, row): (character, angle)}
        self.disc = {(c, r) for r in range(self.h) for c in range(self.w) if (c, r) not in self.rim
                     and ((c + 0.5) / self.w * 2 - 1) ** 2 + ((r + 0.5) / self.h * 2 - 1) ** 2 < 1}
        self.chars = {}
        self.lat = self.lng = 0.0

    def _outline(self):
        """A thin circle of short dashes"""
        x0, y0 = self.w, self.h * 2  # the middle, in dots
        dashes = round(2 * math.pi * x0 / (DASH + GAP))
        dots, steps = {}, 40 * x0
        for i in range(steps):
            angle = 2 * math.pi * i / steps - math.pi
            x, y = int(x0 + (x0 - 0.6) * math.cos(angle)), int(y0 + (y0 - 0.6) * math.sin(angle))
            at = x // 2, y // 4
            dots.setdefault(at, 0)  # the gaps too: no land there
            if i * dashes / steps % 1 < DASH / (DASH + GAP):
                dots[at] |= DOTS[y % 4][x % 2]
        return {(c, r): (chr(0x2800 + bits) if bits else " ",
                         math.atan2((r + 0.5) / self.h * 2 - 1, (c + 0.5) / self.w * 2 - 1))
                for (c, r), bits in dots.items()}

    def face(self, lat, lng, tilt=0.55):
        """Turn to a place. Never more than 50 degrees of tilt, so that far north still looks familiar."""
        self.lat, self.lng = math.radians(max(-50, min(50, lat * tilt))), math.radians(lng)
        for c, r in self.disc:
            bits = 0
            for y in range(4):
                for x in range(2):
                    land = sum(self._land((c + (x + (u + 0.5) / SIZE) / 2) / self.w * 2 - 1,
                                          1 - (r + (y + (v + 0.5) / SIZE) / 4) / self.h * 2)
                               for u in range(SIZE) for v in range(SIZE))
                    if land >= SIZE * SIZE / 2:
                        bits |= DOTS[y][x]
            self.chars[c, r] = chr(0x2800 + bits) if bits else " "

    def _land(self, x, y):
        rest = 1 - x * x - y * y
        if rest < 0:
            return 0
        z = math.sqrt(rest)
        lat = math.asin(max(-1, min(1, y * math.cos(self.lat) + z * math.sin(self.lat))))
        lng = self.lng + math.atan2(x, z * math.cos(self.lat) - y * math.sin(self.lat))
        return is_land(math.degrees(lat), math.degrees(lng))

    def spot(self, lat, lng):
        """Column and row of a place, or None if it is on the far side"""
        a, o = math.radians(lat), math.radians(lng) - self.lng
        if math.sin(self.lat) * math.sin(a) + math.cos(self.lat) * math.cos(a) * math.cos(o) < 0:
            return None
        x = math.cos(a) * math.sin(o)
        y = math.cos(self.lat) * math.sin(a) - math.sin(self.lat) * math.cos(a) * math.cos(o)
        return min(self.w - 1, int((x + 1) / 2 * self.w)), min(self.h - 1, int((1 - y) / 2 * self.h))

    def draw(self, reveal=1, scan=None, glint=None, trail=(), at=None, label="", icon="", spread=0, bright=False):
        """reveal: how much of the land shows, 0 to 1, from the top. scan: row of the scan line.
        glint: angle of the bright part of the outline. trail: places, drawn as dots.
        at, label, icon: the marker. Without an icon it is a target, whose corners start far out with spread."""
        out = [text(" " * self.w) for _ in range(self.h)]
        for (c, r), (char, angle) in self.rim.items():
            out[r][c] = char, SCAN if glint is not None and (glint - angle) % (2 * math.pi) < 0.9 else RIM
        for (c, r), char in self.chars.items():
            if r > reveal * self.h:
                continue
            if r == scan:
                out[r][c] = ("─", DIM) if char == " " else (char, SCAN)
            else:
                out[r][c] = char, LAND

        def put(c, r, char, color):
            if 0 <= r < self.h and 0 <= c < self.w:
                out[r][c] = char, color
        before = None
        for place in trail:
            s = self.spot(*place)
            if s and before and s[1] == before[1] and abs(s[0] - before[0]) < 3:
                continue  # leave gaps, so that dots stay dots
            if s:
                put(*s, "•", ORBIT)
            before = s
        s = self.spot(*at) if at else None
        if not s:
            return out
        c, r = s
        color = f"{SCAN};1" if bright else AMBER
        half = len(icon) // 2 or 2
        if icon:
            for i, char in enumerate(f" {icon} "):
                put(c - half - 1 + i, r, char, color)
        else:
            dx, dy = 2 + round(spread * self.w / 2), 1 + round(spread * self.h / 2)
            for x, y, char in ((-dx, -dy, "┏"), (dx, -dy, "┓"), (-dx, dy, "┗"), (dx, dy, "┛")):
                put(c + x, r + y, char, color)
            put(c, r, "◆", color)
        label = f" {label} "
        if not spread and len(label) <= self.w:
            # Beside the marker, or under it when there is no room
            start, row = c + half + 1, r
            if start + len(label) > self.w:
                start = max(0, min(self.w - len(label), c - len(label) // 2))
                row = r + 2 if r + 2 < self.h else r - 2
            for i, char in enumerate(label):
                put(start + i, row, char, AMBER)
        return out


# ---------- Screen ----------
def beside(left, right, gap=2):
    width = max(map(len, left)) + gap
    rows = max(len(left), len(right))
    left, right = left + [[]] * (rows - len(left)), right + [[]] * (rows - len(right))
    return [a + text(" " * (width - len(a))) + b for a, b in zip(left, right)]


# The colors are made for dark windows. In a light one, the picture gets a dark panel of its own.
BEHIND = "48;2;14;17;15" if FULL else "48;5;233"
WHITE = _color("225;228;225", 254)
panel = False


def use_panel(on):
    global panel
    panel = on


def paint(line):
    if panel:
        out, last = [], None
        for char, color in line:
            if color != last:
                out.append(f"\x1b[0;{BEHIND};{color if '38;' in color else f'{WHITE};{color}'.rstrip(';')}m")
                last = color
            out.append(char)
        return "".join(out) + f"\x1b[0;{BEHIND}m\x1b[K\x1b[0m"  # to the right edge of the window
    out, last = [], ""
    for char, color in line:
        if color != last:
            out.append(f"\x1b[0;{color}m" if color else "\x1b[0m")
            last = color
        out.append(char)
    return "".join(out) + ("\x1b[0m" if last else "")


def show(lines):
    print("\n".join(map(paint, lines)))


def window():
    """(columns, rows), or (0, 0) when this isn't a terminal"""
    try:
        return tuple(os.get_terminal_size(sys.stdout.fileno()))
    except (OSError, ValueError):
        return 0, 0


class Screen:
    """Draws a picture again and again in the same lines. Use it as `with Screen() as screen:`"""

    def __enter__(self):
        self.began = time.monotonic()
        self.lines = 0  # drawn so far, to go back up over
        self.size = window()
        self.held = []
        self.stderr, sys.stderr = sys.stderr, self  # a message in the middle would tear the picture, so it waits
        try:
            self.signal = signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
        except ValueError:
            self.signal = None
        self._write("\x1b[?25l")
        return self

    # Stands in for stderr
    def write(self, s):
        self.held.append(s)

    def flush(self):
        pass

    @staticmethod
    def _write(s):
        sys.stdout.write(s)
        sys.stdout.flush()

    def time(self):
        return time.monotonic() - self.began

    def draw(self, lines):
        up = f"\x1b[{self.lines}A" if self.lines else ""
        body = "".join(f"\r\x1b[2K{paint(line)}\n" for line in lines)
        self._write(f"\x1b[?2026h{up}{body}\x1b[?2026l")
        self.lines = max(self.lines, len(lines))

    def clear(self):
        """After the window changed"""
        self._write("\x1b[2J\x1b[H")
        self.lines, self.size = 0, window()

    def play(self, picture, until):
        """Draw picture(time) about 15 times a second until until(time) is true"""
        while not until(self.time()):
            if window() == self.size:
                self.draw(picture(self.time()))
            else:
                self.lines = 0  # the window changed and the picture has moved: the final one goes underneath
            time.sleep(0.05)

    def __exit__(self, kind, *_):
        if kind and self.lines:  # stopped early: wipe the picture
            self._write(f"\x1b[{self.lines}A\r\x1b[J")
        self._write("\x1b[0m\x1b[?25h")
        sys.stderr = self.stderr
        if self.signal is not None:
            signal.signal(signal.SIGTERM, self.signal)
        sys.stderr.write("".join(self.held))
