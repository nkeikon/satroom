"""Small things that everything else uses. All times are seconds since 1970, all distances km."""
import gzip
import json
import math
import os
import re
import ssl
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import certifi

from . import __version__

MIN = 60
HOUR = 60 * MIN
DAY = 24 * HOUR
DATA = Path(__file__).parent / "data"

_context = ssl.create_default_context()
_context.load_verify_locations(certifi.where())


class Problem(Exception):
    """Something to tell the user in one line."""


def fetch(url, timeout=20, body=None, service="Service"):
    headers = {"User-Agent": f"satroom/{__version__}", "Accept": "application/json, text/plain, */*;q=0.5"}
    if body is not None:
        body = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    return _fetch(urllib.request.Request(url, data=body, headers=headers), timeout, service)


def _fetch(request, timeout, service, again=True):
    """again: try a second time if there was no connection, since that is often over in a moment"""
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=_context) as answer:
            raw = answer.read()
            if answer.headers.get("Content-Encoding") == "gzip":
                raw = gzip.decompress(raw)
            return raw.decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        raise Problem(f"{service} answered {e.code}") from None
    except (OSError, ValueError) as e:  # no connection, too slow, or a broken answer
        slow = isinstance(e, TimeoutError) or "timed out" in str(e)
        if again and not slow:
            time.sleep(0.5)
            return _fetch(request, timeout, service, again=False)
        raise Problem(f"{service} {'took too long' if slow else 'unreachable'}") from None


def fetch_json(url, **options):
    """Always a dictionary: that is what every service here answers with"""
    try:
        answer = json.loads(fetch(url, **options))
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        raise Problem(f"{options.get('service', 'Service')} unreadable")
    return answer


def parse_time(text):
    """2026-12-30T17:01:26.123Z -> seconds since 1970"""
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)[T ](\d\d):(\d\d)(?::(\d\d)(\.\d+)?)?", text)
    if not m:
        raise Problem("Unexpected time in an answer")
    parts = [int(p or 0) for p in m.groups()[:6]]
    return datetime(*parts, tzinfo=timezone.utc).timestamp() + float(m.group(7) or 0)


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def km_between(a, b):
    """Two (lat, lng) pairs"""
    (la, oa), (lb, ob) = a, b
    h = (math.sin(math.radians(la - lb) / 2) ** 2
         + math.cos(math.radians(la)) * math.cos(math.radians(lb)) * math.sin(math.radians(oa - ob) / 2) ** 2)
    return 12742 * math.asin(min(1, math.sqrt(h)))


def note(message):
    print(message, file=sys.stderr)


class Job(threading.Thread):
    """Runs a function in the background. Never keeps the program from ending."""

    def __init__(self, work, *args):
        super().__init__(daemon=True)
        self.work, self.args, self.value, self.error = work, args, None, None
        self.start()

    def run(self):
        try:
            self.value = self.work(*self.args)
        except BaseException as e:  # handed over in result()
            self.error = e

    def result(self):
        self.join()
        if self.error:
            raise self.error
        return self.value


# ---------- Kept between runs, so that the services aren't asked for the same thing again and again ----------
def cache_folder():
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Caches"
    else:
        base = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(base) / "satroom"


def load(name):
    try:
        return json.loads((cache_folder() / name).read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def save(name, value):
    try:
        folder = cache_folder()
        folder.mkdir(parents=True, exist_ok=True)
        handle, temporary = tempfile.mkstemp(dir=folder, suffix=".new")
        with os.fdopen(handle, "w", encoding="utf-8") as f:
            json.dump(value, f)
        os.replace(temporary, folder / name)
    except OSError:
        pass  # fine without
