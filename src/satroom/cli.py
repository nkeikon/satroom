"""The command: satroom Tokyo"""
import math
import os
import re
import sys
import time

from . import __version__
from .catalog import check
from .common import DAY, MIN, Job, Problem
from .earth import (AMBER, BOLD, PLAIN, SCAN, SOFT, Globe, Screen, beside, noise, paint, plain, settle, show, text,
                    title, use_panel, window)
from .keys import Keys, light_background
from .missions import MISSIONS
from .orbits import CARRIES, NAMES, RIDERS, everything, find, get_orbit
from .oval import TAIL, Oval
from .places import degrees, find_place, nearest, region
from .times import Clock, relative

USAGE = f"""Usage: satroom                          where all satellites are now, and choose one
       satroom <place name>             last and next capture
       satroom <place>, <state or country>
       satroom <latitude> <longitude>
       satroom --sat <satellite>        where this one is now

  --details   sensors, resolution, clouds and exact satellites, as text
  --still     no animation
  --version

Satellites: {NAMES}"""

WIDE = 52  # the list, all columns together
COL = (12, 17)


class Settings:
    def __init__(self, flags):
        self.cols, self.rows = window()
        self.color = self.cols > 0 and not os.environ.get("NO_COLOR") and os.environ.get("TERM") != "dumb"
        self.picture = self.color and self.cols >= 80 and self.rows >= 24
        self.moving = self.picture and "--still" not in flags
        use_panel(self.picture and light_background())


# ---------- Last and next ----------
def entry(row, clock):
    """Two lines for one mission: how long, and the date"""
    name = text(row.mission.name.ljust(COL[0]), BOLD)
    if row.error or not row.last:
        why = (f"Couldn't check ({row.error})" if row.error else row.none if row.none == "Outside ISS coverage"
               else row.mission.empty.split(".")[0])
        return [name + text(why[:WIDE - COL[0]], SOFT), []]
    later = relative(row.next.time) if row.next else no_date(row)
    return [
        name + text(relative(row.last.time).ljust(COL[1])) + text(later, SCAN if row.next else SOFT),
        text(" " * COL[0] + clock.date(row.last.time, short=True).ljust(COL[1])
             + (clock.date(row.next.time, short=True) if row.next else row.none), SOFT),
    ]


def no_date(row):
    if row.mission.no_next:
        return row.mission.no_next[0]
    return "No official date" if row.mission.station else "No regular acquisitions"


def timetable(words, settings):
    place = Job(find_place, words)
    jobs, clock = [], None
    settled = {}  # mission number: (its two lines, when they arrived)
    found = 0.0  # when the place was known
    globe = Globe(46 if settings.cols >= 46 + 2 + WIDE else 26) if settings.picture else None

    def begin():
        nonlocal clock, jobs
        spot = place.result()
        clock = Clock(spot.zone)
        now = time.time()
        jobs = [Job(check, m, spot.lat, spot.lng, now) for m in MISSIONS]
        return spot

    def panel(spot, t):
        since = t - found
        lines = [settle(line, since / 0.7) for line in title(spot.short, WIDE)]
        lines += [settle(text(spot.line(WIDE)[:WIDE]), since / 0.7), [],
                  text(" " * COL[0] + "Last".ljust(COL[1]) + "Next", SOFT)]
        for i, mission in enumerate(MISSIONS):
            if i not in settled and not jobs[i].is_alive():
                settled[i] = entry(jobs[i].result(), clock), t if t < math.inf else 0
            if i in settled:
                lines += [settle(line, (t - settled[i][1]) / 0.5) for line in settled[i][0]]
            else:
                lines += [text(mission.name.ljust(COL[0]), BOLD) + noise(9) + text(" " * (COL[1] - 9)) + noise(9), []]
        lines.append(text(clock.note(WIDE), SOFT))
        if spot.also(WIDE):
            lines.append(text(spot.also(WIDE), SOFT))
        return lines

    def final(spot):
        return beside(globe.draw(at=(spot.lat, spot.lng), label=spot.short), panel(spot, math.inf))

    if settings.moving:
        with Screen() as screen:
            screen.play(lambda t: globe.draw(reveal=0, glint=t / 0.35), lambda t: not place.is_alive())
            spot = begin()
            globe.face(spot.lat, spot.lng)
            found = screen.time()

            def picture(t):
                since = t - found
                marker = dict(at=(spot.lat, spot.lng), label=spot.short, spread=max(0, 1 - (since - 0.3) / 0.9),
                              bright=since > 1.2 and int(since / 0.4) % 2 == 1) if since > 0.3 else {}
                # The scan line takes a short rest between sweeps
                return beside(globe.draw(reveal=since / 0.7, scan=int(since / 0.07) % (globe.h + 8), glint=t / 0.35, **marker),
                              panel(spot, t))

            screen.play(picture, lambda t: len(settled) == len(MISSIONS)
                        and t > max(3, found + 2, *(at + 0.6 for _, at in settled.values())))
            screen.draw(final(spot))
    else:
        spot = begin()
        for job in jobs:
            job.join()
        if settings.picture:
            globe.face(spot.lat, spot.lng)
            show(final(spot))
        else:
            print(f"\n{plain(panel(spot, math.inf)[2:])}\n")
    return [job.result() for job in jobs]


