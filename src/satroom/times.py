"""Times as people read them, in the time zone of the place if it is known."""
import os
import re
import time
from datetime import datetime, timezone

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

from .common import DAY, HOUR, MIN

MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def _own_name():
    """The name of this computer's time zone, such as Europe/Paris"""
    setting = os.environ.get("TZ")
    if setting is not None:  # it counts even if it makes no sense: then times are in UTC
        try:
            return setting.lstrip(":") if ZoneInfo(setting.lstrip(":")) else "UTC"
        except Exception:
            return time.tzname[0]
    names = []
    try:
        names.append(os.path.realpath("/etc/localtime").split("zoneinfo/")[1])
    except (OSError, IndexError):
        pass
    try:
        with open("/etc/timezone", encoding="utf-8") as f:
            names.append(f.read().strip())
    except (OSError, ValueError):
        pass
    for name in names:
        try:
            if name and ZoneInfo(name):
                return name
        except Exception:
            continue
    return time.tzname[0]


def _offset(moment):
    minutes = round(moment.utcoffset().total_seconds() / 60)
    hours, rest = divmod(abs(minutes), 60)
    return f"UTC{'-' if minutes < 0 else '+'}{hours}{f':{rest:02d}' if rest else ''}"


class Clock:
    def __init__(self, zone=None):
        self.zone = None  # None: this computer's
        try:
            self.zone = ZoneInfo(zone) if zone else None
        except Exception:
            pass  # no time zone data on this computer
        self.local = self.zone is not None
        self.name = zone if self.local else _own_name()

    def moment(self, t):
        return datetime.fromtimestamp(t, timezone.utc).astimezone(self.zone)

    def date(self, t, short=False):
        m = self.moment(t)
        far = abs(time.time() - t) > 180 * DAY
        day = f"{MONTHS[m.month - 1]} {m.day}"
        clock = f"{m.hour % 12 or 12}:{m.minute:02d} {'AM' if m.hour < 12 else 'PM'}"
        if far and short:
            return f"{day}, {m.year}"
        return f"{day}, {m.year}, {clock}" if far else f"{day}, {clock}"

    def day(self, t):
        m = self.moment(t)
        return f"{MONTHS[m.month - 1]} {m.day}, {m.year}"

    def second(self, t):
        m = self.moment(t)
        zone = m.tzname() or ""
        if not re.fullmatch(r"[A-Z]{2,5}", zone):
            zone = _offset(m)
        return f"{m.hour % 12 or 12}:{m.minute:02d}:{m.second:02d} {'AM' if m.hour < 12 else 'PM'} {zone}"

    def note(self, width):
        """'Dates in your time (America/Los_Angeles, now UTC-8)'. "now" where the clocks change,
        since dates in the other season differ."""
        year = datetime.now().year
        winter, summer = (_offset(self.moment(datetime(year, m, 1, tzinfo=timezone.utc).timestamp())) for m in (1, 7))
        offset = ("now " if winter != summer else "") + _offset(self.moment(time.time()))
        whose = "local" if self.local else "your"
        long = f"Dates in {whose} time ({self.name}, {offset})"
        if len(long) <= width:
            return long
        return f"Dates in {whose} time ({self.name.split('/')[-1].replace('_', ' ')}, {offset})"


def relative(t):
    gap = t - time.time()
    s = abs(gap)
    if s < HOUR:
        n = f"{int(s // MIN)} min"
    elif s < DAY:
        n = f"{int(s // HOUR)} hr"
    elif s < 3 * DAY:
        n = f"{int(s // DAY)} d {int(s % DAY // HOUR)} hr"
    else:
        n = f"{int(s // DAY)} d"
    return f"in {n}" if gap > 0 else f"{n} ago"
