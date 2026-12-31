"""The official recording plans of ECOSTRESS and EMIT.

ECOSTRESS: two-week schedule, posted weekly   https://ecostress.jpl.nasa.gov/schacquis
EMIT:      forecast of about two weeks        https://earth.jpl.nasa.gov/emit/data/data-portal/coverage-and-forecasts/

A plan is {"until": time, "scenes": [[start, end, lng, lat, lng, lat, ...], ...]}
"""
import re
import time
from datetime import datetime, timezone

from .common import HOUR, Job, Problem, fetch, fetch_json, load, note, parse_time, save

ECO = "https://ecostress.jpl.nasa.gov/"
EMIT = "https://earth.jpl.nasa.gov/emit-mmgis-lb/Missions/EMIT/Layers/forecasts/latest_forecast.json"


def _scene(start, end, ring):
    return [start, end, *(round(float(v), 2) for corner in ring[:4] for v in corner[:2])]


def _stamp(text):
    return datetime.strptime(text, "%Y%m%dt%H%M%S").replace(tzinfo=timezone.utc).timestamp()


def _eco_scenes(url):
    scenes = []
    for part in fetch(url, timeout=60, service="ECOSTRESS schedule").split("<Placemark>")[1:]:
        start, end = (parse_time(re.search(f"<{tag}>(.*?)</", part).group(1)) for tag in ("begin", "end"))
        corners = re.search(r"<coordinates>(.*?)<", part, re.S).group(1).split()
        scenes.append(_scene(start, end, [c.split(",") for c in corners]))
    return scenes


def _ecostress(now):
    page = fetch(f"{ECO}schacquis", timeout=60, service="ECOSTRESS schedule")
    files = []
    for path in sorted(set(re.findall(r"downloads/Gmap/obs/solution_obs_best_\d{8}t\d{6}-\d{8}t\d{6}\.kml", page))):
        start, end = map(_stamp, re.findall(r"\d{8}t\d{6}", path))
        if end > now:
            files.append((ECO + path, start, end))
    if not files:
        raise Problem("No current ECOSTRESS schedule")
    # The newest one counts. If it hasn't started yet, the one before it fills the time until then.
    url, start, end = files[-1]
    scenes = _eco_scenes(url)
    if start > now and len(files) > 1:
        scenes += [s for s in _eco_scenes(files[-2][0]) if s[0] < start]
    return {"until": end, "scenes": [s for s in scenes if s[1] > now]}


def _emit(now):
    scenes = [_scene(parse_time(f["properties"]["start_time_iso8601"]), parse_time(f["properties"]["end_time_iso8601"]),
                     f["geometry"]["coordinates"][0])
              for f in fetch_json(EMIT, timeout=60, service="EMIT forecast")["features"]]
    if not scenes:
        raise Problem("Empty EMIT forecast")
    return {"until": max(s[1] for s in scenes), "scenes": [s for s in scenes if s[1] > now]}


def get_plans(hours=24):
    """The saved plans, renewed if they are more than `hours` old. If one can't be renewed, its old copy stays."""
    now = time.time()
    saved = load("plans.json")
    if now - saved.get("got", 0) < hours * HOUR:
        return saved
    fresh = {"got": now}
    for key, job in {"eco": Job(_ecostress, now), "emit": Job(_emit, now)}.items():
        try:
            fresh[key] = job.result()
        except Exception as e:  # their pages can change without notice; that should only cost the next date
            note(f"Plan not updated: {e if isinstance(e, Problem) else 'unexpected answer from ' + key.upper()}")
            if key in saved:
                fresh[key] = saved[key]
            fresh["got"] = now - (hours - 1) * HOUR  # try again in an hour
    save("plans.json", fresh)
    return fresh