def details(words, settings):
    def out(s, color=PLAIN):
        return paint(text(s, color)) if settings.color else s
    spot = find_place(words)
    clock = Clock(spot.zone)
    now = time.time()
    rows = [job.result() for job in [Job(check, m, spot.lat, spot.lng, now) for m in MISSIONS]]

    def line(a, b, c, fa=PLAIN, fb=PLAIN, fc=PLAIN):
        print(f"  {out(a.ljust(14), fa)}{out(b.ljust(24), fb)}{out(c, fc)}".rstrip())
    print(f"\n  {out(spot.names[0], BOLD)}  {out(spot.at, SOFT)}\n")
    line("", "Last", "Next", SOFT, SOFT, SOFT)
    for row in rows:
        m = row.mission
        if row.error:
            line(m.name, f"Couldn't check ({row.error})", "", BOLD, SOFT)
        elif not row.last:
            line(m.name, row.none if row.none == "Outside ISS coverage" else m.empty, "", BOLD, SOFT)
        else:
            coming = row.next
            line(m.name, relative(row.last.time), relative(coming.time) if coming else no_date(row), BOLD, BOLD,
                 AMBER if coming else SOFT)
            line("", clock.date(row.last.time), clock.date(coming.time) if coming else row.none, SOFT, SOFT, SOFT)
            line("", row.last.sat, coming.sat if coming else "", SOFT, SOFT, SOFT)
        notes = [f"{m.sensor}. {m.resolution}"]
        if row.last and m.optical and row.last.clouds:
            notes.append(f"Scene cloud cover: {sum(row.last.clouds) / len(row.last.clouds):.0f}%")
        if row.pending:
            notes.append(f"{row.pending.sat}: expected {clock.date(row.pending.time)}, not yet published")
        if row.next and getattr(row.next, "dark", False):
            notes.append(m.low_sun)
        for n in notes:
            print(f"  {out(n, SOFT)}")
        print()
    print(f"  {out(clock.note(90), SOFT)}")
    if spot.also(90):
        print(f"  {out(spot.also(90), SOFT)}")
    print()
    return rows


# ---------- Where a satellite is now ----------
FLIGHT = 5  # seconds that the last half orbit takes on the screen
REPLAY, REPLAY_TIME = 10 * MIN, 3  # with all satellites: the last 10 minutes, shown in 3 seconds
SETTLE = 1.2  # seconds until the dust behind the satellites is gone


