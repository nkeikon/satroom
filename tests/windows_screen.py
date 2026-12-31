"""Runs satroom in a real Windows terminal session, presses keys, and checks what is on the screen.

Needs: pip install pywinpty pyte
"""
import os
import re
import shutil
import sys
import threading
import time
from pathlib import Path

import pyte
from winpty import PtyProcess

SATROOM = shutil.which("satroom")
SAVED = Path("screens")
DOWN, UP = "\x1b[B", "\x1b[A"
# Keeps the terminal open after satroom has ended, as a real one would, so that nothing on the screen is missed
STAY = "import subprocess, sys, time; print('ended with', subprocess.call(sys.argv[1:]), flush=True); time.sleep(4)"


class Screen(pyte.Screen):
    def report_device_status(self, mode=0, **_):
        pass


class Session:
    def __init__(self, name, *args, cols=101, rows=38, stay=False, **env):
        self.name, self.raw, self.answered = name, "", 0
        self.screen = Screen(cols, rows)
        self.stream = pyte.Stream(self.screen)
        self.lock = threading.Lock()
        command = [*([sys.executable, "-c", STAY] if stay else []), SATROOM, *args]
        self.process = PtyProcess.spawn(command, dimensions=(rows, cols), env={**os.environ, **env})
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self):
        while True:
            try:
                new = self.process.read(65536)
            except (EOFError, OSError):
                return
            with self.lock:
                self.raw += new
                self.stream.feed(new)
            for _ in range(new.count("\x1b[6n")):  # "where is the cursor?"
                self.process.write("\x1b[1;1R")

    def text(self):
        with self.lock:
            return "\n".join(line.rstrip() for line in self.screen.display)

    def wait(self, pattern, seconds=30):
        until = time.time() + seconds
        while time.time() < until:
            if re.search(pattern, self.text()):
                return
            time.sleep(0.1)
        raise AssertionError(f"never saw {pattern!r}. On screen:\n{self.text()}")

    def press(self, keys):
        self.process.write(keys)

    def resize(self, cols, rows):
        with self.lock:
            self.screen.resize(rows, cols)
        self.process.setwinsize(rows, cols)

    def end(self, code, seconds=20):
        until = time.time() + seconds
        while self.process.isalive() and time.time() < until:
            time.sleep(0.1)
        assert not self.process.isalive(), f"still running. On screen:\n{self.text()}"
        time.sleep(0.5)
        assert self.process.exitstatus == code, f"exit code {self.process.exitstatus}, not {code}"

    def save(self):
        SAVED.mkdir(exist_ok=True)
        size = f"{self.screen.columns}x{self.screen.lines}"
        (SAVED / f"{self.name}-{size}.raw").write_bytes(self.raw.encode("utf-8", "replace"))
        (SAVED / f"{self.name}-{size}.txt").write_bytes(self.text().encode("utf-8", "replace"))


def choose(s):
    s.wait("choose a satellite")
    assert re.search("[\u2801-\u28ff]{5}", s.text()), "no map"
    s.press(DOWN)
    s.wait(r"Sentinel-1C: C-band SAR, \d+ km above Earth", 5)
    s.press(DOWN)
    s.wait("Sentinel-1D: ", 5)
    s.press(UP)
    s.wait("Sentinel-1C: ", 5)
    s.press("q")
    s.end(0)


def small(s):
    s.wait("choose a satellite|ISS carries")
    time.sleep(5)
    s.press("q")
    s.end(0)


def resized(s):
    s.wait("choose a satellite")
    s.resize(120, 40)
    time.sleep(3)
    s.press(DOWN)
    s.wait("km above Earth", 5)
    s.press("q")
    s.end(0)


def stopped(s):
    s.wait("choose a satellite")
    s.press("\x03")
    s.end(130)


def place(s):
    s.wait("ended with", 60)
    seen = s.text()
    assert "ended with 0" in seen and "Tokyo, Japan" in seen and "GEDI" in seen and "(Asia/Tokyo, UTC+9)" in seen, seen


def one(s):
    s.wait("ended with", 60)
    seen = s.text()
    assert "ended with 0" in seen and "Landsat 9" in seen and "km above Earth" in seen, seen
    shown = re.search(r"(\d\d):(\d\d):(\d\d) UTC", seen)
    now = time.time() % 86400
    late = (now - sum(int(n) * unit for n, unit in zip(shown.groups(), (3600, 60, 1)))) % 86400
    assert late < 30, f"the picture stopped early, {late:.0f} seconds from now:\n{seen}"


CHECKS = [
    ("choose", choose, [], {}),
    ("small", small, [], {"cols": 80, "rows": 24}),
    ("resized", resized, [], {}),
    ("stopped", stopped, [], {}),
    ("place", place, ["Tokyo"], {"cols": 104, "rows": 30, "stay": True}),
    ("one", one, ["--sat", "Landsat 9"], {"cols": 104, "rows": 30, "stay": True}),
    ("truecolor", choose, [], {"COLORTERM": "truecolor"}),
]

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    results = {}

    def check(name, test, args, options):
        session = None
        try:
            session = Session(name, *args, **options)
            test(session)
            results[name] = "ok"
        except Exception as e:
            results[name] = f"FAILED {type(e).__name__}: {e}"
        try:
            session.save()
        except Exception as e:
            results[name] += f" (screen not saved: {e})"

    threads = [threading.Thread(target=check, args=c, daemon=True) for c in CHECKS]
    for t in threads:
        t.start()
    for t in threads:
        t.join(120)
    for name, *_ in CHECKS:
        print(name, results.get(name, "FAILED: took too long"))
    sys.stdout.flush()
    os._exit(0 if [results.get(c[0]) for c in CHECKS] == ["ok"] * len(CHECKS) else 1)
