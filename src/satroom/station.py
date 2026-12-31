"""ECOSTRESS, EMIT and GEDI ride on the International Space Station (ISS), whose track never repeats exactly.

Last: NASA's catalog (CMR). Next: only what the teams' own recording plans say (see plans.py).
The ISS orbit gives the exact minute, and weeds out catalog boxes that were not really scanned at the spot.
"""
import math
import re
import threading
from datetime import datetime, timezone

from .common import DAY, MIN, Problem, km_between, note, parse_time
from .orbits import ISS, get_orbit
from .plans import get_plans

BACK = 28 * DAY  # running the orbit backwards stays within about 12 km for this long
TILT = 51.63  # the ISS never goes further north or south than this


class Once:
    """Shared by the three instruments, but only fetched once"""

    def __init__(self, get, otherwise, what):
        self.get, self.value, self.what = get, otherwise, what
        self.lock, self.done = threading.Lock(), False

    def __call__(self):
        with self.lock:
            if not self.done:
                self.done = True
                try:
                    self.value = self.get()
                except Exception as e:  # only costs the next date, not the last one
                    note(f"{self.what}: {e if isinstance(e, Problem) else 'unexpected answer'}")
            return self.value


iss_orbit = Once(lambda: get_orbit("the ISS", ISS), None, "ISS orbit")
plans = Once(get_plans, {}, "Recording plans")


def covers(ring, lat, lng):
    """Is the spot inside a planned scene? ring is lng, lat, lng, lat, ..."""
    # Keep the corners together when the scene crosses the date line, then bring the whole scene to the spot's side
    first = ring[0]
    xs = [x - 360 * round((x - first) / 360) for x in ring[::2]]
    shift = 360 * round((sum(xs) / len(xs) - lng) / 360)
    corners = [(x - shift, y) for x, y in zip(xs, ring[1::2])]
    inside = False
    for (xi, yi), (xj, yj) in zip(corners, corners[-1:] + corners[:-1]):
        if (yi > lat) != (yj > lat) and lng < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            inside = not inside
    return inside


def closest(orbit, lat, lng, guess, step):
    """(time, km) of the closest approach, starting from a guess that is less than `step` off"""
    def far(t):
        try:
            return km_between(orbit.below(t), (lat, lng))
        except Problem:
            return math.inf
    best, distance = guess, far(guess)
    while step > 0.2:
        for t in (best - step, best + step):
            d = far(t)
            if d < distance:
                best, distance = t, d
        step /= 2
    return best, distance


def predict(mission, lat, lng, now):
    """(time, ''), or (None, why there is no date)"""
    if abs(lat) > TILT + mission.reach / 111:
        return None, "Outside ISS coverage"
    if mission.no_next:
        return None, mission.no_next[1]
    plan = plans().get(mission.id)
    if not plan or plan["until"] < now:
        return None, f"{mission.plan} unavailable"
    orbit = iss_orbit()
    found = None
    for start, end, *ring in plan["scenes"]:
        if end < now or (found and start > found) or not covers(ring, lat, lng):
            continue
        t = start
        if orbit:  # a scene can last several minutes; the orbit tells when the station is closest
            t = min(end, max(start, closest(orbit, lat, lng, (start + end) / 2, max(MIN, (end - start) / 2))[0]))
        if t > now and (not found or t < found):
            found = t
    if found:
        return found, ""
    until = datetime.fromtimestamp(plan["until"], timezone.utc).astimezone()
    return None, f"{mission.plan} ends {MONTHS[until.month - 1]} {until.day}"


MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def quarter_time(granule, lat):
    """GEDI is listed by quarter orbit, counted from the southernmost point. Good to about 2 minutes."""
    start, end = parse_time(granule["time_start"]), parse_time(granule["time_end"])
    m = re.search(r"_O\d+_0([1-4])_", granule["title"])
    if not m:
        return start
    ratio = math.sin(math.radians(lat)) / math.sin(math.radians(TILT))
    angle = math.degrees(math.asin(max(-1, min(1, ratio))))
    return start + (angle + 90 if int(m[1]) <= 2 else 270 - angle) / 360 * (end - start)


def scanned(granule, mission, lat, lng, orbit):
    """The orbit shows whether a box that contains the spot was really scanned there"""
    start, end = parse_time(granule["time_start"]), parse_time(granule["time_end"])
    if not orbit or abs(start - orbit.epoch) > BACK:
        return True
    t, km = closest(orbit, lat, lng, (start + end) / 2, MIN)
    return km <= mission.reach + 10 and start - 20 < t < end + 20


def lookup(mission, lat, lng, now, search, gather):
    granules = search(mission.product, lat, lng, None, now, 100 if mission.boxes else 20)
    if mission.boxes:
        orbit = iss_orbit()
        granules = [g for g in granules if scanned(g, mission, lat, lng, orbit)]
    return gather([("ISS", quarter_time(g, lat) if mission.quarters else parse_time(g["time_start"]), g.get("cloud_cover"))
                   for g in granules])
