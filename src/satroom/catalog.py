"""Last captures from the public catalogs, and the "when next?" logic for satellites with a repeat cycle."""
import math
import re
import urllib.parse
from dataclasses import dataclass, field
from typing import List

from . import station
from .common import DAY, MIN, Job, Problem, fetch_json, iso, parse_time

SAME_PASS = 20 * MIN  # records this close together came from one overpass
SAME_SLOT = 30 * MIN  # how closely a repeat visit must match
STAC = "https://earth-search.aws.element84.com/v1/search"
CMR = "https://cmr.earthdata.nasa.gov/search/granules.json"


@dataclass
class Pass:
    sat: str
    time: float
    clouds: List[float] = field(default_factory=list)


@dataclass
class Next:
    sat: str
    time: float
    dark: bool = False  # nothing until then because the winter sun is too low


def sat_name(platform):
    name = re.sub(r"^sentinel-(\d)([a-z])$", lambda m: f"Sentinel-{m[1]}{m[2].upper()}", platform)
    return re.sub(r"^landsat-", "Landsat ", name)


def _gather(records):
    """(satellite, time, cloud) records -> passes, newest first"""
    passes = []
    for sat, t, cloud in sorted(records, key=lambda r: -r[1]):
        same = next((p for p in passes if p.sat == sat and abs(p.time - t) < SAME_PASS), None)
        if not same:
            same = Pass(sat, t)
            passes.append(same)
        if cloud is not None:
            same.clouds.append(float(cloud))
    return passes


def sun_height(t, lat, lng):
    """Height of the sun above the horizon in degrees, good to a fraction of a degree"""
    d = t / DAY - 10957.5  # days since noon on 1 Jan 2000
    g = math.radians(357.529 + 0.98560028 * d)
    lon = math.radians(280.459 + 0.98564736 * d + 1.915 * math.sin(g) + 0.02 * math.sin(2 * g))
    tilt = math.radians(23.439)
    ra = math.atan2(math.cos(tilt) * math.sin(lon), math.cos(lon))
    dec = math.asin(math.sin(tilt) * math.sin(lon))
    hour = math.radians((280.46062 + 360.98564737 * d + lng) % 360) - ra
    a = math.radians(lat)
    return math.degrees(math.asin(math.sin(a) * math.sin(dec) + math.cos(a) * math.cos(dec) * math.cos(hour)))


def predict(passes, mission, now, lat, lng):
    """(next, pending): the soonest repeat visit still to come, and one that should have
    happened but isn't in the catalog yet. Either can be None."""
    def sun(t):
        return sun_height(t, lat, lng) if mission.min_sun else 90
    cycle, lag = mission.cycle * DAY, mission.lag * DAY
    tracks = []
    for p in passes:  # newest first, so each track keeps its latest visit
        offs = [(t.time - p.time) % cycle for t in tracks if t.sat == p.sat]
        if not any(min(off, cycle - off) < SAME_SLOT for off in offs):
            tracks.append(p)
    soonest = pending = None
    newest = passes[0].time if passes else 0
    for track in tracks:
        slot = track.time + cycle
        need = mission.min_sun or 0
        skipped = []  # sun height at each visit that brought nothing
        while slot <= now:
            if sun(slot) >= need:
                if now - slot >= lag:
                    skipped.append(sun(slot))
                elif slot > newest and (not pending or slot > pending.time):
                    pending = Next(track.sat, slot)
            slot += cycle
        if len(skipped) >= 2:
            # Stopped while the sun was only just high enough? Wait until it is higher than that.
            # Otherwise this is no longer a regular visit.
            top = max(skipped)
            if not mission.min_sun or top > mission.min_sun + 4:
                continue
            need = top + 0.1
        # In polar winter, carry on to the first visit with enough sun
        dark = sun(slot) < need
        limit = now + 370 * DAY
        while slot < limit and sun(slot) < need:
            slot += cycle
        if slot < limit and (not soonest or slot < soonest.time):
            soonest = Next(track.sat, slot, dark)
    return soonest, pending


# ---------- Catalogs ----------
def _stac(mission, lat, lng, start, end, limit):
    answer = fetch_json(STAC, service="Catalog", body={
        "collections": [mission.collection],
        "intersects": {"type": "Point", "coordinates": [lng, lat]},
        "datetime": f"{iso(start) if start else '..'}/{iso(end)}",
        "limit": limit,
        "sortby": [{"field": "properties.datetime", "direction": "desc"}],
        "fields": {"include": ["id", "properties.datetime", "properties.platform", "properties.eo:cloud_cover"],
                   "exclude": ["assets", "links", "geometry"]},
    })
    if not isinstance(answer.get("features"), list):
        raise Problem("Catalog unreadable")
    found = [f["properties"] for f in answer["features"]]
    return _gather([(sat_name(p["platform"]), parse_time(p["datetime"]), p.get("eo:cloud_cover"))
                    for p in found if re.fullmatch(mission.platforms, p.get("platform") or "")])


def _cmr(product, lat, lng, start, end, limit):
    query = urllib.parse.urlencode({
        "short_name": product, "point": f"{lng},{lat}",
        "temporal": f"{iso(start) if start else ''},{iso(end)}",
        "sort_key": "-start_date", "page_size": limit,
    })
    entries = fetch_json(f"{CMR}?{query}", service="Catalog").get("feed", {}).get("entry")
    if not isinstance(entries, list):
        raise Problem("Catalog unreadable")
    return entries


def _nasa(mission, lat, lng, start, end, limit):
    jobs = [Job(_cmr, p, lat, lng, start, end, limit) for p in (mission.product, mission.confirm) if p]
    passes = _gather([(mission.name, parse_time(g["time_start"]), g.get("cloud_cover")) for g in jobs[0].result()])
    if not mission.confirm:
        return passes
    exact = [parse_time(g["time_start"]) for g in jobs[1].result() if g.get("polygons")]  # the rest claim the whole world
    return [p for p in passes if any(abs(t - p.time) < 10 * MIN for t in exact)]


def lookup(mission, lat, lng, now):
    """The last few cycles of captures. If there are none, the last few before captures stopped."""
    if mission.station:
        return station.lookup(mission, lat, lng, now, _cmr, _gather)
    search = _nasa if mission.product else _stac
    span = (3 * mission.cycle + mission.lag) * DAY
    recent = search(mission, lat, lng, now - span, now, 400 if mission.product else 250)
    if recent:
        return recent
    latest = search(mission, lat, lng, None, now, 50 if mission.product else 5)
    if not latest:
        return []
    t = latest[0].time
    return search(mission, lat, lng, t - span, t + MIN, 400 if mission.product else 250)


@dataclass
class Row:
    """What is known about one mission at one place"""
    mission: object
    last: object = None
    next: object = None
    pending: object = None
    none: str = ""  # why there is no next date
    error: str = ""


def check(mission, lat, lng, now):
    try:
        passes = lookup(mission, lat, lng, now)
        last = passes[0] if passes else None
        if mission.station:
            time, why = station.predict(mission, lat, lng, now)
            return Row(mission, last, Next(mission.plan_word, time) if time else None, none=why)
        return Row(mission, last, *predict(passes, mission, now, lat, lng))
    except Problem as e:
        return Row(mission, error=str(e))
    except Exception:  # a catalog that changed its answers should cost one row, not the whole list
        return Row(mission, error="Catalog unreadable")
