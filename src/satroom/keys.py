"""Single key presses, on every kind of computer."""
import os
import re
import sys
import time

try:
    import select
    import termios
    import tty
except ImportError:  # Windows
    termios = None
    import msvcrt

NAMES = {b"A": "back", b"D": "back", b"B": "on", b"C": "on"}  # up, left, down, right


def parse(raw):
    """What was typed -> a list of 'on', 'back' and 'quit'"""
    found = []
    for arrow, char in re.findall(rb"\x1b[\[O][0-9;]*([A-Za-z~])|(\x1b|[\s\S])", raw):
        if arrow in NAMES:
            found.append(NAMES[arrow])
        elif char in (b"q", b"Q", b"\r", b"\n", b"\x1b"):
            found.append("quit")
        elif char in (b"\t", b"j", b"l"):
            found.append("on")
        elif char in (b"k", b"h"):
            found.append("back")
    return found


def is_light(answer):
    """The terminal's answer about its background, such as ]11;rgb:ffff/ffff/ffff -> True, False or None"""
    m = re.search(rb"\]11;rgba?:([0-9a-fA-F]+)/([0-9a-fA-F]+)/([0-9a-fA-F]+)", answer)
    if not m:
        return None
    red, green, blue = (int(part, 16) / (16 ** len(part) - 1) for part in m.groups())
    return 0.3 * red + 0.59 * green + 0.11 * blue > 0.5


def light_background(wait=1.0):
    """Ask the terminal. Every terminal answers the second question, so one that doesn't know its
    background costs no waiting."""
    light = None
    if termios and sys.stdin.isatty() and sys.stdout.isatty():
        file, answer, until = sys.stdin.fileno(), b"", time.monotonic() + wait
        before = termios.tcgetattr(file)
        try:
            tty.setcbreak(file)
            sys.stdout.write("\x1b]11;?\x1b\\\x1b[c")
            sys.stdout.flush()
            while not re.search(rb"\x1b\[\?[0-9;]*c", answer):
                left = until - time.monotonic()
                if left <= 0 or not select.select([file], [], [], left)[0]:
                    break
                more = os.read(file, 1024)
                if not more:
                    break
                answer += more
            light = is_light(answer)
        finally:
            termios.tcsetattr(file, termios.TCSAFLUSH, before)
    if light is None:  # some terminals say it here: text color;background color
        light = os.environ.get("COLORFGBG", "").split(";")[-1] in ("7", "15")
    return light


class Keys:
    """Use it as `with Keys() as keys:`. Typing isn't shown meanwhile. Ctrl+C keeps working."""

    def __enter__(self):
        if termios:
            self.file = sys.stdin.fileno()
            self.before = termios.tcgetattr(self.file)
            tty.setcbreak(self.file)
        return self

    def __exit__(self, *_):
        if termios:
            termios.tcsetattr(self.file, termios.TCSAFLUSH, self.before)

    def read(self, wait):
        """The keys pressed, after at most `wait` seconds"""
        if termios:
            if not select.select([self.file], [], [], wait)[0]:
                return []
            raw = os.read(self.file, 1024)
            return parse(raw) if raw else ["quit"]  # nothing more will come: the terminal is gone
        until = time.monotonic() + wait
        while not msvcrt.kbhit():
            if time.monotonic() >= until:
                return []
            time.sleep(0.02)
        char = msvcrt.getwch()
        if char == "\x03":
            raise KeyboardInterrupt
        if char in "\x00\xe0":
            return {"H": ["back"], "K": ["back"], "P": ["on"], "M": ["on"]}.get(msvcrt.getwch(), [])
        return parse(char.encode())
