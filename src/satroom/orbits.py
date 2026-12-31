"""Where a satellite is, worked out from its published orbit."""
import math
import re
import time

from sgp4.api import Satrec

from .common import DAY, HOUR, Problem, fetch, fetch_json, load, save


class Orbit:
    def __init__(self, lines, number):
        rows = [line.strip() for line in lines.splitlines()]
        one, two = (next((r for r in rows if r.startswith(f"{n} {number}")), None) for n in (1, 2))
        if not one or not two:
            raise Problem("Unexpected orbit answer")
        self.sat = Satrec.twoline2rv(one, two)
        self.epoch = (self.sat.jdsatepoch - 2440587.5 + self.sat.jdsatepochF) * DAY
        self.half = math.pi / self.sat.no_kozai * 60  # seconds for half an orbit

    def position(self, t):
        """The point straight below, and the height: (lat, lng, km)"""
        days, rest = divmod(t, DAY)
        error, (x, y, z), _ = self.sat.sgp4(2440587.5 + days, rest / DAY)
        if error:
            raise Problem("Couldn't work out the position")
        # Turn with the Earth (Greenwich sidereal time)
        c = (t / DAY + 2440587.5 - 2451545.0) / 36525
        turn = math.radians(((67310.54841 + (876600 * 3600 + 8640184.812866) * c
                              + 0.093104 * c * c - 6.2e-6 * c ** 3) / 240) % 360)
        lng = (math.degrees(math.atan2(y, x) - turn) + 180) % 360 - 180
        # The Earth isn't quite a ball (WGS 84)
        a, e2, r = 6378.137, 0.00669437999014, math.hypot(x, y)
        lat = math.atan2(z, r)
        for _ in range(6):
            n = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)
            lat = math.atan2(z + e2 * n * math.sin(lat), r)
        n = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)
        height = r / math.cos(lat) - n if abs(math.cos(lat)) > 0.01 else abs(z) / abs(math.sin(lat)) - n * (1 - e2)
        return math.degrees(lat), lng, height

    def below(self, t):
        return self.position(t)[:2]


# ---------- Which satellites. Numbers, and which still work: checked December 2026 ----------
SATELLITES = {
    "Sentinel-1C": 62261, "Sentinel-1D": 66315,  # 1A retired in June 2026
    "Sentinel-2A": 40697, "Sentinel-2B": 42063, "Sentinel-2C": 60989,
    "Landsat 8": 39084, "Landsat 9": 49260,
    "NISAR": 65053, "SWOT": 54754,
}
ISS = 25544
RIDERS = ["ECOSTRESS", "EMIT", "GEDI"]
CARRIES = {  # short enough to go under a small globe
    "Sentinel-1C": "C-band SAR", "Sentinel-1D": "C-band SAR",
    "Sentinel-2A": "Optical", "Sentinel-2B": "Optical", "Sentinel-2C": "Optical",
    "Landsat 8": "Optical, thermal", "Landsat 9": "Optical, thermal",
    "NISAR": "L-band SAR", "SWOT": "Ka-band radar", "ISS": " ".join(RIDERS),
}
NAMES = ("Landsat, Sentinel-1, Sentinel-2, NISAR, SWOT, ECOSTRESS, EMIT, GEDI, ISS, "
         "or one satellite, such as Landsat 9")


def everything():
    """[(name, number)], the space station last"""
    return [*SATELLITES.items(), ("ISS", ISS)]


def find(name):
    """The satellites meant by a name: [(name, number, instrument on board or None)]. Empty if it isn't known."""
    def key(s):
        return re.sub(r"[^a-z0-9]", "", s.lower())
    k = re.sub(r"^s(?=[12][a-d]?$)", "sentinel", key(name))
    k = {"landsat89": "landsat"}.get(k, k)
    for rider in RIDERS:
        if key(rider) == k:
            return [("ISS", ISS, rider)]
    if k in ("iss", "spacestation", "internationalspacestation"):
        return [("ISS", ISS, None)]
    exact = [(n, i, None) for n, i in SATELLITES.items() if key(n) == k]
    if exact or k not in ("landsat", "sentinel1", "sentinel2"):
        return exact
    return [(n, i, None) for n, i in SATELLITES.items() if key(n).startswith(k)]


# ---------- Orbits, kept for 6 hours ----------
def _celestrak(number):
    return fetch(f"https://celestrak.org/NORAD/elements/gp.php?CATNR={number}&FORMAT=TLE", timeout=4)


def _backup(number):
    # The first has the wrong entry for the space station, so that one is asked elsewhere
    url = (f"https://api.wheretheiss.at/v1/satellites/{number}/tles" if number == ISS
           else f"https://tle.ivanstanojevic.me/api/tle/{number}")
    o = fetch_json(url, timeout=12)
    return f"{o.get('line1')}\n{o.get('line2')}"


def _usable(lines, number, now):
    orbit = Orbit(lines, number)
    if orbit.epoch > now + HOUR:
        raise Problem("Orbit is dated in the future")
    if now - orbit.epoch > 14 * DAY:
        raise Problem("Orbit is over 2 weeks old")
    return orbit


def get_orbit(name, number):
    now = time.time()
    file = f"orbit-{number}.json"
    old = load(file)
    if old.get("lines") and now - old.get("got", 0) < 6 * HOUR:
        try:
            return _usable(old["lines"], number, now)
        except Problem:
            pass
    down = load("celestrak.json").get("down", 0)  # if it didn't answer lately, don't wait for it again
    for source in ([] if now - down < 6 * HOUR else [_celestrak]) + [_backup]:
        try:
            lines = source(number)
            orbit = _usable(lines, number, now)
            save(file, {"lines": lines, "got": now})
            return orbit
        except Problem:
            if source is _celestrak:
                save("celestrak.json", {"down": now})
    if old.get("lines"):
        try:
            return _usable(old["lines"], number, now)
        except Problem:
            pass
    raise Problem(f"Couldn't get the orbit of {name}. Are you online?")
