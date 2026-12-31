"""Names for coordinates, without asking a service, and coordinates for names."""
import json
import re
import unicodedata
import urllib.parse
from dataclasses import dataclass, field
from functools import lru_cache
from typing import List, Optional

from .common import DATA, Job, Problem, fetch_json, km_between, printable


@lru_cache(None)
def _cities():
    rows = [line.split("\t") for line in (DATA / "places.tsv").read_text("utf-8").splitlines()]
    return [(float(lat), float(lng), city, state, country) for city, state, country, lat, lng in rows]


@lru_cache(None)
def _regions():
    data = json.loads((DATA / "regions.json").read_text("utf-8"))
    return data["names"], [index for index, count in data["runs"] for _ in range(count)]


def region(lat, lng):
    """Country or sea, to the nearest degree"""
    names, grid = _regions()
    return names[grid[max(0, min(179, int(90 - lat))) * 360 + int((lng + 180) % 360) % 360]]


@dataclass
class Near:
    city: str
    state: str
    country: str
    km: float

    @property
    def away(self):
        return "under 1 km" if self.km < 1 else f"{self.km:.0f} km"


def nearest(lat, lng):
    """The nearest listed city within 300 km, or None"""
    found = [(km_between((lat, lng), (c[0], c[1])), c) for c in _cities() if abs(c[0] - lat) < 2.8]
    if not found:
        return None
    km, (_, _, city, state, country) = min(found, key=lambda f: f[0])
    return Near(city, "" if state == city else state, country, km) if km <= 300 else None


def degrees(lat, lng):
    return f"{abs(lat):.1f}° {'S' if lat < 0 else 'N'}, {abs(lng):.1f}° {'W' if lng < 0 else 'E'}"


@dataclass
class Place:
    lat: float
    lng: float
    short: str  # for the big letters and the marker
    names: List[str]  # from long to short, for the line under the big letters
    zone: Optional[str] = None
    others: List[str] = field(default_factory=list)  # where else there is a town with this name

    @property
    def at(self):
        return f"{self.lat:.3f}, {self.lng:.3f}"

    def line(self, width):
        name = next((n for n in self.names if len(n) + len(self.at) + 2 <= width), self.names[-1])
        return f"{name}  {self.at}".strip()

    def also(self, width):
        """'Also: Portland, Maine / Texas', as many as fit"""
        line = ""
        for other in self.others:
            longer = f"{line} / {other}" if line else f"Also: {self.short}, {other}"
            if len(longer) > width:
                break
            line = longer
        return line


def coordinates(text):
    """37.8 -122.27, or 37.8N 122.27W"""
    m = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*°?\s*([NS]?)[\s,]+(-?\d+(?:\.\d+)?)\s*°?\s*([EW]?)", text, re.I)
    if not m or bool(m[2]) != bool(m[4]):
        return None
    lat = float(m[1]) * (-1 if m[2] in ("S", "s") else 1)
    lng = float(m[3]) * (-1 if m[4] in ("W", "w") else 1)
    if abs(lat) > 90 or abs(lng) > 180:
        raise Problem("Latitude must be within 90 and longitude within 180.")
    return lat, lng


# ---------- Place search ----------
GEO = "https://geocoding-api.open-meteo.com/v1/"
# Names in other scripts are only found in their own language, and some only in full (東京都, 서울특별시)
SCRIPTS = [
    (r"[\u3040-\u30ff]", [("ja", "")]),
    (r"[\u4e00-\u9fff]", [("ja", "都"), ("ja", "市"), ("zh", ""), ("ja", ""), ("zh", "市")]),
    (r"[\uac00-\ud7a3]", [("ko", ""), ("ko", "특별시"), ("ko", "광역시"), ("ko", "시")]),
    (r"[\u0400-\u04ff]", [("ru", ""), ("uk", ""), ("bg", ""), ("sr", "")]),
    (r"[\u0600-\u06ff]", [("ar", ""), ("fa", ""), ("ur", "")]),
    (r"[\u0370-\u03ff]", [("el", "")]),
    (r"[\u0590-\u05ff]", [("he", "")]),
    (r"[\u0900-\u097f]", [("hi", "")]),
    (r"[\u0e00-\u0e7f]", [("th", "")]),
]
LATIN = [(language, "") for language in ("de", "it", "pt", "es", "fr", "nl", "pl", "tr", "sv", "da", "ro", "cs", "hu")]


def _search(name, language="en", count=100):
    query = urllib.parse.urlencode({"name": name, "language": language, "count": count})
    return fetch_json(f"{GEO}search?{query}", timeout=15, service="Place search").get("results") or []


def _people(hit):
    return hit.get("population") or 0


def _same(a, b):
    a, b = ("".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)).lower() for s in (a, b))
    return a == b


def _hits(text):
    """Best first, with English names"""
    hits = _search(text)
    script = next((ways for letters, ways in SCRIPTS if re.search(letters, text)), None)
    name, _, where = (part.strip() for part in text.partition(","))
    if hits and (script or (_people(hits[0]) >= 10000 and _same(hits[0]["name"], name))):
        return hits
    # Not found, only a small place, or a different name: perhaps a city's own name for itself, such as Wien or Roma
    ways = script or LATIN
    jobs = [Job(_search, name + ending, language, 10) for language, ending in ways]
    found = []
    for (_, ending), job in zip(ways, jobs):
        try:
            found += [h for h in job.result() if script or (_same(h["name"], name) and _people(h) >= 100000)]
        except Problem:
            pass
    if not found:
        return hits
    best = max(found, key=_people)  # the first of equals
    best = fetch_json(f"{GEO}get?id={best['id']}", timeout=15, service="Place search")
    if where and not script and not any(_same(best.get(k) or "", where) for k in ("country", "admin1", "country_code")):
        return hits
    return [best]


def find_place(text):
    spot = coordinates(text)
    if spot:
        near = nearest(*spot)
        if not near:
            return Place(*spot, degrees(*spot), [region(*spot)])
        full = ", ".join(n for n in (near.city, near.state, near.country) if n)
        middle = ", ".join(n for n in (near.city, near.state or near.country) if n)
        if near.km > 25:
            return Place(*spot, degrees(*spot), [f"{near.away} from {n}" for n in (full, middle, near.city)])
        return Place(*spot, near.city, [f"{n} ({near.away} away)" for n in (full, middle, near.city)])
    try:
        hits = _hits(text)
    except Problem as e:
        raise Problem(f"{e}. Are you online?") from None
    if not hits:
        shown = text if len(text) <= 60 else text[:60] + "..."
        raise Problem(f'No place found called "{shown}". Try coordinates, such as: 37.8 -122.27')
    hits = [{k: printable(v) if isinstance(v, str) else v for k, v in h.items()} for h in hits]
    hit, rest = hits[0], hits[1:]
    name, state, country = hit["name"], hit.get("admin1"), hit.get("country")
    others = []
    for o in sorted(rest, key=_people, reverse=True):
        if not _same(o["name"], name) or _people(o) < 10000:
            continue
        other = o.get("admin1") if o.get("country_code") == hit.get("country_code") and o.get("admin1") else o.get("country")
        if other and other != state and other not in others:
            others.append(other)
    parts = list(dict.fromkeys(n for n in (name, state, country) if n))  # Tokyo, Tokyo, Japan -> Tokyo, Japan
    # When short of room, the state matters more than the country
    return Place(hit["latitude"], hit["longitude"], name, [", ".join(parts), ", ".join(parts[:2]), name],
                 hit.get("timezone"), others)