def where_now(words, settings):
    asked = find(words)
    if not asked:
        raise Problem(f'No satellite called "{words[:60]}". Try: {NAMES}')
    one, gap, clock = len(asked) == 1, 2, Clock()
    room = settings.cols - 27 if one else (settings.cols - gap * (len(asked) - 1)) // len(asked)
    width = min(46, room, 2 * (settings.rows - (1 if one else 10))) // 2 * 2
    space = 80 if not settings.picture else settings.cols - width - gap if one else width
    globes = [Globe(width) for _ in asked] if settings.picture else []
    jobs = [Job(get_orbit, "the ISS" if name == "ISS" else name, number) for name, number, _ in asked]

    def caption(i, t):
        name, _, rider = asked[i]
        lat, lng, km = orbits[i].position(t)
        old = int((time.time() - orbits[i].epoch) // DAY)
        over, city = region(lat, lng), nearest(lat, lng)
        near = ""
        if city:
            away = f"{city.away} from {city.city}"
            options = ([] if city.country == over else [f"{away}, {city.country}"]) + [away, f"near {city.city}"]
            near = next((o for o in options if len(o) <= space), "")
        return [
            text(name, AMBER),
            *([text(f"carries {rider}")] if rider else []),
            text(clock.day(t)),
            text(clock.second(t)),
            text(time.strftime("%H:%M:%S UTC", time.gmtime(t)), SOFT),
            *([text(f"Orbit data {old} days old", SOFT)] if old >= 3 else []),
            text(f"{km:.0f} km above Earth"),
            text(degrees(lat, lng)),
            text((f"Over {over}" if len(over) + 5 <= space else over)[:space]),
            text(near),  # always a line, so that the picture keeps its height
        ]

    def draw(shown, glint=None):
        whole = None
        for i, globe in enumerate(globes):
            earth = globe.draw(glint=glint, trail=[p for t, p in trails[i] if t <= shown], icon="█━◆━█",
                               at=orbits[i].below(shown), label=asked[i][0])
            part = beside(earth, [[], [], []] + caption(i, shown)) if one else earth + caption(i, shown)
            whole = beside(whole, part, gap) if whole else part
        return whole

    def aim(end):
        for globe, orbit in zip(globes, orbits):
            globe.face(*orbit.below(end), tilt=1)
        return [[(t, o.below(t)) for t in (end - o.half + 15 * n for n in range(int(o.half // 15) + 1))] for o in orbits]

    if settings.moving:
        with Screen() as screen:
            def waiting(t):
                whole = globes[0].draw(glint=t / 0.35)
                for globe in globes[1:]:
                    whole = beside(whole, globe.draw(glint=t / 0.35), gap)
                return whole
            screen.play(waiting, lambda t: not any(j.is_alive() for j in jobs))
            orbits = [j.result() for j in jobs]
            end = time.time() + FLIGHT
            trails = aim(end)
            screen.play(lambda t: draw(end - max(0, end - time.time()) / FLIGHT * orbits[0].half, t / 0.35),
                        lambda t: time.time() >= end)
            screen.draw(draw(end))
        return
    orbits = [j.result() for j in jobs]
    now = time.time()
    if settings.picture:
        trails = aim(now)
        show(draw(now))
    else:
        print("\n" + "\n\n".join(plain(caption(i, now)).rstrip() for i in range(len(asked))) + "\n")


# ---------- satroom, without anything else ----------
def layout(cols, rows):
    """(width of the map, which list goes under it), or None if the window is too small.
    Lists: 'two' and 'one' (columns) say everything; 'short' has no room for the sensors."""
    fits = {}
    for kind, needs, lines in (("two", 126, 5), ("one", 80, 10), ("short", 78, 5)):
        width = min(cols - 1, 4 * (rows - lines - 4), 180) // 4 * 4
        if cols >= needs and width >= 60:
            fits[kind] = width
    if not fits:
        return None
    # The sensors are worth a slightly smaller map
    return next((width, kind) for kind, width in fits.items() if width >= 0.8 * max(fits.values()))


def short_name(name):
    return name.replace("Sentinel-", "S").replace("Landsat ", "L")


def shorten(over, width):
    if len(over) > width:
        over = over.replace("North ", "N ").replace("South ", "S ")
    return over if len(over) <= width else over[:width - 1] + "…"


class Everything:
    """satroom, without anything else: all satellites on one map"""

    def __init__(self):
        self.sats, self.clock = everything(), Clock()
        self.jobs = [Job(get_orbit, "the ISS" if name == "ISS" else name, number) for name, number in self.sats]
        self.orbits, self.chosen, self.map = [None] * len(self.sats), None, None

    def ready(self):
        return not any(job.is_alive() for job in self.jobs)

    def land(self):
        """One missing orbit shouldn't hide the others"""
        for i, job in enumerate(self.jobs):
            try:
                self.orbits[i] = job.result()
            except Problem:
                pass
        if not any(self.orbits):
            raise Problem("Couldn't get any orbits. Are you online?")

    def fit(self, cols, rows):
        size = layout(cols, rows)
        if size:
            width, self.kind = size
            self.map = Oval(width) if not self.map or self.map.w != width else self.map
            self.wide = min(cols - 1, 180)
        return bool(size)

    def choose(self, step):
        """Go to the next one that has an orbit"""
        flying = [i for i, orbit in enumerate(self.orbits) if orbit]
        if self.chosen is None:
            self.chosen = flying[0 if step > 0 else -1]
        else:
            self.chosen = flying[(flying.index(self.chosen) + step) % len(flying)]

    def when(self, t):
        return f"{self.clock.day(t)}, {self.clock.second(t)}, {time.strftime('%H:%M:%S UTC', time.gmtime(t))}"

    def row(self, i, t, width):
        name, orbit = self.sats[i][0], self.orbits[i]
        chosen = i == self.chosen
        line = text("› " if chosen else "  ", AMBER) + text(short_name(name).ljust(6), AMBER)
        color = BOLD if chosen else PLAIN
        if self.kind != "short":
            line += text(CARRIES[name].ljust(20), color)
        if orbit:
            lat, lng = orbit.below(t)
            line += text(degrees(lat, lng).ljust(18), color)
            line += text(shorten(region(lat, lng), width - len(line) - 1), color or SOFT)
        else:
            line += text("No orbit data", SOFT)
        return line + text(" " * (width - len(line)))

    def note(self, t):
        if self.chosen is not None:
            name, orbit = self.sats[self.chosen][0], self.orbits[self.chosen]
            carries = ", ".join(RIDERS) if name == "ISS" else CARRIES[name]
            return text(f"  {name}: {carries}, {orbit.position(t)[2]:.0f} km above Earth", AMBER)
        return text(f"  ISS carries {', '.join(RIDERS)}", SOFT) if self.kind == "short" else []

    def picture(self, t, hint="", dust=0, since=math.inf):
        """dust: length of the tail behind every satellite, in dots, while they fly in.
        since: seconds since the list began to turn from Matrix letters into text, one satellite after the other"""
        def listed(i, width):
            return settle(self.row(i, t, width), (since - 0.2 * i) / 0.9)

        def back(orbit):
            return (orbit.below(t - 8 * n) for n in range(120))
        flying = [(short_name(name), orbit.below(t), self.map.heading(orbit.below(t - 25), orbit.below(t + 25)))
                  for (name, _), orbit in zip(self.sats, self.orbits) if orbit]
        if self.chosen is None:
            chosen, tails, longest = None, [back(orbit) for orbit in self.orbits if orbit], dust
        else:
            chosen, tails, longest = short_name(self.sats[self.chosen][0]), [back(self.orbits[self.chosen])], TAIL
        side = text(" " * ((self.wide - self.map.w) // 2))
        lines = [side + line for line in self.map.draw(flying, chosen, tails, longest)] + [[]]
        if self.kind == "one":
            lines += [listed(i, 79) for i in range(len(self.sats))]
        else:
            half = self.wide // 2
            middle = (len(self.sats) + 1) // 2
            lines += [listed(i, half) + (listed(i + middle, half) if i + middle < len(self.sats) else [])
                      for i in range(middle)]
        return lines + [self.note(t), text(f"  {self.when(t)}" if not hint else f"  {hint}", SOFT)]

    def as_text(self, t):
        lines = []
        for (name, _), orbit in zip(self.sats, self.orbits):
            lat, lng = orbit.below(t) if orbit else (0, 0)
            where = f"{degrees(lat, lng):<20}{region(lat, lng)}" if orbit else "No orbit data"
            carries = ", ".join(RIDERS) if name == "ISS" else CARRIES[name]
            lines.append(f"{name:<13}{carries:<23}{where}".rstrip())
        return "\n".join(lines) + f"\n\n{self.when(t)}"


def all_now(settings):
    view = Everything()
    if not settings.picture or not view.fit(settings.cols, settings.rows):
        view.land()
        print(f"\n{view.as_text(time.time())}\n")
        return
    if not settings.moving:
        view.land()
        show(view.picture(time.time()))
        return
    with Screen() as screen:
        screen.play(lambda t: view.picture(time.time(), since=0), lambda t: view.ready())
        view.land()
        start = time.time()
        end = start + REPLAY_TIME
        screen.play(lambda t: view.picture(end - max(0, end - time.time()) / REPLAY_TIME * REPLAY, dust=TAIL,
                                           since=time.time() - start), lambda t: time.time() >= end)
        screen.play(lambda t: view.picture(time.time(), dust=TAIL * (1 - (time.time() - end) / SETTLE)),  # and it settles
                    lambda t: time.time() >= end + SETTLE)
        if sys.stdin.isatty():
            explore(view, screen)
        if view.map:
            screen.draw(view.picture(time.time()))


def explore(view, screen):
    """Stay open, so that a satellite can be chosen"""
    fits, drawn = True, None
    with Keys() as keys:
        while True:
            if window() != screen.size:  # everything on the screen has moved: start again at the top
                screen.clear()
                fits, drawn = view.fit(*screen.size), None
            now = int(time.time())
            if drawn != (now, view.chosen):
                drawn = now, view.chosen
                hint = f"{view.when(now)}   ↑↓ choose a satellite   q done"
                screen.draw(view.picture(now, hint) if fits else [text("Make the window larger, or press q"[:screen.size[0] - 1])])
            for key in keys.read(0.1):
                if key == "quit":
                    if not fits:
                        view.map = None
                    return
                if fits:
                    view.choose(1 if key == "on" else -1)


def run(args):
    flags = {a for a in args if re.match(r"--?[a-zA-Z]", a)}
    words = " ".join(a for a in args if a not in flags).strip()
    if flags & {"--help", "-h"}:
        print(USAGE)
        return 0
    if flags & {"--version", "-V"}:
        print(f"satroom {__version__}")
        return 0
    unknown = sorted(flags - {"--details", "--still", "--sat"})
    if unknown:
        raise Problem(f"Unknown option {unknown[0]}\n{USAGE}")
    settings = Settings(flags)
    if not words or ("--sat" in flags and words.lower() == "all"):
        if "--details" in flags:
            raise Problem("--details needs a place, such as: satroom Tokyo --details")
        all_now(settings)
        return 0
    if "--sat" in flags:
        where_now(words, settings)
        return 0
    rows = (details if "--details" in flags else timetable)(words, settings)
    return 1 if any(row.error for row in rows) else 0


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    if sys.platform == "win32":
        os.system("")  # turns on colors in older Windows consoles
    try:
        code = run(sys.argv[1:])
    except Problem as e:
        print(e, file=sys.stderr)
        code = 1
    except KeyboardInterrupt:
        code = 130
    except BrokenPipeError:  # for example: satroom Tokyo | head
        sys.stdout = open(os.devnull, "w")
        code = 0
    sys.exit(code)
