"""The whole Earth as an oval (Mollweide projection), with satellites and the way they are heading."""
import math

from .earth import AMBER, DASH, DOTS, GAP, LAND, ORBIT, RIM, _color, is_land, text

MIDDLE = 11  # longitude in the middle: cuts the map in the Bering Strait, where there is no land
GRID = _color("0;75;40", 22)
FADE = [_color("255;185;0", 214), _color("205;150;15", 172), _color("155;115;25", 136), _color("105;80;30", 94)]
TAIL = 18  # dots
ARROWS = "→↗↑↖←↙↓↘"
STEPS = ((1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1), (0, 1), (1, 1))


def _forward(lat, lng):
    """Coordinates -> x and y on the oval, each -1 to 1"""
    a = turn = math.radians(lat)
    for _ in range(12):
        slope = 2 + 2 * math.cos(2 * turn)
        if slope < 1e-9:
            break
        turn -= (2 * turn + math.sin(2 * turn) - math.pi * math.sin(a)) / slope
    return ((lng - MIDDLE + 180) % 360 - 180) / 180 * math.cos(turn), math.sin(turn)


def _back(x, y):
    """The other way around, or None outside the oval"""
    if x * x + y * y >= 1:
        return None
    turn = math.asin(y)
    return math.degrees(math.asin((2 * turn + math.sin(2 * turn)) / math.pi)), MIDDLE + 180 * x / math.cos(turn)


class Oval:
    """A map of `width` characters, a multiple of 4, and a quarter as many lines"""

    def __init__(self, width):
        self.w, self.h = width, width // 4
        self.base = self._base()
        self.sides = {}  # where each name was last time: it stays there while it can

    def dot(self, lat, lng):
        x, y = _forward(lat, lng)
        return (max(0, min(self.w * 2 - 1, int((x + 1) * self.w))), max(0, min(self.h * 4 - 1, int((1 - y) * self.h * 2))))

    def cell(self, lat, lng):
        x, y = self.dot(lat, lng)
        return x // 2, y // 4

    def _base(self):
        wide, high = self.w * 2, self.h * 4
        grid, land, rim = {}, {}, {}

        def mark(layer, x, y):
            at = x // 2, y // 4
            layer[at] = layer.get(at, 0) | DOTS[y % 4][x % 2]
        for y in range(high):
            for x in range(wide):
                spots = [_back((x + i) / wide * 2 - 1, 1 - (y + j) / high * 2) for i in (.25, .75) for j in (.25, .75)]
                if sum(1 for s in spots if s and is_land(*s)) >= 2:
                    mark(land, x, y)
        for lng in range(-150, 180, 30):
            for i in range(-880, 881, 14):
                mark(grid, *self.dot(i / 10, MIDDLE + lng))
        for lat in (-60, -30, 0, 30, 60):
            for i in range(-1790, 1791, 36 if abs(lat) == 60 else 24):
                mark(grid, *self.dot(lat, MIDDLE + i / 10))
        around = 2 * math.pi * math.sqrt((wide * wide + high * high) / 8)
        dashes, steps, edge = round(around / (DASH + GAP)), 60 * wide, set()
        for i in range(steps):
            angle = 2 * math.pi * i / steps
            x = int(wide / 2 + (wide / 2 - 0.6) * math.cos(angle))
            y = int(high / 2 + (high / 2 - 0.6) * math.sin(angle))
            edge.add((x // 2, y // 4))
            if i * dashes / steps % 1 < DASH / (DASH + GAP):
                mark(rim, x, y)
        out = [text(" " * self.w) for _ in range(self.h)]
        for layer, color in ((grid, GRID), (land, LAND), (rim, RIM)):
            for (c, r), bits in layer.items():
                if layer is rim or (c, r) not in edge:
                    out[r][c] = chr(0x2800 + bits), color
        return out

    def heading(self, before, after):
        """Which of the eight arrows points from one place to the next, as seen on the map"""
        (x0, y0), (x1, y1) = _forward(*before), _forward(*after)
        across, up = (x1 - x0) * self.w, (y1 - y0) * self.h * 2
        if abs(x1 - x0) > 1:  # over the edge of the map
            across = -across
        return round(math.degrees(math.atan2(up, across)) / 45) % 8

    def tail(self, back, longest=TAIL):
        """{cell: (character, color)} for the places a satellite just passed, newest first"""
        found, length = {}, 0
        last = start = None
        for place in back:
            x, y = self.dot(*place)
            if last is None:
                last = start = x, y
                continue
            step = math.hypot(x - last[0], y - last[1])
            if step > 20 or length > longest:  # over the edge of the map, or long enough
                break
            if step >= 1:
                length, last, at = length + step, (x, y), (x // 2, y // 4)
                if at != (start[0] // 2, start[1] // 4):
                    bits, near = found.get(at, (0, length))
                    found[at] = bits | DOTS[y % 4][x % 2], near
        return {at: (chr(0x2800 + bits), FADE[min(len(FADE) - 1, int(near / longest * len(FADE)))])
                for at, (bits, near) in found.items()}

    def draw(self, satellites, chosen=None, tails=(), longest=TAIL):
        """satellites: [(short name, (lat, lng), heading)]. chosen: the name of one of them, which stands out.
        tails: for each satellite with a tail, where it has been, newest first. longest: in dots."""
        out = [line[:] for line in self.base]
        spots = [self.cell(*place) for _, place, _ in satellites]
        behind = {}
        for back in tails if longest >= 1 else ():
            behind.update(self.tail(back, longest))
        for (c, r), dots in behind.items():
            out[r][c] = dots
        used = set(spots)
        for (_, _, way), (c, r) in zip(satellites, spots):
            x, y = c + STEPS[way][0], r + STEPS[way][1]
            if 0 <= x < self.w and 0 <= y < self.h and (x, y) not in used and not (chosen and (x, y) in behind):
                out[y][x] = ARROWS[way], ORBIT
                used.add((x, y))
        colors = [AMBER if chosen in (None, name) else FADE[2] for name, _, _ in satellites]
        for (c, r), color in sorted(zip(spots, colors), key=lambda s: s[1] == AMBER):  # the chosen one on top
            out[r][c] = "◆", color

        def crowd(i):
            return sum(abs(spots[i][0] - c) < 9 and abs(spots[i][1] - r) < 2 for c, r in spots)
        names = set()
        # The chosen one picks its place first, then the most crowded
        for i in sorted(range(len(spots)), key=lambda i: (satellites[i][0] == chosen, crowd(i)), reverse=True):
            name, (c, r), n = satellites[i][0], spots[i], len(satellites[i][0])
            beside = ((c + 1, r), (c - n, r), (c + 1, r + 1), (c + 1, r - 1), (c - n, r + 1), (c - n, r - 1),
                      (c + 2, r), (c - n - 1, r))
            order = sorted(range(len(beside)), key=lambda side: side != self.sides.get(name))
            free = [(side, [(beside[side][0] + k, beside[side][1]) for k in range(n)]) for side in order
                    if 0 <= beside[side][0] <= self.w - n and 0 <= beside[side][1] < self.h]
            # Not over anything; else over the tail; else over an arrow. Never over a marker or another name.
            for avoid in (used | names | set(behind), used | names, set(spots) | names):
                side, cells = next((f for f in free if not avoid.intersection(f[1])), (None, None))
                if cells:
                    self.sides[name] = side
                    names.update(cells)
                    for (x, y), char in zip(cells, name):
                        out[y][x] = char, colors[i]
                    break
        return out
